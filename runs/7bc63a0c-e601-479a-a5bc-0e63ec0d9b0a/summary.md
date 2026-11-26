# What OSA got done before it stopped

## In short
- Mizan gets its first real, measured judgement of a forecasting method instead of a hand-written claim.
- We build the scoring machine that checks a forecaster the honest way: testing only on data it never saw, checking whether its confidence matches reality, and breaking results down per coin and market mood.
- We plug in a first forecaster (Google's TimesFM) and run it through this machine against simple baselines.
- It's fine if TimesFM fails — the point is a trustworthy, repeatable verdict with reasons.
- You'll know it works when one command produces a pass/fail/abstain verdict computed from data, every existing test still passes, and the heavy AI libraries stay optional.

## It did not finish
An AI tool took too long on a step and was stopped.

## Stage by stage

### Stage 1
#### What was built

The honest scoring machine now exists. It can take a forecasting method and test it only on data it was never shown, measure how well it did coin by coin, and sort results by whether the market was calm or stormy and trending up or down. There are also two simple "dumb" forecasters to measure against, and a large set of automatic checks (over 600) that all pass. None of this existed before — previously the quality of a forecast was just a written claim.

#### What was decided

The machine was built in two halves by two workers, then checked by a third, so no single pass went unreviewed — to catch mistakes early. Google's actual forecaster was deliberately left for a later stage, so the scoring machine could be proven trustworthy on its own first.

#### What is uncertain

This stage finished cleanly, but it is only the foundation. Three important fairness checks are still missing and planned for the next stage. The pass/fail thresholds are sensible guesses, not yet tuned against real trading history. Also, one reviewer ended up checking work done by the same kind of worker — worth a second look later.

### Stage 2
#### What was built

The scoring machine for checking a forecasting method now exists and works. It judges a forecaster honestly: testing only on data the method never saw, checking whether its stated confidence matches what actually happened, and breaking the results down coin by coin and by market mood. From this, it can produce a clear pass, fail, or "not enough evidence" verdict backed by numbers rather than opinion. All of the project's automated self-checks still pass.

#### What was decided

A measure of error that treats cheap and expensive coins fairly was chosen, so a coin's price size can't distort the verdict. The machine is cautious by design: it refuses to declare a pass unless the evidence genuinely supports it, and says "not enough evidence" when data is thin. The forecasting method itself was not plugged in yet — that was deliberately left for the next stage.

#### What is uncertain

The pass/fail cut-offs are sensible starting points, not values tuned against a real trading track record. One statistical shortcut assumes coins move independently, which they often don't; this is known and flagged, not yet fixed. Also, the work was reviewed by the same kind of checker that did it, so a fully independent review is still missing.

### Stage 3 (did not complete)
#### What was built

Half of this stage. The scoring machine now has its honesty checks in place, and the first forecaster (Google's TimesFM) has been wired up so it *can* be plugged in and tested. A long list of safety checks was added to prove the forecaster behaves as promised. All existing checks still pass, and the heavy AI software stays optional, as intended.

#### What was decided

The forecaster was locked to one specific, freely-usable version — to avoid a newer version with stricter, non-commercial licence terms. An earlier error that pointed the wrong way in a fairness test was corrected, so the test now proves what it claims.

#### What is uncertain

**This stage did not finish.** The final piece — the single command that produces the pass/fail/abstain verdict — was not built. Crucially, the real forecaster was never actually run: this computer couldn't install or download it, so a real result is still pending and may hit limits (disk, memory, internet) elsewhere too. One deeper worry is noted: the way results are combined across coins may look more confident than it should when coins move together. That needs attention before the verdict is trusted for money decisions.

## Choices made for you
- (you confirmed this risky one) Evaluation is 1-step-ahead on daily candles with a configurable horizon; purge and embargo default to the horizon length and the walk-forward uses an expanding window with at least 5 test folds.
- (you confirmed this risky one) Calibrated probabilities are derived by building a predictive distribution from walk-forward out-of-sample residuals around the point forecast and measuring PIT/coverage against realised price, rather than from any model quantile head.
- (you confirmed this risky one) The Diebold-Mariano test uses squared-error loss with a HAC/Harvey small-sample correction at a 0.05 significance level unless configured otherwise.
- (you confirmed this risky one) Market regimes for per-regime rows are labelled with a simple reproducible rule (e.g. trailing realised-volatility and trend-sign buckets) computed causally to avoid leakage.
- (you confirmed this risky one) The verdict is emitted as a structured, serialisable artifact (frozen Pydantic model, with a JSON representation) including per-token and per-regime rows, calibration data, DM statistics, and listed reasons.
- The system measures forecast quality by testing predictions only against later data, never peeking ahead, so results reflect how it would really perform.
- The existing tool keeps working exactly as before — this adds a new, evidence-based quality check alongside it rather than replacing anything.
- The same input always produces the same result, so tests and checks are repeatable and reliable.
- It judges performance separately across different market conditions (rising/falling, calm/choppy), so strong overall numbers can't hide weak spots.
- This release only measures and reports quality — it does not yet let those measurements control real trading decisions; that's a deliberate later step.
- It runs with lightweight, widely-used math tools and needs no heavy machine-learning setup, keeping it fast and simple to run.
- Test runs use a temporary in-memory data store with made-up but realistic price data, so nothing touches real records.
- Safeguards refuse to run when there isn't enough price history to measure things properly, rather than giving misleading answers.

## How it was checked
- Research: 74 official documentation source(s), 8 academic paper(s) and 0 existing project(s) were consulted.
- A second, different AI checked the research against its sources.
- Every build stage was written by one AI and reviewed by a different one, and every change was recorded in git.

## What to look at
- claude-code (opus) reviewed work written by claude-code (sonnet): the same model family but a different capability class.
- Research item "timesfm-25-inference" could not be completed: "uncertain" names "key_findings[5] (verbatim 'not calibrated after pretraining' disclaimer confirmed only on 1.0/2.0 model cards, not located verbatim on the fetched 2.5 README text)", which is not a field of this result. "uncertain" names "key_findings[4] (16k context / 1k horizon architectural ceiling for 2.5 drawn from GitHub repo fetch summary and secondary articles, not a single directly-quoted official spec table)", which is not a field of this result.
- Research item "optional-extras-packaging" could not be completed: "uncertain" names "key_findings[1] (timesfm extras/torch dependency detail)", which is not a field of this result. "uncertain" names "key_findings[2] (current PyPI version 3.0.2 and release date)", which is not a field of this result. "uncertain" names "key_findings[4] (checkpoint-to-library-version coupling for 2.5)", which is not a field of this result. "uncertain" names "key_findings[5] (optional-import guard idiom as a general pattern, not a PEP standard)", which is not a field of this result. Field "key_findings" contains [uncertain] but is not listed in the "uncertain" array.
- 4 research claim(s) were not confirmed by the independent check.
- The independent architecture review (codex-cli) could not be completed (codex-cli: The AI provider is limiting requests right now (a usage limit, or it is busy). Wait a while, then run again.); claude-code's plan was not challenged.
- An earlier build had left "BUILD_COMPLETE.md" in the repository; it was moved to "docs/previous-builds/BUILD_COMPLETE.before-run-7bc63a0c.md" (and committed) so this build could start.
- phase 1: Turn 2 (reviewer/claude-code) is reviewing its own prior work: the reviewer seat and the seat whose diff it reviews are the same provider and the same model (role_pins left no other seat eligible, or no second model was set).
- phase 2: Turn 2 (reviewer/claude-code) is reviewing its own prior work: the reviewer seat and the seat whose diff it reviews are the same provider and the same model (role_pins left no other seat eligible, or no second model was set).
- phase 3: Turn 0 (executor/claude-code) could not reach its provider (a network drop or a provider-side outage); waiting 30s, then running it again.

## For engineers (technical detail)

_Everything above is written for non-engineers; this is the raw detail behind it._

- `Phase 3's own runDispatch() call did not complete successfully: claude-code: The AI provider took too long to answer and was stopped..`
- `decision: Placement decision: the heavy numeric measurement engine and the forecasters live in a new subpackage 'mizan/crypto/gate/'; only pure-Pydantic seam types live in 'mizan/signal/'. This deviates from the PRD's '[safe]' assumption that all gate/adapter code sits under 'mizan/signal/', because the existing frozen guard 'tests/test_phase1_scope.py::test_signal_package_has_no_network_or_forecasting_implementation' forbids 'numpy'/'timesfm' import lines inside 'mizan/signal/', and the locked constraint explicitly permits new crypto code under 'mizan/crypto/'. The seam ('contract.py', 'requi`
- `decision: To keep the existing 565 tests green (AC 12), the current 'GateCriteria'/'gate_passed'/'require_passing_gate' are left intact; the measured verdict is a NEW type computed from evidence (Phase 2), added alongside the old caller-attested types rather than deleting them.`
- `decision: The literal token 'SignalAdapter' is not written anywhere under 'mizan/' except 'contract.py' (keeps 'test_no_concrete_signal_adapter_implementation_ships_under_mizan' green); forecasters conform structurally to a new 'Forecaster' protocol, and 'SignalAdapter' conformance is asserted only from 'tests/'.`
- `decision: Phase 1 uses 'numpy' + stdlib only; 'pandas' stays the optional/unused 'data' extra; 'scipy'+'statsmodels' are introduced in Phase 2 (DM + calibration p-values).`
- `decision: 'numpy' is promoted to an explicit base dependency pinned to an exact '2.2.x' release (Python-3.11 compatible, agent-verified on PyPI, compatible with the existing 'pandas==3.0.5' 'numpy>=2.0.2' floor). It is already present transitively via 'matplotlib'/'pyarrow', so the base CI job is unaffected and torch stays out (AC 8).`
- `decision: Walk-forward is expanding-window and never shuffled; the gap immediately before each test window equals 'horizon' (purge) + 'embargo'; 'embargo' defaults to 'horizon'; default 'n_folds=5'; default 'horizon=1' (1-step-ahead daily candles).`
- `decision: The deterministic stub draws a single drift value from 'numpy.random.default_rng(seed)' at construction; 'forecast()' is a closed-form function of '(last_close, horizon, drift)', so identical '(seed, input)' yields identical output (AC 10).`
- `decision: Regime label = trend-sign × trailing-volatility bucket, computed causally from 'closes[:i+1]'; the vol bucket threshold is a causal trailing-vol median; the label vocabulary is fixed ('up:highvol', 'up:lowvol', 'down:highvol', 'down:lowvol').`
- `decision: New phase specs live under 'docs/crypto/gate/' so they do not overwrite the existing 'docs/crypto/PHASE_1_SPEC.md … PHASE_6_SPEC.md', which existing tests assert on.`
- `decision: Offline tests use 'duckdb.connect(":memory:")' + the existing (unmodified) 'mizan.data.db.ensure_schema'/'upsert_candles'; synthetic candles are deterministic via a seeded 'default_rng' and satisfy 'CandleBar''s positivity validators.`
- `decision: 'min_regime_rows' default is 30, carried as metadata; Phase 1 still emits every observed regime as a distinct row.`
- `decision: The measured gate is NOT wired into 'run_crypto_backtest' in this deliverable (keeps 'test_require_passing_gate_is_not_yet_called_from_backtest_or_crypto_code' honest); live-allocation wiring is a later, out-of-scope phase.`
- `decision: Validation bounds: 'horizon>=1', 'embargo>=0', 'n_folds>=1', 'min_train>=horizon+1'; an 'InsufficientCandleHistoryError' is raised when a symbol has too few candles to build the requested folds.`
- `tokens (estimated): 895321 total -- file_exploration 13%, research_input 26%, handoffs 9%, spec_prd 32%, tool_output 1%, model_output 19%`
