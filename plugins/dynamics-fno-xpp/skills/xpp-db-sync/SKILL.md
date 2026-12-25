---
name: xpp-db-sync
description: Synchronise the AxDB schema after X++ table, view or data entity changes on a Dynamics 365 F&O dev VM, as a partial sync of the named tables and entity views with SyncEngine (Windows integrated security, no SQL password), or drop them before deleting them from the model. Verified on a 10.0.46 dev VM with timings. Additive only; destructive changes need the user to name them.
argument-hint: "[table,entity,...]"
---

# Database sync

**Status: verified on a 10.0.46 dev VM** (platform 7.0.7778.29, 2026-12-10): a partial sync of one new table and its entity view took **68.7 s**, later syncs of the same two objects **40.2 s**, and dropping one view **9.8 s**. It ran `SyncEngine.exe` directly over SSH, as a local administrator, with Windows integrated security. The MCP's `dbSync` option and `Invoke-D365DbSync*` weren't the path used. **On a UDE** there is no `SyncEngine.exe` to call: the sync runs inside a deploy (`ude-deploy.ps1 -Mode Unified`, a full sync: 24.6 min, verified on 10.0.49 on 2026-12-11) or as a pac sync on its own. Not run: `pac package db-sync --db-sync Full`, the explicit form. Measured: the bare `pac package db-sync`, which is a full sync (24.8 min, run once by accident). Module sync fails with pac 2.17.1, and **a bare `pac package db-sync` is a full sync**: always pass `--db-sync` (`fno-ude` section 4).

Sync makes AxDB match the compiled metadata. Run it after a **successful build** that changed tables, table extensions, views or data entities, and before recycling the AOS (`xpp-build`).

## Rules

- **Additive only.** Adding tables, fields and indexes is safe. Dropping a field, renaming one, shrinking a string or changing a type can destroy data: stop and ask, and name the field and the table, as for `ForceSync`/`Recreate` in AL. Never pick a destructive option on your own.
- **The same gate as `xpp-build`:** nobody else's uncommitted work in the module. One sync at a time per machine.
- **Partial, never full, on a shared VM.** A full sync takes far longer, touches every module, and applies other packages' half-done metadata. Name exactly the objects you changed.
- **List every table and every data entity you changed.** An entity is a SQL view: a new or changed entity needs its own name in the list, next to its table.
- **Never print a connection string.** The command below uses Windows integrated security, so it contains no password. `Invoke-D365DbSync*` builds `-connect="…;Password=…"` from the VM's config, and `-OutputCommandOnly` prints it, password included: don't paste that output into chat, logs, issues or commits.

## Commands

**Partial sync** (PowerShell on the VM, as a Windows account with rights on AxDB, such as the VM's local administrator):

```powershell
$pld = '<PLD>'
& "$pld\bin\SyncEngine.exe" "-metadatabinaries=$pld" `
  '-connect=Data Source=localhost;Initial Catalog=AxDB;Integrated Security=True;Enlist=True;Application Name=partial sync' `
  -syncmode=partiallist -synclist=<Table>,<Entity> -skipInitialSchema -verbosity=Normal *> <log file>
```

- SyncEngine also checks a few kernel tables (`TimeZonesList`, `DatabaseLog`) and logs "schema has not changed" for them: expected.
- Table extensions: SyncEngine has `-tableextensionlist=<Table>.<Extension>` (what `Invoke-D365DbSyncPartial -SyncExtensionsList` passes); not measured.

**Drop before you delete:** before removing a table or entity from the model, drop its view or table, then delete the object and build:

```powershell
& "$pld\bin\SyncEngine.exe" "-metadatabinaries=$pld" '-connect=<as above>' -syncmode=drop -droplist=<Entity> -skipInitialSchema -verbosity=Normal
```

Dropping an entity view loses no data; dropping a table does, so the user names the table first. Allow only your own objects: a guard that refuses names without your prefix costs one line.

**Alternatives** (same SyncEngine underneath): the MCP's `build_d365fo_project { "modelName": "<Module>", "dbSync": ["<Table>", "<Entity>"] }`, or d365fo.tools `Invoke-D365DbSyncPartial -SyncList <Table>,<Entity>` and `Invoke-D365DbSyncModule -Module <Module>` (every table and table extension of the module; slower).

## Traps

- **An old view can survive a sync.** When a computed column's method throws, the view isn't rebuilt: the log says "The view … can not be created in the database", the older view stays, and the app shows blanks or old values with no error (observed on a 10.0.49 UDE, 2026-12-17). The usual cause is a field whose configuration key is off in that environment, so it passes on your VM and fails elsewhere. Search every sync log for that text. The fix is in the column's method (`xpp-data-entities` section 4).
- **A code-only deploy leaves computed columns as they were.** Their SQL is written at sync only. After you change one, sync the entity. A computed column that publishes the model's version is one of these: a deploy that only raises the number still needs a sync, or the environment keeps reporting the old version.
- **A table sync doesn't sync security.** A new role can't be assigned until `-syncmode=partialsecurity` has run with the roles, duties, privileges **and policies** you changed (`-rolelist= -dutylist= -privilegelist= -policylist=`; 23 s on a 10.0.46 dev VM), or a full sync. An extensible data security policy is the dangerous one: built but not synced, it filters nothing, and reads return every row with no error. A synced one outlives its build: remove a deleted policy with `-droppolicies=`. (Observed on a 10.0.46 dev VM.) Prove a policy with a read as a restricted user.
- **After you move an object to another module, or delete one**, delete the modules' `XppMetadata` and `Resources` folders and build again, or the object is found twice. Keep `bin`: the AOS and the batch service hold its files open. (Observed on a 10.0.46 dev VM.)

## Evidence

The SyncEngine exit code, its duration, and the lines of its log that mention your objects. Then check one changed table read-only:

```powershell
& "C:\Program Files\Microsoft SQL Server\Client SDK\ODBC\170\Tools\Binn\SQLCMD.EXE" -E -S localhost -d AxDB -W -Q "SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'TAGNEWTABLE'"
```

(`sqlcmd` is not on PATH in an SSH session; the path above is where 10.0.46 has it. F&O table names in SQL are upper case.)
