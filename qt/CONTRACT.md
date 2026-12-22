# MiniWireshark V6 Modern on Qt: the contract between the parts

The Qt window is an add-on: `miniwireshark.py` stays the core (model,
capture, analysis, alerts, every rule and every string). The files in this
folder only draw. One writer per file.

| File | Owner | What |
|---|---|---|
| `mw_qt_app.py` | UX thread | Controller (the pipeline without Tk), the window shell, navigation, Inspector, `register_tab`, `FlowLayout`, the plain look (`base_qss`) |
| `mw_qt_tabs_tools.py` | UX thread | Happening, Timeline, Packets, Help (Security, Sources next) |
| `mw_qt_style.py` | themes thread | the style engine: tokens to QSS and painting, per style |
| `mw_qt_tabs_*.py` (any other name) | themes thread | Dashboard, Devices, Alerts, Map, Health, Websites, Connections, Internet hosts |
| `classic_pack.py` (planned) | Classic-on-Qt thread | the Legacy look on Qt |

## How it starts

`main()` in the core calls `qt_window_wanted(cfg)`. The Qt window opens when
all of these hold, otherwise the Tk window opens as before:

* Settings → Appearance → Window engine is `Automatic` or `Qt` and Mode
  is `Modern`. Legacy with engine `Qt` opens Qt only when `MW_QT_LEGACY`
  is set (Classic on Qt is still being built: until it watches live and
  shows the Dashboard, a Classic user would lose more than they gain);
* `MW_NO_QT` is not set and this is not Safe Mode;
* this folder is beside the script (or in `<data>/addons/qt`);
* PySide6 imports (the core's `install_qt()` downloads the pinned,
  SHA-256-checked wheels into its private packages folder, after the user
  agrees; see `QT_WHEELS`).

`run_qt_window()` imports `mw_qt_app` and calls `run(core, cfg, identity,
action, on_shown=…)`. Anything raised before the first frame is shown
falls back to the Tk window at once, with the loading screen still up.

For development: `python qt/dev_run.py` (demo data, any style, any size).

## A view

```python
from mw_qt_app import QtTab, register_tab, T, gate

@register_tab
class DevicesView(QtTab):
    name = "devices"          # a name from the core's TAB_ORDER
    advanced = False          # True: hidden in Beginner view
    page_head = True          # False: the view draws its own headline, so
                              # the shell's page head (name, folio) hides

    def build(self): ...      # make widgets; self.win, self.ctl, self.model
    def refresh(self): ...    # each 700 ms tick while shown (gate held)
    def on_events(self, kind, events): ...   # "feed" / "timeline" /
                              # "alerts" / "banner": the model's new events
    def on_rows(self, rows): ...             # analysed packets
    def reset(self): ...      # a new model (demo, file, clear)
    def controls(self): return [("devices.filter", self.q), ...]
    def first_focus(self): return self.table # F6 lands here
    def set_arg(self, arg): ...              # optional: goto(name, arg)
    def on_style(self): ...   # optional: the look changed; redraw colours
                              # you baked into items
```

* Every file named `mw_qt_tabs_*.py` here is loaded at start; a view that
  raises in `build()` is replaced by a "still being moved" page, so one
  broken view never stops the window.
* A view not registered yet shows that page too (the window is never
  empty).
* Read the model only with the gate held: `refresh()` is called with it;
  anywhere else use `with gate():`. The analysis worker takes the same
  gate per slice.
* Words come from the core: `T("text")` is `translate_text`; event text
  goes through `mw.translate_event`; never lowercase data, only
  interface labels.
* `controls()` is the control manifest: the parity and keyboard tests
  walk it (every control reachable, has a name, has a focus ring).
* Ask the window for things, don't build them: `win.inspect(kind, key)`,
  `win.goto(name, arg)`, `win.theme` (the palette tokens), `win.tok(key)`,
  `win.style_name()` ("" in Legacy), `win.beginner_mode`.

## Object names the style engine can target

`mw` (window), `header`, `headerTitle`, `headerSubtitle`, `headerMark`,
`search`, `keyHint`, `segmented`/`segment`, `headerButton`, `stateLine`
(the state pill at the start of the control row; property `mode` =
idle/live/demo/offline; its explanation is its tooltip), `stateLead`,
`stateText` (hidden), `stateButton`, `captureBar` (one row: the state pill,
the capture controls, Export and Session), `primary` (Start), `stop`, `nav` (properties
`navKind` = top/line/tmux/side, `navMark`, `navRows` = 1/2), `navCaption`,
`navItem`, `navGroup`, `navArrow`, `body`, `views`, `view_<name>`,
`toolbar`, `inspector`, `inspectorCap`, `inspectorTitle`, `inspectorText`,
`inspectorLegend`, `statusBar`, `folio`, `statusText`, `statusJob`,
`statusFooter`, `pageHead`, `pageFolio`, `pageName`, `pageIcon` (the
view's name and the style's folio above every view), `levelChip`,
`insp_btn` (`statusButton`), `pageTitle`, `intro`, `muted`, and per view: `feedList`,
`timelineList`, `timelineStrip`, `packetTable`, `packetDetail`,
`filterExpr`, `helpTopics`, `helpText`.

## Each style's share in the shell

The shell gives every style a structural voice of its own, beside its
palette: the navigation form and selection mark (`nav_form(look)`: the
core's MODERN_NAV, with Qt's own marks for Studio "onair", Scope
"bracket", Atlas "engraved"), the view-name type (`NAV_ITEM_QSS`), the
page head (`PAGE_HEAD_QSS` and `_sync_folio`), the table voice
(`table_qss`: header rule, stripe, grid, selection; `TABLE_GRID` for the
packet grid) and the status-bar cell (Root, Phosphor, Scope, Studio
timecode, Blueprint title block). The style engine adds on top.

Colour rules: kinds (Device, Lookup, Secure, Other) use
`kind_colours(dark)`, one categorical set for every style; red and amber
mean only warning and danger. `reach(colour, toward, bg, ratio)` lifts a
colour to a WCAG contrast: muted text 4.5:1, disabled 3:1. Text on the
accent is black or white, whichever reads better. Disabled controls are
solid and muted (never dashed) and say why beside them.

## Checks

`python qt/check_qt.py` (needs a display or Xvfb) walks every style, light
and dark, at 1024 and 1440 px: the window fits, every view here builds and
refreshes, each control in `controls()` exists, shows, takes the focus
and says what it is, no view name is cut and no emoji is used as an
icon. Run it before handing a change over.

## Icons

No emoji as icons. `pack_icon(name, colour, size)` draws a line icon from
the Modern pack (`MODERN_ICONS`, 24 x 24 strokes); `emoji_icon_name(e)`
maps the core's label emoji to it (`MODERN_EMOJI`); `split_emoji(label)`
splits a label. Root and Phosphor use no icons.

## The style engine hook

`mw_qt_style.py`, when present, is loaded once. If it defines
`bind(app_module, core)` that is called first. Each time the look changes
the window calls `apply(window, style, palette_name)` after it has set the
plain look (`base_qss` and the palette), so the engine only adds. `style`
is "" for Legacy. Exceptions are logged, never fatal.

## The Classic pack hook

`classic_pack.py` (the Classic-on-Qt thread's), when present, is loaded
like the style engine (`load_addon`). In Legacy (`style` "") the window
calls `classic_pack.apply(window, palette_name, core)` after the plain
look; in a Modern style it calls `classic_pack.remove(window)`. The
Modern pack's icons are loaded in Legacy too (the search field and the
nav use them); without the pack there is simply no icon.

## Navigation forms (from the core's MODERN_NAV and design §4)

Legacy: UX Old gives `wrap`, Tk's tab strip (every view name in its four
captioned groups, whole groups wrapping onto the next row); UX Modern
gives the side column. Modern: one row (top / line / tmux) when every
name fits whole; the same row
without group captions; then two rows (the four groups, then the shown
group's views). Swiss is a column. Root's tmux line sits above the status
bar. No name is ever cut and there is no "More" menu.

## Shell services for the views (ENG-SHELL, BACKLOG interface 1B)

Reach them as `self.win.<name>` (window) or `qa.<name>` (`import mw_qt_app as qa`).
Until a name exists in an older tree, guard with `getattr(obj, "name", None)`.

| API | Meaning |
|---|---|
| `win.overall_status(force=False) -> Status` | `Status(level, headline, detail, count, items, target, n_alert, n_health)`. THE one verdict; see "One count" below. `items = [(kind, key, title, view)]`; headline already translated. Cached 700 ms; `win.status_changed` fires on change. |
| `win.empty_state(parent, kind, title, body, action=None) -> EmptyState` | `kind` in `idle / nodata / filtered / pending`; `action=(label, callable)`; defaults: idle = Start watching, nodata = Try Demo Mode. `.set(title, body, action)`, `.button` (focusable). Painted by `eng.paint_empty` when the style engine has it. |
| `win.set_head(view, title, detail="", level="ok")` | the page head's words and status mark for a view (default: tab label + the overall status). |
| `win.view_folio(name) -> str` | the style's folio from the view's index in `TAB_ORDER` (Advanced only for Atlas plate, Blueprint sheet and Root prompt: empty in Beginner). |
| `win.set_busy(text=None)` | 2 px indeterminate accent line under the toolbar + the words in the status bar; `None` clears. |
| `qa.PAGE_MARGIN` (24), `qa.PAGE_MARGIN_NARROW` (16), `qa.page_margin(width)`, `qa.CONTROL_H` (32), `qa.PRIMARY_H` (36) | the one grid; the shell applies the margin to the view area. |
| `qa.field(label, widget)`, `qa.fit_combo(combo, longest=None)`, `qa.note(text, max_w=640)`, `qa.count_text(shown, total, one, many)` | label+control as one flow item; combo sized to its longest item; wrapped 12 px note; "Showing 7 of 14" / "14 devices". |
| `qa.NOT_YET`, `qa.later_button(layout, label)` | the one wording and the one disabled stub for controls that still open only in Legacy. |
| `qa.kind_colours(dark, theme=None, adapted=False)` | the current look's kind set; keys `device dns lookup secure other alert`; `alert` is `None` (neutral ring, never amber). |
| `qa.metrics(look)`, `qa.reduced_motion()` | radius + focus-ring spec per style (the style engine's `METRICS` win when present); the reduced-motion flag. |
| `qa.run(core, cfg, identity, action, on_shown=cb, start_geometry=(x, y, w, h))` | the window opens centred on the loader's rectangle, fades in 140 ms after its first paint, then calls `on_shown()`; a missing `start_geometry` is fine. |

What the shell owns, so views must NOT do it: control height (32 px), corner
radius, hover / pressed / disabled / checked states, check boxes and radios,
scroll bars, table skin (`TABLE_SPEC`), and the keyboard focus ring (the
`FocusRing` overlay paints it around whatever has focus: offset outside a
control, inset in a table, segment or text pane; a painted canvas keeps its
own ring, drawn with `win.tok("focus")`). Object names added: `clusterSep`,
`stateLine`, `stateDot`, `stateLead`, `stateButton` (the state line now lives at
the left of the status bar), `segmented` (ONE frame holding the two mode
segments), `pageDetail`, `emptyState`, `emptyTitle`, `emptyBody`.

Beginner puts Start / Stop, Search, What's this?, the mode control, Settings and
a "More" menu on ONE row; the network card, the capture filter, Export and Demo
are in Advanced (and under More). The window never forces itself wider than the
person made it (explicit 880 x 560 floor); the toolbar collapses instead.

## Round 2: per-style chrome, messages, similarity guard

* Header: `HEADER_ORDER[style] = (two rows, one merged row)` lists the header parts
  in the style's own order (a centred search in Sleek, a masthead in Atlas, the
  mode first in Scope and Studio, a text row in Swiss, a command line in Root and
  Phosphor). Beginner puts the capture bar in the brand row only under 1280 px
  wide, or in Swiss / Root / Phosphor; otherwise the capture row is its own band.
  Help, What's this? and Settings collapse into one "…" overflow menu
  (`win.btn_overflow`) before anything else is cut; Start/Stop, Search, the mode,
  the state line, Messages and Details never move into it.
* Swiss: Start and Stop (`win.rail_run`) are full-width blocks at the top of the
  rail. Root: the window list and the status words are ONE 28 px bottom line
  (width >= 1200). Phosphor: the bottom buttons read `F3 MSG` / `F2 DETAILS`.
* `win.say(text)` writes the status bar's message line AND the Messages list (last
  50); `win.unread` and the Messages button's dot show what has not been read.
  Views should call `say()` instead of `status_text.setText()`.
* First-run banner (`win.banner`) under the page head in Beginner on demo data;
  dismissed with `config["ui.first_run_banner"]`.
* Plain `QTableView`s get `TableDelegate`: numbers right-aligned in tabular
  figures, a 3 px accent bar on the selected row. Painted lists do their own.
* Page heads: Blueprint `DWG n/N | SCALE | REV`, Fiber `port 002 · link up` with an
  LED, Studio `Session hh:mm:ss` (real capture time, hidden when idle), Root
  `root@mw:~/view#` + `./view` + `# summary`, Phosphor `> TITLE_` (1.06 Hz cursor,
  still under reduced motion).
* Phosphor CRT layer: scanlines, vignette, a 0.4 px red/blue fringe and a 6 px
  glow on headings, `[ OK ]` boot lines (not at start, the loading screen is the boot; 200 ms on a view
  open); all off under `reduced_motion()` or `appearance.crt_layer = False`
  (`appearance.crt_boot = False` mutes only the boot lines).
* `qt/check_qt.py` prints a greyscale similarity score per view and size, the
  highest over every pair of different styles (128 x 80 greyscale, max of the
  luminance and edge-map correlation), and FAILS above `MW_SIM_LIMIT` (0.85).
  `MW_SIM_ONLY=1` runs only that pass.


## One count (the number of "things to check")

`win.overall_status()` is the only place a verdict or a count is made. The
Dashboard headline and its painted numeral, the Alerts nav badge (and its
accessible name), the status-bar message, the window title, every page head
and the Health/Alerts/Map headers read it; no view counts alerts or checks
itself. A view that needs a number says `st.count`; a view that needs a
sentence says `st.headline`.

`count` = the number of open things to check:

* open alerts: severity WARNING or DANGER, not acknowledged, one per
  finding (alerts sharing the same `(kind, device_key)` count once);
* plus failing health checks: status "Needs attention" or "Degraded"
  (an "Unknown" / not-checked check never counts, and is never "healthy"),
  minus any check whose title an open alert already names.

`n_alert + n_health == count == len(items)`. Headline: count 0 gives "Your
network looks fine" (or "Nothing checked yet" / "Nothing wrong so far" when
nothing has run); only alerts gives "1 alert needs attention" / "N alerts
need attention"; anything else gives "1 thing needs a look" / "N things to
check", always with the same N as `count`. Round G: each nav badge is its OWN
part of that count, never the whole: Alerts = `n_alert`, Health = `n_health`
(no badge at 0), and the accessible name says what is counted ("Alerts: 2
alerts", "Health: 1 health check"; `NavBar.badge_name`). The Alerts head
explains the rest with `st.parts`. The status bar message repeats the headline
only when it is new, and is replaced or cleared when the verdict changes.
Counts of other things (devices, notices, "N shown") are different words and
never say "alerts" or "things to check".

`check_qt.py` (`count_checks`) enforces it on every view and every style:
badge text = its part (alerts + health = count) = headline number = the number the Dashboard paints
(`canvas.data["status"]`) = the window title; page heads that quote a count
quote this one.

## Parts, folios, live or last reading (round 4)

* `Status.parts` explains the one count: "2 alerts + 1 health check"
  (`n_alert` alerts + `n_health` health checks; empty when `count` is 0).
  A page that shows only a part of the total says which part it is and may
  quote `st.parts` ("2 alerts + 1 health check = 3 things to check"). The
  Alerts badge is `n_alert` and the Health badge `n_health` (round G); a
  view that shows only one part labels it, and the Alerts head explains the
  rest with `parts`. `st.items` is `(kind, id, text, view)`; a view that
  lists "what needs attention" lists every item (alerts and checks), or says
  plainly which part it lists and links the rest to its view.
* The folio / page index is never a number that could read as a count:
  `view_folio(name)` is a roman numeral (Atlas "Plate IV", Blueprint
  "Sheet IV/XV", Scope "CH IV", Fiber "port IV", Signal/Swiss/Studio "IV")
  and the status bar carries no running "TC --:--:--". Painters must not
  default the folio to "01"; use `D.folio` as given or draw none.
* `win.is_live()` is True while watching or in demo; after Stop it is
  False and `win.last_reading_age()` is the age in seconds (None when
  live or nothing was ever read). `win.stale_text()` is "Last reading, N
  min ago" ("" while live). `Status.live` mirrors it. Views and painters
  grey the figures from the last session and show `stale_text()` beside
  them (or clear them); they never show them as live. The headline is
  "Not watching" (never "Nothing checked yet") while devices are listed.
* `win._apply_margins()` recomputes the body margins for the current
  width and look (called on resize and after a look change).

## Round G: shell guards

* `check_qt.control_guard` (every Modern look, Beginner and Advanced, 1024 and
  1440; run the whole check with MW_LANG=fr / es too): no always-visible
  control (header, capture row, status bar, navigation) may be cut by its
  container or the window, be too narrow for its own text, be "empty" (its
  text and icon indistinguishable from its fill in the rendered window), or
  share pixels with another control. `MW_GUARD_ONLY=1` runs just this guard
  (about a minute).
* Swiss rail below 800 px of window height: `navShort` tightens the nav rows
  and the Start / Stop blocks so Start, Stop, the four groups and every view
  name fit at 1024 x 690 in en / fr / es; the rail is re-placed when the
  height crosses 800.
* A `[inHeader]` capture-bar rule styles descendants: when `inHeader`
  flips, every child is re-polished (`_place_chrome`).
* The example-data banner shows once, on the Dashboard only (the status bar's
  "Demo data" pill is the permanent mark). The Ctrl+K chip is gone from the
  header (the shortcut stays in the tooltip and the palette).

## Not watching: the last reading (round H)

After Stop nothing may look live. `win.is_live()` is False and `win.stale_text()`
says "Last reading, N min ago". Views and painters follow one rule:

* no "right now" words, no "online" counts, no green "Active" pills: say
  "Last reading", "Devices seen", "last seen", and grey the figures;
* the style engine does this for the Dashboard itself: `data_from_model(...,
  live=win.is_live(), age=win.last_reading_age(), stale=win.stale_text())`
  makes `Data.live` False; `text()` swaps the words in `_IDLE_WORDS`, the
  live head dot, the breathing halo and every `_live()` repaint stop, the
  figures below the headline are dimmed, and "now" is the last second that
  carried traffic (not the empty seconds since Stop);
* the status bar never says "Getting ready" after a Stop: it says the last
  reading is still on screen (`Window._idle_line`);
* `check_qt.py` (`idle_checks` / `idle_truth_checks`, or `MW_IDLE_ONLY=1` for
  just these) stops the demo and fails on any "right now" label on any
  view, any painted Dashboard word that says "right now", an "Active" pill
  or cell, a "Getting ready" status bar or a live state pill.

## Round 12 additions (N1)
- `box(..., a=)`: `a` is the opacity of the fill as well as the line (it used to colour only the line, so a "quiet wash" drew as a solid slab and dim text sat on it).
- `idle_tint(col, t)`: graphics (bars, traces, meters) drawn after Stop; text is never tinted.
- `palette()`: kind colours (device/lookup/secure/alert) hold 4.5:1 on the selection fill, the surface and the page; Swiss's accent likewise.
- `RowSnap` (mw_qt_app): Legacy lists end on a whole row (the remainder goes to a blank strip under the rows).
- check_qt: `selected_row_checks` (first row of every list selected, text 4.5:1 on its fill; `MW_SEL_ONLY=1` runs only that);
  `contrast_checks` now renders scroll-area viewports (boards were never inspected); `JARGON_WARN_PAIRS` / `SEL_WARN_PAIRS` list the
  (look, view) pairs another owner still has to fix (warn only).
- Beginner Root/Phosphor/Scope: no numbered nav strip, no F-keys or `[CHn ...]` chrome.


## Beginner text guard (round P)
No Beginner text on any view may start with `$ `, `> `, `./`, `# ` or contain a bracketed [word]; `check_qt.py` fails on every view (SHELLISH_ENFORCED = None). Look character in Beginner comes from type, layout and colour, not shell syntax or drawing-sheet codes. A device flagged new is said once in the view head ("N devices are new to you"), never as a chip per row.

## Beginner jargon guard (round Q)
check_qt `jargon_checks` also reads the shell's `page_head` (the page title is painted there, not in the view) and fails on
numbered list marks "[1]", "CH1", "ATDT", "CONNECT x86", "proto", "DIV", file-permission strings and a trailing prompt cursor
("TITLE_"). `MW_LOOKS=Root,Phosphor` limits the looks for a quick run; `MW_JARGON_DEBUG=all` prints every string found.
`Data.things_txt()` is the Beginner sub-line that counts what the headline counts ("2 alerts + 1 health check").
