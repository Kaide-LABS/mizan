"""Pure-Pydantic evidence/row types for the measured validation gate.

Implements the Phase 1 portion of the validation-gate rebuild: ``docs/crypto/gate/ENGINE.md``.

This module must never import ``numpy``/``timesfm``/``torch`` (the frozen scope guard
``tests/test_phase1_scope.py::test_signal_package_has_no_network_or_forecasting_implementation``
forbids it) — the heavy numeric engine that produces these rows lives in
``mizan/crypto/gate/``, which converts every numpy result to a builtin ``float``/``int``/``str``
before constructing these frozen models.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from mizan.core.base import MizanBaseModel
from mizan.signal.contract import SignalProvenance


class ForecastErrorRow(MizanBaseModel):
    """One out-of-sample error record, scoped to a single token, regime, or the aggregate."""

    scope: Literal["token", "regime", "aggregate"]
    key: str = Field(min_length=1)
    n: int = Field(ge=0)
    mae: float = Field(ge=0.0)
    rmse: float = Field(ge=0.0)
    mean_error: float


class ForecastEvaluation(MizanBaseModel):
    """Frozen evidence produced by running a `Forecaster` through the walk-forward backbone."""

    forecaster_name: str = Field(min_length=1)
    provenance: SignalProvenance
    horizon: int = Field(ge=1)
    embargo: int = Field(ge=0)
    n_folds: int = Field(ge=1)
    per_token_rows: tuple[ForecastErrorRow, ...]
    per_regime_rows: tuple[ForecastErrorRow, ...]
    aggregate_row: ForecastErrorRow
    oos_symbols: tuple[str, ...]
    oos_realised: tuple[float, ...]
    oos_predicted: tuple[float, ...]
    oos_baseline_predicted: tuple[float, ...]
    oos_regime: tuple[str, ...]
