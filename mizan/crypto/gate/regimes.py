"""Causal market-regime labelling; see ``docs/crypto/gate/ENGINE.md``.

Each label is computed from ``closes[: i + 1]`` only, so appending future candles never changes
a past label — the per-regime error rows stay leakage-safe.
"""

from __future__ import annotations

import math

import numpy as np


def label_regime_at(closes: tuple[float, ...], i: int, *, window: int = 14) -> str:
    """Label `closes[i]` as `"{trend}:{vol_bucket}"` using only `closes[: i + 1]`.

    `trend` is `"up"` if `closes[i] >= closes[i - window]` else `"down"`. `vol_bucket` is
    `"highvol"` if the population stdev of the last `window` log returns ending at `i` exceeds
    the causal median of that same trailing-vol statistic computed at every origin in
    `window..i`, else `"lowvol"` (degenerate/zero vol also maps to `"lowvol"`).
    """
    if i < window:
        raise ValueError(f"i={i} must be >= window={window}")

    trend = "up" if closes[i] >= closes[i - window] else "down"

    def _trailing_vol(origin: int) -> float:
        log_returns = [
            math.log(closes[j] / closes[j - 1]) for j in range(origin - window + 1, origin + 1)
        ]
        return float(np.std(log_returns, ddof=0))

    current_vol = _trailing_vol(i)
    trailing_vols = [_trailing_vol(origin) for origin in range(window, i + 1)]
    median_vol = float(np.median(trailing_vols))

    vol_bucket = "highvol" if current_vol > 0.0 and current_vol > median_vol else "lowvol"

    return f"{trend}:{vol_bucket}"
