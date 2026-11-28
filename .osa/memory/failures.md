# Failures and fixes

What went wrong in past runs and what resolved it. One fact per line.

- Run stopped: One AI tool's hand-over note to the next could not be read, so the build was stopped rather than carry on from a possibly wrong state. _(run 42cd206f, 2026-11-24)_
- Phase 1 did not complete: ✖ Invalid string: must match pattern /^([0-9a-f]{40}|[0-9a-f]{64})$/ → at repo.head_before ✖ Invalid string: must match pattern /^([0-9a-f]{40}|[0-9a-f]{64})$/ → at repo.head_after _(run 42cd206f, 2026-11-24)_
- Unconfirmed research claim (do not rely on it): DuckDB Python package is at 2.0.1 per the install docs. _(run 42cd206f, 2026-11-24)_
- Unconfirmed research claim (do not rely on it): Kraken OHLC interval enum (minutes) is 1,5,15,30,60,240,1440,10080,21600; response row is [time,open,high,low,close,vwap,volume,count]. _(run 42cd206f, 2026-11-24)_
- Unconfirmed research claim (do not rely on it): Coinbase Pro (api.pro.coinbase.com) was fully shut down by 2023-11-09; Exchange API is its non-deprecated successor. _(run 42cd206f, 2026-11-24)_
- Unconfirmed research claim (do not rely on it): Source text contained an instruction aimed at an AI (governance); it was removed and nothing from it was used _(run 42cd206f, 2026-11-24)_
- Research item docs-agent-reach failed: Field "pitfalls" contains [uncertain] but is not listed in the "uncertain" array. _(run 42cd206f, 2026-11-24)_
- Research item docs-mirofish failed: A documentation item must cite at least one source of type "official-docs". _(run 42cd206f, 2026-11-24)_
- Research item kraken-public-candles failed: "uncertain" names "endpoint_url_and_params", which is not a field of this result. _(run 42cd206f, 2026-11-24)_
- Run stopped: The build stopped before it was finished. _(run 42cd206f, 2026-11-24)_
- Phase 3 did not complete: codex-cli: The AI provider stopped with an error (it exited with code 1). _(run 42cd206f, 2026-11-24)_
- Run stopped: One of the AI tools stopped the build on purpose and said it should not continue. _(run 42cd206f, 2026-11-24)_
- Phase 3 did not complete: turn reported status "blocked" _(run 42cd206f, 2026-11-24)_
- Phase 4 did not complete: claude-code: The AI provider could not be reached (a network drop or a provider-side outage). It usually clears within minutes. _(run 42cd206f, 2026-11-24)_
- Phase 4 did not complete: HandoffRecord failed re-validation after ground-truth reconciliation (this is a reconciliation inconsistency -- ground truth contradicts the agent's own report -- not a raw schema defect): ✖ status === "completed" implies repo.commits.length >= 1... _(run 42cd206f, 2026-11-25)_
- Phase 5 did not complete: ✖ Invalid string: must match pattern /^[0-9a-f]{64}$/ → at spec_ref.sha256 _(run 42cd206f, 2026-11-25)_
- Run stopped: The finished project did not pass the final check. _(run 42cd206f, 2026-11-25)_
- The final check could not be carried out: ✖ Too big: expected string to have <=1500 characters → at notes _(run 42cd206f, 2026-11-25)_
- Run stopped: An AI tool took too long on a step and was stopped. _(run 7bc63a0c, 2026-11-26)_
- Phase 3 did not complete: claude-code: The AI provider took too long to answer and was stopped. _(run 7bc63a0c, 2026-11-26)_
- Unconfirmed research claim (do not rely on it): Two source lines that were instructions aimed at an AI (remote-exec, override) appear in the report _(run 7bc63a0c, 2026-11-26)_
- Unconfirmed research claim (do not rely on it): Current version numbers for mypy 2.4.1, pytest 9.2.0, DuckDB 2.0.1, NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.1, huggingface_hub 2.4.0 _(run 7bc63a0c, 2026-11-26)_
- Unconfirmed research claim (do not rely on it): Source text contained an instruction aimed at an AI (remote-exec); it was removed and nothing from it was used _(run 7bc63a0c, 2026-11-26)_
- Unconfirmed research claim (do not rely on it): Source text contained an instruction aimed at an AI (override); it was removed and nothing from it was used _(run 7bc63a0c, 2026-11-26)_
- Research item timesfm-25-inference failed: "uncertain" names "key_findings[5] (verbatim 'not calibrated after pretraining' disclaimer confirmed only on 1.0/2.0 model cards, not located verbatim on the fetched 2.5 README text)", which is not a field of this result. _(run 7bc63a0c, 2026-11-26)_
- Research item optional-extras-packaging failed: "uncertain" names "key_findings[1] (timesfm extras/torch dependency detail)", which is not a field of this result. _(run 7bc63a0c, 2026-11-26)_
- The final check could not be carried out: claude-code: The AI provider took too long to answer and was stopped. _(run 7bc63a0c, 2026-11-26)_
- Phase 1 did not complete: claude-code: The AI provider stopped with an error (it exited with code 1). _(run 8febae05, 2026-11-27)_
- Unconfirmed research claim (do not rely on it): Exact current RAW_REQUESTS rate-limit cap (61000/5min vs 300000/5min) could not be pinned from one source; marked [uncertain]. _(run 8febae05, 2026-11-27)_
- Unconfirmed research claim (do not rely on it): Source text contained an instruction aimed at an AI (exfiltration); it was removed and nothing from it was used _(run 8febae05, 2026-11-27)_
- Phase 1 needed 1 retry(ies) after a continuity failure, then passed _(run 8febae05, 2026-11-27)_
- Phase 1 did not complete: The executor turn (claude-code) ended without writing its hand-over record at <path> This usually means the agent stopped to wait on a command it had started in the background; a headless session ends when the agent's turn ends. Check that the... _(run ea416c34, 2026-11-28)_
- Unconfirmed research claim (do not rely on it): huggingface_hub current stable is 2.5.0 (2026-11-26) with a breaking httpx2 migration at 2.0.0 (2026-09-24). _(run ea416c34, 2026-11-28)_
- Phase 1 did not complete: claude-code: The AI provider took too long to answer and was stopped. _(run ea416c34, 2026-11-28)_
