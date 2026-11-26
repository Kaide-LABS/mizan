from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SIGNAL_DIR = _REPO_ROOT / "mizan" / "signal"
_GATE_DIR = _REPO_ROOT / "mizan" / "crypto" / "gate"
_MIZAN_DIR = _REPO_ROOT / "mizan"

_FORBIDDEN_SIGNAL_IMPORTS = ("numpy", "scipy", "timesfm", "torch")
_FORBIDDEN_GATE_IMPORTS = ("httpx", "requests", "socket")
_FORBIDDEN_CALIBRATION_TOKENS = ("quantile", "interval")


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _imports_module(line: str, token: str) -> bool:
    return line.startswith(f"import {token}") or line.startswith(f"from {token}")


def test_signal_package_has_no_heavy_or_forecasting_imports() -> None:
    for path in _SIGNAL_DIR.glob("*.py"):
        for line in _lines(path):
            stripped = line.strip()
            for token in _FORBIDDEN_SIGNAL_IMPORTS:
                found = _imports_module(stripped, token)
                assert not found, f"{path} imports forbidden module {token!r}"


def test_gate_subpackage_has_no_network_imports() -> None:
    for path in _GATE_DIR.glob("*.py"):
        for line in _lines(path):
            stripped = line.strip()
            for token in _FORBIDDEN_GATE_IMPORTS:
                found = _imports_module(stripped, token)
                assert not found, f"{path} imports forbidden module {token!r}"


def test_signal_adapter_token_only_in_contract() -> None:
    for path in _MIZAN_DIR.rglob("*.py"):
        if path.name == "contract.py":
            continue
        text = path.read_text(encoding="utf-8")
        assert "SignalAdapter" not in text, f"{path} references the SignalAdapter token"


def test_gate_subpackage_does_not_import_equity_era_modules() -> None:
    forbidden_modules = ("mizan.screening", "mizan.purification", "mizan.backtest")
    for path in _GATE_DIR.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for module in forbidden_modules:
            assert module not in text, f"{path} references equity-era module {module!r}"


def test_calibration_module_never_references_quantile_or_interval() -> None:
    text = (_GATE_DIR / "calibration.py").read_text(encoding="utf-8").lower()
    for token in _FORBIDDEN_CALIBRATION_TOKENS:
        assert token not in text, f"calibration.py references forbidden token {token!r}"


def test_timesfm_forecaster_has_no_top_level_torch_or_timesfm_import() -> None:
    path = _GATE_DIR / "timesfm_forecaster.py"
    for line in _lines(path):
        # Unindented (module-level) only -- lazy imports inside forecast()/_load_model() are
        # indented and must NOT be flagged here; the real runtime boundary is covered separately
        # by test_constructing_timesfm_forecaster_does_not_import_torch_or_timesfm (R8).
        for token in ("torch", "timesfm"):
            assert not _imports_module(line, token), (
                f"{path} has a top-level import of {token!r}; it must be lazy, inside forecast()"
            )


def test_run_gate_module_has_no_torch_or_timesfm_import() -> None:
    path = _GATE_DIR / "run_gate.py"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    for token in ("torch", "timesfm"):
        assert f"import {token}" not in text, (
            f"{path} imports {token!r}; run_gate must be forecaster-agnostic"
        )


def test_constructing_timesfm_forecaster_does_not_import_torch_or_timesfm() -> None:
    already_imported = {"torch", "timesfm"} & set(sys.modules)
    if already_imported:
        pytest.skip(
            f"{already_imported} already imported this test session; boundary cannot be observed"
        )
    from mizan.crypto.gate.timesfm_forecaster import TimesFM25Forecaster

    TimesFM25Forecaster()
    assert "torch" not in sys.modules
    assert "timesfm" not in sys.modules


def test_pyproject_declares_torch_and_timesfm_only_under_timesfm_extra() -> None:
    pyproject_path = _REPO_ROOT / "pyproject.toml"
    with pyproject_path.open("rb") as handle:
        data = tomllib.load(handle)

    base_deps = data["project"]["dependencies"]
    assert not any(dep.startswith(("torch", "timesfm")) for dep in base_deps), (
        "torch/timesfm must not appear in [project].dependencies"
    )

    extras = data["project"]["optional-dependencies"]
    timesfm_extra = extras["timesfm"]
    assert any(dep.startswith("torch") for dep in timesfm_extra)
    assert any(dep.startswith("timesfm") for dep in timesfm_extra)
