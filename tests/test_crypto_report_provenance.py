"""Part B report-provenance tests: red-team R4 (unequal token histories), R5 (non-TRADING
freeze-risk disclosure), R6 (REST-sourced-bars disclosure), the 5-row fiqh register, and the
Binance-naming of the custody/freeze-risk caveat text."""

from __future__ import annotations

from datetime import date

from mizan.core.caveats import Caveat
from mizan.crypto.fiqh_register import CRYPTO_FIQH_PARAMS
from mizan.crypto.models import BinanceSymbolReport
from mizan.crypto.report import render_crypto_data_provenance, render_crypto_fiqh_register
from mizan.reporting.report import CAVEAT_DESCRIPTIONS


def _report(**overrides: object) -> BinanceSymbolReport:
    defaults: dict[str, object] = {
        "ticker": "BTC",
        "binance_symbol": "BTCUSDT",
        "exists": True,
        "status": "TRADING",
        "first_date": date(2024, 1, 1),
        "last_date": date(2024, 1, 31),
    }
    defaults.update(overrides)
    return BinanceSymbolReport(**defaults)  # type: ignore[arg-type]


def test_render_crypto_fiqh_register_emits_five_rows_with_licence_text() -> None:
    html_out = render_crypto_fiqh_register(CRYPTO_FIQH_PARAMS)
    tbody = html_out.split("<tbody>")[1].split("</tbody>")[0]
    assert tbody.count("<tr>") == 5
    assert "CC BY-NC-SA" in html_out
    assert "unverified" in html_out.lower()


def test_data_provenance_renders_no_report_sentence_when_empty() -> None:
    html_out = render_crypto_data_provenance(())
    assert "No Binance ingestion report is available" in html_out


def test_data_provenance_warns_on_unequal_token_histories() -> None:
    reports = (
        _report(ticker="BTC", first_date=date(2024, 1, 1), last_date=date(2024, 12, 31)),
        _report(ticker="SOL", first_date=date(2024, 6, 1), last_date=date(2024, 12, 31)),
    )
    html_out = render_crypto_data_provenance(reports)
    assert "Unequal token histories" in html_out


def test_data_provenance_no_warning_when_token_histories_match() -> None:
    reports = (
        _report(ticker="BTC", first_date=date(2024, 1, 1), last_date=date(2024, 12, 31)),
        _report(ticker="ETH", first_date=date(2024, 1, 1), last_date=date(2024, 12, 31)),
    )
    html_out = render_crypto_data_provenance(reports)
    assert "Unequal token histories" not in html_out


def test_data_provenance_flags_non_trading_status_as_freeze_risk() -> None:
    reports = (_report(ticker="AVAX", status="BREAK"),)
    html_out = render_crypto_data_provenance(reports)
    assert "Freeze-risk caveat" in html_out
    assert "BREAK" in html_out
    assert "AVAX" in html_out


def test_data_provenance_no_freeze_risk_text_when_all_trading() -> None:
    reports = (_report(ticker="BTC", status="TRADING"),)
    html_out = render_crypto_data_provenance(reports)
    assert "Freeze-risk caveat" not in html_out


def test_data_provenance_discloses_rest_sourced_bars_when_present() -> None:
    reports = (_report(ticker="DOT", has_rest_bars=True),)
    html_out = render_crypto_data_provenance(reports)
    assert "unverified-licence" in html_out.lower() or "Unverified-licence" in html_out
    assert "DOT" in html_out


def test_data_provenance_no_rest_disclosure_when_all_bars_are_bulk_sourced() -> None:
    reports = (_report(ticker="BTC", has_rest_bars=False),)
    html_out = render_crypto_data_provenance(reports)
    assert "data-api.binance.vision" not in html_out


def test_custody_freeze_risk_caveat_names_binance() -> None:
    assert "Binance" in CAVEAT_DESCRIPTIONS[Caveat.CUSTODY_FREEZE_RISK]
