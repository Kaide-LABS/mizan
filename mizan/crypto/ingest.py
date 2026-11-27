"""Crypto candle ingestion orchestrator — sources exclusively from Binance public data."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import httpx

from mizan.crypto.ingest_binance import (
    BinanceSymbolNotFoundError,
    check_symbol_available,
    fetch_binance_candles,
)
from mizan.crypto.models import BinanceSymbolReport
from mizan.crypto.universe import CRYPTO_UNIVERSE
from mizan.data.db import upsert_candles

__all__ = ["BinanceSymbolNotFoundError", "ingest_universe_candles"]


def ingest_universe_candles(
    *,
    granularity: str,
    start: datetime,
    end: datetime,
    cache_dir: Path,
    con: duckdb.DuckDBPyConnection,
    client: httpx.Client,
) -> dict[str, BinanceSymbolReport]:
    """Fetch each of the 14 universe tickers from Binance public data; no fallback."""
    reports: dict[str, BinanceSymbolReport] = {}
    for ticker in sorted(CRYPTO_UNIVERSE):
        report = check_symbol_available(ticker, client=client, cache_dir=cache_dir)
        if not report.exists:
            raise BinanceSymbolNotFoundError(ticker)

        bars = fetch_binance_candles(
            ticker,
            granularity=granularity,
            start=start,
            end=end,
            client=client,
            cache_dir=cache_dir,
        )
        upsert_candles(con, bars)
        if bars:
            report = report.model_copy(
                update={"first_date": bars[0].ts.date(), "last_date": bars[-1].ts.date()}
            )
        reports[ticker] = report
    return reports
