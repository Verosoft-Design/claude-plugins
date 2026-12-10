---
fno-version: [all]
domain: performance
keywords: [firstonly, select, where-clause, function-call, local-variable]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Select one record with firstOnly and compare against local variables

## Description

AppChecker's `SelectUsingFirstOnly` rule reports outermost selects that use neither `firstOnly`, `nofetch` nor an explicit field list when a single record is wanted. CAR's `BPFunctionCallwithSelect` reports a function call inside a select statement: the call is evaluated as part of the statement instead of once before it.

## Best Practice

Use `select firstOnly` when the code reads one record, and list the fields it needs. Assign computed values (dates, IDs from a `find`) to local variables before the select and compare with the variables.

## Anti Pattern

`select custTable where custTable.AccountNum == this.accountNum()` with a method call in the `where` clause, or a plain `select` whose result is used as a single record.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPFunctionCallwithSelect`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/SelectUsingFirstOnly.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
