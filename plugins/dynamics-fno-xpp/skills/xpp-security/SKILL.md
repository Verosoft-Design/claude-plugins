---
name: xpp-security
description: Secure a Dynamics 365 F&O model, grounded in Microsoft Learn - privileges for every menu item, service operation and data entity (Data services vs Data management integration modes), duties with Microsoft's naming, roles, role and duty extensions, table protection (AOSAuthorization), service accounts. Use when adding a menu item, data entity or service operation, when porting Business Central permission sets, or when a user gets "You do not have access".
argument-hint: "[object or persona to secure]"
---

# Security: privileges, duties, roles

The model is a hierarchy: **permissions** (access to securable objects) are grouped into **privileges**, privileges into **duties**, duties into **roles**, and users get roles. Users reach functionality through **entry points**: menu items, web content items and service operations; data entities add their own two entry points. Assign duties to roles, not privileges directly. [Role-based] [Architecture]

**Rule for this plugin: nothing ships without a path from a role to it.** Every new menu item, service operation and public data entity gets a privilege, the privilege a duty, the duty a role. An object only the System administrator can reach is a bug (xppbp: `BPErrorMenuItemNotCoveredByPrivilege`, `BPErrorPrivilegeNotCoveredByDuty`).

## 1. Menu items and service operations

- A privilege names the entry point and a level of access (Read, Delete and so on). At run time that level applies to the securable objects the entry point leads to, so the privilege covers the tables, fields and methods the form or service touches. [Architecture] [Role-based]
- A form that edits data usually gets a view privilege (Read) and a maintain privilege (Delete, the highest level). Match the names standard privileges use for similar objects: ask the d365fo MCP (`security_info` on a standard menu item, `search` type privilege).
- **A filtered list needs privileges of its own.** With privileges only for the main list, users had no New and Edit on the filtered one (observed on 10.0.49). Put its menu item in the same view and maintain privileges, and open it as a user with the role: an administrator never sees this.
- Service operations from `xpp-custom-services` go into a privilege the same way, as service operation entry points. **The privilege's Invoke grant is what authorizes the call** (measured on 10.0.46, 2026-12-10): a non-admin user whose only role reached the privilege through a duty called the operation, and the operation read standard tables with no table grants. Don't add `SysEntryPointAttribute`: `xppc` on 10.0.46 reports it obsolete ("deprecated in AX7").

## 2. Data entities

Entities don't support XDS policies. They have two entry points, set per privilege with **Integration Mode**: *Data services* (OData) and *Data management* (import/export, connectors); *All* covers both. [Entity security]

| Scenario | Privileges | Duty mapping |
| --- | --- | --- |
| OData integration | `<Entity>View` (Read, DataServices), `<Entity>Maintain` (Delete, DataServices) | new integration duties (below) |
| Data management | `<Entity>Import` (Create, DataManagement), `<Entity>Export` (Read, DataManagement) | extend the `DataManagementApplication<Category>EntitiesMaintain/View` duty matching the entity's `EntityCategory` |
| Excel / Office | `<Entity>View`, `<Entity>Maintain` (DataServices) | extend the duties that already open the related form |

Integration duties carry Microsoft's suffixes and a "using services" name: `…IntegrationEnable` (*Enable … using services*), `…IntegrationMaintain`, `…IntegrationApprove` (or Release, Confirm, Journalize), `…IntegrationInquire`. [Entity security]

In Application Explorer: new privilege > *Data Entity Permissions* > the entity, Access Level, Integration Mode. [Entity security]

**An entity's OData actions need their own grant.** Under the entity's permission in the privilege, add a method permission per action with Invoke (`AxSecurityDataEntityMethodPermission`, `<Grant><Invoke>Allow</Invoke></Grant>`). Without it a non-admin caller reads the entity but gets 403 "User is not authorized to invoke method <method> on view <View>" on the action (observed on a 10.0.46 dev environment); an administrator never sees it. Grant each action only in the privileges of roles meant to run it: a read-only action in View, writing actions in Maintain. `xpp-data-entities` section 5 has the call side.

## 3. Duties and roles

- Your own duties and roles use your prefix. Extend standard ones with **duty and role extensions** (`AxSecurityDutyExtension`, `AxSecurityRoleExtension`), never by editing them (lint XPP015).
- A role per persona the app has (for a maintenance app: technician, planner, manager, integration). Roles can have child roles; a parent inherits their duties. [Role-based]
- An **integration role** for the service account: only the integration duties its API needs, nothing from the UI. That user is the *User ID* on the Microsoft Entra application record (`xpp-custom-services`). [Endpoints] F&O gives every new user the *System user* role: keep it on the service account, and don't grant again what it grants. Without it the account couldn't render an SSRS report ("RDCE process failed", on a 10.0.49 UDE, 2026-12-16), and F&O's own `SysTestSecurityContext` never removes it from a test user ("we never want to remove that"), so tests model the account as System user plus the integration role.
- **Give the integration role for every company the integration serves** (measured on 10.0.46, 2026-12-10). With the role assigned to one legal entity only (*Assign organizations*, or the `SecurityUserRoleOrganizations` entity), every OData `cross-company=true` collection read returned no rows, even for that company; a GET by key, a bound action and reads without `cross-company` still worked there. Integrations send `cross-company=true` on every call (`xpp-data-entities` section 3), so a scoped role breaks their reads. Outside the scope, a POST was 403 "User is not authorized to create record on view …", PATCH and DELETE were 400. Keep per-user company isolation in the client, and make custom services check the caller's companies themselves (`xpp-custom-services`).
- **A scope applies late.** Assigning organizations writes `OMUserRoleOrganization` and queues a batch job (`SysSecurityDynamicRoleAssignment`); until it runs (a few minutes on the dev VM), the role covers every company. Removing the scope queues nothing: the old conditions stay until the role is removed and assigned again.
- Licensing follows access: Read on an entry point needs no more than a Team Members license, and granting write access where Read is enough can raise the required license to a full user. Check a role in *System administration > Security > Security governance*, Security object licenses view (preview). [Licenses]

## 4. Sensitive data

Tables and fields marked `AOSAuthorization` (Table Protection Framework) require explicit grants, also through entities. For an integration entity, grant essential protected fields in the entity's own privileges; grant non-essential ones (bank account, national ID) through a separate privilege assigned straight to the roles that need it. [Entity security]

## 5. Porting Business Central permission sets

A BC permission set (an AL `PermissionSet`, extended with `PermissionSetExtension`) groups object permissions and is assigned to users or groups; F&O grants access by entry point instead. Map each BC permission set to a duty (or to a role when it describes a persona), and each page, API page or codeunit it opens to the privilege of the matching F&O entry point. Table permissions need no separate grant: the entry point's access level covers the tables it touches. See `al-to-xpp-porting`. [BC permissions] [Role-based]

## 6. Verify

- BP check (`xpp-build`): no `BPErrorMenuItemNotCoveredByPrivilege` / `BPErrorPrivilegeNotCoveredByDuty`.
- `security_info` (d365fo MCP) on each new entry point shows its privilege, duty and role.
- Test as a non-admin user with only the new role (`xpp-ui-test`), and call the API with the integration service account (`fno-contract-tests`). The UI and OData loops are verified on a 10.0.46 dev VM as a system administrator, signed in with a bearer token (`xpp-feedback-loops`). As a non-admin user (an Entra app with client credentials, mapped to a user holding only an integration role), OData reads and writes on the role's entity, a bound action and a custom service worked, and a standard entity outside the role was 403 "User is not authorized to read view …" (measured on 10.0.46). The UI as such a user hasn't been run.

## References (Microsoft Learn, read 2026-12-10)

- [Role-based] Role-based security: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/role-based-security
- [Architecture] Security architecture: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/security-architecture
- [Entity security] Security and data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/security-data-entities
- [Endpoints] Service endpoints overview (Microsoft Entra applications, service account): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/services-home-page
- [XDS] Extensible data security policies: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/extensible-data-security-policies
- [Licenses] Security object licenses view (preview): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/sysadmin/security-gov-security-object-licenses-preview
- [BC permissions] Entitlements and permission sets overview (Business Central): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/developer/devenv-entitlements-and-permissionsets-overview
- Seed knowledge: `content/xppquality/community/knowledge/security/xpp-menu-items-need-privileges.md`
