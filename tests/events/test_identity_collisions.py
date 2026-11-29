"""Closes Phase 1's identity-correction test gap (PHASE_2_SPEC.md Part A).

Proves the authoritative identity correction: within one response, two or more items that
share a base identity (guid, or link+timestamp) but differ in content are each additionally
keyed by their own content hash, so a byte-identical re-collection never adds a row even
through such a collision; a genuine duplicate (same base identity, same content) keeps one
shared ``item_id``. Also proves the ISO-8859-1 and UTF-8-BOM encoding fixtures decode without
raising and that ``raw_content`` is an exact slice of the original bytes.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb

from mizan.events.collect import collect_once
from mizan.events.safe_xml import parse_feed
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


def test_eia_shared_link_fixture_drops_nothing() -> None:
    body = (FIXTURES / "eia_shared_link.xml").read_bytes()
    items = parse_feed(body)
    assert len(items) == 7


def test_colliding_items_get_distinct_item_ids() -> None:
    body = (FIXTURES / "eia_shared_link.xml").read_bytes()
    items = parse_feed(body)
    seen: dict[str, str] = {}
    for item in items:
        if item.content_hash in seen:
            assert seen[item.content_hash] == item.item_id
        else:
            seen[item.content_hash] = item.item_id
    hash_to_id = {item.content_hash: item.item_id for item in items}
    ids_for_distinct_hashes = list(hash_to_id.values())
    assert len(ids_for_distinct_hashes) == len(set(ids_for_distinct_hashes))


def test_genuine_duplicate_pair_shares_one_item_id() -> None:
    body = (FIXTURES / "eia_shared_link.xml").read_bytes()
    items = parse_feed(body)
    by_content_hash: dict[str, list[str]] = {}
    for item in items:
        by_content_hash.setdefault(item.content_hash, []).append(item.item_id)
    duplicate_pairs = [ids for ids in by_content_hash.values() if len(ids) > 1]
    assert len(duplicate_pairs) == 1
    pair = duplicate_pairs[0]
    assert len(pair) == 2
    assert pair[0] == pair[1]


def test_duplicated_guid_with_different_content_gets_two_distinct_ids() -> None:
    body = (FIXTURES / "eia_shared_link.xml").read_bytes()
    items = parse_feed(body)
    guid_based = [item for item in items if item.item_id.startswith("eia-dup-guid-0001")]
    assert len(guid_based) == 2
    assert guid_based[0].item_id != guid_based[1].item_id
    assert guid_based[0].content_hash != guid_based[1].content_hash


def _build_eia_only_router() -> tuple[Router, bytes]:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing,
        gdelt_export=zip_bytes,
        gdelt_interval=INTERVAL,
        fed_body=(FIXTURES / "fed_press_all.xml").read_bytes(),
        sec_body=(FIXTURES / "sec_pressreleases.rss").read_bytes(),
        ecb_body=(FIXTURES / "ecb_press.xml").read_bytes(),
        eia_body=(FIXTURES / "eia_shared_link.xml").read_bytes(),
    )
    return router, zip_bytes


def test_colliding_eia_feed_collected_three_times_is_stable(settings: EventsSettings) -> None:
    clock = FakeClock(
        start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=3600.0
    )

    def _run_once() -> tuple[int, int]:
        router, _ = _build_eia_only_router()
        mono = FakeMonotonic()
        collect_once(
            settings=settings, transport=router.transport(), clock=clock,
            monotonic=mono, sleep=FakeSleep(mono),
        )
        con = duckdb.connect(str(settings.db_path), read_only=True)
        item_count = con.execute(
            "SELECT count(*) FROM event_items WHERE source_id = 'eia'"
        ).fetchone()
        attempt_count = con.execute(
            "SELECT count(*) FROM fetch_attempts WHERE source_id = 'eia'"
        ).fetchone()
        con.close()
        assert item_count is not None
        assert attempt_count is not None
        return int(item_count[0]), int(attempt_count[0])

    items_after_1, attempts_after_1 = _run_once()
    items_after_2, attempts_after_2 = _run_once()
    items_after_3, attempts_after_3 = _run_once()

    assert items_after_1 == items_after_2 == items_after_3
    assert attempts_after_1 == 1
    assert attempts_after_2 == 2
    assert attempts_after_3 == 3


def test_duplicated_guid_pair_produces_two_rows_each_revision_one(
    settings: EventsSettings,
) -> None:
    router, _ = _build_eia_only_router()
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=mono, sleep=FakeSleep(mono),
    )
    con = duckdb.connect(str(settings.db_path), read_only=True)
    rows = con.execute(
        "SELECT item_id, revision FROM event_items "
        "WHERE source_id = 'eia' AND item_id LIKE 'eia-dup-guid-0001%' ORDER BY item_id"
    ).fetchall()
    con.close()
    assert len(rows) == 2
    assert rows[0][0] != rows[1][0]
    assert rows[0][1] == 1
    assert rows[1][1] == 1


def test_eia_latin1_fixture_decodes_and_raw_content_is_exact_slice() -> None:
    raw_bytes = (FIXTURES / "eia_latin1.xml").read_bytes()
    items = parse_feed(raw_bytes)
    assert len(items) == 1
    item_end = raw_bytes.index(b"</item>") + len(b"</item>")
    expected_slice = raw_bytes[raw_bytes.index(b"<item>") : item_end]
    assert items[0].raw_content == expected_slice
    assert b"\x97" in items[0].raw_content


def test_fed_bom_fixture_parses_and_raw_content_excludes_bom() -> None:
    raw_bytes = (FIXTURES / "fed_bom.xml").read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    items = parse_feed(raw_bytes)
    assert len(items) == 1
    item_end = raw_bytes.index(b"</item>") + len(b"</item>")
    expected_slice = raw_bytes[raw_bytes.index(b"<item>") : item_end]
    assert items[0].raw_content == expected_slice
    assert not items[0].raw_content.startswith(b"\xef\xbb\xbf")


def test_identity_mapping_is_deterministic_across_repeated_parses() -> None:
    body = (FIXTURES / "eia_shared_link.xml").read_bytes()
    first = [(item.item_id, item.content_hash) for item in parse_feed(body)]
    for _ in range(5):
        again = [(item.item_id, item.content_hash) for item in parse_feed(body)]
        assert again == first
