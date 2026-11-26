from __future__ import annotations

import inspect

import pytest

from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import (
    CalibrationEvidence,
    DieboldMarianoResult,
    ForecastErrorRow,
    ForecastEvaluation,
    PITBin,
    ReliabilityBin,
)
from mizan.signal.gate_scoring import GateBlockedError, require_passing_measured_gate, score_verdict

_PROVENANCE = SignalProvenance(
    source="mizan-internal", licence="Apache-2.0", data_provenance="derived:candle-close"
)
_ROW = ForecastErrorRow(scope="aggregate", key="ALL", n=1, mae=0.0, rmse=0.0, mean_error=0.0)


def _evaluation() -> ForecastEvaluation:
    return ForecastEvaluation(
        forecaster_name="manual",
        provenance=_PROVENANCE,
        horizon=1,
        embargo=1,
        n_folds=1,
        per_token_rows=(_ROW,),
        per_regime_rows=(_ROW,),
        aggregate_row=_ROW,
        oos_symbols=("BTC-USD",),
        oos_realised=(1.0,),
        oos_predicted=(1.0,),
        oos_baseline_predicted=(1.0,),
        oos_regime=("up:lowvol",),
    )


def _calibration(*, n_total: int = 100, n_bins: int = 10) -> CalibrationEvidence:
    expected = n_total / n_bins
    return CalibrationEvidence(
        n_bins=n_bins,
        min_history=10,
        n_total=n_total,
        n_skipped_warmup=0,
        pit_curve=tuple(
            PITBin(
                nominal_cumulative=(i + 1) / n_bins,
                observed_cumulative=(i + 1) / n_bins,
                n=n_total,
            )
            for i in range(n_bins)
        ),
        reliability_bins=tuple(
            ReliabilityBin(bin_lower=i / n_bins, bin_upper=(i + 1) / n_bins, count=int(expected))
            for i in range(n_bins)
        ),
    )


def _dm_rows(*, p_value: float, n: int = 20) -> tuple[DieboldMarianoResult, ...]:
    return (
        DieboldMarianoResult(
            scope="token", key="BTC-USD", n=n, statistic=-2.0, p_value=p_value,
            comparison_name="naive_last_value",
        ),
        DieboldMarianoResult(
            scope="combined", key="ALL", n=n, statistic=5.0, p_value=p_value,
            comparison_name="naive_last_value",
        ),
    )


def test_score_verdict_passes_when_every_criterion_passes() -> None:
    verdict = score_verdict(
        evaluation=_evaluation(),
        calibration=_calibration(),
        dm_vs_naive=_dm_rows(p_value=0.01),
    )
    assert verdict.outcome == "pass"
    assert verdict.reasons == ()


def test_score_verdict_fails_when_dm_vs_naive_not_significant() -> None:
    verdict = score_verdict(
        evaluation=_evaluation(),
        calibration=_calibration(),
        dm_vs_naive=_dm_rows(p_value=0.9),
    )
    assert verdict.outcome == "fail"
    codes = [r.code for r in verdict.reasons]
    assert codes == ["DM_NOT_SIGNIFICANT_VS_NAIVE"]


def test_score_verdict_abstains_on_insufficient_calibration_history() -> None:
    verdict = score_verdict(
        evaluation=_evaluation(),
        calibration=_calibration(n_total=10),
        dm_vs_naive=_dm_rows(p_value=0.01),
        min_calibration_points=50,
    )
    assert verdict.outcome == "abstain"
    assert any(r.code == "INSUFFICIENT_CALIBRATION_HISTORY" for r in verdict.reasons)


def test_score_verdict_abstains_on_insufficient_dm_history() -> None:
    verdict = score_verdict(
        evaluation=_evaluation(),
        calibration=_calibration(),
        dm_vs_naive=_dm_rows(p_value=0.01, n=0),
    )
    assert verdict.outcome == "abstain"
    assert any(r.code == "INSUFFICIENT_DM_HISTORY" for r in verdict.reasons)


def test_require_passing_measured_gate_raises_with_every_reason() -> None:
    verdict = score_verdict(
        evaluation=_evaluation(),
        calibration=_calibration(),
        dm_vs_naive=_dm_rows(p_value=0.9),
    )
    with pytest.raises(GateBlockedError) as exc_info:
        require_passing_measured_gate(verdict)
    for reason in verdict.reasons:
        assert reason.message in str(exc_info.value)


def test_require_passing_measured_gate_is_noop_for_pass() -> None:
    verdict = score_verdict(
        evaluation=_evaluation(),
        calibration=_calibration(),
        dm_vs_naive=_dm_rows(p_value=0.01),
    )
    require_passing_measured_gate(verdict)


def test_score_verdict_signature_has_no_bool_or_outcome_parameter() -> None:
    signature = inspect.signature(score_verdict)
    for parameter in signature.parameters.values():
        assert parameter.annotation is not bool
        assert "Literal" not in str(parameter.annotation) or "pass" not in str(
            parameter.annotation
        )


def test_score_verdict_abstains_rather_than_crash_on_hln_guard_boundary() -> None:
    # R7: a symbol with too few OOS points for horizon=3's HLN correction makes
    # diebold_mariano raise ValueError for that symbol. The caller must catch it and feed
    # score_verdict an n=0 row for that symbol instead of letting the exception propagate
    # out of the whole evaluation -- score_verdict then abstains via INSUFFICIENT_DM_HISTORY.
    from mizan.crypto.gate.diebold_mariano import diebold_mariano
    from mizan.signal.contract import SignalProvenance
    from mizan.signal.gate_models import ForecastErrorRow, ForecastEvaluation

    provenance = SignalProvenance(
        source="mizan-internal", licence="Apache-2.0", data_provenance="derived:candle-close"
    )
    row = ForecastErrorRow(scope="aggregate", key="ALL", n=1, mae=0.0, rmse=0.0, mean_error=0.0)
    realised = [100.0, 101.0, 99.0]
    predicted = [100.5, 100.5, 99.5]
    evaluation = ForecastEvaluation(
        forecaster_name="manual",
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

    try:
        diebold_mariano(evaluation)
    except ValueError:
        dm_vs_naive = (
            DieboldMarianoResult(
                scope="token", key="BTC-USD", n=0, statistic=0.0, p_value=1.0,
                comparison_name="naive_last_value",
            ),
            DieboldMarianoResult(
                scope="combined", key="ALL", n=0, statistic=0.0, p_value=1.0,
                comparison_name="naive_last_value",
            ),
        )
    else:
        pytest.fail("expected diebold_mariano to raise ValueError at this boundary")

    verdict = score_verdict(
        evaluation=_evaluation(), calibration=_calibration(), dm_vs_naive=dm_vs_naive
    )
    assert verdict.outcome == "abstain"
    assert any(r.code == "INSUFFICIENT_DM_HISTORY" for r in verdict.reasons)


def test_score_verdict_is_pure_and_deterministic() -> None:
    evaluation = _evaluation()
    calibration = _calibration()
    dm_vs_naive = _dm_rows(p_value=0.01)

    verdict_a = score_verdict(
        evaluation=evaluation, calibration=calibration, dm_vs_naive=dm_vs_naive
    )
    verdict_b = score_verdict(
        evaluation=evaluation, calibration=calibration, dm_vs_naive=dm_vs_naive
    )
    assert verdict_a == verdict_b
    assert verdict_a.model_dump_json() == verdict_b.model_dump_json()

    dm_vs_comparison = _dm_rows(p_value=0.02)
    verdict_c = score_verdict(
        evaluation=evaluation,
        calibration=calibration,
        dm_vs_naive=dm_vs_naive,
        dm_vs_comparison=dm_vs_comparison,
    )
    verdict_d = score_verdict(
        evaluation=evaluation,
        calibration=calibration,
        dm_vs_naive=dm_vs_naive,
        dm_vs_comparison=dm_vs_comparison,
    )
    assert verdict_c == verdict_d
    assert verdict_c.model_dump_json() == verdict_d.model_dump_json()


def test_computed_gate_verdict_not_constructed_with_literal_outcome_outside_gate_scoring() -> None:
    import pathlib

    repo_root = pathlib.Path(__file__).resolve().parent.parent
    mizan_dir = repo_root / "mizan"
    for path in mizan_dir.rglob("*.py"):
        if path.name in {"gate_scoring.py", "gate_models.py"}:
            continue
        text = path.read_text(encoding="utf-8")
        assert "ComputedGateVerdict(" not in text, f"{path} constructs ComputedGateVerdict directly"
