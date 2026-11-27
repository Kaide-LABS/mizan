"""Tests for mizan/crypto/models.py — CandleBar validation and row parsing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from mizan.crypto.models import (
    CandleBar,
    MalformedCandleRowError,
    _normalise_binance_timestamp,
    _parse_binance_kline_row,
)


def _valid_kwargs(**overrides: object) -> dict[str, object]:
    defaults: dict[str, object] = {
        "exchange": "binance",
        "symbol": "BTC",
        "granularity": "1d",
        "ts": datetime(2024, 1, 1, tzinfo=UTC),
        "open": 1.0,
        "high": 2.0,
        "low": 0.5,
        "close": 1.5,
        "volume": 10.0,
        "source": "binance_vision_bulk",
    }
    defaults.update(overrides)
    return defaults


def test_candle_bar_happy_path() -> None:
    bar = CandleBar(**_valid_kwargs())  # type: ignore[arg-type]
    assert bar.open == 1.0
    assert bar.close == 1.5
    assert bar.exchange == "binance"


@pytest.mark.parametrize("field", ["open", "high", "low", "close"])
def test_candle_bar_rejects_non_positive_price_fields(field: str) -> None:
    with pytest.raises(ValidationError):
        CandleBar(**_valid_kwargs(**{field: 0.0}))  # type: ignore[arg-type]


def test_candle_bar_rejects_a_naive_datetime() -> None:
    with pytest.raises(ValidationError):
        CandleBar(**_valid_kwargs(ts=datetime(2024, 1, 1)))  # type: ignore[arg-type]


def test_candle_bar_rejects_a_non_utc_aware_datetime() -> None:
    import datetime as dt

    offset_tz = dt.timezone(timedelta(hours=5))
    with pytest.raises(ValidationError):
        CandleBar(**_valid_kwargs(ts=datetime(2024, 1, 1, tzinfo=offset_tz)))  # type: ignore[arg-type]


def _binance_row(
    raw_open_time: int, *, opening: float, high: float, low: float, close: float, volume: float
) -> list[object]:
    return [raw_open_time, opening, high, low, close, volume, 0, "0", 0, "0", "0", "0"]


def test_parse_binance_kline_row_happy_path_milliseconds() -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _binance_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    parsed_ts, opening, high, low, close, volume = _parse_binance_kline_row(row)
    assert parsed_ts == ts
    assert (opening, high, low, close, volume) == (1.0, 2.0, 0.5, 1.5, 10.0)


def test_parse_binance_kline_row_happy_path_microseconds() -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_us = int(ts.timestamp() * 1_000_000)
    row = _binance_row(raw_us, opening=1.0, high=2.0, low=0.5, close=1.5, volume=10.0)
    parsed_ts, *_ = _parse_binance_kline_row(row)
    assert parsed_ts == ts


def test_parse_binance_kline_row_rejects_wrong_length() -> None:
    with pytest.raises(MalformedCandleRowError):
        _parse_binance_kline_row([1, 2.0, 3.0])


def test_parse_binance_kline_row_rejects_non_finite_value() -> None:
    ts = datetime(2024, 1, 1, tzinfo=UTC)
    raw_ms = int(ts.timestamp() * 1000)
    row = _binance_row(raw_ms, opening=1.0, high=2.0, low=0.5, close=float("nan"), volume=10.0)
    with pytest.raises(MalformedCandleRowError):
        _parse_binance_kline_row(row)


def test_normalise_binance_timestamp_rejects_too_small_a_magnitude() -> None:
    with pytest.raises(MalformedCandleRowError):
        _normalise_binance_timestamp(10**10)
