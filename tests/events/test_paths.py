"""Raw-cache path-safety tests (AC 20)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest

from mizan.events.collect import collect_once
from mizan.events.rawcache import UnsafeCachePathError, safe_raw_path
from mizan.events.settings import EventsSettings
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


def test_collect_with_traversal_guid_keeps_all_files_inside_raw_root(
    settings: EventsSettings, tmp_path: Path
) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing,
        gdelt_export=zip_bytes,
        gdelt_interval=INTERVAL,
        fed_body=(FIXTURES / "rss_traversal_guid.xml").read_bytes(),
        sec_body=(FIXTURES / "sec_pressreleases.rss").read_bytes(),
        ecb_body=(FIXTURES / "ecb_press.xml").read_bytes(),
        eia_body=(FIXTURES / "eia_todayinenergy.xml").read_bytes(),
    )
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=mono, sleep=FakeSleep(mono),
    )

    raw_root_resolved = settings.raw_root.resolve()
    events_dir_resolved = (tmp_path / "events").resolve()
    found_any = False
    for path in tmp_path.rglob("*"):
        if path.is_file():
            found_any = True
            resolved = path.resolve()
            resolved.relative_to(events_dir_resolved)  # raises ValueError if outside
            if "raw" in resolved.relative_to(events_dir_resolved).parts:
                resolved.relative_to(raw_root_resolved)
    assert found_any

    con = duckdb.connect(str(settings.db_path), read_only=True)
    rows = con.execute(
        "SELECT item_id FROM event_items WHERE source_id='fed'"
    ).fetchall()
    con.close()
    item_ids = {r[0] for r in rows}
    assert "../../../../outside/evil" in item_ids
    assert "..\\..\\evil" in item_ids


@pytest.mark.parametrize(
    ("source_id", "fetch_id", "ext"),
    [
        ("../x", 1, "zip"),
        ("gdelt/../../x", 1, "zip"),
        ("gdelt", 1, "../zip"),
    ],
)
def test_safe_raw_path_rejects_unsafe_inputs(
    tmp_path: Path, source_id: str, fetch_id: int, ext: str
) -> None:
    with pytest.raises(UnsafeCachePathError):
        safe_raw_path(tmp_path / "raw", source_id, fetch_id, ext)
