# Handoff from phase 3

Outcome: NOT completed (exit 10).

## Turns
- turn 0 executor/claude-code: failed
- turn 1 executor/claude-code: completed
- turn 2 executor/claude-code: failed

## Work done
- executor/claude-code: Completed Part A0 and Part A of PHASE_3_SPEC.md (this is the first executor turn in this run's phase 3; it is a retry after a network/provider outage cut off a prior attempt, whose uncommitted Part A0 work and an uncommitted draft of timesfm_forecaster.py were found already in the working tree and verified, completed, and committed). Part A0: confirmed the already-present test_diebold_mariano_combined_p_value_is_anticonservative_under_correlation (R5) and the independence-assumption comment above the chi_sq combination line in diebold_mariano.py, and the already-present test_score_verdict_is_pure_and_deterministic (I1) in test_gate_scoring.py; fixed the R5 test's fixture, which as found asserted the wrong inequality direction (its original realised/predicted/baseline values made the single-symbol p-value already near 1, so doubling it under correlation pushed the combined p-value up, not down) by replacing it with a fixture where the candidate forecast is genuinely closer to the realised value than the baseline is, producing a small single-symbol p-value that the duplicated-symbol combined p-value is then shown to be correlation-anti-conservatively smaller than. Part A: verified the already-present mizan/crypto/gate/timesfm_forecaster.py (TimesFM25Forecaster, TimesFMPinnedModelError, TimesFMNotInstalledError) matches the spec's interface exactly (pin/reject validation in __init__ before any import, lazy import of torch/timesfm inside forecast()/_load_model() only, float-casting every returned element). Verified live against PyPI that timesfm==2.0.2 (the latest release exposing TimesFM_2p5_200M_torch, confirmed by downloading and inspecting the wheel) requires torch>=2.0.0 via its own torch extra, and added pyproject.toml's new [project.optional-dependencies].timesfm extra pinning torch==2.15.0 and timesfm[torch]==2.0.2, kept out of [project].dependencies; added a matching [[tool.mypy.overrides]] entry for torch.*/timesfm.* (ignore_missing_imports) alongside the existing numpy/scipy overrides, since neither package is installed in this environment. Wrote tests/test_gate_timesfm.py: construction without torch/timesfm installed, rejection of non-pinned model ids (including a 3.0 spelling) before any import, Forecaster protocol conformance, non-empty provenance fields, a skipif-guarded TimesFMNotInstalledError assertion for this environment (torch/timesfm are not installed here), and a skip-guarded real-forecast test (skipped here) asserting every returned element has type(value) is float (Implications I2). Extended tests/test_gate_scope.py: a module-level-only (not indentation-stripped) check that timesfm_forecaster.py has no top-level torch/timesfm import, a parallel check for the not-yet-existing run_gate.py (no-ops until Part B adds the file), a sys.modules-based runtime check that merely constructing TimesFM25Forecaster() never imports torch/timesfm (Red-team R8, stronger than a source grep), and a tomllib-based pyproject.toml metadata check that torch/timesfm appear only under project.optional-dependencies.timesfm and never in project.dependencies. Fixed one pre-existing ruff line-length violation (E501) in the already-present test_gate_scoring.py I1 test that had not been caught before this turn. Ran ruff check . (clean), mypy --strict mizan tests (same 10 pre-existing equity-era errors as the prior phase's confirmed baseline, no new errors, and timesfm_forecaster.py itself type-checks clean), and the full pytest suite (640 passed, 1 skipped -- the real-TimesFM-forecast test, because torch/timesfm are not installed in this environment; no failures). Did not attempt the Part B deliverables (run_gate.py, tests/test_gate_run_gate.py, docs/crypto/gate/TIMESFM.md, the README edit, or [OSA: truncated, the agent wrote 4533 characters]

## Files changed
- mizan/crypto/gate/diebold_mariano.py
- mizan/crypto/gate/timesfm_forecaster.py
- pyproject.toml
- tests/test_gate_diebold_mariano.py
- tests/test_gate_scope.py
- tests/test_gate_scoring.py
- tests/test_gate_timesfm.py

## Commits
- Close Phase 2 I1/R5 backfill and add Phase 3 Part A: TimesFM 2.5 adapter + optional extra

## Next steps recorded by the agents
- Part B: implement mizan/crypto/gate/run_gate.py composing evaluate_forecaster -> compute_calibration -> diebold_mariano (vs naive, and vs an optional comparison forecaster) -> score_verdict, catching diebold_mariano's HLN ValueError per comparison and translating it into score_verdict's existing n=0 abstain-sentinel pattern so run_gate itself never raises on that boundary.
- Part B: write tests/test_gate_run_gate.py (stub-forecaster shape/composition test, a non-None comparison test using NaiveLastValueForecaster, the HLN-guard-catch-to-abstain test, and a skipif-guarded real-TimesFM composition test), and add the one additional test_gate_scope.py assertion that run_gate.py imports neither torch nor timesfm if not already covered.
- Part B: write docs/crypto/gate/TIMESFM.md documenting the pin and its Apache-2.0-vs-3.0-non-commercial rationale, the lazy-import contract, the pip install 'mizan[timesfm]' instruction, run_gate's composition order, and the required real TimesFM verdict run's literal recorded outcome -- or, if the Part B agent's own sandbox cannot reach PyPI/Hugging Face Hub or lacks the disk/memory for the ~200M-parameter checkpoint, an honest 'could not execute  [OSA: truncated, the agent wrote 533 characters]
- Part B: edit README.md's 'What is not built' section to remove the stale 'no signal adapter exists' bullet and replace it with an accurate statement of what Phases 1-3 shipped (measured gate + TimesFM 2.5 zero-shot adapter, offline/synthetic-candle-tested) versus what remains unbuilt (a real-data Coinbase/Kraken run, allocation/CLI wiring), and record the gods-eye-view identity / islamqa Q106094/Q125758/Q310956 / Inkling 2 calibration items as explicitly open in TIMESFM.md or README.md.
- Record in TIMESFM.md whatever wall-clock time and disk footprint the real TimesFM run actually takes (Red-team R9), as the first real data point for a future CI timeout budget -- do not invent a number.
- A follow-on phase or review should decide whether Fisher's-method's cross-symbol independence assumption (now demonstrated anti-conservative under correlation by this turn's R5 test) needs a correlation-aware alternative before the gate's combined DM p-value is trusted for allocation-adjacent decisions; this turn only proves the anti-conservatism is real, per the spec's own framing, it does not fix it.

## Open questions
- Whether the Part B agent's sandbox will actually have egress to PyPI and the Hugging Face Hub (and sufficient disk/memory) to install torch/timesfm and download the pinned ~200M-parameter google/timesfm-2.5-200m-pytorch checkpoint for the required real run is unknown from this turn; this environment itself does not have torch/timesfm installed, so the real-forecast test and the real run were both left for Part B exactly as the spec allows.
- Phase 2's default significance/evidence thresholds (alpha=0.05, min_calibration_points=50) remain sane defaults, not independently calibrated against any historical live-trading track record; unchanged open question carried from the prior phase.
- Whether Fisher's-method's cross-symbol independence assumption needs a correlation-aware alternative before the gate's combined DM p-value is trusted for allocation-adjacent decisions remains open; this turn's R5 test only proves the anti-conservatism is real.

## Problems
- claude-code: The AI provider took too long to answer and was stopped.

## Warnings
- Turn 0 (executor/claude-code) could not reach its provider (a network drop or a provider-side outage); waiting 30s, then running it again.
