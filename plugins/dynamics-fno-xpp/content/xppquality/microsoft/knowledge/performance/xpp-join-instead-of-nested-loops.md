---
fno-version: [all]
domain: performance
keywords: [join, nested-loop, while-select, exists-join, n-plus-one]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Join related tables instead of nesting while select loops

## Description

A `while select` inside another loop runs one query per outer row. CAR reports nested data access loops (`BPCheckNestedLoopInCode`) and nested selects that could be joined (`BPCheckSelectwithJoin`); AppChecker's `NestedSearch` rule reports the same shape. CAR accepts an exception only when the code can't be rewritten without changing the business logic, and asks for that to be documented.

## Best Practice

Write one select with a `join` (or `exists join` / `notexists join` when the related table only filters). When the inner work really is per row and can't be joined, say why in a comment next to the loop so the next reviewer doesn't have to rediscover it.

## Anti Pattern

`while select workOrder { while select line where line.WorkOrderId == workOrder.WorkOrderId { ... } }` to sum lines per order, instead of one select with a join and `sum()` grouped by order.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckNestedLoopInCode`, `BPCheckSelectwithJoin`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/NestedSearch.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
