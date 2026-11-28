"""`Forecaster`-protocol-conforming TimesFM 2.5 zero-shot adapter; see
``docs/crypto/gate/TIMESFM.md``.

Pinned to the Apache-2.0 ``google/timesfm-2.5-200m-pytorch`` checkpoint only -- never the
non-commercial 3.0 weights. The pin/reject check in `__init__` runs before any import, so
constructing a rejected instance (or even a correctly-pinned one) never touches `torch`/`timesfm`;
those are imported lazily, inside `forecast()`, on first call only, guarded by
`TimesFMNotInstalledError` naming the optional install extra. This keeps the base install/CI light
(AC 8) while still satisfying the `Forecaster` protocol every other forecaster in this package
conforms to.
"""

from __future__ import annotations

import logging
from typing import Any

from mizan.signal.contract import SignalProvenance

logger = logging.getLogger(__name__)

_PINNED_MODEL_ID = "google/timesfm-2.5-200m-pytorch"

#: Fixed compile-time context ceiling. `google/timesfm-2.5-200m-pytorch`'s documented supported
#: maximum context is 16384 (a multiple of the patch size 32), but compiling at that ceiling fails
#: for every real run here: with the horizon rounded up to 128, 16384 + 128 > 16384 raises
#: `ValueError` on the pinned checkpoint. 1024 is a deliberate, runtime-motivated ceiling instead:
#: measured two-call timings were 0.67s at 512, 0.81s at 1024, 1.42s at 2048, 2.23s at 4096, and a
#: 365-bar forecast differed by about 0.00002 percent across ceilings 365-4096 (not bit-for-bit
#: identical, but practically unchanged) -- so 1024 (~2.8 years of daily bars) is chosen for
#: runtime rather than correctness. Longer contexts are truncated to the most recent 1024 points,
#: with an explicit logged warning (never silent) -- see docs/crypto/gate/TIMESFM.md.
_MAX_CONTEXT_CEILING = 1024


class TimesFMPinnedModelError(ValueError):
    """Raised when a model id other than the pinned Apache-2.0 checkpoint is requested."""


class TimesFMNotInstalledError(RuntimeError):
    """Raised by `forecast()` when `torch`/`timesfm` are not importable; names the install extra."""


class TimesFM25Forecaster:
    """Zero-shot `Forecaster` wrapping `timesfm.TimesFM_2p5_200M_torch`. `seed` is accepted for
    interface symmetry with `StubForecaster` but is otherwise unused: the pinned checkpoint's
    zero-shot point forecast is a deterministic function of its fixed weights and the given
    context/horizon, with no sampling step exposed by the `forecast()` call this adapter makes --
    see `docs/crypto/gate/TIMESFM.md` for the full statement of what `seed` does and does not
    control."""

    def __init__(self, *, model_id: str = _PINNED_MODEL_ID, seed: int | None = None) -> None:
        if model_id != _PINNED_MODEL_ID:
            raise TimesFMPinnedModelError(
                f"model_id={model_id!r} is not the pinned checkpoint {_PINNED_MODEL_ID!r} "
                "(TimesFM 3.0 weights are non-commercial and are never used here)"
            )
        self._model_id = model_id
        self._seed = seed
        self._model: Any | None = None
        self._compiled_horizon: int | None = None

    @property
    def name(self) -> str:
        return "timesfm_2_5_zero_shot"

    @property
    def provenance(self) -> SignalProvenance:
        return SignalProvenance(
            source=self._model_id,
            licence="Apache-2.0",
            data_provenance="zero-shot:timesfm-2.5",
        )

    def _load_model(self) -> Any:
        if self._model is not None:
            return self._model
        try:
            import timesfm
        except ImportError as exc:
            raise TimesFMNotInstalledError(
                "install the 'timesfm' extra: pip install 'mizan[timesfm]'"
            ) from exc
        self._model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(self._model_id)
        return self._model

    def forecast(self, *, context: tuple[float, ...], horizon: int) -> tuple[float, ...]:
        if not context:
            raise ValueError("context must be non-empty")
        model = self._load_model()
        if len(context) > _MAX_CONTEXT_CEILING:
            logger.warning(
                "context length %d exceeds the fixed ceiling %d; using the most recent %d points",
                len(context), _MAX_CONTEXT_CEILING, _MAX_CONTEXT_CEILING,
            )
            context = context[-_MAX_CONTEXT_CEILING:]
        if self._compiled_horizon != horizon:
            import timesfm

            model.compile(
                timesfm.ForecastConfig(
                    max_context=_MAX_CONTEXT_CEILING,
                    max_horizon=horizon,
                    normalize_inputs=True,
                    use_continuous_quantile_head=True,
                    force_flip_invariance=True,
                    infer_is_positive=True,
                    fix_quantile_crossing=True,
                )
            )
            self._compiled_horizon = horizon
        point_forecast, _quantile_forecast = model.forecast(
            horizon=horizon, inputs=[list(context)]
        )
        return tuple(float(value) for value in point_forecast[0])


__all__ = [
    "TimesFM25Forecaster",
    "TimesFMNotInstalledError",
    "TimesFMPinnedModelError",
]
