---
fno-version: [all]
domain: code-quality
keywords: [complexity, indentation, recursion, method-size, refactoring]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Keep methods below complexity 30 and avoid data-driven recursion

## Description

AppChecker's `ComplexityIndentationCombined` rule reports methods on classes and tables with a complexity above 30 (branches and loops counted plus one), as an error when indentation also goes deeper than 2 levels. `RecursiveMethods` reports recursive methods: when the depth depends on business data, the stack can overflow.

## Best Practice

Split long methods into small, well-named ones, which also gives other models clean Chain of Command points. Replace recursion over business data (hierarchies, BOMs) with a loop and an explicit stack or a set-based query.

## Anti Pattern

A 400-line `run()` with nested `if`/`while` six levels deep; a recursive walk over a functional location tree of unknown depth.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/ComplexityIndentationCombined.xq`, `rules/X++/RecursiveMethods.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
