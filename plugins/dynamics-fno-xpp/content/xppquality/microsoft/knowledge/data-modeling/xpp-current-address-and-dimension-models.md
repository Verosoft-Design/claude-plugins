---
fno-version: [all]
domain: data-modeling
keywords: [address, dimension, edt, ledgeraccount, table]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Use the current address and financial dimension frameworks

## Description

CAR reports table fields typed `AddressZipCodeId` or `AddressStateId` (`BPCheckAddressModel`) and fields typed `Dimension` or `LedgerAccount` (`BPCheckDimensionModel`): both mean the code predates the current address location model and financial dimension framework.

## Best Practice

Reference addresses through the Directory model's address location types, and dimensions or ledger accounts through the Dimensions model's types. Look up the current EDTs in a standard table with the d365fo MCP.

## Anti Pattern

A new table with its own ZIP code and state fields typed with the old address EDTs, or a `Dimension` array field.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckAddressModel`, `BPCheckDimensionModel`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
