"""Byte-cap and decompression-cap tests (AC 19)."""

from __future__ import annotations

import zipfile
from datetime import UTC, datetime
from io import BytesIO

import duckdb
import pytest

from mizan.events.collect import collect_once
from mizan.events.gdelt import GdeltError, extract_export_csv
from mizan.events.http import EventsHttpClient
from mizan.events.settings import EventsSettings
from tests.events.helpers import FakeClock, FakeMonotonic, FakeSleep, Router, make_listing

FIXTURE_FEED_BODY = b"<rss><channel><item><guid>x</guid></item></channel></rss>"
FEED_URLS = {
    "fed": "https://www.federalreserve.gov/feeds/press_all.xml",
    "sec": "https://www.sec.gov/news/pressreleases.rss",
    "ecb": "https://www.ecb.europa.eu/rss/press.html",
    "eia": "https://www.eia.gov/rss/todayinenergy.xml",
}


def test_response_exceeds_cap_with_content_length(settings: EventsSettings) -> None:
    router = Router()
    url = FEED_URLS["fed"]
    body = b"x" * 5000
    router.set_response(url, content=body, headers={"Content-Length": "5000"})
    small_settings = settings.model_copy(update={"max_response_bytes": 1000})
    client = EventsHttpClient(settings=small_settings, transport=router.transport())
    result = client.fetch("fed", url)
    assert result.error is not None
    assert "exceeds 1000 bytes" in result.error
    assert result.body is None


def test_response_exceeds_cap_without_content_length(settings: EventsSettings) -> None:
    router = Router()
    url = FEED_URLS["fed"]
    body = b"x" * 5000
    router.set_response(url, content=body)
    small_settings = settings.model_copy(update={"max_response_bytes": 1000})
    client = EventsHttpClient(settings=small_settings, transport=router.transport())
    result = client.fetch("fed", url)
    assert result.error is not None
    assert "exceeds 1000 bytes" in result.error
    assert result.body is None


def _oversized_export_zip() -> bytes:
    row = b"\t".join([b"x"] * 61)
    rows = [row for _ in range(1000)]  # well over 50,000 bytes once newline-joined
    body = b"\n".join(rows)
    assert len(body) > 50_000
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("20261128231500.export.CSV", body)
    return buf.getvalue()


def test_decompressed_cap_rejects_oversized_member() -> None:
    zip_bytes = _oversized_export_zip()
    with pytest.raises(GdeltError, match="exceeds"):
        extract_export_csv(zip_bytes, max_decompressed_bytes=10_000)


def test_decompressed_cap_exceeded_through_collect_records_failure_no_items(
    settings: EventsSettings,
) -> None:
    small_settings = settings.model_copy(update={"max_decompressed_bytes": 10_000})
    zip_bytes = _oversized_export_zip()
    listing = make_listing(zip_bytes, "20261128231500")

    router = Router()
    router.set_response(
        "https://data.gdeltproject.org/gdeltv2/lastupdate.txt", content=listing
    )
    router.set_response(
        "https://data.gdeltproject.org/gdeltv2/20261128231500.export.CSV.zip",
        content=zip_bytes,
    )
    for url in FEED_URLS.values():
        router.set_response(url, content=FIXTURE_FEED_BODY)

    clock = FakeClock(start=datetime(2026, 11, 29, 1, 0, 0, tzinfo=UTC), increment_seconds=1.0)
    mono = FakeMonotonic()
    collect_once(
        settings=small_settings, transport=router.transport(), clock=clock,
        monotonic=mono, sleep=FakeSleep(mono),
    )

    con = duckdb.connect(str(small_settings.db_path), read_only=True)
    gdelt_items = con.execute(
        "SELECT count(*) FROM event_items WHERE source_id='gdelt'"
    ).fetchone()
    attempt = con.execute(
        "SELECT outcome, error_text FROM fetch_attempts WHERE request_kind='gdelt_export'"
    ).fetchone()
    con.close()
    assert gdelt_items is not None
    assert gdelt_items[0] == 0
    assert attempt is not None
    assert attempt[0] == "failure"
    assert attempt[1] is not None
    assert "exceeds" in attempt[1]


def test_chunked_reader_stops_reading_at_the_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """The reader must not decompress the whole member before checking the cap.

    A hand-built zip with an honest ``file_size`` is not constructible without trusting
    ``ZipInfo``, so instead this checks the reader never accumulates more than one chunk past
    the cap: with a 64 KiB chunk size and a 10,000-byte cap, at most one 64 KiB chunk is read
    before the cap trips.
    """
    zip_bytes = _oversized_export_zip()
    read_sizes: list[int] = []
    import zipfile as _zipfile

    real_zipextfile_read = _zipfile.ZipExtFile.read

    def tracking_read(self: object, n: int = -1) -> bytes:
        chunk = real_zipextfile_read(self, n)  # type: ignore[arg-type]
        read_sizes.append(len(chunk))
        return chunk

    monkeypatch.setattr(_zipfile.ZipExtFile, "read", tracking_read)

    with pytest.raises(GdeltError):
        extract_export_csv(zip_bytes, max_decompressed_bytes=10_000)

    total_read = sum(read_sizes)
    # At most one 64 KiB chunk beyond the cap was read before the loop aborted.
    assert total_read <= 10_000 + 64 * 1024
