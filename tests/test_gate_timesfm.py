from __future__ import annotations

import importlib.util
import subprocess
import sys

import pytest

from mizan.crypto.gate.forecaster import Forecaster
from mizan.crypto.gate.timesfm_forecaster import (
    TimesFM25Forecaster,
    TimesFMNotInstalledError,
    TimesFMPinnedModelError,
)

_TORCH_AND_TIMESFM_AVAILABLE = (
    importlib.util.find_spec("torch") is not None
    and importlib.util.find_spec("timesfm") is not None
)


def test_pinned_model_id_constructs_without_torch_or_timesfm_installed() -> None:
    forecaster = TimesFM25Forecaster()
    assert forecaster.name == "timesfm_2_5_zero_shot"


@pytest.mark.parametrize(
    "model_id",
    [
        "google/timesfm-3.0-200m-pytorch",
        "google/timesfm-3.0-500m-pytorch",
        "not-a-real-model",
    ],
)
def test_non_pinned_model_id_is_rejected_before_any_import(model_id: str) -> None:
    with pytest.raises(TimesFMPinnedModelError):
        TimesFM25Forecaster(model_id=model_id)


def test_construction_never_imports_torch_or_timesfm() -> None:
    # Run in a fresh interpreter: inside this pytest process another test may already have
    # imported torch (e.g. the real-TimesFM run_gate test), so sys.modules here proves nothing.
    script = (
        "import sys\n"
        "from mizan.crypto.gate.timesfm_forecaster import TimesFM25Forecaster\n"
        "assert 'torch' not in sys.modules and 'timesfm' not in sys.modules, 'imported at import'\n"
        "TimesFM25Forecaster()\n"
        "assert 'torch' not in sys.modules and 'timesfm' not in sys.modules, 'imported at build'\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_timesfm_forecaster_satisfies_forecaster_protocol() -> None:
    forecaster = TimesFM25Forecaster()
    assert isinstance(forecaster, Forecaster)


def test_provenance_carries_non_empty_source_licence_and_data_provenance() -> None:
    provenance = TimesFM25Forecaster().provenance
    assert provenance.source == "google/timesfm-2.5-200m-pytorch"
    assert provenance.licence == "Apache-2.0"
    assert provenance.data_provenance
    assert len(provenance.source) > 0
    assert len(provenance.licence) > 0


@pytest.mark.skipif(
    _TORCH_AND_TIMESFM_AVAILABLE,
    reason="torch/timesfm are importable here; the not-installed path does not apply",
)
def test_forecast_raises_not_installed_error_when_torch_or_timesfm_missing() -> None:
    forecaster = TimesFM25Forecaster()
    with pytest.raises(TimesFMNotInstalledError):
        forecaster.forecast(context=(100.0, 101.0, 99.0), horizon=1)


@pytest.mark.skipif(
    not _TORCH_AND_TIMESFM_AVAILABLE,
    reason="requires the optional 'timesfm' extra (torch + timesfm) to be installed",
)
def test_forecast_returns_plain_floats_of_the_requested_horizon() -> None:
    forecaster = TimesFM25Forecaster()
    horizon = 3
    result = forecaster.forecast(context=(100.0, 101.0, 99.0, 102.0, 98.0), horizon=horizon)
    assert isinstance(result, tuple)
    assert len(result) == horizon
    for value in result:
        assert type(value) is float
        assert value == value  # not NaN
        assert value not in (float("inf"), float("-inf"))
