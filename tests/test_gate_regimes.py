from __future__ import annotations

from mizan.crypto.gate.candles import synthetic_candles
from mizan.crypto.gate.regimes import label_regime_at

_BARS = synthetic_candles(symbol="BTC-USD", periods=80, seed=11)
_CLOSES = tuple(bar.close for bar in _BARS)

_VOCAB = {"up:highvol", "up:lowvol", "down:highvol", "down:lowvol"}


def test_label_regime_at_is_causal() -> None:
    i = 40
    past = _CLOSES[: i + 1]
    future = _CLOSES[i + 1 :]
    assert label_regime_at(past + future, i) == label_regime_at(past, i)


def test_label_regime_at_is_deterministic() -> None:
    assert label_regime_at(_CLOSES, 50) == label_regime_at(_CLOSES, 50)


def test_labels_come_from_fixed_vocabulary() -> None:
    for i in range(14, len(_CLOSES)):
        assert label_regime_at(_CLOSES, i) in _VOCAB


def test_requires_i_at_least_window() -> None:
    import pytest

    with pytest.raises(ValueError, match="window"):
        label_regime_at(_CLOSES, 5, window=14)
