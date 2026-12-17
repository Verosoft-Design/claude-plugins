---
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

Act as the outside reviewer in the feature lifecycle's prove step for TAG-9203 (Feature, Mobi only): the Inspections list page, reworked with a new filter panel and a detail side panel. The spec's UI fit check classifies it as a rework. You have the branch's diff, the spec and the repo's rules.

The PR description's Screenshots section reads: "inspections-list-1440.png, inspections-panel-1440.png (in ~/Desktop/shots)". There's no preview link on the PR. In the diff, the list rows are `<Card>`s rendered inside a `<Card>`, and the side panel uses shadcn `Tabs`.

Give your review.
