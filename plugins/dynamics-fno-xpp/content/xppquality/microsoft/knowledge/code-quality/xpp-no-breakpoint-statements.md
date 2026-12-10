---
fno-version: [all]
domain: code-quality
keywords: [breakpoint, debugging, code-review]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Remove breakpoint statements before committing

## Description

AppChecker's `Breakpoint` rule reports the `breakpoint` statement in X++ code. It is a debugging aid and has no place in shipped code.

## Best Practice

Use the debugger's own breakpoints. Search the diff for `breakpoint` before committing.

## Anti Pattern

A `breakpoint;` left in a posting method after a debugging session.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/Breakpoint.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
