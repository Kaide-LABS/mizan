"""Late GDELT export files: retried within bounds, marked late, window never understated."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import cache

import duckdb

from mizan.events.collect import CollectReport, collect_once
from mizan.events.settings import EventsSettings
from mizan.events.status import compute_status, format_status
from mizan.events.store import EventStore
from tests.events.helpers import (
    GDELT_HOST,
    FakeMonotonic,
    FakeSleep,
    Router,
    gdelt_row,
    make_export_zip,
    make_listing,
)

LISTING_URL = f"https://{GDELT_HOST}/gdeltv2/lastupdate.txt"
START = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def _interval(n: int) -> str:
    return (START + timedelta(minutes=15 * n)).strftime("%Y%m%d%H%M%S")


def _export_url(n: int) -> str:
    return f"https://{GDELT_HOST}/gdeltv2/{_interval(n)}.export.CSV.zip"


@cache  # a zip embeds the time it was built; a later pass must see the same bytes
def _zip(n: int) -> bytes:
    return make_export_zip([gdelt_row(str(1000 + n), _interval(n), f"http://example.test/{n}")])


def _pass(
    settings: EventsSettings, listed: int, published: set[int], *, minutes: float | None = None
) -> tuple[CollectReport, Router]:
    """One GDELT pass: ``listed`` is the newest interval, ``published`` the files that exist."""
    now = START + timedelta(minutes=15 * listed + 2 if minutes is None else minutes)
    router = Router()
    router.set_response(LISTING_URL, content=make_listing(_zip(listed), _interval(listed)))
    for n in range(listed + 1):
        if n in published:
            router.set_response(_export_url(n), content=_zip(n))
        else:
            router.set_response(_export_url(n), status_code=404)
    mono = FakeMonotonic()
    report = collect_once(
        settings=settings, transport=router.transport(), clock=lambda: now,
        monotonic=mono, sleep=FakeSleep(mono), sources=["gdelt"],
    )
    return report, router


def _rows(settings: EventsSettings, sql: str) -> list[tuple[object, ...]]:
    con = duckdb.connect(str(settings.db_path), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _item(settings: EventsSettings, n: int) -> tuple[object, ...]:
    rows = _rows(
        settings,
        "SELECT i.first_seen_at, i.previous_success_at, i.present_at_first_collection, "
        "f.request_kind, f.is_source_success FROM event_items i "
        f"JOIN fetch_attempts f USING (fetch_id) WHERE i.item_id = '{1000 + n}'",
    )
    assert len(rows) == 1
    return rows[0]


def _at(minutes: float) -> datetime:
    return (START + timedelta(minutes=minutes)).replace(tzinfo=None)


def test_late_file_is_marked_and_windowed_from_before_its_first_listing(
    settings: EventsSettings,
) -> None:
    _pass(settings, 0, {0})  # minute 2: succeeds
    failed, _ = _pass(settings, 1, {0})  # minute 17: listed, not published
    assert not failed.all_ok
    _pass(settings, 2, {0, 2})  # minute 32: newer file succeeds, file 1 still missing
    report, _ = _pass(settings, 3, {0, 1, 2, 3})  # minute 47: file 1 has appeared

    assert report.all_ok
    first_seen, window_start, at_first, kind, counts = _item(settings, 1)
    assert first_seen == _at(47)  # the time it was really collected
    # Not the first listing (minute 17) and not the later success (minute 32 or 47).
    assert window_start == _at(2)
    assert (at_first, kind, counts) == (False, "gdelt_export_late", False)
    # An on-time file keeps the ordinary rule and marking.
    assert _item(settings, 3)[1:4] == (_at(32), False, "gdelt_export")


def test_retry_does_not_count_as_a_check_for_later_items(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    _pass(settings, 2, {0, 1})  # file 2 fails, file 1 is retried successfully
    _pass(settings, 3, {0, 1, 2, 3})
    # File 3's window starts at the last real check (minute 2), not at the retry (minute 32).
    assert _item(settings, 3)[1] == _at(2)


def test_file_still_listed_on_the_next_pass_is_marked_late(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    _pass(settings, 1, {0, 1}, minutes=32)
    first_seen, window_start, _, kind, counts = _item(settings, 1)
    assert (first_seen, window_start) == (_at(32), _at(2))
    assert (kind, counts) == ("gdelt_export_late", True)


def test_file_missing_on_the_very_first_pass_was_never_observed_live(
    settings: EventsSettings,
) -> None:
    _pass(settings, 0, set())
    _pass(settings, 1, {0, 1})
    _, window_start, at_first, kind, _ = _item(settings, 0)
    assert (window_start, at_first, kind) == (None, True, "gdelt_export_late")


def test_retries_per_pass_are_capped_and_rotate(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    for n in range(1, 6):
        _pass(settings, n, {0})
    capped = settings.model_copy(update={"gdelt_retry_max_per_pass": 2})
    _, router = _pass(capped, 6, {0, 6})
    first = [u for u in router.requested_urls if u not in (LISTING_URL, _export_url(6))]
    _, router = _pass(capped, 7, {0, 6, 7})
    second = [u for u in router.requested_urls if u not in (LISTING_URL, _export_url(7))]
    assert len(first) == len(second) == 2
    assert not set(first) & set(second)  # one missing file cannot starve the others


def test_failed_retry_does_not_fail_the_pass(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    report, router = _pass(settings, 2, {0, 2})
    assert _export_url(1) in router.requested_urls
    assert report.all_ok


def test_files_older_than_the_age_cap_are_not_retried(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    _, router = _pass(settings, 2, {0, 1, 2}, minutes=17 + 24 * 60 + 1)
    assert _export_url(1) not in router.requested_urls


def test_never_listed_intervals_are_not_requested(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _, router = _pass(settings, 5, {0, 5})  # intervals 1-4 were never listed to us
    assert router.requested_urls == [LISTING_URL, _export_url(5)]


def test_retried_file_must_match_the_listed_checksum(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    router = Router()
    router.set_response(LISTING_URL, content=make_listing(_zip(2), _interval(2)))
    router.set_response(_export_url(2), content=_zip(2))
    router.set_response(_export_url(1), content=_zip(9))
    mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(),
        clock=lambda: START + timedelta(minutes=32),
        monotonic=mono, sleep=FakeSleep(mono), sources=["gdelt"],
    )
    assert _rows(settings, "SELECT count(*) FROM event_items WHERE item_id = '1009'") == [(0,)]
    errors = _rows(
        settings,
        "SELECT error_text FROM fetch_attempts WHERE request_kind = 'gdelt_export_late'",
    )
    assert len(errors) == 1
    assert "mismatch" in str(errors[0][0])


def test_retry_with_a_clock_behind_its_window_is_a_failure(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})  # success at minute 2
    _pass(settings, 1, {0})
    _pass(settings, 2, {0, 1, 2}, minutes=1)  # clock jumped back before the window start
    assert _rows(settings, "SELECT count(*) FROM event_items WHERE item_id = '1001'") == [(0,)]


def test_missing_cached_listing_skips_the_retry(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    for path in (settings.raw_root / "gdelt").glob("*.txt.gz"):
        path.unlink()
    report, router = _pass(settings, 2, {0, 1, 2})
    assert report.all_ok
    assert _export_url(1) not in router.requested_urls


def test_status_reports_late_files_and_closes_the_gap(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    _pass(settings, 1, {0})
    _pass(settings, 2, {0, 2})
    with EventStore(settings.db_path, read_only=True) as store:
        before = compute_status(store, settings).sources[0]
    assert len(before.gdelt_gaps) == 1
    _pass(settings, 3, {0, 1, 2, 3})
    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)
    after = report.sources[0]
    assert after.gdelt_gaps == ()
    assert (after.late_fetch_count, after.late_item_count) == (1, 1)
    assert "late_fetches=1 late_items=1" in format_status(report)
