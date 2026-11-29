"""One pass over the register: ``collect_once``.

Implements PHASE_1_SPEC.md "mizan/events/collect.py". Each source runs inside its own exception
boundary so one source failing never stops the others.
"""

from __future__ import annotations

import gzip
import zlib
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from mizan.core.base import MizanBaseModel
from mizan.events.clock import (
    SYSTEM_MONOTONIC,
    SYSTEM_SLEEP,
    Clock,
    Monotonic,
    Sleeper,
    system_clock,
    to_naive_utc,
)
from mizan.events.gdelt import (
    GdeltError,
    ListingEntry,
    extract_export_csv,
    parse_export_rows,
    parse_listing,
    verify_export,
)
from mizan.events.gdelt_doc import (
    GdeltDocError,
    build_search_url,
    mentions_excluded_publisher,
    parse_search,
)
from mizan.events.http import EventsHttpClient, FetchResult
from mizan.events.rawcache import safe_raw_path, write_raw
from mizan.events.register import SOURCE_IDS, get_source
from mizan.events.safe_xml import FeedParseError, UnsafeXmlError, parse_feed
from mizan.events.settings import EventsSettings
from mizan.events.store import LATE_EXPORT_KIND, AttemptRow, EventStore


class SourceOutcome(MizanBaseModel):
    """The result of collecting one source during a pass."""

    source_id: str
    ok: bool
    new_rows: int
    error: str | None
    fetch_ids: tuple[int, ...]
    #: A rate-limited search that a later pass can still cover: recorded, but not a failed pass.
    rate_limited: bool = False


class _LateWindow(MizanBaseModel):
    """How to record an export collected after the pass that first listed it."""

    #: When a listing first named the interval (naive UTC).
    first_listed: datetime
    #: Last successful check made before the interval was first listed.
    start: datetime | None
    #: ``True`` only when the listing shows the interval now, so this is a current check.
    counts_as_check: bool


class CollectReport(MizanBaseModel):
    """The result of one full ``collect_once`` pass."""

    outcomes: tuple[SourceOutcome, ...]

    @property
    def all_ok(self) -> bool:
        """``True`` when every source outcome was ``ok`` or tolerably rate-limited."""
        return all(outcome.ok or outcome.rate_limited for outcome in self.outcomes)


def _cache_fetch_body(
    store: EventStore,
    settings: EventsSettings,
    fetch: FetchResult,
    fetch_id: int,
    ext: str,
    *,
    gzip_compress: bool,
) -> str | None:
    if fetch.body is None:
        return None
    path = safe_raw_path(settings.raw_root, fetch.source_id, fetch_id, ext)
    write_raw(path, fetch.body, gzip_compress=gzip_compress)
    return _raw_ref(settings, path)


def _raw_ref(settings: EventsSettings, path: Path) -> str:
    """The stored reference for a cached body: relative to the database's folder."""
    # ``path`` is resolved, so the folder must be too, or a relative --events-db-path fails.
    return path.relative_to(settings.db_path.parent.resolve()).as_posix()


def _failure_row(
    fetch: FetchResult,
    fetch_id: int,
    request_kind: str,
    raw_ref: str | None,
    *,
    error_text: str,
    gdelt_interval: str | None = None,
) -> AttemptRow:
    return AttemptRow(
        fetch_id=fetch_id,
        source_id=fetch.source_id,
        request_kind=request_kind,
        url=fetch.url,
        started_at=fetch.started_at,
        completed_at=fetch.completed_at,
        http_status=fetch.http_status,
        byte_count=fetch.byte_count,
        server_date=fetch.server_date,
        error_text=error_text,
        raw_ref=raw_ref,
        outcome="failure",
        is_source_success=False,
        gdelt_interval=gdelt_interval,
    )


def _clock_regression_error(
    store: EventStore, source_id: str, completed_at: datetime
) -> str | None:
    """Returns an error message when the local clock has not advanced since the last success.

    Guards against a backwards wall-clock jump (R6): if ``completed_at`` is not strictly after
    the source's last recorded ``previous_success_at``, the availability window would be zero or
    negative, so the attempt is treated as a failure instead of a success.
    """
    prev = store.previous_success_at(source_id)
    completed_naive = to_naive_utc(completed_at)
    if prev is not None and completed_naive <= prev:
        return (
            "local clock is earlier than (or equal to) the previous success "
            f"({completed_naive!r} <= {prev!r})"
        )
    return _earlier_than_collected_error(store, source_id, completed_at)


def _earlier_than_collected_error(
    store: EventStore, source_id: str, completed_at: datetime
) -> str | None:
    """Errors if the clock reads earlier than any successful request already recorded.

    Covers successes that are not checks (a listing, a retry, a cut-off search reply).
    """
    latest = store.last_successful_attempt_at(source_id)
    completed_naive = to_naive_utc(completed_at)
    if latest is None or completed_naive >= latest:
        return None
    return (
        "local clock is earlier than an already recorded success "
        f"({completed_naive!r} < {latest!r})"
    )


def _late_clock_error(
    store: EventStore, source_id: str, late: _LateWindow, completed_at: datetime
) -> str | None:
    """The clock guard for a late file: after its first listing and its window start."""
    completed_naive = to_naive_utc(completed_at)
    if completed_naive < late.first_listed:
        return (
            "local clock is earlier than the first listing of this file "
            f"({completed_naive!r} < {late.first_listed!r})"
        )
    if late.start is not None and completed_naive <= late.start:
        return (
            "local clock is earlier than (or equal to) the start of the late window "
            f"({completed_naive!r} <= {late.start!r})"
        )
    return _earlier_than_collected_error(store, source_id, completed_at)


def _collect_rss(
    store: EventStore, settings: EventsSettings, client: EventsHttpClient, source_id: str
) -> SourceOutcome:
    entry = get_source(source_id)
    fetch_id = store.next_fetch_id()
    fetch = client.fetch(source_id, entry.fetch_url)
    raw_ref = _cache_fetch_body(store, settings, fetch, fetch_id, "xml.gz", gzip_compress=True)

    if not fetch.ok:
        error_text = fetch.error or "unknown fetch error"
        store.record_attempt(
            _failure_row(fetch, fetch_id, "feed", raw_ref, error_text=error_text)
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=(fetch_id,)
        )

    assert fetch.body is not None
    try:
        items = parse_feed(fetch.body, max_depth=settings.max_xml_depth)
    except (UnsafeXmlError, FeedParseError) as exc:
        error_text = f"{type(exc).__name__}: {exc}"
        store.record_attempt(
            _failure_row(fetch, fetch_id, "feed", raw_ref, error_text=error_text)
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=(fetch_id,)
        )

    if not items:
        error_text = "no items parsed"
        store.record_attempt(
            _failure_row(fetch, fetch_id, "feed", raw_ref, error_text=error_text)
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=(fetch_id,)
        )

    clock_error = _clock_regression_error(store, source_id, fetch.completed_at)
    if clock_error is not None:
        store.record_attempt(
            _failure_row(fetch, fetch_id, "feed", raw_ref, error_text=clock_error)
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=clock_error, fetch_ids=(fetch_id,)
        )

    row = AttemptRow(
        fetch_id=fetch_id,
        source_id=source_id,
        request_kind="feed",
        url=fetch.url,
        started_at=fetch.started_at,
        completed_at=fetch.completed_at,
        http_status=fetch.http_status,
        byte_count=fetch.byte_count,
        server_date=fetch.server_date,
        error_text=None,
        raw_ref=raw_ref,
        outcome="success",
        is_source_success=True,
        gdelt_interval=None,
    )
    new_rows = store.record_success_with_items(row, items)
    return SourceOutcome(
        source_id=source_id, ok=True, new_rows=new_rows, error=None, fetch_ids=(fetch_id,)
    )


def _collect_gdelt(
    store: EventStore,
    settings: EventsSettings,
    client: EventsHttpClient,
    source_id: str,
    clock: Clock,
    monotonic: Monotonic,
) -> SourceOutcome:
    retry_until = monotonic() + settings.gdelt_retry_time_budget_seconds
    entry = get_source(source_id)
    listing_fetch_id = store.next_fetch_id()
    listing_fetch = client.fetch(source_id, entry.fetch_url)
    listing_raw_ref = _cache_fetch_body(
        store, settings, listing_fetch, listing_fetch_id, "txt.gz", gzip_compress=True
    )

    if not listing_fetch.ok:
        error_text = listing_fetch.error or "unknown fetch error"
        store.record_attempt(
            _failure_row(
                listing_fetch, listing_fetch_id, "gdelt_listing", listing_raw_ref,
                error_text=error_text,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text,
            fetch_ids=(listing_fetch_id,),
        )

    assert listing_fetch.body is not None
    try:
        listing_entry = parse_listing(listing_fetch.body)
    except GdeltError as exc:
        error_text = f"GdeltError: {exc}"
        store.record_attempt(
            _failure_row(
                listing_fetch, listing_fetch_id, "gdelt_listing", listing_raw_ref,
                error_text=error_text,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text,
            fetch_ids=(listing_fetch_id,),
        )

    store.record_attempt(
        AttemptRow(
            fetch_id=listing_fetch_id,
            source_id=source_id,
            request_kind="gdelt_listing",
            url=listing_fetch.url,
            started_at=listing_fetch.started_at,
            completed_at=listing_fetch.completed_at,
            http_status=listing_fetch.http_status,
            byte_count=listing_fetch.byte_count,
            server_date=listing_fetch.server_date,
            error_text=None,
            raw_ref=listing_raw_ref,
            outcome="success",
            is_source_success=False,
            gdelt_interval=listing_entry.interval,
        )
    )

    late: _LateWindow | None = None
    interval = listing_entry.interval
    if interval in store.uncollected_export_intervals(source_id) and store.listed_before(
        source_id, interval, listing_fetch_id
    ):
        late = _late_window(store, source_id, interval, counts_as_check=True)
    current = _collect_export(store, settings, client, source_id, listing_entry, late)

    new_rows = current.new_rows
    fetch_ids = [listing_fetch_id, *current.fetch_ids]
    # A retry that fails again is recorded but does not fail the pass: the file is just late.
    for retried in _retry_late_exports(
        store, settings, client, source_id, interval, clock,
        may_start=lambda: monotonic() < retry_until,
    ):
        new_rows += retried.new_rows
        fetch_ids.extend(retried.fetch_ids)
    return SourceOutcome(
        source_id=source_id,
        ok=current.ok,
        new_rows=new_rows,
        error=current.error,
        fetch_ids=tuple(fetch_ids),
    )


def _late_window(
    store: EventStore, source_id: str, interval: str, *, counts_as_check: bool
) -> _LateWindow:
    first_listed = store.first_listed_at(source_id, interval)
    assert first_listed is not None  # callers pass only intervals a listing has named
    return _LateWindow(
        first_listed=first_listed,
        start=store.success_before(source_id, first_listed),
        counts_as_check=counts_as_check,
    )


def _cached_listing_entry(
    store: EventStore, settings: EventsSettings, source_id: str, interval: str
) -> ListingEntry | None:
    """Recovers the listed URL, size and MD5 for ``interval`` from a cached listing body."""
    raw_root = settings.raw_root.resolve()
    for raw_ref in store.listing_raw_refs(source_id, interval):
        path = (settings.db_path.parent / raw_ref).resolve()
        if not path.is_relative_to(raw_root):
            continue
        try:
            entry = parse_listing(gzip.decompress(path.read_bytes()))
        except (OSError, EOFError, zlib.error, GdeltError):
            continue
        if entry.interval == interval:
            return entry
    return None


def _retry_late_exports(
    store: EventStore,
    settings: EventsSettings,
    client: EventsHttpClient,
    source_id: str,
    listed_interval: str,
    clock: Clock,
    *,
    may_start: Callable[[], bool],
) -> list[SourceOutcome]:
    """Retries earlier-listed export files that were never collected, bounded in count and age.

    Only intervals this collector itself saw listed are retried; file names are never guessed.
    """
    oldest = to_naive_utc(clock()) - timedelta(seconds=settings.gdelt_retry_max_age_seconds)
    results: list[SourceOutcome] = []
    for interval in store.uncollected_export_intervals(source_id):
        if len(results) >= settings.gdelt_retry_max_per_pass or not may_start():
            break
        if interval == listed_interval:
            continue
        first_listed = store.first_listed_at(source_id, interval)
        if first_listed is None or first_listed < oldest:
            continue
        listing_entry = _cached_listing_entry(store, settings, source_id, interval)
        if listing_entry is None:
            continue
        late = _late_window(store, source_id, interval, counts_as_check=False)
        results.append(_collect_export(store, settings, client, source_id, listing_entry, late))
    return results


def _collect_export(
    store: EventStore,
    settings: EventsSettings,
    client: EventsHttpClient,
    source_id: str,
    listing_entry: ListingEntry,
    late: _LateWindow | None,
) -> SourceOutcome:
    """Fetches, verifies and stores one listed export file."""
    request_kind = "gdelt_export" if late is None else LATE_EXPORT_KIND
    export_fetch_id = store.next_fetch_id()
    export_fetch = client.fetch(source_id, listing_entry.url)
    export_raw_ref = _cache_fetch_body(
        store, settings, export_fetch, export_fetch_id, "zip", gzip_compress=False
    )
    fetch_ids = (export_fetch_id,)

    if not export_fetch.ok:
        error_text = export_fetch.error or "unknown fetch error"
        store.record_attempt(
            _failure_row(
                export_fetch, export_fetch_id, request_kind, export_raw_ref,
                error_text=error_text, gdelt_interval=listing_entry.interval,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=fetch_ids
        )

    assert export_fetch.body is not None
    try:
        verify_export(export_fetch.body, listing_entry)
        csv_bytes = extract_export_csv(
            export_fetch.body, max_decompressed_bytes=settings.max_decompressed_bytes
        )
        items = parse_export_rows(csv_bytes)
    except GdeltError as exc:
        error_text = f"GdeltError: {exc}"
        store.record_attempt(
            _failure_row(
                export_fetch, export_fetch_id, request_kind, export_raw_ref,
                error_text=error_text, gdelt_interval=listing_entry.interval,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=fetch_ids
        )

    if not items:
        error_text = "no items parsed"
        store.record_attempt(
            _failure_row(
                export_fetch, export_fetch_id, request_kind, export_raw_ref,
                error_text=error_text, gdelt_interval=listing_entry.interval,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=fetch_ids
        )

    completed_at = export_fetch.completed_at
    clock_error = None
    # A retry is not a check, so it is not compared strictly with the previous check.
    if late is None or late.counts_as_check:
        clock_error = _clock_regression_error(store, source_id, completed_at)
    if clock_error is None and late is not None:
        clock_error = _late_clock_error(store, source_id, late, completed_at)
    if clock_error is not None:
        store.record_attempt(
            _failure_row(
                export_fetch, export_fetch_id, request_kind, export_raw_ref,
                error_text=clock_error, gdelt_interval=listing_entry.interval,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=clock_error, fetch_ids=fetch_ids
        )

    row = AttemptRow(
        fetch_id=export_fetch_id,
        source_id=source_id,
        request_kind=request_kind,
        url=export_fetch.url,
        started_at=export_fetch.started_at,
        completed_at=export_fetch.completed_at,
        http_status=export_fetch.http_status,
        byte_count=export_fetch.byte_count,
        server_date=export_fetch.server_date,
        error_text=None,
        raw_ref=export_raw_ref,
        outcome="success",
        is_source_success=late is None or late.counts_as_check,
        gdelt_interval=listing_entry.interval,
    )
    if late is None:
        new_rows = store.record_success_with_items(row, items)
    else:
        new_rows = store.record_late_success_with_items(row, items, late.start)
    return SourceOutcome(
        source_id=source_id, ok=True, new_rows=new_rows, error=None, fetch_ids=fetch_ids
    )


def _collect_gdelt_doc(
    store: EventStore,
    settings: EventsSettings,
    client: EventsHttpClient,
    source_id: str,
    clock: Clock,
) -> SourceOutcome:
    """Makes one article search covering the time since the last successful one, with overlap.

    Search results appear well after GDELT first sees an article, so windows overlap widely and
    repeats are dropped by article URL.
    """
    entry = get_source(source_id)
    now = to_naive_utc(clock())
    last = store.last_successful_attempt_at(source_id)
    start = (now if last is None else min(now, last)) - timedelta(
        seconds=settings.gdelt_doc_overlap_seconds
    )
    start = max(start, now - timedelta(seconds=settings.gdelt_doc_max_lookback_seconds))

    fetch_id = store.next_fetch_id()
    fetch = client.fetch(source_id, build_search_url(entry.fetch_url, start, now))

    def failed(error_text: str, *, rate_limited: bool = False) -> SourceOutcome:
        raw_ref = None
        if fetch.body is not None and not mentions_excluded_publisher(fetch.body):
            raw_ref = _cache_fetch_body(
                store, settings, fetch, fetch_id, "json.gz", gzip_compress=True
            )
        store.record_attempt(
            _failure_row(fetch, fetch_id, "doc_search", raw_ref, error_text=error_text)
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text,
            fetch_ids=(fetch_id,), rate_limited=rate_limited,
        )

    if not fetch.ok:
        grace = timedelta(seconds=settings.gdelt_doc_rate_limit_grace_seconds)
        tolerable = fetch.http_status == 429 and last is not None and now - last <= grace
        return failed(fetch.error or "unknown fetch error", rate_limited=tolerable)

    assert fetch.body is not None
    try:
        result = parse_search(fetch.body)
    except GdeltDocError as exc:
        return failed(f"GdeltDocError: {exc}")

    clock_error = _clock_regression_error(store, source_id, fetch.completed_at)
    if clock_error is not None:
        return failed(clock_error)

    # The cached body has excluded publishers removed.
    path = safe_raw_path(settings.raw_root, source_id, fetch_id, "json.gz")
    write_raw(path, result.kept_body, gzip_compress=True)
    row = AttemptRow(
        fetch_id=fetch_id,
        source_id=source_id,
        request_kind="doc_search",
        url=fetch.url,
        started_at=fetch.started_at,
        completed_at=fetch.completed_at,
        http_status=fetch.http_status,
        byte_count=fetch.byte_count,
        server_date=fetch.server_date,
        error_text=None,
        raw_ref=_raw_ref(settings, path),
        outcome="success",
        # A cut-off reply is not a complete check, so it must not narrow later windows.
        is_source_success=not result.truncated,
        gdelt_interval=None,
    )
    notes = {
        "excluded_publisher_records": result.excluded_count,
        "unusable_records": result.unusable_count,
    }
    if result.truncated:
        notes["truncated"] = 1
    new_rows = store.record_success_with_items(row, result.items, notes=notes)
    return SourceOutcome(
        source_id=source_id, ok=True, new_rows=new_rows, error=None, fetch_ids=(fetch_id,)
    )


def collect_once(
    *,
    settings: EventsSettings,
    transport: httpx.BaseTransport | None = None,
    clock: Clock = system_clock,
    monotonic: Monotonic = SYSTEM_MONOTONIC,
    sleep: Sleeper = SYSTEM_SLEEP,
    sources: Sequence[str] | None = None,
) -> CollectReport:
    """Makes one pass over the requested (default: all registered) sources, in register order."""
    requested = list(sources) if sources is not None else list(SOURCE_IDS)
    for source_id in requested:
        get_source(source_id)

    settings.raw_root.mkdir(parents=True, exist_ok=True)
    outcomes: list[SourceOutcome] = []
    with EventStore(settings.db_path) as store, EventsHttpClient(
        settings=settings, transport=transport, clock=clock, monotonic=monotonic, sleep=sleep
    ) as client:
        for source_id in requested:
            entry = get_source(source_id)
            try:
                if entry.kind == "gdelt_export":
                    outcome = _collect_gdelt(
                        store, settings, client, source_id, clock, monotonic
                    )
                elif entry.kind == "gdelt_doc":
                    outcome = _collect_gdelt_doc(store, settings, client, source_id, clock)
                else:
                    outcome = _collect_rss(store, settings, client, source_id)
            except Exception as exc:
                outcomes.append(
                    SourceOutcome(
                        source_id=source_id,
                        ok=False,
                        new_rows=0,
                        error=f"{type(exc).__name__}: {exc}",
                        fetch_ids=(),
                    )
                )
                continue
            outcomes.append(outcome)

    return CollectReport(outcomes=tuple(outcomes))
