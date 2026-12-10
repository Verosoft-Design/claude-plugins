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

Call `next` exactly once, on every path, before or after your logic. If behaviour must change conditionally, change the inputs or the result around `next`, never skip it. Since Platform update 21, `next` may sit inside `try`/`catch`/`finally` for exception handling and clean-up. The one exception to "always call `next`" is a method marked `[Replaceable]`: its wrappers may break the chain, though only conditionally.

## Anti Pattern

`if (cond) { return; } next validateWrite();`, or `next` called only inside an `if`.

## Source

- Microsoft Learn, *Class extension - Method wrapping and Chain of Command*: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/method-wrapping-coc (read 2026-12-10). Paraphrased; CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/callsnext.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
