"""Tests for mizan/events/http.py (AC 3, AC 7)."""

from __future__ import annotations

import pytest

from mizan.events.http import DisallowedUrlError, EventsHttpClient
from mizan.events.register import UnregisteredSourceError
from mizan.events.settings import EventsSettings
from tests.events.helpers import FakeMonotonic, FakeSleep, Router


def test_unregistered_source_raises_and_makes_no_request(settings: EventsSettings) -> None:
    router = Router()
    client = EventsHttpClient(settings=settings, transport=router.transport())
    with pytest.raises(UnregisteredSourceError):
        client.fetch("not-a-source", "https://example.test/x")
    assert router.requests == []


def test_disallowed_host_raises_and_makes_no_request(settings: EventsSettings) -> None:
    router = Router()
    client = EventsHttpClient(settings=settings, transport=router.transport())
    with pytest.raises(DisallowedUrlError):
        client.fetch("fed", "https://evil.example/press_all.xml")
    assert router.requests == []


def test_disallowed_scheme_raises_and_makes_no_request(settings: EventsSettings) -> None:
    router = Router()
    client = EventsHttpClient(settings=settings, transport=router.transport())
    with pytest.raises(DisallowedUrlError):
        client.fetch("fed", "http://www.federalreserve.gov/feeds/press_all.xml")
    assert router.requests == []


def test_gdelt_requests_are_spaced_at_least_five_seconds(settings: EventsSettings) -> None:
    router = Router()
    url = "https://data.gdeltproject.org/gdeltv2/lastupdate.txt"
    router.set_response(url, content=b"ok")
    monotonic = FakeMonotonic(start=0.0)
    sleep = FakeSleep(monotonic)
    client = EventsHttpClient(
        settings=settings, transport=router.transport(), monotonic=monotonic, sleep=sleep
    )
    client.fetch("gdelt", url)
    client.fetch("gdelt", url)
    assert sleep.durations
    assert sleep.durations[0] >= 5.0


def test_default_user_agent_header_is_sent(settings: EventsSettings) -> None:
    router = Router()
    url = "https://www.federalreserve.gov/feeds/press_all.xml"
    router.set_response(url, content=b"ok")
    client = EventsHttpClient(settings=settings, transport=router.transport())
    client.fetch("fed", url)
    assert router.requests[0].headers["user-agent"].startswith("mizan-events/")


def test_date_header_is_captured(settings: EventsSettings) -> None:
    router = Router()
    url = "https://www.federalreserve.gov/feeds/press_all.xml"
    router.set_response(url, content=b"ok", headers={"Date": "Sat, 28 Nov 2026 23:40:00 GMT"})
    client = EventsHttpClient(settings=settings, transport=router.transport())
    result = client.fetch("fed", url)
    assert result.server_date == "Sat, 28 Nov 2026 23:40:00 GMT"
    assert result.http_status == 200
    assert result.ok


def test_fetch_result_started_and_completed_at_are_aware(settings: EventsSettings) -> None:
    router = Router()
    url = "https://www.federalreserve.gov/feeds/press_all.xml"
    router.set_response(url, content=b"ok")
    client = EventsHttpClient(settings=settings, transport=router.transport())
    result = client.fetch("fed", url)
    assert result.started_at.tzinfo is not None
    assert result.completed_at.tzinfo is not None
