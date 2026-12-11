---
name: xpp-custom-services
description: Build Dynamics 365 F&O custom services, grounded in Microsoft Learn - service classes and operations, data contracts (DataContract/DataMember names), collections, service groups, the JSON and SOAP endpoints, OAuth with a Microsoft Entra app and a service account, securing operations with privileges. Use when an operation doesn't fit a data entity, when porting a SOAP or unbound action from Business Central, or when a client needs a fixed JSON request and response shape.
argument-hint: "[service or operation] [request/response shape]"
---

# Custom services

A custom service exposes X++ class methods as operations. Every service sits in a **service group**, and every service group under the AOT *Service groups* node is deployed automatically on two endpoints: SOAP and JSON. Both are synchronous; for large volumes use data management (asynchronous) instead. [Custom services] [Integration]

**Entity or service?** Create/read/update/delete on one record type is a data entity (`xpp-data-entities`), with OData actions for record-level verbs. Use a custom service for operations that aren't about one entity set: multi-record commands, calculations, a fixed request/response a client already sends (a ported Business Central SOAP or unbound action).

## 1. The pieces

| Object | AOT node | Holds |
| --- | --- | --- |
| Data contract class | Classes | `[DataContract]`, one `parm` method per member with `[DataMember('<jsonName>')]` |
| Service class | Classes | public methods = operations |
| Service | Services (`AxService`) | the class and the operations it exposes |
| Service group | Service groups (`AxServiceGroup`) | the services deployed together |
| Privilege | Security > Privileges | grants the service operations (section 4) |

Create them with the MCP (`get_knowledge` kind `op-spec`, then `d365fo_file` create). Look up an existing standard service group (`search` type service group) to copy its XML shape. Use your prefix on every object (lint XPP013).

## 2. Data contracts: the JSON shape

```xpp
[DataContract]
public final class TAGWorkOrderStatusRequest
{
    str workOrderNo;
    str status;

    [DataMember('workOrderNo')]
    public str parmWorkOrderNo(str _workOrderNo = workOrderNo)
    {
        workOrderNo = _workOrderNo;
        return workOrderNo;
    }

    [DataMember('status')]
    public str parmStatus(str _status = status)
    {
        status = _status;
        return status;
    }
}
```

- The name in `DataMember('<name>')` is what consumers see. To match an existing JSON contract, use the contract's property names exactly (case included); the parm method name doesn't matter. [Events dev]
- A collection parameter or return value needs `AifCollectionTypeAttribute`, for example `[AifCollectionTypeAttribute('return', Types::Class, classStr(TAGWorkOrderLine))]`. [AX 2012 services]
- No RecIds in the contract; use the business key or the GUID the API already exposes.

## 3. Service class and operations

```xpp
public final class TAGWorkOrderService
{
    public TAGWorkOrderStatusResponse setStatus(TAGWorkOrderStatusRequest request)
    {
        TAGWorkOrderStatusResponse response = new TAGWorkOrderStatusResponse();
        // validate, ttsbegin/ttscommit, fill response
        return response;
    }
}
```

- **No `SysEntryPointAttribute`.** AX 2012 used it to authorize operations, and Learn's attribute page still uses it as its example [AX 2012 services] [Attributes], but `xppc` on 10.0.46 reports it obsolete ("deprecated in AX7"). What authorizes the call is a privilege with an Invoke grant on the operation (section 4; measured as a non-admin user).
- Don't name operations `create`, `find`, `update` or `delete`: AX 2012 reserved them for document services, and document services no longer exist in F&O. Pick verbs from the contract. [AX 2012 services] [Endpoints]
- Errors: Learn doesn't document the status code or body a JSON caller gets back. Measured on 10.0.46: errors raised before the operation runs (a missing parameter, a bad token) come back as HTTP 400/401 with `{"Message", "ExceptionType", "ActivityId"}`. When the client expects errors inside a 200 reply (a ported BC SOAP operation returns its error text in `return_value`), catch inside the operation and answer 200 with the message, as the BC codeunit did. Otherwise throw with a label (`throw error("@TAGLabels:...")`), and let the contract tests record what the client sees.
- **Company:** the operation runs in the **caller's default company**, and the URL can't change it: `?cmp=` and `?company=` are ignored (measured on 10.0.46). If the operation is company-specific, take the company as a parameter (a `dataAreaId`, case-insensitive) and run the work inside `changecompany(company) { … }`. Answer an unknown company like the reference API does (for example "Company zz9 doesn't exist." in the error field). Before switching, check that the caller holds a role in that company, so a caller can't pick a company its roles don't cover; the measured service answers "You have no role in company usrt." the same way.

## 4. Security

Service operations are **entry points**, like menu items. Put the operations in a privilege, the privilege in a duty, the duty in a role (`xpp-security`). The caller's user (or the service account mapped to its Microsoft Entra app) needs that role. [Role-based security] [Security architecture]

**Measured on 10.0.46** (2026-12-10): a privilege with a `ServiceOperation` entry point and an Invoke grant, in a duty of the caller's only role, is the whole authorization. A non-admin user (an Entra app with client credentials, mapped to a user holding only that role) called the operation, and the operation read standard tables (`InventDimCombination` and the product tables) with no table grants.

## 5. Endpoints

| Kind | URL |
| --- | --- |
| JSON | `https://<environment>/api/services/<ServiceGroupName>/<ServiceName>/<OperationName>` |
| SOAP | `https://<environment>/soap/services/<ServiceGroupName>?wsdl` |

Call JSON operations with `POST` and a JSON body. Learn shows the URL but not the body's shape; Microsoft's samples live in the *Dynamics AX Integration* GitHub repository the page links. [Custom services]

**Measured on 10.0.46** (2026-12-10, a ported BC SOAP operation, 0.45–1 s a call):
- **Body:** one JSON member per X++ parameter, named like the parameter: `{"jsonText": "{\"Item_No\":\"1000\"}", "company": "usmf"}`. **Every parameter is required**: leaving one out is 400 "Parameter 'company' is not found within the request content body". Extra top-level members are ignored.
- **Routing:** `<ServiceName>` in the URL is the service's **external name**; the class name is 404. Routing ignores case (`my_service` reaches `My_Service`). `GET /api/services/<group>` lists the services, `GET …/<service>` its operations, `GET …/<operation>` its parameters and return type.
- **Reply:** a `DataContract` serialises with its `DataMember` names, plus a `"$id": "1"` member from F&O's serialiser that clients should ignore. An operation that returns `str` comes back as a JSON string.
- To match a BC SOAP operation, name the service's external name after BC's published name and keep BC's parameter and reply names; the client then changes only the URL and adds the company.

## 6. Authentication

- OData, JSON custom services and the metadata service use OAuth 2.0: authorization code grant, or client credentials with a secret or a certificate. [Endpoints]
- Register the client in Microsoft Entra ID with the **Microsoft Dynamics ERP** API (delegated permissions include *Access Dynamics AX Custom Service* and *Access Dynamics AX data*).
- In F&O, *System administration > Setup > Microsoft Entra applications*: Client ID, name, and a **dedicated service account** as User ID, with only the roles it needs.
- The token's resource (audience) is the environment URL **without a trailing slash**.
- On a **dev** environment, the az CLI's delegated token for a user (`az account get-access-token --resource <environment URL>`) works for custom services, OData and the web client, with no app registration (measured on 10.0.46). Calls then run as that user, in that user's default company. Production clients still need their own app registration.
- Secrets never go in the repo, the model, or a test fixture: use the agent's secret store or environment variables.

## 7. Limits and verification

- Service protection limits return HTTP 429 with `Retry-After`; clients must back off. [Limits]
- Build, recycle the AOS, call the operation, check the response against the contract (`fno-contract-tests`). The operation answers 12 s after the recycle; it doesn't wait for OData's `$metadata`. Build, recycle and the call are verified on a 10.0.46 dev VM (`xpp-build`); on a 10.0.49 UDE, deploying with `ude-deploy.ps1` and calling an operation (0.35 s) are verified too (`fno-ude`).

## References (read 2026-12-10)

- [Custom services] Custom service development (Learn, 2025-10-29): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/custom-services
- [Endpoints] Service endpoints overview, authentication (Learn): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/services-home-page
- [Integration] Integration between finance and operations apps and third-party services: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/integration-overview
- [Limits] Service protection API limits: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/service-protection-api-limits
- [Role-based security] Role-based security: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/role-based-security
- [Security architecture] Security architecture: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/security-architecture
- [Attributes] Attribute classes (SysEntryPointAttribute example): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-attribute-classes
- [Events dev] Business events developer documentation (DataMember name is what consumers see): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [AX 2012 services] Using custom services (AX 2012, archived; F&O's custom-services page still links it): https://learn.microsoft.com/previous-versions/dynamicsax-2012/appuser-itpro/using-custom-services
- Walkthrough: exposing an X++ class as a data contract (AX 2012, archived): https://learn.microsoft.com/previous-versions/dynamicsax-2012/appuser-itpro/walkthrough-exposing-an-x-class-as-a-data-contract
