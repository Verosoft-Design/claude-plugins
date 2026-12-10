---
fno-version: [all]
domain: performance
keywords: [table-group, cache-lookup, table-properties, metadata]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Match a table's Cache Lookup to its Table Group

## Description

CAR's `BPCheckTablePropertyMismatch` reports tables whose *Cache Lookup* doesn't fit their *Table Group*: for example a `Main` table with `NotInTTS` or `EntireTable`, or a `Group` or `Parameter` table with a lookup setting that doesn't suit how rarely it changes.

## Best Practice

Pick the table group first (Parameter, Group, Main, Transaction, WorksheetHeader, WorksheetLine and so on), then the cache lookup that suits it, the way standard tables of the same group do. Check a standard table of the same group with the d365fo MCP before choosing.

## Anti Pattern

`EntireTable` on a large master data table, or `None` on a parameters table read on every posting.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckTablePropertyMismatch`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
