---
fno-version: [all]
domain: extensibility
keywords: [extension-class, prefix, naming, extensionof]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Name extension classes with your prefix

## Description

AppChecker's `ExtensionsWithoutPrefix` rule reports extension classes without a prefix. Two models that both name a class `CustTable_Extension` collide at build time.

## Best Practice

Name extension classes `<Base><Prefix>_Extension` (for example `CustTableTAG_Extension`) or follow the repo's documented pattern, always with the model prefix and the `_Extension` suffix the compiler requires.

## Anti Pattern

`SalesTable_Extension` in a custom model.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/ExtensionsWithoutPrefix.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
