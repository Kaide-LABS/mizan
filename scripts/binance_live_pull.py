"""scripts/binance_live_pull.py — standalone, manual, real-network Binance ingestion.

Implements Part B of `runs/8febae05-df0e-41c3-b5d7-590831ab998a/spec/PHASE_1_SPEC.md`
("Live command"). This script is the ONLY place in this repository that is expected to make a
real HTTP request to `data.binance.vision` / `data-api.binance.vision`: it opens a real
`httpx.Client()` (no mock transport) and runs `mizan.crypto.ingest.ingest_universe_candles`
against it.

It is never imported by `mizan/`, by any test under `tests/`, or by CI — `tests/test_scrub_guard.py`
asserts no module under `mizan/` or `tests/` imports this script, so a real network call can never
sneak into an offline test run.

Usage (manual, single-shot — see README.md "Pulling real Binance data"):

    python scripts/binance_live_pull.py \
        --start-date 2024-01-01 --end-date 2024-01-31 \
        --db-path data/mizan.duckdb --cache-dir data/cache

No rate-limit or backoff machinery is implemented here by design (Part B §"Explicitly out of
scope"): this issues plain, single-shot requests only. Running it repeatedly or aggressively
against the live Binance hosts can trigger a temporary Binance IP ban — do not loop this script
and do not call it from any automated job.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, time
from pathlib import Path

import httpx

from mizan.crypto.ingest import ingest_universe_candles
from mizan.data import db


def _parse_iso_date(value: str) -> date:
    return date.fromisoformat(value)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Manual, single-shot pull of real Binance public candle data into a local DuckDB "
            "file and on-disk raw cache. Makes real network requests to data.binance.vision and "
            "data-api.binance.vision. Never run this in a loop or from an automated job -- "
            "Binance can temporarily ban an IP for repeated/aggressive polling, and no "
            "rate-limit/backoff handling is implemented here."
        )
    )
    parser.add_argument(
        "--start-date", required=True, type=_parse_iso_date, help="Start date, YYYY-MM-DD."
    )
    parser.add_argument(
        "--end-date", required=True, type=_parse_iso_date, help="End date, YYYY-MM-DD."
    )
    parser.add_argument("--db-path", required=True, type=Path, help="DuckDB database file path.")
    parser.add_argument("--cache-dir", required=True, type=Path, help="Raw cache root directory.")
    parser.add_argument(
        "--granularity", required=False, default="1d", help="Candle granularity (default 1d)."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    with httpx.Client() as client, db.connect(args.db_path, read_only=False) as con:
        db.ensure_schema(con)
        reports = ingest_universe_candles(
            granularity=args.granularity,
            start=datetime.combine(args.start_date, time.min, tzinfo=UTC),
            end=datetime.combine(args.end_date, time.min, tzinfo=UTC),
            cache_dir=args.cache_dir,
            con=con,
            client=client,
        )

    for ticker, report in sorted(reports.items()):
        print(
            f"{ticker}: exists via binance {report.binance_symbol} "
            f"status={report.status} [{report.first_date}..{report.last_date}] "
            f"gaps={len(report.gaps)} rest_bars={report.has_rest_bars}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
