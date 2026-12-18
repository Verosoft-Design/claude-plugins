---
name: xpp-business-events
description: Tell external systems that something happened in Dynamics 365 F&O, with business events and data events, grounded in Microsoft Learn - which of the two to use, BusinessEventsBase and BusinessEventsContract classes, sending inside the transaction, payload rules, catalog and activation, endpoints (HTTPS, Service Bus, Event Grid, Event Hub, Power Automate) and what Dataverse changes about delivery, and the signal a client can rely on (company, stable ID, change type, duplicates, order, deletes, replay). Use when an external app must react to something in F&O, when replacing Business Central webhooks (API subscriptions), or when an event arrives twice, late, out of order or not at all.
argument-hint: "[what happened] [who must hear about it]"
---

# Business events and data events

Both are **signals**: something happened, go and act on it. Neither is a data export: "Don't consider business events as a mechanism for exporting data." [Overview]

**Status:** the classes, the rules and the limits below come from Learn. The event paths themselves haven't been run by this plugin's authors on any environment; section 8 lists what to prove first.

## 1. Data event or business event

| | Data event | Business event |
| --- | --- | --- |
| Says | a row of this entity was created, updated or deleted | a business action happened (order released, request approved) |
| You write | nothing, when the entity qualifies | an event class, a contract class and a `send()` |
| Works for | public entities backed by tables | any point in your X++ |
| Doesn't work for | entities whose primary data source is a view; changes of virtual fields [Data events] | changes made around your X++, such as a direct SQL update [Events dev] |
| Needs | the Power Platform integration in that environment [Data events] | nothing more |
| Use it for | "keep my copy fresh", "tell me when anything on this record changes" | "start the next step": the meaning matters, and the client shouldn't have to work it out from field values |

- Start from a list of **entity and change pairs** the client really uses today (created, updated, deleted, per set). Each pair gets one row: data event, business event or nothing.
- **Don't send a business event from a table's `insert()` or `update()`** to imitate a data event. Learn: "don't implement business events at the table level". [Events dev] When an entity can't emit data events (a view, a computed read, an environment without the integration), send a business event from the one method that does the work.
- A client that watches "status became Released" wants the business event. Filtering update events for it costs the environment more: update events are "inherently more expensive to process" than create and delete. [Data events]

## 2. Replacing Business Central webhooks

| Business Central API subscription | F&O |
| --- | --- |
| The client subscribes with `POST …/subscriptions` and answers a `validationToken` handshake, also on renewal | An administrator activates the event and assigns an **endpoint**; no handshake |
| Expires after 3 days unless renewed | Stays active until deactivated |
| `{ "value": [ { subscriptionId, clientState, resource, changeType, lastModifiedDateTime } ] }`; the client reads `resource` | Business event: the contract's fields plus `BusinessEventId`, `ControlNumber`, `EventId`, `EventTime`, `MajorVersion`, `MinorVersion`. Data event: Dataverse's `RemoteExecutionContext`, with the entity's fields in `Target` and `PreImage` |
| `changeType`: created, updated, deleted, or `collection` (more than 1,000 changes in 30 seconds) | one event per change; nothing is collected |
| Several changes of one record within 30 seconds arrive as one notification | each change is its own event: the receiver collects them if the client expects that |
| Retries for 36 hours, for 408, 429 and 5xx answers | section 5 |

[BC webhooks] [Batch events] [Data events]

**Keep the client's code: put a relay in front of it.** F&O won't send Business Central's shape. A small service of yours (an Azure Function on a Service Bus queue, for example) receives F&O's events and calls the client with the notification it already understands: `resource`, `changeType`, `lastModifiedDateTime`, a shared secret. The relay is also the place for duplicates, collection and the retry the client had before. Write the mapping down as an adapter rule, and cover it in the contract tests (`fno-contract-tests`).

## 3. Write a business event

Two classes. The event holds the record; the contract is the payload.

```xpp
[BusinessEvents(classStr(MyOrderReleasedBusinessEventContract),
    'MyLabels:OrderReleasedEventName', 'MyLabels:OrderReleasedEventDescription', ModuleAxapta::MyModule)]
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
        orderId = guid2StrNoBraces(_order.Id);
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
- **Attribute:** contract class, name label, description label, module. Write the labels **without `@`**, so the catalog doesn't store localized text. The module (a `ModuleAxapta` value; look it up, or add yours with an enum extension) is the event's category in the catalog. [Events dev]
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

## 4. Make an entity fit for data events

- **Primary data source a table, not a view.** [Data events] An entity over an empty table, whose rows an action computes (`xpp-data-entities` section 5), never emits one.
- **Publish what the consumer needs as mapped fields:** the stable ID and the company. A virtual field's change raises nothing. [Data events]
- **Turn on change tracking for the entity.** Without it, "data events might not fire as expected". [Data events] SQL change tracking can watch the primary table only or the entire entity [SQL CT]; Learn doesn't say which of these decides when a data event fires, so change a joined table's field in the proof (section 8).
- **A record your client sees can change without its root table changing** (a line, a side table, a joined description). List those cases. Either the client reads that set's own events, or the method that writes the side table sends a business event for the parent.
- **Write order matters when your own handlers react too.** Data event handlers in X++ and the framework both follow the table write: write the standard record first, then re-read and update your side record.
- **Volume:** the supported rate is 5,000 events in five minutes and 50,000 an hour, across all entities of the environment. Nothing throttles above it; the environment slows down. [Data events] Deactivate the events during a bulk load, then let the client read everything once (section 6, replay).

## 5. Activation, endpoints and delivery

- *System administration > Set up > Business events* has the business event catalog, the data event catalog and the endpoints. Everything is **inactive by default**; activate per legal entity, or leave the legal entity blank for all. The catalog is rebuilt at database sync, or with *Manage > Rebuild business events catalog*. [Overview] [Data events]
- *Download schema* gives a business event's JSON. Data events have no schema download: build it from the catalog's field list, and expect **datetime fields that are empty to be missing** from the payload. [Data events]
- F&O creates no endpoint: the queue, topic or URL is yours. Connection strings live in an Azure Key Vault that F&O's registered app may read. [Endpoints] [Service Bus] An endpoint's secret expires: fill in *SecretExpiryDate*, or events fail the day it does. [Endpoints]
- **With the Power Platform integration on, events go through Dataverse**: "business events that finance and operations apps send are proxied through Dataverse to the endpoint", and an HTTPS endpoint becomes a Dataverse webhook. Allow Dataverse's IP addresses, not only F&O's. [Endpoints]

| Delivery | Retry | Size | Prefer it when |
| --- | --- | --- | --- |
| F&O sends it itself (no integration, or a type Dataverse doesn't support) | 3 times, 1 second apart by default; then the *Errors* tab, with **Resend** and *Download payload* [Overview] | not stated | |
| Dataverse webhook (HTTPS) | **one more attempt, and only after 502, 503 or 504**; 60 second timeout; any other answer outside 2xx fails [DV webhooks] | over 256 KB the record is removed from the message (header `x-ms-dynamics-msg-size-exceeded`) [DV webhooks] | a low-volume receiver that is always up, with a sweep behind it |
| Dataverse to Azure Service Bus queue or topic | the queue holds the message until your receiver takes it | over 192 KB the record is removed; still over, it isn't sent [DV Service Bus] | **the default for anything a client depends on** |

Learn doesn't say how F&O's *Errors* tab and Dataverse's system jobs share the failures of a proxied event. Look in both when one is missing.

## 6. The signal a client can rely on

Write this down per event, in the contract, before any code:

| Question | Rule |
| --- | --- |
| **Which company?** | in the payload, always. The client's own company ID is mapped in the relay |
| **Which record?** | the public ID clients already use, never a RecId, and not only a number someone can rename |
| **What happened?** | created, updated, deleted, or the business action's name |
| **Arrives twice?** | expect it. A business event has `ControlNumber` "to detect duplicate delivery"; it is unique, not sequential, and has gaps [Overview]. For a data event, use the message's own IDs, and make the work safe to repeat |
| **Arrives out of order?** | expect it: the order isn't guaranteed, for either kind [Overview] [Data events]. Treat the event as "go and look": **re-read the record and act on what it says now**. Never apply the payload over a newer state |
| **The record is gone?** | a re-read gives 404. A delete must carry enough by itself: the ID and the company. An "updated" whose re-read is 404 is a delete you haven't heard about yet |
| **Never arrives?** | an endpoint down, an expired secret, a deactivated event. The client keeps a **sweep**: read what changed since its last mark (`systemModifiedAt ge <mark>`, de-duplicated; `xpp-data-entities` section 9). Deletes don't show in that read: compare IDs, or use row version change tracking |
| **Replay?** | *Resend* covers a failed business event [Overview]. For a lost day, or a receiver that starts empty, use the sweep: there is no "send everything again" |
| **The client's own write comes back?** | its update raises an event too. Compare the modification time or the values before acting, or two systems answer each other for ever |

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
    this.assertEquals(guid2StrNoBraces(order.Id), contract.parmOrderId());
    this.assertEquals('Released', contract.parmOrderStatus(), 'the symbol, not the number');
}
```

Serialize the contract as well (`FormJsonSerializer::serializeClass(contract)`; Learn names the serializer, confirm the method with `get_object_info`) and compare its member names with the contract file. Learn has no way to catch a sent event in a test, so a test that the method sends at all belongs to the environment run.

**On an environment,** with a Service Bus queue the test owns, in this order:

1. create, update and delete one record: three messages, each with the company and the ID, and what a delete really carries;
2. change only a field of a joined table, then only a computed column's source: is there an event?
3. throw after `send()`: no message;
4. deliver one message twice, and an old one after a newer one: the client's state stays right;
5. stop the receiver, change a record, start it: the message is still there. Then break the endpoint and find the failure;
6. deactivate the event, change a record, activate it: the sweep finds the change.

Say which of these you ran. The build and SysTest loops are in `xpp-feedback-loops`.

## References (Microsoft Learn, read 2026-12-18)

- [Overview] Business events overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/home-page
- [Events dev] Business events developer documentation: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [Data events] Data events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/data-events
- [Endpoints] Manage business event endpoints: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/managing-business-event-endpoints
- [Service Bus] Business events and Azure Service Bus: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/how-to/how-to-servicebus
- [Workflow events] Workflow business events: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-workflow
- [Batch events] Batch business events (with the header fields every payload has): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/system-business-events
- [SQL CT] Enable SQL change tracking for data entities: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/entity-change-track
- [DV webhooks] Use webhooks to create external handlers for server events (Dataverse): https://learn.microsoft.com/power-apps/developer/data-platform/use-webhooks
- [DV Service Bus] Azure Service Bus integration (Dataverse): https://learn.microsoft.com/power-apps/developer/data-platform/azure-integration
- [BC webhooks] Working with webhooks in Dynamics 365 Business Central: https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/dynamics-subscriptions
