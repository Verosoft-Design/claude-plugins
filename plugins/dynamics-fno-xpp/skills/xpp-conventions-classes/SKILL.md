---
name: xpp-conventions-classes
description: X++ code rules for classes in F&O metadata XML (transactions, retries and lock reads, dates and time zones, Chain of Command wrappers, extension target kinds, event handler classes, prepopulation through table init methods, select statement syntax, reserved words, form control access, verifying field names). Loads automatically when working on AxClass files.
user-invocable: false
paths:
  - "**/AxClass/*.xml"
---

# Classes and X++ code

Full rules and examples: `${CLAUDE_PLUGIN_ROOT}/reference/xpp-classes.md`. Core rules: the `xpp-conventions` skill. `get_knowledge` (kind `knowledge`) has the deeper rulebook: topics `coc-authoring`, `event-handlers`, `select-statement`, `sysoperation`, `number-sequences`, `security`.

- **Source lives in CDATA:** `<Declaration><![CDATA[ … ]]></Declaration>` and one `<Method><Name>…</Name><Source><![CDATA[ … ]]></Source></Method>` per method.
- **Chain of Command:**
  - get the signature first: `get_object_info` with `options: {"method": "<name>", "include": "signature"}`;
  - check existing wrappers with `extension_info` (mode `coc`, `method`);
  - `[ExtensionOf(tableStr|formStr|classStr|formDataSourceStr|formControlStr(...))]`, a `final` class named `…_Extension` (lint XPP014);
  - repeat the parameters **without default values** (XPP016);
  - call `next` once, unconditionally, at the top level.
- **Name the target kind:** `CustTable` is a table and a form. `this` is the buffer in a `tableStr` extension and the FormRun in a `formStr` one.
- **Event handlers** go in their own static class (`[FormDataSourceEventHandler(...)]`, `[FormControlEventHandler(...)]`, `[DataEventHandler(...)]`), never on form methods. A FormRun can't be cast to the form's class; call its methods on the FormRun.
  - **Put a rule about a row in the table's `insert()` or `update()`, not in an Inserted or Updated `DataEventHandler`**, when the table is yours and something writes it in bulk: with both handlers on a table, each `update_recordset` on it became a loop, also with `skipDataMethods(true)`; try `skipEvents(true)` where the handler may be skipped (`xpp-batch-jobs` section 6, lint XPP025).
- **Defaulting fields on create dialogs:** extend the table method the form's data source `initValue()` calls, not the form event. Read that `initValue()` with `get_object_info … include: "source"`.
- **Selects:** `order by`/`group by` before `where`, per join segment (lint XPP018). Flat `exists join` chains, not nested joins. `firstOnly`, `firstOnly10`, `firstOnly100`, `firstOnly1000`, but no arbitrary TOP N (use a Query). Compare RecId with RecId, and string ID with string ID: join through the master table when needed. No function calls in `where`; assign them to a variable first.
- **Reserved words** can't be names: `count`, `index`, `select`, `next`, `order`, `group`, `sum`, `str`, `date`… (XPP017); `field`, `table`, `insert`, `update` and `delete` are fine.
- **Verify every field and method name** before writing code: `get_object_info`, or the `fno-explorer` agent. Wrong field names (`ObjectGroup` instead of `ObjectType` on `EntAssetObjectTable`) were the most common build error in one product model.
- **Transactions:** a `throw` inside `ttsbegin`/`ttscommit` rolls back the whole transaction. Inside a transaction, only a catch that names `Exception::UpdateConflict` or `Exception::DuplicateKeyException` sees those two; every other exception skips the catches inside it. Retry those two only at transaction level 0: put the whole transaction inside the `try`, and in the `catch` rethrow when `appl.ttsLevel() != 0`, give up after a few tries (`xSession::currentRetryCount()`, then the `…NotRecovered` exception), else `retry`. [X++ exceptions: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-exceptions]
  - So the retry belongs to the **outermost runner** of an operation, the code that runs at level 0: the custom service operation's entry method, a bound OData action's method when the action isn't inside a `$batch` changeset (a changeset is all or nothing, so treat an action in one as running inside a transaction; the level an action runs at isn't measured), a batch task's `run`. Code deeper down, or any of these called inside a transaction (a `LegacyRollback` SysTest is one, and a default one may be: `xpp-write-test`), takes the rethrow branch.
  - A retry runs the whole `try` block again. Retry only an operation that commits once: one that commits in parts (one transaction per order, say) would run its committed parts again.
  - Typical cause: two callers taking the same "last number + 1" at once, colliding on a unique index. A noncontinuous number sequence avoids the collision altogether (`xpp-number-sequences`).
  - **A lock read must reach SQL: call `<buffer>.disableCache(true)` before `select pessimisticLock`.** On a table with a `CacheLookup`, the cache can answer the select, and then it takes no lock and nothing says so. Observed on a 10.0.46 dev VM with two sessions, on a table cached `NotInTTS`: once the transaction had read the row **for update** (which a form's or an OData update does), a `select pessimisticLock` on the unique key locked nothing; after a plain read it did lock. Set it on the buffer that selects: assigning the buffer from a `find()` afterwards drops it. Lint XPP024. Learn's sample for `NotInTTS` (AX 2012) shows the same: the first `select forupdate` of a transaction "uses the database", and the next one "uses the cache because the forupdate keyword was used previously". [Caching] For `Found` and `FoundAndEmpty`, that page says that a "select forUpdate in a transaction forces reading from the database"; we didn't try those settings. Learn describes `disableCache` in one line. [System tables]

    ```xpp
    MyStockCounter counter;

    ttsbegin;                               // the lock lasts until the transaction ends
    counter.disableCache(true);             // else the transaction's cache can answer, without a lock
    select pessimisticLock counter
        where counter.CounterId == _counterId;
    counter.LastValue += 1;
    counter.update();
    ttscommit;
    ```

  - **Lock in the order the standard code locks**, when both touch the same tables. Two orders of locking are a deadlock waiting for load; `xpp-purchasing-inventory` section 3 has the one for receipts.
- **Dates and times: one zone for a value.** Take a date and its time in the **same** zone, and pass that zone to `DateTimeUtil::newDateTime`. Without one, the value "will be created in the UTC time zone". [newDateTime]
  - A date field has no zone: such values "aren't stored in UTC and can't be associated with a time zone". [Time zones] Decide whose day it is. For a posting or due date, that's the company's (`DateTimeUtil::getCompanyTimeZone()`, which goes by the time zone of the legal entity's primary address: check that it's set); "Use your preferred time zone only when displaying combined dates and times." [Time zones]
  - The user's preferred zone was UTC for a service account and for batch (observed on 10.0.49). A date in that zone joined with a time in the company's gave records a day late, and only for the integration, never for the developer.
  - `getSystemDate(<zone>)` follows a session date someone set; `getToday(<zone>)` is the clock's day (observed on 10.0.46). `xpp-write-test` says which one a test can control.
  - `strFmt` prints a utcdatetime in UTC: convert it first (`DateTimeUtil::applyTimeZoneOffset`). A time zone enum's label shows the winter offset all year, so never compute with it. (Both observed on 10.0.49.)
- **Form controls from code:** `formControlStr(Form, Control)` is checked at compile time. Use it for controls defined in the form's XML; for runtime-only controls, use `element.design().controlName('X')` with a null check.
- **Tests:** SysTest classes extend `SysTestCase`; see `xpp-write-test`.

## References (Microsoft Learn, read 2026-12-24)

- [System tables] System tables, `xRecord` methods (`disableCache`): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/system-tables
- [Caching] Single-record caching (AX 2012, archived): https://learn.microsoft.com/previous-versions/dynamicsax-2012/developer/single-record-caching
- [newDateTime] `DateTimeUtil.newDateTime`: https://learn.microsoft.com/dotnet/api/dynamics.ax.application.datetimeutil.newdatetime
- [Time zones] Date and time data and time zones: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/date-time-zones
