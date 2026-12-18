---
name: xpp-workflow
description: Dynamics 365 F&O workflow approvals in X++ - add a workflow type to your own document, and submit, approve, reject, request a change, delegate or recall from code as the right user (runAs, WorkflowWorkItem, PurchTableTemplate, PurchReqReview). Use when a record needs approval, when an app or API must act on a standard purchase order or requisition approval, when a submitted document gets no work item or stays In review after a cancel, when runAs fails with "object does not have method", when testing an approval, or when porting a Business Central approval workflow.
argument-hint: "[document that needs approval, or the action to run from code]"
---

# Workflow approvals

Developers define **what can be configured** (workflow type, approvals, tasks); administrators design the actual workflow in the browser's workflow editor. Submissions go through a message queue that the **Workflow message processing** batch job reads about once a minute, so nothing moves if that job isn't running. [Architecture] [Workflow events]

| You want to | Go to |
|---|---|
| add approval to your own document | sections 1 and 2 |
| act on an approval from X++ (an API, a service, a batch job) | sections 3 and 4 |
| act on it from Power Automate or over OData | section 5 |
| test it | section 7 |

Use the standard workflow of a standard document (purchase orders, requisitions) before you build one of your own.

## 1. Checklist (Learn's order)

1. **Workflow category** (AOT > Business Process and Workflow > Workflow Categories): `Name`, `Label`, `Help Text`, `Module` (decides where the type shows up; default Ledger). Reuse one if it fits. [Category]
2. **Query** over the document's main table (Queries > New query > data source `Table` = the header table). [Query]
3. **Workflow type** with the wizard: Application Explorer > *Business Process and Workflow* > *Add-ins > Workflow type wizard*, or *Add new item > Workflow type*. Give it name, category, query and the **document menu item** (the form that shows the record). It generates the classes and menu items below and a project. [Create type]
4. **Workflow document class** (wizard-made): `extends WorkflowDocument`, override `getQueryName()` returning `querystr(<Query>)`. Extra condition fields are `parm<Name>` methods taking `CompanyId`, `TableId`, `RecId`. The type's `Document` property points to it. [Document class] [Associate]
5. **Event handlers** for started, completed, configuration data change and canceled; keep the document's status field in step with them (Draft → Submitted → Approved/Rejected). [Checklist]
6. **SubmitToWorkflow class** (wizard-made manager class; add the code) bound to an action menu item set as the type's `SubmitToWorkflowMenuItem`; optionally a cancel class and menu item for `CancelMenuItem`. [Checklist] [Submit]
7. **Approvals and tasks** (AOT > Business Process and Workflow > Workflow Approvals / Workflow Tasks / Workflow Automated Tasks), added to the type so administrators can use them. [Workflow events]
8. **Security** for every new menu item (`xpp-security`), labels for every caption (`xpp-labels`).

Use your prefix on every object (lint XPP013). Workflow objects for your own documents need no Microsoft objects to change.

## 2. Submitting

Learn's submit class opens the submit dialog and activates the workflow by type name:

```xpp
public static void main(Args _args)
{
    RecId recId = _args.record().RecId;
    WorkflowSubmitDialog dialog = WorkflowSubmitDialog::construct(_args.caller().getActiveWorkflowConfiguration());
    dialog.run();
    if (dialog.parmIsClosedOK())
    {
        ttsbegin;
        Workflow::activateFromWorkflowType(workflowTypeStr(TAGWorkOrderApproval), recId, dialog.parmWorkflowComment(), NoYes::No);
        // set the document's status to Submitted here, in the same transaction
        ttscommit;
        _args.caller().updateWorkflowControls();
    }
}
```

Learn's sample leaves the `catch` empty (and the compiler warns about it); report the error to the user instead. Activation by configuration ID or sequence number also exists. [Submit]

**Not on current Learn:** how the form shows the workflow bar (the form's workflow properties) and the method that says whether a record can be submitted. Copy both from a standard workflow-enabled form with the d365fo MCP (`search` forms whose data source has workflow enabled, then `get_object_info`), and ask `get_knowledge` about workflow before writing them.

## 3. Acting from code

Let the workflow framework move the document. Don't write the status yourself: on a purchase order under change management, the approval is what creates the inventory transactions, and an order whose status was set to Approved by hand was refused at receipt with "Inventory transactions are not supported for this posting". (Read in the code on 10.0.46; observed on a 10.0.49 UDE, 2026-12-16, with every call in this section.)

### Submit

Check first that the submit can work, and refuse with your own message if not:

```xpp
WorkflowVersionTable configuration = Workflow::findWorkflowConfigToActivateForType(
    workFlowTypeStr(PurchTableTemplate), purchTable.RecId, tableNum(PurchTable));

if (!purchTable.ChangeRequestRequired || !configuration.RecId)
{
    throw error("@MyLabels:OrderNeedsNoApproval");
}
PurchTotals::newPurchTable(purchTable).calc();
purchTable.submitToWorkflow(workFlowTypeStr(PurchTableTemplate), comment, false);
```

- `PurchTotals` first, as the form does, so conditions on the order's amount read the current total.
- Only a Draft or Rejected order can be submitted. A Rejected one still has a workflow instance waiting for its resubmit: recall that one first, then submit.
- The order is In review at once. **The work item isn't there yet**: the batch job makes it, about a minute later. An API answers "submitted" and lets the client read the work item later; it doesn't wait.
- A requisition goes through its own class: `PurchReqWorkflow::construct()`, `init(purchReqTable, menuItemActionStr(PurchReqSubmitToWorkflow), configuration, noWorkItem)` with an empty `WorkflowWorkItemTable`, `parmWorkflowComment(comment)`, `submit()`. The type is `PurchReqReview`. The preparer submits: "Preparer on the purchase requisition must be current worker" is the refusal for anyone else, so create and submit it as that person (section 4).

### Find the work item

```xpp
WorkflowWorkItemTable workItem;

while select workItem
    where workItem.RefTableId == tableNum(PurchTable)
        && workItem.RefRecId == purchTable.RecId
        && (workItem.Status == WorkflowWorkItemStatus::Pending || workItem.Status == WorkflowWorkItemStatus::Delegated)
{
    // workItem.Id, workItem.UserId, workItem.CorrelationId, workItem.workflowElementTable()
}
```

A delegated work item still waits, with status Delegated. One document can have several waiting work items, one for each approver of a step. Act on the one whose `UserId` is the person acting, and read it again just before the action: it may have been completed, delegated or recalled since the client loaded it.

### Approve, reject, request a change

An approval step has named outcomes. Find the one with the right type, then take it:

```xpp
private static void takeOutcome(WorkflowWorkItemTable _workItem, WorkflowElementOutcomeType _type, str _comment)
{
    WorkflowElementTable element = _workItem.workflowElementTable();
    SysDictWorkflowElement dictElement = new SysDictWorkflowElement(element.ElementType, element.ElementName);
    ListEnumerator outcomes = dictElement.getOutcomes().getEnumerator();
    UserId toUser;

    if (_type != WorkflowElementOutcomeType::Complete)
    {
        toUser = SysWorkflowTable::find(_workItem.CorrelationId).Originator;
    }
    while (outcomes.moveNext())
    {
        if (dictElement.outcomeType(outcomes.current()) == _type)
        {
            WorkflowWorkItem::takeAction(_workItem.Id, outcomes.current(), _comment, toUser);
            return;
        }
    }
    throw error("@MyLabels:OutcomeNotOffered");
}
```

| Button | Outcome type | Sent to |
|---|---|---|
| Approve (a task: Complete) | `Complete` | the next step |
| Reject | `Return` | the originator |
| Request change | `RequestChange` | the originator |

- On a purchase order, reject and request change end the same way: the order is Rejected, and its workflow waits for a resubmit. Learn's general page says a rejection ends the process [Actions]; plan for the waiting instance.
- The document changes status only when the batch job has run the step's event handlers.
- F&O keeps a comment only with an action. A comment on its own needs a table of yours.

### Delegate

```xpp
WorkflowWorkItemActionManager::dispatchWorkItemAction(
    workItem, comment, delegateUser, WorkflowWorkItemActionType::Delegate, workItem.MenuItemName);
```

The delegate then "acts on behalf of" the approver. [Actions] F&O refuses a delegate without rights on the document ("Insufficient security permissions"), so give people the role before you offer them in a list. Don't copy the delegation that users set up in their own user options: F&O applies it itself to new work items. [Delegate]

### Recall

Two steps, in this order. `Workflow::cancelWorkflow` alone ended the instance and left the order In review:

```xpp
WorkflowTrackingStatusTable running;
Args args = new Args();

select firstonly running
    where running.ContextTableId == tableNum(PurchTable)
        && running.ContextRecId == purchTable.RecId
        && running.TrackingStatus == WorkflowTrackingStatus::Pending;

if (running.RecId)
{
    ttsbegin;
    Workflow::cancelWorkflow(running.CorrelationId, comment);
    ttscommit;
    args.record(PurchTable::find(purchTable.PurchId));
    PurchTableCancelManager::construct().updateDocument(args);   // back to Draft at once
}
```

Recall before you delete. F&O deletes an order in approval and leaves its work item waiting on a document that's gone.

## 4. As the right user

The workflow decides by user: it refuses a work item that isn't for the session's user, and the history shows who approved. So an integration user must act **as** the approver, not for them.

```xpp
public static container actAs(container _args)
{
    int infologStart = infologLine();

    try
    {
        // read the record again by its ID, check it, act
        return [true, ''];
    }
    catch
    {
        return [false, MyErrors::textSince(infologStart)];
    }
}

private static container runAsUser(UserId _user, container _args)
{
    container result;

    new RunAsPermission(_user).assert();
    result = runAs(_user, classNum(MyApprovalActions), staticMethodStr(MyApprovalActions, actAs), _args, curExt());
    CodeAccessPermission::revertAssert();
    return result;
}
```

- **Errors stay in the other session.** Catch them in the static method and return the text, or the caller only knows that something failed. Add a `catch (Exception::CLRError)` that reads the .NET message, since those leave nothing in the infolog.
- **Pass at least one argument.** With `conNull()` the call failed with "object does not have method". (Observed on a 10.0.49 UDE, 2026-12-16.)
- Pass the company (`curExt()`), and IDs rather than buffers: the other session reads its own copy.
- The method must be compiled to CIL, and the debugger may skip breakpoints inside it. [runAs]
- Commit what the other session must read before the call. Every run that proved this used committed data; a call from inside an open transaction wasn't tried.

Learn says `runAs` "presents a security threat" and that each use "should be threat-modeled". [runAs] An API that takes the acting user as a parameter lets its caller approve as anyone. Keep all of these:

1. Only one client (its own role and privilege) can call the action.
2. Find the user by sign-in e-mail or user ID in F&O, and refuse an unknown or disabled one. Never fall back to the caller for an approval.
3. Act only as users who are set up for it, in a table an administrator keeps. Refuse a user who holds System administrator.
4. Name the one static method in code. Never take a class or method name from the request.
5. Check that the work item is that user's before the call, and let F&O check it again.

## 5. Approving from outside F&O

Mobi or Power Automate can drive approvals without the F&O UI:

- **Workflow business events** fire per workflow type (started/completed), per element (started, completed), for automated tasks, and when a **work item** is created for a user (ID `Workflow_<type>_<instance>_<element>_WorkItem`). Activate them in the business events catalog like other events (`xpp-business-events`). [Workflow events]
- Complete the work item through the **WorkflowWorkItems** entity: call its *Validate* action, then *Complete* with the user's outcome. The work item action manager must implement `IValidateWorkflowWorkItemAction` (the standard `WorkflowWorkItemActionManager` does). Check the instance is still active first: it may have been recalled or approved meanwhile. [Workflow events] [How-to]

## 6. Porting a Business Central approval

BC approval workflows become F&O workflow types. Map: BC document status (Open, Pending Approval, Released) → your status enum driven by the event handlers; the BC *Send Approval Request* action → the SubmitToWorkflow menu item; approvers and limits → administrator configuration in the workflow editor, not code. If Mobi approves through an API today, keep that API (an OData action on your entity that completes the work item, or a custom service), and let it call the workflow framework (sections 3 and 4) rather than setting the status directly. Two things BC doesn't have: a delegation names the user to delegate to, and Request change is its own action. See `al-to-xpp-porting`.

## 7. Verify

- The **Workflow message processing** batch job is running in the environment, or nothing progresses. Learn suggests you mark it as critical, so its failures are watched [Critical job]. A copied database has it on **Withhold**, like all its jobs. [Refresh] Set it back with the batch OData action `SetBatchJobToWaiting`. [Batch API]
- SysTest for the event handlers' status transitions (call the handler methods directly). Make those handlers safe to run twice: the recovery model is "to fix the problem and resume the workflow". [Architecture]
- SysTest for the whole path, on an environment whose batch server runs (observed on a 10.0.49 UDE, 2026-12-16):
  - `TestTransactionMode::None`: the batch job is another session and sees only committed data (`xpp-write-test`).
  - Check first that a batch task of `SysWorkflowMessageQueueManager` is Waiting, Ready, Executing or Scheduled, and say so if not. Don't run the queue manager in the test's own session.
  - Wait with a limit: a pause of 5 seconds, 180 seconds at most for each step. Put the workflow's tracking rows in the failure message.
  - Test users need a domain, an account type, a language and a SID, or `runAs` opens no session for them.
  - In `tearDown`, recall the workflow, then delete the document.
- "Cannot create a record in Alerts - event inbox data (EventInboxData)" came from demo data: rows already stood at numbers the sequence was about to hand out. It isn't your code.
- In the UI loop: configure a one-step approval, submit, approve as a second user, check the status and the workflow history. The UI loop is verified on a 10.0.46 dev VM (`xpp-ui-test`); this workflow check hasn't been run.

## Common mistakes

| Mistake | What happens |
|---|---|
| Set the document's status to Approved | the status reads right, and the receipt is refused |
| Wait for the work item in the request | a minute or more; the gateway or the client gives up first |
| `cancelWorkflow` without the document's own cancel step | the order stays In review |
| Approve as the integration user | F&O refuses, or the history names the wrong person |
| `runAs` without a catch inside | the client gets an empty error |
| Submit a Rejected order again without a recall | the first instance still waits for its resubmit |

## References (Microsoft Learn, read 2026-12-10; those marked * read 2026-12-18)

- [Checklist] Workflow type checklist (2026-03-17): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-checklist
- [Create type] Create a new workflow type: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-create-new
- [Category] Create a workflow category: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-category
- [Query] Create a query for a workflow type: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-query
- [Document class] Create a workflow document class: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-document-create
- [Associate] Associate a workflow document class with a workflow type: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-associate-document
- [Submit] Create a SubmitToWorkflow class: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-type-submit-to-workflow
- [Architecture] Workflow system architecture: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-system-architecture
- [Workflow events] Workflow business events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-workflow
- [How-to] Business events and workflow approvals (Power Automate): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/how-to/how-to-workflow
- Workflow elements (approvals, tasks, decisions): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/workflow-elements
- [Actions] * Actions in workflow approval processes: https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/workflow-actions
- [Delegate] * Delegate work items in a workflow: https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/tasks/delegate-work-items-workflow
- [runAs] * X++ session runtime functions: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-session-run-time-functions
- [Critical job] * Configure the Workflow message processing batch job as critical: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/organization-administration/workflow-batch-job-critical
- [Refresh] * Refresh database: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/database/database-refresh
- [Batch API] * Batch OData API: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/batch-odata-api
