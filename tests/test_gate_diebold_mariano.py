from __future__ import annotations

import math
from statistics import mean, pvariance

import pytest
from scipy import stats

from mizan.crypto.gate.diebold_mariano import diebold_mariano
from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import ForecastErrorRow, ForecastEvaluation

_PROVENANCE = SignalProvenance(
    source="mizan-internal", licence="Apache-2.0", data_provenance="derived:candle-close"
)
_ROW = ForecastErrorRow(scope="aggregate", key="ALL", n=1, mae=0.0, rmse=0.0, mean_error=0.0)


def _manual_evaluation(
    *,
    symbols: list[str],
    realised: list[float],
    predicted: list[float],
    baseline_predicted: list[float],
    horizon: int = 1,
) -> ForecastEvaluation:
    n = len(symbols)
    return ForecastEvaluation(
        forecaster_name="manual",
        provenance=_PROVENANCE,
        horizon=horizon,
        embargo=horizon,
        n_folds=1,
        per_token_rows=(_ROW,),
        per_regime_rows=(_ROW,),
        aggregate_row=_ROW,
        oos_symbols=tuple(symbols),
        oos_realised=tuple(realised),
        oos_predicted=tuple(predicted),
        oos_baseline_predicted=tuple(baseline_predicted),
        oos_regime=("up:lowvol",) * n,
    )


def test_diebold_mariano_segments_per_symbol() -> None:
    realised = [100.0 + i for i in range(30)]
    predicted = [r + (0.5 if i % 2 == 0 else -0.5) for i, r in enumerate(realised)]
    baseline = realised[:]
    symbols = (["BTC-USD"] * 10) + (["ETH-USD"] * 10) + (["SOL-USD"] * 10)

    evaluation = _manual_evaluation(
        symbols=symbols, realised=realised, predicted=predicted, baseline_predicted=baseline
    )
    results = diebold_mariano(evaluation)

    token_rows = [r for r in results if r.scope == "token"]
    combined_rows = [r for r in results if r.scope == "combined"]
    assert {r.key for r in token_rows} == {"BTC-USD", "ETH-USD", "SOL-USD"}
    assert len(combined_rows) == 1
    assert combined_rows[0].key == "ALL"
    for row in token_rows:
        assert row.n == 10


def test_diebold_mariano_is_scale_invariant() -> None:
    realised = [100.0 + i for i in range(10)]
    predicted = [r + (0.4 if i % 2 == 0 else -0.4) for i, r in enumerate(realised)]
    baseline = realised[:]
    symbols = ["BTC-USD"] * 10

    eval_a = _manual_evaluation(
        symbols=symbols, realised=realised, predicted=predicted, baseline_predicted=baseline
    )
    factor = 100.0
    eval_b = _manual_evaluation(
        symbols=symbols,
        realised=[r * factor for r in realised],
        predicted=[p * factor for p in predicted],
        baseline_predicted=[b * factor for b in baseline],
    )

    result_a = diebold_mariano(eval_a)[0]
    result_b = diebold_mariano(eval_b)[0]
    assert result_a.statistic == pytest.approx(result_b.statistic)
    assert result_a.p_value == pytest.approx(result_b.p_value)


def test_diebold_mariano_horizon_one_matches_hand_computed_formula() -> None:
    realised = [100.0, 100.0, 100.0, 100.0, 100.0]
    predicted = [101.0, 99.0, 102.0, 98.0, 100.0]
    baseline = [100.0, 100.0, 100.0, 100.0, 100.0]
    symbols = ["BTC-USD"] * 5

    evaluation = _manual_evaluation(
        symbols=symbols, realised=realised, predicted=predicted, baseline_predicted=baseline
    )
    result = diebold_mariano(evaluation)[0]

    candidate_loss = [((p - r) / r) ** 2 for p, r in zip(predicted, realised, strict=True)]
    comparison_loss = [((b - r) / r) ** 2 for b, r in zip(baseline, realised, strict=True)]
    d = [c - b for c, b in zip(candidate_loss, comparison_loss, strict=True)]
    n = len(d)
    d_bar = mean(d)
    gamma_0 = pvariance(d)
    dm_stat = d_bar / math.sqrt(gamma_0 / n)
    correction = math.sqrt((n + 1 - 2 * 1 + 1 * 0 / n) / n)
    expected_stat = dm_stat * correction
    expected_p = float(stats.t.cdf(expected_stat, df=n - 1))

    assert result.statistic == pytest.approx(expected_stat)
    assert result.p_value == pytest.approx(expected_p)


def test_diebold_mariano_raises_on_too_few_points_for_horizon() -> None:
    realised = [100.0, 101.0, 99.0]
    predicted = [100.5, 100.5, 99.5]
    baseline = realised[:]
    symbols = ["BTC-USD"] * 3

    evaluation = _manual_evaluation(
        symbols=symbols,
        realised=realised,
        predicted=predicted,
        baseline_predicted=baseline,
        horizon=3,
    )
    with pytest.raises(ValueError, match="too few OOS points"):
        diebold_mariano(evaluation)


def test_diebold_mariano_combined_p_value_is_anticonservative_under_correlation() -> None:
    realised = [100.0] * 10
    predicted = [
        100.3, 99.7, 100.4, 99.6, 100.3, 99.7, 100.4, 99.6, 100.3, 99.7,
    ]
    baseline = [
        101.5, 98.5, 102.0, 98.0, 101.5, 98.5, 102.0, 98.0, 101.5, 98.5,
    ]
    single = _manual_evaluation(
        symbols=["BTC-USD"] * 10,
        realised=realised,
        predicted=predicted,
        baseline_predicted=baseline,
    )
    single_p = diebold_mariano(single)[0].p_value

    doubled = _manual_evaluation(
        symbols=(["BTC-USD"] * 10) + (["ETH-USD"] * 10),
        realised=realised + realised,
        predicted=predicted + predicted,
        baseline_predicted=baseline + baseline,
    )
    combined_rows = [r for r in diebold_mariano(doubled) if r.scope == "combined"]
    assert len(combined_rows) == 1
    combined_p = combined_rows[0].p_value

    # The second "symbol" is a byte-for-byte copy of the first -- one piece of evidence, not
    # two independent ones -- so Fisher's method overstates significance when it combines them.
    assert combined_p < single_p / 2


def test_diebold_mariano_is_deterministic() -> None:
    realised = [100.0 + i for i in range(12)]
    predicted = [r + (0.3 if i % 2 == 0 else -0.3) for i, r in enumerate(realised)]
    baseline = realised[:]
    symbols = ["BTC-USD"] * 12

    evaluation = _manual_evaluation(
        symbols=symbols, realised=realised, predicted=predicted, baseline_predicted=baseline
    )
    first = diebold_mariano(evaluation)
    second = diebold_mariano(evaluation)
    assert first == second
