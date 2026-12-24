# Changelog

## 0.8.0 — 2026-12-24

What the fifth phase of a port to F&O taught: mostly what F&O skips, drops or slows down without an error. Each claim cites Microsoft Learn (pages read on 2026-12-24) or says on which version it was observed: a 10.0.46 dev VM, or 10.0.49 developer environments and a sandbox. The X++ samples are new, generic and not compiled.

### Added

- **Four lint checks** (26 in all):
  - **XPP022** (error): a property with a value that comes after one it must come before. Files that F&O writes always have an element's properties in one order, and a late one can be dropped without an error. 115 element types, from about 3,000 files that Microsoft's metadata library read back whole, and for three properties of form controls from public form files;
  - **XPP023** (error): a form method anywhere but in the four places where standard forms keep them, so it never runs;
  - **XPP024** (warning): `select pessimisticLock` on a cached table without `disableCache(true)`. Outside a unique key the text calls it a precaution, and a buffer whose type isn't declared in the method, the class or the form is left alone;
  - **XPP025** (warning): an Inserted or Updated data event handler on a table that the project lists in the new setting **`setBasedTables`**. Off until it is listed.
- **`scripts/xpp-model-version.py --base <ref>`**: a branch that adds or removes a public entity, field, OData action or service operation must raise the model's version, above the merge base's and, unless the change landed there already, above the base branch's own, so two branches can't take one number.
- **Two review articles** (47 in all; the frontmatter validator reports 0 errors): lock reads that reach the database, and data event handlers on tables written in bulk. `xpp-review` also asks about locks, failures without a text, dates, and the ways into a rule.
- 77 tests (301). One of them holds the plugin's own XML samples that parse to XPP022 and XPP023.

### Reworked

- **`xpp-business-events`**: data events were measured on a 10.0.49 developer environment with the Power Platform integration, as far as a Dataverse plug-in step. The skill now says what the message holds and which parts of it can't be trusted, how late it comes, what active events cost the person who saves, and how to keep a change log of your own instead. Business events through Dataverse are still not measured.

### Corrected

- **Nine of the plugin's own XML samples had a property in an order F&O can drop** (`xpp-enums.md`, `xpp-forms.md`, `xpp-tables.md`, `xpp-templates.md`), and the data source template put its methods where they are never read. If you copied one, run the lint on the result.
- XPP017 and XPP018 no longer report reserved words and `order by` inside a string literal, such as the SQL of a computed column.
- `xpp-write-test`: the sample that waits for another session's lock disables the buffer's cache first, and a business date is read in the company's time zone, not the user's. A due date sample in `xpp-classes.md` did the same.
- `xpp-data-entities`: `$select` inside `$expand` is refused on 10.0.46 and accepted on 10.0.49.

### Lessons, each in the skill where an agent meets the problem

- **`xpp-conventions-classes`**: lock reads, lock order, dates and time zones, rules in `insert()`/`update()` instead of data event handlers.
- **`xpp-batch-jobs`, `xpp-performance`**: event handlers undo set-based writes; do repeated work once per transaction.
- **`xpp-data-entities`, `fno-contract-tests`**: the order inside a changeset, what a POST answers, what `postLoad` does to a write, one action for many rows, action parameters that can't grow, memo fields, the model's version.
- **`xpp-custom-services`**: failures that leave no text, and when a retry is safe: a duplicate key too is retried only when nothing was committed, and the sample checks it.
- **`xpp-purchasing-inventory`, `xpp-journal-posting`**: lock lines before the order, the refusal that means a purchasing policy, project lines that can't take the vendor's batch number, what a purchase costs a project.
- **`xpp-workflow`, `xpp-run-tests`, `fno-ude`, `xpp-db-sync`, `xpp-security`, `xpp-number-sequences`, `xpp-conventions-forms`, `al-to-xpp-porting`**: smaller ones, in place.

## 0.7.0 — 2026-12-18

What a product's purchasing, planning and approval phases taught, and what its event phase needs. Platform claims cite Microsoft Learn pages read on 2026-12-18; the rest was observed on a 10.0.46 dev VM or on 10.0.49 UDEs, and says which. The event paths haven't been run on an environment, and the skill says so. The X++ samples weren't compiled as they stand; a call that neither compiled code nor a Learn page confirms is marked in the sample.

### Changed: one setting to add

- **Microsoft's maintenance objects are no longer denied by default.** XPP019 rejected every `EntAsset*` name unless a project turned it off; now a project turns it on. **A model that relied on the default must add a `.fno-xpp.json` with `"denyMicrosoftMaintenance": true`**, or nothing checks it any more. The setting also covers what the prefix missed: a model Descriptor that references the `EnterpriseAssetManagementAppSuite` module. A 0.6.0 file that names the prefix itself (`"denyPrefixes": ["EntAsset"]`) still denies the names, but not that reference: switch it to the new setting.
- `FNO_XPP_DENY_PREFIXES` replaces `denyPrefixes` only. `FNO_XPP_DENY_MICROSOFT_MAINTENANCE` (1 or 0) is the new setting's own variable.

### Added

- **`xpp-purchasing-inventory`**, a new skill: orders and lines through their own methods, change management, confirmation, product receipts with batches and serial numbers, corrections and cancellations from code, what to hook into when your document follows a receipt, cost at receipt and at invoice, requisitions and their release, planned orders and firming, purchases for a project, movement, adjustment and transfer journals, units, item cost and price units. It names the refusals an agent will meet and what each one means.
- **`xpp-workflow` sections 3 and 4: acting on an approval from code.** Who runs each operation, at which transaction level, and what the document says right after; submit, find the work item, approve, reject, request a change, delegate and recall, with the two steps an order's recall needs; then `runAs` as the approver, why each use needs a threat model, and the five checks to keep. Tests for the whole path with the batch job.
- **`reference/odata-paging.md`**: keyset paging as a collection action (F&O refuses `gt` on strings), its contract with the client, what a list's order costs, ties, blank references, and how to test a walk.
- **XPP020 and XPP021 read more kinds of contract.** `contractPrefix` checks names that the model publishes with a prefix (`ctoWidget` for the contract's `widget`), and `contract` takes a list of files, so what only F&O has sits in a file of its own. A JSON file with neither `entities` nor `actions` is now reported (XPP020, a warning); before, it read as an empty contract. Two files that give one entity different set names are reported the same way. `reference/api-contract.fno-only.example.json` shows the second file.
- **Mistakes in `.fno-xpp.json` are no longer silent** (XPP000): a setting the lint doesn't know, with the name it looks like (keys that start with `_` or `$` are notes and are skipped), `"contract": null`, and `contractPrefix` without `contract`. The session start prints whether the deny-list and the contract check are on, what nobody has decided yet, and what's wrong in the file. `/fno-init` asks about each missing key, and writes a "no" down too (`false`, `[]`).
- **Four review articles** (45 in all; the frontmatter validator reports 0 errors): computed columns and configuration keys, `runAs`, postings that didn't post, and the order of an entity's list.
- 25 tests (224).

### Reworked

- **`xpp-business-events`**: which of the two kinds of event to use, a relay that keeps a Business Central client's code, how to make an entity fit for data events, what Dataverse changes about delivery (a webhook gets one more attempt, and only after a 502, 503 or 504, so Service Bus is the default for anything a client depends on; and where its queue stops holding a message), what isn't documented and must be captured first, and the signal a client can rely on: company, stable ID, duplicates, order, deletes, a sweep and replay.
- **`xpp-review`**: a table of questions that no single file answers (success, retry, units, price units, invoice differences, vouchers, workflow handlers, dimensions, configuration keys). Its findings have an ID of their own and may be `major`, with a concrete scenario. The report says which optional lint checks ran.
- **`fno-contract-tests`**: an outcome for each case and target (known difference, F&O only, setup, skipped), refusals and documents that post, prefixed names and F&O-only files, a leftovers check that can fail, and the final commit as the run that counts.

### Corrected

- The review article `xpp-coc-wrapper-shape` said that `next` inside a `try` block fails the build. Learn allows it inside `try`/`catch`/`finally` since Platform update 21, and the article now says so.
- **`xpp-write-test`**: the sample that waits for another session's lock is rewritten from Learn's descriptions of the API.

### Lessons, each in the skill where an agent meets the problem

- **`xpp-data-entities`, `xpp-db-sync`**: a computed column's SQL is written at database sync only. `SysComputedColumn` refuses a field whose configuration key is off; the sync then keeps the older view, and the app shows blanks with no error. Also: a table sync doesn't sync security, and which folders to delete after an object moves.
- **`xpp-build`**: HTTP 500 for an ambiguous type from two `App_Code` builds in ASP.NET's temporary folder, and its fix; restart the batch service with the AOS.
- **`fno-ude`, `xpp-run-tests`, `xpp-feedback-loops`**: the first heavy call after a deploy or restart can end in a 504 while the server still works, so warm up, then rerun once; one failed test can block the next ones; a dev VM that fails in standard tax code.
- **`xpp-write-test`, `xpp-number-sequences`**: rolled-back tests use up numbers; dates allow for closed calendar days and periods; a failure inside an open transaction holds rows; what a rollback test can't see.
- **`al-to-xpp-porting`**: rows for purchase documents, the requisition worksheet, approvals, and lists paged by a key range.

## 0.6.0 — 2026-12-16

The rule for screens users work in, decided on 2026-12-16 after a product owner's review of a model's first F&O screens, and what building them taught. The rule is stated for any model. Each platform claim cites Microsoft Learn; where Learn is silent, the claim says what was observed on a 10.0.46 dev VM.

### Added

- **`reference/xpp-screens.md`**, the rule and how to build it:
  - **core records get F&O's full patterns.** A master record takes Details Master, opening in grid view on the full list, and a document with lines takes Details Transaction. The page has every action, filters, saved views and FactBoxes. Records that nest get a tree form, counts users watch become count tiles on an operational workspace, and a fixed filtered list is a menu item with a query on the record's one form;
  - **every new list or workspace goes in the module's menu**, in its section, with setup tables under Setup, and a new workspace gets a dashboard tile (`NavPaneMenu` extension, with the XML);
  - **setup tables can stay simple lists**, and F&O's own features come before building your own;
  - **saved views** (mandatory since 10.0.29): never `disableSavedViewsOnForm()`, no query change after `super()` of `run()` or `executeQuery()`, relative range values such as `(currentUserId())` and `(Day(0))`. A menu item's query wins over the default view, Learn's caveat about secondary list pages applies, and Learn doesn't say what the merge with the default view keeps;
  - **buttons that open a related list**: `MenuFunction.create` already runs `init()`, so a second `init()` breaks the form. Ranges are locked before `run()`, and nothing touches the query after it; a new row takes the single-value ranges in `OnCreated`, never a `RecId`. Before this, 36 of one model's 72 buttons listed other records' rows under a user's default saved view;
  - **actions an API also performs** call the same method, and ask the source's questions before it writes.
- **`xpp-ui-test`: "Related buttons under a default saved view"**:
  - pin a conflicting default view and click each button;
  - switch views and reset the filter;
  - pin a view on the locked field;
  - create a row in each list that takes new rows.
  - Pinning works through More > Pin as default. On the dev VM, the Save view as pane's switch left the Standard view as the default, which Learn doesn't describe.
- **Three review articles** (41 in all; the frontmatter validator reports 0 errors):
  - `microsoft/knowledge/ui/xpp-forms-keep-saved-views-working.md`, from Learn;
  - `community/knowledge/ui/xpp-related-list-ranges-locked-before-run.md`, observed on 10.0.46;
  - `custom/knowledge/ui/vsd-core-records-on-full-patterns.md`, the rule as a house rule for every model.

### Changed

- **`xpp-conventions-forms`** states the rule and points to the new reference. It also loads on `AxMenu`, `AxMenuExtension` and `AxMenuItemDisplay` files, and its description covers designing screens.
- **`reference/xpp-forms.md`**:
  - the workspace section uses `WorkspaceOperational` 1.1, whose structure built on 10.0.46; Learn deprecates `TabbedWorkspace`;
  - a Count tile needs its query on the tile or its menu item;
  - "start without patterns" now applies only to internal forms;
  - when unsure of a pattern name, ask the MCP rather than drop the pattern.
- **`al-to-xpp-porting`**: the Page row becomes rows for core records, documents, trees, role centre cues, page actions with `RunPageLink`, and setup pages. Step 6 of the order of work follows the rule.
- **`xpp-review`**'s ui domain, the content README, the plugin README, the repo README and `plugin.json` describe the new content and the version.

## 0.5.1 — 2026-12-16

### Changed

- **`fno-service-account.py` always keeps System user on the account.** Before, it made the account's roles exactly `--role` and removed System user, which F&O gives every new user, so a plain rerun took System user away from an account set up to keep it. Now the roles are `--role` plus System user, whatever roles are named, and a rerun gives System user back to an account that lost it. On a 10.0.49 UDE, an app user holding only its integration role couldn't render the purchase order report ("RDCE process failed"); with System user as well it could. F&O's own `SysTestSecurityContext` never removes System user from a test user either. Two new tests (199).
- **`xpp-security`** section 3 says to keep System user on the service account, not to remove it; `fno-contract-tests` and `xpp-custom-services` say the same.

## 0.5.0 — 2026-12-15

The lessons from building a product's third phase, each in the skill where an agent needs it, and a note on copying a build VM. They were observed on a 10.0.46 cloud-hosted dev VM and on 10.0.49 UDEs, and each says which; behaviour Learn documents is cited.

### Added

- **`xpp-performance`**, a new skill: on Azure SQL (a UDE, a sandbox, production) every statement is a round trip that a dev VM's local SQL Server hides. One call sent 10,508 statements and took 2.4–2.6 s on the VM and 17.0–28.7 s on a UDE; after the fixes it sent 162 (2.0 s and 3.6–4.3 s). The skill covers counting a call's statements from SQL's plan cache in a test-only helper, a test that pins the shape (ten times the rows, not ten times the statements), time bounds of the VM's times 3 on a UDE, lookups read for the set, an entity's `postLoad` that read each row again, SysDa `insert_recordset` for rows that come from a query, and temporary tables:
  - `RecordInsertList` into a TempDB table sent one insert a row, though Learn says an array insert goes in one trip;
  - a TempDB table that a query joins on needs an index on the join, or Azure SQL scans it once a row (12.5 s of a 19 s call);
  - a TempDB table can't take `setTmp()`, so rows only X++ reads go in an in-memory buffer of a regular table.
- **`fno-vm-setup` section 6: copy a build VM to make a second one.** One VM restore point taken under a short lock (the data disks were one striped pool); a new Tailscale node, never the original's (the copy boots with the original's node identity: delete it before the copy reaches the internet); `Rename-D365ComputerName` leaves the AOS `web.config` (five keys) and `DynamicsDevConfig.xml` naming the old computer; a hosts guard so nothing on the copy reaches the original's SQL by name; the F&O host name still resolves to the original, so tools keep the name and swap the address; Defender for Endpoint's onboarding is copied too. Also new ssh host keys, the copy's own managed identity, and LCS's diagnostics client off. "Record" is now section 7.

### Changed

- **`xpp-data-entities`**:
  - an entity can't publish a display method: a computed column or a joined data source's field does;
  - a reference joined on a string key publishes a NULL `RecId`, not 0, when no record has the code, so `eq 0` misses those rows: publish it as a computed column, `ISNULL(RecId, 0)`, with the code;
  - a Business Central API page over a temporary table becomes an entity over an empty table plus a collection action that fills the rows (declaration, filters before caps, rows in memory, Invoke grant);
  - Refresh entity list is a batch job, 21 and 27 minutes on two UDEs.
- **`xpp-write-test`**:
  - code under test dates from the session date (`DateTimeUtil::getSystemDate`), because `DateTimeUtil::getToday` ignores `systemDateSet`;
  - a concurrency test waits until it sees the other session hold the row (a `readPast` read) or the lock, never for a fixed moment; a fixed wait passed on the VM and failed on a UDE under load.
- **`fno-ude`**:
  - after a deploy that adds an entity, refresh Data management's entity list, scripted as a dev-only step that schedules `DMFEntityRefreshBatch` and waits up to 14 minutes;
  - section 5: a UDE's gateway answers 504 after 960 s while the call runs on, so long runs go as several calls or as batch jobs; a UDE runs on Azure SQL.
- **`xpp-run-tests`** and `reference/xpp-systest-runner.md`: keep each call on a UDE under 16 minutes, and the runner takes `Class.method` for one method (from a product's copy of the runner; not compiled in this file's copy). A call cut off on your side is still running: don't rerun the same classes as the same user until it ends.
- **`xpp-feedback-loops`**: two traps, the dev VM hiding round trips and the UDE's 504. **`al-to-xpp-porting`**: the FlowField row says an entity can't publish a display method; a row for API pages over temporary tables.
- The plugin README, the repo README and `plugin.json` describe the new skill and the version.

## 0.4.0 — 2026-12-12

Posting through F&O's standard journals, custom services and batch jobs reworked, and the lessons from building a product's first two phases, each in the skill where an agent needs it, with its symptom and fix. The lessons were observed on a 10.0.46 cloud-hosted dev environment with demo data, not on a UDE; each one says so.

### Added

- **`xpp-journal-posting`**: post from your own code through the module's journals and F&O's posting classes, never by writing ledger, inventory or project transactions. Which journal for what (general, inventory movement, adjustment and counting; project and fixed-asset journals later), journal names in parameters, posting switches off by default, lines through the tables' own methods and the journal framework, posting inside the caller's transaction, ledger dimensions from `LedgerDimensionFacade`, default dimensions merged in your own order, the period check, warehouse-managed and non-stocked items, and the tests each posting module needs.
- **`fno-service-account.py` checks the credentials file before reading it.** It stops when other users can read or write the file (any group or other bit; not on Windows), when git tracks it, when it sits in a git work tree without being ignored, and when git isn't there to confirm it is ignored or can't read the repository (with git's own reason). The file's name is taken literally, and a symlink is judged by its target. 10 tests.
- **`ude-deploy.ps1 -LanesFile`** (and `-Lane`): deploys only to the environment the lanes file records for the lane, compared by URL (case and trailing slash ignored) or environment ID; it gives the environment when `-Environment` is left out and prints the entry's status. It stops before anything runs on a missing file, one it can't read, invalid JSON, an unknown lane, another lane's environment, or `-Lane` without `-LanesFile`. 7 tests, against stand-ins only; not run on the build VM yet.

### Changed

- **`xpp-custom-services`**: one runner per operation, the outermost one. It checks the company exists and that the caller holds a role granting the operation there before `changecompany`, runs the work in one transaction, retries a duplicate key at transaction level 0 (not for an operation that commits in parts), rethrows it and an update conflict inside a caller's transaction, and maps errors to a reply code with the infolog's text. The role check is defence in depth: whether F&O would refuse the company switch by itself is untested. SOAP-style operations ported from Business Central (`jsonText` in and out, `return_value`). A missing Invoke grant is 401 "Entry point security access denied to current user for operation '…'".
- **`xpp-batch-jobs`**: batch groups and priority-based scheduling, recurring jobs returning to waiting, restartable runs (one transaction per unit, progress recorded with the work, failures recorded per unit), parallel runtime tasks, and set-based writes with Learn's table of when they fall back to row by row and what `skip*` skips.
- **`xpp-number-sequences`** rewritten: the reference is registered in the module's `NumberSeqApplicationModule` and loaded by the parameters form; who may set a sequence up (never `unchecked(Uncheck::TableSecurityPermission)` to create one at first use); concurrent writers need a noncontinuous sequence, not "last number + 1"; taking a number goes through `NumberSequenceTable.update()` (every number of a continuous sequence, the first of any), so a data event handler there must return at once unless a field it cares about changed.
- **`xpp-conventions-tables`**: one root string EDT per length. An EDT that extends another takes the root's length and ignores its own `StringSize`, silently cutting values.
- **`xpp-conventions-classes`**: transactions. Inside one, only a catch that names `UpdateConflict` or `DuplicateKeyException` sees them; retry them at level 0 in the outermost runner (a service operation, an OData action outside a `$batch` changeset, a batch task) and rethrow them anywhere else; "last number + 1" keys collide.
- **`xpp-write-test`**: behaviour that depends on transaction level 0 (a runner's reply codes and retry, a loop that records a failure and continues, "nothing written" after a refusal) needs a test class with `TestTransactionMode::None` that cleans up after itself. Each mode is described in Learn's words; Learn doesn't say at which transaction level a default (`AutoRollback`) test runs the code, and it isn't measured.
- **`al-to-xpp-porting`**: a row for Business Central journal posting, pointing at `xpp-journal-posting`.
- **`xpp-data-entities`**: an OData action needs an Invoke grant on its method, or a non-admin caller gets 403 "User is not authorized to invoke method …"; a bound action runs in the caller's default company and must `changecompany(this.DataAreaId)`; collection actions; `$select` is ignored on an action's answer; `gt`/`ge` on a string field is 400, so keyset paging by a string key goes through a collection action; a query string over 2,048 bytes is a 404 with an empty body (IIS `maxQueryString`), so a long read goes as a `GET` inside a multipart `$batch`.
- **`xpp-security`**: Invoke grants for entity actions. **`fno-contract-tests`**: adapter rows for action grants, string comparisons, keyset paging and URL length.
- `fno-ude`, `fno-contract-tests`, the plugin README and the repo README describe the new checks and the version. Examples in the reworked skills use generic names (`MyPostingService`, `MyEntity`).

### Fixed

- **`ude-provision.ps1`'s lanes-file check now works like `fno-service-account.py`'s.** It refuses a lanes file that git tracks, with that reason (before, it said the file wasn't ignored). When git can't read the repository (dubious ownership, a broken `.git`), it names git's own reason instead of saying the file isn't ignored. It takes the file's name literally: git read `ude-lanes[1].json` as a pattern, and so did PowerShell 7 on Linux and macOS, which expands wildcards in a native command's unquoted arguments. 4 tests.

## 0.3.0 — 2026-12-11

The build, deploy, sync, SysTest, OData and UI loops, run on a real unified developer environment (UDE): 10.0.49, Finance template, no demo data, provisioned without test modules, driven over SSH from a Linux agent box. Two modules (a product and its SysTest module) were built on a 10.0.46 build VM. The figures below were measured there.

### Added

- **`scripts/ude-deploy.ps1`: deploy to a UDE without Visual Studio.** On the build VM it packages built modules with the tools in PackagesLocalDirectory\bin (`New-XppRuntimePackage`, `CreateMetadataPackage`, `ModelUtil -convertToUnifiedPackage`) and deploys with the .NET Framework build of pac, signed in as the VM's managed identity (an application user with System Administrator in the lane's environment) or a pac profile. `-Mode Erp` (default) deploys code only, one `--package-type erp` deploy per module: **96–112 s a module** in six runs, then the AOS restarts. A changed build arrives: a test method added to the test module passed on the UDE right after its deploy, about **2 min 45 s from the change** as the sum of three measured steps (build 23 s, package and deploy 132 s, test 10 s). `-Mode Unified` deploys the unified package through Package Deployer with a full database sync: **24.6 min**, one run. Since agents run it unattended:
  - a deploy counts only when pac exits 0 and prints its success line;
  - every pac call has a time limit (`-TimeoutMinutes`), after which pac's process tree is killed;
  - it waits and retries while the environment is busy, in both forms pac reports that;
  - an Erp failure names the modules already deployed;
  - the managed identity's pac profile is the lane's own (`ude-deploy-mi-<lane>`), no other profile is deleted, and a name over pac's 30 characters stops the run before pac is called;
  - `-PackageOnly` records the packaged modules, and `-DeployOnly` refuses any other;
  - it refuses to empty a folder it didn't make.

  22 tests run it against stand-ins. The time limit and a deploy also ran on the build VM, with Windows PowerShell 5.1 and the real pac. erp's busy answer was seen there too, in a form the first check missed; the retry that now matches it is covered by a stand-in test only.
- **`scripts/fno-service-account.py`**: gives an Entra app an F&O service account with only the roles you name, maps it in *Microsoft Entra applications*, and calls F&O once as the app. Idempotent, and it prints neither the app's ID nor its secret. It leaves an existing user that isn't mapped to the app alone unless `--replace-roles` is passed, and never changes a user holding System administrator or the caller's own. It created the user on the UDE in 14.0 s, in a version without those stops (the new-user path is unchanged); as the app, POST, PATCH, DELETE, a cross-company read and a custom service worked on the role's objects, and a standard entity outside it was 403. The committed version then ran on that user, already mapped, and changed nothing. 12 tests.
- `fno-ude` section 4 rewritten from the run: the commands, timings, one-time setup (pac, the managed identity and its application user), what the deploy script checks, what the managed identity can reach, how lanes share the build VM (PackagesLocalDirectory, pac profiles) and five traps. `xpp-feedback-loops` has a UDE table and the inner loop there (about 2 min 45 s for a code change, the sum of three measured steps; about 25 minutes when a table, view, entity, menu item, form or security object changes).
- `fno-ude`: what a dedicated UI-test account would need (a licence-free Entra user holding only the roles under test, a Conditional Access policy limiting it to the F&O app, one MFA sign-in with Playwright's `--save-storage`, the saved state, traces and HAR files kept private).

### Measured on the UDE

- **SysTest:** the in-AOS runner works unchanged: 14 tests in 69.5 s on the first run after the first deploy; 18 tests in 23.4 s, 18.3 s and 16.5 s, and in 21 s right after a code-only deploy. The test module needed no test modules in the environment: it uses only the `SysTest*` classes of Application Foundation.
- **OData and custom services** accept the Azure CLI user's token and an app's client-credentials token: a GET 0.40–0.53 s warm, a DELETE 0.36–0.93 s; the first call to the new entity 54.3 s after the first deploy and 28.4 s after a code-only deploy; a custom service 0.35 s.
- **The web client needs an interactive sign-in.** It redirects a request that carries a valid bearer token to Entra's sign-in page, where the dev VM accepted the header. UI checks stay on the dev VM (`xpp-ui-test`).
- **A 10.0.46 build deploys to and runs on 10.0.49.**

### Fixed

- **Package Deployer needs a platform version in the package.** `CreateMetadataPackage` leaves `PlatformVersion` empty, and the deploy failed with "General Failure" ("Value cannot be null. Parameter name: v1"). `ude-deploy.ps1` writes it.
- **Module sync doesn't work with pac 2.17.1.** `--db-sync Module --modules TAG` failed twice, pac exiting 1 with DBSync `FailedDependency` after 173 s: pac wraps the list in JSON, Microsoft's sync tool gets `-module "{Modules:[TAG]}"`, and its logger throws `FormatException` on the braces. `fno-ude` and `xpp-db-sync` say to deploy code only or with a full sync.
- **A bare `pac package db-sync` is a full sync** of the environment (24.8 min, run once by accident, no prompt). The docs say to pass `--db-sync` every time. `--db-sync Full`, the explicit form, wasn't run.
- `--package-type erp` takes a module zip, not the unified package's `TemplatePackage.dll` ("End of Central Directory record could not be found").
- Status lines in `xpp-run-tests`, `xpp-db-sync`, `xpp-ui-test`, `fno-contract-tests`, `xpp-custom-services`, `xpp-review` and `al-to-xpp-porting` no longer say UDE is pending.

## 0.2.1 — 2026-12-10

Corrections from a second measurement on the same 10.0.46 dev VM (paging over a standard entity, `/$count`, and a non-admin integration user: an Entra app mapped to a user holding only an integration role). Each is marked as measured on 10.0.46.

### Fixed

- **`nextLink` is safe, with a condition** (`fno-contract-tests`, `xpp-data-entities`). 0.2.0 said following `@odata.nextLink` lost a row. That happens only when `Prefer: odata.maxpagesize` isn't sent again on each page. Server-driven paging with no `Prefer` returned every row (44,147 rows in pages of 10,000, `nextLink` with `$skip`/`$top`), and so did `Prefer` on every page. Explicit `$orderby` + `$top` + `$skip` stays as the conservative option.
- **`/$count` works** (`fno-contract-tests`, `xpp-data-entities`): 200 with a bare number (after a UTF-8 byte-order mark), also with a wildcard filter. The 400 in 0.2.0 came from a `startswith` in the filter.
- **`SysEntryPointAttribute` removed** (`xpp-custom-services`, `xpp-security`): `xppc` on 10.0.46 reports it obsolete. The privilege's Invoke grant on the service operation authorizes the call, measured as a non-admin user, with no table grants. `xpp-custom-services` also says to check the caller's role in a company before `changecompany`.
- **RecId foreign-key examples** in the data-modeling house rule and `xpp-conventions-tables` name `DirPartyRecId` and `HcmWorkerRecId` instead of Asset Management EDTs.
- **`ude-provision.ps1` waits 300 minutes by default** (was 180). The first real create took 2 hours 58 minutes, one minute inside the old default.
- **The lanes file records the finance and operations URL** as `fnoUrl` (`-Tool Api`, from `finOpsMetadata`). `url` is the Dataverse URL (`crm.dynamics.com`), which `pac auth` takes but OData, custom services and the web client don't. `fno-ude` says which one each lane step uses.

### Added

- **A role scoped to some legal entities empties cross-company reads** (`xpp-security`, `xpp-data-entities`, `fno-contract-tests`): every `cross-company=true` collection read returned no rows, even for a company in scope; GET by key, bound actions and reads without `cross-company` still worked. An integration's role must cover every company it serves. A scope also applies only after a batch job runs, and removing it queues nothing.
- `xpp-security` section 6: what ran as a non-admin integration user (OData, a bound action, a custom service; a standard entity outside the role is 403).
- **First real UDE create** (`fno-ude`, 2026-12-10): `-Tool Api` from PowerShell 7 on Linux created a `D365_FinOps_Finance` UDE. Microsoft accepted it at once, and it was `Succeeded` with finance and operations apps after 2 hours 58 minutes, with the domain it asked for. Its OData and custom services answered. The tenant's finance and operations capacity rows read 0 entitled with nothing in use, and Microsoft still accepted the create; the script's own check needed `-AvailableOperationsDbGB` to let Microsoft decide. Provisioning with pac and `-Tool PowerShell` stays pending. Deleted sandboxes show under the admin API's `deletedEnvironments`, recoverable for 7 days per Learn.

## 0.2.0 — 2026-12-10

Phase 0 of building a product as its own F&O model, with the same API its Business Central app exposes.

### Decisions (2026-12-10)

- **Own objects only.** TAG builds its own tables and never uses Microsoft's Asset Management (`EntAsset*`). The lint enforces it (XPP019), and `reference/asset-management.md` is kept as legacy.
- **Same API contract as Business Central.** F&O exposes the entity sets, field names and action names Mobi already calls in BC; BC's SOAP operations become F&O custom services with the same JSON. One contract test suite runs against BC, then F&O.
- **UDE, one environment per agent lane.** We develop on UDE, not on LCS cloud-hosted VMs. Microsoft hasn't shut LCS down: new LCS projects have been frozen since 2026-02-16, existing projects keep working, and a self-service move to the Power Platform admin center is in public preview ([LCS project creation freeze](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/lifecycle-services/lcs-project-creation-freeze)). Each lane gets its own unified developer environment in Power Platform; a Windows VM stays the build box.
- **Module name = model name** for new models.

### Added

- **Skills, each with a references section of Microsoft Learn pages:**
  - `xpp-data-entities`: entity properties, keys, company scope, computed vs virtual fields, OData actions (`SysODataActionAttribute`), query options and throttling, change tracking, data events, entity privileges;
  - `xpp-custom-services`: data contracts with wire names, service classes and groups, JSON and SOAP endpoints, Microsoft Entra authentication, porting BC SOAP operations;
  - `xpp-security`: privileges, duties and roles from menu items, entities and service operations, licensing, table permission framework, BC permission sets;
  - `xpp-number-sequences`: data types, module classes, scopes, form handler, continuous vs noncontinuous, BC No. Series;
  - `xpp-batch-jobs`: SysOperation controller/service/contract, retries (`BatchRetryable`), idempotency, contract versioning, parallel patterns, BC job queue;
  - `xpp-business-events`: event and contract classes, send-on-commit, catalog and endpoints, data events, replacing BC webhooks;
  - `xpp-workflow`: category, query, document class, type, approval, submit, work items from outside the client, BC approvals;
  - `xpp-labels`: label IDs, label files, languages, the metadata labels endpoint, BC captions;
  - `al-to-xpp-porting`: a BC-to-F&O map object by object, contract first;
  - `xpp-review`: a review over 8 domains with lint and xppbp output as evidence, findings in BCQuality's report schema;
  - `fno-contract-tests`: a generic API contract suite, one adapter per target (BC, F&O);
  - `fno-ude` (`/fno-ude`): layout, capacity check, one-time provisioning, per-lane accounts, `pac auth` profiles and Visual Studio metadata configurations.
- **`scripts/ude-provision.ps1`:** for a Power Platform admin, once. pac CLI, the PowerShell admin module (Windows PowerShell 5.1), or `-Tool Api`: the REST APIs with the Azure CLI's sign-in, which needs no pac sign-in and runs in PowerShell 7 on Linux too. Dry run by default, `-Apply` to create. No default template: the dry run lists the `D365_FinOps_*` templates the tenant offers and stops if `-Template` isn't one of them. Checks capacity (1 GB operations and 1 GB Dataverse database per environment; `-Tool Api` reads it from the Power Platform API, the other tools take the numbers the admin reads in the admin center) and every environment in the tenant by name and domain: it reuses a lane's environment without asking only if it's a Sandbox with the expected domain and finance and operations apps that its lanes file recorded for that lane (no listing shows whether developer tools are on), and stops on a half-made one, so a rerun after a timeout never creates a second environment (`-ReuseExisting` overrides, per lane). Waits up to `-WaitMinutes` (default 180) per create (`--max-async-wait-time`, or `-TimeoutInMinutes` with the module), asks for the domain with both tools and checks it afterwards (a URL it can't read is reported as unknown, not as a suffix), treats the module's returned error and timeout objects as failures, keeps pac's stderr out of PowerShell's error stream, assigns each lane's developer, and merges the lanes into `%LOCALAPPDATA%\fno-ude\ude-lanes.json`, refusing a path inside a git work tree unless it's ignored. `tests/test_ude_provision.py` runs it against a stand-in `pac`, a stand-in module shaped like module 2.0.220's output, and a fake `az` with a local HTTP server for `-Tool Api`, under PowerShell 7; not under Windows PowerShell 5.1. `-Tool Api` fetches a token again after 30 minutes or a 401, keeps polling through failed polls, and writes the lanes file (exit 2) even when the final re-read fails, so a create that outlasts a token is still recorded.
- **First run against a real tenant (2026-12-10), `-Tool Api`, dry run:** it read the templates, the environments and the capacity, then stopped at the capacity check because the Operations database had nothing available. Nothing was created, and no create has run yet with any tool. From that run: the tenant capacity call and its fields, templates grouped by environment type with a `disabledReason`, `finOpsMetadata` on environments with finance and operations apps, and finance and operations capacity rows that can read 0 entitled even with finance and operations sandboxes in the tenant (`fno-ude` section 1). The PowerShell path now passes `-Currency` to the module, and both template paths send `DemoDataEnabled=false` explicitly.
- **Lint XPP000 and XPP019–XPP021** with repository settings in `.fno-xpp.json` (`scripts/fno_config.py`; plain JSON, found up to the repository root, a `.git` folder or file):
  - XPP000 (warning): the settings file can't be read or has a wrong value;
  - XPP019 (error): a name starting with a denied prefix (default `EntAsset`), ignoring case; comments and plain string literals don't count; label IDs and names passed to `tableName2Id`, `className2Id` or `new MenuFunction` do; `@"..."` strings are read as verbatim; files in Microsoft packages aren't flagged;
  - XPP020 (error): a public data entity whose `PublicEntityName` or `PublicCollectionName` isn't in the contract, or isn't the pair the contract gives; a warning when the contract can't be read;
  - XPP021 (warning): an OData action (`[SysODataAction]` or `[SysODataActionAttribute]`) that the contract doesn't give this entity;
  - the contract is JSON (`reference/api-contract.example.json`) or a saved OData `$metadata`; `FNO_XPP_DENY_PREFIXES` and `FNO_XPP_CONTRACT` override the file.
- **`reference/xpp-systest-runner.md`:** a dev-only JSON service that runs SysTest classes inside the AOS and returns a row per test method (`xpp-run-tests`), with the module references it was verified with. A failure that never gets an `endTest` comes back as a failed row (added after the verified run, not yet compiled), and `xpp-run-tests` reports a class with no rows as not run.
- **Review content:** 30 `microsoft/` articles in `content/xppquality/` covering all 27 `BPCheck*` rules of the Customization Analysis Report and all 21 AppChecker rules, paraphrased with sources; 3 new domains (error-handling, batch, code-quality); BCQuality's findings-report schema (MIT) in `content/xppquality/schemas/`. All 38 articles pass BCQuality's frontmatter validator.

### Changed

- Examples in the conventions skills and `reference/xpp-core.md` use `CustTable` instead of Asset Management objects. The Asset Management sections of `reference/` are marked legacy.
- `xpp-feedback-loops` and `fno-vm-setup` point to `fno-ude` for environments.
- **Loops verified on a 10.0.46 dev VM** (2026-12-10), with timings in the skills: build of one module with labelc and xppc (`xpp-build`: 12.5 s warm, about 109 s for the first build of the day), partial sync with SyncEngine and Windows integrated security (`xpp-db-sync`: 40–69 s; drop 9.8 s), AOS recycle (`xpp-build`: 12 s, OData `$metadata` 128 s more), SysTest inside the AOS (`xpp-run-tests`: 3–4 s for 8 tests), xppbp on the whole module (9.9 s warm), a Playwright form check signed in with a bearer token (`xpp-ui-test`: 12–14 s, no password or MFA), OData (70–110 ms a call) and a custom service (0.45–1 s). The inner loop after a change takes about 3 minutes. `fno-vm-setup` gains working in your own module through a junction, and VM start/stop times.
- **`SysTestConsole.17.0.exe` doesn't run on that VM** (a missing `System.ValueTuple`, a config pointing at another machine, then a `0xC0000409` crash in `ucrtbase.dll`); `xpp-run-tests` now runs tests inside the AOS.
- **F&O OData measured against a Business Central client** (10.0.46, about 100 calls), in `xpp-data-entities` section 9 and the `fno-contract-tests` adapter table, marked as measured: the key is `(dataAreaId, id)`; other companies need `cross-company=true` and fail silently without it; `$apply`, a client `$skiptoken` and writes outside a changeset answer 200 or 204 and do nothing; following `nextLink` lost a row (page with `$orderby`, `$top` and `$skip` instead); no JSON `$batch`, changesets all or nothing; no filter functions (wildcard `eq` instead); PUT fails on read-only fields; PATCH answers 204 with no body; strings are cut silently; no media streams; standard entities own some names; enum literals in filters; blank dates as 1900-01-01 at noon; the error shape. `xpp-custom-services`: the request body, routing by external name, and custom services ignoring the URL's company.
- Tests: 141 (from 85); the 18 for `ude-provision.ps1` need PowerShell and are skipped without it.

### Still "verified: pending"

The same loops on UDE (build and deploy through Visual Studio or `pac package`, sync, SysTest after deploying the test module), and the Playwright MCP route. In `xpp-ui-test`, the bearer token now goes only to the environment's origin; the verified run sent it on every request, and the origin-only form isn't run yet. The in-AOS runner, Playwright with a bearer token and OData need only the environment URL and a token, so they should carry over to UDE.

### Not on Microsoft Learn (said so in the skills)

- The SysOperation class and method names (`SysOperationServiceController`, `SysOperationServiceBase`, execution modes): only the archived AX 2012 pages describe them. Confirm them with the MCP before writing code.
- Registering a `NumberSeqApplicationModule` subclass so its references appear without a job; form workflow properties and the submit button's enabling method.
- The label file format and the label editor, and the replacement for the LCS translation service.
- The JSON body and error shape of a custom service call (now measured on 10.0.46, `xpp-custom-services`), and authentication for a business event's HTTPS endpoint.
- Learn contradicts itself on whether OData reads default to the user's company or all companies. Measured on 10.0.46: the user's default company only, unless `cross-company=true`; the skills say to pass the company explicitly.
- Most of F&O's OData behaviour in `xpp-data-entities` section 9 (silent no-ops, PUT and PATCH, truncation, dates, error shape): measured, not documented.
- Learn contradicts itself on retry counts for runtime batch tasks (unsupported and reset to 0, then shown in code); `xpp-batch-jobs` marks it unverified.
- How to write the `SysSetupConfigAttribute` version argument (Learn describes it but shows no example).
- What *Is Disabled* means in `pac admin list-app-templates`, and the fields of `pac admin list --json`; the provisioning script reads them defensively.
- Whether an environment has developer tools on: neither `pac admin list` nor `Get-AdminPowerAppEnvironment` documents it, so the script reuses an environment without asking only when its own lanes file recorded it.
- What `New-AdminPowerAppEnvironment` returns on an error or a timeout, and where its objects keep the URL: read from the module's source (2.0.220).
- How X++ `@"..."` strings treat backslashes: Learn says only that `@` lets a string span lines. The lint reads them as verbatim (no escapes, `""` for a quote), the way paths like `@"C:\temp\"` are written.
- The `MicrosoftDocs/dynamics-365-unified-operations-public` repository returned 404 on 2026-12-10, so pages were read live on Learn and paraphrased, not vendored.

## 0.1.0 — 2026-10-29

First release: the `business-central-al` setup mapped to Dynamics 365 Finance and Operations (X++). Plan: `docs/superpowers/plans/2026-10-29-fno-xpp-plugin.md`.

### Decisions (2026-11-02)

- **Labels:** label IDs everywhere, enums included. TAG's January "literal text" rule is retired: raw label IDs in dropdowns come from uncompiled labels or a wrong file ID (TAG's is `TAGLabels`). The reference templates now use label IDs.
- **Tests:** they live in the model under test (TAG), which references `TestEssentials`, plus the ATL packages when a test uses ATL.

### What was checked on a real 10.0.46 dev VM

Platform 7.0.7778, d365fo-mcp-server 1.21.0.

- **Read-only MCP tools:** `search`, `get_object_info`, `find_references`, `extension_info`, `labels` and `get_knowledge` answer in 1.6–2.6 s.
  - With `bridge.xrefDbName: DYNAMICSXREFDB`, `find_references` returns exact code-plus-metadata counts: 4,503 references to `EntAssetObjectTable`, against 15 from the name scan without it.
- **Best practice:** `xppbp.exe` called directly checks a table, form, class or table extension in about 4 s each (23 s cold). Before/after snapshots of the model folder were identical.
- **Hooks on Windows:** both hooks run through the node launcher. The unit tests pass on Linux (Python 3.12) and Windows (Python 3.13).
- **Lint:**
  - on the TAG model's 454 objects: 1 error (a committed `<Name>` that differs from its file name) and 7 warnings (objects not registered in the `.rnrproj`), all real;
  - on 5,564 standard objects: nothing except "this is a Microsoft package".

### Not yet run (skills say "verified: pending")

Build, database sync, SysTest and the Playwright UI loop. The commands come from the tools' sources and from d365fo.tools `-OutputCommandOnly`.

### Contents

- **MCP** (`.mcp.json`):
  - `d365fo` (d365fo-mcp-server) and `playwright` (`@playwright/mcp`);
  - both start through `scripts/mcp-launch.mjs`, because `npx` and npm `.cmd` shims can't be exec'd on Windows.
- **Hooks:** `SessionStart` (model, module vs model name, layer, references, prefix, projects, live-PLD checkout, VM or not) and a `PostToolUse` XML lint with 18 checks (XPP001–XPP018).
  - Both run in exec form through `scripts/run-python.mjs`, which finds `py -3`, `python` or `python3`. F&O VMs have no `python3.exe`.
- **Lint data:** `scripts/xpp_xml_facts.json`, from a survey of 143,603 standard XML files and the compiler's reserved words. The reserved-word list comes from d365fo-mcp-server (MIT License, Copyright (c) 2026 dynamics365ninja), which captured it from xppc 7.0.7996.33.
  - Which properties take `true`/`false` (30) and which take `Yes`/`No` (137).
  - The 37 form control types and 62 form patterns with their versions, and the root namespace per object type.
- **Skills:**
  - conventions: `xpp-conventions` (path-scoped) plus `xpp-conventions-tables`, `-forms`, `-enums` and `-classes`;
  - loops: `xpp-feedback-loops`, `xpp-build`, `xpp-db-sync`, `xpp-run-tests`, `xpp-write-test` (SysTest plus ATL), `xpp-ui-test` (Playwright MCP);
  - setup: `fno-init`, `fno-vm-setup`.
- **Agent:** `fno-explorer`, read-only, with an allowlist of the MCP's read tools.
- **Script:** `scripts/xpp-bp-check.ps1`, which runs xppbp with the module and model names from the Descriptor. A target xppbp didn't evaluate exits 2 ("NOT CHECKED"), never "clean".
- **Reference:** the 8 TAG Cursor rules (January 2026) ported to `reference/`, plus `reference/d365fo-mcp.md`.
- **Tests:** 85 stdlib `unittest` tests for the hooks and the launcher.
- **Review content, draft** (`content/xppquality/`):
  - BCQuality's layout and article format, with `fno-version` in place of `bc-version`;
  - five domains (extensibility, performance, security, data-modeling, ui) with 8 seed articles that pass BCQuality's validator;
  - `SOURCES.md` lists the exact files to vendor next, with pinned commits and licences: 153 Learn pages (CC BY 4.0 text, MIT code) and AppChecker's 21 X++ rules (MIT).

  The security seed comes from a real finding: xppbp reports `BPErrorMenuItemNotCoveredByPrivilege` on a menu item of a custom model that defines no privileges.

### Corrections to the January 2026 Cursor rules (checked 2026-10-29)

- **Booleans:** "Use lowercase true/false, never Yes/No" holds for about 30 properties only. Most take `Yes`/`No`.
- **Reserved words:** `table`, `field`, `insert`, `update` and `delete` are not reserved. `count`, `index`, `select`, `next`, `order`, `group` and `sum` are (the compiler's list).
- **Patterns:** there are no `DetailsFormMaster`/`DetailsFormTransaction` patterns; the real ones are `DetailsMaster`/`DetailsTransaction` 1.4.
- **Commands:** standard forms use the `Save` and `CloseForm` commands.
- **Enums:** labels written as literal text conflict with `BPErrorLabelIsText`. Left as an open question for the repo owner.
- **Unchecked:** `query.topRows()` (a kernel class the index doesn't cover).
- **Templates:** a data-source template that puts `<Methods>` inside `<AxFormDataSource>` contradicts the forms rule; it is flagged in place.

### d365fo-mcp-server 1.21.0 quirks found (in `reference/d365fo-mcp.md`)

- **Module vs model name:** `run_bp_check` and `build_d365fo_project` pass one name as both. For a model whose name differs from its module, BP check reports `ModuleNotFound`, or "clean" without evaluating anything.
- **Label compile:** `run_bp_check` runs `labelc` first, which writes `Resources\*.dll` when label sources are newer.
- **SysTest runner:** `run_systest_class` looks for `SysTestConsole.exe`; 10.0.46 ships `SysTestConsole.17.0.exe`.
- **Same-named objects:** `extension_info` (mode `coc`) mixes up a table and a form with the same name.
