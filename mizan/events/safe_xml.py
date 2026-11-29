"""Hardened RSS/Atom parser: pure function over bytes, no I/O.

Implements PHASE_1_SPEC.md "mizan/events/safe_xml.py". Uses stdlib ``xml.parsers.expat`` with
handlers that reject any DOCTYPE, entity declaration or external entity reference outright, so
the defence does not depend on which Expat version is installed (no XXE, no billion laughs).

Identity rule (SPEC_ASSUMPTIONS, corrected): an item's identity is its ``guid``/``id`` text if
present; else its link text/``href`` combined unambiguously with its publisher timestamp exactly
as delivered (empty string if absent); else ``"sha256:" + content_hash``. Within one response,
when two or more items would otherwise share that base identity but differ in content, each is
additionally keyed by its own content hash — so collecting a byte-identical response any number
of times never adds a row, even when the response itself contains such a collision.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from xml.parsers import expat

from mizan.core.base import MizanBaseModel

_MAX_IDENTIFIER_LENGTH = 2048
_TIMESTAMP_TAGS = ("pubDate", "published", "updated", "date")


class UnsafeXmlError(ValueError):
    """Raised when the input declares a DOCTYPE, an entity, or an external entity reference."""


class FeedParseError(ValueError):
    """Raised for structurally invalid feed XML (bad root, too-deep nesting, malformed XML)."""


class ParsedItem(MizanBaseModel):
    """One parsed feed item (or GDELT row), with its exact raw bytes and identity."""

    item_id: str
    raw_content: bytes
    content_hash: str
    publisher_timestamp: str | None


@dataclass
class _RawRecord:
    start_byte: int
    order: int = 0
    end_byte: int = 0
    guid_or_id: str | None = None
    link: str | None = None
    timestamp: str | None = None
    tag_stack: list[str] = field(default_factory=list)
    text_stack: list[list[str]] = field(default_factory=list)
    raw: bytes = b""
    content_hash: str = ""


def _local_name(name: str) -> str:
    return name.rsplit(":", 1)[-1]


def _base_identity(record: _RawRecord) -> str | None:
    if record.guid_or_id is not None:
        stripped = record.guid_or_id.strip()
        if stripped:
            return stripped
    if record.link is not None:
        link_stripped = record.link.strip()
        if link_stripped:
            timestamp = record.timestamp if record.timestamp is not None else ""
            return f"{link_stripped}\x00{timestamp}"
    return None


def finalize_identifier(identifier: str) -> str:
    """Replaces an over-long identifier with its digest."""
    if len(identifier) > _MAX_IDENTIFIER_LENGTH:
        digest = hashlib.sha256(identifier.encode("utf-8", errors="surrogateescape")).hexdigest()
        return f"sha256:{digest}"
    return identifier


def parse_feed(body: bytes, *, max_depth: int = 64) -> list[ParsedItem]:
    """Parses an RSS 2.0 or Atom feed, returning one ``ParsedItem`` per ``item``/``entry``.

    Raises ``UnsafeXmlError`` for any DOCTYPE, entity declaration or external entity reference.
    Raises ``FeedParseError`` for a non-rss/feed root, nesting deeper than ``max_depth``, or
    any ``expat.ExpatError``.
    """
    parser = expat.ParserCreate()
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)

    root_seen = False
    depth = 0
    records: list[_RawRecord] = []
    current: _RawRecord | None = None

    def unsafe(*_args: object) -> None:
        raise UnsafeXmlError("DOCTYPE or entity declaration found; unsafe XML rejected")

    parser.StartDoctypeDeclHandler = unsafe
    parser.EntityDeclHandler = unsafe
    parser.ExternalEntityRefHandler = unsafe  # type: ignore[assignment]

    def start_element(name: str, attrs: dict[str, str]) -> None:
        nonlocal root_seen, depth, current
        local = _local_name(name)
        depth += 1
        if depth > max_depth:
            raise FeedParseError(f"nesting deeper than max_depth={max_depth}")
        if not root_seen:
            root_seen = True
            if local not in ("rss", "feed"):
                raise FeedParseError(f"unexpected root element: {name!r}")
        if local in ("item", "entry") and current is None:
            current = _RawRecord(start_byte=parser.CurrentByteIndex, order=len(records))
        if current is not None:
            current.tag_stack.append(local)
            current.text_stack.append([])
            if local == "link":
                rel = attrs.get("rel")
                href = attrs.get("href")
                is_alternate = rel is None or rel == "alternate"
                if href is not None and is_alternate and current.link is None:
                    current.link = href

    def end_element(name: str) -> None:
        nonlocal depth, current
        local = _local_name(name)
        if current is not None:
            text = "".join(current.text_stack.pop())
            current.tag_stack.pop()
            if local in ("guid", "id") and current.guid_or_id is None:
                current.guid_or_id = text
            elif local == "link" and current.link is None and text:
                current.link = text
            elif local in _TIMESTAMP_TAGS and current.timestamp is None:
                current.timestamp = text
            if local in ("item", "entry") and not current.tag_stack:
                end_idx = body.index(b">", parser.CurrentByteIndex) + 1
                current.end_byte = end_idx
                current.raw = body[current.start_byte : current.end_byte]
                current.content_hash = hashlib.sha256(current.raw).hexdigest()
                records.append(current)
                current = None
        depth -= 1

    def char_data(text: str) -> None:
        if current is not None and current.text_stack:
            current.text_stack[-1].append(text)

    parser.StartElementHandler = start_element
    parser.EndElementHandler = end_element
    parser.CharacterDataHandler = char_data

    try:
        parser.Parse(body, True)
    except expat.ExpatError as exc:
        raise FeedParseError(f"ExpatError: {exc}") from exc

    if not root_seen:
        raise FeedParseError("empty document: no root element found")

    groups: dict[str, list[_RawRecord]] = {}
    unidentified: list[_RawRecord] = []
    for record in records:
        base = _base_identity(record)
        if base is None:
            unidentified.append(record)
        else:
            groups.setdefault(base, []).append(record)

    ordered: list[tuple[int, ParsedItem]] = []
    for record in unidentified:
        item_id = finalize_identifier(f"sha256:{record.content_hash}")
        ordered.append(
            (
                record.order,
                ParsedItem(
                    item_id=item_id,
                    raw_content=record.raw,
                    content_hash=record.content_hash,
                    publisher_timestamp=record.timestamp,
                ),
            )
        )
    for base, group in groups.items():
        distinct_hashes = {r.content_hash for r in group}
        collides = len(group) > 1 and len(distinct_hashes) > 1
        for record in group:
            item_id = f"{base}#{record.content_hash}" if collides else base
            item_id = finalize_identifier(item_id)
            ordered.append(
                (
                    record.order,
                    ParsedItem(
                        item_id=item_id,
                        raw_content=record.raw,
                        content_hash=record.content_hash,
                        publisher_timestamp=record.timestamp,
                    ),
                )
            )

    ordered.sort(key=lambda pair: pair[0])
    return [item for _, item in ordered]
