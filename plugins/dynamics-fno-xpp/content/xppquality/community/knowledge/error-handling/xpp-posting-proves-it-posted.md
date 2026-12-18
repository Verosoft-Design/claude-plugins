---
fno-version: [all]
domain: error-handling
keywords: [posting, product-receipt, journal, success, formletter]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Code that posts a document proves it posted before it reports success

## Description

F&O's posting classes can return without posting and without an exception. Two cases were observed on 10.0.49 unified developer environments in December 2026: the product receipt of an order that was approved but not confirmed, and a receipt where no line had a quantity to receive. Both wrote their reason to the infolog only. An inventory journal's failed check is also only logged, unless the code asks the class to throw. Code that answers "done" because nothing was thrown tells the client that goods arrived when they did not.

## Best Practice

After the posting call, read the result: the form letter's journal record and its table for a receipt, the journal's `Posted` field for a journal. Throw when it is missing, inside the same transaction, so that your own records roll back with it. Answer with the number of the document that posted. Save the client's request key with that number, so a retry after a timeout finds the document and doesn't post a second one.

## Anti Pattern

`return true;` after a posting call. A success answer built from the request's quantities, not from the posted lines. A retry that posts again because the first answer was lost.
