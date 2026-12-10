---
fno-version: [all]
domain: extensibility
keywords: [overlayering, enum, base-table, extension, upgrade]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Extend instead of overlayering enums and base tables

## Description

CAR reports overlayered enums whose new values are less than the highest existing value plus 10 (`BPCheckEnumUpgradeIssue`, not for extensible enums), and customization of specific base tables such as `SourceDocumentHeader` and `SourceDocumentLine` (`BPCheckBaseTableModified`). Microsoft's own models are sealed against overlayering; the rules still describe what goes wrong when code changes objects in place instead of extending them.

## Best Practice

Add enum values through an enum extension of an extensible enum, and add fields through a table extension or, better, your own related table. Never change a Microsoft package.

## Anti Pattern

Editing a standard enum's XML in a Microsoft package to add a value.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckEnumUpgradeIssue`, `BPCheckBaseTableModified`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
