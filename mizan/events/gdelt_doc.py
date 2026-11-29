"""GDELT article search (DOC 2.0 API): request URL and reply parsing. Pure functions, no I/O.

One search per collect pass for crypto news. Records from excluded publishers are dropped
before anything is stored or cached. Only the search reply is read; no article URL is fetched.
See docs/EVENT_LOG.md §11.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from urllib.parse import urlencode, urlsplit

from mizan.core.base import MizanBaseModel
from mizan.events.safe_xml import ParsedItem, finalize_identifier

#: The search term for each token in the locked universe, or ``None`` where the token's name is
#: an ordinary English word and would mostly match unrelated news. BCH is covered by "bitcoin".
UNIVERSE_SEARCH_TERMS: dict[str, str | None] = {
    "BTC": "bitcoin",
    "LTC": "litecoin",
    "BCH": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "ADA": "cardano",
    "AVAX": None,  # "avalanche"
    "DOT": None,  # "polkadot"
    "NEAR": None,  # "near"
    "ATOM": None,  # "cosmos"
    "ALGO": "algorand",
    "XRP": "XRP",
    "XLM": None,  # "stellar"
    "LINK": None,  # "chainlink", as in chain-link fence
}

_GENERAL_TERMS = ("cryptocurrency", "crypto", "stablecoin", "binance")

_TERMS = tuple(
    dict.fromkeys(
        [*(term for term in UNIVERSE_SEARCH_TERMS.values() if term is not None), *_GENERAL_TERMS]
    )
)

SEARCH_QUERY = "(" + " OR ".join(_TERMS) + ")"

#: Publishers whose own terms prohibit this kind of automated reuse (docs/EVENT_LOG.md §4).
EXCLUDED_PUBLISHER_DOMAINS: tuple[str, ...] = ("coindesk.com", "cointelegraph.com")

#: The most records the API returns for one article-list request.
MAX_RECORDS = 250

_TIME_FORMAT = "%Y%m%d%H%M%S"

# A backslash, together with the rest of its escape sequence when that sequence is valid JSON.
_ESCAPE = re.compile(r'\\(["\\/bfnrt]|u[0-9a-fA-F]{4})?')


class GdeltDocError(ValueError):
    """Raised when a search reply is not a usable article list."""


class SearchResult(MizanBaseModel):
    """One parsed search reply, with excluded publishers already removed."""

    items: tuple[ParsedItem, ...]
    excluded_count: int
    #: Records skipped because they were not objects with a URL.
    unusable_count: int
    truncated: bool
    kept_body: bytes


def build_search_url(base_url: str, start: datetime, end: datetime) -> str:
    """Returns the article-list request URL for the naive-UTC window ``start`` to ``end``."""
    params = {
        "query": SEARCH_QUERY,
        "mode": "artlist",
        "format": "json",
        "maxrecords": str(MAX_RECORDS),
        "sort": "datedesc",
        "startdatetime": start.strftime(_TIME_FORMAT),
        "enddatetime": end.strftime(_TIME_FORMAT),
    }
    return f"{base_url}?{urlencode(params)}"


def mentions_excluded_publisher(body: bytes) -> bool:
    """``True`` if an excluded publisher's domain appears anywhere in ``body``."""
    lowered = body.lower()
    return any(domain.encode("ascii") in lowered for domain in EXCLUDED_PUBLISHER_DOMAINS)


def _is_excluded_host(host: str) -> bool:
    host = host.strip().lower().rstrip(".")
    return any(
        host == domain or host.endswith("." + domain) for domain in EXCLUDED_PUBLISHER_DOMAINS
    )


def _is_excluded(url: str, domain: object) -> bool:
    try:
        url_host = urlsplit(url).hostname or ""
    except ValueError:
        url_host = ""
    return _is_excluded_host(url_host) or (isinstance(domain, str) and _is_excluded_host(domain))


def _storable(text: str) -> str:
    """Escapes lone surrogates, which JSON can carry but the database cannot store."""
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


def _load_json(body: bytes) -> object:
    """Decodes a reply, tolerating what one badly encoded headline can do to it.

    Accepts a byte-order mark and raw control characters, replaces undecodable bytes, and
    escapes stray backslashes, so a single article cannot reject every other one.
    """
    text = body.decode("utf-8-sig", errors="replace")
    try:
        return json.loads(text, strict=False)
    except ValueError:
        repaired = _ESCAPE.sub(lambda m: m.group(0) if m.group(1) else "\\\\", text)
    try:
        return json.loads(repaired, strict=False)
    except ValueError as exc:
        stripped = text.strip()
        # Quote only a plain message, and never one that names an excluded publisher.
        if stripped.startswith(("{", "[")):
            detail = "damaged JSON"
        elif mentions_excluded_publisher(body):
            detail = "text naming an excluded publisher"
        else:
            detail = stripped[:200]
        raise GdeltDocError(f"reply is not JSON: {detail!r}") from exc


def parse_search(body: bytes) -> SearchResult:
    """Parses an article-list reply into items keyed by article URL.

    The API reports a bad query as plain text with HTTP 200, so anything that is not a JSON
    article list raises ``GdeltDocError``. Records without a URL are skipped and counted; a
    reply in which no record is usable is an error. A URL repeated within a reply is kept once.
    """
    data = _load_json(body)
    if not isinstance(data, dict) or (data and not isinstance(data.get("articles"), list)):
        raise GdeltDocError("reply is not an article list")
    records: list[object] = data.get("articles", [])

    kept: list[dict[str, object]] = []
    items: list[ParsedItem] = []
    seen: set[str] = set()
    excluded = 0
    unusable = 0
    for record in records:
        url = record.get("url") if isinstance(record, dict) else None
        if not isinstance(record, dict) or not isinstance(url, str) or not url.strip():
            unusable += 1
            continue
        if _is_excluded(url, record.get("domain")):
            excluded += 1
            continue
        if url in seen:
            continue
        seen.add(url)
        kept.append(record)
        raw = json.dumps(record, sort_keys=True, separators=(",", ":")).encode("ascii")
        seen_date = record.get("seendate")
        items.append(
            ParsedItem(
                item_id=finalize_identifier(_storable(url)),
                raw_content=raw,
                content_hash=hashlib.sha256(raw).hexdigest(),
                publisher_timestamp=_storable(seen_date) if isinstance(seen_date, str) else None,
            )
        )

    if records and unusable == len(records):
        raise GdeltDocError("reply has no usable article record")

    return SearchResult(
        items=tuple(items),
        excluded_count=excluded,
        unusable_count=unusable,
        truncated=len(records) >= MAX_RECORDS,
        kept_body=json.dumps({"articles": kept}, separators=(",", ":")).encode("ascii"),
    )
