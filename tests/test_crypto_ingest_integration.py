"""End-to-end tests for mizan/crypto/ingest.py::ingest_universe_candles (Binance path)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx

import mizan.config.boot_check as boot_check
from mizan.crypto.ingest import ingest_universe_candles
from mizan.crypto.universe import CRYPTO_UNIVERSE
from mizan.data.db import ensure_schema


def _make_client(ts: datetime) -> httpx.Client:
    raw_ms = int(ts.timestamp() * 1000)
    rest_row = [raw_ms, "1.0", "2.0", "0.5", "1.5", "10.0", 0, "0", 0, "0", "0", "0"]

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "exchangeInfo" in url:
            symbol = request.url.params.get("symbol")
            return httpx.Response(
                200,
                content=json.dumps(
                    {"symbols": [{"symbol": symbol, "status": "TRADING"}]}
                ).encode(),
            )
        if "/api/v3/klines" in url:
            return httpx.Response(200, content=json.dumps([rest_row]).encode())
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ingest_universe_candles_writes_every_ticker_into_candles_table(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    con = duckdb.connect(":memory:")
    ensure_schema(con)
    client = _make_client(ts)

    reports = ingest_universe_candles(
        granularity="1d", start=ts, end=ts, cache_dir=tmp_path, con=con, client=client
    )
    assert set(reports) == set(CRYPTO_UNIVERSE)
    assert all(report.exists for report in reports.values())

    symbols = {row[0] for row in con.execute("SELECT DISTINCT symbol FROM candles").fetchall()}
    assert symbols == set(CRYPTO_UNIVERSE)
    granularities = {
        row[0] for row in con.execute("SELECT DISTINCT granularity FROM candles").fetchall()
    }
    assert granularities == {"1d"}
    exchanges = {row[0] for row in con.execute("SELECT DISTINCT exchange FROM candles").fetchall()}
    assert exchanges == {"binance"}
    con.close()


def test_rerunning_ingestion_is_idempotent(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    con = duckdb.connect(":memory:")
    ensure_schema(con)

    ingest_universe_candles(
        granularity="1d", start=ts, end=ts, cache_dir=tmp_path, con=con, client=_make_client(ts)
    )
    count_after_first = con.execute("SELECT count(*) FROM candles").fetchone()
    assert count_after_first is not None

    ingest_universe_candles(
        granularity="1d", start=ts, end=ts, cache_dir=tmp_path, con=con, client=_make_client(ts)
    )
    count_after_second = con.execute("SELECT count(*) FROM candles").fetchone()
    assert count_after_second is not None
    assert count_after_second[0] == count_after_first[0]
    con.close()


def test_boot_check_still_passes_after_a_full_ingestion_run(tmp_path: Path) -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    con = duckdb.connect(":memory:")
    ensure_schema(con)
    client = _make_client(ts)

    ingest_universe_candles(
        granularity="1d", start=ts, end=ts, cache_dir=tmp_path, con=con, client=client
    )
    boot_check.check_all()
    con.close()
