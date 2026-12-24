---
name: xpp-conventions-forms
description: X++ rules for forms, form extensions, tiles and menus in F&O metadata XML. Which pattern a record takes (core records on Details Master or Details Transaction, setup tables on simple lists), workspaces with count tiles, filtered lists as menu items, the module's menu and dashboard tiles, saved views, and buttons that open a related list. Also the XML itself (namespaces, required SourceCode elements, patterns and versions that really exist, control types, commands, ReferenceGroupControl lookups, master-detail, form extension parents). Loads automatically when working on AxForm, AxFormExtension, AxTile, AxMenu, AxMenuExtension or AxMenuItemDisplay files; use it too when deciding which screens a feature or a port needs.
user-invocable: false
paths:
  - "**/AxForm/*.xml"
  - "**/AxFormExtension/*.xml"
  - "**/AxTile/*.xml"
  - "**/AxMenu/*.xml"
  - "**/AxMenuExtension/*.xml"
  - "**/AxMenuItemDisplay/*.xml"
---

# Forms, form extensions, tiles and menus

Read `${CLAUDE_PLUGIN_ROOT}/reference/xpp-screens.md` before designing or changing a screen users work in. It has the rule, how to build each part, and Learn's citations. The XML rules are in `${CLAUDE_PLUGIN_ROOT}/reference/xpp-forms.md`, the templates in `${CLAUDE_PLUGIN_ROOT}/reference/xpp-templates.md`, and the core rules in the `xpp-conventions` skill.

## Screens users work in

- **Core records get F&O's full patterns.** A core record has its own list and card in the source, more than about 15 fields, or FastTabs.
  - A master record takes `DetailsMaster`: it opens in grid view on the full list, and a row opens the record's page.
  - A document with lines takes `DetailsTransaction`.
  - The page has every action that has a target, plus filters, saved views and FactBoxes.
  - Records that nest get a tree form (`SimpleListDetails-Tree`).
  - Counts to watch become count tiles on an operational workspace (`WorkspaceOperational`, not the deprecated `TabbedWorkspace`). A count tile is a query, a menu item with that query, a Count tile and a tile button.
  - A fixed filtered list is a menu item with a query on the record's one form.
- **Every new list or workspace goes in the module's menu**, in its section, with setup tables under Setup. A new workspace also gets a dashboard tile (a `NavPaneMenu` extension).
- **Setup tables can stay simple lists:** `SimpleList`, or `SimpleListDetails` for small records without a card. Reuse what F&O offers (Document handling, the dimensions control, saved views) before building your own.
- **Every grid column is a table field.** A column computed in code can't be filtered, sorted or saved in a view.
- **Saved views are always on** (mandatory since 10.0.29):
  - never call `disableSavedViewsOnForm()`;
  - never change the query after `super()` of `run()` or `executeQuery()`;
  - write relative range values in parentheses: `(currentUserId())`, `(Day(0))`.
  - A menu item's query wins over the user's default view.
- **A button that opens a related list:**
  - `MenuFunction.create` (it already runs `init()`: never call `init()` again);
  - ranges set with `RangeStatus::Locked` before `run()`, and nothing on the query after it;
  - a new row takes the single-value ranges in the data source's `OnCreated`, never a `RecId`.
  - Open ranges were lost under a user's default view on 36 of one model's 72 buttons. Check it with `xpp-ui-test`.
- **A form action that an API action also performs** calls the same method. It asks the source's questions before that method writes anything.

## XML

Forms are the most fragile objects to hand-write. Prefer `generate_object` (mode `scaffold:form` or `pattern`) with a pattern from `object_patterns`, or copy a standard form of the same pattern. Hand-edit in small steps and build after each.

- **Root and namespaces:** `<AxForm xmlns:i="…" xmlns="Microsoft.Dynamics.AX.Metadata.V6">` (lint XPP005); inner `Methods`, `DataSources`, `DataControls` and `Members` carry `xmlns=""`. `<SourceCode>` holds all four, even when empty. End with `<Parts />`.
- **Data source methods** go in `<SourceCode><DataSources>`, matching an `<AxFormDataSource>` of the same name in `<DataSources>`. Both must agree. A field's methods (`modified`, `lookup`, `jumpRef`) go in that data source's `<Fields><Field>`, beside its `<DataField>`: in any other element they build and never run (observed on 10.0.46). Lint XPP023 reports a form method anywhere but in the four places standard forms use, the metadata of the data source, field or control included.
- **Property order counts:** files that F&O writes always have the properties in one order. One out of order can be dropped with no error: the form builds and behaves as if you hadn't set it (XPP022; observed on 10.0.46). In `AxFormDataSource`: `Name`, `Table`, `Fields`, `ReferencedDataSources`, `JoinSource`, `LinkType`, the `Allow…` properties, `Index`, `InsertIfEmpty`, `DataSourceLinks`, `DerivedDataSources`; `InsertAtEnd` comes after `AllowEdit` and before `InsertIfEmpty`. In a control, `Controls` comes before `DataSource`. For another element, copy a standard object's order.
- **Patterns:** use only pattern/version pairs that standard forms use:
  - `SimpleList` 1.1, `SimpleListDetails` 1.3, `DetailsMaster` 1.4, `DetailsTransaction` 1.4;
  - `ListPage` UX7 1.0, `Dialog` 1.2, `TableOfContents` 1.1, `WorkspaceOperational` 1.1.
  - Not `DetailsFormMaster`, `DetailsFormBasic` or plain `SimpleDetails` (lint XPP009). When unsure of a name, ask `object_patterns` rather than invent one.
  - In a `FieldsFieldGroups` tab, leave `HeightMode`/`WidthMode` out. `FillText` needs `WidthMode` `SizeToAvailable`.
- **Control types** must exist: `AxFormIntegerControl`, not `AxFormIntControl` (lint XPP007). **Commands:** `New`, `DeleteRecord`, `EditRecord`, `Save`, `CloseForm`, `OK`, `Cancel`, `Refresh`, `DetailsView`; never `SaveAndClose` or `SystemDefinedCloseButton` (XPP008).
- **Never show raw RecIds:** an `AxFormReferenceGroupControl` with `<ReferenceField>` (not `DataField`) and an empty `<Controls />`, on a field typed by a specific RecId EDT whose table has an `AutoLookup` group.
- **A reference to `MainAccount` offers the accounts of every chart** (observed on 10.0.49). On the data source field, override `lookupReference` and `resolveReference` and call `MainAccount`'s methods of the same names, as the standard form `LedgerCovParameters` does. Override both: the first is the list, the second is what a typed number finds.
- **Master-detail:** the child data source uses `<JoinSource>` with the parent; a lines action pane sets `<DataSource>` to the child.
- **Card forms opened from a list:** `InsertIfEmpty` `No`, and filter in the data source's `init()`, not the form's.
- **Form extensions:** take the exact `<Parent>` control name from `get_object_info` on the base form (`options.searchControl`); place controls with `ElementPosition`. A wrong parent fails the build ("Parent 'X' not found").
- **Event handlers and CoC for forms** live in separate classes (`xpp-conventions-classes`). `CustTable` is both a form and a table, so name the kind (`formStr` vs `tableStr`).
- **Check it in the browser** after the build (`xpp-ui-test`): a form that compiles can still render blank.
