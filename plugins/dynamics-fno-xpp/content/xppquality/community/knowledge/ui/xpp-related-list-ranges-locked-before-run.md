---
fno-version: [all]
domain: ui
keywords: [saved-views, related-form, menufunction, range-status, oncreated, form-query]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# A button that opens a related list locks its ranges before run() and fills new rows in OnCreated

## Description

A button that opens another form filtered to the current record (an asset's work orders, a person's skills) sets ranges on the opened form's query. On a 10.0.46 dev VM on 2026-12-15 and 16, under a user's default saved view with a column filter, ranges set from code as open ranges were lost. 36 of one model's 72 such buttons listed other records' rows or opened another record, even though the code set the ranges again after `run()` and read the rows again. With each range set to `RangeStatus::Locked` before `run()`, and nothing on the query after it, every button kept its record and the view's filter applied on top. Switching views, Advanced filter > Reset, and a default view on the locked field itself all kept it. Learn describes the merge of the default view's query with the form's, but not which of the form's filters it keeps. `MenuFunction.create` already runs the form's `init()`. Calling `init()` again added the form's controls a second time, and the form failed to open ("A control with the name 'QuickFilterControl' already exists on the form").

## Best Practice

Create the form with `MenuFunction.create(args)` and don't call `init()` again. Find the data source on the button's table, and refuse to open the form when it has none rather than show every record. Set each range with `SysQuery::findOrCreateRange`, its value, and `RangeStatus::Locked`, then call `run()` and leave the query alone. A range does not fill a new row, so subscribe to the data source's `OnCreated` and copy the locked ranges that hold one value into the new row, never a `RecId`. Check every button under a conflicting default view (`xpp-ui-test`).

## Anti Pattern

Open ranges set after `MenuFunction.create`, then set again after `run()` with `research()`. `formRun.init()` after `MenuFunction.create`. A related list whose new rows don't take the record's key, so they vanish from the list. Copying a range on the record's own `RecId` into a new row.
