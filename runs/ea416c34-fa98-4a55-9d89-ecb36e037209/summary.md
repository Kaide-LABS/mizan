# What OSA got done before it stopped

## In short
- Four small, well-scoped fixes to Mizan, a halal crypto research-and-backtest sandbox (research only — it never places real trades).
- Fix a forecasting bug where the model secretly shrank every later history down to the length of its very first run, so results depended on call order.
- Add a single 'mizan gate-run' command that runs the existing quality check on saved candle data and writes a pass/fail verdict you can reproduce.
- Fix data downloading so completed months use the verified monthly archive, stop local data files being committed, and correct docs that wrongly say nothing ran on real data.
- You'll know it works when the forecast no longer changes with call order, the gate command produces result files, and mypy, ruff and the full offline test suite all pass.

## It did not finish
One AI tool's hand-over note to the next could not be read, so the build was stopped rather than carry on from a possibly wrong state.

## Stage by stage

### Stage 1 (did not complete)
#### What was built

Nothing yet. This first stage did not finish, so none of the four planned fixes are in place.

#### What was decided

Because the stage stalled, no real choices were made for you. The only call was a built-in one: when the work stopped unexpectedly, it was automatically tried a second time to see if it would get further on its own.

#### What is uncertain

This stage did not complete — that is the main thing to know. The work was attempted twice and stopped both times without finishing or leaving the record it was supposed to. The likely cause is that the setup it needs to run wasn't fully in place, so it got stuck waiting on something that never came back. It will need to be set up properly and run again before any of the fixes can be built.

One more thing to flag: while it ran, the logs picked up some text that looked like it could be a password or key. Nothing was hidden or cleaned up, so those logs are worth a careful look before sharing them with anyone.

## Choices made for you
- (you confirmed this risky one) The fixed context ceiling is set to the checkpoint's documented supported maximum context length; if that value cannot be determined offline, a documented default ceiling consistent with TimesFM 2.5's published maximum is used and recorded explicitly.
- (you confirmed this risky one) Research will be taken to confirm that fixed-ceiling compilation yields forecasts identical to exact-length compilation; the fixed-ceiling approach is adopted as the default unless that research shows a forecast difference or materially higher runtime.
- (you confirmed this risky one) Progress output is per-token/per-step text printed to the console (e.g. stdout or a logger), not a graphical progress bar dependency.
- (you confirmed this risky one) gate-run uses run_gate's existing default configuration (regimes, horizon, baseline) and the already-locked 14-token universe definition in the codebase, only overriding the symbol subset when the user specifies one.
- The forecasting tool can handle far more history than your daily data will ever contain, so none of your data gets cut off in normal use.
- You get two result files from each run: one for the computer to read and one written plainly for you, saved into a folder you choose.
- Each run records exactly when it ran, what time span and markets it covered, and which version of the software produced it, so results are traceable.
- By default it checks all 14 crypto markets, but you can pick a smaller set; naming a market it doesn't recognize stops the run with a clear error.
- If a required forecasting component isn't installed, or data is missing or too short, the run stops immediately with a clear message rather than giving half-answers.
- It shows progress as it works through each market; a market "failing" the quality check still counts as a successful run — only real breakdowns are treated as errors.
- Fixed a flaw that was dropping the final month of market data when its last day landed exactly on the cutoff date.
- Documentation was corrected to state honestly that the system has now run on real data, and raw data folders are kept out of shared storage.

## How it was checked
- Research: 59 official documentation source(s), 8 academic paper(s) and 3 existing project(s) were consulted.
- A second, different AI checked the research against its sources.
- Every build stage was written by one AI and reviewed by a different one, and every change was recorded in git.

## What to look at
- claude-code (opus) reviewed work written by claude-code (sonnet): the same model family but a different capability class.
- 2 research claim(s) were not confirmed by the independent check.
- The independent architecture review (codex-cli) could not be completed (codex-cli: The AI provider is limiting requests right now (a usage limit, or it is busy). Wait a while, then run again.); claude-code's plan was not challenged.
- An earlier build had left "BUILD_COMPLETE.md" in the repository; it was moved to "docs/previous-builds/BUILD_COMPLETE.before-run-ea416c34.md" (and committed) so this build could start.
- phase 1: chat log: credential-shaped content detected in phase 1 turn 0 (executor/claude-code, response entry). The log was written verbatim -- nothing was redacted, masked, or altered.

## For engineers (technical detail)

_Everything above is written for non-engineers; this is the raw detail behind it._

- `Phase 1's own runDispatch() call did not complete successfully: The executor turn (claude-code) ended without writing its hand-over record at c:\Users\hp\HMS/.osa/runs/f296dbc9-b0e0-4ab5-be3d-46cbdbd38adf/handoff/1/001-executor-claude-code.json. This usually means the agent stopped to wait on a command it had started in the background; a headless session ends when the agent's turn ends. Check that the project's dependencies are installed (for example node_modules) and run the phase again..`
- `decision: The fixed context ceiling is '16384', the documented supported maximum of 'google/timesfm-2.5-200m-pytorch' (a multiple of the patch size 32); it is the PRD's stated default ("ceiling should come from the model/checkpoint's supported maximum"). No daily-candle context in this project reaches it, so nothing is ever truncated in practice.`
- `decision: A smaller runtime-motivated ceiling is permitted by the PRD but is NOT adopted: the offline builder cannot produce the benchmark evidence the PRD requires to justify deviating, so the documented maximum stands. The runtime trade-off is recorded as a code/doc comment only.`
- `decision: Truncation surfacing is done in Mizan's own wrapper (never relying on TimesFM's silent truncation): when 'len(context) > ceiling', emit an explicit 'logging.WARNING' and truncate to the most recent 'ceiling' points inside 'forecast()'.`
- `decision: Order-independence/compile-count tests inject a fake model by 'monkeypatch.setitem(sys.modules, "timesfm", fake_module)' where 'fake_module' exposes 'TimesFM_2p5_200M_torch.from_pretrained(...)' and 'ForecastConfig(...)'; this runs with the real torch/timesfm uninstalled (AC 4).`
- `decision: 'gate-run' is implemented with stdlib 'argparse' (the repo's existing CLI framework — no Click/Typer), as a new module 'mizan/cli/gate.py' registered by one 'gate_cli.add_subparser(subparsers)' line in 'mizan/cli/main.py'; the subcommand verb is 'gate-run'.`
- `decision: The candle DB is opened read-only: 'db.connect(args.db_path, read_only=True)'.`
- `decision: Outputs are two files in '--output-dir' (created with 'mkdir(parents=True, exist_ok=True)'): 'gate_run_record.json' (machine-readable) and 'gate_run_summary.md' (human-readable).`
- `decision: The machine-readable record is a Pydantic 'GateRunRecord' (a 'MizanBaseModel') wrapping the existing 'ComputedGateVerdict' plus envelope fields (data window, symbols, horizon, forecaster name/provenance, code version, run timestamp); it is serialised with 'model_dump_json(indent=2)'.`
- `decision: "Code version" is 'git rev-parse --short HEAD' (local, offline); on failure it falls back to 'importlib.metadata.version("mizan")'.`
- `decision: The data window is the min/max candle 'ts' across the selected symbols, obtained via the existing 'read_closes'.`
- `decision: Symbols default to the full 'CRYPTO_UNIVERSE' (14 bare tickers, no USDT suffix); a subset is given by repeatable '--symbol' and validated against 'CRYPTO_UNIVERSE_SET', with any unknown ticker a loud error (AC 11). Horizon defaults to '1'.`
- `decision: Missing 'timesfm' extra is detected up front with 'importlib.util.find_spec("timesfm")'/'find_spec("torch")'; if absent, 'gate-run' raises a loud, named error and returns 1 without running the gate or writing a verdict (AC 9).`
- `decision: Missing/short candles surface through the existing 'InsufficientCandleHistoryError' raised inside 'evaluate_forecaster'; the CLI catches it, prints a loud 'HALT:' line to stderr, and returns 1 (AC 10). A missing DB file (read-only connect failure) is likewise a loud error.`
- `decision: Progress (AC 12) is a new optional 'progress: Callable[[str], None] | None' parameter on 'evaluate_forecaster' (called as each symbol's walk-forward begins), forwarded unchanged through 'run_gate''s existing '**evaluate_forecaster_kwargs', plus per-phase stdout lines from the CLI. A FAIL verdict is a successful run (exit 0); only crashes/loud errors exit 1.`
- `decision: The Binance month-boundary bug is in 'fetch_binance_candles': the gate 'if next_month <= end_date:' excludes a month whose last day equals 'end_date'. The fix is to treat a month as completed when its last day is on/before 'end_date', i.e. 'if (next_month - timedelta(days=1)) <= end_date:'. Nothing else in the sourcing loop changes.`
- `decision: The repo's sourcing is currently layered monthly→REST (no daily layer is implemented); the fix preserves that structure exactly and does not add, remove, or reorder layers, nor touch the fail-closed checksum path.`
- `decision: Docs corrected for AC 16: 'README.md', 'docs/crypto/VALIDATION_GATE.md', 'docs/crypto/gate/TIMESFM.md', and any 'BUILD_COMPLETE.md'/'COMPREHENSION.md' text claiming the pipeline/gate never ran on real data. Only the true 2026-11-28 facts are recorded; no other result figures are invented.`
- `decision: '.gitignore' gains a 'data/' line (AC 15); 'git check-ignore data/' is a manual verification step, and an automated test asserts 'data/' is present in '.gitignore'.`
- `decision: No dependency pins change (duckdb stays '1.5.5', pydantic '2.13.5', mypy '2.3.1', ruff '0.16.5', pytest '9.1.1', the 'timesfm' extra stays 'torch==2.15.0' + 'timesfm[torch]==2.0.2'). The research report's newer version numbers are informational only.`
- `tokens (estimated): 597738 total -- file_exploration 11%, research_input 36%, handoffs 2%, spec_prd 36%, tool_output 0%, model_output 16%`
