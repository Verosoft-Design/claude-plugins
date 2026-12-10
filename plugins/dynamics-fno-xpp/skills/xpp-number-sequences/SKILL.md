---
name: xpp-number-sequences
description: Add Dynamics 365 F&O number sequences to a new module, grounded in Microsoft Learn - NumberSeqModule element, parameters table, NumberSeqApplicationModule class with loadModule, numRef methods, getting numbers in code and forms, scopes, continuous vs noncontinuous, preallocation. Use when a new record type needs generated IDs, or when porting Business Central number series (No. Series).
argument-hint: "[record type that needs numbers]"
---

# Number sequences

A **reference** is a record type that needs an identifier (work order number). An admin sets up a **number sequence** (format, scope, continuous or not) and links it to the reference, usually from the module's parameters page. Code asks the reference for the next number. [Overview]

**Learn's only developer walkthrough for a new module is the archived AX 2012 one.** The objects it names still exist in F&O, but F&O forbids overlayering, so two steps change: the `NumberSeqModule` element comes from an **enum extension**, and the module class must be registered the way F&O's own module classes are. Before writing either, look at a standard module (d365fo MCP: `search` for `NumberSeqModule*` classes, `get_object_info` on one, `find_references` to see how it's registered) and copy its pattern. [AX 2012 framework] [Scope extension]

## 1. Objects

| Object | What | Note |
| --- | --- | --- |
| EDT | the number field's type (`TAGWorkOrderId`) | the reference is keyed by this EDT |
| `NumberSeqModule` enum extension | your module's element (`TAG`) | AX 2012 added it to the base enum; in F&O extend it |
| Parameters table | `TAGParameters`: `Key` field, `find()`, `numberSeqModule()` returning your element, one `numRef<Type>()` per reference | copy a standard parameters table's methods (AX 2012 used `BOMParameters`) |
| Module class | extends `NumberSeqApplicationModule`: `numberSeqModule()` and `loadModule()` | register it like a standard module (see above) |
| Parameters form | *Number sequences* tab showing the references | copy it exactly from a standard parameters form (AX 2012: `CustParameters`) |

The configuration key on your module decides whether its references show up in *Number sequences > References*. [AX 2012 framework]

## 2. Define the reference

```xpp
protected void loadModule()
{
    NumberSeqDatatype datatype = NumberSeqDatatype::construct();

    datatype.parmDatatypeId(extendedTypeNum(TAGWorkOrderId));
    datatype.parmReferenceHelp(literalStr("@TAGLabels:WorkOrderIdHelp"));
    datatype.parmWizardIsContinuous(false);
    datatype.parmWizardIsManual(NoYes::No);
    datatype.parmWizardIsChangeDownAllowed(NoYes::No);
    datatype.parmWizardIsChangeUpAllowed(NoYes::No);
    datatype.parmSortField(1);
    datatype.parmWizardHighest(999999);
    datatype.addParameterType(NumberSeqParameterType::DataArea, true, false); // company scope
    this.create(datatype);
}
```

Load it once, then generate the sequences: *Organization administration > Number sequences > Number sequences > Generate* runs the setup wizard. AX 2012 loaded the module with a one-time job; in F&O that's a runnable class. Confirm the load step against how a standard module gets loaded. [AX 2012 framework]

## 3. Get a number

```xpp
public static NumberSequenceReference numRefTAGWorkOrderId()     // on TAGParameters
{
    NumberSeqScope scope = NumberSeqScopeFactory::createDataAreaScope(curext());
    return NumberSeqReference::findReference(extendedTypeNum(TAGWorkOrderId), scope);
}

workOrder.WorkOrderId = NumberSeq::newGetNum(TAGParameters::numRefTAGWorkOrderId()).num();
```

- **Forms:** use `NumberSeqFormHandler` (declared on the form, created with `NumberSeqFormHandler::newForm(<ref>.NumberSequenceId, element, <datasource>_DS, fieldNum(...))`, with `formMethodDataSourceCreatePre`/`formMethodDataSourceCreate` around `super()` in the data source's `create`, `formMethodDataSourceDelete` in `delete` and `formMethodDataSourceWrite` in `write`); compare with a standard F&O form that uses one before copying. [AX 2012 framework]
- **APIs and data management:** OData and DMF don't run form code. OData runs the entity's `validateWrite` (mandatory fields) **before** `insert()`. On 10.0.46 it didn't require the entity key: a non-mandatory GUID key left empty passed and was set in `insert()` (`xpp-data-entities`). So a **non-mandatory** number can be set in the table's `insert()` the same way. A **mandatory** one would fail `validateWrite` first: assign it, only when the field is empty, in the entity's `defaultRow` (OData calls it after setting the request's values and before `validateWrite`), and keep the same check in the table's `insert()` for X++ callers. Not in `initValue`: that runs before the request's values are mapped, so it would take a number even when the caller sends one. Decide whether callers may send their own number (BC's *Manual Nos.*) and add contract cases for both: create without the number, create with one. *Unverified on an environment: the contract tests decide.* [Defaults] [OData]

## 4. Choose the setup

- **Scope:** Shared, Company, Legal entity or Operating unit; Company and Legal entity can combine with fiscal calendar periods. Company scope restarts numbering per company. New scope types can be added through extensions (a long list of extension points). [Overview] [Scope extension]
- **Format:** segments: scope segments, Constant, Alphanumeric (`#` digits, `&` letters), for example `WO-######`. [Overview]
- **Noncontinuous** unless a regulation needs gap-free numbers: continuous sequences cost more and recycle cancelled numbers. Enable **preallocation** on the *Performance* FastTab for noncontinuous sequences that issue many numbers; continuous ones also preallocate (5 by default, 10.0.36+). [Overview]

## 5. Porting a Business Central number series

| Business Central | F&O |
| --- | --- |
| `No. Series` + `No. Series Line` (starting no., increment, ending no.) | number sequence with its format and largest value |
| Setup table field (`Work Order Nos.`) | reference on your parameters table, keyed by the EDT |
| code that gets the next number from the series | `NumberSeq::newGetNum(ref).num()` |
| *Default Nos.* / *Manual Nos.* | the sequence's *Manual* setting and the *change down/up allowed* settings (`parmWizardIsManual`, `parmWizardIsChangeDownAllowed`, `parmWizardIsChangeUpAllowed`) |

Keep the same format as the BC series when clients or users parse the number. See `al-to-xpp-porting`.

## 6. Verify

A SysTest that inserts a record without a number and checks one was assigned, and one per path (form, OData). The build, sync and SysTest loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); this number-sequence case hasn't been run.

## References (read 2026-12-10)

- [Defaults] Validations, default values, and unmapped fields (Learn): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/validations-defaults-unmapped-fields
- [OData] Open Data Protocol, validate methods in call order (Learn): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/odata
- [Overview] Number sequences overview (Learn, 2026-03-10): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/number-sequence-overview
- [Scope extension] Extend the scope of number sequences (Learn, 2026-03-27): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/extend-number-sequence-scope
- [AX 2012 framework] Number sequence framework (AX 2012, archived; the only Learn walkthrough of a new module): https://learn.microsoft.com/previous-versions/dynamicsax-2012/developer/number-sequence-framework
- Not on Learn: how F&O registers a new `NumberSeqApplicationModule` subclass, and how a module is loaded without AOT jobs. Copy a standard module through the d365fo MCP and confirm with a build.
