"""Tests for mizan/cli/gate.py (happy path)."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

import mizan.cli.gate as gate_cli
import mizan.cli.main as cli_main
from mizan.crypto.gate.candles import synthetic_candles
from mizan.crypto.universe import CRYPTO_UNIVERSE
from mizan.data import db


class _FakeForecastConfig:
    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs


class _FakeModel:
    def compile(self, cfg: _FakeForecastConfig) -> None:
        pass

    def forecast(
        self, *, horizon: int, inputs: list[list[float]]
    ) -> tuple[list[list[float]], list[list[list[float]]]]:
        # Deliberately not identical to the naive last-value baseline: the real Diebold-Mariano
        # comparison divides by the loss series' variance, which is zero (ZeroDivisionError) when
        # the candidate and naive forecasts agree on every point.
        last = inputs[0][-1] * 1.0005
        return [[last] * horizon], [[[] for _ in range(horizon)]]


def _inject_fake_timesfm(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = types.ModuleType("timesfm")
    fake.ForecastConfig = _FakeForecastConfig  # type: ignore[attr-defined]

    class _FakeTimesFM25:
        @staticmethod
        def from_pretrained(model_id: str) -> _FakeModel:
            return _FakeModel()

    fake.TimesFM_2p5_200M_torch = _FakeTimesFM25  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "timesfm", fake)


def _populate_db(db_path: Path, symbols: tuple[str, ...]) -> None:
    con = db.connect(db_path, read_only=False)
    try:
        for index, symbol in enumerate(symbols):
            bars = synthetic_candles(symbol=symbol, periods=120, seed=1 + index)
            db.upsert_candles(con, bars)
    finally:
        con.close()


def test_gate_run_writes_record_and_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _inject_fake_timesfm(monkeypatch)
    symbols = CRYPTO_UNIVERSE[:2]
    db_path = tmp_path / "candles.duckdb"
    output_dir = tmp_path / "out"
    _populate_db(db_path, symbols)

    parser = gate_cli.add_subparser.__globals__["argparse"].ArgumentParser()
    subparsers = parser.add_subparsers()
    gate_cli.add_subparser(subparsers)
    args = parser.parse_args(
        ["gate-run", "--db-path", str(db_path), "--output-dir", str(output_dir),
         "--symbol", symbols[0], "--symbol", symbols[1]]
    )

    returncode = gate_cli.run(args)

    assert returncode == 0
    record_path = output_dir / "gate_run_record.json"
    summary_path = output_dir / "gate_run_summary.md"
    assert record_path.exists()
    assert summary_path.exists()

    payload = json.loads(record_path.read_text(encoding="utf-8"))
    assert payload["symbols"] == list(symbols)

    captured = capsys.readouterr()
    for symbol in symbols:
        assert f"evaluating {symbol}" in captured.out


def _make_args(
    *, db_path: Path, output_dir: Path, symbols: list[str] | None = None, horizon: int = 1
) -> Any:
    parser = gate_cli.add_subparser.__globals__["argparse"].ArgumentParser()
    subparsers = parser.add_subparsers()
    gate_cli.add_subparser(subparsers)
    argv = ["gate-run", "--db-path", str(db_path), "--output-dir", str(output_dir)]
    for symbol in symbols or []:
        argv += ["--symbol", symbol]
    argv += ["--horizon", str(horizon)]
    return parser.parse_args(argv)


def test_gate_run_unknown_symbol_halts_without_writing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _inject_fake_timesfm(monkeypatch)
    db_path = tmp_path / "candles.duckdb"
    output_dir = tmp_path / "out"
    _populate_db(db_path, CRYPTO_UNIVERSE[:1])

    args = _make_args(db_path=db_path, output_dir=output_dir, symbols=["NOTREAL"])
    returncode = gate_cli.run(args)

    assert returncode == 1
    assert not output_dir.exists()
    captured = capsys.readouterr()
    assert "HALT" in captured.err
    assert "NOTREAL" in captured.err


def test_gate_run_missing_timesfm_extra_halts_without_running_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "candles.duckdb"
    output_dir = tmp_path / "out"
    symbols = CRYPTO_UNIVERSE[:1]
    _populate_db(db_path, symbols)

    import importlib.util

    original_find_spec = importlib.util.find_spec

    def _fake_find_spec(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "timesfm":
            return None
        return original_find_spec(name, *args, **kwargs)

    monkeypatch.setattr(importlib.util, "find_spec", _fake_find_spec)

    args = _make_args(db_path=db_path, output_dir=output_dir, symbols=list(symbols))
    returncode = gate_cli.run(args)

    assert returncode == 1
    assert not output_dir.exists()
    captured = capsys.readouterr()
    assert "HALT" in captured.err
    assert "mizan[timesfm]" in captured.err


def test_gate_run_insufficient_candle_history_halts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _inject_fake_timesfm(monkeypatch)
    db_path = tmp_path / "candles.duckdb"
    output_dir = tmp_path / "out"
    con = db.connect(db_path, read_only=False)
    try:
        symbol = CRYPTO_UNIVERSE[0]
        bars = synthetic_candles(symbol=symbol, periods=3, seed=1)
        db.upsert_candles(con, bars)
    finally:
        con.close()

    args = _make_args(db_path=db_path, output_dir=output_dir, symbols=[symbol])
    returncode = gate_cli.run(args)

    assert returncode == 1
    assert not output_dir.exists()
    captured = capsys.readouterr()
    assert "HALT: InsufficientCandleHistoryError" in captured.err


def test_gate_run_valid_subset_runs_only_those_symbols(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _inject_fake_timesfm(monkeypatch)
    db_path = tmp_path / "candles.duckdb"
    output_dir = tmp_path / "out"
    symbols = CRYPTO_UNIVERSE[:2]
    _populate_db(db_path, CRYPTO_UNIVERSE[:4])

    args = _make_args(db_path=db_path, output_dir=output_dir, symbols=list(symbols))
    returncode = gate_cli.run(args)

    assert returncode == 0
    payload = json.loads((output_dir / "gate_run_record.json").read_text(encoding="utf-8"))
    assert payload["symbols"] == list(symbols)
    captured = capsys.readouterr()
    for symbol in symbols:
        assert f"evaluating {symbol}" in captured.out
    assert f"evaluating {CRYPTO_UNIVERSE[2]}" not in captured.out


def test_gate_run_end_to_end_via_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _inject_fake_timesfm(monkeypatch)
    symbols = ("BTC", "ETH")
    db_path = tmp_path / "candles.duckdb"
    output_dir = tmp_path / "out"
    _populate_db(db_path, symbols)

    returncode = cli_main.main(
        [
            "gate-run",
            "--db-path", str(db_path),
            "--output-dir", str(output_dir),
            "--symbol", "BTC",
            "--symbol", "ETH",
        ]
    )

    assert returncode == 0
    assert (output_dir / "gate_run_record.json").exists()
    assert (output_dir / "gate_run_summary.md").exists()
