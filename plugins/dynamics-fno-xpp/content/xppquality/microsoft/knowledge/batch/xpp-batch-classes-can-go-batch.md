---
fno-version: [all]
domain: batch
keywords: [runbasebatch, cangobatch, pack, unpack, batch]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Batch classes say they can go to batch and pack their state

## Description

CAR's `BPCheckBatchJobsEnabled` reports classes extending `RunBaseBatch` whose `canGoBatch` doesn't return true, and `BPCheckPackReturnsConnull` reports `SysPackable` classes whose `pack` returns `conNull()`: the batch server then has no parameters to run with.

## Best Practice

Return `true` from `canGoBatch` in every batch class. Return the version and the parameter list from `pack` (or `super()` where the base class packs), and version the list as Learn's batch parameter versioning page shows. For new work, prefer SysOperation with a data contract.

## Anti Pattern

A copied `RunBaseBatch` class with `pack()` returning `conNull()` because the dialog has no fields yet.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckBatchJobsEnabled`, `BPCheckPackReturnsConnull`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
