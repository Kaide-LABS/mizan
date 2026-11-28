"""Tests for mizan/crypto/gate/gate_run.py."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from mizan.crypto.gate.candles import build_in_memory_candles
from mizan.crypto.gate.forecaster import StubForecaster
from mizan.crypto.gate.gate_run import build_gate_run_record, render_summary
from mizan.crypto.gate.run_gate import run_gate
from mizan.crypto.universe import CRYPTO_UNIVERSE


def test_gate_run_record_exposes_reproducibility_envelope() -> None:
    symbols = CRYPTO_UNIVERSE[:3]
    con = build_in_memory_candles(symbols, periods=120, seed=1)
    forecaster = StubForecaster(seed=1)

    verdict = run_gate(con, candidate=forecaster, symbols=symbols, horizon=1)
    record = build_gate_run_record(
        verdict=verdict,
        symbols=symbols,
        horizon=1,
        con=con,
        forecaster=forecaster,
        generated_at=datetime(2026, 11, 28, tzinfo=UTC),
    )
    con.close()

    assert record.data_window_start is not None
    assert record.data_window_end is not None
    assert record.data_window_start <= record.data_window_end
    assert record.symbols == tuple(symbols)
    assert record.horizon == 1
    assert record.forecaster_name == forecaster.name
    assert record.forecaster_provenance == forecaster.provenance
    assert record.code_version


def test_gate_run_record_carries_full_verdict_evidence() -> None:
    symbols = CRYPTO_UNIVERSE[:3]
    con = build_in_memory_candles(symbols, periods=120, seed=1)
    forecaster = StubForecaster(seed=1)

    verdict = run_gate(con, candidate=forecaster, symbols=symbols, horizon=1)
    record = build_gate_run_record(
        verdict=verdict,
        symbols=symbols,
        horizon=1,
        con=con,
        forecaster=forecaster,
        generated_at=datetime(2026, 11, 28, tzinfo=UTC),
    )
    con.close()

    assert record.verdict.outcome in ("pass", "fail", "abstain")
    assert record.verdict.evaluation.per_token_rows
    assert record.verdict.evaluation.per_regime_rows
    assert record.verdict.calibration is not None
    assert record.verdict.dm_vs_naive


def test_gate_run_record_round_trips_through_json() -> None:
    symbols = CRYPTO_UNIVERSE[:3]
    con = build_in_memory_candles(symbols, periods=120, seed=1)
    forecaster = StubForecaster(seed=1)

    verdict = run_gate(con, candidate=forecaster, symbols=symbols, horizon=1)
    record = build_gate_run_record(
        verdict=verdict,
        symbols=symbols,
        horizon=1,
        con=con,
        forecaster=forecaster,
        generated_at=datetime(2026, 11, 28, tzinfo=UTC),
    )
    con.close()

    payload = record.model_dump_json()
    parsed = json.loads(payload)
    assert parsed["symbols"] == list(symbols)
    assert type(record).model_validate_json(payload) == record


def test_render_summary_contains_window_symbols_and_outcome() -> None:
    symbols = CRYPTO_UNIVERSE[:3]
    con = build_in_memory_candles(symbols, periods=120, seed=1)
    forecaster = StubForecaster(seed=1)

    verdict = run_gate(con, candidate=forecaster, symbols=symbols, horizon=1)
    record = build_gate_run_record(
        verdict=verdict,
        symbols=symbols,
        horizon=1,
        con=con,
        forecaster=forecaster,
        generated_at=datetime(2026, 11, 28, tzinfo=UTC),
    )
    con.close()

    summary = render_summary(record)
    assert str(record.data_window_start) in summary
    for symbol in symbols:
        assert symbol in summary
    assert verdict.outcome in summary
