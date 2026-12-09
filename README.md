# PyRevit_EasyBIM
PyRevit Tools created by Ruiming Liu

## e-transmit 2.1.25

Final host copies are saved as independent models at their package locations,
preserving worksets unless removal is selected. Native CAD/Revit repaths are
materialized into saved references; the final host is not marked transmitted and
opens normally. The former Simple copy and repath checkbox is removed. Reports
record the loaded version, installation paths and available Git commit so the
running installation can be identified.
See the [2.1.25 notes](Development%20Space/docs/e-transmit-2.1.25.md) for the
processing flow, recovery behavior and required desktop acceptance checks.

## e-transmit 2.1.4

Each host gets an independent package with one **Links** folder. The new **File
Structure Organization** dropdown offers categories (Revit, CAD, IFC, PDF, etc.),
original folders, or all files together. Same-name files use separate subfolders;
filenames stay unchanged and repeated source references share one delivered file.

Packages prepare in local temporary storage before checksum-verified delivery.
Final Revit verification is reported separately; long paths can still be rejected
by Revit. Saved ACC cache acquisition and **Load Unloaded Files** remain available.
See the [2.1.4 release notes](Development%20Space/docs/e-transmit-2.1.4.md) and
[desktop acceptance checklist](Development%20Space/docs/e-transmit-desktop-checklist.md).

## Temp Phase & View (Revit 2015-2027)

Temp Phase & View is a Python-only pyRevit workflow driven by one ribbon
button. Clicking it opens a window that carries every option:

- **Apply** — apply the phase selected in the list to the active view and
  record its original state in the EasyBIM session.
- **Restore** — undo the temporary phase and view settings for the active view
  immediately, without waiting for the file to close.
- **Restore All Views** — do the same for every view in the document, covering
  both tracked views and any other view left with Temporary View Properties
  enabled.
- **Cancel** — close the window without changing anything.

Both restore options run the same transaction close recovery uses, so the
results are identical; they only change *when* the cleanup happens. Once a
document has nothing left to restore, its close-recovery arming is dropped so
later closes skip the view scan entirely. As with close recovery, the restored
state is only in the open session until the model is saved or synchronized.

The window still opens on a view that cannot take a temporary phase — the
phase list and Apply are disabled, so the restore options stay reachable.

Apply turns Temporary View Properties on as the marker of a temporary phase, so
switching TVP off from the view control bar is treated as "done with this
view": that view alone goes back to its original phase, and other views keep
their temporary phases. Revit raises no event for the TVP toggle, so the
existing Idling delegate checks the tracked views about twice a second, and only
while a Temp Phase session exists. If the restore fails, a single warning points
to Temp Phase > Restore, and close, save and sync recovery still cover the view.

When a file close is requested, EasyBIM cancels the close, restores tracked
phases, and clears every tracked or discoverable Temporary View Property in one
transaction. Close-Stop is armed per document only after the button applies a
temporary phase, so files where the button has not been used close normally.

Once everything is restored, EasyBIM posts the close again and lets it through,
so the file closes with no extra EasyBIM prompt. No Save or Sync step is needed:
Save, Save As and Sync restore temporary phases on their own (below), so no
saved copy or central model can still hold one. Revit's own "save changes?"
prompt may appear because the restore changed the open model; any save chosen
there writes the original phases.

If Revit will not post the Close, or the close happens during shutdown or in an
unsupported/non-cancellable context, the restored document stays open. The
Python `doc-closing` and `doc-closed` hooks, together with a single `Idling`
delegate installed at startup (`lib/easybim/idling.py`), coordinate the
per-document trigger/state and prevent duplicate close reposts.
Using Temp Phase in one file does not arm close recovery for other open files.

Synchronize with Central, Save and Save As are guarded the same way, so
temporary phases never reach the central model or a saved file, even if the
file is later closed without another sync or save. When an armed file is
synchronized or saved, EasyBIM runs the same restore transaction on
`DocumentSynchronizingWithCentral`, `DocumentSaving` or `DocumentSavingAs`, so
the operation the user started carries the original phases; a short notice
confirms what was restored, and the button can re-apply a temporary phase
afterwards. If Revit refuses the restore at that moment, the sync or save is
cancelled, the restore runs on the next idle tick, and the user is asked to do
it again. One Revit does not let EasyBIM cancel is still followed by the
restore, with a prompt to sync or save again so the written copy is corrected.

Normal users only need to update EasyBIM from GitHub and reload pyRevit. No DLL
staging, build step, or cache clearing is required. The standalone C# fallback
add-in and its source have been removed from the repository; the Python command
and hooks are the only Temp Phase implementation.

Clash Detection Mode is the one command that runs in a persistent pyRevit
engine, because it owns live Revit event handlers that must outlive the click
that created them. A persistent engine keeps its loaded modules across a
pyRevit reload, so the command drops its own modules on each launch when no
detection session is running - that is what lets an update take effect on the
next click instead of only after a Revit restart. Its main window shows a
`Build <timestamp>` stamp read from the files on disk: if that does not move
after an update, Revit is still loading the old files from somewhere else.

Diagnostics are emitted only through pyRevit's standard debug logging (enable
pyRevit debug mode to see markers such as `DocClosingCancelSucceeded` or
`TempPhaseRestoreCommitted`). The legacy per-event file log at
`%APPDATA%\EasyBIM\Temp Phase\logs\events.log` is no longer written; the
folder can be deleted on machines where it exists.

## Tag Align (Misc Tools)

Tag Align copies one tag's placement onto other elements. Pick a reference tag,
then either align the tags that already exist or tag and align in one pass.

- **Select One Reference Tag** asks whether the tag can be aligned to any
  orientation. Answer yes and the offset rotates with the element, so a tag two
  feet above a horizontal pipe sits two feet off the side of a vertical one.
  Answer no and only elements at that same orientation are touched; the rest are
  named in the report so you know to add a second reference for them.
- **Select Multiple Reference Tags** matches per element type and orientation -
  one reference for horizontal walls, another for vertical, and so on.

All reference tags must share one tag family type and one element category, and
a different category is never matched. Three scopes are offered, widest first:

1. **All the families in the same category** (the default)
2. **Apply to different types, but only paired family**
3. **Exact same family and type match only**

The closest reference always wins, whatever the scope: one measured on the
element's own type beats one on a sibling type, which beats one from another
family in the category. A wider setting therefore only ever adds a fallback - it
never steals a target from a reference that matches it more precisely.

Anything that would put two different tags in the same place is reported as a
conflict, with a window to pick the winner per group, before a single tag moves.
That window also offers to narrow the scope one step, which is usually the
quickest way out: a set that is ambiguous across a whole category is often
perfectly well defined per family.

Elements are picked either one at a time - each click is processed immediately
and Esc ends the loop - or as a batch, where a small bar offers Filter, Select,
Deselect and Process while Revit's normal window and crossing selection does the
picking. A batch is one transaction, so one undo puts it all back.

The offset is measured from the element rather than from the sheet, so it
survives rotation, and it is stored with its source view scale, so a reference
measured at 1:100 reproduces the same printed distance at 1:50. Room, area and
space tags are not supported yet and are rejected when picked as a reference.

### Saving and reusing settings

**Save Settings** keeps the reference tags and every option under a name;
**Load Previous Settings** brings them back. A preset records its references by
*name* — category, family, type — never by ElementId, so it can be loaded into a
different project. Anything the target model does not have is named in the load
report rather than silently dropped; renaming a family or type in the model
breaks that reference in an old preset, by design.

There are three places to save, answering three different questions:

| Save to | Survives reopen | Other models | Your team |
|---|---|---|---|
| **This computer** — `%APPDATA%\pyRevit\pyRevit_EasyBIM_TagAlign_presets.json` | yes | yes | no |
| **This model** — stored inside the `.rvt` | yes | no | yes, after Sync to Central |
| **Shared folder** — a network drive or an ACC Desktop Connector folder | yes | yes | yes, immediately |

**For ACC cloud models**, saving into the model is the mechanism that reaches a
team: the settings travel with the model and land in central on the next
synchronise, so anyone who opens that cloud model has them. No Revit API writes
files into ACC Docs, so the alternative is a shared folder on an ACC Desktop
Connector path, which Revit treats as an ordinary local path.

A **Last used** preset is written automatically every time you run an align, so
Load has something in it even if you never press Save. If a loaded preset names
a tag family this model has not got, `Align` still works — tags are matched to a
reference by tag family name — while `Align & Tag` is greyed with the reason,
because nothing can create a tag from a type that is not there.

## Circuiting (Misc Tools)

A dropdown for batch work on electrical circuits.

### Update Circuit Rating

Circuit ratings are already carried by the equipment sitting on the circuit —
typically a downstream panelboard, whose own rating is what the feeder has to
be. This command reads that value off the elements and writes it onto the
circuits.

1. Pick the **current parameter on circuited elements**. Only populated
   parameters defined with Revit's Current spec are listed, labelled with where
   they were found (`Instance`, `Type`, or both — the instance value wins, the
   type value fills a gap).
2. Tick the **target circuit parameters**. Only writable Current parameters
   found on circuits are offered, so a shared current parameter works as well
   as the native ones; **Rating** (the trip rating) and **Frame** are ticked by
   default when available.
3. Review the list and press **Update**. All rows start checked; **All** and
   **None** toggle the lot, and **Cancel** writes nothing.

Per circuit, the **highest** value found across its elements wins — a tie goes
to an Electrical Equipment element, so a panel and a receptacle both reading
20 A credit the panel. The `From Element` column names the element the value
came from, and `Existing` shows what the ticked targets hold right now. Values
that differ from `New Value` are red, and a row that would change nothing is
marked `no change`.

Elements without the parameter are simply ignored: a circuit is still listed
and still updated as long as *one* of its elements carries a value. A circuit
where none of them does cannot be updated, so it is not listed at all — the
count under the list says how many were skipped for that reason. Values are
written raw, with no rounding to standard breaker sizes, and the whole run is
one undo step.

#### The zero-amp report

Every run ends with a table of the circuits that are **still at zero amp** —
panel name, circuit number, circuit name. It is read back from the model after
the write, so it reflects what is actually there, and it covers *every* circuit
in the project, not just the ones the run touched: the circuits that were
skipped for want of a value, the ones you unticked, and any target parameter
that ended up blank all show up here. A circuit is listed if *any* of the
parameters you ticked reads zero or nothing. That makes the report the list of
what is left to do — when it is empty it says so.

### Circuit Schedule

Revit's System Browser shows every system in the model at once and cannot be
searched. This is the same idea narrowed to electricity: a docked panel holding
the whole distribution chain as one tree, with a search box.

The **service board sits at the root** — whatever no circuit feeds. Under it are
its circuits; under each circuit are the things that circuit feeds. A downstream
panel is not a leaf: it opens up into its own circuits, so a receptacle six
levels down is reached the way power actually reaches it, board by board.

Three kinds of row, and they are meant to look different:

| | | |
| --- | --- | --- |
| ▣ | **Board** | Bold. Its second line names its feeder — `fed from DP-2 / 9` — so every board says where it comes from. The root says `utility service`. |
| ▼ | **Circuit** | Its number sits in its own column so the numbers line up down the panel. The second line is the electrical reading: `225 A · 3P · 208 V · 30 kVA`. |
| ▪ | **Load** | Small and grey, always a leaf. Second line is the category and level. |

That split is the upstream/downstream story. **A board tells you where it comes
from; a circuit tells you where it goes.** Within any circuit, a child that is
itself a distribution board is bold and opens; a receptacle is small, grey and
does not — so a feeder to a sub-board never reads like a branch circuit. Colour
runs from dark at the service to pale far downstream, on the row glyph and its
left rule only, so it survives both Revit themes.

Selecting a row fills the **path line** at the top of the panel:
`MSB ▸ 3 ▸ DP-2 ▸ 9 ▸ LP-2 ▸ 12 ▸ Recept East`. That is what keeps "upstream"
legible after a search drops you six levels down with every parent scrolled off
the top.

**Double-click** a row — or select it and press **Show** — to select and zoom to
it in the active view. A circuit frames everything on it at once. **Refresh**
re-reads the model; your expanded rows and your search survive it. Nothing here
ever writes to the model.

#### Searching

Type a circuit number, a panel name, a load name or an element id. The tree
prunes to the branches that answer, keeping every parent so the chain back to
the service stays on screen, and opens them for you.

Circuit numbers are matched **as whole numbers, not as text**: `12` finds
circuit `12` and circuit `12,14,16`, and does **not** find `112`. In a project
with three-digit circuits a substring match makes number search useless, so it
is the one field that is not matched by substring. `LP-1/12` and `LP-1 12` both
work. Everything else — panel names, load names, categories — is plain
case-insensitive substring. **Esc** clears the box; **Enter** jumps to and shows
the first match.

#### What the model can throw at it

- A **spare or space** — a circuit with nothing on it — is listed and marked
  `spare`, the way it would be on a panel schedule.
- A circuit with **no panel assigned** cannot hang anywhere, so it goes in an
  `Unassigned circuits` group at the bottom rather than being dropped.
- A **board fed by two circuits** is drawn in full under the first and appears
  under the second in italics as `already shown under …`. Both feeders show it;
  the subtree is only drawn once.
- A **circular feed** — a board somehow upstream of itself — stops there in
  orange rather than recursing. It is a modelling error and the panel says so.

#### One restart, once

The panel docks the way Revit's own browsers do, and Revit only accepts a new
dockable panel while it is starting up. So the first time after installing or
updating the extension, **restart Revit** — a pyRevit reload is not enough. Until
you do, Circuit Schedule opens as a floating window pinned to the right instead,
which works the same but does not dock.

## Families Transfer (Family)

Collect loadable families from wherever they happen to be, then push them into
the other project files you have open — or write them out as `.rfa`.

The first page gathers the sources. Three cards, all the same shape — header,
`X selected, Y unchecked.`, Select All / Select None, a search box, and a list
of checkboxes. Dragging the window resizes the three lists; the headers and
buttons never move.

- **Selection from Recent Project** — whatever you had selected in the model
  when you launched, plus anything added since. **Load More from Recent
  Project** opens the full browser for the active project, grouped by
  category. That browser carries **Select in the model**, which drops you back
  into Revit to pick more and returns with them ticked.
- **Add Opened .rfa Files** — any family file already open in this session.
  These need no extraction at all; the open document *is* the family.
- **Selection from Revit Links** — families pulled out of a loaded Revit link.

Then choose the open project files to load into, and finish with **Export**,
**Transfer**, or **Transfer & Close All .rfa**. Long runs show a progress bar
and can be cancelled; anything already loaded stays loaded.

Every browser page carries **Hide Un-checked**, which collapses the list down
to what you have ticked — useful once a few hundred rows are on screen. It
filters the view only; nothing is deselected by turning it on.

### When a family is already in the target

You are asked, the same as loading a family by hand. A **Family Already
Exists** window offers to overwrite the existing version, overwrite it and its
parameter values, or cancel — with a **"Do this for all loading families"**
checkbox. Tick it and the rest of the transfer follows that answer without
asking again. Declining skips that family and the run carries on; the summary
lists it under Skipped rather than Failed. Overwriting keeps every placed
instance in the model and gives them the new definition.

Cancel deliberately ignores the checkbox: it means "not this one", so the next
family that clashes asks again.

You are only asked when Revit itself would be — when the family is already
there *and* actually different. A family identical to the one in the target
loads silently.

The window is built from the same widget Revit uses, so it looks like the
prompt an interactive load shows, but the checkbox is ours. Revit's own version
of it does not survive a transfer that loads one family at a time, which is why
this tool asks the question itself. Where the prompt cannot be shown at all,
the transfer overwrites without asking and reports what it replaced.

The one exception is a family arriving from a Revit link when that link refused
to hand over a family document. That path copies the element rather than loading
a family, and Revit's copy API has no overwrite at all — its only choices are
"use what the destination already has" or "cancel the paste". Those rows are
skipped, with the message naming the two routes that do work: open the linked
file as a target, or use **Load More from Recent Project**.

**Export** checks the folder once before it starts. If any of the files it is
about to write are already there, it says how many and lets you replace them or
pick a different folder.

### What can and cannot be picked in the model

**Select in the model** takes anything with a loadable family behind it:
model families, generic annotations, and tags — including room, area and space
tags, keynote tags and material tags.

It will not take **text notes, dimensions, spot dimensions, detail lines or
matchlines**, because those are system families with no family to load.
A matchline in particular is not a family at all: Revit gives it a category
and four sketch parameters, but no `Family`, no type, and no `.rfa`. To move
its appearance between projects use **Transfer Project Standards** (Object
Styles and line patterns), not this tool.

Section heads, callout heads, elevation marks, grid heads, level heads and
view reference tags *are* real loadable families, and they already appear in
the **Load More from Recent Project** browser. You just cannot reach them by
clicking, because the thing you click is the system element that references
them.

### Families from a Revit link

**The linked `.rvt` is never opened.** A loaded link is already a readable
document in memory, so the families are read straight out of it.

**Load More from Revit Links** opens a page listing the links; tick the ones
you want and press Next to browse their families. What you add there comes
back to the third card on page 1, where you can untick individual families
without going back in.

Each link is probed once, before the browser opens, so a link that will not
give up its families says so in one sentence instead of one failure line per
family. Getting a family *out* of a read-only document is the part Revit does
not guarantee, so there are three routes and the tool takes the first that
works:

1. If the linked file also happens to be **open in this session**, it is read
   from that document — no read-only question arises.
2. Otherwise the link itself is asked for the family. This is the normal path,
   and it behaves exactly like a project family: existing families in the
   target are overwritten.
3. If the link refuses, the family is **copied** into each target instead.
   A copy cannot overwrite: where the target already has a family of that
   name, that row is skipped and says so, because Revit would otherwise
   resolve the clash in favour of the target and report a success that changed
   nothing. **Export** has no third route — writing an `.rfa` needs a family
   document, which is the thing the link refused — so it reports the refusal.

Two instances of one link are one row, not two. Unloaded links are listed but
greyed, so a missing link looks missing rather than absent. Links nested
inside a link are not reachable through the API and are not listed.

## Families Downgrade (Family, Revit 2021+)

Rebuild loadable families for an older Revit. A family saved by a newer
release cannot be opened by an older one, and there is no "save as older
version" anywhere in Revit or its API - so this tool does not convert the
file. It **rebuilds** the family from its geometry and data, and it says so
on its first page.

One button, one job: pick families, pick the Revit version you need, pick a
folder, get `.rfa` files of that version.

1. **Downgrade families to another Revit version** - the normal way in, and
   the default. Pick families exactly as in Families Transfer (this project,
   opened `.rfa` files, Revit links), choose the target release from the list
   of Revits installed on this machine, choose an output folder. That Revit is
   opened in the background through the pyRevit command line tool, rebuilds
   the families, and closes again; the packaging that makes it possible
   happens in a temporary folder you never see, and is deleted afterwards.
   Pick the target release **as high as the receiving project allows** - every
   step further down remaps more. Releases older than 2021 are listed but
   cannot be chosen, and the page says why. Choosing the version you are
   already running rebuilds in place and starts no second Revit.

The other two modes are the same work split in half, for when the older Revit
is on a different computer:

2. **Write downgrade packages only** - in the newer Revit. One sub-folder per
   family is written, named `<Family>.downgrade`, holding `manifest.json` and
   the family's solids as SAT files. Existing packages of the same name are
   replaced after one warning. Copy the folder to the other machine.
3. **Rebuild families from downgrade packages** - in the older Revit (or in
   the same one, to see what a round trip keeps). Point it at the folder,
   tick the packages, choose an output folder, and every package becomes a
   native `.rfa` of *that* Revit. No project needs to be open for this half.
   The folder can be the one the export was written into or the folder above
   it, and a folder that holds no packages says so rather than showing an
   empty list. A family that loses a stage on the way is still written: the
   loss is a line in the report, never a missing file. Only a missing family
   template, a template that will not open, or the save itself leaves a
   family unwritten, and the report says which.

Every mode ends with a summary and writes `families_downgrade_report.txt` next
to the outputs, listing per family everything that was not carried.

### What survives, and what does not

Carried: category and family settings, every family parameter (data type,
group, instance/type, shared GUID, formula), every named type and its values,
exact solid geometry (cylinders stay round), materials by name or by the
family parameter that drove them, subcategories with line colour and
weights, detail-level and plan visibility, **Visible** associations, MEP
connectors (system, shape, size, direction, primary and linked pairs,
parameter associations), symbolic and model lines, named reference planes.

Not carried, and always listed in the report: parametric geometry - the
rebuilt solids are static, so a type's dimensions no longer reshape them -
dimensions, labels and text, nested families (flattened into geometry), voids
as separate forms (their cuts are already in the exported solids), the wall
opening of a hosted family (a door rebuilt on a door template keeps the
template's opening), type catalogs, images, reporting parameters (rebuilt as
plain ones), and 2D families - annotations, tags, detail items, profiles,
title blocks - which are skipped with a reason, as are adaptive, mass and
in-place families.

### The options that matter

**One family per type.** Off, one package per family: the solids come from
the family's current type and every type keeps its parameter values. On, one
package per type, each with that type's exact geometry and connector
positions - the right choice for MEP fittings whose sizes differ per type.

**Nothing about family templates, normally.** A rebuild has to start from an
`.rft`: `NewFamilyDocument` is the only API that creates a family document and
the template is not optional, and the alternatives both need a family that
already exists in the target release - the one thing a downgrade does not
have. The target Revit's own templates are found for you, from its configured
folder first and then from the standard install location
(`%PROGRAMDATA%\Autodesk\RVT <year>\Family Templates`), because a Revit
opened in the background does not always carry the File Locations setting even
when the templates are sitting on disk. Only a machine that genuinely has none
asks you for one, and it says which folders it looked in.

**Nothing about file formats.** The solids travel between the two Revits as
SAT, and if a group of solids comes out of SAT empty the same solids are sent
again inside an AutoCAD 2007 file automatically, per group, with a line in the
report. That used to be a choice on the page; it never was one the user could
answer in advance, and on a page whose button said *Export* it read as though
SAT or DWG were what you were going to get.

### How the rebuild bridges the versions

The parameter API changed shape between 2021 and 2026 (`ParameterType` and
`BuiltInParameterGroup` gave way to `ForgeTypeId`); the package records the
ForgeTypeId string, which Revit 2021 already understands for every measurable
type, and the rebuild picks the right `AddParameter` overload by asking the
running Revit what it has. Categories that only exist from 2022 (Plumbing
Equipment, Medical Equipment, Mechanical Control Devices, ...) land in the
category people used before, and the report names the swap. Templates come
from Revit's own template folder, hosting first (a face-based fixture is
built on `Generic Model face based` and given its category), and if that
folder is empty the run asks once for an `.rft`.

Geometry is imported origin-to-origin and checked against the exported
extents: a wrong unit header is re-read in feet, an offset is corrected, and
every body becomes a native solid - or, if one refuses, the group stays an
imported instance and the report says so. Connectors are placed on the face
that carries their exported origin; the API puts a connector at the centre of
its face, so a connector that shared a big face with others reports how far
it landed from where it was.

## Sheet Align (Sheet)

Sheet Align straightens a set of sheets by shifting everything each one owns as
a single block - title block, viewports, text, detail lines, images, schedules
and revision clouds all move together, keeping their positions relative to each
other.

Tick the sheets to fix, then pick one of two datums:

- **By Sheet Origin** moves each sheet's title block onto that sheet's own zero
  point. No reference sheet is involved. Every sheet ends up on the same
  footing, whatever state it started in.
- **By Title Block Origin** moves each sheet's title block to where the
  reference sheet's title block sits, so the whole set matches one good sheet.

Only the title block can serve as the landmark, because the sheet origin is the
same point on every sheet - comparing one sheet's origin to another's always
gives zero, and nothing would move. That is why the first option is a
normalisation rather than a match.

Model geometry is never touched. A sheet's contents are read through an
ownership test, not just "what is visible on the sheet", because a view-scoped
collector also hands back the walls and grids seen through the placed
viewports; moving one of those would translate real model geometry by a
paper-space vector.

Pinned elements are unpinned to move and pinned again afterwards. A pin that
will not go back is reported in the summary and the run carries on - it is
never silently skipped, and it never discards work that already succeeded. A
sheet with no title block is reported and skipped rather than aborting the run.

The whole run is one undo step.

## Linked Sheets Transfer (Sheet, Revit 2024+)

Linked Sheets Transfer reuses a Revit link's sheets. Pick a loaded link, tick its
sheets, and each one is recreated here: same title block in the same place on
the page, and one new plan view per viewport, cropped and scaled exactly like
the linked view and showing that link **By Linked View**.

The point is the alignment. Every viewport is positioned by **model
coordinates**, not by copying its position on the page, so a grid intersection
lands on exactly the spot on the title block that it occupies on the linked
sheet. Print the new sheet over the linked one and they overlay. That holds
whether the link is rotated, placed by shared coordinates a long way from the
origin, or drawn at a different scale from your view.

Every placement is checked at a **second** point, out at the corner of the
crop, and the report gives the miss in millimetres on the printed sheet. One
matching point only proves the translation; if that second figure is not
essentially zero, the view did not reproduce the linked scale or rotation, and
the row says so rather than leaving you to find it on a plot.

### Levels

A level that is copied and monitored from the link is used automatically -
that is a decision somebody already made, so the tool does not second-guess
it. Anything unmonitored is guessed by name, then by elevation, and the
**Matched by** column always says which. Pick a different level from the
dropdown at any point; a manual choice wins.

A level left **Unmapped** is not a blocker. Its views are skipped and counted,
and the rest of the sheet is still built.

### What is copied, and what is not

The tool always creates the sheet, creates each plan on its mapped level,
matches scale, crop, rotation and detail level, sets the link to By Linked
View, and aligns the viewports. Four options are ticked to start with - the
title block, its parameters, the viewport type and the view title position -
and the rest are yours to turn on:

| Off by default | What it does |
|---|---|
| Copy sheet parameters | The writable sheet parameters other than number and name |
| Copy sheet detailing | Text, detail lines, symbols, filled regions and images sitting on the linked sheet |
| Copy revision clouds | Off because a cloud adds its revision to the new sheet, and your revisions are not the link's |
| Apply the host view template of the same name | |
| Match scope box by name | A scope box cannot cross documents, so only the name is matched |
| Copy the linked view's annotations | See the warning below |
| Hide the other RVT links in the new views | They otherwise draw By Host View, which the linked sheet never showed |

**Copying the linked view's annotations draws them twice.** With the link set
to By Linked View, the linked view's own text, detail lines and filled regions
already come through the link. Copying them puts a second, editable set on
top. Turn it on only if you intend to switch that link off in the new views.
Sheet content is the opposite case: a sheet is not part of the linked model,
so nothing on it can arrive through the link and copying is the only way.

Tags and dimensions are never copied - they reference elements that do not
exist in your model. Legends and schedules cannot cross documents at all, and
a copied schedule would report your model's data rather than the link's, so
both are listed as skipped. This version reproduces **plan views only**;
sections, elevations, 3D views and drafting views are named on their sheet and
skipped.

### Before anything is written

A confirmation window shows the complete dry run - every sheet, every view,
the level mapping, everything skipped with its reason - and separately, every
change the run will make to *your* model, such as a title block family or a
viewport type copied in from the link. A name that already exists here always
keeps your definition; nothing in your model is redefined by the copy.

Sheet numbers that clash, either with a sheet you already have or with another
row in the batch, turn red and block the run. The prefix and suffix boxes are
usually the quickest way past that, or edit the **New number** column directly.

The whole run is one Ctrl+Z. Each sheet is written inside its own group, so
one sheet that fails is rolled back on its own and named in the report while
the rest still land.

## Load Parameters (Parameters, Revit 2023+)

Load Parameters puts shared parameters where they need to be: **into families**,
**into the project**, or both from one selection. The window stays open after a
load, so doing both is one extra click.

The left half is a table of shared parameters. It starts with every shared
parameter already in the model, and **Add from Shared Parameter File…** brings in
more from a `.txt`, grouped exactly as the file groups them. Two columns are
yours to set — **Group** (where the parameter lands in Family Types or in Project
Parameters) and **Type / Instance** — and both are pre-filled from what the
project already says, so the common case needs no editing at all.

Editing several rows at once works two ways: shift-select a range and use the
bar under the table, or change one selected row's dropdown and it spreads to the
rest of the selection. Ticking a row that is *not* part of the selection stays a
single-row action, so the spread never surprises you.

The right half is the targets, on two tabs:

- **Families** — everything loadable in this model, family files scanned from a
  folder, or both. Checking a family also ticks its category on the other tab;
  unticking a category stays unticked.
- **Project categories** — every category that accepts a bound parameter.

Then **Load to Families** or **Load to Project**. Nothing is written until a
confirmation window has shown you the complete dry run: every family and
parameter pair, what will be added, what will be updated, and what is skipped
with the reason.

Only shared parameters can be loaded. The GUID is what makes the parameter in the
family the *same* parameter the project knows; a non-shared one would be
recreated by name and would silently fail to line up. If a `.txt` you pick names
a parameter this model already has under a different GUID, it is refused rather
than added — two identically-named shared parameters make schedules and filters
pick whichever they like.

### Where things end up, and what can be undone

| Target | Written to | Undo |
|---|---|---|
| **A family in this model** | edited and reloaded into the project | one Ctrl+Z for the whole batch |
| **A family file in a folder** | its own `.rfa` on disk — never loaded into this project | none; a saved file has no undo |
| **Project categories** | the project's parameter bindings | one Ctrl+Z |

Because those are not the same promise, a cancelled run reports them separately:
project families roll back to nothing, and every `.rfa` already written is named
in the report. The project pass always runs first, so cancelling early costs
nothing.

**Family files saved in an older Revit are upgraded when they are written**, and
cannot be opened in that release again. The confirmation says how many, and you
have to tick the acknowledgement before the run starts. There is also an option
to mirror the folder into a different output folder instead of overwriting.

A family that already carries the parameter is skipped by default. Switch to
**Update its group and Type/Instance** and a second run fixes the group or the
instance/type flag in place instead — usually the reason you are running it
again.

Families nested inside another family are not updated; only the families in the
list are.


## My Ribbon (General)

My Ribbon puts buttons from **other pyRevit extensions, Revit's own tabs, other
add-ins and Dynamo** on panels of your own. Pick an extension or a tab
from the **Extension & Tab List** — everything already on this computer — or
choose `.dyn` files; tick the buttons you want; say where they go — any panel on
the EasyBIM tab, a new panel there, a tab of your own, or a panel on another
tab. Press **Apply** and they are there. No reload is needed to re-arrange; only
a new Dynamo needs one, and My Ribbon offers it.

Installing an extension is pyRevit's job, not this window's: add it in
**pyRevit ▸ Extensions**, which has both the catalogue of community extensions
and its own "add from a git link", and it appears in the Extension & Tab List
here. That keeps one installer on the machine instead of two that can disagree.

Two things make it safe to lean on:

- **A source is an ordinary installed pyRevit extension** (under
  `%APPDATA%\pyRevit\Extensions`, the folder pyRevit always scans). That is why
  **pyRevit ▸ Update** keeps it up to date, and Reload rebuilds it. My Ribbon
  runs no updater of its own — and neither does EasyBIM Auto Update, which
  updates only EasyBIM itself, so pyRevit ▸ Update is what refreshes the
  extensions you bring in here. Its original tab can stay hidden ("Hide its own
  tab"); its startup script and hooks keep working.
- **A placed button is the extension's own live button**, added to your panel —
  the same trick that puts EasyBIM's Slope and Flip Multiple on Revit's Modify
  tab. It runs the same command, greys out in the same situations, and shows the
  same icon and tooltip. Nothing is copied to disk. (Because it is the same
  object, a placed button keeps its own title; renaming copies is not in this
  version.) The same goes for buttons of Revit's own tabs and other add-ins.

The window has your **Sources** on the left and your **buttons** on the right as
a tree of tab › panel. Every session, on the first idle moment after pyRevit has
finished loading, My Ribbon rebuilds your panels and tabs from its settings; the
pyRevit tab is never hidden and is never a destination, so there is always a way
back. **Export…** writes the whole setup to a JSON file; **Import…** previews a
Merge or a Replace, **downloads and installs whatever the other computer had
that this one lacks**, and stages the result for Apply. That is the one place My
Ribbon still installs an extension itself, because an imported setup is
worthless without the tools it names. No credential is ever written to that
file: a private repository asks for a token that lives only for that download.

Things it tells you rather than guesses: a repository with no pyRevit tools is
deleted again with a message; a button whose extension is disabled, removed, or
too new for this Revit is marked missing on its row; a repository already
installed here is reused instead of downloaded twice; a download you cancel
leaves nothing behind.

### Tabs, Revit's own buttons, Dynamo

**Show/Hide tabs...** (on the My buttons side) lists every ribbon tab with a
tick. EasyBIM stays on (this button lives there, so there is always a way back)
and so does Modify, Revit's editing tab; everything else - other add-ins,
Revit's own tabs, even the pyRevit tab (with a note: its Reload and Update live
there) - can be hidden. Confirm stages, **Apply** makes it real and closes the
window.

On the Sources side, **Remove** forgets a source and its placed buttons and
leaves every file alone - the one exception is a Dynamo button, which is nothing
but the bundle My Ribbon wrote, so that bundle goes too. It happens on Apply.
Uninstalling an extension itself belongs to pyRevit's own **Extensions** window,
which is also where extensions are installed.

The **Extension & Tab List** also lists **Revit's own tabs and other add-ins'
tabs**.
Their buttons can be placed exactly like pyRevit's (it is the same live button
object); galleries and drop-down lists that only work on their own panel are
greyed with the reason. They can only ever be Removed.

**Add Dynamo...** makes a button out of a `.dyn` file. The button runs
the graph from where the file is, so later edits count the next time you click
(Ctrl+click opens it in Dynamo instead); its icon is Revit's own Dynamo icon
unless you pick a PNG; the title is yours. My Ribbon keeps a copy of the graph
in its own folder as a fallback and refreshes it on Apply, so a moved or deleted
file still runs its last version - the row says so, and **Locate graph...**
points it at the file again. A new graph needs one pyRevit reload, which Apply
offers. Custom nodes (`.dyf`) and Python-node scripts (`.py`) are refused with a
plain message; the window tells you whether the graph is Dynamo 1.x or 2.x,
which Python engines its nodes use and which packages it depends on.

Two things are read off the graph and acted on, because they are the difference
between a button that runs and one that silently does nothing:

- **Run mode.** pyRevit opens a graph saved in **Manual** run mode and then
  never runs it — the click is silent, with no window and no error. (Dynamo also
  re-saves a graph as manual after a crash, so this happens without anyone
  choosing it.) Such a graph runs from My Ribbon's copy instead, with that one
  value set to Automatic; your own file is never written. The cost is that edits
  to a manual graph count from the next **Apply** rather than the next click,
  and the picker, the source row and the tooltip all say so. A graph already set
  to Automatic keeps running from where it lives.
- **Python engine.** A graph with **CPython3** or **PythonNet3** nodes gets a
  clean Dynamo model for each run (pyRevit's `clean` engine option), which is
  where that evaluator otherwise falls over next to pyRevit's own Python. An
  **IronPython2** graph skips that — it is about three times slower to start —
  and its tooltip reminds you that Dynamo 2.7 and newer need the
  `DynamoIronPython2.7` package for those nodes.

### Several Revit sessions at once

**Apply reads the settings file again before it saves.** If another Revit
session saved since this window opened, only this window's own changes are
replayed onto that file: what the other session added stays, what it removed
stays removed, and anything that could not be kept is listed as a conflict. An
outdated window never writes over what it never saw.

Every open session watches the file while Revit is idle and re-places buttons
and re-hides tabs as soon as it changes, with no reload. A new Dynamo button or
a newly installed extension still needs a pyRevit reload in that session, and
it says so once rather than reloading a Revit someone is working in.

One graph is one source and one bundle. A duplicate left by an older session is
folded in on the next Apply, and a bundle folder no source claims is removed.

An import's results window lists only what changed - extensions, buttons,
tabs, panels and settings on their own tabs, buttons by name.

### Stacks, separators and the slide-out

Panels of your own can use the ribbon's whole layout language, not just a
row of large buttons. Select a button and press **Stack with next** to put
it and the one below into a row of **small buttons** - press it again for
three, the most a stack holds; **Unstack** dissolves the row and the buttons
return to full size. A stacked button is a small copy that runs the same
command and greys out in the same situations - the original button is never
touched, so nothing shrinks on its home tab. **Add separator** draws a
vertical line you can move like any row, and **Add slide-out** folds
everything below it into the drop-down that opens under the panel (one fold
per panel). Up and Down move a stack as one block; dragging a button out of
its panel takes it out of its stack. Whole drop-downs stay full size - they
need their full-height arrow. Re-arranging still needs no reload, the layout
travels with **Export…**/**Import…**, and an older EasyBIM reading the same
settings file simply shows the buttons flat.

## Family Types (Family)

What Revit's type catalogue puts in a `.txt` file, shown as a table you can
actually read: one row per family type, one column per parameter, every value
editable in place. Add, rename and delete types; export the table to Excel and
import it back.

It runs two ways. In the **family editor** the open `.rfa` *is* the family, so
edits go straight into it and you save the file as usual. In a **project** you
pick a loaded family from a category-grouped list, the tool opens it behind the
window, and **Apply Changes** writes the edits and reloads the family — asking
the same *Family Already Exists* question a manual load asks, with the same
overwrite / overwrite-parameter-values / cancel choice and the same **"Do this
for all loading families"** tick. A family you already had open in the editor is
never closed behind your back.

Nothing reaches the family until **Apply Changes**. Until then every edit is
staged: changed cells go red, types marked for deletion grey out, and the status
line counts what is waiting. **Cancel** asks before dropping staged work, and
**Reload From Family** re-reads the family and discards it deliberately.

### Instance parameters are in the table

They belong there. A family type stores a value for *every* family parameter,
instance ones included — that per-type value is the default a new instance is
placed with, and it can differ from type to type, which is exactly what Revit's
own Family Types dialog means by "(default)". The column headers carry the same
marker, in the grid and in the export.

### What can and cannot be edited

Lengths, numbers, text and materials are editable, and **yes/no parameters are
checkboxes**. A material is matched by name within the family — materials are
unique by name there, so a name in a cell resolves to exactly one, and a name
the family does not have is reported rather than silently skipped.

Only three things grey a cell out, and the tooltip says which: formula-driven
(the formula is in the tooltip), reporting (Revit drives it from geometry), or
an element reference other than a material — a family type or image reference
has no name lookup a text cell could resolve. Everything else is offered for
editing; if Revit still refuses a particular write, it is reported as a line in
the Apply summary rather than pre-emptively locked.

### Editing many cells at once

Drag or shift-select cells down a column, then edit one of them — every selected
cell in that column takes the value. The same goes for ticking a checkbox. **Fill
Down** does it from a button instead: it copies the topmost selected cell's value
to the rest of the selection.

Row headers down the left select a whole row, which is what the New / Duplicate /
Delete Type buttons work from.

A band above the column headers marks where the type parameters end and the
instance parameters begin.

Two things Revit itself will not do: a family can never be left with no types at
all, so the last surviving type refuses to be deleted; and there is no way to
unset a family parameter, so clearing a cell is reported as skipped instead of
being written as a zero.

A family with no named types keeps its values on its current type, which has no
name. That shows as a single `(default)` row — values editable, rename and
delete off.

### The Excel round trip

**Export to Excel** writes the table as it currently looks, staged edits
included. Each parameter's header cell carries two lines: the parameter name,
then its **ElementId**. That id is what an import matches on, and it is on the
visible sheet rather than buried in metadata so you can see what matched.
Instance-parameter headers are blue, read-only headers red with their cells
locked and greyed, and the sheet is protected so only the editable cells accept
typing.

**Import from Excel** opens a **Specify Types** window, the same question a type
catalogue asks when a family is loaded. Every type in the file is listed with
what the file would do to it — **New**, **Changed**, **Unchanged** — and you
tick the ones to take. A **Delete family types that are not in the file**
checkbox, off by default, handles the other direction. What you tick is *staged*
into the grid as red cells; Apply is still the only thing that writes.

Types match by name, the way a type catalogue matches them, so a name the family
does not have becomes a new type — rename a type in the table rather than in the
spreadsheet, where a rename and a new type are indistinguishable. Parameters
match by that ElementId first and fall back to the name, so renaming a parameter
in Revit does not break a workbook exported before the rename. A column matching
nothing is reported, never guessed at.

## Auto Update (Misc Tools)

Auto Update checks **EasyBIM's configured upstream branch** by fetching its remote,
compares its commit with the installed files, and pulls missing changes through
pyRevit's Git APIs and saved repository credentials. An unchanged local commit alone is
not proof of being current: a successful remote check, all upstream commits, and
matching file contents are required. Extra merge history from an update can have
a different commit ID while containing exactly the published files; this is
accepted and preserved. Future updates can also merge that history when it adds
no file differences relative to its common upstream base. Local file changes
(including committed changes), detached checkouts, and unverifiable histories
remain protected. Auto Update never resets files or switches branches. Network,
authentication, and repository errors are reported separately.

Each Revit session records the EasyBIM commit it loaded. Auto Update reloads
pyRevit only when that session needs the verified files, including when another
Revit instance already installed them. Every manual click reports its result,
with the branch and commit identifiers when available. An unknown loaded version
is not treated as current: after this checkout is verified clean and published,
one successful reload establishes the baseline. A failed reload retains the old
marker, so installed files are never confused with code loaded in memory.

Open Revit sessions **sharing the same installation folder** observe the local
revision every 10 seconds, independently of the startup check. A process-scoped
.NET timer only raises a Revit ExternalEvent; Git checks and reloads execute on
Revit's API thread, never the timer thread. This does not require mouse activity
in the receiving session. Busy commands, model transactions and modal dialogs
must finish before Revit can service the request. Receiving sessions do not
fetch or open update popups. Separate installation folders remain independent.

A transient receiving-session reload failure is retried after 60 and 120 seconds,
with at most three attempts per revision to avoid a reload loop. An explicit
manual update, a different installed revision or a restart can retry after that.
Reload replaces the old timer/event, and application closing stops it. Natural
Idling remains the fallback when the host cannot create the external event.
Both native Git handles and update mutexes are released on failure paths. Manual
confirmation dialogs do not hold the writer lock: the updater reacquires it and
rechecks the checkout before loading any files.

For the first installation of this repair, an already-open Revit process still
running an older/broken updater may need one pyRevit reload or Revit restart.
It cannot execute the new observer until that code has been loaded. Later shared
checkout updates do not require a separate Auto Update click in each session.

The same check runs automatically once per Revit session on the first idle tick.
Network work is deferred until then; it can still occupy the UI while it runs.
Startup stays quiet unless this update installs changes, with failures recorded
in pyRevit's debug log. A mutex protects both manual and automatic updates across
Revit instances; manual clicks report when another instance is busy. Other
extension repositories and pyRevit core are left to pyRevit's own **Update**.

## Excel (Misc Tools)

A two-way bridge between Revit schedules and Excel workbooks. **Export** writes
selected Revit schedules to `.xlsx` or `.xlsm` files, one file per schedule.
Columns match the schedule's visible fields. Grey cells are not editable; yellow
cells are type parameters — shared by every row of that type — that turn **red**
when rows of the same type disagree on the value. A hidden `_EBIM_TypeId` column
is internal to the tool and should be left alone.

**Import** works on one schedule at a time: select the schedule, pick a workbook
that was created by this tool, and rows are matched by ElementId. If type-
parameter values conflict across rows, the import stops and shows a report
instead of writing half a result. A preview window shows what will change before
anything is written. **Family** and **Type** columns are never imported — they
are reference-only in the export.

An optional VBA sync layer turns exports into `.xlsm` files with auto-updating
type-parameter cells, so editing one row's type value propagates to the others
in the spreadsheet. In workshared models the export ordering step may
temporarily borrow elements; that checkout is rolled back automatically when
the export finishes.

## Batch Duplicate Host (Misc Tools)

Duplicate a selected local element at reference family locations, or enable
**Copy Original Family Type** to use each selected reference's family/type and
instance values. **Monitored** is checked by default. Category/type selection,
local X/Y/Z offsets, Align Orientation and Back navigation remain available.

MEP and Generic Model point instances use independent placement when their
native family is standalone. Physical-host and work-plane conversions are not
yet certified and are skipped. Categories outside this scope keep legacy copying
with monitoring unavailable. Independent placement verifies actual coordinates
and orientation after regeneration and commit.

## Copy Monitor (Misc Tools)

A separate command offers **Copy and Monitor**, **Monitor Existing** explicit
pairing, and **Check Changes**. Review source/local conflicts and parameter
changes, then apply **Match Source**, **Keep Relative Location**, **Accept
Difference**, **Postpone**, or **Stop Monitoring** in batches. Relative location
includes orientation and follows source rotation. Checks run only on command;
links are not reloaded automatically.

Relationships are stored in the destination RVT by link-instance and element
UniqueId. Missing sources do not delete local copies. Hosted destinations and
connected MEP updates are reported as unavailable when independence or safe
movement cannot be established.

Targets Revit 2024–2027, with **live Revit acceptance still pending**. Hosted
conversion is disabled. Read the [workflows and limitations](Development%20Space/docs/copy-monitor-workflows.md)
and [compatibility/performance evidence](Development%20Space/docs/copy-monitor-compatibility.md)
before project use. Desktop benchmarks do not measure Revit placement speed.

## Flip Multiple (Misc Tools)

Flips selected family instances one by one. Four modes are offered:

- **Front/Back**
- **Left/Right**
- **Up/Down**
- **Work Plane**

The first three use geometric mirroring. **Work Plane** uses the native toggle
instead. Pick a mode, run it, and every selected instance that supports that
flip direction is flipped.

## 3D Rotate Multiple (Misc Tools)

Rotates selected elements individually, each around its own centre point. Three
rotation axes are available:

- **Plan** — around the Z axis (vertical)
- **Vertical Front/Back** — around the X axis
- **Vertical Left/Right** — around the Y axis

Enter the angle in degrees and the tool applies the rotation to every selected
element. Pinned elements are skipped.

## Slope (Misc Tools)

Sets the slope on selected ducts, pipes, conduit and cable tray. Twelve slope
units are supported: degrees, percentage, per mille and various ratios. The tool
writes the slope parameter directly first; if that fails it falls back to
adjusting the element's endpoints, keeping the horizontal midpoint fixed so the
element stretches symmetrically rather than shifting to one side.

## Grid Offset (Misc Tools)

Offsets grid head positions from the crop region or a selected scope box across
views. Choose **Out** or **In** for the direction, enter a distance, and the
tool repositions the view-specific grid extents accordingly. Distance input
supports feet-and-inches, inches or decimal feet.

## Tags Sweep (Misc Tools)

Finds and deletes orphaned tags — tags whose host element has been deleted or
is otherwise lost. The scan covers **IndependentTag**, **RoomTag**, **AreaTag**
and **SpaceTag**. Choose between scanning the **entire project** or the **active
view only**. Results are shown in a checklist so you can selectively delete
rather than removing them all at once.

## Damper Check (Misc Tools)

Finds every HVAC end branch that has no isolation damper. The scan changes
nothing in the model; the report is the deliverable.

**What counts as an end branch.** The check walks the *physical* duct
connections, never system membership. Ducts, flex ducts, fittings,
accessories, air terminals and mechanical equipment are the nodes; a connected
pair of connectors is an edge, so a tap on a main is an edge like any other.
Mechanical equipment is a boundary the walk never passes through, which is why
a VAV box splits its inlet side from its downstream side and each downstream
run roots at the VAV. From every **air terminal** the walk climbs toward the
trunk and stops at the nearest damper; when there is none it reports what it
reached instead - the equipment, an open duct end, or nothing at all.

**What counts as a damper.** Whatever family types you tick. The setup window
lists every family type that takes part in the duct network, grouped by
category with **Duct Accessories open on top** and every other category
(Duct Fittings, Air Terminals, Mechanical Equipment, and anything else that
turned out to carry duct connectors) collapsed beneath. Keywords only pre-tick
the list - *damper*, *VCD*, *OBD*, *isolation*, *shut-off*, *volume*,
*balancing* and friends, with *fire*, *smoke*, *backdraft*, *relief*,
*silencer* and *access* excluded until you say otherwise. Ticking an air
terminal type means "integral damper"; ticking a VAV type means "the unit
isolates its run". Your ticks are remembered **by family and type name** on
this computer, so the next model with the same content library needs no
re-ticking and an ElementId never crosses documents.

**One damper may serve up to N terminals.** With N = 1 (the default) every
terminal needs its own damper before the first junction that serves another
terminal; a tee whose other leg is a capped stub does not end the branch. A
higher N lets one damper cover a small sub-branch - two diffusers in one room
off one tee. N changes live in the report without rescanning, and every row
names the nearest damper and how many terminals it serves.

**The report.** One expander per verdict, problems first: no damper before the
equipment; no damper and the branch ends at an open duct (a branch never joined
to its main, or a system left unassigned); no damper and the network reaches no
equipment; nearest damper serves more terminals than N; terminal not connected
to any duct; walk truncated by a guard; connectors unreadable. Then the covered
buckets: own damper, damper shared within N, terminal type with an integral
damper, served by isolating equipment. **Show** selects the whole run - terminal
to damper, or to the junction, or to the root - and zooms to it. Search matches
ids whole (12 does not find 112) and names by substring. **Refresh** re-reads the
model with search, N and the expanded groups preserved. A **Scan notes**
expander lists every named skip and limit: unreadable elements, terminals
outside the active view, looped networks (counts approximate), a scan that hit
its time budget or element cap.

**Setting a finding aside.** Every row carries an **Ignore** button. It moves the
finding into an **Ignored** group, out of the problem tally, and writes that
decision into the model itself (Revit's Extensible Storage, the mechanism Tag
Align uses for its "This model" presets). So the decision comes back the next
time anyone runs the check, and reaches the team after a Sync to Central. The
row keeps a note of the group it came from, and **Restore** puts it back. This
is the only thing either checker writes: if the model will not take the write
(read-only, or no permission), the row stays where it is and the status line
says why, rather than showing a decision that was never saved.

**Scope.** Whole model, or the air terminals in the active view; the walk
always follows the whole model's ducts so a branch that leaves the view is
still traced to its damper. Supply / Return / Exhaust / Other / Unknown chips
filter terminals by their own system type, which exists whether or not a
system was ever assigned - a class left unticked is named in the footer.

The command runs in a persistent pyRevit engine because the modeless report
owns an ExternalEvent whose handler is Python; a recycled engine would kill
it. A persistent engine keeps its loaded modules across a pyRevit reload, so
the command drops its own modules on each launch when no report is open - that
is what lets an update take effect on the next click. Linked models are not
traversed.

## Fire Damper Check (Misc Tools)

Finds every duct that crosses a fire-rated wall or floor without a fire damper
at the crossing. Links are read, never written, and the scan changes nothing in
the host model.

**Where the rated barriers come from.** Usually a linked architectural model,
and often the rating is only drawn. So three sources are combined, each
confirmed in the setup and remembered **by name per link**:

- **A rating parameter.** Revit's built-in *Fire Rating* on wall and floor
  types, or any text parameter you pick per link (offices disagree on which one
  carries it); non-empty means rated.
- **The wall and floor types you tick.** Every type in each link is listed with
  its instance count, pre-ticked by the parameter and by name (*fire*, *FR*,
  *HR*, *rated*, *FW*, *1h*, *2h*); you confirm. Stacked walls are judged by
  their members; curtain walls have no solid body and are named as skipped.
- **The drawn fire-rating lines.** Model and detail lines whose line style you
  tick (*Fire Rating 1HR* and friends) become vertical barriers standing on
  their view's level up to the next level (or a fixed height). Lines have no
  thickness (200 mm is assumed) and mark where the architect drew them.

**What counts as a fire damper.** The family types you tick, pre-ticked by
*fire*, *smoke*, *FD*, *FSD* and *combination* (a duct smoke *detector* is not
a damper). Duct Accessories open on top; every other category folds beneath.

**What counts as covered.** A ticked fire damper within the tolerance
(default 600 mm) of the crossing **on the same run** (within 3 connections),
or one whose body sits in the barrier. Two parallel ducts through one wall are
two crossings: a damper within tolerance on the *other* duct is reported as
such, never as covering both. Both numbers change live in the report.

**The report.** One expander per verdict, problems first: no fire damper; a
flex duct through a rated barrier (wrong regardless of dampers); a damper
within tolerance but on another run. Then the review rows: a fitting whose box
overlaps a barrier; a duct running along or inside a barrier; a barrier whose
geometry could not be read. Then covered (in the barrier / within tolerance),
and finally the fire dampers at no identified barrier - the wall may not be
ticked, or the damper is misplaced. **Show** selects the duct and damper and
frames the crossing; on Revit 2023 and later the linked wall is selected too.
**Refresh** re-reads the model and the links with search, tolerance and
expanded groups preserved. A **Scan notes** expander lists every named skip:
unloaded links, scaled link instances, curtain walls, lines outside plan
views, a scan that hit its budget.

**Setting a finding aside.** Every row carries an **Ignore** button. It moves the
finding into an **Ignored** group, out of the problem tally, and writes that
decision into the model itself (Revit's Extensible Storage, the mechanism Tag
Align uses for its "This model" presets). So the decision comes back the next
time anyone runs the check, and reaches the team after a Sync to Central. The
row keeps a note of the group it came from, and **Restore** puts it back. This
is the only thing either checker writes: if the model will not take the write
(read-only, or no permission), the row stays where it is and the status line
says why, rather than showing a decision that was never saved.

**How the crossing is found.** The duct's line is mapped into the link's
coordinates with the link's own transform and intersected with the wall's
solid, so a duct through a door opening is not a crossing - the geometry
decides. A per-link bounding-box query and a spatial hash keep a campus link
and thirty thousand ducts to a few thousand real tests.

The command runs in a persistent pyRevit engine because the modeless report
owns an ExternalEvent whose handler is Python; the command drops its own
modules on each launch when no report is open, so an update takes effect on
the next click. Nested links cannot be reached. A rating is a transcription of
the link, not a compliance judgement.

## Space Boundary (Misc Tools, Revit 2022+)

Draws room and space boundaries as filled regions, remembers which region
belongs to which room **inside the model**, and later reports how far each one
has drifted — and brings it back with one click.

**Where the rooms come from** is a checked list, not a single choice: this
model and every loaded link, in any combination. Rooms tick whichever sources
actually hold some — on an MEP job that is the architectural link. Spaces tick
this model only; a link's spaces are offered unticked. A link placed twice is
two sources at their own positions, each with its own regions. An unloaded
link stays listed with the reason rather than vanishing. Choices are
remembered by name. A link whose Rooms category the view hides — often by its
view template, the norm in an MEP view — plans nothing for that link, and the
preview says so by name rather than showing an empty count.

**Where the regions go** is either the active view or the views you tick. Each
view is drawn with the rooms **it actually shows** — visibility and graphics
overrides, filters, view range, phase filter and hidden elements all count,
because Revit itself is asked what the view displays. A room the view shows
from another level (a view range that reaches down a storey) is offered in the
preview under its own heading, ticked like the rest; a room the view hides is
not planned, and the preview says how many. You can also convert only the rooms or spaces
you pick — as many as you like — instead of all of them; a picked room is
ticked in every chosen view that shows it, whatever level it sits on, because
picking it was the decision.

**What the boundary means** follows this model's own Area and Volume
Computation setting — the same rule Revit itself follows when it makes a space
from a linked room — shown as a sentence, and overridable to wall finish,
centre, core boundary or core centre. Whatever was used is stored with each
region, so a later comparison judges by the rule that region was drawn with.
The region's edge takes the line style you choose; `<Invisible lines>` by
default, found by its category rather than its name so it survives a Revit
in another language.

Nothing is written until you have seen the **preview**: every pair that would
be drawn, every pair that would be skipped and exactly why, with an explicit
tick for anything surprising (a large batch, or replacing regions somebody may
have edited). The run itself is one undo step — a transaction group for the
run, a transaction per view, a subtransaction per room — so a room Revit
refuses rolls back on its own without costing the other nineteen in that view.
A view that could not be committed is removed from the counters too, because a
report must never claim work that no longer exists.

A room Revit's sketch validator refuses — a stub wall the boundary walks in
and out of, an arc it will not build, loops touching at a vertex — is drawn
again from its cleaned outline with straight edges, within a millimetre, and
the note says so; only if that is refused too does the room fail, and then it
is named with Revit's own words in a dialog before the report opens, never
left as a debug line. The loop repair reads the session's real short-curve
tolerance, drops what Revit would not build, and closes small gaps by moving
an endpoint rather than inserting a bridge — a bridge that small is itself a
curve Revit refuses.

### Linked rooms and what a view shows

Revit cannot be asked what a host view shows of a link, so the link's display
mode in that view decides which rule applies. **By linked view** (or Custom):
the linked view itself is asked, exactly — its own visibility, phase, range
and design option. **By host view**: the host view's rules are applied to the
linked rooms one by one — the Rooms category not hidden, the phase matching
the view's, the design option primary unless opted in, and the view's cut
plane passing through the room's height, which is the rule Revit draws a room
by in a plan. A link hidden in the view shows nothing. Anything Revit will
not answer leaves that link's rooms offered on the view's level, with a note
saying so — a room is never dropped by an unanswered question.

### The relationship, and where it lives

The record rides on the **filled region itself**, in Extensible Storage. A
region's link to its room is a property of that region, so the record is
created, copied and destroyed with the thing it describes: deleting the region
takes the record with it, and a two-thousand-room job costs no extra elements.
It is written inside the same transaction as the region — after one
regeneration per view, so the outline it records is the one Revit actually
drew — and an undo can never leave one without the other. Because it is in the
.rvt, it survives a Sync to Central and reaches everyone who opens the job, on
a cloud or ACC model too.

The record holds the room's id and number, its level, phase and view, the
boundary location and line style used, and a digest of both outlines — about
half a kilobyte, with no polygon stored. Names travel beside the ids on
purpose: when the room is deleted, its name is the only thing left that says
what the orphaned region used to be, and that is exactly when it matters.

### Check Differences

Answers one question per region: **does it still match its room?** Both
outlines are re-read and reduced to a canonical form — tessellated, quantised
to a millimetre grid, stripped of duplicate and collinear vertices, forced
counter-clockwise and rotated to a fixed start — because Revit does not
promise to hand the same boundary back the same way twice. Then the largest
gap between the two is measured, both ways; within 2 mm is in step, anything
more is drift, reported in millimetres. The digests the record kept only say
*who* moved — the room, or somebody's hand on the region — and when they
cannot, the row still says the region drifted and by how much. "Nothing to
compare" is a named row, never a quiet "in step".

| What happened | What is offered |
| --- | --- |
| The room's boundary changed | Update |
| A region was reshaped by hand | Update, or Accept Difference |
| A region was dragged | Update, or Accept Difference — the offset is reported |
| Both changed | Listed apart; the row says updating discards the edit |
| The region no longer matches and the record cannot say why | Update, or Accept Difference — with the gap in mm |
| The room is gone | Delete or Accept Difference, never automatic |
| A region was copied into another view | Delete or Accept Difference — its record names the wrong view, so it cannot be trusted |
| Two regions for one room in one view | The oldest wins; the rest are offered for deletion |
| The view no longer shows the room | Delete or Accept Difference — updating would not fix it |
| The link is not loaded | Reported, never judged: there is nothing to compare against |
| A source was not in this run | Reported under its own heading, never treated as orphaned |

**Update** deletes the region and draws it again from the room as it is now;
**Update All** does that for every drifted row the search leaves visible, in
one undo step. Each room is measured the way its own region was drawn, so
changing the model's Area and Volume Computation setting afterwards is not read
as thousands of false drifts. When most regions from one link move together,
the report says so once instead of listing every row as a surprise.
**Accept Difference** is the one review action: it records that this region
deliberately differs from its room, moves the row to its own group and out of
the tally, and is permanent — the row stays accepted whatever the room or the
region do next, until **Restore**. The list is stored in this model, in a
hidden record beside the relationship, so it survives a Sync to Central and
reaches the team; it is kept apart from the record on the region because a
region another user owns cannot be written, yet its difference still has to
be acceptable.

Requires Revit 2022 or later. Reading a region's own outline —
`FilledRegion.GetBoundaries()` — arrived then, and it is the only way to notice
that somebody reshaped a region, so no degraded branch is carried. A filled
region cannot be added to a group, so a room inside a group drifts when its
group moves. Rooms in a link cannot be picked one by one — a pick on a link
lands on the link — so they are converted by ticking the link and choosing the
views.

The command runs in a persistent pyRevit engine because the modeless report
owns an ExternalEvent whose handler is Python; it drops its own modules on each
launch when no report is open, so an update takes effect on the next click.

## Clash Detection Mode (Misc Tools, Revit 2023-2027)

A live, forward-only interference checker. Pick two sets of categories, and from
that point on only **new** clashes are reported — existing interferences are
never listed, so the output stays focused on what just changed. **Silent Mode**
keeps a live panel open that updates as you work without interrupting.

The command runs in a persistent pyRevit engine because it owns live Revit
event handlers that must outlive the click that created them. A persistent
engine keeps its loaded modules across a pyRevit reload, so the command drops
its own modules on each launch when no detection session is running — that is
what lets an update take effect on the next click instead of only after a Revit
restart. Its main window shows a **Build <timestamp>** stamp read from the files
on disk: if that does not move after an update, Revit is still loading the old
files from somewhere else.

## Sheet Manager (Sheet)

A modeless bulk editor for sheets, revisions and sheet parameters. Every project
revision appears as a checkbox column, so toggling a revision on or off for a
sheet is a single tick. Sheet numbers, names and other parameters are all
editable in one grid.

Nothing is written until **Apply Changes**. The window stays open while you work
in Revit; clicking back into it re-syncs the grid with the current model state,
so edits made in Revit between visits are not lost.

## Revision Manager (Sheet)

A pulldown with four bulk-revision tools:

- **Add Revisions on Sheets** — add the selected revisions to the selected
  sheets in one pass. The tool remembers the previous selection so repeating the
  operation on the next batch is faster.
- **Remove Revisions on Sheets** — remove revisions from sheets. Revision
  clouds left without a visible revision on the sheet are auto-hidden so they do
  not appear as orphans.
- **Hide Revision Clouds by Sequences** — hides revision clouds in all
  non-template views, filtered by revision sequence number.
- **Unhide Revision Clouds by Sequences** — reverses the hide, making the
  clouds visible again by the same sequence filter.

## Isolate in All (Sheet)

Pick the categories you want to keep visible, and everything else is hidden
across **every view and sheet** in the document. The tool walks the entire model
and applies the isolation uniformly, so the result is consistent from view to
view without visiting each one by hand.

## Parameter Copy (Parameters)

Copies one parameter's value to one or more target parameters across elements.
Same-type copies go straight through; numeric values can be converted between
units; and any value can be written as text. **Select Compatible** auto-picks
target parameters whose storage type matches the source. The operation works on
either the current selection or the entire model.

## Parameter Combine (Parameters)

Combines multiple parameter values into text target parameters using a format
template. The template is built visually from parameter tokens and literal text
— for example, `{Level} - {Room Name} ({Room Number})` — and the tool evaluates
it per element and writes the result. A preview shows what every element will
receive before anything is written. Works on the current selection or the entire
model.

## View Align (Views)

Aligns viewports on sheets so that the same model coordinate appears at the same
paper-space position across sheets. Pick a **reference viewport**, then check
the **target viewports** to reposition. Options include matching the **viewport
title position and length**, **viewport type**, **scope box**, **crop region**
and **title block alignment**, so the viewports not only land at the right spot
but look the same doing it.

## View Settings Transfer (Views, Revit 2023+)

Transfers view or view-template settings from one source to many targets. The
source can be a view or a template; targets can be views, templates, or both.
Choose **Transfer All** to copy every setting, or **Selective Transfer** to pick
which settings to carry over from a searchable tree. Target selection uses the
same searchable tree, so narrowing a long list of views is fast.

## Keynotes (Keynote)

A full keynote management window. Browse keynotes by category with a search box,
and **add**, **edit**, **remove** or **re-key** both categories and individual
keynotes. Keynotes can be moved between categories, and re-keying a keynote
updates every reference in the model so nothing goes stale.

**Place** puts a keynote directly into the model from the window. **Show Where
Used** lists every element or tag that references a keynote, so nothing is
deleted blind. Legacy `.txt` keynote files can be imported and exported for
interoperability with older workflows.

BIM360 and ACC integration is supported — the tool reads and writes the keynote
source wherever the model's keynote table points. Shift-clicking the button
resets the window's saved configuration (column widths, sort order, window size)
back to defaults.

## DWG: Open/Reload (Links)

Select a linked DWG instance in the model and choose one of four actions:

- **Open** the DWG in the default application
- **Open Containing Folder** in Windows Explorer
- **Copy Path** to the clipboard
- **Reload** the DWG link from disk

The DWG must be a link, not an import — imported DWGs have no external file path
to act on, so the tool rejects them with a message.

## Automation (Automation)

Opens preferences for the two tools that run automatically when a project opens:

- **Workset**: show the Active Workset picker.
- **Coordination Review**: show the monitored-link change summary.

Both are enabled initially. Toggle them independently and click **Save**.
Preferences are remembered per user across projects and Revit restarts.
**Cancel** discards edits. Opening or saving this window does not run either
tool on the current model; enabled tools run on subsequent project opens.
The window is available even when no document is open. Disabling Coordination
Review also stops its passive warning capture. These settings do not affect
Revit's native Coordination Review.

Click **Run** beside either tool to run it immediately on the active project,
even when its automatic setting is unchecked. Run does not save or change
preferences, and the Automation window keeps any pending checkbox edits.
Workset requires a workshared project; Coordination Review requires an open
project. **Cancel** discards preference edits but does not undo a tool already run.

The **Coordination Review** summary does not wait for Revit's warning. Revit
raises "needs Coordination Review" only once, while a link loads, and it
cannot be raised again on demand, so a report built from that single event
kept coming back empty for reasons outside EasyBIM's control. Instead EasyBIM
compares the links itself every time the summary opens:

- It finds every link this model monitors with **Copy/Monitor**. Links that
  nothing monitors are skipped: without a monitored element a link has nothing
  for Coordination Review to report.
- Each monitored link is compared with its current contents, in host
  coordinates, across every Copy/Monitor category. Levels and grids are matched
  by name (a Copy/Monitor prefix or suffix is tolerated) and reported as moved
  or deleted in the link. Grids are compared in plan only, because a grid's
  elevation is its vertical extent, not its position. Revit compares against
  the state accepted when monitoring started, which the API does not expose,
  so a level offset shared by every matched level is taken as the Copy/Monitor
  "Offset Level" and is not counted as a move. Columns, walls, floors, openings and MEP fixtures are
  matched to the nearest link element of the same category and reported as
  moved, deleted in the link, or type changed; those rows are estimates and are
  badged as such.
- Name differences (Copy/Monitor prefixes and suffixes) and link levels or
  grids that nothing monitors are not Coordination Review issues. They are
  listed under **for information** in View Issues and are never counted.
- Every monitored link gets a row, whether or not it has differences, so a
  clean row is a **proved** result rather than the absence of a warning. A link
  Revit did flag also carries a *Revit flagged* badge.
- **View Issues** on any link opens the full detail, where **Show** selects the
  host element and frames it in the current view (no other views are opened)
  and **Refresh** recomputes that link.
- **Select Link** selects that link instance in Revit and closes the window,
  so Revit's own Coordination Review button can be clicked for it straight away.

Because the comparison is the detector, the two empty states are honest:
"Nothing in this model uses Copy/Monitor", or "No differences found across N
monitored links". Revit's own Coordination Review remains the place to Accept,
Modify, Postpone or Reject a difference.

The check runs when the enabled summary opens after a project opens,
with a progress bar you can cancel; a cancelled run reports what it finished
and never claims an all-clear. Only monitored links are read, so a model that
uses no Copy/Monitor costs a single pass and stops.
