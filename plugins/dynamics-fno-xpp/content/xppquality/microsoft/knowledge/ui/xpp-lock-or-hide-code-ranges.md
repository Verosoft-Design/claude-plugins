---
fno-version: [all]
domain: ui
keywords: [form, range, addrange, rangestatus, filter]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Lock or hide the query ranges a form adds in code

## Description

A range added in a form's `init` is a filter the user can see and remove unless it is locked or hidden. CAR's `BPCheckLockQueryRange` reports ranges added in `init` without `RangeStatus::Locked` or `RangeStatus::Hidden`.

## Best Practice

After `addRange`, call `status(RangeStatus::Locked)` when users may see but not change the filter, or `status(RangeStatus::Hidden)` when it is internal. Don't rely on form ranges for security: use privileges and, where needed, data security policies.

## Anti Pattern

Restricting a form to the user's own records with a plain range the user can clear from the filter pane.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckLockQueryRange`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
