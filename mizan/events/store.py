"""Append-only DuckDB store: fetch attempts and event items with point-in-time fields.

Implements PHASE_1_SPEC.md "mizan/events/store.py". No ``UPDATE`` or ``DELETE`` statement
exists anywhere in this module.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from types import TracebackType

import duckdb

from mizan.core.base import MizanBaseModel
from mizan.events.clock import to_naive_utc
from mizan.events.safe_xml import ParsedItem

_SCHEMA_SQL = """
CREATE SEQUENCE IF NOT EXISTS fetch_attempt_seq START 1;
CREATE SEQUENCE IF NOT EXISTS event_item_seq START 1;
CREATE TABLE IF NOT EXISTS fetch_attempts (
  fetch_id BIGINT PRIMARY KEY, source_id VARCHAR NOT NULL, request_kind VARCHAR NOT NULL,
  url VARCHAR NOT NULL, started_at TIMESTAMP NOT NULL, completed_at TIMESTAMP NOT NULL,
  http_status INTEGER, byte_count BIGINT, server_date VARCHAR, error_text VARCHAR,
  raw_ref VARCHAR, outcome VARCHAR NOT NULL, is_source_success BOOLEAN NOT NULL,
  gdelt_interval VARCHAR);
CREATE TABLE IF NOT EXISTS event_items (
  row_id BIGINT PRIMARY KEY DEFAULT nextval('event_item_seq'), source_id VARCHAR NOT NULL,
  item_id VARCHAR NOT NULL, revision INTEGER NOT NULL, raw_content BLOB NOT NULL,
  content_hash VARCHAR NOT NULL, publisher_timestamp VARCHAR, first_seen_at TIMESTAMP NOT NULL,
  previous_success_at TIMESTAMP, present_at_first_collection BOOLEAN NOT NULL,
  fetch_id BIGINT NOT NULL, UNIQUE (source_id, item_id, revision));
"""


class EventStoreError(RuntimeError):
    """Raised when the events DuckDB file cannot be opened."""


class AttemptRow(MizanBaseModel):
    """Mirrors the ``fetch_attempts`` columns for one HTTP request attempt."""

    fetch_id: int
    source_id: str
    request_kind: str
    url: str
    started_at: datetime
    completed_at: datetime
    http_status: int | None
    byte_count: int | None
    server_date: str | None
    error_text: str | None
    raw_ref: str | None
    outcome: str
    is_source_success: bool
    gdelt_interval: str | None


class EventStore:
    """Append-only DuckDB store. Context manager; ``ensure_schema()`` runs when writable."""

    def __init__(self, db_path: Path, *, read_only: bool = False) -> None:
        self._db_path = db_path
        self._read_only = read_only
        if not read_only:
            db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._con = duckdb.connect(database=str(db_path), read_only=read_only)
        except duckdb.Error as exc:
            raise EventStoreError(f"could not open events database {db_path}: {exc}") from exc
        if not read_only:
            self.ensure_schema()

    def ensure_schema(self) -> None:
        """Creates the schema if it does not already exist."""
        self._con.execute(_SCHEMA_SQL)

    def next_fetch_id(self) -> int:
        """Allocates the next fetch id from the sequence."""
        row = self._con.execute("SELECT nextval('fetch_attempt_seq')").fetchone()
        assert row is not None
        return int(row[0])

    def previous_success_at(self, source_id: str) -> datetime | None:
        """Returns the latest ``completed_at`` for a successful attempt on ``source_id``."""
        row = self._con.execute(
            "SELECT max(completed_at) FROM fetch_attempts "
            "WHERE source_id = ? AND is_source_success",
            [source_id],
        ).fetchone()
        if row is None or row[0] is None:
            return None
        value = row[0]
        return value if isinstance(value, datetime) else None

    def record_attempt(self, row: AttemptRow) -> None:
        """Inserts one ``fetch_attempts`` row."""
        self._con.execute(
            "INSERT INTO fetch_attempts (fetch_id, source_id, request_kind, url, started_at, "
            "completed_at, http_status, byte_count, server_date, error_text, raw_ref, outcome, "
            "is_source_success, gdelt_interval) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                row.fetch_id,
                row.source_id,
                row.request_kind,
                row.url,
                to_naive_utc(row.started_at),
                to_naive_utc(row.completed_at),
                row.http_status,
                row.byte_count,
                row.server_date,
                row.error_text,
                row.raw_ref,
                row.outcome,
                row.is_source_success,
                row.gdelt_interval,
            ],
        )

    def record_success_with_items(self, row: AttemptRow, items: Sequence[ParsedItem]) -> int:
        """Records a successful attempt and its items in one transaction.

        Computes ``previous_success_at`` before inserting the attempt row. For each item,
        inserts a new revision only if none is stored yet for ``(source_id, item_id)`` or the
        latest stored hash differs. Returns the number of rows inserted. Rolls back and
        re-raises on any exception.
        """
        prev = self.previous_success_at(row.source_id)
        first_seen_at = to_naive_utc(row.completed_at)
        inserted = 0
        self._con.execute("BEGIN TRANSACTION")
        try:
            self.record_attempt(row)
            for item in items:
                latest = self._con.execute(
                    "SELECT content_hash, revision FROM event_items "
                    "WHERE source_id = ? AND item_id = ? ORDER BY revision DESC LIMIT 1",
                    [row.source_id, item.item_id],
                ).fetchone()
                if latest is not None and latest[0] == item.content_hash:
                    continue
                revision = (latest[1] + 1) if latest is not None else 1
                present_at_first_collection = prev is None
                self._con.execute(
                    "INSERT INTO event_items (source_id, item_id, revision, raw_content, "
                    "content_hash, publisher_timestamp, first_seen_at, previous_success_at, "
                    "present_at_first_collection, fetch_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [
                        row.source_id,
                        item.item_id,
                        revision,
                        item.raw_content,
                        item.content_hash,
                        item.publisher_timestamp,
                        first_seen_at,
                        prev,
                        present_at_first_collection,
                        row.fetch_id,
                    ],
                )
                inserted += 1
        except Exception:
            self._con.execute("ROLLBACK")
            raise
        self._con.execute("COMMIT")
        return inserted

    def close(self) -> None:
        """Closes the underlying DuckDB connection."""
        self._con.close()

    def __enter__(self) -> EventStore:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
