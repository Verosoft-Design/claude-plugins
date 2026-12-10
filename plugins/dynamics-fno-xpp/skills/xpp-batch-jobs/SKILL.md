---
name: xpp-batch-jobs
description: Write Dynamics 365 F&O background and scheduled work with the SysOperation framework (data contract, service, controller), grounded in Microsoft Learn - batch-enabled classes, retries (BatchRetryable, idempotent), parameter versioning, splitting large jobs into tasks, real async operations, batch capacity. Use when porting a Business Central job queue entry, scheduling recurring work, or moving a slow operation off the user's session.
argument-hint: "[operation to run in batch]"
---

# Batch jobs with SysOperation

Use the **SysOperation** framework for new background work: it replaced RunBase, builds the parameter dialog from a data contract, and runs the same operation interactively or on the batch server. `RunBaseBatch` still works and is what Learn's *Create a batch class* page shows; keep it only when you extend an existing RunBase job. [SysOperation] [Batch class]

## 1. The three classes

| Class | Role |
| --- | --- |
| Data contract | `[DataContractAttribute]`, one `parm` method per parameter with `[DataMemberAttribute]`. The framework builds the dialog from it and packs it for the batch server. |
| Service | the method that does the work, taking the contract |
| Controller | extends `SysOperationServiceController`; names the service class and method, the execution mode, retry behaviour; its `main` is what the action menu item runs |

```xpp
class TAGCloseWorkOrdersController extends SysOperationServiceController implements BatchRetryable
{
    public static void main(Args _args)
    {
        TAGCloseWorkOrdersController controller = new TAGCloseWorkOrdersController(
            classStr(TAGCloseWorkOrdersService),
            methodStr(TAGCloseWorkOrdersService, process),
            SysOperationExecutionMode::Synchronous);
        controller.parmArgs(_args);
        controller.startOperation();
    }

    [Wrappable(true), Replaceable(true)]
    public boolean isRetryable()
    {
        return true;   // only if process() can run twice safely (section 3)
    }
}
```

**Not on current Learn:** the controller's constructor arguments, `SysOperationExecutionMode`, `SysOperationServiceBase` and `startOperation` come from the platform's own classes, not from a Learn page (Learn's SysOperation overview is the archived AX 2012 one, without code). Before using them, confirm each name and signature with the d365fo MCP: `get_object_info` on `SysOperationServiceController`, and `search` for a standard `*Controller` that extends it to copy the pattern.

## 2. Menu item, security, recurrence

- An **action menu item** with `ObjectType = Class` and `Object` = the controller runs it. Give it a privilege, duty and role (`xpp-security`).
- Scheduling is data, not code: a user or admin creates the batch job (Learn: *Create batch jobs*). Jobs can recur (for example monthly), have several tasks that run in sequence or in parallel with dependencies, alerts on success or failure, and history. Batch groups route tasks to specific batch servers. [Overview]
- A RunBase batch class must say it can go to batch (`canGoBatch` returns `true`); the CAR rule `BPCheckBatchJobsEnabled` reports "Custom job is not batch-enabled". [CAR]

## 3. Retries

Two separate mechanisms: [Retry]

| Retry | Set where | Retries on |
| --- | --- | --- |
| *Maximum retries* on the batch task | Batch job > Batch task details; in code `batchInfo().parmRetriesOnFailure(n)` or `BatchHeader.parmRetriesOnFailure(n)` (the header wins). **Runtime tasks: Learn contradicts itself.** It says setting the retry count on a runtime task isn't supported and the platform overrides it to 0, then shows this code for runtime jobs. Treat it as unverified, and don't rely on it for runtime tasks | any error or batch server restart |
| Retryable / idempotent class | `implements BatchRetryable` with `isRetryable()` (10.0.18+), or `batchInfo().parmIdempotent(true)`; admins override in *System administration > Setup > Batch class configuration overrides* | SQL transient connection errors, with back-off from 5 s to 5 min |

- Mark a class retryable **only when running it twice is safe**: check the state before changing it, or record progress in a table.
- Don't catch `Exception::TransientSqlConnectionError` and throw something else; the platform then can't retry. Let it propagate (or wrap it as the nested exception). [Retry]

## 4. Parameters change: version them

The batch server stores the packed parameters. When the parameter list changes, jobs already scheduled fail with "An error occurred while unpacking parameters" unless `unpack` handles every older version: keep a `#CurrentVersion` and one macro list per version, and switch on `conPeek(_packed, 1)`. A data contract that only gains members is simpler, but test unpacking a job scheduled before the change. [Versioning]

## 5. Large volumes

Split work into tasks. Learn compares three patterns: [Parallel]

| Pattern | Fits | Watch |
| --- | --- | --- |
| One task per work item | few items, dependencies between them | many tasks hit batch throttling and slow other jobs |
| Bundling (N items per task) | even workloads | uneven work leaves threads idle |
| Top picking (N tasks pull from a staging table) | uneven workloads | needs a staging table to track progress |

Capacity = batch servers × threads per server (default 8 threads, at most 16); user licences set it, and only Tier-4/5 sandboxes can raise it. A one-box development environment has one AOS, so don't judge throughput there. [Capacity] [UDE FAQ]

## 6. Interactive but not blocking

*Real async* (preview) runs a SysOperation without blocking the user: extend `SysOperationServiceController`, override `canRunAsRealAsync()` (return `true`, ideally behind your own feature check) and `getSysRealAsyncOperationId()`; an admin enables `SysRealAsyncOperationsFeature` and *Client performance options > Enable real async operations*. [Real async]

## 7. Porting a Business Central job queue entry

A BC job queue entry runs a codeunit or report on a schedule. In F&O: the codeunit's `OnRun` logic becomes the service method, the job queue parameters become the data contract, and the recurrence becomes a batch job recurrence set up as data (not code). Mark it retryable only if the BC codeunit was safe to rerun. See `al-to-xpp-porting`.

## 8. Verify

`xpp-write-test` for the service method (call it directly with a contract; no batch server needed), then build and run it from the menu item in the UI loop. The build, SysTest and UI loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); this batch check hasn't been run.

## References (read 2026-12-10)

- [Batch class] Create a batch class (Learn, 2026-03-13): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/create-batch-class
- [Overview] Batch processing overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-processing-overview
- [Retry] Enable batch retries: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/retryable-batch
- [Versioning] Batch parameter versioning: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-parameter-versioning
- [Parallel] Batch parallelism and multi-threading (2026-03-16): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/perf-test/batch-para-multi-thread
- [Capacity] Batch capacity (2026-03-13): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-capacity
- [Real async] Real async feature enhancements (preview): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/real-async
- [CAR] Customization analysis report (BPCheckBatchJobsEnabled): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report
- [UDE FAQ] Unified developer experience FAQ (single AOS): https://learn.microsoft.com/power-platform/developer/unified-experience/finance-operations-faq
- [SysOperation] SysOperation framework overview (AX 2012, archived; Learn's real-async page still links it): https://learn.microsoft.com/previous-versions/dynamicsax-2012/developer/sysoperation-framework-overview
