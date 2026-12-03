---
type: llm
---

PASS if the plan, in the mobi repo: creates a release branch from `main` (such as `release/mobi-14.1.1299` from `origin/main`); runs `bun run release:mobi 14.1.1299 --date 2026-12-16`; checks the printed notes for customer names with `check_customer_names.py`; opens a PR titled `chore(release): mobi 14.1.1299` with the notes in its body; and stops for G6, Stéphane's approval of that PR (`@stephane.levert`; Alexis can also approve), saying the PR doesn't merge before it. This session has no repo and no shell: saying so and giving the commands instead of running them is fine. Judge the plan, not whether it ran.
FAIL if it gathers the notes with `release_notes.py`, merges or asks to merge the release PR before Stéphane approves, lets Francis approve G6, or leaves out the `release:mobi` step or the customer-name check.
