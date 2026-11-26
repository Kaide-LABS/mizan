"""Segmented, HLN-corrected one-sided Diebold-Mariano test; see ``docs/crypto/gate/SCORING.md``.

Each symbol in an `evaluation.oos_symbols` is scored independently (R3 -- never one pooled HAC
run across the concatenation of every symbol's series), then the per-symbol p-values are combined
into one `scope="combined"` row via Fisher's method. The combination assumes each symbol's DM
statistic is independent of the others, which is optimistic for market-wide-correlated crypto
moves -- see ``docs/crypto/gate/SCORING.md`` for the documented caveat (red-team finding R5).
"""

from __future__ import annotations

import math
from statistics import mean, pvariance
from typing import TYPE_CHECKING

from scipy import stats

from mizan.signal.gate_models import DieboldMarianoResult

if TYPE_CHECKING:
    from mizan.signal.gate_models import ForecastEvaluation


def chi_square_goodness_of_fit(observed: list[float], expected: list[float]) -> float:
    """Return the p-value of a chi-square goodness-of-fit test. Thin `scipy.stats.chisquare`
    re-export so `mizan/signal/gate_scoring.py` never imports `scipy` directly."""
    result = stats.chisquare(f_obs=observed, f_exp=expected)
    return float(result.pvalue)


def _symbol_slices(
    evaluation: ForecastEvaluation,
) -> dict[str, tuple[list[float], list[float], list[float]]]:
    by_symbol: dict[str, tuple[list[float], list[float], list[float]]] = {}
    for symbol in sorted(set(evaluation.oos_symbols)):
        realised = []
        predicted = []
        baseline = []
        for sym, r, p, b in zip(
            evaluation.oos_symbols,
            evaluation.oos_realised,
            evaluation.oos_predicted,
            evaluation.oos_baseline_predicted,
            strict=True,
        ):
            if sym == symbol:
                realised.append(r)
                predicted.append(p)
                baseline.append(b)
        by_symbol[symbol] = (realised, predicted, baseline)
    return by_symbol


def _one_sided_dm(
    realised: list[float],
    candidate_predicted: list[float],
    comparison_predicted: list[float],
    *,
    horizon: int,
) -> tuple[float, float, int]:
    """Return (corrected_statistic, one_sided_p_value, n) for one symbol's series."""
    n = len(realised)
    candidate_loss = [
        ((candidate_predicted[k] - realised[k]) / realised[k]) ** 2 for k in range(n)
    ]
    comparison_loss = [
        ((comparison_predicted[k] - realised[k]) / realised[k]) ** 2 for k in range(n)
    ]
    d = [candidate_loss[k] - comparison_loss[k] for k in range(n)]
    d_bar = mean(d)

    gamma_0 = pvariance(d)
    long_run_var = gamma_0
    for lag in range(1, horizon):
        gamma_lag = (1.0 / n) * sum((d[k] - d_bar) * (d[k - lag] - d_bar) for k in range(lag, n))
        long_run_var += 2.0 * gamma_lag

    dm_stat = d_bar / math.sqrt(long_run_var / n)

    inner = (n + 1 - 2 * horizon + horizon * (horizon - 1) / n) / n
    if inner <= 0:
        raise ValueError(
            f"too few OOS points (n={n}) for horizon={horizon}'s HLN small-sample correction"
        )
    correction = math.sqrt(inner)
    corrected_stat = dm_stat * correction

    p_value = float(stats.t.cdf(corrected_stat, df=n - 1))
    return corrected_stat, p_value, n


def diebold_mariano(
    evaluation: ForecastEvaluation,
    *,
    comparison_predicted: tuple[float, ...] | None = None,
    comparison_name: str = "naive_last_value",
    alpha: float = 0.05,
) -> tuple[DieboldMarianoResult, ...]:
    """One-sided, HLN-corrected Diebold-Mariano test, segmented per symbol, against
    `comparison_predicted` (defaults to `evaluation.oos_baseline_predicted`), plus a `"combined"`
    row across symbols via Fisher's method. `alpha` is accepted for interface symmetry with
    `score_verdict` but is not itself consumed by this function's own computation."""
    del alpha
    comparison = (
        evaluation.oos_baseline_predicted if comparison_predicted is None else comparison_predicted
    )

    by_symbol_realised_predicted = _symbol_slices(evaluation)
    by_symbol_comparison: dict[str, list[float]] = {}
    for symbol in sorted(set(evaluation.oos_symbols)):
        slice_ = [
            comparison[i]
            for i, sym in enumerate(evaluation.oos_symbols)
            if sym == symbol
        ]
        by_symbol_comparison[symbol] = slice_

    results: list[DieboldMarianoResult] = []
    per_symbol_p: list[float] = []
    total_n = 0
    for symbol in sorted(by_symbol_realised_predicted):
        realised, predicted, _ = by_symbol_realised_predicted[symbol]
        comparison_slice = by_symbol_comparison[symbol]
        statistic, p_value, n = _one_sided_dm(
            realised, predicted, comparison_slice, horizon=evaluation.horizon
        )
        results.append(
            DieboldMarianoResult(
                scope="token",
                key=symbol,
                n=n,
                statistic=statistic,
                p_value=p_value,
                comparison_name=comparison_name,
            )
        )
        per_symbol_p.append(p_value)
        total_n += n

    k = len(per_symbol_p)
    # Fisher's method assumes each symbol's DM p-value is independent of the others; it is
    # anti-conservative (overstates significance) when symbols are correlated, as crypto
    # markets routinely are -- see docs/crypto/gate/SCORING.md's R5 section.
    chi_sq = -2.0 * sum(math.log(p) for p in per_symbol_p)
    combined_p = 1.0 - float(stats.chi2.cdf(chi_sq, df=2 * k))
    results.append(
        DieboldMarianoResult(
            scope="combined",
            key="ALL",
            n=total_n,
            statistic=chi_sq,
            p_value=min(1.0, max(0.0, combined_p)),
            comparison_name=comparison_name,
        )
    )

    return tuple(results)


__all__ = ["chi_square_goodness_of_fit", "diebold_mariano"]
