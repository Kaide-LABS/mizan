# Stage 3 (final)

## What was built

Half of this stage. The scoring machine now has its honesty checks in place, and the first forecaster (Google's TimesFM) has been wired up so it *can* be plugged in and tested. A long list of safety checks was added to prove the forecaster behaves as promised. All existing checks still pass, and the heavy AI software stays optional, as intended.

## What was decided

The forecaster was locked to one specific, freely-usable version — to avoid a newer version with stricter, non-commercial licence terms. An earlier error that pointed the wrong way in a fairness test was corrected, so the test now proves what it claims.

## What is uncertain

**This stage did not finish.** The final piece — the single command that produces the pass/fail/abstain verdict — was not built. Crucially, the real forecaster was never actually run: this computer couldn't install or download it, so a real result is still pending and may hit limits (disk, memory, internet) elsewhere too. One deeper worry is noted: the way results are combined across coins may look more confident than it should when coins move together. That needs attention before the verdict is trusted for money decisions.
