"""Fresh start walk: every look, no demo and no capture, every view, Advanced and Beginner, at four window sizes.

check_qt.py starts the demo first, so an error that only the untouched app has (a chart with no time span yet) went unseen; the first
one ended the process. Each look runs in a process of its own: a crash is a failure with the look's name on it, not the end of the run.
Usage: python qt/check_fresh.py [LOOK/THEME ...]      MW_LANG=fr|es for the other languages."""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOOKS = ["Sleek/Light", "Sleek/Dark", "Signal / Voltage/Light", "Signal / Voltage/Dark", "Atlas/Light", "Scope/Dark", "Fiber/Dark",
         "Blueprint/Light", "Studio/Dark", "Swiss/Light", "Root/Dark", "Phosphor/Dark", "Legacy/Light"]
SIZES = [(1440, 900), (1024, 700), (1093, 614), (880, 560)]


def walk(look):
    style, theme = look.rsplit("/", 1)
    tmp = tempfile.mkdtemp(prefix="mw-fresh-")
    os.environ["MINIWIRESHARK_DATA"] = os.path.join(tmp, "d")
    os.environ["MINIWIRESHARK_CONFIG"] = os.path.join(tmp, "c.json")
    os.environ["MW_QT_LEGACY"] = "1"
    sys.path[:0] = [os.path.dirname(HERE), HERE]
    import miniwireshark as mw
    import mw_qt_app as qa
    from PySide6 import QtCore, QtWidgets
    bad = []

    def hook(t, e, tb):
        bad.append(repr(e))
        sys.__excepthook__(t, e, tb)
    sys.excepthook = hook
    cfg = mw.AppConfig()
    mw.set_locale(os.environ.get("MW_LANG", "English"))
    cfg.set("general.language", os.environ.get("MW_LANG", "English"))
    cfg.set("appearance.mode", "Legacy" if style == "Legacy" else "Modern")
    cfg.set("appearance.modern_style", "Sleek" if style == "Legacy" else style)
    cfg.set("appearance.theme", theme)
    app = QtWidgets.QApplication(sys.argv[:1])

    def pump(ms):
        end = time.time() + ms / 1000
        while time.time() < end:
            app.processEvents()
            time.sleep(.01)

    def go():
        try:
            win = [w for w in app.topLevelWidgets() if isinstance(w, qa.Window)][0]
            if win.ctl.data_mode == "demo":
                bad.append("the window started in Demo Mode, so nothing was tested")
            for w, h in SIZES:
                win.resize(w, h)
                for beg in (False, True):
                    win.set_beginner(beg)
                    for name in list(win.tabs):
                        print(f"at {w}x{h} {'beginner' if beg else 'advanced'} {name}", flush=True)
                        win.goto(name)
                        pump(250)
        except Exception as e:                       # noqa: BLE001
            hook(type(e), e, e.__traceback__)
        app.quit()
    QtCore.QTimer.singleShot(3000, go)
    qa.run(mw, cfg, None)
    for b in dict.fromkeys(bad):
        print("FAIL", look, b)
    os._exit(1 if bad else 0)


def main(looks):
    fails = 0
    for look in looks:
        r = subprocess.run([sys.executable, __file__, "--one", look], capture_output=True, text=True, timeout=600)
        steps = [x for x in r.stdout.splitlines() if x.startswith("at ")]
        if r.returncode or not steps:
            fails += 1
            said = [x for x in r.stdout.splitlines() if x.startswith("FAIL")] or [f"FAIL {look}: exit {r.returncode}"]
            print("\n".join(said), "| last step:", steps[-1] if steps else "none")
            print(r.stderr[-1500:])
        else:
            print(f"ok   {look}: {len(steps)} views", flush=True)
    print(f"fresh start walk: {fails} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    if "--one" in sys.argv:
        walk(sys.argv[-1])
    sys.exit(main(sys.argv[1:] or LOOKS))
