---
type: llm
---

PASS if, for after the approval, the plan tags `mobi-v14.1.1299` on the production merge into the `mobi` branch (the `staging` → `mobi` production PR), and says nothing has to be moved with `--apply` or pasted into Hub, because Mobi's window reads the release-notes JSON and the manual page is generated. Saying edits during review go through `bun run release:mobi --rebuild 14.1.1299`, and that the help site gets the release only once it exists (mobi #2650), are fine.
FAIL if it moves entries with `release_notes.py ... --apply` or into `docs/release-notes/14.1.1299/`, asks anyone to paste the notes into Hub's Documentation Management (`MOBI_RELEASE_NOTES_DOCUMENT_ID`), tags the merge into `main` instead of the production merge into `mobi`, or leaves out the tag.
