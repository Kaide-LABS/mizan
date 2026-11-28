"""AC 15/16: `.gitignore` ignores `data/`; no current-state doc claims the pipeline/gate has never
run on real data."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_STALE_PHRASES = (
    "has not, as of this writing, been run end to end against real",
    "never run on real data",
    "never ran on real data",
    "Results on real market data are still to come",
)

_DOCS_TO_CHECK = (
    "README.md",
    "docs/crypto/VALIDATION_GATE.md",
    "docs/crypto/gate/TIMESFM.md",
    "COMPREHENSION.md",
)


def test_gitignore_contains_data_dir() -> None:
    gitignore_text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/" in gitignore_text.splitlines()


def test_no_current_doc_claims_never_run_on_real_data() -> None:
    for relative_path in _DOCS_TO_CHECK:
        path = REPO_ROOT / relative_path
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        for phrase in _STALE_PHRASES:
            assert phrase not in text, f"{relative_path} still contains stale phrase: {phrase!r}"
