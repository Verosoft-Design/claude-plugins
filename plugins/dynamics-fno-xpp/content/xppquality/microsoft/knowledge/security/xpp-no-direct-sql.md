---
fno-version: [all]
domain: security
keywords: [direct-sql, statement, executequery, executeupdate, sql-injection]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Access the database through X++, not direct SQL

## Description

CAR's `BPCheckSQLCode` reports direct SQL in X++, and AppChecker's `DirectSQL` rule reports calls such as `Statement.executeQuery` and `executeUpdate`. Microsoft gives the reasons: security, maintenance cost, and breakage when database objects change. Direct SQL also bypasses the security and data events X++ statements honour.

## Best Practice

Use X++ selects, set-based statements and the Query framework. If direct SQL is unavoidable, keep it in one reviewed class, never build it from user input, and document why.

## Anti Pattern

Building a SQL string with a customer name from a form field and passing it to `Statement.executeQuery`.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckSQLCode`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
- microsoft/Dynamics365FO-AppChecker `rules/X++/DirectSQL.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
