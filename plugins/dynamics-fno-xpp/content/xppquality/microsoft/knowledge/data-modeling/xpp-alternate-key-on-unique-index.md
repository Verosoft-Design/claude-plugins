---
fno-version: [all]
domain: data-modeling
keywords: [alternate-key, unique-index, natural-key, table]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Mark a unique index as the table's alternate key

## Description

CAR's `BPCheckAlternateKeyAbsent` reports tables that have a unique index but no alternate key. The alternate key is the table's natural key: data entities, relations and replacement keys build on it.

## Best Practice

Set *Alternate Key* = Yes on the unique index that identifies a record to users and integrations (the work order number, or the GUID an API exposes).

## Anti Pattern

A table identified only by RecId, with a unique index on its number that nothing marks as the key.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckAlternateKeyAbsent`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
