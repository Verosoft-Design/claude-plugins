---
fno-version: [all]
domain: code-quality
keywords: [skipdatamethods, skipevents, cursor, set-based]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Pass true to the skip methods; calling them without an argument does nothing

## Description

AppChecker's `skipResultsNeverUsed` rule reports `skipDataMethods`, `skipDeleteActions`, `skipDeleteMethod`, `skipDatabaseLog`, `skipEvents` and `recordLevelSecurity` called on a buffer as a statement with no argument. Called that way they change nothing; the result is just discarded.

## Best Practice

Call `buffer.skipDataMethods(true)` (and the other skip methods) with an argument when you mean to change the setting, and only where skipping is correct for that statement.

## Anti Pattern

`workOrder.skipDataMethods(); update_recordset workOrder ...` expecting the update method to be skipped.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/skipResultsNeverUsed.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
