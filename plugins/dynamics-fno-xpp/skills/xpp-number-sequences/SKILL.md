---
name: xpp-number-sequences
description: Add Dynamics 365 F&O number sequences to a new module, grounded in Microsoft Learn - NumberSeqModule element, parameters table, NumberSeqApplicationModule class registered through NumberSeqGlobal, references loaded by the parameters form, numRef methods, getting numbers in code and forms, who may set a sequence up, NumberSequenceTable handlers, scopes, continuous vs noncontinuous. Use when a new record type needs generated IDs, when concurrent writers collide on "last number + 1", or when porting Business Central number series (No. Series).
argument-hint: "[record type that needs numbers]"
---

# Number sequences

A **reference** is a record type that needs an identifier (work order number). An admin sets up a **number sequence** (format, scope, continuous or not) and links it to the reference, usually from the module's parameters page. Code asks the reference for the next number. [Overview]

**Learn's only developer walkthrough for a new module is the archived AX 2012 one.** The objects it names still exist in F&O, but F&O forbids overlayering, so two steps change: the `NumberSeqModule` element comes from an **enum extension**, and the module class registers itself through an event (section 2). Before writing either, look at a standard module (d365fo MCP: `get_object_info` on `NumberSeqModuleCustomer` and on `CustParameters`' form, `find_references` on `NumberSeqGlobal.buildModulesMapDelegate`) and copy its pattern. [AX 2012 framework] [Scope extension]

## 1. Objects

| Object | What | Note |
| --- | --- | --- |
| EDT | the number field's type (`MyWorkOrderId`) | the reference is keyed by this EDT; a string EDT, for any reference |
| `NumberSeqModule` enum extension | your module's element (`MyModule`) | AX 2012 added it to the base enum; in F&O extend it |
| Parameters table | `MyParameters`: `Key` field, `find()`, `numberSeqModule()` returning your element, one `numRef<Type>()` per reference | copy a standard parameters table's methods |
| Module class | extends `NumberSeqApplicationModule`: `numberSeqModule()`, `loadModule()`, and the registration subscriber (section 2) | |
| Parameters form | *Number sequences* tab listing the references | copy it from a standard parameters form (`CustParameters`) |

The configuration key on your module decides whether its references show up in *Number sequences > References*. [AX 2012 framework]

## 2. Define, register and load the references

```xpp
public final class MyNumberSeqModule extends NumberSeqApplicationModule
{
    protected void loadModule()
    {
        NumberSeqDatatype datatype = NumberSeqDatatype::construct();

        datatype.parmDatatypeId(extendedTypeNum(MyWorkOrderId));
        datatype.parmReferenceHelp(literalStr("@MyLabels:WorkOrderIdHelp"));
        datatype.parmWizardIsContinuous(false);
        datatype.parmWizardIsManual(NoYes::No);
        datatype.parmWizardIsChangeDownAllowed(NoYes::No);
        datatype.parmWizardIsChangeUpAllowed(NoYes::No);
        datatype.parmWizardHighest(999999);
        datatype.addParameterType(NumberSeqParameterType::DataArea, true, false); // company scope
        this.create(datatype);
    }

    public NumberSeqModule numberSeqModule()
    {
        return NumberSeqModule::MyModule;
    }

    [SubscribesTo(classStr(NumberSeqGlobal), delegateStr(NumberSeqGlobal, buildModulesMapDelegate))]
    public static void buildModulesMapSubscriber(Map _numberSeqModuleNamesMap)
    {
        NumberSeqGlobal::addModuleToMap(classNum(MyNumberSeqModule), _numberSeqModuleNamesMap);
    }
}
```

- **Register** through `NumberSeqGlobal.buildModulesMapDelegate`, as standard modules do: F&O then knows the module, and its setup data load loads every registered module's reference types.
- **Load on the parameters form.** In the form's `init`, as `CustParameters` does: `NumberSeqApplicationModule::createReferencesMulti([NumberSeqModule::MyModule], NumberSeqScopeFactory::createDataAreaScope())`, then fill the tab from `NumberSequenceReference::configurationKeyTableMulti(...)`. That creates the company's references when the form opens. A release that adds a reference type before F&O loads its setup data again needs the type loaded first: a static method on the module class that calls `new MyNumberSeqModule().load()` and `NumberSeqApplicationModule::flushCaches()` when the module's `NumberSequenceDatatype` rows aren't all there, called by the form before `createReferencesMulti`.
- Then *Organization administration > Number sequences > Generate* (the wizard) or the parameters form gives each reference its sequence.

Not on Learn. This registration and load built and ran on a 10.0.46 dev environment, with SysTest covering the load, the references and numbers taken as an integration user (observed).

## 3. Who may set a sequence up

**The decision: a write path that finds its company's reference without a sequence sets one up, with the caller's own rights; when the company's number sequence scope is missing, it refuses with a message that names the parameters form.** Only setup runs with an administrator's rights. Loading reference types and creating a company's number sequence scope write tables shared by every company, and F&O's own code for them bypasses table permissions (`NumberSeqApplicationModule.load`, `NumberSeqApplicationModule::initializeNumberSequenceReference`). Keep both in setup: the parameters form, the setup data load, an admin's action.

- A write path an integration user runs may set up only the company's number sequence and give the reference its sequence: the AOS checked table permissions on `NumberSequenceScope` and `NumberSequenceDatatype`, not on `NumberSequenceTable` and `NumberSequenceReference`, and a user holding only an integration role did that much (observed on a 10.0.46 dev environment).
- Set it up with the caller's own rights, and leave table permissions in force: `unchecked(Uncheck::TableSecurityPermission)` in your own code turns a missing setup into a hole any caller walks through.
- First writes at the same moment in a company without a sequence meet on a unique index: catch the `DuplicateKeyException` at transaction level 0 and take the winner's setup (`xpp-conventions-classes`, Transactions).

## 4. Get a number

```xpp
public static NumberSequenceReference numRefMyWorkOrderId()     // on MyParameters
{
    NumberSeqScope scope = NumberSeqScopeFactory::createDataAreaScope(curext());
    return NumberSeqReference::findReference(extendedTypeNum(MyWorkOrderId), scope);
}

workOrder.WorkOrderId = NumberSeq::newGetNum(MyParameters::numRefMyWorkOrderId()).num();
```

- **A manual sequence gives no number**: check the sequence isn't *Manual* before taking one, and say so when it is.
- **Concurrent writers:** "last number + 1" collides when two callers take a number at once. A noncontinuous sequence hands each caller its own number, on a database connection of its own, and a rolled-back write leaves a gap, as an AutoIncrement does (observed: six first writes at once each got a number). A rolled-back **test** leaves a gap too, so it never expects "highest + 1" (`xpp-write-test`). Use one where callers aren't serialized, for example OData writes.
- **Taking a number updates `NumberSequenceTable`.** `NumberSeq` updates the sequence's row for every number of a continuous sequence and for the first number of any sequence (observed on a 10.0.46 dev environment). A data event handler on `NumberSequenceTable` therefore runs when numbers are taken: subscribe to `Updating` (in `Updated`, `orig()` already holds the new values), and return at once unless a field you care about changed.
- **Forms:** use `NumberSeqFormHandler` (declared on the form, created with `NumberSeqFormHandler::newForm(<ref>.NumberSequenceId, element, <datasource>_DS, fieldNum(...))`, with `formMethodDataSourceCreatePre`/`formMethodDataSourceCreate` around `super()` in the data source's `create`, `formMethodDataSourceDelete` in `delete` and `formMethodDataSourceWrite` in `write`); compare with a standard F&O form that uses one before copying. [AX 2012 framework]
- **APIs and data management:** OData and DMF don't run form code. OData runs the entity's `validateWrite` (mandatory fields) **before** `insert()`. On 10.0.46 it didn't require the entity key: a non-mandatory GUID key left empty passed and was set in `insert()` (`xpp-data-entities`). So a **non-mandatory** number can be set in the table's `insert()` the same way. A **mandatory** one would fail `validateWrite` first: assign it, only when the field is empty, in the entity's `defaultRow` (OData calls it after setting the request's values and before `validateWrite`), and keep the same check in the table's `insert()` for X++ callers. Not in `initValue`: that runs before the request's values are mapped, so it would take a number even when the caller sends one. Decide whether callers may send their own number (BC's *Manual Nos.*) and add contract cases for both: create without the number, create with one. [Defaults] [OData]

## 5. Choose the setup

- **Scope:** Shared, Company, Legal entity or Operating unit; Company and Legal entity can combine with fiscal calendar periods. Company scope restarts numbering per company. New scope types can be added through extensions (a long list of extension points). [Overview] [Scope extension]
- **Format:** segments: scope segments, Constant, Alphanumeric (`#` digits, `&` letters), for example `WO-######`. [Overview]
- **Noncontinuous** unless a regulation needs gap-free numbers: continuous sequences cost more and recycle cancelled numbers. Enable **preallocation** on the *Performance* FastTab for noncontinuous sequences that issue many numbers; continuous ones also preallocate (5 by default, 10.0.36+). [Overview]

## 6. Porting a Business Central number series

| Business Central | F&O |
| --- | --- |
| `No. Series` + `No. Series Line` (starting no., increment, ending no.) | number sequence with its format and largest value |
| Setup table field (`Work Order Nos.`) | reference on your parameters table, keyed by the EDT |
| code that gets the next number from the series | `NumberSeq::newGetNum(ref).num()` |
| *Default Nos.* / *Manual Nos.* | the sequence's *Manual* setting and the *change down/up allowed* settings (`parmWizardIsManual`, `parmWizardIsChangeDownAllowed`, `parmWizardIsChangeUpAllowed`) |
| AutoIncrement entry number written by concurrent callers | a noncontinuous sequence (section 4) |

Keep the same format as the BC series when clients or users parse the number. See `al-to-xpp-porting`.

## 7. Verify

SysTests: a record inserted without a number gets one; one per path (form, OData); the parameters form's load creates the references in a company without them; the write path as a user holding only the integration role (`runAs`), in a company without the sequence. Concurrent first writes and their `DuplicateKeyException` catch run at level 0: test them in a `TestTransactionMode::None` class (`xpp-write-test`, Isolation). The build, sync and SysTest loops are verified (`xpp-feedback-loops`).

## References (read 2026-12-10)

- [Defaults] Validations, default values, and unmapped fields (Learn): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/validations-defaults-unmapped-fields
- [OData] Open Data Protocol, validate methods in call order (Learn): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
- [Overview] Number sequences overview (Learn, 2026-03-10): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/number-sequence-overview
- [Scope extension] Extend the scope of number sequences (Learn, 2026-03-27): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/extend-number-sequence-scope
- [AX 2012 framework] Number sequence framework (AX 2012, archived; the only Learn walkthrough of a new module): https://learn.microsoft.com/previous-versions/dynamicsax-2012/developer/number-sequence-framework
- Not on Learn: the registration through `NumberSeqGlobal.buildModulesMapDelegate`, the parameters form's load, which number sequence tables the AOS checks, and when `NumberSequenceTable` is updated. Each is marked observed above; confirm against a standard module through the d365fo MCP.
