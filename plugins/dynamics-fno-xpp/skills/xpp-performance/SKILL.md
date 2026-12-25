---
name: xpp-performance
description: Keep Dynamics 365 F&O X++ fast on Azure SQL (UDE, sandbox, production), where every statement is a round trip that a dev VM's local SQL Server hides - count the statements a call sends, read lookups for the set, insert set-based (SysDa insert_recordset), index TempDB join tables, keep rows only X++ reads in memory, and time bounds that hold on both. Use when writing or reviewing X++ that reads or writes many rows, a computed read or an entity's postLoad, or when a check passes on a dev VM and misses its time on a UDE.
argument-hint: "[class or call] [what is slow]"
---

# Performance on Azure SQL

A UDE, a sandbox and production run on Azure SQL. A cloud-hosted dev VM runs SQL Server on the same machine. Every statement X++ sends is a round trip, and on Azure SQL each one costs much more, so code that sends a statement a row looks fine on the dev VM and is slow everywhere else.

Measured while building a product's third phase (2026-12-15): one call, a readiness check over 5,000 work orders, took 2.4–2.6 s on a 10.0.46 dev VM and 17.0–28.7 s on a 10.0.49 UDE. It sent 10,508 statements. After the fixes below it sent 162, and took 2.0 s on the VM and 3.6–4.3 s on the UDE.

## 1. Count statements, not only seconds

- **Count what a call sends.** A dev-only helper in the test module snapshots SQL's plan cache before and after the call: `sys.dm_exec_query_stats` summed by `query_hash`, with `sys.dm_exec_sql_text` for the text [Query stats]. Keep X++'s statements (their SQL names the `PARTITION` column) and print the costliest. It counts other sessions' statements too, so leave a margin. It runs direct SQL, so it stays in the test module and never ships (review article `xpp-no-direct-sql`). It ran on the dev VM and on a UDE.
- **Pin the shape with a test.** Run the call on n rows and on 10n rows, and assert that the second sends only a little more: a statement a row shows at once. After the fixes, 500 work orders sent fewer than 225 statements more than 50; before, about 5,000 more. Assert that both counts are above 0, or a broken counter passes.
- **Time bounds.** Keep the dev VM's bounds as the gate. On a UDE the same code still ran up to 2.49 times slower after the fixes, so a bound there is the VM's times 3. Tell the two apart by `SERVERPROPERTY('EngineEdition')`: 5 is Azure SQL Database, 8 a managed instance [SERVERPROPERTY]. A UDE has one AOS and isn't a performance environment (`fno-ude` section 5), so its times are a check, not a benchmark; its statement counts are real.

## 2. Read for the set, not for the row

- **No lookup inside a loop.** A status, an order type's setting or "does an assignment exist" read once a row is a statement a row. Read it for the whole set before the loop, into a `Map` or `Set`: one select with a join, an exists join or a range of keys. The readiness check's per-order lookups became two reads for the whole set.
- **Work that repeats within one transaction is done once.** Code that runs from a table's `update()` can run hundreds of times in one save. Keep what it has done, or read, in a static `Map` together with `appl.curTransactionId(true)`, and start again when that ID changes. Put `curExt()` in the map's key, because one transaction can span companies: 0.1 ms a repeated call instead of 4.5 ms (observed on a 10.0.49 UDE; Learn has no page on the method). Keep only what the transaction itself can't change, and don't use it at transaction level 0.
- **An entity's `postLoad` runs once a row**, whatever `$select` asks for. A virtual field that reads the row's record again by its key is a statement a row on every OData page. Build it from the entity's own fields, and read only for the rows that truly need it. Observed: 10,000 rows through an entity went from 10,052 statements to 34 (5.9 s to 2.1 s on the VM, 17.7 s to 3.9 s on the UDE).
- **Read the fields you use.** A wide table read whole costs every field's transfer: 5,000 work orders at 81 fields against the 12 the call needed. Use a field list, or a SysDa projection.

## 3. Insert set-based

- **Rows that come from a query go in one statement.** Use `insert_recordset`, or SysDa when the query is built at run time from the caller's filter: `SysDaInsertObject` with its fields, a `SysDaQueryObject` whose projection lists the source fields in the same order, then `new SysDaInsertStatement().insert(insertObject)` [SysDa] [Insert]. One statement, however many rows.
- **`RecordInsertList` into a TempDB table sent one INSERT a row** (observed on the dev VM and on a UDE, counted as in section 1: 10,000 inserts for 5,000 keys and 5,000 result rows). Learn says an array insert goes in one database trip [Insert], and lists "non-SQL tables" among the cases that fall back to row by row without saying whether a TempDB table is one [Data perf]. Don't count on it for a TempDB table: count the statements.
- When set-based statements fall back to row by row (a data event handler does it too), and what `skip*` skips: `xpp-batch-jobs` section 6, and the review article `xpp-set-based-operations`.

## 4. Temporary tables

- **Index a TempDB table on the column a query joins on.** The readiness check joined its work orders to a TempDB table of their keys, which had no index. Azure SQL scanned that table once for each work order (12.5 s of a 19 s call); the dev VM's SQL Server didn't. An index on the join column fixed it. F&O creates a TempDB table at run time, so a new index on one arrived with a code-only deploy, with no database sync (observed on a UDE).
- **Rows only X++ reads stay in memory.** Rows you fill and hand back, such as a computed read's answer (`xpp-data-entities` section 5), don't need SQL. Put them in an in-memory buffer: `setTmp()` on a regular table's buffer, before the first insert [System tables]. A TempDB table can't take `setTmp()` (observed), so declare a regular table that nothing ever writes to; it needs a database sync once, like any table. Inserts into the buffer cost no round trip. Another buffer reads it with `setTmp()` and `setTmpData(<buffer>)`, where a TempDB buffer is shared with `linkPhysicalTableInstance(<buffer>)`; `isTempDb()` tells them apart.
- **TempDB for what SQL joins, memory for what X++ reads.** The keys a query joins on go in TempDB (one `insert_recordset`, indexed). The rows the caller gets back go in memory.

## 5. Evidence

Quote, for the call you changed: its statements and its time, before and after, on the dev VM and on a UDE, and the shape test. "Faster on the VM" alone proves little: the VM hides the round trips this skill is about.

## References

- [Insert] Insert data (`insert_recordset`, `RecordInsertList` in one database trip; read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-insert
- [Data perf] Conversion of operations from set-based to record-by-record (read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-data-perf
- [SysDa] Access data by using the SysDa classes (read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/sysda
- [System tables] System tables, `Common` (`setTmp`, `setTmpData`, `isTempDb`, `linkPhysicalTableInstance`; read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/system-tables
- [Query stats] `sys.dm_exec_query_stats`: https://learn.microsoft.com/sql/relational-databases/system-dynamic-management-views/sys-dm-exec-query-stats-transact-sql
- [SERVERPROPERTY] `SERVERPROPERTY` (`EngineEdition` 5 = SQL Database, 8 = Azure SQL Managed Instance): https://learn.microsoft.com/sql/t-sql/functions/serverproperty-transact-sql
- Not on Learn for F&O as of 2026-12-15: a page on TempDB and InMemory tables, how `setTmp()` treats a TempDB table, and the round trips of an array insert into one.
