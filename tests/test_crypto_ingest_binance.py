"""Tests for mizan/crypto/ingest_binance.py."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx
import pytest

from mizan.crypto.ingest import ingest_universe_candles
from mizan.crypto.ingest_binance import (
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
