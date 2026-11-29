"""End-to-end CLI tests for `events-collect` (AC 21)."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mizan.cli.events import run_collect
from mizan.cli.main import build_parser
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


def _full_router_and_args(
    tmp_path: Path, extra_args: list[str]
) -> tuple[Router, argparse.Namespace]:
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
    parser = build_parser()
    args = parser.parse_args(
        ["events-collect", "--events-db-path", str(tmp_path / "events.duckdb"), *extra_args]
    )
    return router, args


def test_cli_user_agent_override_is_sent_on_every_request(tmp_path: Path) -> None:
    router, args = _full_router_and_args(tmp_path, ["--user-agent", "custom-agent/1"])
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    exit_code = run_collect(
        args, transport=router.transport(), clock=clock, monotonic=mono,
        sleep=FakeSleep(mono), environ={},
    )
    assert exit_code == 0
    assert router.requests
    for request in router.requests:
        assert request.headers["user-agent"] == "custom-agent/1"


def test_env_var_user_agent_used_when_no_cli_option(tmp_path: Path) -> None:
    router, args = _full_router_and_args(tmp_path, [])
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    exit_code = run_collect(
        args, transport=router.transport(), clock=clock, monotonic=mono,
        sleep=FakeSleep(mono), environ={"MIZAN_EVENTS_USER_AGENT": "env-agent/2"},
    )
    assert exit_code == 0
    for request in router.requests:
        assert request.headers["user-agent"] == "env-agent/2"


def test_all_success_run_returns_zero_and_lists_an_ok_line_per_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    router, args = _full_router_and_args(tmp_path, [])
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    exit_code = run_collect(
        args, transport=router.transport(), clock=clock, monotonic=mono,
        sleep=FakeSleep(mono), environ={},
    )
    assert exit_code == 0
    out = capsys.readouterr().out
    ok_lines = [line for line in out.splitlines() if "ok new_rows=" in line]
    assert len(ok_lines) == 6


def test_newline_in_user_agent_halts_with_exit_one(tmp_path: Path) -> None:
    router, args = _full_router_and_args(tmp_path, ["--user-agent", "bad\nagent"])
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    exit_code = run_collect(
        args, transport=router.transport(), clock=clock, monotonic=mono,
        sleep=FakeSleep(mono), environ={},
    )
    assert exit_code == 1
    assert router.requests == []
