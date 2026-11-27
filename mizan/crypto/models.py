"""Normalized crypto candles; see ``docs/crypto/PHASE_2_SPEC.md`` §A2."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import cast

from pydantic import Field, field_validator

from mizan.core.base import MizanBaseModel


class MalformedCandleRowError(ValueError):
    """Raised when an exchange's positional candle row is malformed."""


class CandleBar(MizanBaseModel):
    exchange: str
    symbol: str
    granularity: str
    ts: datetime
    open: float = Field(gt=0.0)
    high: float = Field(gt=0.0)
    low: float = Field(gt=0.0)
    close: float = Field(gt=0.0)
    volume: float = Field(ge=0.0)
    source: str = Field(min_length=1)

    @field_validator("ts")
    @classmethod
    def _utc_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("candle timestamp must be timezone-aware UTC")
        if value.utcoffset() != UTC.utcoffset(value):
            raise ValueError("candle timestamp must be UTC")
        return value


def _finite(value: object) -> float:
    result = float(cast(float, value))
    if not math.isfinite(result):
        raise MalformedCandleRowError("candle row contains a non-finite value")
    return result


def _normalise_binance_timestamp(raw: int) -> datetime:
    """Detect the open_time unit by magnitude (Binance's ms->us cutover has no fixed date).

    ``raw >= 10**14`` is microseconds, ``10**11 <= raw < 10**14`` is milliseconds, anything
    smaller is neither and is rejected rather than silently misinterpreted.
    """
    if raw >= 10**14:
        seconds = raw / 1_000_000
    elif raw >= 10**11:
        seconds = raw / 1_000
    else:
        raise MalformedCandleRowError(f"open_time {raw} is too small to be ms or us since epoch")
    return datetime.fromtimestamp(seconds, tz=UTC)


def _parse_binance_kline_row(
    row: Sequence[object],
) -> tuple[datetime, float, float, float, float, float]:
    """Parse one headerless 12-column Binance kline row (bulk CSV or REST JSON array)."""
    if len(row) != 12:
        raise MalformedCandleRowError("Binance kline row must contain twelve values")
    raw_open_time = int(cast(float, row[0]))
    ts = _normalise_binance_timestamp(raw_open_time)
    opening, high, low, close, volume = (_finite(row[i]) for i in (1, 2, 3, 4, 5))
    return ts, opening, high, low, close, volume


class BinanceSymbolReport(MizanBaseModel):
    ticker: str
    binance_symbol: str
    exists: bool
    status: str | None = None
    first_date: date | None = None
    last_date: date | None = None
    gaps: tuple[date, ...] = ()
    """Calendar days strictly INTERIOR to ``[first_date, last_date]`` with no ingested bar
    (Part B, red-team R3). Never includes a day before ``first_date`` or after ``last_date`` —
    those are outside this symbol's empirically-observed listed range, not gaps."""
    has_rest_bars: bool = False
    """True iff any ingested bar for this ticker carries ``source="binance_data_api_klines"``
    (the recent REST tail from ``data-api.binance.vision``, whose licence basis register #5
    records as unverified — Part B, red-team R6)."""
