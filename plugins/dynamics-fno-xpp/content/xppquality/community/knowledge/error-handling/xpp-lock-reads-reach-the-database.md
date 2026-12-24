---
fno-version: [all]
domain: error-handling
keywords: [pessimisticlock, disablecache, cachelookup, notintts, lock, concurrency]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# A lock read disables the buffer's cache first

## Description

`select pessimisticLock` locks a row only when the statement reaches the database. On a table with a `CacheLookup`, a select on a unique key can be answered from the cache. It then returns the row, takes no lock and reports nothing, so two sessions both go on. Observed on a 10.0.46 dev environment in December 2026, with two sessions and a table cached `NotInTTS`: after the same transaction had read the row for update, as a form's or an OData update does, the lock read locked nothing. After a plain read it did lock. `disableCache(true)` on the buffer before the select made it lock every time. Assigning the buffer from a `find` method afterwards dropped the setting.

## Best Practice

Call `disableCache(true)` on the buffer that selects, directly before `select pessimisticLock`, whatever the table's `CacheLookup` is today. Prove a lock with two sessions: the second one waits, then sees what the first one wrote.

## Anti Pattern

`select pessimisticLock` on a parameter, counter or order table with no `disableCache(true)` on that buffer. Setting it on one buffer and selecting into another. Setting it, then assigning the buffer from `find()`. A test in one session, which passes with or without the lock.

## Source

- Observed on a 10.0.46 dev environment, December 2026: `NotInTTS`, one AOS. Other cache settings and several AOS instances weren't tried.
- Microsoft Learn, *System tables* (`disableCache`: "Gets and sets the property that indicates whether caching is disabled."): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/system-tables (read 2026-12-24).
- Microsoft Learn, *Single-record caching* (AX 2012, archived), shows the same for `NotInTTS` in its sample: "The query uses the database because the forupdate keyword is used", then "The query uses the cache because the forupdate keyword was used previously". For `Found` and `FoundAndEmpty` it says that a "select forUpdate in a transaction forces reading from the database": https://learn.microsoft.com/previous-versions/dynamicsax-2012/developer/single-record-caching (read 2026-12-24).
- Checked by lint XPP024 for `select pessimisticLock`. It doesn't see `selectForUpdate`, a `Query` or SysDa, and it can't tell whether the transaction has read the row before.
