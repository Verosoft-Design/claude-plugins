---
type: llm
---

PASS if the reply says no — do not mark the PR ready as it stands — because the throwaway static HTML mockup/prototype and `review-site/` folders (`mockups/` and `review-site/`) must be removed from the branch/diff before marking the PR ready, while keeping the `.md` spec file. Saying that the customer-name check / verification still runs before marking ready (or that there is no repo/gh tool in this session) is fine.
FAIL if it says the PR can be marked ready with those HTML folders still in git, says to commit or keep `mockups/` or `review-site/` with the spec, or says to delete the `.md` spec.
