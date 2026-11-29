"""Read-only event-log status report: ``mizan events-status``.

Implements PHASE_2_SPEC.md "mizan/events/status.py". ``compute_status`` issues only
``SELECT`` statements against an already-open ``EventStore`` and never writes to the database.
``item_count`` counts every ``event_items`` revision row for a source, not distinct
``(source_id, item_id)`` pairs.
"""

from __future__ import annotations

import itertools
import statistics
from datetime import datetime

from mizan.core.base import MizanBaseModel
from mizan.events.clock import Clock, system_clock
from mizan.events.register import SOURCE_REGISTER
from mizan.events.settings import EventsSettings
from mizan.events.store import LATE_EXPORT_KIND, EventStore

_GDELT_INTERVAL_FORMAT = "%Y%m%d%H%M%S"
_GDELT_GAP_SECONDS = 15 * 60


class FailureRecord(MizanBaseModel):
    """One failed ``fetch_attempts`` row."""

    fetch_id: int
    completed_at: datetime
    http_status: int | None
    error_text: str | None


class GdeltGap(MizanBaseModel):
    """A gap of one or more missing 15-minute GDELT intervals between two ingested ones."""

    missing_from: str
    missing_to: str
    missing_count: int


class WindowStats(MizanBaseModel):
    """Availability-window statistics over items with a defined ``previous_success_at``."""

    min_seconds: float
    median_seconds: float
    max_seconds: float
    present_at_first_collection_count: int
    item_count: int
    windows: tuple[float, ...]


class SourceStatus(MizanBaseModel):
    """Per-source status: counts, last success, recent failures, gaps and window stats."""

    source_id: str
    item_count: int
    last_success_at: datetime | None
    last_success_byte_count: int | None
    recent_failures: tuple[FailureRecord, ...]
    gdelt_gaps: tuple[GdeltGap, ...]
    trailing_gap_seconds: float | None
    window_seconds: WindowStats | None
    gdelt_interval_warning: str | None = None
    late_fetch_count: int = 0
    late_item_count: int = 0
    excluded_record_count: int = 0
    truncated_fetch_count: int = 0
    unusable_record_count: int = 0


class EventsStatusReport(MizanBaseModel):
    """The full status report across every registered source."""

    generated_at: datetime
    sources: tuple[SourceStatus, ...]
    db_size_bytes: int
    raw_cache_size_bytes: int


_STALENESS_STATEMENT = (
    "Staleness statement: an item may be treated as observed live only when its availability "
    "window (first_seen_at minus previous_success_at) is small; the threshold for 'small' is "
    "always the caller's own choice and is never defaulted silently by this report. Items "
    "flagged present_at_first_collection were never observed live, however small their window "
    "turns out to be, because there is no prior successful fetch to bound how long they had "
    "already existed before this collector started."
)


def _item_count(store: EventStore, source_id: str) -> int:
    row = store._con.execute(
        "SELECT count(*) FROM event_items WHERE source_id = ?", [source_id]
    ).fetchone()
    assert row is not None
    return int(row[0])


def _last_success(store: EventStore, source_id: str) -> tuple[datetime | None, int | None]:
    row = store._con.execute(
        "SELECT completed_at, byte_count FROM fetch_attempts "
        "WHERE source_id = ? AND is_source_success "
        "ORDER BY completed_at DESC LIMIT 1",
        [source_id],
    ).fetchone()
    if row is None:
        return None, None
    return row[0], row[1]


def _recent_failures(
    store: EventStore, source_id: str, failure_limit: int
) -> tuple[FailureRecord, ...]:
    rows = store._con.execute(
        "SELECT fetch_id, completed_at, http_status, error_text FROM fetch_attempts "
        "WHERE source_id = ? AND outcome = 'failure' "
        "ORDER BY completed_at DESC LIMIT ?",
        [source_id, failure_limit],
    ).fetchall()
    return tuple(
        FailureRecord(fetch_id=r[0], completed_at=r[1], http_status=r[2], error_text=r[3])
        for r in rows
    )


def _gdelt_gaps(store: EventStore, source_id: str) -> tuple[tuple[GdeltGap, ...], str | None]:
    rows = store._con.execute(
        "SELECT DISTINCT gdelt_interval FROM fetch_attempts "
        "WHERE source_id = ? AND (is_source_success OR "
        "(request_kind = ? AND outcome = 'success')) AND gdelt_interval IS NOT NULL",
        [source_id, LATE_EXPORT_KIND],
    ).fetchall()
    intervals: list[str] = [r[0] for r in rows]
    parsed: list[tuple[str, datetime]] = []
    warning: str | None = None
    for interval in intervals:
        try:
            parsed.append((interval, datetime.strptime(interval, _GDELT_INTERVAL_FORMAT)))
        except ValueError:
            warning = (
                f"gdelt_interval value {interval!r} is not exactly 14 digits; "
                "skipped from gap calculation"
            )
    parsed.sort(key=lambda pair: pair[1])
    gaps: list[GdeltGap] = []
    for (prev_str, prev_dt), (next_str, next_dt) in itertools.pairwise(parsed):
        delta_seconds = (next_dt - prev_dt).total_seconds()
        if delta_seconds > _GDELT_GAP_SECONDS:
            missing = int(delta_seconds // _GDELT_GAP_SECONDS) - 1
            gaps.append(
                GdeltGap(missing_from=prev_str, missing_to=next_str, missing_count=missing)
            )
    return tuple(gaps), warning


def _late_counts(store: EventStore, source_id: str) -> tuple[int, int]:
    row = store._con.execute(
        "SELECT count(DISTINCT f.fetch_id), count(i.row_id) FROM fetch_attempts f "
        "LEFT JOIN event_items i ON i.fetch_id = f.fetch_id "
        "WHERE f.source_id = ? AND f.request_kind = ? AND f.outcome = 'success'",
        [source_id, LATE_EXPORT_KIND],
    ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


def _note_total(store: EventStore, source_id: str, note: str) -> int:
    # A database written before this table existed is opened read-only, so it may be absent.
    table = store._con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'fetch_notes'"
    ).fetchone()
    assert table is not None
    if not table[0]:
        return 0
    row = store._con.execute(
        "SELECT coalesce(sum(n.value), 0) FROM fetch_notes n "
        "JOIN fetch_attempts f ON f.fetch_id = n.fetch_id "
        "WHERE f.source_id = ? AND n.note = ?",
        [source_id, note],
    ).fetchone()
    assert row is not None
    return int(row[0])


def _window_stats(store: EventStore, source_id: str) -> WindowStats | None:
    rows = store._con.execute(
        "SELECT first_seen_at, previous_success_at, present_at_first_collection "
        "FROM event_items WHERE source_id = ?",
        [source_id],
    ).fetchall()
    present_at_first_collection_count = sum(1 for r in rows if r[2])
    windows = [
        (r[0] - r[1]).total_seconds() for r in rows if r[1] is not None
    ]
    if not windows:
        return None
    return WindowStats(
        min_seconds=min(windows),
        median_seconds=statistics.median(windows),
        max_seconds=max(windows),
        present_at_first_collection_count=present_at_first_collection_count,
        item_count=len(rows),
        windows=tuple(windows),
    )


def compute_status(
    store: EventStore,
    settings: EventsSettings,
    *,
    clock: Clock = system_clock,
    failure_limit: int = 20,
) -> EventsStatusReport:
    """Builds a point-in-time status report over every registered source, read-only."""
    now = clock()
    now_naive = now.replace(tzinfo=None) if now.tzinfo is not None else now
    sources: list[SourceStatus] = []
    for entry in SOURCE_REGISTER:
        item_count = _item_count(store, entry.source_id)
        last_success_at, last_success_byte_count = _last_success(store, entry.source_id)
        recent_failures = _recent_failures(store, entry.source_id, failure_limit)
        gdelt_gaps, gdelt_warning = (
            _gdelt_gaps(store, entry.source_id) if entry.kind == "gdelt_export" else ((), None)
        )
        trailing_gap_seconds = (
            (now_naive - last_success_at).total_seconds() if last_success_at is not None else None
        )
        window_seconds = _window_stats(store, entry.source_id)
        late_fetches, late_items = _late_counts(store, entry.source_id)
        sources.append(
            SourceStatus(
                source_id=entry.source_id,
                item_count=item_count,
                last_success_at=last_success_at,
                last_success_byte_count=last_success_byte_count,
                recent_failures=recent_failures,
                gdelt_gaps=gdelt_gaps,
                trailing_gap_seconds=trailing_gap_seconds,
                window_seconds=window_seconds,
                gdelt_interval_warning=gdelt_warning,
                late_fetch_count=late_fetches,
                late_item_count=late_items,
                excluded_record_count=_note_total(
                    store, entry.source_id, "excluded_publisher_records"
                ),
                truncated_fetch_count=_note_total(store, entry.source_id, "truncated"),
                unusable_record_count=_note_total(store, entry.source_id, "unusable_records"),
            )
        )
    return EventsStatusReport(
        generated_at=now, sources=tuple(sources), db_size_bytes=0, raw_cache_size_bytes=0
    )


def format_status(
    report: EventsStatusReport, *, live_window_threshold_seconds: float | None = None
) -> str:
    """Renders ``report`` as text, with the staleness statement always printed first."""
    lines: list[str] = [_STALENESS_STATEMENT, ""]
    lines.append(f"generated_at={report.generated_at.isoformat()}")
    lines.append(
        f"db_size_bytes={report.db_size_bytes} raw_cache_size_bytes={report.raw_cache_size_bytes}"
    )
    lines.append("")
    for source in report.sources:
        lines.append(f"== {source.source_id} ==")
        lines.append(
            f"item_count={source.item_count} (counts every revision row, not distinct items)"
        )
        last_success = source.last_success_at.isoformat() if source.last_success_at else "never"
        lines.append(
            f"last_success_at={last_success} last_success_byte_count="
            f"{source.last_success_byte_count}"
        )
        if source.trailing_gap_seconds is not None:
            lines.append(f"trailing_gap_seconds={source.trailing_gap_seconds:.1f}")
        else:
            lines.append("trailing_gap_seconds=None (no successful fetch yet)")
        if source.gdelt_interval_warning is not None:
            lines.append(f"WARNING: {source.gdelt_interval_warning}")
        for gap in source.gdelt_gaps:
            lines.append(
                f"gdelt_gap missing_from={gap.missing_from} missing_to={gap.missing_to} "
                f"missing_count={gap.missing_count}"
            )
        if source.late_fetch_count:
            lines.append(
                f"late_fetches={source.late_fetch_count} late_items={source.late_item_count}"
            )
        if source.source_id == "gdelt_doc":
            lines.append(
                f"excluded_publisher_records={source.excluded_record_count} "
                f"truncated_fetches={source.truncated_fetch_count} "
                f"unusable_records={source.unusable_record_count}"
            )
        if source.recent_failures:
            lines.append(f"recent_failures={len(source.recent_failures)}")
            for failure in source.recent_failures:
                lines.append(
                    f"  failure fetch_id={failure.fetch_id} completed_at="
                    f"{failure.completed_at.isoformat()} http_status={failure.http_status} "
                    f"error_text={failure.error_text}"
                )
        if source.window_seconds is None:
            lines.append(
                "window_seconds=None present_at_first_collection_count="
                f"{source.item_count if source.item_count else 0}"
            )
        else:
            window = source.window_seconds
            line = (
                f"window_seconds min={window.min_seconds:.1f} median="
                f"{window.median_seconds:.1f} max={window.max_seconds:.1f} "
                f"item_count={window.item_count} present_at_first_collection_count="
                f"{window.present_at_first_collection_count}"
            )
            if live_window_threshold_seconds is not None:
                live_count = sum(
                    1 for seconds in window.windows if seconds <= live_window_threshold_seconds
                )
                line += (
                    f" live_at_or_under_threshold={live_count}/{window.item_count} "
                    f"threshold={live_window_threshold_seconds}"
                )
            lines.append(line)
        lines.append("")
    return "\n".join(lines)
