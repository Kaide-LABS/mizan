"""Computes a frozen pass/fail/abstain verdict from measured evidence; see
``docs/crypto/gate/SCORING.md``.

Pure stdlib + Pydantic -- no `numpy`/`scipy`/`timesfm`/`torch` import here. The one numeric
computation this module needs (the calibration chi-square goodness-of-fit check) is routed
through `mizan.crypto.gate.diebold_mariano.chi_square_goodness_of_fit` rather than importing
`scipy` directly, so the frozen `mizan/signal/` purity guard stays mechanically checkable.
"""

from __future__ import annotations

from typing import Literal

from mizan.crypto.gate.diebold_mariano import chi_square_goodness_of_fit
from mizan.signal.gate_models import (
    CalibrationEvidence,
    ComputedGateVerdict,
    DieboldMarianoResult,
    ForecastEvaluation,
    GateReason,
)


class GateBlockedError(ValueError):
    """Raised by `require_passing_measured_gate` when a verdict is not a plain pass."""


def _combined_row(rows: tuple[DieboldMarianoResult, ...]) -> DieboldMarianoResult:
    for row in rows:
        if row.scope == "combined":
            return row
    raise ValueError("dm rows have no combined row")


def score_verdict(
    *,
    evaluation: ForecastEvaluation,
    calibration: CalibrationEvidence,
    dm_vs_naive: tuple[DieboldMarianoResult, ...],
    dm_vs_comparison: tuple[DieboldMarianoResult, ...] | None = None,
    alpha: float = 0.05,
    min_calibration_points: int = 50,
) -> ComputedGateVerdict:
    """Compute a `pass`/`fail`/`abstain` verdict from the given evidence. No parameter of this
    signature is a `bool` or an `outcome`-shaped literal -- the decision is derived solely from
    the evidence objects' own numeric fields."""
    reasons: list[GateReason] = []

    if calibration.n_total < min_calibration_points:
        reasons.append(
            GateReason(
                code="INSUFFICIENT_CALIBRATION_HISTORY",
                message=(
                    f"calibration.n_total={calibration.n_total} is below "
                    f"min_calibration_points={min_calibration_points}"
                ),
            )
        )
    if any(row.n == 0 for row in dm_vs_naive):
        reasons.append(
            GateReason(
                code="INSUFFICIENT_DM_HISTORY",
                message="at least one dm_vs_naive row has n == 0",
            )
        )

    if reasons:
        return ComputedGateVerdict(
            outcome="abstain",
            reasons=tuple(reasons),
            evaluation=evaluation,
            calibration=calibration,
            dm_vs_naive=dm_vs_naive,
            dm_vs_comparison=dm_vs_comparison,
        )

    combined_naive = _combined_row(dm_vs_naive)
    if combined_naive.p_value >= alpha:
        reasons.append(
            GateReason(
                code="DM_NOT_SIGNIFICANT_VS_NAIVE",
                message=(
                    f"combined dm_vs_naive p_value={combined_naive.p_value} >= alpha={alpha}"
                ),
            )
        )

    if dm_vs_comparison is not None:
        combined_comparison = _combined_row(dm_vs_comparison)
        if combined_comparison.p_value >= alpha:
            reasons.append(
                GateReason(
                    code="DM_NOT_SIGNIFICANT_VS_COMPARISON",
                    message=(
                        f"combined dm_vs_comparison p_value={combined_comparison.p_value} "
                        f">= alpha={alpha}"
                    ),
                )
            )

    expected = calibration.n_total / calibration.n_bins
    observed_counts = [float(b.count) for b in calibration.reliability_bins]
    expected_counts = [expected] * calibration.n_bins
    calibration_p = chi_square_goodness_of_fit(observed_counts, expected_counts)
    if calibration_p < alpha:
        reasons.append(
            GateReason(
                code="CALIBRATION_REJECTS_UNIFORMITY",
                message=f"calibration chi-square p_value={calibration_p} < alpha={alpha}",
            )
        )

    outcome: Literal["fail", "pass"] = "fail" if reasons else "pass"
    return ComputedGateVerdict(
        outcome=outcome,
        reasons=tuple(reasons),
        evaluation=evaluation,
        calibration=calibration,
        dm_vs_naive=dm_vs_naive,
        dm_vs_comparison=dm_vs_comparison,
    )


def require_passing_measured_gate(verdict: ComputedGateVerdict) -> None:
    """Raise `GateBlockedError` listing every reason when `verdict.outcome != "pass"`."""
    if verdict.outcome != "pass":
        raise GateBlockedError(", ".join(reason.message for reason in verdict.reasons))


__all__ = ["GateBlockedError", "require_passing_measured_gate", "score_verdict"]
