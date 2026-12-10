---
fno-version: [all]
domain: security
keywords: [aosauthorization, table-protection, table-inheritance, security]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Keep AOSAuthorization consistent across a table inheritance chain

## Description

AppChecker's `TableTPFIntegrity` rule reports tables in an inheritance chain where one table has AOS authorization (the Table Protection Framework) and the other doesn't. Access through the parent or the child then follows different rules.

## Best Practice

Set `AOSAuthorization` the same way on the base table and every derived table, and grant the matching permissions in the same privileges.

## Anti Pattern

Protecting a derived table's sensitive data with `AOSAuthorization` while its base table, readable through the same rows, has none.

## Source

- microsoft/Dynamics365FO-AppChecker `rules/X++/TableTPFIntegrity.xq` at commit `07124ead370a3da60a1065852d6737d3aee78fe1` (2025-06-23). MIT, Copyright (c) Microsoft Corporation. Described, not copied.
