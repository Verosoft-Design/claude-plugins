---
name: xpp-labels
description: Labels and translations in a Dynamics 365 F&O model - label IDs instead of literal text, label files per language, creating labels with the d365fo MCP, compiling them, adding a language, checking translations through the REST metadata service, porting Business Central captions and XLIFF translations. Use when adding any user-visible text (captions, help text, enum values, messages, business event names) or when the app must ship in another language.
argument-hint: "[text to label, or language to add]"
---

# Labels and translations

Every user-visible string is a **label ID** (`@TAGLabels:WorkOrder`), never literal text: properties such as `Label`, `HelpText`, `Caption`, menu item labels and enum value labels, plus messages in X++ (`error("@TAGLabels:WorkOrderClosed")`). xppbp reports literal text as `BPErrorLabelIsText` / `BPErrorHelpIsText`. [AOT properties] [phase-1 run]

**What Learn covers, and what it doesn't.** Learn's current F&O pages document label *properties* and reading labels through the REST metadata service, but no longer document label files, the label editor or the Translation Service (that page, part of Lifecycle Services, now redirects to the Finance landing page). The file layout and tools below come from this plugin's own runs on F&O 10.0.46 and from the d365fo MCP. Open an existing `AxLabelFile` in the repo before trusting any of it.

## 1. Where labels live

- A model has one or more label files (`AxLabelFile`), each with a **label file ID** (TAG: `TAGLabels`) and one resource file per language. The part of a label reference before the colon is that ID; a wrong ID (`@TAG:` instead of `@TAGLabels:`) shows raw text in the client.
- Labels are compiled by `labelc.exe` into `<package>\Resources\…dll` during a build. Hand-edited label sources show raw IDs until the model is built.
- `.fno-xpp.json` doesn't configure labels; `/fno-init` records the repo's label files and languages in `CLAUDE.md`.

## 2. Create and find labels

1. **Search first:** d365fo MCP `labels` action `search` with several phrasings. Reuse a label from your own model; a Microsoft label is fine when the model references its package (check the Descriptor's `ModuleReferences`).
2. **Create:** `labels` action `create` (`createIfMissing: true`), then check the diff: every language file the model ships needs the new ID. Without the MCP, add the entry to each language file next to its neighbours, then build.
3. **ID names:** readable PascalCase that says what the text is (`WorkOrderStatusHelp`), not the English text with spaces removed when that text is long.
4. **Business events:** the `BusinessEvents` attribute takes label IDs *without* `@` so the catalog doesn't store localized text. [Business events]
5. Give translators context in the label's comment when the file has one: "button", "column header", "%1 is the work order number".

## 3. Translations

- **One file per language** inside the label file. Adding a language = adding that language's resource file with the same IDs, then translating. Learn doesn't say what the client shows for an ID missing from one language, so fill every language.
- Keep IDs identical across languages; never translate the ID.
- Translation tooling: Microsoft's Dynamics 365 Translation Service was an LCS tool and its Learn page is gone; we don't use LCS anyway (we develop on UDE). Until there's a documented replacement, translate the label text files directly (in a pull request a translator can review), or export/import with your own tooling. Report this as a gap rather than inventing a service.
- **Check a translation on an environment** with the REST metadata service: `GET https://<environment>/Metadata/Labels(Id='@TAGLabels:WorkOrder',Language='fr')` returns the compiled text. [Endpoints]

## 4. Porting Business Central captions

| Business Central | F&O |
| --- | --- |
| `Caption`, `ToolTip`, `OptionCaption` on tables, fields, pages | `Label`, `HelpText` on tables, fields, EDTs, forms; enum value labels |
| `Label` variables (`MyLbl: Label 'Text %1', Comment = '%1 = No.'`) | label with `%1` placeholders, used through `strFmt("@TAGLabels:X", value)` |
| XLIFF translation files (`Translations/*.xlf`) | one resource file per language in the label file |
| `Locked = true` (not translated) | literal text in code only where it is never shown to users (telemetry, keys) |

Bring the BC translations across: the target text of each XLIFF unit goes to the F&O label with the same meaning in that language's file. Keep a mapping (BC object/field → label ID) in the porting notes so later BC changes can be replayed.

## 5. Verify

- Lint and BP: no `BPErrorLabelIsText`; every `@<FileId>:` reference uses an existing label file ID.
- Build (compiles labels), then open the form as a user whose language is each shipped language in the UI loop, or call the metadata service above. The build and UI loops are verified on a 10.0.46 dev VM (`xpp-feedback-loops`); a check per shipped language hasn't been run.

## References (read 2026-12-10)

- [AOT properties] Application Explorer properties (Learn, 2026-12-09): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/application-explorer-aot-properties
- [Endpoints] Service endpoints overview, REST metadata service (`/Metadata/Labels`): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/services-home-page
- [Business events] Business events developer documentation (labels without `@`): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/business-events/business-events-dev-doc
- Create localizable labels (client-side controls only): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/user-interface/create-localizable-labels-client
- [phase-1 run] This plugin's 10.0.46 runs (`reference/d365fo-mcp.md`, `reference/xpp-enums.md`): `labelc.exe`, `BPErrorLabelIsText`, label file IDs. Not Microsoft documentation.
- Not on Learn as of 2026-12-10: the label file format, the label editor, and a replacement for the LCS Translation Service.
