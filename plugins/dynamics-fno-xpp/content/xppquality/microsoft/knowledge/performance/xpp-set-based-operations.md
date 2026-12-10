---
fno-version: [all]
domain: performance
keywords: [set-based, insert-recordset, update-recordset, delete-from, recordinsertlist, loop]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Use set-based operations instead of inserts, updates and deletes in a loop

## Description

Each `insert()`, `update()` or `delete()` in a loop is a round trip to the database. X++ has set-based statements for the same work: `insert_recordset`, `update_recordset`, `delete_from`, and `RecordInsertList` / `RecordSortedList` with `insertDatabase()`. CAR reports an `insert` call inside a loop (`BPCheckInsertMethodInLoop`, not for InMemory tables), and AppChecker flags `insert`/`doInsert` in loops and a single `delete` on the buffer of the surrounding `while select` where `delete_from` would do. Set-based statements fall back to row by row when the table overrides the data method, has delete actions (`delete_from`), has the database log or alerts on, or is valid-time-state. The `skipDataMethods`, `skipDeleteActions`, `skipDatabaseLog` and `skipEvents` calls avoid the fallback when skipping is correct, and CAR's `BPCheckSkipStatementValidation` reports set-based statements without them. An empty overridden table method (`BPCheckEmptyTableMethod`) causes the same fallback for nothing.

## Best Practice

Build rows with `RecordInsertList` and call `insertDatabase()` once, or express the change as one `insert_recordset`, `update_recordset` or `delete_from` with a `where` clause. Decide per statement whether the table's `insert`/`update`/`delete` logic must run; if not, call the matching `skip*` method before the statement. Delete table methods that only call `super()`.

## Anti Pattern

`while select` over thousands of rows calling `insert()` on another buffer each time; `while select forupdate` followed by `buffer.delete()` for every row with no other logic; an overridden `update()` that only calls `super()`, which silently turns every `update_recordset` on the table into a row-by-row loop.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckInsertMethodInLoop`, `BPCheckSkipStatementValidation`, `BPCheckEmptyTableMethod`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/InsertInLoop.xq`, `rules/X++/DeleteFromNotUsed.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
- Microsoft Learn, *Conversion of operations from set-based to record-by-record*: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-data-perf (page dated 2026-12-09, read 2026-12-10). Paraphrased; CC BY 4.0.
