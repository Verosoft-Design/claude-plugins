---
name: xpp-conventions
description: Dynamics 365 Finance and Operations X++ metadata conventions (model boundaries, naming and prefix, extensions, .rnrproj registration, XML editing rules, property value styles, reserved words), the lint codes, and the lint settings in `.fno-xpp.json` (the deny-list that stops anyone from using Microsoft's EntAsset or other objects, the API contract, the prefix of entity names, tables that must stay set-based), with the full reference docs. Loads automatically when working on AOT XML (Ax* folders), Descriptor files and .rnrproj projects.
user-invocable: false
paths:
  - "**/Ax*/*.xml"
  - "**/Descriptor/*.xml"
  - "**/*.rnrproj"
---

# X++ conventions

**The repository's own conventions win.** Read its `CLAUDE.md` or `AGENTS.md` first (`/fno-init` writes one). Then sample 2–3 neighbouring objects in the same `Ax*` folder before creating or renaming anything: prefix, naming, labels, property style. The rules below come from TAG's Cursor rules (January 2026), corrected against F&O 10.0.46 on 2026-10-29. They apply where the repo has nothing more specific.

Folder-specific rules load on their own: `xpp-conventions-tables` (AxTable, AxTableExtension, AxEdt), `xpp-conventions-forms` (AxForm, AxFormExtension, AxTile, AxMenu, AxMenuExtension, AxMenuItemDisplay), `xpp-conventions-enums` (AxEnum) and `xpp-conventions-classes` (AxClass).

## Must-haves

- **Your model only.** Edit files under `<Package>/<Model name>/` of this repo's model. Never touch a Microsoft package (lint XPP015) or another model; extend instead: table/form/enum extensions, Chain of Command (`[ExtensionOf]`, class name ends in `_Extension`), event handlers. No overlayering.
- **Look up, don't guess.** Every standard table, field, method, EDT, enum value, label and form control you reference must come from the d365fo MCP (`search`, `get_object_info`, `find_references`, `extension_info`, `labels`) or the `fno-explorer` agent, with the path it was found at. Kernel classes (`Query`, `DictTable`, `FormRun`) aren't indexed; compile to confirm those.
- **Prefer the MCP's writers** on the VM: `d365fo_file` (create, modify), `generate_object`, and `labels` (create). They write through Microsoft's metadata API, register the object in the `.rnrproj` and refresh the index. Ask `get_knowledge` (kind `op-spec`) for each operation's contract. Hand-edit XML when the MCP isn't reachable, then call `update_symbol_index` with the paths.
- **Names:** every new object and every field added to a standard table starts with the model prefix (the session context shows it; TAG uses `TAG`) (XPP013). Extensions are named `<Base>.<Model or suffix>`, e.g. `CustTable.<Model>`. `<Name>` equals the file name (XPP004).
- **Register** every new object in the package's `.rnrproj`: `<Content Include="AxTable\TAGFoo">` with `SubType`, `Name` and `Link`, like its neighbours (XPP012).
- **XML:** well-formed (XPP001); **keep the property order**, because files that F&O writes always have an element's properties in one order, and one that comes too late can be dropped with no error in the build or at run time (XPP022; observed on 10.0.46); minimal diffs, no reformatting; X++ inside `<![CDATA[ ... ]]>` (XPP002); the root element and namespace standard XML uses for that folder (XPP003, XPP005).
- **Property values:** most properties take `Yes`/`No` (`AllowEdit`, `Mandatory`, `InsertIfEmpty`…); about 30 take lowercase `true`/`false` (`IsExtensible`, `AllowBlank`, `Nullable`…). Copy a standard object, and trust the lint (XPP006).
- **Labels:** user-visible text should be a label ID (`@TAGLabels:MyLabel`). xppbp reports literal text as `BPErrorLabelIsText`. Create labels with `labels` (action `create`, `createIfMissing: true`). TAG's January rule used literal text for enum values; see `xpp-conventions-enums` before changing an existing enum.
- **X++:** don't use reserved words as names (`count`, `index`, `select`, `next`, `order`, `group`, `sum`…; `table`, `field`, `insert`, `update`, `delete` are allowed) (XPP017). In selects, `order by` comes before `where` (XPP018). Respect `DataAreaId`, and never hardcode URLs, tenants or secrets.
- **Done means built:** after editing, build, sync if the schema changed, and test on the VM (`xpp-feedback-loops`). The lint and a BP check are not a compile.

## Stop and ask

- You can't confirm a base object's exact name or kind (`CustTable` is both a table and a form).
- The target is in another model, or a Microsoft package.
- A build or sync would compile someone else's uncommitted changes (the session context says when the checkout is the live model in PackagesLocalDirectory).
- A schema change would drop, rename or retype a field that holds data.
- A complex form layout. Use `generate_object` with a pattern, or Visual Studio's designer.

## Lint codes (xpp-xml-lint hook)

Runs after every Edit/Write on AOT XML, a Descriptor or a `.rnrproj`. CLI: `python scripts/xpp-xml-lint.py <files>`. `FNO_XPP_LINT=0` disables it; `FNO_XPP_PREFIX` sets the prefix.

Repository settings live in `.fno-xpp.json` (the nearest one walking up from the edited file, stopping at the repository root). **Nothing is denied and no contract is checked until the file says so:**

| Setting | Value | Effect |
| --- | --- | --- |
| `denyMicrosoftMaintenance` | `true` | no Microsoft maintenance (Asset Management) objects: names starting with `EntAsset` in code and metadata, and a Descriptor that references the `EnterpriseAssetManagementAppSuite` module (XPP019) |
| `denyPrefixes` | a list, such as `["Contoso"]` | the same check for other prefixes, ignoring case like X++ names: keep them distinctive |
| `contract` | a path or a list of paths, relative to the file: a JSON contract like `${CLAUDE_PLUGIN_ROOT}/reference/api-contract.example.json`, or a saved OData `$metadata` | public entity names (XPP020) and OData actions (XPP021) must match it; several files are read as one contract, and may not give one entity different set names. `[]` records that there is none |
| `setBasedTables` | a list, such as `["MyStockEntry"]` | the tables your code writes in bulk: an Inserted or Updated data event handler on one of them is reported (XPP025) |
| `contractPrefix` | such as `"cto"` | the model publishes the contract's `widget` as `ctoWidget` and `widgets` as `ctoWidgets`; action names stay as they are. Every contract file holds the names **without** it, also the file with what only F&O has (`reference/api-contract.fno-only.example.json`). Without `contract` it does nothing, and the lint says so |

`FNO_XPP_DENY_MICROSOFT_MAINTENANCE`, `FNO_XPP_DENY_PREFIXES` and `FNO_XPP_CONTRACT` override the file. The file is plain JSON, without comments; a key that starts with `_` or `$` (`"_comment"`, `"$schema"`) is skipped.

| Code | Severity | Means |
| --- | --- | --- |
| XPP000 | warning | `.fno-xpp.json` can't be read, has a wrong value, a setting the lint doesn't know (often a typo), or `contractPrefix` without `contract`; defaults apply until it's fixed |
| XPP001 | error | XML not well-formed |
| XPP002 | error | `<![CDATA` without `[` ("Metadata element is not readable") |
| XPP003 | error | root element doesn't match the Ax* folder |
| XPP004 | error | `<Name>` differs from the file name |
| XPP005 | error | AxEdt not `xmlns=""` with `i:type`; AxForm not the V6 namespace |
| XPP006 | error | `true`/`false` on a Yes/No property, or the reverse |
| XPP007 | error | form control type that doesn't exist (`AxFormIntControl` → `AxFormIntegerControl`) |
| XPP008 | error | command `SaveAndClose` / `SystemDefinedCloseButton` |
| XPP009 | error/warning | form pattern or version that no standard form uses |
| XPP010 | error | `<EnumValue>` instead of `<Value>`; several enum values without `<Value>` |
| XPP011 | error | DeleteAction without `<Table>`; PrimaryIndex allows duplicates |
| XPP012 | warning | object not in the `.rnrproj` |
| XPP013 | warning | missing prefix; extension not `<Base>.<Suffix>` |
| XPP014 | error | `[ExtensionOf]` class not ending in `_Extension` |
| XPP015 | error | file in a Microsoft package |
| XPP016 | warning | CoC wrapper with a default parameter value |
| XPP017 | error | reserved word as a variable or parameter name |
| XPP018 | warning | `order by` after `where` in a select |
| XPP019 | error | only when the project turns it on (`denyMicrosoftMaintenance`, `denyPrefixes`): name starts with a denied prefix, ignoring case, or the Descriptor references a denied module; comments and plain string literals don't count; label IDs and names passed to `tableName2Id`, `className2Id` or `new MenuFunction` do |
| XPP020 | error/warning | public data entity name or collection name not in the API contract (with `contractPrefix`, not published under its prefixed name), or not the pair the contract gives; warning when the contract can't be read, holds neither entities nor actions, or two files contradict each other |
| XPP021 | warning | OData action (`[SysODataAction]` or `[SysODataActionAttribute]`) that isn't this entity's in the API contract |
| XPP022 | error | a property after one it comes before in F&O's own files: it can be dropped without an error. Checked for 115 element types; the rest are left alone, and so is a late element with nothing in it |
| XPP023 | error | a form method anywhere but in the four places below `<SourceCode>` that standard forms use, so it never runs (a field's methods go beside its `<DataField>`; the message lists all four) |
| XPP024 | warning | `select pessimisticLock` on a table with a `CacheLookup`, without `disableCache(true)` on the buffer before it: the cache can answer, and nothing is locked (`xpp-conventions-classes`, Transactions). It can't see `selectForUpdate`, a `Query` or SysDa. When the select isn't on a unique key, the text calls it a precaution. For a table it can't find on this disk it warns and says so. It is silent about a buffer that isn't declared in the method, the class or the form |
| XPP025 | warning | only for tables in `setBasedTables`: an Inserted or Updated data event handler: with both on a table, every `update_recordset` became a loop (`xpp-batch-jobs` section 6) |

Its data (`scripts/xpp_xml_facts.json`) comes from 143,603 standard XML files on 10.0.46 and the compiler's reserved-word list; the property order comes from about 3,000 files that Microsoft's metadata library on 10.0.46 read back whole, and for three properties of form controls from public form files. On 5,564 standard objects XPP000–XPP021 reported nothing but XPP015; XPP022–XPP025 haven't been run on standard objects, except that public copies of Microsoft's Fleet Management sample and other public models gave one XPP023, in a hand-written test sample, and XPP022 only in three repositories (hand-edited files, by the look of them).

**The model's version has its own check**, because it compares two commits: `python ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-model-version.py --base <ref>` (`xpp-data-entities` section 8).

## Full references (read the one you need)

| Topic | File |
| --- | --- |
| Core rules: principles, layout, naming, what to create, XML rules, hard stops | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-core.md` |
| Tables, relations, delete actions, RecId EDTs, indexes | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-tables.md` |
| Screens users work in: which pattern a record takes, workspaces and count tiles, the module's menu and dashboard, saved views, related-list buttons | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-screens.md` |
| Forms XML: structure, patterns, controls, extensions, workspaces, tiles | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-forms.md` |
| Enums | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-enums.md` |
| X++ patterns: event handlers, CoC, prepopulation, selects, form control access | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-classes.md` |
| XML templates | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-templates.md` |
| Build errors and fixes | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-errors.md` |
| Asset Management tables and joins (legacy: for reading an earlier model) | `${CLAUDE_PLUGIN_ROOT}/reference/asset-management.md` |
| The d365fo MCP: tools, quirks, d365fo.tools equivalents | `${CLAUDE_PLUGIN_ROOT}/reference/d365fo-mcp.md` |
| Dev-only SysTest runner inside the AOS | `${CLAUDE_PLUGIN_ROOT}/reference/xpp-systest-runner.md` |
