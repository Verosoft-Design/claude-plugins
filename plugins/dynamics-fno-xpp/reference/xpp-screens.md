# Screens users work in: patterns, menus, workspaces, saved views

The rule for the forms, workspaces and menus of a model that people use every day, and what building them taught. It was decided on 2026-12-16, after a product owner's review of a model's first F&O screens. A core record sat on a small list beside its details, and the lists sat among the setup tables, so users could neither work the records nor find them. Standard F&O opens a full list that leads to the record's page, with the record's hierarchy, every action, filters and views. A workspace's count tiles open those lists.

Each platform claim cites Microsoft Learn (the pages are listed at the end, read 2026-12-16). Where Learn is silent, the claim says so and gives what was observed on a 10.0.46 cloud-hosted dev VM. The XML rules for these objects are in `xpp-forms.md`.

## 1. The rule

1. **Core records get F&O's full patterns.** A core record is one users work in: in the source application it has its own list and card, more than about 15 fields, or FastTabs.
   - A master record takes **Details Master**. The form opens in grid view on the full list, and a row opens the record's details view.
   - A document with lines takes **Details Transaction**, with a Header view and a Lines view.
   - The record's page has every action the source has a target for on F&O, plus filters, saved views and FactBoxes.
   - Where records nest, a **hierarchy view** shows the tree (section 3).
   - Counts users watch (a role centre's cues in Business Central) become **count tiles on an operational workspace** (section 4). Extend an existing workspace before adding one.
   - A fixed filtered list (active assets, planned orders) is **a menu item with a query** on the record's one form, never a second form (section 5).
2. **Every new list or workspace goes in the module's menu**, in the section it belongs to, and setup tables go under Setup. A new workspace also gets **a tile on the dashboard** (section 6).
3. **Setup tables can stay simple lists.** Simple List for setup and code tables and read-only ledgers. Simple List and Details for small records with few fields and no card of their own.
4. **Reuse what F&O already offers** before building your own:
   - Document handling, for attachments and notes;
   - the financial dimensions control;
   - the filter pane, QuickFilter and saved views;
   - the database log, for change history;
   - a standard workspace you can extend.

| Record | Pattern (`Pattern` and `PatternVersion` in the XML) | Learn says |
| --- | --- | --- |
| Master record users work in | `DetailsMaster` 1.4 | "A details form is the primary method for entering data", and the basic Details Master "is the pattern that you should use by default". List page and details are one form since AX 2012 [DM] |
| Master record with more than 15 FastTabs that fall into categories | `DetailsMasterTabs` 1.4 | the "Details Master w/ Tabs" variant [DM] |
| Document with lines | `DetailsTransaction` 1.4 | a Header view and a Line view; the Line view holds the lines grid, line details and the most important header fields [DT] |
| Records that nest (a tree) | `SimpleListDetails-Tree` 1.3 | the SL+D variant for when "the 'simple list' part of the form is actually a tree" [SLD] |
| Small record: more than six fields, up to five child collections, no card | `SimpleListDetails` 1.3 | for "entities of medium complexity" [SLD] |
| Setup or code table, read-only ledger | `SimpleList` 1.1 | for "simple entities": six fields or fewer, no parent/child relationship, up to 15 in some cases [SL] |
| Counts and queues of an activity | `WorkspaceOperational` 1.1 | the standard workspace pattern. The tabbed workspace is deprecated, and the old workspace pattern can't be used after 10.0.25 [WS] |
| Related summary or counts beside a record | `FormPartFactboxCard` UX7 1.0 | 2 to 10 fields, each with a label [FB] |
| Related rows beside a record | `FormPartFactboxGrid` 1.1 | one to four columns [FB] |
| A list inside a workspace | `FormPartSectionList` 1.2 | referenced from a workspace's tabbed list section [BW] |

Pattern errors show when you save or build the form. Visual Studio's Form statistics add-in counts the containers that still have no pattern (`Pattern=Unspecified`); that count should reach 0 [FSP].

## 2. A core record's page

- **Grid view.**
  - It has 2 to 15 fields, the mandatory ones included, so a record can be created in the grid [DM].
  - The ID is the first column; a linked field opens the details [DM].
  - Add a QuickFilter on the most likely field [DM].
  - **Every column is a table field.** "Only columns corresponding to fields in a SQL table support filtering and sorting"; a column computed in code can't be filtered or sorted from the column header, the filter pane, QuickFilter or Advanced filter [FIL]. A display method in the grid is therefore a column users can't filter, sort or save in a view.
- **Details view.**
  - The title reads `<ID> : <Description>`, and the caption is plural [DM].
  - Fields are grouped in FastTabs, never standard tabs, and the first FastTab shows without scrolling [DM].
  - When porting, the source card's groups become FastTabs in the card's order. Fields the table has and the card doesn't show go on a last FastTab, so nothing an older form showed is lost.
  - Reference fields show codes, not RecIds (`xpp-forms.md`, ReferenceGroupControl).
  - A record with a default dimension ends with the financial dimensions FastTab.
- **Action pane.**
  - One tab per action group of the source, holding only the actions whose target exists on F&O.
  - View/Edit, New, Delete, Save, Refresh, Attachments and Export to Excel come from the foundation, so don't add buttons for them [DM].
  - A button that opens related records follows section 8.
- **FactBoxes.**
  - A Card for a related record's summary or counts, a Grid for related rows.
  - Read-only: no field the user can type in.
  - A "More" link to the backing form when there is one [FB].
  - A count in a FactBox can be a link to the list it counts. Show it only to a user who may open that list.
- **Control names stay stable.** Code-behind finds controls by name. When fields move to another FastTab, keep each control's name (for example `Details_<Field>`), or the form's methods stop finding them.

## 3. Hierarchies

- A tree form (`SimpleListDetails-Tree`) shows records that nest: the tree on the left, the selected record's details on the right [SLD]. For a top-down picture of four levels at a time there is the HierarchyViewer control [HV].
- Build the tree without a statement per node. Read which records have children in one grouped statement, and load a node's children when it expands. Records whose parent no longer exists go at the root, after the top records, so none is lost.
- Show the hierarchy on the record too:
  - a FactBox with the parent and the top of the tree, each a link;
  - the number of children, as a link;
  - a FactBox Grid of the direct children;
  - the level and the parent as grid columns, so users can sort and filter by them.
- Opened from a record, the tree expands to that record.

## 4. Workspaces and count tiles

- **Pattern.** `WorkspaceOperational` 1.1 [WS]. Its layout:
  - an optional action pane and page filter group;
  - a FastTabs tab with a Summary section (Section Tiles), a tabbed list (Section Tabbed List: each list a form part on a `FormPartSectionList` form), optional charts and Power BI sections, and related links (Section Related Links) [WS] [BW].
  - Every section has a title. Actions on the workspace's action pane concern the whole workspace [WS].
- **A count tile is four objects** [BWS]:
  1. a query, selective, with an index on its WHERE fields;
  2. a display menu item whose `Object` is the record's form and whose `Query` is that query;
  3. an `AxTile` of `Type` `Count` with the query and the menu item;
  4. a tile button (`TileButtonControl`) in the Summary section.
- **The query must be on the tile or its menu item.** The tile cache needs it [BW]. The framework caches counts and refreshes them as the tile's Refresh Frequency says. The fastest refresh suits a query that runs in about 25 ms on an index that serves its WHERE [TLC].
- **The tile's menu item is also the menu entry** for that filtered list (section 5), so a tile and its menu entry open the same list.
- **A tile counts what its list shows.** If the list applies a scope (a user's sites, a security handler), the tile's query applies the same scope, for example through query range functions. Otherwise the count and the list disagree.
- **Security.** A tile is secured through its menu item [BN]. Put each count tile's menu item in the workspace's View and Maintain privileges, so a user who sees a tile can open its list. Each new workspace, part form and menu item needs a privilege in a duty (`xpp-security`).
- **When.** One operational workspace per activity that has counts or a queue to work. Learn: "A workspace should be created for every significant business activity" [WS]. Extend an existing workspace before adding a new one.

## 5. Filtered lists as menu items

- A list that the source opens with a fixed filter (planned, released, overdue, active) is a display menu item with a query on the record's one form, as standard modules do: All customers and Customers on hold are menu items on one form [SV-B].
- **The menu item's query runs, not the default view's.** "If a user navigates to a page by using a menu item that has an associated query, the system runs the menu item's query instead of the default view's query". The user sees a message with an action to load the view's query [SV-B]. A tile works the same way [SV]. Since 10.0.32 a form can call `EnableSavedViewQueryPriority` on `FormRunPersonalizationSettings` before `super()` of `init()` to give the default view priority [SV-B]. For a tile's list, keep the default: the tile's list, whatever the user's default view.
- **Learn's caveat.** Learn plans to make secondary list pages obsolete and move them to views, because menu items with a query override the default view and can confuse users [SV-B]. Until then they are how a tile opens its list and how the menu reaches it. A model ships no published views: views are data that an administrator publishes in each environment [SV].
- **Relative values.** Write ranges whose value depends on the day or the user in parentheses, with `SysQueryRangeUtil` methods: `(currentUserId())`, `(currentCompany())`, `(Day(0))` for today, `(Day(-1))` for yesterday. The function then runs when the query runs, so a saved or shared view stays current [SV-B]. A range Learn has no method for (before today, not blank) is a method of your own in an extension of `SysQueryRangeUtil`.

## 6. The module's menu and the dashboard

- **The module.**
  - A module is a menu (`AxMenu`), added to `MainMenu` by a menu extension with a menu reference. Learn's tutorial builds one with a Workspaces submenu [BN].
  - "A link to the Details page should be provided in the Main Menu when the List page has been merged into the Details page" [DM].
  - Learn doesn't give a layout. Standard modules follow one (observed in Asset management on a 10.0.46 dev VM): Workspaces first; then one section per kind of record, its full list first (All assets, Active assets, ...); then Inquiries and reports and Periodic; Setup last, with the setup tables in sub-sections.
- **Every new list or workspace goes in its section**, and setup and code tables under Setup. A model that generates its menu fails generation on a menu item it can't place. Otherwise review each new display menu item against the menu. Before this rule, the core lists of one model sat among its setup tables in five areas, 115 entries, and its owner couldn't find them.
- **The dashboard.** "The dashboard's workspace tile section is built from a menu structure that has its root in the NavPaneMenu menu" [NAV]. The same menu fills the navigation pane's workspaces [NAV]. Give each new workspace:
  - a tile (`AxTile`) whose `MenuItemName` is the workspace's display menu item;
  - in a submenu of a `NavPaneMenu` extension [BN].
  - The tile shows to a user whose roles reach that menu item [DD].
  - Standard workspace tiles are `Wide`, with `TileDisplay` `BackgroundImage` and a standard workspace image in `NormalImage`.

```xml
<!-- AxMenuExtension/MainMenu.MyModel.xml: the module in the Modules list -->
<AxMenuExtension xmlns:i="http://www.w3.org/2001/XMLSchema-instance" xmlns="Microsoft.Dynamics.AX.Metadata.V1">
	<Name>MainMenu.MyModel</Name>
	<Customizations />
	<Elements>
		<AxMenuExtensionElement xmlns="">
			<MenuElement xmlns="" i:type="AxMenuElementMenuReference">
				<Name>MyModule</Name>
				<MenuName>MyModule</MenuName>
			</MenuElement>
		</AxMenuExtensionElement>
	</Elements>
</AxMenuExtension>

<!-- AxMenuExtension/NavPaneMenu.MyModel.xml: the workspace's tile on the dashboard -->
<AxMenuExtension xmlns:i="http://www.w3.org/2001/XMLSchema-instance" xmlns="Microsoft.Dynamics.AX.Metadata.V1">
	<Name>NavPaneMenu.MyModel</Name>
	<Customizations />
	<Elements>
		<AxMenuExtensionElement xmlns="">
			<MenuElement xmlns="" i:type="AxMenuElementSubMenu">
				<Name>MyModule</Name>
				<Elements>
					<AxMenuElement xmlns="" i:type="AxMenuElementTile">
						<Name>MyWorkspaceTile</Name>
						<Tile>MyWorkspaceTile</Tile>
					</AxMenuElement>
				</Elements>
			</MenuElement>
		</AxMenuExtensionElement>
	</Elements>
	<MenuElementModifications />
	<PropertyModifications />
</AxMenuExtension>

<!-- AxTile/MyWorkspaceTile.xml -->
<AxTile xmlns:i="http://www.w3.org/2001/XMLSchema-instance" xmlns="Microsoft.Dynamics.AX.Metadata.V1">
	<Name>MyWorkspaceTile</Name>
	<MenuItemName>MyWorkspace</MenuItemName>
	<NormalImage>Workspace_ProductionFloorManagement</NormalImage>
	<Size>Wide</Size>
	<TileDisplay>BackgroundImage</TileDisplay>
</AxTile>
```

The module's own menu (`AxMenu/MyModule.xml`) holds a submenu per section (`AxMenuElementSubMenu` with a label), each listing `AxMenuElementMenuItem` entries. These shapes built and passed best practices on a 10.0.46 dev VM.

## 7. Saved views

- **Always on.** Saved views have been mandatory since 10.0.29 [P29], so nothing needs turning on in Feature management.
  - Users with personalization rights save their own views.
  - System administrators, and users with the Saved views administrator role, publish views to roles and legal entities [SV].
- **What a view holds depends on the form** [SV-B]:
  - Views include queries (filters, sorts) on list pages, Simple Lists, the grid of Details Master and Details Transaction forms, and Task single and double pages.
  - On the details part of those forms, a view holds personalization only, and the same goes for dialogs and workspaces (unless the "Saved views support for workspaces" feature is on).
  - A core record on Details Master therefore gets views with filters on its full list.
- **What a form must do** [SV-B]:
  - **Never call `disableSavedViewsOnForm()`.** It removes the view selector and publishing; Learn says opting out "isn't recommended".
  - **Change the query before it first runs:** in the data source's `init()` after its `super()`, or in `executeQuery()` before `super()`. "Modifications of the query after super() of executeQuery() or after super() of run() can cause the query aspect of a view to be ignored." CAR's `BPCheckinvalidExecuteQuery` reports `addRange` after `executeQuery()`'s `super()` (the `xpp-review` article `xpp-form-init-after-super`).
  - **Relative values** in ranges set from code (section 5).
  - **A custom filter control** (a field that changes the query) implements `queryFiltersChanged()` and calls `element.formCustomFilterChanged()`, so the view shows unsaved changes and the control follows the view's query.
- **The default view and the form's query.** "As part of the default view rollout during form load, the query that's associated with the default view goes through a merge process with the default form's query." A failed merge "indicates an incompatibility", which "can occur if, for example, the view adds a filter on a field that a hidden or locked filter is already applied to". Since 10.0.32 a form can handle it in `OnFailureQueryPersonalizationApply` [SV-B]. **Learn doesn't say** which of the form's filters the merge keeps, nor what a failed merge applies. Section 8 gives what was observed.

## 8. Buttons that open a related list

A button that opens another form filtered to the current record does what the source's page link does (Business Central's `RunPageLink`): the asset's work orders, the person's skills. The way that held under saved views:

```xpp
public static void open(FormRun _caller, MenuItemNameDisplay _menuItem, TableId _tableId, container _ranges, container _link = conNull())
{
    Args args = new Args();
    MenuFunction menuFunction = new MenuFunction(_menuItem, MenuItemType::Display);
    FormRun formRun;
    FormDataSource ds;
    int i, j;

    args.caller(_caller);
    formRun = menuFunction.create(args);    // runs the form's init(): never call init() again
    for (i = 1; i <= formRun.dataSourceCount() && !ds; i++)
    {
        FormDataSource candidate = formRun.dataSource(i) as FormDataSource;
        if (candidate && candidate.cursor().TableId == _tableId)
        {
            ds = candidate;
        }
    }
    if (!ds)
    {
        formRun.close();
        throw error("@MyModel:RelatedFormWithoutTable");   // never open it unfiltered
    }
    for (j = 1; j < conLen(_ranges); j += 2)
    {
        QueryBuildRange range = SysQuery::findOrCreateRange(ds.queryBuildDataSource(), conPeek(_ranges, j));
        range.value(conPeek(_ranges, j + 1));
        range.status(RangeStatus::Locked);     // locked, before run()
    }
    if (conLen(_link))
    {
        ds.OnCreated += eventhandler(MyRelatedForm::newLink(_link).created);   // a new row takes the link
    }
    formRun.run();          // the default view is merged here
    formRun.detach();       // and nothing touches the query after it
}
```

- **Lock the ranges, before `run()`.** Set each with `SysQuery::findOrCreateRange`, give it its value and `RangeStatus::Locked`, then call `run()`, and never change the query after `run()`'s or `executeQuery()`'s `super()`. Learn covers the second half [SV-B]. CAR's `BPCheckLockQueryRange` asks for ranges added in code to be locked or hidden (the `xpp-review` article `xpp-lock-or-hide-code-ranges`).
- **What happened without it** (observed on a 10.0.46 dev VM, 2026-12-15 and 16; Learn doesn't describe it):
  - Under a user's default saved view with a column filter, ranges set from code as open ranges were lost. 36 of a model's 72 related buttons listed other records' rows or opened another record, even though the class set the ranges again after `run()` and read the rows again.
  - With the ranges locked before `run()` and the query left alone after it, every button kept its record, and the view's filter applied on top of the range.
  - On each list a button opened, switching to the Standard view, to another saved view, and Advanced filter > Reset still showed only the record's rows.
  - A default view that filters the locked field itself is Learn's example of an incompatibility. The form opened on that view with no message, and both filters applied.
  - The user sees the locked range in the filter pane and can't remove it, as with a page link.
- **`MenuFunction.create` already runs the form's `init()`.** A second `init()` adds the form's controls again, and the form fails to open with "A control with the name 'QuickFilterControl' already exists on the form" (observed on 10.0.46). `MenuFunction` is a kernel class, and Learn's API reference doesn't describe `create`. Code that builds the form with `classFactory.formRunClass(args)` calls `init()` itself; code that uses `MenuFunction.create` must not.
- **A new row takes the link.** A range filters the list but doesn't fill a new row's fields, so a row created in the opened list would fall outside it. Subscribe to the data source's `OnCreated` and copy every locked range that holds one value into the new row: the asset's number and table name on a comment, the person's code on a skill. **Never copy a RecId.** A button that filters on the record's own `RecId` (one that opens the record itself) has no field a new row should take, and the platform gives each new row its own `RecId`. On the dev VM, rows created this way from five related lists showed in the locked list.
- **Refuse a target form without the table.** Without a data source on the button's table, the form would open on every record. A generator or test checks each button against its target form.
- **A blank reference.** A button on a blank field (an order with no asset) says the field is blank instead of opening an empty or unfiltered list.
- **The filter comes from the source's action:** its page link, or the filter its code sets. A comments button, for example, may need the document type, the number and line 0.

## 9. Actions that change a record

- **One code path.** A form action that does what an API action does (release, complete, convert) calls the same method the OData action or service operation calls, so the form and the API can't drift.
- **Questions first.**
  - The form's code runs the record's own checks first, so a refused record says why before any question.
  - Then it asks the source's questions (Business Central's confirmations, in its order and words) before the shared method writes anything. A No stops there.
  - The shared method never asks: services and batch can't answer a dialog (`al-to-xpp-porting`, `Confirm`).
  - A question whose data F&O doesn't hold yet waits for that data; say so where the action is documented.
- **A replaced record.** When an action ends the record the form showed (releasing a planned order creates a released one), the message gives the new record's number with a link that opens it.
- **Security.** The action's menu item goes in the record's Maintain privilege.

## 10. Check it

- Build, with best practices at 0 errors and the pattern applied (section 1).
- Open each new form, workspace and menu entry in the web client (`xpp-ui-test`):
  - follow the click paths: Modules > module > section > list, and Dashboard > workspace;
  - click each count tile and compare its count with the list it opens;
  - check every related button under a default saved view (`xpp-ui-test`, "Related buttons under a default saved view").

## Sources (Microsoft Learn, read 2026-12-16)

- [DM] Details Master form pattern: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/details-master-form-pattern
- [DT] Details Transaction form pattern: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/details-transaction-form-pattern
- [SLD] Simple List and Details form pattern: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/simple-list-details-form-pattern
- [SL] Simple List form pattern: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/simple-list-form-pattern
- [WS] Workspace form pattern: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/workspace-form-pattern
- [BW] Build operational workspaces: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/build-workspaces
- [BWS] Modify a workspace with a tile, list and data cache: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/build-workspace
- [TLC] Tile and list caching for workspaces: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/tile-list-caching-workspaces
- [FB] FactBox form patterns: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/factbox-form-patterns
- [FIL] Filtering options: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/filtering
- [HV] HierarchyViewer control: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/hierarchy-viewer-control
- [NAV] Navigation concepts: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/page-navigation
- [BN] Build navigation: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/build-navigation
- [DD] Overview of the default dashboard: https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/get-started/default-dashboard
- [FSP] Form styles and patterns: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/form-styles-patterns
- [SV] Saved views: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/get-started/saved-views
- [SV-B] Build forms that fully utilize saved views (updated 2026-03-12): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/understanding-saved-views
- [P29] Platform updates for version 10.0.29 ("Saved views", Mandatory): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/get-started/whats-new-platform-updates-10-0-29
