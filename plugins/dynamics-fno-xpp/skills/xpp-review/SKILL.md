---
name: xpp-review
description: Structured review of Dynamics 365 F&O X++ changes (classes, tables, forms, data entities, services, security, labels) against the plugin's knowledge articles (Microsoft's CAR and AppChecker rules, verified platform facts, house rules), the XML lint and xppbp, with findings in BCQuality's findings-report JSON. Use when asked to review X++ or AOT XML, before opening or merging a pull request on an F&O model, or as the review step of a porting task.
argument-hint: "[diff base, files or folder; default: changes against the default branch]"
---

# X++ review

A review that cites its sources. Every finding points at a knowledge article that says why, or is marked as the reviewer's own judgement with lower severity. Same report shape as `business-central-al`'s BCQuality reviews, so tools that read one read both.

`XQ` = `${CLAUDE_PLUGIN_ROOT}/content/xppquality`.

## 1. Scope

- **Input:** a diff base (default: merge base with the default branch), a list of files, or a folder. A folder is the complete current state: review every relevant file in it, assume no baseline.
- **Worklist:** AOT XML under `Ax*` folders (`AxClass`, `AxTable`, `AxTableExtension`, `AxForm`, `AxFormExtension`, `AxDataEntityView`, `AxEnum`, `AxEdt`, `AxMenuItem*`, `AxSecurity*`, `AxService*`, `AxLabelFile`), Descriptors and `.rnrproj` files. Skip build output (`bin/`, `XppMetadata/`, `*.xref`, `BuildModelResult.*`). Files in a Microsoft package are themselves a finding (lint XPP015), not something to review.
- Count the worklist; `summary.coverage` reports it.

## 2. Evidence that doesn't need judgement

Run these first and fold their output in as findings.

1. **XML lint:** `python ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-xml-lint.py <files>` (XPP001–XPP021; `.fno-xpp.json` sets the deny-list and the API contract). Lint errors are `blocker` (the model won't load or build) or `major` (deny-list XPP019, contract XPP020); warnings are `minor`. Finding id `lint:<code>`, `references: [{ "path": "scripts/xpp-xml-lint.py" }]`, `confidence: high`.
2. **xppbp**, when a build box or dev environment is reachable: `scripts/xpp-bp-check.ps1` (see `xpp-feedback-loops`). Each BP error is `major`, each warning `minor`, id `xppbp:<moniker>`, `references: [{ "path": "scripts/xpp-bp-check.ps1" }]`. Without a build box, say so in `outcome-reason` and continue; don't guess what xppbp would say.
3. **d365fo MCP**, when connected: `analyze_code` / `validate_code` on changed X++ methods, `security_info` on new entry points.

## 3. Knowledge passes, one per domain

Build the index: every `XQ/{custom,community,microsoft}/knowledge/<domain>/*.md`, with its frontmatter. Domains today:

| Domain | Looks at |
| --- | --- |
| performance | selects, loops, set-based statements, display methods, table cache settings, form preloading |
| ui | form `init`/`executeQuery`, ranges, form patterns and which one a core record takes, raw RecIds on forms, saved views, buttons that open a related list |
| error-handling | transactions, `try`/`catch` inside `ttsbegin` |
| data-modeling | keys, indexes, relations and delete actions, EDTs, extension width |
| extensibility | Chain of Command shape and `next`, extension naming and targets, no in-place changes |
| batch | batch classes, `pack`/`unpack`, SysOperation |
| security | privileges for entry points, direct SQL, table protection |
| code-quality | dead code, complexity, documentation, EDT-typed strings, parameters |

For each domain, as its own pass (a fresh subagent per domain when the Agent tool is available, otherwise one after another with a clean slate):

1. Read **every** article of that domain in full. Layer precedence: `custom` over `community` over `microsoft`. When a custom article contradicts a Microsoft one on the same point, apply the custom one and list the Microsoft path in `suppressed` with reason `layer-precedence`.
2. Check each worklist file against the articles' *Best Practice* and *Anti Pattern*. A finding needs a concrete location (file, 1-based line in the current file) and an article that covers it. Applicability alone is not a finding.
3. Finding: `id` = the article path relative to the plugin root (`content/xppquality/microsoft/knowledge/performance/xpp-set-based-operations.md`), `references: [{ "path": <same> }]` (no `sha`: this content is versioned with the plugin), `severity` by impact (below), `confidence` high/medium/low, `domain` = the display label (`Performance`), and `suggested-code` for a small local fix.
4. If no article covers something that's clearly wrong, it may still be reported as an **agent finding**: id `agent:<slug>`, `references: []`, severity at most `minor`, confidence at most `medium` (the schema rejects anything higher without a reference).

All reference paths are relative to `${CLAUDE_PLUGIN_ROOT}`, with forward slashes.

Severity: `blocker` breaks a platform guarantee (won't compile or load, unbalanced transaction, Chain of Command skips `next`, data loss); `major` must be fixed before merge (missing privilege on a new entry point, direct SQL, nested loops over large tables, an API name not in the contract); `minor` is a quality concern; `info` is a concrete observation an article defines.

## 4. Cross-cutting pass

After the domain passes, look across them, for this repo's own rules:

- **Contract:** every public data entity, OData action and custom-service operation is in the contract (`al-to-xpp-porting`, `fno-contract-tests`).
- **Security coverage:** each new menu item, public entity and service operation reaches a role (`xpp-security`).
- **Labels:** no literal user-visible text (`xpp-labels`).
- **Own objects only:** nothing on the deny-list, no edits to Microsoft packages.
- **Loops:** the change was built, synced and tested, or the report says it wasn't (`xpp-feedback-loops`; build, sync, SysTest, UI and OData are verified on a 10.0.46 dev VM; on a UDE, deploy, sync, SysTest and OData are, and the UI needs an interactive sign-in).

Reuse a domain finding when it already covers the point; otherwise add an agent finding.

## 5. Report

One strict JSON document that validates against `XQ/schemas/findings-report.schema.json` (BCQuality's schema, MIT; see `XQ/schemas/LICENSE-BCQuality`):

- `skill`: `{ "id": "xpp-review", "version": 1 }`; `outcome`: `completed`, `not-applicable` (nothing X++ in scope), `no-knowledge`, `partial` (a pass or the evidence step didn't finish; say which in `outcome-reason`) or `failed`.
- `summary.counts` counts the final findings by severity after merging duplicates; `summary.coverage` is worklist size and items evaluated.
- `findings[]` ordered by severity; `suppressed[]`; `sub-results[]` with one nested report per domain pass (`skill.id` `xpp-review-<domain>`).

Then a short human summary: counts, the blockers and majors with clickable `file:line`, what wasn't checked (no build box, MCP offline) and why.

**Never** cite an article you didn't open in this run, invent an article path, or raise an agent finding above `minor`.

## Sources

- Knowledge articles: `XQ/microsoft/knowledge` (Microsoft Learn's Customization Analysis Report rules, paraphrased, and microsoft/Dynamics365FO-AppChecker rules, MIT), `XQ/community/knowledge` (facts verified on F&O 10.0.46), `XQ/custom/knowledge` (house rules). Each article ends with its source. `XQ/SOURCES.md` lists the upstreams.
- Report format: BCQuality's findings report and DO contract (`business-central-al/reference/bcquality-do-contract.md`).
- Microsoft Learn: Customization Analysis Report (CAR): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report
