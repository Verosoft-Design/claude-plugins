# dynamics-fno-xpp (Claude Code)

Dynamics 365 Finance and Operations (X++) development for Claude Code: the `business-central-al` setup, mapped to F&O. Claude looks up real symbols instead of guessing, follows the model's conventions, checks the metadata XML after every edit, builds, syncs, tests and checks the UI on a real F&O environment, and ports a Business Central app's API to F&O without changing its contract.

**Status: 0.8.0.** The read-only loops (symbols, where-used, labels, knowledge, BP check, XML lint) were run on a 10.0.46 cloud-hosted dev VM in 0.1.0. On 2026-12-10 the build, partial database sync, AOS recycle, SysTest (inside the AOS: SysTestConsole crashes there), xppbp, a Playwright form check, and OData and custom-service calls were run on a 10.0.46 dev VM, with timings in `xpp-feedback-loops`, and F&O's OData behaviour was measured against a Business Central client's expectations (`xpp-data-entities`, `fno-contract-tests`). On 2026-12-11 the loops were run on a 10.0.49 unified developer environment (UDE): built on the VM, deployed without Visual Studio by `ude-deploy.ps1` as the VM's managed identity (96–112 s a module for code; about 2 min 45 s from a change to its test passing, the sum of three measured steps; 24.6 min with a full sync; module sync fails with pac 2.17.1), then SysTest, OData and custom services, as an Azure CLI user and as a non-admin Entra app (`fno-ude`). The web client there needs an interactive sign-in, so UI checks stay on the dev VM. Provisioning a UDE with `ude-provision.ps1 -Tool Api` was run once on 2026-12-10 (2 hours 58 minutes).

0.2.0 adds the skills for building a product as its own model and exposing the same API a Business Central app exposes: data entities and OData, custom services, security, number sequences, batch jobs, business events, workflow approvals, labels, an AL-to-X++ porting map, a review skill, an API contract test suite and UDE provisioning. Each one cites the Microsoft Learn pages it rests on, and says plainly where Learn is silent.

0.4.0 adds posting through F&O's standard journals (`xpp-journal-posting`), reworks custom services around one runner per operation and batch jobs around restartable runs and set-based writes, and puts what building a product's first two phases taught into the skills where an agent needs it, each with its symptom and fix.

0.5.0 does the same for the third phase: a new skill for performance on Azure SQL (`xpp-performance`), and lessons on data entities, tests, UDE deploys and limits, and copying a build VM, each in the skill an agent reads when it hits the problem.

0.6.0 adds the rule for screens users work in (`reference/xpp-screens.md`, loaded through `xpp-conventions-forms`). Core records get F&O's full patterns, counts become workspace tiles, and every list and workspace goes in the module's menu, with a dashboard tile for a new workspace. Forms keep saved views working, and buttons that open a related list lock their ranges before `run()`: before that, half of one model's buttons lost their filter under a user's default view.

0.7.0 adds what a product's purchasing and approvals phases taught, and what its event phase needs: purchasing and inventory on standard F&O (`xpp-purchasing-inventory`), acting on approvals from code as the right user (`xpp-workflow`), events a client can rely on (`xpp-business-events`), and paging and list order on data entities (`reference/odata-paging.md`). **The ban on Microsoft's maintenance objects is now a setting a project turns on**; it was on by default before (see the changelog).

0.8.0 adds what the fifth phase of a port taught, in the skill where each lesson applies: what F&O drops or skips without an error (a property in the wrong order, a form method in the wrong place, a lock the cache answers, a failure without a text), what a data event really holds and costs (`xpp-business-events`, measured), dates and time zones, the order inside an OData changeset, and lock order with receipts. Four lint checks (XPP022–XPP025) and `xpp-model-version.py` catch what a script can.

## Install

```sh
claude plugin marketplace add Verosoft-Design/claude-plugins
# run inside each F&O repo, so the plugin only loads there
claude plugin install dynamics-fno-xpp@verosoft-design --scope local

# recommended: the process skills this plugin is designed to work with
claude plugin install superpowers@claude-plugins-official
claude plugin install mattpocock-skills@claude-plugins-official
```

**Prerequisites:**
- Node.js, which runs the hook launcher and both MCP servers;
- Python 3 for the hooks (`python3`, `python` or `py -3`; set `FNO_PYTHON` to override).

**Environments:** we develop on unified developer environments (UDE) in Power Platform, one per agent lane, not on LCS cloud-hosted VMs (our decision, 2026-12-10). Microsoft hasn't shut LCS down: new projects have been frozen since 2026-02-16 and existing ones keep working ([LCS project creation freeze](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/lifecycle-services/lcs-project-creation-freeze)). `/fno-ude` checks capacity, gives a Power Platform admin a one-time provisioning script (`scripts/ude-provision.ps1`, pac CLI or PowerShell), and sets up each lane to target its own environment. A Windows VM stays the build box.

**On the Windows build VM:** the community [d365fo-mcp-server](https://github.com/dynamics365ninja/d365fo-mcp-server) (MIT), d365fo.tools and `@playwright/mcp`. `/fno-vm-setup` walks through it.

**Off the VM** (a Mac, or the agent server), you can read and edit XML and run the lint. Builds and tests need the VM.

First time in a repo: `/fno-init` writes its `CLAUDE.md`.

## How it makes Claude better at X++

| Failure mode | What the plugin does |
| --- | --- |
| Invents table, field and method names, or CoC signatures | d365fo MCP `search`, `get_object_info`, `find_references` (with the xref database), `extension_info`, `labels`; the `fno-explorer` agent cites PLD paths |
| Breaks the metadata reader with hand-written XML | `PostToolUse` lint, 26 checks: well-formed XML, properties in the order F&O reads them, form methods where F&O looks for them, CDATA, Yes/No vs true/false per property, real form control types and patterns, `.rnrproj` registration, prefix, extension naming, reserved words, select clause order |
| Writes X++ that runs and silently does nothing, or does it slowly | XPP024: a `pessimisticLock` read that the cache can answer; XPP025: a data event handler on a table the project lists as written in bulk |
| Changes the API and leaves the model's version as it was | `scripts/xpp-model-version.py` compares a branch with its base |
| Extends a standard module the product decided not to use | XPP019, once the project turns it on in `.fno-xpp.json`: `denyMicrosoftMaintenance` for Microsoft's Asset Management (its objects, and a model reference to its module), `denyPrefixes` for others, matched ignoring case like X++ names |
| Drifts from the API another client already calls | XPP020/XPP021: with a contract file configured, a data entity's public names (with the model's prefix, if it publishes one) and OData actions must be the ones the contract gives that entity; `fno-contract-tests` runs the same assertions against Business Central and F&O |
| Edits a Microsoft package, or overlayers | The lint flags any file in a Microsoft package (XPP015); conventions say extend: CoC, event handlers, table and form extensions |
| Ignores the model's conventions (prefix, naming, labels) | Session start prints the model, module vs model name, layer, references, prefix and project; `xpp-conventions` plus 4 folder-scoped rule sets auto-load on AOT XML |
| Builds screens users can't work in or find | `xpp-conventions-forms` and `reference/xpp-screens.md`: core records on Details Master or Details Transaction, count tiles on workspaces, every list and workspace in the module's menu, forms that keep saved views working; `xpp-ui-test` checks related-list buttons under a default saved view |
| "Compiles, so it works" | `xpp-feedback-loops` ranks the loops and says what each proves; `xpp-run-tests` runs SysTest; `xpp-ui-test` drives the web client |
| Weak or no tests | `xpp-write-test`: SysTestCase red-first, Acceptance Test Library for standard data, with the MCP's rulebook from the shipped tests |
| Rebuilds what F&O already does, or skips its steps (an order never confirmed, a status set by hand, a cost counted twice) | `xpp-purchasing-inventory` and `xpp-workflow`: the standard documents through their own methods, what each step refuses, and how to prove it posted |
| Invents framework APIs (entities, services, batch, workflow) | One skill per framework, each with a references section of Learn pages and a "Not on Learn" note where the docs stop |
| Reviews from memory | `xpp-review`: 47 knowledge articles in 8 domains, a list of questions that cross files, lint and xppbp output as evidence, findings in BCQuality's report schema |
| Builds someone else's half-done work into the environment | Build and sync skills check `git status` of the model first and stop if anything isn't theirs |

Process discipline (brainstorming, plans, TDD, debugging, verification) comes from **superpowers** and **mattpocock-skills**. This plugin supplies the F&O steps they call for.

## Components

**MCP** (`.mcp.json`; both start through `scripts/mcp-launch.mjs`, so they work on Windows without `npx`):
- `d365fo`: d365fo-mcp-server. Found via `D365FO_MCP_ENTRY` (a checkout's `dist/index.js`) or a global `npm i -g d365fo-mcp`; config in `D365FO_CONFIG`.
- `playwright`: `@playwright/mcp`, from a global install. Extra flags in `FNO_PLAYWRIGHT_ARGS`.

**Hooks** (`hooks/hooks.json`; exec form `node scripts/run-python.mjs <script>`, which finds Python on Windows and Unix):
- `SessionStart` → `scripts/session-start.py`, silent outside F&O repos. It also says whether the lint's deny-list and contract check are on, and reports mistakes in `.fno-xpp.json`.
- `PostToolUse` on Edit/Write → `scripts/xpp-xml-lint.py` (`FNO_XPP_LINT=0` disables it). It is also a CLI: `python scripts/xpp-xml-lint.py <files>`.
  - Repository settings in `.fno-xpp.json` (plain JSON), found walking up from the edited file to the repository root (a `.git` folder, or a `.git` file in a worktree): `denyMicrosoftMaintenance` (`true` bans Microsoft's Asset Management), `denyPrefixes` (other prefixes to ban), `contract` (JSON like `reference/api-contract.example.json`, or a saved OData `$metadata`; a path or a list of paths) `contractPrefix` (the prefix the model puts before the contract's entity names) and `setBasedTables` (tables that must not get an Inserted or Updated data event handler). Nothing is denied and no contract is checked without them. A setting the lint doesn't know is reported (XPP000). `FNO_XPP_DENY_MICROSOFT_MAINTENANCE`, `FNO_XPP_DENY_PREFIXES` and `FNO_XPP_CONTRACT` override the file.

**Agent:** `fno-explorer`, read-only standard-code lookups with citations.

**Skills Claude uses on its own:**
- conventions: `xpp-conventions`, path-scoped, plus `xpp-conventions-tables`, `-forms`, `-enums` and `-classes` (transactions, lock reads, dates and time zones);
- `xpp-feedback-loops`, `xpp-build`, `xpp-db-sync`, `xpp-run-tests`, `xpp-write-test`, `xpp-ui-test`, `xpp-performance` (round trips on Azure SQL);
- frameworks: `xpp-data-entities` (entities, OData, change tracking), `xpp-custom-services` (JSON and SOAP endpoints, one runner per operation), `xpp-journal-posting` (posting through standard journals), `xpp-purchasing-inventory` (orders, receipts, requisitions, planned orders, journals, cost), `xpp-security` (privileges, duties, roles), `xpp-number-sequences`, `xpp-batch-jobs` (SysOperation, restartable runs, set-based writes), `xpp-business-events` (business and data events, in place of BC webhooks, or a change log of your own), `xpp-workflow` (approvals, and acting on them from code), `xpp-labels` (label files and translations);
- porting and quality: `al-to-xpp-porting` (BC object by object), `xpp-review`, `fno-contract-tests` (one contract, run against BC then F&O).

**Slash commands:** `/fno-init`, `/fno-ude`, `/fno-vm-setup`.

**Scripts:**
- `xpp-model-version.py --base <ref>`: did the model's version go up with the public entities, fields, actions and service operations it adds or removes? Standard library and git; exit 0, 1 (not raised) or 2 (couldn't check).
- `xpp-bp-check.ps1` runs Microsoft's xppbp directly, read-only. Use it instead of the MCP's `run_bp_check` when the model's name differs from its module.
- `ude-deploy.ps1`, on the build VM: packages built modules (`New-XppRuntimePackage`, `CreateMetadataPackage`, `ModelUtil -convertToUnifiedPackage`) and deploys them to a lane's UDE with `pac package deploy`, signed in as the VM's managed identity or a pac profile. Code only (`--package-type erp`, about 2 minutes a module) or with a full sync (Package Deployer, about 25 minutes); retries while the environment is busy. With `-LanesFile`, it deploys only to the environment the lanes file records for the lane. No Visual Studio.
- `fno-service-account.py`: gives an Entra app an F&O service account holding the roles you name and System user, which it always keeps, maps it in *Microsoft Entra applications*, and calls F&O once as the app. Idempotent; prints neither the app's ID nor its secret, and refuses a credentials file other users can read or that git tracks or doesn't ignore.
- `ude-provision.ps1`, for a Power Platform admin, once: lists the templates the tenant offers, checks capacity and every existing environment by name and domain, creates one UDE per lane (`pac admin create … --enable-dev-tools`, the PowerShell admin module, or `-Tool Api`: the REST APIs with the Azure CLI's sign-in, which also reads the tenant's capacity), assigns each lane's developer, and records the lanes in a file outside the repository. Dry run by default; `-Apply` changes the tenant; a rerun never creates a second environment for a lane. Windows PowerShell 5.1 for the admin module; pac and `-Tool Api` run in PowerShell 7 too.

**Review content:** `content/xppquality/` holds 47 BCQuality-format articles in 8 domains: 31 adapted from Microsoft (every `BPCheck*` rule of the Customization Analysis Report, all 21 AppChecker rules and Learn's saved views guidance, each citing its source), 13 platform facts and 3 house rules (2 TAG's, 1 for every model). `xpp-review` reads them and reports in BCQuality's findings schema, copied to `content/xppquality/schemas/`.

**Reference:** `reference/*.md`:
- the 8 TAG Cursor rules (January 2026) ported to plain docs, with corrections marked "Checked 2026-10-29";
- `xpp-screens.md`: the rule for screens users work in (which pattern a record takes, workspaces and count tiles, the module's menu and the dashboard, saved views, buttons that open a related list, actions an API also performs), citing Learn and saying where a claim was observed instead;
- `odata-paging.md`: paging, keyset actions and list order on data entities;
- `d365fo-mcp.md`: the MCP's tools and the quirks found on 10.0.46;
- `xpp-systest-runner.md`: the dev-only service that runs SysTest inside the AOS (`xpp-run-tests`);
- `api-contract.example.json`: the shape of a contract file for the lint and `fno-contract-tests`;
- `api-contract.fno-only.example.json`: the second file of a contract, with what only F&O has;
- `asset-management.md` is kept for reading the earlier TAG model only: TAG builds its own objects, and a project that turns on `denyMicrosoftMaintenance` gets XPP019 on every `EntAsset*` name.

## How it maps to business-central-al

| business-central-al | dynamics-fno-xpp |
| --- | --- |
| AL MCP (`altool`) | d365fo-mcp-server (community, MIT) |
| AL language server | none exists for X++; the MCP's symbol tools stand in |
| `al-base-app-source` | not needed: PLD holds all standard source as XML |
| `bc-explorer` | `fno-explorer` |
| `al-conventions` + `al-lint` hook | `xpp-conventions` (+4) + `xpp-xml-lint` hook |
| `al-feedback-loops`, `al-run-tests`, `al-write-test`, `al-ui-test` | `xpp-feedback-loops`, `xpp-run-tests`, `xpp-write-test`, `xpp-ui-test` |
| `al-compile`/`al-build`, publish + schema sync | `xpp-build`, `xpp-db-sync` |
| `al-init` | `fno-init`, `fno-vm-setup` (the build VM) |
| BCQuality review (`/bcq-review`) | `xpp-review` with eight domains, content in `content/xppquality/` |
| `bc-server-setup` per developer | `fno-ude`: one UDE per agent lane, provisioned once by an admin |

## Safety rules

- Build and sync only when the model has no one else's uncommitted work.
- Database sync is additive; destructive schema changes need the user to name the field.
- Never edit a Microsoft package, and never extend a module the project's deny-list names.
- Provisioning and deleting environments is an admin's job: `ude-provision.ps1` only changes the tenant with `-Apply`, and agents never run it.
- Deploy only to the lane's own UDE. Never run `pac package db-sync` without `--db-sync`: it starts a full sync of the environment.
- Never print or store credentials. The d365fo.tools sync cmdlets print the SQL password with `-OutputCommandOnly`.

## Maintaining

Run the tests: `python3 -m unittest discover -s plugins/dynamics-fno-xpp/tests` (293 tests, standard library only; 0.1.0's ran on Linux and on Windows with Python 3.13). The 52 tests of `ude-provision.ps1` and `ude-deploy.ps1` need PowerShell (`pwsh` or `powershell` on PATH, or its path in `FNO_PWSH`) and are skipped without it; they run the scripts against stand-ins (pac, the admin module, a fake az with a local HTTP server, CreatePackage, ModelUtil), never a tenant. They run under PowerShell 7, so they don't reach what only Windows PowerShell 5.1 and the build VM have: the handling of a native tool's stderr, `taskkill` on a pac that ran out of time, and the default `-PlatformVersion` (the file version of `ModelUtil.exe`; every test passes one). Those ran on the build VM with the real tools (`fno-ude` section 4). `fno-service-account.py`'s tests use a local fake of F&O's OData entities. Validate with `claude plugin validate plugins/dynamics-fno-xpp --strict` and `claude plugin validate .` from the repo root. `scripts/xpp_xml_facts.json` is data from a 10.0.46 survey; refresh it when the platform moves.

MIT. See `LICENSE`.
