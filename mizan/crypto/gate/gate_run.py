"""Reproducible envelope around `run_gate`; see ``docs/crypto/gate/TIMESFM.md``.

`GateRunRecord` wraps an already-computed `ComputedGateVerdict` with the extra fields a reader
needs to reproduce or audit a `mizan gate-run` invocation: the data window read, the symbols,
horizon, forecaster provenance and code version. This module is pure -- no argparse, no network,
no CLI side effects -- so it is unit-testable on its own.

Research-only: `GateRunRecord.verdict.outcome` is a measured forecast-quality result. It is never
an allocation or trading authorization, and nothing in this module or the CLI wires it into
allocation or order placement.
"""

from __future__ import annotations

import importlib.metadata
import subprocess
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from mizan.core.base import MizanBaseModel
from mizan.crypto.gate.candles import read_closes
from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import ComputedGateVerdict

if TYPE_CHECKING:
    from collections.abc import Sequence

    import duckdb

    from mizan.crypto.gate.forecaster import Forecaster

RESEARCH_ONLY_NOTICE = (
    "Research only: this verdict is a measured forecast-quality result. It is not an allocation "
    "or trading authorization, and no flag may override it."
)


class GateRunRecord(MizanBaseModel):
    """Frozen, reproducible envelope around one `run_gate` invocation."""

    verdict: ComputedGateVerdict
    symbols: tuple[str, ...]
    horizon: int
    data_window_start: datetime | None
    data_window_end: datetime | None
    forecaster_name: str
    forecaster_provenance: SignalProvenance
    code_version: str
    generated_at: datetime
    research_only_notice: str = RESEARCH_ONLY_NOTICE


def resolve_code_version() -> str:
    """Return `git rev-parse --short HEAD` from the repo root, falling back to the installed
    `mizan` package version, and finally the literal `"unknown"` if both fail."""
    repo_root = Path(__file__).resolve().parents[3]
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        version = result.stdout.strip()
        if version:
            return version
    except (OSError, subprocess.CalledProcessError):
        pass
    try:
        return importlib.metadata.version("mizan")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def read_data_window(
    con: duckdb.DuckDBPyConnection, symbols: Sequence[str], granularity: str = "1d"
) -> tuple[datetime | None, datetime | None]:
    """Return the overall `(min, max)` candle timestamp across `symbols`, or `(None, None)` if
    none of them have any candles."""
    all_timestamps: list[datetime] = []
    for symbol in symbols:
        timestamps, _ = read_closes(con, symbol=symbol, granularity=granularity)
        all_timestamps.extend(timestamps)
    if not all_timestamps:
        return None, None
    return min(all_timestamps), max(all_timestamps)


def build_gate_run_record(
    *,
    verdict: ComputedGateVerdict,
    symbols: Sequence[str],
    horizon: int,
    con: duckdb.DuckDBPyConnection,
    forecaster: Forecaster,
    granularity: str = "1d",
    generated_at: datetime,
) -> GateRunRecord:
    """Build the frozen, reproducible envelope for one `run_gate` invocation."""
    window_start, window_end = read_data_window(con, symbols, granularity)
    return GateRunRecord(
        verdict=verdict,
        symbols=tuple(symbols),
        horizon=horizon,
        data_window_start=window_start,
        data_window_end=window_end,
        forecaster_name=forecaster.name,
        forecaster_provenance=forecaster.provenance,
        code_version=resolve_code_version(),
        generated_at=generated_at,
    )


def render_summary(record: GateRunRecord) -> str:
    """Render a short Markdown summary of `record`."""
    verdict = record.verdict
    lines: list[str] = [
        "# Gate run summary",
        "",
        f"**Outcome:** {verdict.outcome}",
        "",
        f"> {record.research_only_notice}",
        "",
        f"- Data window: {record.data_window_start} .. {record.data_window_end}",
        f"- Symbols: {', '.join(record.symbols)}",
        f"- Horizon: {record.horizon}",
        f"- Forecaster: {record.forecaster_name} "
        f"({record.forecaster_provenance.source}, {record.forecaster_provenance.licence})",
        f"- Code version: {record.code_version}",
        f"- Generated at: {record.generated_at}",
        "",
        "## Reasons",
    ]
    if verdict.reasons:
        for reason in verdict.reasons:
            lines.append(f"- {reason.code}: {reason.message}")
    else:
        lines.append("- (none)")

    aggregate = verdict.evaluation.aggregate_row
    lines += [
        "",
        "## Aggregate error",
        f"- n={aggregate.n} mae={aggregate.mae} rmse={aggregate.rmse}",
        "",
        "## Diebold-Mariano vs naive baseline",
    ]
    for dm in verdict.dm_vs_naive:
        lines.append(
            f"- {dm.scope} {dm.key} n={dm.n} stat={dm.statistic} p={dm.p_value}"
        )

    return "\n".join(lines) + "\n"


def write_gate_run_outputs(record: GateRunRecord, output_dir: Path) -> tuple[Path, Path]:
    """Write `record` as JSON and its rendered Markdown summary into `output_dir`, creating it
    if necessary. Returns `(record_path, summary_path)`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    record_path = output_dir / "gate_run_record.json"
    summary_path = output_dir / "gate_run_summary.md"
    record_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    summary_path.write_text(render_summary(record), encoding="utf-8")
    return record_path, summary_path


__all__ = [
    "GateRunRecord",
    "build_gate_run_record",
    "read_data_window",
    "render_summary",
    "resolve_code_version",
    "write_gate_run_outputs",
]
