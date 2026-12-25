---
name: xpp-business-events
description: Tell external systems that something happened in Dynamics 365 F&O, with business events and data events, grounded in Microsoft Learn - which of the two to use, BusinessEventsBase and BusinessEventsContract classes, sending inside the transaction, payload rules, catalog and activation, endpoints (HTTPS, Service Bus, Event Grid, Event Hub, Power Automate) and what Dataverse changes about delivery, and the signal a client can rely on (company, stable ID, change type, duplicates, order, deletes, replay). Use when an external app must react to something in F&O, when replacing Business Central webhooks (API subscriptions), or when an event arrives twice, late, out of order or not at all.
argument-hint: "[what happened] [who must hear about it]"
---

# Business events and data events

Both are **signals**: something happened, go and act on it. Neither is a data export: "Don't consider business events as a mechanism for exporting data." [Overview]

**Status:** the classes, the rules and the limits below come from Learn. **Data events were measured** on one 10.0.49 developer environment with the Power Platform integration (2026-12-18), as far as an asynchronous Dataverse plug-in step; "measured" below means that run. The messages were read in the plug-in, not received by a webhook or a queue. **Business events haven't been run**, and their form through Dataverse isn't documented: capture one before you write code that reads it.

**Prove events on a UDE, or set up the cloud-hosted VM first.** Cloud-hosted and on-premises environments "don't use Security Service", so the set-up ends in a 400 (`invalid_client`, "Expected aud …"). The page has the manual steps: an app registration, an application user and a script on the VM. [Cloud-hosted]

## 1. Data event or business event

| | Data event | Business event |
| --- | --- | --- |
| Says | a row of this entity was created, updated or deleted | a business action happened (order released, request approved) |
| You write | nothing, when the entity qualifies | an event class, a contract class and a `send()` |
| Works for | public entities backed by tables | any point in your X++ |
| Doesn't work for | entities whose primary data source is a view; changes of virtual fields [Data events] | changes made around your X++, such as a direct SQL update [Events dev] |
| Needs | the Power Platform integration in that environment [Data events] | an endpoint. With the integration on, it goes through Dataverse too (section 5) |
| Use it for | "keep my copy fresh", "tell me when anything on this record changes" | "start the next step": the meaning matters, and the client shouldn't have to work it out from field values |

- Start from a list of **entity and change pairs** the client really uses today (created, updated, deleted, per set). Each pair gets one row: data event, business event or nothing.
- **Don't send a business event from a table's `insert()` or `update()`** to imitate a data event. Learn: "don't implement business events at the table level". [Events dev] When an entity can't emit data events (a view, a computed read, an environment without the integration), send a business event from the one method that does the work.
- A client that watches "status became Released" wants the business event. Filtering update events for it costs the environment more: update events are "inherently more expensive to process" than create and delete. [Data events]
- **One action can raise both kinds.** A completion that also changes a field sends its business event and an update data event, in any order. Say in the contract that the client gets both, and which one it acts on.

## 2. Replacing Business Central webhooks

| Business Central API subscription | F&O |
| --- | --- |
| The client subscribes with `POST …/subscriptions` and answers a `validationToken` handshake, also on renewal | An administrator activates the event and assigns an **endpoint**; no handshake |
| Expires after 3 days unless renewed | Stays active until deactivated |
| `{ "value": [ { subscriptionId, clientState, resource, changeType, lastModifiedDateTime } ] }`; the client reads `resource` | **Business event that F&O sends itself:** the contract's fields plus `BusinessEventId`, `ControlNumber`, `EventId`, `EventTime`, `MajorVersion`, `MinorVersion`, all at the top level. **Business event through Dataverse:** not documented. Dataverse's body is a `RemoteExecutionContext` [DV webhooks], and Learn doesn't say where the contract sits in it: capture one (section 8, step 1). **Data event:** a `RemoteExecutionContext`, section 6, "What a data event's message holds" |
| `changeType`: created, updated, deleted, or `collection` (more than 1,000 changes in 30 seconds) | one event per change; nothing is collected |
| Several changes of one record within 30 seconds arrive as one notification | each change is its own event: the receiver collects them if the client expects that |
| Retries for 36 hours, for 408, 429 and 5xx answers | section 5 |

[BC webhooks] [Batch events] [Data events]

**Keep the client's code: put a relay in front of it.** F&O won't send Business Central's shape. A small service of yours (an Azure Function on a Service Bus queue, for example) receives F&O's events and calls the client with the notification it already understands: `resource`, `changeType`, `lastModifiedDateTime`, a shared secret. The relay is also the place for duplicates, collection and the retry the client had before. Write the mapping down as an adapter rule, and cover it in the contract tests (`fno-contract-tests`).

**The relay down and the client down are two cases:**

- **The relay is down:** nothing takes the message, so the queue holds it until it expires (section 5).
- **The relay runs and the client is down:** each try that gives the message back, or lets its lock run out, counts as a delivery, and past 10 the queue dead-letters it. [Dead letter] A relay that only calls the client and throws soon has an outage's events out of the queue, with the client none the wiser. So the relay **keeps the notification before it completes the message**: in a store of its own, or as a message scheduled for a later try [Scheduled]. Then it tries again for as long as the client had before.
- **Someone watches the dead-letter queue**, with an alert when it isn't empty: "There's no automatic cleanup of the DLQ." [Dead letter]
- **A message the relay doesn't know** is logged and completed, never thrown: F&O sends a test message of its own (section 5).

## 3. Write a business event

Two classes. The event holds the record; the contract is the payload.

```xpp
[BusinessEvents(classStr(MyOrderReleasedBusinessEventContract),
    'MyLabels:OrderReleasedEventName', 'MyLabels:OrderReleasedEventDescription', ModuleAxapta::SalesOrder)]
public final class MyOrderReleasedBusinessEvent extends BusinessEventsBase
{
    private MyOrderTable order;

    public static MyOrderReleasedBusinessEvent newFromOrder(MyOrderTable _order)
    {
        MyOrderReleasedBusinessEvent businessEvent = new MyOrderReleasedBusinessEvent();
        businessEvent.parmOrder(_order);
        return businessEvent;
    }

    private void new() { }

    private MyOrderTable parmOrder(MyOrderTable _order = order)
    {
        order = _order;
        return order;
    }

    [Wrappable(false), Replaceable(false)]
    public BusinessEventsContract buildContract()
    {
        return MyOrderReleasedBusinessEventContract::newFromOrder(order);
    }
}

[DataContract]
public final class MyOrderReleasedBusinessEventContract extends BusinessEventsContract
{
    private LegalEntityDataAreaId legalEntity;
    private str orderId;                // the GUID clients address the order by, as text
    private MyOrderNumber orderNumber;
    private str orderStatus;
    private DateTimeIso8601 changedAt;

    public static MyOrderReleasedBusinessEventContract newFromOrder(MyOrderTable _order)
    {
        var contract = new MyOrderReleasedBusinessEventContract();
        contract.initialize(_order);
        return contract;
    }

    private void new() { }

    protected void initialize(MyOrderTable _order)      // protected: a Chain of Command class can add fields
    {
        legalEntity = _order.DataAreaId;
        orderId = strRem(guid2Str(_order.Id), '{}');
        orderNumber = _order.OrderNumber;
        orderStatus = enum2Symbol(enumNum(MyOrderStatus), _order.Status);
        changedAt = _order.ModifiedDateTime;
    }

    [DataMember('LegalEntity'), BusinessEventsDataMember("@MyLabels:LegalEntity")]
    public LegalEntityDataAreaId parmLegalEntity(LegalEntityDataAreaId _legalEntity = legalEntity)
    {
        legalEntity = _legalEntity;
        return legalEntity;
    }

    // one parm method per field, each with both attributes: OrderId, OrderNumber, OrderStatus, ChangedAt
}
```

- **Name:** `<noun><past tense>BusinessEvent`, with your prefix. [Events dev]
- **Attribute:** contract class, name label, description label, module. Write the labels **without `@`**, so the catalog doesn't store localized text. The module is the event's category in the catalog: a standard `ModuleAxapta` value, as Learn's sample has (`ModuleAxapta::SalesOrder`). [Events dev] A value of your own, from an enum extension, is **not confirmed**: check that `ModuleAxapta` is extensible (`get_object_info`) and build it first.
- **`DataMember` names are the wire contract.** Adding a field is safe. Renaming or removing one breaks whoever reads it: make a new event instead, and retire the old one when nobody has it active.
- **Payload rules** [Events dev]:
  - never a RecId: the record's alternate key or public ID;
  - enums as symbols (`enum2Symbol`), not numbers or labels;
  - datetimes as `DateTimeIso8601`, or the consumer gets `/Date(1196865000000)/`;
  - always the company.
- Keep it to what the consumer needs to decide and to find the record. It reads the rest through the API, with its own rights.

**Send it** at the point in the business logic where the action is done, inside its transaction:

```xpp
ttsbegin;
order.release();
MyOrderReleasedBusinessEvent::newFromOrder(order).send();
ttscommit;
```

- Sending is tied to the commit: "If the underlying transaction is aborted, the business event isn't sent." [Events dev] So nobody hears about a release that rolled back, and you need no "after commit" code.
- Always call `send()`; the framework skips events nobody activated. Only when building the event costs extra reads, check `BusinessEventsConfigurationReader::isBusinessEventEnabled(classStr(MyOrderReleasedBusinessEvent))` first. [Events dev]
- One action, one method, one `send()`. When a form button, an API action and a batch job release an order, all three call the method that sends.
- **Close the side doors.** An OData PATCH or an import that writes the status field goes around that method, and no event is sent. Make the field read-only on the entity (`AllowEdit` and `AllowEditOnCreate` = No) and publish the action instead, or have the entity's write call the method.

## 4. Make an entity fit for data events

- **Primary data source a table, not a view.** [Data events] An entity over an empty table, whose rows an action computes (`xpp-data-entities` section 5), never emits one: the events come from writes to its tables, and there are none.
- **Check the configuration key of every table behind the entity before you activate its events.** A key that is off turns its tables into temporary ones, and data events "don't support entities that have temporary tables as backing tables". The **standard transaction** then fails: with events on the products entity, creating a released product stopped with "Cannot execute a data definition language command on Products V2". [Troubleshooting] Turn the key on, or use an entity without those tables.
- **Publish what the consumer needs as mapped fields:** the stable ID and the company. A virtual field's change raises nothing. [Data events]
- **Turn on change tracking for the entity.** Without it, "data events might not fire as expected". [Data events] SQL change tracking can watch the primary table only or the entire entity [SQL CT]; Learn doesn't say which of these decides when a data event fires, so change a joined table's field in the proof (section 8).
- **A record your client sees can change without its root table changing** (a line, a side table, a joined description). List those cases. Either the client reads that set's own events, or the method that writes the side table sends a business event for the parent.
- **Write order matters when your own handlers react too.** X++ handlers of a table's events (`onInserted`, `onUpdated`) run inside the write: write the standard record first, then read your side record again before you update it. (Observed on a 10.0.49 UDE, 2026-12-15: saving an order touched its side record through such a handler, and an update from the copy read before ended in an update conflict.)
- **The person who saves waits for the events.** Active data events made a save through a custom service 110 % slower (median 326 ms against 155) and an OData update 46 % slower (429 against 294), about 130 ms for each changed row of a changeset (measured). Activate only the pairs of section 1 that a client uses.
- **Bulk writes raise one event a row, and lose their speed.** An `update_recordset` of 1,000 rows raised 1,000 events and took 177 s; with the events off, 2.7 to 3.8 s; with `skipEvents(true)`, 0.06 s and no event. `doInsert`, `doUpdate` and `doDelete` raise none at all, so the client never hears of such a write. (Measured.)
- **When that costs too much, keep a change log of your own** and let the client poll it: a table the write methods fill, read in the order of `SysRowVersion`. It cost 1 to 2 % a save with one log row, timed from outside (measured on 10.0.49); far more on bulk writes, so measure those. What it needs:
  - the table property *Allow Row Version Change Tracking*, and the configuration key *Sql row version change tracking*, which is turned on in maintenance mode [Row version tracking];
  - a row for every write. `doInsert`, `doUpdate`, `doDelete` and set-based writes that skip the methods pass by the log, so that code writes its log rows itself;
  - read `MIN_ACTIVE_ROWVERSION()`, "the lowest active rowversion value" [Row version limit], in a statement of its own **before** you read the rows, and answer only rows below it. Otherwise a slower transaction commits a lower number after the client has passed it, and that change is lost. The value covers the whole database, so one long writing transaction, anyone's, holds the feed back;
  - a client whose last mark is no longer in the log (after a clean-up or a database restore) starts again with a full read, and the answer tells it to. After a restore, the same number can belong to a different row, so the client sends the log row's own ID with its mark, and both must match (reasoned, not tested on a restored database).
- **Volume:** the supported rate is 5,000 events in five minutes and 50,000 an hour, across all entities of the environment. Nothing throttles above it; the environment slows down. [Data events] Deactivate the events during a bulk load, then let the client read everything once (section 6, replay).

## 5. Activation, endpoints and delivery

- *System administration > Set up > Business events* has the business event catalog, the data event catalog and the endpoints. **Nothing in the catalog is active by default**; activate per legal entity, or leave the legal entity blank for all. Only company-specific data events can be limited to a legal entity. [Data events] Batch events have a second switch, on the batch job: "failed" is on there by default, "started" and "finished" are off. [Batch events] The catalog is rebuilt at database sync, or with *Manage > Rebuild business events catalog*. [Overview]
- **Activating an event sends a test message**, "to verify that the configuration is accurate and to cache the connection". [Service Bus] It isn't an event of yours: the relay logs it and completes it, and a count that starts at zero will be one too high.
- *Download schema* gives a business event's JSON. Data events have no schema download: build it from the catalog's field list, and expect **datetime fields that are empty to be missing** from the payload. [Data events]
- F&O creates no endpoint: the queue, topic or URL is yours. Connection strings live in an Azure Key Vault that F&O's registered app may read. [Endpoints] [Service Bus] An endpoint's secret expires, and events fail from that day. *SecretExpiryDate* only makes F&O warn you (30 days, 15 days and 1 day before); **replace the secret** in the endpoint before the date. [Endpoints]
- **With the Power Platform integration on, events go through Dataverse**: "business events that finance and operations apps send are proxied through Dataverse to the endpoint", and an HTTPS endpoint becomes a Dataverse webhook. Allow Dataverse's IP addresses, not only F&O's. [Endpoints]

| Delivery | Retry | Size | Prefer it when |
| --- | --- | --- | --- |
| F&O sends it itself (no integration, or a type Dataverse doesn't support, such as Blob Storage [Endpoints]) | 3 times, 1 second apart by default, and an HTTPS call times out after 10 seconds by default; then the *Errors* tab, with **Resend** and *Download payload* [Overview] | not stated | an environment without the integration |
| Dataverse webhook (HTTPS) | **one more attempt, and only after 502, 503 or 504**; 60 second timeout; any other answer outside 2xx fails [DV webhooks] | over 256 KB the record is removed from the message (header `x-ms-dynamics-msg-size-exceeded`) [DV webhooks] | a low-volume receiver that is always up, with a sweep behind it |
| Dataverse to Azure Service Bus queue or topic | to the queue: Dataverse keeps trying "in an exponential pattern" while Service Bus is down [DV Service Bus]. In the queue: **held until it expires, or until 10 failed deliveries** (both are settings), see below | over 192 KB the record is removed; still over, it isn't sent [DV Service Bus] | **the default for anything a client depends on** |
| Dataverse to Azure Event Grid or Event Hub | Learn's F&O and Dataverse pages don't say | not stated | many subscribers, or a stream of events; prove the retry before a client depends on it |

**What the queue guarantees, and what it doesn't** [Dead letter] [Expiration]:

- **Expiry.** A message lives as long as the queue's time to live: 14 days at most on the Basic tier, without a practical limit by default on Standard and Premium. An expired message is **dropped**, unless dead-lettering on expiration is turned on for the queue. Turn it on.
- **Failed deliveries.** "The default value is 10." A message that is given back, or whose lock runs out, counts one. Over the limit it goes to the dead-letter queue: "This behavior can't be disabled", but the limit can be raised.
- So the queue covers a receiver that is *down*. It doesn't cover a receiver that runs and fails (section 2, the relay).

**Registering straight in Dataverse:** an asynchronous plug-in step on the event works, on the stage *PostOperation*: "The PreValidation and PreOperation execution stages and the Synchronous execution mode aren't currently supported for virtual entities." [DV events] Registering a webhook or a service endpoint on the same three messages was refused with a 400 (`0x80040265`, "Object reference not set to an instance of an object"; measured, cause unknown). Try your delivery path on the first day, before you build on it.

**How late:** 200 saves gave 200 events. From the save to the start of the plug-in took 15.6 s (median), under 24.3 s for 95 %, 58.2 s at most; they arrive in groups, about every 10 s (measured). A screen that must react at once re-reads after its own write.

Learn doesn't say how F&O's *Errors* tab and Dataverse's system jobs share the failures of a proxied event. Look in both when one is missing.

## 6. The signal a client can rely on

Write this down per event, in the contract, before any code:

| Question | Rule |
| --- | --- |
| **Which company?** | in the payload, always. The client's own company ID is mapped in the relay |
| **Which record?** | the public ID clients already use, never a RecId, and not only a number someone can rename |
| **What happened?** | created, updated, deleted, or the business action's name |
| **Arrives twice?** | expect it. A business event has `ControlNumber` "to detect duplicate delivery"; it is unique, not sequential, and has gaps [Overview]. For a data event, the `RemoteExecutionContext` has `OperationId`, the ID of the Dataverse system job that sends it [DV context], so Dataverse's own retries should repeat it (not observed). 200 events had 200 different ones (measured); `CorrelationId` and `RequestId` aren't the event's ID. Make the work safe to repeat all the same |
| **Arrives out of order?** | expect it: the order isn't guaranteed, for either kind [Overview] [Data events]. Treat the event as "go and look": **re-read the record and act on what it says now**. Never apply the payload over a newer state |
| **The record is gone?** | a re-read gives 404. A delete must carry enough by itself: the ID and the company. An "updated" whose re-read is 404 is a delete you haven't heard about yet |
| **Never arrives?** | an endpoint down, an expired secret, a deactivated event, a message in the dead-letter queue. **The batch service isn't running:** it has "dedicated batch threads to process business events" [Overview]. **The database was refreshed:** endpoints are removed, change tracking on entities is disabled and every batch job is on Withhold [Refresh], so create the endpoints, the change tracking and the activation again. For all of these, the client keeps a **sweep**: read what changed since its last mark (`systemModifiedAt ge <mark>`, de-duplicated; `systemModifiedAt` is a field you map on your entity from `ModifiedDateTime`, not a standard one; `xpp-data-entities` section 9). Deletes don't show in that read: compare IDs, or use row version change tracking |
| **Replay?** | *Resend* covers a failed business event [Overview]. For a lost day, or a receiver that starts empty, use the sweep: there is no "send everything again" |
| **The client's own write comes back?** | its update raises an event too. Compare the modification time or the values before acting, or two systems answer each other for ever |

### What a data event's message holds

Measured (see Status); Learn says little of it, and differs where marked.

| You need | Where it is |
| --- | --- |
| what happened | `MessageName`: `OnExternalCreated`, `OnExternalUpdated` or `OnExternalDeleted` |
| which entity | `PrimaryEntityName`: `mserp_` and the entity's name in lower case |
| the row | `InputParameters` > `Target` > `Attributes`, each field as `mserp_<field>` in lower case. **`PreImage` was always null**, though Learn says that the fields are in "the Target and PreImage properties" [Data events]: don't build on it |
| the record's ID | your public ID field in `Attributes`. Not `PrimaryEntityId` (all zeros), nor `Target.Id` (made from the table's number and the `RecId`) |
| the company | `mserp_dataareaid`, in lower case. A step in Dataverse has no company setting: every company's changes arrive, so filter |
| an enum | an `OptionSetValue`, 200,000,000 above F&O's number here. "Enum integer values in Dataverse aren't guaranteed to be stable between the systems. Therefore, you shouldn't rely on them" [Entity modeling]: read the record and take the symbol |
| the time | nothing you can order by: `OperationCreatedOn` is the job's time, and a mapped modified time was in whole seconds, and **the previous save's** when X++ made the update |
| who | `UserId` is a Dataverse user, not the F&O user who saved |

- **Trust four things: the entity, the company, the ID and what happened. Read the record for the rest.** After an update made by X++, the message held the row as it was **before** the update; after an OData update, the new row.
- `ChangedFields` doesn't say what changed: an OData update listed every field that isn't empty, and an update that changed nothing raised an event all the same.
- **A delete's message carries the whole last row**, ID and company included, so the client needs nothing kept from before.
- Standard code raises events too: a purchase order's approval by workflow raised an update 10 to 12 s after the approval.

Role-based security for the catalog is off by default. Turned on, a user who subscribes from outside sees only the events given to their roles. [Overview]

## 7. Workflow and batch events

F&O raises events of its own: workflow started or completed, work item created (`xpp-workflow`), batch job failed or finished (`xpp-batch-jobs`). Use those before you write one. [Workflow events] [Batch events]

## 8. Verify

**SysTest**, no endpoint needed:

```xpp
[SysTestMethod]
public void testReleasedEventCarriesCompanyAndId()
{
    MyOrderTable order = this.createOrder();
    MyOrderReleasedBusinessEventContract contract =
        MyOrderReleasedBusinessEvent::newFromOrder(order).buildContract() as MyOrderReleasedBusinessEventContract;

    this.assertEquals(order.DataAreaId, contract.parmLegalEntity());
    this.assertEquals(strRem(guid2Str(order.Id), '{}'), contract.parmOrderId());
    this.assertEquals('Released', contract.parmOrderStatus(), 'the symbol, not the number');
}
```

Compare the contract's member names with the contract file as well. Learn names the serializer, `FormJsonSerializer` [Events dev], but no method of it: `FormJsonSerializer::serializeClass(contract)` is **not confirmed**, so look it up with `get_object_info` first, or compare with the catalog's *Download schema*. Learn has no way to catch a sent event in a test, so a test that the method sends at all belongs to the environment run.

**On an environment,** with a Service Bus queue the test owns, in this order. Use a UDE, or finish the cloud-hosted set-up first (above section 1). Activate the events, then **empty the queue**: the test message is in it.

1. **Save one raw message of each kind, as your receiver gets it: a business event, and a data event's create, update and delete.** Don't write the relay's parser before you have all four. Compare the data events with section 6's table, make the update once through OData and once in X++, and find where the business event's contract sits;
2. change only a field of a joined table, then only a computed column's source: is there an event?
3. throw after `send()`: no message;
4. deliver one message twice, and an old one after a newer one: the client's state stays right;
5. **the relay down:** stop it, change a record, start it: the message is still there. Then break the endpoint and find the failure;
6. **the client down for a day while the relay runs:** the change reaches the client when it's back, and nothing is left in the dead-letter queue;
7. deactivate the event, change a record, activate it: the sweep finds the change.

Say which of these you ran. The build and SysTest loops are in `xpp-feedback-loops`.

## References (Microsoft Learn, read 2026-12-18; those marked * read 2026-12-24)

- [Overview] Business events overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/home-page
- [Events dev] Business events developer documentation: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [Data events] Data events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/data-events
- [Endpoints] Manage business event endpoints: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/managing-business-event-endpoints
- [Service Bus] Business events and Azure Service Bus: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/how-to/how-to-servicebus
- [Workflow events] Workflow business events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-workflow
- [Batch events] Batch business events (with the header fields every payload has): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/system-business-events
- [SQL CT] Enable SQL change tracking for data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/entity-change-track
- [Troubleshooting] Troubleshoot business events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/troubleshooting
- [Cloud-hosted] Cloud-hosted environments can't use business events or virtual entities and receive a 400 error: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/che-be-ve-error
- [Refresh] Refresh database: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/database/database-refresh
- [DV webhooks] Use webhooks to create external handlers for server events (Dataverse): https://learn.microsoft.com/power-apps/developer/data-platform/use-webhooks
- [DV Service Bus] Azure Service Bus integration (Dataverse): https://learn.microsoft.com/power-apps/developer/data-platform/azure-integration
- [DV context] RemoteExecutionContext class: https://learn.microsoft.com/dotnet/api/microsoft.xrm.sdk.remoteexecutioncontext
- [DV events] * Subscribe to events in Dataverse (plug-in steps): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/how-to/how-to-dataverse-events
- [Entity modeling] * Entity modeling for virtual entities (enums): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/power-platform/entity-modeling
- [Row version limit] * `MIN_ACTIVE_ROWVERSION` (Transact-SQL): https://learn.microsoft.com/sql/t-sql/functions/min-active-rowversion-transact-sql
- [Row version tracking] * Row version change tracking for tables and data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/rowversion-change-track
- [Dead letter] Overview of Service Bus dead-letter queues: https://learn.microsoft.com/azure/service-bus-messaging/service-bus-dead-letter-queues
- [Expiration] Azure Service Bus - Message expiration (Time to Live): https://learn.microsoft.com/azure/service-bus-messaging/message-expiration
- [Scheduled] Message sequencing and timestamps (scheduled messages): https://learn.microsoft.com/azure/service-bus-messaging/message-sequencing
- [BC webhooks] Working with webhooks in Dynamics 365 Business Central: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/dynamics-subscriptions
