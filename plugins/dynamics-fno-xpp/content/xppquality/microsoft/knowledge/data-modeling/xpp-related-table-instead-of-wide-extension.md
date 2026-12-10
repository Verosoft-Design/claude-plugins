---
fno-version: [all]
domain: data-modeling
keywords: [table-extension, fields, schema, related-table]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Add a related table instead of many fields on someone else's table

## Description

CAR's `BPCheckNumberofNewFields` reports more than 10 fields added to a table by customization or extension (staging tables excepted). Wide extensions slow every read of the base table and tie your data to its lifecycle.

## Best Practice

Put your fields in your own table related to the base record (by its alternate key or RecId), and join when you need them. Keep extension fields to the few that must sit on the base row.

## Anti Pattern

Twenty fields added to a standard master data table through a table extension.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckNumberofNewFields`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
