---
fno-version: [all]
domain: extensibility
keywords: [chain-of-command, coc, next, extension-method]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Call next on every path of a Chain of Command method

## Description

AppChecker's `callsnext` rule reports extension methods where not all paths call `next`. A path without `next` skips the base method and every other model's wrapper. (AppChecker's own `ExcludedRules.lst` leaves this rule out of its default run, so check it yourself.)

## Best Practice

Call `next` exactly once, at the top level of the method, before or after your logic. If behaviour must change conditionally, change the inputs or the result around `next`, never skip it.

## Anti Pattern

`if (cond) { return; } next validateWrite();`, or `next` only inside a `try`.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/callsnext.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
