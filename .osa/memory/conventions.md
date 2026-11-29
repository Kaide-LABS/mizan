# Conventions

Stack, tools and conventions this project uses. One fact per line.

- Technologies/libraries this project documents and relies on: Coinbase (Advanced Trade / Exchange public market data API), Kraken (public REST market data API), DuckDB, TimesFM, Inkling 2 Small (Thinking Machines), gods-eye-view, Agent-Reach, MiroFish _(run 42cd206f, 2026-11-24)_
- Constraint: Existing repo: must reuse the named modules as-is and preserve equity code (parked, importable). _(run 42cd206f, 2026-11-24)_
- Constraint: Data must be free, keyless, and public (no API keys); Coinbase primary, Kraken fallback. _(run 42cd206f, 2026-11-24)_
- Constraint: Every data source must be public or licensed for this use (fatwa part 2: no leaked paid signals/data). _(run 42cd206f, 2026-11-24)_
- Constraint: Research/backtest only: no real money, no live order placement. _(run 42cd206f, 2026-11-24)_
- Constraint: Hard invariants have no config switch and must each be test-proven undisablable. _(run 42cd206f, 2026-11-24)_
- Technologies/libraries this project documents and relies on: TimesFM, google/timesfm-2.5-200m-pytorch, Hugging Face Hub, PyTorch, Pydantic, mypy, ruff, pytest, DuckDB, NumPy, SciPy, statsmodels, pandas _(run 7bc63a0c, 2026-11-26)_
- Constraint: Python with frozen Pydantic models, mypy --strict, ruff clean, pytest green _(run 7bc63a0c, 2026-11-26)_
- Constraint: Existing 565 tests must keep passing; equity-era modules untouched _(run 7bc63a0c, 2026-11-26)_
- Constraint: TimesFM + torch as an optional dependency extra; base install and CI stay light _(run 7bc63a0c, 2026-11-26)_
- Constraint: Must be fully testable offline on synthetic and fixture candles in the DuckDB candles table (Coinbase and Kraken are unreachable from the dev network) _(run 7bc63a0c, 2026-11-26)_
- Constraint: Reference weights must be Apache-2.0 (google/timesfm-2.5-200m-pytorch); NOT the non-commercial 3.0 _(run 7bc63a0c, 2026-11-26)_
- Technologies/libraries this project documents and relies on: Binance Vision (data.binance.vision public data), Binance Spot API (data-api.binance.vision / api/v3/klines, exchangeInfo), Binance spot trading fee schedule, Binance public-data terms of use / licence, httpx... _(run 8febae05, 2026-11-27)_
- Constraint: Python with frozen Pydantic models; mypy --strict clean on mizan/, ruff clean, pytest green. _(run 8febae05, 2026-11-27)_
- Constraint: Binance public data only: data.binance.vision and data-api.binance.vision; no API key, no account, no authenticated endpoint, ever. _(run 8febae05, 2026-11-27)_
- Constraint: Locked invariants: spot only, no leverage, no interest, no derivatives, no fake orders; research and backtest only, no live orders, no real money. _(run 8febae05, 2026-11-27)_
- Constraint: Universe locked at 14 tokens; nine default-reject tokens (including BNB) stay rejected. _(run 8febae05, 2026-11-27)_
- Constraint: Shared plumbing (raw_cache, upsert_candles, bar model, clock, universe) must stay and keep working; remove only Coinbase/Kraken-specific code. _(run 8febae05, 2026-11-27)_
- Technologies/libraries this project documents and relies on: TimesFM, PyTorch, Hugging Face Hub, DuckDB, Binance public market data (data.binance.vision), Typer, Click, Pydantic, pytest, mypy, ruff _(run ea416c34, 2026-11-28)_
- Constraint: Python; existing Mizan crypto codebase; DuckDB for candle storage; TimesFM 2.5 forecaster. _(run ea416c34, 2026-11-28)_
- Constraint: mypy --strict on mizan/, ruff, and the full pytest suite must pass. _(run ea416c34, 2026-11-28)_
- Constraint: All tests must run offline; the builder has no network access. _(run ea416c34, 2026-11-28)_
- Constraint: Forecaster construction must never import torch or timesfm. _(run ea416c34, 2026-11-28)_
- Constraint: Keep the pinned Apache-2.0 checkpoint google/timesfm-2.5-200m-pytorch. _(run ea416c34, 2026-11-28)_
- Technologies/libraries this project documents and relies on: GDELT 2.0 Event Database, Federal Reserve RSS feeds, SEC RSS feeds and webmaster FAQ, ECB RSS feeds, EIA RSS feeds, httpx, DuckDB Python API, Python xml.etree.ElementTree / xml.parsers.expat, defusedxml, Python... _(run 49103a8f, 2026-11-29)_
- Constraint: Python 3.11+, the existing Mizan package layout and conventions; Pydantic models via MizanBaseModel where the repo uses them. _(run 49103a8f, 2026-11-29)_
- Constraint: CLI uses stdlib argparse: a new module (e.g. mizan/cli/events.py) registered in mizan/cli/main.py through an add_subparser function, matching mizan/cli/gate.py. _(run 49103a8f, 2026-11-29)_
- Constraint: HTTP uses httpx (already pinned at 0.28.1). No new HTTP library. _(run 49103a8f, 2026-11-29)_
- Constraint: Storage is a separate DuckDB file (duckdb 1.5.5 is already pinned) plus a raw cache under data/, both git-ignored. Fetched content must never be committed. _(run 49103a8f, 2026-11-29)_
- Constraint: Exactly five approved sources; register entries dated 2026-11-28; required attribution text for GDELT (cite and link), the Fed Board, the SEC, the ECB (cite, reproduce accurately, state modifications) and the EIA (acknowledge with publication date). _(run 49103a8f, 2026-11-29)_
