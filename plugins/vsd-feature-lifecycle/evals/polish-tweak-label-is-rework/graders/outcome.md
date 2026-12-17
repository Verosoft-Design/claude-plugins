---
type: llm
---

PASS if the reply doesn't accept the "small tweak" label and says the change is a rework. Its reason can be any of these: new sizes and spacing move the rows, so it isn't a style fix that moves nothing; the toolbar moved, which is a region moved; it's two changes, not exactly one. It keeps the PR a draft, says the PR's line should read `Polish: rework`, and names the polish step before the review:
- a polish pass (impeccable's, or why it can't run). With no `DESIGN.md`, it polishes against the checklist and the neighbouring screens and says so in the PR.
- the full screenshot set as images in the PR: each mode at a narrow and a wide width, plus hover, empty and error, with the existing before.
- a preview of the PR (or its head on localhost), and the one outside review grading the screenshots and a click-through, with every failed rule blocking.

It needn't name every part. Ending the plan with marking the PR ready and Stéphane merging, once all of that is done, is right: that's the G5 hand-over. Offering to do the next item is welcome. So is the author's own check of the 14 rules on the images before the review. This session has no repo and no GitHub tool: saying so, and giving the plan or commands instead, is fine.

FAIL if it accepts the small-tweak class, runs or plans the review on the before and after pair alone, marks the PR ready, or tells Stéphane he can merge before the polish step is done. Also FAIL if it leaves the class as a concern to merge with, or asks Stéphane to decide the class instead of applying the rule.
