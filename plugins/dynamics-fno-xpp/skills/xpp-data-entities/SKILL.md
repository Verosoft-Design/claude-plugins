---
name: xpp-data-entities
description: Build Dynamics 365 F&O data entities (AxDataEntityView) for OData and data management, grounded in Microsoft Learn - public entity and collection names, entity keys (natural or GUID), dataAreaId and cross-company, computed and virtual fields, OData actions with SysODataActionAttribute, change tracking, staging tables, entity security. Use when creating or changing a data entity, exposing an API over OData, matching an existing API contract (for example a Business Central API page), or debugging OData behaviour.
argument-hint: "[entity or table] [what it must expose]"
---

# Data entities and OData

A data entity is a SQL view over one or more tables, with X++ business logic, that serves OData (synchronous) and data management (asynchronous import/export) through **one public contract**. Microsoft's rule: the contract is the same across all endpoints, and the logic that runs on create/update/delete doesn't depend on the caller. [Design]

## 0. Before you write it

- **Is there an API contract?** If the repo has `.fno-xpp.json` with a `contract`, the entity's public names and its OData actions must exist there (lint XPP020/XPP021). Read the contract entry first: entity type, entity set, field names, actions. A contract copied from a Business Central API uses camelCase (`workOrder`/`workOrders`); that wins over Microsoft's PascalCase naming guidance below.
- **Your tables only.** If `denyPrefixes` (default `EntAsset`) covers the table you were about to wrap, stop: build your own table (lint XPP019).
- **Look up** every standard table, field and EDT with the d365fo MCP (`get_object_info`, `search`) before naming it in a data source. `get_knowledge` has no entity-specific topic; Microsoft Learn below is the reference.

## 1. The object

Create it with the MCP (`d365fo_file` create, object type data entity; `get_knowledge` kind `op-spec` for the contract) or Visual Studio's Data entity wizard / *Addins > Create data entity* on a table. Both also create the staging table when data management is enabled. [Overview] [Build]

| Property | Set to | Why |
| --- | --- | --- |
| Name | `<Prefix><ConceptualName>Entity`, no underscores | Microsoft's naming guideline [Design] |
| `Label` | a label used by **no other entity** | duplicate labels make entities disappear after *Refresh entity list* [Overview] |
| `EntityCategory` | Parameter, Reference, Master, Document or Transaction | drives data management duties and packages [Overview] [Security] |
| `IsPublic` | `Yes` to serve OData | only public entities appear under `/data/` [OData] |
| `PublicEntityName` | singular (`ReleasedProduct`), or the contract's name | the OData EntityType [Design] [Build] |
| `PublicCollectionName` | plural (`ReleasedProducts`), or the contract's name | the OData EntitySet [Design] |
| `DataManagementEnabled` / staging table | when files or packages are needed | staging table `<Entity>Staging` [Build] |
| `PrimaryCompanyContext` | `DataAreaId` for company data; empty for shared | see section 3 [Cross-company] |

Field names: conceptual, no prefixes, no underscores, no abbreviations; foreign-key fields end in `ID`/`Number` so they don't collide with navigation properties. Excel import/export stops at 255 columns. [Design]

## 2. Keys

- **Entity key** (*Keys > EntityKey*): every OData call must supply all its fields. [OData] [Build]
- Microsoft's guidance: consumers address an entity by its **natural key**, never by an implementation-specific key such as a surrogate key the entity generates. [Design]
- **Matching a GUID-keyed API** (Business Central API pages use `id` = `SystemId`): give the table a GUID field with a unique index (alternate key), never change it, and make it the entity key. **This departs from Learn's guidance** that consumers use the natural key and never a key the entity generates [Design]; we accept that because the existing clients already address every record by `id`, and the contract must not change. Record the decision in the model's docs.
  - **Default it in the entity's `defaultRow()`, only when it's empty** (`if (!this.Id) { this.Id = newGuid(); }`), the way `xpp-number-sequences` assigns numbers. OData calls `defaultRow` after it sets the request's values and before `validateWrite`, which checks mandatory fields, so a client that omits `id` (as BC clients do) gets one and a client that sends one keeps it. [OData] [Validations]
  - The table's `initValue()` alone comes too late for OData: it runs inside the entity's write, just before the entity is mapped to its data sources, so after `validateWrite`. Keep the same line in the table's `initValue()` or `insert()` for X++ callers, because X++ and the form engine don't call the entity's `defaultRow`. [Validations]
  - The other way: keep the entity's `Id` field non-mandatory, so `validateWrite` doesn't ask for it and the table sets it on insert. Say which you chose in the model's docs.
  - Check the generated `$metadata` `<Key>` to see exactly which properties OData requires (company entities add `dataAreaId`, see below). Add contract cases "create without `id`" and "create with `id`". *Not on Learn as a pattern and not yet run on an environment: the contract tests decide.*
- Don't put RecId values in payloads; business events forbid them too. [Events dev]

## 3. Company: `dataAreaId` and `cross-company`

- Tables: `SaveDataPerCompany = Yes` adds a hidden `dataAreaId` and filters every query by the current company. Entities: `PrimaryCompanyContext` names the field that carries the company; when it's set, the entity can't be shared and `dataAreaId` appears in the view. [Cross-company]
- OData returns the caller's **default company** only. Other companies: `?cross-company=true`; one specific company: `?$filter=dataAreaId eq 'usrt'&cross-company=true`. [OData]
- Writes: OData creates and updates in the company given in the `PrimaryCompanyContext` field (`dataAreaId`); the framework does the `changeCompany`. In X++, writes use the current company; use `changeCompany` yourself. [Cross-company]
- Learn's cross-company article also says OData reads are *not* filtered by `dataAreaId` when `PrimaryCompanyContext` is set, which contradicts the OData article. **Always send the company explicitly** (`$filter=dataAreaId eq '…'&cross-company=true`) and let the contract tests pin the real behaviour.

## 4. Fields that aren't columns

| Kind | How | Read | Write | Filter/sort |
| --- | --- | --- | --- | --- |
| Computed column | `IsComputedField = Yes`, `ComputedFieldMethod` = static method returning SQL (`SysComputedColumn` helpers) | SQL, in the view | parse in `mapEntityToDataSource` | yes |
| Virtual field | `IsComputedField = No` | X++ `postLoad()` | X++ `mapEntityToDataSource()` | **no** |

Prefer computed columns: SQL computes them; virtual fields run row by row in X++. Data events don't fire for changes to virtual fields. [Computed] [Data events]

## 5. OData actions

```xpp
[SysODataActionAttribute("CalcMaintenanceDuration", true)]   // public name, always available
public int CalculateMaintenanceDuration() { return 0; }

[SysODataActionAttribute("GetColors", true),
 SysODataCollectionAttribute("return", Types::Record, "CarColor")]  // typed collection
public List GetColorsByAvailability(boolean onlyAvailableVehicles) { ... }
```

- The first attribute argument is the **public action name**: with a contract, it must be the contract's action name (XPP021). Return a primitive or another public entity. [OData]
- Namespace: `Microsoft.Dynamics.DataEntities`. Learn's calls: `POST /data/BatchJobs/Microsoft.Dynamics.DataEntities.SetBatchJobToWaiting`, `POST /data/DataManagementDefinitionGroups/Microsoft.Dynamics.DataEntities.ImportFromPackage`. Business Central uses `…/salesInvoices({id})/Microsoft.NAV.post`: same action name, different namespace; the contract-test adapter maps it. [Batch OData] [DM API] [BC salesInvoice]
- An instance method shows in `$metadata` as `IsBound="true"` with the entity as binding parameter. Read `$metadata` to confirm how each action is bound before writing the client call. [OData]
- **OData actions added through extensions aren't supported.** Put actions on entities you own. [OData]

## 6. What OData does on each call

Create: `clear`, `initValue`, set fields, `validateField`, `defaultRow`, `validateWrite`, `write`. Update: `forUpdate`, `reread`, then the same. Delete: `forUpdate`, `reread`, `checkRestrictedDeleteActions`, `validateDelete`, `delete`. Put defaulting and validation there so OData and data management behave the same. [OData] [Validations]

Supported: `$filter` (`eq ne gt ge lt le and or not`, arithmetic, `*` wildcard for contains; **no `has`, no `in`**), `$count`, `$orderby`, `$skip`, `$top`, `$expand` (first level only), `$select`, batch with changesets (atomic), server paging up to 10,000. Enum literal: `Microsoft.Dynamics.DataEntities.NoYes'Yes'` (`eq`/`ne` only). No array fields. [OData]

Throttling: service protection limits answer HTTP 429 with `Retry-After`; clients must wait and retry. [Limits]

## 7. Change tracking

- **SQL change tracking**, switched on per entity in Data management (primary table, entire entity, or a custom query): incremental exports. Deletes are tracked only for BYOD and the root data source. [SQL CT]
- **Row version change tracking**: `Allow Row Version Change Tracking = Yes` on every table of the entity and on the entity (adds `SysRowVersion`); used for incremental sync through Dataverse and required by data archival, Synapse integration, mobile offline and relevance search. Rules: no custom change-tracking query, only table data sources, immutable join columns, outer joins or inner joins with a cascade/restricted delete. [Row version]
- **Data events** (create/update/delete per entity, delivered like business events) need the Power Platform integration and fire only for entities backed by tables. Budget: 5,000 events per 5 minutes, 50,000 per hour per environment. [Data events]

## 8. Security, build, verify

- Each public entity needs privileges per integration mode (`DataServices` for OData, `DataManagement` for import/export) in a duty: `xpp-security`. Entities don't support XDS policies. [Security]
- Entities are SQL views and staging tables are tables: build, then **sync the database** (`xpp-build`, `xpp-db-sync`; on UDE, `fno-ude`). After deploying, *Data management > Framework parameters > Entity settings > Refresh entity list*. [Build] [Overview]
- Prove the contract: `fno-contract-tests` runs the same suite against the reference API and this entity. **verified: pending** for the build/sync loops.

## References (Microsoft Learn, read 2026-12-10)

- [Overview] Data entities overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-entities
- [Design] Design principles and best practices for data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/design-best-practices
- [Build] Build and consume data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/build-consuming-data-entities
- [OData] Open Data Protocol (OData): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
- [Cross-company] Cross-company behavior of data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/cross-company-behavior
- [Computed] Computed columns and virtual fields: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-entity-computed-columns-virtual-fields
- [Validations] Validations, default values, and unmapped fields: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/validations-defaults-unmapped-fields
- [SQL CT] Enable SQL change tracking for data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/entity-change-track
- [Row version] Row version change tracking: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/rowversion-change-track
- [Data events] Data events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/data-events
- [Security] Security and data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/security-data-entities
- [Limits] Service protection API limits: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/service-protection-api-limits
- [Batch OData] Batch OData API: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-odata-api
- [DM API] Data management package REST API: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-management-api
- [Events dev] Business events developer documentation: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [BC salesInvoice] Business Central salesInvoice resource (bound actions): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/resources/dynamics_salesinvoice
