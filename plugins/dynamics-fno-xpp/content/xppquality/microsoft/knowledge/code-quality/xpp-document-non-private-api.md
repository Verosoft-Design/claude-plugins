---
fno-version: [all]
domain: code-quality
keywords: [xml-documentation, summary, public-api, documentation]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Document non-private classes and methods

## Description

AppChecker's `MissingClassDocumentation` and `MissingMethodDocumentation` rules report non-private classes and methods with no XML documentation comment. Other models extend these methods with Chain of Command, so their contract has to be written down.

## Best Practice

Give each non-private class and method a `/// <summary>` that says what it does and what callers can rely on, with `<param>` and `<returns>` where they add information.

## Anti Pattern

A public service method whose only documentation is its name.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/MissingClassDocumentation.xq`, `rules/X++/MissingMethodDocumentation.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
