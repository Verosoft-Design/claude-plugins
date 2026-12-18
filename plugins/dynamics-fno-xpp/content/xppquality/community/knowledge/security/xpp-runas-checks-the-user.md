---
fno-version: [all]
domain: security
keywords: [runas, impersonation, workflow, approval, integration-user]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Code that acts as another user names the method and checks the user first

## Description

`runAs` runs a static method in another user's security context. An integration needs it to approve a workflow work item, because F&O refuses a work item that isn't for the session's user. Microsoft Learn says this "presents a security threat", requires an asserted `RunAsPermission`, and says each use "should be threat-modeled". An API that takes the acting user from its request lets its caller act as anyone in the system, with that person's rights. Observed on a 10.0.49 unified developer environment on 2026-12-16: errors stay in the other session, so the caller sees none of them unless the method returns them. Source: Learn, "X++ session runtime functions" (read 2026-12-18).

## Best Practice

Give the action its own privilege, held by one integration role. Find the user in F&O by sign-in e-mail or user ID, and refuse one who is unknown, disabled, not set up for this use, or a system administrator. Check that the work item is that user's before the call. Name the class and the static method in code. Catch errors inside the static method and return them as text. Assert `RunAsPermission` just before the call and revert it just after.

## Anti Pattern

A class name, a method name or an unchecked user ID from the request, passed to `runAs`. A fallback to the integration user when the named approver isn't found. An approval made by setting the document's status field, which leaves the workflow waiting and skips what the approval posts.
