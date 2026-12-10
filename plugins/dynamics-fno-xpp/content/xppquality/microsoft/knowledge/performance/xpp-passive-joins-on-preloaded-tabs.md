---
fno-version: [all]
domain: performance
keywords: [form, allowpreloading, passive-join, tab-page, data-source]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Use passive joins for tab-page data sources on forms that preload

## Description

When a form has *AllowPreLoading* = Yes, a top-level data source bound to a tab page is queried as the form loads, even if the user never opens the tab. CAR's `BPCheckPassiveJoinUse` reports that combination when the data source's link isn't passive.

## Best Practice

Set the tab page's data source link type to passive and run its query when the tab is shown, or set *AllowPreLoading* to No on the form.

## Anti Pattern

A details form with six tabs, each with its own data source, all loading on open.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckPassiveJoinUse`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
