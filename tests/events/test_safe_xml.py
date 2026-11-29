"""Tests for mizan/events/safe_xml.py (AC 14)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from mizan.events.safe_xml import parse_feed

FIXTURES = Path(__file__).parent.parent / "fixtures" / "events"


def test_fed_fixture_item_ids_are_guids() -> None:
    body = (FIXTURES / "fed_press_all.xml").read_bytes()
    items = parse_feed(body)
    assert len(items) == 2
    assert items[0].item_id == (
        "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261128a.htm"
    )


def test_sec_fixture_item_ids_are_uuids() -> None:
    body = (FIXTURES / "sec_pressreleases.rss").read_bytes()
    items = parse_feed(body)
    assert items[0].item_id == "a1b2c3d4-e5f6-4789-90ab-cdef01234567"


def test_ecb_fixture_item_ids_are_guids() -> None:
    body = (FIXTURES / "ecb_press.xml").read_bytes()
    items = parse_feed(body)
    assert items[0].item_id == (
        "https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261128.en.html"
    )


def test_eia_fixture_item_ids_fall_back_to_link() -> None:
    body = (FIXTURES / "eia_todayinenergy.xml").read_bytes()
    items = parse_feed(body)
    assert items[0].item_id.startswith("/todayinenergy/detail.php?id=68501")


def test_atom_fixture_uses_id() -> None:
    body = (FIXTURES / "atom_sample.xml").read_bytes()
    items = parse_feed(body)
    assert items[0].item_id == "urn:uuid:11111111-1111-1111-1111-111111111111"


def test_raw_content_is_exact_slice_with_hash() -> None:
    body = (FIXTURES / "fed_press_all.xml").read_bytes()
    items = parse_feed(body)
    raw = items[0].raw_content
    assert raw.startswith(b"<item")
    assert raw.endswith(b"</item>")
    assert items[0].content_hash == hashlib.sha256(raw).hexdigest()


def test_missing_pubdate_gives_none() -> None:
    body = (FIXTURES / "eia_todayinenergy.xml").read_bytes()
    items = parse_feed(body)
    assert items[1].publisher_timestamp is None


def test_nonstandard_pubdate_stored_verbatim() -> None:
    body = b"""<rss><channel><item>
      <guid>g1</guid>
      <pubDate>sometime next week</pubDate>
    </item></channel></rss>"""
    items = parse_feed(body)
    assert items[0].publisher_timestamp == "sometime next week"


def test_whitespace_inside_cdata_is_kept() -> None:
    body = (
        b"<rss><channel><item><guid>g1</guid>"
        b"<description><![CDATA[  padded text  ]]></description></item></channel></rss>"
    )
    items = parse_feed(body)
    assert b"[CDATA[  padded text  ]]" in items[0].raw_content
