---
fno-version: [all]
domain: ui
keywords: [saved-views, form, query, run, executequery, relative-dates, sysqueryrangeutil]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Keep saved views working: no opt-out, no query changes after the form runs, relative range values

## Description

Saved views have been mandatory since 10.0.29. A view stores a user's or an administrator's columns, and on list pages, Simple Lists and the grid of Details Master and Details Transaction forms also its filters and sorts. When a form loads, the default view's query is merged with the form's query. Learn names three ways a form's code breaks this. Opting the form out with `disableSavedViewsOnForm()` removes the view selector and publishing, which Learn says "isn't recommended". Changing the query after `super()` of `executeQuery()` or of `run()` "can cause the query aspect of a view to be ignored". A range value computed when the code runs, such as today's date or the current user, is saved into a view as a fixed value, so the view shows stale data or fails for another user.

## Best Practice

Leave saved views on. Change the form's query before it first runs: in the data source's `init()` after its `super()`, or in `executeQuery()` before `super()`. Write a range that depends on the day, the user or the company as a `SysQueryRangeUtil` method in parentheses, such as `(currentUserId())`, `(currentCompany())` or `(Day(0))`, so it is evaluated each time the query runs. A custom filter control implements `queryFiltersChanged()` and calls `element.formCustomFilterChanged()`. Remember that a menu item with a query runs its query instead of the default view's, with a message to the user; since 10.0.32 `EnableSavedViewQueryPriority`, called before `super()` of `init()`, gives the view priority.

## Anti Pattern

`this.disableSavedViewsOnForm()` in a form's `init()`. Ranges added or reset in `run()` after `super()`, followed by `research()`. A range value built from `today()` or `curUserId()` at run time instead of `(Day(0))` or `(currentUserId())`.

## Source

- Microsoft Learn, *Build forms that fully utilize saved views*: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/understanding-saved-views (page dated 2026-03-12, read 2026-12-16). Paraphrased; Microsoft documentation, CC BY 4.0.
- Microsoft Learn, *Platform updates for version 10.0.29* (Saved views: Mandatory): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/get-started/whats-new-platform-updates-10-0-29 (read 2026-12-16). CC BY 4.0.
