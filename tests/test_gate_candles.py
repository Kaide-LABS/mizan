from __future__ import annotations

import pytest

from mizan.crypto.gate.candles import (
    AmbiguousExchangeError,
    build_in_memory_candles,
    read_closes,
    synthetic_candles,
)


def test_synthetic_candles_is_deterministic() -> None:
    a = synthetic_candles(symbol="BTC-USD", periods=50, seed=1)
    b = synthetic_candles(symbol="BTC-USD", periods=50, seed=1)
    assert a == b


def test_synthetic_candles_differ_for_different_seed() -> None:
    a = synthetic_candles(symbol="BTC-USD", periods=50, seed=1)
    b = synthetic_candles(symbol="BTC-USD", periods=50, seed=2)
    assert a != b


def test_synthetic_candles_ohlc_all_positive() -> None:
    bars = synthetic_candles(symbol="BTC-USD", periods=50, seed=1)
    for bar in bars:
        assert bar.open > 0
        assert bar.high > 0
        assert bar.low > 0
        assert bar.close > 0


def test_build_in_memory_candles_and_read_closes_round_trip() -> None:
    con = build_in_memory_candles(["BTC-USD", "ETH-USD"], periods=40, seed=3)
    timestamps, closes = read_closes(con, symbol="BTC-USD", granularity="1d")
    assert len(timestamps) == len(closes) == 40
    assert list(timestamps) == sorted(timestamps)
    expected_bars = synthetic_candles(symbol="BTC-USD", periods=40, seed=3)
    assert closes == tuple(bar.close for bar in expected_bars)


def test_read_closes_raises_on_ambiguous_exchange() -> None:
    con = build_in_memory_candles(["BTC-USD"], periods=10, seed=5)
    extra_bars = synthetic_candles(
        symbol="BTC-USD", exchange="other-exchange", periods=10, seed=5
    )
    from mizan.data.db import upsert_candles

    upsert_candles(con, extra_bars)
    with pytest.raises(AmbiguousExchangeError):
        read_closes(con, symbol="BTC-USD", granularity="1d")

    # explicit exchange disambiguates
    timestamps, closes = read_closes(
        con, symbol="BTC-USD", granularity="1d", exchange="other-exchange"
    )
    assert len(timestamps) == len(closes) == 10
