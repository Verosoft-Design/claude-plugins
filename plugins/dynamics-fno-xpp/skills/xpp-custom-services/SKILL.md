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
    [SysEntryPointAttribute(true)]
    public TAGWorkOrderStatusResponse setStatus(TAGWorkOrderStatusRequest request)
    {
        TAGWorkOrderStatusResponse response = new TAGWorkOrderStatusResponse();
        // validate, ttsbegin/ttscommit, fill response
        return response;
    }
}
```

- Every operation carries `SysEntryPointAttribute`; it defines authorization for the operation. [AX 2012 services] [Attributes]
- Don't name operations `create`, `find`, `update` or `delete`: AX 2012 reserved them for document services, and document services no longer exist in F&O. Pick verbs from the contract. [AX 2012 services] [Endpoints]
- Errors: throw with a label (`throw error("@TAGLabels:...")`). Learn doesn't document the status code or body a JSON caller gets back: let the contract tests record both before a client depends on them.

## 4. Security

Service operations are **entry points**, like menu items. Put the operations in a privilege, the privilege in a duty, the duty in a role (`xpp-security`). The caller's user (or the service account mapped to its Microsoft Entra app) needs that role. [Role-based security] [Security architecture]

## 5. Endpoints

| Kind | URL |
| --- | --- |
| JSON | `https://<environment>/api/services/<ServiceGroupName>/<ServiceName>/<OperationName>` |
| SOAP | `https://<environment>/soap/services/<ServiceGroupName>?wsdl` |

Call JSON operations with `POST` and a JSON body. Learn shows the URL but not the body's shape; Microsoft's samples live in the *Dynamics AX Integration* GitHub repository the page links. **Confirm the request body (one property per operation parameter, named like the parameter) on a deployed service before porting a client**, and record it in the contract tests. [Custom services]

## 6. Authentication

- OData, JSON custom services and the metadata service use OAuth 2.0: authorization code grant, or client credentials with a secret or a certificate. [Endpoints]
- Register the client in Microsoft Entra ID with the **Microsoft Dynamics ERP** API (delegated permissions include *Access Dynamics AX Custom Service* and *Access Dynamics AX data*).
- In F&O, *System administration > Setup > Microsoft Entra applications*: Client ID, name, and a **dedicated service account** as User ID, with only the roles it needs.
- The token's resource (audience) is the environment URL **without a trailing slash**.
- Secrets never go in the repo, the model, or a test fixture: use the agent's secret store or environment variables.

## 7. Limits and verification

- Service protection limits return HTTP 429 with `Retry-After`; clients must back off. [Limits]
- Build, deploy, call the operation, check the response against the contract (`fno-contract-tests`). The build and deploy loops are **verified: pending** (`xpp-build`, `fno-ude`).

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
