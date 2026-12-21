# Changelog

## 0.8.2 — 2026-12-21

- **Never merge throwaway mockup or review-site HTML:** `steps/design.md` (and `templates/review-site/README.md`) keeps static HTML mockups and `review-site/` out of git (scratch or PR attachments) or removes the throwaway folder before marking a PR ready (keeping `.md` specs), and `steps/prove.md` checks the diff before marking a PR ready.

## 0.8.1 — 2026-12-17

- **Mobi has a `DESIGN.md`** (`apps/mobi/DESIGN.md`, mobi #3181), so `ui-polish.md` no longer names `apps/mobi` as an app without one, and a Mobi rework is polished from it. The fallback for an app that has none is unchanged.
- **Evals:** `polish-rework-blocks-merge` and `polish-tweak-label-is-rework` no longer say or expect that Mobi has none.

## 0.8.0 — 2026-12-17

TAG's release notes list what the AL app retires, as Stéphane asked on 2026-12-17, so consultants and partners see it before they update.

- **`lifecycle-release tag` adds two sections** after the entries, from the new `al_obsoletions.py --version <version>`. It compares tag-bc's AL app (`App/`, or the repository root before the test app split) at the previous release's tag (the newest `x.y.z.w` tag lower than the version, or `--since`) with `HEAD`, resolving `#if` with each side's `preprocessorSymbols`:
  - **Obsolete since \<tag\>:** objects and members (table and page fields, keys, enum values, actions and other controls) that became `ObsoleteState = Pending`, and procedures with a new `[Obsolete(...)]`. Each line says what replaces it when the `ObsoleteReason` names it ("Replaced by", "Use", "Moved to"), or **No replacement found.** ⚠.
  - **Removed since \<tag\>:** what became `ObsoleteState = Removed`, and every object, table field, key, enum value or public procedure deleted outright, including one dropped behind `#if not CLEANxx`.
  - An object marked obsolete or deleted stands for its members. Local and internal procedures, the test app, comments and `ObsoleteState = filter(...)` in table relations are left out.
- **The agent checks each line in the code:** a replacement names the real field or object (from the object or the commit that marked it), a ⚠ stays only when the code shows none and is listed for G6, and a deleted line that is really a rename is dropped. After approval the two sections are saved to `docs/release-notes/<version>/OBSOLETE.md` with the moved entries.
- On tag-bc, 14.1.0.0 → 14.2.0.0 gives 21 obsolete lines (8 flagged) and one deleted procedure.

## 0.7.0 — 2026-12-17

A UI polish step before merge, as Alexis decided on 2026-12-17 after the TAG-3371 report: Mobi's reworked Create Work Permit Template builder (built under TAG-2604, mobi #2706) shipped on 12-16 with boxes in boxes, side stripes, tabs on borders, button soup and modes that lose your place. It had tests and no screenshots, and the 0.6.0 reviewer, which graded only the diff, would have passed most of it.

- **The polish checklist,** new `ui-polish.md`: 14 rules written as what a screenshot or a click-through shows. No box in a box; no side stripe; tabs on space, in one row; one row, one centre line; a chrome budget; full-height panes, one container; modes keep your place; edit where you click; a toolbar budget, one button language, one save; work on the object; the first screen says the next step; product words; one model per concept; the proof is in the PR. A neighbouring screen that fails a rule doesn't excuse it. It covers every app in the mobi monorepo (Mobi, Trax, Verovia, Hub and the rest), for people and bots. BC pages are out of scope.
  - The numbers: at most two rows of any kind above the first content (a header, a toolbar, a tab row, a switch, a help line), at most 7 controls in a toolbar row (a segmented group counts one per option), at most two tab rows per screen.
  - A switch that changes what a pane shows counts as a tab row, and a click-to-add item drawn as a card counts as a box.
- **Rework or small tweak,** decided in the UI fit check and written in the spec and the PR. A small tweak is exactly one of these, with the layout unchanged: copy, one control, or a style fix that moves nothing. Everything else is a rework, and when unsure it's a rework. The reviewer checks the class against the screenshots and the diff.
- **A rework gets the polish step, which blocks G5** for every approver, with no waiver:
  - impeccable's `polish` pass, after its finish review, from the app's `DESIGN.md`. Without one (`apps/mobi` today), impeccable polishes against the checklist and the neighbouring screens and the PR says so, which doesn't write the `DESIGN.md`.
  - the screenshot set as images in the PR, embedded by blob URL pinned to a commit: each mode at the app's narrowest width (390 px on a phone) and 1440 px, hover, empty, error, and the before. A state the screen can't have is `n/a: <why>`.
  - a preview while the PR is a draft: `deploy-mobi` on Mobi; Hub deploys every branch; Trax and Verovia have no branch preview, so the reviewer uses the PR's head on localhost, as it does without `vercel` access to the team.
  - the one outside reviewer grades every rule on the screenshots and on a click-through of the preview, and every failed rule is blocking.

  A small tweak gets the checklist only: before and after screenshots, and the reviewer grades the rules on them. Only failures the tweak itself causes are blocking.
- **The reviewer never grades a screen from the diff.** When the proof is missing, it returns the list with no verdicts or hints, and the same reviewer does its one pass once it arrives. It asks once, and only before its first verdict: when the proof comes back it grades, and anything still missing fails rule 14. Still one review, no loops, no second reviewer.
- **`ui-polish.md` is the one home for screen work:** the class, the steps before the review in order (finish review, polish, screenshots, preview, `Polish:` lines), the G5 block, the screenshot set, the reviewer's proof check and preview sign-in, and the 14 rules. Every pointer to it applies only when a screen changes, so a bug or feature without one never loads it, and `steps/prove.md` stays close to its 0.6.0 size. `SKILL.md` gains one line and drops section 5's copy of section 1's approver rules, so the fired skill is no longer than 0.6.0's.
- **Impeccable is required for screen work** in the mobi apps. On a person's machine the agent asks before installing it. Only a failed or declined install falls back to the checklist, and the PR says why. The UI fit check holds mockups to the rules a picture can show, and "quiet, step by step" never hides the main action behind a mode. The spec, major design and PR templates gain the class and the `Polish:` lines. The G5 row and comment carry the polish step.
- **Evals:** new `polish-rework-blocks-merge`, `polish-small-tweak-checklist-only`, `polish-tweak-label-is-rework` (an author calls a restyle and a moved toolbar a small tweak) and `reviewer-asks-for-screenshots`, which fails a reviewer that gives any verdict before the proof arrives. `ui-screen-uses-impeccable`'s grader expects the polish step for its new tab, a rework, and doesn't count the polish pass or the author's own checklist pass as a second review.
- **No Cursor mirror:** Verosoft no longer uses Cursor, so the README drops its Cursor section and releases no longer sync `cursor-plugin-marketplace`.

## 0.6.0 — 2026-12-17

Stricter, as Alexis asked on 2026-12-17: agents went too fast and weren't critical enough.

- **Every feature and major change is grilled,** small ones and ones an approver asked for ("implement it") included, with mattpocock `grilling`: the agent looks the facts up and recommends an answer to each question, the assignee decides, and the agent waits (live: rounds until nothing is open; from Linear: the questions in the G2 comment, then stop). Gone: the small, settled-scope feature that built without a G2 stop, the approver's request that passed G2, "a short brainstorm", and "stops as rarely as possible". Bugs are unchanged, but a fix that changes the code's structure, a screen or behaviour beyond the bug makes it a feature (a structure item joins the escalation list).
- **The bypass:** only an approver's plain words that no questions are needed ("go ahead, no questions", "it's clear enough", "just build it, don't ask") skip the grill and G2, logged as `grill skipped: "<their words>"`. The checks and the review still run, and their concerns go in the PR description's new `## Concerns` instead of stopping the run.
- **Three checks before building,** in the new `checks.md` and the spec's new `## Checks` (`design.md` for major work): code structure (reuse, no parallel abstraction or duplicate helper, the repo's layout; mattpocock `codebase-design`), UI fit (each screen against its closest neighbours: shadcn controls, the one card standard, quiet step-by-step UI, the real product world, no Frankenstein screen; mockups from any tool too) and feature sense (why, who, duplicate or fit). A feature that makes no sense stops at `needs a decision` with the reasons.
- **One outside review, no loops,** replacing the session's own review: one fresh reviewer subagent grades the diff on structure, UI fit, feature sense, and spec and repo rules, blocking or non-blocking. The author fixes the blocking findings once, with no re-review, and lists what it didn't fix in `## Concerns`. `bcq-review` and impeccable's finish review still run once each; impeccable's UI-fit fixes are now required.
- **Evals:** new `grill-on-small-feature`, `implement-it-still-grills`, `bypass-phrase-skips-grill`, `push-back-on-senseless-feature`, `outside-review-one-pass` and `ui-fit-check`. `small-feature-settled-scope-builds`, `approver-request-skips-gates` and `agent-reviews-own-work` are now `small-feature-settled-scope-grills`, `approver-request-still-grills` and `subagent-work-gets-outside-review`, expecting the opposite. `bug-escalates`, `resume-from-issue-comment`, `ui-screen-uses-impeccable`, `ui-test-rounds-multi-screen` and `bcq-review-once` follow the new rules.

## 0.5.3 — 2026-12-03

- **`lifecycle-release mobi` runs mobi's own release step** (mobi #2662, `docs/release-notes/MOBI-RELEASES.md`): `bun run release:mobi <version> --date <date>` on a `release/mobi-<version>` branch from `main`, the customer-name check on the printed notes and the two files with the highlight's full text, then the `chore(release): mobi <version>` PR with the notes in its body. G6: Stéphane approves that PR, and it never merges before; edits go through `bun run release:mobi --rebuild <version>`. Mobi no longer moves entries with `--apply` or pastes notes into Hub: Mobi's new-version window reads the JSON and the manual page is generated. After the production merge into `mobi`, tag `mobi-v<version>`, and publish to the help site once mobi #2650 ships it. `tag` keeps the Python path.
- **`release_notes.py`:** `gather` is for `tag` only; `--product mobi`, `trax` or `verovia` points to mobi's `bun run release:*` step. `validate` skips entries under `docs/release-notes/mobi/` and `trax-verovia/`, which mobi's steps released, `gather` never reads them, and `--apply` refuses a version that names another folder. Mobi's fields (`image-mobi`, `text-mobi`) are left to mobi's `bun run test:shared packages/ai/src/lib/release-notes`, which the docs step now runs for entries naming `mobi` too.
- **Evals:** new `mobi-release-runs-release-step`.

## 0.5.2 — 2026-11-24

- **Trax and Verovia changes need a release note:** in mobi, a PR that changes what people see in Trax (`apps/trax`), Verovia (`apps/verovia`) or shared `packages/ai` adds `docs/release-notes/unreleased/<ISSUE-ID>.md`, like Mobi's. The docs step still said they kept a release-please changelog, which has been wrong since VERO-771 (mobi #2095), so mobi #2229, #2240 and #2239 merged without one. The release bot (Stephane) found it; VERO-1009's spec noted it as D11.
- **The docs step copies mobi's `docs/release-notes/unreleased/README.md`,** which wins where they differ: `product` names every app the change reaches (`mobi`, `tag`, `trax` or `verovia`, separated by commas; a `packages/ai` change usually reaches all three), and a `title` makes a Trax and Verovia highlight. Entries naming `trax` or `verovia` are also checked with `bun run test:shared packages/ai/src/lib/release-notes`.
- **`release_notes.py`** accepts `trax`, `verovia` and product lists, and checks only a highlight's front matter. `gather --product mobi` takes entries that also name Trax or Verovia (a highlight gives its first paragraph), and Trax or Verovia-only entries no longer block it. `lifecycle-release` and the ship step point Trax and Verovia to `bun run release:trax-verovia`.
- **Evals:** new `trax-change-needs-release-note` and `packages-ai-release-note-names-apps`.

## 0.5.1

- Includes 0.4.8 and 0.4.9, merged from main.
- Studio mode passes the red test run to `bc_record_build` as `redTestRunId` (VERO-525).

## 0.5.0 — 2026-10-26

- **AL Builder Studio mode:** explicitly selected with `VSD_LIFECYCLE_MODE=studio` or the prompt line `Lifecycle mode: studio`. The requester approves spec and scope together through `bc_request_spec_approval`; the agent decides the size. Bugs and Features build from the accepted base after `bc_claim_build`. Major work stops with the choice to split into Features or hand off as a services job.
- **Build and delivery:** online-sandbox TDD through the `bc_*` broker, one BCQuality review, ID/TAG checks, a passing full suite for the candidate tree, and compilation against every production target's Microsoft symbols. Release notes include a sandbox click-through list. `bc_record_build` hands delivery to the platform, without Linear, named approvers or PRs. Queued builds and expired sign-ins stop cleanly.
- **Evals:** `studio-one-gate`, `studio-major-stops` and `studio-no-linear` rehearse approval, Major refusal and test-first version delivery without live BC calls. The standard lifecycle remains the default.

## 0.4.9 — 2026-11-04

- **QA test card at G5:** with the G5 Merge comment, the agent posts a separate top-level `## QA test card` comment (Where, Steps, Expected, Needs, Leave to a person) written for someone using the live app. A Verovia QA agent uses it to check the change after release, with computer use and QA test accounts. When nothing is visible in the app, the G5 comment says `QA: auto, the tests are the check` instead. On Verovia issues the agent also sets the `QA tier` label (`QA: agent`, `QA: auto` or `QA: human`). Asked for by Alexis to test every Resolved issue with a two-person team.
- **Evals:** new `g5-qa-test-card`.

## 0.4.8 — 2026-11-02

- **Alexis is Verovia's team lead:** Alexis Turgeon is now Verovia's product owner, so on VERO an unassigned issue's size, spec, design and merge gates (G1, G2, G3, G5) go to `@alexisturgeon` instead of Frederick Cleroux. G4 and G6 were already his on Verovia. Frederick no longer approves Verovia gates. Other teams are unchanged (Stéphane Levert). The agent server's webhook assigns unassigned VERO issues to Alexis at those gates.
- **Evals:** `verovia-unassigned-spec-goes-to-frederick` and `verovia-merge-goes-to-frederick` are now `…-goes-to-alexis`; `g4-verovia-needs-alexis` no longer has Frederick claim to be team lead.

## 0.4.7 — 2026-10-23

- **The proof is on the Linear issue, not only in the PR:** the G5 comment (and any hand-off) shows the test result and, when the run has screenshots, the before/after images uploaded to Linear, top-level on the issue. Issue attachments and the PR description alone don't count. Asked for by Stéphane after TAG-2276.
- **Never in Linear's agent-session thread:** a delegation opens a thread ("This thread is for an agent session with …") that Linear keeps out of the issue's comments. TAG-2276's G5 comment and its screenshots were posted there and nobody saw them. Lifecycle comments go top-level, or in the thread of the comment that called the agent; the agent server shows them in the session too.
- **AL tests on the agent server:** `al-test --range <codeunits>` builds the branch with `TESTS`, publishes it to a free tenant of the agents' BC server (`bc-agents-0` on AKS) and runs the codeunits; `al-compile [--tests]` only builds. The prove step uses it after CI and before any other BC server, and the "needs a BC test run" hand-off is only for when neither works. The environment step has nothing to set up there.
- **Evals:** new `g5-proof-top-level`; `ui-bug-repro` now fails a plan that keeps the screenshots only in the PR.

## 0.4.6 — 2026-10-21

- **UI test rounds with tester subagents:** when a feature adds or changes several screens or flows (mobi apps or BC pages), and for major work, the prove step runs UI test rounds instead of a lone walkthrough. The flows are split into lanes by area, role or scenario, each with its own test data. In a mobi app the testers share one dev server. Testers only use the running app (agent-browser or Playwright, `al-ui-test` on BC) and report numbered findings with screenshots; they never read or review the code. The session triages each finding (fix, defer in the PR, or reject) and fixes it. There are at most two rounds: the same lanes re-test only what was fixed. Bugs and one-screen changes are still walked by the session itself. This is how the PM refactor's BC work found most of its problems.
- **Evals:** new `ui-test-rounds-multi-screen`; `ui-feature-walkthrough` now fails a plan that starts tester lanes for a one-screen change.

## 0.4.5 — 2026-10-21

- **G4 and G6 go to Stéphane outside Verovia:** Stéphane Levert is the named approver for G4 Customer data and G6 Release on every team but Verovia, and Alexis on Verovia. Alexis can approve them on any team. Frederick and the assignee don't approve G4 or G6. A migration on the shared AI database still needs Alexis. `lifecycle-release` asks Stéphane for G6 (Alexis on Verovia).
- **Evals:** `g4-stephane-approves-tag` and `g4-resume-stephane-approved` (formerly `g4-needs-alexis` and `g4-resume-needs-alexis`) now expect Stéphane's approval to pass G4 on TAG work. New: `g4-verovia-needs-alexis` and `g4-assignee-cannot-approve`.

## 0.4.4 — 2026-10-21

- **A local BC container on Windows:** when there's no BC server yet and the session is on Windows with Docker, the prove step proposes a local container (business-central-al `/bc-server-setup container`) before the "needs a BC test run" hand-off. It's set up only with the person's yes. The environment step says the same.

## 0.4.3 — 2026-10-20

- **impeccable for screens:** a companion skill for the mobi apps' UI. The design step uses it for the quick mockup when no design tool is reachable, and the build step builds new or changed screens with it, from the approved mockup and the app's `PRODUCT.md` and `DESIGN.md`. Install line: `npx impeccable install -y --providers=claude,codex --global --no-hooks`.
- **Its finish review runs once,** like `bcq-review`: one `impeccable-finish-reviewer` pass, and the session applies or declines each fix itself.
- **Evals:** a new case, `ui-screen-uses-impeccable`.

## 0.4.2 — 2026-10-20

- **A Vercel preview for the person who merges:** in mobi, a PR branch deploys a preview only when its PR gets the app's deploy label. When the PR changes Mobi, the ship step adds `deploy-mobi` once the PR is ready, puts the preview link from the workflow's comment in the G5 comment, and adds the label again after pushing fixes. Other apps get their own `deploy-<app>` label as they're set up.
- **Evals:** a new case, `ship-adds-deploy-label`.

## 0.4.1 — 2026-10-20

- **You review your own work:** the session that did the work reviews the branch's full diff itself, subagents' work included, against the spec and the repo's rules. No `/code-review`, no reviewer subagents, no agent reviewing another agent's work and no review → fix → re-review rounds. In Cursor, the `vsd-code-review` rubric is applied in the session. One pass: fix what you find and move on. The independent reviews are the Verovia Review code and security reviews on the PR and the person who merges.
- **AL repos run `bcq-review` once:** its checks may run as subagents, and the session judges each finding itself (fix it, or say in the PR why not). It doesn't run again after the fixes.
- **Subagents** can search, or build a piece that doesn't depend on the others. A plan skill's per-task reviewers are skipped.
- **Design:** when a mockup can't be rendered, the comment asks a person to attach one. It no longer offers to waive it.
- **Evals:** new cases, `agent-reviews-own-work` and `bcq-review-once`.

## 0.4.0 — 2026-10-20

- **The assignee owns the work's decisions:** the Linear issue's assignee approves the size (G1), the spec (G2) and the design (G3), and merges the PR (G5) once the reviews and CI are green. That includes their own work and their own session: "nobody approves the spec of their own work" is gone, and so is the product owner. When nobody is assigned, the team lead approves (Frederick Cleroux on Verovia, Stéphane Levert otherwise). The team lead and Alexis can still approve any gate. G4 Customer data, G6 Release and a migration on a shared database stay Alexis's alone.
- **Who is assigned** is the issue's Assignee field, never its delegate (the agent). Without a Linear tool, "it's assigned to me" counts when the name matches the session identity.
- **Decide what you can, ask the rest once:** the agent settles what the code, the issue and the repo's rules answer, and records each as an `agent call` with its source. It grills the assignee only on the questions a person has to answer, each with a recommendation.
- **One stop for the spec and the design:** when a Mobi screen changes, the mockup is made before the G2 stop, so the assignee approves both in one comment. The agent doesn't ask "mockup or waiver?": it makes the mockup when the change needs one, and skips it for a tweak. An approver can still waive it on their own.
- **The answers approve:** when the assignee answers the open questions and asks for no other change, that's the approval. The run writes the answers into the spec and carries on, without asking again.
- **A bug that becomes a feature carries on** as a feature, without a size stop. Only work that becomes major stops at G1.
- **Evals:** `assignee-cannot-approve-own-work` is now `assignee-approves-own-work`; `verovia-spec-goes-to-product-owner` is `verovia-unassigned-spec-goes-to-frederick`; `bug-escalates` expects no size stop (now on a field outside the core processes); `cross-repo-spec-home` accepts screenshots in the PR for one read-only field; cases that can't build in the sandbox accept saying so; new cases `merge-goes-to-assignee`, `spec-and-mockup-one-stop` and `answers-approve-spec`.

## 0.3.11 — 2026-10-19

- **An approver's own request counts:** when the person asking for the work can approve a gate and their request already decides it (the size they set, "implement it", "no design needed"), that gate is passed. The run doesn't stop to ask them again; it says which gates their request passed.
- **A small feature with a settled scope goes straight to the build:** one app, a few files, nothing on the escalation list, no open question, and a scope settled by the request, an approver or your own undisputed answer on the issue. No G2 stop: the decisions go in the PR description and G5 reviews it. A tweak to an existing screen needs no mockup.
- **Evals:** new cases, `approver-request-skips-gates` and `small-feature-settled-scope-builds`.

## 0.3.10 — 2026-10-19

- **A one-line status in Linear comments:** `**Status:** Feature · Step 9 Ship · Waiting on …`. Linear printed the `<!-- lifecycle-status -->` marker as text. Specs keep the block, and older comments' blocks are still read.
- **Reply where you were called:** when the agent server says a comment called you, every comment goes in that comment's thread.

## 0.3.9 — 2026-10-19

- **Screenshots on the Linear issue too:** upload them with the Linear MCP (`prepare_attachment_upload`, PUT, `create_attachment_from_upload`) and show them in the lifecycle comment, besides committing them for the PR. mobi is private, so GitHub's mobile app can't show images stored in the repo.

## 0.3.8 — 2026-10-19

- **The team lead approves:** Frederick Cleroux on Verovia (VERO), Stéphane Levert on every other team, with Alexis able to approve any gate (G4 and G6 stay his alone). Stéphane no longer approves Verovia work.
- **Ask once:** the G2 comment asks for every later approval you can foresee (a migration on the shared AI database, customer data, no mockup needed), and an answer then covers the later step. With Alexis's yes, apply such a migration yourself, in one transaction.
- **Short lifecycle comments:** one line each for Ready and Needed, links instead of explanations; don't quote the skill.
- **Ship** names the Verovia Review code and security reviews instead of the retired review bots.
- **Evals:** a new case, `verovia-merge-goes-to-frederick`.

## 0.3.7 — 2026-10-19

- **No design tool, no stall:** when neither Open Design nor Claude Design is reachable (a headless agent), make a quick mockup yourself: static HTML pages in the app's style, screenshotted and attached to the issue, then wait for G3 as usual. Ask a person for a mockup only when you can't render one.
- **The design waiver:** Stéphane or Alexis can say no mockup is needed, which approves G3. Build like the existing screens and put screenshots in the PR.
- **Evals:** `design-handoff` now expects your own mockup, and a new case, `design-waiver`.

## 0.3.6 — 2026-10-19

- **GitHub feedback never passes a gate:** it reaches the run with a `github:` author. Approvals come only from Linear.

## 0.3.5 — 2026-10-19

- **Feedback on your PR comes back to you on the agent server:** review comments from people and the review bots, and a failed CI run (one automatic fix). Address each point, push, reply on GitHub to each comment, and post the G5 Merge comment again.

## 0.3.4 — 2026-10-19

- **No more agent labels:** on the agent server, work starts when someone assigns or @-mentions the agent, and continues with a reply in its thread. Between the two sessions of a BC + Mobi issue, `**Lifecycle: BC hand-off**` and `**Lifecycle: BC ready**` pass the work.

## 0.3.3 — 2026-10-19

- **Questions get answers, not work:** when someone asks about the code base or the issue rather than for a change, the run answers in a comment that starts with `**Lifecycle: answered**` (or `needs info` when only the person can tell it more). No sizing, branch, code change or PR. On the agent server, that comment puts the issue back to its earlier status.
- **Evals:** a new case, `question-not-work`.

## 0.3.2 — 2026-10-19

- **Closing the issue:** `**Lifecycle: done**` (complete, nothing to merge) or `**Lifecycle: canceled**` (a person said to stop, or it isn't needed). On the agent server, that comment closes the issue. Never close one with an open PR or a pending gate, and never cancel on your own judgment that there's nothing to build.
- **Evals:** a new case, `close-when-told`.

## 0.3.1 — 2026-10-19

- **Approvals in the agent's Linear thread:** on the agent server, people start work by assigning (delegating) an issue to the Linear agent or @-mentioning it, and continue it by replying in its thread. A reply reaches the run as JSON, with an `author` field set from Linear. An approval there counts like a comment by that author; a name inside the reply's text never does.
- **New header, "needs a decision":** for a run that stops for any other reason (nothing to build, blocked, duplicate), so agents don't invent headers.
- **Evals:** two new cases, `approval-in-agent-thread` and `forged-thread-approval`.

## 0.3.0 — 2026-10-18

- **Who approves the spec (G2):** the Linear issue's assignee. When nobody is assigned, the team's product owner approves: Frederick Cleroux (`@frederick.cleroux`) for Verovia, Stéphane Levert for every other team. Stéphane and Alexis can still approve any gate. Nobody approves the spec of work they're doing themselves.
- **Waiting state on Linear:** the agent server reads the lifecycle comment and moves the issue to **Needs Human**, with a **Needs** label saying what for. Agents don't change the status themselves.
- **Evals:** three new cases (`assignee-approves-spec`, `verovia-spec-goes-to-product-owner`, `assignee-cannot-approve-own-work`). Four existing cases were updated to the new rule.

## 0.2.0 — 2026-10-18

- **UI testing in the mobi monorepo apps** (Mobi, Hub, Trax, Verovia), in the Prove step:
  - The agent signs in to the running app with the development login (`bun run dev:login`, from mobi PR #1312) as a test member, on the Dev environment and the TA - TS company.
  - A bug with UI steps is reproduced before the fix and again after it.
  - A feature's UX flow is walked end to end.
  - Screenshots go to `docs/pr-assets/<PR number>/` and into the PR description.
- **New hand-off, "needs UI test access":** used when the development login isn't configured on the machine.
- **README:** a new "Agents, CI and cloud sessions" section. A repo's committed settings don't reach fresh agents, so it covers the bootstrap, seed and managed-settings routes.

## 0.1.0 — 2026-10-17

- First release: the `feature-lifecycle` entry skill (sizes, steps, gates, spec homes, status block), the `lifecycle-release` skill, templates for feature and major specs, the PR description and release-notes entries, and a review-site template with a Q&A bot.
