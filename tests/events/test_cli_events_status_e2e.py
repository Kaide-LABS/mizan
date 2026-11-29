"""End-to-end CLI tests for `events-status` (AC 1 status half, full round trip)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mizan.cli.events import run_collect, run_status
from mizan.cli.main import build_parser
from mizan.events.register import SOURCE_IDS
from tests.events.helpers import FakeClock, full_router, gdelt_row, make_export_zip, make_listing

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "events"


def test_events_status_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_parser()
    with pytest.raises(SystemExit) as exc_info:
        parser.parse_args(["events-status", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "usage:" in captured.out


def test_full_round_trip_collect_then_status(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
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
    db_path = tmp_path / "events.duckdb"
    parser = build_parser()

    collect_args = parser.parse_args(
        ["events-collect", "--events-db-path", str(db_path)]
    )
    base = datetime(2026, 11, 28, 23, 15, tzinfo=UTC)
    clock = FakeClock(times=[base + timedelta(seconds=i) for i in range(20)])
    exit_code = run_collect(collect_args, transport=router.transport(), clock=clock, environ={})
    assert exit_code == 0

    status_args = parser.parse_args(["events-status", "--events-db-path", str(db_path)])
    exit_code = run_status(status_args, environ={})
    assert exit_code == 0
    captured = capsys.readouterr()
    for source_id in SOURCE_IDS:
        assert source_id in captured.out


def test_live_window_threshold_changes_output_not_exit_code_or_statement_position(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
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
    db_path = tmp_path / "events.duckdb"
    parser = build_parser()

    collect_args = parser.parse_args(
        ["events-collect", "--events-db-path", str(db_path)]
    )
    base = datetime(2026, 11, 28, 23, 15, tzinfo=UTC)
    clock = FakeClock(times=[base + timedelta(seconds=i) for i in range(20)])
    run_collect(collect_args, transport=router.transport(), clock=clock, environ={})

    changed_fed_body = (
        (FIXTURES / "fed_press_all.xml")
        .read_bytes()
        .replace(
            b"<title>Federal Reserve issues FOMC statement</title>",
            b"<title>Federal Reserve issues updated FOMC statement</title>",
            1,
        )
    )
    router2 = full_router(
        gdelt_listing=listing,
        gdelt_export=export_zip,
        gdelt_interval=interval,
        fed_body=changed_fed_body,
        sec_body=(FIXTURES / "sec_pressreleases.rss").read_bytes(),
        ecb_body=(FIXTURES / "ecb_press.xml").read_bytes(),
        eia_body=(FIXTURES / "eia_todayinenergy.xml").read_bytes(),
    )
    clock2 = FakeClock(times=[base + timedelta(seconds=100 + i) for i in range(20)])
    run_collect(collect_args, transport=router2.transport(), clock=clock2, environ={})

    status_args_no_threshold = parser.parse_args(
        ["events-status", "--events-db-path", str(db_path)]
    )
    status_args_threshold = parser.parse_args(
        [
            "events-status",
            "--events-db-path",
            str(db_path),
            "--live-window-threshold",
            "3600.0",
        ]
    )

    exit_a = run_status(status_args_no_threshold, environ={})
    out_a = capsys.readouterr().out
    exit_b = run_status(status_args_threshold, environ={})
    out_b = capsys.readouterr().out

    assert exit_a == 0
    assert exit_b == 0
    assert out_a.index("Staleness statement") < out_a.index("== ")
    assert out_b.index("Staleness statement") < out_b.index("== ")
    assert "live_at_or_under_threshold" in out_b
    assert "live_at_or_under_threshold" not in out_a
