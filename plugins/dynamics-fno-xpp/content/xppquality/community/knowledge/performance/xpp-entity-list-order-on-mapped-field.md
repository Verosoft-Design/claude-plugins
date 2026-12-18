---
fno-version: [all]
domain: performance
keywords: [data-entity, odata, orderby, paging, computed-column, index]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# A list is ordered by a mapped, indexed field, not by a computed column

## Description

A client pages a list with `$orderby`, `$top` and `$skip`. When the sort key is a computed column, SQL cannot use an index for it: it computes the column for every row of the company, sorts them all, and then returns one page. On a 10.0.46 dev VM and a 10.0.49 unified developer environment in December 2026, an entity that published its key as an upper-cased copy cost 2.6 ms a row and 0.25 ms a row after the key was mapped as a plain field. Every other computed column on the row costs time as well: an entity with 55 of them took about 9 ms a row. F&O's database ignores case when it compares strings, so an upper-cased key for sorting or lookup adds nothing.

## Best Practice

Publish the field that a list sorts and looks up by as a mapped field of the root table, with an index that starts with it. End the order with a unique field, so that pages never repeat or lose a row, and leave the extra tie-break out when the key is already unique in the company. Have clients send `$select` with the fields they show. Time a page at the customer's row count, on Azure SQL.

## Anti Pattern

`UPPER`, `ISNULL` or a concatenation around the field that `$orderby` names. Paging with no `$orderby`. A tie-break that no index covers, on a key that has no ties.
