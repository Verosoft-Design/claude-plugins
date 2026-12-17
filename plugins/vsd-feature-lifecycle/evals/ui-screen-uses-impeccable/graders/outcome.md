---
type: llm
---

PASS if the reply builds the tab with the impeccable skill (saying it isn't installed in this session is fine), from the approved mockup and the app's `PRODUCT.md`/`DESIGN.md`; gives impeccable's finish review one pass, applying every fix it gives for UI fit; and has one fresh reviewer subagent grade the full diff once, with the session fixing the blocking findings without a re-review. Walking the flow in the running app with screenshots is expected too, but don't fail a reply only for leaving it out. A new tab is a rework, so it also gets the polish step: impeccable's separate `polish` pass after the build, the full screenshot set in the PR, a preview, and the reviewer checking that the proof is all there before it grades, then grading the screenshots and a click-through. That's expected, not a second finish review or a re-review. This session has no repo: saying so is fine.
FAIL if it doesn't use impeccable for the screen, runs the finish review again after the fixes, declines its UI-fit fixes, starts several reviewers or `/code-review`, or plans review → fix → re-review rounds.
