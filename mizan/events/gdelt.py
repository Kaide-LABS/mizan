"""GDELT 2.0 listing, verification, unzip and row parsing.

Implements PHASE_1_SPEC.md "mizan/events/gdelt.py". Pure functions over bytes, no I/O. The listed
URL is only ever fetched after `parse_listing` has validated it stays on `data.gdeltproject.org`
under `/gdeltv2/` with a name matching the export-file pattern; mentions/gkg entries are never
selected.
"""

from __future__ import annotations

import hashlib
import re
import zipfile
import zlib
from io import BytesIO

from mizan.core.base import MizanBaseModel
from mizan.events.safe_xml import ParsedItem

GDELT_EXPORT_COLUMNS: tuple[str, ...] = (
    "GLOBALEVENTID", "SQLDATE", "MonthYear", "Year", "FractionDate",
    "Actor1Code", "Actor1Name", "Actor1CountryCode", "Actor1KnownGroupCode",
    "Actor1EthnicCode", "Actor1Religion1Code", "Actor1Religion2Code",
    "Actor1Type1Code", "Actor1Type2Code", "Actor1Type3Code",
    "Actor2Code", "Actor2Name", "Actor2CountryCode", "Actor2KnownGroupCode",
    "Actor2EthnicCode", "Actor2Religion1Code", "Actor2Religion2Code",
    "Actor2Type1Code", "Actor2Type2Code", "Actor2Type3Code",
    "IsRootEvent", "EventCode", "EventBaseCode", "EventRootCode",
    "QuadClass", "GoldsteinScale", "NumMentions", "NumSources", "NumArticles",
    "AvgTone",
    "Actor1Geo_Type", "Actor1Geo_Fullname", "Actor1Geo_CountryCode",
    "Actor1Geo_ADM1Code", "Actor1Geo_ADM2Code", "Actor1Geo_Lat", "Actor1Geo_Long",
    "Actor1Geo_FeatureID",
    "Actor2Geo_Type", "Actor2Geo_Fullname", "Actor2Geo_CountryCode",
    "Actor2Geo_ADM1Code", "Actor2Geo_ADM2Code", "Actor2Geo_Lat", "Actor2Geo_Long",
    "Actor2Geo_FeatureID",
    "ActionGeo_Type", "ActionGeo_Fullname", "ActionGeo_CountryCode",
    "ActionGeo_ADM1Code", "ActionGeo_ADM2Code", "ActionGeo_Lat", "ActionGeo_Long",
    "ActionGeo_FeatureID",
    "DATEADDED", "SOURCEURL",
)

_EXPORT_URL_RE = re.compile(r"^/gdeltv2/(\d{14})\.export\.CSV\.zip$")
_ALLOWED_HOST = "data.gdeltproject.org"


class GdeltError(ValueError):
    """Raised for any GDELT listing, verification, unzip or row-parsing failure."""


class ListingEntry(MizanBaseModel):
    """The validated export-file line from ``lastupdate.txt``."""

    size: int
    md5: str
    url: str
    interval: str


def to_https(url: str) -> str:
    """Rewrites an ``http://`` prefix to ``https://``; anything else is unchanged."""
    if url.startswith("http://"):
        return "https://" + url[len("http://") :]
    return url


def parse_listing(body: bytes) -> ListingEntry:
    """Parses ``lastupdate.txt``, selecting only the ``*.export.CSV.zip`` line.

    Raises ``GdeltError`` on anything other than exactly one such line, a malformed
    ``<size> <md5> <url>`` line, a non-https/non-allowed-host/non-matching-path URL after
    rewriting, or a non-hex MD5.
    """
    try:
        text = body.decode("ascii")
    except UnicodeDecodeError as exc:
        raise GdeltError(f"listing is not ASCII: {exc}") from exc

    export_lines = [
        line for line in text.splitlines() if line.strip() and ".export.CSV.zip" in line
    ]
    if len(export_lines) != 1:
        raise GdeltError(f"expected exactly one export line, found {len(export_lines)}")

    parts = export_lines[0].split()
    if len(parts) != 3:
        raise GdeltError(f"malformed listing line: {export_lines[0]!r}")
    size_str, md5, raw_url = parts

    if not size_str.isdigit():
        raise GdeltError(f"non-integer size: {size_str!r}")
    size = int(size_str)

    if len(md5) != 32 or not re.fullmatch(r"[0-9a-fA-F]{32}", md5):
        raise GdeltError(f"non-hex md5: {md5!r}")

    https_url = to_https(raw_url)
    if not https_url.startswith("https://"):
        raise GdeltError(f"url is not https after rewrite: {https_url!r}")

    rest = https_url[len("https://") :]
    host, _, path = rest.partition("/")
    path = "/" + path
    if host != _ALLOWED_HOST:
        raise GdeltError(f"disallowed host: {host!r}")
    match = _EXPORT_URL_RE.fullmatch(path)
    if match is None:
        raise GdeltError(f"url does not match the export file pattern: {path!r}")

    return ListingEntry(size=size, md5=md5.lower(), url=https_url, interval=match.group(1))


def verify_export(body: bytes, entry: ListingEntry) -> None:
    """Verifies ``body`` against the listed size and MD5. Raises ``GdeltError`` on a mismatch."""
    if len(body) != entry.size:
        raise GdeltError(f"size mismatch: expected {entry.size} got {len(body)}")
    digest = hashlib.md5(body, usedforsecurity=False).hexdigest()
    if digest != entry.md5:
        raise GdeltError(f"md5 mismatch: expected {entry.md5} got {digest}")


def extract_export_csv(body: bytes, *, max_decompressed_bytes: int) -> bytes:
    """Decompresses the single CSV member of ``body``, capped at ``max_decompressed_bytes``.

    Raises ``GdeltError`` for anything other than exactly one plain, non-encrypted member with
    a safe base-name ending in ``.CSV`` (case-insensitive), for a bad zip, or when the cap is
    exceeded.
    """
    try:
        with zipfile.ZipFile(BytesIO(body)) as archive:
            infos = archive.infolist()
            if len(infos) != 1:
                raise GdeltError(f"expected exactly one zip member, found {len(infos)}")
            info = infos[0]
            if info.flag_bits & 0x1:
                raise GdeltError("encrypted zip member is not allowed")
            name = info.filename
            if "/" in name or "\\" in name or ":" in name or ".." in name:
                raise GdeltError(f"unsafe zip member name: {name!r}")
            if not name.lower().endswith(".csv"):
                raise GdeltError(f"zip member does not end in .CSV: {name!r}")

            chunks: list[bytes] = []
            total = 0
            with archive.open(info) as member:
                while True:
                    chunk = member.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_decompressed_bytes:
                        raise GdeltError(
                            f"decompressed size exceeds {max_decompressed_bytes} bytes"
                        )
                    chunks.append(chunk)
            return b"".join(chunks)
    except zipfile.BadZipFile as exc:
        raise GdeltError(f"BadZipFile: {exc}") from exc
    except (zlib.error, EOFError, NotImplementedError) as exc:
        # A damaged or unsupported member must be a recorded failure, not an escaped error.
        raise GdeltError(f"{type(exc).__name__}: {exc}") from exc


def parse_export_rows(csv_bytes: bytes) -> list[ParsedItem]:
    """Parses a GDELT export CSV (tab-separated, no header, 61 columns) into ``ParsedItem``s.

    ``item_id`` is column 1 (``GLOBALEVENTID``, which must be all digits); ``publisher_timestamp``
    is column 60 (``DATEADDED``) exactly as delivered. Raises ``GdeltError`` for any non-empty
    row that does not have exactly 61 tab-separated fields, or whose ``GLOBALEVENTID`` is not
    all digits — the whole file is rejected, with no items stored.
    """
    lines = csv_bytes.split(b"\n")
    items: list[ParsedItem] = []
    for raw_line in lines:
        line = raw_line[:-1] if raw_line.endswith(b"\r") else raw_line
        if not line:
            continue
        fields = line.split(b"\t")
        if len(fields) != 61:
            raise GdeltError(f"expected 61 tab-separated fields, found {len(fields)}")
        event_id = fields[0].decode("ascii", errors="replace")
        if not event_id.isdigit():
            raise GdeltError(f"non-digit GLOBALEVENTID: {event_id!r}")
        date_added_raw = fields[59]
        try:
            publisher_timestamp: str | None = date_added_raw.decode("ascii")
        except UnicodeDecodeError:
            publisher_timestamp = None
        content_hash = hashlib.sha256(line).hexdigest()
        items.append(
            ParsedItem(
                item_id=event_id,
                raw_content=line,
                content_hash=content_hash,
                publisher_timestamp=publisher_timestamp,
            )
        )
    return items
