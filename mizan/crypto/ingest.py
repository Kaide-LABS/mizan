"""Crypto candle ingestion orchestrator — sources exclusively from Binance public data."""

from __future__ import annotations

from datetime import datetime, timedelta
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
            observed_dates = sorted({bar.ts.date() for bar in bars})
            first_date, last_date = observed_dates[0], observed_dates[-1]
            # Gaps are computed only WITHIN the symbol's own empirically-observed
            # [first_date, last_date] range — a day before first_date or after last_date is
            # outside that range, not a gap (Part B, red-team R3).
            span_days = (last_date - first_date).days + 1
            full_range = {first_date + timedelta(days=i) for i in range(span_days)}
            gaps = tuple(sorted(full_range - set(observed_dates)))
            has_rest_bars = any(bar.source == "binance_data_api_klines" for bar in bars)
            report = report.model_copy(
                update={
                    "first_date": first_date,
                    "last_date": last_date,
                    "gaps": gaps,
                    "has_rest_bars": has_rest_bars,
                }
            )
        reports[ticker] = report
    return reports
