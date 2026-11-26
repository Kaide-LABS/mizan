"""Measured validation-gate numeric engine; see ``docs/crypto/gate/ENGINE.md``.

Heavy numeric code (numpy, forecasters, DuckDB candle access) lives here rather than in
``mizan/signal/``, which the frozen scope guard restricts to pure-Pydantic seam types.
"""

from __future__ import annotations
