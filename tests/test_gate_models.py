from __future__ import annotations

import pytest
from pydantic import ValidationError

from mizan.signal.contract import SignalProvenance
from mizan.signal.gate_models import ForecastErrorRow, ForecastEvaluation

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
