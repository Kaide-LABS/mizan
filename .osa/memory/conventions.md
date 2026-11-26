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
