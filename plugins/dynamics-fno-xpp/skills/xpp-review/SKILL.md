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

1. **XML lint:** `python ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-xml-lint.py <files>` (XPP001–XPP025). Name in the report which optional checks ran: the deny-list (XPP019), the API contract (XPP020, XPP021) and the tables that must stay set-based (XPP025) are off until `.fno-xpp.json` turns them on (`xpp-conventions`). Lint errors are `blocker` (the model won't load or build) or `major` (deny-list XPP019, contract XPP020, and what builds but is silently dropped: XPP022, XPP023); warnings are `minor`, except a lock read that takes no lock (XPP024), which is `major` when the select is on a unique key and the same transaction can already have read that row for update or written it, else `minor`. Finding id `lint:<code>`, `references: [{ "path": "scripts/xpp-xml-lint.py" }]`, `confidence: high`. **XPP022 in an old file edited by hand**, whose late properties the change didn't add: one finding for the file, `confidence: medium`, that lists them. F&O can drop such a property; that it dropped each one isn't proven.
2. **xppbp**, when a build box or dev environment is reachable: `scripts/xpp-bp-check.ps1` (see `xpp-feedback-loops`). Each BP error is `major`, each warning `minor`, id `xppbp:<moniker>`, `references: [{ "path": "scripts/xpp-bp-check.ps1" }]`. Without a build box, say so in `outcome-reason` and continue; don't guess what xppbp would say.
3. **Model version:** `python ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-model-version.py --base <base>`. Exit 1 is a `major` finding when the repo has a contract, else `minor`: id `lint:model-version`, `references: [{ "path": "scripts/xpp-model-version.py" }]`. Exit 2 means that it couldn't check: say so.
4. **d365fo MCP**, when connected: `analyze_code` / `validate_code` on changed X++ methods, `security_info` on new entry points.

## 3. Knowledge passes, one per domain

Build the index: every `XQ/{custom,community,microsoft}/knowledge/<domain>/*.md`, with its frontmatter. Domains today:

| Domain | Looks at |
| --- | --- |
| performance | selects, loops, set-based statements, display methods, table cache settings, form preloading, the order of an entity's list, data event handlers on tables written in bulk |
| ui | form `init`/`executeQuery`, ranges, form patterns and which one a core record takes, raw RecIds on forms, saved views, buttons that open a related list |
| error-handling | transactions, `try`/`catch` inside `ttsbegin`, success reported for a posting that didn't post, lock reads the cache answers |
| data-modeling | keys, indexes, relations and delete actions, EDTs, extension width, computed columns and configuration keys |
| extensibility | Chain of Command shape and `next`, extension naming and targets, no in-place changes |
| batch | batch classes, `pack`/`unpack`, SysOperation |
| security | privileges for entry points, direct SQL, table protection, acting as another user |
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
- **Own objects only:** no edits to Microsoft packages, and nothing on the deny-list when the project has one. A project whose decision log rules out a Microsoft module but has no deny-list is a finding: the rule isn't checked.
- **Loops:** the change was built, synced and tested, or the report says it wasn't (`xpp-feedback-loops`; build, sync, SysTest, UI and OData are verified on a 10.0.46 dev VM; on a UDE, deploy, sync, SysTest and OData are, and the UI needs an interactive sign-in).

### Questions the articles don't cover

Each came from a real miss in a product that posts, buys and approves. Ask the ones that fit the change, with the file open:

| Area | Ask |
| --- | --- |
| Success | Does it report success only for what really posted? Is the standard call's result read back, not assumed? |
| Retry | The client times out and calls again: does it find the first call's document by its request key, or make a second? What stands when the call stops halfway, after a commit? |
| Failure text | What does the caller get for an update conflict, a deadlock or a lost connection, which write nothing to the infolog? Can an empty text read as success? |
| Locks | Does each lock read reach SQL? Are the tables locked in the order the standard code locks them? Is a retry safe after a commit? |
| Dates | Are a date and its time taken in one zone? Whose day is it, for a service account in UTC? |
| Ways in | Does each rule hold for the form, OData, the import and code alike? |
| Refusal | Is everything checked before the first write? Does a refusal leave nothing behind? |
| Quantities | In which unit is each quantity? Are two units ever added or compared? |
| Prices | Is the price divided by its price unit, once? Is the cost the site's? Is 0 treated as a value? |
| Invoice and receipt | Does an invoice difference go to the receipt F&O matched, for the matched quantity? Does a correction write only the difference? |
| Vouchers | Does each vendor that settles on its own have its own voucher? Is the posted cost capitalised, not the estimate? |
| Workflow | Is a completion handler safe to run twice? Does the action run as the approver, and refuse a user who isn't one? |
| Dimensions | Do the financial dimensions and all five product dimensions travel to every document the code makes? |
| Configuration | What happens when a configuration key is off, or a parameter or a number sequence is empty? |
| Environment | Which checks would pass only here: demo data, a local SQL Server, a warm AOS, an administrator's rights? |

Follow one record through the whole change (request, order, receipt, cost, invoice) before you report. Errors in this list sit between files, so a pass over single files doesn't show them.

Reuse a domain finding when it already covers the point. Otherwise, a wrong answer to a question is a **question finding**:

- `id` = `question:<area>`, the table's area in lower case with hyphens (`question:prices`, `question:invoice-and-receipt`); `references: [{ "path": "skills/xpp-review/SKILL.md" }]`; `domain` = `Cross-cutting`.
- Severity up to `major`. A `major` needs the scenario in its message: the input, the lines it goes through, and the wrong amount, document or state at the end ("price 250 per 100 pieces, line 84 takes 250 as the unit cost, so 10 pieces post 2,500 instead of 25"). Without one, it's `minor`.
- Confidence `high` only when a test shows it; otherwise at most `medium`.

Anything else across files that no article and no question covers is an agent finding, at most `minor` (section 3).

## 5. Report

One strict JSON document that validates against `XQ/schemas/findings-report.schema.json` (BCQuality's schema, MIT; see `XQ/schemas/LICENSE-BCQuality`):

- `skill`: `{ "id": "xpp-review", "version": 1 }`; `outcome`: `completed`, `not-applicable` (nothing X++ in scope), `no-knowledge`, `partial` (a pass or the evidence step didn't finish; say which in `outcome-reason`) or `failed`.
- `summary.counts` counts the final findings by severity after merging duplicates; `summary.coverage` is worklist size and items evaluated.
- `findings[]` ordered by severity; `suppressed[]`; `sub-results[]` with one nested report per domain pass (`skill.id` `xpp-review-<domain>`).

Then a short human summary: counts, the blockers and majors with clickable `file:line`, what wasn't checked (no build box, MCP offline) and why.

**Never** cite an article you didn't open in this run, invent an article path, raise an agent finding above `minor`, or give a question's reference to something its table doesn't ask.

## Sources

- Knowledge articles: `XQ/microsoft/knowledge` (Microsoft Learn's Customization Analysis Report rules, paraphrased, and microsoft/Dynamics365FO-AppChecker rules, MIT), `XQ/community/knowledge` (facts verified on F&O 10.0.46), `XQ/custom/knowledge` (house rules). Each article ends with its source. `XQ/SOURCES.md` lists the upstreams.
- Report format: BCQuality's findings report and DO contract (`business-central-al/reference/bcquality-do-contract.md`).
- Microsoft Learn: Customization Analysis Report (CAR): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report
