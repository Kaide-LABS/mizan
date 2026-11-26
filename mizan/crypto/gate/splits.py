"""Leakage-safe walk-forward purged/embargoed splitter; see ``docs/crypto/gate/ENGINE.md``.

Expanding-window, never-shuffled walk-forward splits. Each fold's training prefix
``range(0, train_end)`` is separated from its test block ``range(test_start, test_end)`` by a
gap of ``horizon + embargo`` observations — the purge (``horizon``) drops training rows whose
label window would overlap the test block; the embargo widens that gap further to kill residual
serial-correlation leakage (de Prado; Cerqueira et al. 2020 on why shuffled k-fold leaks on
non-stationary series).
"""

from __future__ import annotations

from pydantic import Field

from mizan.core.base import MizanBaseModel


class WalkForwardSplit(MizanBaseModel):
    fold: int = Field(ge=0)
    train_end: int = Field(ge=1)
    test_start: int = Field(ge=1)
    test_end: int = Field(ge=1)


class InsufficientCandleHistoryError(ValueError):
    """Raised when `n_obs` is too small to build the requested walk-forward folds."""


def walk_forward_splits(
    *,
    n_obs: int,
    horizon: int = 1,
    embargo: int | None = None,
    n_folds: int = 5,
    min_train: int = 32,
) -> tuple[WalkForwardSplit, ...]:
    """Build `n_folds` contiguous, non-overlapping, ascending walk-forward test blocks.

    `embargo` defaults to `horizon`. The full test region is
    `range(min_train + horizon + embargo, n_obs)`, partitioned into `n_folds` contiguous blocks.
    For each fold, `train_end = test_start - horizon - embargo`, so the training prefix
    `range(0, train_end)` always leaves a clean gap of `horizon + embargo` before the test block.
    """
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    if embargo is None:
        embargo = horizon
    if embargo < 0:
        raise ValueError("embargo must be >= 0")
    if n_folds < 1:
        raise ValueError("n_folds must be >= 1")
    if min_train < horizon + 1:
        raise ValueError("min_train must be >= horizon + 1")

    gap = horizon + embargo
    test_region_start = min_train + gap
    n_test_obs = n_obs - test_region_start
    if n_test_obs < n_folds:
        raise InsufficientCandleHistoryError(
            f"n_obs={n_obs} is too small to form {n_folds} fold(s) with min_train={min_train}, "
            f"horizon={horizon}, embargo={embargo}: only {max(n_test_obs, 0)} test observation(s) "
            f"available from index {test_region_start}"
        )

    base_block_size, remainder = divmod(n_test_obs, n_folds)
    splits: list[WalkForwardSplit] = []
    test_start = test_region_start
    for fold in range(n_folds):
        block_size = base_block_size + (1 if fold < remainder else 0)
        test_end = test_start + block_size
        train_end = test_start - gap
        if train_end < min_train:
            raise InsufficientCandleHistoryError(
                f"fold {fold} would have train_end={train_end} < min_train={min_train}"
            )
        splits.append(
            WalkForwardSplit(
                fold=fold, train_end=train_end, test_start=test_start, test_end=test_end
            )
        )
        test_start = test_end

    return tuple(splits)
