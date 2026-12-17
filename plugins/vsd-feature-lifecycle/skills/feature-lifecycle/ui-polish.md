# UI polish

For each changed screen in the mobi monorepo's apps (Mobi, Trax, Verovia, Hub and the rest). BC pages are out of scope.

## Rework or small tweak

Classify each changed screen by what its before and after screenshots show:

- **Small tweak:** the layout is unchanged, and the change is exactly one of these:
  - **copy:** labels, messages, a heading's text;
  - **one control** added, removed or changed;
  - **a style fix that moves nothing:** a colour, a font weight, an icon, a radius.
- **Rework:** everything else. Lay the before and after side by side: when anything besides that copy, control or style fix moved, appeared, disappeared or changed size, it's a rework. For example, a new screen, dialog, panel, tab or mode; a region added, moved or resized; two controls or more; a new layout or component.

When unsure, it's a rework. A tweak that grows past the list during the build is a rework from then on. Write the class and its reason in the spec's UI fit check; a bug's screen is classified in the PR.

## Before the outside review, in this order

1. **impeccable's finish review,** once, at the end of the build (`steps/build.md`). Apply every fix it gives for UI fit; apply the others or list them in `## Concerns`. It doesn't run again.
2. **A rework: impeccable's `polish`** on each reworked screen, from the app's `DESIGN.md`.
   - **No `DESIGN.md`** (`apps/mobi` today): run it against this checklist and the closest neighbouring screens. A separate job writes the `DESIGN.md`, not this PR.
   - **Impeccable won't install, or the person said no** (`steps/build.md`): polish by hand against the checklist and the neighbours.
3. **The screenshots, as images in the draft PR** (how to embed them: `steps/prove.md`, "UI testing", step 5): a tweak's before and after at the wide width, or a rework's full set (below). Take them on your walk of the flow or a bug's repro. Check every rule on them yourself, fix what fails, and retake what changed.
4. **A rework: a preview** while the PR is a draft:
   - **Mobi:** add `deploy-mobi`; a workflow comments the preview URL on the PR after a few minutes.
   - **Hub:** deploys every branch.
   - **No branch preview** (Trax and Verovia today; `gh label list --search deploy` shows which apps have a label): the reviewer clicks through the PR's head on localhost.
5. **The `Polish:` lines,** first in the PR's Screenshots section:
   - `Polish: rework`, or `Polish: small tweak (one control: the Copy button)`;
   - for a rework: whether impeccable's polish ran, or why not (the error or the person's answer); the app's `DESIGN.md`, or `No DESIGN.md in apps/<app>: polished against the checklist and <the neighbouring screens>`; the preview link, or `No branch preview: reviewed on localhost`.

A small tweak skips steps 2 and 4: no polish pass, no screenshot set, no preview.

## A rework's polish step blocks G5

A rework merges only after its polish step, for every approver, the assignee's own work included. Nobody approves past it, and there's no waiver. The PR isn't marked ready and no G5 comment goes out until:

- impeccable's polish ran, or the PR says why it didn't;
- the full screenshot set is in the PR;
- the outside reviewer graded the screenshots and the click-through;
- every blocking finding is fixed.

When someone asks to merge earlier, give them what's left on that list, keep the PR a draft, and offer to do the next item, never to merge as it stands.

## The screenshot set

For each reworked screen:

- **Before:** the existing screen at the wide width, when it existed.
- **Each mode, narrow and wide.** A mode is any layout the screen switches into: a tab that changes the layout, edit and read-only, expanded and collapsed, Form and Print, an open dialog or side panel.
  - Wide is 1440 px. Narrow is the app's narrowest supported width: 390 px for an app on phones. A native phone app's are its simulator's phone and tablet.
- **Hover** on the main row or item, and on a toolbar button, at the wide width.
- **Empty:** no records yet, or a new item before anything is added.
- **Error:** a failed save or a validation message.

A state the screen can't have is written in its place as `n/a: <why>`, such as `Error: n/a: read-only, nothing saves`.

## The outside review of a screen

The reviewer (`steps/prove.md`) gets this file, the PR's screenshots and, for a rework, the preview and how to sign in. It needs a browser.

- **A Mobi preview** sits behind Vercel's sign-in. Send the project's automation bypass key as the `x-vercel-protection-bypass` header, never printing it: `vercel api "/v9/projects/mobi?slug=verosoft-design"`, the `protectionBypass` entry with scope `automation-bypass`. Then sign in as the e2e member, as `apps/mobi/e2e/pages/login.ts` does.
- **Without `vercel` access to the team,** that key can't be read: click through the PR's head on localhost, signed in as `steps/prove.md` "UI testing" says, and the PR says so.

1. **Proof first.** A screen is never graded from the diff alone. When an image the class needs is missing or stands only as a file name, an `n/a` reason doesn't hold, a screen the diff changes has no images, or a rework has no preview, the reviewer returns the list of those missing items and nothing else: no verdicts, not even on the code, and no findings or hints. The author adds them and sends them to the same reviewer (continue its agent), which does its one pass then. That isn't a second review: nothing was graded yet.
   - **It asks once, and only before its first verdict.** When the proof comes back, it grades whatever is there, and each image or click-through still missing fails rule 14, blocking. A reviewer that has given verdicts is done: nothing is sent back to it.
2. **The class,** against the screenshots and the diff: a tweak that shows more than its class says is a rework, blocking, and the polish step runs.
3. **Every rule,** pass or fail per changed screen, each finding citing its screenshot or click path and the rule's number:
   - **a rework:** on the screenshots and a click-through, each mode and then back. Every fail is blocking.
   - **a small tweak:** on its before and after. A fail the tweak causes is blocking; one that was already there isn't.

## The checklist

Each rule says what passes and what a screenshot or a click-through shows when it fails. A mockup is held to every rule a picture can show: all but 7, 8 and 14. A neighbouring screen that fails a rule doesn't excuse it, and neither does a polish pass that matched it.

1. **No box in a box.**
   - Pass: one surface per pane; items separated by space or a 1 px divider.
   - Fail: inside one pane, a bordered or shaded box holding another: list items as bordered cards in a bordered panel, a checkbox or switch in its own bordered box, a grey well holding a white card.
   - A control (an input, a select, a plain button) isn't a box, unless it's drawn as a card: a bordered tile with padding around an icon or a description, such as each click-to-add field type in a palette.
2. **No side stripe.**
   - Pass: a selected item looks like the app's own selected row, such as the sidebar's current page.
   - Fail: a coloured bar, or a border thicker than 1 px, down one side of a selected item, a row, a card, a callout or an alert.
3. **Tabs on space, in one row.**
   - Pass: one row of content-width tabs per pane, with space (or the tab row's own single hairline) between it and the header.
   - A switch that changes what the pane shows is a tab row, whatever draws it: a segmented control, a toggle group, a row of buttons (Form‖Print). One that sets a value in a form, such as Yes | No, isn't.
   - Fail: a tab row touching another element's border line (a header's bottom rule right above it, or a second line doubling its own); labels wrapped onto a second row; triggers stretched to the full width; tabs inside tabs in one pane; more than two tab rows on one screen.
4. **One row, one centre line.**
   - Pass: a horizontal line through the middle of a row crosses the middle of every control in it.
   - Fail: controls of different heights in one row; an icon button higher or lower than the text buttons beside it; chips or buttons off the centre line of the title beside them; a hover or focus box off-centre on its icon.
5. **A chrome budget.**
   - Pass: at most two rows above the first real content (a field, a record, the document), and one inset at each edge. Every row counts: a header, a toolbar, a tab row, a switch, a filter bar, a help line. The app's own shell (its sidebar and top bar) doesn't.
   - Fail: a third row before the content, an empty band between rows, or padding doubled at an edge, such as a padded pane inside a padded card.
6. **Full-height panes, one container.**
   - Pass: dividers run edge to edge, pane backgrounds fill their pane, and every mode of a screen uses the same pane style.
   - Fail: a divider that stops short of the bottom; a rounded, inset grey well in one mode beside flat panes in the next; one editor drawn with cards in one mode and flat lists in the other.
7. **Modes keep your place.** Check it by clicking through.
   - Pass: Expand, Print, a mode tab, then Back, and you're on the same step, layout and scroll position you left; each control stays in the same spot in every mode.
   - Fail: Back lands on a different step or layout; a mode toggle that moves in another mode; a resizable panel at its maximum width that never reaches the wide layout, so one job has two layouts.
8. **Edit where you click.** Check it in an editor or builder, by clicking.
   - Pass: clicking an object shows its properties, ready to edit.
   - Fail: properties read-only until you find a separate "Customize…" or "Edit mode" button; a pencil or other button that does what clicking the row already does.
9. **A toolbar budget, one button language, one save.**
   - Pass: at most 7 controls visible in a toolbar row, grouped, the rest in a ··· menu; one primary action and one way to save per page. Each button, menu, input, badge and pager is one control, and a segmented group is one per option.
   - Fail: more than 7 controls in a row; one row mixing more than two styles (segmented groups, outline chips, ghost icons, status badges, a primary button); Save, Discard and an "Unsaved changes" badge in a toolbar beside a page-level Submit.
10. **Work on the object.**
    - Pass: the document or canvas is the workspace: its controls (zoom, add block, page) sit on it or right beside it, the document scrolls, and a form builder adds and edits fields in its preview.
    - Fail: those controls in strips away from the object; a pager ("Page 3 of 5") where the document could scroll.
11. **The first screen says the next step.**
    - Pass: an empty screen has one short line saying what's missing ("No fields yet") and one primary action ("Add the first field").
    - Fail: a large dashed "Select a … to …" box, count tiles, or several equal options and no first action; a tab or section that appears only after ticking a box elsewhere, with nothing saying so where it's missing.
12. **Product words.**
    - Pass: labels in the words of the app's other pages; a tooltip only on an icon-only or ambiguous control.
    - Fail: default names shown as data ("(New Step 1)", "Input", "Group 1", a "Placeholder" badge); sentences explaining how to use the screen ("Drag a field type…"), other than rule 11's one line; a developer setting in a user's form ("CSS Class Name"); a tooltip on every control, or two open at once.
13. **One model per concept; a rework keeps what worked.**
    - Pass: each thing has one representation in every mode, and a working pattern is replaced only with a design decision in the spec that says why.
    - Fail: the same thing drawn two ways, such as a workflow as a node canvas in one mode and a numbered stepper in another; a working pattern replaced with no reason in the spec.
14. **The proof is in the PR.**
    - Pass: every image the class needs is in the PR description, or its state is `n/a` with a reason that holds.
    - Fail: one is missing, or stands as a file name, a folder on a laptop or a measurement ("0 px offset"); a screen the diff changes has no images.
