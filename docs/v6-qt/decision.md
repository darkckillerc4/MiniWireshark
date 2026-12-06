# Qt Modern styles: decision from the six design passes (2026-12-06)

Passes: ui-ux-pro-max, frontend-design, hallmark, unslop, impeccable, dataviz (files `pass-*.md` here).
They were run together and read side by side. Where all six agree, the rule is adopted as written.
Where they differ, the pick and the reason are given.

## Adopted, unanimous (6/6)
1. **Honest curves.** Monotone cubic (Fritsch–Carlson) or steps, never Catmull-Rom. Gaps stay gaps. No line where there is no data.
2. **Fit the time axis to the data that exists** ("20 s so far", growing to the window). This alone fixes the empty-chart look in today's Tk build (unslop, impeccable).
3. **Glow only on the hero trace, dark mode only, never on text.** Drawn as stacked low-alpha pens into a cached pixmap, never a live QGraphicsEffect. Off in light mode and when Windows animations are off.
4. **Chrome neutral, colour for data.** One accent per style, used only on the primary action, the selection and focus. The demo line gets its own neutral-plus-icon treatment.
5. **Series never by colour alone.** Upload is always dashed, labels sit directly at the line end, there is an end dot, and evidence marks keep their glyph shapes.
6. **Tabular numerals** on live numbers (`QFont.setFeature("tnum")`). Fonts that ship with Windows: Segoe UI Variable, Bahnschrift, Sitka, Cascadia Mono, Lucida Console, with Segoe UI and Consolas as fallbacks.

## Adopted, majority (4–5/6)
- **Mirror traffic chart**: download above zero, upload below, on one scale. It is the default traffic form in every style and is Sleek's hero (dataviz, unslop, hallmark, frontend-design, ui-ux).
- **Packets/s on its own small chart.** It is never a second axis (dataviz, impeccable).
- **Top devices and sites as one-hue ranked bars** (dataviz, impeccable).
- **Kill decoration without function**: Scope's dead knobs, ruler ticks on every card, red ticks on every Studio card (unslop, impeccable, ui-ux).

## Per-style signature (the hero) and chart recipe
| Style | Hero | Line | Fill | Glow | Grid |
|---|---|---|---|---|---|
| Sleek | mirror traffic card, 48 px live number | 2 px monotone | .28→0 | 8 px/.35 | horizontal hairlines 6 % |
| Signal | departure board of live flows plus a ticker | 2 px step | none | none | board row rules |
| Atlas | map plate (neatline, legend, scale bar) over an elevation profile | 1.75 px monotone, upload dashed | hypsometric bands | none | graticule ticks outside the neatline |
| Scope | full-width graticule screen with CH readouts | 1.5 px linear | none | 6 px/.45 | 10×8 dotted graticule |
| Fiber | patch panel, one port per device, strands for flows | 2.5 px strand with a lighter core | .12 wash | only at lit ports | port rail, no h-grid |
| Blueprint | drawing sheet, title block, peak callouts | 1.25 px linear | 45° hatch | none | engineering paper, minor and major |
| Studio | meter bridge (2 VU meters) over device channel strips | 2 px linear | .14→0 | lit LEDs only | linear ladder steps |
| Swiss | one huge live number, small multiples | 3 px / 1 px linear | none | none | 2 px baseline only |
| Root | tmux panes, braille graph, htop bars | braille step | none | none | box-drawing |
| Phosphor | full-width vector CRT trace with an uppercase readout | 1.5 px beam | none | 10 px/.55 + scanlines | dim dotted |

## Tokens
**Base: impeccable's set**, the only one whose contrast and colour-blind checks were computed (all text ≥ 4.5:1, series ≥ 3:1).
**Series colours: dataviz's set**, run through its validator against each surface, all 20 sets passing.
Where the two clash, dataviz wins for series and impeccable wins for chrome.
Swiss and Phosphor stay two-ink styles, so their third series uses dash and weight.

## Rejected
- Glassmorphism and Fira fonts (ui-ux database): generic tell, and Fira does not ship on Windows.
- Persistence trails on scrolling charts (dataviz: they draw a ghost trace). Scope keeps one frozen previous sweep at most.
- Flipping split-flaps on every tick: flip only on change, ≤ 200 ms, none with reduced motion.
