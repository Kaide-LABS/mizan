from __future__ import annotations

import importlib.util

import pytest

from mizan.crypto.gate.calibration import compute_calibration
from mizan.crypto.gate.candles import build_in_memory_candles
from mizan.crypto.gate.diebold_mariano import diebold_mariano
from mizan.crypto.gate.evaluate import evaluate_forecaster
from mizan.crypto.gate.forecaster import NaiveLastValueForecaster, StubForecaster
from mizan.crypto.gate.run_gate import run_gate
from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import ForecastErrorRow, ForecastEvaluation

_SYMBOLS = ["BTC-USD", "ETH-USD"]

_TORCH_AND_TIMESFM_AVAILABLE = (
    importlib.util.find_spec("torch") is not None
    and importlib.util.find_spec("timesfm") is not None
)


def test_run_gate_with_stub_candidate_matches_hand_wired_composition() -> None:
    con = build_in_memory_candles(_SYMBOLS, periods=150, seed=11)
    candidate = StubForecaster(seed=1)

    verdict = run_gate(con, candidate=candidate, symbols=_SYMBOLS, comparison=None)

    con_b = build_in_memory_candles(_SYMBOLS, periods=150, seed=11)
    evaluation = evaluate_forecaster(con=con_b, forecaster=StubForecaster(seed=1), symbols=_SYMBOLS)
    calibration = compute_calibration(evaluation)
    dm_vs_naive = diebold_mariano(evaluation)

    assert verdict.evaluation == evaluation
    assert verdict.calibration == calibration
    assert verdict.dm_vs_naive == dm_vs_naive
    assert verdict.dm_vs_comparison is None
    assert verdict.outcome in {"pass", "fail", "abstain"}


def test_run_gate_with_comparison_produces_non_none_dm_vs_comparison() -> None:
    con = build_in_memory_candles(_SYMBOLS, periods=150, seed=12)
    candidate = StubForecaster(seed=2)
    comparison = NaiveLastValueForecaster()

    verdict = run_gate(con, candidate=candidate, symbols=_SYMBOLS, comparison=comparison)

    assert verdict.dm_vs_comparison is not None
    assert len(verdict.dm_vs_comparison) > 0
    assert all(row.comparison_name == "naive_last_value" for row in verdict.dm_vs_comparison)


def test_run_gate_abstains_with_insufficient_dm_history_on_hln_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Too few OOS points for the configured horizon trips diebold_mariano's HLN guard
    # (Phase 2 R7); run_gate must catch it and abstain, never raise. The fixture reproduces the
    # exact boundary tests/test_gate_scoring.py's own HLN-guard test demonstrates by hand (n=3,
    # horizon=3), via monkeypatching evaluate_forecaster so run_gate's catch path is exercised
    # without depending on walk-forward split arithmetic landing on exactly 3 OOS points.
    provenance = SignalProvenance(
        source="mizan-internal", licence="Apache-2.0", data_provenance="derived:candle-close"
    )
    row = ForecastErrorRow(scope="aggregate", key="ALL", n=1, mae=0.0, rmse=0.0, mean_error=0.0)
    realised = [100.0, 101.0, 99.0]
    predicted = [100.5, 100.5, 99.5]
    boundary_evaluation = ForecastEvaluation(
        forecaster_name="stub",
        provenance=provenance,
        horizon=3,
        embargo=3,
        n_folds=1,
        per_token_rows=(row,),
        per_regime_rows=(row,),
        aggregate_row=row,
        oos_symbols=("BTC-USD",) * 3,
        oos_realised=tuple(realised),
        oos_predicted=tuple(predicted),
        oos_baseline_predicted=tuple(realised),
        oos_regime=("up:lowvol",) * 3,
    )

    monkeypatch.setattr(
        "mizan.crypto.gate.run_gate.evaluate_forecaster", lambda **_: boundary_evaluation
    )

    con = build_in_memory_candles(["BTC-USD"], periods=20, seed=13)
    candidate = StubForecaster(seed=3)

    verdict = run_gate(
        con, candidate=candidate, symbols=["BTC-USD"], comparison=None, horizon=3
    )

    assert verdict.outcome == "abstain"
    assert any(r.code == "INSUFFICIENT_DM_HISTORY" for r in verdict.reasons)


@pytest.mark.skipif(
    not _TORCH_AND_TIMESFM_AVAILABLE,
    reason="requires the optional 'timesfm' extra (torch + timesfm) to be installed",
)
def test_run_gate_with_real_timesfm_candidate_returns_well_formed_verdict() -> None:
    from mizan.crypto.gate.timesfm_forecaster import TimesFM25Forecaster

    con = build_in_memory_candles(_SYMBOLS, periods=150, seed=14)
    verdict = run_gate(con, candidate=TimesFM25Forecaster(), symbols=_SYMBOLS, comparison=None)

    assert verdict.outcome in {"pass", "fail", "abstain"}
    assert verdict.evaluation.forecaster_name == "timesfm_2_5_zero_shot"
