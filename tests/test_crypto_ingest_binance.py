"""Tests for mizan/crypto/ingest_binance.py."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import httpx
import pytest

from mizan.crypto.ingest import ingest_universe_candles
from mizan.crypto.ingest_binance import (
    BinanceChecksumError,
    BinanceSymbolNotFoundError,
    bulk_monthly_url,
    check_symbol_available,
    fetch_binance_candles,
)
from mizan.crypto.universe import CRYPTO_UNIVERSE
from mizan.data.db import ensure_schema

_WINDOWS_ILLEGAL = set(r'<>:"/\|?*')


def _kline_csv_row(raw_open_time: int, *, opening: float, high: float, low: float,
                    close: float, volume: float) -> str:
    return ",".join(
        str(v) for v in (raw_open_time, opening, high, low, close, volume, 0, "0", 0, "0", "0", "0")
    )


def _build_zip(symbol: str, period: str, rows: list[str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{symbol}-1d-{period}.csv", "\n".join(rows) + "\n")
    return buffer.getvalue()


def _checksum_text(zip_bytes: bytes, filename: str) -> str:
    return f"{hashlib.sha256(zip_bytes).hexdigest()}  {filename}\n"


def test_fetch_binance_candles_happy_bulk_path(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=zip_bytes)
        if target == url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2024-01.zip").encode()
            )
        if "/api/v3/klines" in target:
            return httpx.Response(200, content=b"[]")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 2, 1, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert len(bars) == 1
    bar = bars[0]
    assert (bar.open, bar.high, bar.low, bar.close, bar.volume) == (1.0, 2.0, 0.5, 1.5, 10.0)
    assert bar.exchange == "binance"
    assert bar.source == "binance_vision_bulk"
    assert bar.ts == ts


def test_fetch_binance_candles_microsecond_open_time_decodes_correctly(tmp_path: Path) -> None:
    ts = datetime(2025, 6, 1, tzinfo=UTC)
    raw_us = int(ts.timestamp() * 1_000_000)
    row = _kline_csv_row(raw_us, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2025-06", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2025, 6)

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=zip_bytes)
        if target == url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2025-06.zip").encode()
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2025, 6, 1, tzinfo=UTC),
        end=datetime(2025, 7, 1, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert len(bars) == 1
    assert bars[0].ts == ts


def test_fetch_binance_candles_rest_happy_path_sends_no_time_unit_header(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 15, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    rest_row = [raw_ms, "1.0", "2.0", "0.5", "1.5", "10.0", 0, "0", 0, "0", "0", "0"]
    seen_headers: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers)
        if "/api/v3/klines" in str(request.url):
            return httpx.Response(200, content=json.dumps([rest_row]).encode())
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 15, tzinfo=UTC),
        end=datetime(2024, 1, 16, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert len(bars) == 1
    assert bars[0].source == "binance_data_api_klines"
    assert all("X-MBX-TIME-UNIT" not in headers for headers in seen_headers)


def test_check_symbol_available_trading_status(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps(
                {"symbols": [{"symbol": "BTCUSDT", "status": "TRADING"}]}
            ).encode(),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    report = check_symbol_available("BTC", client=client, cache_dir=tmp_path)
    assert report.exists is True
    assert report.status == "TRADING"
    assert report.binance_symbol == "BTCUSDT"


def test_ingest_universe_candles_all_symbols_present(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    rest_row = [raw_ms, "1.0", "2.0", "0.5", "1.5", "10.0", 0, "0", 0, "0", "0", "0"]

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "exchangeInfo" in url:
            symbol = request.url.params.get("symbol")
            body = json.dumps({"symbols": [{"symbol": symbol, "status": "TRADING"}]})
            return httpx.Response(200, content=body.encode())
        if "/api/v3/klines" in url:
            return httpx.Response(200, content=json.dumps([rest_row]).encode())
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    con = duckdb.connect(":memory:")
    ensure_schema(con)

    reports = ingest_universe_candles(
        granularity="1d", start=ts, end=ts, cache_dir=tmp_path, con=con, client=client
    )
    assert set(reports) == set(CRYPTO_UNIVERSE)
    symbols = {row[0] for row in con.execute("SELECT DISTINCT symbol FROM candles").fetchall()}
    assert symbols == set(CRYPTO_UNIVERSE)
    granularities = {
        row[0] for row in con.execute("SELECT DISTINCT granularity FROM candles").fetchall()
    }
    assert granularities == {"1d"}
    con.close()


def test_ingest_universe_candles_raises_when_symbol_absent(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "exchangeInfo" in str(request.url):
            return httpx.Response(200, content=json.dumps({"code": -1121}).encode())
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    con = duckdb.connect(":memory:")
    ensure_schema(con)
    ts = datetime(2024, 1, 1, tzinfo=UTC)

    with pytest.raises(BinanceSymbolNotFoundError):
        ingest_universe_candles(
            granularity="1d", start=ts, end=ts, cache_dir=tmp_path, con=con, client=client
        )
    con.close()


def test_binance_cache_filenames_are_windows_safe_and_reused(tmp_path: Path) -> None:
    """Unstubbed: a real cache directory, real filenames (regression for the Windows colon bug)."""
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=zip_bytes)
        if target == url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2024-01.zip").encode()
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    first = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 2, 1, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert written
    for p in written:
        assert not (set(p.name) & _WINDOWS_ILLEGAL)

    calls.clear()
    second = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 2, 1, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert second == first
    assert len(calls) == 0, "the second fetch is served entirely from the on-disk cache"


# ── Part B: gap/edge-case hardening + red-team acceptance criteria ─────────────────────────────


def test_tampered_checksum_sidecar_raises_checksum_error(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=zip_bytes)
        if target == url + ".CHECKSUM":
            # Tampered: a well-formed but wrong digest.
            return httpx.Response(200, content=(("0" * 64) + "  BTCUSDT-1d-2024-01.zip\n").encode())
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(BinanceChecksumError):
        fetch_binance_candles(
            "BTC",
            granularity="1d",
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 2, 1, tzinfo=UTC),
            client=client,
            cache_dir=tmp_path,
        )


def test_missing_checksum_sidecar_404_fails_closed(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=zip_bytes)
        return httpx.Response(404)  # .CHECKSUM 404s too

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(BinanceChecksumError):
        fetch_binance_candles(
            "BTC",
            granularity="1d",
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 2, 1, tzinfo=UTC),
            client=client,
            cache_dir=tmp_path,
        )


def test_unpublished_bulk_month_is_recorded_as_unpublished_not_an_exception(
    tmp_path: Path,
) -> None:
    """A unit 404 on the zip itself (not the checksum) returns None/no bars for that period --
    never an exception, never a fabricated bar (Part B §"Not-yet-published day")."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)  # every bulk zip AND every REST page is unpublished/empty

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 3, 1, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert bars == ()


def test_cached_bulk_zip_corrupted_on_disk_raises_on_second_read(tmp_path: Path) -> None:
    """Red-team R1: a cache-hit read re-verifies the bytes it just read, not only the first live
    fetch. A zip truncated/tampered on disk between two fetches must fail closed on the second
    read rather than being parsed unverified."""
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=zip_bytes)
        if target == url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2024-01.zip").encode()
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    first = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 2, 1, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert len(first) == 1

    cached_zip_paths = [
        p for p in tmp_path.rglob("*.zip") if not p.name.endswith(".sha256")
    ]
    assert len(cached_zip_paths) == 1
    cached_zip_paths[0].write_bytes(b"not actually a zip anymore")

    with pytest.raises(BinanceChecksumError):
        fetch_binance_candles(
            "BTC",
            granularity="1d",
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 2, 1, tzinfo=UTC),
            client=client,
            cache_dir=tmp_path,
        )


def test_ms_zip_us_zip_and_rest_ms_response_decode_to_identical_timestamps(
    tmp_path: Path,
) -> None:
    jan_ts = datetime(2024, 1, 1, tzinfo=UTC)
    jan_ms = int(jan_ts.timestamp() * 1000)
    jan_row = _kline_csv_row(jan_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    jan_zip = _build_zip("BTCUSDT", "2024-01", [jan_row])
    jan_url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)

    feb_ts = datetime(2024, 2, 1, tzinfo=UTC)
    feb_us = int(feb_ts.timestamp() * 1_000_000)
    feb_row = _kline_csv_row(feb_us, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    feb_zip = _build_zip("BTCUSDT", "2024-02", [feb_row])
    feb_url = bulk_monthly_url("BTCUSDT", "1d", 2024, 2)

    rest_ts = datetime(2024, 3, 1, tzinfo=UTC)
    rest_ms = int(rest_ts.timestamp() * 1000)
    rest_row = [rest_ms, "1.0", "2.0", "0.5", "1.5", "10.0", 0, "0", 0, "0", "0", "0"]

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == jan_url:
            return httpx.Response(200, content=jan_zip)
        if target == jan_url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(jan_zip, "BTCUSDT-1d-2024-01.zip").encode()
            )
        if target == feb_url:
            return httpx.Response(200, content=feb_zip)
        if target == feb_url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(feb_zip, "BTCUSDT-1d-2024-02.zip").encode()
            )
        if "/api/v3/klines" in target:
            return httpx.Response(200, content=json.dumps([rest_row]).encode())
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 3, 2, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    timestamps = {bar.ts for bar in bars}
    assert jan_ts in timestamps
    assert feb_ts in timestamps
    assert rest_ts in timestamps


def test_ingest_universe_candles_reports_interior_gap_not_boundary_days(tmp_path: Path) -> None:
    """Red-team R3: a genuinely missing interior day is a gap; days before the symbol's first
    observed date or after its last observed date are not."""
    rows = []
    for day in (1, 3):  # day 2 is a genuine interior hole; the series starts on day 1.
        ts = datetime(2024, 1, day, tzinfo=UTC)
        raw_ms = int(ts.timestamp() * 1000)
        rows.append(_kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0))
    zip_bytes = _build_zip("BTCUSDT", "2024-01", rows)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "exchangeInfo" in url:
            symbol = request.url.params.get("symbol")
            body = json.dumps({"symbols": [{"symbol": symbol, "status": "TRADING"}]})
            return httpx.Response(200, content=body.encode())
        if url == bulk_monthly_url("BTCUSDT", "1d", 2024, 1):
            return httpx.Response(200, content=zip_bytes)
        if url == bulk_monthly_url("BTCUSDT", "1d", 2024, 1) + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2024-01.csv").encode()
            )
        if "/api/v3/klines" in url:
            return httpx.Response(200, content=b"[]")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    con = duckdb.connect(":memory:")
    ensure_schema(con)

    reports = ingest_universe_candles(
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 2, 1, tzinfo=UTC),
        cache_dir=tmp_path,
        con=con,
        client=client,
    )
    btc_report = reports["BTC"]
    assert btc_report.first_date == date(2024, 1, 1)
    assert btc_report.last_date == date(2024, 1, 3)
    assert btc_report.gaps == (date(2024, 1, 2),)
    con.close()


def test_window_ending_on_last_day_of_completed_month_uses_monthly_archive(
    tmp_path: Path,
) -> None:
    ts = datetime(2024, 1, 15, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)
    seen_monthly_get = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_monthly_get
        target = str(request.url)
        if target == url:
            seen_monthly_get = True
            return httpx.Response(200, content=zip_bytes)
        if target == url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2024-01.zip").encode()
            )
        if "/api/v3/klines" in target:
            return httpx.Response(200, content=b"[]")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 1, 31, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert seen_monthly_get
    assert len(bars) == 1
    assert bars[0].source == "binance_vision_bulk"


def test_corrupted_monthly_zip_at_month_end_boundary_still_fails_closed(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 15, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _kline_csv_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    zip_bytes = _build_zip("BTCUSDT", "2024-01", [row])
    tampered_zip_bytes = zip_bytes + b"\x00"
    url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        if target == url:
            return httpx.Response(200, content=tampered_zip_bytes)
        if target == url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(zip_bytes, "BTCUSDT-1d-2024-01.zip").encode()
            )
        if "/api/v3/klines" in target:
            return httpx.Response(200, content=b"[]")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(BinanceChecksumError):
        fetch_binance_candles(
            "BTC",
            granularity="1d",
            start=datetime(2024, 1, 1, tzinfo=UTC),
            end=datetime(2024, 1, 31, tzinfo=UTC),
            client=client,
            cache_dir=tmp_path,
        )


def test_window_ending_mid_month_sources_only_completed_months(tmp_path: Path) -> None:
    jan_ts = datetime(2024, 1, 10, tzinfo=UTC)
    feb_ts = datetime(2024, 2, 10, tzinfo=UTC)
    jan_zip = _build_zip(
        "BTCUSDT", "2024-01",
        [_kline_csv_row(int(jan_ts.timestamp() * 1000), opening=1.0, high=2.0, low=0.5,
                        close=1.5, volume=10.0)],
    )
    feb_zip = _build_zip(
        "BTCUSDT", "2024-02",
        [_kline_csv_row(int(feb_ts.timestamp() * 1000), opening=1.0, high=2.0, low=0.5,
                        close=1.5, volume=10.0)],
    )
    jan_url = bulk_monthly_url("BTCUSDT", "1d", 2024, 1)
    feb_url = bulk_monthly_url("BTCUSDT", "1d", 2024, 2)
    march_url = bulk_monthly_url("BTCUSDT", "1d", 2024, 3)
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        target = str(request.url)
        requested_urls.append(target)
        if target == jan_url:
            return httpx.Response(200, content=jan_zip)
        if target == jan_url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(jan_zip, "BTCUSDT-1d-2024-01.zip").encode()
            )
        if target == feb_url:
            return httpx.Response(200, content=feb_zip)
        if target == feb_url + ".CHECKSUM":
            return httpx.Response(
                200, content=_checksum_text(feb_zip, "BTCUSDT-1d-2024-02.zip").encode()
            )
        if "/api/v3/klines" in target:
            return httpx.Response(200, content=b"[]")
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    bars = fetch_binance_candles(
        "BTC",
        granularity="1d",
        start=datetime(2024, 1, 1, tzinfo=UTC),
        end=datetime(2024, 3, 15, tzinfo=UTC),
        client=client,
        cache_dir=tmp_path,
    )
    assert jan_url in requested_urls
    assert feb_url in requested_urls
    assert march_url not in requested_urls
    assert march_url + ".CHECKSUM" not in requested_urls
    sources = {bar.source for bar in bars}
    assert "binance_vision_bulk" in sources
