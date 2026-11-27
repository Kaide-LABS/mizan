"""Crypto fiqh register; see ``docs/crypto/PHASE_1_SPEC.md`` §A4."""

from __future__ import annotations

from enum import StrEnum

from pydantic import model_validator

from mizan.config.fiqh_params import FiqhParam
from mizan.core.base import MizanBaseModel


class CustodyModel(StrEnum):
    EXCHANGE_QABD_HUKMI = "exchange_qabd_hukmi"
    SELF_CUSTODY = "self_custody"


class CryptoFiqhParams(MizanBaseModel):
    stablecoins_allowed: FiqhParam[bool] = FiqhParam(
        register_id=1,
        value=True,
        source=(
            "islamqa.info Q504160: USDC is the cash leg, yield 0; "
            "exchange USDC rewards (e.g. Binance) never modelled."
        ),
    )
    staking_rewards_enabled: FiqhParam[bool] = FiqhParam(
        register_id=2,
        value=False,
        source="islamqa.info Q106094/Q125758/Q310956: staking rewards disputed; default OFF.",
    )
    custody_model: FiqhParam[CustodyModel] = FiqhParam(
        register_id=3,
        value=CustodyModel.EXCHANGE_QABD_HUKMI,
        source="islamqa.info Q504160: Binance exchange custody accepted as qabd hukmi for V1.",
        primary_source_gap=(
            "FTX-type failure and freeze risk are caveated-not-modelled; "
            "self-custody is the long-term target."
        ),
    )
    memecoin_exclusion_enabled: FiqhParam[bool] = FiqhParam(
        register_id=4,
        value=True,
        source="Maysir/gharar basis: memecoin exclusion is enabled by default as a parameter.",
    )
    data_source_provenance: FiqhParam[str] = FiqhParam(
        register_id=5,
        value="USDT",
        source=(
            "Bulk candle archives (data.binance.vision) are licensed CC BY-NC-SA 4.0 under the "
            "Binance Vision Dataset Terms v1.0 (2026-08-26). Quote asset is USDT for all 14 "
            "universe tokens (BTCUSDT, ETHUSDT, ...) — the global spot host this build is "
            "restricted to has no USD-quoted market for this universe."
        ),
        primary_source_gap=(
            "UNVERIFIED: the licence basis of data-api.binance.vision (the REST host used for "
            "the recent, not-yet-archived tail, source=\"binance_data_api_klines\") is NOT the "
            "same CC BY-NC-SA 4.0 bulk-archive terms and has not been confirmed from a primary "
            "Binance source. It is recorded as unverified, not assumed open, and the report "
            "discloses whenever a backtest result depends on REST-sourced bars."
        ),
    )

    @model_validator(mode="after")
    def _register_ids_are_exactly_one_to_five(self) -> CryptoFiqhParams:
        ids = sorted(getattr(self, name).register_id for name in type(self).model_fields)
        if ids != [1, 2, 3, 4, 5]:
            raise ValueError(f"crypto fiqh register_id set must be exactly 1..5; got {ids}")
        return self


CRYPTO_FIQH_PARAMS = CryptoFiqhParams()
