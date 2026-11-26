"""DuckDB candle reader + synthetic-candle fixture generator; see ``docs/crypto/gate/ENGINE.md``.

No `httpx`/`requests`/`socket` imports anywhere in this module — every test exercising it runs
fully offline against `duckdb.connect(":memory:")` (AC 9).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import duckdb
import numpy as np

from mizan.crypto.models import CandleBar
from mizan.data.db import ensure_schema, upsert_candles

if TYPE_CHECKING:
    from collections.abc import Sequence


class AmbiguousExchangeError(ValueError):
    """Raised when `read_closes` is called without `exchange` and more than one exchange has
    candles for the requested `(symbol, granularity)` pair.

    `candles`' primary key is `(exchange, symbol, granularity, ts)`, but `read_closes` queries by
    `symbol`+`granularity` alone; without this guard, two exchanges' series would silently
    concatenate under one `ORDER BY ts`, producing duplicate/ambiguous timestamps and a
    non-deterministic read order.
    """


def read_closes(
    con: duckdb.DuckDBPyConnection,
    *,
    symbol: str,
    granularity: str = "1d",
    exchange: str | None = None,
) -> tuple[tuple[datetime, ...], tuple[float, ...]]:
    """Return `(timestamps, closes)` ascending by `ts`, for exactly one exchange's series.

    If `exchange` is omitted, the available exchanges for `(symbol, granularity)` are checked
    first; more than one raises `AmbiguousExchangeError` rather than silently interleaving both
    exchanges' candles.
    """
    if exchange is None:
        distinct_exchanges = con.execute(
            "SELECT DISTINCT exchange FROM candles WHERE symbol = ? AND granularity = ?",
            (symbol, granularity),
        ).fetchall()
        if len(distinct_exchanges) > 1:
            found = sorted(row[0] for row in distinct_exchanges)
            raise AmbiguousExchangeError(
                f"symbol={symbol!r} granularity={granularity!r} has candles from more than one "
                f"exchange ({found}); pass exchange= explicitly"
            )
        rows = con.execute(
            "SELECT ts, close FROM candles WHERE symbol = ? AND granularity = ? ORDER BY ts",
            (symbol, granularity),
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT ts, close FROM candles WHERE symbol = ? AND granularity = ? AND exchange = ? "
            "ORDER BY ts",
            (symbol, granularity, exchange),
        ).fetchall()

    timestamps = tuple(row[0].replace(tzinfo=UTC) for row in rows)
    closes = tuple(float(row[1]) for row in rows)
    return timestamps, closes


def synthetic_candles(
    *,
    symbol: str,
    exchange: str = "stub",
    granularity: str = "1d",
    periods: int,
    seed: int,
    start: datetime | None = None,
) -> tuple[CandleBar, ...]:
    """Build a deterministic, positive geometric random walk of `periods` daily candles.

    Same `(symbol, exchange, granularity, periods, seed, start)` always yields an identical
    tuple — one seeded `numpy.random.default_rng(seed)` drives every draw.
    """
    if periods < 1:
        raise ValueError("periods must be >= 1")
    if start is None:
        start = datetime(2020, 1, 1, tzinfo=UTC)

    rng = np.random.default_rng(seed)
    log_returns = rng.normal(0.0, 0.01, size=periods)
    closes = 100.0 * np.exp(np.cumsum(log_returns))

    bars: list[CandleBar] = []
    previous_close = 100.0
    for i in range(periods):
        close = float(closes[i])
        open_ = previous_close
        high = max(open_, close) * 1.001
        low = min(open_, close) * 0.999
        volume = float(abs(log_returns[i]) * 1_000_000.0 + 1.0)
        ts = start + timedelta(days=i)
        bars.append(
            CandleBar(
                exchange=exchange,
                symbol=symbol,
                granularity=granularity,
                ts=ts,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=volume,
                source="synthetic",
            )
        )
        previous_close = close

    return tuple(bars)


def build_in_memory_candles(
    symbols: Sequence[str], *, periods: int, seed: int, granularity: str = "1d"
) -> duckdb.DuckDBPyConnection:
    """Open an in-memory DuckDB connection pre-populated with synthetic candles for `symbols`.

    Each symbol gets its own seed offset (`seed + index`) so symbols' series differ while the
    whole connection stays a deterministic function of `(symbols, periods, seed, granularity)`.
    """
    con = duckdb.connect(":memory:")
    ensure_schema(con)
    for index, symbol in enumerate(symbols):
        bars = synthetic_candles(
            symbol=symbol, granularity=granularity, periods=periods, seed=seed + index
        )
        upsert_candles(con, bars)
    return con
