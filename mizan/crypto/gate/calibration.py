"""PIT/reliability calibration measured against realised price; see
``docs/crypto/gate/SCORING.md``.

Takes only an already-computed `ForecastEvaluation` -- never a live `Forecaster` -- so it is
structurally impossible for this module to read any of a forecaster's own confidence-bound
machinery. Pure stdlib `math`; no `numpy`/`scipy` here.
"""

from __future__ import annotations

import math
from statistics import pstdev
from typing import TYPE_CHECKING

from mizan.signal.gate_models import CalibrationEvidence, PITBin, ReliabilityBin

if TYPE_CHECKING:
    from mizan.signal.gate_models import ForecastEvaluation


def _symbol_pit_values(
    evaluation: ForecastEvaluation, *, min_history: int
) -> tuple[list[float], int]:
    """Return (pooled pit values across every symbol, total skipped-for-warmup count)."""
    by_symbol: dict[str, list[tuple[float, float]]] = {}
    for symbol, realised, predicted in zip(
        evaluation.oos_symbols, evaluation.oos_realised, evaluation.oos_predicted, strict=True
    ):
        by_symbol.setdefault(symbol, []).append((realised, predicted))

    pooled_pit: list[float] = []
    n_skipped_warmup = 0

    for symbol in sorted(by_symbol):
        pct_errors = [
            (predicted - realised) / realised for realised, predicted in by_symbol[symbol]
        ]
        for k in range(len(pct_errors)):
            if k < min_history:
                n_skipped_warmup += 1
                continue
            sigma = pstdev(pct_errors[:k])
            if sigma == 0.0:
                n_skipped_warmup += 1
                continue
            z = pct_errors[k] / sigma
            pit = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
            pooled_pit.append(min(1.0, max(0.0, pit)))

    return pooled_pit, n_skipped_warmup


def compute_calibration(
    evaluation: ForecastEvaluation, *, min_history: int = 10, n_bins: int = 10
) -> CalibrationEvidence:
    """Build pooled PIT-curve and PIT-histogram evidence from `evaluation`'s realised/predicted
    OOS pairs, under a Gaussian predictive distribution centred at the point forecast with a
    causal, per-symbol, expanding scale estimated from strictly-earlier percentage errors."""
    pooled_pit, n_skipped_warmup = _symbol_pit_values(evaluation, min_history=min_history)
    n_total = len(pooled_pit)

    pit_curve = []
    for i in range(1, n_bins + 1):
        q = i / n_bins
        observed = (
            sum(1 for pit in pooled_pit if pit <= q) / n_total if n_total > 0 else 0.0
        )
        pit_curve.append(PITBin(nominal_cumulative=q, observed_cumulative=observed, n=n_total))

    reliability_bins = []
    for i in range(n_bins):
        lower = i / n_bins
        upper = (i + 1) / n_bins
        if i == n_bins - 1:
            count = sum(1 for pit in pooled_pit if lower <= pit <= upper)
        else:
            count = sum(1 for pit in pooled_pit if lower <= pit < upper)
        reliability_bins.append(ReliabilityBin(bin_lower=lower, bin_upper=upper, count=count))

    return CalibrationEvidence(
        n_bins=n_bins,
        min_history=min_history,
        n_total=n_total,
        n_skipped_warmup=n_skipped_warmup,
        pit_curve=tuple(pit_curve),
        reliability_bins=tuple(reliability_bins),
    )


__all__ = ["compute_calibration"]
