"""Development: the Qt window with demo data, screenshots of each style and
view. Not used by the app.

    LOOKS="Sleek:Light,Root:Dark" TABS="feed,timeline" SIZE=1024x690 \
        OUTDIR=shots python qt/dev_run.py
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
if "MINIWIRESHARK_DATA" not in os.environ:      # never the real settings
    import tempfile
    _tmp = tempfile.mkdtemp(prefix="mw-qt-dev-")
    os.environ["MINIWIRESHARK_DATA"] = os.path.join(_tmp, "data")
    os.environ["MINIWIRESHARK_CONFIG"] = os.path.join(_tmp, "c.json")
import miniwireshark as mw  # noqa: E402
import mw_qt_app as qa
from PySide6 import QtCore, QtGui, QtWidgets
cfg = mw.AppConfig()
if os.environ.get("MW_LANG"):                   # fr / es: shots in that language
    mw.set_locale(os.environ["MW_LANG"])
    cfg.set("general.language", os.environ["MW_LANG"])
cfg.set("appearance.mode", "Modern")
cfg.set("appearance.beginner_mode", os.environ.get("BEG", "0") == "1")
looks = [x.split(":") for x in os.environ.get("LOOKS", "Sleek:Light").split(",")]
tabs = os.environ.get("TABS", "feed").split(",")
def _size(spec):
    """SIZE=1440x900, or SIZE=1024 (the height then follows: 690 for 1024,
    else 5:3); anything else stops with a message."""
    try:
        parts = [int(x) for x in spec.lower().split("x")]
    except ValueError:
        parts = []
    if len(parts) == 1 and parts[0] > 0:
        w = parts[0]
        return w, 690 if w == 1024 else round(w * 5 / 9)
    if len(parts) == 2 and min(parts) > 0:
        return parts[0], parts[1]
    sys.exit(f"dev_run: SIZE must be WIDTH or WIDTHxHEIGHT, got {spec!r}")


W, H = _size(os.environ.get("SIZE", "1440x900"))
cfg.set("appearance.modern_style", looks[0][0]); cfg.set("appearance.theme", looks[0][1])
outdir = os.environ.get("OUTDIR", "shots"); os.makedirs(outdir, exist_ok=True)
_app = QtWidgets.QApplication(sys.argv[:1])
def pump(ms):
    t = time.time() + ms / 1000
    while time.time() < t:
        _app.processEvents(); time.sleep(0.01)
def go():
    win = [w for w in _app.topLevelWidgets() if isinstance(w, qa.Window)][0]
    win.activateWindow(); win.raise_()           # focus rings need it
    if os.environ.get("BEG", "0") == "1":        # the real button, as a user
        win.btn_beginner.click()
    else:
        win.btn_advanced.click()
    win.resize(W, H); pump(300)
    if os.environ.get("IDLE"):                   # the app before Start / Demo
        if os.environ["IDLE"] == "reading":      # the stopped "Last reading" state
            pump(5000)
            win.ctl.demo.stop(); win.ctl.demo = None; win.ctl.data_mode = "live"
        win.stop_capture(); pump(500)
    QtGui.QCursor.setPos(win.mapToGlobal(QtCore.QPoint(W - 5, 5)))  # not over a list
    for style, theme, *ux_ in looks:
        leg = style.startswith("Legacy")        # Legacy:Light[:Old|Modern] = Classic on Qt
        if leg:
            style = ""
            cfg.set("appearance.ux", ux_[0] if ux_ else "Old")
        cfg.set("appearance.mode", "Legacy" if leg else "Modern")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Legacy" if leg else "Modern", style or "Sleek"); win.apply_style(); pump(300); win.resize(W, H); pump(300)
        for tab in tabs:
            if win.beginner_mode and tab not in win.visible_names():
                continue                    # goto() would leave Beginner
            win.goto(tab)
            if tab == "packets":
                pv = win.tabs["packets"]
                if os.environ.get("FOLLOW"):        # as it opens
                    pv.follow.setChecked(True)
                    pump(1500)
                    f = f"{outdir}/{style.split(' ')[0]}-{theme}-follow-{W}.png"
                    win.grab().save(f); print("saved", f, flush=True)
                pv.follow.setChecked(False)
                last = pv.model_.rowCount() - 4
                pv.table.selectRow(last)
                pv.table.scrollTo(pv.model_.index(last, 0))
            if tab == "timeline":
                win.tabs["timeline"].rebuild()
            pump(900)
            f = f"{outdir}/{style.split(' ')[0] or 'Legacy' + (ux_[0] if ux_ else '')}-{theme}-{tab}-{W}.png"
            win.grab().save(f); print("saved", f, flush=True)
    _app.quit()
QtCore.QTimer.singleShot(int(os.environ.get("WAIT", "9000")), go)
os.environ["MW_QT_DEMO"] = "1"
print(qa.run(mw, cfg, None))
