"""Tests for mizan/events/status.py: AC 16, 17, R5, R12, R14, R15, R16."""

from __future__ import annotations

import ast
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from mizan.cli.main import build_parser
from mizan.events.collect import collect_once
from mizan.events.settings import EventsSettings
from mizan.events.status import _item_count, _recent_failures, compute_status, format_status
from mizan.events.store import AttemptRow, EventStore
from tests.events.helpers import (
    FakeClock,
    Router,
    full_router,
    gdelt_row,
    make_export_zip,
    make_listing,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events"


def _run(settings: EventsSettings, router: Router, clock: FakeClock) -> None:
    collect_once(settings=settings, transport=router.transport(), clock=clock, sources=None)


def _basic_router() -> tuple[Router, str]:
    interval = "20261128231500"
    export_zip = make_export_zip([gdelt_row("1", interval, "https://example.com/a")])
    listing = make_listing(export_zip, interval)
    router = full_router(
        gdelt_listing=listing,
        gdelt_export=export_zip,
        gdelt_interval=interval,
        fed_body=(FIXTURES / "fed_press_all.xml").read_bytes(),
        sec_body=(FIXTURES / "sec_pressreleases.rss").read_bytes(),
        ecb_body=(FIXTURES / "ecb_press.xml").read_bytes(),
        eia_body=(FIXTURES / "eia_todayinenergy.xml").read_bytes(),
    )
    return router, interval


def test_compute_status_counts_last_success_and_failures(settings: EventsSettings) -> None:
    router, _ = _basic_router()
    clock = FakeClock(start=datetime(2026, 11, 28, 23, 15, tzinfo=UTC), increment_seconds=1.0)
    _run(settings, router, clock)

    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings, clock=FakeClock(start=datetime(2026, 11, 29, 0, 0, tzinfo=UTC)))  # noqa: E501

    by_id = {s.source_id: s for s in report.sources}
    assert by_id["fed"].item_count > 0
    assert by_id["fed"].last_success_at is not None
    assert by_id["fed"].recent_failures == ()

    text = format_status(report)
    assert "Staleness statement" in text


def test_recent_failures_record_http_500_and_md5_mismatch(
    settings: EventsSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    router, interval = _basic_router()
    router.responses["https://www.federalreserve.gov/feeds/press_all.xml"] = httpx.Response(
        500, content=b"server error"
    )
    router.responses[f"https://data.gdeltproject.org/gdeltv2/{interval}.export.CSV.zip"] = (
        httpx.Response(200, content=b"not-the-real-zip-bytes")
    )
    clock = FakeClock(start=datetime(2026, 11, 28, 23, 15, tzinfo=UTC), increment_seconds=1.0)
    collect_once(settings=settings, transport=router.transport(), clock=clock, sources=None)

    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)

    by_id = {s.source_id: s for s in report.sources}
    assert by_id["fed"].item_count == 0
    assert len(by_id["fed"].recent_failures) == 1
    assert by_id["fed"].recent_failures[0].http_status == 500
    assert len(by_id["gdelt"].recent_failures) == 1
    assert by_id["gdelt"].recent_failures[0].error_text is not None


def test_staleness_statement_precedes_any_table_with_and_without_threshold(
    settings: EventsSettings,
) -> None:
    router, _ = _basic_router()
    clock = FakeClock(start=datetime(2026, 11, 28, 23, 15, tzinfo=UTC), increment_seconds=1.0)
    _run(settings, router, clock)
    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)

    for threshold in (None, 3600.0):
        text = format_status(report, live_window_threshold_seconds=threshold)
        statement_pos = text.index("Staleness statement")
        first_table_pos = text.index("== ")
        assert statement_pos < first_table_pos


def test_gdelt_gap_with_one_skipped_interval_reports_missing_count_two(
    settings: EventsSettings,
) -> None:
    intervals = ["20261128000000", "20261128001500", "20261128010000"]
    export_zip = make_export_zip([gdelt_row("1", intervals[0], "https://example.com/a")])
    router = Router()
    clock_times = []
    for i, interval in enumerate(intervals):
        listing = make_listing(export_zip, interval)
        router.set_response(
            "https://data.gdeltproject.org/gdeltv2/lastupdate.txt", content=listing
        )
        router.set_response(
            f"https://data.gdeltproject.org/gdeltv2/{interval}.export.CSV.zip",
            content=export_zip,
        )
        clock_times.append(
            datetime(2026, 11, 28, 0, 0, tzinfo=UTC) + timedelta(minutes=15 * i + 1)
        )
        collect_once(
            settings=settings,
            transport=router.transport(),
            clock=FakeClock(times=[clock_times[-1], clock_times[-1]]),
            sources=["gdelt"],
        )

    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)
    gdelt = next(s for s in report.sources if s.source_id == "gdelt")
    assert len(gdelt.gdelt_gaps) == 1
    assert gdelt.gdelt_gaps[0].missing_count == 2


def test_trailing_gap_seconds_distinct_from_gdelt_gaps(settings: EventsSettings) -> None:
    interval = "20261128000000"
    export_zip = make_export_zip([gdelt_row("1", interval, "https://example.com/a")])
    listing = make_listing(export_zip, interval)
    router = Router()
    router.set_response("https://data.gdeltproject.org/gdeltv2/lastupdate.txt", content=listing)
    router.set_response(
        f"https://data.gdeltproject.org/gdeltv2/{interval}.export.CSV.zip", content=export_zip
    )
    base = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)
    collect_once(
        settings=settings,
        transport=router.transport(),
        clock=FakeClock(times=[base, base]),
        sources=["gdelt"],
    )

    with EventStore(settings.db_path, read_only=True) as store:
        later = base + timedelta(days=2)
        report = compute_status(store, settings, clock=FakeClock(times=[later]))
    gdelt = next(s for s in report.sources if s.source_id == "gdelt")
    assert gdelt.gdelt_gaps == ()
    assert gdelt.trailing_gap_seconds is not None
    assert abs(gdelt.trailing_gap_seconds - 2 * 86400) < 2


def test_window_stats_excludes_present_at_first_collection(settings: EventsSettings) -> None:
    router, _ = _basic_router()
    base = datetime(2026, 11, 28, 23, 15, tzinfo=UTC)
    _run(settings, router, FakeClock(times=[base + timedelta(seconds=i) for i in range(20)]))

    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)
    fed = next(s for s in report.sources if s.source_id == "fed")
    assert fed.window_seconds is None
    assert fed.item_count > 0


def test_db_size_and_raw_cache_size_grow_through_run_status(
    settings: EventsSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mizan.cli.events import run_status

    router, _ = _basic_router()
    base = datetime(2026, 11, 28, 23, 15, tzinfo=UTC)
    _run(settings, router, FakeClock(times=[base + timedelta(seconds=i) for i in range(20)]))

    parser = build_parser()
    args = parser.parse_args(["events-status", "--events-db-path", str(settings.db_path)])

    first_size = settings.raw_root
    raw_size_before = sum(p.stat().st_size for p in first_size.rglob("*") if p.is_file())
    exit_code = run_status(args, environ={})
    assert exit_code == 0

    router2, _ = _basic_router()
    _run(
        settings,
        router2,
        FakeClock(times=[base + timedelta(seconds=100 + i) for i in range(20)]),
    )
    raw_size_after = sum(p.stat().st_size for p in first_size.rglob("*") if p.is_file())
    assert raw_size_after >= raw_size_before
    assert settings.db_path.stat().st_size > 0


def test_run_status_missing_db_halts_and_creates_nothing(
    tmp_path: Path,
) -> None:
    from mizan.cli.events import run_status

    parser = build_parser()
    missing_path = tmp_path / "no_such.duckdb"
    args = parser.parse_args(["events-status", "--events-db-path", str(missing_path)])

    exit_code = run_status(args, environ={})
    assert exit_code == 1
    assert not missing_path.exists()


def test_status_module_has_no_write_sql_or_http_import() -> None:
    path = Path("mizan/events/status.py")
    text = path.read_text(encoding="utf-8")
    assert "httpx" not in text
    assert "mizan.events.http" not in text
    tree = ast.parse(text, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for token in ("INSERT ", "UPDATE ", "DELETE ", "CREATE ", "ALTER ", "DROP "):
                assert token not in node.value, f"{token!r} found in status.py"


def test_compute_status_source_id_is_parameterized_against_sql_injection(
    settings: EventsSettings,
) -> None:
    malicious_source_id = "o'r'1'='1"
    with EventStore(settings.db_path) as store:
        now = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)
        store.record_attempt(
            AttemptRow(
                fetch_id=store.next_fetch_id(),
                source_id="sec",
                request_kind="feed",
                url="https://www.sec.gov/news/pressreleases.rss",
                started_at=now,
                completed_at=now,
                http_status=500,
                byte_count=0,
                server_date=None,
                error_text="HTTP 500",
                raw_ref=None,
                outcome="failure",
                is_source_success=False,
                gdelt_interval=None,
            )
        )
    with EventStore(settings.db_path, read_only=True) as store:
        # a value containing a SQL metacharacter must never raise and must never match rows
        # belonging to other sources via string interpolation — it has to come back empty.
        assert _item_count(store, malicious_source_id) == 0
        assert _recent_failures(store, malicious_source_id, failure_limit=20) == ()
        report = compute_status(store, settings)
    assert report.sources


def test_all_failure_source_reports_zero_items_no_crash(settings: EventsSettings) -> None:
    with EventStore(settings.db_path) as store:
        now = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)
        store.record_attempt(
            AttemptRow(
                fetch_id=store.next_fetch_id(),
                source_id="sec",
                request_kind="feed",
                url="https://www.sec.gov/news/pressreleases.rss",
                started_at=now,
                completed_at=now,
                http_status=403,
                byte_count=0,
                server_date=None,
                error_text="HTTP 403",
                raw_ref=None,
                outcome="failure",
                is_source_success=False,
                gdelt_interval=None,
            )
        )
    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)
    sec = next(s for s in report.sources if s.source_id == "sec")
    assert sec.item_count == 0
    assert sec.window_seconds is None
    assert len(sec.recent_failures) == 1


def test_malformed_gdelt_interval_reports_warning_not_crash(settings: EventsSettings) -> None:
    with EventStore(settings.db_path) as store:
        now = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)
        store.record_attempt(
            AttemptRow(
                fetch_id=store.next_fetch_id(),
                source_id="gdelt",
                request_kind="gdelt_listing",
                url="https://data.gdeltproject.org/gdeltv2/lastupdate.txt",
                started_at=now,
                completed_at=now,
                http_status=200,
                byte_count=10,
                server_date=None,
                error_text=None,
                raw_ref=None,
                outcome="success",
                is_source_success=True,
                gdelt_interval="not-14-digits",
            )
        )
    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)
    gdelt = next(s for s in report.sources if s.source_id == "gdelt")
    assert gdelt.gdelt_gaps == ()
    assert gdelt.gdelt_interval_warning is not None
