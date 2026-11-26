from __future__ import annotations

import pytest

from mizan.crypto.gate.forecaster import Forecaster, NaiveLastValueForecaster, StubForecaster


def test_stub_forecaster_is_deterministic_for_same_seed() -> None:
    a = StubForecaster(seed=7)
    b = StubForecaster(seed=7)
    context = (100.0, 101.0, 99.0, 102.0)
    assert a.forecast(context=context, horizon=5) == b.forecast(context=context, horizon=5)


def test_stub_forecaster_differs_for_different_seed() -> None:
    a = StubForecaster(seed=7)
    b = StubForecaster(seed=8)
    context = (100.0, 101.0, 99.0, 102.0)
    assert a.forecast(context=context, horizon=5) != b.forecast(context=context, horizon=5)


def test_naive_last_value_repeats_last_value() -> None:
    forecaster = NaiveLastValueForecaster()
    result = forecaster.forecast(context=(1.0, 2.0, 3.0), horizon=4)
    assert result == (3.0, 3.0, 3.0, 3.0)


def test_stub_forecaster_satisfies_forecaster_protocol() -> None:
    assert isinstance(StubForecaster(), Forecaster)
    assert isinstance(NaiveLastValueForecaster(), Forecaster)


def test_provenance_fields_are_non_empty() -> None:
    for forecaster in (StubForecaster(), NaiveLastValueForecaster()):
        provenance = forecaster.provenance
        assert provenance.source
        assert provenance.licence
        assert provenance.data_provenance


@pytest.mark.parametrize("forecaster", [StubForecaster(), NaiveLastValueForecaster()])
def test_empty_context_raises(forecaster: Forecaster) -> None:
    with pytest.raises(ValueError, match="context"):
        forecaster.forecast(context=(), horizon=1)
