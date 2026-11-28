"""Binance public-data candle ingestion (bulk Vision zips + market-data REST)."""

from __future__ import annotations

import hashlib
import io
import zipfile
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from mizan.crypto.models import BinanceSymbolReport, CandleBar, _parse_binance_kline_row
from mizan.crypto.universe import CRYPTO_UNIVERSE
from mizan.data.raw_cache import cache_path, is_cached, read_raw_json, write_raw_json

BINANCE_QUOTE_ASSET = "USDT"
BINANCE_SYMBOLS: dict[str, str] = {t: f"{t}{BINANCE_QUOTE_ASSET}" for t in CRYPTO_UNIVERSE}

_BULK_BASE = "https://data.binance.vision"
_REST_BASE = "https://data-api.binance.vision"
_SUPPORTED_GRANULARITIES = {"1d"}
_REST_PAGE_LIMIT = 1000


class BinanceSymbolNotFoundError(RuntimeError):
    """Raised when a universe ticker has no matching Binance spot symbol."""


class BinanceChecksumError(RuntimeError):
    """Raised when a bulk zip's SHA-256 digest does not match its .CHECKSUM sidecar (or the
    sidecar itself is unavailable) — fail closed, never ingest unverified bytes."""


class UnsupportedGranularityError(RuntimeError):
    """Raised when this module has no mapping for the requested granularity."""


def symbol_for(ticker: str) -> str:
    try:
        return BINANCE_SYMBOLS[ticker]
    except KeyError as exc:
        raise BinanceSymbolNotFoundError(ticker) from exc


def bulk_monthly_url(symbol: str, interval: str, year: int, month: int) -> str:
    period = f"{year:04d}-{month:02d}"
    return (
        f"{_BULK_BASE}/data/spot/monthly/klines/{symbol}/{interval}/"
        f"{symbol}-{interval}-{period}.zip"
    )


def bulk_daily_url(symbol: str, interval: str, d: date) -> str:
    period = d.isoformat()
    return (
        f"{_BULK_BASE}/data/spot/daily/klines/{symbol}/{interval}/"
        f"{symbol}-{interval}-{period}.zip"
    )


def _verify_checksum(zip_bytes: bytes, checksum_text: str) -> None:
    token = checksum_text.split()[0] if checksum_text.split() else ""
    expected = token.strip().lower()
    actual = hashlib.sha256(zip_bytes).hexdigest()
    if len(expected) != 64 or expected != actual:
        raise BinanceChecksumError("bulk zip SHA-256 does not match its .CHECKSUM sidecar")


def _verified_digest_path(zip_path: Path) -> Path:
    """The sidecar marker path recording the SHA-256 digest a cached zip was verified against
    at write time (Part B, red-team R1). Lives next to the cached zip, same stem, `.sha256` ext."""
    return zip_path.with_suffix(zip_path.suffix + ".sha256")


def _fetch_bulk_zip(url: str, *, client: httpx.Client, cache_dir: Path) -> bytes | None:
    """Fetch one bulk Vision zip, cache-first.

    Not-yet-published units (a 404 on the zip itself) return ``None`` rather than raising — the
    orchestrator records the unit as unpublished and falls through to the next layer; a single
    404 is never treated as proof the symbol was never listed (Part B §"Not-yet-published day").

    A missing (404) `.CHECKSUM` sidecar is a loud `BinanceChecksumError` (fail closed): an
    archive period Binance publishes without a checksum is unavailable, never ingested
    unverified.

    Cache reads are NOT trusted blindly (Part B, red-team R1): every cache hit re-computes the
    SHA-256 of the bytes just read from disk and compares it against the digest recorded
    alongside the zip at write time. A truncated/corrupted/tampered cached zip — or a cache
    entry missing its digest marker — raises `BinanceChecksumError` on read rather than being
    silently parsed.
    """
    key = url.removeprefix(f"{_BULK_BASE}/").removesuffix(".zip").replace("/", "_")
    path = cache_path(cache_dir=cache_dir, source="binance/klines", key=key, ext="zip")
    digest_path = _verified_digest_path(path)
    if is_cached(path):
        cached_bytes = path.read_bytes()
        if not is_cached(digest_path):
            raise BinanceChecksumError(
                f"cached bulk zip at {path} has no recorded verified-digest marker; "
                "refusing to parse an unverifiable cache entry"
            )
        recorded_digest = digest_path.read_text(encoding="utf-8").strip()
        actual_digest = hashlib.sha256(cached_bytes).hexdigest()
        if recorded_digest != actual_digest:
            raise BinanceChecksumError(
                f"cached bulk zip at {path} does not match its recorded verified digest "
                "(corrupted or tampered on disk); refusing to parse it"
            )
        return cached_bytes

    response = client.get(url)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    zip_bytes = response.content

    checksum_response = client.get(url + ".CHECKSUM")
    if checksum_response.status_code == 404:
        raise BinanceChecksumError(f"missing .CHECKSUM sidecar for {url}")
    checksum_response.raise_for_status()
    _verify_checksum(zip_bytes, checksum_response.text)

    write_raw_json(path, zip_bytes)
    write_raw_json(digest_path, hashlib.sha256(zip_bytes).hexdigest().encode("ascii"))
    return zip_bytes


def _parse_kline_zip(
    zip_bytes: bytes, *, symbol: str, granularity: str
) -> tuple[CandleBar, ...]:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        (member,) = archive.namelist()
        csv_text = archive.read(member).decode("utf-8")

    bars: dict[datetime, CandleBar] = {}
    for line in csv_text.splitlines():
        if not line.strip():
            continue
        row = line.split(",")
        ts, opening, high, low, close, volume = _parse_binance_kline_row(row)
        bars[ts] = CandleBar(
            exchange="binance",
            symbol=symbol.removesuffix(BINANCE_QUOTE_ASSET),
            granularity=granularity,
            ts=ts,
            open=opening,
            high=high,
            low=low,
            close=close,
            volume=volume,
            source="binance_vision_bulk",
        )
    return tuple(bars[key] for key in sorted(bars))


def _fetch_rest_klines(
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
    *,
    client: httpx.Client,
    cache_dir: Path,
) -> tuple[CandleBar, ...]:
    bars: dict[datetime, CandleBar] = {}
    current_start = start_ms
    while current_start <= end_ms:
        key = f"{symbol}_{interval}_{current_start}_{end_ms}"
        path = cache_path(cache_dir=cache_dir, source="binance/rest_klines", key=key)
        if is_cached(path):
            payload = read_raw_json(path)
        else:
            response = client.get(
                f"{_REST_BASE}/api/v3/klines",
                params={
                    "symbol": symbol,
                    "interval": interval,
                    "startTime": current_start,
                    "endTime": end_ms,
                    "limit": _REST_PAGE_LIMIT,
                },
            )
            if response.status_code == 404:
                write_raw_json(path, b"[]")
                break
            response.raise_for_status()
            write_raw_json(path, response.content)
            payload = read_raw_json(path)

        if not isinstance(payload, list) or not payload:
            break

        last_open_time = current_start
        for raw in payload:
            ts, opening, high, low, close, volume = _parse_binance_kline_row(raw)
            bars[ts] = CandleBar(
                exchange="binance",
                symbol=symbol.removesuffix(BINANCE_QUOTE_ASSET),
                granularity=interval,
                ts=ts,
                open=opening,
                high=high,
                low=low,
                close=close,
                volume=volume,
                source="binance_data_api_klines",
            )
            last_open_time = int(raw[0])

        if len(payload) < _REST_PAGE_LIMIT or last_open_time <= current_start:
            break
        current_start = last_open_time + 1

    return tuple(bars[key] for key in sorted(bars))


def check_symbol_available(
    ticker: str, *, client: httpx.Client, cache_dir: Path
) -> BinanceSymbolReport:
    symbol = symbol_for(ticker)
    key = f"exchangeInfo_{symbol}"
    path = cache_path(cache_dir=cache_dir, source="binance/exchange_info", key=key)
    if is_cached(path):
        payload = read_raw_json(path)
    else:
        response = client.get(f"{_REST_BASE}/api/v3/exchangeInfo", params={"symbol": symbol})
        write_raw_json(path, response.content)
        payload = read_raw_json(path)

    if isinstance(payload, dict):
        code = payload.get("code")
        if code == -1121:
            return BinanceSymbolReport(ticker=ticker, binance_symbol=symbol, exists=False)
        symbols = payload.get("symbols")
        if isinstance(symbols, list):
            for entry in symbols:
                if isinstance(entry, dict) and entry.get("symbol") == symbol:
                    status = entry.get("status")
                    return BinanceSymbolReport(
                        ticker=ticker,
                        binance_symbol=symbol,
                        exists=True,
                        status=str(status) if status is not None else None,
                    )
    return BinanceSymbolReport(ticker=ticker, binance_symbol=symbol, exists=False)


def fetch_binance_candles(
    ticker: str,
    *,
    granularity: str,
    start: datetime,
    end: datetime,
    client: httpx.Client,
    cache_dir: Path,
) -> tuple[CandleBar, ...]:
    """Fetch and stitch bars for one ticker over ``[start, end]``.

    Never backfills or invents: a completed month whose bulk zip 404s contributes no bars for
    that month and the loop simply continues to the next month (Part B §"Not-yet-published
    day" — a single 404 is a recorded gap in the caller's `BinanceSymbolReport`, never proof the
    symbol was never listed). The REST tail only ever extends forward from the latest bulk bar
    (or from ``start`` if no bulk bar exists), so it never silently papers over an interior
    bulk-month 404 with fabricated REST rows for that same month.
    """
    if granularity not in _SUPPORTED_GRANULARITIES:
        raise UnsupportedGranularityError(granularity)
    symbol = symbol_for(ticker)

    bars: dict[datetime, CandleBar] = {}

    month_cursor = date(start.year, start.month, 1)
    end_date = end.astimezone(UTC).date()
    while month_cursor <= end_date:
        next_month = (
            date(month_cursor.year + 1, 1, 1)
            if month_cursor.month == 12
            else date(month_cursor.year, month_cursor.month + 1, 1)
        )
        if (next_month - timedelta(days=1)) <= end_date:
            url = bulk_monthly_url(symbol, granularity, month_cursor.year, month_cursor.month)
            zip_bytes = _fetch_bulk_zip(url, client=client, cache_dir=cache_dir)
            if zip_bytes is not None:
                for bar in _parse_kline_zip(zip_bytes, symbol=symbol, granularity=granularity):
                    bars[bar.ts] = bar
        month_cursor = next_month

    last_bulk_ts = max(bars) if bars else None
    rest_start = last_bulk_ts if last_bulk_ts is not None else start.astimezone(UTC)
    start_ms = int(rest_start.timestamp() * 1000)
    end_ms = int(end.astimezone(UTC).timestamp() * 1000)
    if start_ms <= end_ms:
        for bar in _fetch_rest_klines(
            symbol, granularity, start_ms, end_ms, client=client, cache_dir=cache_dir
        ):
            bars[bar.ts] = bar

    return tuple(bars[key] for key in sorted(bars))
