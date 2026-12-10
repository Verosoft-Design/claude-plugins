---
fno-version: [all]
domain: data-modeling
keywords: [clustered-index, index, table, performance]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Give every table a clustered index

## Description

AppChecker's `TableIndex` rule reports tables with no clustered index. Without one, SQL stores the table as a heap, and reads by key get slower as it grows.

## Best Practice

Set the table's *Clustered Index* to the index that matches the most common access path, usually the alternate key or the parent key for line tables.

## Anti Pattern

A new transaction table with indexes defined but *Clustered Index* left empty.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/TableIndex.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
