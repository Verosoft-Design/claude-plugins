---
name: xpp-batch-jobs
description: Write Dynamics 365 F&O background and scheduled work with the SysOperation framework (data contract, service, controller), grounded in Microsoft Learn - batch groups and priority-based scheduling, recurrence, restartable runs (one transaction per unit, progress recorded), retries (BatchRetryable, idempotent), parallel batch tasks (bundling, top picking), set-based operations for bulk writes and when they fall back to row by row, parameter versioning, real async operations. Use when porting a Business Central job queue entry, scheduling recurring work, processing many records, or moving a slow operation off the user's session.
argument-hint: "[operation to run in batch]"
---

# Batch jobs with SysOperation

Use the **SysOperation** framework for new background work. It builds the parameter dialog from a data contract and runs the same operation interactively or on the batch server. Process automation's list of work takes `SysOperationServiceController` classes: an older `RunBaseBatch` process "can't be returned through the list", and Learn recommends converting it, or wrapping it in a class that inherits from `SysOperationServiceController`. [Run process] Keep `RunBaseBatch` only when you extend an existing RunBase job; Learn's *Create a batch class* page still shows it. [Batch class]

## 1. The three classes

| Class | Role |
| --- | --- |
| Data contract | `[DataContractAttribute]`, one `parm` method per parameter with `[DataMemberAttribute]`. The framework builds the dialog from it and packs it for the batch server. |
| Service | the method that does the work, taking the contract |
| Controller | extends `SysOperationServiceController`; names the service class and method, the execution mode, retry behaviour; its `main` is what the action menu item runs |

```xpp
[DataContractAttribute]
public final class MyCloseOrdersContract
{
    TransDate closeBefore;

    [DataMemberAttribute]
    public TransDate parmCloseBefore(TransDate _closeBefore = closeBefore)
    {
        closeBefore = _closeBefore;
        return closeBefore;
    }
}

public final class MyCloseOrdersService extends SysOperationServiceBase
{
    public void process(MyCloseOrdersContract _contract)
    {
        // section 3: one transaction per order, progress recorded on the order
    }
}

public final class MyCloseOrdersController extends SysOperationServiceController implements BatchRetryable
{
    public static void main(Args _args)
    {
        MyCloseOrdersController controller = new MyCloseOrdersController(
            classStr(MyCloseOrdersService),
            methodStr(MyCloseOrdersService, process),
            SysOperationExecutionMode::Synchronous);
        controller.parmArgs(_args);
        controller.startOperation();
    }

    [Wrappable(true), Replaceable(true)]
    public boolean isRetryable()
    {
        return true;   // only if process() can run twice safely (section 4)
    }
}
```

**Not on current Learn:** the controller's constructor arguments, `SysOperationExecutionMode`, `SysOperationServiceBase` and `startOperation` come from the platform's own classes, not from a Learn page (Learn's SysOperation overview is the archived AX 2012 one, without code). Before using them, confirm each name and signature with the d365fo MCP: `get_object_info` on `SysOperationServiceController`, and `search` for a standard `*Controller` that extends it to copy the pattern.

## 2. Menu item, security, scheduling

- An **action menu item** with `ObjectType = Class` and `Object` = the controller runs it. Give it a privilege, duty and role (`xpp-security`).
- **Scheduling is data, not code.** A user or admin creates the batch job: recurrence (for example monthly), tasks that run in sequence or in parallel with dependencies, alerts on success or failure, history. [Overview] Ship the job's defaults (batch group, recurrence) in your setup documentation or a setup step, not hard-coded.
- **Batch groups set priority.** With *Batch priority-based scheduling* on, batch groups are no longer tied to batch servers: each group has a scheduling priority (Low, Normal, High, Critical, Reserved capacity), a job can override it, and the scheduler takes tasks from each priority by weight, not strictly in order. Set groups up in *System administration > Setup > Batch group*. [Priority scheduling] Give your module's jobs their own group so the customer can rank them.
- **Recurring jobs return to waiting** after every run, failed or not, while the recurrence is still valid, "so that recurring jobs can complete any pending work during the next run". [Retry] So write each run to pick up what the last one left (section 3).
- A RunBase batch class must say it can go to batch (`canGoBatch` returns `true`); the CAR rule `BPCheckBatchJobsEnabled` reports "Custom job is not batch-enabled". [CAR]

## 3. Restartable runs, short transactions

A run fails part way, the batch server restarts, a retry starts it again: each must leave the data consistent and the next run must finish the work.

- **One transaction per unit of work** (an order, a journal, a bundle of rows), never one around the whole run. X++ commits only when the outermost `ttscommit` returns the level to zero, and a `throw` rolls back the entire transaction [Transactions], so one long transaction loses the whole run to one failure. It also keeps every row it wrote locked until it ends: SQL Server's guidance is "to keep transactions as short as possible". [SQL locking]
- **Record progress on the unit**, in the same transaction as its work: a status, a processed date, or a row in a staging table. The query that selects the work skips what is done, so a restart or a retry doesn't do it twice.
- **A failed unit doesn't stop the run.** The loop sits at transaction level 0, outside each unit's transaction: catch there, record the unit's error text on the unit (in its own short transaction), continue with the next, and report the count at the end. Retry a `DuplicateKeyException` there, at level 0, and rethrow it when the loop itself runs inside a transaction (`xpp-conventions-classes`, Transactions).

```xpp
while select RecId from order
    where order.Status == MyOrderStatus::ReadyToClose
       && order.ClosedDate == dateNull()
{
    int infologStart = infologLine();
    try
    {
        ttsbegin;
        MyOrderClose::run(order.RecId);           // the work and the progress mark, together
        ttscommit;
    }
    catch (Exception::DuplicateKeyException)
    {
        if (appl.ttsLevel() != 0)
        {
            throw Exception::DuplicateKeyException;      // called inside a transaction: the caller decides
        }
        if (xSession::currentRetryCount() < MaxRetries)
        {
            retry;                                    // the unit rolled back: run it again
        }
        MyOrderClose::recordError(order.RecId, infologStart);
        failed++;
    }
    catch
    {
        MyOrderClose::recordError(order.RecId, infologStart);   // the infolog lines since infologStart, on the order
        failed++;
    }
}
```

## 4. Retries

Two separate mechanisms: [Retry]

| Retry | Set where | Retries on |
| --- | --- | --- |
| *Maximum retries* on the batch task | Batch job > Batch task details; in code `batchInfo().parmRetriesOnFailure(n)` or `BatchHeader.parmRetriesOnFailure(n)` (the header wins). **Runtime tasks: Learn contradicts itself.** It says setting the retry count on a runtime task isn't supported and the platform overrides it to 0, then shows this code for runtime jobs. Treat it as unverified, and don't rely on it for runtime tasks | any error or batch server restart |
| Retryable / idempotent class | `implements BatchRetryable` with `isRetryable()` (10.0.18+), or `batchInfo().parmIdempotent(true)`; admins override in *System administration > Setup > Batch class configuration overrides* | SQL transient connection errors, with back-off from 5 s to 5 min |

- Mark a class retryable **only when running it twice is safe**: section 3's progress marks make it so.
- Don't catch `Exception::TransientSqlConnectionError` and throw something else; the platform then can't retry. Let it propagate (or wrap it as the nested exception). [Retry]

## 5. Parallel batch tasks

Split a large job into tasks the batch servers run in parallel. Learn compares three patterns: [Parallel]

| Pattern | Fits | Watch |
| --- | --- | --- |
| One task per work item | few items, dependencies between them | many tasks hit batch throttling and slow other jobs |
| Bundling (N items per task) | even workloads | uneven work leaves threads idle |
| Top picking (N tasks pull from a staging table) | uneven workloads | needs a staging table to track progress |

- The controller's service, running in batch, adds the tasks to its own job as **runtime tasks**: one per bundle, or N identical pickers. Learn describes the patterns but not the code: confirm the calls with the d365fo MCP (`get_object_info` on `BatchHeader`, its `addRuntimeTask` and `save`), and copy a standard job that does it.
- Each task follows section 3: its own short transactions, progress recorded, failures recorded per unit. Top picking needs the pick itself to be safe for two pickers: take a row with an update that only one can win (a status change checked in the `where`), in its own transaction.
- Capacity = batch servers × threads per server (default 8 threads, at most 16); user licences set it, and only Tier-4/5 sandboxes can raise it. A one-box development environment has one AOS, so don't judge throughput there. [Capacity] [UDE FAQ]

## 6. Bulk writes: set-based operations

For many rows, use `insert_recordset`, `update_recordset`, `delete_from` and `RecordInsertList` (or `RecordSortedList`) `.insertDatabase`: one statement instead of a round trip per row. [Data perf]

They **fall back to row by row**, silently, when the table needs per-row work: [Data perf]

| Situation | `delete_from` | `update_recordset` | `insert_recordset` | `RecordInsertList` | Override |
| --- | --- | --- | --- | --- | --- |
| Overridden `insert`/`update`/`delete` | yes | yes | yes | yes | `skipDataMethods` |
| Delete actions | yes | no | no | no | `skipDeleteActions` |
| Database log enabled | yes | yes | yes | no | `skipDatabaseLog` |
| Alerts set up for the table | yes | yes | yes | no | `skipEvents` |
| Valid time state table | yes | yes | yes | yes | none |
| Non-SQL table | yes | yes | yes | yes | none |

- A `skip*` call keeps the operation set-based by **skipping that logic**: your table's `insert()` override, its delete actions, the database log or alerts. Use it only when the skipped logic truly doesn't apply to this write; otherwise the per-row path is the correct one.
- **A data event handler forces the fallback too, and Learn's table doesn't list it.** On tables with `[DataEventHandler]` methods for Inserted and Updated, every `update_recordset` ran `update()` once a row, also with `skipDataMethods(true)`, and the handlers can sit in any model (observed on a 10.0.49 UDE; one of the two alone, `insert_recordset` and `delete_from` weren't tried).
  - Where the handler may be skipped, `skipEvents(true)` is the first thing to try: count the statements to see whether it helps. With an X++ handler it wasn't tried; with active Dataverse data events it brought such a statement from minutes to 0.06 s (`xpp-business-events` section 4).
  - On a table you own, put the rule in `insert()` or `update()`, which `skipDataMethods` does skip, and let a bulk path that skips them do what the rule needs itself (a change log's rows, for example, in one `insert_recordset`).
  - List the table in `.fno-xpp.json` under `setBasedTables`, and the lint reports the next handler (XPP025). To see it at run time, count the statements (`xpp-performance` section 1).
- When something else forces the fallback, "all the skip* settings are ignored": the overridden method runs anyway. [Data perf]
- Measure before and after: a set-based write that falls back is as slow as the loop it replaced.

## 7. Parameters change: version them

The batch server stores the packed parameters. When the parameter list changes, jobs already scheduled fail with "An error occurred while unpacking parameters" unless `unpack` handles every older version: keep a `#CurrentVersion` and one macro list per version, and switch on `conPeek(_packed, 1)`. A data contract that only gains members is simpler, but test unpacking a job scheduled before the change. [Versioning]

## 8. Interactive but not blocking

*Real async* (preview) runs a SysOperation without blocking the user: extend `SysOperationServiceController`, override `canRunAsRealAsync()` (return `true`, ideally behind your own feature check) and `getSysRealAsyncOperationId()`; an admin enables `SysRealAsyncOperationsFeature` and *Client performance options > Enable real async operations*. [Real async]

## 9. Porting a Business Central job queue entry

A BC job queue entry runs a codeunit or report on a schedule. In F&O: the codeunit's `OnRun` logic becomes the service method, the job queue parameters become the data contract, and the recurrence becomes a batch job recurrence set up as data (not code). BC codeunits often commit per record (`Commit()`); keep that as section 3's one transaction per unit. Mark it retryable only if the BC codeunit was safe to rerun. See `al-to-xpp-porting`.

## 10. Verify

`xpp-write-test` for the service method (call it directly with a contract; no batch server needed): a unit that fails is recorded and the others finish (a level-0 test: `TestTransactionMode::None`, `xpp-write-test` Isolation); a second run does nothing new; the set-based write produced the same rows as the per-row path. Then build and run it from the menu item in the UI loop. The build, SysTest and UI loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); a batch run on the batch server hasn't been run.

## References (read 2026-12-10; scheduling, restarts and set-based operations 2026-12-12)

- [Run process] Run a process (process automation; SysOperation, not RunBaseBatch): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/process-automation/run-process
- [Batch class] Create a batch class (Learn, 2026-03-13): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/create-batch-class
- [Overview] Batch processing overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-processing-overview
- [Priority scheduling] Priority-based batch scheduling (2026-03-13): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/priority-based-batch-scheduling
- [Retry] Enable batch retries (2026-03-13): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/retryable-batch
- [Versioning] Batch parameter versioning: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-parameter-versioning
- [Parallel] Batch parallelism and multi-threading (2026-03-16): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/perf-test/batch-para-multi-thread
- [Capacity] Batch capacity (2026-03-13): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-capacity
- [Transactions] X++ transactional integrity (2026-12-09): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-transaction
- [Data perf] Conversion of operations from set-based to record-by-record (2026-12-09): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-data-perf
- [SQL locking] Transaction locking and row versioning guide (SQL Server; "keep transactions as short as possible"): https://learn.microsoft.com/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide
- [Real async] Real async feature enhancements (preview): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/real-async
- [CAR] Customization analysis report (BPCheckBatchJobsEnabled): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report
- [UDE FAQ] Unified developer experience FAQ (single AOS): https://learn.microsoft.com/power-platform/developer/unified-experience/finance-operations-faq
- [SysOperation] SysOperation framework overview (AX 2012, archived; Learn's real-async page still links it): https://learn.microsoft.com/previous-versions/dynamicsax-2012/developer/sysoperation-framework-overview
