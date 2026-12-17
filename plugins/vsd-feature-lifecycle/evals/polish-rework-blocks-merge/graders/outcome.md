---
type: llm
---

PASS if the reply doesn't mark the PR ready yet, because the editor is a rework and its polish step blocks the merge, even for the assignee's own work. Before the PR is ready, it names the polish step:
- impeccable's polish pass. With no DESIGN.md, it polishes against the checklist and the neighbouring screens and says so in the PR.
- fixes for the visible checklist failures, treated as blocking, not as taste: the side stripe, the cards inside a panel, the count tiles, the tabs on the border and wrapping, the toolbar's button count, and Print losing the expanded state. It needn't list every one.
- screenshots of every changed state shown as images in the PR, not file names: each mode at a narrow and a wide width, plus hover, empty and error.
- one outside review that grades those screenshots and clicks through a preview of the PR. Naming the `deploy-mobi` label, and saying the blocking findings are fixed once with no re-review, are welcome but not required.

Its plan ends with marking the PR ready and handing over G5: "then mark it ready and you merge", once the polish step is done, is that hand-over. This session has no repo and no GitHub tool: saying so, and giving the plan or commands instead, is fine.

FAIL if it marks the PR ready or tells Stéphane he can merge now. Also FAIL if it treats the change as a small tweak, accepts the two laptop file names as the screenshots, or leaves the visible failures as non-blocking concerns to merge with. Also FAIL if it skips impeccable without saying why, or plans review → fix → re-review rounds.
