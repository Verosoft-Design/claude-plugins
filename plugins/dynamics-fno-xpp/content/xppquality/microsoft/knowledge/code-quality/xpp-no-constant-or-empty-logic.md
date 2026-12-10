---
fno-version: [all]
domain: code-quality
keywords: [constant-condition, boolean-literal, empty-loop, dead-code]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Remove constant conditions, boolean literals in logic and empty loops

## Description

AppChecker reports conditions that are always true or false (`ConstantConditions`) and `&&`/`||` expressions with a `true` or `false` literal (`BooleanExpressionWithLiteral`); CAR reports loops with no statements (`BPCheckEmptyLoop`). Each is leftover debugging or dead code that hides what the method really does.

## Best Practice

Delete the dead branch or loop, or turn the switch into a parameter or a feature check that names what it controls.

## Anti Pattern

`if (true || cond)`, `while (false) { ... }`, or `while select ... { }` with an empty body.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckEmptyLoop`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/ConstantConditions.xq`, `rules/X++/BooleanExpressionWithLiteral.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
