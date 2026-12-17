# UI polish

The polish checklist for screens in the mobi monorepo's apps (Mobi, Trax, Verovia, Hub and the rest), for people and bots alike. Business Central (AL) pages are out of scope: BC dictates its own UI.

This file says what each changed screen gets and what blocks its merge. `steps/prove.md` says how: the order, the preview, and how the reviewer signs in.

- **The UI fit check** classifies each changed screen and holds its mockup to the checklist (`checks.md`).
- **The outside reviewer** grades the built screens on it (`steps/prove.md`).

Every rule below failed on one reworked screen, Mobi's Create Work Permit Template builder. It was built under TAG-2604 and merged with tests passing and no screenshots (mobi #2706). TAG-3371 is the report on it.

## Rework or small tweak

Classify each changed screen by what its before and after screenshots would show:

- **Small tweak:** the screen keeps its layout, and the change is exactly one of these:
  - **copy:** labels, messages, a heading's text;
  - **one control** added, removed or changed;
  - **a style fix that moves nothing:** a colour, a font weight, an icon, a radius.
- **Rework:** everything else. Examples:
  - a new screen, page, dialog, panel, tab or mode;
  - a region added, moved or resized;
  - two controls or more;
  - a new layout or a new component on the screen.

The test: lay the before and after side by side. When anything besides text, one control or a colour moved, appeared, disappeared or changed size, it's a rework. When unsure, it's a rework. A tweak that grows past the list during the build is a rework from then on.

Write the class and its reason in the spec's UI fit check, and in the PR as one line: `Polish: rework` or `Polish: small tweak (one control: the Copy button)`. The reviewer checks the class against the screenshots and against the diff. A diff that changes more than the class says makes it a rework, and a screen the diff changes without its images is missing proof (rule 14).

## What each class gets

- **A rework gets the polish step:**
  1. **impeccable's `polish` pass,** from the app's `DESIGN.md`.
     - **No `DESIGN.md`** (`apps/mobi` today): run impeccable's polish against this checklist and the closest neighbouring screens instead, and write in the PR: `No DESIGN.md in apps/<app>: polished against the checklist and <the neighbouring screens>`. A separate job writes the app's `DESIGN.md`, so this PR doesn't.
     - **Impeccable won't install, or the person said no to installing it** (`steps/build.md`): say so in the PR, with the error or their answer, and polish by hand against the checklist and the neighbours.
  2. **The full screenshot set** below, in the PR as images. Its author goes through every rule on it first, fixes what fails and retakes what changed.
  3. **A preview** of the PR to click through, or the PR's head on localhost for an app without one (`steps/prove.md`).
  4. **The outside reviewer grades every rule** on the screenshots and on a click-through: each mode, then back. Every failed rule is blocking.
- **A small tweak gets the checklist only:** before and after screenshots of the changed screen at the wide width, in the PR as images, with every rule checked on them. No polish pass, no screenshot set, no preview. The reviewer grades the rules on those two images:
  - a fail the tweak causes is blocking, and one that was already there isn't;
  - a tweak that is really a rework is blocking: the polish step runs.

## The polish step blocks G5

A rework merges only after its polish step, for every approver, the assignee's own work included. It isn't a gate anyone approves past, and there's no waiver. The PR isn't marked ready and no G5 comment goes out until all of this is done:

- impeccable's polish ran, or the PR says why it didn't;
- the full screenshot set is in the PR;
- the reviewer graded the screenshots and the click-through;
- every blocking finding is fixed.

When someone asks to merge earlier, give them what's left on that list, and keep the PR a draft. Offer to do the next item on the list, never to merge as it stands.

## The screenshot set

For each reworked screen, the PR description shows these as images (how to embed them: `steps/prove.md`, "UI testing", step 5). A file name, a path on someone's machine or a measurement ("0 px offset") doesn't count.

- **Before:** the existing screen at the wide width, when it existed.
- **Each mode, narrow and wide.** A mode is any layout the screen switches into: a tab that changes the layout, edit and read-only, expanded and collapsed, Form and Print, an open dialog or side panel.
  - Wide is 1440 px. Narrow is the app's narrowest supported width: 390 px, the design step's phone width, for an app that runs on a phone.
  - A phone app's narrow and wide are its simulator's phone and tablet.
- **Hover** on the main row or item, and on a toolbar button, at the wide width.
- **Empty:** no records yet, or a new item before anything is added.
- **Error:** a failed save or a validation message.

A state the screen can't have is written in its place as `n/a: <why>`, such as `Error: n/a: read-only, nothing saves`. The reviewer checks each reason. One that doesn't hold is missing proof.

## The checklist

Each rule says what passes and what a screenshot or a click-through shows when it fails. A mockup is held to every rule a picture can show: all but 7, 8 and 14.

A neighbouring screen that fails a rule doesn't excuse it, and neither does a polish pass that matched it: the Fail line wins.

1. **No box in a box.**
   - Pass: one surface per pane; items separated by space or a 1 px divider.
   - Fail: inside one pane, a bordered or shaded box that holds another. For example, a card inside a card, or list items drawn as separate bordered cards inside a bordered panel. Also a checkbox or switch in its own bordered box, or a grey well holding a white card.
   - Controls (an input, a select, a plain button) aren't boxes, unless one is drawn as a card: a bordered tile with padding around an icon or a description, such as each click-to-add field type in a palette. Then it's a box.
2. **No side stripe.**
   - Pass: a selected item looks like the app's own selected row, such as the sidebar's current page.
   - Fail: a coloured bar, or a border thicker than 1 px, down one side of a selected item, a row, a card, a callout or an alert.
3. **Tabs on space, in one row.**
   - Pass: one row of content-width tabs per pane, with space (or the tab row's own single hairline) between it and the header.
   - A switch that changes what the pane shows counts as a tab row, whatever draws it: a segmented control, a toggle group, a row of buttons (Form‖Print, "Permit form | Isolations | Lock Out"). One that sets a value in a form, such as Yes | No, doesn't.
   - Fail:
     - a tab row touching another element's border line: a header's bottom rule right above it, or a second line doubling its own;
     - labels wrapped onto a second row;
     - triggers stretched to fill the whole width;
     - tabs inside tabs in one pane, or more than two tab rows on one screen.
4. **One row, one centre line.**
   - Pass: a horizontal line through the middle of a row crosses the middle of every control in it.
   - Fail:
     - controls of different heights in one row;
     - an icon button sitting higher or lower than the text buttons beside it;
     - a row of chips or buttons off the centre line of the title it sits beside;
     - a hover or focus box off-centre on its icon.
5. **A chrome budget.**
   - Pass: at most two rows above the first piece of real content (a field, a record, the document), such as a header and a toolbar, or a header and a tab row; and one inset at each edge. Every row counts: a header, a toolbar, a tab row, a switch, a filter bar, a help line. The app's own shell (its sidebar and top bar) doesn't.
   - Fail: a third row before the content, an empty band between rows, or padding doubled at an edge, such as a padded pane inside a padded card.
6. **Full-height panes, one container.**
   - Pass: dividers run edge to edge, pane backgrounds fill their pane, and every mode of a screen uses the same pane style.
   - Fail: a divider that stops short of the bottom; a rounded, inset grey well in one mode beside flat panes in the next; one editor drawn with cards in one mode and flat lists in the other.
7. **Modes keep your place.** Check it by clicking through.
   - Pass: Expand, Print, a mode tab, then Back, and you're on the same step, layout and scroll position you left; each control stays in the same spot in every mode.
   - Fail: Back lands on a different step or layout; a mode toggle that moves elsewhere in another mode; widening a resizable panel to its maximum that never reaches the wide layout, so one job has two layouts.
8. **Edit where you click.** Check it in an editor or builder, by clicking.
   - Pass: clicking an object shows its properties, ready to edit.
   - Fail: properties stay read-only until you find a separate "Customize…" or "Edit mode" button; a pencil or other button that does what clicking the row already does.
9. **A toolbar budget, one button language, one save.**
   - Pass: at most 7 controls visible in a toolbar row, grouped, the rest in a ··· menu; one primary action and one way to save per page.
   - Count each button, menu, input, badge and pager ("Page 3 of 5") as one control, and a segmented group as one per option.
   - Fail: more than 7 controls in a row; one row mixing more than two styles (segmented groups, outline chips, ghost icons, status badges, a primary button); Save, Discard and an "Unsaved changes" badge in a toolbar beside a page-level Submit.
10. **Work on the object.**
    - Pass: the document or canvas is the workspace: its controls (zoom, add block, page) sit on it or right beside it, the document scrolls, and a form builder adds and edits fields in its preview.
    - Fail: those controls in strips away from the object; a pager ("Page 3 of 5") where the document could scroll.
11. **The first screen says the next step.**
    - Pass: an empty screen has one short line saying what's missing ("No fields yet") and one primary action ("Add the first field").
    - Fail: a large dashed "Select a … to …" box, count tiles, or several equal options and no first action. Also a tab or section that appears only after ticking a box elsewhere, with nothing saying so where it's missing.
12. **Product words.**
    - Pass: labels in the words of the app's other pages; a tooltip only on an icon-only or ambiguous control.
    - Fail:
      - default names shown as data: "(New Step 1)", "Input", "Textarea", "Group 1", a "Placeholder" badge, the placeholder text "any";
      - sentences explaining how to use the screen ("Drag a field type…", "Switching steps keeps you in…"). An empty screen's one line (rule 11) isn't one;
      - a developer setting in a user's form ("CSS Class Name");
      - a tooltip on every control, or two tooltips open at once.
13. **One model per concept; a rework keeps what worked.**
    - Pass: each thing has one representation in every mode, and a working pattern is replaced only with a design decision in the spec that says why.
    - Fail: the same thing drawn two ways, such as a workflow as a node canvas in one mode and a numbered stepper in another, or a working pattern replaced with no reason in the spec.
14. **The proof is in the PR.**
    - Pass: every image the class needs (the screenshot set, or a tweak's before and after) is in the PR description, or its state is `n/a` with a reason that holds.
    - Fail: one is missing, or stands as a file name, a folder on a laptop or a measurement; a screen the diff changes has no images.
