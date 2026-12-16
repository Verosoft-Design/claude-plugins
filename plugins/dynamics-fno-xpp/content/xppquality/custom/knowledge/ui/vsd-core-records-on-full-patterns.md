---
fno-version: [all]
domain: ui
keywords: [form-pattern, details-master, details-transaction, workspace, menu, dashboard, verosoft]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Core records get F&O's full patterns, and every list and workspace is in the module's menu

## Description

Verosoft's rule for the screens of every F&O model, decided on 2026-12-16. A core record is one users work in: in the source application it has its own list and card, more than about 15 fields, or FastTabs. It gets F&O's full patterns, as Microsoft's own modules do. A master record takes Details Master: the form opens in grid view on the full list, and a row opens the record's page. A document with lines takes Details Transaction. The page has every action that has a target on F&O, plus filters, saved views and FactBoxes. Records that nest get a hierarchy view, a tree form. Counts users watch become count tiles on an operational workspace. A fixed filtered list is a menu item with a query on the record's one form. Every new list or workspace goes in the module's menu, in its section, with setup tables under Setup, and a new workspace gets a tile on the dashboard. Setup and code tables can stay simple lists.

## Best Practice

Use `DetailsMaster` or `DetailsTransaction` for core records; `SimpleListDetails-Tree` for a hierarchy; `WorkspaceOperational` with count tiles (a query, a menu item with the query, a Count tile, a tile button), extending an existing workspace first; and `SimpleList`, or `SimpleListDetails` for a small record without a card, for setup. Make every grid column a table field. Place each new display menu item in the module's menu: Workspaces first, a section per kind of record with its full list first, Inquiries and reports, Periodic, and Setup last. Add a `NavPaneMenu` extension tile for each new workspace. Reuse Document handling, the dimensions control and saved views instead of building your own. The full rule, with Learn's citations: `reference/xpp-screens.md`.

## Anti Pattern

A core record on Simple List and Details, a short list on the left and the record on the right. A second form for a filtered list. A new list that sits among the setup tables, or no menu entry at all. A workspace that isn't on the dashboard. Display methods as grid columns users need to filter.
