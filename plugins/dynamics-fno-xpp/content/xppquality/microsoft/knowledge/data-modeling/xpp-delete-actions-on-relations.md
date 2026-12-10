---
fno-version: [all]
domain: data-modeling
keywords: [delete-action, on-delete, relation, referential-integrity, table]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Give every table relation a delete behaviour

## Description

CAR's `BPCheckMissingDeleteActions` reports relations whose delete action or *On Delete* is `None`. Without one, deleting the parent leaves orphan rows or fails late. The rule skips temp, in-memory, reference, staging and parameter tables.

## Best Practice

Decide per relation: `Cascade` for owned children (lines of a document), `Restricted` when children must block the delete, `CascadeRestricted` for the cases between. Set it on the relation (*On Delete*) or as a delete action.

## Anti Pattern

Work order lines related to their header with *On Delete* = None, so deleting a header leaves its lines behind.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckMissingDeleteActions`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
