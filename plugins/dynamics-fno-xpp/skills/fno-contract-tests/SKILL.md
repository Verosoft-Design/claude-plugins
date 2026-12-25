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

- **Prefixed names.** Standard F&O entities already own names such as `Customers`, so many models publish the contract's names with a prefix. Set `"contractPrefix": "cto"` and the lint expects `ctoWidget` and `ctoWidgets` for the contract's `widget` and `widgets`; the adapter adds the same prefix. Actions and fields keep the contract's names.
- **What only F&O has** (a keyset-paging action, an extra read set) doesn't belong in the reference's contract. Put it in a second file and list both: `"contract": ["api/contract.json", "api/fno-only.json"]`. The lint reads them as one; the suite runs the first on both targets and the second on F&O only. `reference/api-contract.fno-only.example.json` shows the second file:
  - **names without the prefix**, as in the first file: `contractPrefix` is added to the names of both, so `ctoWidget` there would be expected as `ctoCtoWidget`;
  - an action that only F&O has on an entity the reference also has: the entity's name and `actions`, without a set name;
  - an entity that only F&O has: its name and set name;
  - one entity with a different set name in each file is refused (XPP020, a warning), and no name is checked until that's fixed.

**Generate the first version from BC**: read BC's `$metadata` for the API (entity types, sets, keys, properties, enum members, bound actions) and the custom API page definitions; add the service shapes by hand.

## 2. Targets

A profile per environment, outside the public repo or with values from environment variables. No hostnames, tenant IDs or secrets in committed files.

F&O cells marked **(m)** were measured on 2026-12-10 on a 10.0.46 dev VM (platform 7.0.7778.29), about 100 calls against a custom company entity keyed on a GUID, then re-measured the same day for paging (also over 44,147 rows of a standard entity), `/$count` and a non-admin integration user; string comparisons, action grants and the query-string limit were measured on the same VM on 2026-12-11 and 12. They aren't from Learn. `xpp-data-entities` section 9 has the details.

| Setting | Business Central | F&O |
| --- | --- | --- |
| Base URL | `https://api.businesscentral.dynamics.com/v2.0/<environment>/api/<publisher>/<group>/<version>/`; Learn also lists a direct-tenant form, `…/v2.0/<tenant domain>/<environment>/api/…`. Learn's service-to-service sample uses the first form and names the tenant only in the token request | `https://<environment>/data/` |
| Auth | OAuth 2.0 against the BC API; service-to-service with a Microsoft Entra app needs no user licence | OAuth 2.0, resource = environment URL **without trailing slash**; the Entra app registered in *Microsoft Entra applications* with a service account user. (m) On a dev environment the az CLI's delegated token for a user works for OData, custom services and the web client, with no app registration |
| Company | path segment `companies(<company id>)/` | (m) the caller's **default company** unless `cross-company=true`, and silently: reads return nothing, a GET by key is 404, PATCH and DELETE are 400. Send `cross-company=true` on every URL, `$filter=dataAreaId eq '<company>'` on reads, `dataAreaId` in POST bodies; the adapter maps company GUID → `dataAreaId`. (m) The integration user needs its role **for every company**: with the role scoped to one company, every `cross-company=true` collection read returned no rows, also for that company (`xpp-security`) |
| Entity URL | `…/companies(<id>)/<entitySetName>(<id>)` | (m) `/data/<set>(dataAreaId='<company>',id=<guid>)`: every key field (company entities include `dataAreaId`). `(<guid>)` and `(id=<guid>)` are 404; `$filter=id eq <guid>` works |
| Names | case-insensitive | (m) case-sensitive: a set or field in another case is 404 or 400. Standard entities own some names, compared case-insensitively: a clashing entity builds and syncs but is missing from OData. Prefix the sets, or keep a rename table in the adapter |
| Bound action | `POST …/<set>(<id>)/Microsoft.NAV.<action>` | (m) `POST /data/<set>(<keys>)/Microsoft.Dynamics.DataEntities.<action>`, body named after the X++ parameters; `Microsoft.NAV.` and unqualified names are 404. A non-void action answers `{"value": …}`. (m) A non-admin caller needs an Invoke grant on the method in its privilege, else 403 "User is not authorized to invoke method …"; `$select` on the answer is ignored (the adapter drops the extra fields); the action runs in the caller's default company unless its X++ changes to the record's (`xpp-data-entities` section 5) |
| Custom operation | OData V4 unbound action or SOAP codeunit | `POST /api/services/<group>/<service external name>/<operation>`, one JSON member per X++ parameter. (m) It runs in the caller's default company whatever the URL says: pass the company as a parameter (`xpp-custom-services`) |
| Enum in a body | member names, with `_xHHHH_` escapes (`Work_x0020_Order`) | (m) the same, when the X++ enum value carries that name; the caption is 400 |
| Enum in `$filter` | `type eq 'Transfer'` | (m) a plain string is 400; `Microsoft.Dynamics.DataEntities.<Enum>'<Member>'`, `eq`/`ne` only |
| `$filter` functions | `contains`, `startswith`, `in` and the other functions BC supports | (m) `contains`, `startswith`, `endswith`, `tolower` and `in` are 400. Rewrite: `contains(tolower(x),'abc')` → `x eq '*abc*'` (wildcard `eq` is case-insensitive), `startswith` → `'abc*'`, `endswith` → `'*abc'`, `in` → an `or` chain. (m) Comparisons: `gt`/`ge`/`lt`/`le` on a string field are refused (`gt` and `ge` measured: 400 "The type 'System.String' for the query operator is not Queryable!"); on dates they work (`gt`/`ge` measured on `systemModifiedAt`); on numbers, not measured. Or keep the client's filters to `eq`/`ne`/`and`/`or`/`not` plus date comparisons |
| Count | `/$count`, `$count=true` | (m) both work. `/$count` is 200 with a bare number (the body starts with a UTF-8 byte-order mark), also with a wildcard `$filter`; `?$count=true&$top=0` gives `@odata.count`. A function in the filter (`startswith`) makes either one 400 |
| `$apply` | aggregation (`groupby`) | (m) **ignored: 200 with the plain rows.** The adapter answers "not supported" without calling |
| `$expand` | per BC's OData rules | first level only; (m) nested options (`$expand=X($select=…)`) are 400 on 10.0.46: apply them client-side. A second level is 400 only when a nested row exists: run the case with one |
| Paging | server `$skiptoken`; a client-built `$skiptoken` as a cursor | (m) F&O's `@odata.nextLink` carries `$skip`/`$top`. **Server-driven paging (no `Prefer`) is sound:** 44,147 rows in 5 pages of 10,000, total = `@odata.count`, no key twice. **With `Prefer: odata.maxpagesize=N`, send `Prefer` again on every page:** without it, the next page comes back with no `nextLink` and the rest is lost with no error (4 of 7 rows); with it, all 7. A client `$skiptoken` is **ignored: page 1 again**, and `id gt <guid>` is 400. The conservative option: a stable `$orderby` (a natural key, then the key) plus `$top` and `$skip`, until a page comes back short (7 of 7). Keyset paging by a string key (`<key> gt '<last>'`) needs a collection action that reads the page in X++; the adapter maps the request to it (`xpp-data-entities` section 9) |
| URL length | not measured | (m) a query string over 2,048 bytes is **404 with an empty body** (IIS `maxQueryString`, before F&O sees it). Long `or` chains reach it first. The adapter sends such a `GET` as the only part of a multipart `$batch` and answers with the part |
| Batch | JSON `$batch` with `dependsOn`; requests before a failure stay committed | (m) `multipart/mixed` only (JSON is 400). A changeset is **all or nothing**, and a DELETE in it ran before an earlier POST (`xpp-data-entities` section 9): cover a save that deletes one line and adds another. Writes **outside a changeset answer 204 and write nothing**. Content-ID references are 400. Put every write in a changeset, or send requests one by one for BC's semantics |
| Update | `PUT` with `If-Match: *` | (m) PUT is 403 on any entity with a read-only field; PATCH works but answers **204 with no body**, also with `Prefer: return=representation`: re-read when the client needs the row. A stale ETag is 412 |
| String too long | error | (m) **cut silently** (201): the adapter checks lengths from the contract before writing |
| Dates | `Edm.Date`; blank `0001-01-01` | (m) `Edm.DateTimeOffset` at 12:00 UTC; blank `1900-01-01T12:00:00Z`. Read: strip the time, map 1900-01-01 → 0001-01-01. Write: `YYYY-MM-DDT12:00:00Z` |
| Delta (`systemModifiedAt`) | millisecond precision | (m) second precision: `ge` and de-duplicate |
| Media | streams through `@odata.mediaEditLink` | (m) none: no `HasStream`, no `Edm.Stream`. A custom service carries the bytes |
| Errors | `{"error": {"code", "message"}}` | (m) `{"error": {"code": "", "message": "An error has occurred.", "innererror": {"message": "Write failed for table row of type '<Entity>'. Infolog: …"}}}`; a routing 404 is `{"Message": …}`, an unknown key a 404 with an empty body. The adapter normalises to the client's shape |
| Events | webhook subscription with handshake | business event or data event to an endpoint the test owns; no OData webhooks |

Each difference in this table lives in **one adapter** per target. Test cases never contain URLs, namespaces or company syntax. [BC endpoints] [BC S2S] [BC custom API] [BC bound actions] [F&O OData] [F&O custom services] [F&O endpoints]

## 3. What each case asserts

**Expected results are per target.** Give every case one of these outcomes, so a red line always means something to do:

| Outcome | When |
| --- | --- |
| pass, fail | compared with the contract |
| known difference | F&O answers differently on purpose. The case names the decision, and **fails when the difference goes away** |
| F&O only | the reference has no such case |
| setup | the environment lacks what the case needs (a vendor, a posting profile, a running batch job): not a pass |
| skipped | not run, with the reason |

For every entity in the contract:

1. **Metadata:** entity type and set exist with the contract's names; key properties; every contract field exists with the same name, case and type; enum members match the contract's wire values; bound actions exist.
2. **Read:** list with `$top`, `$select`, `$filter` on the fields the client filters on, `$orderby`; get by key; a missing key returns 404 on both. **Page through more rows than one page holds** and count them against `$count=true`: on F&O, following `nextLink` without sending `Prefer: odata.maxpagesize` again loses rows silently.
3. **Create:** minimal valid body → 201; generated fields (`id`, numbers, timestamps) come back; a body **without `id`** and a body **without the number** still create the record and return both (measured on 10.0.46 for a non-mandatory GUID set in the table's `insert()`; see `xpp-data-entities` and `xpp-number-sequences`); a body missing a mandatory field fails on both, and the error the client shows is usable on both. A string one character over the field's length fails on BC; on F&O it's cut silently, so this case proves the adapter's length check.
   - **Dependent fields:** for every field whose BC `OnValidate` sets other fields, write it through the API and check those fields were set. F&O's OData never calls `modifiedField` (`al-to-xpp-porting`).
4. **Update:** `PATCH` with the `@odata.etag` the read returned (`If-Match`); a stale ETag is rejected on both (412 on F&O). Re-read the row to check the change: F&O's PATCH answers with no body.
5. **Delete**, if the client deletes.
6. **Actions and services:** same inputs, same observable result (state change, response shape). For services, compare the JSON response key by key against the contract.
7. **Company isolation:** a record created in company A is not returned when reading company B.
8. **Events:** the client-visible signal arrives (webhook notification on BC, business event on F&O) and carries enough to re-read the record.
9. **Refusals:** the client's common mistakes answer 4xx with a text the client can show, and write nothing: read the records back.
10. **Documents that post** (orders, receipts, journals): the answer, then the document, its lines and its inventory or ledger effect. Repeat the call with the same request key and expect one document, not two. Compare quantities in the unit the line was bought in.

Compare **shapes and behaviour, not values** that legitimately differ: GUIDs, numbers from a series or sequence, timestamps, ETags. Normalise those in the adapter; flag everything else.

**Assert results, not status codes.** On F&O, `$apply`, a client `$skiptoken` and writes outside a changeset answer 200 or 204 and do nothing, and following `nextLink` without sending `Prefer: odata.maxpagesize` again dropped rows without an error (measured). Each case checks the data: the aggregate's values, a second page with different rows, every row counted across pages, a written row read back.

**Test the test.** A check that can't fail proves nothing: run the leftovers check once against a record left on purpose, and each "nothing written" case once against a version that writes.

## 4. Running it

- Same suite, `--target bc`, then `--target fno`, then a diff of the two result files. Run BC first: it's the reference, so a BC failure means the test is wrong.
- **One environment per agent lane:** each lane's profile points at its own F&O environment (`fno-ude`) and its own BC sandbox or company. Never share a company between lanes: tests create and delete data.
- Seed data through the API itself in a setup step, and delete it in teardown, so runs don't depend on demo data. **Touch only what this run created**, by the codes it used: never "the first open order". End with a leftovers check that lists what the run couldn't delete. Some documents need more than a delete. A submitted requisition must be recalled first, then deleted once it reads Draft; an approved one can only be cancelled, and a confirmed order stays too. Cancel those, or cover them with a SysTest and say so (`xpp-purchasing-inventory`, section 5).
- One call by hand, to debug a case: take a token (`az account get-access-token --resource "$FNO_URL" --query accessToken -o tsv` on a dev environment) and pass the header through a file descriptor, so the token stays out of the command line and the shell history: `curl -sS -H @<(printf 'Authorization: Bearer %s\n' "$token") "$FNO_URL/data/<set>?\$top=5&cross-company=true"`.
- Throttling: F&O answers 429 with `Retry-After`; the adapter waits and retries, and treats a BC 429 the same way. Keep the suite small enough to run after each F&O deploy.
- First call after an F&O deploy or AOS recycle is slow: OData rebuilds `$metadata` (about 2 minutes on the 10.0.46 dev VM, 51.7 MB; on a 10.0.49 UDE the first call to a new entity took 54.3 s after the first deploy and 28.4 s after a code-only one). Warm up before timing anything, and before the run: a client that waits 120 s can time out on the first posting after a deploy (`fno-ude` section 5). Rerun a 502 or 504 once and report both runs; after that a call takes 70–110 ms on the dev VM and a GET 0.40–0.53 s on the UDE. [F&O OData]
- **The client's own app as the caller.** Run the suite as the Entra app the real client uses, mapped to a service account holding only the integration role and System user, so a missing grant fails here rather than in production. `scripts/fno-service-account.py` sets that up in one environment, idempotently, with the admin's Azure CLI sign-in: it creates the F&O user (`SystemUsers`, with the language fields F&O requires), gives it exactly the `--role` roles plus *System user*, which F&O gives every new user and the script always keeps (`xpp-security` section 3), and removes the rest, maps the app in *Microsoft Entra applications* (`SysAADClients`), and with `--check '<path>'` calls the environment once as the app. It reads the app's ID from a credentials file and never prints the ID or the secret. It stops before changing a user that isn't its own:
  - a user that already exists and isn't mapped to this app keeps its roles unless you pass `--replace-roles`;
  - a user holding System administrator, or the Azure CLI caller's own F&O user, is never changed, and `--role -SYSADMIN-` is refused.

  Keep the credentials file outside any repository, never committed, readable by you only (mode 600). The script stops before reading it (exit 2, nothing called) when other users can read or write it (any group or other permission bit; not checked on Windows, where the file's ACL decides), or when git tracks it, it sits in a git work tree without git ignoring it, or git can't read that repository (the message gives git's reason). On WSL, keep the file in the Linux file system: on a Windows drive such as `/mnt/c`, modes come from Windows permissions unless the drive is mounted with metadata, so `chmod 600` may not hold. [WSL permissions: https://learn.microsoft.com/windows/wsl/file-permissions] Prefer a certificate to a client secret for the app when the client allows it.

  ```sh
  FNO_URL=<finance and operations URL> python3 scripts/fno-service-account.py \
    --credentials <file with clientId, tenantId, clientSecret> --user <USERID> --user-name "<name>" \
    --role <INTEGRATIONROLE> --company <dataAreaId> --check '/data/<set>?$top=1'
  ```

  Run on a 10.0.49 UDE (2026-12-11). The first run created the user, in 14.0 s; that version had no stops for existing users yet, and the new-user path is unchanged. Then as the app: POST 201, PATCH 204, a cross-company read 200, DELETE 204 and a custom service 200 on the role's objects, and a standard entity outside the role 403 "User is not authorized to read view …". The committed version ran again on the same user, already mapped, and changed nothing (27.7 s, check 200). Exit codes: 0 done, 1 a call failed or the check wasn't 2xx, 2 bad input, an unknown role, the app already mapped to another user, or one of the stops above.

## 5. Reading the results

| Result | Meaning | Action |
| --- | --- | --- |
| passes on both | contract holds | ship |
| fails on BC only | the test is wrong, or BC changed | fix the test or the contract |
| fails on F&O only, name or shape | F&O is wrong | fix the entity/service; the lint should already have flagged names |
| fails on F&O only, behaviour | logic gap | fix in X++, add a SysTest for it |
| differs by design (keys, company, events) | adapter rule | write it in the adapter and tell the client team |

Report: targets, contract version, the commit deployed, cases per outcome and per target, reruns, and every adapter rule added. **The run that counts is on the final commit**: run the suite again after the last fix, not only the case it fixed. The F&O build, sync, AOS recycle and OData loops this depends on are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); on a 10.0.49 UDE (2026-12-11), deploy, OData (0.36–0.53 s a call warm) and custom services are verified too, with an Azure CLI user and with a non-admin Entra app (`fno-ude`). `scripts/fno-service-account.py` sets up that app's service account (below).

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
