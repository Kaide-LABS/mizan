"""One-call composition of the measured gate; see ``docs/crypto/gate/TIMESFM.md``.

`run_gate` wires `evaluate_forecaster` -> `compute_calibration` -> `diebold_mariano` (vs the naive
baseline, and optionally vs a second comparison forecaster) -> `score_verdict` into a single call,
so "running the gate on a candidate" (baby-PRD AC 1) is one function call rather than an assembly
the caller has to know how to wire by hand. This module is forecaster-agnostic: it imports no
specific adapter (never `torch`/`timesfm`), it only depends on the `Forecaster` protocol.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mizan.crypto.gate.calibration import compute_calibration
from mizan.crypto.gate.diebold_mariano import diebold_mariano
from mizan.crypto.gate.evaluate import evaluate_forecaster
from mizan.signal.gate_models import ComputedGateVerdict, DieboldMarianoResult
from mizan.signal.gate_scoring import score_verdict

if TYPE_CHECKING:
    from collections.abc import Sequence

    import duckdb

    from mizan.crypto.gate.forecaster import Forecaster


def _insufficient_history_rows(comparison_name: str) -> tuple[DieboldMarianoResult, ...]:
    """The same `n=0` sentinel row pair `tests/test_gate_scoring.py`'s own HLN-guard boundary
    test demonstrates by hand, used here so `run_gate` itself never raises on that boundary --
    it abstains with `INSUFFICIENT_DM_HISTORY` instead (Phase 2 R7)."""
    return (
        DieboldMarianoResult(
            scope="token", key="ALL", n=0, statistic=0.0, p_value=1.0,
            comparison_name=comparison_name,
        ),
        DieboldMarianoResult(
            scope="combined", key="ALL", n=0, statistic=0.0, p_value=1.0,
            comparison_name=comparison_name,
        ),
    )


def run_gate(
    con: duckdb.DuckDBPyConnection,
    *,
    candidate: Forecaster,
    symbols: Sequence[str],
    comparison: Forecaster | None = None,
    horizon: int = 1,
    alpha: float = 0.05,
    min_calibration_points: int = 50,
    **evaluate_forecaster_kwargs: object,
) -> ComputedGateVerdict:
    """Run `candidate` through the full measured gate against `symbols`' candles in `con` and
    return a computed `pass`/`fail`/`abstain` verdict.

    Composes, in order: `evaluate_forecaster` (candidate) -> `compute_calibration` ->
    `diebold_mariano` vs the naive baseline (always) -> if `comparison` is given, a second,
    independent `evaluate_forecaster` run for `comparison` over the same `con`/`symbols`/
    `horizon`/kwargs, feeding its own `oos_predicted` into a second `diebold_mariano` call ->
    `score_verdict`. `diebold_mariano`'s HLN small-sample `ValueError` (too few OOS points for
    `horizon`) is caught per comparison and translated into an `n=0` sentinel row-set rather than
    propagating, so this function never crashes on that boundary -- it abstains instead.
    """
    evaluation = evaluate_forecaster(
        con=con,
        forecaster=candidate,
        symbols=symbols,
        horizon=horizon,
        **evaluate_forecaster_kwargs,  # type: ignore[arg-type]
    )
    calibration = compute_calibration(evaluation)

    try:
        dm_vs_naive = diebold_mariano(evaluation, alpha=alpha)
    except ValueError:
        dm_vs_naive = _insufficient_history_rows("naive_last_value")

    dm_vs_comparison: tuple[DieboldMarianoResult, ...] | None = None
    if comparison is not None:
        comparison_evaluation = evaluate_forecaster(
            con=con,
            forecaster=comparison,
            symbols=symbols,
            horizon=horizon,
            **evaluate_forecaster_kwargs,  # type: ignore[arg-type]
        )
        try:
            dm_vs_comparison = diebold_mariano(
                evaluation,
                comparison_predicted=comparison_evaluation.oos_predicted,
                comparison_name=comparison.name,
                alpha=alpha,
            )
        except ValueError:
            dm_vs_comparison = _insufficient_history_rows(comparison.name)

    return score_verdict(
        evaluation=evaluation,
        calibration=calibration,
        dm_vs_naive=dm_vs_naive,
        dm_vs_comparison=dm_vs_comparison,
        alpha=alpha,
        min_calibration_points=min_calibration_points,
    )


__all__ = ["run_gate"]
