"""The crypto article search: query, exclusions, overlap, truncation and rate limits."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
import httpx
import pytest

from mizan.cli.events import run_collect
from mizan.crypto.universe import CRYPTO_UNIVERSE
from mizan.events.collect import CollectReport, collect_once
from mizan.events.gdelt_doc import (
    MAX_RECORDS,
    SEARCH_QUERY,
    UNIVERSE_SEARCH_TERMS,
    GdeltDocError,
    parse_search,
)
from mizan.events.http import DisallowedUrlError, EventsHttpClient
from mizan.events.settings import EventsSettings
from mizan.events.status import compute_status, format_status
from mizan.events.store import EventStore
from tests.events.helpers import DOC_SEARCH_URL, FakeMonotonic, FakeSleep, Router

START = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)


def _article(n: int, domain: str = "example.test", **extra: str) -> dict[str, str]:
    record = {
        "url": f"https://{domain}/a/{n}",
        "domain": domain,
        "title": f"Bitcoin story {n}",
        "seendate": "20261129T110000Z",
        "language": "English",
    }
    record.update(extra)
    return record


def _body(*records: dict[str, str]) -> bytes:
    return json.dumps({"articles": list(records)}).encode("utf-8")


def _search(
    settings: EventsSettings, minutes: float, body: bytes, *, status_code: int = 200
) -> tuple[CollectReport, Router]:
    router = Router()
    router.by_path[DOC_SEARCH_URL] = httpx.Response(status_code, content=body)
    mono = FakeMonotonic()
    report = collect_once(
        settings=settings, transport=router.transport(),
        clock=lambda: START + timedelta(minutes=minutes),
        monotonic=mono, sleep=FakeSleep(mono), sources=["gdelt_doc"],
    )
    return report, router


def _rows(settings: EventsSettings, sql: str) -> list[tuple[object, ...]]:
    con = duckdb.connect(str(settings.db_path), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _at(minutes: float) -> datetime:
    return (START + timedelta(minutes=minutes)).replace(tzinfo=None)


def _params(router: Router) -> httpx.QueryParams:
    assert len(router.requests) == 1  # exactly one search per pass
    return router.requests[0].url.params


def test_every_universe_token_has_a_term_or_a_recorded_omission() -> None:
    assert set(UNIVERSE_SEARCH_TERMS) == set(CRYPTO_UNIVERSE)
    for term in UNIVERSE_SEARCH_TERMS.values():
        assert term is None or term in SEARCH_QUERY
    assert SEARCH_QUERY.startswith("(")
    assert SEARCH_QUERY.endswith(")")
    assert "binance" in SEARCH_QUERY
    assert SEARCH_QUERY.count("bitcoin") == 1


def test_first_search_covers_the_overlap_and_stores_records(settings: EventsSettings) -> None:
    report, router = _search(settings, 0, _body(_article(1), _article(2)))
    assert report.all_ok
    params = _params(router)
    assert params["query"] == SEARCH_QUERY
    assert (params["mode"], params["format"], params["maxrecords"]) == ("artlist", "json", "250")
    assert (params["startdatetime"], params["enddatetime"]) == (
        "20261129090000", "20261129120000",
    )
    rows = _rows(
        settings,
        "SELECT item_id, publisher_timestamp, present_at_first_collection, raw_content "
        "FROM event_items ORDER BY item_id",
    )
    assert [r[:3] for r in rows] == [
        ("https://example.test/a/1", "20261129T110000Z", True),
        ("https://example.test/a/2", "20261129T110000Z", True),
    ]
    raw = rows[0][3]
    assert isinstance(raw, bytes)
    assert json.loads(raw) == _article(1)


def test_overlapping_windows_store_each_article_once(settings: EventsSettings) -> None:
    _search(settings, 0, _body(_article(1)))
    _search(settings, 15, _body(_article(2), _article(1), _article(2)))
    assert _rows(settings, "SELECT item_id, revision FROM event_items ORDER BY item_id") == [
        ("https://example.test/a/1", 1), ("https://example.test/a/2", 1),
    ]
    assert _rows(
        settings, "SELECT previous_success_at FROM event_items WHERE item_id LIKE '%/2'"
    ) == [(_at(0),)]


def test_changed_record_becomes_a_revision(settings: EventsSettings) -> None:
    _search(settings, 0, _body(_article(1)))
    _search(settings, 15, _body(_article(1, title="Rewritten")))
    assert _rows(settings, "SELECT max(revision) FROM event_items") == [(2,)]


def test_window_reaches_back_to_the_last_success_up_to_a_day(settings: EventsSettings) -> None:
    _search(settings, 0, _body())
    _, router = _search(settings, 8 * 60, _body())
    assert _params(router)["startdatetime"] == "20261129090000"  # last success minus 3 h
    _, router = _search(settings, 80 * 60, _body())
    assert _params(router)["startdatetime"] == "20261201200000"  # capped at 24 h


@pytest.mark.parametrize("body", [b"{}", b'{"articles": []}'])
def test_no_results_is_a_success(settings: EventsSettings, body: bytes) -> None:
    report, _ = _search(settings, 0, body)
    assert report.all_ok


def test_excluded_publishers_are_counted_and_never_stored_or_cached(
    settings: EventsSettings,
) -> None:
    body = _body(
        _article(1),
        _article(2, "cointelegraph.com"),
        _article(3, "www.coindesk.com"),
        {**_article(4, "coindesk.com"), "domain": ""},
        _article(5, url="https://es.cointelegraph.com./x"),
        _article(6, "notcoindesk.com"),
    )
    _search(settings, 0, body)
    assert _rows(settings, "SELECT item_id FROM event_items ORDER BY item_id") == [
        ("https://example.test/a/1",), ("https://notcoindesk.com/a/6",),
    ]
    assert _rows(
        settings, "SELECT value FROM fetch_notes WHERE note = 'excluded_publisher_records'"
    ) == [(4,)]
    cached = [gzip.decompress(p.read_bytes()) for p in settings.raw_root.rglob("*.json.gz")]
    assert len(cached) == 1
    stored = [bytes(r[0]) for r in _rows(settings, "SELECT raw_content FROM event_items")]  # type: ignore[call-overload]
    for blob in [*cached, *stored]:
        assert b"//cointelegraph.com" not in blob
        assert b"coindesk.com/a/3" not in blob


def test_cut_off_reply_is_flagged_and_does_not_narrow_later_windows(
    settings: EventsSettings,
) -> None:
    _search(settings, 0, _body(_article(1)))
    _search(settings, 15, _body(*(_article(n) for n in range(100, 100 + MAX_RECORDS))))
    _search(settings, 30, _body(_article(2)))
    assert _rows(
        settings, "SELECT previous_success_at FROM event_items WHERE item_id LIKE '%/a/2'"
    ) == [(_at(0),)]
    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)
    doc = next(s for s in report.sources if s.source_id == "gdelt_doc")
    assert doc.truncated_fetch_count == 1
    assert "truncated_fetches=1" in format_status(report)


def test_rate_limit_after_a_recent_success_is_recorded_without_failing_the_pass(
    settings: EventsSettings,
) -> None:
    _search(settings, 0, _body(_article(1)))
    report, _ = _search(settings, 15, b"Please limit requests", status_code=429)
    assert report.all_ok
    assert report.outcomes[0].rate_limited
    assert not report.outcomes[0].ok
    assert _rows(
        settings, "SELECT outcome, http_status FROM fetch_attempts ORDER BY fetch_id"
    ) == [("success", 200), ("failure", 429)]


@pytest.mark.parametrize("prior_success", [False, True])
def test_rate_limit_without_a_recent_success_fails_the_pass(
    settings: EventsSettings, prior_success: bool
) -> None:
    if prior_success:
        _search(settings, 0, _body(_article(1)))
    report, _ = _search(settings, 7 * 60, b"Please limit requests", status_code=429)
    assert not report.all_ok


@pytest.mark.parametrize(
    "body",
    [
        b"Timespan is too short.\n",
        b'{"articles": "none"}',
        b'{"status": "error"}',
        b'{"articles": [{"title": "no url"}]}',
        b'{"articles": [',
        b"\xff\xfe",
    ],
)
def test_unusable_replies_are_failures(settings: EventsSettings, body: bytes) -> None:
    report, _ = _search(settings, 0, body)
    assert not report.all_ok
    assert _rows(settings, "SELECT count(*) FROM event_items") == [(0,)]


def test_damaged_reply_naming_an_excluded_publisher_is_not_kept(
    settings: EventsSettings,
) -> None:
    _search(settings, 0, b'{"articles": [{"url": "https://cointelegraph.com/secret-headline"')
    assert list(settings.raw_root.rglob("*.json.gz")) == []
    errors = _rows(settings, "SELECT error_text FROM fetch_attempts")
    assert "secret-headline" not in str(errors)


def test_control_characters_and_lone_surrogates_do_not_break_parsing() -> None:
    body = (
        b'{"articles": [{"url": "https://e.test/\\ud800", "title": "a\tb",'
        b' "seendate": "20261129T110000Z"}]}'
    )
    result = parse_search(body)
    assert len(result.items) == 1
    result.items[0].item_id.encode("utf-8")


def test_plain_text_error_is_quoted() -> None:
    with pytest.raises(GdeltDocError, match="Timespan is too short"):
        parse_search(b"Timespan is too short.\n")


def test_search_may_only_add_a_query_string(settings: EventsSettings) -> None:
    router = Router()
    with EventsHttpClient(settings=settings, transport=router.transport()) as client:
        for url in (
            DOC_SEARCH_URL + "/other?query=x",
            "https://api.gdeltproject.org/api/v2/geo/geo?query=x",
            "https://data.gdeltproject.org/api/v2/doc/doc?query=x",
        ):
            with pytest.raises(DisallowedUrlError):
                client.fetch("gdelt_doc", url)
    assert router.requests == []


def test_search_is_allowed_longer_than_other_requests(settings: EventsSettings) -> None:
    _, router = _search(settings, 0, _body())
    assert router.requests[0].extensions["timeout"]["read"] == 45.0


def test_command_line_reports_a_rate_limit_and_exits_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import argparse

    db_path = tmp_path / "events" / "events.duckdb"
    _search(EventsSettings(db_path=db_path), 0, _body(_article(1)))
    router = Router()
    router.by_path[DOC_SEARCH_URL] = httpx.Response(429, content=b"slow down")
    mono = FakeMonotonic()
    code = run_collect(
        argparse.Namespace(events_db_path=str(db_path), user_agent=None, source=["gdelt_doc"]),
        transport=router.transport(), clock=lambda: START + timedelta(minutes=15),
        monotonic=mono, sleep=FakeSleep(mono), environ={},
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "gdelt_doc rate-limited" in out
    assert "done ok=0 failed=0 rate_limited=1" in out


def test_relative_database_path_stores_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    settings = EventsSettings(db_path=Path("data/events/events.duckdb"))
    report, _ = _search(settings, 0, _body(_article(1)))
    assert report.all_ok, report.outcomes[0].error


def test_database_from_the_previous_version_opens_and_keeps_its_rows(
    settings: EventsSettings,
) -> None:
    _search(settings, 0, _body(_article(1)))
    con = duckdb.connect(str(settings.db_path))
    con.execute("DROP TABLE fetch_notes")  # the previous version had no such table
    before = con.execute("SELECT * FROM event_items ORDER BY row_id").fetchall()
    con.close()

    with EventStore(settings.db_path, read_only=True) as store:
        report = compute_status(store, settings)  # status must work before any new pass
    assert next(s for s in report.sources if s.source_id == "gdelt_doc").item_count == 1

    _search(settings, 15, _body(_article(2)))
    after = _rows(settings, "SELECT * FROM event_items ORDER BY row_id")
    assert after[: len(before)] == before
    assert len(after) == len(before) + 1
