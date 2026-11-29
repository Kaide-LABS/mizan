"""Injectable time primitives for the event log.

Implements PHASE_1_SPEC.md "mizan/events/clock.py". Logic modules never call
``datetime.now()`` or ``time.sleep()`` directly; they take ``Clock``/``Monotonic``/``Sleeper``
callables so tests can control time deterministically.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime

Clock = Callable[[], datetime]
Monotonic = Callable[[], float]
Sleeper = Callable[[float], None]


def system_clock() -> datetime:
    """Returns the current aware UTC time."""
    return datetime.now(UTC)


SYSTEM_MONOTONIC: Monotonic = time.monotonic
SYSTEM_SLEEP: Sleeper = time.sleep


def to_naive_utc(dt: datetime) -> datetime:
    """Converts an aware UTC datetime to a naive UTC datetime for DuckDB storage.

    Raises ``ValueError`` if ``dt`` is naive (has no tzinfo), since a naive input's timezone
    cannot be assumed.
    """
    if dt.tzinfo is None:
        raise ValueError(f"expected an aware datetime, got naive: {dt!r}")
    return dt.astimezone(UTC).replace(tzinfo=None)
