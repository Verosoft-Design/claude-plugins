---
fno-version: [all]
domain: ui
keywords: [form, init, super, executequery, query, form-data-source]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Touch form controls and data after super() in init, and keep queries out of init

## Description

CAR has four rules about form start-up. `BPCheckInvalidInitFormMethod` reports statements that use `element` or `this` before `super()` in a form's `init`. `BPCheckSQLQueryInInit` reports a data access loop in `init`, which slows every opening of the form. `BPCheckNewQueryWithForm` reports `new Query()` in a form's `init` or `executeQuery`, which replaces the data source's query. `BPCheckinvalidExecuteQuery` reports `addRange` after `super()` in `executeQuery`, where it no longer affects the query that ran.

## Best Practice

Call `super()` first in `init`, then set up controls. Change the data source's existing query (`this.query().dataSourceTable(...)`) instead of building a new one. Add ranges before `super()` in `executeQuery`. Load data the form needs through its data sources, not with loops in `init`.

## Anti Pattern

`element.design().controlName(...)` before `super()`; `this.query(new Query())` in `executeQuery`; `qbds.addRange(...)` after `super()`.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckInvalidInitFormMethod`, `BPCheckSQLQueryInInit`, `BPCheckNewQueryWithForm`, `BPCheckinvalidExecuteQuery`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
