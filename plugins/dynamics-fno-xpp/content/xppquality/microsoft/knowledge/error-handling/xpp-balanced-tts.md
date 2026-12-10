---
fno-version: [all]
domain: error-handling
keywords: [ttsbegin, ttscommit, ttsabort, transaction]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Pair every ttsBegin with a ttsCommit in the same method and scope

## Description

AppChecker's `BalancedTtsStatement` rule reports methods where `ttsBegin` has no matching `ttsCommit` (or `ttsAbort`) in the same method and scope. A transaction opened in one method and closed in another, or closed only on some paths, leaves the TTS level wrong when an exception or an early `return` takes another path.

## Best Practice

Open and close the transaction in the same method, around the whole unit of work. Let exceptions unwind it; don't `return` from inside it.

## Anti Pattern

`ttsbegin` in a `prepare()` method and `ttscommit` in `finish()`; an `if` that returns between `ttsbegin` and `ttscommit`.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/BalancedTtsStatement.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
