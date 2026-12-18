# Paging and list order on data entities

How a client reads a long list from an F&O data entity without losing, repeating or slowly sorting rows. Read it with the `xpp-data-entities` skill, whose section 9 has the raw OData measurements.

Learn documents `$skip`, `$top`, `$orderby`, and server paging "with a maximum page size of 10,000". [OData] The rest was observed on a 10.0.46 dev VM (2026-12-11 to 2026-12-17), or on a 10.0.49 UDE where a line says so.

## 1. Pick the paging

| The client | Use |
|---|---|
| shows a few pages of a list | `$top` and `$skip`, with an `$orderby` that ends in a unique field |
| walks a whole set that people change meanwhile (a sync, an export, an offline copy) | keyset paging through an action (section 2) |
| walks a whole set that nobody changes during the walk | `nextLink`, with no `Prefer` header |
| wants only what changed | change tracking or data events (`xpp-business-events`), not a walk |

- Without `$orderby`, or with ties in it, SQL may order two pages differently: a row shows twice and another never.
- `$skip` re-reads what it passes over, so late pages cost more. And when someone deletes a row on an earlier page during the walk, the next page skips one row; an added row makes one show twice. `nextLink` is the same thing: the link F&O writes holds `$skip` and `$top`. Keyset paging has neither problem.

## 2. Keyset paging needs an action

"The next 100 rows after the last key" can't be written in F&O's `$filter`: `gt`, `ge`, `lt` and `le` on a string field are 400, and so is any range on a GUID. Give the entity a collection action that reads the page in X++, where SQL compares the strings with the same collation that orders them:

```xpp
/// The rows after a key. For a walk WITHOUT a filter: a list that can be filtered needs
/// one typed parameter for each filter, or its second page shows rows that the first one left out.
[SysODataActionAttribute('nextPage', false),
 SysODataCollectionAttribute('return', Types::Record, 'MyWidgetEntity')]      // the entity's object name
public static List nextPage(DataAreaId company, str after, int pageSize)
{
    List rows = new List(Types::Record);
    MyWidgetEntity widget;

    if (pageSize < 1 || pageSize > 10000)
    {
        throw error("@MyLabels:PageSizeOutOfRange");
    }
    MyServiceRunner::checkCompany(company, privilegeStr(MyWidgetEntityView));   // exists, and the caller has a role there

    changecompany(company)
    {
        while select widget
            order by Code                        // unique in the company, so it needs no tie-break
            where widget.Code > after
        {
            rows.addEnd(widget);
            if (rows.elements() == pageSize)
            {
                break;
            }
        }
    }
    return rows;
}
```

**The third argument of `SysODataCollectionAttribute`:** the entity's **object** name worked (`MyWidgetEntity`, not its public name; observed). Learn describes it as "The public name of the OData resource that is contained in the collection". [OData] With the public name it wasn't tried.

Build it once as a class over any entity (SysDa: `SysDaQueryObject`, `top()`, typed `SysDaValueExpression`s) when more than one set needs it. Never build the query from text.

**The contract with the client**

- The client calls it only for the next page: `<key> gt '<last>'`, `$orderby=<key>` and `$top` become `after` and `pageSize`. An action that serves several orders takes the key's name as well, and refuses a name that isn't on its own list. The first page and `$skip` pages stay plain reads, with the same order.
- It stops at a page shorter than `pageSize`.
- The answer has the entity's own rows, serialized like a read. `$select` is ignored.
- **The key must be unique in the company.** If it isn't, a run of equal keys longer than a page loses rows. Page on a unique key. For a key with ties, order by the key and `Id`, and take the last `Id` as a parameter too.
- The client's other filter terms must reach the action, which the sample above doesn't do. Give each one a parameter, or parse them into typed comparisons. **Refuse what you can't express**, with a 400 and its name; never drop a term, or the client shows rows that the user filtered out. Hard cases: functions, `null`, a negated wildcard (SysDa has `like`, but neither `not` nor "not like").
- **`eq` with a `*` must mean the same on every page.** In a plain read it's a wildcard, so page 1 already matched `'A*'` that way. A typed `==` in the action compares the text, and page 2 comes back empty. Use `like` when the value holds a `*`, or refuse it.

**Security.** Grant Invoke on the action in **both** the View and the Maintain privilege. Check the company and the caller's role in it inside the action: `changecompany` alone would let the caller choose any company (`xpp-custom-services`, section 4).

**Cost.** 0.32 to 0.39 s a page, against 0.12 s for a plain read. Use it for the walk only.

**The same gap in other lists.** A filter such as "number from A100 to A200" is a text range too. Give those sets a read action (`filter`, `orderBy`, `top`, `skip`) and a count action that share the parser. SysDa has no offset, so `skip` reads the rows it passes over.

## 3. Make the order cheap

- **Sort on a mapped field with an index.** A computed sort key hides the index: with `UPPER(<key>)` published as the key, SQL computed and sorted every row of the company. Mapped as the plain field, the cost fell from 2.6 ms to 0.25 ms a row. F&O's database ignores case already, so an upper-cased copy for sorting isn't needed.
- **Every computed column on a row costs time**, also when the client doesn't show it: one entity with 55 columns took about 9 ms a row (10.0.49 UDE). Send `$select` with the fields on screen: 50 rows went from 0.85 to 0.54 s.
- **Cross-company reads are paged with `ROW_NUMBER() OVER (ORDER BY …)`.** With a tie-break that no index covers, SQL can compute every row's computed columns before it sorts: 0.31 s against 0.11 s at 206 rows. When the key is unique in the company, leave out the `,id` tie-break. Keep it when the key has ties.
- Measure at the customer's row count, warm, and read the query plan before you add an index (`xpp-performance`).

## 4. Same order as the reference system

- **Ties.** A reference API may break ties on its own key (document, then line number). F&O breaks them on what you send. `$orderby=documentNo,id` lists a document's lines in GUID order, where people expect line order: send `documentNo,lineNo`.
- **Case and punctuation.** F&O's SQL ignores case, and its collation treats a hyphen differently from a code-unit sort, so `ABC-1` and `ABCD` can swap when a client sorts in memory. Let SQL sort, or use the same rules for every page.
- **Grouped lists.** Order by the group field, then a unique key, and page on both.

## 5. Blank references in filters

- `<ref> eq null` is 400, and `<ref> eq ''` misses the rows where an outer join found nothing: the view holds NULL there.
- Publish the reference's `RecId` as 0 when there is none (`xpp-data-entities`, section 4) and let the client filter `<ref>RecId eq 0`.
- Don't solve it with a view that adds a blank row for each company: the reads took 2.6 to 5.4 s, against 23 to 156 ms.
- Then test a keyset walk over a list that has blank references, more of them than one page holds.

## 6. Test it

1. Seed more rows than two pages, with codes that differ only by a hyphen or a digit. Codes that differ only by case can't be seeded on a unique key, because SQL ignores case: send `after` in the other case instead, and expect the same page.
2. Walk the set both ways (`$skip`, then the action). Compare the keys in order, with no key twice and none missing.
3. Insert and delete a row on an earlier page in the middle of the walk.
4. Call the action as the integration user, as a user without the role in that company, and with a company that doesn't exist.
5. Walk a filtered list past its first page, also with a `*` in the filter, and compare it with `$skip` pages. Send a filter that the action can't express, and expect a 400.
6. Time one page in the middle of the set, at the customer's row count.

## References

- [OData] Open Data Protocol (OData), read 2026-12-18: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
