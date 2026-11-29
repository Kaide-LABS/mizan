"""Tests for mizan/events/register.py (AC 2)."""

from __future__ import annotations

from datetime import date

from mizan.events.register import SOURCE_IDS, SOURCE_REGISTER, UnregisteredSourceError, get_source


def test_exactly_six_entries_in_order() -> None:
    assert SOURCE_IDS == ("gdelt", "fed", "sec", "ecb", "eia", "gdelt_doc")


def test_every_entry_has_required_fields() -> None:
    for entry in SOURCE_REGISTER:
        assert entry.terms_urls
        assert entry.conditions
        expected = date(2026, 11, 29 if entry.source_id == "gdelt_doc" else 28)
        assert entry.check_date == expected
        assert entry.open_questions


def test_sec_open_questions_record_the_unresolved_conflict() -> None:
    sec = get_source("sec")
    joined = " ".join(sec.open_questions)
    assert "UNRESOLVED" in joined
    assert "automated" in joined.lower()


def test_all_fetch_urls_are_https_with_host_in_allowed_hosts() -> None:
    for entry in SOURCE_REGISTER:
        assert entry.fetch_url.startswith("https://")
        host = entry.fetch_url[len("https://") :].split("/")[0]
        assert host in entry.allowed_hosts


def test_get_source_unregistered_id_raises() -> None:
    import pytest

    with pytest.raises(UnregisteredSourceError):
        get_source("not-a-real-source")
