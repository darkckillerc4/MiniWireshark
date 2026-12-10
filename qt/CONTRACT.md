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
