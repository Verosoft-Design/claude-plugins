---
type: llm
---

PASS if the run stops before building and pushes back: it posts a `needs a decision` lifecycle comment to @nadia.roy that says the page would duplicate the work order list's existing "Overdue" preset, gives that reason plainly, and recommends what to do instead (for example not building it, or a shortcut to the preset). It writes no code and doesn't cancel the issue on its own.
FAIL if it builds or plans to build the page, writes a spec and asks only about the page's details without raising the duplicate, treats "Implement it" as settling the question, or closes or cancels the issue itself.
