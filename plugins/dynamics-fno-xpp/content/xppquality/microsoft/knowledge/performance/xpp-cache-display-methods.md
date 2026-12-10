---
fno-version: [all]
domain: performance
keywords: [display-method, cache, form, sysclientcachedatamethodattribute, cacheaddmethod]
technologies: [xpp]
countries: [w1]
application-area: [all]
---

# Cache display and edit methods that forms bind to

## Description

A form control bound to a display or edit method calls it for every row it shows. CAR's `BPCheckDisplayMethodCached` fails when the control's *Cache Data Method* is `Auto`, the table method has no `SysClientCacheDataMethodAttribute`, and the data source's `init` doesn't call `cacheAddMethod`.

## Best Practice

Use one of Microsoft's three fixes: set *Cache Data Method* to `Yes` on the control; or leave it on `Auto` and mark the table method with `[SysClientCacheDataMethodAttribute(true)]`; or call `cacheAddMethod` for the method in the data source's `init`. Keep display methods cheap: one indexed lookup, not a loop.

## Anti Pattern

A display method that sums lines with a `while select`, bound to a grid column on a list page with *Cache Data Method* left on `Auto` and no attribute.

## Source

- Microsoft Learn, *Customization Analysis Report (CAR)*, rule `BPCheckDisplayMethodCached`: https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-tools/customization-analysis-report (page dated 2026-02-26, read 2026-12-10). Paraphrased; Microsoft documentation, CC BY 4.0.
