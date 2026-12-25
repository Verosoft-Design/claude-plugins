# X++ review content

The F&O counterpart of the BCQuality content in `business-central-al`: knowledge articles grouped by review domain, which the `xpp-review` skill reads. **Status (0.8.0): 47 articles in 8 domains: 31 in `microsoft/` (every `BPCheck*` rule of the Customization Analysis Report and all 21 AppChecker rules, plus Learn's saved views guidance, paraphrased with a `## Source` section), 13 in `community/` and 3 in `custom/`.**

## Layout (BCQuality's, unchanged)

```text
content/xppquality/
  microsoft/knowledge/<domain>/   adapted from Microsoft sources, each citing them (see SOURCES.md)
  community/knowledge/<domain>/   platform facts verified on a real F&O, not specific to one model
  custom/knowledge/<domain>/      house rules: the tag-* articles are TAG's, the vsd-* articles Verosoft's for every model
  schemas/                        BCQuality's findings-report schema (MIT), which xpp-review reports against
  SOURCES.md                      exact upstream files, pinned commits, licences
```

## Article format

BCQuality's article format, with one change: `fno-version` instead of `bc-version`.

```yaml
---
fno-version: [all]          # or a range of F&O versions, e.g. ["10.0.46.."]
domain: extensibility       # one of the domains below
keywords: [chain-of-command, coc, extensionof]   # lowercase kebab-case
technologies: [xpp]
countries: [w1]
application-area: [all]
---
```

The body is a `# Title`, then `## Description`, `## Best Practice` and `## Anti Pattern`, and in `microsoft/` a `## Source` section with the page or file, its date or commit and its licence. It has no fenced code and stays under 100 lines.

To check an article, copy the tree and rename `fno-version` to `bc-version`, then run `business-central-al`'s `scripts/validate-bcquality-frontmatter.py --root <copy>` (rules R01–R29). All 47 articles pass with 0 errors and 0 warnings (2026-12-24). The validator accepts only `[all]` or a range of integers, so an article states the F&O version it was checked on in its text.

## Domains

| Domain | Covers | Articles |
| --- | --- | --- |
| performance | select shape, set-based operations, caching, firstOnly, joins, forUpdate, the order of an entity's list | 9 |
| ui | form patterns, control types, form init, code ranges, raw RecIds, saved views, related-list buttons, which pattern a core record takes | 7 |
| error-handling | balanced `ttsbegin`/`ttscommit`, catch blocks inside transactions, postings that didn't post | 3 |
| data-modeling | tables, EDTs, relations, delete actions, indexes, alternate keys, computed columns and configuration keys | 8 |
| extensibility | CoC, event handlers, extensions instead of overlayering, extension naming | 5 |
| batch | classes that can go to batch | 1 |
| security | privileges for new menu items and entities, direct SQL, table-per-hierarchy TPF, `runAs` | 4 |
| code-quality | breakpoints, constant logic, complexity, documentation, string lengths, parameters, reflection | 8 |

The `community/` and `custom/` articles state a fact checked on F&O 10.0.46 (on 2026-10-29: xppbp output, a survey of standard XML, or the MCP's catalogue; on 2026-12-15 and 16: a model's forms under saved views) or on a 10.0.49 UDE (December 2026: computed columns, `runAs`, postings and list order, two of them with Learn's own words), a TAG rule from its Cursor rules, or a Verosoft rule for every model (`vsd-*`).

## Next steps

1. **More articles per domain** from the Learn pages in `SOURCES.md` (extensibility, select statements, SysTest), and `community/` articles from what the agent lanes find on real environments.
2. **Split `xpp-review` into domain leaves** if one pass gets too long for a model to keep in view.
3. **An eval suite** on the model of `vsd-feature-lifecycle/evals`.
