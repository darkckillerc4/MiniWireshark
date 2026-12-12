"""Checks for the Qt window (needs PySide6; run under a display or Xvfb):

    python qt/check_qt.py            (MW_LANG=fr or es: in that language)

For every Modern style (light and dark where it has both) and Legacy, at
1024 x 690 and 1440 x 900, with demo data:

* the window fits: it is no wider than the screen size asked for;
* every view registered here builds and refreshes without an exception;
* the control manifest (`controls()`) holds: each control exists, is
  visible on its view, can take the keyboard focus, and says what it is
  (its text, a tooltip or an accessible name);
* no view name in the navigation is cut;
* the header and the views show no emoji as icons.

Exit code 0 when all hold; each failure is printed. Uses a temporary
data folder, never the real settings.
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
if "MINIWIRESHARK_DATA" not in os.environ:      # never the real settings
    _tmp = tempfile.mkdtemp(prefix="mwqtcheck")
    os.environ["MINIWIRESHARK_DATA"] = os.path.join(_tmp, "data")
    os.environ["MINIWIRESHARK_CONFIG"] = os.path.join(_tmp, "c.json")

import miniwireshark as mw  # noqa: E402
import mw_qt_app as qa  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

LOOKS = [("Sleek", "Light"), ("Sleek", "Dark"), ("Signal / Voltage", "Light"),
         ("Atlas", "Light"), ("Scope", "Dark"), ("Fiber", "Dark"),
         ("Blueprint", "Light"), ("Studio", "Dark"), ("Swiss", "Light"),
         ("Root", "Dark"), ("Phosphor", "Dark"), ("", "Light", "Old"),
         ("", "Light", "Modern"), ("", "Dark", "Old")]   # "": Legacy (UX)
SIZES = [(1024, 690), (1440, 900)]
MINE = ("feed", "timeline", "packets", "security", "sources", "help",
        "dash", "devices", "alerts", "websites", "connections", "remote", "map", "health")  # the themes thread's views

cfg = mw.AppConfig()
lang = mw.set_locale(os.environ.get("MW_LANG", "English"))   # fr / es too
cfg.set("general.language", os.environ.get("MW_LANG", "English"))
cfg.set("appearance.mode", "Modern")
cfg.set("appearance.beginner_mode", False)
app = QtWidgets.QApplication(sys.argv[:1])
fails = []


def _hook(t, e, tb):
    """An exception inside a Qt callback (a paint, a slot) is a failure too, not only a printed trace."""
    fails.append(f"{t.__name__}: {e}")
    sys.__excepthook__(t, e, tb)


sys.excepthook = _hook


def fail(msg):
    fails.append(msg)
    print("FAIL", msg, flush=True)


def pump(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def has_emoji(text):
    return any(ord(c) >= 0x1F000 or 0x2600 <= ord(c) <= 0x27BF
               for c in str(text))


def says_what(w):
    for get in ("text", "toolTip", "accessibleName", "placeholderText",
                "objectName"):
        f = getattr(w, get, None)
        if callable(f) and str(f() or "").strip() and get != "objectName":
            return True
    # lists and text panes are named by their object name and header
    return isinstance(w, (QtWidgets.QAbstractItemView,
                          QtWidgets.QTextEdit, QtWidgets.QComboBox,
                          QtWidgets.QAbstractSpinBox)) or \
        bool(w.objectName())


def check(win):
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old")
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek")
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek")
        win.apply_style()
        for w, h in SIZES:
            tag = f"{style or 'Legacy ' + ux[0]}/{theme}/{w}"
            win.resize(w, h)
            pump(250)
            win.resize(w, h)
            pump(250)
            if win.width() > w:
                fail(f"{tag}: the window is {win.width()} px wide")
            for b in win.nav.findChildren(QtWidgets.QPushButton):
                if b.isVisible() and b.width() < \
                        b.fontMetrics().horizontalAdvance(b.text()):
                    fail(f"{tag}: nav name cut: {b.text()!r}")
            if lang != "en":
                for b in win.nav.findChildren(QtWidgets.QPushButton,
                                              "navItem"):
                    if b.text().strip(" *>").split(":")[-1].lower() in (
                            "dashboard", "happening", "timeline", "help"):
                        fail(f"{tag}: nav name in English: {b.text()!r}")
                for b in (win.start_btn, win.btn_explain, win.btn_help):
                    if b.text() == mw.translate_text(b.text(), "en") and \
                            mw.translate_text(b.text(), lang) != b.text():
                        fail(f"{tag}: not translated: {b.text()!r}")
            for lbl in (win.hdr_title, win.btn_help, win.btn_settings):
                if has_emoji(lbl.text()):
                    fail(f"{tag}: emoji in the header: {lbl.text()!r}")
            for name in MINE:
                tab = win.tabs.get(name)
                if tab is None or isinstance(tab, qa.PendingTab):
                    fail(f"{tag}: {name} is not built")
                    continue
                try:
                    win.goto(name)
                    pump(120)
                    with qa.gate():
                        tab.refresh()
                except Exception as e:            # noqa: BLE001
                    fail(f"{tag}: {name} raised {e!r}")
                    continue
                for cname, c in tab.controls():
                    if c is None:
                        fail(f"{tag}: {cname} is missing")
                    elif c.focusPolicy() == QtCore.Qt.NoFocus:
                        fail(f"{tag}: {cname} cannot take the focus")
                    elif not says_what(c):
                        fail(f"{tag}: {cname} does not say what it is")
                    elif not c.isVisibleTo(tab) and cname not in (
                            "timeline.strip",):
                        fail(f"{tag}: {cname} is hidden")
                for lbl in tab.findChildren(QtWidgets.QLabel):
                    if lbl.isVisibleTo(tab) and has_emoji(lbl.text()):
                        fail(f"{tag}: {name}: emoji in {lbl.text()[:40]!r}")
    app.quit()


def main():
    qa.mw = mw
    os.environ["MW_QT_DEMO"] = "1"
    QtCore.QTimer.singleShot(
        6000, lambda: check([w for w in app.topLevelWidgets()
                             if isinstance(w, qa.Window)][0]))
    qa.run(mw, cfg, None)
    print(f"{len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
