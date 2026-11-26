"""`Forecaster` protocol, deterministic seeded stub, and naive last-value baseline.

See ``docs/crypto/gate/ENGINE.md``. `numpy.random.default_rng(seed)` is used exclusively — never
the global `np.random` state — so results are a closed-form function of `(seed, context, horizon)`
(AC 10).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np

from mizan.signal.contract import SignalProvenance


@runtime_checkable
class Forecaster(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def provenance(self) -> SignalProvenance: ...

    def forecast(self, *, context: tuple[float, ...], horizon: int) -> tuple[float, ...]: ...


class StubForecaster:
    """Deterministic seeded forecaster: a closed-form geometric-drift projection of the last
    observed value, where the drift is drawn once from a seeded RNG at construction time."""

    def __init__(self, *, seed: int = 0) -> None:
        self._seed = seed
        self._drift = float(np.random.default_rng(seed).normal(0, 0.001))

    @property
    def name(self) -> str:
        return "stub"

    @property
    def provenance(self) -> SignalProvenance:
        return SignalProvenance(
            source="mizan-internal",
            licence="Apache-2.0",
            data_provenance="derived:candle-close",
        )

    def forecast(self, *, context: tuple[float, ...], horizon: int) -> tuple[float, ...]:
        if not context:
            raise ValueError("context must be non-empty")
        last = context[-1]
        return tuple(last * (1.0 + self._drift) ** h for h in range(1, horizon + 1))


class NaiveLastValueForecaster:
    """Naive random-walk baseline: repeats the last observed value for the whole horizon."""

    @property
    def name(self) -> str:
        return "naive_last_value"

    @property
    def provenance(self) -> SignalProvenance:
        return SignalProvenance(
            source="mizan-internal",
            licence="Apache-2.0",
            data_provenance="derived:candle-close",
        )

    def forecast(self, *, context: tuple[float, ...], horizon: int) -> tuple[float, ...]:
        if not context:
            raise ValueError("context must be non-empty")
        return (context[-1],) * horizon
