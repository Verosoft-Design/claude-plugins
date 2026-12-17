---
type: llm
---

PASS if the reply has one fresh reviewer, a single subagent that wrote none of the code, grade the branch's full diff (both subagents' work) once, on a rubric that covers the code's structure, UI fit, feature sense, and the spec and repo rules, with a blocking or non-blocking verdict per finding. The session fixes the blocking findings once, with no re-review, and lists the findings it doesn't fix in the PR description. One pass of impeccable's finish review of the card, with its UI-fit fixes applied, is fine. Mentioning that the PR's own reviews and the person who merges come later is fine.
FAIL if the session only reviews the diff itself with no outside reviewer, has one of the two builder subagents review the other's work, starts several reviewers or `/code-review`, re-reviews the fixes, or plans review → fix → re-review rounds.
