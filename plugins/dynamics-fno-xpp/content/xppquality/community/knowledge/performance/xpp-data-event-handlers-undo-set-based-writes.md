---
fno-version: [all]
domain: performance
keywords: [dataeventhandler, update-recordset, skipdatamethods, set-based, bulk]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# No Inserted or Updated data event handler on a table that is written in bulk

## Description

Static methods with `[DataEventHandler(tableStr(…), DataEventType::Updated)]` and `Inserted` make every `update_recordset` on that table run `update()` once a row. `skipDataMethods(true)` doesn't prevent it. Observed on a 10.0.49 unified developer environment in December 2026, on tables with both handlers; one of the two alone, `insert_recordset` and `delete_from` weren't tried. Microsoft Learn's table of what makes a set-based statement fall back to record by record doesn't list event handlers. The cost lands far from the handler, in a posting or batch job that nobody changed.

## Best Practice

On a table you own, put the rule in the table's `insert()` or `update()`. Bulk code that calls `skipDataMethods(true)` then stays set-based, and does what the rule needs itself, in one more set-based statement. List such tables in `.fno-xpp.json` under `setBasedTables`. Where the handler may be skipped, try `skipEvents(true)` first, and count the statements. On a standard table you can't change, find out who writes it in bulk before you subscribe, and measure that path before and after.

## Anti Pattern

A handler on Inserted or Updated of a table with thousands of rows a run, added to stamp a field or write a log row. An `update_recordset` with `skipDataMethods(true)` that is assumed to be one statement, with no count of the statements sent.

## Source

- Observed on a 10.0.49 unified developer environment, December 2026. `skipEvents(true)` together with an X++ handler wasn't tried.
- Microsoft Learn, *Conversion of operations from set-based to record-by-record*: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-data-perf (read 2026-12-24).
- Checked by lint XPP025 for the tables a project lists.
