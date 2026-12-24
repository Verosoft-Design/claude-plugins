---
name: xpp-data-entities
description: Build Dynamics 365 F&O data entities (AxDataEntityView) for OData and data management, grounded in Microsoft Learn - public entity and collection names, entity keys (natural or GUID), dataAreaId and cross-company, computed and virtual fields, OData actions with SysODataActionAttribute, keyset paging and list order, change tracking, staging tables, entity security. Use when creating or changing a data entity, exposing an API over OData, matching an existing API contract (for example a Business Central API page), debugging OData behaviour, a list that loses, repeats or slowly sorts rows, or a computed column that is blank or still has its old value after a deploy.
argument-hint: "[entity or table] [what it must expose]"
---

# Data entities and OData

A data entity is a SQL view over one or more tables, with X++ business logic, that serves OData (synchronous) and data management (asynchronous import/export) through **one public contract**. Microsoft's rule: the contract is the same across all endpoints, and the logic that runs on create/update/delete doesn't depend on the caller. [Design]

## 0. Before you write it

- **Is there an API contract?** If the repo has `.fno-xpp.json` with a `contract`, the entity's public names and its OData actions must exist there (lint XPP020/XPP021). Read the contract entry first: entity type, entity set, field names, actions. A contract copied from a Business Central API uses camelCase (`workOrder`/`workOrders`); that wins over Microsoft's PascalCase naming guidance below.
- **Names may carry the project's prefix.** When `contractPrefix` is set, the entity and its set are published as `<prefix><Name>` (`ctoWidget` for the contract's `widget`), while action and field names stay the contract's.
- **Denied objects.** If the project turned on `denyMicrosoftMaintenance`, or its `denyPrefixes` cover the table you were about to wrap, stop: build your own table (lint XPP019).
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
  - **Measured on 10.0.46** (2026-12-10, not Learn): the table's GUID field **not mandatory**, `AllowEdit = No`, `AllowEditOnCreate = Yes`, and set in the table's `insert()` when it's empty (`if (!this.Id) { this.Id = newGuid(); }`). A POST without `id` answered 201 with a generated `id` in the body and the `Location` header; a POST with a client `id` answered 201 and kept it. Because `validateWrite` doesn't ask for a non-mandatory field, the default in `insert()` is in time.
  - If the field must be mandatory on the entity, default it in the entity's `defaultRow()` instead, only when it's empty: OData calls `defaultRow` after setting the request's values and before `validateWrite` [OData] [Validations]. Not measured. The table's `initValue()` alone comes too late for OData: it runs inside the entity's write, after `validateWrite` [Validations]. Keep the line in the table's `insert()` either way, for X++ callers.
  - **The key in the URL includes the company** (measured): a company entity keyed on `id` is addressed as `/data/<set>(dataAreaId='usmf',id=<guid>)`. Business Central's `(<guid>)` and `(id=<guid>)` are 404 on F&O; `$filter=id eq <guid>` works. A client that knows only the GUID needs the company too. Check the generated `$metadata` `<Key>`, and keep the contract cases "create without `id`" and "create with `id`".
- Don't put RecId values in payloads; business events forbid them too. [Events dev]

## 3. Company: `dataAreaId` and `cross-company`

- Tables: `SaveDataPerCompany = Yes` adds a hidden `dataAreaId` and filters every query by the current company. Entities: `PrimaryCompanyContext` names the field that carries the company; when it's set, the entity can't be shared and `dataAreaId` appears in the view. [Cross-company]
- OData returns the caller's **default company** only. Other companies: `?cross-company=true`; one specific company: `?$filter=dataAreaId eq 'usrt'&cross-company=true`. [OData]
- Writes: OData creates and updates in the company given in the `PrimaryCompanyContext` field (`dataAreaId`); the framework does the `changeCompany`. In X++, writes use the current company; use `changeCompany` yourself. [Cross-company]
- Learn's cross-company article also says OData reads are *not* filtered by `dataAreaId` when `PrimaryCompanyContext` is set, which contradicts the OData article. **Measured on 10.0.46, the OData article is right**, with `PrimaryCompanyContext = DataAreaId`: without `cross-company=true`, every call sees only the caller's default company, and quietly:
  - a read filtered on another company (`$filter=dataAreaId eq 'usrt'`) returns an empty list, and a GET by that company's key is 404;
  - PATCH and DELETE on another company's key are 400 "No resources were found when selecting for update"; with `cross-company=true` they're 204;
  - a POST takes the company from `dataAreaId` in the body; without it, the row lands in the caller's default company, silently.

  **Always send the company:** `cross-company=true` on every URL plus `$filter=dataAreaId eq '…'` on reads, and `dataAreaId` in every POST body. The caller's default company isn't necessarily the one you expect (a user's default can be `DAT`).
- **A role scoped to some legal entities empties cross-company reads** (measured on 10.0.46, 2026-12-10, as a non-admin integration user whose only role was assigned to `usmf`): every `cross-company=true` collection read returned no rows, also with `$filter=dataAreaId eq 'usmf'`. A GET by key and a bound action with `cross-company=true` in `usmf` still worked, and so did reads without `cross-company` (the user's default company). Outside the scope, a POST was 403 and PATCH and DELETE were 400. So an integration that always sends the company needs its role **for every company** it serves; keep per-user company isolation in the client (`xpp-security` section 3).

## 4. Fields that aren't columns

| Kind | How | Read | Write | Filter/sort |
| --- | --- | --- | --- | --- |
| Computed column | `IsComputedField = Yes`, `ComputedFieldMethod` = static method returning SQL (`SysComputedColumn` helpers) | SQL, in the view | parse in `mapEntityToDataSource` | yes |
| Virtual field | `IsComputedField = No` | X++ `postLoad()` | X++ `mapEntityToDataSource()` | **no** |

Prefer computed columns: SQL computes them; virtual fields run row by row in X++. Data events don't fire for changes to virtual fields. [Computed] [Data events]

- **A computed column's SQL is written at database sync, and never after.** "The virtual column definition is static and is used when the entity is synchronized. After that, the X++ method isn't called at run time." [Computed] So:
  - A code-only deploy changes nothing: the column keeps its old SQL until the next sync that covers the view (`xpp-db-sync`).
  - **Check configuration keys in the method.** Learn: when the method throws, the sync "catches the exception, sets the value of that column to NULL, and logs a warning. To avoid hitting a NULL value, check configuration keys manually". [Computed] Observed on a 10.0.49 UDE (2026-12-17): `SysComputedColumn::returnField` refused a field whose configuration key is off, the sync log said that the view "can not be created in the database", the **older view stayed**, and the app showed blanks with no error. Use the field when its key is on, else a blank literal of the same type:

  ```xpp
  public static str revisionSql()
  {
      if (!isConfigurationkeyEnabled(configurationKeyNum(MyRevisionKey)))
      {
          return SysComputedColumn::returnLiteral('');
      }
      return SysComputedColumn::returnField(tableStr(MyEntity), dataEntityDataSourceStr(MyEntity, Item), fieldStr(MyItemTable, Revision));
  }
  ```

  - Test the method with the key off, and read the sync log for that text after every sync. An old answer from a changed column means the view wasn't rebuilt: read a row through OData, not the source.
- **No display methods.** An entity's fields are mapped fields, computed columns and virtual fields [Computed]; a table's display method can't be one. A value a form shows through a display method (a Business Central FlowField, for example) reaches OData as a computed column, or as a field of a data source you join for it. Plan that when you port the field, not when the client finds it missing.
- **A reference joined on a string key: publish `ISNULL(RecId, 0)`.** When the row holds a code (not a RecId) and the entity outer-joins the referenced table on it to publish that table's `RecId`, a code that names nothing (blank, renamed, deleted) gives NULL in SQL, not 0. X++ has no nulls and fills 0 in an outer join [Select], but OData filters the entity's SQL view: `$filter=<ref>RecId eq 0` misses those rows, and so does `eq ''` on the joined code [Filtering]. A review of a product's entities found the rows a blank-reference filter should return missing this way; the fix below has a SysTest for each such reference. Make the field a computed column, so it is 0 whenever no record has the code:

  ```xpp
  public static str customerRecIdSql()   // ComputedFieldMethod of an AxDataEntityViewUnmappedFieldInt64, EDT RefRecId
  {
      return strFmt('ISNULL(%1, 0)', SysComputedColumn::returnField(tableStr(MyEntity),
          dataEntityDataSourceStr(MyEntity, RefCustomer), fieldStr(MyCustomerTable, RecId)));
  }
  ```

  A reference held as a RecId needs no join for this: its own field is 0 when blank.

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
- **An action's parameters are fixed once a client calls it.** Leaving one out is refused ("Invalid number of parameters specified: 4 given, but 5 expected", observed on a 10.0.49 UDE), so a new parameter breaks every caller that doesn't send it. A default value doesn't help: every call then fails with "Ambiguous match found." (observed on 10.0.46). Publish a second action beside the first.
- **Give a screen that saves many rows one action that takes them all.** Every row written through OData costs its own time, also inside one changeset: 71 ms a PATCH for 100 PATCHes on a 10.0.49 sandbox. X++ wrote comparable rows in about a tenth of it. Above about 50 rows, people notice.
- **OData actions added through extensions aren't supported.** Put actions on entities you own. [OData]
- Measured on 10.0.46: a bound action is called as `POST /data/<set>(dataAreaId='usmf',id=<guid>)/Microsoft.Dynamics.DataEntities.<Action>` with a JSON body named after the X++ parameters (`{"pJsonText": "…"}`); `Microsoft.NAV.<Action>`, the unqualified name and the `(<guid>)` key form are 404. A non-void action answers 200 `{"@odata.context": "…#Edm.Boolean", "value": true}`. An error the action throws comes back as 400 with `innererror.message` "Exception occurred while executing action <Action> on Entity <entity>: <your message>".
- **Grant Invoke on every action.** The entity's privilege needs a method grant for each action a role may call: in `AxSecurityPrivilege`, under the entity's `AxSecurityDataEntityPermission`, an `AxSecurityDataEntityMethodPermission` with the method's name and `<Grant><Invoke>Allow</Invoke></Grant>`. Without it, a non-admin caller gets 403 "User is not authorized to invoke method <method> on view <View>" while reads of the same entity work (observed on a 10.0.46 dev environment, as an integration user). An administrator passes either way, so test actions as the integration user (`xpp-security`). The caller also needs Read on the entity itself. When a set is there for its actions only and nobody should list it, give the entity a range that no row meets, when all its actions are bound to the set: an action bound to a row must find that row first (reasoned, not tested).
- **Run the action in the record's company.** OData runs a bound action in the caller's session company, the user's default, even when the URL addresses another company's record with `cross-company=true` (observed on a 10.0.46 dev environment). Wrap the work: `changecompany(this.DataAreaId) { … }`, so reads, number sequences and writes inside it use the record's company.
- **A collection action** is a `public static` method with the attributes; it is called on the set, `POST /data/<set>/Microsoft.Dynamics.DataEntities.<Action>`, and with `SysODataCollectionAttribute('return', Types::Record, 'MyEntity')` it answers rows the platform serializes exactly as a read of the set (ETags, enums, dates; observed on a 10.0.46 dev environment). `MyEntity` is the entity's **object** name, which is what worked there. Learn describes the argument as "The public name of the OData resource that is contained in the collection" [OData]; with the public name it wasn't tried. F&O ignores `$select` on an action's answer: the action returns whole rows, and the caller keeps the fields it wants. `reference/odata-paging.md` has the keyset-paging action this enables.
- **A computed read (an API page over a temporary table) becomes a collection action.** Business Central fills some API pages from a temporary table when the page opens, from the request's `$filter`. An entity reads its SQL view, with no hook that fills rows first. Port such a page as an entity with the page's fields over a table of yours that stays empty (so `$metadata` and the contract have the set, and a GET answers 200 with no rows), plus a collection action bound to the set that fills the rows and returns them:

  ```xpp
  [SysODataActionAttribute('myRead', false),
   SysODataCollectionAttribute('return', Types::Record, 'MyEntity')]
  public static List myRead(DataAreaId company, str filter) { ... }   // POST /data/<set>/Microsoft.Dynamics.DataEntities.myRead {"company", "filter"}
  ```

  Observed on a 10.0.46 dev environment: `$metadata` binds it to `Collection(<entity type>)`, the answer is `{"value": [...]}` with the entity's field names, and 650 rows took 567 ms (median of 5). The client maps its GET to the action and applies `$orderby`, `$top`, `$skip` and `$select` to the answer itself. In the action:
  - apply the request's filter to the read that feeds the rows, before any cap: filtering only the filled rows drops the rows the caller asked for when other rows fill the cap first;
  - build the rows in memory and map them to entity records through a field map made once per call (a lookup by name per row took 1.94 s for the same 650 rows);
  - check the caller's company and role, as every action does, and grant Invoke on the action in the privilege that reads the set (`xpp-security`).

  Keep the rows off SQL where you can: `xpp-performance` has the in-memory buffer.
- Treat an action called on its own as an **outermost runner**: retry a duplicate key there, at transaction level 0 and only when nothing was committed since the action began (`xpp-custom-services` section 4), and keep the rethrow branch for `appl.ttsLevel() != 0` (`xpp-conventions-classes`, Transactions). Whether OData calls an action at level 0 isn't measured; with both branches the code is right either way. Inside a `$batch` changeset it isn't outermost: the changeset is all or nothing (section 9), so treat the action as running inside a transaction, and let the changeset fail as a whole.

## 6. What OData does on each call

Create: `clear`, `initValue`, set fields, `validateField`, `defaultRow`, `validateWrite`, `write`. Update: `forUpdate`, `reread`, then the same. Delete: `forUpdate`, `reread`, `checkRestrictedDeleteActions`, `validateDelete`, `delete`. Put defaulting and validation there so OData and data management behave the same. [OData] [Validations]

Supported: `$filter` (`eq ne gt ge lt le and or not`, arithmetic, `*` wildcard for contains; **no `has`, no `in`**), `$count`, `$orderby`, `$skip`, `$top`, `$expand` (first level only), `$select`, batch with changesets (atomic), server paging up to 10,000. Enum literal: `Microsoft.Dynamics.DataEntities.NoYes'Yes'` (`eq`/`ne` only). No array fields. [OData]

Throttling: service protection limits answer HTTP 429 with `Retry-After`; clients must wait and retry. [Limits]

**What a client reads back is up to your entity** (observed on 10.0.49 UDEs):

- **A POST answers the buffer it was sent**, not the row the table's `insert()` wrote, so a value set there (an ID, a number, a total) comes back empty or old. In the entity's `insertEntityDataSource`, after `super`/`next`, read the row again and map it.
- **`postLoad` also runs on a write, before the request's values are set**, for a POST too. A virtual field it fills then looks like a field the client sent, and your write code acts on it. Mark what `postLoad` fills as not set (`fieldState`), and test a PATCH that names another field only.
- **Don't let `postLoad` or an upper-casing change a key that is `AllowEdit = No`**: F&O sees a changed key and refuses every PATCH of the row with 403.

Section 9 has what OData actually did on 10.0.46, including the parts that answer 200 and do nothing.

## 7. Change tracking

- **SQL change tracking**, switched on per entity in Data management (primary table, entire entity, or a custom query): incremental exports. Deletes are tracked only for BYOD and the root data source. [SQL CT]
- **Row version change tracking**: `Allow Row Version Change Tracking = Yes` on every table of the entity and on the entity (adds `SysRowVersion`); used for incremental sync through Dataverse and required by data archival, Synapse integration, mobile offline and relevance search. Rules: no custom change-tracking query, only table data sources, immutable join columns, outer joins or inner joins with a cascade/restricted delete. [Row version]
- **Data events** (create/update/delete per entity, delivered like business events) need the Power Platform integration and fire only for entities backed by tables. Budget: 5,000 events per 5 minutes, 50,000 per hour per environment. [Data events]

## 8. Security, build, verify

- Each public entity needs privileges per integration mode (`DataServices` for OData, `DataManagement` for import/export) in a duty: `xpp-security`. Entities don't support XDS policies. [Security]
- Entities are SQL views and staging tables are tables: build, then **sync the database** (`xpp-build`, `xpp-db-sync`; on UDE, `fno-ude`). After deploying, *Data management > Framework parameters > Entity settings > Refresh entity list*: Learn requires it after a code package lands where data management is already used [Overview]. Until it runs, Data management doesn't list the new entity, and an import or export of it fails. It runs as a batch job: 21 and 27 minutes on two 10.0.49 UDEs (observed; `fno-ude` section 4 has the scripted step). [Build] [Overview]
- **Raise the model's version in the merge that changes what clients can call**: a set, field or action added or removed, or a set whose key or company handling changes. A client that supports several versions of your model has nothing else to tell them apart by, and one unknown field in a `$select` is a 400. `python ${CLAUDE_PLUGIN_ROOT}/scripts/xpp-model-version.py --base <ref>` compares a branch with its base and exits 1 when a public entity, field, action or service operation came or went under the old number; a changed key or parameter it can't see.
  - When an entity publishes the version as a computed column, the new number is new SQL: **that release needs a database sync even when nothing else does** (section 4). After the deploy, read the number through OData and compare it with the Descriptor.
- Prove the contract: `fno-contract-tests` runs the same suite against the reference API and this entity. The build, sync, AOS recycle and OData loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); a new entity answers OData after the recycle and the `$metadata` rebuild (about 2 minutes).

## 9. Measured on 10.0.46 (not Learn)

Measured on 2026-12-10 on a 10.0.46 dev VM (platform 7.0.7778.29) against a custom company entity keyed on a GUID, about 100 calls at 70–110 ms each, then re-measured the same day for paging (also over 44,147 rows of a standard entity), `/$count` and a non-admin integration user. The string comparisons and the query-string limit were observed on the same VM on 2026-12-11 and 12, while building a product's entities and its client. Learn doesn't describe most of this; where it does, it agrees. `fno-contract-tests` has the adapter rule for each.

- **Keys and company:** the key is `(dataAreaId, id)`; other companies need `cross-company=true`, and a role scoped to some companies empties `cross-company=true` collection reads (sections 2 and 3).
- **Answers 200, does nothing.** These are the dangerous ones:
  - `$apply=groupby(…)` is ignored: the response is the plain rows.
  - A client-built `$skiptoken` is ignored: the response is page 1 again, so a cursor loops. GUIDs can't be compared (`id gt <guid>` is 400), so there's no keyset paging on `id`.
  - With `Prefer: odata.maxpagesize=<n>`, following `@odata.nextLink` **without sending `Prefer` again loses rows**: F&O writes `$skip=<n>&$top=<n>` into the link, and the page fetched without `Prefer` comes back with no further link (4 of 7 rows, no error).
  - In a multipart `$batch`, writes **outside a changeset** answer 204 and write nothing.
- **Paging:** following `nextLink` is safe with no `Prefer` (server-driven pages of 10,000: 44,147 rows in 5 pages, `nextLink` with `$skip=10000&$top=10000`, total equal to `@odata.count`, no key twice), or with `Prefer` sent again on every page (7 of 7). That holds while nobody adds or deletes a row: the link is `$skip` underneath, so a set that changes during the walk needs keyset paging (`reference/odata-paging.md`). The conservative option is explicit paging: a stable `$orderby` (a natural key, then the key) plus `$top` and `$skip`, until a page comes back short.
- **Batch:** no JSON `$batch` (400 "The batch request must have 'multipart/mixed' as the media type"). A changeset is **all or nothing**: when its second request fails, the first is rolled back and the changeset answers one 500 with the error. **The order inside it isn't yours to choose:** a DELETE ran before the POST sent ahead of it, and the rows of a PUT or PATCH were read before the earlier requests had run, so a request whose row an earlier one changed failed with an update conflict (observed on a 10.0.49 UDE). Learn's F&O page says only that a changeset is "a single atomic unit" [OData]; the promise to run requests "sequentially in the order you specify" is Dataverse's [Dataverse batch]. Send dependent writes as one action, or in separate calls. Content-ID references (`PATCH $1`) are 400 "Invalid URI".
- **Filters:** `contains`, `startswith`, `endswith`, `tolower` and `in` are all 400. `eq` with `*` wildcards works and is case-insensitive (`'*abc*'`, `'abc*'`, `'*abc'`); a literal `*` can't be searched.
- **No `gt`/`ge` on strings** (observed 2026-12-11 on three custom entities): `$filter=code gt '<last>'` and `ge` are 400 "The type 'System.String' for the query operator is not Queryable!" on every string field, and an `eq` value isn't read as a range (`eq '>X'` and `eq 'X..'` give 0 rows). With GUIDs refused too, **keyset paging needs a server-side action**: `reference/odata-paging.md` has the action, its contract with the client, and what a list's order costs.
- **A query string over 2,048 bytes is a 404 with an empty body** (observed on a 10.0.46 dev environment: 2,048 bytes answered 200, 2,049 answered 404, in about 10 ms, with no OData error). The front end's IIS request filtering refuses it before F&O sees the request: `maxQueryString` defaults to 2,048 bytes, and IIS answers the client with HTTP 404 and logs sub-status 404.15, *Query String Too Long* [IIS limits]. Measure the query string encoded, as it goes on the wire. Long `or` chains hit it first, since there is no `in`. Send such a read as a `GET` part inside a multipart `$batch`, where the URL travels in the body, and read the part's answer. Not measured on a UDE.
- **Counts:** `/$count` works: 200 with a bare number (the body starts with a UTF-8 byte-order mark), also with a wildcard `$filter` and with `Accept: text/plain`. `$count=true` works too (`?$count=true&$top=0` for a count). The 400 first measured on `/$count` came from a `startswith` in its filter.
- **Filter literals:** a NoYes field against a text (`eq 'Yes'`) and a GUID field against a quoted value are 400; `eq null` is 400 too.
- **Other options:** `$schemaversion` and `Data-Access-Intent` are accepted and ignored. Plain `$expand` works. Nested options (`$expand=X($select=…)`) are 400 on 10.0.46; on 10.0.49 `$select` inside it is 200. **A second level is 400 only once a nested row exists** (observed on 10.0.49), so an empty environment hides it: test it with data. Learn: "only first-level expansion is supported". [OData]
- **PUT fails on any entity with a read-only field:** 403 "update not allowed for field '<field>'", whatever body you send. Audit fields and a GUID with `AllowEdit = No` make every entity like that: update with PATCH.
- **PATCH answers 204 with no body**, also with `Prefer: return=representation`. Re-read the row when the caller needs it. A stale `If-Match` ETag is 412; PATCH and DELETE without `If-Match` also work.
- **Strings longer than the field are cut silently** (201, value truncated). The value is cut when it's assigned, so X++ validation never sees the overflow: check lengths in the client or adapter before the write, or give the field more room than the contract allows and check the length in X++.
- **The same goes for base64** in a string field: the file arrives cut, with a 201.
- **A memo field (a string without a length) can be read and written whole, but not searched:** a filter with `*` or `ne` answers no rows and no error; `eq` with the full text works (observed on 10.0.49). Publish a second, read-only field with its first characters when clients search it.
- **Two writes of one row at the same moment:** one of them is 409 (observed on 10.0.49). Read the row again, then decide.
- **No media streams:** `$metadata` has no entity type with `HasStream` and no `Edm.Stream` property. Attachments and pictures need a custom service (`xpp-custom-services`).
- **`$expand` needs a field.** The relation it follows must be built on fields the entity publishes; add the key as a field of the entity when it's missing.
- **Names:** case-sensitive in URLs and `$select` (`/data/Widgets` is 404 when the set is `widgets`; `$select=Code` is 400 when the field is `code`). Standard entities already own some public names, compared **case-insensitively**: an entity with such a name builds and syncs, but is missing from OData ("Cannot find corresponding entity type"). Field names `createdBy`, `createdDateTime`, `modifiedBy`, `modifiedDateTime`, `tableId`, `recId`, `recVersion`, `partition` and `dataAreaId` are taken too, and X++ keywords (`date`, `default`, `class`) don't compile as field names. Check `$metadata` before choosing a name, and prefix entity sets when in doubt.
- **Enums:** the wire value is the enum value's name, both ways. An X++ enum value can be named `Work_x0020_Order`, matching Business Central's `_xHHHH_` escapes; the caption (`'Work Order'`) is 400. In `$filter` a plain string is 400 ("incompatible types"); use `Microsoft.Dynamics.DataEntities.<Enum>'<Value>'`.
- **Dates:** date fields are `Edm.DateTimeOffset` at 12:00 UTC (`2015-01-15T12:00:00Z`). A blank date is `1900-01-01T12:00:00Z`, and a filter on `0001-01-01T00:00:00Z` matches blank rows too. `null` for a date in a write is 400: send `1900-01-01T12:00:00Z` to empty it. `ModifiedDateTime` mapped as `systemModifiedAt` has **second** precision: `gt <mark>` misses rows written in the same second, `ge` includes them. `CreatedBy` is the F&O user ID (a string such as `Admin`), not a GUID.
- **Errors:** a failed write is `{"error": {"code": "", "message": "An error has occurred.", "innererror": {"message": "Write failed for table row of type '<Entity>'. Infolog: …", "type": "…AxODataWriteException", "stacktrace": "…"}}}`. An unknown property in the body is 400 with a generic message ("Exception has been thrown by the target of an invocation"). A routing 404 is `{"Message": "No HTTP resource was found …"}`; an unknown key is a 404 with an empty body; a bad batch is Web API's `{"Message", "ExceptionMessage", "StackTrace"}`. The stack trace was exposed on the dev box; check a sandbox before relying on it either way.
- **Size:** `$metadata` was 51.7 MB with 4,464 entity sets, rebuilt on the first call after each AOS recycle (about 2 minutes). Never fetch it per request.
- **Custom services ignore the URL's company:** they run in the caller's default company (`xpp-custom-services`).

## References (Microsoft Learn, read 2026-12-10)

- [Dataverse batch] Execute batch operations by using the Web API (Dataverse; read 2026-12-24): https://learn.microsoft.com/power-apps/developer/data-platform/webapi/execute-batch-operations-using-web-api
- [Overview] Data entities overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-entities
- [Design] Design principles and best practices for data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/design-best-practices
- [Build] Build and consume data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/build-consuming-data-entities
- [OData] Open Data Protocol (OData): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
- [Cross-company] Cross-company behavior of data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/cross-company-behavior
- [Computed] Computed columns and virtual fields: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-entity-computed-columns-virtual-fields
- [Validations] Validations, default values, and unmapped fields: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/validations-defaults-unmapped-fields
- [Select] Select statement (X++ has no nulls; outer joins fill default values; read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-select-statement
- [Filtering] Filtering options (`""` doesn't match NULL; read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/filtering
- [SQL CT] Enable SQL change tracking for data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/entity-change-track
- [Row version] Row version change tracking: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/rowversion-change-track
- [Data events] Data events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/data-events
- [Security] Security and data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/security-data-entities
- [Limits] Service protection API limits: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/service-protection-api-limits
- [IIS limits] Request Limits `<requestLimits>` (IIS; `maxQueryString` default 2048, sub-status 404.15): https://learn.microsoft.com/iis/configuration/system.webserver/security/requestfiltering/requestlimits/
- [Batch OData] Batch OData API: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-odata-api
- [DM API] Data management package REST API: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/data-management-api
- [Events dev] Business events developer documentation: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [BC salesInvoice] Business Central salesInvoice resource (bound actions): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/resources/dynamics_salesinvoice
