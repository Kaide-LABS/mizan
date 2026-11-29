"""Failure-path tests through collect_once and run_collect (AC 6, 15)."""

from __future__ import annotations

import io
import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx
import pytest

from mizan.cli.events import run_collect
from mizan.cli.main import build_parser
from mizan.events.collect import CollectReport, collect_once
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


def _bodies() -> dict[str, bytes]:
    return {
        "fed_body": (FIXTURES / "fed_press_all.xml").read_bytes(),
        "sec_body": (FIXTURES / "sec_pressreleases.rss").read_bytes(),
        "ecb_body": (FIXTURES / "ecb_press.xml").read_bytes(),
        "eia_body": (FIXTURES / "eia_todayinenergy.xml").read_bytes(),
    }


def _run(settings: EventsSettings, router: Router) -> CollectReport:
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    return collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=mono, sleep=FakeSleep(mono),
    )


@pytest.mark.parametrize("corrupt", ["md5", "size"])
def test_gdelt_listing_mismatch_fails_closed(settings: EventsSettings, corrupt: str) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    if corrupt == "md5":
        listing = make_listing(zip_bytes, INTERVAL, md5="0" * 32)
        expect = "md5 mismatch"
    else:
        listing = make_listing(zip_bytes, INTERVAL, size=len(zip_bytes) + 1)
        expect = "size mismatch"

    router = full_router(
        gdelt_listing=listing, gdelt_export=zip_bytes, gdelt_interval=INTERVAL, **_bodies()
    )
    report = _run(settings, router)
    assert report.all_ok is False

    con = duckdb.connect(str(settings.db_path), read_only=True)
    gdelt_rows = con.execute(
        "SELECT count(*) FROM event_items WHERE source_id='gdelt'"
    ).fetchone()
    attempt = con.execute(
        "SELECT outcome, error_text FROM fetch_attempts WHERE request_kind='gdelt_export'"
    ).fetchone()
    other_counts = con.execute(
        "SELECT source_id, count(*) FROM event_items WHERE source_id != 'gdelt' "
        "GROUP BY source_id"
    ).fetchall()
    con.close()

    assert gdelt_rows is not None
    assert gdelt_rows[0] == 0
    assert attempt is not None
    assert attempt[0] == "failure"
    assert attempt[1] is not None
    assert expect in attempt[1]
    assert {r[0] for r in other_counts} == {"fed", "sec", "ecb", "eia"}
    assert all(r[1] > 0 for r in other_counts)


def test_fed_http_500_records_status_date_and_raw_ref(settings: EventsSettings) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing, gdelt_export=zip_bytes, gdelt_interval=INTERVAL, **_bodies()
    )
    router.responses["https://www.federalreserve.gov/feeds/press_all.xml"] = httpx.Response(
        500, content=b"server error",
        headers={"Date": "Sat, 28 Nov 2026 23:40:00 GMT"},
    )
    _run(settings, router)

    con = duckdb.connect(str(settings.db_path), read_only=True)
    row = con.execute(
        "SELECT http_status, server_date, error_text, raw_ref FROM fetch_attempts "
        "WHERE source_id='fed'"
    ).fetchone()
    con.close()
    assert row is not None
    assert row[0] == 500
    assert row[1] == "Sat, 28 Nov 2026 23:40:00 GMT"
    assert row[2] is not None
    assert row[3] is not None
    raw_path = settings.db_path.parent / row[3]
    assert raw_path.exists()


def test_sec_connect_error_others_still_succeed_and_exit_nonzero(tmp_path: Path) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing, gdelt_export=zip_bytes, gdelt_interval=INTERVAL, **_bodies()
    )
    router.set_raise(
        "https://www.sec.gov/news/pressreleases.rss", httpx.ConnectError("boom")
    )
    parser = build_parser()
    db_path = tmp_path / "events.duckdb"
    args = parser.parse_args(["events-collect", "--events-db-path", str(db_path)])
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()

    captured_err = io.StringIO()
    old_stderr = sys.stderr
    sys.stderr = captured_err
    try:
        exit_code = run_collect(
            args, transport=router.transport(), clock=clock, monotonic=mono,
            sleep=FakeSleep(mono), environ={},
        )
    finally:
        sys.stderr = old_stderr

    assert exit_code == 1
    stderr_text = captured_err.getvalue()
    assert "FAILED source=sec" in stderr_text

    con = duckdb.connect(str(db_path), read_only=True)
    sec_attempt = con.execute(
        "SELECT http_status, error_text FROM fetch_attempts WHERE source_id='sec'"
    ).fetchone()
    other_counts = con.execute(
        "SELECT source_id, count(*) FROM event_items WHERE source_id != 'sec' GROUP BY source_id"
    ).fetchall()
    con.close()
    assert sec_attempt is not None
    assert sec_attempt[0] is None
    assert sec_attempt[1] is not None
    assert "ConnectError" in sec_attempt[1]
    assert {r[0] for r in other_counts} == {"fed", "ecb", "eia", "gdelt"}


def test_fed_http_500_and_sec_connect_error_both_named_in_stderr(tmp_path: Path) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing, gdelt_export=zip_bytes, gdelt_interval=INTERVAL, **_bodies()
    )
    router.responses["https://www.federalreserve.gov/feeds/press_all.xml"] = httpx.Response(
        500, content=b"server error"
    )
    router.set_raise(
        "https://www.sec.gov/news/pressreleases.rss", httpx.ConnectError("boom")
    )
    parser = build_parser()
    db_path = tmp_path / "events.duckdb"
    args = parser.parse_args(["events-collect", "--events-db-path", str(db_path)])
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()

    captured_err = io.StringIO()
    old_stderr = sys.stderr
    sys.stderr = captured_err
    try:
        exit_code = run_collect(
            args, transport=router.transport(), clock=clock, monotonic=mono,
            sleep=FakeSleep(mono), environ={},
        )
    finally:
        sys.stderr = old_stderr

    assert exit_code == 1
    stderr_text = captured_err.getvalue()
    assert "FAILED source=fed" in stderr_text
    assert "FAILED source=sec" in stderr_text


def test_3xx_redirect_is_a_failed_attempt_with_exactly_one_request(
    settings: EventsSettings,
) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing, gdelt_export=zip_bytes, gdelt_interval=INTERVAL, **_bodies()
    )
    router.responses["https://www.ecb.europa.eu/rss/press.html"] = httpx.Response(
        302, content=b"", headers={"Location": "https://www.ecb.europa.eu/rss/elsewhere.html"}
    )
    _run(settings, router)

    requests_to_ecb = [
        r for r in router.requests if str(r.url) == "https://www.ecb.europa.eu/rss/press.html"
    ]
    assert len(requests_to_ecb) == 1
    assert not any(
        "elsewhere" in str(r.url) for r in router.requests
    )

    con = duckdb.connect(str(settings.db_path), read_only=True)
    row = con.execute(
        "SELECT outcome, error_text FROM fetch_attempts WHERE source_id='ecb'"
    ).fetchone()
    con.close()
    assert row is not None
    assert row[0] == "failure"
    assert row[1] is not None
    assert "redirect" in row[1]
