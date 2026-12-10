---
fno-version: [all]
domain: code-quality
keywords: [reflection, system-reflection, dotnet, maintainability]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Avoid System.Reflection in X++

## Description

AppChecker's `SystemReflection` rule reports X++ code that uses `System.Reflection`. Code reached by reflection can change without the compiler noticing.

## Best Practice

Use X++ metadata and attribute APIs (`DictClass`, `DictMethod`, attribute classes) or a direct call. If .NET reflection is unavoidable, isolate it and cover it with a test.

## Anti Pattern

Calling a private method of a standard class through `System.Reflection` to avoid an extension point request.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/SystemReflection.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
