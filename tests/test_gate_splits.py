from __future__ import annotations

import pytest

from mizan.crypto.gate.splits import InsufficientCandleHistoryError, walk_forward_splits


@pytest.mark.parametrize(
    ("horizon", "embargo", "n_folds"),
    [(1, None, 5), (1, 0, 3), (2, 1, 4), (3, 5, 2), (1, 1, 10)],
)
def test_walk_forward_splits_are_leakage_safe(
    horizon: int, embargo: int | None, n_folds: int
) -> None:
    n_obs = 500
    min_train = 32
    splits = walk_forward_splits(
        n_obs=n_obs, horizon=horizon, embargo=embargo, n_folds=n_folds, min_train=min_train
    )
    effective_embargo = horizon if embargo is None else embargo
    gap = horizon + effective_embargo

    assert len(splits) == n_folds

    previous_test_end = None
    previous_test_start = -1
    for split in splits:
        assert split.train_end <= split.test_start - gap
        assert split.train_end >= min_train

        training_indices = set(range(0, split.train_end))
        purge_and_test_indices = set(range(split.test_start - gap, split.test_end))
        assert training_indices.isdisjoint(purge_and_test_indices)

        assert split.test_start > previous_test_start
        previous_test_start = split.test_start

        if previous_test_end is not None:
            assert split.test_start >= previous_test_end
        previous_test_end = split.test_end

    # training prefix is the ascending, unshuffled range(0, train_end)
    first_train = list(range(0, splits[0].train_end))
    assert first_train == sorted(first_train)


def test_insufficient_history_raises() -> None:
    with pytest.raises(InsufficientCandleHistoryError):
        walk_forward_splits(n_obs=34, horizon=1, embargo=1, n_folds=5, min_train=32)


def test_validation_bounds() -> None:
    with pytest.raises(ValueError, match="horizon"):
        walk_forward_splits(n_obs=500, horizon=0)
    with pytest.raises(ValueError, match="embargo"):
        walk_forward_splits(n_obs=500, horizon=1, embargo=-1)
    with pytest.raises(ValueError, match="n_folds"):
        walk_forward_splits(n_obs=500, horizon=1, n_folds=0)
    with pytest.raises(ValueError, match="min_train"):
        walk_forward_splits(n_obs=500, horizon=5, min_train=1)
