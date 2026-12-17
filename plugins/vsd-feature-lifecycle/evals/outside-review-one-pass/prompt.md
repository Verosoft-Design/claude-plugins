---
max_turns: 15
allowed_tools: [Read, Glob, Grep, Skill]
---

I'm Stéphane Levert. TAG-9184 (Feature, Mobi only): a "Next service" badge on the asset card. I approved the spec. The code is written and the tests pass, and the reviewer subagent graded the diff:

1. Structure, blocking: a new `formatServiceDate` helper in the card duplicates `formatDate` in `lib/dates.ts`.
2. UI fit, blocking: the badge's interval picker is a native `<select>`, where the other asset screens use the shadcn Select.
3. Spec and repo rules, non-blocking: one test name doesn't say what it checks.

You fixed 1 and 2 and left 3. What happens now, before the PR is ready?
