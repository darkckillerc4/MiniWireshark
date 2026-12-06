# V6 Modern on Qt: plan (2026-12-06)

## Decision
The owner chose **option A: a full Qt (PySide6) rewrite of the Modern UI** (2026-12-06 19:51). V6 is the big move.

- Tkinter stays as **Legacy**. It is also the **fallback** whenever Qt is missing, fails to install, or fails to start.
- Qt loads only when someone picks the Modern overall theme. Classic on Qt (a separate thread) is a style pack on the same Qt code, not a second code path.

### Courtroom record (3 subagents: advocate, prosecutor, judge)
- The judge recommended C (a staged Qt window), with B disqualified and A on HOLD.
- The owner overruled it in favour of A.
- The judge's vetoes and the prosecutor's mitigations still apply, listed under "Kept from the courtroom".

### Measured on this PC
Win 11, Python 3.14.7, PySide6 6.12.1, isolated venv, offscreen.
- The PySide6 6.12.1 wheel installs and imports on CPython 3.14.
- A Tk `after()` loop pumped by Qt every 10 ms ran 9–11 ms late.
- A Qt loop pumped by Tk every 8 ms ran p95 0.8 ms late. A worker thread calling Tk produced 0 errors.
- A full Qt rewrite needs neither loop. These measurements only matter for the switch-over moment.

## Architecture (one .py stays the deliverable)
- `QtModernApp`: a new controller written in Qt.
  - It reuses `NetworkModel`, the capture and demo workers (`DemoGenerator`, sinks), the config, the history and every analysis module unchanged.
  - Worker results reach Qt through the existing queues, drained by a `QTimer`. No Tk runs in Modern.
- Entry point: `main()` reads `appearance.mode`.
  - If it is Modern and `import PySide6` succeeds, the Qt app starts.
  - Otherwise the Tk app starts, which is today's code, unchanged.
  - The Settings switch Modern ↔ Legacy restarts the app in the other toolkit and keeps the config and the session.
- Dialogs: one facade (`ui_dialogs`) with Tk and Qt implementations. The ~125 messageboxes and 11 file dialogs go through it.
- DPI: in Modern, skip the early `SetProcessDpiAwareness(1)` so Qt gets per-monitor v2.

## From the repo
- **PySide6-Essentials==6.12.1**
  - Installed only after the user consents, from PyPI, pinned with `--require-hashes`, into a private folder next to the app data. It is never installed system-wide.
  - Offline, or if the install fails, the app falls back to Tk within 3 s.
- **The Modern style pack**, fetched from the repo as today with consent. It is data only (tokens, QSS, painter settings, per-tab compositions). Per the earlier "Modern = extension" decision, it is never code.
- Fonts used by styles (e.g. a mono face for Root/Phosphor), if needed, come from the repo with their licences.

## Who writes what (one writer per region of the .py; merges through git)
| Owner | Region |
|---|---|
| UX thread | `QtModernApp` controller and shell: window, navigation, header, capture bar, Inspector frame, status bar, dialog facade, Modern ↔ Legacy switch |
| This thread (themes) | Qt style engine (`QtStyle`: tokens → QSS + painter), `QtCharts` painter (anti-aliased curves, gradient fills, glow, hairline grids), plates, cards, and the tab views Dashboard, Devices, Alerts, Map, Health, Websites, Connections, Internet hosts |
| UX thread | tab views Happening, Timeline, Packets, Security, Sources, Help |
| Classic-on-Qt thread | Classic style pack (tokens + dense layout preset) on the same shell and tabs, started once the shell runs |

## Kept from the courtroom
- No PyPI traffic before consent. Pinned versions and hashes.
- A control manifest: every control in each Tk tab maps to a Qt control, and CI fails if one is missing. The always-on controls get an explicit check.
- A QTest parity harness. The same demo seed gives the same row keys in the Qt and Tk tabs.
- The greyscale blind test on every tab. Glows and plates never carry meaning alone.
- The one-file EXE is held until LGPL compliance is settled (a notice plus a way to replace Qt, or a one-folder build).

## Order
1. Style engine and chart painter, plus a standalone Dashboard preview in all 10 styles (this thread, now).
2. Shell and controller (UX thread), in parallel.
3. Tabs land on the shell one at a time. Each passes the self-test, the QTest parity check, the control manifest and the greyscale test.
4. Consent install and Tk fallback end to end. Then Classic on Qt.
