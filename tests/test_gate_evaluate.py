from __future__ import annotations

import pytest

from mizan.crypto.gate.candles import build_in_memory_candles
from mizan.crypto.gate.evaluate import evaluate_forecaster
from mizan.crypto.gate.forecaster import NaiveLastValueForecaster, StubForecaster
from mizan.crypto.gate.splits import InsufficientCandleHistoryError

_SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]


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
