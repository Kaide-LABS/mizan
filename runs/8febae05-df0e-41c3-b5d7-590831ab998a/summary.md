# What OSA got done before it stopped

## In short
- Mizan is a halal crypto research-and-backtest sandbox that currently pulls price history from Coinbase and Kraken, which the developer's network can no longer reach.
- This work rips out all Coinbase and Kraken code and makes Binance's free public data the one and only price source — no accounts, no keys, no live trading.
- The same 14 approved coins get screened and backtested exactly as before; only where the numbers come from changes.
- It will honestly report which coins actually exist on Binance and for which dates, and never quietly skip or make up missing data.
- You'll know it works when the full test suite passes offline, old Coinbase/Kraken code and tests are gone, and a documented command pulls real Binance data from the developer's machine.

## It did not finish
The build stopped before it was finished.

## Stage by stage

### Stage 1 (did not complete)
#### What was built
- The agents did not record what they built in this stage.

#### What was decided
- No changes were saved to the project's history in this stage.

#### What is uncertain
- This stage did NOT finish.
- 1 technical problem(s) were recorded; the detail is under "For engineers" at the end of the summary.

## Choices made for you
- (you confirmed this risky one) USDT is chosen as the quote asset for symbol mapping (deepest Binance liquidity), surfaced as a fiqh-register parameter, with USD pairs used only where they exist; this is the default unless the quote-asset decision is set otherwise.
- (you confirmed this risky one) The conservative default taker fee is set to a Binance-documented spot taker rate (research will fix the exact figure); the specific value chosen is a risky assumption per the prompt.
- (you confirmed this risky one) 'Fail loudly' for unavailable/missing data means raising an explicit error or emitting a clearly flagged report entry, consistent with existing Mizan error-handling conventions, rather than logging a warning and continuing.
- The system now pulls all 14 coins priced against the USDT stablecoin — other price pairings aren't offered because the data source doesn't carry them.
- Trading-cost estimates assume a 0.10% fee per trade plus a small slippage allowance, all of which you can adjust if your real costs differ.
- Price history comes from Binance only; the old Coinbase and Kraken sources have been dropped entirely.
- Every downloaded data file is checked for tampering or corruption, and the system stops loudly rather than use anything it can't verify.
- If a coin doesn't exist, or data for a period was never published, it says so plainly instead of guessing or quietly substituting something else.
- Prices are tracked as one bar per day, with every timestamp handled in a single consistent time standard.
- Pulling fresh, up-to-the-minute prices is a separate manual tool with its own instructions; the regular runs work entirely from stored data.
- Data licensing is recorded honestly: the bulk history has a known non-commercial licence, and where the terms are unclear it's flagged as unverified rather than assumed free.

## How it was checked
- Research: 47 official documentation source(s), 0 academic paper(s) and 0 existing project(s) were consulted.
- A second, different AI checked the research against its sources.
- Every build stage was written by one AI and reviewed by a different one, and every change was recorded in git.

## What to look at
- claude-code (opus) reviewed work written by claude-code (sonnet): the same model family but a different capability class.
- 2 research claim(s) were not confirmed by the independent check.
- The independent architecture review (codex-cli) could not be completed (codex-cli: The AI provider is limiting requests right now (a usage limit, or it is busy). Wait a while, then run again.); claude-code's plan was not challenged.
- An earlier build had left "BUILD_COMPLETE.md" in the repository; it was moved to "docs/previous-builds/BUILD_COMPLETE.before-run-8febae05.md" (and committed) so this build could start.

## For engineers (technical detail)

_Everything above is written for non-engineers; this is the raw detail behind it._

- `Phase 1's own runDispatch() call did not complete successfully: claude-code: The AI provider stopped with an error (it exited with code 1)..`
- `decision: Quote asset is USDT for all 14 tokens ('BTCUSDT', …); symbols are mapped '{TICKER}USDT'. USD/other quotes are not attempted (they don't exist on the global spot host this build is restricted to). Surfaced as a fiqh-register parameter (register #5) per the PRD's quote-asset decision.`
- `decision: Default per-side taker fee becomes '0.001' (0.10%, Binance Regular/VIP-0 spot taker, no BNB discount). Slippage default stays '0.0005'. Both keep 'Field(gt=0.0)' (structurally non-zero) and remain overridable via 'BacktestCostParams' and the existing CLI flags.`
- `decision: Timestamp unit is detected per row by magnitude, never by a hard-coded cutover date: 'open_time >= 10**14' ⇒ microseconds, else milliseconds; values '< 10**11' raise 'MalformedCandleRowError' (neither silently dropped nor invented). All rows normalise to a single UTC-aware 'datetime' on the frozen 'CandleBar'.`
- `decision: The REST path ('data-api.binance.vision/api/v3/klines') never sends an 'X-MBX-TIME-UNIT' header, so it stays millisecond-denominated and consistent with the normalised archive path.`
- `decision: Sourcing is layered for an available symbol: monthly bulk zips for fully-completed months, daily bulk zips for completed days of the current/just-completed month, REST klines ('limit<=1000', paginated by 'startTime'/'endTime') for recent days not yet published as archives. Overlap is harmless because 'candles' upsert is keyed on '(exchange, symbol, granularity, ts)'.`
- `decision: A '.CHECKSUM' sidecar is fetched and SHA-256-verified for every bulk zip; a mismatch **or a missing (404) sidecar** is a loud failure ('BinanceChecksumError') — fail closed, never ingest unverified bytes.`
- `decision: Bar interval stays '1d'; 'granularity="1d"' throughout. No new interval is introduced.`
- `decision: Symbol existence is resolved from 'GET /api/v3/exchangeInfo?symbol=…': a '-1121'/absent/non-SPOT symbol is a loud 'BinanceSymbolNotFoundError' with no substitution. 'exchangeInfo' gives present-day status only; the available date range is derived empirically from the first/last fetched candle.`
- `decision: A bulk-unit '404' means "no archive published for this symbol+interval+period" — recorded explicitly as a gap, never treated as proof the symbol never existed and never silently dropped.`
- `decision: 'mizan/crypto/ingest.py''s public entry 'ingest_universe_candles(...)' is rewritten to source from Binance (no Coinbase/Kraken fallback) and now returns 'dict[str, BinanceSymbolReport]' (per-token existence + status + date range); the 'crypto-pipeline' CLI prints availability and its help text names Binance only.`
- `decision: Zip bytes are cached with 'ext="zip"' using the existing 'write_raw_json'/'is_cached' (generic byte writer) and read back via 'Path.read_bytes()'; 'exchangeInfo'/REST JSON uses the existing 'read_raw_json'/'write_raw_json'. The public 'raw_cache' and 'db' APIs are unchanged (shared plumbing stays).`
- `decision: Cache keys use plain symbols, integer millisecond bounds, and 'YYYY-MM[-DD]' date parts only (no colons / no Windows-illegal characters); the zip filename itself is already safe.`
- `decision: The crypto fiqh register gains a 5th entry 'data_source_provenance' ('register_id=5'): bulk archives recorded as CC BY-NC-SA 4.0 (Binance Vision Dataset Terms v1.0, 2026-08-26); the licence basis of 'data-api.binance.vision' recorded as **unverified** in 'primary_source_gap', not assumed open. The 'register_id' validator extends to '1..5' and 'render_crypto_fiqh_register' asserts 5 rows.`
- `decision: The custody/freeze-risk caveat text and the register #1 ('stablecoins_allowed') source string are scrubbed of current-state Coinbase wording and worded to name Binance exchange custody; historical/superseded notes in older 'docs/crypto/PHASE_*_SPEC.md' may keep a "superseded" note.`
- `decision: The live-data path is a documented standalone script 'scripts/binance_live_pull.py' plus a README how-to; it is never imported by the test suite or CI. No rate-limit/backoff engine is built in Phase 1 (offline tests don't need it; the live pull is manual, single-shot).`
- `decision: '_parse_coinbase_row'/'_parse_kraken_row' are removed from 'mizan/crypto/models.py' (Coinbase/Kraken-specific) and replaced by '_parse_binance_kline_row'; 'MalformedCandleRowError', 'CandleBar', and '_finite' stay. 'tests/test_crypto_models.py' is rewritten against the Binance parser and 'exchange="binance"'.`
- `decision: 'mizan/crypto/gate/' is not modified (it never imported the removed modules).`
- `tokens (estimated): 550536 total -- file_exploration 6%, research_input 38%, handoffs 1%, spec_prd 37%, tool_output 0%, model_output 18%`
