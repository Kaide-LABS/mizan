"""Static/structural guard tests (AC 4, 10, 22, 23-code) plus R1, R3, R4 and R10 guards."""

from __future__ import annotations

import ast
import shutil
import subprocess
from pathlib import Path

import pytest

from mizan.cli.events import UnignoredPathError, _check_gitignore_coverage
from mizan.events.http import DisallowedUrlError, EventsHttpClient
from mizan.events.register import SOURCE_REGISTER
from mizan.events.settings import EventsSettings
from tests.events.helpers import Router

REPO_ROOT = Path(__file__).resolve().parents[2]
MIZAN_DIR = REPO_ROOT / "mizan"
EVENTS_PY_FILES = [*list((MIZAN_DIR / "events").rglob("*.py")), MIZAN_DIR / "cli" / "events.py"]

# Allowlist: pre-existing candle-ingestion files are out of scope and may mention binance
# (the market-data host, not the rejected "Binance announcements" source).
BINANCE_ALLOWLIST_DIR = MIZAN_DIR / "crypto"
BINANCE_ALLOWLIST_FILES = {
    MIZAN_DIR / "cli" / "crypto.py",
    MIZAN_DIR / "reporting" / "report.py",
}

_REJECTED_TOKENS = ("coindesk", "cointelegraph", "un.org", "cbn.gov.ng", "sec.gov.ng")
# The article search names two rejected publishers only to exclude them, and searches for the
# word "binance"; neither is a source.
_SEARCH_MODULE = MIZAN_DIR / "events" / "gdelt_doc.py"
_EXCLUSION_TOKENS = ("coindesk", "cointelegraph")
_AGENT_REACH_TOKEN = "agent" + "-" + "reach"


def _all_mizan_py_files() -> list[Path]:
    return list(MIZAN_DIR.rglob("*.py"))


def test_rejected_source_tokens_absent_from_mizan() -> None:
    for path in _all_mizan_py_files():
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        for token in _REJECTED_TOKENS:
            if path == _SEARCH_MODULE and token in _EXCLUSION_TOKENS:
                continue
            assert token not in text, f"{token!r} found in {path}"
        assert _AGENT_REACH_TOKEN not in text, f"agent-reach found in {path}"


def test_binance_only_appears_under_mizan_crypto() -> None:
    for path in _all_mizan_py_files():
        if (
            BINANCE_ALLOWLIST_DIR in path.parents
            or path in BINANCE_ALLOWLIST_FILES
            or path == _SEARCH_MODULE
        ):
            continue
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        assert "binance" not in text, f"'binance' found outside mizan/crypto/: {path}"


def test_no_register_field_contains_a_rejected_token() -> None:
    all_tokens = (*_REJECTED_TOKENS, _AGENT_REACH_TOKEN, "binance")
    for entry in SOURCE_REGISTER:
        blob = " ".join(
            [
                entry.source_id, entry.name, entry.fetch_url, entry.conditions,
                entry.attribution, *entry.allowed_hosts, *entry.terms_urls,
                *entry.open_questions,
            ]
        ).lower()
        for token in all_tokens:
            assert token not in blob


def test_doc_api_host_appears_only_in_the_register() -> None:
    # Built by concatenation so the literal host never appears in this test file either.
    doc_api_host = "api" + "." + "gdeltproject" + "." + "org"
    register = MIZAN_DIR / "events" / "register.py"
    for path in _all_mizan_py_files():
        if path == register:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        assert doc_api_host not in text, f"{doc_api_host!r} found in {path}"


def test_no_scheduler_or_service_tokens_in_mizan() -> None:
    tokens = (
        "schtasks",
        "Schedule" + ".Service",
        "win32com",
        "New-" + "ScheduledTask",
        "Create" + "Service",
    )
    for path in _all_mizan_py_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in tokens:
            assert token not in text, f"{token!r} found in {path}"


def test_default_paths_are_git_ignored() -> None:
    git_exe = shutil.which("git")
    if git_exe is None:
        pytest.skip("git executable not available")
    for rel in ("data/events/events.duckdb", "data/events/raw/gdelt/1.zip"):
        result = subprocess.run(
            [git_exe, "check-ignore", "-q", rel], cwd=str(REPO_ROOT), check=False
        )
        assert result.returncode == 0, f"{rel} is not git-ignored"


def test_no_update_or_delete_sql_strings_in_events_module() -> None:
    store_dir = MIZAN_DIR / "events"
    for path in store_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "UPDATE " not in node.value, f"UPDATE found in {path}"
                assert "DELETE " not in node.value, f"DELETE found in {path}"


def test_no_module_outside_events_and_cli_imports_mizan_events() -> None:
    allowed_dirs = {MIZAN_DIR / "events", MIZAN_DIR / "cli"}
    for path in _all_mizan_py_files():
        if any(d in path.parents for d in allowed_dirs):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("mizan.events"), (
                        f"{path} imports {alias.name}"
                    )
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("mizan.events")
            ):
                raise AssertionError(f"{path} imports from {node.module}")


def test_host_matching_is_exact_not_suffix_or_subdomain(settings: EventsSettings) -> None:
    router = Router()
    client = EventsHttpClient(settings=settings, transport=router.transport())
    with pytest.raises(DisallowedUrlError):
        client.fetch("gdelt", "https://gdeltproject.org/x")
    with pytest.raises(DisallowedUrlError):
        client.fetch(
            "gdelt", "https://api.gdeltproject.org/api/v2/doc/doc?query=x"
        )
    assert router.requests == []


def test_register_values_match_the_spec_table() -> None:
    expected = {
        "gdelt": (
            "https://data.gdeltproject.org/gdeltv2/lastupdate.txt",
            ("data.gdeltproject.org",),
        ),
        "fed": (
            "https://www.federalreserve.gov/feeds/press_all.xml",
            ("www.federalreserve.gov",),
        ),
        "sec": ("https://www.sec.gov/news/pressreleases.rss", ("www.sec.gov",)),
        "ecb": ("https://www.ecb.europa.eu/rss/press.html", ("www.ecb.europa.eu",)),
        "eia": ("https://www.eia.gov/rss/todayinenergy.xml", ("www.eia.gov",)),
        "gdelt_doc": (
            "https://api." + "gdeltproject.org/api/v2/doc/doc",
            ("api." + "gdeltproject.org",),
        ),
    }
    by_id = {entry.source_id: entry for entry in SOURCE_REGISTER}
    for source_id, (fetch_url, allowed_hosts) in expected.items():
        assert by_id[source_id].fetch_url == fetch_url
        assert by_id[source_id].allowed_hosts == allowed_hosts


def test_gdelt_mentions_url_on_same_host_is_still_refused(settings: EventsSettings) -> None:
    router = Router()
    client = EventsHttpClient(settings=settings, transport=router.transport())
    with pytest.raises(DisallowedUrlError):
        client.fetch(
            "gdelt",
            "https://data.gdeltproject.org/gdeltv2/20261128231500.mentions.CSV.zip",
        )
    assert router.requests == []


def test_fed_item_link_url_on_same_host_is_refused(settings: EventsSettings) -> None:
    router = Router()
    client = EventsHttpClient(settings=settings, transport=router.transport())
    with pytest.raises(DisallowedUrlError):
        client.fetch(
            "fed", "https://www.federalreserve.gov/newsevents/pressreleases/x.htm"
        )
    assert router.requests == []


def test_gitignore_coverage_halts_for_unignored_path_inside_a_git_repo(
    tmp_path: Path,
) -> None:
    git_exe = shutil.which("git")
    if git_exe is None:
        pytest.skip("git executable not available")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run([git_exe, "init", "-q"], cwd=str(repo), check=True)
    db_path = repo / "events.duckdb"
    settings = EventsSettings(db_path=db_path)
    with pytest.raises(UnignoredPathError):
        _check_gitignore_coverage(settings)


def test_gitignore_coverage_passes_when_gitignored(tmp_path: Path) -> None:
    git_exe = shutil.which("git")
    if git_exe is None:
        pytest.skip("git executable not available")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run([git_exe, "init", "-q"], cwd=str(repo), check=True)
    (repo / ".gitignore").write_text("data/\n*.duckdb\n", encoding="utf-8")
    db_path = repo / "data" / "events" / "events.duckdb"
    settings = EventsSettings(db_path=db_path)
    _check_gitignore_coverage(settings)  # must not raise


def test_gitignore_coverage_skipped_outside_any_git_tree(tmp_path: Path) -> None:
    settings = EventsSettings(db_path=tmp_path / "events.duckdb")
    _check_gitignore_coverage(settings)  # must not raise: no git tree at all


def test_gitignore_check_opens_no_console_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[int] = []

    def fake_run(*_args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        flags = kwargs["creationflags"]
        assert isinstance(flags, int)
        seen.append(flags)
        return subprocess.CompletedProcess(args=[], returncode=0)

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(shutil, "which", lambda _name: "git")
    monkeypatch.setattr(subprocess, "run", fake_run)

    _check_gitignore_coverage(EventsSettings(db_path=tmp_path / "data" / "events.duckdb"))

    expected = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert seen == [expected, expected]
