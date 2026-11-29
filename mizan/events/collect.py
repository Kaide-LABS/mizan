"""One pass over the register: ``collect_once``.

Implements PHASE_1_SPEC.md "mizan/events/collect.py". Each source runs inside its own exception
boundary so one source failing never stops the others.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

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
    extract_export_csv,
    parse_export_rows,
    parse_listing,
    verify_export,
)
from mizan.events.http import EventsHttpClient, FetchResult
from mizan.events.rawcache import safe_raw_path, write_raw
from mizan.events.register import SOURCE_IDS, get_source
from mizan.events.safe_xml import FeedParseError, UnsafeXmlError, parse_feed
from mizan.events.settings import EventsSettings
from mizan.events.store import AttemptRow, EventStore


class SourceOutcome(MizanBaseModel):
    """The result of collecting one source during a pass."""

    source_id: str
    ok: bool
    new_rows: int
    error: str | None
    fetch_ids: tuple[int, ...]


class CollectReport(MizanBaseModel):
    """The result of one full ``collect_once`` pass."""

    outcomes: tuple[SourceOutcome, ...]

    @property
    def all_ok(self) -> bool:
        """``True`` exactly when every source outcome was ``ok``."""
        return all(outcome.ok for outcome in self.outcomes)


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
    return path.relative_to(settings.db_path.parent).as_posix()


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
    if prev is None:
        return None
    completed_naive = to_naive_utc(completed_at)
    if completed_naive <= prev:
        return (
            "local clock is earlier than (or equal to) the previous success "
            f"({completed_naive!r} <= {prev!r})"
        )
    return None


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
    store: EventStore, settings: EventsSettings, client: EventsHttpClient, source_id: str
) -> SourceOutcome:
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

    export_fetch_id = store.next_fetch_id()
    export_fetch = client.fetch(source_id, listing_entry.url)
    export_raw_ref = _cache_fetch_body(
        store, settings, export_fetch, export_fetch_id, "zip", gzip_compress=False
    )
    fetch_ids = (listing_fetch_id, export_fetch_id)

    if not export_fetch.ok:
        error_text = export_fetch.error or "unknown fetch error"
        store.record_attempt(
            _failure_row(
                export_fetch, export_fetch_id, "gdelt_export", export_raw_ref,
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
                export_fetch, export_fetch_id, "gdelt_export", export_raw_ref,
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
                export_fetch, export_fetch_id, "gdelt_export", export_raw_ref,
                error_text=error_text, gdelt_interval=listing_entry.interval,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=error_text, fetch_ids=fetch_ids
        )

    clock_error = _clock_regression_error(store, source_id, export_fetch.completed_at)
    if clock_error is not None:
        store.record_attempt(
            _failure_row(
                export_fetch, export_fetch_id, "gdelt_export", export_raw_ref,
                error_text=clock_error, gdelt_interval=listing_entry.interval,
            )
        )
        return SourceOutcome(
            source_id=source_id, ok=False, new_rows=0, error=clock_error, fetch_ids=fetch_ids
        )

    row = AttemptRow(
        fetch_id=export_fetch_id,
        source_id=source_id,
        request_kind="gdelt_export",
        url=export_fetch.url,
        started_at=export_fetch.started_at,
        completed_at=export_fetch.completed_at,
        http_status=export_fetch.http_status,
        byte_count=export_fetch.byte_count,
        server_date=export_fetch.server_date,
        error_text=None,
        raw_ref=export_raw_ref,
        outcome="success",
        is_source_success=True,
        gdelt_interval=listing_entry.interval,
    )
    new_rows = store.record_success_with_items(row, items)
    return SourceOutcome(
        source_id=source_id, ok=True, new_rows=new_rows, error=None, fetch_ids=fetch_ids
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
                    outcome = _collect_gdelt(store, settings, client, source_id)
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
