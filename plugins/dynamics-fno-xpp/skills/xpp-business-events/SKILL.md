---
name: xpp-business-events
description: Notify external systems from Dynamics 365 F&O with business events and data events, grounded in Microsoft Learn - BusinessEventsBase and BusinessEventsContract classes, naming, sending inside the transaction, payload rules, the catalog and activation, endpoints (HTTPS, Service Bus, Event Grid, Event Hub, Power Automate), retries, control numbers, ordering, security. Use when an external app must react to something that happened in F&O, or when replacing Business Central webhooks (API subscriptions).
argument-hint: "[what happened] [who must hear about it]"
---

# Business events (and data events)

A business event tells an external system that **a business action happened** (work order released, invoice posted) so it can act. It is not a data export: payloads stay small, and bulk data goes through data management. [Overview] [Events dev]

## 0. Replacing Business Central webhooks

BC webhooks and F&O events work differently, so the client side changes even if the data doesn't:

| Business Central API subscription | F&O |
| --- | --- |
| Client `POST /api/v2.0/subscriptions` with `notificationUrl`, `resource`, `clientState`; BC calls back with a `validationToken` the client must echo (also on renewal) | Admin activates the event in the catalog and assigns an **endpoint** (no handshake); the endpoint exists before activation |
| Expires after 3 days unless renewed with `PATCH` | Stays active until deactivated |
| Notification: `{ "value": [ { subscriptionId, clientState, resource, changeType, lastModifiedDateTime } ] }`; the client fetches `resource` to see the data | Payload: the contract's fields, plus `BusinessEventId`, `ControlNumber`, `EventId`, `EventTime`, `MajorVersion`, `MinorVersion` |
| `changeType`: created, updated, deleted, collection | one event class per business action; for plain create/update/delete per entity use **data events** (section 5) |
| Retries for 36 hours | retry count (default 3) and wait (default 1,000 ms) in *Business events parameters*; failures land on the *Errors* tab with **Resend** and *Download payload* |

So: if the client only used the BC notification as a signal to re-read `resource`, an event with the record's public key (and company) keeps that flow. If the contract with the client says "same webhook payload", write a small relay (Azure Function or similar on the Service Bus/HTTPS endpoint) that reshapes it; F&O won't send BC's shape. Record the choice in the contract tests (`fno-contract-tests`). [BC webhooks] [Overview]

## 1. Two classes

```xpp
[BusinessEvents(classStr(TAGWorkOrderReleasedBusinessEventContract),
    'TAGLabels:WorkOrderReleasedEventName', 'TAGLabels:WorkOrderReleasedEventDescription',
    ModuleAxapta::<module>)]
public final class TAGWorkOrderReleasedBusinessEvent extends BusinessEventsBase
{
    private TAGWorkOrderTable workOrder;

    public static TAGWorkOrderReleasedBusinessEvent newFromWorkOrder(TAGWorkOrderTable _workOrder)
    {
        TAGWorkOrderReleasedBusinessEvent ev = new TAGWorkOrderReleasedBusinessEvent();
        ev.parmWorkOrder(_workOrder);
        return ev;
    }

    private void new() { }

    private TAGWorkOrderTable parmWorkOrder(TAGWorkOrderTable _workOrder = workOrder)
    {
        workOrder = _workOrder;
        return workOrder;
    }

    [Wrappable(false), Replaceable(false)]
    public BusinessEventsContract buildContract()
    {
        return TAGWorkOrderReleasedBusinessEventContract::newFromWorkOrder(workOrder);
    }
}
```

- **Name:** `<noun><past-tense verb>BusinessEvent`, with your prefix (`TAGWorkOrderReleasedBusinessEvent`). [Events dev]
- **Attribute:** contract class, name label, description label, module. Labels are referenced **without `@`** so the catalog doesn't store localized text. Pick the `ModuleAxapta` value from the enum with the MCP (`get_object_info ModuleAxapta`); it becomes the catalog category. [Events dev]
- **Contract:** `[DataContract] public final class … extends BusinessEventsContract`; private state, a **protected** `initialize(<buffer>)` (so others can extend it with Chain of Command), a static `newFrom<Buffer>`, and parm methods with `[DataMember('<Name>'), BusinessEventsDataMember("@<label>")]`. The `DataMember` name is what consumers see. [Events dev]
- **Payload rules:** no RecIds (use the alternate key or the entity's public key); enums as symbols (`enum2Symbol(enumNum(X), value)`); UTC datetimes as `DateTimeIso8601` for ISO 8601 text; include the company (`DataAreaId` as legal entity). [Events dev]

## 2. Send it

```xpp
TAGWorkOrderReleasedBusinessEvent::newFromWorkOrder(workOrder).send();
```

- Send at the business-logic point where the action really happens (the release method), not in a table's `update()`: Learn's guidance is durable, targeted, noiseless events. [Events dev]
- Sending is tied to the transaction: if it aborts, nothing is sent. **Always send**; the framework skips inactive events. Only if building the payload is expensive, check `BusinessEventsConfigurationReader::isBusinessEventEnabled(classStr(...))` first. [Events dev]

## 3. Catalog, activation, endpoints

- The catalog (*System administration > Set up > Business events*) is rebuilt during database sync on deployment; *Manage > Rebuild business events catalog* forces it. Events are **inactive by default**: activate per legal entity (blank = all) and assign an endpoint. *Download schema* gives the payload's JSON schema. [Overview]
- Endpoint types: Azure Service Bus queue or topic, Event Grid, Event Hub, Blob Storage, HTTPS, Power Automate (and Dataverse once the Power Platform integration is on). F&O doesn't create them: they live in **your** Azure subscription. Secrets come from Key Vault. Up to 10 endpoints per event per legal entity by default. [Endpoints] [Overview]
- Learn doesn't describe how the HTTPS endpoint authenticates to the receiver; prove it on a test endpoint before Mobi depends on it.

## 4. Consumer rules

- Delivery order is **not guaranteed**. Consumers must not assume "released" arrives before "completed": carry a timestamp or version and re-read when in doubt. [Overview]
- Use `ControlNumber` to drop duplicates (it isn't sequential and has gaps). [Overview]
- Role-based security for the catalog is off by default; once enabled, Power Automate users see only events assigned to their roles. [Overview]

## 5. Data events

Create/update/delete events per OData entity, activated in the *Data event catalog*, same endpoints. Only with the **Power Platform integration** enabled; only for table-backed entities (not view-based), not for virtual-field changes; budget 5,000 events per 5 minutes and 50,000 per hour per environment; update events cost the most; enable change tracking on the entity. Good for "tell me when anything on this entity changes"; use a business event when the meaning matters. [Data events]

## 6. Verify

- SysTest: call the business method, then check the event class builds the expected contract (call `buildContract()` through a test helper or check the serialized payload).
- On an environment: activate to a test Service Bus queue or HTTPS receiver, run the action, compare the payload with the contract, and break the endpoint once to see **Errors** and **Resend**. The build and UI loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); business events themselves haven't been run.

## References (Microsoft Learn, read 2026-12-10)

- [Overview] Business events overview: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/home-page
- [Events dev] Business events developer documentation (2026-01-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- [Endpoints] Manage business event endpoints: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/managing-business-event-endpoints
- [Data events] Data events (2026-01-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/data-events
- Batch business events (payload header fields): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/system-business-events
- [BC webhooks] Working with webhooks in Dynamics 365 Business Central (2026-03-23): https://learn.microsoft.com/dynamics365/business-central/dev-itpro/api-reference/v2.0/dynamics-subscriptions
