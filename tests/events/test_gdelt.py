"""Tests for mizan/events/gdelt.py (AC 5)."""

from __future__ import annotations

import pytest

from mizan.events.gdelt import (
    GDELT_EXPORT_COLUMNS,
    GdeltError,
    parse_export_rows,
    parse_listing,
)
from tests.events.helpers import gdelt_row, make_export_zip, make_listing


def test_parse_listing_picks_export_line_and_rewrites_to_https() -> None:
    zip_bytes = make_export_zip([gdelt_row("1", "20261128231500", "http://example.test/a")])
    listing = make_listing(zip_bytes, "20261128231500")
    entry = parse_listing(listing)
    assert entry.url == "https://data.gdeltproject.org/gdeltv2/20261128231500.export.CSV.zip"
    assert entry.interval == "20261128231500"
    assert entry.size == len(zip_bytes)


def test_export_columns_length_and_tail() -> None:
    assert len(GDELT_EXPORT_COLUMNS) == 61
    assert GDELT_EXPORT_COLUMNS[-2:] == ("DATEADDED", "SOURCEURL")


def test_parse_export_rows_identity_and_timestamp() -> None:
    row = gdelt_row("123456789", "20261128231500", "http://example.test/article")
    items = parse_export_rows(row)
    assert len(items) == 1
    assert items[0].item_id == "123456789"
    assert items[0].publisher_timestamp == "20261128231500"


def test_parse_listing_rejects_non_hex_md5() -> None:
    zip_bytes = make_export_zip([gdelt_row("1", "20261128231500", "http://x")])
    listing = make_listing(zip_bytes, "20261128231500", md5="not-a-valid-md5-value-xxxxxxxx")
    with pytest.raises(GdeltError):
        parse_listing(listing)
