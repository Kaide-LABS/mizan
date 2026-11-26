from __future__ import annotations

import pytest
from pydantic import ValidationError

from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import (
    CalibrationEvidence,
    ForecastErrorRow,
    ForecastEvaluation,
    PITBin,
    ReliabilityBin,
)

PROVENANCE = SignalProvenance(
    source="mizan-internal", licence="Apache-2.0", data_provenance="derived:candle-close"
)
AGGREGATE_ROW = ForecastErrorRow(
    scope="aggregate", key="ALL", n=1, mae=0.1, rmse=0.1, mean_error=0.0
)


def _evaluation(**overrides: object) -> ForecastEvaluation:
    kwargs: dict[str, object] = {
        "forecaster_name": "stub",
        "provenance": PROVENANCE,
        "horizon": 1,
        "embargo": 1,
        "n_folds": 5,
        "per_token_rows": (AGGREGATE_ROW,),
        "per_regime_rows": (AGGREGATE_ROW,),
        "aggregate_row": AGGREGATE_ROW,
        "oos_symbols": ("BTC",),
        "oos_realised": (1.0,),
        "oos_predicted": (1.0,),
        "oos_baseline_predicted": (1.0,),
        "oos_regime": ("up:lowvol",),
    }
    kwargs.update(overrides)
    return ForecastEvaluation(**kwargs)  # type: ignore[arg-type]


def test_forecast_error_row_is_frozen() -> None:
    row = AGGREGATE_ROW
    with pytest.raises(ValidationError):
        row.n = 2


def test_forecast_evaluation_is_frozen() -> None:
    evaluation = _evaluation()
    with pytest.raises(ValidationError):
        evaluation.horizon = 2


def test_forecast_evaluation_rejects_missing_provenance() -> None:
    kwargs = _evaluation().model_dump()
    kwargs.pop("provenance")
    with pytest.raises(ValidationError):
        ForecastEvaluation(**kwargs)


def test_forecast_evaluation_rejects_extra_key() -> None:
    kwargs = _evaluation().model_dump()
    kwargs["unexpected_key"] = "nope"
    with pytest.raises(ValidationError):
        ForecastEvaluation(**kwargs)


def _calibration_evidence() -> CalibrationEvidence:
    return CalibrationEvidence(
        n_bins=2,
        min_history=10,
        n_total=2,
        n_skipped_warmup=0,
        pit_curve=(
            PITBin(nominal_cumulative=0.5, observed_cumulative=0.5, n=2),
            PITBin(nominal_cumulative=1.0, observed_cumulative=1.0, n=2),
        ),
        reliability_bins=(
            ReliabilityBin(bin_lower=0.0, bin_upper=0.5, count=1),
            ReliabilityBin(bin_lower=0.5, bin_upper=1.0, count=1),
        ),
    )


def test_pit_bin_is_frozen() -> None:
    bin_ = PITBin(nominal_cumulative=0.5, observed_cumulative=0.5, n=1)
    with pytest.raises(ValidationError):
        bin_.n = 2


def test_reliability_bin_is_frozen() -> None:
    bin_ = ReliabilityBin(bin_lower=0.0, bin_upper=0.5, count=1)
    with pytest.raises(ValidationError):
        bin_.count = 2


def test_calibration_evidence_is_frozen() -> None:
    evidence = _calibration_evidence()
    with pytest.raises(ValidationError):
        evidence.n_total = 99


def test_calibration_evidence_rejects_extra_key() -> None:
    kwargs = _calibration_evidence().model_dump()
    kwargs["unexpected_key"] = "nope"
    with pytest.raises(ValidationError):
        CalibrationEvidence(**kwargs)
