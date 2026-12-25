---
name: xpp-purchasing-inventory
description: Purchasing and inventory on standard Dynamics 365 F&O from X++ - create purchase orders and lines, confirm, post and correct product receipts, change management, requisitions and their release, planned orders and firming, project purchase orders, batches and serials, a vendor invoice at another price than the receipt, choosing between movement, adjustment and transfer journals (xpp-journal-posting posts them), item cost and price units. Use when code or an API orders, receives, requests or moves items, when linking your own document to purchase order lines, or on "Changes to the document are only allowed in state Draft", "Inventory transactions are not supported for this posting", "You cannot specify a project after the record has been saved", "Preparer on the purchase requisition must be current worker", an update conflict on PurchLine, or a cost that is off by the price unit.
argument-hint: "[purchasing or inventory task]"
---

# Purchasing and inventory on standard F&O

Use F&O's own documents and add only what it lacks: your link to them, and your answer to your client. Each standard step you skip (confirmation, the receipt, matching) is one that a buyer or an accountant will miss.

Facts from Learn carry a link in brackets. The rest is **observed on a 10.0.49 UDE, 2026-12-16 and 2026-12-17**, unless the line says otherwise. A line marked *(read)* comes from the standard code on 10.0.46 and wasn't tested on its own: prove it before you build on it. The samples are written for this skill, use your own labels and tables (`My…`), and weren't compiled as they stand.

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
/// Makes an order with one item line, and returns its number.
private static PurchId orderItem(VendAccount _vendor, ItemId _item, PurchQty _quantity)
{
    PurchTable order;
    PurchLine line;

    ttsbegin;
    order.initValue(PurchaseType::Purch);
    order.OrderAccount = _vendor;
    order.initFromVendTable(VendTable::find(_vendor));
    order.PurchId = NumberSeq::newGetNum(PurchParameters::numRefPurchId()).num();
    if (!order.validateWrite())
    {
        throw error("@MyLabels:OrderRefused");
    }
    order.insert();

    line.initValue(PurchaseType::Purch);
    line.PurchId = order.PurchId;
    line.ItemId = _item;
    line.PurchQty = _quantity;                                  // in the purchase unit
    line.createLine(true, true, true, true, true, true);
    // your own link to line.RecId goes here
    ttscommit;

    return order.PurchId;
}
```

- `createLine` fills the line as the form does: unit, price from the trade agreements, tax groups, dimensions, delivery date. Set only what the caller really sent, or you replace the agreed price.
- A line without an item takes a `ProcurementCategory` and a `Name`. It creates no inventory transactions, and it's received as an expense. [Receipt]
- **Keep your fields in your own table**, keyed by the line's `RecId`, not in extensions you must fill on every path. For receipts, invoices and inventory transactions, follow the line's `InventTransId`: they all carry it.
- **When you create the line yourself, write your link right after `createLine`**, in the same transaction: an insert handler can't know which document the line is for. Lines also come from requisitions, firming and the form; for those, use a handler of `PurchLine`'s insert that reads where the line came from (section 5).

## 2. Status, change management and edits

| Change management | At creation | To edit after approval |
|---|---|---|
| off | Approved [Approval] | edit, then confirm again: a changed confirmed order goes back to Approved [Changes] |
| on | Draft [Approval] | Request change puts it back to Draft, then it may need approval again [Approval] |

- "A PO creates inventory transactions only when it reaches the Approved status." [Approval] Never write `DocumentState` yourself.
- Confirm with `PurchFormLetter::construct(DocumentStatus::PurchaseOrder).update(purchTable, '', orderDate)`, where today is `DateTimeUtil::getSystemDate(DateTimeUtil::getCompanyTimeZone())`: the user's zone is UTC for a service account. **Only a confirmed order can be received.** An approved one that isn't confirmed must be confirmed first; a Draft, In review or Rejected one is refused.
- Request change from code: select the order `forupdate` inside the transaction, then `VersioningPurchaseOrder::newPurchaseOrder(purchTable).createChangeRequest()`. A buffer read before `ttsbegin` fails with "Cannot edit a record in Purchase orders", and a test that runs in a rollback transaction doesn't show it.
- On an approved or confirmed order under change management, `PurchLine.update` refuses every change: "Changes to the document are only allowed in state Draft". The quantity to receive now isn't a change to the order, and F&O's own context class saves it. It skips the line's business logic, so use it for that quantity and nothing else, and run the line's checks yourself:

```xpp
/// Sets what the next receipt takes of one line. Call it inside a transaction.
private static void setReceiveNow(RefRecId _lineId, PurchQty _quantity)
{
    PurchLine line = PurchLine::findRecId(_lineId, true);
    PurchTable order = line.purchTable();

    line.PurchReceivedNow = _quantity;                                  // in the purchase unit
    line.modifiedField(fieldNum(PurchLine, PurchReceivedNow));          // sets InventReceivedNow, the same in the inventory unit

    if (!order.ChangeRequestRequired
        || order.DocumentState == VersioningDocumentState::Draft
        || order.DocumentState == VersioningDocumentState::Rejected)
    {
        line.update();                                                  // not locked: the normal update
        return;
    }
    if (!(line.checkPurchReceivedNow() && line.checkInventReceivedNow()))
    {
        throw error("@MyLabels:ReceiveNowRefused");
    }
    using (PurchLineSkipBusinessLogicContext quantityOnly = PurchLineSkipBusinessLogicContext::construct())
    {
        quantityOnly.parmSkipUpdate(true);
        line.update();
    }
}
```

  Without `modifiedField` the line keeps its old quantity in the inventory unit, and the receipt and the batches read that one. (The effect of leaving it out is read from the code, not observed.)
- **Read each line again just before you update it.** F&O archives a confirmed order's version at the first change and writes the order's other lines set-based, so a cursor's copy of the next line is stale (`UpdateConflict`). Collect the `RecId`s, then loop over them with `PurchLine::findRecId(recId, true)`.
- Read your own side record again too, after any standard call that updates the order.
- "After you confirm an order, you can no longer delete it." Cancel what remains, then finalize. [Approval] Under change management the cancellation goes through the workflow too. [Approval] Recall an order in approval before you delete it (`xpp-workflow`).

## 3. Product receipts

```xpp
/// Receives what each line has in "Receive now", and returns the receipt that posted.
private static VendPackingSlipJour receiveOrder(PurchId _orderId, PackingSlipId _slipNumber, TransDate _receivedOn)
{
    VendPackingSlipJour receipt;
    PurchFormLetter posting = PurchFormLetter::construct(DocumentStatus::PackingSlip);

    posting.update(PurchTable::find(_orderId), _slipNumber, _receivedOn, PurchUpdate::ReceiveNow);

    // The call returns without an error when it posted nothing: ask for the document it made.
    if (posting.parmJournalRecord().TableId == tableNum(VendPackingSlipJour))
    {
        receipt = posting.parmJournalRecord();
    }
    if (!receipt)
    {
        throw error(strFmt("@MyLabels:NothingReceived", _orderId));
    }
    return receipt;
}
```

- **Check that it posted.** The call can return without a receipt, for example when no line has a quantity to receive.
- The product receipt number is required; it's "typically a reference to the packing slip". [Receipt] Take the client's number, else your number sequence.
- **Answer a retry, don't refuse it.** The same number with the same lines and quantities returns the receipt that posted, as a success. The same number with other content is refused. An error for a receipt that did post makes someone receive the goods again under a new number. Two calls at the same moment both find nothing, so keep the number with the order in a table of yours with a **unique index**, written in the transaction that posts.
- **Lock the order's lines before the order, when your save changes the lines too.** A receipt posting updates the lines first, then the order. A save of ours that locked the order first and then its lines deadlocked with it in 11 of 20 rounds; locking the lines, in line number order, and then the order gave none in 20, and the save waited instead (observed on a 10.0.49 UDE; other postings weren't tried). Take the locks with `disableCache(true)` (`xpp-conventions-classes`, Transactions). Retrying what still collides: `xpp-custom-services` section 4.
- `PurchUpdate::ReceiveNow` reads the quantity to receive on **every** line. For each line that the caller left out, set 0 the same way (`setReceiveNow(lineId, 0)`, section 2), or you receive it too.
- Post the receipt only. The invoice is a separate document with its own matching. [Matching]
- A short delivery leaves a remainder that still expects goods. Clear it with the line's Deliver remainder when nothing more will come. [Approval]

**Batches, serial numbers and locations** are registered on the line's inventory transaction before the receipt, one registration for each combination:

```xpp
/// Registers one batch on an order line. The batch must exist for the item; the quantity is in the inventory unit.
private static void registerBatch(PurchLine _line, InventBatchId _batch, InventQty _quantity)
{
    TmpInventTransWMS request;
    InventTransWMS_Register registration = InventTransWMS_Register::newStandard(request);
    InventTransOrigin lineOrigin = InventTransOrigin::findByInventTransId(_line.InventTransId);
    InventTrans onOrder;
    InventDim target;

    // After a partial receipt or a registration the line has several of these: take the largest.
    select firstonly onOrder
        order by Qty desc
        where onOrder.StatusIssue == StatusIssue::None
            && onOrder.StatusReceipt == StatusReceipt::Ordered
            && onOrder.InventTransOrigin == lineOrigin.RecId;
    if (onOrder.Qty < _quantity)
    {
        throw error("@MyLabels:MoreThanOnOrder");
    }

    target = onOrder.inventDim();               // site and warehouse stay, the batch is new
    target.inventBatchId = _batch;

    request.initFromInventTrans(onOrder);
    request.initFromInventTransOrigin(lineOrigin);     // without it: "Cannot edit a record in Batches"
    request.InventDimId = InventDim::findOrCreate(target).inventDimId;
    request.InventQty = _quantity;
    request.insert();

    registration.writeTmpInventTransWMS(request, onOrder, onOrder.inventDim());
    if (!registration.updateInvent(_line))
    {
        throw error("@MyLabels:BatchNotRegistered");
    }
}
```

**The vendor's batch or serial number on a project order.** On a **project** order line, F&O can't receive the vendor's number when it has already numbered the line: the item's tracking number group (*Inventory management > Setup > Dimensions > Tracking number groups*) has *Purchase activation* on, and *Manual*, *Only for inventory transactions* and *On physical update* off. An ordinary stocked line takes it (observed on a 10.0.49 UDE). For items traced by the vendor's number, set *Manual*. Before posting, refuse only a project line that already has F&O's number and arrives under another one, and name the item and the group in the refusal.

Read the ordered transaction again for each row, as the sample does: a registration splits it. Before the first row, check that the rows add up to the line's `InventReceivedNow`, and refuse them if they don't.

### Code that reacts to a receipt

| You need | Use |
|---|---|
| the moment | Chain of Command on `PurchPackingSlipJournalPost.endPost`: call `next endPost()`, then stop if `this.isProforma()`. It runs inside the posting, so an error there refuses the receipt |
| the receipt | the class's `vendPackingSlipJour`, and its lines in `VendPackingSlipTrans` (`VendPackingSlipJour == vendPackingSlipJour.RecId`) |
| your document | the line's `InventTransId`: find the order line with it, then your link |
| the quantity | `VendPackingSlipTrans.Qty`, in the purchase unit |
| the cost | `VendPackingSlipTrans.ValueMST`, in the accounting currency. It's at the day's rate even when the order fixes an exchange rate *(read)* |
| the key of what you already wrote | the receipt line's own `RecId`. Keep it on your record, with the quantity and cost you took |

**The same line comes back.** "When correcting a product receipt, you can only reduce the received quantity"; to raise it, post a new receipt. [Receipt] After a correction, `endPost` runs again and the line has **the same `RecId` and its new quantity**. After a cancellation, it has 0.

- Find your record by that `RecId`. The difference is the line's quantity less the quantity you hold. Write only that, as a negative adjustment (quantity and cost both signed). Code that treats each posting as new counts the goods twice.
- Learn says that a cancellation "posts a separate reversal transaction instead of modifying the original receipt", and that it can take a new receipt number. [Receipt] That's about inventory and the ledger. Don't look for your receipt by its number, and don't expect a second line to react to: the line you already know reads 0.
- Test a correction and a cancellation. A cancellation after a correction wasn't observed: test that too.

### Correct or cancel from your own code

Observed on a 10.0.49 developer environment, inside a test's rollback transaction (six tests passed). Learn describes only the buttons. [Receipt]

**Correct**, in this order:

1. Construct `PurchFormLetter` for `DocumentStatus::PackingSlip`.
2. Say what it corrects: `parmCallerTable` takes the posted `VendPackingSlipJour`, and `parmVersioningUpdateType` takes `VersioningUpdateType::Correction`. Switch off rearranging with `reArrangeNow(false)`.
3. Give it the receipt's order (`purchTable`) and the receipt's own `DeliveryDate` (`transDate`), and no dialog (`parmShowDialog(false)`).
4. Call `chooseLines()`. It writes one `PurchParmLine` for each receipt line, under the letter's `parmId()`.
5. In a transaction of its own, set `ReceiveNow` on those lines to the quantity that **should remain**, not the quantity to take off. Call `modifiedField` for the field, then `update()`.
6. Call `run()`, then read the receipt line again and check its quantity.

**Cancel** is shorter: run the standard action menu item `PurchFormLetter_PackingSlipCancel` through `MenuFunction`, with an `Args` whose record is the posted `VendPackingSlipJour`. Read the line again here too.

## 4. Cost at receipt and at invoice

- Take the cost when the receipt posts, in the **accounting currency**, from the posted line (`VendPackingSlipTrans.ValueMST`, section 3). A price on the order isn't a posted cost.
- The invoice can carry another price. Adjust what you posted by the difference, and never post a second consumption.
- **Adjust the receipt F&O matched**, for the matched quantity: `VendInvoicePackingSlipQuantityMatch` joins the invoice line's and the receipt line's `SourceDocumentLine`. One invoice can match several receipts, and the oldest receipt isn't always the right one.
- A stocked item you already issued takes the difference through inventory close or recalculation. [Close] Don't adjust it again yourself.
- Capitalise the amount that posted, not the estimate.
- Keep one voucher for each vendor that settles on its own. Learn says of a single voucher with several vendors: "Don't use this method of posting". [Single voucher]

## 5. Purchase requisitions

Use a requisition when someone asks and a buyer orders. With the purpose *Consumption*, the demand "is always fulfilled by a purchase order". [Requisitions]

- Create it through the standard entities in X++ (`PurchaseRequisitionHeaderV2Entity`, `PurchaseRequisitionLineEntity`), so their defaults and checks apply. The preparer must be the session user's worker, or F&O refuses it: "Preparer on the purchase requisition must be current worker". Run it as that person (`xpp-workflow`, section 4), and refuse a user who isn't linked to a worker.
- The purchasing policies check every line. F&O can refuse an item outside the catalog, or a vendor the policy doesn't allow. [Policies] Its text can hide the reason: **"The product is no longer available" meant a purchasing policy**, a catalog rule or a category access rule, and named neither the item nor the rule (observed on 10.0.49). Check the policy for the requester before you create the line, and say which item it refuses and under which rule. Otherwise pass F&O's message to the client.
- A line for a procurement category without an item needs a unit on a requisition; on a purchase order it doesn't (observed on 10.0.49).
- Submit it through its workflow (`xpp-workflow`, section 3). When the submit is refused, delete the draft you just made.
- **To take a requisition back, look at its status first.** A submitted one isn't deleted as it stands: recall it, wait until it reads Draft, then delete it.

  | Status | To take it back |
  |---|---|
  | Draft | delete it |
  | In review | recall it (`xpp-workflow`, section 3). "When you recall a purchase requisition, you also recall all other purchase requisition lines." [Requisitions] The batch job makes it Draft; then delete it |
  | Rejected | recall it the same way: **not observed**. Learn says that it can be resubmitted, and nothing about recalling it. [Requisitions] |
  | Approved | cancel it: `PurchReqCancel::construct().doCancel(purchReqTable)`. "Only purchase requisition lines that are approved can be canceled." [Requisitions] |
  | Closed | it became an order: "you must cancel the line on the fulfillment document that was generated for the purchase requisition line" [Requisitions] |
- **Release** is a policy: automatic after approval, or by a buyer on *Release approved purchase requisitions*. [Requisitions] The order can land some seconds after the requisition reads Approved, so don't read it once and give up.
- **Carry your link to the order line.** F&O sets `PurchReqId` and `PurchReqLineRefId` before it inserts the line, on both release paths. Read them in your `PurchLine` insert handler.
- Release groups lines by vendor, buying legal entity and currency *(read)*, and not by project (observed). One order can hold lines for two of your documents, so keep the link on the line, not on the header.
- Save the requisition number with the client's request key before you answer. A retry after a timeout must find it, not buy again.

## 6. Planned orders

- **Don't run planning from code.** It's a planner's scheduled run, on Planning Optimization; the built-in engine is deprecated. [Deprecated planning]
- A planned order made by your code must be **Approved** in the plan's active version. The next run keeps approved ones and replaces the others. [Maintain planned orders]
- Build it as the planned orders form's New does (`ReqPO`'s init methods, then `ReqPlannedOrder::construct().insertFromForm(reqPO, inventDim, '', '', false)`). It keeps only the item's **coverage dimensions**. For an item planned by site, the warehouse comes from the item's default purchase settings when it's firmed, so check that these name one.
- Firm with `ReqTransPoMarkFirm::newMap(marked)` and `run()`, where the map holds `ReqTrans` records by `RecId`. Whether one order is made per vendor is the firming parameter *Group by vendor*. [Firming] Don't group in code, by firming a second planned order into an order you already have: under change management F&O approved the first one, and refuses the second with "cannot be updated because change management is enabled".
- "Firmed planned purchase orders are automatically set to a status of Approved, regardless of the change management settings." [Approval] The buyer who firms is the approval. If that isn't enough for the customer, use requisitions. Subcontract purchase orders are the exception: with change management on, "derived orders (that is, subcontract purchase orders) that the system firms have a status of In-review". [Firming]
- Planning writes `ReqPO` set-based: your insert and delete handlers don't run *(read)*. Rebuild your copy in a batch job after a plan version becomes active.
- The first firming after a deploy took about 110 seconds. Warm it before a client with a shorter timeout calls it (`fno-ude`, section 5).

## 7. Purchases for a project

F&O's own path starts from the project: Manage > Item task > Purchase order. [Project PO] From code:

- Set `ProjId` **on the order header before its first save**, with `modifiedField` and `initFromProjInvoiceTable()`. Later, and on a line of an order without a project, F&O refuses: "You cannot specify a project after the record has been saved".
- Default the line in the form's order: from the order, from the item or category, then project, then activity, then project category if it's still empty. Call `modifiedField` after each one. Then `createLine` with its "init from order" and "init from item" switches off, or they write over the project's values.
- Prove it with a test that makes one line in code and one the way the form does, and compares them **field by field**. "Line property must be filled in" and "Project category must be filled in" are what a missed step looks like.
- F&O posts the project's cost itself, a stocked item's with the invoice. Don't post it from your own document as well.
- **What a purchased, stocked item costs the project depends on its costing method** (observed on 10.0.49 UDEs, receipt at one price and invoice at another). The project's cost posts with the invoice. FIFO takes the invoice's cost. Moving average takes the item's average as the receipt left it (the item had no stock on hand before). Standard cost takes the standard, and the difference goes to the purchase price variance, not to the project. So a check that expects "project cost = invoice" is wrong for two of the three.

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

- A quantity is meaningless without its unit. Buy in the **purchase unit**, register and move in the **inventory unit**, and keep your own document's unit beside both. With a box of 12, a need for 12 each is one box; an order of 12 boxes is the usual bug. Convert with the item's own conversion, and compare only quantities in the same unit. A unit that no longer exists converted one for one, with no error (observed on 10.0.49): check that the unit exists before you convert.
- **A price is per price unit.** The unit cost is price ÷ price unit, divided once. Guard against a price unit of 0.
- Take the item's cost for the **site** (and the variant, when variants have their own cost). With site costs, the item's general price can be 0 or wrong.
- **Test with an item that has two site costs and a price per 100.** Any other fixture passes with the bug in.
- A cost isn't final when the issue posts. It posts at the running average, else the default item cost [Running average], and inventory close or recalculation adjusts it later. [Close] Label it as an estimate, or read it again.
- Use the item's default order settings for minimum, multiple and standard quantities; they can be specific to a site. [Order settings]
- Product variants have **five** dimensions: configuration, size, color, style and version. [Dimensions] Code that carries four picks the wrong variant on an item with versions. A dimension whose configuration key is off reads blank, and a value sent for it fails later with "The combination: () is not valid for item …" (observed on 10.0.49): check the key first, and say that the dimension isn't in use.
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
