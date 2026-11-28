from __future__ import annotations

import importlib.util
import logging
import subprocess
import sys
import types
from typing import Any

import pytest

from mizan.crypto.gate.forecaster import Forecaster
from mizan.crypto.gate.timesfm_forecaster import (
    TimesFM25Forecaster,
    TimesFMNotInstalledError,
    TimesFMPinnedModelError,
)

_CEILING = 512


class _FakeForecastConfig:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs

    def __getattr__(self, name: str) -> Any:
        return self.kwargs[name]


class _FakeModel:
    def __init__(self) -> None:
        self.compiles: list[_FakeForecastConfig] = []
        self.forecast_input_lengths: list[int] = []

    def compile(self, cfg: _FakeForecastConfig) -> None:
        # Mirrors the pinned checkpoint: the horizon is rounded up to a multiple of 128, and
        # context plus horizon must fit the 16384 context limit.
        rounded_horizon = -(-cfg.max_horizon // 128) * 128
        if cfg.max_context + rounded_horizon > 16384:
            raise ValueError("Context + horizon must be less than the context limit.")
        self.compiles.append(cfg)

    def forecast(
        self, *, horizon: int, inputs: list[list[float]]
    ) -> tuple[list[list[float]], list[list[list[float]]]]:
        context = inputs[0]
        self.forecast_input_lengths.append(len(context))
        last = context[-1]
        return [[last] * horizon], [[[] for _ in range(horizon)]]


def _make_fake_timesfm_module(fake_model: _FakeModel) -> types.ModuleType:
    fake = types.ModuleType("timesfm")
    fake.ForecastConfig = _FakeForecastConfig  # type: ignore[attr-defined]

    class _FakeTimesFM25:
        @staticmethod
        def from_pretrained(model_id: str) -> _FakeModel:
            return fake_model

    fake.TimesFM_2p5_200M_torch = _FakeTimesFM25  # type: ignore[attr-defined]
    return fake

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


def test_forecast_is_order_independent_for_a_fixed_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_model = _FakeModel()
    monkeypatch.setitem(sys.modules, "timesfm", _make_fake_timesfm_module(fake_model))

    fixed_context = tuple(float(100 + i) for i in range(365))

    forecaster_a = TimesFM25Forecaster()
    forecaster_a.forecast(context=tuple(float(i) for i in range(32)), horizon=1)
    result_after_short_call = forecaster_a.forecast(context=fixed_context, horizon=1)

    forecaster_b = TimesFM25Forecaster()
    result_direct = forecaster_b.forecast(context=fixed_context, horizon=1)

    assert result_after_short_call == result_direct
    assert fake_model.forecast_input_lengths[-1] == 365


def test_forecaster_compiles_once_per_horizon_at_the_fixed_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_model = _FakeModel()
    monkeypatch.setitem(sys.modules, "timesfm", _make_fake_timesfm_module(fake_model))

    forecaster = TimesFM25Forecaster()
    forecaster.forecast(context=tuple(float(i) for i in range(10)), horizon=1)
    forecaster.forecast(context=tuple(float(i) for i in range(50)), horizon=1)
    forecaster.forecast(context=tuple(float(i) for i in range(365)), horizon=1)

    assert len(fake_model.compiles) == 1
    assert fake_model.compiles[0].kwargs["max_context"] == _CEILING

    forecaster.forecast(context=tuple(float(i) for i in range(10)), horizon=2)

    assert len(fake_model.compiles) == 2
    assert fake_model.compiles[1].kwargs["max_horizon"] == 2
    assert fake_model.compiles[1].kwargs["max_context"] == _CEILING


def test_over_ceiling_context_is_truncated_and_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    fake_model = _FakeModel()
    monkeypatch.setitem(sys.modules, "timesfm", _make_fake_timesfm_module(fake_model))
    forecaster = TimesFM25Forecaster()

    with caplog.at_level(logging.WARNING):
        forecaster.forecast(context=tuple(float(i) for i in range(_CEILING + 1)), horizon=1)

    assert any(
        str(_CEILING) in record.getMessage() and "exceeds" in record.getMessage()
        for record in caplog.records
    )
    assert fake_model.forecast_input_lengths[-1] == _CEILING


@pytest.mark.parametrize("length", [_CEILING - 1, _CEILING])
def test_at_or_under_ceiling_context_is_unchanged_and_not_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, length: int
) -> None:
    fake_model = _FakeModel()
    monkeypatch.setitem(sys.modules, "timesfm", _make_fake_timesfm_module(fake_model))
    forecaster = TimesFM25Forecaster()

    with caplog.at_level(logging.WARNING):
        forecaster.forecast(context=tuple(float(i) for i in range(length)), horizon=1)

    assert caplog.records == []
    assert fake_model.forecast_input_lengths[-1] == length


def test_a_ceiling_the_checkpoint_cannot_compile_is_caught_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_model = _FakeModel()
    monkeypatch.setitem(sys.modules, "timesfm", _make_fake_timesfm_module(fake_model))
    monkeypatch.setattr(
        "mizan.crypto.gate.timesfm_forecaster._MAX_CONTEXT_CEILING", 16384
    )

    with pytest.raises(ValueError, match="context limit"):
        TimesFM25Forecaster().forecast(context=(100.0, 101.0), horizon=1)
