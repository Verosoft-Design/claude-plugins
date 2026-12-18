---
name: xpp-purchasing-inventory
description: Purchasing and inventory on standard Dynamics 365 F&O from X++ - create purchase orders and lines, confirm, post and correct product receipts, change management, requisitions and their release, planned orders and firming, project purchase orders, batches and serials, movement and transfer journals, item cost and price units. Use when code or an API orders, receives, requests or moves items, when linking your own document to purchase order lines, or on "Changes to the document are only allowed in state Draft", "Inventory transactions are not supported for this posting", "You cannot specify a project after the record has been saved", "Preparer on the purchase requisition must be current worker", an update conflict on PurchLine, or a cost that is off by the price unit.
argument-hint: "[purchasing or inventory task]"
---

# Purchasing and inventory on standard F&O

Use F&O's own documents and add only what it lacks: your link to them, and your answer to your client. Each standard step you skip (confirmation, the receipt, matching) is one that a buyer or an accountant will miss.

Facts from Learn carry a link in brackets. The rest is marked once here: **read in the standard code on 10.0.46 and observed on a 10.0.49 UDE, 2026-12-16 and 2026-12-17**, unless the line says otherwise. Samples are minimal and use your own labels and tables (`My…`).

| Task | Section |
|---|---|
| Order, line, price, link to your document | 1 |
| Confirm, change an approved order, delete | 2 |
| Receive, batches and serials, correct | 3 |
| Cost at receipt and at invoice | 4 |
| Purchase requisitions and release | 5 |
| Planned orders | 6 |
| Purchases for a project | 7 |
| Movement, adjustment and transfer journals | 8 |
| Units, item cost, price unit, variants | 9 |

Approvals from code are in `xpp-workflow`. Posting through journals is in `xpp-journal-posting`.

## 1. Orders and lines

```xpp
VendTable vendTable = VendTable::find(vendAccount);
PurchTable purchTable;
PurchLine purchLine;

ttsbegin;
purchTable.initValue(PurchaseType::Purch);
purchTable.PurchId = NumberSeq::newGetNum(PurchParameters::numRefPurchId()).num();
purchTable.OrderAccount = vendTable.AccountNum;
purchTable.initFromVendTable(vendTable);
if (!purchTable.validateWrite())
{
    throw error("@MyLabels:OrderRefused");
}
purchTable.insert();

purchLine.initValue(PurchaseType::Purch);
purchLine.PurchId = purchTable.PurchId;
purchLine.ItemId = itemId;
purchLine.PurchQty = qty;                  // in the purchase unit
purchLine.createLine(true, true, true, true, true, true);
ttscommit;
```

- `createLine` fills the line as the form does: unit, price from the trade agreements, tax groups, dimensions, delivery date. Set only what the caller really sent, or you replace the agreed price.
- A line without an item takes a `ProcurementCategory` and a `Name`. It creates no inventory transactions, and it's received as an expense. [Receipt]
- **Keep your fields in your own table**, keyed by the line's `RecId`, not in extensions you must fill on every path. For receipts, invoices and inventory transactions, follow the line's `InventTransId`: they all carry it.
- Write your link in a handler of `PurchLine`'s insert. Lines also come from requisitions, firming and the form.

## 2. Status, change management and edits

| Change management | At creation | To edit after approval |
|---|---|---|
| off | Approved [Approval] | edit, then confirm again: a changed confirmed order goes back to Approved [Changes] |
| on | Draft [Approval] | Request change puts it back to Draft, then it may need approval again [Approval] |

- "A PO creates inventory transactions only when it reaches the Approved status." [Approval] Never write `DocumentState` yourself.
- Confirm with `PurchFormLetter::construct(DocumentStatus::PurchaseOrder).update(purchTable, '', today)`. **Only a confirmed order can be received.** An approved one that isn't confirmed must be confirmed first; a Draft, In review or Rejected one is refused.
- Request change from code: select the order `forupdate` inside the transaction, then `VersioningPurchaseOrder::newPurchaseOrder(purchTable).createChangeRequest()`. A buffer read before `ttsbegin` fails with "Cannot edit a record in Purchase orders", and a test that runs in a rollback transaction doesn't show it.
- On an approved or confirmed order under change management, `PurchLine.update` refuses every change: "Changes to the document are only allowed in state Draft". The quantity to receive now isn't a change to the order, and F&O's own context class saves it:

```xpp
using (PurchLineSkipBusinessLogicContext context = PurchLineSkipBusinessLogicContext::construct())
{
    context.parmSkipUpdate(true);
    purchLine.update();                    // PurchReceivedNow only; run the line's own checks first
}
```

  Use it for that field and nothing else: it skips the line's business logic.
- **Read each line again just before you update it.** F&O archives a confirmed order's version at the first change and writes the order's other lines set-based, so a cursor's copy of the next line is stale (`UpdateConflict`). Collect the `RecId`s, then loop over them with `PurchLine::findRecId(recId, true)`.
- Read your own side record again too, after any standard call that updates the order.
- "After you confirm an order, you can no longer delete it." Cancel what remains, then finalize. [Approval] Under change management the cancellation goes through the workflow too. [Approval] Recall an order in approval before you delete it (`xpp-workflow`).

## 3. Product receipts

```xpp
PurchFormLetter letter = PurchFormLetter::construct(DocumentStatus::PackingSlip);
Common journal;

letter.update(purchTable, packingSlipId, receiptDate, PurchUpdate::ReceiveNow);
journal = letter.parmJournalRecord();
if (journal.TableId != tableNum(VendPackingSlipJour) || !journal.RecId)
{
    throw error(strFmt("@MyLabels:ReceiptNotPosted", purchTable.PurchId));
}
```

- **Check that it posted.** The call can return without a receipt, for example when no line has a quantity to receive.
- The product receipt number is required; it's "typically a reference to the packing slip". [Receipt] Take the client's number, else your number sequence. Refuse a number the same order already used, so a retried request doesn't receive twice.
- `PurchUpdate::ReceiveNow` reads `PurchReceivedNow` on **every** line. Set 0 on the lines that the caller left out, or you receive them.
- Post the receipt only. The invoice is a separate document with its own matching. [Matching]
- A short delivery leaves a remainder that still expects goods. Clear it with the line's Deliver remainder when nothing more will come. [Approval]

**Batches, serial numbers and locations** are registered on the line's inventory transaction before the receipt, one registration for each combination:

```xpp
InventTransOrigin origin = InventTransOrigin::findByInventTransId(purchLine.InventTransId);
InventTrans inventTrans;
InventDim inventDim;
TmpInventTransWMS tmp;
InventTransWMS_Register register;

select firstonly inventTrans
    where inventTrans.InventTransOrigin == origin.RecId
        && inventTrans.StatusReceipt == StatusReceipt::Ordered;

inventDim = inventTrans.inventDim();
inventDim.inventBatchId = batchId;         // the batch must exist for the item
inventDim = InventDim::findOrCreate(inventDim);

register = InventTransWMS_Register::newStandard(tmp);
tmp.initFromInventTrans(inventTrans);
tmp.initFromInventTransOrigin(origin);     // without it: "Cannot edit a record in Batches"
tmp.InventQty = registerQty;               // in the inventory unit
tmp.InventDimId = inventDim.inventDimId;
tmp.insert();
register.writeTmpInventTransWMS(tmp, inventTrans, inventTrans.inventDim());
if (!register.updateInvent(purchLine))
{
    throw error("@MyLabels:NotRegistered");
}
```

Read the ordered transaction again for each row, because a registration splits it. Refuse rows that don't add up to the quantity to receive, in the inventory unit.

**Corrections and cancellations.** "When correcting a product receipt, you can only reduce the received quantity"; to raise it, post a new receipt. A cancellation "posts a separate reversal transaction". [Receipt] For code that reacts to a receipt:

- A correction posts the receipt's line **again, with its new quantity**. Write only the difference from what you already hold, as a negative adjustment (quantity and cost both signed). Code that treats each posting as new counts the goods twice.
- A cancellation is a correction to 0. Test both, and a cancellation after a correction.
- Posting a correction from your own code wasn't run. Read how the product receipt journal's Correct and Cancel buttons call it before you write that.

## 4. Cost at receipt and at invoice

- Take the cost when the receipt posts, in the **accounting currency**, from the posted line. A price on the order isn't a posted cost.
- The invoice can carry another price. Adjust what you posted by the difference, and never post a second consumption.
- **Adjust the receipt F&O matched**, for the matched quantity: `VendInvoicePackingSlipQuantityMatch` joins the invoice line's and the receipt line's `SourceDocumentLine`. One invoice can match several receipts, and the oldest receipt isn't always the right one.
- A stocked item you already issued takes the difference through inventory close or recalculation. [Close] Don't adjust it again yourself.
- Capitalise the amount that posted, not the estimate.
- Keep one voucher for each vendor that settles on its own. Learn says of a single voucher with several vendors: "Don't use this method of posting". [Single voucher]

## 5. Purchase requisitions

Use a requisition when someone asks and a buyer orders. With the purpose *Consumption*, the demand "is always fulfilled by a purchase order". [Requisitions]

- Create it through the standard entities in X++ (`PurchaseRequisitionHeaderV2Entity`, `PurchaseRequisitionLineEntity`), so their defaults and checks apply. The preparer must be the session user's worker, or F&O refuses it: "Preparer on the purchase requisition must be current worker". Run it as that person (`xpp-workflow`, section 4), and refuse a user who isn't linked to a worker.
- The purchasing policies check every line. F&O can refuse an item outside the catalog, or a vendor the policy doesn't allow. [Policies] Pass its message to the client.
- Submit it through its workflow (`xpp-workflow`, section 3). When the submit is refused, delete the draft you just made. **A submitted requisition can't be deleted**; cancel its approved lines with `PurchReqCancel`. "Only purchase requisition lines that are approved can be canceled"; a line in review means recalling the whole requisition. [Requisitions]
- **Release** is a policy: automatic after approval, or by a buyer on *Release approved purchase requisitions*. [Requisitions] The order can land some seconds after the requisition reads Approved, so don't read it once and give up.
- **Carry your link to the order line.** F&O sets `PurchReqId` and `PurchReqLineRefId` before it inserts the line, on both release paths. Read them in your `PurchLine` insert handler.
- Release groups lines by vendor, buying legal entity and currency, not by project. One order can hold lines for two of your documents, so keep the link on the line, not on the header.
- Save the requisition number with the client's request key before you answer. A retry after a timeout must find it, not buy again.

## 6. Planned orders

- **Don't run planning from code.** It's a planner's scheduled run, on Planning Optimization; the built-in engine is deprecated. [Deprecated planning]
- A planned order made by your code must be **Approved** in the plan's active version. The next run keeps approved ones and replaces the others. [Maintain planned orders]
- Build it as the planned orders form's New does (`ReqPO`'s init methods, then `ReqPlannedOrder::construct().insertFromForm(reqPO, inventDim, '', '', false)`). It keeps only the item's **coverage dimensions**. For an item planned by site, the warehouse comes from the item's default purchase settings when it's firmed, so check that these name one.
- Firm with `ReqTransPoMarkFirm::newMap(marked)` and `run()`, where the map holds `ReqTrans` records by `RecId`. Whether one order is made per vendor is the firming parameter *Group by vendor*. [Firming]
- "Firmed planned purchase orders are automatically set to a status of Approved, regardless of the change management settings." [Approval] The buyer who firms is the approval. If that isn't enough for the customer, use requisitions.
- Planning writes `ReqPO` set-based: your insert and delete handlers don't run. Rebuild your copy in a batch job after a plan version becomes active.
- The first firming after a deploy took about 110 seconds. Warm it before a client with a shorter timeout calls it (`fno-ude`, section 5).

## 7. Purchases for a project

F&O's own path starts from the project: Manage > Item task > Purchase order. [Project PO] From code:

- Set `ProjId` **on the order header before its first save**, with `modifiedField` and `initFromProjInvoiceTable()`. Later, and on a line of an order without a project, F&O refuses: "You cannot specify a project after the record has been saved".
- Default the line in the form's order: from the order, from the item or category, then project, then activity, then project category if it's still empty. Call `modifiedField` after each one. Then `createLine` with its "init from order" and "init from item" switches off, or they write over the project's values.
- Prove it with a test that makes one line in code and one the way the form does, and compares them **field by field**. "Line property must be filled in" and "Project category must be filled in" are what a missed step looks like.
- The receipt and the invoice then post the project's cost. Don't post it from your own document as well.

## 8. Inventory journals

| You want | Journal | Offset account |
|---|---|---|
| issue or receive against an account you choose | movement | yours, on the journal or line |
| correct a quantity on the item's usual accounts | adjustment | from the item group's posting profile |
| move between warehouses, locations, batches | transfer | none: no "cost implications" |

[Journals] Building and posting them is in `xpp-journal-posting`.

- A transfer journal posts both sides at once. "In-transit inventory isn't tracked. If you need to track in-transit inventory, use a transfer order instead." [Journals] A transfer order is refused until the sending warehouse names a transit warehouse.
- Refuse items in a warehouse that uses advanced warehouse processes, unless you build for them: their moves go through warehouse work.
- A transfer line's amount follows the sign of its quantity. Sum signed amounts when you total a journal.
- **Keep a link for each journal line F&O posts.** One requirement can split into several lines (batches, locations), each with its own cost. Read the posted amounts from the inventory transactions, and treat 0 as a real cost, not as "missing".

## 9. Units, item cost and price unit

- A quantity is meaningless without its unit. Buy in the **purchase unit**, register and move in the **inventory unit**, and keep your own document's unit beside both. With a box of 12, a need for 12 each is one box; an order of 12 boxes is the usual bug. Convert with the item's own conversion, and compare only quantities in the same unit.
- **A price is per price unit.** The unit cost is price ÷ price unit, divided once. Guard against a price unit of 0.
- Take the item's cost for the **site** (and the variant, when variants have their own cost). With site costs, the item's general price can be 0 or wrong.
- **Test with an item that has two site costs and a price per 100.** Any other fixture passes with the bug in.
- A cost isn't final when the issue posts. It posts at the running average, else the default item cost [Running average], and inventory close or recalculation adjusts it later. [Close] Label it as an estimate, or read it again.
- Use the item's default order settings for minimum, multiple and standard quantities; they can be specific to a site. [Order settings]
- Product variants have **five** dimensions: configuration, size, color, style and version. [Dimensions] Code that carries four picks the wrong variant on an item with versions.
- A select with a field list fills only those fields: "All other fields have their default values". [Select] `RecId` is then 0, so `if (inventTableModule.RecId)` is false for a record that was found. Select `RecId` too.

## 10. Verify

- SysTest each path with and without change management (`xpp-write-test`). Set the parameter in the test and put it back.
- Run at least one test of each posting **without** a rollback transaction: a missing `ttsbegin` or `forupdate` hides inside one.
- Assert the inventory transactions, the voucher and your own record, not only the answer.
- Cover: a partial receipt, a second receipt, a correction, a cancellation, an invoice at another price, a purchase unit other than the inventory unit, a price unit other than 1, an item with versions.
- Number sequences, calendars and closed periods make fixtures flaky: `xpp-write-test` lists the traps.

## References (Microsoft Learn, read 2026-12-18)

- [Approval] Approve and confirm purchase orders: https://learn.microsoft.com/dynamics365/supply-chain/procurement/purchase-order-approval-confirmation
- [Changes] Review and accept changes to confirmed purchase orders: https://learn.microsoft.com/dynamics365/supply-chain/procurement/purchase-order-changes-after-confirmation
- [Receipt] Product receipt against purchase orders: https://learn.microsoft.com/dynamics365/supply-chain/procurement/product-receipt-against-purchase-orders
- [Requisitions] Purchase requisition overview: https://learn.microsoft.com/dynamics365/supply-chain/procurement/purchase-requisitions-overview
- [Policies] Purchasing policies overview: https://learn.microsoft.com/dynamics365/supply-chain/procurement/purchase-policies
- [Project PO] Create project purchase order: https://learn.microsoft.com/dynamics365/supply-chain/procurement/tasks/create-project-purchase-order
- [Matching] Accounts payable invoice matching overview: https://learn.microsoft.com/dynamics365/finance/accounts-payable/accounts-payable-invoice-matching
- [Single voucher] Single voucher with multiple customer or vendor records: https://learn.microsoft.com/dynamics365/finance/accounts-payable/single-voucher-multiple-customer-vendor-records
- [Firming] Firm planned orders: https://learn.microsoft.com/dynamics365/supply-chain/master-planning/planning-optimization/planned-order-firming
- [Maintain planned orders] Maintain planned orders: https://learn.microsoft.com/dynamics365/supply-chain/master-planning/maintain-planned-orders
- [Deprecated planning] Deprecated master planning overview: https://learn.microsoft.com/dynamics365/supply-chain/master-planning/deprecated-master-planning-overview
- [Journals] Inventory journals: https://learn.microsoft.com/dynamics365/supply-chain/inventory/inventory-journals
- [Close] Inventory close: https://learn.microsoft.com/dynamics365/supply-chain/cost-management/inventory-close
- [Running average] Running average cost price: https://learn.microsoft.com/dynamics365/supply-chain/cost-management/running-average-cost-price
- [Order settings] Default order settings for dimensions and product variants: https://learn.microsoft.com/dynamics365/supply-chain/production-control/default-order-settings
- [Dimensions] Product dimensions: https://learn.microsoft.com/dynamics365/supply-chain/pim/product-dimensions
- [Select] X++ select statement: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-select-statement
