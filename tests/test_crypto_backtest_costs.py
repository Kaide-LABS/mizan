"""Part B cost-params tests: the 0.001 fee default and the gt=0.0 floor on both cost rates
(``runs/8febae05-df0e-41c3-b5d7-590831ab998a/spec/PHASE_1_SPEC.md`` Part B, red-team R2)."""

from __future__ import annotations

import argparse

import pydantic
import pytest

import mizan.cli.crypto as crypto_cli
from mizan.crypto.backtest import BacktestCostParams


def test_default_taker_fee_rate_is_point_zero_zero_one() -> None:
    assert BacktestCostParams().taker_fee_rate == 0.001
    assert BacktestCostParams().slippage_rate == 0.0005


def test_both_cost_rates_are_overridable() -> None:
    params = BacktestCostParams(taker_fee_rate=0.002, slippage_rate=0.001)
    assert params.taker_fee_rate == 0.002
    assert params.slippage_rate == 0.001


@pytest.mark.parametrize("field", ["taker_fee_rate", "slippage_rate"])
@pytest.mark.parametrize("value", [0.0, -0.001])
def test_cost_rate_cannot_be_zero_or_negative_via_constructor(field: str, value: float) -> None:
    with pytest.raises(pydantic.ValidationError):
        BacktestCostParams(**{field: value})


def test_cli_rejects_zero_taker_fee_rate_via_flag() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    crypto_cli.add_subparser(subparsers)
    args = parser.parse_args(
        [
            "crypto-pipeline",
            "--start-date", "2024-01-01",
            "--end-date", "2024-01-02",
            "--initial-cash", "1000",
            "--db-path", "ignored.duckdb",
            "--cache-dir", "ignored_cache",
            "--output-path", "ignored.html",
            "--taker-fee-rate", "0",
        ]
    )
    with pytest.raises(pydantic.ValidationError):
        BacktestCostParams(taker_fee_rate=args.taker_fee_rate, slippage_rate=args.slippage_rate)


def test_cli_rejects_zero_slippage_rate_via_flag() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    crypto_cli.add_subparser(subparsers)
    args = parser.parse_args(
        [
            "crypto-pipeline",
            "--start-date", "2024-01-01",
            "--end-date", "2024-01-02",
            "--initial-cash", "1000",
            "--db-path", "ignored.duckdb",
            "--cache-dir", "ignored_cache",
            "--output-path", "ignored.html",
            "--slippage-rate", "0",
        ]
    )
    with pytest.raises(pydantic.ValidationError):
        BacktestCostParams(taker_fee_rate=args.taker_fee_rate, slippage_rate=args.slippage_rate)
