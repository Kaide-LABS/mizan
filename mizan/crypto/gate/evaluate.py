"""Walk-forward offline forecaster evaluation; see ``docs/crypto/gate/ENGINE.md``.

Ties together the splitter, a `Forecaster`, the DuckDB candle reader and regime labelling into a
frozen `ForecastEvaluation`. The per-observation error fed into `ForecastErrorRow.mae`/`rmse`/
`mean_error` is percentage error, `(predicted - realised) / realised` -- scale-invariant across
tokens of different price levels (Phase 2, AC-R2) -- not raw price difference. No calibration, no
Diebold-Mariano, no verdict (Phase 2 continues these).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from mizan.crypto.gate.candles import read_closes
from mizan.crypto.gate.regimes import label_regime_at
from mizan.crypto.gate.splits import InsufficientCandleHistoryError, walk_forward_splits
from mizan.signal.gate_models import ForecastErrorRow, ForecastEvaluation

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    import duckdb

    from mizan.crypto.gate.forecaster import Forecaster


def _row(scope: str, key: str, errors: list[float], signed: list[float]) -> ForecastErrorRow:
    n = len(errors)
    if n == 0:
        return ForecastErrorRow(scope=scope, key=key, n=0, mae=0.0, rmse=0.0, mean_error=0.0)  # type: ignore[arg-type]
    mae = sum(abs(e) for e in errors) / n
    rmse = math.sqrt(sum(e * e for e in errors) / n)
    mean_error = sum(signed) / n
    return ForecastErrorRow(scope=scope, key=key, n=n, mae=mae, rmse=rmse, mean_error=mean_error)  # type: ignore[arg-type]


def evaluate_forecaster(
    *,
    con: duckdb.DuckDBPyConnection,
    forecaster: Forecaster,
    symbols: Sequence[str],
    granularity: str = "1d",
    horizon: int = 1,
    embargo: int | None = None,
    n_folds: int = 5,
    min_train: int = 32,
    regime_window: int = 14,
    min_regime_rows: int = 30,
    progress: Callable[[str], None] | None = None,
) -> ForecastEvaluation:
    """Run `forecaster` walk-forward against `symbols`' closes and emit frozen OOS evidence.

    For each symbol, splits are built with `walk_forward_splits`; for each test index `t` in
    each fold, `forecaster.forecast(context=closes[:t], horizon=horizon)[horizon - 1]` is scored
    against `closes[t + horizon - 1]`, alongside the naive last-value baseline prediction and the
    causal regime label at `t`. Raises `InsufficientCandleHistoryError` if any symbol is too
    short. `min_regime_rows` is recorded here only as the Phase 2 reporting threshold metadata;
    Phase 1 emits every observed regime as a distinct row regardless of its count.
    """
    from mizan.crypto.gate.forecaster import NaiveLastValueForecaster

    naive = NaiveLastValueForecaster()

    per_token_errors: dict[str, tuple[list[float], list[float]]] = {}
    per_regime_errors: dict[str, tuple[list[float], list[float]]] = {}
    all_errors: list[float] = []
    all_signed: list[float] = []

    oos_symbols: list[str] = []
    oos_realised: list[float] = []
    oos_predicted: list[float] = []
    oos_baseline_predicted: list[float] = []
    oos_regime: list[str] = []

    for symbol in sorted(symbols):
        if progress is not None:
            progress(symbol)
        _, closes = read_closes(con, symbol=symbol, granularity=granularity)
        n_obs = len(closes)
        splits = walk_forward_splits(
            n_obs=n_obs,
            horizon=horizon,
            embargo=embargo,
            n_folds=n_folds,
            min_train=min_train,
        )

        token_errors: list[float] = []
        token_signed: list[float] = []

        for split in splits:
            for t in range(split.test_start, split.test_end):
                target_index = t + horizon - 1
                if target_index >= n_obs or t < 1:
                    continue
                context = closes[:t]
                predicted = forecaster.forecast(context=context, horizon=horizon)[horizon - 1]
                baseline_predicted = naive.forecast(context=context, horizon=horizon)[
                    horizon - 1
                ]
                realised = closes[target_index]
                regime = label_regime_at(closes, t, window=regime_window)

                error = (predicted - realised) / realised
                token_errors.append(error)
                token_signed.append(error)
                all_errors.append(error)
                all_signed.append(error)

                regime_errs, regime_signed = per_regime_errors.setdefault(regime, ([], []))
                regime_errs.append(error)
                regime_signed.append(error)

                oos_symbols.append(symbol)
                oos_realised.append(realised)
                oos_predicted.append(predicted)
                oos_baseline_predicted.append(baseline_predicted)
                oos_regime.append(regime)

        per_token_errors[symbol] = (token_errors, token_signed)

    per_token_rows = tuple(
        _row("token", symbol, *per_token_errors[symbol]) for symbol in sorted(per_token_errors)
    )
    per_regime_rows = tuple(
        _row("regime", regime, *per_regime_errors[regime])
        for regime in sorted(per_regime_errors)
    )
    aggregate_row = _row("aggregate", "ALL", all_errors, all_signed)

    return ForecastEvaluation(
        forecaster_name=forecaster.name,
        provenance=forecaster.provenance,
        horizon=horizon,
        embargo=horizon if embargo is None else embargo,
        n_folds=n_folds,
        per_token_rows=per_token_rows,
        per_regime_rows=per_regime_rows,
        aggregate_row=aggregate_row,
        oos_symbols=tuple(oos_symbols),
        oos_realised=tuple(oos_realised),
        oos_predicted=tuple(oos_predicted),
        oos_baseline_predicted=tuple(oos_baseline_predicted),
        oos_regime=tuple(oos_regime),
    )


__all__ = ["InsufficientCandleHistoryError", "evaluate_forecaster"]
