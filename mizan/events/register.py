"""The event-log source register: the only source of truth for what may be fetched.

Implements PHASE_1_SPEC.md "mizan/events/register.py". A source id not listed here can never be
fetched (AC 3). Exactly six sources are registered, in the fixed order used for every collect
pass: gdelt, fed, sec, ecb, eia, gdelt_doc.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from mizan.core.base import MizanBaseModel

SourceKind = Literal["gdelt_export", "gdelt_doc", "rss"]


class SourceEntry(MizanBaseModel):
    """One registered, approved source. Mirrored in docs/EVENT_LOG.md."""

    source_id: str
    name: str
    kind: SourceKind
    fetch_url: str
    allowed_hosts: tuple[str, ...]
    min_request_interval_seconds: float
    terms_urls: tuple[str, ...]
    conditions: str
    attribution: str
    check_date: date
    open_questions: tuple[str, ...]
    #: Per-operation timeout for a slow source; ``None`` uses the settings default.
    request_timeout_seconds: float | None = None


_CHECK_DATE = date(2026, 11, 28)
_AI_NOTE = "None of the terms pages read on 2026-11-28 mention AI or model training."

_SEC_UNRESOLVED = (
    "UNRESOLVED: automated-access conflict: the webmaster FAQ allows scripted access with a "
    "declared user agent at no more than 10 requests per second, while the privacy page refuses "
    "'unclassified' bots. Recorded as unresolved; not decided by this build."
)

SOURCE_REGISTER: tuple[SourceEntry, ...] = (
    SourceEntry(
        source_id="gdelt",
        name="GDELT 2.0 Events",
        kind="gdelt_export",
        fetch_url="https://data.gdeltproject.org/gdeltv2/lastupdate.txt",
        allowed_hosts=("data.gdeltproject.org",),
        min_request_interval_seconds=5.0,
        terms_urls=("https://www.gdeltproject.org/about.html",),
        conditions=(
            "Unlimited use for academic, commercial or governmental use; redistribution "
            "allowed. Must cite the GDELT Project and link to https://www.gdeltproject.org/"
        ),
        attribution="Cite the GDELT Project and link to https://www.gdeltproject.org/",
        check_date=_CHECK_DATE,
        open_questions=(_AI_NOTE,),
    ),
    SourceEntry(
        source_id="fed",
        name="US Federal Reserve press releases",
        kind="rss",
        fetch_url="https://www.federalreserve.gov/feeds/press_all.xml",
        allowed_hosts=("www.federalreserve.gov",),
        min_request_interval_seconds=0.0,
        terms_urls=("https://www.federalreserve.gov/disclaimer.htm",),
        conditions=(
            "Public domain; cite the Board of Governors of the Federal Reserve System. "
            "Commercial use not mentioned. Third-party copyrighted material excluded."
        ),
        attribution="Cite the Board of Governors of the Federal Reserve System.",
        check_date=_CHECK_DATE,
        open_questions=(_AI_NOTE,),
    ),
    SourceEntry(
        source_id="sec",
        name="US SEC press releases",
        kind="rss",
        fetch_url="https://www.sec.gov/news/pressreleases.rss",
        allowed_hosts=("www.sec.gov",),
        min_request_interval_seconds=0.1,
        terms_urls=(
            "https://www.sec.gov/privacy.htm",
            "https://www.sec.gov/os/webmaster-faq",
        ),
        conditions=(
            "Government content free to access and reuse; cite the SEC. Declare a user agent. "
            "At most 10 requests per second."
        ),
        attribution="Cite the SEC.",
        check_date=_CHECK_DATE,
        open_questions=(_AI_NOTE, _SEC_UNRESOLVED),
    ),
    SourceEntry(
        source_id="ecb",
        name="European Central Bank press releases",
        kind="rss",
        fetch_url="https://www.ecb.europa.eu/rss/press.html",
        allowed_hosts=("www.ecb.europa.eu",),
        min_request_interval_seconds=0.0,
        terms_urls=("https://www.ecb.europa.eu/services/disclaimer/html/index.en.html",),
        conditions=(
            "Free use if the ECB is cited as source and reproduced accurately, with "
            "modifications stated."
        ),
        attribution="Cite as source, reproduce accurately, state modifications.",
        check_date=_CHECK_DATE,
        open_questions=(_AI_NOTE,),
    ),
    SourceEntry(
        source_id="eia",
        name="US EIA Today in Energy",
        kind="rss",
        fetch_url="https://www.eia.gov/rss/todayinenergy.xml",
        allowed_hosts=("www.eia.gov",),
        min_request_interval_seconds=0.0,
        terms_urls=("https://www.eia.gov/about/copyrights_reuse.php",),
        conditions=(
            "Use and distribution allowed. Acknowledge EIA with the publication date. "
            "Third-party items excluded."
        ),
        attribution="Acknowledge EIA with the publication date.",
        check_date=_CHECK_DATE,
        open_questions=(_AI_NOTE,),
    ),
    SourceEntry(
        source_id="gdelt_doc",
        name="GDELT article search (DOC 2.0 API), crypto query",
        kind="gdelt_doc",
        fetch_url="https://api.gdeltproject.org/api/v2/doc/doc",
        allowed_hosts=("api.gdeltproject.org",),
        min_request_interval_seconds=5.0,
        request_timeout_seconds=45.0,
        terms_urls=(
            "https://www.gdeltproject.org/about.html",
            "https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/",
        ),
        conditions=(
            "GDELT datasets: unlimited use for academic, commercial or governmental use; "
            "redistribution allowed. Must cite the GDELT Project and link to "
            "https://www.gdeltproject.org/"
        ),
        attribution="Cite the GDELT Project and link to https://www.gdeltproject.org/",
        check_date=date(2026, 11, 29),
        open_questions=(
            "The terms page covers GDELT datasets and does not name the DOC 2.0 API.",
            "Replies carry headlines written by third-party publishers; their copyright is "
            "not addressed.",
            "The pages read on 2026-11-29 state no rate limit; the live API asks for at most "
            "one request every 5 seconds.",
        ),
    ),
)

SOURCE_IDS: tuple[str, ...] = tuple(entry.source_id for entry in SOURCE_REGISTER)

_BY_ID: dict[str, SourceEntry] = {entry.source_id: entry for entry in SOURCE_REGISTER}


class UnregisteredSourceError(LookupError):
    """Raised when a source id is not in ``SOURCE_REGISTER``."""


def get_source(source_id: str) -> SourceEntry:
    """Returns the registered entry for ``source_id``, or raises ``UnregisteredSourceError``."""
    try:
        return _BY_ID[source_id]
    except KeyError:
        raise UnregisteredSourceError(
            f"source '{source_id}' is not registered; valid ids: {SOURCE_IDS}"
        ) from None
