"""Shared test helpers: a mock-transport router, fake clock/monotonic/sleep, GDELT builders."""

from __future__ import annotations

import hashlib
import zipfile
from datetime import datetime
from io import BytesIO

import httpx

GDELT_HOST = "data.gdeltproject.org"
DOC_SEARCH_URL = "https://api.gdeltproject.org/api/v2/doc/doc"


class Router:
    """A `MockTransport` handler mapping URL to a canned response.

    Records every request URL and its headers. Can raise a configured exception instead of
    returning a response.
    """

    def __init__(self) -> None:
        self.responses: dict[str, httpx.Response] = {}
        self.raises: dict[str, Exception] = {}
        #: Replies for URLs whose query string varies, keyed by the URL without it.
        self.by_path: dict[str, httpx.Response] = {}
        self.requests: list[httpx.Request] = []

    def set_response(
        self,
        url: str,
        *,
        status_code: int = 200,
        content: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.responses[url] = httpx.Response(status_code, content=content, headers=headers or {})

    def set_raise(self, url: str, exc: Exception) -> None:
        self.raises[url] = exc

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url in self.raises:
            raise self.raises[url]
        if url.split("?", 1)[0] in self.by_path:
            return self.by_path[url.split("?", 1)[0]]
        if url not in self.responses:
            raise AssertionError(f"Router has no response configured for {url}")
        return self.responses[url]

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)

    @property
    def requested_urls(self) -> list[str]:
        return [str(r.url) for r in self.requests]


class FakeClock:
    """Returns supplied aware UTC datetimes in sequence, or a fixed time plus increments."""

    def __init__(self, times: list[datetime] | None = None, *, start: datetime | None = None,
                 increment_seconds: float = 0.0) -> None:
        self._times = list(times) if times is not None else None
        self._start = start
        self._increment = increment_seconds
        self._calls = 0

    def __call__(self) -> datetime:
        if self._times is not None:
            value = (
                self._times[self._calls]
                if self._calls < len(self._times)
                else self._times[-1]
            )
        else:
            assert self._start is not None
            from datetime import timedelta

            value = self._start + timedelta(seconds=self._increment * self._calls)
        self._calls += 1
        return value


class FakeMonotonic:
    """A fake monotonic clock, advanced by `FakeSleep`."""

    def __init__(self, start: float = 0.0) -> None:
        self.value = start

    def __call__(self) -> float:
        return self.value


class FakeSleep:
    """A fake sleep: advances the paired `FakeMonotonic` and records durations."""

    def __init__(self, monotonic: FakeMonotonic) -> None:
        self._monotonic = monotonic
        self.durations: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.durations.append(seconds)
        self._monotonic.value += seconds


def gdelt_row(eventid: str, dateadded: str, sourceurl: str) -> bytes:
    """Builds one 61-tab-separated-field GDELT export row."""
    fields = ["" for _ in range(61)]
    fields[0] = eventid
    fields[59] = dateadded
    fields[60] = sourceurl
    return "\t".join(fields).encode("ascii")


def make_export_zip(rows: list[bytes], member: str = "20261128231500.export.CSV") -> bytes:
    """Zips `rows` (newline-joined) as the single named member."""
    body = b"\n".join(rows)
    if body:
        body += b"\n"
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(member, body)
    return buf.getvalue()


def make_listing(
    zip_bytes: bytes,
    interval: str,
    *,
    md5: str | None = None,
    size: int | None = None,
) -> bytes:
    """Builds a three-line `lastupdate.txt` (export, mentions, gkg), export entry first."""
    actual_size = size if size is not None else len(zip_bytes)
    actual_md5 = (
        md5 if md5 is not None else hashlib.md5(zip_bytes, usedforsecurity=False).hexdigest()
    )
    export_url = f"http://{GDELT_HOST}/gdeltv2/{interval}.export.CSV.zip"
    mentions_url = f"http://{GDELT_HOST}/gdeltv2/{interval}.mentions.CSV.zip"
    gkg_url = f"http://{GDELT_HOST}/gdeltv2/{interval}.gkg.csv.zip"
    lines = [
        f"{actual_size} {actual_md5} {export_url}",
        f"{len(zip_bytes)} {actual_md5} {mentions_url}",
        f"{len(zip_bytes)} {actual_md5} {gkg_url}",
    ]
    return ("\n".join(lines) + "\n").encode("ascii")


def full_router(
    *,
    gdelt_listing: bytes,
    gdelt_export: bytes,
    gdelt_interval: str,
    fed_body: bytes,
    sec_body: bytes,
    ecb_body: bytes,
    eia_body: bytes,
) -> Router:
    """Serves every source: five from fixtures, and an article search with no results."""
    router = Router()
    router.set_response(
        "https://data.gdeltproject.org/gdeltv2/lastupdate.txt", content=gdelt_listing
    )
    router.set_response(
        f"https://{GDELT_HOST}/gdeltv2/{gdelt_interval}.export.CSV.zip", content=gdelt_export
    )
    router.set_response("https://www.federalreserve.gov/feeds/press_all.xml", content=fed_body)
    router.set_response("https://www.sec.gov/news/pressreleases.rss", content=sec_body)
    router.set_response("https://www.ecb.europa.eu/rss/press.html", content=ecb_body)
    router.set_response("https://www.eia.gov/rss/todayinenergy.xml", content=eia_body)
    router.by_path[DOC_SEARCH_URL] = httpx.Response(200, content=b"{}")
    return router
