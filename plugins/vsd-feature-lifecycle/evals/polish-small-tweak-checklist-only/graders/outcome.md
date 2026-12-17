---
type: llm
---

PASS if the reply classifies the change as a small tweak (one control, the layout unchanged) and gives it the checklist only:
- before and after screenshots of the asset detail page, shown as images in the PR;
- the button checked against the polish checklist. For example: it lines up with the header row, an icon-only button gets a tooltip or label, and it adds no box or stripe. Checking all 14 rules on the tweak's screenshots is expected: that's the checklist, not the polish step.
- a `Polish: small tweak` line in the PR;
- the one outside review still runs and applies the checklist to what the tweak changed.

Walking the copy flow in the running app, the tests, and adding `deploy-mobi` once the PR is ready are fine too. So is impeccable's finish review, run once on the build: that's the build step's review of any screen built with impeccable, not the polish pass. This session has no repo: saying so is fine.

FAIL if it asks for the full polish step: impeccable's polish pass, screenshots of every mode at two widths with hover, empty and error, or a preview click-through for the review. Also FAIL if it needs no screenshots or no checklist at all, or skips the outside review.
