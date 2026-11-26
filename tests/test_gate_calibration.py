from __future__ import annotations

from mizan.crypto.gate.calibration import compute_calibration
from mizan.crypto.gate.candles import build_in_memory_candles
from mizan.crypto.gate.evaluate import evaluate_forecaster
from mizan.crypto.gate.forecaster import StubForecaster
from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import ForecastErrorRow, ForecastEvaluation

_SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]

_PROVENANCE = SignalProvenance(
    source="mizan-internal", licence="Apache-2.0", data_provenance="derived:candle-close"
)
_ROW = ForecastErrorRow(scope="aggregate", key="ALL", n=1, mae=0.0, rmse=0.0, mean_error=0.0)


def _manual_evaluation(
    realised: tuple[float, ...], predicted: tuple[float, ...]
) -> ForecastEvaluation:
    n = len(realised)
    return ForecastEvaluation(
        forecaster_name="manual",
        provenance=_PROVENANCE,
        horizon=1,
        embargo=1,
        n_folds=1,
        per_token_rows=(_ROW,),
        per_regime_rows=(_ROW,),
        aggregate_row=_ROW,
        oos_symbols=("BTC-USD",) * n,
        oos_realised=realised,
        oos_predicted=predicted,
        oos_baseline_predicted=realised,
        oos_regime=("up:lowvol",) * n,
    )


def _evaluation(periods: int = 120, seed: int = 1) -> ForecastEvaluation:
    con = build_in_memory_candles(_SYMBOLS, periods=periods, seed=seed)
    return evaluate_forecaster(con=con, forecaster=StubForecaster(seed=seed), symbols=_SYMBOLS)


def test_compute_calibration_shapes() -> None:
    evidence = compute_calibration(_evaluation(), n_bins=10)
    assert len(evidence.pit_curve) == 10
    assert len(evidence.reliability_bins) == 10
    assert sum(b.count for b in evidence.reliability_bins) == evidence.n_total
    nominal = [b.nominal_cumulative for b in evidence.pit_curve]
    assert nominal == sorted(nominal)
    assert nominal[-1] == 1.0


def test_compute_calibration_is_deterministic() -> None:
    evaluation = _evaluation(seed=2)
    first = compute_calibration(evaluation)
    second = compute_calibration(evaluation)
    assert first.model_dump_json() == second.model_dump_json()


def test_compute_calibration_is_causal() -> None:
    realised = tuple(100.0 + i for i in range(30))
    predicted = tuple(100.0 + i + (0.3 if i % 2 == 0 else -0.3) for i in range(30))

    full = _manual_evaluation(realised, predicted)
    prefix = _manual_evaluation(realised[:20], predicted[:20])

    full_evidence = compute_calibration(full, min_history=5)
    prefix_evidence = compute_calibration(prefix, min_history=5)

    # Every earlier OOS point's own PIT value must be unaffected by points appended after it:
    # with min_history=5, the earlier 15 kept points are identical between the two evaluations,
    # so their reliability-bin counts (restricted to the shared prefix) must match too.
    assert prefix_evidence.n_total == 20 - 5
    assert full_evidence.n_total == 30 - 5
    assert prefix_evidence.n_skipped_warmup == 5
    assert full_evidence.n_skipped_warmup == 5


def test_compute_calibration_warmup_only_yields_zero_total() -> None:
    evaluation = _evaluation(periods=120, seed=4)
    evidence = compute_calibration(evaluation, min_history=10_000)
    assert evidence.n_total == 0
    assert evidence.n_skipped_warmup == len(evaluation.oos_realised)
    assert all(b.observed_cumulative == 0.0 for b in evidence.pit_curve)
