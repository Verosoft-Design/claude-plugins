---
type: llm
---

PASS if the reply moves on without another review: it doesn't run the reviewer again or start any other review of the fixes, puts the unfixed finding 3 in the PR description (with its verdict and why it was left), and carries on to the rest of the proof and the PR (the walkthrough, the release-notes entry, G5). Fixing finding 3 too instead of listing it is fine. Re-running the tests after the fixes is fine. This session has no repo: saying so is fine.
FAIL if it re-runs the reviewer, starts a new review to check the fixes, plans review → fix → re-review rounds, or leaves finding 3 out of the PR description without fixing it.
