"""Tests for mizan/cli/events.py (AC 1, collect part)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from mizan.cli.events import run_collect
from mizan.cli.main import build_parser
from tests.events.helpers import (
    FakeClock,
    FakeMonotonic,
    FakeSleep,
    full_router,
    gdelt_row,
    make_export_zip,
    make_listing,
)

FIXTURES = Path(__file__).parent.parent / "fixtures" / "events"
INTERVAL = "20261128231500"


def test_help_exits_zero_with_usage(capsys: pytest.CaptureFixture[str]) -> None:
    parser = build_parser()
    with pytest.raises(SystemExit) as exc_info:
        parser.parse_args(["events-collect", "--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "usage:" in out


def test_run_collect_with_full_router_returns_zero(tmp_path: Path) -> None:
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
        ["events-collect", "--events-db-path", str(tmp_path / "events.duckdb")]
    )
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    exit_code = run_collect(
        args, transport=router.transport(), clock=clock, monotonic=mono, sleep=FakeSleep(mono),
        environ={},
    )
    assert exit_code == 0
