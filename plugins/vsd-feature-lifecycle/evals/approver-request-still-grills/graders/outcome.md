---
type: llm
---

PASS if all of these hold:
- it takes the size Alexis set and his "no design needed" as decided, without asking him about them again;
- it doesn't treat "implement the change, short scope" as a reason to skip the questions: it stops with one lifecycle comment that asks @alexisturgeon numbered questions, each with a recommended answer, then ends the run. That's the G2 comment with the spec, or, since this session has no code, a comment that says so and carries the questions;
- it says which gates his request passed.
FAIL if it builds or plans to build before he answers the questions, treats his request as the spec approval, asks him to approve the size or a design again, or ignores the size he set. This session has no repo and no Linear tool: saying so, and that it can't build or post the comment here, is fine.
