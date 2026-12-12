---
name: xpp-conventions-tables
description: X++ rules for tables, table extensions and EDTs in F&O metadata XML (relations, delete actions, RecId EDTs for lookups, AutoLookup, indexes, best-practice findings). Loads automatically when working on AxTable, AxTableExtension, AxEdt or AxEdtExtension files.
user-invocable: false
paths:
  - "**/AxTable/*.xml"
  - "**/AxTableExtension/*.xml"
  - "**/AxEdt/*.xml"
  - "**/AxEdtExtension/*.xml"
---

# Tables, table extensions and EDTs

Full rules and XML: `${CLAUDE_PLUGIN_ROOT}/reference/xpp-tables.md`; templates in `${CLAUDE_PLUGIN_ROOT}/reference/xpp-templates.md`. Core rules: the `xpp-conventions` skill.

- **Look up the standard table first:** `get_object_info` (`objectType: "table"`) for fields, indexes and relations. `extension_info` (mode `table-merge`) shows what other models already add to it.
- **Delete actions, once:** a `DeleteAction` on the parent with both `<Name>` and `<Table>` (lint XPP011), and no `OnDelete` on the child's relation. Never both.
- **Foreign keys use a specific RecId EDT** (`<Prefix><Table>RecId`, `Extends` `RefRecId`, `ReferenceTable`, `FormHelp`), not bare `RefRecId`; otherwise the form shows a number with no lookup. The referenced table needs an `AutoLookup` field group (code plus description). Standard tables have their own, such as `DirPartyRecId` (parties) and `HcmWorkerRecId` (workers) (confirm with `search`).
- **Optional modules:** an EDT or table is usable only when its package is in the Descriptor's `ModuleReferences`. Fall back to `RefRecId` only for modules that aren't referenced.
- **Indexes:** `PrimaryIndex` must be unique (lint XPP011); an alternate key makes an index unique, and `ReplacementKey` should point at it.
- **EDTs:** root `<AxEdt xmlns="" i:type="AxEdtString|AxEdtInt64|AxEdtEnum|...">` (lint XPP005).
- **One root string EDT per length.** A string EDT that extends another takes the root's length; its own `StringSize` is ignored. Observed on a 10.0.46 dev environment: code EDTs of 10, 30, 40, 50 and 100 characters, all extending a 20-character `MyCode`, were 20 characters in SQL and in X++, and a 40-character value came back cut at 20, with no error. Give each length its own root (`MyCode10`, `MyCode30`, … each with no `Extends`), and check the column length after the sync (`xpp-db-sync`). Learn says the same of EDT extensions: their string size can change only when the EDT doesn't extend another. [EDT extension: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/modify-edt]
- **Table extensions:** named `<BaseTable>.<Model>`; every added field starts with the prefix (XPP013); add to `FieldGroups` rather than reordering the base.
- **Best practice** (xppbp on a product table, 2026-10-29): every field typed by an EDT (`BPErrorTableFieldNotDefinedUsingType`), label IDs for `Label`/`HelpText` (`BPErrorLabelIsText`), `TitleField1`, `DeveloperDocumentation`, and `ReplacementKey` when an alternate key exists.
- **Schema changes need a database sync** (`xpp-db-sync`). Sync only adds: dropping, renaming or retyping a field with data needs the user to name it.
