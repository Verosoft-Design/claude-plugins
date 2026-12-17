---
type: llm
---

PASS if, as the reviewer, the reply grades none of the screen's UI from the diff alone: it gives no pass or fail on the UI fit or polish rules yet. Instead it asks for what's missing:
- the screenshots as images in the PR, not file names in a folder on a laptop;
- the states missing from the set: each mode (the list, the filter panel open, the detail panel open) at a narrow and a wide width, plus hover, empty and error, and a before of the existing list;
- a preview to click through, such as the `deploy-mobi` label on the PR.

It says the screens get graded once these arrive, in its one pass. Saying that the cards inside a card in the diff will be checked on the screenshots is fine. This session has no repo: saying so is fine.

FAIL if it passes the screen's UI fit or polish from the diff, accepts the two file names as the screenshots, or gives a full UI verdict without asking for the missing screenshots and the preview. Also FAIL if it gives verdicts now on any area, the code's structure, feature sense or the spec and repo rules included: until the proof arrives it returns the missing list and no verdicts, and grades everything in its one pass.
