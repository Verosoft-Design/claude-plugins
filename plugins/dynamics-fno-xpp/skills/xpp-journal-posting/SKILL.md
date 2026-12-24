---
name: xpp-journal-posting
description: Post from your own X++ code through Dynamics 365 F&O's standard journals, grounded in Microsoft Learn - journal names, general and inventory (movement, adjustment, counting) journal lines through the tables' own methods, F&O's journal posting classes, ledger dimensions through the dimension facades, default dimensions merged in your order, posting switches off by default, period checks, warehouse-managed and non-stocked items, the caller's transaction; project and fixed-asset journals later. Use when your module must post costs, consumption or amounts to the ledger, inventory or projects, or when porting Business Central posting (gen. journal, item journal, job journal).
argument-hint: "[what posts] [ledger | inventory | project | fixed asset]"
---

# Posting through standard journals

**The rule: your module creates F&O journals and posts them with F&O's own posting classes. It never inserts ledger, inventory or project transactions** (`GeneralJournalAccountEntry`, `InventTrans`, `ProjCostTrans` and their kin).

Learn has no sentence that says this outright. It follows from three things Learn does say:

- Subledger entries are "created through accounting rules that are defined through the posting profile for each module", then transferred to the ledger. [Subledger]
- Each module has its own journals: general, inventory, project and fixed-asset journals. [General journal] [Inventory journals] [PMA] [FA setup]
- The posting classes are the extension points Microsoft opened to partners, for example `LedgerJournalCheckPost.checkJournal` and `.postJournal`, `InventJournalCheckPost_Movement.postTransLedgerMovement` and `ProjPostCostJournal.projTransCreate`. [Ext 7.3] [Ext 8.0.4]

Writing the transactions directly skips the posting profiles, the subledger transfer and every partner's extension of those classes.

## 1. Pick the journal

Goods that come from a vendor are received on their purchase order, not with a journal: `xpp-purchasing-inventory`, which also says when a transfer journal fits and when a transfer order does.

| What posts | Journal (name's journal type) | Tables | Posted by |
| --- | --- | --- | --- |
| An amount between two ledger accounts (labour cost, a non-stocked item, other costs) | General journal (`LedgerJournalType::Daily`) | `LedgerJournalTable`, `LedgerJournalTrans` | `LedgerJournalCheckPost` |
| A stocked item issued or received, offset to an account you choose | Inventory movement (`InventJournalType::Movement`) | `InventJournalTable`, `InventJournalTrans` | `InventJournalCheckPost` |
| A gain or loss that keeps the item group's accounts | Inventory adjustment | the same | the same |
| A physical count reconciled with on-hand | Counting | the same | the same |
| Hours, items or expenses on a project | Project hour, item and expense journals | the project journal tables | the project posting classes (`ProjPost…`) |
| An acquisition or adjustment of a fixed asset | General journal name of type *Post fixed assets* | `LedgerJournalTable`, `LedgerJournalTrans` | `LedgerJournalCheckPost` |

- **Movement or adjustment.** A movement journal takes "a general ledger offset account" you set, and is "useful if you want to overwrite the default posting accounts". An adjustment journal "doesn't let you select an offset account": the item group's posting profile decides. A counting journal posts the difference between the count and on-hand. [Inventory journals] [Inventory posting]
- **Non-stocked items** (item model group without *Stocked product*) produce no inventory transactions, so post their cost with a general journal line. [Costing FAQ]
- The table uses the UI names for the other journal types. Look up their enum values with the d365fo MCP (`get_object_info` on `InventJournalType`, `LedgerJournalType`) before you code against them.

## 2. Journal names and the posting switches

- **A journal name per kind of posting, in your parameters.** A journal name sets "default values for offset accounts, currency, and financial dimensions", the voucher series and, optionally, workflow approval. [General journal] The customer creates the names; your parameters reference them, and your code checks the name's journal type before using it (a general name for ledger lines, a movement name for issues).
- **The movement journal name's offset account** is `InventJournalName.LedgerDimension`, copied to the journal and each line. A line still without one when it posts is refused (observed on a 10.0.46 dev environment). Take the account from your own posting setup first, then the journal name, and refuse with your own message, naming the document and the item, when neither gives one.
- **Posting switches default off.** A new company posts nothing to the ledger until finance turns it on (a `NoYes` per kind of posting, in parameters or on a master). With a switch off, write only your own records. With a switch on and *automatic posting* off, create the journal and leave it open for finance.
- **Journal names under workflow approval: create the journal and leave it open** for its workflow, as with automatic posting off. Learn's own Asset Management does the same: its journals post automatically "if no approval workflow has been set up"; otherwise "a manager or clerk must validate and post" them. [EAM lifecycle]
- **One journal per posting** keeps each document traceable and stops two callers appending to, and locking, one shared journal. Put journal creation behind one method so a shared journal stays a one-place change.
- Keep the journal number, the voucher and, for items, the `InventTransId` on your own records: that is the link from your document to F&O's transactions, with no extension of a standard table.

## 3. Build the lines through the tables' own methods

General journal (`MyPostingService`, a sketch; confirm fields with `get_object_info` on `LedgerJournalTrans`):

```xpp
LedgerJournalName name = LedgerJournalName::find(_journalNameId);
if (!name.RecId || name.JournalType != LedgerJournalType::Daily)
{
    throw error(strFmt("@MyLabels:NotAGeneralJournalName", _journalNameId));
}

LedgerJournalTable journal;
journal.initValue();
journal.JournalName = name.JournalName;
journal.initFromLedgerJournalName();          // offset account, currency, dimensions, voucher series
journal.Name = _description;
journal.insert();

Voucher voucher = NumberSeq::newGetVoucherFromId(name.NumberSequenceTable, false).voucher();

LedgerJournalTrans line;
line.initValue();
line.JournalNum = journal.JournalNum;
line.Voucher = voucher;
line.TransDate = _date;
line.Company = curExt();
line.OffsetCompany = curExt();
line.AccountType = LedgerJournalACType::Ledger;
line.LedgerDimension = MyPostingService::ledgerDimension(_debitAccount, _defaultDimension);
line.OffsetAccountType = LedgerJournalACType::Ledger;
line.OffsetLedgerDimension = MyPostingService::ledgerDimension(_creditAccount, _defaultDimension);
line.DefaultDimension = _defaultDimension;
line.OffsetDefaultDimension = _defaultDimension;
line.CurrencyCode = Ledger::accountingCurrency();
line.ExchRate = ExchangeRateHelper::exchRate(line.CurrencyCode, _date);
line.AmountCurDebit = _amount > 0 ? _amount : 0;
line.AmountCurCredit = _amount < 0 ? -_amount : 0;
line.Txt = _text;
line.insert();
```

Movement journal: let F&O's journal framework fill the line, then set what is yours:

```xpp
InventJournalTable journal;
journal.initValue();
journal.JournalNameId = name.JournalNameId;
journal.initFromInventJournalName(name);
journal.Description = _description;
journal.insert();

InventJournalTrans line;
JournalTableData tableData = JournalTableData::newTable(journal);
JournalTransData transData = tableData.journalStatic().newJournalTransData(line, tableData);
transData.initFromJournalTable();               // the journal's offset account and dimensions
line.TransDate = _date;
line.ItemId = _itemId;
line.initFromInventTable(InventTable::find(_itemId));   // unit, cost price, the item's default dimension
line.InventDimId = InventDim::findOrCreate(_inventDim).InventDimId;   // site, warehouse, location, batch, serial
line.Qty = -_qty;                                // an issue is a negative quantity; a return positive
if (_offsetAccount)
{
    line.LedgerDimension = _offsetAccount;
}
line.DefaultDimension = DimensionDefaultFacade::serviceMergeDefaultDimensions(_defaultDimension, line.DefaultDimension);
transData.create();                              // line number, voucher, the line's own checks
```

- Leave the issue's cost to F&O: "until inventory close or recalculation has been run, issue transactions are posted at the calculated running average cost price", and inventory close settles them. [Inventory close]
- **The cost you read after posting isn't final.** [Inventory close] Don't test it with `if (cost)`: that takes a posted 0 for a missing cost and puts your estimate back. Read it from the posted transactions, keep the link to each journal line, and treat it as an estimate until inventory close. Site costs, price units and unit conversions: `xpp-purchasing-inventory` section 9.
- An item on standard cost or moving average refuses a cost of your own on its line (observed on 10.0.49): send none, and read what posted.
- One line per inventory dimension split (one per batch or serial).

## 4. Post with F&O's classes, inside the caller's transaction

```xpp
if (!_autoPost || name.WorkflowApproval)
{
    return;                                      // the journal stays open
}
LedgerJournalCheckPost::newLedgerJournalTable(journal, NoYes::Yes).runOperation();
if (!LedgerJournalTable::find(journal.JournalNum).Posted)
{
    throw error(strFmt("@MyLabels:JournalNotPosted", journal.JournalNum));
}

JournalCheckPost checkPost = InventJournalCheckPost::newPostJournal(journal);
checkPost.parmThrowCheckFailed(true);            // a failed check throws instead of only logging
checkPost.runOperation();
```

- **Both run inside your transaction** (observed on a 10.0.46 dev environment, general and movement journals posted inside an outer `ttsbegin`). So write your own records, create the journals and post them in one transaction: when F&O refuses the posting, it throws, and the whole call rolls back, your records included. Don't catch the error inside the transaction (`xpp-conventions-classes`, Transactions).
- **Missing posting setup refuses the whole call.** An item whose item group has no *Inventory issue* account was refused with "Setup of ledger account for Inventory issue is not specified", and the call rolled back (observed). Tell the customer which setup posting needs, and test with an item that lacks it.
- **Security:** an integration user holding only the module's own role created and posted a general journal through the module's code; no extra privilege was needed (observed on a 10.0.46 dev environment). Test each journal type the same way, as the integration user (`xpp-security`).

## 5. Financial dimensions

- **Default dimensions on your masters and documents:** a `DimensionDefault` field (EDT `DimensionDefault`) pointing to an immutable value set, edited on forms through `DimensionDefaultingController`. [Dimension defaulting]
- **Merge in your own order.** "The dimension framework doesn't set the precedence for defaulting behavior": your process decides. `DimensionDefaultFacade::serviceMergeDefaultDimensions` merges two to four sets "without checking if they're valid"; `serviceMergeValidDefaultDimensions` keeps only values valid for the ledger. [Dimension defaulting] Where two sets hold the same dimension, the first argument's value won (observed on a 10.0.46 dev environment): pass the highest priority first, and assert the order in a test.
- **Ledger dimensions come from the facade**, never from `DimensionAttributeValueCombination` rows you build: `LedgerDimensionFacade::serviceCreateLedgerDimension` combines a default account with zero to three default dimensions. [Dimension defaulting]

  ```xpp
  public static LedgerDimensionAccount ledgerDimension(MainAccountRecId _mainAccount, DimensionDefault _defaultDimension)
  {
      return LedgerDimensionFacade::serviceCreateLedgerDimension(
          LedgerDefaultAccountHelper::getDefaultAccountFromMainAccountRecId(_mainAccount), _defaultDimension);
  }
  ```

- Inventory and project journal lines carry the default dimension itself (`DefaultDimension`); posting builds the ledger dimensions.
- A main account's fixed dimensions override defaults at posting. [Default dimensions]

## 6. Gates to check before building

- **The posting date.** Ledger periods have a status and a list of "which users can post accounting transactions to periods". [Fiscal calendars] Check the date before the first line, with the check posting uses, so a journal left open can be posted later too: `LedgerFiscalCalendar::checkLedgerPeriodDateModuleByUser(CompanyInfoHelper::fiscalCalendarRecId(), _date, SysModule::Ledger, false)` (`SysModule::Invent` for inventory). Not on Learn: it built and ran on a 10.0.46 dev environment; confirm it with `get_object_info`.
- **Warehouse-managed items.** Learn notes that a journal move doesn't update a location's status fields (its status and last activity): "If you move inventory by using a journal or other non-WMS processes, the fields aren't updated". [WHS location status] F&O posts a movement-journal line for such an item without refusing it (observed on a 10.0.46 dev environment). Learn doesn't say journals are wrong for these items; refusing them, and leaving them to warehouse work, is this skill's choice. To make it, refuse before the journal: `WHSInventEnabled::exist(_itemId)`, or the warehouse's `InventLocation.WHSEnabled`.
- **Batches and serials.** F&O's refusal of a batch the item doesn't have says only "Update has been canceled" (observed). Check `InventBatch::exist` yourself and refuse with the item and the batch in the message.

## 7. Project and fixed-asset journals (when you need them)

- **Projects.** Hours post through "an hour journal or timesheet", items through project item requirements or the project item journal, costs through expense journals. The project type decides the ledger: cost projects post to profit and loss, investment projects to WIP, time projects "aren't posted to the ledger". [PMA] [Project items] Workers act through resources (`ResourceFacade::findByWorker`; not on Learn and not run here: confirm it with `get_object_info`). From 10.0.45, a legal entity on Project Operations' modern architecture creates new projects in Dataverse: test project posting in such a legal entity too. [Modern architecture]
- **Fixed assets.** Each book has ledger accounts per transaction type in its posting profile. [FA posting profiles] An addition's cost "will have no impact on the value of the fixed asset"; "If the cost will be capitalized, then a write-up adjustment transaction must be posted separately". [FA addition]

## 8. Tests

Write SysTests in a company with demo data; a default test rolls back what it writes (`AutoRollback`, `xpp-write-test`). "Refused with your message" works there with `parmExceptionExpected`; "nothing written" after a refusal needs a test class at level 0, `TestTransactionMode::None`, that cleans up after itself (`xpp-write-test`, Isolation). Cases every posting module needs:

- switch off: no journal; automatic posting off: the journal is open, with its lines;
- automatic posting on: the journal is posted, and its voucher's ledger entries (or the item's inventory transactions and on-hand) are there;
- a journal name with workflow approval: the journal stays open;
- a date in a closed period, a warehouse-managed item, an unknown batch, a missing offset account: refused with your message, nothing written;
- an item without posting setup: refused, nothing written;
- the dimensions on the posted entries, with each source's priority.

Run the posting once as the integration user, too (`fno-contract-tests`).

## References (read 2026-12-12)

- [Subledger] Ledger and subledger: https://learn.microsoft.com/dynamics365/finance/general-ledger/ledger-subledger
- [General journal] General journal processing (journal names): https://learn.microsoft.com/dynamics365/finance/general-ledger/general-journal-processing
- [Inventory journals] Inventory journals: https://learn.microsoft.com/dynamics365/supply-chain/inventory/inventory-journals
- [Inventory posting] Inventory posting: https://learn.microsoft.com/dynamics365/finance/general-ledger/inventory-posting
- [Inventory close] Inventory close: https://learn.microsoft.com/dynamics365/supply-chain/cost-management/inventory-close
- [Costing FAQ] Inventory costing FAQ (Stocked product): https://learn.microsoft.com/dynamics365/supply-chain/cost-management/inventory-costing-faq
- [WHS location status] Warehouse location status: https://learn.microsoft.com/dynamics365/supply-chain/warehousing/warehouse-location-status
- [Ext 7.3] Extensibility changes in 7.3 (`LedgerJournalCheckPost`): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/extensibility-changes-73
- [Ext 8.0.4] Extensibility changes in 8.0.4 (`InventJournalCheckPost_Movement`, `ProjPostCostJournal`): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/extensibility/extensibility-changes-804
- [Dimension defaulting] Default financial dimensions (facades, precedence, immutable sets): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/financial/dimension-defaulting
- [Default dimensions] Default dimensions (fixed dimensions): https://learn.microsoft.com/dynamics365/finance/general-ledger/default-dimensions
- [Fiscal calendars] Fiscal calendars, fiscal years, and periods: https://learn.microsoft.com/dynamics365/finance/budgeting/fiscal-calendars-fiscal-years-periods
- [EAM lifecycle] Work order lifecycle states (journals post unless an approval workflow is set up): https://learn.microsoft.com/dynamics365/supply-chain/asset-management/setup-for-work-orders/work-order-lifecycle-states
- [PMA] Project management and accounting overview: https://learn.microsoft.com/dynamics365/project-operations/prod-pma/overview-project-management-accounting
- [Project items] Inventory consumption for projects: https://learn.microsoft.com/dynamics365/project-operations/prod-pma/stkprojectcostinventoryconsumption
- [Modern architecture] Move to the modern architecture: https://learn.microsoft.com/dynamics365/project-operations/prod-pma/move-to-modern-architecture
- [FA setup] Set up fixed assets: https://learn.microsoft.com/dynamics365/finance/fixed-assets/set-up-fixed-assets
- [FA posting profiles] Set up fixed asset posting profiles: https://learn.microsoft.com/dynamics365/finance/fixed-assets/tasks/set-up-fixed-asset-posting-profiles
- [FA addition] Enter an addition to a fixed asset: https://learn.microsoft.com/dynamics365/finance/fixed-assets/tasks/enter-addition-fixed-asset
- [Transactions] X++ transaction integrity: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-transaction
