---
fno-version: [all]
domain: code-quality
keywords: [parameters, side-effects, refactoring, readability]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Don't assign to a method's parameters

## Description

CAR's `BPCheckParametersModified` reports methods that change their own parameters. The caller passed a value; changing it inside the method makes the method harder to read and to wrap with Chain of Command.

## Best Practice

Copy the parameter to a local variable and change that, or return the new value.

## Anti Pattern

`_qty = _qty * unitFactor;` at the top of a method that later logs `_qty` as if it were the input.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckParametersModified`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
