from __future__ import annotations

from pathlib import Path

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
