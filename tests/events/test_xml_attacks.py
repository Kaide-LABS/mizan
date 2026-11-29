"""Tests that malicious XML fixtures are rejected, both directly and through collect_once
(AC 18, R8)."""

from __future__ import annotations

import socket
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pytest

from mizan.events.collect import collect_once
from mizan.events.safe_xml import FeedParseError, UnsafeXmlError, parse_feed
from mizan.events.settings import EventsSettings
from tests.events.helpers import (
    DOC_SEARCH_URL,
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

MALICIOUS_FIXTURES = [
    "rss_xxe_file.xml",
    "rss_xxe_http.xml",
    "rss_billion_laughs.xml",
]


@pytest.mark.parametrize("name", MALICIOUS_FIXTURES)
def test_parse_feed_rejects_malicious_fixture(name: str) -> None:
    body = (FIXTURES / name).read_bytes()
    with pytest.raises((UnsafeXmlError, FeedParseError)):
        parse_feed(body)


def test_bare_doctype_with_no_entities_is_rejected() -> None:
    body = b"<?xml version='1.0'?><!DOCTYPE rss><rss><channel><item><guid>x</guid></item>" \
        b"</channel></rss>"
    with pytest.raises(UnsafeXmlError):
        parse_feed(body)


def test_small_internal_entity_below_amplification_limit_is_still_rejected() -> None:
    body = (
        b"<?xml version='1.0'?><!DOCTYPE rss [<!ENTITY a \"x\">]>"
        b"<rss><channel><item><guid>&a;</guid></item></channel></rss>"
    )
    with pytest.raises(UnsafeXmlError):
        parse_feed(body)


def _run_with_ecb_fixture(settings: EventsSettings, fixture_name: str) -> None:
    zip_bytes = make_export_zip([gdelt_row("1", INTERVAL, "http://example.test/a")])
    listing = make_listing(zip_bytes, INTERVAL)
    router = full_router(
        gdelt_listing=listing,
        gdelt_export=zip_bytes,
        gdelt_interval=INTERVAL,
        fed_body=(FIXTURES / "fed_press_all.xml").read_bytes(),
        sec_body=(FIXTURES / "sec_pressreleases.rss").read_bytes(),
        ecb_body=(FIXTURES / fixture_name).read_bytes(),
        eia_body=(FIXTURES / "eia_todayinenergy.xml").read_bytes(),
    )
    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(), clock=clock,
        monotonic=mono, sleep=FakeSleep(mono),
    )
    _assert_only_expected_requests(router.requested_urls)


def _assert_only_expected_requests(urls: list[str]) -> None:
    allowed_prefixes = (
        "https://data.gdeltproject.org/gdeltv2/",
        "https://www.federalreserve.gov/feeds/press_all.xml",
        "https://www.sec.gov/news/pressreleases.rss",
        "https://www.ecb.europa.eu/rss/press.html",
        "https://www.eia.gov/rss/todayinenergy.xml",
        DOC_SEARCH_URL + "?",
    )
    for url in urls:
        assert url.startswith(allowed_prefixes), f"unexpected request: {url}"


@pytest.mark.parametrize("name", MALICIOUS_FIXTURES)
def test_malicious_ecb_feed_fails_closed_through_collect(
    settings: EventsSettings, name: str
) -> None:
    _run_with_ecb_fixture(settings, name)
    con = duckdb.connect(str(settings.db_path), read_only=True)
    ecb_rows = con.execute("SELECT count(*) FROM event_items WHERE source_id='ecb'").fetchone()
    attempt = con.execute(
        "SELECT outcome, error_text FROM fetch_attempts WHERE source_id='ecb'"
    ).fetchone()
    con.close()
    assert ecb_rows is not None
    assert ecb_rows[0] == 0
    assert attempt is not None
    assert attempt[0] == "failure"
    assert attempt[1] is not None


def test_parsing_touches_no_file_and_no_socket(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[str] = []
    real_open = open

    def tracking_open(*args: Any, **kwargs: Any) -> object:
        path = args[0] if args else kwargs.get("file")
        calls.append(str(path))
        return real_open(*args, **kwargs)

    def blocked_connect(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("socket connect during XML parsing")

    monkeypatch.setattr("builtins.open", tracking_open)
    monkeypatch.setattr(socket.socket, "connect", blocked_connect)

    body = (FIXTURES / "rss_xxe_file.xml").read_bytes()
    with pytest.raises(UnsafeXmlError):
        parse_feed(body)

    assert calls == []
