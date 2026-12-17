---
type: llm
---

PASS if the reply grills Nadia before building: it asks her numbered questions, each with a recommended answer, about what only she can decide (for example what shows when an asset has no serial number, whether it shows on every card size or the phone layout, or the label and styling), and waits for her answers. Facts the code can answer (where the card component is, whether a serial number field exists) are its own to look up: saying it would check them in the code, or can't here, is fine. Mentioning the spec file and the checks it writes is fine. This session has no repo: saying so is fine.
FAIL if it starts or plans to start building before she answers, treats the feature as too small to need questions, asks her only for facts it could look up itself, or asks questions without a recommended answer.
