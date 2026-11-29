"""Tests for mizan/events/collect.py through collect_once with a full fixture router (AC 5, 8,
9, 11, 12, 13, 14)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx

from mizan.events.collect import collect_once
from mizan.events.settings import EventsSettings
from tests.events.helpers import (
    FakeClock,
    FakeMonotonic,
    FakeSleep,
    Router,
    full_router,
    gdelt_row,
    make_export_zip,
    make_listing,
)

FIXTURES = Path(__file__).parent.parent / "fixtures" / "events"
INTERVAL = "20261128231500"


def _build_router() -> tuple[Router, bytes]:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing,
        gdelt_export=zip_bytes,
        gdelt_interval=INTERVAL,
        fed_body=(FIXTURES / "fed_press_all.xml").read_bytes(),
        sec_body=(FIXTURES / "sec_pressreleases.rss").read_bytes(),
        ecb_body=(FIXTURES / "ecb_press.xml").read_bytes(),
        eia_body=(FIXTURES / "eia_todayinenergy.xml").read_bytes(),
    )
    return router, zip_bytes


def test_only_export_url_requested_never_mentions_or_gkg(settings: EventsSettings) -> None:
    router, _ = _build_router()
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    _mono = FakeMonotonic()
    report = collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )
    urls = router.requested_urls
    assert f"https://data.gdeltproject.org/gdeltv2/{INTERVAL}.export.CSV.zip" in urls
    assert all("mentions" not in u and "gkg" not in u for u in urls)
    assert all(not u.startswith("http://") for u in urls)
    assert report.all_ok


def test_gdelt_first_seen_at_equals_fake_clock_time(settings: EventsSettings) -> None:
    router, _ = _build_router()
    fixed = datetime(2026, 11, 29, 3, 0, 0, tzinfo=UTC)
    clock = FakeClock(times=[fixed] * 20)
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )
    con = duckdb.connect(str(settings.db_path), read_only=True)
    row = con.execute(
        "SELECT first_seen_at FROM event_items WHERE source_id = 'gdelt' LIMIT 1"
    ).fetchone()
    con.close()
    assert row is not None
    assert row[0] == fixed.replace(tzinfo=None)


def test_double_run_is_idempotent_at_item_level(settings: EventsSettings) -> None:
    router, _ = _build_router()
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )
    con = duckdb.connect(str(settings.db_path), read_only=True)
    count_row_1 = con.execute("SELECT count(*) FROM event_items").fetchone()
    attempts_row_1 = con.execute("SELECT count(*) FROM fetch_attempts").fetchone()
    con.close()
    assert count_row_1 is not None
    assert attempts_row_1 is not None
    items_after_1 = count_row_1[0]
    attempts_after_1 = attempts_row_1[0]

    router2, _ = _build_router()
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router2.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )
    con = duckdb.connect(str(settings.db_path), read_only=True)
    count_row_2 = con.execute("SELECT count(*) FROM event_items").fetchone()
    attempts_row_2 = con.execute("SELECT count(*) FROM fetch_attempts").fetchone()
    con.close()
    assert count_row_2 is not None
    assert attempts_row_2 is not None
    items_after_2 = count_row_2[0]
    attempts_after_2 = attempts_row_2[0]

    assert items_after_2 == items_after_1
    assert attempts_after_2 > attempts_after_1


def test_changed_fed_item_creates_a_second_byte_identical_revision(
    settings: EventsSettings,
) -> None:
    router, _ = _build_router()
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )
    con = duckdb.connect(str(settings.db_path), read_only=True)
    before = con.execute(
        "SELECT raw_content, first_seen_at, content_hash FROM event_items "
        "WHERE source_id='fed' ORDER BY item_id LIMIT 1"
    ).fetchone()
    con.close()
    assert before is not None

    fed_body = (FIXTURES / "fed_press_all.xml").read_bytes()
    changed_fed_body = fed_body.replace(b"maintain the target range", b"raise the target range")
    router2, _ = _build_router()
    router2.responses["https://www.federalreserve.gov/feeds/press_all.xml"] = httpx.Response(
        200, content=changed_fed_body
    )
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router2.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )

    con = duckdb.connect(str(settings.db_path), read_only=True)
    rows = con.execute(
        "SELECT revision, raw_content, first_seen_at, content_hash FROM event_items "
        "WHERE source_id='fed' ORDER BY item_id, revision"
    ).fetchall()
    con.close()
    rev1 = next(r for r in rows if r[0] == 1)
    assert rev1[1] == before[0]
    assert rev1[2] == before[1]
    assert rev1[3] == before[2]
    assert any(r[0] == 2 for r in rows)


def test_present_at_first_collection_and_previous_success_at(settings: EventsSettings) -> None:
    router, _ = _build_router()
    t1 = datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC)
    clock = FakeClock(times=[t1] * 20)
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )

    con = duckdb.connect(str(settings.db_path), read_only=True)
    run1 = con.execute(
        "SELECT previous_success_at, present_at_first_collection FROM event_items "
        "WHERE source_id='fed'"
    ).fetchall()
    con.close()
    assert all(r[0] is None and r[1] for r in run1)

    router2, _ = _build_router()
    new_item_body = (FIXTURES / "fed_press_all.xml").read_bytes().replace(
        b"monetary20261128a", b"monetary20261129a"
    )
    router2.responses["https://www.federalreserve.gov/feeds/press_all.xml"] = httpx.Response(
        200, content=new_item_body
    )
    t2 = datetime(2026, 11, 29, 2, 0, 0, tzinfo=UTC)
    clock2 = FakeClock(times=[t2] * 20)
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router2.transport(), clock=clock2,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )

    con = duckdb.connect(str(settings.db_path), read_only=True)
    new_row = con.execute(
        "SELECT previous_success_at, present_at_first_collection FROM event_items "
        "WHERE source_id='fed' AND item_id LIKE '%monetary20261129a%'"
    ).fetchone()
    con.close()
    assert new_row is not None
    assert new_row[0] == t1.replace(tzinfo=None)
    assert new_row[1] is False


def test_eia_items_with_no_pubdate_store_null_publisher_timestamp(
    settings: EventsSettings,
) -> None:
    router, _ = _build_router()
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    _mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=_mono, sleep=FakeSleep(_mono),
    )
    con = duckdb.connect(str(settings.db_path), read_only=True)
    rows = con.execute(
        "SELECT publisher_timestamp FROM event_items WHERE source_id='eia'"
    ).fetchall()
    con.close()
    assert rows
    assert all(r[0] is None for r in rows)
