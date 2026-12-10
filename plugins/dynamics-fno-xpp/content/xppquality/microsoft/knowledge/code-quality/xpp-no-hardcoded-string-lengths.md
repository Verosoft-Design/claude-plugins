---
fno-version: [all]
domain: code-quality
keywords: [string-length, edt, str, constrained-string]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Use EDTs instead of fixed string lengths

## Description

AppChecker's `ConstrainedStringTypes` rule reports references to fixed string lengths (`str 20`). Microsoft's reason: a hard-coded length prevents customizations that would otherwise only change the EDT, and forces recompiling.

## Best Practice

Declare variables and parameters with the EDT of the field they hold (`TAGWorkOrderId id;`), so a length change on the EDT flows everywhere.

## Anti Pattern

`str 20 workOrderId;` next to a table field whose EDT is 30 characters long.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/ConstrainedStringTypes.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
