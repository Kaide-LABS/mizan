"""mizan/cli/gate.py — the `gate-run` subcommand.

Runs the existing measured gate (`run_gate`) against candles already stored in a DuckDB file and
writes a reproducible machine-readable record plus a human-readable summary; see
``docs/crypto/gate/TIMESFM.md``. A FAIL verdict is a normal, clean run (exit 0); an unknown
`--symbol`, a missing `timesfm`/`torch` extra, missing/short candles, or a missing database file
are loud errors (a `HALT:` line on stderr, exit 1, no record written).
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path

from mizan.crypto.gate.gate_run import build_gate_run_record, write_gate_run_outputs
from mizan.crypto.gate.run_gate import run_gate
from mizan.crypto.gate.splits import InsufficientCandleHistoryError
from mizan.crypto.gate.timesfm_forecaster import TimesFM25Forecaster
from mizan.crypto.universe import CRYPTO_UNIVERSE, CRYPTO_UNIVERSE_SET
from mizan.data import db


class GateRunError(RuntimeError):
    """Raised for a loud, named `gate-run` failure (never swallowed silently)."""


def add_subparser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Registers `gate-run --db-path PATH --output-dir PATH [--symbol TICKER ...]
    [--horizon INT]`."""
    parser = subparsers.add_parser(
        "gate-run",
        help="Run the measured gate against candles in a DuckDB file and write a verdict record.",
    )
    parser.add_argument("--db-path", required=True, type=Path, help="DuckDB database file path.")
    parser.add_argument(
        "--output-dir", required=True, type=Path, help="Directory to write the verdict record."
    )
    parser.add_argument(
        "--symbol", action="append", default=None,
        help="Ticker to include (repeatable); defaults to the full locked universe.",
    )
    parser.add_argument("--horizon", type=int, default=1, help="Forecast horizon.")
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    """Resolve symbols, run the gate against `args.db_path`, and write the record/summary to
    `args.output_dir`. Prints a start line and per-symbol progress while running; a FAIL verdict
    is a normal, clean run and still returns 0. Any loud error (unknown symbol, missing
    `timesfm`/`torch` extra, missing/short candles, or a missing DB file) prints a `HALT:` line
    to stderr and returns 1 without writing a record."""
    requested = args.symbol or list(CRYPTO_UNIVERSE)
    unknown = sorted(set(requested) - CRYPTO_UNIVERSE_SET)
    if unknown:
        print(
            f"HALT: GateRunError: unknown symbol(s) {unknown}; "
            f"valid: {sorted(CRYPTO_UNIVERSE_SET)}",
            file=sys.stderr,
        )
        return 1
    symbols = requested

    def _is_installed(name: str) -> bool:
        if name in sys.modules:
            return True
        try:
            return importlib.util.find_spec(name) is not None
        except ValueError:
            # A test-injected fake module without a real `__spec__` raises here; its presence in
            # `sys.modules` (checked above) is what matters, not a spec lookup.
            return False

    if not _is_installed("timesfm") or not _is_installed("torch"):
        print(
            "HALT: GateRunError: the 'timesfm' and 'torch' packages are required; "
            "install the install extra: pip install 'mizan[timesfm]'",
            file=sys.stderr,
        )
        return 1

    print(f"gate-run: starting ({len(symbols)} symbols, horizon={args.horizon})")

    def progress(symbol: str) -> None:
        print(f"gate-run: evaluating {symbol}")

    candidate = TimesFM25Forecaster()

    try:
        con = db.connect(args.db_path, read_only=True)
    except Exception as exc:
        print(
            f"HALT: GateRunError: could not open database {args.db_path}: {exc}",
            file=sys.stderr,
        )
        return 1

    with con:
        try:
            verdict = run_gate(
                con,
                candidate=candidate,
                symbols=symbols,
                horizon=args.horizon,
                progress=progress,
            )
        except InsufficientCandleHistoryError as exc:
            print(f"HALT: InsufficientCandleHistoryError: {exc}", file=sys.stderr)
            return 1
        record = build_gate_run_record(
            verdict=verdict,
            symbols=symbols,
            horizon=args.horizon,
            con=con,
            forecaster=candidate,
            generated_at=datetime.now(UTC),
        )

    record_path, summary_path = write_gate_run_outputs(record, args.output_dir)
    print(f"gate-run: wrote {record_path}")
    print(f"gate-run: wrote {summary_path}")
    print(f"gate-run: verdict={verdict.outcome}")
    return 0
