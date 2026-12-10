---
fno-version: [all]
domain: performance
keywords: [forupdate, select, locking, occ, update]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Select forUpdate only when the method writes the record

## Description

`select forUpdate` prepares the record for an update and, depending on the table's concurrency model, takes locks. CAR's `BPCheckSelectForUpdateAbsent` reports a `forUpdate` select with no update (not for tables with optimistic concurrency control), and AppChecker's `SelectForUpdateAbsent` reports a `forUpdate` select with no `update`, `delete` or `write` call in the method.

## Best Practice

Use a plain `select` to read. Add `forUpdate` only in the method that then calls `update()`, `delete()` or `write()` on that buffer, inside `ttsbegin`/`ttscommit`.

## Anti Pattern

A `find(..., true)` call (which selects for update) used only to read a field, or `forUpdate` copied from another method that did write.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckSelectForUpdateAbsent`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/SelectForUpdateAbsent.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
