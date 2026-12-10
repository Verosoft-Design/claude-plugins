---
fno-version: [all]
domain: error-handling
keywords: [try-catch, ttsbegin, updateconflict, exception, transaction]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Inside a transaction, catch only the exceptions you can handle there

## Description

CAR's `BPCheckNoTTSTryBlock` reports a `try` inside a `ttsBegin` block whose `catch` doesn't name the exception. Microsoft's passing examples catch `Exception::UpdateConflict` or `Exception::UpdateConflictNotRecovered`; a bare `catch` inside the transaction fails the rule.

## Best Practice

Inside a transaction, catch named exceptions only, typically update conflicts you retry. Put general error handling outside the outermost `ttsbegin`/`ttscommit`, where the transaction has already been rolled back.

## Anti Pattern

`ttsbegin; try { ... } catch { error(...); } ttscommit;`, which hides the failure and continues inside a transaction the system has already aborted.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckNoTTSTryBlock`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
