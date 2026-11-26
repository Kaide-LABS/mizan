from __future__ import annotations

import duckdb
import pytest

from mizan.crypto.gate.candles import build_in_memory_candles, synthetic_candles
from mizan.crypto.gate.evaluate import evaluate_forecaster
from mizan.crypto.gate.forecaster import NaiveLastValueForecaster, StubForecaster
from mizan.crypto.gate.splits import InsufficientCandleHistoryError
from mizan.crypto.models import CandleBar
from mizan.data.db import ensure_schema, upsert_candles

_SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]


def _scaled(bars: tuple[CandleBar, ...], factor: float) -> tuple[CandleBar, ...]:
    return tuple(
        bar.model_copy(
            update={
                "open": bar.open * factor,
                "high": bar.high * factor,
                "low": bar.low * factor,
                "close": bar.close * factor,
            }
        )
        for bar in bars
    )


def _build_with_one_symbol_scaled(
    symbols: list[str], *, periods: int, seed: int, scaled_symbol: str, factor: float
) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    ensure_schema(con)
    for index, symbol in enumerate(symbols):
        bars = synthetic_candles(
            symbol=symbol, granularity="1d", periods=periods, seed=seed + index
        )
        if symbol == scaled_symbol:
            bars = _scaled(bars, factor)
        upsert_candles(con, bars)
    return con


def test_evaluate_forecaster_produces_token_regime_and_aggregate_rows() -> None:
    con = build_in_memory_candles(_SYMBOLS, periods=120, seed=1)
    evaluation = evaluate_forecaster(con=con, forecaster=StubForecaster(seed=1), symbols=_SYMBOLS)

    assert {row.key for row in evaluation.per_token_rows} == set(_SYMBOLS)
    assert len(evaluation.per_regime_rows) >= 2
    assert evaluation.aggregate_row.key == "ALL"
    assert evaluation.aggregate_row.n == sum(row.n for row in evaluation.per_token_rows)
    assert evaluation.aggregate_row.n == len(evaluation.oos_realised)
    assert len(evaluation.oos_baseline_predicted) == evaluation.aggregate_row.n


def test_evaluate_forecaster_is_deterministic() -> None:
    con_a = build_in_memory_candles(_SYMBOLS, periods=120, seed=2)
    con_b = build_in_memory_candles(_SYMBOLS, periods=120, seed=2)
    eval_a = evaluate_forecaster(con=con_a, forecaster=StubForecaster(seed=3), symbols=_SYMBOLS)
    eval_b = evaluate_forecaster(con=con_b, forecaster=StubForecaster(seed=3), symbols=_SYMBOLS)
    assert eval_a == eval_b
    assert eval_a.model_dump_json() == eval_b.model_dump_json()


def test_evaluate_forecaster_raises_on_short_history() -> None:
    con = build_in_memory_candles(_SYMBOLS, periods=20, seed=1)
    with pytest.raises(InsufficientCandleHistoryError):
        evaluate_forecaster(con=con, forecaster=NaiveLastValueForecaster(), symbols=_SYMBOLS)


def test_evaluate_forecaster_supports_horizon_greater_than_one() -> None:
    con = build_in_memory_candles(_SYMBOLS, periods=150, seed=4)
    evaluation = evaluate_forecaster(
        con=con, forecaster=NaiveLastValueForecaster(), symbols=_SYMBOLS, horizon=3
    )
    assert evaluation.horizon == 3
    assert evaluation.aggregate_row.n > 0


def test_evaluate_forecaster_no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    def _blocked(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", _blocked)
    con = build_in_memory_candles(_SYMBOLS, periods=120, seed=5)
    evaluate_forecaster(con=con, forecaster=StubForecaster(seed=5), symbols=_SYMBOLS)


def test_embargo_does_not_change_reported_errors_for_stateless_forecaster() -> None:
    # Hold the test region's start fixed (min_train + horizon + embargo) across both runs, so
    # both evaluate the identical set of test indices `t`. The prediction for a given `t` only
    # ever depends on `closes[:t]` and `horizon` (never on `embargo`/`train_end`), so the two
    # evaluations must match exactly -- demonstrating that embargo has no effect on the reported
    # OOS error for a stateless forecaster (docs/crypto/gate/ENGINE.md).
    con_a = build_in_memory_candles(_SYMBOLS, periods=200, seed=6)
    con_b = build_in_memory_candles(_SYMBOLS, periods=200, seed=6)
    eval_a = evaluate_forecaster(
        con=con_a, forecaster=StubForecaster(seed=6), symbols=_SYMBOLS, embargo=0, min_train=82
    )
    eval_b = evaluate_forecaster(
        con=con_b, forecaster=StubForecaster(seed=6), symbols=_SYMBOLS, embargo=50, min_train=32
    )
    assert eval_a.oos_predicted == eval_b.oos_predicted
    assert eval_a.oos_realised == eval_b.oos_realised
    assert eval_a.aggregate_row.mae == eval_b.aggregate_row.mae
    assert eval_a.aggregate_row.rmse == eval_b.aggregate_row.rmse


def test_aggregate_and_regime_error_is_scale_invariant() -> None:
    con_a = _build_with_one_symbol_scaled(
        _SYMBOLS, periods=120, seed=7, scaled_symbol="ETH-USD", factor=1.0
    )
    con_b = _build_with_one_symbol_scaled(
        _SYMBOLS, periods=120, seed=7, scaled_symbol="ETH-USD", factor=100.0
    )
    eval_a = evaluate_forecaster(con=con_a, forecaster=StubForecaster(seed=7), symbols=_SYMBOLS)
    eval_b = evaluate_forecaster(con=con_b, forecaster=StubForecaster(seed=7), symbols=_SYMBOLS)

    assert eval_a.aggregate_row.mae == pytest.approx(eval_b.aggregate_row.mae)
    assert eval_a.aggregate_row.rmse == pytest.approx(eval_b.aggregate_row.rmse)
    regimes_a = {row.key: row for row in eval_a.per_regime_rows}
    regimes_b = {row.key: row for row in eval_b.per_regime_rows}
    assert regimes_a.keys() == regimes_b.keys()
    for key in regimes_a:
        assert regimes_a[key].mae == pytest.approx(regimes_b[key].mae)
        assert regimes_a[key].rmse == pytest.approx(regimes_b[key].rmse)
