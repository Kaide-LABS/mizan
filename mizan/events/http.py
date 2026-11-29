"""The HTTP chokepoint: register gate, request spacing, byte caps, deadline, no redirects.

Implements PHASE_1_SPEC.md "mizan/events/http.py". This is the only place network requests are
ever made. Every request goes through ``EventsHttpClient.fetch``, which refuses any source id
that is not registered and any URL whose scheme is not https or whose host is not exactly in
that entry's ``allowed_hosts`` (exact string equality — no suffix or subdomain matching),
before an httpx client is touched.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from datetime import datetime
from types import TracebackType

import httpx

from mizan.core.base import MizanBaseModel
from mizan.events.clock import (
    SYSTEM_MONOTONIC,
    SYSTEM_SLEEP,
    Clock,
    Monotonic,
    Sleeper,
    system_clock,
)
from mizan.events.register import get_source
from mizan.events.settings import EventsSettings

# Matches only a validated GDELT 2.0 export-file path, never mentions/gkg.
_GDELT_EXPORT_PATH_RE = re.compile(r"^/gdeltv2/\d{14}\.export\.CSV\.zip$")


class DisallowedUrlError(ValueError):
    """Raised when a URL's scheme or host is not permitted for the given source."""


class _DeadlineExceededError(Exception):
    """Raised when a fetch's total deadline has passed."""


class _DeadlineStream(httpx.SyncByteStream):
    """Wraps a response stream and checks the total deadline on every network read.

    The check sits on the raw stream, below content decoding, so a compressed response that
    trickles in without yet producing any decoded bytes is still cut off.
    """

    def __init__(self, inner: httpx.SyncByteStream, expired: Callable[[], bool]) -> None:
        self._inner = inner
        self._expired = expired

    def __iter__(self) -> Iterator[bytes]:
        for chunk in self._inner:
            if self._expired():
                raise _DeadlineExceededError
            yield chunk

    def close(self) -> None:
        self._inner.close()


class FetchResult(MizanBaseModel):
    """The outcome of one HTTP request attempt."""

    source_id: str
    url: str
    started_at: datetime
    completed_at: datetime
    http_status: int | None
    server_date: str | None
    byte_count: int | None
    body: bytes | None
    error: str | None

    @property
    def ok(self) -> bool:
        """``True`` exactly when ``error`` is ``None`` (HTTP 200, fully read within cap)."""
        return self.error is None


class EventsHttpClient:
    """The register-gated, paced, capped HTTP client. The only chokepoint for network I/O."""

    def __init__(
        self,
        *,
        settings: EventsSettings,
        transport: httpx.BaseTransport | None = None,
        clock: Clock = system_clock,
        monotonic: Monotonic = SYSTEM_MONOTONIC,
        sleep: Sleeper = SYSTEM_SLEEP,
    ) -> None:
        self._settings = settings
        self._clock = clock
        self._monotonic = monotonic
        self._sleep = sleep
        self._last_request: dict[str, float] = {}
        self._client = httpx.Client(
            headers={"User-Agent": settings.user_agent},
            timeout=httpx.Timeout(settings.request_timeout_seconds),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def fetch(self, source_id: str, url: str) -> FetchResult:
        """Fetches ``url`` for ``source_id``, after the register gate and request spacing.

        Never raises for HTTP or network failures; those are reported in the returned
        ``FetchResult``. Raises ``UnregisteredSourceError`` for an unregistered source id and
        ``DisallowedUrlError`` for a disallowed scheme/host, in both cases before any request.
        """
        entry = get_source(source_id)

        parsed = httpx.URL(url)
        if parsed.scheme != "https" or parsed.host not in entry.allowed_hosts:
            raise DisallowedUrlError(
                f"url {url!r} is not allowed for source {source_id!r} "
                f"(scheme={parsed.scheme!r}, host={parsed.host!r}, "
                f"allowed_hosts={entry.allowed_hosts!r})"
            )
        # Beyond scheme/host, restrict exactly what may be requested per source (R2): an rss
        # source may only ever request its own registered fetch_url (never an item link, even
        # on the same host); a gdelt source may request its listing fetch_url or a URL matching
        # the validated export-file path (never mentions/gkg); the article search may only add a
        # query string to its fetch_url.
        if entry.kind == "gdelt_doc" and url.split("?", 1)[0] != entry.fetch_url:
            raise DisallowedUrlError(f"url {url!r} is not a search on {entry.fetch_url!r}")
        if entry.kind == "rss" and url != entry.fetch_url:
            raise DisallowedUrlError(
                f"url {url!r} is not the registered fetch_url for source {source_id!r}"
            )
        if (
            entry.kind == "gdelt_export"
            and url != entry.fetch_url
            and not _GDELT_EXPORT_PATH_RE.fullmatch(parsed.path)
        ):
            raise DisallowedUrlError(
                f"url {url!r} is not the gdelt listing or a validated export path"
            )

        interval = entry.min_request_interval_seconds
        last = self._last_request.get(source_id)
        if last is not None:
            wait = interval - (self._monotonic() - last)
            if wait > 0:
                self._sleep(wait)
        request_started = self._monotonic()
        self._last_request[source_id] = request_started
        deadline = self._settings.fetch_deadline_seconds

        def expired() -> bool:
            return self._monotonic() - request_started > deadline

        started_at = self._clock()
        http_status: int | None = None
        server_date: str | None = None
        byte_count: int | None = None
        body: bytes | None = None
        error: str | None = None

        timeout = httpx.Timeout(
            entry.request_timeout_seconds or self._settings.request_timeout_seconds
        )

        try:
            with self._client.stream("GET", url, timeout=timeout) as response:
                http_status = response.status_code
                server_date = response.headers.get("date")
                if expired():
                    raise _DeadlineExceededError
                stream = response.stream
                assert isinstance(stream, httpx.SyncByteStream)
                response.stream = _DeadlineStream(stream, expired)

                content_length = response.headers.get("content-length")
                cap = self._settings.max_response_bytes
                if content_length is not None and int(content_length) > cap:
                    error = f"response exceeds {cap} bytes (Content-Length)"
                else:
                    chunks: list[bytes] = []
                    total = 0
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > cap:
                            error = f"response exceeds {cap} bytes"
                            byte_count = total
                            break
                        chunks.append(chunk)
                    else:
                        body = b"".join(chunks)
                        byte_count = total

                    if error is None:
                        if 300 <= http_status < 400:
                            error = f"redirect not followed (HTTP {http_status})"
                        elif http_status != 200:
                            error = f"HTTP {http_status}"
        except _DeadlineExceededError:
            body = None
            error = f"fetch deadline of {deadline:g} s exceeded"
        except httpx.HTTPError as exc:
            http_status = None
            body = None
            error = f"{type(exc).__name__}: {exc}"[:500]

        completed_at = self._clock()
        return FetchResult(
            source_id=source_id,
            url=url,
            started_at=started_at,
            completed_at=completed_at,
            http_status=http_status,
            server_date=server_date,
            byte_count=byte_count,
            body=body,
            error=error,
        )

    def close(self) -> None:
        """Closes the underlying httpx client."""
        self._client.close()

    def __enter__(self) -> EventsHttpClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
