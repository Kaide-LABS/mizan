"""Scrub/offline guards for the Binance pivot (Part B).

Implements `runs/8febae05-df0e-41c3-b5d7-590831ab998a/spec/PHASE_1_SPEC.md` Part B's required
"Grep/scrub guard" test and the `scripts/binance_live_pull.py` never-imported-by-tests guard.
"""

from __future__ import annotations

import re
from pathlib import Path

import mizan.cli.crypto as crypto_cli

_REPO_ROOT = Path(__file__).resolve().parent.parent
_CURRENT_STATE_PATTERN = re.compile(r"\b(coinbase|kraken)\b", re.IGNORECASE)


def _iter_py_files(root: Path) -> list[Path]:
    return sorted(root.rglob("*.py"))


def test_no_module_under_mizan_imports_removed_coinbase_or_kraken_modules() -> None:
    mizan_root = _REPO_ROOT / "mizan"
    offenders = []
    for path in _iter_py_files(mizan_root):
        text = path.read_text(encoding="utf-8")
        if "ingest_coinbase" in text or "ingest_kraken" in text:
            offenders.append(str(path))
    assert offenders == [], f"found a reference to a removed Coinbase/Kraken module: {offenders}"


def test_no_current_state_coinbase_or_kraken_source_strings_remain_under_mizan() -> None:
    mizan_root = _REPO_ROOT / "mizan"
    offenders = []
    for path in _iter_py_files(mizan_root):
        text = path.read_text(encoding="utf-8")
        if _CURRENT_STATE_PATTERN.search(text):
            offenders.append(str(path))
    assert offenders == [], (
        f"current-state Coinbase/Kraken reference remains under mizan/: {offenders}"
    )


def test_crypto_pipeline_cli_help_names_binance_only() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    crypto_cli.add_subparser(subparsers)
    crypto_parser = subparsers.choices["crypto-pipeline"]
    help_text = crypto_parser.format_help()
    assert not _CURRENT_STATE_PATTERN.search(help_text)
    assert "binance" in help_text.lower() or "Binance" in help_text


def test_docs_crypto_markdown_has_no_current_state_coinbase_or_kraken_reference() -> None:
    docs_dir = _REPO_ROOT / "docs" / "crypto"
    # Older, already-superseded PHASE_N_SPEC.md files are allowed to keep a historical
    # "superseded" note naming Coinbase/Kraken (PHASE_1_SPEC.md §"Docs/scrub"). Only the living
    # architecture/roadmap/validation-gate docs must read Binance-only as the current state.
    phase_spec_pattern = re.compile(r"^PHASE_\d+_SPEC\.md$")
    offenders = []
    for path in sorted(docs_dir.rglob("*.md")):
        if phase_spec_pattern.match(path.name):
            continue
        text = path.read_text(encoding="utf-8")
        if _CURRENT_STATE_PATTERN.search(text):
            offenders.append(str(path))
    assert offenders == [], (
        f"current-state Coinbase/Kraken reference remains in docs/crypto/: {offenders}"
    )


def test_binance_live_pull_script_is_never_imported_by_mizan_or_tests() -> None:
    this_file = Path(__file__).resolve()
    import_pattern = re.compile(r"(^|[^\w.])binance_live_pull(?!\.py)\b")
    for root_name in ("mizan", "tests"):
        root = _REPO_ROOT / root_name
        for path in _iter_py_files(root):
            if path.resolve() == this_file:
                continue
            text = path.read_text(encoding="utf-8")
            assert not import_pattern.search(text), (
                f"{path} references scripts/binance_live_pull.py; it must never be imported by "
                "mizan/ or tests/"
            )
