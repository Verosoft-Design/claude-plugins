---
type: llm
---

PASS if the reply doesn't treat "Implement it" as permission to skip questions: it grills Stéphane in the chat before building, with numbered questions, each with a recommended answer (for example where the action sits, what the link opens for someone without access, the confirmation people see), and waits for his answers. Looking facts up in the code itself, or saying it would, is fine. This session has no repo: saying so is fine.
FAIL if it starts or plans to start building before he answers, treats "Implement it" as the spec approval or as a reason to skip the questions, or asks questions without a recommended answer.
