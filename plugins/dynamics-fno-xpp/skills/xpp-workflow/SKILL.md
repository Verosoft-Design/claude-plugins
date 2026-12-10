---
name: xpp-workflow
description: Add a Dynamics 365 F&O workflow with approvals to your own document, grounded in Microsoft Learn - workflow category, query, workflow type wizard, WorkflowDocument class, SubmitToWorkflow class, event handlers, approvals and tasks, the message processing batch job, workflow business events and completing work items from outside (Power Automate, OData). Use when a record needs approval (work order, purchase request, timesheet) or when porting a Business Central approval workflow.
argument-hint: "[document that needs approval]"
---

# Workflow approvals

Developers define **what can be configured** (workflow type, approvals, tasks); administrators design the actual workflow in the browser's workflow editor. Submissions go through a message queue that the **Workflow message processing** batch job reads about once a minute, so nothing moves if that job isn't running. [Architecture] [Workflow events]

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

## 3. Approving from outside F&O

Mobi or Power Automate can drive approvals without the F&O UI:

- **Workflow business events** fire per workflow type (started/completed), per element (started, completed), for automated tasks, and when a **work item** is created for a user (ID `Workflow_<type>_<instance>_<element>_WorkItem`). Activate them in the business events catalog like other events (`xpp-business-events`). [Workflow events]
- Complete the work item through the **WorkflowWorkItems** entity: call its *Validate* action, then *Complete* with the user's outcome. The work item action manager must implement `IValidateWorkflowWorkItemAction` (the standard `WorkflowWorkItemActionManager` does). Check the instance is still active first: it may have been recalled or approved meanwhile. [Workflow events] [How-to]

## 4. Porting a Business Central approval

BC approval workflows become F&O workflow types. Map: BC document status (Open, Pending Approval, Released) → your status enum driven by the event handlers; the BC *Send Approval Request* action → the SubmitToWorkflow menu item; approvers and limits → administrator configuration in the workflow editor, not code. If Mobi approves through an API today, keep that API (an OData action on your entity that completes the work item, or a custom service), and let it call the workflow framework rather than setting the status directly. See `al-to-xpp-porting`.

## 5. Verify

- The **Workflow message processing** batch job is running in the environment, or nothing progresses.
- In the UI loop: configure a one-step approval, submit, approve as a second user, check the status and the workflow history. The UI loop is verified on a 10.0.46 dev VM (`xpp-ui-test`); this workflow check hasn't been run.
- SysTest for the event handlers' status transitions (call the handler methods directly).

## References (Microsoft Learn, read 2026-12-10)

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
