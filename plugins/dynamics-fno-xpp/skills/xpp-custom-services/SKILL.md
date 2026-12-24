---
name: xpp-custom-services
description: Build Dynamics 365 F&O custom services, grounded in Microsoft Learn - service classes and operations, data contracts (DataContract/DataMember names), service groups, the JSON and SOAP endpoints, an outermost runner per operation (the caller's company, one transaction, duplicate-key retry, errors mapped to a reply code), SOAP-style JSON-text operations ported from Business Central, OAuth with a Microsoft Entra app and a service account, Invoke grants. Use when an operation doesn't fit a data entity, when porting a SOAP codeunit or unbound action from Business Central, or when a client needs a fixed JSON request and response shape.
argument-hint: "[service or operation] [request/response shape]"
---

# Custom services

A custom service exposes X++ class methods as operations. Every service sits in a **service group**, and every service group under the AOT *Service groups* node is deployed automatically on two endpoints: SOAP and JSON. Both are synchronous; for large volumes use data management (asynchronous) instead. [Custom services] [Integration]

**Entity or service?** Create/read/update/delete on one record type is a data entity (`xpp-data-entities`), with OData actions for record-level verbs. Use a custom service for operations that aren't about one entity set: multi-record commands, calculations, a fixed request/response a client already sends (a ported Business Central SOAP codeunit or unbound action).

## 1. The pieces

| Object | AOT node | Holds |
| --- | --- | --- |
| Data contract class | Classes | `[DataContract]`, one `parm` method per member with `[DataMember('<jsonName>')]` |
| Service class | Classes | public methods = operations |
| Service | Services (`AxService`) | the class and the operations it exposes, under an external name |
| Service group | Service groups (`AxServiceGroup`) | the services deployed together |
| Privilege | Security > Privileges | grants the service operations (section 5) |

Create them with the MCP (`get_knowledge` kind `op-spec`, then `d365fo_file` create). Look up an existing standard service group (`search` type service group) to copy its XML shape. Use your prefix on every object (lint XPP013).

## 2. Data contracts: the JSON shape

```xpp
[DataContract]
public final class MyOrderStatusRequest
{
    str orderId;
    str status;

    [DataMember('orderId')]
    public str parmOrderId(str _orderId = orderId)
    {
        orderId = _orderId;
        return orderId;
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
- A collection parameter or return value needs `AifCollectionTypeAttribute`, for example `[AifCollectionTypeAttribute('return', Types::Class, classStr(MyOrderLine))]`. [AX 2012 services]
- No RecIds in the contract; use the business key or the GUID the API already exposes.

## 3. Service class and operations

```xpp
public final class MyOrderService
{
    public MyOrderStatusResponse setStatus(MyOrderStatusRequest _request, DataAreaId _company)
    {
        // MyOrderStatus implements MyServiceWork: run() validates, writes and fills the response.
        return MyServiceRunner::run(_company, privilegeStr(MyOrderMaintain), MyOrderStatus::construct(_request));
    }
}
```

- **The operation method is a thin entry point;** the work lives in a class you can test without the service. Wrap every operation in the same runner (section 4).
- **No `SysEntryPointAttribute`.** AX 2012 used it to authorize operations, and Learn's attribute page still uses it as its example [AX 2012 services] [Attributes], but `xppc` on 10.0.46 reports it obsolete ("deprecated in AX7"). What authorizes the call is a privilege with an Invoke grant on the operation (section 5; measured as a non-admin user).
- Don't name operations `create`, `find`, `update` or `delete`: AX 2012 reserved them for document services, and document services no longer exist in F&O. Pick verbs from the contract. [AX 2012 services] [Endpoints]

## 4. The runner: company, transaction, retry, errors

When F&O calls an operation, nothing is around it: it runs at transaction level 0, the **outermost runner** (observed on a 10.0.46 dev environment: over HTTP, the runner's catch-all answered refusals such as an unknown company in `return_value`, which a catch can do only outside a transaction), so it is where the company is chosen, the transaction begins and a retry can happen. Put that in one class, `MyServiceRunner`, and give every operation the same behaviour. X++ code can still call the runner inside its own transaction (a `LegacyRollback` SysTest does, and a default one may: `xpp-write-test`); there the runner rethrows, as below, and the caller's level-0 code decides.

- **Company.** The operation runs in the **caller's default company**, and the URL can't change it: `?cmp=` and `?company=` are ignored (measured on 10.0.46). If the operation is company-specific, take the company as a parameter (a `dataAreaId`, case-insensitive) and run the work inside `changecompany(company) { … }`.
  - Answer an unknown company the way the reference API does (for example "Company zz9 doesn't exist." in the error field).
  - **Check the caller's role in that company before switching.** Whether F&O itself would refuse `changecompany` into a company the caller's roles don't cover is untested; the check is defence in depth, and it works: with it, a caller whose role was assigned to one company got "You have no role in company <company>." for another (observed on a 10.0.46 dev environment). The check: the user holds an enabled role that grants the operation's privilege (`SecurityUserRole`, the role's privileges in `SecurityRolePrivilegeExplodedGraph`), assigned for all companies or for this one (`SecurityUserRoleCondition`, *Assign organizations*). Answer "You have no role in company <company>." when it fails.
- **One transaction.** The work runs between one `ttsbegin` and `ttscommit`, so a refusal rolls back all of it. Standard journals posted from the work post inside it too (`xpp-journal-posting`).
- **Retry here and only here.** Inside a transaction, only a catch that names `DuplicateKeyException` or `UpdateConflict` sees them; every other exception skips the catches inside it. Retry them only at level 0, where the whole transaction has rolled back, and rethrow them when `appl.ttsLevel() != 0`. `retry` runs the whole `try` block again [Exceptions] (`xpp-conventions-classes`, Transactions). Two calls that take the same "last + 1" key collide; the runner retries the loser up to a limit (`xSession::currentRetryCount()`), so it takes the next key instead of failing.
- **Retry only when nothing was committed.** Retry a duplicate key, an update conflict, a deadlock or a lost SQL connection only at level 0, and only when this session has committed nothing since the call began. An operation that commits in parts would repeat its committed parts: answer it with a code. In a batch of documents, each committed alone, each document is a call of its own: start the count again before each one, and retry only that document.
  - The kernel's `Application.onTtsNotifyCommit` delegate lets the runner count the commits (observed on a 10.0.49 UDE; we found no Learn page on it, so confirm it with `get_object_info`).
  - The count doesn't see calls to other systems, files, mail or writes on another connection: don't retry work that does those.
  - Wait a little longer before each try, and stop within the client's own timeout.
  - The sample below retries a duplicate key only. For the others it answers a code and leaves the retry to the client.
- **Errors become a reply code.** Catch at level 0, after the transaction rolled back, and answer with a machine-readable code plus the text: `DuplicateKey`, `UpdateConflict`, `Deadlock`, your own codes (`NotFound`, `Changed` for a stale ETag), else `Error`. The client maps them: an update conflict or deadlock is worth a retry, a refusal isn't.
- **The error text is the infolog**, collected since the call started (`infologLine()` before, the lines after), every level: a duplicate key's text reached the infolog at Info level (observed on a 10.0.46 dev environment). **Some failures write nothing there.** Learn: "Exception::CLRError, Exception::UpdateConflictNotRecovered, and system kernel exceptions are examples of exceptions that the Infolog doesn't automatically show." [Exceptions] An update conflict, a deadlock and a lost SQL connection came back without text (observed on a 10.0.49 UDE), and in a reply where an empty error means success, each read as a success. So fall back to the innermost CLR message, then to the exception's name, and test that a failure without a message still answers one.

```xpp
public static MyServiceResponse run(DataAreaId _company, str _privilege, MyServiceWork _work)
{
    MyServiceResponse response = new MyServiceResponse();
    int infologStart = infologLine();
    int commitsAtStart = MyCommitCounter::count();   // yours: counts Application.onTtsNotifyCommit in this session
    try
    {
        MyServiceRunner::checkCompany(_company, _privilege);   // exists, and the caller has a role there
        changecompany(_company)
        {
            ttsbegin;
            response = _work.run();
            ttscommit;
        }
    }
    catch (Exception::DuplicateKeyException)
    {
        if (appl.ttsLevel() != 0)
        {
            throw Exception::DuplicateKeyException;   // inside a caller's transaction: its level-0 code decides
        }
        if (MyCommitCounter::count() == commitsAtStart                     // else a retry repeats what was committed
            && xSession::currentRetryCount() < MyServiceRunner::MaxRetries)   // Learn's example stops at 5
        {
            retry;
        }
        response = MyServiceResponse::failed('DuplicateKey', MyServiceRunner::infologText(infologStart));
    }
    catch (Exception::UpdateConflict)
    {
        if (appl.ttsLevel() != 0)
        {
            throw Exception::UpdateConflict;
        }
        response = MyServiceResponse::failed('UpdateConflict', MyServiceRunner::infologText(infologStart));
    }
    catch (Exception::Deadlock)
    {
        response = MyServiceResponse::failed('Deadlock', MyServiceRunner::infologText(infologStart));
    }
    catch
    {
        response = MyServiceResponse::failed('Error', MyServiceRunner::infologText(infologStart));
    }
    return response;
}
```

Without a reply code, the client sees what F&O sends. Learn doesn't document the status code or body a JSON caller gets for an error. Measured on 10.0.46: errors raised before the operation runs (a missing parameter, a bad token) come back as HTTP 400/401 with `{"Message", "ExceptionType", "ActivityId"}`. Record what the client sees in the contract tests (`fno-contract-tests`).

## 5. SOAP-style operations ported from Business Central

A Business Central SOAP codeunit often takes a JSON string, changes it in place (`var jsonText`) and returns an error text in `return_value`, with 200 either way. Keep that shape so the client changes only its URL:

- **Parameters:** `str _jsonText, DataAreaId _company`. JSON callers send one member per X++ parameter, named like it: `{"jsonText": "{\"Item_No\":\"1000\"}", "company": "usmf"}` (measured, section 7).
- **Reply:** a data contract with `return_value` (empty, or the error text), `jsonText` (the answer, or the request unchanged on error) and, if the client can use it, `return_code` (section 4).
- **Names:** the service's external name is BC's published name, and the parameter and reply names are BC's.
- **Errors inside 200:** the runner catches every error and answers 200 with `return_value`, as the BC codeunit did.
- Parse and build the JSON in the work class; X++ can call `Newtonsoft.Json.Linq` (`JObject`, `JArray`) directly. Check every required member and refuse a missing one with its name. X++ compares strings without case and the JSON reader with it: a check written with `==` accepts `"itemno"`, and the read of `"itemNo"` then finds nothing. Look keys up through the reader only.

## 6. Security

Service operations are **entry points**, like menu items. Put the operations in a privilege, the privilege in a duty, the duty in a role (`xpp-security`). The caller's user (or the service account mapped to its Microsoft Entra app) needs that role. [Role-based security] [Security architecture]

- **Measured on 10.0.46** (2026-12-10): a privilege with a `ServiceOperation` entry point and an Invoke grant, in a duty of the caller's only role, is the whole authorization. A non-admin user (an Entra app with client credentials, mapped to a user holding only that role) called the operation, and the operation read standard tables (`InventDimCombination` and the product tables) with no table grants.
- **Without the grant**, a non-admin caller gets 401 "Entry point security access denied to current user for operation '<operation>'" (observed on a 10.0.46 dev environment). An administrator never sees it: test every new operation as the integration user.
- The role must cover the company the call names: the runner checks it (section 4).

## 7. Endpoints

| Kind | URL |
| --- | --- |
| JSON | `https://<environment>/api/services/<ServiceGroupName>/<ServiceName>/<OperationName>` |
| SOAP | `https://<environment>/soap/services/<ServiceGroupName>?wsdl` |

Call JSON operations with `POST` and a JSON body. Learn shows the URL but not the body's shape; Microsoft's samples live in the *Dynamics AX Integration* GitHub repository the page links. [Custom services]

**Measured on 10.0.46** (2026-12-10, a ported BC SOAP operation, 0.45–1 s a call):
- **Body:** one JSON member per X++ parameter, named like the parameter. **Every parameter is required**: leaving one out is 400 "Parameter 'company' is not found within the request content body". Extra top-level members are ignored.
- **Routing:** `<ServiceName>` in the URL is the service's **external name**; the class name is 404. Routing ignores case (`my_service` reaches `My_Service`). `GET /api/services/<group>` lists the services, `GET …/<service>` its operations, `GET …/<operation>` its parameters and return type.
- **Reply:** a `DataContract` serialises with its `DataMember` names, plus a `"$id": "1"` member from F&O's serialiser that clients should ignore. An operation that returns `str` comes back as a JSON string.

## 8. Authentication

- OData, JSON custom services and the metadata service use OAuth 2.0: authorization code grant, or client credentials with a secret or a certificate. [Endpoints]
- Register the client in Microsoft Entra ID with the **Microsoft Dynamics ERP** API (delegated permissions include *Access Dynamics AX Custom Service* and *Access Dynamics AX data*).
- In F&O, *System administration > Setup > Microsoft Entra applications*: Client ID, name, and a **dedicated service account** as User ID, with only the roles it needs and System user (`scripts/fno-service-account.py`, `fno-contract-tests`, `xpp-security` section 3).
- The token's resource (audience) is the environment URL **without a trailing slash**.
- On a **dev** environment, the az CLI's delegated token for a user (`az account get-access-token --resource <environment URL>`) works for custom services, OData and the web client, with no app registration (measured on 10.0.46). Calls then run as that user, in that user's default company. Production clients still need their own app registration.
- Secrets never go in the repo, the model, or a test fixture: use the agent's secret store or environment variables.

## 9. Limits and verification

- Service protection limits return HTTP 429 with `Retry-After`; clients must back off. [Limits]
- SysTests call the work class and the runner directly: an unknown company, a company the user has no role in, a refusal rolled back with its code and text, a duplicate key retried (and not retried for an operation that commits in parts). The runner's codes and retry happen only at level 0, so those tests need `TestTransactionMode::None` (`xpp-write-test`, Isolation).
- Build, recycle the AOS, call the operation as the integration user, check the response against the contract (`fno-contract-tests`). The operation answers 12 s after the recycle; it doesn't wait for OData's `$metadata`. Build, recycle and the call are verified on a 10.0.46 dev VM (`xpp-build`); on a 10.0.49 UDE, deploying with `ude-deploy.ps1` and calling an operation (0.35 s) are verified too (`fno-ude`).

## References (read 2026-12-10; runner checked 2026-12-12)

- [Custom services] Custom service development (Learn, 2025-10-29): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/custom-services
- [Endpoints] Service endpoints overview, authentication (Learn): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/services-home-page
- [Integration] Integration between finance and operations apps and third-party services: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/integration-overview
- [Limits] Service protection API limits: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/service-protection-api-limits
- [Role-based security] Role-based security: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/role-based-security
- [Security architecture] Security architecture: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/security-architecture
- [Exceptions] X++ exception handling (catch inside a transaction, retry, `currentRetryCount`): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-exceptions
- [Attributes] Attribute classes (SysEntryPointAttribute example): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-attribute-classes
- [Events dev] Business events developer documentation (DataMember name is what consumers see): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [AX 2012 services] Using custom services (AX 2012, archived; F&O's custom-services page still links it): https://learn.microsoft.com/previous-versions/dynamicsax-2012/appuser-itpro/using-custom-services
- Walkthrough: exposing an X++ class as a data contract (AX 2012, archived): https://learn.microsoft.com/previous-versions/dynamicsax-2012/appuser-itpro/walkthrough-exposing-an-x-class-as-a-data-contract
