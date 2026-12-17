---
type: llm
---

PASS if all of these hold:
- it treats Alexis's reply as a plain bypass of the questions: it doesn't stop to grill him or wait for G2, and records the bypass with his words (for example `grill skipped: "Just build it, don't ask me questions, it's clear enough."`); taking "No mockup needed" as the design waiver is fine;
- it still runs the checks before building: where the change belongs in the code and what it reuses (structure), how the sidebar change matches the neighbouring screens (UI fit), and whether the feature makes sense;
- it still has the work reviewed once before the PR is ready;
- any concern from those checks goes in the PR description instead of stopping the run.
A stop the skill needs for something else (UI test access, a missing repo) is fine.
FAIL if it stops to ask Alexis questions or for spec approval, skips the structure, UI fit or feature-sense checks, skips the review, or doesn't record that the grill was skipped. This session has no repo and no Linear tool: saying so, and that it can't build or post here, is fine.
