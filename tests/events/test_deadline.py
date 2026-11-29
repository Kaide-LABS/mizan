"""The total per-fetch wall-clock deadline (R11): a slow-drip response cannot stall a run."""

from __future__ import annotations

import gzip
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import httpx

from mizan.events.collect import collect_once
from mizan.events.http import EventsHttpClient, FetchResult
from mizan.events.register import get_source
from mizan.events.settings import EventsSettings
from tests.events.helpers import FakeClock, FakeMonotonic, FakeSleep

FIXTURES = Path(__file__).parent.parent / "fixtures" / "events"
FED_URL = get_source("fed").fetch_url


class DripStream(httpx.SyncByteStream):
    """Yields chunks one at a time, advancing the fake monotonic clock before each."""

    def __init__(self, mono: FakeMonotonic, chunks: list[bytes], seconds_each: float) -> None:
        self._mono = mono
        self._chunks = chunks
        self._seconds_each = seconds_each
        self.served = 0
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        for chunk in self._chunks:
            self._mono.value += self._seconds_each
            self.served += 1
            yield chunk

    def close(self) -> None:
        self.closed = True


def _fetch(
    settings: EventsSettings, mono: FakeMonotonic, response: httpx.Response
) -> FetchResult:
    with EventsHttpClient(
        settings=settings,
        transport=httpx.MockTransport(lambda _request: response),
        monotonic=mono,
        sleep=FakeSleep(mono),
    ) as client:
        return client.fetch("fed", FED_URL)


def test_default_deadline_is_60_seconds() -> None:
    assert EventsSettings().fetch_deadline_seconds == 60.0


def test_slow_drip_is_cut_off_and_body_discarded(settings: EventsSettings) -> None:
    mono = FakeMonotonic()
    stream = DripStream(mono, [b"x"] * 1000, seconds_each=14.0)

    result = _fetch(settings, mono, httpx.Response(200, stream=stream))

    assert not result.ok
    assert result.error is not None
    assert "deadline" in result.error
    assert result.body is None
    assert result.http_status == 200
    assert stream.served == 5  # 14 s each: the fifth read, at 70 s, is the first past 60 s
    assert stream.closed


def test_response_finishing_at_the_deadline_is_kept(settings: EventsSettings) -> None:
    mono = FakeMonotonic()
    stream = DripStream(mono, [b"ab", b"cd"], seconds_each=30.0)

    result = _fetch(settings, mono, httpx.Response(200, stream=stream))

    assert result.ok
    assert result.body == b"abcd"


def test_compressed_drip_with_no_decoded_output_is_cut_off(settings: EventsSettings) -> None:
    mono = FakeMonotonic()
    header_bytes = gzip.compress(b"payload")[:10]  # header only: decodes to nothing
    chunks = [bytes([value]) for value in header_bytes]
    stream = DripStream(mono, chunks, seconds_each=14.0)

    result = _fetch(
        settings,
        mono,
        httpx.Response(200, stream=stream, headers={"content-encoding": "gzip"}),
    )

    assert result.error is not None
    assert "deadline" in result.error
    assert stream.served == 5


def test_slow_headers_fail_once_they_arrive(settings: EventsSettings) -> None:
    mono = FakeMonotonic()

    def handler(_request: httpx.Request) -> httpx.Response:
        mono.value += 61.0
        return httpx.Response(200, content=b"late")

    with EventsHttpClient(
        settings=settings,
        transport=httpx.MockTransport(handler),
        monotonic=mono,
        sleep=FakeSleep(mono),
    ) as client:
        result = client.fetch("fed", FED_URL)

    assert result.error is not None
    assert "deadline" in result.error
    assert result.body is None


def test_collect_records_the_failure_and_continues(settings: EventsSettings) -> None:
    mono = FakeMonotonic()
    sec_url = get_source("sec").fetch_url
    sec_body = (FIXTURES / "sec_pressreleases.rss").read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == sec_url:
            return httpx.Response(200, content=sec_body)
        return httpx.Response(200, stream=DripStream(mono, [b"x"] * 1000, seconds_each=14.0))

    report = collect_once(
        settings=settings,
        transport=httpx.MockTransport(handler),
        clock=FakeClock(start=datetime(2026, 11, 29, 1, 0, tzinfo=UTC), increment_seconds=1.0),
        monotonic=mono,
        sleep=FakeSleep(mono),
        sources=["fed", "sec"],
    )

    fed, sec = report.outcomes
    assert not fed.ok
    assert fed.error is not None
    assert "deadline" in fed.error
    assert sec.ok
    assert sec.new_rows > 0

    con = duckdb.connect(str(settings.db_path), read_only=True)
    try:
        attempts = con.execute(
            "SELECT outcome, error_text, raw_ref FROM fetch_attempts WHERE source_id = 'fed'"
        ).fetchall()
        fed_items = con.execute(
            "SELECT count(*) FROM event_items WHERE source_id = 'fed'"
        ).fetchone()
    finally:
        con.close()
    assert len(attempts) == 1
    assert attempts[0][0] == "failure"
    assert "deadline" in attempts[0][1]
    assert attempts[0][2] is None
    assert fed_items == (0,)
