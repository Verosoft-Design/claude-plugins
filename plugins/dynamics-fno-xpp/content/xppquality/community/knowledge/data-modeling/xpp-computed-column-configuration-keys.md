---
fno-version: [all]
domain: data-modeling
keywords: [data-entity, computed-column, configuration-key, database-sync]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# A computed column checks the configuration key of every field it reads

## Description

A data entity's computed column is a static method that returns SQL. The database sync calls it to build the entity's view, and it is never called again at run time. When the method throws, the column has no value: Microsoft Learn says the sync "catches the exception, sets the value of that column to NULL, and logs a warning", and tells you to check configuration keys in the method. On a 10.0.49 unified developer environment on 2026-12-17, `SysComputedColumn::returnField` refused a field whose configuration key was off. The sync log said that the view could not be created in the database, the older view stayed in place, and every row showed a blank with no error in the app. The same model was right on a machine where the key was on, so a test there passes. Source: Learn, "Computed columns and virtual fields in data entities" (read 2026-12-18).

## Best Practice

For each field a computed column reads, ask which configuration key the field or its type has. Read the field only when `isConfigurationkeyEnabled` is true for that key, and return a blank literal of the same type otherwise. Test the method with the key off. After each sync, search its log for views that could not be created. After a change to a computed column, sync the entity: a code-only deploy keeps the old SQL.

## Anti Pattern

A computed column that calls `SysComputedColumn::returnField` on a product dimension or another field that has its own configuration key, without a check. A column that is blank in one environment and right in another, explained as missing data.
