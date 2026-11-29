"""Regressions for defects found in review: clock steps, damaged replies, interrupted runs."""

from __future__ import annotations

import zipfile
from datetime import UTC, datetime, timedelta
from io import BytesIO

import httpx
import pytest

from mizan.events.collect import collect_once
from mizan.events.gdelt_doc import MAX_RECORDS, GdeltDocError, parse_search
from mizan.events.settings import EventsSettings
from tests.events.helpers import (
    DOC_SEARCH_URL,
    GDELT_HOST,
    FakeMonotonic,
    FakeSleep,
    Router,
    make_listing,
)
from tests.events.test_gdelt_doc import _article, _body, _search
from tests.events.test_late_retry import (
    LISTING_URL,
    _export_url,
    _interval,
    _pass,
    _rows,
    _zip,
)


def _stored(settings: EventsSettings, item_id: str) -> int:
    rows = _rows(settings, f"SELECT count(*) FROM event_items WHERE item_id = '{item_id}'")
    count = rows[0][0]
    assert isinstance(count, int)
    return count


def test_retry_after_the_clock_steps_back_past_the_first_listing_stores_nothing(
    settings: EventsSettings,
) -> None:
    _pass(settings, 0, {0})  # minute 2
    _pass(settings, 1, {0})  # minute 17: file 1 listed, missing
    _pass(settings, 2, {0, 2})
    _pass(settings, 3, {0, 2, 3})  # minute 47
    _pass(settings, 4, {0, 1, 2, 3, 4}, minutes=5)  # clock now before file 1 was listed
    assert _stored(settings, "1001") == 0


def test_retry_of_a_first_pass_miss_still_rejects_a_stepped_back_clock(
    settings: EventsSettings,
) -> None:
    _pass(settings, 0, set())  # no earlier success, so there is no window start
    _pass(settings, 1, {1})
    _pass(settings, 2, {0, 1, 2}, minutes=-60 * 24)
    assert _stored(settings, "1000") == 0


def test_search_rejects_a_clock_earlier_than_a_cut_off_reply(
    settings: EventsSettings,
) -> None:
    full = _body(*(_article(n) for n in range(100, 100 + MAX_RECORDS)))
    _search(settings, 60, full)
    report, _ = _search(settings, 0, _body(_article(1)))
    assert not report.all_ok
    assert _stored(settings, "https://example.test/a/1") == 0


def test_search_rejects_a_clock_between_a_complete_and_a_cut_off_reply(
    settings: EventsSettings,
) -> None:
    _search(settings, 0, _body(_article(2)))
    _search(settings, 60, _body(*(_article(n) for n in range(100, 100 + MAX_RECORDS))))
    report, _ = _search(settings, 15, _body(_article(1)))
    assert not report.all_ok
    assert _stored(settings, "https://example.test/a/1") == 0


def test_one_bad_byte_or_escape_does_not_reject_the_reply() -> None:
    body = (
        b'{"articles": ['
        b'{"url": "https://e.test/1", "title": "bad byte \xff here"},'
        b'{"url": "https://e.test/2", "title": "bad \\q escape, good \\\\ and \\" and \\u0041"}'
        b"]}"
    )
    result = parse_search(body)
    assert [item.item_id for item in result.items] == ["https://e.test/1", "https://e.test/2"]
    assert b"good \\\\ and" in result.items[1].raw_content


def test_records_without_a_url_are_skipped_and_counted(settings: EventsSettings) -> None:
    body = b'{"articles": [{"title": "x"}, 7, {"url": "https://e.test/1"}]}'
    report, _ = _search(settings, 0, body)
    assert report.all_ok
    assert _stored(settings, "https://e.test/1") == 1
    assert _rows(
        settings, "SELECT value FROM fetch_notes WHERE note = 'unusable_records'"
    ) == [(2,)]


def test_a_reply_with_no_usable_record_is_a_failure() -> None:
    with pytest.raises(GdeltDocError, match="no usable article"):
        parse_search(b'{"articles": [{"title": "x"}]}')


def test_byte_order_mark_is_accepted() -> None:
    result = parse_search(b'\xef\xbb\xbf{"articles": [{"url": "https://e.test/1"}]}')
    assert len(result.items) == 1


@pytest.mark.parametrize(
    "body",
    [
        b'\xef\xbb\xbf{"articles": [{"url": "https://www.coindesk.com/secret-headline"',
        b"<html>see https://www.coindesk.com/secret-headline</html>",
    ],
)
def test_excluded_publisher_never_reaches_the_error_text(
    settings: EventsSettings, body: bytes
) -> None:
    _search(settings, 0, body)
    assert "secret-headline" not in str(_rows(settings, "SELECT error_text FROM fetch_attempts"))
    assert list(settings.raw_root.rglob("*.json.gz")) == []


def test_a_corrupt_archive_is_a_recorded_failure_that_does_not_block_the_pass(
    settings: EventsSettings,
) -> None:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("x.export.CSV", b"data " * 200)
    damaged = bytearray(buffer.getvalue())
    start = 30 + len("x.export.CSV")  # the compressed bytes follow the local header
    damaged[start : start + 6] = b"\xff" * 6
    corrupt = bytes(damaged)

    _pass(settings, 0, {0})
    router = Router()
    router.set_response(LISTING_URL, content=make_listing(corrupt, _interval(1)))
    router.set_response(_export_url(1), content=corrupt)
    mono = FakeMonotonic()
    collect_once(
        settings=settings, transport=router.transport(),
        clock=lambda: datetime(2026, 11, 29, 12, 17, tzinfo=UTC),
        monotonic=mono, sleep=FakeSleep(mono), sources=["gdelt"],
    )
    errors = _rows(
        settings, "SELECT error_text FROM fetch_attempts WHERE request_kind = 'gdelt_export' "
        "AND outcome = 'failure'",
    )
    assert len(errors) == 1
    assert "GdeltError" in str(errors[0][0])


class _Killed(BaseException):
    """Stands in for the process being stopped mid-download."""


def test_a_file_whose_download_was_interrupted_is_retried(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})

    def interrupted(request: httpx.Request) -> httpx.Response:
        if str(request.url) == LISTING_URL:
            return listing
        raise _Killed

    listing = httpx.Response(200, content=make_listing(_zip(1), _interval(1)))
    mono = FakeMonotonic()
    with pytest.raises(_Killed):
        collect_once(
            settings=settings, transport=httpx.MockTransport(interrupted),
            clock=lambda: datetime(2026, 11, 29, 12, 17, tzinfo=UTC),
            monotonic=mono, sleep=FakeSleep(mono), sources=["gdelt"],
        )
    _pass(settings, 2, {0, 1, 2})
    assert _stored(settings, "1001") == 1
    assert _rows(
        settings,
        "SELECT i.previous_success_at, f.request_kind FROM event_items i "
        "JOIN fetch_attempts f USING (fetch_id) WHERE i.item_id = '1001'",
    ) == [(datetime(2026, 11, 29, 12, 2), "gdelt_export_late")]


def test_no_new_retry_starts_once_the_time_budget_is_spent(settings: EventsSettings) -> None:
    _pass(settings, 0, {0})
    for n in range(1, 4):
        _pass(settings, n, {0})

    mono = FakeMonotonic()
    requested: list[str] = []

    def slow(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requested.append(url)
        mono.value += 40.0  # each request takes 40 s
        if url == LISTING_URL:
            return httpx.Response(200, content=make_listing(_zip(4), _interval(4)))
        return httpx.Response(404)

    collect_once(
        settings=settings, transport=httpx.MockTransport(slow),
        clock=lambda: datetime(2026, 11, 29, 12, 0, tzinfo=UTC) + timedelta(minutes=62),
        monotonic=mono, sleep=FakeSleep(mono), sources=["gdelt"],
    )
    retried = [u for u in requested if u not in (LISTING_URL, _export_url(4))]
    assert len(retried) == 1  # starts at 80 s; the next would start past 90 s
    assert DOC_SEARCH_URL not in requested
    assert all(GDELT_HOST in u for u in requested)
