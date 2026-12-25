---
name: al-to-xpp-porting
description: Map a Business Central AL app to Dynamics 365 F&O X++ object by object - tables and FlowFields, codeunits, events, API pages and bound actions, SOAP and unbound codeunit calls, webhooks, permission sets, number series, job queue, enums with their wire values, reports, install/upgrade code, translations - while keeping the API contract clients already call. Use when porting an AL extension or one of its features to F&O, or when deciding which F&O object replaces an AL one.
argument-hint: "[AL object, feature or folder to port]"
---

# Porting AL to X++

**The contract doesn't move.** Clients (Mobi) keep calling the same entity sets, field names, keys and action names, with the same JSON. Everything else (tables, code, UI) is rebuilt the F&O way. Write the contract first (`.fno-xpp.json` → `contract`, lint XPP020/XPP021), and prove it with `fno-contract-tests` against BC, then F&O.

**Build your own objects.** Port onto your own tables and classes; don't map BC concepts onto standard F&O modules the decision log rules out. When Microsoft's Asset Management is one of them, set `"denyMicrosoftMaintenance": true` in `.fno-xpp.json` so the lint (XPP019) keeps it out; nothing is denied by default. **Documents are the exception:** an order, a requisition, a receipt or an approval stays F&O's own, with your link beside it (`xpp-purchasing-inventory`).

## The map

| Business Central (AL) | Dynamics 365 F&O (X++) | Skill | Watch |
| --- | --- | --- | --- |
| Table | table (`AxTable`) with prefix, EDTs per field, `SaveDataPerCompany` for company data | `xpp-conventions-tables` | BC's `DataPerCompany` becomes F&O's `SaveDataPerCompany` (`DataAreaId` on each row) |
| Table triggers `OnInsert`/`OnModify`/`OnDelete` | table methods `insert`, `update`, `delete` (call `super()`), `initValue`, `validateWrite`, `validateDelete` | `xpp-conventions-tables` | table `initValue`, `validateField`, `validateWrite` and `validateDelete` run on every path, OData included [Defaults] |
| Table trigger `OnRename` | no rename trigger in F&O. Renaming a primary key goes through `renamePrimaryKey`, which also renames the foreign keys in other tables [renamePrimaryKey] | | with a GUID entity key (below), the API key doesn't change when the business key is renamed |
| Field `OnValidate` | split it three ways: **accept or reject** → table `validateField`; **dependent fields the API must also set** → the entity's `defaultRow` with `defaultField` and `getDefaultingDependencies` (fixed starting values → table `initValue`); **form-only reactions** → table `modifiedField` | `xpp-data-entities` | OData calls `initValue`, `validateField`, `defaultRow` and `validateWrite`, but **never `modifiedField`**: logic left there silently stops running for API creates and updates. Add a contract case: write field A through the API, check that B was set [Defaults] [OData] |
| FlowField `Sum`/`Count`/`Average`/`Min`/`Max` | **computed column** on the data entity (SQL); **display method** on table/form for UI | `xpp-data-entities` | an entity can't publish a display method, so a FlowField the API returns needs the computed column; cache display methods (`SysClientCacheDataMethodAttribute`, CAR `BPCheckDisplayMethodCached`); no `CalcFields`: compute in a `select sum(...)` |
| FlowField `Exist` / `Lookup` | computed column, or a join in the entity's data sources; display method in forms | `xpp-data-entities` | |
| FlowFilter | parameters of a display/query method, or a filter the client sends | | |
| Codeunit | class: `final`, small public methods, static where there's no state | `xpp-conventions-classes` | |
| `Codeunit.Run` + `OnRun` | `main(Args)` on a class behind an action menu item, or a service method | | |
| Event subscriber to a **base app** event | Chain of Command (`[ExtensionOf]`, call `next`), pre/post handlers, `[SubscribesTo]` on an existing delegate, table data event handlers | `xpp-conventions-classes` | don't subscribe to objects on the deny-list |
| Your own `IntegrationEvent` / `BusinessEvent` publisher | **small, well-named methods others can wrap with CoC**; Microsoft says don't create new delegates | | add `[Hookable]`/`[Wrappable]` only to restrict |
| `ExternalBusinessEvent` | business event (`BusinessEventsBase` + contract) | `xpp-business-events` | |
| API page (`PageType = API`, `EntityName`, `EntitySetName`) | public data entity: `PublicEntityName` = `EntityName`, `PublicCollectionName` = `EntitySetName` | `xpp-data-entities` | camelCase names stay camelCase; namespace `Microsoft.NAV` → `Microsoft.Dynamics.DataEntities` |
| `id` = `SystemId`, `ODataKeyFields = SystemId` | GUID field with a unique index, entity key | `xpp-data-entities` | company entities also key on `dataAreaId`: the URL is `(dataAreaId='<company>',id=<guid>)`, and BC's `(<guid>)` is 404 (measured on 10.0.46) |
| `companies({id})/…` addressing | `?cross-company=true&$filter=dataAreaId eq '<company>'` | `fno-contract-tests` | the adapter maps company GUID ↔ company ID |
| API query (`QueryType = API`) | read-only data entity | `xpp-data-entities` | view-based entities emit no data events |
| API page over a temporary table (`SourceTableTemporary`, filled when the page opens from the request's filter) | an entity with the page's fields over an empty table of yours, plus a collection action bound to the set that fills the rows and returns them; the client maps its GET to the action | `xpp-data-entities` section 5, `xpp-performance` | apply the filter before any cap; keep the rows in memory; F&O ignores `$select` on an action's answer |
| Bound action (`[ServiceEnabled]` + `WebServiceActionContext`) `…/workOrders({id})/Microsoft.NAV.release` | `[SysODataActionAttribute('release', true)]` on the entity: `…/WorkOrders(...)/Microsoft.Dynamics.DataEntities.release` | `xpp-data-entities` | not in extensions of standard entities |
| Codeunit published as web service: SOAP, or OData V4 unbound action | custom service (service class, service group); JSON endpoint `/api/services/<group>/<service>/<operation>` | `xpp-custom-services` | BC SOAP is deprecated; keep the JSON shape, not the SOAP envelope |
| Purchase header and line, `Purch.-Post` | `PurchTable`/`PurchLine` through their own methods; confirm, then a product receipt, then the vendor's invoice as its own document | `xpp-purchasing-inventory` | BC posts receipt and invoice in one call; F&O refuses to receive an order that isn't confirmed; *Released* has no counterpart |
| Requisition worksheet (planning lines, *Carry Out Action Message*) | requests from people → purchase requisition with its workflow; stock planning → planned orders, firmed | `xpp-purchasing-inventory` sections 5 and 6 | never run planning from the API; a requisition is created as its preparer |
| Approval entries, *Send/Cancel Approval Request*, approver setup | the standard workflow of the document, acted on from code as the approver | `xpp-workflow` sections 3 and 4 | the work item appears about a minute after the submit; a delegation names the delegate |
| API list paged by a key range (`$filter=no gt '…'`) | a collection action that reads the next page | `reference/odata-paging.md` | F&O refuses `gt` on strings |
| Webhook subscription (`/api/v2.0/subscriptions`) | business event or data event to an endpoint you own | `xpp-business-events` | no handshake, no 3-day expiry, different payload |
| Permission set / permission set extension | privileges per entry point → duties → roles; duty and role extensions | `xpp-security` | entities have two entry points (OData, data management) |
| Entitlement | licence mapping of roles (security governance) | `xpp-security` | |
| No. Series + setup field | number sequence reference on your parameters table | `xpp-number-sequences` | |
| Job queue entry | SysOperation controller + batch job recurrence | `xpp-batch-jobs` | mark retryable only if safe to rerun |
| Gen./Item/Job Journal Line + posting codeunits (`Gen. Jnl.-Post Line`, `Item Jnl.-Post Line`, `Job Jnl.-Post Line`) | F&O journals (general, inventory movement) posted by `LedgerJournalCheckPost` / `InventJournalCheckPost`, never ledger, inventory or project transactions written directly; project journals: `xpp-journal-posting` section 7 | `xpp-journal-posting` | journal names replace templates and batches; dimensions through the facades |
| Enum / Option | base enum (`AxEnum`), extensible only if others must add values | `xpp-conventions-enums` | **wire values**: OData sends the member *name*; F&O sends the enum element *name*. Name F&O elements exactly like BC's `$metadata` members. BC's `_xHHHH_` escapes (`Work_x0020_Order`) work as X++ enum value names, and that name is the wire value both ways (measured on 10.0.46). In `$filter`, F&O needs the qualified literal (`fno-contract-tests`) |
| Enum `Caption` | enum value label | `xpp-labels` | |
| List + Card of a core record (own list and card, more than about 15 fields, or FastTabs) | one Details Master form: grid view on the full list, details view with the card's groups as FastTabs, the card's actions as action pane groups, FactBoxes | `xpp-conventions-forms`, `reference/xpp-screens.md` | a list filtered by its page (`Blocked`, a status) becomes a menu item with a query on the same form; every grid column a table field, so it filters, sorts and saves in a view |
| Document page with lines | Details Transaction form (Header view, Lines view) | `xpp-conventions-forms` | |
| List shown as a tree (`ShowAsTree`, `IndentationColumn`) | a tree form (`SimpleListDetails-Tree`), and the parent and children as FactBoxes on the record | `reference/xpp-screens.md` section 3 | read which records have children in one statement, not one per node |
| Role centre cues | count tiles on an operational workspace: a query, a menu item with the query, a Count tile, a tile button; a dashboard tile for a new workspace | `reference/xpp-screens.md` sections 4 and 6 | extend an existing workspace first; a tile counts what its list shows |
| Page action with `RunPageLink` | a button that opens the target form with locked ranges set before `run()`; a new row takes the link in `OnCreated` | `reference/xpp-screens.md` section 8 | open ranges were lost under a user's default saved view |
| Setup and code pages, ledgers | Simple List (Simple List and Details for small records without a card), under the module's Setup | | |
| Page extension | form extension | `xpp-conventions-forms` | |
| Report | Mobi (the client renders it from the API) or an F&O SSRS report | | SSRS development isn't on current Learn: use the d365fo MCP (`object_patterns`, `get_knowledge`) and a standard report as the model |
| Install / upgrade codeunit, upgrade tags | class implementing `SysSetup`, run by database sync, with `[SysSetupConfigAttribute(continueOnError, timeout, version)]` | | **Versioned (10.0.27+):** a class runs once per version (default 1.0); only version 0.0 runs on every sync, so bump the version whenever the logic changes, like a new upgrade tag. Without the attribute, `ContinueOnError` is true and the timeout 120 s (range 1–600): set `false` for an upgrade that must not be skipped. Longer work: extend `SysSetupAsync` (runs as a batch job, no timeout). Learn doesn't show how to write the version argument: copy it from a standard class [SysSetup] |
| Captions, `Label` variables, XLIFF | labels, one file per language | `xpp-labels` | |
| `Error`/`Message`/`Confirm` | `throw error("@…")`, `info`/`warning`; ask questions only in interactive code, never in services or batch | | |
| `Commit` inside a process | `ttsbegin`/`ttscommit` around the unit of work; no commits inside loops | | business events send on commit |

## Traps that carry over from AL

- **A field rule must hold on every way in.** AL's `OnValidate` runs for a page and an API page alike. In F&O, a rule on the entity never runs for a person typing in the form, and a rule on the form never runs for OData. Keep it in the table's methods, and test each rule through both.
- **An enum's first value is what a new row gets**, silently, when nobody sets the field. When AL had a blank first option, keep one, and refuse it where the field is required.
- **A copied record brings its references along.** `buf2Buf` copies line references and old prices as `TransferFields` does: clear or recompute them. (Observed on 10.0.49.)
- **Updating a row inside the code that is already updating it runs that code again.** Write a legacy or side record outside the method its own `update()` calls. (Observed on 10.0.49.)

## Order of work

1. **Contract** from the BC app: entity sets, fields, keys, actions, the custom-service JSON, events. Save it where `.fno-xpp.json` points.
2. **Data**: enums, EDTs, tables, relations, indexes (a unique index on the GUID).
3. **API**: data entities with public names from the contract; OData actions; custom services.
4. **Logic**: classes; table methods for trigger logic; number sequences; batch jobs; business events.
5. **Security** for every menu item, entity and service operation; **labels** for every string.
6. **UI**: forms only where users work in F&O itself, by the rule in `${CLAUDE_PLUGIN_ROOT}/reference/xpp-screens.md`: core records on Details Master or Details Transaction, cues as workspace count tiles, every list and workspace in the module's menu, setup tables as simple lists under Setup.
7. **Prove it**: contract tests against BC, then F&O; SysTests for the logic. The build, sync, SysTest, UI and OData loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); on a UDE, deploy, sync, SysTest and OData are verified too, and the UI loop needs an interactive sign-in (`fno-ude`).

Port feature by feature, not object type by object type, so each step can be tested end to end.

## References (Microsoft Learn, read 2026-12-10)

- BC: API page type: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-api-pagetype
- BC: Develop a custom API (enums in `$metadata`): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-develop-custom-api
- BC: OData V4 bound actions: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-creating-and-interacting-with-odatav4-bound-action
- BC: FlowFields: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-flowfields
- BC: Events in AL (business, integration, trigger, external business events): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-events-in-al
- BC: SOAP web services (deprecated): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/webservices/soap-web-services
- BC: OData web services (unbound actions for codeunits): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/webservices/odata-web-services
- BC: Webhooks: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/dynamics-subscriptions
- BC: Entitlements and permission sets: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-entitlements-and-permissionsets-overview
- F&O: Events and delegates (pre/post handlers, SubscribesTo): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-events
- F&O: Delegates (don't create new ones; prefer CoC): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/extensible-code-delegates
- F&O: Class extension (Chain of Command): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/method-wrapping-coc
- [SysSetup] F&O: SysSetupConfigAttribute (versioning, defaults, SysSetupAsync): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/syssetupconfigattribute
- [Defaults] F&O: Validations, default values, and unmapped fields: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/validations-defaults-unmapped-fields
- [OData] F&O: Open Data Protocol (validate methods in call order): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
- [renamePrimaryKey] `xRecord.renamePrimaryKey` (API reference): https://learn.microsoft.com/dotnet/api/dynamics.ax.application.xrecord.renameprimarykey
- F&O: Customization analysis report (BPCheckDisplayMethodCached): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report
- F&O: OData, data entities, custom services, business events, security, number sequences, batch: see the skills named in the map.
