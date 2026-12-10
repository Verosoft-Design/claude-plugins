---
name: fno-contract-tests
description: Run one API contract test suite against a reference Business Central API and a Dynamics 365 F&O environment, so a client that works on one works on the other - contract file, target profiles, the adapter differences (base URL, auth, company, keys, action namespace, enums, custom services, events), what to assert, and how to run it per agent environment. Use when moving an API from Business Central to F&O, when a data entity or custom service must match an existing API, or before telling a client team it can switch.
argument-hint: "[contract file] [targets: bc, fno or both]"
---

# Contract tests: one suite, two back ends

The client keeps one API. The suite proves it: the **same test cases** run against the reference (Business Central) and the new back end (F&O), and every difference is either fixed in F&O or written down as an adapter rule the client already handles. Nothing here is specific to one product.

## 1. The contract file

One JSON file, in the client or integration repo, that both sides read. `reference/api-contract.example.json` shows the shape:

- `entities[]`: `entityName` (singular), `entitySetName` (plural), `key`, `companyScoped`, `fields` (name → OData type or `enum:<name>`), `readOnly`, bound `actions`.
- `enums`: wire values per enum (the strings that appear in JSON).
- `services[]`: operations with request and response shapes (what was a SOAP or unbound codeunit call in BC).
- `actions`: unbound action names, if any.

Point the F&O repo's `.fno-xpp.json` at it (`"contract": "<relative path>"`) and the XML lint checks every public entity's names (XPP020) and OData action names (XPP021) on each edit. The lint reads only the names; the suite reads everything else. An OData `$metadata` file from BC works as a names-only contract too.

**Generate the first version from BC**: read BC's `$metadata` for the API (entity types, sets, keys, properties, enum members, bound actions) and the custom API page definitions; add the service shapes by hand.

## 2. Targets

A profile per environment, outside the public repo or with values from environment variables. No hostnames, tenant IDs or secrets in committed files.

| Setting | Business Central | F&O |
| --- | --- | --- |
| Base URL | `https://api.businesscentral.dynamics.com/v2.0/<environment>/api/<publisher>/<group>/<version>/`; Learn also lists a direct-tenant form, `…/v2.0/<tenant domain>/<environment>/api/…`. Learn's service-to-service sample uses the first form and names the tenant only in the token request | `https://<environment>/data/` |
| Auth | OAuth 2.0 against the BC API; service-to-service with a Microsoft Entra app needs no user licence | OAuth 2.0, resource = environment URL **without trailing slash**; the Entra app registered in *Microsoft Entra applications* with a service account user |
| Company | path segment `companies(<company id>)/` | `cross-company=true` plus `$filter=dataAreaId eq '<company>'` on reads; `dataAreaId` in the body on create |
| Entity URL | `…/companies(<id>)/<entitySetName>(<id>)` | `/data/<PublicCollectionName>(<key fields>)`, every key field the entity declares (company entities include `dataAreaId`): read `$metadata` |
| Bound action | `POST …/<set>(<id>)/Microsoft.NAV.<action>` | `POST /data/<set>(<keys>)/Microsoft.Dynamics.DataEntities.<action>` |
| Custom operation | OData V4 unbound action or SOAP codeunit | `POST /api/services/<group>/<service>/<operation>` with a JSON body |
| Enum in `$filter` | per BC's OData rules | `Microsoft.Dynamics.DataEntities.<Enum>'<Member>'`, `eq`/`ne` only |
| `$filter` functions | `contains`, `startswith` and the other OData functions BC supports | no functions: "contains" is a wildcard, `Field eq '*text*'`; `in` and `has` aren't supported. Translate in the adapter, or keep the client's filters to `eq`/`ne`/`gt`/`ge`/`lt`/`le`/`and`/`or`/`not` |
| `$expand` | per BC's OData rules | first level only: no nested `$expand` |
| Events | webhook subscription with handshake | business event or data event to an endpoint the test owns |

Each difference in this table lives in **one adapter** per target. Test cases never contain URLs, namespaces or company syntax. [BC endpoints] [BC S2S] [BC custom API] [BC bound actions] [F&O OData] [F&O custom services] [F&O endpoints]

## 3. What each case asserts

For every entity in the contract:

1. **Metadata:** entity type and set exist with the contract's names; key properties; every contract field exists with the same name, case and type; enum members match the contract's wire values; bound actions exist.
2. **Read:** list with `$top`, `$select`, `$filter` on the fields the client filters on, `$orderby`; get by key; a missing key returns 404 on both.
3. **Create:** minimal valid body → 201; generated fields (`id`, numbers, timestamps) come back; a body **without `id`** and a body **without the number** still create the record and return both (F&O assigns them before `validateWrite`, see `xpp-data-entities` and `xpp-number-sequences`); a body missing a mandatory field fails on both, and the error the client shows is usable on both.
   - **Dependent fields:** for every field whose BC `OnValidate` sets other fields, write it through the API and check those fields were set. F&O's OData never calls `modifiedField` (`al-to-xpp-porting`).
4. **Update:** `PATCH` with the `@odata.etag` the read returned (`If-Match`); a stale ETag is rejected on both.
5. **Delete**, if the client deletes.
6. **Actions and services:** same inputs, same observable result (state change, response shape). For services, compare the JSON response key by key against the contract.
7. **Company isolation:** a record created in company A is not returned when reading company B.
8. **Events:** the client-visible signal arrives (webhook notification on BC, business event on F&O) and carries enough to re-read the record.

Compare **shapes and behaviour, not values** that legitimately differ: GUIDs, numbers from a series or sequence, timestamps, ETags. Normalise those in the adapter; flag everything else.

## 4. Running it

- Same suite, `--target bc`, then `--target fno`, then a diff of the two result files. Run BC first: it's the reference, so a BC failure means the test is wrong.
- **One environment per agent lane:** each lane's profile points at its own F&O environment (`fno-ude`) and its own BC sandbox or company. Never share a company between lanes: tests create and delete data.
- Seed data through the API itself in a setup step, and delete it in teardown, so runs don't depend on demo data.
- Throttling: F&O answers 429 with `Retry-After`; the adapter waits and retries, and treats a BC 429 the same way. Keep the suite small enough to run after each F&O deploy.
- First call after an F&O deploy or AOS restart is slow (metadata warm-up); warm up before timing anything. [F&O OData]

## 5. Reading the results

| Result | Meaning | Action |
| --- | --- | --- |
| passes on both | contract holds | ship |
| fails on BC only | the test is wrong, or BC changed | fix the test or the contract |
| fails on F&O only, name or shape | F&O is wrong | fix the entity/service; the lint should already have flagged names |
| fails on F&O only, behaviour | logic gap | fix in X++, add a SysTest for it |
| differs by design (keys, company, events) | adapter rule | write it in the adapter and tell the client team |

Report: targets, contract version, cases run/passed/failed per target, and every adapter rule added. The F&O build, sync and deploy loops this depends on are **verified: pending**.

## References (Microsoft Learn, read 2026-12-10)

- [BC endpoints] API endpoints for Business Central: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/endpoints-apis-for-dynamics
- [BC S2S] Using service-to-service authentication: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/administration/automation-apis-using-s2s-authentication
- [BC custom API] Develop a custom API: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-develop-custom-api
- [BC bound actions] OData V4 bound actions: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-creating-and-interacting-with-odatav4-bound-action
- BC web service authentication: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/webservices/web-services-authentication
- BC webhooks: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/dynamics-subscriptions
- [F&O OData] Open Data Protocol (OData): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
- [F&O custom services] Custom service development: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/custom-services
- [F&O endpoints] Service endpoints overview (authentication): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/services-home-page
- F&O cross-company behavior: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/cross-company-behavior
- Service protection API limits (F&O): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/service-protection-api-limits
