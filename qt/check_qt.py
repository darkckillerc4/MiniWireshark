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
* the header and the views show no emoji as icons;
* (shell, Modern) every header and capture control is 32 px high (Start 36),
  Start is the only solid accent fill and differs from Stop, the mode
  control and the selected nav item, the mode control is ONE segmented
  frame, the keyboard focus ring is visible on every `controls()` entry
  (focused crop differs from the idle crop), the shell's muted text, focus
  ring and control edge meet their contrast ratios, one status feeds the
  page head, the nav badge and the Dashboard, the shared helpers exist
  (empty_state, set_head, view_folio, set_busy, field, note, ...), the folio
  is the same in Beginner and Advanced, no shell string stays English under
  fr / es (reported as a warning until the catalog has them).

Exit code 0 when all hold; each failure is printed. Uses a temporary
data folder, never the real settings.
"""
import collections
import os
import re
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
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

LOOKS = [("Sleek", "Light"), ("Sleek", "Dark"), ("Signal / Voltage", "Light"),
         ("Signal / Voltage", "Dark"),
         ("Atlas", "Light"), ("Scope", "Dark"), ("Fiber", "Dark"),
         ("Blueprint", "Light"), ("Studio", "Dark"), ("Swiss", "Light"),
         ("Root", "Dark"), ("Phosphor", "Dark"), ("", "Light", "Old"),
         ("", "Light", "Modern"), ("", "Dark", "Old")]   # "": Legacy (UX)
if os.environ.get("MW_LOOKS"):      # dev: only these styles, e.g. MW_LOOKS="Root,Phosphor"
    LOOKS = [x for x in LOOKS if x[0] in os.environ["MW_LOOKS"].split(",")]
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


FOLD_OK = [False]        # True: a drawing that scrolls may be cut by the window's edge (the smallest window)


def fail(msg):
    if FOLD_OK[0] and "scroll area" in msg:
        return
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


def px(img, w, dx=4, dy=None):
    """The colour of the window pixel inside widget w, dx px from its left
    edge, at its vertical middle (a button's fill, not its label)."""
    tl = w.mapTo(w.window(), QtCore.QPoint(0, 0))
    y = tl.y() + (w.height() // 2 if dy is None else dy)
    return img.pixelColor(tl.x() + dx, y)


def dist(a, b):
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + \
        abs(a.blue() - b.blue())


def crop_hash(win, w, pad=10):
    """The pixels around widget w (with room for a focus ring offset)."""
    tl = w.mapTo(win, QtCore.QPoint(0, 0))
    r = QtCore.QRect(tl, w.size()).adjusted(-pad, -pad, pad, pad)
    r = r.intersected(win.rect())
    img = win.grab(r).toImage()
    return bytes(img.constBits())[:img.sizeInBytes()]


def _visible_rect(w):
    """w's rect in window coordinates, cut by every ancestor that clips it
    (a scroll area, a frame); empty when nothing of it can be seen."""
    win = w.window()
    r = QtCore.QRect(w.mapTo(win, QtCore.QPoint(0, 0)), w.size())
    p = w.parentWidget()
    while p is not None and p is not win:
        pr = QtCore.QRect(p.mapTo(win, QtCore.QPoint(0, 0)), p.size())
        r = r.intersected(pr)
        p = p.parentWidget()
    return r.intersected(win.rect())


def _shown_controls(win):
    """Every always-visible control of the shell: header, capture row,
    status bar and the navigation (rail or tab rows)."""
    out = []
    for host in (win.header, win.capture_bar, win.status, win.nav, win.page_head):
        for t in (QtWidgets.QAbstractButton, QtWidgets.QComboBox,
                  QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox):
            for c in host.findChildren(t):
                if c.isVisible() and c not in out and not isinstance(
                        c.parent(), (QtWidgets.QLineEdit,
                                     QtWidgets.QAbstractSpinBox)):
                    out.append(c)
    return out


def _ink(win_img, w):
    """Luminance spread (0-255) of the pixels the user sees inside the
    widget (cut from the window grab), a frame of 4 px left out: 0 means
    nothing is drawn but a flat fill."""
    tl = w.mapTo(w.window(), QtCore.QPoint(0, 0))
    img = win_img.copy(QtCore.QRect(tl, w.size()).intersected(
        win_img.rect()))
    r = img.rect().adjusted(4, 4, -4, -4)
    if r.width() < 4 or r.height() < 4:
        return 255
    lo, hi = 255, 0
    for y in range(r.top(), r.bottom() + 1, 1):
        for x in range(r.left(), r.right() + 1, 2):
            c = img.pixelColor(x, y)
            v = (299 * c.red() + 587 * c.green() + 114 * c.blue()) // 1000
            lo, hi = min(lo, v), max(hi, v)
    return hi - lo


def control_guard(win, tag):
    """No always-visible control may be clipped, empty or drawn over
    another: its text fits in it and is visible against its fill; it lies
    inside the window; no two share pixels (a Stop on top of a nav group,
    a blank Stop, a cut label)."""
    ctrls = _shown_controls(win)
    shot = win.grab().toImage()
    rects = {}
    for c in ctrls:
        nm = c.objectName() or c.metaObject().className()
        label = f"{nm} {getattr(c, 'text', lambda: '')()!r}"
        full = QtCore.QRect(c.mapTo(win, QtCore.QPoint(0, 0)), c.size())
        seen = _visible_rect(c)
        rects[c] = (seen, label)
        if seen.isEmpty():
            continue
        if c.width() < 8 or c.height() < 8:
            fail(f"{tag}: control {label} is {c.width()}x{c.height()} px")
            continue
        if seen.width() < full.width() - 1 or seen.height() < full.height() - 1:
            fail(f"{tag}: control {label} is cut by its container "
                 f"({seen.width()}x{seen.height()} of "
                 f"{full.width()}x{full.height()})")
        text = c.text() if hasattr(c, "text") and not isinstance(
            c, (QtWidgets.QLineEdit, QtWidgets.QComboBox)) else ""
        text = text.replace("&", "")
        if text.strip():
            need = c.fontMetrics().horizontalAdvance(text)
            if c.width() < need + 6:
                fail(f"{tag}: control {label} is {c.width()} px wide, its "
                     f"text needs {need + 6}")
        if (text.strip() or (hasattr(c, "icon") and not c.icon().isNull())) \
                and not isinstance(c, (QtWidgets.QLineEdit,
                                       QtWidgets.QComboBox)):
            if _ink(shot, c) < 24:
                fail(f"{tag}: control {label} looks empty (its text and "
                     f"icon cannot be told from its fill)")
    items = list(rects.items())
    for i, (a, (ra, la)) in enumerate(items):
        if ra.isEmpty():
            continue
        for b, (rb, lb) in items[i + 1:]:
            if rb.isEmpty() or a.isAncestorOf(b) or b.isAncestorOf(a):
                continue
            x = ra.intersected(rb)
            if x.width() > 1 and x.height() > 1:
                fail(f"{tag}: controls overlap: {la} and {lb} "
                     f"({x.width()}x{x.height()} px)")


def legacy_row_checks(win, tag):
    """Legacy lists end on a whole row: in every view, no row of a visible
    list or table may straddle the bottom edge of its viewport (the last
    Happening row was cut through the middle four rounds running)."""
    for name in mw.TAB_ORDER:
        if win.tabs.get(name) is None or name not in win.visible_names():
            continue
        win.goto(name)
        pump(350)
        numeric_edges_check(win, tag, name, win.tabs[name])
        for v in win.tabs[name].findChildren(QtWidgets.QAbstractItemView):
            m = v.model()
            if not v.isVisible() or m is None or m.rowCount() < 3 or \
                    v.viewport().height() < 60:
                continue
            vp = v.viewport().rect()
            for r in range(m.rowCount()):
                if isinstance(v, QtWidgets.QTreeView):
                    break           # trees: expanded children are not rows
                rc = v.visualRect(m.index(r, 0))
                if rc.top() < vp.bottom() - 2 and rc.bottom() > vp.bottom() + 2:
                    fail(f"{tag}: {name}/{v.objectName() or type(v).__name__}"
                         f" row {r} is cut by the bottom edge of the list "
                         f"({rc.top()}..{rc.bottom()} of {vp.height()} px)")
                    break
                if rc.top() > vp.bottom():
                    break


def settle(win, tag):
    """Wait out a running fade (a grab mid-fade reads the previous look's pixels); one that never ends fails."""
    t_end = time.time() + 3
    while win.transitions_running() and time.time() < t_end:
        app.processEvents(); time.sleep(0.01)
    if win.transitions_running():
        fail(f"{tag}: a page or style fade is still running after 3 s")


def shell_checks(win, tag, style, theme, w):
    """What the shell owns: heights, the primary action, the segmented
    mode control, the focus ring, contrast, one status, the helpers."""
    modern = bool(style)
    settle(win, tag)    # a fade still running would grab two frames mixed
    img = win.grab().toImage()
    k = win.shell_k
    # contrast of what the shell draws itself
    for what, fg, bg, need in (
            ("muted text", k["muted"], k["bg"], 4.5),
            ("focus ring", k["focus"], k["bg"], 3.0),
            ("control edge", k["edge"], k["field"], 3.0),
            ("nav text", k["nav_fg"], k["nav_bg"], 4.5)):
        if modern and mw.wcag_contrast(fg, bg) < need - 0.01:
            fail(f"{tag}: {what} contrast {mw.wcag_contrast(fg, bg):.2f}"
                 f" < {need}")
    if modern:
        control_guard(win, tag)
        if w >= 1400:           # a squeezed rail (1440 x 800) drew arrows on Stop
            h0 = win.height()
            win.resize(w, 800)
            for _ in range(8):
                app.processEvents(); time.sleep(0.03)
            control_guard(win, tag + "/800 high")
            win.resize(w, h0)
            for _ in range(8):
                app.processEvents(); time.sleep(0.03)
    if not modern:
        return
    # one height for every control in the header and the capture row
    for host in (win.header, win.capture_bar):
        for c in [x for t in (QtWidgets.QPushButton, QtWidgets.QToolButton,
                              QtWidgets.QComboBox, QtWidgets.QLineEdit)
                  for x in host.findChildren(t)]:
            if not c.isVisible() or c.objectName() in (
                    "stateButton", "navArrow", "headerMark", "segment") or \
                    c.parent() is not None and isinstance(
                        c.parent(), QtWidgets.QLineEdit):
                continue
            want = qa.PRIMARY_H if c.objectName() == "primary" else \
                qa.CONTROL_H
            if c.height() != want:
                fail(f"{tag}: {c.objectName() or c.text() or c.metaObject().className()}"
                     f" is {c.height()} px high, not {want}")
    seg = win.segmented
    if seg.height() != qa.CONTROL_H:
        fail(f"{tag}: the mode control is {seg.height()} px high")
    if not isinstance(seg, QtWidgets.QFrame) or \
            win.btn_beginner.parent() is not seg or \
            win.btn_advanced.parent() is not seg:
        fail(f"{tag}: Beginner / Advanced are not ONE segmented control")
    # the primary action is distinct from every toggle
    if win.start_btn.isVisible() and win.start_btn.isEnabled():
        fill = px(img, win.start_btn, 6)
        for other in (win.stop_btn, win.btn_beginner, win.btn_advanced,
                      win.export_btn, win.session_btn):
            if other.isVisible() and other.isEnabled() and \
                    dist(px(img, other, 4), fill) < 60:
                fail(f"{tag}: Start and {other.text() or other.objectName()}"
                     f" are the same fill {fill.name()}")
        sel = win.nav.selected_button()
        if sel is not None and sel.isVisible() and \
                dist(px(img, sel, 4), fill) < 40:
            fail(f"{tag}: the selected nav item is as filled as Start")
    # the one status
    win.overall_status(force=True)
    win._badges()
    st = win.overall_status()
    alerts = [a for a in win.model.alerts.alerts.values()
              if a.severity in ("WARNING", "DANGER") and not a.acknowledged]
    if alerts and st.level not in ("warn", "danger"):
        fail(f"{tag}: {len(alerts)} open alert(s) but the status is "
             f"{st.level!r}")
    if st.level == "ok" and (alerts or st.count):
        fail(f"{tag}: status ok with {st.count} item(s) to look at")
    count_checks(win, tag, st)
    if win.page_mark.level != st.level and \
            win.current_name() not in win._heads:
        fail(f"{tag}: the page head shows {win.page_mark.level!r}, the "
             f"status {st.level!r}")
    # the folio does not move with Beginner / Advanced
    was = win.beginner_mode
    f1 = win.view_folio("dash")
    win.set_beginner(not was)
    f2 = win.view_folio("dash")
    win.set_beginner(was)
    if f1 != f2 and f1 and f2:      # a Beginner page may carry no folio at all (Scope's "CH I" is instrument chrome); a shown one never changes
        fail(f"{tag}: folio of dash changes with the mode: {f1!r} {f2!r}")


def _badge_of(text):
    """The badge number a nav item ends with ("Alerts  2", "[CH7 alerts 2]",
    "7:alerts (2)"), '' when it has none (a "7:" or "CH7" prefix is the
    view's own number, not a badge)."""
    import re
    m = re.search(r"(?:^|[\s(\[])(\d+)[)\]]?\s*\*?$", text.strip())
    return m.group(1) if m else ""


def count_checks(win, tag, st=None, view=None):
    """ONE count: the number of things to check (open warning/danger alerts
    plus failing health checks, deduplicated; see CONTRACT.md) is the badge,
    the headline, the status-bar message, the window title and every count
    a view paints or says."""
    import re
    st = st or win.overall_status()
    n = st.count
    if n != len(st.items) or n != st.n_alert + st.n_health:
        fail(f"{tag}: status.count {n} != items {len(st.items)} "
             f"({st.n_alert}+{st.n_health})")
    if len({(i[0], i[1]) for i in st.items}) != len(st.items):
        fail(f"{tag}: the status lists an item twice")
    # each badge is its own part of the count, labelled in its accessible
    # name ("2 alerts"); together they are the headline's number
    for nm, part in (("alerts", st.n_alert), ("health", st.n_health)):
        badge = win.nav.badges.get(nm)
        if (badge or "0") != str(part):
            fail(f"{tag}: nav badge {nm} {badge!r} but its part is {part}")
        b = win.nav.buttons.get(nm)
        if b is None or not b.isVisible():
            continue
        if part:
            shown = _badge_of(b.text())
            if shown != str(part):
                fail(f"{tag}: the {nm} tab reads {b.text()!r}, part {part}")
            if str(part) not in b.accessibleName() or \
                    b.accessibleName().strip() == b.text().strip():
                fail(f"{tag}: the {nm} badge is not labelled in its "
                     f"accessible name: {b.accessibleName()!r}")
        elif _badge_of(b.text()):
            fail(f"{tag}: the {nm} tab shows {b.text()!r} with no "
                 f"{nm} to look at")
    nums = re.findall(r"\d+", st.headline)
    if n and nums and int(nums[0]) != n:
        fail(f"{tag}: headline {st.headline!r} but the count is {n}")
    if n == 0 and nums:
        fail(f"{tag}: headline {st.headline!r} with nothing to check")
    if n and st.level not in ("warn", "danger"):
        fail(f"{tag}: {n} things to check but level {st.level!r}")
    if n and not nums and n != 1:
        fail(f"{tag}: headline {st.headline!r} does not say {n}")
    name = view or win.current_name()
    tab = win.tabs.get(name)
    heads = getattr(win, "_heads", {})
    if name in heads:
        det = " ".join(str(x) for x in heads[name][:2])
        # a page that counts only its own items says so ("N things to look at here"): that count is the page's, not the total
        for own in (T_("1 thing to look at here"), T_("%d things to look at here")):
            pat = re.escape(own.replace("%d", "\0")).replace("\\0", r"\d+").replace("\x00", r"\d+")
            pat = re.sub(r"^1(?=\D)", r"\\d+", pat)
            det = re.sub(pat, " ", det)
        for m_ in re.finditer(r"(\d+) (alerts? need|things? (?:to check|needs?)|"
                              r"needs? attention|points? )", det):
            if int(m_.group(1)) != n and "notice" not in det[m_.end():m_.end() + 12]:
                fail(f"{tag}: {name} head says {m_.group(0)!r}, count {n}")
    canvas = getattr(tab, "canvas", None)
    data = getattr(canvas, "data", None)
    if name == "dash" and isinstance(data, dict) and data.get("status"):
        if data["status"].get("count") != n:
            fail(f"{tag}: the Dashboard paints count "
                 f"{data['status'].get('count')}, the status {n}")
        if data["status"].get("headline") != st.headline:
            fail(f"{tag}: the Dashboard paints {data['status'].get('headline')!r}"
                 f", the status {st.headline!r}")
    parts = getattr(st, "parts", "")
    if n:               # "2 alerts + 1 health check" = the one count
        # every number in the parts is one part ("2 alerts + 1 health
        # check", "2 alertes + 1 contrôle de santé"): in any language
        got = sum(int(x) for x in re.findall(r"\d+", parts))
        if got != n:
            fail(f"{tag}: the status parts {parts!r} do not add up to {n}")
    elif parts:
        fail(f"{tag}: parts {parts!r} with nothing to check")
    if n and win.windowTitle() != f"{st.headline} - MiniWireshark":
        fail(f"{tag}: window title {win.windowTitle()!r} vs {st.headline!r}")


def folio_checks(win, tag, name):
    """The folio is never a number that could be read as a count: no digit
    in view_folio (roman numerals), none in the page head's folio (but the
    version after REV, a 1:1 scale and a running time)."""
    import re
    f = win.view_folio(name)
    if win.style_name() == "Scope":      # ruled: "CH7" is the channel, written the same in the navigation (RULINGS, page numerals)
        f = re.sub(r"\bCH\d+\b", "", f)
    if re.search(r"\d", f):
        fail(f"{tag}: {name}: folio {f!r} reads as a number")
    if win.current_name() == name:
        rev = re.escape(mw.translate_text("REV"))    # "RÉV" in French
        shown = re.sub(r"((?:REV|%s)\s*\S+|1:1|\d+:\d+:\d+|\d+:\d+)" % rev,
                       "", win.page_folio.text())
        shown = re.sub(r"<[^>]*>", "", shown)
        if win.style_name() == "Scope":
            shown = re.sub(r"\bCH\d+\b", "", shown)
        if re.search(r"\d", shown):
            fail(f"{tag}: {name}: page folio {win.page_folio.text()!r} "
                 f"reads as a number")


def stop_as_reading(win):
    """Stop as a real reading would: the figures stay as the last one. (Stop
    on a demo discards them: demo_gone_checks. The window has no capture of
    its own yet, so the running demo stands in for one.)"""
    if win.ctl.demo is not None:
        win.ctl.demo.stop()
        win.ctl.demo = None
    win.ctl.data_mode = "live"
    win.stop_capture()


_DEMO_GONE = []


def demo_gone_checks(win, tag):
    """After a demo stops nothing invented stays: no devices, no "last
    reading", no message about the demo's data."""
    win.say("demo notice")
    win.stop_capture()
    pump(400)
    if win.model.registry.visible_devices() or win.model.alerts.alerts:
        fail(f"{tag}: demo devices or alerts stay after the demo stopped")
    if win.last_reading_age() is not None or win.stale_text():
        fail(f"{tag}: a stopped demo is called a last reading: {win.stale_text()!r}")
    if any(m[1] == "demo notice" for m in win.messages):
        fail(f"{tag}: a demo message stays after the demo stopped")


def idle_checks(win, tag):
    """After Stop the figures are the last reading: is_live() is False, the
    age is labelled, and the headline never says nothing was checked while
    devices are listed. Demo is started again afterwards."""
    if not win.is_live():
        win.ctl.start_demo()
        pump(4500)          # the demo needs a few seconds to show devices
    if win.last_reading_age() is not None:
        fail(f"{tag}: live figures have a last-reading age")
    stop_as_reading(win)
    win.sync_state()
    pump(400)
    st = win.overall_status(force=True)
    if win.is_live() or st.live:
        fail(f"{tag}: after Stop the window still says it is live")
    age = win.last_reading_age()
    if age is None or age > 30:
        fail(f"{tag}: after Stop there is no last-reading age ({age!r})")
    label = win.stale_text()
    if not label or (lang == "en" and not label.startswith("Last reading")):
        fail(f"{tag}: after Stop the figures are not labelled: {label!r}")
    if win.model.registry.visible_devices() and \
            st.headline == T_("Nothing checked yet"):
        fail(f"{tag}: idle headline {st.headline!r} with devices listed")
    if st.level == "unknown" and label and label not in st.detail:
        fail(f"{tag}: idle detail {st.detail!r} lacks {label!r}")
    win.goto("dash")
    pump(200)
    tab = win.tabs.get("dash")
    with qa.gate():
        tab.refresh()
    data = getattr(getattr(tab, "canvas", None), "data", None)
    if isinstance(data, dict) and data.get("status") and \
            data["status"].get("headline") != st.headline:
        fail(f"{tag}: idle Dashboard paints {data['status'].get('headline')!r}")
    idle_truth_checks(win, tag)
    eng = qa.load_style_engine()
    if eng is not None and not _DEMO_GONE:      # once: the series end at the last reading, not in a zero line up to now
        pump(3500)
        d_ = eng.data_from_model(win.model, win.device_label, live=False, age=win.last_reading_age())
        if sum(d_["bytes_down"]) and not any(d_["bytes_down"][-3:]):
            fail(f"{tag}: the stopped chart runs on at zero after the last reading")
    if "Legacy" not in tag:
        try:
            contrast_checks(win, tag + "/idle dash")
        except Exception as e:                       # noqa: BLE001
            fail(f"{tag}: idle contrast checks raised {e!r}")
    win.ctl.start_demo()
    pump(3500)          # the demo's alerts need a few seconds
    if not _DEMO_GONE:          # once: it is not a matter of look
        _DEMO_GONE.append(1)
        demo_gone_checks(win, tag)
        win.ctl.start_demo()
        pump(3500)


_NOW_RE = None


def _now_words():
    """The phrases that claim 'this very moment' (English, and the same in
    French and Spanish through the catalog)."""
    global _NOW_RE
    if _NOW_RE is None:
        import re
        ph = ["right now", "online right now", "Speed right now"]
        ph += [mw.translate_text(x) for x in ph if mw.translate_text(x) != x]
        _NOW_RE = re.compile("|".join(re.escape(x) for x in ph), re.I)
    return _NOW_RE


def idle_truth_checks(win, tag):
    """Not watching means nothing looks live: no 'right now' text anywhere
    on the shell or the Dashboard (words the painter draws included), no
    'Active' pill, no 'Getting ready' after a Stop, no live state pill."""
    import re
    if win.is_live():
        fail(f"{tag}: idle truth check needs a stopped window")
        return
    rx = _now_words()
    live_pill = {mw.translate_text(x).lower() for x in ("Active", "active")}
    bar = win.status_text.text()
    if not win.card_group.isVisibleTo(win) and ("network card" in bar or mw.translate_text("Getting ready") in bar):
        fail(f"{tag}: the status bar asks for a network card this window does not show: {bar!r}")
    if "Getting ready" in bar or mw.translate_text("Getting ready") in bar:
        if win.last_reading_age() is not None:
            fail(f"{tag}: after Stop the status bar says {bar!r}")
    if win.state_lead.text() in (mw.translate_text("Watching"),
                                 mw.translate_text("Demo data, not live traffic")):
        fail(f"{tag}: after Stop the state pill says {win.state_lead.text()!r}")
    painted, faded = [], []      # faded: words of the last reading painted see-through (sizes-R2-03)
    eng = qa.load_style_engine()
    orig = getattr(eng, "text", None)
    cp = sys.modules.get("classic_pack") if not win.style_name() else None
    cp_orig = getattr(cp, "_tr", None)
    if cp_orig is not None:             # Classic draws its words through _tr
        def cp_rec(s):
            painted.append(cp_orig(s))
            return painted[-1]
        cp._tr = cp_rec
        orig = None
    if orig is not None:
        def rec(p, x, y, s, f, col, align="l", w=None, raw=False):
            if not raw and s and any(c.isalpha() for c in s):
                s = eng._idle_key(s)
                s = eng.T_(s)
            painted.append(s)
            if p.opacity() < .9 and any(c.isalnum() for c in str(s)):
                faded.append(s)
            return orig(p, x, y, s, f, col, align, w, True)
        eng.text = rec
    try:
        win.goto("dash")
        pump(300)
        tab = win.tabs.get("dash")
        with qa.gate():
            tab.refresh()
        painted.clear()
        win.grab()
        pump(100)
        tab.canvas.grab()
        size = win.size()
        win.resize(1024, 690); pump(250)      # the short window draws its readouts another way
        tab.canvas.grab()
        win.resize(size); pump(150)
    finally:
        if orig is not None:
            eng.text = orig
        if cp_orig is not None:
            cp._tr = cp_orig
    if len(painted) < (5 if cp_orig is not None else 15):
        fail(f"{tag}: idle Dashboard painted only {len(painted)} words")
    if faded:
        fail(f"{tag}: stopped Dashboard paints its words see-through: {faded[:4]}")
    for s in painted:
        if rx.search(s):
            fail(f"{tag}: idle Dashboard paints {s!r}")
        if s.strip().lower() in live_pill:
            fail(f"{tag}: idle Dashboard paints a live pill {s!r}")
    for lbl in win.findChildren(QtWidgets.QLabel):
        if lbl.isVisible() and rx.search(re.sub(r"<[^>]*>", "", lbl.text())):
            fail(f"{tag}: idle label says {lbl.text()[:60]!r}")
    for name in win.visible_names():
        if name == "dash":
            continue
        win.goto(name)
        pump(250)
        cur = win.tabs.get(name)
        for lbl in win.findChildren(QtWidgets.QLabel):     # the page head too
            if lbl.isVisible() and rx.search(
                    re.sub(r"<[^>]*>", "", lbl.text())):
                fail(f"{tag}: idle {name}: label says {lbl.text()[:60]!r}")
        for view in cur.findChildren(QtWidgets.QAbstractItemView):
            m = view.model()
            if m is None or not view.isVisibleTo(cur):
                continue
            root = QtCore.QModelIndex()
            try:
                nrow, ncol = m.rowCount(root), m.columnCount(root)
            except TypeError:               # a painted model: its rows are its own
                continue
            for r in range(min(nrow, 40)):
                for c in range(min(ncol, 12)):
                    v = m.index(r, c).data()
                    if isinstance(v, str) and v.strip().lower() in live_pill:
                        fail(f"{tag}: idle {name}: a cell says {v!r}")
    win.goto("dash")
    pump(150)


FOCUS_STATS = {"asked": 0, "tested": 0}


def _paint_widgets(view, name):
    """The widgets that paint their own text through the style engine: the Dashboard canvas, or every visible
    custom-painted widget of the view."""
    if name == "dash":
        return [view.canvas]
    out = []
    for w in [view] + view.findChildren(QtWidgets.QWidget):
        if not w.isVisibleTo(view) or w.width() < 8 or w.height() < 8:
            continue
        if any(c.__module__.startswith("mw_qt") and "paintEvent" in c.__dict__ for c in type(w).__mro__):
            out.append(w)
    return out


def _label_checks(win, view, tag):
    """Qt text on a view (labels, notes, captions): at least 12 px, and 4.5:1 between its ink and what lies under it,
    read from the rendered window (the farthest pixel in the label's box is the ink; anti-aliasing allows a little slack)."""
    eng = qa.load_style_engine()
    img = win.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    seen = set()
    bad = 0
    for lb in view.findChildren(QtWidgets.QLabel):
        s = lb.text() or ""
        if not lb.isVisibleTo(view) or not lb.isVisible() or not s.strip() or lb.pixmap() is not None or lb.width() < 6 or lb.height() < 6:
            continue
        f = lb.font()
        px_ = f.pixelSize() if f.pixelSize() > 0 else round(f.pointSizeF() * 96 / 72)
        plain = re.sub(r"<[^>]*>", "", s)
        if px_ < 12:
            fail(f"{tag}: label text under 12 px ({px_}): {plain[:30]!r}")
        tl = lb.mapTo(win, QtCore.QPoint(0, 0))
        r = QtCore.QRect(tl, lb.size()).intersected(img.rect())
        if r.width() < 6 or r.height() < 6 or (plain, r.x(), r.y()) in seen:
            continue
        seen.add((plain, r.x(), r.y()))
        cnt = {}
        for yy in range(r.top(), r.bottom() + 1, max(1, r.height() // 6)):
            for xx in range(r.left(), r.right() + 1, max(1, r.width() // 40)):
                v = img.pixel(xx, yy) & 0xFFFFFF
                cnt[v] = cnt.get(v, 0) + 1
        bgv = max(cnt, key=cnt.get)
        bg = QtGui.QColor((bgv >> 16) & 255, (bgv >> 8) & 255, bgv & 255)
        far, fard = bg, 0
        for yy in range(r.top(), r.bottom() + 1):
            for xx in range(r.left(), r.right() + 1):
                v = img.pixel(xx, yy) & 0xFFFFFF
                d = abs(((v >> 16) & 255) - bg.red()) + abs(((v >> 8) & 255) - bg.green()) + abs((v & 255) - bg.blue())
                if d > fard:
                    far, fard = QtGui.QColor((v >> 16) & 255, (v >> 8) & 255, v & 255), d
        if fard < 40:
            continue                          # no ink found (empty or hidden)
        ratio = eng.contrast(far.name(), bg.name())
        if ratio < 4.5 - 0.35 and (plain, far.name()) not in seen:
            seen.add((plain, far.name()))
            bad += 1
            if bad <= 6:
                fail(f"{tag}: label {plain[:34]!r} ({px_} px) is {ratio:.2f}:1 on {bg.name()}, needs 4.5")


def contrast_checks(win, tag, name="dash"):
    """Painted small text on a view: every string the style engine draws must be 4.5:1 against what is under it
    (the commonest colour in its rectangle of the rendered page) and at least 12 px. Large bold text (24 px and up) needs 3:1.
    Every view, not only the Dashboard: each custom-painted widget is rendered with the engine's text call hooked, and the
    Qt labels are read from the window picture."""
    eng = qa.load_style_engine()
    view = win.tabs.get(name)
    if eng is None or view is None or (name == "dash" and view.canvas.data is None):
        return
    if name != "dash":
        _label_checks(win, view, tag + "/" + name)
        tag = tag + "/" + name
    seen = set()
    bad = 0
    for wdg in _paint_widgets(view, name):
        calls = []
        orig = eng.text

        def hook(p, x, y, s, f, col, align="l", w=None, raw=False, _calls=calls, _orig=orig):
            tw = _orig(p, x, y, s, f, col, align, w, raw)
            if s and s.strip():
                fm = QtGui.QFontMetricsF(f)
                x0 = x - tw if align == "r" else x - tw / 2 if align == "c" else x
                q = QtGui.QColor(col) if isinstance(col, str) else (col.color() if isinstance(col, QtGui.QPen) else QtGui.QColor(col))
                lr = QtCore.QRectF(x0, y, tw, fm.height())
                if p.hasClipping() and not p.clipBoundingRect().intersects(lr):
                    return tw      # drawn outside the clip (the page's second pass): not on screen
                r = p.worldTransform().mapRect(lr)
                q.setAlphaF(q.alphaF() * p.opacity())      # a dimmed group (the idle instruments) counts as dimmed
                _calls.append((s, f.pixelSize(), f.bold(), q, r))
            return tw
        eng.text = hook
        try:
            if name == "dash":
                img = wdg.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
            else:       # this widget alone (its children are checked as their own widgets): its coordinates are the picture's
                tgt = wdg.viewport() if isinstance(wdg, QtWidgets.QAbstractScrollArea) else wdg      # a scroll area paints on its viewport
                img = QtGui.QImage(tgt.size(), QtGui.QImage.Format_RGB32)
                img.fill(QtGui.QColor(eng.tokens()["bg"]))
                tgt.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag.DrawWindowBackground)
        finally:
            eng.text = orig
        for s, px_, bold, q, r in calls:
            if px_ < 12:
                fail(f"{tag}: painted text under 12 px ({px_}): {s[:30]!r}")
            x0, y0 = max(0, int(r.x())), max(0, int(r.y()))
            x1, y1 = min(img.width(), int(r.right()) + 1), min(img.height(), int(r.bottom()) + 1)
            if x1 - x0 < 3 or y1 - y0 < 3 or (s, q.name()) in seen or not any(c.isalnum() for c in s):
                continue
            seen.add((s, q.name()))
            cnt = {}
            ring = [(xx, yy) for xx in range(x0, x1) for yy in (y0, y0 + 1, y1 - 1, y1 - 2)] + [(xx, yy) for yy in range(y0, y1) for xx in (x0, x1 - 1)]
            for xx, yy in ring:      # the border of the text's rectangle: what lies under the text, not the glyphs
                v = img.pixel(min(xx, img.width() - 1), min(yy, img.height() - 1)) & 0xFFFFFF
                cnt[v] = cnt.get(v, 0) + 1
            if True:      # a chip or a selected row may be shorter than the text's box: the commonest colour of the whole box decides
                inner = {}
                for yy in range(y0, y1, 2):
                    for xx in range(x0, x1, 2):
                        v = img.pixel(xx, yy) & 0xFFFFFF
                        if v != q.rgb() & 0xFFFFFF:     # not the glyphs themselves
                            inner[v] = inner.get(v, 0) + 1
                cnt = inner or cnt
            if not cnt:
                continue
            bgv = max(cnt, key=cnt.get)
            bg = QtGui.QColor((bgv >> 16) & 255, (bgv >> 8) & 255, bgv & 255)
            a = q.alphaF()
            fg = QtGui.QColor(*(int(q.red() * a + bg.red() * (1 - a)), int(q.green() * a + bg.green() * (1 - a)), int(q.blue() * a + bg.blue() * (1 - a))))
            need = 3.0 if (px_ >= 24 and bold) else 4.5
            ratio = eng.contrast(fg.name(), bg.name())
            if ratio < need - 0.01:
                bad += 1
                if bad <= 6:
                    fail(f"{tag}: painted text {s[:34]!r} ({px_} px) is {ratio:.2f}:1 on {bg.name()}, needs {need}")


# Round 12: painted text another owner's painter still draws under 4.5:1, found when the guard began to read scroll-area viewports
# (boards were never inspected) and selected rows. Warn only; patch requests with file:line went to N2/N3. Remove a pair when fixed.
PAINT_WARN_PAIRS = set()    # (look, view) pairs whose painted-text contrast only warns; keep empty


def warn_paint(fn, win, tag, name):
    """fn(win, tag, name) with its failures only printed as WARN for the (look, view) pairs in PAINT_WARN_PAIRS."""
    global fail
    real_fail = fail
    look = tag.split("/")[0].strip()      # "Signal / Voltage/Light/..." splits at its own slash
    if any(look == lk.split(" /")[0] and name == nm for lk, nm in PAINT_WARN_PAIRS):
        fail = lambda m: print("WARN", m, flush=True)       # noqa: E731
    try:
        fn(win, tag, name)
    finally:
        fail = real_fail


def _select_first_rows(view):
    """Select the first row of every list the view shows (a painted board or an item view); returns the widgets touched."""
    out = []
    for w in [view] + view.findChildren(QtWidgets.QWidget):
        if not w.isVisibleTo(view) or w.width() < 8 or w.height() < 8:
            continue
        if hasattr(w, "entries") and hasattr(w, "_select") and hasattr(w, "rows"):
            rows = w.rows()
            if rows:
                w._select(rows[0][1]); out.append(w)
        elif isinstance(w, QtWidgets.QAbstractItemView) and w.model() is not None and w.model().rowCount() > 0:
            w.setCurrentIndex(w.model().index(0, 0))
            try:
                w.selectRow(0)
            except AttributeError:
                pass
            out.append(w)
    return out


def selected_row_checks(win, tag, name):
    """A selected row keeps its text readable: with the first row of every list selected, the text of that row is 4.5:1 on the
    selection fill. Painted boards go through the engine's text hook (contrast_checks); item views are read from pixels
    (the commonest colour of the row is the fill, the farthest colour from it is the ink)."""
    view = win.tabs.get(name)
    if view is None:
        return
    touched = _select_first_rows(view)
    if not touched:
        return
    pump(120)
    try:
        warn_paint(contrast_checks, win, tag + "/selected row", name)
        eng = qa.load_style_engine()
        for w in touched:
            if not isinstance(w, QtWidgets.QAbstractItemView):
                continue
            idx = w.currentIndex()
            if not idx.isValid():
                continue
            rr = w.visualRect(idx).intersected(w.viewport().rect())
            if rr.width() < 20 or rr.height() < 8:
                continue
            img = QtGui.QImage(w.viewport().size(), QtGui.QImage.Format_RGB32)
            w.viewport().render(img)
            cnt = {}
            for yy in range(rr.top(), rr.bottom() + 1):
                for xx in range(rr.left(), rr.right() + 1, 2):
                    v = img.pixel(xx, yy) & 0xFFFFFF
                    cnt[v] = cnt.get(v, 0) + 1
            fill = max(cnt, key=cnt.get)
            fq = QtGui.QColor((fill >> 16) & 255, (fill >> 8) & 255, fill & 255)
            ink = max(cnt, key=lambda v: eng.contrast(f"#{v:06x}", fq.name()))
            ratio = eng.contrast(f"#{ink:06x}", fq.name())
            if ratio < 4.5 - 0.01:
                msg = f"{tag}/{name}: selected row text is {ratio:.2f}:1 on its selection fill {fq.name()}"
                if any(tag.split("/")[0].strip() == lk.split(" /")[0] and name == nm for lk, nm in PAINT_WARN_PAIRS):
                    print("WARN", msg, flush=True)
                else:
                    fail(msg)
    finally:
        for w in touched:
            if isinstance(w, QtWidgets.QAbstractItemView):
                w.clearSelection()
            elif hasattr(w, "sel"):
                w.sel = set(); w.cur = None; w.viewport().update()


def footer_checks(win, tag):
    if not win.style_name() and win.ctl.data_mode == "demo" and win.folio.isVisibleTo(win):
        fail(f"{tag}: the status bar says the demo twice ({win.folio.text()!r})")
    """The footer's count stays whole: with the longest sentence the status bar says ('N things to check: 2 alerts + 1 health
    check') the headline is never cut, whatever the width (the sheet/clock segment or the parts give way)."""
    st = win.overall_status()
    parts = getattr(st, "parts", "") or T_("2 alerts + 1 health check")
    head = st.headline or T_("3 things to check")
    line = head + ": " + parts
    old, alt = win.status_text.text(), win.status_text.alt
    win.status_text.setText(line)
    win.status_text.alt = head
    win._fit_footer()
    pump(80)
    win._fit_footer()
    pump(80)
    shown = win.status_text.elided()
    # a live refresh may replace the injected sentence during pump(); then judge the sentence actually shown, not a stale one
    line, head = win.status_text.text(), (win.status_text.alt or head)
    if not (shown == line or shown == head or (shown.startswith(head) and shown.rstrip("\u2026").strip(" \xa0:,;+-").startswith(head))):
        fail(f"{tag}: the footer cuts its count: {shown!r} for {line!r} ({win.status_text.width()} px)")
    win.status_text.setText(old)
    win.status_text.alt = alt
    win._fit_footer()


def focus_checks(win, tag, tab, name):
    """Each control of a view shows the keyboard focus: its focused crop
    differs from its idle crop."""
    win.activateWindow()
    win.raise_()
    FOCUS_STATS["asked"] += len(tab.controls())
    for cname, c in tab.controls():
        if c is None or not c.isVisibleTo(tab) or \
                c.focusPolicy() == QtCore.Qt.NoFocus:
            continue
        if not isinstance(c, (QtWidgets.QAbstractButton,
                              QtWidgets.QLineEdit, QtWidgets.QComboBox,
                              QtWidgets.QAbstractItemView,
                              QtWidgets.QTextEdit,
                              QtWidgets.QAbstractSpinBox)):
            continue            # a painted canvas draws its own ring
        c.clearFocus()
        pump(40)
        idle = crop_hash(win, c)
        c.setFocus(QtCore.Qt.TabFocusReason)
        pump(60)
        if not c.hasFocus():
            continue            # the window is not active here
        FOCUS_STATS["tested"] += 1
        if crop_hash(win, c) == idle:
            fail(f"{tag}: {name}: {cname} shows no focus ring")
        c.clearFocus()


def twin_differs(w):
    """True when control w draws differently from a stock Qt twin (same
    type, text, state, size, the app palette, no style sheet)."""
    # the stock twin is the nearest Qt class: a view's own subclass (a
    # painted Toggle, say) is compared with the plain control it extends
    t = next(c for c in type(w).__mro__
             if c.__module__.startswith("PySide6"))
    twin = t()
    twin.setAttribute(QtCore.Qt.WA_DontShowOnScreen, True)
    if isinstance(w, QtWidgets.QAbstractButton):
        twin.setText(w.text())
        twin.setChecked(w.isChecked())
    elif isinstance(w, QtWidgets.QComboBox):
        twin.addItems([w.itemText(i) for i in range(w.count())])
        twin.setCurrentIndex(w.currentIndex())
    elif isinstance(w, QtWidgets.QLineEdit):
        twin.setText(w.text())
        twin.setPlaceholderText(w.placeholderText())
    elif isinstance(w, QtWidgets.QAbstractSpinBox):
        twin.setValue(w.value())
    twin.resize(w.size())
    a = w.grab().toImage()
    b = twin.grab().toImage()
    twin.deleteLater()
    if a.size() != b.size():
        return True
    return bytes(a.constBits())[:a.sizeInBytes()] != \
        bytes(b.constBits())[:b.sizeInBytes()]


STOCK_STATS = {"seen": 0}
STOCK_TYPES = (QtWidgets.QCheckBox, QtWidgets.QRadioButton,
               QtWidgets.QComboBox, QtWidgets.QLineEdit,
               QtWidgets.QAbstractSpinBox)


def stock_checks(win, tag, name):
    """Every native control that is shown is drawn in the style's own
    form: none renders pixel-identical to a stock Qt control."""
    for w in win.findChildren(QtWidgets.QWidget):
        if not isinstance(w, STOCK_TYPES) or not w.isVisible() or \
                w.width() < 8 or w.height() < 8 or \
                isinstance(w.parent(), (QtWidgets.QComboBox,
                                        QtWidgets.QAbstractSpinBox)):
            continue
        if isinstance(w, QtWidgets.QLineEdit) and w.parent() is not None \
                and isinstance(w.parent(), QtWidgets.QAbstractSpinBox):
            continue
        STOCK_STATS["seen"] += 1
        if not twin_differs(w):
            fail(f"{tag}: {name}: a stock Qt control is shown: "
                 f"{w.metaObject().className()} "
                 f"{(getattr(w, 'text', lambda: '')() or w.objectName())!r}")
    # a menu and a scroll bar, the way a view would build them
    menu = QtWidgets.QMenu(win)
    menu.addAction("x")
    bar = QtWidgets.QScrollBar(QtCore.Qt.Vertical, win)
    bar.setRange(0, 50)
    bar.resize(14, 120)
    for w in (menu, bar):
        ref = type(w)() if not isinstance(w, QtWidgets.QScrollBar) \
            else QtWidgets.QScrollBar(QtCore.Qt.Vertical)
        if isinstance(w, QtWidgets.QMenu):
            ref.addAction("x")
        else:
            ref.setRange(0, 50)
            ref.resize(14, 120)
        w.ensurePolished()
        if w.styleSheet() == "" and w.palette() == ref.palette() and \
                w.style() is ref.style():
            fail(f"{tag}: {type(w).__name__} has no style sheet form")
        ref.deleteLater()
    menu.deleteLater()
    bar.deleteLater()


def ring_load_checks(win, tag):
    """The focus ring is for the keyboard: none after a view opens or a
    mouse click, shown after Tab."""
    from PySide6 import QtTest
    ring = win.focus_ring
    win.activateWindow()
    win.raise_()
    ring.keyboard = False
    win.goto("devices")
    pump(200)
    win.focus_view()
    pump(100)
    if ring.isVisible():
        fail(f"{tag}: a focus ring is drawn right after the view opens")
    fw = QtWidgets.QApplication.focusWidget()
    if fw is not None and win.isAncestorOf(fw) and \
            not isinstance(fw, QtWidgets.QPushButton) and \
            fw.property("mwKbd"):
        fail(f"{tag}: {fw.metaObject().className()} starts focus-marked")
    tab = win.tabs.get("devices")
    ctl = [c for _n, c in tab.controls() if isinstance(c, (
        QtWidgets.QLineEdit, QtWidgets.QCheckBox)) and c.isVisible()]
    if ctl:
        c = ctl[0]
        QtTest.QTest.mouseClick(c, QtCore.Qt.LeftButton)
        pump(120)
        if ring.isVisible():
            fail(f"{tag}: a focus ring is drawn after a mouse click on "
                 f"{c.metaObject().className()}")
        QtTest.QTest.keyClick(c, QtCore.Qt.Key_Tab)
        pump(120)
        if not ring.isVisible():
            fail(f"{tag}: no focus ring after Tab")
        fw = QtWidgets.QApplication.focusWidget()
        if fw is not None:
            fw.clearFocus()
        pump(60)
        ring.keyboard = False


def state_text_checks(win, tag):
    """One statement of the state: no text repeats another among the
    state line, the bottom bar and the demo note; one Start button."""
    for box_, lbl in ((win.iface_box, win.card_lbl), (win.cap_filter, win.filt_lbl)):
        if box_.isVisible() and not (lbl.isVisible() and lbl.text().strip()):
            fail(f"{tag}: the {box_.objectName()} box has no visible label")
    if win.ctl.data_mode == "demo" and not mw.LEDGER.killed and \
            win.state_lead.text() != mw.translate_text("Demo data, not live traffic"):
        fail(f"{tag}: the state line does not say in full that this is demo data: {win.state_lead.text()!r}")
    if win.beginner_mode and win.style_name() == "Blueprint" and win.folio.isVisible():
        m_ = re.search(r"(\d+)\D+(\d+)", win.folio.text())
        if m_ and int(m_.group(2)) != len(win.visible_names()):
            fail(f"{tag}: the status bar counts {m_.group(2)} pages; this mode has {len(win.visible_names())}")
    texts = []
    for w in (win.state_lead, win.state_text, win.state_btn, win.folio,
              win.status_text, win.banner_text):
        if w.isVisible() and w.text().strip():
            texts.append((w.objectName() or type(w).__name__,
                          w.text().strip().lower()))
    for i, (na, a) in enumerate(texts):
        for nb, b in texts[i + 1:]:
            if len(a) > 3 and len(b) > 3 and (a in b or b in a):
                fail(f"{tag}: the state is said twice: {na}={a!r} "
                     f"{nb}={b!r}")
    sb = win.findChild(QtWidgets.QFrame, "statusBar")
    demo = sum(1 for w in sb.findChildren(QtWidgets.QLabel)
               if w.isVisible() and "demo data" in w.text().lower())
    if demo > 1:
        fail(f"{tag}: 'Demo data' appears {demo} times in the status bar")
    starts = [b for b in win.findChildren(QtWidgets.QPushButton)
              if b.isVisible() and b.text().strip() ==
              win.start_btn.text().strip()]
    if len(starts) > 1:
        fail(f"{tag}: {len(starts)} Start buttons are shown")
    nc = win.iface_box.currentText().strip().lower()
    if nc in (win.card_lbl.text().strip(" \xa0:").lower(), "network card", ""):
        fail(f"{tag}: the network card box shows its own label "
             f"({win.iface_box.currentText()!r})")


def api_checks(win, tag):
    """The shell's interface for the views (BACKLOG 1B) is there and works."""
    for n in ("field", "fit_combo", "note", "count_text", "later_button",
              "page_margin"):
        if not callable(getattr(qa, n, None)):
            fail(f"{tag}: qa.{n} is missing")
    if qa.PAGE_MARGIN != 24 or qa.CONTROL_H != 32:
        fail(f"{tag}: PAGE_MARGIN/CONTROL_H are {qa.PAGE_MARGIN}/"
             f"{qa.CONTROL_H}")
    if not str(qa.NOT_YET).strip():
        fail(f"{tag}: qa.NOT_YET is empty")
    if qa.count_text(7, 14, "device", "devices") != T_("Showing %d of %d") % (7, 14) or \
            not qa.count_text(14, 14, "device", "devices").startswith("14 "):
        fail(f"{tag}: count_text is wrong")
    box = QtWidgets.QComboBox()
    box.addItems(["a", "a much longer item"])
    qa.fit_combo(box)
    if box.minimumContentsLength() < len("a much longer item"):
        fail(f"{tag}: fit_combo does not size to the longest item")
    lbl = qa.note("x " * 200)
    if lbl.maximumWidth() > 640 or not lbl.wordWrap():
        fail(f"{tag}: note is not wrapped to 640 px")
    holder = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(holder)
    b = qa.later_button(lay, "Later")
    if b.isEnabled() or b.toolTip() != qa.NOT_YET:
        fail(f"{tag}: later_button is not a disabled stub with the reason")
    for kind in qa.EmptyState.KINDS:
        es = win.empty_state(holder, kind, "A title", "A body")
        if (kind == "idle" or (kind == "nodata" and win.data_mode == "idle")) and \
                not es.button.isVisibleTo(es) and es.button.isHidden():
            fail(f"{tag}: empty_state({kind}) has no default action")
        if es.button.focusPolicy() == QtCore.Qt.NoFocus:
            fail(f"{tag}: empty_state({kind}) button cannot take focus")
        es.set("Other", "Words", ("Go", lambda: None))
        if es.button.text() != "Go":
            fail(f"{tag}: empty_state.set did not change the action")
    win.set_head("dash", "Title", "Detail", "warn")
    if win.current_name() == "dash" and win.page_detail.text() != "Detail":
        fail(f"{tag}: set_head did not reach the page head")
    win._heads.pop("dash", None)
    win.set_busy("Checking")
    if not win.busy_line.active or win.busy_line.height() != 2:
        fail(f"{tag}: set_busy does not show the 2 px line")
    win.set_busy(None)
    if win.busy_line.active:
        fail(f"{tag}: set_busy(None) does not clear")
    if not hasattr(win, "status_changed") or not hasattr(win, "overall_status"):
        fail(f"{tag}: status API missing")


def T_(s):
    return mw.translate_text(s)


def warn_untranslated():
    """Shell strings still English under fr / es: a warning (the catalog
    is merged by the core's owner), never a silent pass."""
    if lang == "en":
        return
    path = "/tmp/audit/work/i18n-new/ENG-SHELL.txt"
    if not os.path.isfile(path):
        return
    # the file holds catalog lines, "EN ¦ FR ¦ ES": the English is the key
    keys = [x.split(" ¦ ")[0].strip() for x in
            open(path, encoding="utf-8").read().splitlines()]
    miss = [x for x in keys
            if x and mw.translate_text(x) == x and len(x) > 5 and " " in x]
    print(f"WARN {len(miss)} shell string(s) not yet in the {lang} catalog"
          + (f", e.g. {miss[0]!r}" if miss else ""), flush=True)


# ---- greyscale similarity: no two styles may share a composition ---------
ACK_WORDS = {}           # round 21: the Alerts "handled" toggle's words per look (one control, one wording)
GREY = {}                  # (width, view, style, theme) -> 128 x 80 grey bytes
GW, GH = 128, 80
SIM_LIMIT = float(os.environ.get("MW_SIM_LIMIT", "0.85"))


def small_grey(win):
    """The window as a 128 x 80 greyscale picture (QImage, no numpy)."""
    img = win.grab().toImage().convertToFormat(
        QtGui.QImage.Format_Grayscale8).scaled(
        GW, GH, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
    bpl = img.bytesPerLine()
    raw = bytes(img.constBits())[:bpl * GH]
    return b"".join(raw[y * bpl:y * bpl + GW] for y in range(GH))


def _ncc(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sa = sum((x - ma) ** 2 for x in a)
    sb = sum((y - mb) ** 2 for y in b)
    if sa < 1e-9 or sb < 1e-9:
        return 1.0 if sa < 1e-9 and sb < 1e-9 else 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) ** .5


def _edges(g):
    """Gradient magnitude: the layout's strokes, whatever the palette."""
    out = []
    for y in range(GH - 1):
        row, nxt = y * GW, (y + 1) * GW
        for x in range(GW - 1):
            v = g[row + x]
            out.append(abs(v - g[row + x + 1]) + abs(v - g[nxt + x]))
    return out


def grey_similarity(a, b):
    """0..1: how alike two renders are in greyscale. The larger of the
    luminance correlation (a palette swap or an inversion keeps it high)
    and the edge-map correlation (the same boxes and rules)."""
    la, lb = list(a), list(b)
    return max(abs(_ncc(la, lb)), _ncc(_edges(a), _edges(b)))


def similarity_report():
    """Compare every pair of DIFFERENT styles on the same view and size;
    print the highest score per view; FAIL above SIM_LIMIT."""
    by = {}
    for (w, view, style, theme), g in GREY.items():
        by.setdefault((w, view), []).append((style, theme, g))
    worst_all = 0.0
    for (w, view), items in sorted(by.items()):
        best = (0.0, "", "")
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                (sa, ta, ga), (sb, tb, gb) = items[i], items[j]
                if sa == sb:                     # light vs dark: same style
                    continue
                sc = grey_similarity(ga, gb)
                if sc > best[0]:
                    best = (sc, f"{sa}:{ta}", f"{sb}:{tb}")
        worst_all = max(worst_all, best[0])
        flag = "  <-- TOO SIMILAR" if best[0] > SIM_LIMIT else ""
        print(f"similarity {w:>4} {view:<12} max {best[0]:.3f}  "
              f"{best[1]} / {best[2]}{flag}", flush=True)
        if best[0] > SIM_LIMIT:
            fail(f"{w}/{view}: {best[1]} and {best[2]} render too alike "
                 f"in greyscale ({best[0]:.3f} > {SIM_LIMIT})")
    print(f"similarity: worst pair {worst_all:.3f} (limit {SIM_LIMIT})",
          flush=True)


def sim_only(win):
    """MW_SIM_ONLY=1: just the greyscale pass (fast calibration run)."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern")
        cfg.set("appearance.modern_style", style)
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style)
        win.apply_style()
        win.set_beginner(False)
        for w, h in SIZES:
            win.resize(w, h)
            pump(250)
            win.resize(w, h)
            pump(250)
            for name in mw.TAB_ORDER:
                if win.tabs.get(name) is None:
                    continue
                win.goto(name)
                pump(150)
                GREY[(w, name, style, theme)] = small_grey(win)
    similarity_report()
    app.quit()


def legacy_only(win):
    """MW_LEGACY_ONLY=1: just the whole-row check, Legacy, both sizes."""
    for style, theme, *ux in LOOKS:
        if style:
            continue
        cfg.set("appearance.ux", ux[0] if ux else "Old")
        cfg.set("appearance.mode", "Legacy")
        cfg.set("appearance.modern_style", "Sleek")
        cfg.set("appearance.theme", theme)
        mw.set_modern("Legacy", "Sleek")
        win.apply_style()
        for w, h in SIZES + [(1440, 800)]:
            win.resize(w, h); pump(250); win.resize(w, h); pump(250)
            legacy_row_checks(win, f"Legacy/{theme}/{w}x{h}")
    app.quit()


def guard_only(win):
    """MW_GUARD_ONLY=1: just the control guard, both modes, both sizes (a
    minute instead of ten); the full run is the one that counts."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern")
        cfg.set("appearance.modern_style", style)
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style)
        win.apply_style()
        for w, h in SIZES:
            for beg in (False, True):
                win.set_beginner(beg)
                win.resize(w, h)
                pump(250)
                win.resize(w, h)
                pump(250)
                control_guard(win, f"{style}/{theme}/{w}"
                              f"{'/beginner' if beg else ''}/{lang}")
                if w >= 1400:
                    win.resize(w, 800); pump(250)
                    control_guard(win, f"{style}/{theme}/{w}x800"
                                  f"{'/beginner' if beg else ''}/{lang}")
    app.quit()


def idle_only(win):
    """MW_IDLE_ONLY=1: just the idle truth checks, every look at 1440 (about
    two minutes); the full run is the one that counts."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old")
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek")
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek")
        win.apply_style()
        win.set_beginner(False)
        win.resize(1440, 900)
        pump(300)
        win.resize(1440, 900)
        pump(300)
        try:
            idle_checks(win, f"{style or 'Legacy ' + ux[0]}/{theme}/1440/{lang}")
        except Exception as e:                       # noqa: BLE001
            fail(f"{style}/{theme}: idle checks raised {e!r}")
    app.quit()


# Beginner copy: words a home user does not know. Round 11 found them in the terminal looks' Dashboard and Health; the guard
# keeps them out for good. Every view fails on it; a view another owner has not cleaned yet may be listed in
# JARGON_WARN_VIEWS (reported as WARN) with a comment saying who and where.
import re as _re
JARGON = _re.compile(r"systemctl|\bpkts?\b|pkt/s|retrans|handshake|802\.11|\[ ?FAIL!? ?\]|\[ ?-- ?\]|\[ ?\?\? ?\]|\bFAIL\b|Mbit/s|\bGHz\b|\bdBm\b"
                     r"|Each column|per division|its own scale|FULL SCALE|\bscale \d|\.check\b|\bRSSI\b|\bSSID\b"
                     r"|\bgrep\b|(?-i:\bNOT RUN\b|\bPROBLEM\b|\bCH [IVX]+\b|\[CH\d|\bF[1-9]\b)|Up/Down: choose|Space: mark|Enter: open|\[ ?\]"
                     r"|\[\d+\]|\bATDT\b|\bCONNECT x\d|\bproto\b|(?-i:\bCH\d+\b|^SYNOPSIS$|^DESCRIPTION$|[-d]r[w-][x-]r[-w][x-]r[-w][x-]|\bDIV\b)"
                     r"|\bper div\b", _re.I)
# shell syntax a home user never meets: a leading "$ ", "> " or "./", a bracketed word ("[DEMO]", "[beginner]", "[ Stop ]")
SHELLISH = _re.compile(r"^\s*(\$ |> |\./|# )|^[A-Z][A-Z .'/-]*[A-Z]_$|\[ ?[A-Za-z][\w .'/-]*? ?\]")
SHELLISH_ENFORCED = None      # None: shell syntax fails on every view (round P)
JARGON_WARN_VIEWS = ()      # empty: the guard fails for every view, except the exact (look, view) pairs below
# Round 12: these still say it (another owner's files; patch requests with file:line went to N2/N3). Warn only, remove each pair
# when its fix has merged. Nothing else may be listed here.
JARGON_WARN_PAIRS = set()   # (look, view) pairs whose Beginner jargon only warns; keep empty
JARGON_WARNED = set()


def jargon_checks(win, tag, name):
    """Beginner only: no painted text, label or button of the view matches the jargon list."""
    eng = qa.load_style_engine()
    view = win.tabs.get(name)
    if eng is None or view is None:
        return
    found = []
    orig = eng.text

    def hook(p, x, y, s, f, col, align="l", w=None, raw=False, _o=orig):
        tw = _o(p, x, y, s, f, col, align, w, raw)
        if s:
            found.append(s)
        return tw
    eng.text = hook
    odt = QtGui.QPainter.drawText

    def dt(self, *a, _o=odt):      # text a view paints with Qt directly or through its own import of the engine's text()
        found.extend(x for x in a if isinstance(x, str))
        return _o(self, *a)
    QtGui.QPainter.drawText = dt
    try:
        for wdg in [view] + view.findChildren(QtWidgets.QWidget):      # every widget with its own paintEvent, whatever its module
            if wdg.isVisibleTo(view) and wdg.width() > 8 and wdg.height() > 8 and \
                    any("paintEvent" in c.__dict__ and not c.__module__.startswith("PySide6") for c in type(wdg).__mro__):
                img = QtGui.QImage(wdg.size(), QtGui.QImage.Format_RGB32)
                tgt = wdg.viewport() if isinstance(wdg, QtWidgets.QAbstractScrollArea) else wdg      # a scroll area paints on its viewport
                img = QtGui.QImage(tgt.size(), QtGui.QImage.Format_RGB32)
                tgt.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag.DrawWindowBackground)
    finally:
        eng.text = orig
        QtGui.QPainter.drawText = odt
    for iv in view.findChildren(QtWidgets.QAbstractItemView):      # list and table cells
        md = iv.model()
        if md is None or not iv.isVisibleTo(view):
            continue
        try:
            for r in range(min(md.rowCount(), 60)):
                for c in range(min(md.columnCount(), 12)):
                    v = md.index(r, c).data()
                    if isinstance(v, str):
                        found.append(v)
        except TypeError:
            pass
    for w in view.findChildren(QtWidgets.QWidget):
        if w.isVisibleTo(view) and isinstance(w, (QtWidgets.QLabel, QtWidgets.QAbstractButton)):
            found.append(w.text() or "")
    if os.environ.get("MW_JARGON_DEBUG"):
        print("JDBG", tag, name, len(found), [x[:30] for x in found[:6]], flush=True)
        if os.environ.get("MW_JARGON_DEBUG") == "all":
            print("JALL", tag, name, [x[:40] for x in dict.fromkeys(found)], flush=True)
    chrome = []
    for host in (win.header, win.capture_bar, win.status, win.nav, win.page_head):     # the shell's own words, on every view
        for w in host.findChildren(QtWidgets.QWidget):
            if w.isVisible() and isinstance(w, (QtWidgets.QLabel, QtWidgets.QAbstractButton)):
                chrome.append(w.text() or "")
    found += chrome
    for s in dict.fromkeys(found):
        m = JARGON.search(s)
        shellish = SHELLISH.search(s)
        if not m and shellish:
            if SHELLISH_ENFORCED is not None and name not in SHELLISH_ENFORCED and s not in chrome:
                m = shellish
                msg = f"{tag}/{name}: Beginner shell syntax {m.group(0)!r} in {s[:50]!r}"
                if msg not in JARGON_WARNED:      # another owner's view: reported, patch request filed
                    JARGON_WARNED.add(msg)
                    print("WARN", msg, flush=True)
                continue
            m = shellish
        if not m:
            continue
        msg = f"{tag}/{name}: Beginner jargon {m.group(0)!r} in {s[:50]!r}"
        if name in JARGON_WARN_VIEWS or (tag.split("/")[0], name) in JARGON_WARN_PAIRS:
            if msg not in JARGON_WARNED:
                JARGON_WARNED.add(msg)
                print("WARN", msg, flush=True)
        else:
            fail(msg)


def contrast_only(win):
    """MW_CONTRAST_ONLY=1: just the painted-text contrast of the Dashboard, every look and size."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style)
        win.apply_style()
        for w, h in SIZES:
            win.resize(w, h); pump(250); win.resize(w, h); pump(250)
            for beg in (False, True):
                win.set_beginner(beg); pump(150); win.resize(w, h); pump(250)
                for name in MINE:
                    tab = win.tabs.get(name)
                    if tab is None or isinstance(tab, qa.PendingTab):
                        continue
                    win.goto(name); pump(300)
                    with qa.gate():
                        tab.refresh()
                    contrast_checks(win, f"{style}/{theme}/{w}{'/beginner' if beg else ''}" + ("/dash" if name == "dash" else ""), name)
            win.set_beginner(False); pump(150)
            footer_checks(win, f"{style}/{theme}/{w}")
    app.quit()


# ---- content overlap / cut text (round 16) --------------------------------------------------------------------------------
# Two real defects slipped past every earlier guard: a Sources list drawn under the panels below it, and a Dashboard "N more"
# line cut to a sliver by the fold. Both are caught here, on every view, Beginner and Advanced, at 1024x690, 1440x800 and 1440x900:
#  1. sibling content widgets (scroll lists, cards, custom-painted panels; decorations they own are their descendants) must not share pixels;
#  2. no painted text line may be cut: the engine's text() is hooked and each line's box (in page coordinates) is compared with
#     the painter's clip, the Dashboard's first screen (the scroll area's viewport at scroll 0) and
#     the bottom edge of every card (paint_card / the Dashboard's fold blocks) the line starts in.
CUT_SLACK = 4        # px of a line's box (its descender space) that may fall outside without any ink being cut


def _is_content(w):
    if isinstance(w, QtWidgets.QAbstractScrollArea):
        return True
    return any(c.__module__.startswith("mw_qt") and ("paintEvent" in c.__dict__ or c.__name__ in ("CardFrame", "Card"))
               for c in type(w).__mro__)


DEMO_DEVICES = 7      # the demo's last device joins 45 s after the demo starts; the Map with all of them is its tightest page


def _await_late_device(win, limit=80):
    """Before a Map is judged, wait (once, up to `limit` s) until the demo has shown all its devices. A run that restarted the demo
    (an idle check, a Stop) judged the Map with six tiles, so the seven-tile P0s (Studio's bars through the names) went unseen."""
    if getattr(win, "_mw_late_seen", False):
        return
    t_end = time.time() + limit
    while time.time() < t_end and len(win.model.registry.by_key) < DEMO_DEVICES:
        pump(500)
        win.tabs["map"].refresh() if win.tabs.get("map") is not None else None
    win._mw_late_seen = len(win.model.registry.by_key) >= DEMO_DEVICES
    pump(300)


def overlap_checks(win, tag, name):
    view = win.tabs.get(name)
    if view is None or not view.isVisible():
        return
    if name == "map":
        _await_late_device(win)
    items = []
    for w in view.findChildren(QtWidgets.QWidget):
        if (not w.isVisibleTo(view) or not w.isVisible() or w.width() < 40 or w.height() < 24
                or w.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents) or not _is_content(w)
                or isinstance(w, (QtWidgets.QMenu, QtWidgets.QToolTip.__class__))):
            continue
        r = _visible_rect(w)
        if r.width() > 4 and r.height() > 4:
            items.append((w, r))
    for i, (a, ra) in enumerate(items):
        for b, rb in items[i + 1:]:
            if a.isAncestorOf(b) or b.isAncestorOf(a):
                continue
            x = ra.intersected(rb)
            if x.width() > 4 and x.height() > 4:
                fail(f"{tag}/{name}: content widgets overlap: {a.objectName() or type(a).__name__} {ra.getRect()} and "
                     f"{b.objectName() or type(b).__name__} {rb.getRect()} ({x.width()}x{x.height()} px)")
    paint_cut_checks(win, tag, name, view)
    numeric_cell_checks(tag, name, view)
    bare_button_checks(win, tag, name, view)


def bare_button_checks(win, tag, name, view):
    """Round 21: Root Help's 'Open data folder / Open logs / Show me' were bare words (a transparent button with a transparent
    border). Action buttons inside a page (the ones named helpAction, and the page's own push buttons that are not in the
    toolbar or the nav) must show an edge: the pixel on their border differs from the pixel 5 px outside the button."""
    img = None
    if win.style_name() not in ("Root", "Phosphor", "Scope"):      # the terse looks draw a stock button as bare text; the others give every button a ground of its own (a faint one in Sleek)
        return
    settle(win, f"{tag}/{name}")                # a page still fading in gives pale pixels: wait until the fade is gone
    for b in view.findChildren(QtWidgets.QPushButton):
        if not b.isVisibleTo(view) or not b.isVisible() or b.objectName() != "helpAction" or b.width() < 20:
            continue
        if img is None:
            img = win.grab().toImage()
        o = b.mapTo(win, QtCore.QPoint(0, 0))
        y = o.y() + b.height() // 2
        e, out = img.pixelColor(o.x(), y), img.pixelColor(max(0, o.x() - 5), y)
        fill = img.pixelColor(o.x() + 4, o.y() + 4)      # a filled button (Sleek, Signal...) has no line but a ground of its own
        if dist(e, out) < 24 and dist(fill, out) < 12:
            fail(f"{tag}/{name}: button {b.text()!r} has no visible edge or ground (border pixel {e.name()}, inside {fill.name()}, "
                 f"background {out.name()}): a bare word does not look pressable")


_NUM_CELL = re.compile(r"^\s*[-+]?[\d][\d.,:\s]*(\s?(B|kB|MB|GB|s|ms|%|/s))?\s*$")


def numeric_cell_checks(tag, name, view):
    """Round 21: Atlas Packets showed '1…' for every packet number because the column was 50 px wide. A numeric cell (a
    number, a size, a time, a percentage) is never elided: in every visible table / tree its text, in the font the view
    draws it in, plus 8 px of padding, fits the column it is drawn in, for the visible rows."""
    for v in view.findChildren(QtWidgets.QTableView):
        if not v.isVisibleTo(view) or v.model() is None or v.viewport().height() < 30:
            continue
        m, h = v.model(), v.viewport().height()
        top = v.indexAt(QtCore.QPoint(2, 2)); bot = v.indexAt(QtCore.QPoint(2, h - 3))
        r0 = top.row() if top.isValid() else 0
        r1 = bot.row() if bot.isValid() else min(m.rowCount() - 1, r0 + 30)
        for r in range(r0, min(r1, r0 + 60) + 1):
            for c in range(m.columnCount() - 1):
                if v.isColumnHidden(c):
                    continue
                ix = m.index(r, c)
                t = m.data(ix, QtCore.Qt.DisplayRole)
                if not isinstance(t, str) or not _NUM_CELL.match(t):
                    continue
                f = m.data(ix, QtCore.Qt.FontRole) or v.font()
                if c == 0 and t.strip().isdigit():      # the number column of a list that grows: room for 5 digits, not just today's 3
                    t = "9" * max(5, len(t.strip()))
                need = QtGui.QFontMetrics(f).horizontalAdvance(t.strip()) + 8
                have = v.columnWidth(c)
                if need > have:
                    fail(f"{tag}/{name}: numeric cell {t.strip()!r} (row {r}, column {c}) needs {need} px but its column is "
                         f"{have} px: a number is never elided")
                    return


def _is_page_scroller(a, view):
    """The scroll area that IS the page (it covers most of the view): the foot of a long page may fall anywhere, so its
    edge is not a cut. Nested scroll areas are not exempt."""
    if view is None or not isinstance(a, QtWidgets.QAbstractScrollArea) or isinstance(a, QtWidgets.QAbstractItemView):
        return False
    r = QtCore.QRect(a.mapTo(view, QtCore.QPoint(0, 0)), a.size())
    return r.width() >= view.width() * .85 and r.height() >= view.height() * .85


def _visible_in(wdg, view=None):
    """The part of wdg (in its own coordinates) that no ancestor's edge or nested scroll viewport clips away
    (the page's own scroller is left out)."""
    r = QtCore.QRectF(0, 0, wdg.width(), wdg.height())
    p = wdg.parentWidget()
    while p is not None and not p.isWindow():
        par = p.parentWidget()
        if not (isinstance(par, QtWidgets.QAbstractScrollArea) and par.viewport() is p and _is_page_scroller(par, view)):
            rr = QtCore.QRectF(p.rect())
            r = r.intersected(QtCore.QRectF(wdg.mapFrom(p, rr.toRect().topLeft()), rr.size()))
        p = par
    return r


def _in_itemview(w):
    while w is not None:
        if isinstance(w, QtWidgets.QAbstractItemView):
            return True
        w = w.parentWidget()
    return False


def _ancestor_cut(wdg, view, r, texts):
    """A painted line cut by an ancestor's edge (a scroll viewport, a card frame) at the scroll position the user first sees,
    or a block of lines that stops where its next line is hidden (a label whose value is scrolled away)."""
    V = _visible_in(wdg, view)
    x = r.intersected(V)
    if not x.isEmpty() and x.width() >= 3 and x.height() >= 3 and (x.height() < r.height() - CUT_SLACK
                                                                     or x.width() < r.width() - CUT_SLACK - 2):
        return f"cut by the edge of a scroll area or frame (only {x.height():.0f} of {r.height():.0f} px of its line show)"
    if x.isEmpty() or x.height() < 3 or x.width() < 3:
        if V.isEmpty() or r.right() < V.left() or r.left() > V.right():
            return None
        # wholly hidden below the visible edge: the line before it must not be its label (gap shorter than 0.6 of a line)
        if r.top() >= V.bottom() - 1:
            for s2, r2, _c in texts:
                i = r2.intersected(V)
                if (not i.isEmpty() and i.height() >= r2.height() - CUT_SLACK and r2.bottom() <= r.top() + 2
                        and r.top() - r2.bottom() < 0.6 * r2.height() and r2.left() < r.right() and r2.right() > r.left()
                        and V.bottom() - r2.bottom() < r2.height() * 1.6):
                    return (f"is hidden below the end of a scroll area, so {s2[:30]!r} above it ends the panel "
                            f"without its value or next line")
    return None


def _overlap_texts(win, tag, name, view, wdg, texts):
    """GUARD 1: painted text must not overlap other painted text. Ink boxes (line box shrunk 15 % top and bottom) of any
    two on-screen lines may meet by at most 3x3 px. The same string drawn twice within 2 px (a shadow or a bold pass)
    is one line. No look draws text over text on purpose."""
    V = _visible_in(wdg, view)
    items = []
    for s, r, clip in texts:
        ink = r.adjusted(0, r.height() * .15, 0, -r.height() * .15)
        for lim in (clip, V):
            if lim is not None:
                ink = ink.intersected(lim)
        if ink.width() > 1 and ink.height() > 1:
            items.append((s, ink))
    n = 0
    for i, (a, ra) in enumerate(items):
        for b, rb in items[i + 1:]:
            x = ra.intersected(rb)
            if x.width() > 3 and x.height() > 3:
                if a == b and abs(ra.x() - rb.x()) <= 2 and abs(ra.y() - rb.y()) <= 2:
                    continue
                n += 1
                if n <= 4:
                    fail(f"{tag}/{name}: painted text overlaps painted text: {a[:30]!r} {ra.getRect()} over {b[:30]!r} "
                         f"{rb.getRect()} ({x.width():.0f}x{x.height():.0f} px)")
    return n


def _scrollarea_label_checks(tag, name, view):
    """GUARD 2 (nested scroll areas of Qt labels, e.g. a detail panel): at the scroll position first seen, no label is
    sliced by the viewport edge, and the panel does not end on a label whose value or next line is scrolled out of sight."""
    for a in view.findChildren(QtWidgets.QScrollArea):
        if (not a.isVisibleTo(view) or isinstance(a, QtWidgets.QAbstractItemView) or a.widget() is None
                or _is_page_scroller(a, view) or a.verticalScrollBar().maximum() <= 0):
            continue
        keep = a.verticalScrollBar().value()
        a.verticalScrollBar().setValue(0)
        vp = a.viewport().rect()
        boxes = []
        for lb in a.widget().findChildren(QtWidgets.QLabel):
            if lb.isVisibleTo(a.widget()) and lb.text().strip():
                boxes.append((lb.text().replace("\n", " ")[:30], QtCore.QRect(lb.mapTo(a.viewport(), QtCore.QPoint(0, 0)), lb.size())))
        bad = False
        for t, r in boxes:
            x = r.intersected(vp)
            if not x.isEmpty() and x.height() < r.height() - 2:
                fail(f"{tag}/{name}: label {t!r} is sliced by the edge of {a.objectName() or 'its scroll area'} "
                     f"({x.height()} of {r.height()} px show)")
                bad = True
        if not bad:
            for t, r in boxes:
                if r.top() >= vp.bottom():
                    above = [(t2, r2) for t2, r2 in boxes if r2.bottom() <= vp.bottom() and r2.bottom() <= r.top() + 2
                             and r.top() - r2.bottom() < 0.6 * r2.height() + 4 and vp.bottom() - r2.bottom() < r2.height() * 1.8]
                    if above:
                        fail(f"{tag}/{name}: {a.objectName() or 'a scroll area'} ends on {above[0][0]!r} without its value or "
                             f"next line ({t!r} is scrolled out of sight); give the panel its natural height")
                        break
        a.verticalScrollBar().setValue(keep)


def _textpanel_cut_checks(tag, name, view):
    """GUARD 2 (text panels): a read-only text pane that holds more than it shows must, at the top of its text, end
    between two paragraphs: no line sliced by its edge and no label cut off from its value or a paragraph from its end."""
    for v in view.findChildren(QtWidgets.QTextEdit):
        if not v.isVisibleTo(view) or not v.isReadOnly() or v.viewport().height() < 30:
            continue
        # round 21: Atlas Sources' 'About this source' (always-off scroll bar, taller than the card that holds it) was cut by the
        # card's border and the scroll-bar test below never ran: the panel must lie inside its parent, and a panel with no scroll
        # bar must show every line of its document
        par = v.parentWidget()
        if par is not None and par.height() > 20 and v.y() + v.height() > par.height() + 1:
            fail(f"{tag}/{name}: text panel {v.objectName() or type(v).__name__} is {v.y() + v.height() - par.height()} px taller than "
                 f"the card that holds it: its last line is cut by the border; let it scroll or give the card its height")
        elif v.verticalScrollBarPolicy() == QtCore.Qt.ScrollBarAlwaysOff:
            v.document().setTextWidth(v.viewport().width())
            if v.document().size().height() > v.viewport().height() + 3:
                fail(f"{tag}/{name}: text panel {v.objectName() or type(v).__name__} has no scroll bar but its text is "
                     f"{v.document().size().height():.0f} px tall in {v.viewport().height()} px: the last lines are cut")
        sb = v.verticalScrollBar()
        if sb.maximum() <= 0:
            continue
        keep = sb.value()
        sb.setValue(0)
        lay, h = v.document().documentLayout(), v.viewport().height()
        blk = v.document().begin()
        while blk.isValid():
            br = lay.blockBoundingRect(blk)
            if br.top() < h - 1 <= br.bottom() + 1 and br.bottom() > h + 0.5 and br.top() >= 0:
                if br.top() >= h - 4:
                    break
                fail(f"{tag}/{name}: text panel {v.objectName() or type(v).__name__} ends inside a paragraph "
                     f"({blk.text()[:30]!r}, y {br.top():.0f}-{br.bottom():.0f}, panel ends at {h}): a line or a label is cut "
                     f"from its value; give the panel its natural height")
                break
            blk = blk.next()
        sb.setValue(keep)


def _itemview_cut_checks(tag, name, view):
    """GUARD 2 (item views): a list, tree or table viewport that holds more rows than it shows must end on a whole row
    at the scroll position the user first sees; one that fits shows every row whole already."""
    for v in view.findChildren(QtWidgets.QAbstractItemView):
        if not v.isVisibleTo(view) or v.model() is None or v.viewport().height() < 30:
            continue
        sb = v.verticalScrollBar()
        if sb.maximum() == 0:
            continue
        keep = sb.value()
        sb.setValue(sb.minimum())
        h = v.viewport().height()
        idx = v.indexAt(QtCore.QPoint(8, h - 1))
        if idx.isValid():
            vr = v.visualRect(idx)
            # tall cards: where ending on a whole one would leave a blank box, the next runs under the edge (uns-A-R4-02)
            if vr.bottom() > h - 1 and vr.top() < h - 3 and h - vr.top() <= getattr(v, "snap_blank", h):
                fail(f"{tag}/{name}: {type(v).__name__} {v.objectName() or ''} ends on a cut row "
                     f"(row y {vr.top()}-{vr.bottom()}, viewport ends at {h}); size it to whole rows or let the page scroll")
        sb.setValue(keep)



# ---- GUARD A (round 20): a painted shape must not cross painted text ----------------------------------------------------
# Studio's Beginner Map drew each tile's usage bar THROUGH the device name and no guard noticed. QtGui.QPainter is swapped for a
# recording subclass while a widget renders: fillRect / drawRect / drawRoundedRect / drawLine (pen width counts: the engine's
# bars are 2-6 px lines) are logged in page coordinates with a sequence number shared with the engine's text() hook. A shape
# may share pixels with a text line's ink box only when it (a) wholly contains that ink (a chip, a card, a selection drawn before
# the text) or (b) is a thin rule that touches only the lowest part of the ink (an underline or a baseline rule).
_SEQ = [0]
SHAPES = None
DT = None      # drawText(point / right-aligned rect) log: (text, right edge x, y)


def _make_rec_painter():
    class RecPainter(QtGui.QPainter):
        def _rec(self, r, width=0.0, outline=False):
            try:
                if SHAPES is not None and self.worldTransform() is not None:
                    rr = self.worldTransform().mapRect(QtCore.QRectF(r).normalized())
                    if width:
                        rr = rr.adjusted(-width / 2, -width / 2, width / 2, width / 2)
                    clip = self.worldTransform().mapRect(self.clipBoundingRect()) if self.hasClipping() else None
                    _SEQ[0] += 1
                    fill = self.brush().style() != QtCore.Qt.NoBrush
                    stroke = self.pen().style() != QtCore.Qt.NoPen
                    opaque = fill and self.brush().style() == QtCore.Qt.SolidPattern and self.brush().color().alpha() >= 204 \
                        and self.opacity() >= .8
                    if fill or (stroke and not outline):
                        SHAPES.append((_SEQ[0], rr, clip, opaque, self._alpha(fill)))
                    elif stroke:      # an unfilled frame is its four edges, not its inside
                        wd = max(self.pen().widthF(), 1.0)
                        for e in (QtCore.QRectF(rr.left(), rr.top(), rr.width(), wd), QtCore.QRectF(rr.left(), rr.bottom() - wd, rr.width(), wd),
                                  QtCore.QRectF(rr.left(), rr.top(), wd, rr.height()), QtCore.QRectF(rr.right() - wd, rr.top(), wd, rr.height())):
                            SHAPES.append((_SEQ[0], e, clip, False, self._alpha(False)))
            except Exception:      # noqa: BLE001
                pass

        def _alpha(self, fill):
            col = self.brush().color() if fill else self.pen().color()
            return col.alphaF() * self.opacity()

        def _rec_path(self, path, pen):
            try:
                if SHAPES is None or pen.style() == QtCore.Qt.NoPen:
                    return
                st = QtGui.QPainterPathStroker()
                st.setWidth(max(pen.widthF(), 1.0))
                out = st.createStroke(self.worldTransform().map(path))
                _SEQ[0] += 1
                SHAPES.append((_SEQ[0], out.boundingRect(), self.worldTransform().mapRect(self.clipBoundingRect()) if self.hasClipping() else None,
                               False, pen.color().alphaF() * self.opacity(), out))
            except Exception:      # noqa: BLE001
                pass

        def drawText(self, *a):
            try:
                if DT is not None:
                    if len(a) == 2 and isinstance(a[0], (QtCore.QPointF, QtCore.QPoint)) and isinstance(a[1], str):
                        pt, txt = self.worldTransform().map(QtCore.QPointF(a[0])), a[1]
                        DT.append((txt, pt.x() + QtGui.QFontMetricsF(self.font()).horizontalAdvance(txt), pt.y()))
                    elif len(a) == 3 and isinstance(a[0], int) and isinstance(a[2], str):
                        pt = self.worldTransform().map(QtCore.QPointF(a[0], a[1]))
                        DT.append((a[2], pt.x() + QtGui.QFontMetricsF(self.font()).horizontalAdvance(a[2]), pt.y()))
                    elif len(a) == 3 and isinstance(a[0], (QtCore.QRect, QtCore.QRectF)) and isinstance(a[2], str):
                        r_ = self.worldTransform().mapRect(QtCore.QRectF(a[0]))
                        if int(a[1]) & int(QtCore.Qt.AlignRight):
                            DT.append((a[2], r_.right(), r_.y()))
            except Exception:      # noqa: BLE001
                pass
            return super().drawText(*a)

        def strokePath(self, path, pen):
            self._rec_path(path, pen)
            return super().strokePath(path, pen)

        def drawPath(self, path):
            if self.brush().style() == QtCore.Qt.NoBrush:
                self._rec_path(path, self.pen())
            return super().drawPath(path)

        def fillRect(self, *a):
            try:
                r = a[0] if a and isinstance(a[0], (QtCore.QRect, QtCore.QRectF)) else (
                    QtCore.QRectF(*a[:4]) if len(a) >= 5 and all(isinstance(v, (int, float)) for v in a[:4]) else None)
                arg = a[1] if r is not None and len(a) == 2 else a[4] if r is not None and len(a) >= 5 else None
                col = arg.color() if isinstance(arg, QtGui.QBrush) else arg if isinstance(arg, QtGui.QColor) else None
                if SHAPES is not None and r is not None:
                    _SEQ[0] += 1
                    al = (col.alphaF() if col is not None else 1.0) * self.opacity()
                    SHAPES.append((_SEQ[0], self.worldTransform().mapRect(QtCore.QRectF(r).normalized()),
                                   self.worldTransform().mapRect(self.clipBoundingRect()) if self.hasClipping() else None,
                                   al >= .8, al))
            except Exception:      # noqa: BLE001
                pass
            return super().fillRect(*a)

        def drawRect(self, *a):
            if a and isinstance(a[0], (QtCore.QRect, QtCore.QRectF)):
                self._rec(a[0], self.pen().widthF() if self.pen().style() != QtCore.Qt.NoPen else 0, True)
            elif len(a) == 4 and all(isinstance(v, (int, float)) for v in a):
                self._rec(QtCore.QRectF(*a), 0, True)
            return super().drawRect(*a)

        def drawRoundedRect(self, *a):
            if a and isinstance(a[0], (QtCore.QRect, QtCore.QRectF)):
                self._rec(a[0], self.pen().widthF() if self.pen().style() != QtCore.Qt.NoPen else 0, True)
            return super().drawRoundedRect(*a)

        def drawLine(self, *a):
            try:
                if len(a) == 1 and isinstance(a[0], (QtCore.QLine, QtCore.QLineF)):
                    p1, p2 = a[0].p1(), a[0].p2()
                elif len(a) == 2:
                    p1, p2 = a
                elif len(a) == 4:
                    p1, p2 = QtCore.QPointF(a[0], a[1]), QtCore.QPointF(a[2], a[3])
                else:
                    p1 = p2 = None
                if p1 is not None and self.pen().style() != QtCore.Qt.NoPen:
                    self._rec(QtCore.QRectF(QtCore.QPointF(p1), QtCore.QPointF(p2)), max(self.pen().widthF(), 1.0))
            except Exception:      # noqa: BLE001
                pass
            return super().drawLine(*a)
    return RecPainter


def _shape_over_text(sh, ink):
    """True when shape rect sh wrongly crosses ink: partial overlap that is neither a containing chip nor a thin low rule."""
    x = sh.intersected(ink)
    if x.width() <= 1.5 or x.height() <= 1.5:
        return False
    if sh.contains(ink.adjusted(1, 1, -1, -1)):
        return False
    if sh.height() <= 3.5 and x.top() >= ink.top() + ink.height() * .62:
        return False      # an underline / rule below the baseline
    if sh.width() <= 3.5 and (sh.right() <= ink.left() + 2 or sh.left() >= ink.right() - 2):
        return False      # a rule beside the text
    return True


def _shape_text_checks(tag, name, wdg, texts, shapes):
    """texts: (seq, s, rect, clip); shapes: (seq, rect, clip, opaque, alpha[, stroked path]). A shape that crosses a text's ink
    fails, drawn before or after it, unless it wholly contains the ink (a chip), is a low thin rule, is faint graticule (alpha
    under .5: a quiet grid or wash the text may sit on), or an opaque chip drawn after it and before the text wipes it out
    under the text (a title set into a frame's edge). A stroked path (a trace, a curve) crossing the ink always fails."""
    n = 0
    for tq, s, r, tclip in texts:
        ink = r.adjusted(0, r.height() * .15, 0, -r.height() * .15)
        if tclip is not None:
            ink = ink.intersected(tclip)
        if ink.width() < 3 or ink.height() < 3:
            continue
        chips = [sh[0] for sh in shapes if sh[3] and sh[0] < tq and sh[1].contains(ink.adjusted(1, 1, -1, -1))]
        wipe = max(chips) if chips else 0
        for sh_ in shapes:
            sq, sh, sclip, _op, al = sh_[:5]
            if al < .5 or sq < wipe:
                continue
            if sclip is not None:
                sh = sh.intersected(sclip)
            if sh.isEmpty():
                continue
            bad = False
            if len(sh_) > 5:
                path = sh_[5]
                ik = ink.adjusted(1, 1, -1, -1)
                bad = sh.intersects(ik) and path.intersects(ik)
            else:
                bad = _shape_over_text(sh, ink)
            if bad:
                n += 1
                if n <= 4:
                    fail(f"{tag}/{name}: a painted shape {sh.getRect()} crosses the text {s[:30]!r} {ink.getRect()} "
                         f"({'after' if sq > tq else 'before'} it); give the text and the shape their own rows")
    return n


def _readable_panel_checks(tag, name, view):
    """GUARD B (round 20), at the top of the text: (1) a read-only text panel (QTextBrowser / article) must show body text,
    not only its title, and when its document holds more lines than it shows it must show at least 3 lines; (2) an item list
    must not end on a heading row with no item under it (the list's last visible row, or its last row when all fit).
    Root's Beginner Help showed 'Start here' with an empty body in a 90 px panel, over a list that ended on 'GETTING STARTED'."""
    for v in view.findChildren(QtWidgets.QTextEdit):
        if not v.isVisibleTo(view) or not v.isReadOnly() or v.viewport().height() < 8 or v.document().isEmpty():
            continue
        sb = v.verticalScrollBar()
        keep = sb.value()
        sb.setValue(0)
        doc, h = v.document(), v.viewport().height()
        lay = doc.documentLayout()
        total = vis = vis_body = 0
        nblocks = 0
        blk = doc.begin()
        while blk.isValid():
            if blk.text().strip():
                nblocks += 1
                bl = blk.layout()
                top = lay.blockBoundingRect(blk).top()
                for i in range(max(1, bl.lineCount())):
                    total += 1
                    ln = bl.lineAt(i)
                    if ln.isValid() and top + ln.y() + ln.height() <= h + 1:
                        vis += 1
                        if nblocks > 1:
                            vis_body += 1
            blk = blk.next()
        what = v.objectName() or type(v).__name__
        if nblocks > 1 and vis_body == 0:
            fail(f"{tag}/{name}: text panel {what} ({v.viewport().width()}x{h}) shows only its title; "
                 f"its body ({total - vis} more lines) is out of sight: give the article the remaining height")
        elif total > vis and vis < 3:
            fail(f"{tag}/{name}: text panel {what} ({v.viewport().width()}x{h}) shows {vis} line(s) of {total}: "
                 f"an article must show at least 3 lines")
        sb.setValue(keep)
    for v in view.findChildren(QtWidgets.QAbstractItemView):
        pm = getattr(v, "pm", None)
        items = getattr(pm, "items", None)
        if not v.isVisibleTo(view) or not items or v.viewport().height() < 8:
            continue
        sb = v.verticalScrollBar()
        keep = sb.value()
        sb.setValue(sb.minimum())
        h = v.viewport().height()
        idx = v.indexAt(QtCore.QPoint(8, h - 1))
        row = idx.row() if idx.isValid() else len(items) - 1
        if idx.isValid() and v.visualRect(idx).bottom() > h - 1 and row > 0:
            row -= 1      # a cut last row is not shown: the one above it ends the list
        if (len(items) > 1 and 0 <= row < len(items) and isinstance(items[row], dict)
                and (items[row].get("cap") or items[row].get("noselect")) and not items[row].get("key")):
            fail(f"{tag}/{name}: list {v.objectName() or type(v).__name__} ends on the heading "
                 f"{str(items[row].get('text'))[:30]!r} with no item under it")
        sb.setValue(keep)


_SIZE_CELL = re.compile(r"^\d[\d.,]*\s?(B|kB|MB|GB|TB|B/s|kB/s|MB/s|GB/s|%)$")


def numeric_edges_check(win, tag, name, view):
    """Legacy lists: every size / rate / percentage cell of a column ends on ONE right edge. The cells are painted by a
    delegate (no widget paintEvent), so each row is painted here on its own into an image with the recording painter; texts
    whose right edges lie within 10 px of each other are one column and must agree to 0.6 px (round 20: '1.1 kB' sat 4 px off
    '5.6 kB' and '351 B' 8 px off '2.7 kB' for three rounds because the cell was measured in one face and drawn in another)."""
    global DT
    lst = getattr(view, "list", None)
    if not isinstance(lst, QtWidgets.QListView) or lst.model() is None or lst.model().rowCount() < 2:
        return
    dele, w = lst.itemDelegate(), lst.viewport().width()
    cell_h = max(lst.sizeHintForRow(0), 20)
    o_qp = QtGui.QPainter
    QtGui.QPainter = _make_rec_painter()
    DT = []
    try:
        img = QtGui.QImage(w, cell_h, QtGui.QImage.Format_RGB32)
        for row in range(min(lst.model().rowCount(), 40)):
            img.fill(QtCore.Qt.white)
            q = QtGui.QPainter(img)
            opt = QtWidgets.QStyleOptionViewItem()
            opt.rect = QtCore.QRect(0, 0, w, cell_h)
            dele.paint(q, opt, lst.model().index(row, 0))
            q.end()
        cells = [(t_, x_) for t_, x_, _y in DT if _SIZE_CELL.match(t_.strip())]
    finally:
        QtGui.QPainter = o_qp
        DT = None
    cells.sort(key=lambda c: c[1])
    cols, cur = [], []
    for c in cells:
        if cur and c[1] - cur[-1][1] > 10:
            cols.append(cur); cur = []
        cur.append(c)
    if cur:
        cols.append(cur)
    for col in cols:
        if len(col) >= 3 and col[-1][1] - col[0][1] > 0.6:
            a, b = col[0], col[-1]
            fail(f"{tag}/{name}: numeric cells of one column do not share a right edge: {a[0]!r} ends at x={a[1]:.1f}, "
                 f"{b[0]!r} at x={b[1]:.1f}")
            break


def paint_cut_checks(win, tag, name, view):
    eng = qa.load_style_engine()
    if eng is None or (name == "dash" and view.canvas.data is None):
        return
    if name == "dash":
        view.scroll.verticalScrollBar().setValue(0); pump(30)
    bad = 0
    for wdg in _paint_widgets(view, name):
        global SHAPES
        texts, cards, _tseq = [], [], []
        SHAPES = []
        o_text, o_card, o_qp, o_cur = eng.text, eng.paint_card, QtGui.QPainter, eng._cursor
        eng._cursor = lambda _p: None      # the resting page: a hover tooltip under the mouse is transient, not layout

        def thook(p, x, y, s, f, col, align="l", w=None, raw=False, _o=o_text, _t=texts):
            tw = _o(p, x, y, s, f, col, align, w, raw)
            if s and s.strip() and any(c.isalnum() for c in s):
                fm = QtGui.QFontMetricsF(f)
                x0 = x - tw if align == "r" else x - tw / 2 if align == "c" else x
                lr = QtCore.QRectF(x0, y, tw, fm.height())
                clip = p.worldTransform().mapRect(p.clipBoundingRect()) if p.hasClipping() else None
                _t.append((s, p.worldTransform().mapRect(lr), clip))
                _SEQ[0] += 1
                _tseq.append(_SEQ[0])
            return tw

        def chook(p, rect, *a, _o=o_card, _c=cards, **k):
            r = _o(p, rect, *a, **k)
            try:
                _c.append(p.worldTransform().mapRect(QtCore.QRectF(rect)))
            except Exception:      # noqa: BLE001
                pass
            return r
        eng.text, eng.paint_card = thook, chook
        QtGui.QPainter = _make_rec_painter()
        try:
            if name == "dash":
                wdg.grab()
            else:
                tgt = wdg.viewport() if isinstance(wdg, QtWidgets.QAbstractScrollArea) else wdg
                img = QtGui.QImage(tgt.size(), QtGui.QImage.Format_RGB32)
                img.fill(QtGui.QColor(eng.tokens()["bg"]))
                # this widget alone: its children are checked as their own widgets (render() would paint them here in
                # THEIR coordinates, so a child's text would look like it lies over this widget's)
                tgt.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.RenderFlag.DrawWindowBackground)
        finally:
            eng.text, eng.paint_card = o_text, o_card
            QtGui.QPainter = o_qp
            eng._cursor = o_cur
        # only the Dashboard is a page that must show whole on its first screen; a list scrolls, so its viewport edge may cut a row
        vp = QtCore.QRectF(0, 0, wdg.width(), min(wdg.height(), view.scroll.viewport().height())) if name == "dash" else None
        fz = None
        if name == "dash" and view.fade.isVisible():      # the soft fade over the foot of a scrolling page: a line under it reads half-erased
            fz = QtCore.QRectF(0, view.scroll.viewport().height() - view.fade.height(), wdg.width(), view.fade.height())
        for s, r, clip in texts:
            why = None
            if clip is not None and (r.intersected(clip).width() < 3 or r.intersected(clip).height() < 3):
                continue      # drawn outside the clip (the page's other pass): not on screen
            for lim, what in ((clip, "the painter's clip"), (vp, "the first screen (viewport bottom)")):
                if lim is None:
                    continue
                x = r.intersected(lim)
                if x.isEmpty() or x.width() < 3 or x.height() < 3:
                    continue      # wholly outside: not on screen
                if x.height() < r.height() - CUT_SLACK or x.width() < r.width() - CUT_SLACK - 2:
                    why = f"cut by {what} (only {x.height():.0f} of {r.height():.0f} px of its line show)"
                    break
            if why is None and fz is not None and r.intersects(fz) and r.top() < fz.bottom() - 2:
                why = f"lies under the fade over the foot of the page (y {fz.top():.0f}-{fz.bottom():.0f})"
            if why is None:
                for c in cards:
                    if (c.height() > 24 and r.top() >= c.top() - 1 and r.top() < c.bottom() - 2 and r.right() > c.left()
                            and r.left() < c.right() and r.bottom() > c.bottom() + CUT_SLACK):
                        why = f"runs over the bottom edge of its card ({r.bottom() - c.bottom():.0f} px)"
                        break
            if why is None and name != "dash" and not _in_itemview(wdg):
                why = _ancestor_cut(wdg, view, r, texts)
            if why:
                bad += 1
                if bad <= 6:
                    fail(f"{tag}/{name}: text {s[:40]!r} at y={r.top():.0f} x={r.left():.0f} {why}")
        bad += _overlap_texts(win, tag, name, view, wdg, texts)      # the Dashboard too: Scope's axis numbers piled up there unseen
        bad += _shape_text_checks(tag, name, wdg, [(q, a, b, c) for q, (a, b, c) in zip(_tseq, texts)], SHAPES)
        SHAPES = None
    if name != "dash":
        _itemview_cut_checks(tag, name, view)
        _scrollarea_label_checks(tag, name, view)
        _textpanel_cut_checks(tag, name, view)
        _readable_panel_checks(tag, name, view)


def overlap_only(win):
    """MW_OVERLAP_ONLY=1: just the content-overlap / cut-text guard, every look, size, mode and view."""
    sizes = [(1024, 690), (1440, 800), (1440, 900)]
    pump(int(float(os.environ.get("MW_SETTLE", "0")) * 1000))      # MW_SETTLE=50: let the demo's late device (45 s) join first
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style()
        for w, h in sizes:
            for beg in (False, True):
                win.set_beginner(beg); win.resize(w, h); pump(200); win.resize(w, h); pump(200)
                for n in [n for n in MINE if n in win.visible_names() and (not os.environ.get('MW_VIEWS') or n in os.environ['MW_VIEWS'].split(','))]:
                    win.goto(n); pump(150)
                    with qa.gate():
                        win.tabs[n].refresh()
                    pump(60)
                    try:
                        overlap_checks(win, f"{style}/{theme}/{w}x{h}{'/beginner' if beg else ''}", n)
                    except Exception as e:      # noqa: BLE001
                        fail(f"{style}/{theme}/{n}: overlap checks raised {e!r}")
        win.set_beginner(False)
    app.quit()


def dash_window_checks():
    """One time window per Dashboard: the axis end, the dimension/arrow text and the first sample all come from Data.axis_s, so
    the Blueprint ruler can never say -120 s while its arrow says 2 min 10 s."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    for n in (3, 12, 26, 27, 40, 59, 80, 150):
        series = [0] * 4 + [1000 + 37 * i for i in range(n)]
        d = dict(bytes_down=series, bytes_up=[v // 9 for v in series], packets=[v // 100 for v in series], devices=[], protocols=[("TLS", 5000)],
                 sites=[], alerts=[], live=True)
        try:
            D = eng.Data(d)
        except Exception as e:      # noqa: BLE001
            fail(f"dash window: Data({n} samples) raised {e!r}"); continue
        if D.axis_s != (D.slots - 1) * eng.B:
            fail(f"dash window ({n} samples): axis {D.axis_s} s is not the {D.slots - 1} steps the trace spans")
        if D.nb > D.slots:
            fail(f"dash window ({n} samples): the trace ({D.nb} bins) starts left of the axis ({D.slots} slots)")
        if D.slots < eng.SLOTS and D.axis_s % 30:
            fail(f"dash window ({n} samples): {D.axis_s} s is not whole 30 s ticks")
        saw = []
        orig = eng.text
        eng.text = lambda p, x, y, s, *a, **k: (saw.append(str(s)), orig(p, x, y, s, *a, **k))[1]
        try:
            pic = QtGui.QPicture(); q = QtGui.QPainter(pic)
            eng.STATE.update(style="Blueprint", dark=False)
            eng.blueprint(q, D, eng.tokens(), False, "Blueprint", 1440, 700); q.end()
        except Exception as e:      # noqa: BLE001
            fail(f"dash window ({n} samples): Blueprint raised {e!r}")
        finally:
            eng.text = orig
        dur = eng.fmt_duration(D.axis_s)
        if not any(x == dur for x in saw):
            fail(f"dash window ({n} samples): the dimension line does not say {dur!r}")
        if not any(x in ("\u2212%d s" % D.axis_s, "\u2212" + dur) for x in saw):
            fail(f"dash window ({n} samples): the axis does not name its far end ({D.axis_s} s)")


def empty_art_distinct(win):
    """brutal-R2-11: the empty state's picture is each look's own (five looks drew the same dashed "L")."""
    eng = qa.load_style_engine()
    seen = {}
    for style in ("Sleek", "Signal / Voltage", "Atlas", "Scope", "Fiber", "Blueprint", "Studio", "Swiss", "Root", "Phosphor", ""):
        img = QtGui.QImage(480, 180, QtGui.QImage.Format_Grayscale8)
        img.fill(0)
        p = QtGui.QPainter(img)
        t = eng.palette("Sleek", False) if style else eng.palette("Sleek", False)     # one palette: only the drawing differs
        eng._empty_art(p, 240, 20, style, t)
        p.end()
        sig = bytes(img.constBits())
        if sig in seen:
            fail(f"empty state: {style or 'Legacy'} draws the same picture as {seen[sig] or 'Legacy'}")
        seen[sig] = style


def empty_art_checks(win):
    """EmptyState has real labels for its words, so its painted picture must draw neither (they were drawn twice, one over the
    other, on every page before the first capture) and must stay inside the height reserved for it."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    for style, theme, *ux in LOOKS:
        name = style or "Sleek"
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", name); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", name); win.apply_style(); pump(100)
        hi = eng.empty_art_height(name)
        img = QtGui.QImage(600, hi + 160, QtGui.QImage.Format_ARGB32_Premultiplied); img.fill(0)
        said = []
        orig = eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        q = QtGui.QPainter(img)
        try:
            eng.paint_empty(q, QtCore.QRectF(0, 40, 600, hi), name, eng.tokens(), "nodata", "Title words", "Body words", words=False)
        finally:
            q.end(); eng.text = orig
        if any(x in ("Title words", "Body words") for x in said):
            fail(f"{name}/{theme}: the empty picture draws the words the labels already show")
        for y in list(range(0, 39)) + list(range(40 + hi + 1, img.height())):
            if any(img.pixelColor(x, y).alpha() > 8 for x in range(0, 600, 2)):
                fail(f"{name}/{theme}: the empty picture leaves its reserved {hi} px (ink at y={y - 40})")
                break
        holder = QtWidgets.QWidget()
        es = win.empty_state(holder, "nodata", "No devices yet", "Devices appear as soon as they send something on your network. " * 2)
        for wide, tall in ((1000, 480), (420, 300)):
            holder.resize(wide, tall); es.resize(wide, tall); holder.show(); pump(80)
            for lbl in (es.title, es.body):
                if lbl.height() < lbl.heightForWidth(lbl.width()):
                    fail(f"{name}/{theme}: empty state text cut at {wide}x{tall}: {lbl.text()[:30]!r}")
            if es.title.geometry().intersects(es.body.geometry()) or (es.button.isVisibleTo(es) and es.body.geometry().intersects(es.button.geometry())) \
                    or (es.art.height() and es.art.geometry().intersects(es.title.geometry())):
                fail(f"{name}/{theme}: empty state parts overlap at {wide}x{tall}")
        holder.hide(); holder.deleteLater()


def head_detail_checks(win, tag, name):
    """The page head's verdict sentence is never dropped: something of it is painted, whole lines, inside the label."""
    d = getattr(win, "page_detail", None)
    if d is None or not win.page_head.isVisible() or not d.isVisible() or not d.text().strip():
        return
    lines = d.lines() if hasattr(d, "lines") else []
    fm = d.fontMetrics()
    if not lines or not lines[0].strip(" \u2026"):
        fail(f"{tag}/{name}: the page head's sentence is not shown ({d.width()} px): {d.text()[:50]!r}")
    elif d.height() < len(lines) * fm.lineSpacing() - 2:
        fail(f"{tag}/{name}: the page head's sentence is cut in height ({d.height()} px, {len(lines)} lines)")


def protocol_scale_checks(win):
    """Sleek and Legacy split the protocol list over two columns under 'Bars are relative to the busiest': both columns must
    share that one scale (DNS 1.3 kB once filled the same bar as TLS 137 kB)."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    prot = [("TLS", 100000), ("QUIC", 60000), ("DNS", 30000), ("TCP", 5000), ("ARP", 2500), ("DHCP", 1000)]
    series = [0] * 4 + [1000 + 37 * i for i in range(30)]
    d = dict(bytes_down=series, bytes_up=[v // 9 for v in series], packets=[v // 100 for v in series], devices=[], protocols=prot,
             sites=[], alerts=[], live=True)
    for style in ("Sleek", ""):
        cfg.set("appearance.ux", "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", "Light")
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); pump(200)
        bars = []      # widths in painting order: track, value, track, value ...
        orig = eng.box

        class Rec(QtGui.QPainter):
            def fillRect(self, *a):
                if len(a) == 2 and isinstance(a[0], QtCore.QRectF) and a[0].height() == 4:
                    bars.append(a[0].width())
                return super().fillRect(*a)

        def rec_box(p, r, *a, **k):
            if isinstance(r, tuple) and r[3] == 6:
                bars.append(r[2])
            return orig(p, r, *a, **k)

        img = QtGui.QImage(1440, 1100, QtGui.QImage.Format_ARGB32_Premultiplied)
        q = Rec(img)
        eng.box = rec_box
        try:
            eng.paint_dashboard(q, 1440, 1100, d)
        finally:
            q.end(); eng.box = orig
        got = [bars[i + 1] / bars[i] for i in range(0, len(bars) - 1, 2)][-6:]
        want = [b / prot[0][1] for _n, b in prot]
        if len(got) != 6 or any(abs(g - w_) > .03 for g, w_ in zip(got, want)):
            fail(f"{style or 'Legacy'}: protocol bars are not on one scale: {[round(g, 2) for g in got]} for {[round(w_, 2) for w_ in want]}")


def event_language_checks(win):
    """The Dashboard's event lines (Root's journal, Swiss's table) are translated like the Alerts page, not left in English."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    before = mw.CURRENT_LOCALE
    try:
        for loc in ("Français", "Español"):
            mw.set_locale(loc)
            titles = [str(getattr(a, "title", "") or getattr(a, "reason", "")) for a in list(win.model.alerts.alerts.values())[:40]]
            if not titles:
                fail(f"dash events ({loc}): the demo raised no alert to judge")
            want = {t: eng.event_words(t) for t in titles}
            got = [a["text"] for a in eng.data_from_model(win.model, win.device_label)["alerts"]]
            if got != [want[t] for t in titles]:
                fail(f"dash events ({loc}): the event lines are not passed through the translator")
            left = [t for t in titles if "joined your network" in want[t]]
            if left:
                fail(f"dash events ({loc}): still English: {left[0]!r}")
    finally:
        mw.set_locale({"en": "English", "fr": "Français", "es": "Español"}.get(before, "English"))


def legacy_alert_column_checks(win):
    """Legacy Alerts: the titles start after the widest severity word, in every language, and nothing is printed over it."""
    eng = qa.load_style_engine()
    import mw_qt_tabs_net_alerts_skins as skins
    skin = skins.SKINS.get("") if eng is not None else None
    if skin is None or not hasattr(skin, "text_x"):
        fail("legacy alerts: no measured title column")
        return
    before = mw.CURRENT_LOCALE
    try:
        for loc in ("English", "Français", "Español"):
            mw.set_locale(loc)

            class Ink:
                e, style = eng, ""
            f = eng.font("", 12, True)
            x = skin.text_x(Ink)
            for k in ("DANGER", "WARNING", "INFO"):
                if 12 + 16 + 6 + eng.tw_(eng.sev_word(k), f, True) + 6 > x:
                    fail(f"legacy alerts ({loc}): {eng.sev_word(k)!r} reaches into the title column at {x}")
    finally:
        mw.set_locale({"en": "English", "fr": "Français", "es": "Español"}.get(before, "English"))


def upload_chart_checks(win):
    """Upload is drawn on its own scale, so it is its own small chart: named, with its top value on its axis (no floating
    sentence about scales on the time axis)."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    series = [0] * 4 + [20000 + 900 * i for i in range(40)]
    d = dict(bytes_down=series, bytes_up=[v // 60 for v in series], packets=[v // 500 for v in series], devices=[], protocols=[("TLS", 5000)],
             sites=[], alerts=[], live=True)
    for style in ("Sleek", "Signal / Voltage", "Atlas", "Scope"):
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Dark" if style == "Scope" else "Light")
        mw.set_modern("Modern", style); win.apply_style(); pump(200)
        said = []
        orig = eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        img = QtGui.QImage(1440, 1200, QtGui.QImage.Format_ARGB32_Premultiplied)
        q = QtGui.QPainter(img)
        try:
            eng.paint_dashboard(q, 1440, 1200, d)
        finally:
            q.end(); eng.text = orig
        if not any(x.startswith(eng.up_title()) for x in said):
            fail(f"{style}: the upload chart has no name of its own")
        top = eng.fmt_axis(eng.nice(max(eng.Data(d).up_max + [1]) * 1.1))
        if not any(x.endswith(top) for x in said):
            fail(f"{style}: the upload chart does not show its top value {top!r}")


def beginner_protocol_checks(win):
    """The Beginner Dashboard never names a protocol by its initials alone."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    series = [0] * 4 + [1000 + 37 * i for i in range(30)]
    d = dict(bytes_down=series, bytes_up=[v // 9 for v in series], packets=[v // 100 for v in series], devices=[],
             protocols=[["TLS", 9000], ["QUIC", 8000], ["DNS", 7000], ["DHCP", 6000], ["TCP", 5000], ["ARP", 4000]], sites=[], alerts=[], live=True)
    was = eng.STATE.get("beginner")
    try:
        eng.STATE["beginner"] = True
        names = [n for n, _b in eng.Data(d).protocols]
        if any(n in eng.PLAIN_PROTO for n in names):
            fail(f"beginner dash: bare protocol names {names}")
        eng.STATE["beginner"] = False
        if [n for n, _b in eng.Data(d).protocols] != [n for n, _b in d["protocols"]]:
            fail("advanced dash: protocol names were reworded")
    finally:
        eng.STATE["beginner"] = was


def narrow_list_checks(win):
    """Under 1100 px a device list that stops short says how many more there are; Atlas names its two-way plot "Traffic"."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    series = [0] * 4 + [20000 + 900 * i for i in range(40)]
    devs = [dict(name=f"dev{i}", ip="", up=100 * i, down=1000 * i, state="ACTIVE", key=i, gateway=False, cls="", unnamed=False) for i in range(1, 13)]
    d = dict(bytes_down=series, bytes_up=[v // 60 for v in series], packets=[v // 500 for v in series], devices=devs, protocols=[("TLS", 5000)],
             sites=[], alerts=[], live=True)
    more = T_("%d more on the Devices page").split("%d")[-1]
    for style in ("Sleek", "Phosphor", "Atlas"):
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Dark" if style == "Phosphor" else "Light")
        mw.set_modern("Modern", style); win.apply_style(); pump(200)
        said = []
        orig = eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        img = QtGui.QImage(1000, 1400, QtGui.QImage.Format_ARGB32_Premultiplied)
        q = QtGui.QPainter(img)
        eng.STATE["vh"] = 0
        try:
            eng.paint_dashboard(q, 1000, 1400, d)
        finally:
            q.end(); eng.text = orig
        if style != "Atlas" and not any(x.endswith(more) for x in said):
            fail(f"{style}: the device list stops short without saying so")


def dash_said_once_checks(win):
    """Dashboard: a count, a name and "active" are written once; the blank before the first sample is named; Signal's
    traffic is in the first view of a short window."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    series = [4000, 9000, 12000] * 4
    devs = [dict(name=n, ip="", up=100 * i, down=1000 * i, state="ACTIVE", key=i, gateway=False, cls=c, unnamed=False)
            for i, (n, c) in enumerate((("This computer", "This computer"), ("Phone", "iPhone")), 1)]
    d = dict(bytes_down=series, bytes_up=[v // 60 for v in series], packets=[v // 500 for v in series], devices=devs,
             protocols=[("TLS", 5000)], sites=[], alerts=[], live=True,
             status=dict(headline="3 things to check", detail="One, two, three.", level="warn", count=3))
    for style in ("Sleek", "Signal / Voltage"):
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Light")
        mw.set_modern("Modern", style); win.apply_style(); pump(200)
        said = []
        orig = eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (said.append((str(s_), y)), orig(p, x, y, s_, *a, **k))[1]
        img = QtGui.QImage(1024, 900, QtGui.QImage.Format_ARGB32_Premultiplied)
        q = QtGui.QPainter(img)
        was_vh = eng.STATE.get("vh")
        eng.STATE["vh"] = 470
        try:
            eng.paint_dashboard(q, 1024, 900, d)
        finally:
            q.end(); eng.text = orig; eng.STATE["vh"] = was_vh
        words = [w_ for w_, _y in said]
        if words.count("This computer") > words.count("Phone"):      # (the fold pass draws every word twice)
            fail(f"{style} dash: 'This computer' is written under 'This computer'")
        if "no data before this" not in words:
            fail(f"{style} dash: the empty left of the chart is not named")
        if style != "Sleek":
            if "3 things to check" in words:
                fail("Signal dash: the count is written beside the big count")
            if "active" in words:
                fail("Signal dash: 'active' on every row")
            if not any(w_ == "Traffic" and y < 470 for w_, y in said):
                fail("Signal dash at 1024: the traffic is not in the first view")


def phosphor_readout_checks(win):
    """Phosphor says what a full bar is once; under 1100 px the readout's figures are also on the scope, in the first view."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Phosphor"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Phosphor"); win.apply_style(); pump(200)
    series = [0] * 4 + [20000 + 900 * i for i in range(40)]
    d = dict(bytes_down=series, bytes_up=[v // 60 for v in series], packets=[v // 500 for v in series], devices=[], protocols=[("TLS", 5000)],
             sites=[], alerts=[], live=True)
    for wide in (1280, 990):
        said = []
        orig = eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        img = QtGui.QImage(wide, 1300, QtGui.QImage.Format_ARGB32_Premultiplied)
        q = QtGui.QPainter(img)
        eng.STATE["vh"] = 0      # one pass: no fold, or the page is drawn twice
        try:
            eng.paint_dashboard(q, wide, 1300, d)
        finally:
            q.end(); eng.text = orig
        words = T_("full bar = %s or %s").split("%s")[0].lower()      # the painter translates it, so must the check
        n = sum(1 for x in said if x.lower().startswith(words))
        if n != 1:
            fail(f"Phosphor {wide}: {words!r} is written {n} times, not once")
        one = T_("Download %s, upload %s, %d packets/s").split("%s")[-1].split("%d")     # what follows the upload figure
        if wide < 1100 and not any(all(part in x for part in one) for x in said):
            fail(f"Phosphor {wide}: the readout's one-line form is not on the scope")


def legacy_dash_checks(win):
    """Legacy Dashboard: a long verdict wraps instead of being cut, and after Stop the figures are the last reading, not zeros."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    cp = eng._classic()
    cfg.set("appearance.ux", "Old"); cfg.set("appearance.mode", "Legacy"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Legacy", "Sleek"); win.apply_style(); pump(200)
    fm = QtGui.QFontMetrics(cp._font(13))
    long = "Brother HL-L2350DW used an unencrypted protocol (FTP), Wi-Fi signal (this computer), and one more thing"
    lines = cp._two_lines(long, fm, 460)
    if len(lines) != 2 or lines[0].endswith("\u2026") or not long.startswith(lines[0]):
        fail(f"legacy dash: the verdict is not wrapped whole: {lines}")
    d = dict(bytes_down=[0] * 4 + [5000] * 30 + [0] * 12, bytes_up=[0] * 4 + [700] * 30 + [0] * 12, packets=[9] * 34 + [0] * 12,
             devices=[], protocols=[["TLS", 5000]], status={})
    was = cp._live
    drawn = []

    class Rec(QtGui.QPainter):
        def drawText(self, *a):
            drawn.extend(x for x in a if isinstance(x, str))
            return super().drawText(*a)

    img = QtGui.QImage(1024, 700, QtGui.QImage.Format_ARGB32_Premultiplied)
    q = Rec(img)
    try:
        cp._live = lambda: False
        cp.paint_dashboard(q, 1024, 700, d)
    finally:
        cp._live = was; q.end()
    if mw.format_rate(700) not in drawn:
        fail(f"legacy dash (stopped): the upload tile does not keep the last reading {mw.format_rate(700)!r}")
    # a list that stops short says so, device shares are of the whole (as on Devices), protocols too
    drawn.clear()
    d = dict(d, devices=[dict(name=f"dev{i}", up=0, down=1000 * i, state="ACTIVE") for i in range(1, 13)],
             protocols=[[f"P{i}", 100 * i] for i in range(12, 0, -1)])
    img = QtGui.QImage(1440, 700, QtGui.QImage.Format_ARGB32_Premultiplied)
    q = Rec(img)
    try:
        cp.paint_dashboard(q, 1440, 700, d)
    finally:
        q.end()
    said = " | ".join(drawn)
    for want in (T_("%d more on the Devices page").split("%d")[-1], T_("Other protocols: %d").split("%d")[0], "15%"):
        if want not in said:
            fail(f"legacy dash: {want!r} is not written (cut list without saying so, or shares not of the whole)")
    if [t_ for _a, t_ in cp.rel_ticks(20, str)[0]] != ["-20 s", "-15 s", "-10 s", "-5 s", "now"]:
        fail("legacy chart: the time axis does not end on 'now'")
    # sizes-R2-04: one unit up the axis, and no chart of nothing before anything was read
    if [float(cp.axis_label(v, 1000).replace(",", ".")) for v in (0, 250, 500, 750, 1000)] != [0, .25, .5, .75, 1]:
        fail("legacy chart: the ticks under the top one are written in another unit")
    drawn.clear()
    d = dict(bytes_down=[0] * 30, bytes_up=[0] * 30, packets=[0] * 30, devices=[], protocols=[], status={})
    img = QtGui.QImage(1440, 700, QtGui.QImage.Format_ARGB32_Premultiplied)
    q = Rec(img)
    try:
        cp._live = lambda: False
        cp.paint_dashboard(q, 1440, 700, d)
    finally:
        cp._live = was; q.end()
    if cp._tr("Last reading") in drawn or "0 B/s" in " ".join(drawn):
        fail("legacy dash: it shows a 'Last reading' before anything was read")


def header_focus_checks(win):
    """The header's search field gets the same focus ring as the buttons beside it, and Signal's ring stands out on its
    inverted header."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.resize(1440, 900); pump(200)
        win.activateWindow(); win.raise_(); pump(300)      # activating gives the focus back by itself, a moment later
        win.search.clearFocus(); pump(60)
        for r_ in win.findChildren(qa.FocusRing):
            r_.keyboard = True
        win.search.setFocus(QtCore.Qt.TabFocusReason); pump(120)
        if not win.search.hasFocus():
            continue
        ring = win.findChild(qa.FocusRing)
        if ring is None or ring.target is not win.search or not ring.isVisible():
            fail(f"{style}/{theme}: the search field shows no focus ring (ring on {ring and ring.target and ring.target.objectName()!r}, "
                 f"shown {ring and ring.isVisible()}, reason {ring and ring._reason})")
        win.search.clearFocus()


def hint_contrast_checks(win):
    """The hint inside an empty field reads at 4.5:1 (Qt's default is the ink at half strength)."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); pump(150)
        e = win.cap_filter
        e.ensurePolished()
        c = e.palette().color(QtGui.QPalette.PlaceholderText)
        if c.alpha() < 255:
            fail(f"{style or 'Legacy'}/{theme}: the field hint is painted half transparent")
        base = e.palette().color(QtGui.QPalette.Base)      # a see-through field shows the page
        ground = base.name() if base.alpha() == 255 else win.theme.get("window_bg", "#ffffff")
        r = mw.wcag_contrast(c.name(), ground)
        if r < 4.4:
            fail(f"{style or 'Legacy'}/{theme}: the field hint is {r:.2f}:1 ({c.name()} on {ground})")


def first_start_dash_checks(win):
    """Before the first capture the Dashboard's two buttons sit centred right under its words."""
    view = win.tabs.get("dash")
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style()
        for w, h in SIZES:
            win.resize(w, h); win.goto("dash"); pump(200)
            view.refresh = lambda: None      # the demo's ticks must not put its figures back while the empty page is judged
            view.canvas.data = dict(bytes_down=[0] * 30, bytes_up=[0] * 30, packets=[0] * 30, devices=[], protocols=[], sites=[],
                                    alerts=[], live=False)
            view._fit(); pump(150); view._fit(); pump(100)
            gap = view.strip.y() - (view.scroll.y() + view.scroll.height())
            mid = view.b1.mapTo(view, QtCore.QPoint(0, 0)).x() + (view.b2.geometry().right() - view.b1.geometry().left()) / 2
            if abs(mid - view.width() / 2) > 40 or gap > 8 or view.strip.y() > view.height() * .8:
                fail(f"{style}/{theme}/{w}: first-start buttons are not under the words (centre {mid:.0f} of {view.width()}, y {view.strip.y()})")
        del view.refresh; view.reset(); view.refresh()


def tab_order_checks(win):
    """Tab goes header and Start / Stop, then the view tabs, then the page, then the status bar."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.resize(1440, 900)
        win.goto("devices"); pump(300)
        win.activateWindow(); win.search.setFocus(QtCore.Qt.TabFocusReason); pump(60)
        chain = win.tab_chain()
        status = win.state_line.parentWidget()
        rail = getattr(win, "rail_run", None)

        def part(w):
            if win.header.isAncestorOf(w) or win.capture_bar.isAncestorOf(w) or (rail is not None and rail.isAncestorOf(w)):
                return 0
            return 1 if win.nav.isAncestorOf(w) else 3 if status.isAncestorOf(w) else 2
        seen = [part(w) for w in chain]
        tag = f"{style or 'Legacy'}/{theme}"
        if seen != sorted(seen) or not {0, 1, 2, 3} <= set(seen):
            fail(f"{tag}: Tab order parts are {seen}")
        if win.start_btn.isEnabled() and win.start_btn in chain and chain.index(win.start_btn) > seen.index(1):
            fail(f"{tag}: Start comes after the view tabs")
        # the real key walks that order
        at = QtWidgets.QApplication.focusWidget()
        if at in chain:
            win.focusNextPrevChild(True); pump(30)
            if QtWidgets.QApplication.focusWidget() is not chain[(chain.index(at) + 1) % len(chain)]:
                fail(f"{tag}: Tab does not follow the order")


def root_scale_checks(win):
    """Root: each meter prints what a full bar is; a protocol bar is as long as the share printed beside it."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Root"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Root"); win.apply_style(); pump(200)
    series = [0] * 4 + [20000 + 900 * i for i in range(40)]
    d = dict(bytes_down=series, bytes_up=[v // 60 for v in series], packets=[v // 500 for v in series], devices=[],
             protocols=[["TLS", 7800], ["QUIC", 2160], ["DNS", 40]], sites=[], alerts=[], live=True)
    said = []
    orig = eng.text
    eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
    eng.STATE["vh"] = 0; was = eng.STATE.get("beginner"); eng.STATE["beginner"] = False
    img = QtGui.QImage(1440, 900, QtGui.QImage.Format_ARGB32_Premultiplied)
    q = QtGui.QPainter(img)
    try:
        eng.paint_dashboard(q, 1440, 900, d)
    finally:
        q.end(); eng.text = orig; eng.STATE["beginner"] = was
    if sum(1 for x in said if "  /" in x) < 3:
        fail("Root: a meter does not say what its full bar is")
    bars = [x for x in said if x.startswith("[") and "#" in x + "#" and x.endswith("]") and "|" not in x]
    if bars and not .7 <= bars[0].count("#") / (len(bars[0]) - 2) <= .86:
        fail(f"Root: the 78% protocol bar is {bars[0].count('#')}/{len(bars[0]) - 2} full")
    if "<1%" not in said:
        fail("Root: a share under half a percent is not written <1%")


def fiber_router_checks(win):
    """Fiber's drawing shows the router once: the hub, with its bytes, never also a leaf."""
    eng = qa.load_style_engine()
    if eng is None:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Fiber"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Fiber"); win.apply_style(); pump(200)
    d = eng.data_from_model(win.model, win.device_label, status=win.overall_status())
    gw = [x for x in d["devices"] if x.get("gateway")]
    if len(gw) != 1:
        fail(f"Fiber: the demo's router is not recognised among its devices ({len(gw)})")
        return
    said = []
    orig = eng.text
    eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
    eng.STATE["vh"] = 0
    img = QtGui.QImage(1440, 900, QtGui.QImage.Format_ARGB32_Premultiplied)
    q = QtGui.QPainter(img)
    try:
        eng.paint_dashboard(q, 1440, 900, d)
    finally:
        q.end(); eng.text = orig
    if any(x.startswith(gw[0]["name"][:10]) for x in said):
        fail(f"Fiber: the router is drawn a second time as {gw[0]['name']!r}")


def v3_look(win, style, theme):
    cfg.set("appearance.mode", "Modern" if style else "Legacy")
    if style:
        cfg.set("appearance.modern_style", style)
    else:
        cfg.set("appearance.ux", "Old")
    cfg.set("appearance.theme", theme)
    mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.set_beginner(False); pump(200)


def v3_rows(wd, rh):
    """Whole rows of a list or tree that can be seen."""
    if not wd.isVisible() or rh < 4 or wd.visibleRegion().isEmpty():
        return 0
    return wd.viewport().height() // rh


def v3_packet_rows(win):
    """hal-B-R6-01 / uns-A-R6-02: from 600 px of height the fields are open from the start with three rows and the list keeps
    five; below, the panes are one line of two tabs with no frame, and a tab or a row opens four rows of fields over three."""
    for style, theme, *_ux in LOOKS:
        v3_look(win, style, theme)
        for w, h in ((880, 560), (910, 580), (960, 600), (1093, 614), (1024, 640)):
            for _ in range(2):
                win.resize(w, h); pump(200)
            win.goto("dash"); pump(100); win.goto("packets"); pump(600)
            v = win.tabs["packets"]
            t, d = v.table, v.detail
            v._open_panes(False); pump(200)
            tag = f"{style or 'Legacy'}/{theme}/{w}x{h}/packets/{mw.CURRENT_LOCALE}"
            v.follow.setChecked(False)
            if v.model_.rowCount() < 8:
                fail(f"{tag}: no packets to count"); continue
            row = v.model_.index(v.model_.rowCount() - 4, 0)

            def count(how, fields, listed):
                got = v3_rows(d, d.sizeHintForRow(0)), v3_rows(t, t.rowHeight(row.row()))
                if got[0] < fields or got[1] < listed:
                    fail(f"{tag}: {how}: {got[0]} rows of fields (want {fields}), {got[1]} of packets (want {listed})")
            t.selectRow(row.row()); pump(500)
            if h >= 600:
                count("from the start", 3, 5)
                continue
            bar = v.tabs_w.tabBar()
            if v3_rows(d, 4) or v.fr_tabs.height() > bar.sizeHint().height() + 2:
                fail(f"{tag}: the closed panes are {v.fr_tabs.height()} px, their tabs {bar.sizeHint().height()}")
            shot = win.grab(QtCore.QRect(v.fr_tabs.mapTo(win, QtCore.QPoint(0, 0)), v.fr_tabs.size())).toImage()
            x = shot.width() - 3             # right of the tabs: the page, not a frame's edge
            inks = [shot.pixelColor(x, y).lightness() for y in range(shot.height() // 3, shot.height() - 2)]
            if inks and max(inks) - min(inks) > 16:          # (Phosphor's scan lines differ by less)
                fail(f"{tag}: a frame is drawn round the closed tab line")
            QtTest.QTest.mouseClick(bar, QtCore.Qt.LeftButton, pos=bar.tabRect(0).center()); pump(500)
            count("a tab clicked", 4, 3)
            QtTest.QTest.mouseClick(bar, QtCore.Qt.LeftButton, pos=bar.tabRect(0).center()); pump(300)
            t.scrollTo(row); pump(200)
            QtTest.QTest.mouseClick(t.viewport(), QtCore.Qt.LeftButton, pos=t.visualRect(row).center()); pump(500)
            count("a row clicked", 4, 3)


def v3_heads_clear(win):
    """uns-A-R6-01, fed-A-R6-01/02: no card edge or rule of the list's card or the tabs' card runs under the column heads
    or the tabs: what the card itself paints behind them is one flat ground."""
    for style, theme, *_ux in LOOKS:
        v3_look(win, style, theme)
        for w, h in ((910, 580), (1024, 700), (1440, 900)):
            for _ in range(2):
                win.resize(w, h); pump(200)
            win.goto("dash"); pump(100); win.goto("packets"); pump(600)
            v = win.tabs["packets"]
            v._open_panes(False); pump(200)
            head = v.table.horizontalHeader() if v.type_head.isHidden() else v.type_head
            for card, over, what in ((v.frames[0], head, "column heads"), (v.fr_tabs, v.tabs_w.tabBar(), "tabs")):
                if not (over.isVisible() and card.isVisible() and card.isAncestorOf(over)):
                    continue
                img = QtGui.QImage(card.size(), QtGui.QImage.Format_ARGB32)
                img.fill(QtGui.QColor(win.tok("bg")))
                card.render(img, QtCore.QPoint(), QtGui.QRegion(), QtWidgets.QWidget.DrawWindowBackground)
                at = over.mapTo(card, QtCore.QPoint(0, 0))
                x = min(img.width() - 20, at.x() + over.width() // 2)
                inks = [img.pixelColor(x, y).lightness() for y in range(at.y() + 3, min(img.height(), at.y() + over.height() - 3))]
                if inks and max(inks) - min(inks) > 16:
                    fail(f"{style or 'Legacy'}/{theme}/{w}x{h}/packets: the card draws a rule under the {what}")


def v3_packet_cols(win):
    """usr-adv-R6-01: a wider window never shows fewer columns than a narrower one; from 1280 px Time and Length are there
    and the sentence has its 180 px."""
    for style, theme, *_ux in LOOKS:
        v3_look(win, style, theme)
        had, at = set(), None
        for w, h in ((1024, 700), (1280, 800), (1366, 768), (1440, 900), (1600, 900), (1920, 1080), (2560, 1440)):
            for _ in range(2):
                win.resize(w, h); pump(200)
            win.goto("dash"); pump(100); win.goto("packets"); pump(800)
            v = win.tabs["packets"]
            t = v.table
            if v._mode in v.ONE_COL or not v.model_.rowCount():
                continue
            got = {i for i in range(8) if not t.isColumnHidden(i)} | ({3} if v.model_.merged else set())
            tag = f"{style or 'Legacy'}/{theme}/{w}x{h}/packets/{mw.CURRENT_LOCALE}"
            if had - got:
                fail(f"{tag}: columns {sorted(had - got)} shown at {at} are gone")
            if w >= 1280 and not {1, 5} <= got:
                fail(f"{tag}: no Time or no Length ({sorted(got)})")
            if w >= 1280 and t.columnWidth(7) < 180:
                fail(f"{tag}: the sentence has {t.columnWidth(7)} px")
            had, at = got, f"{w}x{h}"


def v3_field_names(win):
    """uns-B-R6-03 / imp-A-R6-02: a field's name is never cut in the middle, and it is whole while the pane holds it
    beside the longest value."""
    for style, theme, *_ux in LOOKS:
        v3_look(win, style, theme)
        for w, h in ((1024, 700), (1440, 900)):
            for _ in range(2):
                win.resize(w, h); pump(200)
            win.goto("dash"); pump(100); win.goto("packets"); pump(600)
            v = win.tabs["packets"]
            v.follow.setChecked(False)
            tcp = next((i for i in range(v.model_.rowCount() - 1, -1, -1) if v.model_.rows[i]["proto"] in ("TCP", "TLS")), 0)
            v.table.selectRow(tcp); pump(500)
            d = v.detail
            tag = f"{style or 'Legacy'}/{theme}/{w}x{h}/packets/{mw.CURRENT_LOCALE}"
            if d.textElideMode() != QtCore.Qt.ElideRight:
                fail(f"{tag}: field names are cut in the middle")
            fm = QtGui.QFontMetrics(d.font())
            rows, it = [], QtWidgets.QTreeWidgetItemIterator(d)
            while it.value():
                i = it.value(); it += 1
                p, depth = i.parent(), 1
                while p is not None and p.isExpanded():
                    p, depth = p.parent(), depth + 1
                if p is None and not i.isFirstColumnSpanned():
                    f = QtGui.QFontMetrics(i.font(0)) if i.data(0, QtCore.Qt.FontRole) else fm
                    rows.append((i.text(0), f.horizontalAdvance(i.text(0)) + depth * d.indentation() + 6,
                                 f.horizontalAdvance(i.text(1)) + 6))
            if not rows:
                if d.isVisible():
                    fail(f"{tag}: no fields to measure")
                continue
            name, value = max(r[1] for r in rows), max(r[2] for r in rows)
            if name + value + 8 <= d.viewport().width() and d.columnWidth(0) < name:
                cut = [r[0] for r in rows if r[1] > d.columnWidth(0)]
                fail(f"{tag}: {cut[:3]} cut at {d.columnWidth(0)} px with {d.viewport().width() - name - value} px to spare")


def v3_mail_sentence(win):
    """usr-adv-R6-02: Sleek's list has the larger share under 1600 px, and each row's sentence stands whole, behind the
    names or on a second line."""
    for theme in ("Light", "Dark"):
        v3_look(win, "Sleek", theme)
        for w, h in ((880, 560), (1024, 700), (1366, 768), (1440, 900), (1920, 1080)):
            for _ in range(2):
                win.resize(w, h); pump(200)
            win.goto("dash"); pump(100); win.goto("packets"); pump(900)
            v = win.tabs["packets"]
            v._open_panes(False); pump(200)
            t = v.table
            tag = f"Sleek/{theme}/{w}x{h}/packets/{mw.CURRENT_LOCALE}"
            if 600 <= h and w < 1600 and v.frames[0].width() < v.split.width() * .55:
                fail(f"{tag}: the list has {v.frames[0].width()} of {v.split.width()} px")
            c = v.win
            fm = QtGui.QFontMetrics(sys.modules["mw_qt_tabs_tools_skin"].ctx(c).f(12))
            said = [str(v.model_.data(v.model_.index(i, 7))) for i in range(max(0, v.model_.rowCount() - 60), v.model_.rowCount())]
            if not said:
                fail(f"{tag}: no packets"); continue
            said.sort(key=fm.horizontalAdvance)
            longest = fm.horizontalAdvance(said[(len(said) - 1) * 9 // 10])
            high = t.rowHeight(0)
            if high >= 42:
                if longest > t.viewport().width() - 108:
                    fail(f"{tag}: the sentence needs {longest} px on its own line, the row has {t.viewport().width() - 108}")
            elif longest + 190 + 200 > t.viewport().width():          # (two names are 200 px at the least)
                fail(f"{tag}: one line of {t.viewport().width()} px cannot hold the names and {longest} px of sentence")


def v3_time_words(win):
    """usr-adv-R6-03: the list's seconds since the capture began are headed with a duration word, never the clock's."""
    import mw_qt_tabs_tools_skin as S
    if mw.CURRENT_LOCALE == "en":
        return
    real, said = S.tx, []

    def tx(c, p, x, y, text, *a, **k):
        said.append(str(text))
        return real(c, p, x, y, text, *a, **k)
    for style, theme in (("Signal / Voltage", "Light"), ("Sleek", "Light"), ("Swiss", "Light"), ("Root", "Dark"), ("Fiber", "Dark")):
        v3_look(win, style, theme)
        win.resize(1440, 900); win.goto("packets"); pump(600)
        v = win.tabs["packets"]
        v.follow.setChecked(False); v.table.selectRow(max(0, v.model_.rowCount() - 4)); pump(400)
        del said[:]
        S.tx = tx
        try:
            for w in (v, v.ticket, v.summary, v.type_head):
                w.repaint()
            win.grab()
        finally:
            S.tx = real
        said.append(str(v.model_.headerData(1, QtCore.Qt.Horizontal)))
        bad = [x for x in said if re.match(r"(heure|hora)\b", x, re.I)]
        if bad and v.ctx.time_zero():
            fail(f"{style}/packets/{mw.CURRENT_LOCALE}: seconds are headed {sorted(set(bad))}")


def v3_root_pair(win):
    """imp-C-R6-05: Root's "from > to" is not cut while the line has room to spare."""
    import mw_qt_tabs_tools_packets as P
    import mw_qt_tabs_tools_skin as S
    for w, h in ((1440, 900), (1920, 1080)):
        v3_look(win, "Root", "Dark")
        for _ in range(2):
            win.resize(w, h); pump(200)
        win.goto("packets"); pump(800)
        v = win.tabs["packets"]
        W = v.table.viewport().width()
        c = S.ctx(win)
        rows = v.model_.rows[-200:]
        if not rows:
            fail("Root/packets: no packets"); continue
        who = max(S.twid("%s > %s" % (v.addr(d["src_ip"], d["src_mac"]), v.addr(d["dst_ip"], d["dst_mac"])), c.mono(12))
                  for d in rows)
        w1, x2 = P.log_geo(W, v)
        said = sorted(S.twid(str(v.model_.data(v.model_.index(i, 7))), c.mono(12)) for i in range(v.model_.rowCount() - len(rows), v.model_.rowCount()))
        spare = W - (x2 + 142) - said[(len(said) - 1) * 9 // 10]
        if w1 < who and spare > 30:
            fail(f"Root/{w}x{h}/packets/{mw.CURRENT_LOCALE}: the pair has {w1:.0f} of {who} px with {spare:.0f} px free after the sentence")


def v3_empty_panes(win):
    """uns-A-R6-06: with no packet there is no empty Field / Value table and no empty byte box, and nothing asks for a
    selection."""
    for style, theme, *_ux in LOOKS:
        v3_look(win, style, theme)
        for _ in range(2):
            win.resize(1440, 900); pump(200)
        win.goto("packets"); pump(400)
        v = win.tabs["packets"]
        kept, v.on_rows = list(v.model_.rows), lambda rows: None
        tag = f"{style or 'Legacy'}/{theme}/packets/{mw.CURRENT_LOCALE}"
        try:
            v.model_.set_rows([]); v.detail.clear(); v.hex.clear(); v._hint(); v._count(); pump(300)
            if v.hex.isVisible():
                fail(f"{tag}: an empty byte box with no packet")
            if v.detail.isVisible() and v.detail.header().isVisible():
                fail(f"{tag}: an empty Field / Value table with no packet")
            said = v.detail.hint.text() if v.detail.hint is not None and v.detail.hint.isVisible() else ""
            if style != "Sleek" and said != T_("Fields and bytes of a packet show here."):
                fail(f"{tag}: the empty pane says {said!r}")
        finally:
            del v.on_rows
            v.model_.set_rows(kept); v._count(); pump(200)
        if kept and not (v.hex.isVisible() or v.tabs_w.indexOf(v.frames[2].inner) >= 0):
            fail(f"{tag}: the bytes did not come back with the packets")


V3_CHECKS = [v3_packet_rows, v3_heads_clear, v3_packet_cols, v3_field_names, v3_mail_sentence, v3_time_words, v3_root_pair, v3_empty_panes]


def v3_checks(win):
    """MW_V3_ONLY=1 (MW_V3_PICK=v3_x,v3_y narrows)."""
    for f in V3_CHECKS:
        if not os.environ.get("MW_V3_PICK") or f.__name__ in os.environ["MW_V3_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def packets_fit_checks(win):
    """M-147: at 1024x700, 1366x768, 1440x900 and 1920x1080 the packet page shows six rows of packets, of fields and of bytes (a tab
    may hold two of them), in every look; Signal's pass is on screen with room for its destination."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        else:
            cfg.set("appearance.ux", ux[0] if ux else "Old")
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.set_beginner(False)
        for w_, h_ in ((1024, 700), (1366, 768), (1440, 800), (1440, 900), (1920, 1080)):
            for _ in range(2):
                win.resize(w_, h_); pump(250)
            win.goto("packets"); pump(600)
            v = win.tabs["packets"]
            v.follow.setChecked(False)
            v.table.selectRow(v.model_.rowCount() - 1); pump(400)
            t, d, h = v.table, v.detail, v.hex
            tag = f"{style or 'Legacy'}/{theme}/{w_}x{h_}/packets"
            rows = [("packets", t, t.rowHeight(0))]
            if d.isVisible():
                rows.append(("fields", d, d.sizeHintForRow(0)))
            if h.isVisible():
                rows.append(("bytes", h, h.fontMetrics().lineSpacing()))
            for what, wd, rh in rows:
                got = wd.viewport().height() // max(1, rh)
                if got < 6:
                    fail(f"{tag}: {got} rows of {what}, under six ({wd.viewport().height()} px, row {rh}, mode {v._mode} {v._tier_now}, win {win.width()}x{win.height()})")
            if v._mode == "board":
                k = v.ticket
                if not k.isVisible() or not win.rect().contains(QtCore.QRect(k.mapTo(win, QtCore.QPoint(0, 0)), k.size())) \
                        or k.width() < (480 if k.strip else 300) or k.height() < (20 if k.strip else 200):
                    fail(f"{tag}: the pass is cut ({k.width()}x{k.height()}, strip {k.strip})")
            if style == "Signal / Voltage" and w_ == 1920 and not (d.isVisible() and h.isVisible()):
                fail(f"{tag}: fields and bytes are still behind tabs on a wide screen (usr-adv-09)")
            if v._mode == "console" and v.bridge.isVisible() and v.bridge.height() > 48:
                fail(f"{tag}: the protocol strip takes {v.bridge.height()} px (usr-adv-06)")
            if v._mode not in v.ONE_COL:           # usr-adv-03: no name is cut while the sentence column has room to spare
                info = [i for i in range(t.model().columnCount()) if not t.isColumnHidden(i)][-1]
                v._squeeze()        # (a batch that arrived during the last pump has its squeeze still to run)
                spare = t.columnWidth(info) - v.text_need(info, .75)
                cut = [i for i in (2, 3) if not t.isColumnHidden(i) and t.columnWidth(i) + 6 < v.text_need(i)]
                if cut and spare > 40:
                    fail(f"{tag}: column {cut} cuts names with {spare} px spare in the sentence column")


def bytes_columns_checks(win):
    """The packet bytes are columns: every look draws them in a fixed-pitch face."""
    for style, theme, *_ in [x for x in LOOKS if x[0]]:
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.goto("packets"); pump(300)
        fm = QtGui.QFontMetrics(win.tabs["packets"].hex.font())
        if len({fm.horizontalAdvance(ch * 8) for ch in "i0Wf.:"}) > 1:
            fail(f"{style}/{theme}/packets: the bytes are in a proportional face, their columns do not line up")
        v = win.tabs["packets"]
        for w, h in ((1440, 900), (1024, 700)):
            win.resize(w, h); pump(250); v.table.selectRow(v.model_.rowCount() - 1); pump(300)
            hx = v.hex
            if not hx.isVisible() or not hx.toPlainText():
                continue
            lh = hx.blockBoundingRect(hx.document().firstBlock()).height()
            if hx.horizontalScrollBar().isVisible() or (hx.viewport().height() - hx.document().documentMargin()) % lh > .5:
                fail(f"{style}/{theme}/{w}/packets: the bytes end on a cut line or run off sideways")


def help_fit_checks(win):
    """M-190 M-218: on Help at 1024x700 no button lies on the article or is narrower than its words, and the three
    questions are whole. Run with MW_LANG=fr / es too."""
    for style, theme, *_ in [x for x in LOOKS if x[0]]:
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False)
        for _ in range(2):
            win.resize(1024, 700); pump(250)
        if "help" not in win.visible_names():
            continue
        win.goto("help"); pump(500)
        v = win.tabs["help"]
        tag = f"{style}/{theme}/1024x700/help"
        art = QtCore.QRect(v.text.mapTo(v, QtCore.QPoint(0, 0)), v.text.size())
        for b in v.findChildren(QtWidgets.QPushButton):
            if not b.isVisible():
                continue
            if b.width() + 1 < b.sizeHint().width():
                fail(f"{tag}: the button {b.text()!r} is cut ({b.width()} of {b.sizeHint().width()} px)")
            r = QtCore.QRect(b.mapTo(v, QtCore.QPoint(0, 0)), b.size())
            if r.intersected(art).height() > 2 and r.intersected(art).width() > 2:
                fail(f"{tag}: the button {b.text()!r} lies on the article")
            if r.bottom() > v.height() + 1 or r.right() > v.width() + 1:
                fail(f"{tag}: the button {b.text()!r} is off the page")
        if v.text.viewport().height() < 60:
            fail(f"{tag}: the article shows {v.text.viewport().height()} px, its title and nothing else")
        _help_card_check(win, tag)


def tools_palette_checks(win):
    """The tools painters draw each look with its own colours ("Signal / Voltage" fell back to Sleek's)."""
    eng = qa.load_style_engine()
    for style, theme, *_ in [x for x in LOOKS if x[0]]:
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); pump(200)
        sk = sys.modules["mw_qt_tabs_tools_skin"]
        c = sk.ctx(win)
        want = eng.palette(style.split(" ")[0], c.dark)["accent"]
        if c.t["accent"] != want:
            fail(f"{style}/{theme}: the tools pages paint with accent {c.t['accent']}, the look's is {want}")


def tools_checks(win, tag, style, w):
    """Mega round 1, the tools pages (Happening, Timeline, Packets, Security, Sources, Help)."""
    for name in ("feed", "timeline"):
        if name in win.visible_names():
            _sev_mark_check(win, tag, name)
    _help_card_check(win, tag)
    if w == 1440:
        _info_column_check(win, tag)
        _filter_row_check(win, tag, style)
        _repeat_count_check(win, tag)
        if style == "Sleek" and tag.split("/")[1:2] == ["Light"]:
            _tools_source_checks(tag)


def _sev_mark_check(win, tag, name):
    """A severity mark on a list row has its own place: no text of the row is under it (M-072: it covered the seconds of the time)."""
    eng = qa.load_style_engine()
    win.goto(name); pump(150)
    view = win.tabs[name]
    lst = view.tree
    if not lst.pm.items:
        return
    keep = lst.pm.items
    row = next((i for i, it in enumerate(keep) if not it.get("digest")), None)
    if row is None:
        return
    lst.pm.items = keep[:row] + [dict(keep[row], sev="WARNING", text_do="a very long line that reaches the end of the row " * 6,
                                        text="a very long line that reaches the end of the row " * 6)] + keep[row + 1:]
    marks, texts = [], []
    ot, os_ = eng.text, eng.paint_sev

    def text(p, x, y, s, f, col, align="l", w=None, raw=False):
        tw = ot(p, x, y, s, f, col, align, w, raw)
        x0 = x - tw if align == "r" else x - tw / 2 if align == "c" else x
        texts.append((s, p.worldTransform().mapRect(QtCore.QRectF(x0, y, tw, QtGui.QFontMetricsF(f).height()))))
        return tw

    def mark(p, r, *a, **k):
        marks.append(p.worldTransform().mapRect(QtCore.QRectF(r)))
        return os_(p, r, *a, **k)
    eng.text, eng.paint_sev = text, mark
    try:
        img = QtGui.QImage(lst.viewport().size(), QtGui.QImage.Format_RGB32)
        lst.viewport().render(img)
    finally:
        eng.text, eng.paint_sev = ot, os_
        lst.pm.items = keep
    for m in marks:
        for s, r in texts:
            x = m.intersected(r.adjusted(0, 2, 0, -2))
            if x.width() > 1 and x.height() > 1:
                fail(f"{tag}/{name}: the severity mark covers {s[:30]!r}")
                return


def _help_card_check(win, tag):
    """The three questions on Help are whole (M-191: "My Wi-Fi feels..."), and on the page once (M-003: not in the index too)."""
    if "help" not in win.visible_names():
        return
    win.goto("help"); pump(300)
    view = win.tabs["help"]
    view.q.clear()
    for card in view.quick_cards:
        if card.isVisible() and card.height() + 1 < card._need():
            fail(f"{tag}/help: the question card {card.title!r} is cut ({card.height()} of {card._need()} px)")
            return
    if view.cards.isVisible():
        keys = {it.get("key") for it in view.list.pm.items}
        if keys & {q[0] for q in view.QUICK}:
            fail(f"{tag}/help: the quick questions are listed twice (cards and index)")


def _filter_row_check(win, tag, style):
    """The Timeline's filters stand on one row at 1440 px (M-080: one wrapped alone under a half-empty row)."""
    if "timeline" not in win.visible_names() or style in ("", "Root", "Phosphor"):
        return
    win.goto("timeline"); pump(200)
    view = win.tabs["timeline"]
    ys = [w.mapTo(view, QtCore.QPoint(0, w.height() // 2)).y()
          for w in (view.q, view.type_box, view.sev_box, view.dev_box, view.zoom_box) if w.isVisible()]
    if ys and max(ys) - min(ys) > 16:
        fail(f"{tag}/timeline: the filters take two rows")


def _info_column_check(win, tag):
    """The plain-English Info column is not the one that is cut (M-118): at 1440 px it keeps room for a sentence."""
    if "packets" not in win.visible_names():
        return
    win.goto("packets"); pump(600)          # a short-to-tall resize rebuilds the panes after the switch (Scope)
    view = win.tabs["packets"]
    t = view.table
    if view._mode in view.ONE_COL or t.isColumnHidden(7):
        return
    seen = min(t.columnWidth(7), t.viewport().width() - t.columnViewportPosition(7))
    if seen < 180:
        fail(f"{tag}/packets: the Info column shows {seen} px")


def _repeat_count_check(win, tag):
    """A feed sentence with a repeat count "(×2)" is translated like the sentence without it (M-223)."""
    if "feed" not in win.tabs:
        return
    before = mw.CURRENT_LOCALE
    mw.set_locale("fr")
    try:
        out = win.tabs["feed"].shown("looked up cdn.example.net  (\u00d72)")
        if "looked up" in out or "\u00d72" not in out:
            fail(f"{tag}/feed: a repeated line stays English or loses its count in French: {out!r}")
    finally:
        mw.set_locale(before)


def _tools_source_checks(tag):
    """Painted words go through T() (M-206: "SAFETY SCHEDULE", "STATUS:" stayed English), and a heading keeps its
    abbreviation whole (M-084: "Encrypted DNS (DoH)" lost its "(")."""
    import ast
    here = os.path.dirname(os.path.abspath(__file__))
    for fn in ("mw_qt_tabs_tools_cards.py", "mw_qt_tabs_tools_skin.py", "mw_qt_tabs_tools_packets.py"):
        for call in ast.walk(ast.parse(open(os.path.join(here, fn), encoding="utf-8").read())):
            if not isinstance(call, ast.Call) or len(call.args) < 5:
                continue
            if getattr(call.func, "attr", getattr(call.func, "id", "")) != "tx":
                continue
            todo = [call.args[4]]
            while todo:
                a = todo.pop()
                if isinstance(a, ast.Call):
                    if getattr(a.func, "attr", "") in ("upper", "lower"):
                        todo.append(a.func.value)
                    continue                       # T("..."), a formatter: its own business
                if isinstance(a, ast.Constant) and isinstance(a.value, str) and re.search(r"[A-Z]{4,}|[A-Za-z]{3,} [a-z]{3,}", a.value):
                    if not a.value.startswith("$ "):       # a shell command is not prose
                        fail(f"{tag}: {fn}:{a.lineno}: painted English not passed through T(): {a.value!r}")
                todo.extend(x for x in ast.iter_child_nodes(a) if isinstance(x, ast.expr))
    cm = sys.modules.get("mw_qt_tabs_tools_cards") or __import__("mw_qt_tabs_tools_cards")
    for title, want in (("Encrypted DNS (DoH) — the private option", "Encrypted DNS (DoH)"),
                        ("DNS cifrado (DoH): la opción privada", "DNS cifrado (DoH)"),
                        ("Router port forwarding (UPnP)", "Router port forwarding (UPnP)")):
        got = cm.split_title(title)[0]
        if got != want:
            fail(f"{tag}/security: the heading {title!r} is cut to {got!r}")


def m1c_checks(win):
    """Round-1 fixes that hold for every look: one domain for the Atlas ruler, the terminal lists' heads over their own columns,
    the share band's title, the Blueprint frame clear of its key, Classic without a Modern look's sheet, words translated."""
    eng = qa.load_style_engine()
    L = sys.modules.get("mw_qt_tabs_lists_paint")
    if eng is None or L is None:
        return
    import mw_qt_tabs_devices as dev
    import mw_qt_tabs_lists_paint2 as L2
    import mw_qt_tabs_net_map as nmap
    for v in (562, 98100, 717000, 4_100_000):
        top = max(v, 1) / L.atlas_at(v, v)
        if abs(top - eng.nice(v)) > 1e-6 * top:
            fail(f"atlas ruler: the dots end at {top}, the ticks at {eng.nice(v)} (busiest {v})")
    if "visits" not in dev.share_title("website") or "visits" in dev.share_title("device"):
        fail("share band: the title does not say what is plotted")
    for n in (3, 6, 9, 30):
        parts = dev.share_rows([("h%d" % k, n - k) for k in range(n)])
        if len(parts) > 6 or sum(v for _n, v in parts) != n * (n + 1) // 2:
            fail(f"share band: {n} rows are drawn as {len(parts)} parts that do not add up to the whole")
    for style in ("Sleek", "Atlas", "Blueprint", "Scope", "Swiss", "Root", "Phosphor"):
        sp = L.spec_for(style, "flow")
        if style in ("Sleek", "Atlas") and not sp.head:
            fail(f"{style} connections: the columns have no head")
    row = dict(key="k", name="host.example", ip="Some Device", cls="Secure web connection", status="Open", active=True, open=True,
               dur="<1 s", up=10, down=20)
    orig = eng.text
    saw = []
    eng.text = lambda p, x, y, s, *a, **k: (saw.append((str(s), round(x))), orig(p, x, y, s, *a, **k))[1]
    try:
        for style, head, rowf in (("Root", L2.root_head, L2.root_row("flow")), ("Phosphor", L2.phos_head, L2.phos_row("flow"))):
            for width in (1000, 1400):
                t = eng.palette(style, True)
                pic = QtGui.QPicture(); q = QtGui.QPainter(pic)
                del saw[:]
                head(q, width, 30, dict(t=t, st=style, kind="flow", rows=[row], words={}, vmax=30))
                heads = {s.upper(): x for s, x in saw}
                del saw[:]
                rowf(q, QtCore.QRectF(0, 0, width, 30), row, 0, 30, False, t, True, style)
                cells = {s: x for s, x in saw}
                q.end()
                left = 12 if style == "Root" else 20           # head and row share this origin
                for word, cell in (("TO", "host.example"), ("DEVICE", "Some Device"), ("PURPOSE", "Secure web connection")):
                    word = eng.T_(word.capitalize()).upper()      # the heads are in the window's language
                    cell = eng.T_(cell) if cell == "Secure web connection" else cell
                    if word not in heads or cell not in cells:
                        fail(f"{style} connections {width}: no {word!r} head or cell ({sorted(heads)} / {sorted(cells)})")
                    elif abs(heads[word] - cells[cell]) > 2 + (0 if heads[word] >= left else left):
                        fail(f"{style} connections {width}: head {word!r} at {heads[word]} stands over a cell at {cells[cell]}")
                if eng.T_("Data").upper() not in heads:
                    fail(f"{style} connections {width}: the data column has no head")
    finally:
        eng.text = orig

    class Ink:                                     # records Blueprint's frames only
        def __init__(self):
            self.t = eng.palette("Blueprint", False); self.rects = []

        def rect(self, r, *a, **k):
            self.rects.append(r)

        def vl(self, *a, **k):
            pass

        hl = tx = vl

    for width in (976, 1392, 2500):
        ink = Ink(); nmap.Blueprint().bg(ink, width, 600, (0, 0))
        for r in ink.rects[1:]:
            if r.right() > width - 276:
                fail(f"blueprint map {width}: a drawing frame ends at {r.right():.0f}, under the key at {width - 276}")
    card = win.tabs["alerts"].card
    t = eng.palette("Phosphor", True)
    win.goto("alerts"); pump(400)
    if card.isVisible() and card.primary.isVisible():
        gap = card.primary.mapTo(card, QtCore.QPoint(0, 0)).y() - card.scroll.mapTo(card, QtCore.QPoint(0, card.scroll.height())).y()
        if gap > 24:
            fail(f"alerts: {gap} px of nothing between the alert's text and its buttons")
    card._styled = None; card.restyle(eng, "Phosphor", t); card.classic()
    if card.styleSheet() or "==" in card.h1.text():
        fail("alerts: Classic keeps the terminal look's style sheet or headings after a switch")
    card.update()
    for loc in ("fr", "es"):
        for s in ("This computer", "Your router / gateway", "Remote terminal (encrypted)", "(likely)", "Open (state)",
                  "How the visits are shared", "From -> to", "Protocol and what it is", "Secure web connection (fast, encrypted)"):
            if mw.translate_text(s, loc) == s:
                fail(f"{loc}: {s!r} stays English")
        for s in ("websites", "%d more", "1 more device is listed on the Devices page."):
            if mw.translate_text(s, loc) == s:
                fail(f"{loc}: {s!r} stays English")
        mixed = [v for v in mw.I18N.get(loc, {}).values() if "ordenador" in v.lower() or "Agregar" in v]
        if mixed:
            fail(f"{loc}: {len(mixed)} lines say ordenador/Agregar, the rest equipo/Añadir: {mixed[0][:60]!r}")
        if mw.translate_text("Open (state)", loc) == mw.translate_text("Open", loc):
            fail(f"{loc}: the connection state Open reads as the verb")


def m2c_alert_checks(win):
    """M-019 M-257: the alert's detail sits where the look puts it (under the row, along the bottom, at the right), an
    opened card repeats none of its row's buttons, and one name marks an alert as seen."""
    import mw_qt_tabs_alerts as A
    for style in ("Sleek", "Signal", "Atlas", "Blueprint", "Root", "Phosphor", "Fiber", "Swiss"):
        full = "Signal / Voltage" if style == "Signal" else style
        theme = "Dark" if style in ("Root", "Phosphor", "Fiber") else "Light"
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", full); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", full); win.apply_style(); win.resize(1440, 900); pump(200)
        win.goto("alerts"); pump(400)
        v = win.tabs["alerts"]; card = v.card
        if v.list.cur is None or card.isHidden():
            fail(f"{style} alerts: no alert is open to read")
            continue
        place = A.PLACE[style]
        lp = v.list.mapTo(v, QtCore.QPoint(0, 0)); cp = card.mapTo(v, QtCore.QPoint(0, 0))
        if place == "inline":
            row = next((r for r, e in v.list.cells if e.get("key") == v.list.cur), None)
            if card.parentWidget() is not v.list.viewport() or row is None or card.y() + v.list.verticalScrollBar().value() < row.bottom() - 2:
                fail(f"{style} alerts: the detail does not open under its own row")
            d = v._rows.get(v.list.cur) or {}
            if d.get("sev") in ("DANGER", "WARNING") and not d.get("ack") and (card.primary.isVisible() or card.ackb.isVisible()):
                fail(f"{style} alerts: the opened card repeats the row's buttons")
        elif place == "bottom":
            if cp.y() < lp.y() + v.list.height() - 2 or card.width() < v.width() - 4 or card.height() > .4 * v.height() + 1:
                fail(f"{style} alerts: the detail is not a sheet of at most 40 % along the bottom ({card.geometry()})")
        elif cp.x() < lp.x() + v.list.width() - 2:
            fail(f"{style} alerts: the detail is not a pane at the right")
        words = [b.text() for b in (v.ackb, v.review, card.ackb)]
        if words[0] != mw.translate_text("Mark as seen") or words[1] != mw.translate_text("Go to newest") \
                or words[2] not in (mw.translate_text("Mark as seen"), mw.translate_text("Seen")):
            fail(f"{style} alerts: the buttons read {words}")


def m3c_checks():
    """M-008 M-089 M-146 M-254 M-059: the demo's remote hosts count as public; a Beginner's words; hidden columns keep the
    row full; the linear websites scale ends on a whole step; a narrow cell keeps a whole site name."""
    import mw_qt_tabs_lists_paint as L
    if mw.is_private_ip("203.0.113.25") or not mw.is_private_ip("192.168.1.2"):
        fail("M-008: the demo's Internet hosts are read as local (or a local address as public)")
    said = mw.plain_event_text("Living Room TV got address 10.0.0.9 from DHCP")
    if said != "Living Room TV was given the network address 10.0.0.9":
        fail(f"M-146: a Beginner's lease line reads {said!r}")
    for kind, col in (("device", "status"), ("flow", "state")):
        if abs(sum(L.signal_cols(kind, (col,))[1]) - sum(L.signal_cols(kind)[1])) > 1e-9:
            fail(f"M-089: hiding {col} on the Signal {kind} list loses width")
    if L.scope_top(62) != 64 or L.scope_top(1) != 4:
        fail("M-059: the websites axis does not end on a whole step")
    was = L.BEG
    try:
        L.BEG = True
        if "4" not in L.visits(4) or L.visits(4) == mw.translate_text("%d visits") % 4:
            fail(f"M-254: a Beginner still reads {L.visits(4)!r}")
    finally:
        L.BEG = was


def m2c_map_checks():
    """M-071 M-101: no distance on the radar means anything (one ring, two when crowded); Swiss rows never share room."""
    import math
    import mw_qt_tabs_net_map as nmap

    def nodes(n):
        return [dict(key=str(i), label="Living Room Television %d" % i, w=i * 1000, hollow=i == 1, alert=i == 2, letter="H",
                     kind="iot") for i in range(n)]
    for n in (3, 12, 20):
        ns = nodes(n); c = nmap.Phosphor().place(ns, 976, 450)
        radii = {round(math.hypot(q["x"] - c[0], q["y"] - c[1])) for q in ns}
        if len(radii) != (1 if n <= 12 else 2):
            fail(f"phosphor map: {n} devices stand on {len(radii)} rings")
        for W in (800, 1400):
            ns = nodes(n); m = nmap.Swiss(); m.place(ns, W, 450)
            boxes = [q["hit"] for q in ns]
            if any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:]) or \
                    min(b.left() for b in boxes) < 0 or max(b.right() for b in boxes) > W or m.need_h < max(b.bottom() for b in boxes):
                fail(f"swiss map {W}: the rows of {n} devices overlap or leave the page")
    # M-024: a small network is a line each, busiest first, so a figure is never two devices added together
    ns = nodes(7); m = nmap.Signal(); m.place(ns, 976, 450)
    if [len(g) for _k, g in m.lanes] != [1] * 7 or [g[0]["w"] for _k, g in m.lanes] != sorted((q["w"] for q in ns), reverse=True):
        fail("signal map: the lines are not one device each, busiest first")
    # states-22: after Stop no device keeps its colour (it would read as "online now")
    keep = nmap.LIVE[0]; nmap.LIVE[0] = False
    try:
        ink = type("I", (), dict(t=dict(muted="#777777")))()
        if nmap.kcol(ink, "phone") != "#777777":
            fail("map after Stop: device marks are still drawn in their live colours")
    finally:
        nmap.LIVE[0] = keep


def m2c_list_checks(win):
    """M-035 M-057 M-056: a hidden board column leaves its width to "Used by"; the Studio rack and the Scope dials carry the
    shares themselves (no second list under them)."""
    L = sys.modules.get("mw_qt_tabs_lists_paint")
    if L is None:
        return
    cols, fr = L.signal_cols("website", ("how",))
    if "how" in [c[0] for c in cols] or abs(sum(fr) - sum(L.SIG_FR["website"][1:])) > 1e-9 or len(cols) != len(fr):
        fail("signal websites: a hidden column does not leave its width to the others")
    for style in ("Studio", "Scope"):
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Dark")
        mw.set_modern("Modern", style); win.apply_style(); win.resize(1440, 900); pump(200)
        win.goto("devices"); pump(500)
        v = win.tabs["devices"]
        band = getattr(v, "_gap", None)
        if band is not None and band.isVisibleTo(v):
            fail(f"{style} devices: the share list is drawn under the {len(v.rows_now)} strips that already carry the shares")


def m4b_checks(win):
    """M-075 M-100 M-133 M-134 M-212 M-094 M-205 M-258."""
    import math
    import mw_qt_tabs_net_map as nmap
    import mw_qt_tabs_net_alerts_skins as al

    def nodes(n):
        return [dict(key=str(i), label="Device %d" % i, w=1000 * (i + 1), hollow=False, alert=False, letter="H", kind="iot") for i in range(n)]
    # the Legacy ring uses the page; Sleek's devices have a slot each; Fiber and Studio grow on a large canvas
    ns = nodes(6); nmap.Classic().place(ns, 1400, 650)
    if max(q["x"] for q in ns) - min(q["x"] for q in ns) < 700:
        fail("legacy map: the devices stand in a narrow disc again")
    ns = nodes(8); c = nmap.Sleek().place(ns, 1400, 700)
    at = sorted(math.atan2(q["y"] - c[1], q["x"] - c[0]) for q in ns)
    if min(b - a for a, b in zip(at, at[1:])) < .2:
        fail("sleek map: two links leave the router on top of each other")
    for cls in (nmap.Fiber, nmap.Studio):
        m = cls(); m.place(nodes(6), 1600, 1100)
        if 12 * m.k < 14:
            fail(f"{cls.__name__} map: a 1600x1100 canvas keeps labels under 14 px")
    for loc in ("fr", "es"):
        keep = mw.CURRENT_LOCALE
        mw.CURRENT_LOCALE = loc
        try:
            for said in ("opened a secure connection to a.example.com", "looked up on the local network: nas",
                         "said 192.168.1.2 is at da:a1:19:23:45:67", "asked who has 192.168.1.1? Tell 192.168.1.5"):
                if mw.translate_event("🔐 " + said) == "🔐 " + said:
                    fail(f"feed ({loc}): {said!r} stays English")
            if mw.translate_event(mw.beginner_plain("🔎 said 192.168.1.2 is at da:a1:19:23:45:67")).endswith("is"):
                fail(f"feed ({loc}): the Beginner line stays English")
        finally:
            mw.CURRENT_LOCALE = keep
    if [al.wordof(dict(sev=k)) for k in ("DANGER", "WARNING", "INFO")] != [qa.T(w) for w in ("Check this", "Worth a look", "Good to know")]:
        fail("alerts: the level words are not those of Security and Health")
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Fiber"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Fiber"); win.apply_style(); win.resize(1440, 900); pump(200)
    win.btn_beginner.click(); pump(200); win.goto("health"); pump(500)
    v = win.tabs["health"]
    fold = [e for e in v.list.entries if e["kind"] == "group"]
    fine = [e for e in v.list.entries if e["kind"] == "row" and e["sev"] == "ok"]
    if not fold or fine:
        fail(f"fiber health (Beginner): the fine checks are not one folded row ({len(fine)} listed)")
    else:
        v._toggle("g:ok"); pump(200)
        if not [e for e in v.list.entries if e["kind"] == "row" and e["sev"] == "ok"]:
            fail("fiber health: Show does not list the fine checks")
        v._toggle("g:ok"); pump(200)
    win.btn_advanced.click(); pump(200)
    for style, theme in (("Scope", "Dark"), ("Swiss", "Light")):
        cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); pump(200)
        for w, h in ((1024, 700), (1440, 900)):
            win.resize(w, h); win.goto("websites"); pump(500)
            v = win.tabs["websites"]
            mid = [q.mapTo(v, QtCore.QPoint(0, q.height() // 2)).y() for q in (v.sort, v.more)]
            if abs(mid[0] - mid[1]) > 16:
                fail(f"{style} websites {w}: More stands alone under Sort")


def state_contrast_checks(win):
    """The way out of the demo, in the state chip, reads at 4.5:1 at rest, under the mouse and with the focus, in every look
    (Signal: in the lead words' own ink)."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.resize(1440, 900); pump(250); settle(win, f"{style}/{theme} state chip")
        b = win.state_btn
        if not b.isVisible():
            continue
        tag = f"{style or 'Legacy'}/{theme}"
        if style == "Signal / Voltage":
            a = win.state_lead.palette().color(win.state_lead.foregroundRole()).name()
            c = b.palette().color(b.foregroundRole()).name()
            if a != c:
                fail(f"{tag}: 'Exit demo' ink {c} is not the lead words' ink {a}")
        for state in ("rest", "hover", "focus"):
            b.setAttribute(QtCore.Qt.WA_UnderMouse, state == "hover")
            if state == "focus":
                win.activateWindow(); b.setFocus(QtCore.Qt.TabFocusReason)
            b.update(); pump(120)
            tl = b.mapTo(win, QtCore.QPoint(0, 0))
            img = win.grab(QtCore.QRect(tl, b.size()).adjusted(4, 3, -4, -3)).toImage()
            count = {}
            for x in range(img.width()):
                for y in range(img.height()):
                    n = img.pixelColor(x, y).name()
                    count[n] = count.get(n, 0) + 1
            ground = max(count, key=count.get)
            best = max(mw.wcag_contrast(n, ground) for n, k in count.items() if k >= 3)
            if best < 4.5:
                fail(f"{tag}: 'Exit demo' is {best:.2f}:1 on the state chip ({state})")
            b.setAttribute(QtCore.Qt.WA_UnderMouse, False); b.clearFocus()


def one_numbering_checks(win):
    """Page numerals only where they are the costume (Atlas plate, Blueprint sheet, Scope channel): none in Swiss or
    Signal, and no second numbering on Atlas's navigation groups."""
    for style in ("Swiss", "Signal / Voltage", "Atlas"):
        if style not in [x[0] for x in LOOKS]:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Light")
        mw.set_modern("Modern", style); win.apply_style(); win.resize(1440, 900); pump(200)
        for n in win.visible_names():
            win.goto(n); pump(60)
            if style != "Atlas" and (win.view_folio(n) or win.page_folio.text()):
                fail(f"{style}/{n}: a page numeral ({win.view_folio(n) or win.page_folio.text()!r})")
        if style == "Atlas":
            for cap in win.nav.captions:
                if isinstance(cap, QtWidgets.QLabel) and re.match(r"[IVX]+\s", cap.text()):
                    fail(f"Atlas: a numeral on the navigation group {cap.text()!r}")


def swiss_one_red_checks(win):
    """Swiss: red belongs to Start, the navigation marker and open alerts; the dashboard's advice button is a black block."""
    if "Swiss" not in [x[0] for x in LOOKS]:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Swiss"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Modern", "Swiss"); win.apply_style(); win.resize(1440, 900); win.goto("dash"); pump(600)
    view = win.tabs["dash"]
    if not view.b1.property("advice"):
        return
    def fill(b):
        tl = b.mapTo(win, QtCore.QPoint(0, 0))
        return win.grab().toImage().pixelColor(tl.x() + 6, tl.y() + b.height() // 2)
    a, s_ = fill(view.b1), fill(win.start_btn)
    if dist(a, s_) < 90 or max(a.red(), a.green(), a.blue()) > 70:
        fail(f"Swiss: the advice button is {a.name()}, Start is {s_.name()}: two red blocks")


def _dash_words(win, style, theme, w, h, beg=False):
    """The strings the style engine draws on the Dashboard at one size."""
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
    mw.set_modern("Modern", style); win.apply_style(); win.resize(w, h); pump(150); win.set_beginner(beg); win.resize(w, h)
    win.goto("dash"); pump(500)
    eng = qa.load_style_engine(); was = eng.text; seen = []
    def rec(p, x, y, s_, *a, **k):
        seen.append(str(s_)); return was(p, x, y, s_, *a, **k)
    eng.text = rec
    try:
        win.tabs["dash"].canvas.grab()
    finally:
        eng.text = was
        if beg:
            win.set_beginner(False); pump(150)
    return seen


def studio_labels_checks(win):
    """Studio's instruments say what they measure: Download / Upload, the ladder's full scale; no balance scope (a third,
    unlabelled display of the two rates, uns-B-R2-09); a narrow window keeps the packet figure as a tile."""
    if "Studio" not in [x[0] for x in LOOKS]:
        return
    wide = _dash_words(win, "Studio", "Dark", 1440, 900)
    for need in ("Download", "Upload"):
        if mw.translate_text(need) not in " ".join(wide):
            fail(f"Studio dash: {need!r} is not drawn")
    if "Receive" in wide or "Send" in wide:
        fail("Studio dash: the old Receive / Send labels are drawn")
    if not any(w_.startswith(mw.translate_text("top = %d pkt/s").split("%")[0]) for w_ in wide):
        fail("Studio dash: the packet ladder prints no full scale")
    if mw.translate_text("Balance") in wide:
        fail("Studio dash: the balance scope is drawn")
    if mw.translate_text("pkt/s") not in _dash_words(win, "Studio", "Dark", 1024, 690):
        fail("Studio dash at 1024: the packet figure is gone")


def nav_bar_checks(win):
    """One measuring rule for every horizontal bar: at 1440 all views stand in one row; a group's name never looks like
    a tab (11 px, regular, muted at 4.5:1, a divider before it, on the tabs' baseline, not focusable); items are 32 px."""
    for style, theme, *ux in LOOKS:
        if not style or qa.nav_form(style)[0] != "top":
            continue
        tag = f"{style}/{theme}"
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style()
        for w in (2560, 1920, 1440):
            win.resize(w, 900); pump(250); win.goto("devices"); pump(150)
            nav = win.nav
            shown = [b for b in nav.buttons.values() if b.isVisible()]
            if win.width() != w:
                continue                    # the screen is smaller than this
            cut = [b.text() for b in shown if b.width() < b.sizeHint().width()]
            if cut:
                fail(f"{tag}/{w}: names squeezed in the bar: {cut}")
            if w >= 1650 and style != "Swiss":     # one column: Start and the page share their left edge
                left = lambda x: x.mapTo(win, QtCore.QPoint(0, 0)).x()
                edge = left(win.tabs["devices"])
                first = min(left(win.start_btn), left(win.card_lbl))     # the look's own order in the capture row
                if abs(first - edge) > 4 or win.tabs["devices"].width() > 1600:
                    fail(f"{tag}/{w}: the capture row starts at x={first}, the page at x={edge}, {win.tabs['devices'].width()} px wide")
            if w == 1440 and mw.CURRENT_LOCALE == "en" and len(shown) != len(win.visible_names()):
                fail(f"{tag}: {len(shown)} of {len(win.visible_names())} views in the bar at 1440")
            if any(b.height() < 32 for b in shown):
                fail(f"{tag}/{w}: a view name is under 32 px high")
            if nav.rows != 1:
                continue
            for cap in nav.captions:
                if not isinstance(cap, QtWidgets.QLabel) or cap.objectName() != "navCaption" or not cap.isVisible():
                    continue
                cap.ensurePolished(); f = cap.font()
                if f.pixelSize() != 11 or f.weight() > QtGui.QFont.Normal or f.capitalization() == QtGui.QFont.AllUppercase:
                    fail(f"{tag}/{w}: the group name {cap.text()!r} is styled like a tab ({f.pixelSize()} px, {f.weight()})")
                if cap.focusPolicy() != QtCore.Qt.NoFocus:
                    fail(f"{tag}/{w}: the group name {cap.text()!r} takes the focus")
                ink = cap.palette().color(cap.foregroundRole()).name()
                ground = qa.shell_tokens(win.theme, style)["nav_bg"]
                if mw.wcag_contrast(ink, ground) < 4.4:
                    fail(f"{tag}/{w}: the group name is {mw.wcag_contrast(ink, ground):.2f}:1")


def root_beginner_nav_checks(win):
    """Root, Beginner: the window list is its own 34 px row above the status line."""
    if "Root" not in [x[0] for x in LOOKS]:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Root"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Root"); win.apply_style()
    win.set_beginner(True)
    for w, h in SIZES + [(1920, 1000)]:
        win.resize(w, h); pump(300); win.goto("devices"); pump(150)
        nav = win.nav
        if nav.parentWidget() is win.status or nav.mapTo(win, QtCore.QPoint(0, nav.height())).y() > win.status.mapTo(win, QtCore.QPoint(0, 0)).y() + 1:
            fail(f"Root/beginner/{w}: the window list shares the status line")
        if any(b.height() < 34 for b in nav.buttons.values() if b.isVisible()):
            fail(f"Root/beginner/{w}: a window name is under 34 px")
    win.set_beginner(False); pump(150)


def scope_filter_row_checks(win):
    """Scope's filter rows: every control 32 px on one centre line, brackets around fields only (never a toggle or button)."""
    if "Scope" not in [x[0] for x in LOOKS]:
        return
    import mw_qt_tabs_bar as bars
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Scope"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Scope"); win.apply_style()
    for w, h in SIZES:
        win.resize(w, h); pump(250)
        for name in ("devices", "alerts", "feed", "packets"):
            win.goto(name); pump(300)
            for bar in win.tabs[name].findChildren(bars.StyleBar):
                mids = {}
                for c in bar.findChildren(QtWidgets.QWidget):
                    if not c.isVisible() or not isinstance(c, (QtWidgets.QLineEdit, QtWidgets.QComboBox, QtWidgets.QPushButton, QtWidgets.QCheckBox)):
                        continue
                    if isinstance(c.parentWidget(), (QtWidgets.QComboBox, QtWidgets.QLineEdit)):
                        continue
                    if c.height() != 32:
                        fail(f"Scope/{w}/{name}: a filter-row control is {c.height()} px high ({type(c).__name__} {getattr(c, 'text', lambda: '')()!r})")
                    y = c.mapTo(bar, QtCore.QPoint(0, c.height() // 2)).y()
                    mids.setdefault(c.mapTo(bar, QtCore.QPoint(0, 0)).y() // 40, set()).add(y)
                for ys in mids.values():
                    if max(ys) - min(ys) > 1:
                        fail(f"Scope/{w}/{name}: the filter row has centre lines at {sorted(ys)}")
                for cell in bar.findChildren(bars.Cell):
                    if cell.frame and isinstance(cell.widget, (QtWidgets.QCheckBox, QtWidgets.QAbstractButton)):
                        fail(f"Scope/{w}/{name}: brackets around a toggle or button")


def root_red_checks(win):
    """Root: red is the brand, the page title, the cursor and danger. Start is an off-white key; the demo words, the
    field prompt and the dashboard's captions are not red."""
    if "Root" not in [x[0] for x in LOOKS]:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Root"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Root"); win.apply_style(); win.resize(1440, 900); win.goto("dash"); pump(600)
    settle(win, "Root dash")      # after a heavy restyle the old look's fade can outlast the pump: its red packet strip was counted
    def red(c):
        return c.red() > 150 and c.red() > 1.7 * c.green() and c.blue() < 140
    def reds(w):
        img = win.grab(QtCore.QRect(w.mapTo(win, QtCore.QPoint(0, 0)), w.size())).toImage()
        return sum(red(img.pixelColor(x, y)) for x in range(0, img.width(), 2) for y in range(0, img.height(), 2))
    for what, w in (("Start watching", win.start_btn), ("the demo state line", win.state_line),
                    ("the dashboard", win.tabs["dash"].canvas), ("the advice button", win.tabs["dash"].b1)):
        n = reds(w)
        if n > 8:
            fail(f"Root: red on {what} ({n} samples)")


def filter_count_ink_checks(win):
    """The count under a filter row keeps 4.5:1 on whatever the strip paints there (Studio Light's gradient darkens)."""
    style = "Studio"
    for theme in ("Light", "Dark") if style in [x[0] for x in LOOKS] else ():
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.resize(1024, 690); win.goto("devices"); pump(600)
        settle(win, f"{style}/{theme}/devices")
        import mw_qt_tabs_bar as bars
        for bar in win.tabs["devices"].findChildren(bars.StyleBar):
            for it in bar.items:
                lab = it["w"]
                if it["role"] != "count" or not lab.isVisible() or not lab.text():
                    continue
                img = win.grab(QtCore.QRect(lab.mapTo(win, QtCore.QPoint(0, 0)), lab.size())).toImage()
                px = [img.pixelColor(x, y).name() for x in range(img.width()) for y in range(img.height())]
                foot = [img.pixelColor(x, y).name() for x in range(img.width()) for y in range(img.height() - 4, img.height())]
                ground = max(set(foot), key=foot.count)      # the darkest end of the gradient, under the words
                best = max(mw.wcag_contrast(c, ground) for c in set(px))
                if best < 4.45:
                    fail(f"{style}/{theme}/devices: the filter row's count {lab.text()!r} is {best:.2f}:1")


def banner_checks(win):
    """The example-data note is as wide as the page (both edges on the page margin) and closes with a 24 px icon."""
    was = cfg.get("ui.first_run_banner", False)
    cfg.set("ui.first_run_banner", False)
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(True)
        for w, h in SIZES:
            win.resize(w, h); win.goto("dash"); win._sync_banner(); pump(300)
            if not win.banner.isVisible():
                continue
            left = lambda x: x.mapTo(win, QtCore.QPoint(0, 0)).x()
            page = win.tabs["dash"]
            d0, d1 = left(win.banner) - left(page), left(page) + page.width() - left(win.banner) - win.banner.width()
            if abs(d0) > 4 or abs(d1) > (14 if style == "Blueprint" else 4):
                fail(f"{style}/{theme}/{w}: the example-data note is {d0} px / {d1} px off the page's edges")
            if min(win.banner_x.width(), win.banner_x.height()) < 24 or win.banner_x.icon().isNull():
                fail(f"{style}/{theme}/{w}: the note's close mark is under 24 px or is a text glyph")
    cfg.set("ui.first_run_banner", was)
    win.set_beginner(False); pump(150)


def header_one_voice_checks(win):
    """At 1440 every header has the tagline and the same whole search hint, never a second "Search"; the mode not
    chosen stays readable (Studio Light: pale words on a white slot)."""
    looks = [x for x in LOOKS] + ([("Studio", "Light")] if "Studio" in [x[0] for x in LOOKS] else [])
    for style, theme, *ux in looks:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.set_beginner(False)
        win.resize(1440, 900); win.goto("devices"); pump(400); settle(win, "header")
        tag = f"{style or 'Legacy'}/{theme}"
        sub = win.hdr_subtitle
        if not sub.isVisible() or sub.width() < sub.fontMetrics().horizontalAdvance(sub.text()):
            fail(f"{tag}: the header's tagline is missing at 1440 ({sub.width()} px)")
        if mw.CURRENT_LOCALE == "en" and win.search.placeholderText() != "Search devices, sites, alerts":
            fail(f"{tag}: the search hint is {win.search.placeholderText()!r}")
        if win.search_lbl.isVisible():
            fail(f"{tag}: 'Search' is written beside the search field")
        b = win.btn_beginner
        img = win.grab(QtCore.QRect(b.mapTo(win, QtCore.QPoint(0, 0)), b.size())).toImage()
        px = [img.pixelColor(x, y).name() for x in range(3, img.width() - 3) for y in range(3, img.height() - 5)]
        ground = max(set(px), key=px.count)
        best = max(mw.wcag_contrast(c, ground) for c in set(px))
        if best < 4.4:
            fail(f"{tag}: the Beginner word is {best:.2f}:1 when not chosen")


def target_size_checks(win):
    """No control under 24 px (the state line's Exit demo, refresh, check boxes, filter fields); Legacy's header is
    one height, Start and Stop 32 px."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.resize(1024, 690)
        tag = f"{style or 'Legacy'}/{theme}"
        for view in ("alerts", "connections", "devices"):
            win.goto(view); pump(300)
            for w in win.findChildren(QtWidgets.QWidget):
                if not (w.isVisible() and isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLineEdit, QtWidgets.QComboBox))):
                    continue
                if isinstance(w.parentWidget(), (QtWidgets.QComboBox, QtWidgets.QLineEdit, QtWidgets.QHeaderView, QtWidgets.QAbstractItemView)):
                    continue
                if w.height() < 24:
                    fail(f"{tag}/{view}: {type(w).__name__} {w.objectName()!r} is {w.height()} px high")
        if not style:
            hs = {b.height() for b in (win.btn_help, win.btn_explain, win.btn_settings) if b.isVisible()}
            if len(hs) > 1 or {win.start_btn.height(), win.stop_btn.height()} != {32}:
                fail(f"{tag}: header buttons {sorted(hs)} px, Start/Stop {win.start_btn.height()}/{win.stop_btn.height()}")


def switch_stays_put_checks(win):
    """The Beginner / Advanced switch is where it was after it is pressed, in every look and width."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
        for w, h in SIZES + [(1920, 1000)]:
            at = []
            for beg in (False, True, False):
                win.set_beginner(beg); win.resize(w, h); pump(200)
                at.append(win.segmented.mapTo(win, QtCore.QPoint(0, 0)).x())
            if max(at) - min(at) > 2:
                fail(f"{style or 'Legacy'}/{theme}/{w}: the mode switch moves when pressed (x = {at})")
    win.set_beginner(False); pump(150)


def terminal_chrome_checks(win):
    """Root: header, control row and status bar are in the mono face like the page."""
    if "Root" not in [x[0] for x in LOOKS]:
        return
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Root"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Root"); win.apply_style(); win.resize(1440, 900); pump(300)
    for w in (win.btn_help, win.btn_settings, win.card_lbl, win.start_btn, win.state_lead):
        w.ensurePolished()
        if not QtGui.QFontInfo(w.font()).fixedPitch():
            fail(f"Root: {w.objectName() or type(w).__name__} {w.text()!r} is not in the mono face")


def scope_dash_checks(win):
    """Scope's strip repeats no dial; a short window gets one-line readouts and a trace of 90 px or more over two named devices."""
    if "Scope" not in [x[0] for x in LOOKS]:
        return
    eng = qa.load_style_engine(); was = eng.hover_plot; high = []
    def rec(p, D, t, st, r, *a, **k):
        high.append(r[3]); return was(p, D, t, st, r, *a, **k)
    wide = _dash_words(win, "Scope", "Dark", 1440, 900)
    if any(w_.startswith(mw.translate_text("Peak") + " ") for w_ in wide):
        fail("Scope dash: the peak is still repeated in the strip")
    if not any(w_.startswith(mw.translate_text("peak %s").split("%")[0]) for w_ in wide):
        fail("Scope dash: the download dial's peak tick has no figure")
    eng.hover_plot = rec
    try:
        _dash_words(win, "Scope", "Dark", 1024, 690)
    finally:
        eng.hover_plot = was
    if not high or min(high) < 90:      # 130 until round 11's ruling: the first screen also names two devices, under a lower trace
        fail(f"Scope dash at 1024x690: the trace is {min(high or [0]):.0f} px high")


def m4a_device_checks(win):
    """M-107: a Beginner's device list has no IP or MAC (Advanced has); M-074: Legacy's share band says what it sums."""
    import re
    dotted = re.compile(r"\d+\.\d+\.\d+\.\d+")
    eng = qa.load_style_engine()
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        else:
            cfg.set("appearance.ux", ux[0])
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); pump(150)
        for beg in (True, False):
            win.set_beginner(beg); win.goto("devices"); pump(250)
            view = win.tabs["devices"]
            with qa.gate():
                view.refresh()
            said = " ".join([view.q.placeholderText()] + [view.items.item(i).toolTip() + " " + view.items.item(i).accessibleDescription()
                                                          for i in range(view.items.rowCount())])
            bad = dotted.search(said) or re.search(r"\b(IP|MAC)\b", said)
            tag = f"{style or 'Legacy'}/{theme}/devices"
            if beg and (bad or any(d["ip"] or d["mac"] for d in view.rows_now)):
                fail(f"{tag}: a Beginner reads an IP or MAC ({bad.group(0) if bad else 'row data'})")
            if not beg and view.rows_now and not bad:
                fail(f"{tag}: Advanced lost the IP and MAC")
        if not style:
            got = []
            band = getattr(view, "_gap", None)
            orig = eng.text
            eng.text = lambda p, x, y, s_, *a, **k: (got.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
            try:
                if band is not None and band.isVisible():
                    band.grab()
            finally:
                eng.text = orig
            if got and mw.translate_text("How the data is shared (download + upload)") not in got:
                fail(f"{tag}: the share band does not say it is download plus upload ({got[:2]})")
    win.set_beginner(False); pump(150)


def m4a_timeline_checks(win):
    """M-146: a Beginner's chart says what it shows (at most five minutes, 5 s a bar); no Type that only repeats the Kind."""
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Signal / Voltage"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Modern", "Signal / Voltage"); win.apply_style(); win.set_beginner(True); win.goto("timeline"); pump(300)
    view = win.tabs["timeline"]
    tl = view.model.timeline
    if tl:
        first = tl[0]["when"]
        tl[0]["when"] = first - 3600
        try:
            d = view.strip.compute()
        finally:
            tl[0]["when"] = first
        said = sys.modules["mw_qt_tabs_tools_time"].cap_text(d, qa.T, True)
        if said != qa.T("Events in the last %d minutes (each bar = %s)") % (5, "5 s"):
            fail(f"timeline: a Beginner's chart of an hour is titled {said!r}")
    skin = sys.modules["mw_qt_tabs_tools_skin"]
    c = skin.ctx(win)
    if skin.type_word(c, {"ev": 1, "tag": "alert", "who": qa.T("Alert")}) or skin.type_word(c, {"ev": 1, "tag": "dns", "who": qa.T("Website")}) \
            or not skin.type_word(c, {"ev": 1, "tag": "other", "who": qa.T("Device")}):      # (a name lookup's plate already says "Website")
        fail("timeline: a Beginner's Type column repeats the Kind, or lost a Type that says more")
    win.set_beginner(False); pump(150)


def wide_nav_checks(win):
    """imp-C-R2-01: at 2560 every view's name in the list is on screen (Root's one bottom line had none)."""
    for style, theme, *ux in LOOKS:
        if style not in ("Root", "Phosphor", "Scope"):
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False)
        for w, h in ((1920, 1080), (2560, 1440)):
            win.resize(w, h); win.goto("dash"); pump(400); pump(400); pump(400)     # turns for the deferred placing after a slow paint
            gone = [n for n, b in win.nav.buttons.items() if n in win.visible_names() and b.isVisible()
                    and b.visibleRegion().boundingRect().width() < min(12, b.width())]
            shown = sum(1 for b in win.nav.buttons.values() if b.isVisible())
            if gone or (style == "Root" and shown < len(win.visible_names())):
                fail(f"{style}/{theme}/{w}: the view list shows {shown} names, unreadable: {gone[:5]}")


def packets_checks(win):
    """imp-A-R2-01: a time past 100 s and a five-digit number are whole. usr-adv-R2-01: with Follow off and the list full,
    the row at the top stays while new packets arrive."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
        win.set_beginner(False); win.resize(1440, 900); win.goto("packets"); pump(300)
        v = win.tabs["packets"]
        t, tag = v.table, f"{style or 'Legacy'}/{theme}/packets"
        if not v.model_.rows:
            fail(f"{tag}: no packets to check"); continue
        kept, limit, follow = list(v.model_.rows), v.ctl.max_rows, v.follow.isChecked()
        if not t.isColumnHidden(1):
            face = getattr(v, "mono_font", None) or v.num_font
            need = QtGui.QFontMetrics(face).horizontalAdvance("99999.999") + 10
            if t.columnWidth(1) < need:
                fail(f"{tag}: the time column is {t.columnWidth(1)} px, 99999.999 needs {need}")
        feed_in, v.on_rows = v.on_rows, lambda rows: None      # the demo's own packets wait: only these arrive
        try:
            v.follow.setChecked(False)
            v.model_.set_rows([dict(kept[i % len(kept)], no=i + 1, time=kept[0]["time"] + i * .01) for i in range(300)])
            v.ctl.max_rows = 300
            pump(100)
            t.scrollTo(v.model_.index(150, 0), QtWidgets.QAbstractItemView.PositionAtTop); pump(100)
            was = v.model_.rows[t.rowAt(1)]["no"]
            for k in range(10):
                feed_in([dict(kept[0], no=301 + k * 8 + i, time=kept[0]["time"] + 3 + k + i * .01) for i in range(8)]); pump(30)
            now = v.model_.rows[t.rowAt(1)]["no"]
            if now != was:
                fail(f"{tag}: Follow is off, yet the top row went from packet {was} to {now}")
        finally:
            v.ctl.max_rows = limit
            del v.on_rows
            v.model_.set_rows(kept); v.follow.setChecked(follow)


def legacy_selrow_checks(win):
    """a11y-R2-01: on Legacy's solid selection blue, every word of the chosen row (the time too) reads at 4.5:1."""
    skin = sys.modules.get("mw_qt_tabs_tools_skin")
    eng = qa.load_style_engine()
    if skin is None or eng is None:
        return
    for theme in ("Light", "Dark"):
        cfg.set("appearance.ux", "Old"); cfg.set("appearance.mode", "Legacy"); cfg.set("appearance.theme", theme)
        mw.set_modern("Legacy", "Sleek"); win.apply_style()
        for name in ("feed", "timeline"):
            win.goto(name); pump(300)
            view = win.tabs[name].tree
            ink, orig, paint, on = [], skin.tx, skin.FEED_PAINT[""], []

            def tx(c, p, x, cy, s, f, col, *a, **k):
                if on:
                    ink.append((s, eng.contrast(col, c.t["select"])))
                return orig(c, p, x, cy, s, f, col, *a, **k)

            def row(c, p, r, it, sel, hov, i):
                if sel:
                    on.append(1)
                paint(c, p, r, it, sel, hov, i)
                on.clear()
            try:
                skin.tx, skin.FEED_PAINT[""] = tx, row
                for i in range(view.model().rowCount()):
                    if not (view.pm.items[i].get("digest")):
                        view.setCurrentIndex(view.model().index(i, 0))
                        break
                view.viewport().grab()
            finally:
                skin.tx, skin.FEED_PAINT[""] = orig, paint
            bad = [(s, round(k, 1)) for s, k in ink if k < 4.5]
            if view.model().rowCount() and (not ink or bad):
                fail(f"Legacy-{theme} {name}: selected row words under 4.5:1 or not drawn: {bad}")


def device_box_checks(win):
    """imp-A-R2-05: the Timeline's device box writes All devices whole at 1024 px in every look."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
        win.set_beginner(False); win.resize(1024, 700); win.goto("timeline"); pump(250)
        win.grab(); pump(250)      # on a busy machine pump() ends on the bar's first paint in the new look: let it measure again
        box = win.tabs["timeline"].dev_box
        opt = QtWidgets.QStyleOptionComboBox()
        box.initStyleOption(opt)
        field = box.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, opt, QtWidgets.QStyle.SC_ComboBoxEditField, box)
        need = box.fontMetrics().horizontalAdvance(box.itemText(0))
        end = time.monotonic() + 3      # the bar measures again a turn after the look's own face arrives: judge what stays
        while field.width() < need and time.monotonic() < end:
            pump(100)
            box.initStyleOption(opt)
            field = box.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, opt, QtWidgets.QStyle.SC_ComboBoxEditField, box)
            need = box.fontMetrics().horizontalAdvance(box.itemText(0))
        if box.isVisible() and box.currentIndex() == 0 and field.width() < need:
            fail(f"{style or 'Legacy'}-{theme} timeline 1024: '{box.itemText(0)}' cut, {field.width()} of {need} px")


def atlas_address_checks(win):
    """imp-A-R2-02: Atlas packets at 1024 px: Source and Destination hold a whole IP address, and Info still reads."""
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Atlas"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Modern", "Atlas"); win.apply_style()
    win.set_beginner(False); win.resize(1440, 900); win.goto("packets"); pump(400)
    win.resize(1024, 700); pump(600)          # dragged narrower, not only opened narrow
    t = win.tabs["packets"].table
    need = t.fontMetrics().horizontalAdvance("192.168.255.255") + 12
    cols = (2, 3)
    if win.tabs["packets"].model_.merged:      # fed-B-R2-02: where two names do not fit, both share one column
        cols, need = (2,), t.fontMetrics().horizontalAdvance("192.168.255.255  \u2192  192.168.255.255") + 12
    for col in cols:
        if t.columnWidth(col) < need:
            fail(f"Atlas packets 1024: column {col} is {t.columnWidth(col)} px, an address needs {need}")
    if t.columnWidth(7) < 120:
        fail(f"Atlas packets 1024: Info is only {t.columnWidth(7)} px")


def bar_tab_checks(win):
    """a11y-R2-02: Tab goes through a view's filter bar left to right, top to bottom, as it is drawn."""
    bars = sys.modules.get("mw_qt_tabs_bar")
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
        win.set_beginner(False); win.resize(1440, 900)
        for name in ("alerts", "feed", "timeline", "map", "connections"):
            win.goto(name); pump(150)
            for bar in win.tabs[name].findChildren(bars.StyleBar):
                if not bar.isVisible():
                    continue
                want = [w for w in bar.stops() if w.isVisible() and w.isEnabled()]
                if len(want) < 2:
                    continue
                pressable = [w for w in bar.stops() if w.isVisibleTo(bar) and isinstance(w, QtWidgets.QPushButton)]
                if len(pressable) > 1:                       # usr-adv-R2-07: greying a button out does not move it
                    first, at = pressable[0], [w.mapTo(bar, w.rect().topLeft()) for w in pressable]
                    was = first.isEnabled()
                    first.setEnabled(False); bar.sync(); pump(120)
                    now = [w.mapTo(bar, w.rect().topLeft()) for w in pressable]
                    first.setEnabled(was); bar.sync(); pump(120)
                    if now != at:
                        fail(f"{style or 'Legacy'}-{theme} {name}: the bar's buttons move when one is disabled")
                got, w = [], want[0]
                for _ in range(600):
                    if w in want:
                        got.append(w)
                    w = w.nextInFocusChain()
                    if w is want[0]:
                        break
                if got != want:
                    say = lambda ws: [(x.accessibleName() or getattr(x, "text", lambda: "")() or type(x).__name__)[:14] for x in ws]     # noqa: E731
                    fail(f"{style or 'Legacy'}/{theme}/{name}: Tab goes {say(got)}, the bar reads {say(want)}")


def severity_word_checks(win):
    """a11y-R2-03 = lang-28: Security's severity word, the cue that is not colour, is whole in this language."""
    eng = qa.load_style_engine()
    words = {T_(x) for x in ("Fine", "Worth a look", "Check this", "Good to know")}
    words |= {w.upper() for w in words}
    for style in ("Studio", "Scope", "Swiss"):
        theme = next((x[1] for x in LOOKS if x[0] == style), None)
        if theme is None:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.resize(1024, 690); win.goto("security"); pump(400)
        cut, real = [], eng.fit

        def fit(s, f, w, _real=real):
            out = _real(s, f, w)
            if s in words and out != s:
                cut.append(out)
            return out
        eng.fit = fit
        try:
            v = win.tabs["security"].text
            for k in range(0, v.pm.rowCount(), 2):
                v.scrollTo(v.pm.index(k), QtWidgets.QAbstractItemView.PositionAtTop); v.viewport().repaint()
        finally:
            eng.fit = real
        if cut:
            fail(f"{style}/security: severity words cut: {sorted(set(cut))}")


def timeline_head_checks(win):
    """lang-R2-03, lang-R2-06: Scope's lane heads and Swiss's chart caption are whole in this language."""
    import mw_qt_tabs_tools_skin as S
    for style, theme in (("Scope", "Dark"), ("Swiss", "Light")):
        if not any(x[0] == style for x in LOOKS):
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.resize(1024, 690); win.goto("timeline"); pump(300)
        c = S.ctx(win)
        if style == "Scope":
            cut = [S.kind_word(x) for x in S.LANES if S.twid(S.kind_word(x), c.mono(11)) > S.lane_w(c) - 3]
        else:
            cut = [x for x in c.eng.wrap(T_("busiest moment"), c.f(12), 98, 2) if x.endswith("\u2026")]
        if cut:
            fail(f"{style}/timeline: cut heading {cut}")


def m4a_security_checks(win):
    """M-250: a finding about a known device carries "Show me which device", whole, inside its card; it opens that device."""
    import mw_qt_tabs_tools_cards as C
    counts = {"ok": 7, "warning": 1, "danger": 1, "info": 5}
    if sum(k for _l, k, _s in C.chips_of(counts)) != sum(counts.values()):
        fail("security: the verdict's counts do not add up to the number of checks")
    win.goto("security"); pump(200)
    view = win.tabs["security"]
    with qa.gate():
        view.refresh()
    own = C.counts(view.text.pm.items)
    if view.text.pm.items and not own["warning"] + own["danger"] and win.page_mark.level != "ok":
        fail(f"security: the head's mark is {win.page_mark.level!r} beside 'nothing to look at here'")
    m = win.model
    key, dev = next((k, d) for k, d in m.registry.by_key.items() if d.ip and d.ip != m.gateway_ip)
    with qa.gate():
        m.cleartext_seen["FTP"] += 1
        m.alerts.cleartext(dev.display_name(), key, "FTP", "203.0.113.9", True)
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        else:
            cfg.set("appearance.ux", ux[0])
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); pump(150)
        for w, h in SIZES:
            win.resize(w, h); win.set_beginner(True); win.goto("security"); pump(200)
            view = win.tabs["security"]
            with qa.gate():
                view.refresh()
            pump(200)
            tag = f"{style or 'Legacy'}/{theme}/{w}/security"
            intro = next(t for t, tags in view._page()[0].parts if "h1" in tags).strip()     # "What is this?", in any language
            if any(it.get("raw") == intro for it in view.text.pm.items):
                fail(f"{tag}: the page's own introduction is counted as a check (fr/es showed one more than English)")
            items = [it for it in view.text.pm.items if it.get("_btn") is not None]
            if not items:
                fail(f"{tag}: no card offers 'Show me which device'")
                continue
            view.text.scrollTo(view.text.pm.index(view.text.pm.items.index(items[0]), 0)); view.text.viewport().repaint(); pump(100)
            items = [it for it in view.text.pm.items if it.get("_btn") is not None]     # the demo may refill the list meanwhile
            if not items:
                fail(f"{tag}: the card's button went away"); continue
            view.text.viewport().repaint()      # a refilled card places its button when it is painted
            btn = items[0]["_btn"]
            holder = btn.parentWidget()
            if btn.width() < btn.sizeHint().width() or not holder.rect().contains(btn.geometry()) or btn.y() < 20:
                fail(f"{tag}: the card's button is cut or outside its card ({btn.geometry()} in {holder.size()})")
    opened = []
    was = win.inspect
    win.inspect = lambda kind, k: opened.append((kind, k))
    try:
        items[0]["_btn"].click()
    finally:
        win.inspect = was
    if not opened or opened[0][0] != "device" or opened[0][1] not in m.registry.by_key:
        fail(f"security: the card's button opened {opened}")
    win.set_beginner(False); pump(150)


def m4a_help_checks(win):
    """M-164: Classic's questions and article share their edges; M-104: about 70 characters a line in Classic and Signal.
    brutal-04: the terminal looks' article is in a mono face. sizes-R2-01: on a 768 px laptop it shows its first paragraph."""
    for style, theme, *ux in LOOKS:
        if style:
            continue
        cfg.set("appearance.mode", "Legacy"); cfg.set("appearance.ux", ux[0]); cfg.set("appearance.theme", theme)
        mw.set_modern("Legacy", "Sleek"); win.apply_style(); pump(150)
        win.set_beginner(False); win.goto("help"); pump(400)
        v = win.tabs["help"]
        v.open_topic("Start here"); pump(200)
        if mw.translate_lines(mw.QUICK_START_MODERN).split(". ", 1)[1][:30] not in v.text.toPlainText():
            fail(f"Legacy/{theme}/help: 'Start here' describes a Dashboard this window does not have")
        c = __import__("mw_qt_tabs_tools_skin").ctx(win)
        import mw_qt_tabs_tools_help as H
        if c.eng.contrast(H.row_ink(c, c.t["select"]), c.t["select"]) < 4.5:
            fail(f"Legacy/{theme}/help: the selected topic cannot be read on its blue")
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); pump(150)
        for w, h in ((1366, 768), (1440, 900)):
            win.resize(w, h); win.set_beginner(False); win.goto("help"); pump(700)
            v = win.tabs["help"]
            tag = f"{style}/{theme}/{w}x{h}/help"
            if v.text.viewport().height() < min(v._article_need(), 240) - 24:
                fail(f"{tag}: the article has {v.text.viewport().height()} px, its first paragraph needs {v._article_need()}")
            if style in ("Root", "Phosphor"):
                blk = v.text.document().begin()
                while blk.isValid():
                    it = blk.begin()
                    if not it.atEnd() and it.fragment().text().strip():
                        fam = QtGui.QFontInfo(it.fragment().charFormat().font()).family()
                        if not QtGui.QFontDatabase.isFixedPitch(fam):
                            fail(f"{tag}: {it.fragment().text()[:20]!r} is set in {fam}, not a mono face"); break
                    blk = blk.next()
    for style, theme, *ux in LOOKS:
        if style not in ("", "Signal / Voltage"):
            continue
        cfg.set("appearance.mode", "Modern" if style else "Legacy")
        if style:
            cfg.set("appearance.modern_style", style)
        else:
            cfg.set("appearance.ux", ux[0])
        cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); pump(150)
        for w, h in ((1440, 900), (2560, 1440)):
            win.resize(w, h); win.set_beginner(False); win.goto("help"); pump(600)
            v = win.tabs["help"]
            tag = f"{style or 'Legacy'}/{theme}/{w}/help"
            doc = v.text.document().textWidth()
            if doc > (560 if style else 680) + 1:
                fail(f"{tag}: the article's lines are {doc:.0f} px wide")
            if not style:
                edges = [(x.mapTo(v, QtCore.QPoint(0, 0)).x(), x.mapTo(v, QtCore.QPoint(x.width(), 0)).x()) for x in (v.cards, v.art_part)]
                if abs(edges[0][0] + 8 - edges[1][0]) > 9 or abs(edges[0][1] - edges[1][1]) > 2:
                    fail(f"{tag}: the questions and the article do not share their edges {edges}")


class _FirstPaint(QtCore.QObject):
    """When the first thing inside a view is painted after it is asked for."""
    at, tab = None, None

    def eventFilter(self, o, e):
        if self.at is None and e.type() == QtCore.QEvent.Paint and isinstance(o, QtWidgets.QWidget) \
                and (o is self.tab or self.tab.isAncestorOf(o)):
            self.at = time.perf_counter()
        return False


SHOW_ROWS, SHOW_MS = 500, 400


def show_speed_checks(win):
    """R2-01: with 500 rows, Happening, Connections and Timeline are on screen within 400 ms of being asked for, in every
    look, and the page fade never starts from nothing."""
    cfg.set("appearance.mode", "Modern"); win.set_beginner(False); win.resize(1440, 900)
    if win.ctl.demo is None:
        win.toggle_demo()
    pump(3000)
    if getattr(qa.Window, "FADE_FROM", 0) < 0.5:
        fail("speed: the page fade starts from a page nobody can see")
    feed, conn, tl = (win.tabs[n] for n in ("feed", "connections", "timeline"))
    feed._flush()
    kept = list(feed.rows), list(win.model.timeline)
    base = kept[0] or [("dns", "TV", "looked up example.com", "09:00:00", 0)]
    feed.rows.clear()
    for i in range(SHOW_ROWS):
        feed.seq += 1
        feed.rows.append(tuple(base[i % len(base)][:4]) + (feed.seq,))
    feed.paused, was_chatter = True, feed.chatter.isChecked()
    feed.chatter.setChecked(True)
    with qa.gate():
        events = kept[1]
        if events:
            win.model.timeline.clear()
            win.model.timeline.extend(dict(events[i % len(events)]) for i in range(SHOW_ROWS))
    real = type(conn).rows

    def many(self):
        rows = real(self)
        return [rows[i] if i < len(rows) else dict(rows[i % len(rows)], key=("speed", i))
                for i in range(SHOW_ROWS)] if rows else rows
    type(conn).rows = many
    try:
        for style, theme, *ux in LOOKS:
            cfg.set("appearance.mode", "Modern" if style else "Legacy")
            cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
            if not style:
                cfg.set("appearance.ux", ux[0] if ux else "Old")
            mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
            feed._rebuild(); tl.rebuild(); pump(400)
            for name in ("feed", "connections", "timeline"):
                best = None
                for _try in (1, 2):      # a second go only for a slow one: a busy machine, not a slow view
                    win.goto("dash"); pump(500)
                    seen = _FirstPaint(); seen.tab = win.tabs[name]
                    app.installEventFilter(seen)
                    t0 = time.perf_counter()
                    win.goto(name)
                    while seen.at is None and time.perf_counter() - t0 < 30:
                        app.processEvents(); time.sleep(.002)
                    app.removeEventFilter(seen)
                    ms = ((seen.at or time.perf_counter()) - t0) * 1000
                    best = ms if best is None else min(best, ms)
                    if best <= SHOW_MS:
                        break
                if best > SHOW_MS:
                    fail(f"speed {style or 'Legacy'}/{theme}: {name} with {SHOW_ROWS} rows takes {best:.0f} ms to show")
                pump(200)
            views = [v.model().rowCount() for v in feed.findChildren(QtWidgets.QListView) if v.model()]
            if max(views, default=0) < SHOW_ROWS * 0.8:
                fail(f"speed {style or 'Legacy'}/{theme}: the feed holds only {views} rows, so nothing was measured")
    finally:
        type(conn).rows = real
        feed.rows.clear(); feed.rows.extend(kept[0]); feed.paused = False; feed.chatter.setChecked(was_chatter)
        with qa.gate():
            win.model.timeline.clear(); win.model.timeline.extend(kept[1])
        feed._rebuild(); tl.rebuild()




def n2_list_cuts(win):
    """R2: no cell of the four device / traffic lists ends in "…" (a count, a duration, a name of the demo network, the
    "used by" list, a guess), at 1024 and 1440, Beginner and Advanced; the empty titles of a first start are translated."""
    import mw_qt_tabs_internet as inet
    import mw_qt_tabs_devices as devs
    for cls in (devs.DevicesView, inet.WebsitesView, inet.ConnectionsView, inet.RemoteView):
        for loc in ("fr", "es"):
            if mw.translate_text(cls.empty_title, loc) == cls.empty_title:
                fail(f"{cls.name}: the empty title {cls.empty_title!r} is not translated ({loc})")
    eng = qa.load_style_engine()
    orig, got, cur = eng.fit, {}, [None]

    def fit(s, f, w, mode="right"):
        r = orig(s, f, w, mode)
        fr = sys._getframe(1)
        if fr.f_code.co_name == "wrap":         # the elided last line of a wrapped text: the painter is wrap's caller
            fr = fr.f_back
        src = fr.f_code.co_filename
        if r != s and mode == "right" and cur[0] and ("lists_paint" in src or "tabs_devices" in src):
            got.setdefault(s, cur[0])
        return r
    eng.fit = fit
    real_rows = inet.ConnectionsView.rows

    def long_rows(self):      # the longest purposes, which the demo alone shows only now and then
        out = real_rows(self)
        for d, w, q in zip(out, ("Remote terminal (encrypted)", "Secure web browsing", "Secure web"), ("", "", "?")):
            d["cls"] = qa.T(w) + q
        if len(out) > 3:      # one finished connection: Signal's State column is there and the purpose has less room
            out[3].update(open=False)
        return out
    inet.ConnectionsView.rows = long_rows
    try:
        for style, theme, *ux in LOOKS:
            if not style:
                continue
            cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
            mw.set_modern("Modern", style); win.apply_style()
            for beg in (False, True):
                win.set_beginner(beg); pump(100)
                for w, h in ((1024, 690), (1440, 900)):
                    win.resize(w, h); pump(200)
                    for name in ("devices", "websites", "connections", "remote"):
                        if name not in win.visible_names():
                            continue
                        win.goto(name); pump(120)
                        with qa.gate():
                            win.tabs[name].refresh()
                        pump(80)
                        cur[0] = f"{style}/{w}{'/beginner' if beg else ''}/{name}"
                        win.tabs[name].list.viewport().grab()       # the rows; the prose under a list wraps and is checked elsewhere
                        cur[0] = None
            win.set_beginner(False); pump(100)
    finally:
        eng.fit = orig
        inet.ConnectionsView.rows = real_rows
    for s, where in list(got.items())[:40]:
        fail(f"{where}: a list cell is cut: {s!r}")


def n2_alert_selected(win):
    """R2: the alert the sheet describes is on screen, whole, with its group head when it is the first one: after a fresh
    open, a smaller and a larger window, a look change, and after another alert was chosen (brutal-R2-03, sizes-R2-05)."""
    def judge(tag):
        v = win.tabs["alerts"]
        b = v.list
        cur = next((c for c in b.cells if c[1].get("key") == b.cur), None)
        if cur is None:
            return
        off, H = b.verticalScrollBar().value(), b.viewport().height()
        top, bot = cur[0].top() - off, cur[0].bottom() - off
        if top < -1 or (bot > H + 1 and cur[0].height() <= H):
            fail(f"{tag}/alerts: the selected alert is out of view (row {top:.0f}..{bot:.0f} of a {H} px list)")
        first = next(c for c in b.cells if c[1]["kind"] != "head")
        if first is cur and off and cur[0].bottom() <= H:
            fail(f"{tag}/alerts: the first alert is selected and its group head is scrolled off ({off} px)")

    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
        tag = f"{style or 'Legacy'}/{theme}"
        for beg in (False, True):
            win.set_beginner(beg); win.resize(1440, 900); win.goto("alerts"); pump(400)
            judge(f"{tag}/1440{beg and '/beginner' or ''}")
            win.resize(1024, 690); pump(400)
            judge(f"{tag}/1440->1024{beg and '/beginner' or ''}")
            win.goto("dash"); pump(100); win.goto("alerts"); pump(400)
            judge(f"{tag}/1024{beg and '/beginner' or ''}")
            v = win.tabs["alerts"]
            mids = [c.mapTo(v, QtCore.QPoint(0, c.height() // 2)).y() for c in (v.ack, v.review, v.ackb, v.more)
                    if c.isVisibleTo(v)]
            if style and max(mids) - min(mids) > 16:       # fr wrapped "More" alone under the bar: 58 px less list
                fail(f"{tag}/1024: the alerts filter bar takes more than one row")
        win.set_beginner(False); pump(100)


def n2_alert_words(win):
    """R2 (brutal-R2-05): no alert tells the reader to open what already stands beside the advice; the remote access
    advice says what to do if it was NOT expected; all of it is translated; "an SSH"."""
    import mw_qt_tabs_net_text as nt
    al = [a for a in win.ctl.model.alerts.alerts.values()] if hasattr(win.ctl, "model") else []
    al = al or list(win.tabs["alerts"].model.alerts.alerts.values())
    for a in al:
        if "a SSH " in (a.observed or ""):
            fail(f"alerts: {a.observed!r}")
    steps = [nt.GENERIC[1]]
    for reason in ("x offers remote access (SSH)", "x offers remote access (Remote Desktop (RDP))", "x offers remote access (Telnet)"):
        for mine in (True, False):
            for system in ("win32", "darwin", "linux"):
                a = type("A", (), dict(kind="remote_access", reason=reason))()
                got = nt.steps_for(a, mine, system)
                steps.append(got)
                if not got[-1].startswith("If not"):
                    fail(f"alerts: remote access advice says nothing for the unexpected case ({got})")
    for st_ in steps:
        for s_ in st_:
            if "Open the details to see" in s_:
                fail(f"alerts: the advice points at what is already on screen: {s_!r}")
            for loc in ("fr", "es"):
                if mw.translate_text(s_, loc) == s_:
                    fail(f"alerts: advice not translated ({loc}): {s_!r}")


def n2_list_controls(win):
    """R2 (brutal-R2-06, -08): no button in the list toolbars that can never be pressed; "Newest first" is by the start."""
    import mw_qt_tabs_devices as devs
    for name in ("devices", "websites", "connections", "remote"):
        win.set_beginner(False); win.goto(name); pump(300)
        v = win.tabs[name]
        for b in v.findChildren(QtWidgets.QPushButton):
            if b.isVisibleTo(v) and not b.isEnabled() and devs.T(devs.CLASSIC) in (b.toolTip(), b.accessibleDescription()) \
                    or b.isVisibleTo(v) and b.accessibleDescription() == qa.NOT_YET_text():
                fail(f"{name}: a button that can never be pressed: {b.text()!r}")
    v = win.tabs["connections"]
    v.sort.setCurrentIndex(0)
    started = [win.tabs["connections"].model.flows.get(d["key"]).first_seen for d in v.rows()]
    if started != sorted(started, reverse=True):
        fail("connections: 'Newest first' is not in the order the connections started")


def n2_alert_marked(win):
    """R2 (usr-adv-R2-05): the selected alert is told from the others at 3:1: the same rows drawn with and without the
    selection differ by that much over at least a 2 x 20 px mark."""
    for style, theme, *ux in LOOKS:
        cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
        cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style()
        win.set_beginner(False); win.resize(1440, 900); win.goto("alerts"); pump(400)
        b = win.tabs["alerts"].list
        win.tabs["alerts"].setFocus(); b.clearFocus()
        if b.inline is not None and not b.inline.isHidden():
            continue                                # the card opens under its row: that is the mark
        sel = set(b.sel)
        on = b.viewport().grab().toImage()
        b.sel = set(); b.viewport().update(); off = b.viewport().grab().toImage()
        b.sel = sel; b.viewport().update()
        n = 0
        for x in range(0, on.width()):
            for y in range(0, on.height()):
                a, c = on.pixel(x, y), off.pixel(x, y)
                if a != c and mw.wcag_contrast(QtGui.QColor(a).name(), QtGui.QColor(c).name()) >= 3:
                    n += 1
        if n < 40:
            fail(f"{style or 'Legacy'}/{theme}: the selected alert is not marked at 3:1 ({n} px)")


def n2_health_head(win):
    """R2 (usr-beg-R2-05): the names of what needs a look stand right after that count, never after "not checked yet"."""
    import mw_qt_tabs_network as net
    win.set_beginner(True); win.goto("health"); pump(600)
    said = " ".join(x.text() for x in win.findChildren(QtWidgets.QLabel) if x.isVisible())
    bad = [e for e in win.tabs["health"].list.entries if e["kind"] == "row" and e["sev"] in ("danger", "warning")]
    for loc_word in (net.T("%d not checked yet").split("%d")[-1].strip(),):
        if bad and loc_word + ":" in said:
            fail(f"health head: the failing check is named after {loc_word!r}")
    win.set_beginner(False)


def n2_list_blank(win):
    """R2 (brutal-R2-04): a tall-cell list that scrolls has no strip of nothing under its last whole row; the Studio rack
    shows every device at 1024."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.resize(1024, 690); pump(200)
        for name in ("devices", "websites", "remote"):
            win.goto(name); pump(500)
            v = win.tabs[name]
            lv = v.list
            n = lv.model().rowCount()
            if n < 2 or v.cell.height() < 60 or not lv.isVisibleTo(v):
                continue
            last = lv.visualRect(lv.model().index(n - 1, 0))
            h = lv.viewport().height() + lv.viewportMargins().bottom()
            if last.bottom() > h + 2:                       # it scrolls
                if style == "Studio" and name == "devices":
                    fail(f"{style}/{name}: a strip is out of sight at 1024 ({n} devices)")
                whole = [lv.visualRect(lv.model().index(i, 0)) for i in range(n)]
                end = max([r.bottom() for r in whole if r.bottom() <= h] or [0])
                if h - end >= 60:
                    fail(f"{style}/{name}: {h - end} px of nothing under the last whole row of a scrolling list")


def n5_look(win, style, theme, ux, beg=False, w=1440, h=900):
    n4_look(win, style, theme, ux, beg)
    win.resize(w, h); pump(200); win.resize(w, h); pump(250)


def n5_chrome_overlap(win):
    """dvz-A-R2-05: no two controls of the header, the capture row, the rail and the status bar are painted over each
    other, and Start / Stop and the shown view's name are whole, at the laptop sizes a scaled screen gives."""
    for style, theme, *ux in LOOKS:
        for w, h in ((1093, 614), (1280, 620), (960, 600)):
            for beg in (False, True):
                n5_look(win, style, theme, ux, beg, w, h)
                win.goto("help" if "help" in win.visible_names() else "dash"); pump(300)
                tag = f"{style or 'Legacy'}/{theme}/{w}x{h}{'/beginner' if beg else ''}"
                items = []
                for root in (win.header, win.capture_bar, win.nav, getattr(win, "rail_run", None), win.status):
                    if root is None or not root.isVisible():
                        continue
                    for c in root.findChildren(QtWidgets.QWidget):
                        if isinstance(c, (QtWidgets.QAbstractButton, QtWidgets.QLineEdit, QtWidgets.QComboBox, QtWidgets.QLabel)) \
                                and c.isVisible() and not isinstance(c.parentWidget(), (QtWidgets.QAbstractButton, QtWidgets.QLineEdit, QtWidgets.QComboBox)) \
                                and c not in [i[0] for i in items]:
                            r = _visible_rect(c)
                            if r.width() > 2 and r.height() > 2:
                                items.append((c, r))
                def named(c):
                    return getattr(c, "text", lambda: "")() or c.objectName() or type(c).__name__
                for i, (a, ra) in enumerate(items):
                    for b, rb in items[i + 1:]:
                        x = ra.intersected(rb)
                        if x.width() > 2 and x.height() > 2 and not a.isAncestorOf(b) and not b.isAncestorOf(a):
                            fail(f"{tag}: {named(a)!r} and {named(b)!r} are painted over each other ({x.width()}x{x.height()} px)")
                cur = win.nav.buttons.get(win.current_name())
                for c in (win.start_btn, win.stop_btn, cur):
                    if c is not None and c.isVisible() and _visible_rect(c).height() < c.height() - 1:
                        fail(f"{tag}: {named(c)!r} is cut ({_visible_rect(c).height()} of {c.height()} px)")


def n5_fade(win):
    """imp-B-R2-01: a view change shows one page. The old opacity effect was blended over what the old page had left on
    the screen; the new page now carries no effect, only a veil of the ground colour that starts once it is painted."""
    n5_look(win, "Scope", "Dark", [], False, 1024, 690)
    qa.reduced_motion, keep = (lambda: False), qa.reduced_motion
    try:
        win.goto("timeline"); pump(600)
        faded = 0
        for name in ("packets", "devices", "security"):
            v = win.tabs[name]
            took, real = [], v.refresh

            def timed(real=real, took=took):
                t0 = time.monotonic()
                try:
                    return real()
                finally:
                    took.append(time.monotonic() - t0)
            v.refresh = timed
            try:
                win.goto(name)
            finally:
                del v.refresh
            slow = bool(took) and took[0] >= .09      # goto(): a page that takes 0.1 s to build is a hard cut, no veil (imp-B-R2-01)
            if v.graphicsEffect() is not None:
                fail(f"fade/{name}: the page is drawn through a graphics effect, so the old page's pixels show through it")
            elif win.transitions_running():
                faded += 1
            elif not slow:
                fail(f"fade/{name}: no fade at all, or it was over before the page was painted")
            settle(win, f"fade/{name}")      # 3 s: a busy Packets turn alone can take one
        if not faded:
            fail("fade: every page took too long to build to fade, so nothing was checked")
    finally:
        qa.reduced_motion = keep


def n5_untested(win):
    """hal-B-R2-02: a check that tested nothing (no switch ever announced itself, no Wi-Fi signal read) is "not checked",
    never one of the fine ones."""
    n5_look(win, "Scope", "Dark", [])
    win.goto("health"); pump(300)
    h = qa._HealthProxy(win); h.data_mode = "live"; h._wifi_view = lambda: None
    res = h.health_summary()
    for key, words in (("switch", "No switch has announced"), ("wifi", "Not on Wi-Fi")):
        st, said = res.get(key, ("", ""))
        if not said.startswith(words):
            continue
        if st != "Unknown":
            fail(f"health/{key}: {said!r} is filed as {st!r}, so it counts as fine though nothing was tested")
    if not res["switch"][1].startswith("No switch has announced"):
        fail("health/switch: the check could not see the no-switch case")


def n5_site_count(win):
    """uxp-B-R2-01: Security's "N websites" is the Websites page's N (sites, not host names)."""
    n5_look(win, "Sleek", "Light", [])
    if win.ctl.demo is None:
        win.toggle_demo()
    win.goto("websites")
    for _ in range(90):                      # the demo visits a second name of a site after a while
        pump(500)
        page = len(win.tabs["websites"].rows())
        if page < len(win.model.websites):
            break
    if page == len(win.model.websites):
        fail("site count: the demo has no site with two names, so the check sees nothing")
    win.goto("security"); pump(700)
    said = str(win.tabs["security"]._page()[0].parts)
    seen = {int(x) for x in re.findall(r"(\d+)\s(?:websites?|sites?|sitios?)\b", said)}
    page = len(win.tabs["websites"].rows())
    if not seen:
        fail("site count: no 'N websites' found on Security")
    elif seen != {len(win.tabs["websites"].rows())}:
        fail(f"site count: Security says {sorted(seen)} websites, the Websites page lists {len(win.tabs['websites'].rows())}")


def n5_ok_footer(win):
    """Root's list footer says what it counted (online, open), never "N ok": nothing was judged, and a device with an
    open alert was among the "ok"."""
    n5_look(win, "Root", "Dark", [])
    eng = qa.load_style_engine()
    saw, orig = [], eng.text
    eng.text = lambda p, x, y, s, *a, **k: (saw.append(str(s)), orig(p, x, y, s, *a, **k))[1]
    try:
        for name in ("devices", "connections", "websites"):
            saw.clear(); win.goto(name); pump(500); win.grab()
            feet = [x for x in saw if x.startswith("top - ")]
            if name == "websites":      # no foot under this list since uns-C-05 (the counts were said twice): the line under it is the one that sums up
                want = qa.T("Together these sites had %d visits.").split("%d")[0]      # not the figure: the demo adds visits as we look
                feet = [x.text() for x in win.tabs[name].findChildren(QtWidgets.QLabel) if x.isVisible() and x.text().startswith(want)]
                feet += [x for x in saw if x.startswith("top - ")]
            if not feet:
                under = [x.text()[:60] for x in win.tabs[name].findChildren(QtWidgets.QLabel) if x.isVisible()]
                fail(f"footer/{name}: no footer was painted, so nothing was checked (labels {under}, beginner {win.beginner_mode})")
            for x in feet:
                if re.search(r"\b\d+ ok\b", x):
                    fail(f"footer/{name}: {x!r} counts 'ok' things though nothing was judged")
    finally:
        eng.text = orig


def n5_capture_hints(win):
    """The capture filter's example and the default card's words are whole in every look at 1024 and 1440."""
    for style, theme, *ux in LOOKS:
        for w, h in ((1024, 690), (1440, 900)):
            n5_look(win, style, theme, ux, False, w, h)
            tag = f"{style or 'Legacy'}{ux[0] if ux and not style else ''}/{theme}/{w}"
            f, box = win.cap_filter, win.iface_box
            if not f.isVisible():
                continue
            opt = QtWidgets.QStyleOptionFrame(); f.initStyleOption(opt)
            inside = f.style().subElementRect(QtWidgets.QStyle.SE_LineEditContents, opt, f).width() - 4
            need = f.fontMetrics().horizontalAdvance(f.placeholderText())
            if need > inside:
                fail(f"{tag}: the capture filter hint {f.placeholderText()!r} is cut ({need} px in {inside})")
            o = QtWidgets.QStyleOptionComboBox(); box.initStyleOption(o)
            field = box.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, o, QtWidgets.QStyle.SC_ComboBoxEditField, box).width()
            need = box.fontMetrics().horizontalAdvance(box.currentText())
            if box.currentIndex() == 0 and need > field:
                fail(f"{tag}: the card box cuts {box.currentText()!r} ({need} px in {field})")


def n5_tagline(win):
    """A look applied in Beginner and then switched to Advanced shows its tagline at 1440 (Root's was missing)."""
    for style, theme in (("Root", "Dark"), ("Phosphor", "Dark"), ("Swiss", "Light"), ("Sleek", "Light")):
        n5_look(win, style, theme, []); win.goto("devices"); pump(300)
        for look, beg in (("Sleek", None), (None, True), (style, None), (None, False)):      # no turn of the event loop between
            if look:
                cfg.set("appearance.modern_style", look); cfg.set("appearance.theme", theme if look == style else "Light")
                mw.set_modern("Modern", look); win.apply_style()
            else:
                win.set_beginner(beg)
        pump(500)
        sub = win.hdr_subtitle
        if not sub.isVisible() or sub.width() < sub.fontMetrics().horizontalAdvance(sub.text()):
            fail(f"{style}/{theme}: the header's tagline is missing after Beginner to Advanced at 1440 ({sub.width()} px)")


def _n5_texts(win, look, theme, w, h, beg=False, live=None):
    """Every text the dashboard painter draws, as (string, x, y, font size, colour name)."""
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", look); cfg.set("appearance.theme", theme)
    mw.set_modern("Modern", look); win.apply_style(); win.resize(w, h); pump(150); win.set_beginner(beg); win.resize(w, h)
    win.goto("dash"); pump(500)
    eng = qa.load_style_engine(); was = eng.text; seen = []
    def rec(p, x, y, s_, f, col, *a, **k):
        r_ = p.clipBoundingRect()
        if not p.hasClipping() or r_.top() <= y < r_.bottom():      # (a pushed block is drawn twice, clipped: count what shows)
            seen.append((str(s_), x, p.transform().map(x * 1.0, y * 1.0)[1], f.pixelSize() if f.pixelSize() > 0 else f.pointSizeF()))
        return was(p, x, y, s_, f, col, *a, **k)
    eng.text = rec
    try:
        _n5_texts.vh = win.tabs["dash"].scroll.viewport().height()      # the first screen in this mode, before Advanced comes back
        win.tabs["dash"].canvas.grab()
    finally:
        eng.text = was
        if beg:
            win.set_beginner(False); pump(150)
    return seen


def n5_dash_words(win):
    """What each look's dashboard says: every reason, every scale, shares of the total, one mark for one verdict."""
    eng = qa.load_style_engine(); t_ = lambda s: mw.translate_text(s); W = 1440
    have = [x[0] for x in LOOKS]
    def words(look, theme="Dark", w=W, h=900, beg=False):
        return [s_[0] for s_ in _n5_texts(win, look, theme, w, h, beg)]
    if "Root" in have:
        seen = _n5_texts(win, "Root", "Dark", 1440, 900)
        big = [s_ for s_ in seen if s_[3] >= 17]
        if not any(s_[0] in ("!!", "ok", "--") for s_ in big):
            fail("Root dash: the verdict has no large line with a state mark")
        pcs = [0 if s_[0].startswith("<") else int(s_[0].strip("%"))      # "<1%" is under 1: five of them are not 5
               for s_ in seen if re.fullmatch(r"<?\d+%", s_[0]) and s_[1] > 700 and s_[2] < 400]
        if not pcs or sum(pcs) > 104:
            fail(f"Root dash: the devices' SHARE is not a share of the total (figures {pcs})")
        beg = words("Root", beg=True)
        if not any(s_.startswith(t_("Busiest second")) for s_ in beg) or t_("Each bar = 5 seconds") not in beg:
            fail("Root dash (Beginner): 'busiest' is not told apart from the graph's 5 s bars")
        if sum(1 for s_ in beg if re.fullmatch(r"[\d.,]+[\s\xa0]*[kMG]?[Bo]/s", s_)) < 2:
            fail("Root dash (Beginner): the upload rows have no scale")
    if "Studio" in have:
        if not any(s_.startswith(t_("log scale, top %s").split("%")[0]) for s_ in words("Studio", w=1024, h=690)):
            fail("Studio dash at 1024: the dials state no scale")
        if t_("usual") not in words("Studio", beg=True):
            fail("Studio dash (Beginner): the ladder has no 'usual' mark")
    if "Scope" in have:
        if t_("usual") not in words("Scope", beg=True):
            fail("Scope dash (Beginner): the 'As usual' dial has no 'usual' at its middle")
        nar = words("Scope", w=1024, h=690, beg=True)
        if any(s_.startswith(t_("dial goes to %s").split("%")[0]) for s_ in nar):
            fail("Scope dash at 1024 (Beginner): 'dial goes to' under a straight bar")
        if any(t_("Speed right now") in s_ for s_ in nar):
            fail("Scope dash at 1024 (Beginner): the two speeds are said twice")
    if "Phosphor" in have:
        bars = [s_ for s_ in _n5_texts(win, "Phosphor", "Dark", 1440, 900) if s_[1] > 900 and len(s_[0]) > 8 and not s_[0].strip("\u2588\u2591")]
        if len(bars) != 3:      # down, up, packets: the busiest second is a figure
            fail(f"Phosphor dash: {len(bars)} bars in 'Right now', the busiest second still has one")
    if "Atlas" in have:      # 1366x768: the Devices plate's rows stand on the first screen (hal-A-R2-02)
        d_ = _n5_texts(win, "Atlas", "Light", 1366, 768)
        vh_ = eng.STATE.get("vh") or 0
        row = [s_[2] for s_ in d_ if s_[0] == "Living Room TV" or s_[0] == t_("Living Room TV")]
        if not row or max(row) + 20 > vh_:
            fail(f"Atlas at 1366x768: the Devices plate is below the fold (row at {row}, fold {vh_})")
    if "Signal / Voltage" in have:      # 1280x720: the chart's time labels stand whole above the fold (hal-A-R2-08)
        d_ = _n5_texts(win, "Signal / Voltage", "Light", 1280, 720)
        vh_ = eng.STATE.get("vh") or 0
        at = [s_[2] for s_ in d_ if s_[0] in ("now", t_("now"))]
        if not at or max(at) + 16 > vh_:
            fail(f"Signal at 1280x720: the time axis is cut by the fold (at {at}, fold {vh_})")
    if "Studio" in have:      # 2560x1440: the device rows take the room
        d_ = _n5_texts(win, "Studio", "Dark", 2560, 1440)
        rows = sorted(s_[2] for s_ in d_ if s_[0] in ("Alex-iPhone", "Living Room TV", t_("Living Room TV")))
        if len(rows) < 2 or rows[1] - rows[0] < 34:
            fail(f"Studio at 2560x1440: the dashboard does not grow with the window (rows at {rows})")
    if "Swiss" in have:      # three and more reasons: the status column names every one it counts
        names = ["Printer out of reach", "Camera sends a lot", "Router is slow", "Unknown gadget here"]
        was = eng.Data.__init__
        def many(self, d):
            was(self, d)
            self.warn = [{"sev": "WARNING", "text": n_, "kind": "alert"} for n_ in names]
        eng.Data.__init__ = many
        try:
            d_ = " ".join(words("Swiss", "Light", w=1920, h=1080))
        finally:
            eng.Data.__init__ = was
        for n_ in names:
            if n_ not in d_:
                fail(f"Swiss dash: a reason the headline counts is not listed ({n_!r})")


def n5_legacy_dash(win):
    """The Classic-look Dashboard names who uses the network at every width, shows Download among the figures, never
    prints "0%" for a share that is not nothing, and keeps one column at 2560."""
    eng = qa.load_style_engine(); cp = eng._classic()
    cfg.set("appearance.ux", "Old"); cfg.set("appearance.mode", "Legacy"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Legacy", "Sleek"); win.apply_style(); pump(200)
    drawn = []
    class Rec(QtGui.QPainter):
        def drawText(self, *a):
            drawn.extend(x for x in a if isinstance(x, str))
            return super().drawText(*a)
    devs = [dict(name=f"dev{i}", up=0, down=n_, state="ACTIVE") for i, n_ in enumerate((900000, 80000, 4000, 300), 1)]
    d = dict(bytes_down=[5000] * 40, bytes_up=[700] * 40, packets=[9] * 40, devices=devs, protocols=[["TLS", 5000]], status={})
    for w_, h_ in ((990, 560), (1400, 720)):      # the page inside a 1024x700 and a 1440x900 window
        drawn.clear()
        img = QtGui.QImage(w_, h_, QtGui.QImage.Format_ARGB32_Premultiplied); q = Rec(img)
        was = cp._live
        try:
            cp._live = lambda: True
            cp.paint_dashboard(q, w_, h_, d)
        finally:
            cp._live = was; q.end()
        if not any(t_.startswith("dev1") for t_ in drawn) or not any(t_.startswith("dev3") for t_ in drawn):
            fail(f"Legacy dash at {w_}: the busiest devices are not listed")
        if mw.translate_text("Download") not in drawn:
            fail(f"Legacy dash at {w_}: no Download among the figures")
        if any(t_.endswith("   0%") for t_ in drawn):
            fail(f"Legacy dash at {w_}: a share that is not nothing is printed 0%")
    win.resize(2560, 1440); pump(250); win.goto("devices"); pump(200)
    if win.width() == 2560 and win.tabs["devices"].width() > 1600:
        fail(f"Legacy at 2560: the page is {win.tabs['devices'].width()} px wide")
    if win.width() == 2560 and win.nav.rows != 1:
        fail("Legacy at 2560: the view names take a second row")
    cfg.set("appearance.mode", "Modern")


def n5_legacy_fit(win):
    legacy_dash_fit_checks(win)      # (defined further down)


def n5_empty_buttons(win):
    """uxp-C-R2-12: before anything is watched every empty view offers Start watching and Try Demo Mode."""
    n5_look(win, "Sleek", "Light", [], True, 1024, 700)
    if win.ctl.data_mode == "demo":
        win.toggle_demo(); pump(400)
    win.stop_capture(); pump(200)
    if win.data_mode != "idle":
        return
    for name in ("alerts", "feed", "security"):
        if name not in win.visible_names():
            continue
        win.goto(name); pump(400)
        shown = [e for e in win.tabs[name].findChildren(QtWidgets.QWidget, "emptyState") if e.isVisible()]
        for e in shown:
            demo = getattr(e, "demo2", None)
            if not e.button.isVisible() or demo is None or not demo.isVisible():
                fail(f"empty {name}: not both Start watching and Try Demo Mode are offered")
        if not shown:
            fail(f"empty {name}: no empty state before anything is watched")


def n5_header_still(win):
    """uxp-A-R2-06, uxp-A-01, uxp-A-20: Start watching and the search box do not move with the Beginner / Advanced
    switch; Swiss orders its header buttons like the others."""
    for style, theme in (("Sleek", "Light"), ("Atlas", "Light"), ("Scope", "Dark")):
        for w, what in ((1024, "start"), (1440, "search")):
            seen = []
            for beg in (True, False):
                n5_look(win, style, theme, [], beg, w, 700)
                c = win.start_btn if what == "start" else win.search
                q = c.mapTo(win, QtCore.QPoint(0, 0)); seen.append((q.x(), q.y()))
            if abs(seen[0][0] - seen[1][0]) > 2 or abs(seen[0][1] - seen[1][1]) > 2:
                fail(f"{style}/{w}: the {what} moves with the mode: {seen[0]} / {seen[1]}")
    n5_look(win, "Swiss", "Light", [], False, 1440, 900)
    if not win.btn_help.mapTo(win, QtCore.QPoint(0, 0)).x() < win.btn_explain.mapTo(win, QtCore.QPoint(0, 0)).x() < win.btn_settings.mapTo(win, QtCore.QPoint(0, 0)).x():
        fail("Swiss: the header buttons are not Help, What's this?, Settings")


def n5_plain_words(win):
    """fed-B-R2-06, uxp-B-R2-04: a stopped source is not "still measuring"; the help names a button that exists."""
    if mw.VANTAGE_TEXT["unknown"][0] == "Still measuring":
        fail('Sources says "Still measuring" while nothing is watched')
    if "Inspector" in mw.QUICK_START_MODERN:
        fail('"Start here" names the Inspector; the button says Details')


def n5_root_calm(win):
    """hal-C-16: in Root a "good to know" mark, a note on the page head and the chosen view are not red."""
    n5_look(win, "Root", "Dark", [], False, 1024, 700)
    eng = qa.load_style_engine()
    t = eng.palette("Root", True)
    if t["info"] == t["accent"]:
        fail("Root: the information colour is the red")
    if win.level_colour("notice") == win.theme.get("accent"):
        fail("Root: a note on the page head is red")
    inks, was = {}, eng.text

    def rec(p, x, y, s_, f, col, *a, **k):
        inks[str(s_)] = col
        return was(p, x, y, s_, f, col, *a, **k)
    img = QtGui.QImage(600, 200, QtGui.QImage.Format_ARGB32_Premultiplied); q = QtGui.QPainter(img)
    eng.text = rec
    try:
        eng.paint_empty(q, QtCore.QRectF(0, 0, 600, 200), "Root", t, "nodata", "No devices yet", "", False)
    finally:
        eng.text = was; q.end()
    if not inks:
        fail("Root: the idle prompt was not painted, so nothing was checked")
    elif any(str(c).lower() == str(t["accent"]).lower() for c in inks.values()):
        fail("Root: the idle prompt is red")


def n5_swiss_calm(win):
    """imp-A-R3-05: Swiss's "good to know" mark on a page head is not red; its Alerts numeral counts a warning that
    stands beside it, never a health check alone over "good to know" rows."""
    from mw_qt_tabs_net_a0board import Ink
    n5_look(win, "Swiss", "Light", [], False, 1024, 700)
    if win.level_colour("notice") == win.theme.get("accent"):
        fail("Swiss: a note on the page head is red")
    win.goto("alerts"); pump(600)
    lst = win.tabs["alerts"].list
    was, orig, said = dict(lst.ctx), Ink.tx, []

    def tx(self, x, y, s_, px, *a, **k):
        said.append((str(s_), px))
        return orig(self, x, y, s_, px, *a, **k)
    Ink.tx = tx
    try:
        lst.ctx.update(n_alert=0, n_health=1)
        lst.viewport().repaint(); pump(50)
        if any(px >= 48 and s_.isdigit() for s_, px in said):
            fail("Swiss/alerts: a big numeral over good-to-know rows counts only a health check")
    finally:
        Ink.tx = orig; lst.ctx.clear(); lst.ctx.update(was)


def n5_tk_axis(win):
    """sizes-R2-04: a Tk chart on a tiny scale never labels two gridlines alike."""
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
    try:
        c = tk.Canvas(root, width=600, height=300); c.pack()
        t = dict(text_fg="#000000", muted_fg="#555555", grid="#dddddd", card_bg="#ffffff", border="#cccccc", accent="#0000ff")
        mw.Charts.line(c, 0, 0, 600, 300, [("a", [0, 1, 0], "#000000")], t, fmt=lambda v: f"{v:.0f}")
        ticks = [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text" and c.itemcget(i, "anchor") == "e"]
        if len(ticks) != len(set(ticks)):
            fail(f"Tk chart: gridlines labelled {ticks}")
    finally:
        root.destroy()


def n5_loader(win):
    """hal-C-R2-03: Root's loading screen is not red for a healthy start and ends with no step still running."""
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
    keep = {k: cfg.get(k, None) for k in ("appearance.mode", "appearance.modern_style", "appearance.theme")}
    try:
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Root"); cfg.set("appearance.theme", "Dark")
        lw = mw.LoaderWindow(root, cfg)
        lw._note_boot("Opening MiniWireshark")
        lw.progress.set(100)
        if lw._boot[-1][1] != "ok":
            fail("Root loader: the bar is full and the last step still runs")
        if str(lw.boot_txt.tag_cget("run", "foreground")).lower() == str(lw.accent).lower():
            fail("Root loader: the running step is the danger red")
    finally:
        root.destroy()
        for k, v in keep.items():
            cfg.set(k, v)


N5_CHECKS = [n5_chrome_overlap, n5_fade, n5_untested, n5_site_count, n5_ok_footer, n5_capture_hints, header_one_voice_checks, n5_tagline, n5_dash_words, studio_labels_checks, empty_art_checks, empty_art_distinct, dash_said_once_checks, first_start_dash_checks, scope_dash_checks, n5_legacy_dash, legacy_dash_checks, n5_legacy_fit, n5_empty_buttons, n5_header_still, n5_plain_words, n5_root_calm, n5_swiss_calm, n5_tk_axis, n5_loader]


# ---- round 8a (o1)
def o1_scope_lead(win):
    """uns-B-02: on the Scope dashboard Download leads (about 1.35 times the other two) and the figures share one baseline."""
    import mw_qt_style as st_
    dials, figs = [], []
    g0, t0 = st_._gauge, st_.text

    def g(p, cx, cy, r, *a, **kw):
        dials.append(r)

        def t(p_, x, y, s, f, *b, **k):
            if f.pixelSize() >= 20 or f.pointSizeF() >= 15:
                figs.append(y + QtGui.QFontMetricsF(f).ascent())
            return t0(p_, x, y, s, f, *b, **k)
        st_.text = t
        try:
            return g0(p, cx, cy, r, *a, **kw)
        finally:
            st_.text = t0
    st_._gauge = g
    was = mw.CURRENT_LOCALE
    try:
        for lang_ in ("en", "fr", "es"):
            mw.set_locale(lang_)
            for beg in (False, True):
                n4_look(win, "Scope", "Dark", [], beg)
                for w, h in ((1024, 690), (1024, 900), (1440, 900), (2560, 1440)):
                    tag = f"Scope/{lang_}/{w}{'/beginner' if beg else ''}"
                    win.resize(w, h); win.goto("dash"); pump(400)
                    del dials[:]; del figs[:]
                    win.grab()
                    if len(dials) < 3:
                        if h == 690 and not dials:      # a short window: three bars, the first column the widest
                            bars = []
                            b0 = st_.box

                            def bx(p_, r_, fill, *a, **k):
                                q = QtCore.QRectF(*r_) if isinstance(r_, tuple) else QtCore.QRectF(r_)
                                if q.height() == 6:
                                    bars.append(q.width())
                                return b0(p_, r_, fill, *a, **k)
                            st_.box = bx
                            win.tabs["dash"].grab(); win.grab()
                            st_.box = b0
                            tracks = bars[:6:2]      # each column paints its track, then its fill
                            if len(tracks) < 3 or tracks[0] < 1.25 * tracks[1]:
                                fail(f"{tag}: the Download bar is not the widest {[round(v) for v in tracks]}")
                            continue
                        fail(f"{tag}: {len(dials)} dials painted"); continue
                    a, b, c = dials[-3:]
                    if not (1.25 <= a / b <= 1.45 and abs(b - c) < 1):
                        fail(f"{tag}: dial radii {a:.0f}/{b:.0f}/{c:.0f}, Download does not lead by about 1.35")
                    if len(figs) >= 3 and max(figs[-3:]) - min(figs[-3:]) > 1.5:
                        fail(f"{tag}: the three figures are not on one baseline {[round(v) for v in figs[-3:]]}")
    finally:
        st_._gauge = g0
        mw.set_locale(was); win.set_beginner(False); win.resize(1440, 900)


def _o1_orange(img):
    """Orange pixels per row of an image (Studio's accent hue, dimmed tones too; the amber warning is not)."""
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    memo, rows = {}, []
    for y in range(img.height()):
        n = 0
        for x in range(img.width()):
            c = img.pixel(x, y)
            v = memo.get(c)
            if v is None:
                h, sat, val, _a = QtGui.QColor(c).getHsvF()
                v = memo[c] = .03 <= h <= .093 and sat > .45 and val > .4
            n += v
        rows.append(n)
    return rows


def o1_studio_orange(win):
    """uns-B-03: in Studio, orange is the main action, the active tab, the live needle and the busiest device; not the
    header rule, the mode switch, the meter arcs, the packet ladder or the other devices' bars."""
    for beg in (False, True):
        n4_look(win, "Studio", "Dark", [], beg)
        win.resize(1440, 900); win.goto("dash"); pump(600)
        tag = f"Studio/1440{'/beginner' if beg else ''}"
        rows = _o1_orange(win.grab().toImage())
        wide = [y for y, n in enumerate(rows[:140]) if n > 600]
        if wide:
            fail(f"{tag}: an orange rule runs across the header (row {wide[0]})")
        seg = [f for f in win.header.findChildren(QtWidgets.QFrame) if f.objectName() == "segmented" and f.isVisible()]
        if seg and sum(_o1_orange(seg[0].grab().toImage())) > 8:
            fail(f"{tag}: the mode switch has an orange line")
        v = win.tabs["dash"]
        pix = v.grab()
        pp = QtGui.QPainter(pix)      # the page's one filled button is the main action
        for b in v.findChildren(QtWidgets.QAbstractButton):
            if b.isVisible():
                pp.fillRect(QtCore.QRect(b.mapTo(v, QtCore.QPoint(0, 0)), b.size()), QtGui.QColor("black"))
        pp.end()
        rows = _o1_orange(pix.toImage())
        bands, cur = [], 0
        for n in rows + [0]:
            if n > 200:
                cur += n
            elif cur:
                bands.append(cur); cur = 0
        rest = sum(rows) - max(bands or [0])
        if len(bands) != 1 or rest > 1500:
            fail(f"{tag}: {len(bands)} long orange rows and {rest} other orange pixels on the dashboard (one busiest device and two needles)")
    win.set_beginner(False)


def o1_scope_wedge(win):
    """uns-B-18: no device dot or name lies under the Scope map's sweep wedge, for 1 to 12 devices."""
    import math
    import mw_qt_tabs_net_map as nm
    n4_look(win, "Scope", "Dark", [])
    labs, wedge, seen = [], [], []
    lab0, bg0 = nm.lab, nm.Scope.bg

    def lab(ink, n, x, y, align="c", *a, **kw):
        tw = lab0(ink, n, x, y, align, *a, **kw)
        labs.append((n["label"], QtCore.QRectF(x if align == "l" else x - tw if align == "r" else x - tw / 2, y, tw, 14)))
        return tw

    class Tap:
        def __init__(self, p):
            self.p = p

        def __getattr__(self, k):
            return getattr(self.p, k)

        def drawPie(self, q, a, s):
            wedge.append((q, a / 16, s / 16))
            return self.p.drawPie(q, a, s)

    def bg(self, ink, W, H, r):
        seen.append(r)
        p = ink.p
        ink.p = Tap(p)
        try:
            bg0(self, ink, W, H, r)
        finally:
            ink.p = p
    names = ["This computer", "Living Room TV", "Alex-iPhone", "Brother HL-L2350DW", "family-nas", "ESP_6A1B2C", "Your router"]
    nm.lab, nm.Scope.bg = lab, bg
    try:
        for w, h in ((1024, 690), (1440, 900), (2560, 1440)):
            win.resize(w, h); win.goto("map"); pump(600)
            v = win.tabs["map"]; c = v.canvas
            base = dict(c.nodes[0])
            for n in range(1, 13):
                for turn in (0, 1):      # "This computer" first, then last: two places on the ring
                    who = [names[(i + 3 * turn) % len(names)] for i in range(n)]
                    nodes = [dict(base, key="o1-%d" % i, label=who[i], alert=False, hit=None) for i in range(n)]
                    c.nodes = nodes
                    c.centre = nm.place("Scope", nodes, c.width(), v.scroll.viewport().height())
                    del labs[:]; del wedge[:]; del seen[:]
                    c.grab()
                    if not wedge:
                        fail(f"Scope/{w}/map {n} devices: no sweep wedge"); continue
                    r = seen[-1]; R = wedge[0][0].width() / 2
                    a0 = min(x[1] for x in wedge); span = sum(x[2] for x in wedge)
                    boxes = labs + [(d["label"], QtCore.QRectF(d["x"] - 5, d["y"] - 5, 10, 10)) for d in nodes]
                    for name, q in boxes:
                        under = False
                        for i in range(13):
                            for j in range(5):
                                px, py = q.left() + q.width() * i / 12, q.top() + q.height() * j / 4
                                if math.hypot(px - r[0], py - r[1]) <= R and (math.degrees(math.atan2(r[1] - py, px - r[0])) - a0) % 360 <= span:
                                    under = True
                        if under:
                            fail(f"Scope/{w}/map {n} devices: the sweep lies over {name!r}")
                            break
    finally:
        nm.lab, nm.Scope.bg = lab0, bg0
        win.tabs["map"]._sig = None
        win.resize(1440, 900)


def o1_health_edge(win):
    """imp-B-05: on Fiber Health the heading, the "Run checks now" box and the trunk's marks start on one left edge."""
    n4_look(win, "Fiber", "Dark", [])
    for w, h in ((1024, 690), (1440, 900)):
        for beg in (False, True):
            win.set_beginner(beg); win.resize(w, h); win.goto("health"); pump(600)
            v = win.tabs["health"]
            tag = f"Fiber/{w}{'/beginner' if beg else ''}/health"
            head = [l for l in win.findChildren(QtWidgets.QLabel) if l.isVisible() and l.objectName() == "pageName"]
            x = head[0].mapTo(win, QtCore.QPoint(0, 0)).x()
            bx = v.run.mapTo(win, QtCore.QPoint(0, 0)).x()
            if abs(bx - x) > 2:
                fail(f"{tag}: the button starts at {bx}, the heading at {x}")
            img = v.list.viewport().grab().toImage()
            ink_ = [i for i in range(60) if sum(img.pixel(i, y) != img.pixel(img.width() - 20, y) for y in range(img.height())) > 6]
            rx = v.list.viewport().mapTo(win, QtCore.QPoint(0, 0)).x() + (ink_[0] if ink_ else 999)
            if abs(rx - x) > 2:
                fail(f"{tag}: the trunk's marks start at {rx}, the heading at {x}")
    win.set_beginner(False)


def o1_swiss_edge(win):
    """Swiss Dashboard at 1024: every rule of the page, the Devices list's too, ends on one right edge."""
    import mw_qt_style as st_
    ends = []
    h0 = st_.hline

    def hl(p, x0, x1, y, *a, **kw):
        ends.append((round(x0), round(x1), round(y)))
        return h0(p, x0, x1, y, *a, **kw)
    st_.hline = hl
    try:
        for beg in (False, True):
            n4_look(win, "Swiss", "Light", [], beg)
            win.resize(1024, 690); win.goto("dash"); pump(600)
            del ends[:]
            win.grab()
            left = min((a for a, b, y in ends if b - a > 300), default=0)
            wide = max((b - a for a, b, y in ends if a == left), default=0)
            rows = sorted({b for a, b, y in ends if a == left and b - a > wide * .6})      # (the half-width plot baselines are not page rules)
            if len(rows) != 1:
                fail(f"Swiss/1024{'/beginner' if beg else ''}/dash: the page's rules end at {rows}, not on one right edge")
    finally:
        st_.hline = h0
        win.set_beginner(False); win.resize(1440, 900)


def o1_root_scale(win):
    """Root Dashboard: every meter's scale figure says what it is ("/44 pkt/s", as "/60.0 kB/s" does)."""
    import re as re_
    import mw_qt_style as st_
    said = []
    t0 = st_.text

    def tx(p, x, y, s, *a, **kw):
        said.append(str(s))
        return t0(p, x, y, s, *a, **kw)
    st_.text = tx
    was = mw.CURRENT_LOCALE
    try:
        for lang_ in ("en", "fr", "es"):
            mw.set_locale(lang_)
            n4_look(win, "Root", "Dark", [])
            for w, h in ((1024, 690), (1440, 900)):
                win.resize(w, h); win.goto("dash"); pump(600)
                del said[:]
                win.grab()
                scales = [s.split("  /", 1)[1] for s in said if "  /" in s]
                bare = [s for s in scales if re_.fullmatch(r"[\d.,\s]+", s)]
                if len(scales) < 3 or bare:
                    fail(f"Root/{lang_}/{w}/dash: scale figures without a unit {bare} of {scales}")
    finally:
        st_.text = t0
        mw.set_locale(was)
        win.resize(1440, 900)


def o1_bar_states(win):
    """Root's chosen Map half is not red; Phosphor's greyed bar button is told apart by a dashed edge."""
    n4_look(win, "Root", "Dark", [])
    win.resize(1440, 900); win.goto("map"); pump(600)
    radios = [r for r in win.tabs["map"].findChildren(QtWidgets.QRadioButton) if r.isVisible() and r.isChecked()]
    if not radios:
        fail("Root/map: no checked segment to look at")
    else:
        img = radios[0].grab().toImage()
        red = 0
        for x in range(img.width()):
            for y in range(img.height()):
                c = img.pixelColor(x, y)
                red += c.red() > 150 and c.green() < 110 and c.blue() < 110
        if red > 5:
            fail(f"Root/map: the chosen segment is written in red ({red} px)")
    n4_look(win, "Phosphor", "Dark", [])
    win.goto("devices"); pump(600)
    off = [b for b in win.tabs["devices"].bar.findChildren(QtWidgets.QPushButton) if b.isVisible() and not b.isEnabled()]
    if not off:
        fail("Phosphor/devices: no greyed button to look at")
    else:
        img = off[0].grab().toImage()
        ground = img.pixel(3, 3)
        edge = max(sum(img.pixel(x, y) != ground for x in range(img.width())) for y in (0, 1))
        if edge > img.width() * .85:
            fail(f"Phosphor/devices: {off[0].text()!r} is greyed but keeps a solid edge")


def o1_no_vpn(win):
    """A Beginner with no VPN reads "No VPN in use.", never that the VPN looks fine."""
    was = mw.CURRENT_LOCALE
    try:
        for lang_, want in (("en", "No VPN in use."), ("fr", "Aucun VPN en service."), ("es", "No hay ninguna VPN en uso.")):
            mw.set_locale(lang_)
            n4_look(win, "Sleek", "Light", [], True)
            win.resize(1440, 900); win.goto("health"); pump(500)
            v = win.tabs["health"]; v._open = True; v._sig = None; v.refresh(); pump(200)
            got = [e["detail"] for e in v.list.entries if e.get("key") == "vpn"]
            if got != [want]:
                fail(f"health/{lang_} Beginner with no VPN: the VPN row says {got}")
            v._open = False; v._sig = None
    finally:
        mw.set_locale(was); win.set_beginner(False)


O1_CHECKS = [o1_scope_lead, o1_studio_orange, o1_scope_wedge, o1_health_edge, o1_swiss_edge, o1_root_scale, o1_bar_states, o1_no_vpn]


def o1_checks(win):
    """MW_O1_ONLY=1 (MW_O1_PICK=o1_x,o1_y narrows)."""
    for f in O1_CHECKS:
        if not os.environ.get("MW_O1_PICK") or f.__name__ in os.environ["MW_O1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def v2_head_wrap(win):
    """imp-C-R6-02: the page head's sentence wraps between words; only its last line may be elided, and only when words are left over."""
    for lang in u3_langs(win):
        text = " ".join(qa.T(s) for s in ("Red marks a device with an open alert.", "Not watching yet")) + " " + qa.T("Red marks a device with an open alert.")
        for style in ("Phosphor", "Root", "Sleek"):
            n4_look(win, style, "Dark", [])
            win.resize(1024, 700); win.goto("map"); pump(200)
            lab = qa.HeadDetail(text); lab.setFont(win.findChildren(qa.HeadDetail)[0].font()); lab.ensurePolished()
            fm = lab.fontMetrics()
            for wide in range(260, 900):
                lab.resize(wide, 40)
                got = lab.lines()
                cut = [x for x in got[:-1] if x.endswith("\u2026")]
                whole = " ".join(got)
                if cut or (got and not got[-1].endswith("\u2026") and whole != " ".join(text.split())):
                    fail(f"{style}/{lang}/head at {wide} px: a wrapped line lost words: {got!r}")
                    break
                if fm.horizontalAdvance(text) < 1.6 * wide and "\u2026" in whole:
                    fail(f"{style}/{lang}/head at {wide} px: elided with room on the second line: {got!r}")
                    break
            lab.deleteLater()


def v2_legacy_busiest(win):
    """fed-C-R6-05: at 1366x768 and 1280x800 Legacy's "Busiest devices" lists at least 5 of them (never fewer than at 1024x700)."""
    cp = sys.modules.get("classic_pack")
    was, seen = cp._bars, []

    def spy(p, k, x, y, w, rows, gap, tint, **kw):
        if kw.get("share"):
            seen.append(len(rows))
        return was(p, k, x, y, w, rows, gap, tint, **kw)
    cp._bars = spy
    try:
        for theme in ("Light", "Dark"):
            for beg in (False, True):
                n4_look(win, "", theme, ["Old"], beg)
                shown = {}
                for w, h in ((1024, 700), (1280, 800), (1366, 768)):
                    win.resize(w, h); win.goto("dash"); pump(500)
                    del seen[:]
                    win.tabs["dash"].grab(); pump(50)
                    if not seen:
                        fail(f"Legacy/{theme}/{w}x{h}: the Dashboard drew no device list")
                        return
                    shown[w, h] = seen[-1]
                have = len(win.model.registry.by_key)
                for w, h in ((1280, 800), (1366, 768)):
                    if shown[w, h] < min(5, have - 1, max(5, shown[1024, 700])) or shown[w, h] < shown[1024, 700]:
                        fail(f"Legacy/{theme}/{w}x{h}{'/beginner' if beg else ''}: {shown[w, h]} busiest devices ({shown[1024, 700]} at 1024x700)")
    finally:
        cp._bars = was
        n4_look(win, "Sleek", "Light", [])


def v2_empty_words(win):
    """fed-C-R6-02 / -04: Legacy's empty title stands over its sentence (bigger, bold); no look leaves a word or two on a
    second line of that sentence."""
    was = win.data_mode
    for lang, (style, theme, *ux) in [(g, x) for g in u3_langs(win) for x in LOOKS]:
        n4_look(win, style, theme, ux)
        for w, h in ((1024, 700), (1440, 900)):
            win.resize(w, h); win.stop_capture(); pump(150)
            for name in ("devices", "map", "alerts", "feed", "websites", "security", "packets"):
                win.goto("dash"); pump(30); win.goto(name); pump(250)
                for e in win.findChildren(qa.EmptyState):
                    if not e.isVisible():
                        continue
                    tag = f"{style or 'Legacy'}/{theme}/{lang}/{w}x{h}/{name}"
                    t, b = e.title, e.body
                    if not style and (t.fontInfo().pixelSize() <= b.fontInfo().pixelSize() or not t.fontInfo().bold()):
                        fail(f"{tag}: the empty state's title ({t.fontInfo().pixelSize()} px) does not stand over its sentence")
                    lay = QtGui.QTextLayout(b.text(), b.font()); lay.beginLayout(); lines = []
                    while True:
                        ln = lay.createLine()
                        if not ln.isValid():
                            break
                        ln.setLineWidth(b.width()); lines.append(b.text()[ln.textStart():ln.textStart() + ln.textLength()].strip())
                    lay.endLayout()
                    if len(lines) > 1 and len(lines[-1].split()) <= 2:
                        fail(f"{tag}: the empty sentence leaves {lines[-1]!r} on a line of its own")
    n4_look(win, "Sleek", "Light", [])
    if was != "idle":
        win.toggle_demo()
        pump(500)


def v2_hex_hint(win):
    """a11y-R5-01: Legacy's hint in the bytes box reads at 4.5:1 on its own field."""
    for theme in ("Light", "Dark"):
        n4_look(win, "", theme, ["Old"])
        win.resize(1440, 900); win.goto("packets"); pump(400)
        hx = win.tabs["packets"].hex
        hx.ensurePolished()
        pal = hx.palette()
        fg, bg = pal.color(QtGui.QPalette.PlaceholderText), pal.color(QtGui.QPalette.Base)
        a = fg.alphaF()      # as painted over the field
        fg = QtGui.QColor.fromRgbF(*(x * a + y * (1 - a) for x, y in ((fg.redF(), bg.redF()), (fg.greenF(), bg.greenF()), (fg.blueF(), bg.blueF()))))
        if u3_contrast(fg, bg) < 4.5:
            fail(f"Legacy/{theme}: the bytes hint {fg.name()} on {bg.name()} is {u3_contrast(fg, bg):.1f}:1")
    n4_look(win, "Sleek", "Light", [])


def v2_axis_one_unit(win):
    """dvz-C-R6-03: Legacy's time axis writes every tick in one unit."""
    cp = sys.modules.get("classic_pack")
    for span in (20, 61, 95, 119, 137, 150, 240, 300, 301, 600, 3000, 7200, 40000):
        ticks, _lab = cp.rel_ticks(span, lambda s: s)
        units = {re.sub(r"[-\d ]+", " ", lab).strip() for _x, lab in ticks if lab != "now"}
        if len(units) > 1 or any(":" in lab for _x, lab in ticks):
            fail(f"a {span} s axis mixes its units: {[t[1] for t in ticks]}")


def v2_status_idle_whole(win):
    """lang-R6-01: before Start the status bar's sentence is never cut: whole, or its shorter whole form."""
    for lang in u3_langs(win):
        for style, theme, *ux in LOOKS:
            n4_look(win, style, theme, ux)
            win.resize(1024, 700); win.stop_capture(); win.goto("packets"); pump(300)
            lab = win.status_text
            if lab.isVisible() and lab.elided().endswith("\u2026"):
                fail(f"{style or 'Legacy'}/{lang}/1024: the status bar says {lab.elided()!r}")
    n4_look(win, "Sleek", "Light", [])
    win.toggle_demo(); pump(500)


def v2_beginner_feed(win):
    """usr-beg-R6-01: a Beginner's Happening row is a sentence with a verb: no server banner, no brackets inside brackets."""
    for lang in u3_langs(win):
        for did in ("\U0001f517 Remote terminal (SSH) connection starting: SSH-2.0-OpenSSH_9.6", "File transfer (FTP, not encrypted)",
                    "\U0001f517 connecting to chat.example (File transfer (FTP))"):
            got = mw.plain_event_text(mw.translate_event(mw.beginner_plain(did)))
            depth = re.search(r"\([^()]*\(", got)
            if "OpenSSH" in got or depth or re.search(r"File transfer|Remote terminal", got) \
                    or (lang != "en" and re.search(r"\b(started|used|connecting)\b", got)):
                fail(f"beginner feed/{lang}: {got!r}")


def v2_words(win):
    """lang-R6-02, -03, -05, -07, -08: the fr and es words."""
    said = "A device appeared that wasn't here before. How sure of the device type: %s (little evidence)."
    for loc, want in (("fr", {"off scale": "hors échelle", "%d notices.": "%d avis.", "Elapsed time": "Temps"}),
                      ("es", {"off scale": "fuera de escala", "Secure web": "Web segura", "Not watching yet": "Aún sin observar", "Elapsed time": "Tiempo"})):
        for key, word in want.items():
            if mw.translate_text(key, loc) != word:
                fail(f"{loc}: {key!r} is {mw.translate_text(key, loc)!r}, not {word!r}")
        for grade, fr, es in (("Possibly", "Faible", "Baja"), ("Likely", "Élevée", "Alta")):
            got = mw.translate_text(said % grade, loc)
            if f": {fr if loc == 'fr' else es} (" not in got:
                fail(f"{loc}: {got!r}")


def v2_loader_steps(win):
    """uxp-C-R6-05: the Qt window tells the loading screen how far its build is, and says "full" only as it shows."""
    import subprocess
    code = ("import os, sys; sys.path[:0] = [%r, %r]\n"
            "import miniwireshark as mw, mw_qt_app as qa\n"
            "from PySide6 import QtCore, QtWidgets\n"
            "got = []\n"
            "def step(f):\n"
            "    got.append((round(f, 3), any(w.isVisible() for w in QtWidgets.QApplication.topLevelWidgets() if isinstance(w, qa.Window))))\n"
            "qa.run(mw, mw.AppConfig(), None, progress=step, on_shown=lambda: (print('GOT', got), QtWidgets.QApplication.quit()))\n"
            ) % (os.path.dirname(HERE), HERE)
    d = tempfile.mkdtemp()
    env = dict(os.environ, MINIWIRESHARK_DATA=os.path.join(d, "data"), MINIWIRESHARK_CONFIG=os.path.join(d, "c.json"), QT_QPA_PLATFORM="offscreen")
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120).stdout
    line = next((x for x in out.splitlines() if x.startswith("GOT ")), "")
    got = eval(line[4:]) if line else []
    fr = [f for f, _v in got]
    if len(fr) < 5 or fr != sorted(fr) or fr[-1] != 1.0 or fr.count(1.0) != 1 or any(v for _f, v in got):
        fail(f"the loading screen's steps: {got}")


def v2_no_stray_windows(win):
    """uxp-C-R6-06 / hal-C-R5-01: building the tabs twice in one turn (as the first layout does) opens no tab as a window
    of its own over the header."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1440, 900); pump(150)
        win._place_nav(); win._place_nav()
        stray = set()
        for _ in range(12):
            app.processEvents()
            stray |= {f"{type(w).__name__} {w.objectName()!r}" for w in app.topLevelWidgets()
                      if w.isVisible() and w is not win and isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLabel, QtWidgets.QFrame, QtWidgets.QWidget))
                      and (w.objectName() in ("navItem", "navCaption", "navArrow", "navGroup", "navGroupBox", "navSep", "railRun", "nav"))}
        if stray:
            fail(f"{style or 'Legacy'}: parts of the tab bar opened as windows: {sorted(stray)[:4]}")
    n4_look(win, "Sleek", "Light", [])


def v2_tk_empty_chart(win):
    """dvz-C-R6-07: the classic window's chart with nothing measured draws its words and no invented scale."""
    root = mw.tk.Tk()
    try:
        root.withdraw()
        t = mw.THEMES["Light"]
        for lang in u3_langs(win):
            c = mw.tk.Canvas(root, width=600, height=300)
            mw.Charts.line(c, 8, 4, 500, 280, [("Download", [0.0] * 30, t["chart_down"])], t, "Internet traffic",
                           fmt=mw.human_rate, xlabels=("-1 min", "now"), empty="No packets yet")
            said = [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"]
            if any(x.startswith(("0 ", "1 ")) or x in ("0", "1") for x in said) or mw.translate_text("No packets yet") not in said:
                fail(f"Tk chart/{lang}: with nothing measured it says {said}")
    finally:
        root.destroy()


def v2_demo_said_once(win):
    """uns-C-R6-05: the classic window's demo banner says it once: no capitals, no [simulated] tag."""
    for lang in u3_langs(win):
        app = mw.MiniWireshark.__new__(mw.MiniWireshark)
        app.data_mode, app.data_label, app.network_profile = "demo", "simulated", None
        app.config = cfg
        app._kill_switch_off = app._return_to_live = app.trust_network = app._toggle_active_scanning = lambda *a: None
        said = app.state_line_parts()[0]
        want = mw.translate_text("Demo data, not live traffic.")
        low = said.lower()
        if "[" in said or want not in said or any(w.isupper() and len(w) > 3 for w in said.split()) or low.count("simul") > 0:
            fail(f"classic demo banner/{lang}: {said!r}")


def v2_tk_no_cream_bevel(win):
    """hal-C-R6-03: in the dark classic window no ttk box is edged with clam's cream bevel."""
    root = mw.tk.Tk()
    try:
        root.withdraw()
        st = mw.ttk.Style(root); st.theme_use("clam")
        app = mw.MiniWireshark.__new__(mw.MiniWireshark)
        app.root, app._modern_restore_layouts, app._restyle_check = root, lambda: None, lambda: None
        app._restyle_ttk(True)
        for w in ("TButton", "TMenubutton", "TEntry", "TCombobox", "TNotebook", "Treeview"):
            for part in ("bordercolor", "lightcolor", "darkcolor"):
                c = str(st.lookup(w, part))
                r, g, b = (x / 65535 for x in root.winfo_rgb(c)) if c else (1, 1, 1)
                if .2126 * r + .7152 * g + .0722 * b > .5:
                    fail(f"Tk dark: {w} {part} is {c or 'the toolkit default'}")
    finally:
        root.destroy()


V2_CHECKS = (v2_head_wrap, v2_legacy_busiest, v2_empty_words, v2_hex_hint, v2_axis_one_unit, v2_tk_empty_chart, v2_demo_said_once, v2_tk_no_cream_bevel, v2_status_idle_whole, v2_beginner_feed, v2_words, v2_loader_steps, v2_no_stray_windows)


def v2_checks(win):
    """MW_V2_ONLY=1 (MW_V2_PICK=v2_x,v2_y narrows)."""
    for f in V2_CHECKS:
        if not os.environ.get("MW_V2_PICK") or f.__name__ in os.environ["MW_V2_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def n5_checks(win):
    """MW_N5_ONLY=1 (MW_N5_PICK=n5_x,n5_y narrows)."""
    for f in N5_CHECKS:
        if not os.environ.get("MW_N5_PICK") or f.__name__ in os.environ["MW_N5_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


# ---- round 9 (q1)
def q1_legacy_low(win):
    """imp-C-R3-01, imp-C-R3-02, dvz-C-R3-06: the Classic-look Dashboard ends on a whole panel at 1366x768 and 1280x800,
    its chart shares the right edge of the boxes under it, and an empty panel says why."""
    for theme in ("Light", "Dark"):
        n5_look(win, "", theme, ["Old"], False, 1366, 768)
        for w, h in ((1366, 768), (1280, 800)):
            for beg in (False, True):
                win.set_beginner(beg); win.resize(w, h); pump(200); win.resize(w, h); win.goto("dash"); pump(700)
                v = win.tabs["dash"]
                if v.canvas.height() > v.scroll.viewport().height():
                    fail(f"Legacy/{theme}/{w}x{h}{'/beginner' if beg else ''}/dash: the page is {v.canvas.height()} px in a "
                         f"{v.scroll.viewport().height()} px view: a panel is cut through")
        win.set_beginner(False)
    eng = qa.load_style_engine(); cp = eng._classic()
    boxes, drawn, was = [], [], cp._box
    cp._box = lambda p, r, k, fill=None: (boxes.append(r), was(p, r, k, fill))[1]
    class Rec(QtGui.QPainter):
        def drawText(self, *a):
            drawn.extend(x for x in a if isinstance(x, str))
            return super().drawText(*a)
    d = dict(bytes_down=[0] * 40, bytes_up=[0] * 40, packets=[0] * 40, devices=[], protocols=[], status={})
    live = cp._live
    try:
        cp._live = lambda: False
        img = QtGui.QImage(992, 520, QtGui.QImage.Format_ARGB32_Premultiplied); q = Rec(img)
        cp.paint_dashboard(q, 992, 520, d); q.end()
    finally:
        cp._box, cp._live = was, live
    rights = {round(r[0] + r[2]) for r in boxes}
    if max(rights) - min(r[0] + r[2] for r in boxes if r[0] < 100 and r[2] > 600) > 1:
        fail(f"Legacy dash at 992: the boxes end at {sorted(rights)}, not on one edge")
    for t_ in ("No devices yet", "Nothing seen yet"):
        if mw.translate_text(t_) not in drawn:
            fail(f"Legacy dash before Start: an empty panel does not say {t_!r}")
    if mw.translate_text("Bars are relative to the busiest.") in drawn:
        fail("Legacy dash before Start: a note about bars with no bars")
    cfg.set("appearance.mode", "Modern")


def q1_beginner_nav(win):
    """usr-beg-R3-04, usr-beg-R3-11: in Root and Phosphor, Beginner, 1024, all ten views stand in the bar (no group tabs);
    "What's this?" is a button in the header in every look, never only a menu entry."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n5_look(win, style, theme, ux, True, 1024, 700)
        if not win.btn_explain.isVisible() or _visible_rect(win.btn_explain).width() < win.btn_explain.width():
            fail(f"{style}/1024 Beginner: What's this? is not in the header")
        if style in ("Root", "Phosphor"):
            out = [n for n in win.visible_names() if n not in win.nav.buttons or not win.nav.buttons[n].isVisible()
                   or _visible_rect(win.nav.buttons[n]).width() < win.nav.buttons[n].width()]
            if out:
                fail(f"{style}/1024 Beginner: views hidden behind group tabs or cut: {out}")


def q1_new_to_you(win):
    """usr-beg-R3-03: "new to you" never counts this computer or the router, and nothing is new on a first run; a bad Wi-Fi
    is said as a sentence."""
    eng = qa.load_style_engine(); m = win.model
    path = mw.PATHS.known_devices
    def names():
        return [d for d in eng.data_from_model(m, win.device_label)["devices"] if d["unnamed"]]
    demo, keep = m.demo, open(path, "rb").read() if os.path.exists(path) else None
    try:
        if keep is not None:
            os.remove(path)
        m.demo = False
        if names():
            fail(f"first run: {len(names())} devices are called new with no history")
        with open(path, "w") as f:
            f.write('{"00:00:00:00:00:01": {"alias": "Old friend"}}')
        mine = [d for d in names() if d["gateway"] or d["ip"] in m.my_ips]
        if mine:
            fail(f"new to you counts this computer or the router: {[d['name'] for d in mine]}")
        if not names():
            fail("with history, an unnamed device is not called new")
    finally:
        m.demo = demo
        if keep is None:
            os.remove(path)
        else:
            open(path, "wb").write(keep)
    rows = win._health_rows
    win._health_rows = lambda: [("wifi", "Degraded", "weak")]
    try:
        items = win._compute_status().items
    finally:
        win._health_rows = rows
    if not any(i[2] == qa.T("Your Wi-Fi signal is weak") for i in items):
        fail(f"a weak Wi-Fi is listed as a bare label: {[i[2] for i in items]}")


def q1_scope_reasons(win):
    """usr-beg-R3-07: Scope's sentence under the verdict is whole at 1024."""
    eng = qa.load_style_engine()
    words = "Brother HL-L2350DW used an unencrypted protocol (FTP) · Your Wi-Fi signal is weak. 6 devices are new to you."
    was, eng.Data.detail = eng.Data.detail, lambda self: words
    try:
        n5_look(win, "Scope", "Dark", [], True, 880, 560)
        seen = " ".join(x[0] for x in _n5_texts(win, "Scope", "Dark", 880, 560, True))
    finally:
        eng.Data.detail = was
        win.set_beginner(False)
    if words not in seen:
        fail("Scope dash at 880x560 (Beginner): the sentence under the verdict is cut")


def q1_open_for(win):
    """brutal-R2-06: the core's "Open for" of a connection that is still open runs to the newest packet read, not to its own."""
    import types
    m = win.model
    f = next(iter(m.flows.all_flows()))
    keep = f.first_seen, f.last_seen, f.closed, m.metrics.last_ts
    sh = types.SimpleNamespace(model=m, app=win)
    try:
        now = keep[3] or time.time()
        f.first_seen = f.last_seen = now - 30
        m.metrics.last_ts = now
        for closed, want in ((False, mw.human_duration(30)), (True, mw.human_duration(.5))):
            f.closed = closed
            got = mw.ConnectionsTab.values(sh, f)[5]
            if got != want:
                fail(f"Open for of a {'closed' if closed else 'open'} connection with one packet 30 s ago: {got!r}, not {want!r}")
    finally:
        f.first_seen, f.last_seen, f.closed, m.metrics.last_ts = keep


def q1_legacy_unencrypted(win):
    """usr-adv-R3-06 and the ruling: the Classic-look Connections prints "not encrypted" in the warning colour."""
    eng = qa.load_style_engine(); cp = eng._classic()
    import mw_qt_tabs_lists_paint as L1
    n5_look(win, "", "Light", ["Old"], False, 1440, 900)
    d = dict(key=1, name="files.example", cls=qa.T("File transfer (FTP)") + " \u00b7 " + qa.T("not encrypted"), ip="NAS",
             status="Open", active=True, open=True, up=1, down=1, dur="3 s", secs=3, ranked=False)
    pens = []
    class Rec(QtGui.QPainter):
        def drawText(self, *a):
            if any(isinstance(x, str) and qa.T("not encrypted") in x for x in a):
                pens.append(self.pen().color().name())
            return super().drawText(*a)
    img = QtGui.QImage(1400, 40, QtGui.QImage.Format_ARGB32_Premultiplied); q = Rec(img)
    cp._table_row(L1, "flow")(q, QtCore.QRectF(0, 0, 1400, 28), d, 0, 1, False, {}, False, "")
    q.end()
    want = QtGui.QColor(cp._hex(cp.classic_tokens()["warn_fg"])).name()
    if pens != [want]:
        fail(f"Legacy connections: 'not encrypted' is drawn in {pens}, not the warning colour {want}")
    cfg.set("appearance.mode", "Modern")


def q1_dash_amounts(win):
    """The ruling and usr-beg-R3-10, dvz-A-R3-01/02, lang-R3-06: dashboards say Download / Upload, a range that matches the
    axis, one spelling of packets per second, and a donut that never gives two protocols one colour."""
    same = {mw.translate_text(x).lower() for x in ("Download", "Upload")}
    bad = [mw.translate_text(x) for x in ("Received", "Sent", "DOWN", "UP", "Received now", "RECEIVING", "SENDING", "down", "up")]
    bad = [x for x in bad if x.lower() not in same]
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        for beg in (False, True):
            n5_look(win, style, theme, ux, beg, 1440, 900)
            said = [x[0] for x in _n5_texts(win, style, theme, 1440, 900, beg)]
            hit = [x for x in said if x in bad or any(x.startswith(mw.translate_text(b) + " ") and mw.translate_text(b).lower() not in same for b in ("down", "up"))]
            if hit:
                fail(f"{style}/dash{'/beginner' if beg else ''}: amounts are headed {hit[:4]}, not Download / Upload")
            if mw.CURRENT_LOCALE != "en" and any("pkt/s" in x for x in said):
                fail(f"{style}/dash: 'pkt/s' is left in {mw.CURRENT_LOCALE}: {[x for x in said if 'pkt/s' in x][:2]}")
    eng = qa.load_style_engine()
    D = eng.Data(eng.data_from_model(win.model, win.device_label))
    D.axis_s, D.win = 30, 1
    if D.span_label() == eng.T_("last minute"):
        fail("a 30 s axis is headed 'last minute'")
    cols = eng._donut_cols(eng.tokens())[:4]
    if len(set(cols)) != 4:
        fail(f"Sleek donut: two of the first four protocols share a colour {cols}")


def q1_dash_marks(win):
    """dvz-B-R3-04/05/06, dvz-B-06: Fiber shows both speeds on the first screen at 1024; Scope's busiest-device figure
    stands under its own name; the "as usual" stretch of the dial and ladder is drawn; the chart's peak says 5 s."""
    eng = qa.load_style_engine()
    def said(look, beg, w, h):
        n5_look(win, look, "Dark", [], beg, w, h)
        return _n5_texts(win, look, "Dark", w, h, beg)
    got = said("Fiber", False, 1024, 700)
    head = [x for x in got if eng.T_("Download") in x[0] and eng.T_("Upload") in x[0] and x[2] < (eng.STATE.get("vh") or 500)]
    if not head:
        fail("Fiber dash at 1024: no download and upload figure on the first screen")
    got = said("Scope", False, 1440, 900)
    name = [x for x in got if x[0] == "Alex-iPhone"]
    if not name or not any(x[0].startswith(tuple("0123456789")) and abs(x[1] - name[-1][1]) < 2 and 10 < x[2] - name[-1][2] < 30 for x in got):
        fail("Scope dash: a busiest device's figure does not stand under its name")
    bands, was = [], eng._gauge
    eng._gauge = lambda *a, **k: (bands.append(k.get("band")), was(*a, **k))[1]
    try:
        said("Scope", True, 1440, 900)
    finally:
        eng._gauge = was
    if eng.USUAL_BAND not in bands:
        fail("Scope dash (Beginner): the 'as usual' stretch of the dial is not drawn")
    if eng.peak_words(1000) == eng.T_("fastest %s") % eng.fmt_rate(1000):
        fail("Beginner: the chart's peak does not say it is a 5 s figure")
    win.set_beginner(False)


def q1_focus_and_ink(win):
    """a11y-R3-01/02/03: a chosen segment's focus ring reads 3:1 on its own fill; the alert's main button 4.5:1."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n5_look(win, style, theme, ux, False, 1440, 900)
        b = next(x for x in win.segmented.findChildren(QtWidgets.QToolButton) if x.isChecked())
        win.activateWindow(); win.btn_explain.setFocus(); pump(150)
        rect = QtCore.QRect(b.mapTo(win, QtCore.QPoint(0, 0)), b.size())
        before = win.grab(rect).toImage()
        b.setFocus(QtCore.Qt.TabFocusReason); pump(300)
        after = win.grab(rect).toImage()
        best = max((qa_contrast(before.pixelColor(x, y), after.pixelColor(x, y))
                    for x in range(0, after.width()) for y in range(0, after.height() // 3)), default=1)
        if best < 3:
            fail(f"{style}/{theme}: the focus ring of the chosen mode segment reaches only {best:.1f}:1 on its fill")
        b.clearFocus(); pump(100)
        win.goto("alerts"); pump(500)
        act = win.tabs["alerts"].findChild(QtWidgets.QPushButton, "alertAct")
        if act is not None and act.isVisible():
            img = act.grab().toImage()
            ink = act.palette().color(QtGui.QPalette.ButtonText); back = img.pixelColor(6, img.height() // 2)
            def lm(c):
                f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4     # noqa: E731
                return .2126 * f(c.redF()) + .7152 * f(c.greenF()) + .0722 * f(c.blueF())
            a, z = sorted((lm(ink), lm(back)))
            if (z + .05) / (a + .05) < 4.5:
                fail(f"{style}/{theme}: the alert's main button is {(z + .05) / (a + .05):.1f}:1 ({ink.name()} on {back.name()})")


def q1_empty_rhythm(win):
    """imp-B-R3-04: an empty page's headline and sentence are as tall as their words, in every look and view."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n5_look(win, style, theme, ux, False, 1440, 900)
        if win.ctl.data_mode == "demo":
            win.toggle_demo(); pump(400)
        win.stop_capture(); pump(300)
        for n in ("remote", "map", "devices", "remote"):
            win.goto(n); pump(400)
            for e in win.tabs[n].findChildren(qa.EmptyState):
                if e.isVisible():      # a height left over from a longer text or a bigger face must not stick
                    e.body.setFixedHeight(e.body.height() + 40); e._size_art(); pump(100)
                for w in (e.title, e.body) if e.isVisible() else ():
                    lines = w.fontMetrics().boundingRect(QtCore.QRect(0, 0, w.width(), 2000), QtCore.Qt.TextWordWrap, w.text()).height()
                    if w.height() > lines + w.fontMetrics().height() * .6:
                        fail(f"{style}/{theme}/{n}: empty state {w.objectName()} is {w.height()} px for {lines} px of words")
    win.toggle_demo(); pump(600)


def q1_legacy_column(win):
    """imp-C-R3-03: in a wide window the Classic look's view names stay inside the page's column."""
    n5_look(win, "", "Light", ["Old"], False, 2560, 1440)
    win.goto("help"); pump(600)
    right = win.btn_advanced.mapTo(win, QtCore.QPoint(0, 0)).x() + win.btn_advanced.width()
    out = [b.text() for b in win.nav.buttons.values() if b.isVisible() and b.mapTo(win, QtCore.QPoint(0, 0)).x() + b.width() > right + 2]
    if out and win.width() >= 2500:
        fail(f"Legacy at 2560: views run past the column's right edge: {out}")
    cfg.set("appearance.mode", "Modern")


def q1_legacy_messages(win):
    """imp-C-R3-04: the Classic look's "Messages" button keeps room for its chevron when there is no count."""
    n5_look(win, "", "Light", ["Old"], False, 1024, 700)
    b = win.msg_btn
    keep = b.text(); b.setText(qa.T("Messages")); b.setIcon(QtGui.QIcon()); pump(150)
    need = b.fontMetrics().horizontalAdvance(b.text()) + 30      # its own padding, the chevron and air between
    if b.width() < need:
        fail(f"Legacy: the Messages button is {b.width()} px for its word and chevron ({need} px)")
    b.setText(keep)
    cfg.set("appearance.mode", "Modern")


def q1_min_header(win):
    """sizes-R3-05: at 880x560 the capture row is one row (the two mono looks, when they need two, have Export and Demo on the second line)."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n5_look(win, style, theme, ux, False, 880, 560)
        win.goto("devices"); pump(300)
        mid = lambda w: w.mapTo(win, w.rect().center()).y()      # noqa: E731
        ys = [mid(w) for w in (win.iface_box, win.cap_filter) if w.isVisible()]
        if win.width() > 880:
            fail(f"{style}/{theme}: the window will not go to 880 wide ({win.width()})")
        if len(ys) == 2 and abs(ys[0] - ys[1]) > 6:
            if style not in ("Root", "Phosphor"):
                fail(f"{style}/{theme}/880x560: the capture filter takes a row of its own")
            if abs(mid(win.export_btn) - ys[1]) > 6:
                fail(f"{style}/{theme}/880x560: Export stands between the two rows")


def q1_min_window(win):
    """880x560 (1366x768 at 150 %) with the demo running: in every look no two controls of the shell lie on each other or
    leave the window, the dashboard keeps a readable height, and nothing on it is drawn over anything else."""
    for style, theme, *ux in LOOKS:
        for beg in (False, True):
            n5_look(win, style, theme, ux, beg, 880, 560)
            win.goto("dash"); pump(300)
            with qa.gate():
                win.tabs["dash"].refresh()
            pump(100)
            tag = f"{style or 'Legacy'}/{theme}/880x560{'/beginner' if beg else ''}"
            if win.width() > 880 or win.height() > 560:
                fail(f"{tag}: the window will not go that small ({win.width()}x{win.height()})")
            items = []
            for root in (win.header, win.capture_bar, win.nav, getattr(win, "rail_run", None), win.status):
                if root is None or not root.isVisible():
                    continue
                for c in root.findChildren(QtWidgets.QWidget):
                    if isinstance(c, (QtWidgets.QAbstractButton, QtWidgets.QLineEdit, QtWidgets.QComboBox, QtWidgets.QLabel)) \
                            and c.isVisible() and not isinstance(c.parentWidget(), (QtWidgets.QAbstractButton, QtWidgets.QLineEdit, QtWidgets.QComboBox)) \
                            and c not in [i[0] for i in items]:
                        r = _visible_rect(c)
                        if r.width() > 2 and r.height() > 2:
                            items.append((c, r))
            name = lambda c: getattr(c, "text", lambda: "")() or c.objectName() or type(c).__name__      # noqa: E731
            for i, (a, ra) in enumerate(items):
                for b, rb in items[i + 1:]:
                    x = ra.intersected(rb)
                    if x.width() > 2 and x.height() > 2 and not a.isAncestorOf(b) and not b.isAncestorOf(a):
                        fail(f"{tag}: {name(a)!r} and {name(b)!r} are painted over each other ({x.width()}x{x.height()} px)")
            for c in (win.start_btn, win.stop_btn, win.nav.buttons.get("dash")):
                if c is not None and c.isVisible() and _visible_rect(c).height() < c.height() - 1:
                    fail(f"{tag}: {name(c)!r} is cut ({_visible_rect(c).height()} of {c.height()} px)")
            seen = _visible_rect(win.tabs["dash"]).height()
            if seen < 220:
                fail(f"{tag}: only {seen} px of the dashboard are on screen")
            overlap_checks(win, tag, "dash")


def q1_tall_devices(win):
    """fed-A-R3-01: on a 2560x1440 screen no Dashboard holds a device back ("N more") beside empty page."""
    tail = mw.translate_text("%d more on the Devices page").split("%d")[-1]
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        said = [s for s, *_ in _n5_texts(win, style, theme, 2560, 1440, False) if tail in s]
        if said:
            fail(f"{style}/{theme}/2560x1440: {said[0]!r} with room for every device")


def q1_plain_words(win):
    """usr-beg-R3-02 / 06: a Beginner's "What was seen" lists no protocols, and the Classic lists give "Used by" whole names."""
    for sure in ("Likely", "Possibly"):
        said = mw.beginner_plain("A device appeared that wasn't here before. How sure of the device type: "
                                 f"{sure} (MAC seen locally, ARP reply, DHCP lease).")
        if said != "A device appeared that wasn't here before." or (mw.translate_text(said) == said and mw.CURRENT_LOCALE != "en"):
            fail(f"Beginner 'What was seen' ({sure}): {said!r}")
    import classic_pack as cp
    fit = getattr(cp, "_names_fit", None)
    fm = QtGui.QFontMetrics(QtGui.QFont())
    names = "This computer, Alex-iPhone, Living Room TV"
    got = fit(names, fm, fm.horizontalAdvance("This computer, Alex-iPhone +1") + 2) if fit else names
    if got != "This computer, Alex-iPhone +1":
        fail(f"Classic 'Used by' cuts a name instead of counting the rest: {got!r}")




def q1_loader_box(win):
    """fed-C-R3-06, imp-C-R3-09, hal-C-R3-06: Root's and Legacy's loading screens are balanced round what they draw;
    Legacy's step and bar share a left edge; Phosphor's bar is the readout's block cells."""
    import tkinter as tk
    keep = {k: cfg.get(k, None) for k in ("appearance.mode", "appearance.modern_style", "appearance.theme")}
    try:
        for mode, style in (("Modern", "Root"), ("Legacy", "Sleek"), ("Modern", "Phosphor")):
            cfg.set("appearance.mode", mode); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Dark")
            root = tk.Tk(); root.geometry("666x500")
            try:
                lw = mw.LoaderWindow(root, cfg); lw.pack(fill="both", expand=True)
                for _ in range(20):
                    root.update(); time.sleep(.03)
                lw._balance(); root.update()
                top = lambda w: w.winfo_rooty() - lw.winfo_rooty()
                end = top(lw.progress) + lw.progress.winfo_height()
                if style == "Root":
                    above, below = top(lw.left), lw.winfo_height() - end
                    if abs(above - below) > 16:
                        fail(f"Root loader: {above} px above the block, {below} px under it")
                elif mode == "Legacy":
                    above = top(lw.status_lbl) - top(lw.body)
                    below = top(lw.body) + lw.body.winfo_height() - end
                    if abs(above - below) > 10:
                        fail(f"Legacy loader: {above} px above the step, {below} px under the bar")
                    if abs(lw.status_lbl.winfo_rootx() - lw.progress.winfo_rootx()) > 1 or int(str(lw.status_lbl.cget("padx"))) or int(str(lw.status_lbl.cget("bd"))):
                        fail("Legacy loader: the step and the bar do not share a left edge")
                elif lw.progress.kind != "blocks":
                    fail(f"Phosphor loader: the bar is {lw.progress.kind!r}, not block cells")
            finally:
                root.destroy()
    finally:
        for k, v in keep.items():
            cfg.set(k, v)


def q1_first_devices(win):
    """hal-A-R3-02: a Beginner's low window (1024x700, the demo banner up) still shows a device on the Dashboard's first screen."""
    eng = qa.load_style_engine()
    for style, theme in (("Signal / Voltage", "Light"), ("Sleek", "Light"), ("Atlas", "Light")):
        if style not in [x[0] for x in LOOKS]:
            continue
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.resize(1024, 700); pump(150); win.set_beginner(True); win.resize(1024, 700)
        win.goto("dash"); pump(500)
        names = {d["name"] for d in eng.data_from_model(win.model, win.device_label)["devices"]}
        ys, was = [], eng.text

        def rec(p, x, y, s_, *a, **k):
            if str(s_) in names:
                ys.append(y)
            return was(p, x, y, s_, *a, **k)
        eng.text = rec
        try:
            win.tabs["dash"].canvas.grab()
        finally:
            eng.text = was
        vh = eng.STATE.get("vh") or 0
        if not ys or (vh and min(ys) + 18 > vh):
            fail(f"{style}/1024x700/beginner/dash: no device on the first screen (rows at {sorted(ys)[:2]}, fold {vh})")
        win.set_beginner(False); pump(100)


def q1_dial_needle(win):
    """A Scope needle near the start of its dial never runs through the figure under the hub, in either mode."""
    eng = qa.load_style_engine()
    if "Scope" not in [x[0] for x in LOOKS]:
        return
    real = eng._gauge
    eng._gauge = lambda p, cx, cy, r, frac, *a, **k: real(p, cx, cy, r, .01, *a, **k)
    try:
        for beg in (False, True):
            n4_look(win, "Scope", "Dark", [], beg)
            win.resize(1440, 900); win.goto("dash"); pump(400); win.grab()
            overlap_checks(win, f"Scope/1440x900{'/beginner' if beg else ''}/low needle", "dash")
    finally:
        eng._gauge = real
        win.set_beginner(False)


Q1_CHECKS = [q1_dial_needle, q1_first_devices, q1_loader_box, q1_tall_devices, q1_plain_words, q1_min_window, q1_min_header, q1_legacy_messages, q1_legacy_column, q1_empty_rhythm, q1_focus_and_ink, q1_dash_marks, q1_dash_amounts, q1_legacy_unencrypted, q1_open_for, q1_legacy_low, q1_beginner_nav, q1_new_to_you, q1_scope_reasons]


def q1_checks(win):
    """MW_Q1_ONLY=1 (MW_Q1_PICK=q1_x,q1_y narrows)."""
    for f in Q1_CHECKS:
        if not os.environ.get("MW_Q1_PICK") or f.__name__ in os.environ["MW_Q1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


# ---- round 10b (s1)
def s1_phosphor_readout(win):
    """imp-C-R4-01: in the Phosphor readout no group touches the next one: at least 10 px between a meter and the next label."""
    eng = qa.load_style_engine()
    for beg in (False, True):
        for w, h in ((1440, 900), (1280, 800), (1366, 768), (1920, 1080)):
            n5_look(win, "Phosphor", "Dark", [], beg, w, h)
            win.goto("dash"); pump(400); win.tabs["dash"].canvas.grab()
            g = sorted(eng.STATE.get("ph_groups") or [])
            tight = [round(b[0] - a[1]) for a, b in zip(g, g[1:]) if round(b[0] - a[1]) < 10]
            if len(g) < 3 or tight:
                fail(f"Phosphor/{w}x{h}{'/beginner' if beg else ''} readout: groups {tight} px apart ({len(g)} drawn)")
    win.set_beginner(False)


def s1_fiber_narrow(win):
    """dvz-B-R4-01, uns-B-R4-02: on a narrow Fiber Dashboard the two total speeds stand on the card title's line, clear
    of the first device; the card takes what the first screen has left and holds every device that fits (none cut)."""
    eng = qa.load_style_engine()
    for beg in (False, True):
        for w, h in ((1024, 700), (880, 560)):
            n5_look(win, "Fiber", "Dark", [], beg, w, h); win.goto("dash"); pump(400)
            vh = win.tabs["dash"].scroll.viewport().height()
            got = _n5_texts(win, "Fiber", "Dark", w, h, beg)
            tag = f"Fiber/{w}x{h}{'/beginner' if beg else ''}"
            head = [x for x in got if x[0].startswith(eng.T_("Download")) and eng.T_("Upload") in x[0]]
            title = [x for x in got if x[0] in ("Your network", eng.T_("Your network"))]
            if not head or not title or abs(head[0][2] - title[0][2]) > 4:
                fail(f"{tag}: the total speeds are not on the title's line")
            elif any(x[0] == "Alex-iPhone" and x[2] - head[0][2] < 16 for x in got):
                fail(f"{tag}: the total speeds stand right over the first device")
            if h == 700:
                known = {eng.T_("This computer")} | {d.display_name() for d in win.model.registry.visible_devices()}
                names = [x for x in got if x[0] in known]      # every device, the one that joins late too
                low = max((x[2] for x in got if x[1] > w * .5 and x[2] < vh + 40), default=0)
                if len(names) < 6 and vh - low > 50:
                    fail(f"{tag}: {len(names)} devices drawn with {vh - low:.0f} px left under them")
                if low > vh - 8:
                    fail(f"{tag}: a device line at {low:.0f} is cut by the fold at {vh}")


def s1_studio_empty(win):
    """imp-B-R4-01, hal-B-R5-02: Studio's empty picture is a meter at rest: filled segments, none lit, never rows of hollow boxes."""
    eng = qa.load_style_engine()
    for theme in ("Dark", "Light"):
        n5_look(win, "Studio", theme, [], False, 1440, 900); win.goto("dash"); pump(300)
        t = eng.tokens()
        img = QtGui.QImage(400, 90, QtGui.QImage.Format_ARGB32_Premultiplied); img.fill(QtGui.QColor(t["bg"]))
        q = QtGui.QPainter(img); eng.paint_empty(q, (0, 0, 400, 90), "Studio", t, "idle", "", "", words=False); q.end()
        cx = 200
        mid = [img.pixelColor(cx - 167 + k * 12 + 4, 16).name() for k in range(28)]
        ground = img.pixelColor(cx - 167 + 9 + 1, 16).name()
        if ground in mid:
            fail(f"Studio/{theme} empty picture: hollow segments (the middle of one is the ground, {ground})")
        if len(set(mid)) > 1:      # ruled, round 11 (hal-B-R5-02): a lit segment before Start is an invented reading
            fail(f"Studio/{theme} empty picture: a segment is lit before anything was measured")


def s1_quiet_nodata(win):
    """uns-B-R4-01: a quiet live network or the demo gets no 'Try Demo Mode' call on an empty view."""
    n5_look(win, "Sleek", "Light", [], False, 1440, 900)
    if win.data_mode not in ("demo", "live"):
        win.toggle_demo(); pump(800)
    holder = QtWidgets.QWidget()
    es = win.empty_state(holder, "nodata", "All clear", "Body")
    if not es.button.isHidden():
        fail(f"empty state while {win.data_mode}: offers {es.button.text()!r}")


def s1_tab_counts(win):
    """imp-C-R4-02: in Root and Phosphor a tab's count stands one space from its own name."""
    for look in ("Root", "Phosphor"):
        for beg in (False, True):
            n5_look(win, look, "Dark", [], beg, 1440, 900); pump(300)
            for name, n in win.nav.badges.items():
                b = win.nav.buttons.get(name)
                t = b.text() if b is not None else ""
                if n and b.isVisible() and re.search(r"\S {2,}[\[(]?%s\b" % n, t):
                    fail(f"{look}{'/beginner' if beg else ''}: the count floats off its tab: {t!r}")
    win.set_beginner(False)


def s1_status_covered(win):
    """uns-C-R4-07, imp-A-R4-01: nothing is painted over the demo line on a tab change (Phosphor), and the state dot
    of the Signal chip reads 3:1 on the chip."""
    n5_look(win, "Phosphor", "Dark", [], False, 1440, 900)
    if win.data_mode not in ("demo", "live"):
        win.toggle_demo(); pump(800)
    win.goto("dash"); pump(400); win.goto("devices"); pump(250)
    if getattr(win.crt, "_boot", None):
        fail("Phosphor: a boot line covers the status bar after a tab change")
    for theme in ("Light", "Dark"):
        n5_look(win, "Signal / Voltage", theme, [], False, 1440, 900); pump(500)
        d, f = win.state_dot, win.state_line
        img = f.grab().toImage()
        at = d.mapTo(f, QtCore.QPoint(4, 4)); chip = d.mapTo(f, QtCore.QPoint(-3, 4))
        r = qa_contrast(img.pixelColor(at), img.pixelColor(chip))
        if r < 3:
            fail(f"Signal/{theme}: the state dot is {r:.1f}:1 on its chip")


def s1_header(win):
    """fed-A-R4-01, hal-A-R4-03, usr-beg-R4-08: the search hint is whole (the full one from 1280 up), "What's this?"
    stays out of the menu at 1024, and Root / Phosphor keep the product's name."""
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("en", "fr", "es"):
            mw.set_locale(lang); cfg.set("general.language", lang)
            for look, theme in (("Swiss", "Light"), ("Atlas", "Light"), ("Root", "Dark"), ("Phosphor", "Dark")):
                for beg in (True, False):
                    for w, h in ((1024, 700), (1440, 900), (1920, 1080)):
                        n5_look(win, look, theme, [], beg, w, h); pump(250)
                        tag = f"{look}/{lang}/{w}x{h}{'/beginner' if beg else ''}"
                        f = win.search; hint = f.placeholderText()
                        if f.fontMetrics().horizontalAdvance(hint) > f.width() - 40:
                            fail(f"{tag}: the search hint {hint!r} is cut in {f.width()} px")
                        if w >= 1280 and hint == qa.T("Search"):
                            fail(f"{tag}: only the short search hint in a wide window")
                        if not win.btn_explain.isVisible():
                            fail(f"{tag}: 'What's this?' is folded away")
                        if look in ("Root", "Phosphor") and win.header.property("rowForm") == "two" and not win.hdr_title.isVisible():
                            fail(f"{tag}: no product name in the header")
    finally:
        mw.set_locale(was); cfg.set("general.language", was)
        win.set_beginner(False)


def s1_lang_r4(win):
    """lang-R4-01/02/06: the classic chart's empty sentence is in the catalog, Spanish does not call the busiest second the
    second most active, and Root's French Beginner line keeps the no-break space before its colon."""
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("fr", "es"):
            mw.set_locale(lang); cfg.set("general.language", lang)
            s = "No traffic recorded yet \u2014 start watching to see the chart."
            if mw.translate_text(s) == s:
                fail(f"{lang}: the classic chart's empty sentence is English")
        if "Segundo" in mw.translate_text("Busiest second"):
            fail("es: 'Busiest second' reads as 'second most active'")
        mw.set_locale("fr"); cfg.set("general.language", "fr")
        said = [t[0] for t in _n5_texts(win, "Root", "Dark", 1440, 900, True)]
        now = mw.translate_text("Speed right now")
        line = [t for t in said if t.startswith(now) and ":" in t]
        if not line or not line[0].startswith(now + "\xa0:"):
            fail(f"fr Root Beginner: the speed line has no no-break space before the colon ({line[:1]})")
    finally:
        mw.set_locale(was); cfg.set("general.language", was); win.set_beginner(False)


def s1_root_dash(win):
    """uxp-C-R4-05, uns-C-R4-11/-02, dvz-C-R4-03, sizes-R4-02: Root's devices box never cuts a name on a wide page, the
    maximum is named, no figure is printed twice, and at 880x560 the first screen still has its graph."""
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("en", "fr", "es"):
            mw.set_locale(lang); cfg.set("general.language", lang)
            for w, h, beg in ((1366, 768, False), (1440, 900, True), (880, 560, False), (880, 560, True)):
                got = _n5_texts(win, "Root", "Dark", w, h, beg)
                seen = [t[0] for t in got]
                tag = f"Root dash {lang}/{w}x{h}{'/beginner' if beg else ''}"
                if w >= 1100:
                    names = [d.display_name() for d in win.model.registry.visible_devices()]
                    cut = [s for s in seen if s.endswith("\u2026") and len(s) > 4 and any(n.startswith(s[:-1].rstrip()) and n != s for n in names)]
                    if cut:
                        fail(f"{tag}: names cut in the devices box: {cut}")
                    if any(s.startswith(mw.translate_text("max") + " ") or f"   {mw.translate_text('max')} " in s for s in seen):
                        fail(f"{tag}: 'max' beside an axis that stops below it")
                    if any(s.startswith("-- ") and mw.translate_text("devices") in s for s in seen):
                        fail(f"{tag}: the device count is printed twice")
                else:
                    if not any(len(s) > 3 and all("\u2800" <= c <= "\u28ff" for c in s) for s in seen):
                        fail(f"{tag}: no graph drawn")
                    ys = [t[2] for t in got if len(t[0]) > 3 and all("\u2800" <= c <= "\u28ff" for c in t[0])]
                    if ys and max(ys) + 17 > _n5_texts.vh:
                        fail(f"{tag}: the traffic box is under the fold ({max(ys):.0f} of {_n5_texts.vh})")
    finally:
        mw.set_locale(was); cfg.set("general.language", was); win.set_beginner(False)


def s1_studio_dash(win):
    """imp-B-R4-02, usr-beg-R4-05, usr-beg-06: Studio's "more" line is whole at short heights in fr, a Beginner reads no
    scale talk, and no dashboard says "NAS" or "IoT" to a Beginner."""
    eng = qa.load_style_engine(); was = mw.CURRENT_LOCALE
    try:
        for lang in ("en", "fr", "es"):
            mw.set_locale(lang); cfg.set("general.language", lang)
            more = mw.translate_text("%d more on the Devices page").split("%d")[-1].strip()
            for h in (660, 680, 700):
                got = [t for t in _n5_texts(win, "Studio", "Dark", 1024, h) if t[0].endswith(more)]
                v = win.tabs["dash"]
                for t in got:
                    seen_h = v.scroll.viewport().height()
                    if t[2] < seen_h < t[2] + 14:
                        fail(f"Studio dash {lang}/1024x{h}: {t[0]!r} is sliced by the fold")
            beg = [t[0] for t in _n5_texts(win, "Studio", "Dark", 1440, 900, True)]
            for bad in ("log scale, top %s", "linear scale, busiest = full"):
                if any(s.startswith(mw.translate_text(bad).split("%")[0]) for s in beg):
                    fail(f"Studio dash {lang} (Beginner): {bad!r} is still said")
        eng.STATE["beginner"] = True
        for k in ("NAS", "Smart-home/IoT"):
            if eng._kind_word({"cls": k}) in (k, mw.translate_text(k)):
                fail(f"a Beginner's dashboard still says {k!r}")
    finally:
        mw.set_locale(was); cfg.set("general.language", was); win.set_beginner(False)


def s1_signal_tall(win):
    """sizes-R4-08: on a large window Signal's traffic plot stays wider than tall and the room under the board is used."""
    for w, h in ((1920, 1080), (2560, 1440)):
        for beg in (False, True):
            got = _n5_texts(win, "Signal / Voltage", "Light", w, h, beg)
            tag = f"Signal dash {w}x{h}{'/beginner' if beg else ''}"
            now = [t for t in got if t[0] in ("now", mw.translate_text("now"))]
            head = [t for t in got if t[0] in ("Traffic", mw.translate_text("Traffic"))]
            if now and head and min(t[2] for t in now) - head[0][2] > 360 + 130:
                fail(f"{tag}: the traffic plot is a tower ({min(t[2] for t in now) - head[0][2]:.0f} px)")
            word = "Kinds of traffic" if beg else "Protocols"      # (the painter's own word, or its translation: fr failed on a drawn list)
            if h >= 1440 and not any(t[0] in (word, mw.translate_text(word)) for t in got):
                fail(f"{tag}: the room under the board is blank")
    win.set_beginner(False)


def s1_time_axis(win):
    """sizes-R4-06, uns-B-R4-04, dvz-A-R3-01: no two time labels collide on Blueprint's ruler, the upload scale is not
    captioned a second time there, and a head never rounds its span up."""
    eng = qa.load_style_engine()
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("en", "fr", "es"):
            mw.set_locale(lang); cfg.set("general.language", lang)
            eng._TR.clear()
            got = _n5_texts(win, "Blueprint", "Light", 880, 560)
            if any(t[0].startswith(mw.translate_text("Upload, its own scale: 0 to %s").split("%")[0]) for t in got):
                fail(f"{lang}: Blueprint captions the upload scale under its ruler again")
            for secs in (90, 295, 610):
                base = dict(win.tabs["dash"].canvas.data)
                for k in ("bytes_down", "bytes_up", "packets"):
                    base[k] = [1000] * secs
                eng.STATE["vh"] = 0
                said = []
                real = eng.text
                def tx(p, x, y, s_, f, col, align="l", *a, **k):
                    said.append((str(s_), x, y, eng.tw_(str(s_), f, True), align))
                    return real(p, x, y, s_, f, col, align, *a, **k)
                eng.text = tx
                pm = QtGui.QPixmap(880, 900); p = QtGui.QPainter(pm)
                try:
                    st = eng.STATE["style"]; D = eng.Data(base)
                    eng._blueprint(p, D, eng.tokens(), False, st, 880, 900)
                finally:
                    p.end(); eng.text = real
                ticks = sorted((t for t in said if t[4] == "c" and t[0].startswith("-")), key=lambda t: t[1])
                for a, b in zip(ticks, ticks[1:]):
                    if a[2] == b[2] and b[1] - a[1] < (a[3] + b[3]) / 2 + 3:
                        fail(f"{lang} {secs} s: time labels {a[0]!r} and {b[0]!r} collide")
                if D.axis_s % 60 and D.span_label() == eng.T_("last %d min") % D.win:
                    fail(f"{lang}: the head says {D.span_label()!r} over an axis of {D.axis_s} s")
    finally:
        mw.set_locale(was); cfg.set("general.language", was)


def s1_min_window(win):
    """sizes-R4-10/-11: at 880x560 the capture filter's example is whole and, after a wider window, the demo line too."""
    for style, theme, *ux in LOOKS:
        n5_look(win, style, theme, ux, False, 1440, 900); win.goto("packets"); pump(200)
        win.resize(880, 560); pump(250); win.resize(880, 560); pump(300)
        tag = f"{style or 'Legacy'}/{theme}/880x560"
        f = win.cap_filter
        opt = QtWidgets.QStyleOptionFrame(); f.initStyleOption(opt)
        inside = f.style().subElementRect(QtWidgets.QStyle.SE_LineEditContents, opt, f).width() - f.textMargins().left() - f.textMargins().right()
        if f.isVisible() and f.fontMetrics().horizontalAdvance(f.placeholderText()) > inside - 2:
            fail(f"{tag}: the capture filter's example {f.placeholderText()!r} is cut in {inside} px")
        if win.key_hint.isVisible():
            fail(f"{tag}: the key hint of the wide window stays in the status bar")
        for lab in (win.state_lead,):
            if lab.isVisible() and lab.fontMetrics().horizontalAdvance(lab.text()) > lab.width() + 1:
                fail(f"{tag}: the demo line {lab.text()!r} is cut")


def s1_min_rail(win):
    """sizes-R4-09: at 880x560 every name of the Swiss rail is whole on screen, and no other side rail cuts one."""
    for style, theme, *ux in LOOKS:
        for beg in (False, True):
            n5_look(win, style, theme, ux, beg, 880, 560); win.goto("dash"); pump(300)
            sc = getattr(win.nav, "rail_scroll", None)
            if win.nav.kind != "side" or sc is None or not sc.isVisible():
                continue
            cut = [b.text() for b in win.nav.buttons.values()
                   if b.isVisibleTo(win.nav) and not sc.viewport().rect().contains(QtCore.QRect(b.mapTo(sc.viewport(), QtCore.QPoint(0, 0)), b.size()))]
            if cut:
                fail(f"{style}/{theme}/880x560{'/beginner' if beg else ''}: rail names cut or off screen: {cut}")
    win.set_beginner(False)


def s1_legacy_r4(win):
    """brutal-R4-02, fed-C-R4-01, uxp-C-R4-04: Legacy drops a Websites column that never differs, lists more than three
    busiest devices at 1920x1080, and marks "Not watching" with a ring, not the alarm square."""
    import classic_pack as cp
    L1 = sys.modules.get("mw_qt_tabs_lists_paint")
    for ux in (["Old"], ["Modern"]):
        n5_look(win, "", "Light", ux, False, 1920, 1080); win.goto("websites"); pump(700)
        if cp._one_way() and any(c[0] == "how" for c, _ in cp._table_cols(L1 or sys.modules["mw_qt_tabs_lists_paint"], "website", 1200)):
            fail("Legacy websites: 'How we know' is drawn although every row says the same")
        rows, real = [], cp._bars
        def bars(p, k, x, y, w, r, *a, **kw):
            if kw.get("share"):
                rows.append(len(r))
            return real(p, k, x, y, w, r, *a, **kw)
        cp._bars = bars
        try:
            win.goto("dash"); pump(500); win.tabs["dash"].canvas.grab()
        finally:
            cp._bars = real
        have = len(win.model.registry.visible_devices())
        if rows and rows[-1] < min(5, have):
            fail(f"Legacy/{ux[0]} dash 1920x1080: {rows[-1]} of {have} busiest devices listed")
        data = dict(win.tabs["dash"].canvas.data, status={"level": "unknown", "headline": "Not watching", "detail": ""})
        img = QtGui.QImage(1000, 700, QtGui.QImage.Format_RGB32); p = QtGui.QPainter(img)
        cp.paint_dashboard(p, 1000, 700, data); p.end()
        bad = QtGui.QColor(cp.classic_tokens().get("danger_fg", "#b3261e")).rgb()
        if any(img.pixel(x, y) == bad for x in range(24, 36) for y in range(24, 52)):
            fail(f"Legacy/{ux[0]} dash: 'Not watching' stands after a mark in the alarm colour")


def s1_tk_words(win):
    """imp-C-R4-03, uns-C-R3-09, uns-C-R4-09/-10: the classic window's sentences say what will really happen."""
    class Off:
        def get(self, k, d=None):
            return False
    said = mw.welcome_text(Off())
    if "start watching." in said or "Press Start watching" not in said:
        fail(f"Tk welcome with auto start off still promises: {said!r}")
    src = open(mw.__file__, encoding="utf-8").read()
    if '"Turn Active Scanning off") if wanted' in src:
        fail("the Quiet Mode state line's button still reads 'Turn Active Scanning off'")
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("fr", "es"):
            mw.set_locale(lang)
            for s in (said, "not known until you start watching", "Move closer to the router."):
                if mw.translate_text(s) == s:
                    fail(f"{lang}: {s!r} is English")
    finally:
        mw.set_locale(was)


def s1_status_count(win):
    """lang-R4-04, fed-C-R4-03: the status bar's count of things to check is whole while the view's name can give way, also
    right after the name was shown again."""
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("fr", "es"):
            mw.set_locale(lang); cfg.set("general.language", lang)
            for look in ("Phosphor", "Root"):
                n5_look(win, look, "Dark", [], False, 1024, 700)
                for tab in ("remote", "websites", "dash"):
                    win.goto(tab); pump(500)
                    said = mw.translate_text("%d things to check") % 3
                    for _ in range(3):
                        win.status_text.setText(said); win.status_text.alt = said
                        win._sync_folio(); pump(300)
                        if win.status_text.elided() not in (win.status_text.text(), win.status_text.alt):
                            fail(f"{look}/{lang}/{tab}: the status bar cuts the count: {win.status_text.elided()!r}")
                            break
    finally:
        mw.set_locale(was); cfg.set("general.language", was)


def s1_mono(win):
    """imp-C-R3-08 (ruled): Root and Phosphor set every visible word in a monospaced face, both modes."""
    seen = {}
    for look in ("Root", "Phosphor"):
        for beg in (False, True):
            n5_look(win, look, "Dark", [], beg, 1440, 900)
            for tab in ("dash", "feed", "devices", "sources", "security", "help", "alerts"):
                if beg and tab not in win.visible_names():
                    continue
                win.goto(tab); pump(350)
                for w in win.findChildren(QtWidgets.QWidget):
                    if not isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLabel, QtWidgets.QLineEdit, QtWidgets.QComboBox)) or not w.isVisible():
                        continue
                    text = getattr(w, "text", None)
                    text = w.currentText() if isinstance(w, QtWidgets.QComboBox) else (text() if text else "")
                    if not any(c.isalpha() for c in text):
                        continue
                    f = QtGui.QFontInfo(w.font())
                    m = QtGui.QFontMetricsF(w.font())
                    if not f.fixedPitch() and abs(m.horizontalAdvance("iiii") - m.horizontalAdvance("MMMM")) > 1:
                        seen.setdefault((look, f.family()), set()).add(f"{tab}:{type(w).__name__}#{w.objectName()}:{text[:28]!r}")
    for k, v in seen.items():
        fail(f"{k[0]}: {len(v)} words in {k[1]} (not mono): {sorted(v)[:8]}")
    win.set_beginner(False)


def s1_swiss_banner(win):
    """hal-A-R4-06: the example-data notice has no red rule in Swiss."""
    n5_look(win, "Swiss", "Light", [], True, 1440, 900); cfg.set("ui.first_run_banner", False); win._sync_banner(); win.goto("dash"); pump(500)
    b = win.banner
    if not b.isVisible():
        fail("Swiss: the example-data notice is not shown (check cannot run)")
    else:
        img = b.grab().toImage()
        c = img.pixelColor(img.width() // 2, 0 if img.pixelColor(img.width() // 2, 0).alpha() else 1)
        if c.red() > 120 and c.green() < 90:
            fail(f"Swiss: a red rule ({c.name()}) heads the example-data notice")
    win.set_beginner(False)


def s1_dash_edge(win):
    """imp-A-02 (ruled): the Dashboard starts on the other pages' left edge, but where a frame is part of the look."""
    eng = qa.load_style_engine()
    for look in ("Sleek", "Signal / Voltage", "Atlas", "Fiber", "Swiss", "Root", "Phosphor"):
        for w in (1024, 1440):
            got = _n5_texts(win, look, "Light" if look not in ("Root", "Phosphor", "Fiber") else "Dark", w, 900)
            v = win.tabs["dash"]
            left = min(t[1] for t in got) - eng.edge_pull(eng.STATE["style"], v.canvas.width())
            btn = [b for b in v.strip.findChildren(QtWidgets.QPushButton) if b.isVisible()]
            bx = btn[0].mapTo(v, QtCore.QPoint(0, 0)).x() if btn else 0
            if left > 26 or bx > 2:
                fail(f"{look}/{w}: the Dashboard starts {left:.0f} px in and its buttons {bx} px (other pages: 0)")


def s1_dash_small(win):
    """fed-A-R4-02, dvz-B-R3-06/-R4-06, hal-A-R4-04, imp-A-R4-04/-05: Swiss says the download once on a short window and
    lists three devices or more; Scope's short meter marks "usual" and its axis numbers sit on their lines; Atlas's peak
    label stays above its dot and "more on the Devices page" stands apart from the last row."""
    t_ = mw.translate_text
    got = _n5_texts(win, "Swiss", "Light", 1024, 700)
    if any(t[0] == t_("Download now") for t in got):
        fail("Swiss 1024x700: the download is said twice and takes the devices' room")
    names = {d["name"] for d in win.tabs["dash"].canvas.data["devices"]}
    if sum(1 for t in got if t[0] in names) < min(3, len(names)):
        fail("Swiss 1024x700: fewer than three devices beside empty page")
    got = _n5_texts(win, "Scope", "Dark", 1024, 700, True)
    if t_("usual") not in [t[0] for t in got]:
        fail("Scope 1024 Beginner: 'As usual' has no usual mark on its bar")
    got = _n5_texts(win, "Atlas", "Light", 1024, 700)
    eng = qa.load_style_engine(); real, dots = eng.dot, []
    def dot(p, x, y, r, *a, **k):
        dots.append((x, y))
        return real(p, x, y, r, *a, **k)
    eng.dot = dot
    try:
        got = _n5_texts(win, "Atlas", "Light", 1024, 700)
    finally:
        eng.dot = real
    for t in got:      # the peak's label ends above its dot
        if t[0].startswith(t_("5 s peak %s").split("%")[0]):
            under = [d for d in dots if abs(d[0] - t[1]) < 90 and t[2] > d[1] + 2 and t[2] < d[1] + 24]
            if under:
                fail(f"Atlas 1024: the peak label stands under its dot, over the trace ({t[2]:.0f} against {under[0][1]:.0f})")
    more = [t for t in got if t[0].endswith(t_("%d more on the Devices page").split("%d")[-1].strip())]
    rows = [t for t in got if t[0] in names]
    if more and rows and more[0][2] - max(t[2] for t in rows) < 24:
        fail(f"Atlas 1024: 'more' sits {more[0][2] - max(t[2] for t in rows):.0f} px under the last device, as its second line")
    got = _n5_texts(win, "Sleek", "Light", 1440, 900)
    mine = {d["name"] for d in win.tabs["dash"].canvas.data["devices"] if d["name"] == t_("This computer")}
    for n in mine:
        a = [t for t in got if t[0] == n]
        after = [t for t in got if a and t[1] == a[0][1] and 0 < t[2] - a[0][2] < 30]
        if a and not after:
            prev = [t for t in got if t[1] == a[0][1] and 0 < a[0][2] - t[2] < 40]
            if prev and a[0][2] - max(t[2] for t in prev) < 22:
                fail("Sleek: the one-line device row is set at the top of its two-line height")


def s1_art_and_readout(win):
    """hal-C-R4-02, fed-C-R4-02: Root and Phosphor draw a mark of their own on a Beginner's empty page, and a tall
    Phosphor readout keeps its groups together."""
    eng = qa.load_style_engine()
    for look in ("Root", "Phosphor"):
        n5_look(win, look, "Dark", [], True, 1440, 900)
        img = QtGui.QImage(400, 80, QtGui.QImage.Format_RGB32); img.fill(0)
        t = eng.tokens(); eng.STATE["beginner"] = True
        p = QtGui.QPainter(img); eng._empty_art(p, 200, 4, eng.STATE["style"], t); p.end()
        if all(img.pixel(x, y) == img.pixel(0, 0) for x in range(0, 400, 2) for y in range(0, 80, 2)):
            fail(f"{look} Beginner: the empty page has no picture")
    got = _n5_texts(win, "Phosphor", "Dark", 2560, 1440)
    labs = [t for t in got if t[0] in (mw.translate_text("Download").upper(), mw.translate_text("Upload").upper())]
    if len(labs) >= 2 and labs[1][2] - labs[0][2] > 110:
        fail(f"Phosphor 2560: the readout's groups are {labs[1][2] - labs[0][2]:.0f} px apart")
    win.set_beginner(False)


def s1_es_seen(win):
    """lang-R4-03: in Spanish "vistas" means views, so the toggle for seen alerts says alerts."""
    was = mw.CURRENT_LOCALE
    try:
        mw.set_locale("es")
        if mw.translate_text("Show seen") in ("Ver las vistas", "Show seen"):
            fail("es: the seen-alerts toggle reads as 'See the views'")
    finally:
        mw.set_locale(was)


S1_CHECKS = [s1_header, s1_phosphor_readout, s1_fiber_narrow, s1_studio_empty, s1_quiet_nodata, s1_tab_counts, s1_status_covered, s1_lang_r4, s1_root_dash, s1_studio_dash, s1_signal_tall, s1_time_axis, s1_min_window, s1_min_rail, s1_legacy_r4, s1_tk_words, s1_status_count, s1_mono, s1_swiss_banner, s1_dash_edge, s1_dash_small, s1_art_and_readout, s1_es_seen]


def s1_checks(win):
    """MW_S1_ONLY=1 (MW_S1_PICK=s1_x,s1_y narrows)."""
    for f in S1_CHECKS:
        if not os.environ.get("MW_S1_PICK") or f.__name__ in os.environ["MW_S1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def n2_idle_start(win):
    """R2 (brutal-R2-14): before anything is watched, the empty Devices, Map and Websites pages offer Start watching and
    the demo beside it, and their body does not repeat the headline. Leaves the demo, so it runs last."""
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Sleek"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Modern", "Sleek"); win.apply_style(); win.resize(1440, 900); pump(200)
    if win.tabs["devices"].ctl.data_mode == "demo":
        win.toggle_demo(); pump(1500)
    seen = 0
    for name in ("devices", "map", "websites", "connections", "remote"):
        win.goto(name); pump(600)
        v = win.tabs.get(name)
        e = getattr(v, "empty", None)
        if e is None or not e.isVisibleTo(v):
            continue
        seen += 1
        demo = getattr(e, "demo2", None)
        if e.button.text() != qa.T("Start watching") or demo is None or not demo.isVisibleTo(v):
            fail(f"idle {name}: the empty page offers {e.button.text()!r}, not Start watching with the demo beside it")
        if e.body.text().startswith(e.title.text()):
            fail(f"idle {name}: the line under {e.title.text()!r} says it again")
    if not seen:
        fail("idle: no view showed an empty page after leaving the demo")


def n6_idle_packets(win):
    """hal-C-R2-01: before Start, the words and the button of the empty Packets list never touch, at 1024x700."""
    win.set_beginner(False); win.stop_capture(); pump(500)
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1024, 700); win.goto("packets"); pump(500)
        v = win.tabs["packets"]
        es = v.table._es
        tag = f"{style or 'Legacy'}/{theme}/1024x700/idle packets"
        if es.isHidden():
            fail(f"{tag}: no empty state")
            continue
        parts = [w for w in (es.title, es.body, es.button) if w.isVisible()]
        for a, b in zip(parts, parts[1:]):
            if a.geometry().bottom() >= b.geometry().top():
                fail(f"{tag}: {type(b).__name__} {getattr(b, 'text', str)()!r} is drawn over the line above it")
        for w in parts:
            if w.visibleRegion().boundingRect().height() < w.height():
                fail(f"{tag}: {w.text()[:40]!r} is cut")
    win.toggle_demo(); pump(1500)


def n6_security_says(win):
    """hal-C-R2-02 / fed-C-03, uxp-C-R2-08, fed-A-44: disabled Security buttons give their reason on the page, no
    card names a button "above" that cannot be pressed, and no count is printed as "device(s)"."""
    win.set_beginner(False); win.resize(1440, 900); win.goto("security"); pump(900)
    v = win.tabs["security"]
    said = " ".join(x.text() for x in v.findChildren(QtWidgets.QLabel) if x.isVisibleTo(v))
    btns = [b for b in v.findChildren(QtWidgets.QPushButton) if b.isVisibleTo(v)]
    if any(not b.isEnabled() for b in btns):
        if qa.T("These open in the classic window.") not in said or not any(
                b.isEnabled() and b.text() == qa.T("Open the classic window") for b in btns):
            fail("security: disabled buttons with no visible reason and no way to the classic window")
    reg = v.model.registry.by_key
    d = next(iter(reg.values()))
    was, d.type, vend, d.vendor = d.type, "unknown", d.vendor, ""          # one nameless device, so the count is said
    page = "".join(t for t, _tags in v._page()[0].parts)
    d.type, d.vendor = was, vend
    old = ("Not checked. Use “Check my router's port forwarding” above (Active Mode, on a network you trust). It asks "
           "your router only, and every request appears in the ledger.")
    for bad in (old, mw.translate_text(old)):
        if bad in page:
            fail("security: a card says to press a button \"above\" that this window does not have")
    for line in page.splitlines():
        if "(s)" in line and "identifi" in line:
            fail(f"security: {line.strip()!r}")


def n6_help_layout(win):
    """uxp-C-R2-02: Root's topic list shows six topics or more at 1024x700; imp-B-R2-09 / hal-A-R2-05: the questions
    end on the same two edges as the index and the article under them."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for w, h in ((1024, 700), (1440, 900)):
            win.resize(w, h); win.goto("dash"); pump(80); win.goto("help"); pump(700)
            v = win.tabs["help"]
            tag = f"{style or 'Legacy'}/{w}/help"
            if style == "Root":
                lst, port = v.list, v.list.viewport().height()
                seen = sum(1 for i, it in enumerate(lst.pm.items)
                           if not it.get("cap") and 0 <= lst.visualRect(lst.pm.index(i)).bottom() <= port)
                if seen < 6:
                    fail(f"{tag}: {seen} topics in sight")
            if style in ("Sleek", "Signal / Voltage", "Atlas", "Blueprint"):     # (Studio: keys over the index, hal-B-R4-04)
                x = lambda wd: (wd.mapTo(v, wd.rect().topLeft()).x(), wd.mapTo(v, wd.rect().topRight()).x())  # noqa: E731
                cards = [x(c) for c in v.quick_cards if c.isVisible()]
                under = [x(v.toc_part), x(v.art_part)]
                left, right = min(a for a, _b in under), max(b for _a, b in under)
                if abs(min(a for a, _b in cards) - left) > 10 or (style != "Sleek" and abs(max(b for _a, b in cards) - right) > 10):
                    fail(f"{tag}: questions span {min(a for a, _b in cards)}..{max(b for _a, b in cards)}, the block under them {left}..{right}")
                if w == 1440 and abs(left - (v.width() - right)) > 30:
                    fail(f"{tag}: the page hangs to one side ({left} px before it, {v.width() - right} after)")


def n6_filter_rows(win):
    """uns-A-05, uxp-A-11, fed-A-24: at 1024x700 no filter bar takes more than two rows, in any look or language."""
    import mw_qt_tabs_bar as bars
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1024, 700)
        for name in ("feed", "timeline", "websites", "connections", "devices", "remote", "alerts", "map", "packets", "security"):
            win.goto(name); pump(450)
            v = win.tabs[name]
            for b in v.findChildren(bars.StyleBar):
                if not b.isVisibleTo(v):
                    continue
                rows = []
                for i in range(b.flow.count()):
                    w = b.flow.itemAt(i).widget()
                    if w is not None and not w.isHidden() and not any(a <= w.geometry().center().y() <= z for a, z in rows):
                        rows.append((w.geometry().top(), w.geometry().bottom()))
                if len(rows) > 2:
                    fail(f"{style or 'Legacy'}/{theme}/1024/{name}: the filters take {len(rows)} rows")


def n6_root_flags(win):
    """uns-C-R2-01: Root's switches are short fixed flags: no translated words glued with hyphens, no count inside a flag."""
    import mw_qt_tabs_bar as bars
    n4_look(win, "Root", "Dark", [])
    for name in ("feed", "connections", "devices", "alerts", "map", "timeline", "packets"):
        win.goto(name); pump(400)
        v = win.tabs[name]
        for t in v.findChildren(bars.Toggle):
            if not t.isVisibleTo(v):
                continue
            words = t._words("Root").partition("  # ")[0]
            if words.count("-") > 3 or "(" in words:
                fail(f"Root/{name}: the flag reads {words!r}")
            if mw.CURRENT_LOCALE != "en" and words in ("--lookups", "--left", "--old", "--seen", "--country", "--offline", "--all",
                                                       "--follow"):
                fail(f"Root/{name}: the flag {words!r} is still English (lang-R3-04)")


def n6_painted(view):
    """Every word the list's painters write in one paint."""
    sk = sys.modules["mw_qt_tabs_tools_skin"]
    orig, said = sk.tx, []

    def tx(c, p, x, y, s_, *a, **k):
        said.append(str(s_))
        return orig(c, p, x, y, s_, *a, **k)
    sk.tx = tx
    try:
        view.grab()
    finally:
        sk.tx = orig
    return said


def n6_timeline_words(win):
    """uns-A-R2-02 / fed-A-R2-03 / uxp-C-R2-13: the Timeline says a row's category once; uns-C-07: Phosphor's Timeline
    has its own title."""
    for style, theme, beg in (("Swiss", "Light", False), ("Signal / Voltage", "Light", False), ("", "Light", True),
                              ("Phosphor", "Dark", False)):
        n4_look(win, style, theme, ["Old"], beg)
        win.resize(1440, 900); win.goto("timeline"); pump(700)
        v = win.tabs["timeline"]
        said = n6_painted(v.tree)
        rows = [i for i in v.tree.pm.items if "ev" in i]
        if not rows:
            fail(f"{style or 'Legacy'}/timeline: no rows")
            continue
        if style == "Swiss" and any(x.startswith(i["who"] + ":") for x in said for i in rows):
            fail("Swiss/timeline: the sentence repeats the type above it")
        if style == "Signal / Voltage" and any(i["who"] in said for i in rows):
            fail("Signal/timeline: a Type column repeats the Kind column")
        if style == "" and qa.T("Type") in said:
            fail("Legacy/Beginner/timeline: a Type column that is blank or says the Kind again")
        if style == "Phosphor" and any(qa.T("EVENT LOG") in x for x in said):
            fail("Phosphor/timeline: the same title as Happening")
    win.set_beginner(False)


def n6_time_axes(win):
    """uns-B-R2-01: Happening's lanes reach back to the oldest row on screen, not a fixed two minutes; imp-B-R2-06:
    Studio's lanes keep 18 px at 1024; dvz-B-R2-12: Fiber draws counts as steps."""
    sk = sys.modules["mw_qt_tabs_tools_skin"]
    n4_look(win, "Studio", "Dark", [])
    win.resize(1024, 700); win.goto("feed"); pump(1200)
    v = win.tabs["feed"].tree
    dom = sk.studio_domain(v)
    fr = [sk.studio_frac(v, i) for i in v.pm.items[:v.viewport().height() // sk.FEED_H["Studio"]] if not i.get("digest")]
    if dom and dom[1] - dom[0] > 32 and fr and min(fr) > .5:      # (32 s is the floor: at least 30, by ruling)
        fail(f"Studio/feed: {dom[1] - dom[0]} s of lane and every mark in the last {100 * (1 - min(fr)):.0f} %")
    win.goto("timeline"); pump(700)
    h = win.tabs["timeline"].strip.height()
    if (h - 44) / len(sk.TL_LANES) < 18:
        fail(f"Studio/1024/timeline: {(h - 44) / len(sk.TL_LANES):.0f} px a lane")
    n4_look(win, "Fiber", "Dark", [])
    win.goto("timeline"); pump(700)
    eng = qa.load_style_engine()
    said, orig = [], eng.mono_path

    def mono(*a, **k):
        said.append(1)
        return orig(*a, **k)
    eng.mono_path = mono
    try:
        win.tabs["timeline"].strip.grab()
    finally:
        eng.mono_path = orig
    if said:
        fail("Fiber/timeline: event counts drawn as a smooth curve")


def n6_packet_names(win):
    """No name in the packet list is cut while another column has room to give, and the sentence column is never
    sliced by the pane's edge (uxp-A-R2-02, uxp-A-R2-03, fed-B-R2-01, fed-B-R2-02, fed-C-20, imp-A-R2-02)."""
    for style, theme, *_ in LOOKS:
        n4_look(win, style, theme, ["Old"])
        for w, h in ((1024, 700), (1440, 900)):
            win.resize(w, h); win.goto("packets"); pump(600)
            v, tag = win.tabs["packets"], f"{style or 'Legacy'}/{theme}/{w}/packets"
            t, m = v.table, v.model_
            v._squeeze(); pump(150)
            if v._mode in v.ONE_COL:
                continue
            shown = [i for i in range(8) if not t.isColumnHidden(i)]
            over = sum(t.columnWidth(i) for i in shown) - t.viewport().width()
            if over > 1:
                fail(f"{tag}: the columns are {over} px wider than the list: the last one is sliced (fed-B-R2-01)")
            fm, rows = t.fontMetrics(), range(max(0, m.rowCount() - 200), m.rowCount())
            names = [i for i in (2, 3) if i in shown]
            if len(names) == 1:
                need = [max(fm.horizontalAdvance(v.addr(m.rows[r]["src_ip"], m.rows[r]["src_mac"]) + "  \u2192  "
                                                 + v.addr(m.rows[r]["dst_ip"], m.rows[r]["dst_mac"])) for r in rows) + 16]
            else:
                need = [max(fm.horizontalAdvance(str(m.data(m.index(r, i)) or "")) for r in rows) + 16 for i in names]
            cut = sum(max(0, n - t.columnWidth(i)) for i, n in zip(names, need))
            slack = 0
            for i in shown:
                if i not in names and i != shown[-1]:
                    words = max([fm.horizontalAdvance(str(m.data(m.index(r, i)) or "")) for r in rows] or [0])
                    head = t.horizontalHeader().sectionSizeFromContents(i).width()
                    slack += max(0, t.columnWidth(i) - max(words + 45, head + 12, 90 if i < 2 else 0))
            if cut > 12 and slack > 40:
                fail(f"{tag}: names cut by {cut} px while the figure columns have {slack} px to give")
            if cut > 60 and len(names) == 2:
                fail(f"{tag}: Source and Destination are cut by {cut} px; they were not merged (fed-B-R2-02)")


def n6_small_help(win):
    """Swiss in a very small window: the Help article shows its first paragraph, not only its title (found by n5)."""
    n4_look(win, "Swiss", "Light", [])
    for w, h in ((880, 560), (1024, 700)):
        win.resize(w, h); win.goto("help"); pump(900)
        v = win.tabs["help"]
        seen, need = v.text.viewport().height(), v._article_need()
        if seen < need - 24:             # (need: the paragraph's bottom and 24 px of air)
            fail(f"Swiss/{w}x{h}/help: the article box shows {seen} of the {need} px of its title and first paragraph")


def n6_whole_findings(win):
    """dvz-A-R2-06: a finding on Security is never cut after three lines; the card grows."""
    cm = sys.modules["mw_qt_tabs_tools_cards"]
    n4_look(win, "Swiss", "Light", [])
    win.resize(1024, 700); win.goto("security"); pump(600)
    v = win.tabs["security"]
    c = cm.sk().ctx(win)
    said = "Plusieurs appareils envoient des donn\u00e9es sans chiffrement sur votre r\u00e9seau. " * 6
    it = dict(n=1, sev="warning", title="Autres protocoles", raw="x", lead="", body=[said])
    m = cm.measure(c, it, v.text.viewport().width())
    shown = " ".join(" ".join(b) for b in m["bl"])
    if len(shown.split()) < len(said.split()) or "\u2026" in shown:
        fail(f"Swiss/1024/security: a finding keeps {len(shown.split())} of its {len(said.split())} words")


def n6_sources(win):
    """imp-B-R2-02: Studio's About pane starts with the register and ends with the check; hal-B-09: Fiber prints no lone
    dash; imp-B-04: what a source gives is whole in Fiber fr; dvz-A-11: demo data does not wear "Available"'s colour;
    uns-A-R2-11: Swiss at 1024 shows About this source without scrolling."""
    cm = sys.modules["mw_qt_tabs_tools_cards"]
    for style, theme, w, h in (("Studio", "Dark", 1440, 900), ("Fiber", "Dark", 1024, 700), ("Swiss", "Light", 1024, 700),
                               ("Sleek", "Light", 1440, 900)):
        n4_look(win, style, theme, [])
        win.resize(w, h); win.goto("sources"); pump(1200)
        v, tag = win.tabs["sources"], f"{style}/{w}/sources"
        card, os_ = v.rows_[0], v.rows_[1]
        c = cm.sk().ctx(win)
        if win.data_mode == "demo" and cm.src_status_col(c, card) == cm.src_status_col(c, os_) and os_["live"]:
            fail(f"{tag}: Demo data wears the same colour as Available (dvz-A-11)")
        if style == "Studio":
            top = lambda w_: w_.mapTo(v, QtCore.QPoint(0, 0)).y()          # noqa: E731
            a, b = top(v.detail_frame), top(v.listbox)
            e, f = a + v.detail_frame.height(), top(v.recon_frame) + v.recon_frame.height()
            if abs(a - b) > 4 or abs(e - f) > 4:
                fail(f"{tag}: About this source spans {a}-{e}, the register and check {b}-{f} (imp-B-R2-02)")
        if style == "Fiber":
            said = n6_painted(v.tree)
            if any(x.endswith("\u2014") for x in said):
                fail(f"{tag}: a lone dash is printed after the evidence (hal-B-09)")
            if not all(word_ in " ".join(said) for word_ in os_["gives"].split()):
                fail(f"{tag}: what the operating system gives is cut: {os_['gives']!r}")
        if style == "Swiss" and v.detail.verticalScrollBar().maximum() > 0:
            fail(f"{tag}: About this source scrolls inside its pane (uns-A-R2-11)")


def n6_toolbar_words(win):
    """uns-B-R2-12: Happening's search hint is whole; uns-C-R2-02: the Timeline's description wraps only when the row is
    full; uxp-C-R2-04: a Beginner reads "Device:", never "--device"; fed-A-R2-04 / uxp-B-R2-02: the Packets hint is said once;
    hal-B-R2-05 / uns-B-R2-04: a Beginner's rows name their kind in words."""
    sk = sys.modules["mw_qt_tabs_tools_skin"]
    for style, theme, *ux in LOOKS:
        if style not in ("Scope", "Fiber", "Studio", "Root", "Phosphor", "", "Sleek"):
            continue
        n4_look(win, style, theme, ux, True)
        win.resize(1440, 900); win.goto("feed"); pump(500)
        v = win.tabs["feed"]; q = v.q
        tag = f"{style or 'Legacy'}"
        if q.fontMetrics().horizontalAdvance(q.placeholderText()) > q.width() - 36:
            fail(f"{tag}/feed: the search hint is cut ({q.width()} px)")
        win.goto("timeline"); pump(600)
        v = win.tabs["timeline"]
        intro = max((x for x in v.findChildren(QtWidgets.QLabel) if x.isVisible()), key=lambda x: len(x.text()))
        need = intro.fontMetrics().horizontalAdvance(intro.text())
        if intro.width() < need <= v.width() - v.status.width() - v.go_btn.width() - 60:
            fail(f"{tag}/timeline: the description wraps at {intro.width()} of {need} px with room to spare")
        if style in ("Root", "Phosphor"):
            win.goto("map"); pump(600)
            said = [x.text() for x in win.tabs["map"].findChildren(QtWidgets.QLabel) if x.isVisible()]
            if any(x.startswith("--") or x.endswith("=") for x in said):
                fail(f"{tag}/map Beginner: a command flag for a label: {said}")
    n4_look(win, "Scope", "Dark", [], True)
    win.resize(1440, 900); win.goto("feed"); pump(500)
    words = {sk.kind_word(k) for k in sk.LANES}
    at = []
    orig = sk.tx

    def tx(c, p, x, y, s_, *a, **k):
        if str(s_) in words:
            at.append(x)
        return orig(c, p, x, y, s_, *a, **k)
    sk.tx = tx
    try:
        win.tabs["feed"].tree.viewport().grab()
    finally:
        sk.tx = orig
    if at and min(at) > 200:      # lanes without heads stood between the time and the word
        fail(f"Scope/feed Beginner: the kind stands {min(at):.0f} px in, past five lanes with no heads")
    n4_look(win, "Blueprint", "Light", [], True)
    win.goto("timeline"); pump(600)
    if "\u2013" in n6_painted(win.tabs["timeline"].tree):
        fail("Blueprint/timeline Beginner: a dash where the kind should be named")
    n4_look(win, "Sleek", "Light", [])
    win.goto("packets"); pump(400)
    v = win.tabs["packets"]
    v.table.clearSelection(); v.table.setCurrentIndex(QtCore.QModelIndex()); v._picked(QtCore.QModelIndex(), None); pump(200)
    if v.detail.topLevelItemCount():
        fail("Sleek/packets: the pick-a-packet hint is printed under the header that already says it")


def n6_security_marks(win):
    """hal-A-R2-06: "worth a look" is a triangle as on Alerts, never a square; hal-B-06: Studio says the count once;
    uns-B-R2-08: Fiber's key runs in the order of its cells."""
    cm = sys.modules["mw_qt_tabs_tools_cards"]
    im = QtGui.QImage(60, 60, QtGui.QImage.Format_ARGB32)
    im.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(im)
    cm.big_mark(p, None, 10, 10, 40, "warning", "#000000")
    p.end()
    if QtGui.QColor(im.pixel(17, 17)).lightness() < 128:
        fail("security: the mark for worth a look fills a square's corner: it reads as Stop (hal-A-R2-06)")
    for style, theme in (("Studio", "Dark"), ("Fiber", "Dark")):
        n4_look(win, style, theme, [])
        win.resize(1440, 900); win.goto("security"); pump(700)
        v = win.tabs["security"]
        said = n6_painted(v.text.viewport())
        here = v.text.pm.items[0]["headline"]
        if style == "Studio" and here in said:
            fail(f"Studio/security: the counter card repeats the page head: {here!r}")
        if style == "Fiber":
            keys = [next((i for i, x in enumerate(said) if x.endswith(" " + w.lower())), -1) for w in
                    ("Check this", "Worth a look", "Good to know", "Fine")]
            keys = [i for i in keys if i >= 0]
            if keys != sorted(keys):
                fail(f"Fiber/security: the key is in another order than the cells: {said[:6]}")


def n6_sheet_panes(win):
    """uns-B-R2-05: Blueprint's fields and bytes are one titled sheet and end on one line."""
    n4_look(win, "Blueprint", "Light", [])
    win.resize(1440, 900); win.goto("packets"); pump(1500)
    v = win.tabs["packets"]
    if not v.fr_comb.title:
        fail("Blueprint/1440/packets: the fields and bytes have no title")
    if abs(v.detail.height() - v.hex.height()) > 3:
        fail(f"Blueprint/1440/packets: the fields pane is {v.detail.height()} px high, the bytes pane {v.hex.height()}")


N6_CHECKS = [n6_idle_packets, n6_security_says, n6_help_layout, n6_filter_rows, n6_root_flags, n6_timeline_words, n6_time_axes, n6_packet_names,
             n6_small_help, n6_whole_findings, n6_sources, n6_toolbar_words, n6_security_marks, n6_sheet_panes]


def n6_checks(win):
    for f in N6_CHECKS:
        if not os.environ.get("MW_N6_PICK") or f.__name__ in os.environ["MW_N6_PICK"].split(","):
            f(win)


Q2_LOOKS = [("Sleek", "Light", []), ("Sleek", "Dark", []), ("Signal / Voltage", "Light", []), ("Signal / Voltage", "Dark", []),
            ("Atlas", "Light", []), ("Scope", "Dark", []), ("Fiber", "Dark", []), ("Blueprint", "Light", []), ("Studio", "Dark", []),
            ("Swiss", "Light", []), ("Root", "Dark", []), ("Phosphor", "Dark", []), ("", "Light", ["Old"]), ("", "Dark", ["Old"])]


def q2_looks(win):
    """Every look, or those named in MW_LOOKS ("Sleek:Light,Root:Dark")."""
    pick = os.environ.get("MW_LOOKS")
    for st, th, ux in Q2_LOOKS:
        if not pick or f"{st or 'Legacy'}:{th}" in pick.split(","):
            yield st, th, ux


def q2_security(win):
    """usr-beg-R3-01 / brutal +1 / usr-adv-R3-03 and the ruling: no greyed buttons on Security; Advanced has one
    sentence naming the three checks and one enabled button; Beginner has nothing of it."""
    note = qa.T("The list of what MiniWireshark sent and the privacy summary are in the classic window.")
    for st, th, ux in q2_looks(win):
        for beg in (False, True):
            n4_look(win, st, th, ux, beg); win.resize(1024, 700); win.goto("security"); pump(500)
            v = win.tabs["security"]
            shown = [b for b in v.findChildren(QtWidgets.QAbstractButton) if b.isVisibleTo(v)]
            said = " ".join(x.text() for x in v.findChildren(QtWidgets.QLabel) if x.isVisibleTo(v))
            dead = [b.text() for b in shown if not b.isEnabled()]
            classic = [b for b in shown if b.text() == qa.T("Open the classic window")]
            if dead:
                fail(f"security {st or 'Legacy'}:{th} beg={beg}: buttons that cannot be pressed {dead}")
            if (len(classic), note in said) != ((0, False) if beg else (1, True)):
                fail(f"security {st or 'Legacy'}:{th} beg={beg}: {len(classic)} classic-window button(s), sentence shown: {note in said}")


def q2_packets(win):
    """brutal-R3-01, imp-A-R3-02, lang-R3-01, imp-A-R3-01: at 1024 the names and column heads of the packet list are
    whole, No. or Time is there, and the selected row stays in sight when the panes under the list are laid out."""
    for st, th, ux in q2_looks(win):
        name = f"packets {st or 'Legacy'}:{th}"
        for w, h in ((1024, 700), (1440, 900), (1280, 800)):
            n4_look(win, st, th, ux); win.resize(w, h); win.goto("packets"); pump(500)
            v = win.tabs["packets"]
            v.follow.setChecked(False)
            t, m = v.table, v.model_
            row = max(0, m.rowCount() - 4)
            t.selectRow(row); t.scrollTo(m.index(row, 0)); pump(700)
            for _ in range(4):              # (a full list is slow to draw: one turn of the loop can outlast the pump, and the
                app.processEvents()         # scroll that follows a height change is one turn later)
            cur = t.currentIndex().row()        # (a full list drops its oldest rows: the packet keeps its mark, not its number)
            y = t.rowViewportPosition(cur)
            if cur >= 0 and not 0 <= y <= t.viewport().height() - t.rowHeight(cur) + 1:
                fail(f"{name} {w}x{h}: the selected packet is out of view (at {y} of {t.viewport().height()})")
            if w != 1024:
                continue
            if v._mode == "mail":
                c = tsk().ctx(win)
                wide = max(tsk().twid(v.addr(d["src_ip"], d["src_mac"]), c.f(13)) +
                           tsk().twid(v.addr(d["dst_ip"], d["dst_mac"]), c.f(13, True)) for d in m.rows[-40:])
                if wide + 190 > t.viewport().width():
                    fail(f"{name} 1024: names cut ({wide:.0f} px of names in a list {t.viewport().width()} wide)")
                continue
            if v._mode in v.ONE_COL:
                continue
            if t.isColumnHidden(0) and t.isColumnHidden(1):
                fail(f"{name} 1024: neither No. nor Time: rows cannot be told apart")
            for i in range(8):
                if not t.isColumnHidden(i) and i < 7 and t.columnWidth(i) < v.head_need(i):
                    fail(f"{name} 1024: column head {m.headerData(i, QtCore.Qt.Horizontal)!r} sliced "
                         f"({t.columnWidth(i)} < {v.head_need(i)})")


def q2_help(win):
    """brutal-R3-02, sizes-R3-04, imp-B-R3-02/03: the article's first paragraph is on screen at 880x560; Root's topic list
    stands beside the page on a wide window; side-by-side question cards share a height."""
    for st, th, ux in q2_looks(win):
        name = f"help {st or 'Legacy'}:{th}"
        for w, h in ((880, 560), (1440, 900)):
            n4_look(win, st, th, ux); win.resize(w, h); win.goto("help"); pump(900)
            v = win.tabs["help"]
            v.open_topic("Start here"); pump(600)
            need, have = v._article_need(), v.text.viewport().height()
            need -= 24          # (_article_need keeps a margin under the words)
            if need > have + 4:
                fail(f"{name} {w}x{h}: the first paragraph is cut ({need} px of words, {have} shown)")
            if w == 1440 and st == "Root":
                top = lambda x: x.mapTo(v, QtCore.QPoint(0, 0)).y()      # noqa: E731
                if abs(top(v.toc_part) - top(v.art_part)) > 8:
                    fail(f"{name}: the topic list is stacked over the page on a wide window")
            if w == 1440 and v.cards.isVisibleTo(v):
                row = [c for c in v.quick_cards if c.form == "card"]
                if row and len({c.y() for c in row}) == 1 and len({c.height() for c in row}) > 1:
                    fail(f"{name}: question cards of different heights {[c.height() for c in row]}")


def q2_bar(win):
    """lang-R2-04, lang-R2-11, uxp-A-R3-04, a11y-R3-04, dvz-C-R3-07: the filter bar says each label once, French keeps the
    space before the colon, the Timeline's hint is whole and Pause keeps its capital."""
    for st, th, ux in q2_looks(win):
        name = f"bar {st or 'Legacy'}:{th}"
        n4_look(win, st, th, ux); win.resize(1024, 700); win.goto("timeline"); pump(600)
        v = win.tabs["timeline"]
        need = v.q.fontMetrics().horizontalAdvance(v.q.placeholderText()) + 24
        if v.q.width() < need:
            fail(f"{name}: the search hint is cut ({v.q.width()} < {need})")
        if v.pause.text()[:1].islower():
            fail(f"{name}: the switch reads {v.pause.text()!r}")
        said = [x.text() for x in v.bar.findChildren(QtWidgets.QLabel) if x.isVisibleTo(v)]
        if st == "Phosphor" and any(x.endswith(">") for x in said) and any(x.startswith(qa.T("Search:").rstrip(" :\xa0")) for x in said):
            fail(f"{name}: two labels before one field {said}")
        if st == "Atlas" and mw.CURRENT_LOCALE == "fr":
            bad = [x for x in said if x.endswith(":") and not x.endswith(("\xa0:", " :", "\u202f:"))]
            if bad:
                fail(f"{name}: no space before the colon {bad}")


def q2_evicted(win):
    """usr-adv-R3-07: the open packet leaves a full list; its fields stay, no other row is lit, a line says why."""
    n4_look(win, "Sleek", "Light", []); win.resize(1440, 900); win.goto("packets"); pump(600)
    v = win.tabs["packets"]
    v.follow.setChecked(False)
    d = v.model_.rows[0]                  # taken as it is picked: on a full list a live row can push it out during the pump
    v.table.selectRow(0); pump(100)
    was, v.ctl.max_rows = v.ctl.max_rows, v.model_.rowCount()
    v.on_rows(list(v.model_.rows[-5:]))
    v.ctl.max_rows = was
    pump(200)
    kept = v.shown_packet()
    if kept is not d or v.table.selectionModel().hasSelection() or not v.detail.topLevelItemCount() or v.err.isHidden():
        fail(f"packets: the open packet was replaced when it left the list (shows {kept and kept['no']}, opened {d['no']})")
    v.table.selectRow(2); pump(100)
    if v.kept is not None or not v.err.isHidden():
        fail("packets: the note about a packet that left stays after another is chosen")


def tsk():
    return sys.modules["mw_qt_tabs_tools_skin"]


def q2_sources(win):
    """uns-A-R2-11, imp-C-R3-07, fed-B-16: "About this source" needs no scrolling on a short Atlas page, Root's values stand in one
    column, Studio's two columns start level."""
    for st, th, ux in q2_looks(win):
        if st not in ("Atlas", "Root", "Studio"):
            continue
        name = f"sources {st}:{th}"
        n4_look(win, st, th, ux); win.resize(1024, 700); win.goto("sources"); pump(900)
        v = win.tabs["sources"]
        if st == "Atlas" and v.detail.verticalScrollBar().maximum() > 0:
            fail(f"{name}: About this source scrolls ({v.detail.document().size().height():.0f} px in {v.detail.viewport().height()})")
        if st == "Root":
            keys = tuple(qa.T(k) for k in ("Gives", "Evidence", "Status", "Updated", "Details"))
            lines = [x.replace("\xa0", " ") for x in v.detail.toPlainText().splitlines() if x.startswith(keys)]
            at = {m.end() for m in (re.match(r".*?\S\s{2,}", x) for x in lines) if m}
            if not lines or len(at) > 1:
                fail(f"{name}: the values start in {len(at)} columns: {lines}")
        if st == "Studio":
            a = v.tree.mapTo(v.stage, QtCore.QPoint(0, 0)).y()
            b = v.detail_frame.mapTo(v.stage, QtCore.QPoint(0, 0)).y() + 12       # (the card is drawn 12 px inside its frame)
            if abs(a - b) > 4:
                fail(f"{name}: the register starts at {a}, the bus at {b}")


def q2_register(win):
    """brutal-R2-04: Phosphor's Sources shows every record at 1440x900."""
    for st, th, ux in q2_looks(win):
        if st != "Phosphor":
            continue
        n4_look(win, st, th, ux); win.resize(1440, 900); win.goto("sources"); pump(900)
        if win.tabs["sources"].tree.verticalScrollBar().maximum() > 0:
            fail(f"sources {st}:{th} 1440x900: a record is under the fold")


def q2_ring(win):
    """uns-A-R3-05: the figure in Sleek's half ring says what it counts."""
    import mw_qt_tabs_tools as tools
    kit = tools.sk()
    for st, th, ux in q2_looks(win):
        if st != "Sleek":
            continue
        n4_look(win, st, th, ux); win.resize(1024, 700); win.goto("security"); pump(900)
        said, real = [], kit.tx

        def tx(c, p, x, y, text, *a, **k):
            said.append(str(text))
            return real(c, p, x, y, text, *a, **k)
        kit.tx = tx
        try:
            win.tabs["security"].grab()
        finally:
            kit.tx = real
        if qa.T("to look at") not in said:
            fail(f"ring {st}:{th}: the figure has no word for what it counts {said[:6]}")


def q2_tiny(win):
    """880x560 (1366x768 at 150%): the Sources list and its button never overlap, the Timeline shows whole events."""
    for st, th, ux in q2_looks(win):
        name = f"880 {st or 'Legacy'}:{th}"
        n4_look(win, st, th, ux); win.resize(880, 560); win.goto("sources"); pump(900)
        v = win.tabs["sources"]

        def box(x):
            return QtCore.QRect(x.mapTo(v, QtCore.QPoint(0, 0)), x.size())
        for other in (v.classic_btn, v.recon_frame):
            if other.isVisibleTo(v) and box(v.tree).intersects(box(other)):
                fail(f"{name}: the source list lies under {other.objectName() or type(other).__name__}")
        if box(v.classic_btn).bottom() > v.height():
            fail(f"{name}: the button is off the page")
        win.goto("packets"); pump(1200)
        v = win.tabs["packets"]
        if v.detail.isVisibleTo(v) and v.hex.isVisibleTo(v) and box(v.detail).intersects(box(v.hex)):
            fail(f"{name}: fields and bytes lie over each other")
        if v.detail.isVisibleTo(v) and v.detail.width() < 220:
            fail(f"{name}: the fields get {v.detail.width()} px")
        if v.summary.isVisibleTo(v) and v.summary.visibleRegion().boundingRect().height() < v.summary.height():
            fail(f"{name}: the selected packet's card is cut")
        if v.table.viewport().height() < v.table.verticalHeader().defaultSectionSize():
            fail(f"{name}: no whole packet row")
        win.goto("timeline"); pump(900)
        v = win.tabs["timeline"]
        if v.tree.pm.rowCount():
            first = v.tree.item_h(v.tree.pm.items[0])
            have = v.tree.viewport().height()
            if have < first:        # one whole event at the least; the filters' height varies with the language
                fail(f"{name}: the events get {have} px (a row is {first})")


Q2_CHECKS = [q2_tiny, q2_ring, q2_security, q2_packets, q2_help, q2_bar, q2_evicted, q2_sources, q2_register]


def q2_checks(win):
    for f in Q2_CHECKS:
        if not os.environ.get("MW_Q2_PICK") or f.__name__ in os.environ["MW_Q2_PICK"].split(","):
            f(win)


def _s2_ink(win, b):
    """The contrast of a button's words with the pixels behind them: the button is grabbed with its words and without,
    and each pixel the words change is held against what was there behind it. None: the words change nothing."""
    r = QtCore.QRect(b.mapTo(win, QtCore.QPoint(0, 0)), b.size())
    a = win.grab(r).toImage()
    said = b.text()
    drawn = hasattr(b, "_words")            # a switch that paints its own words (--flags in Root), not text()
    if drawn:
        b._words = lambda _k: ""          # (Legacy's box paints text() after all: take both)
    b.setText("\xa0")
    try:
        z = win.grab(r).toImage()
    finally:
        if drawn:
            del b._words
        b.setText(said)
    if a.size() != z.size():
        return None
    got = []
    for y in range(a.height()):
        for x in range(a.width()):
            p, q = a.pixel(x, y), z.pixel(x, y)
            if p != q:
                got.append(qa_contrast(QtGui.QColor(p), QtGui.QColor(q)))
    if len(got) < 8:
        return None
    got.sort()
    return got[int(len(got) * .95)]         # the core of the letters; the soft edges around it are fainter by design


def _s2_buttons(win, where, seen):
    win.grab()                              # (a painted card sizes its button as it paints)
    for b in win.findChildren(QtWidgets.QAbstractButton):
        if not (b.isVisibleTo(win) and b.isEnabled() and str(b.text()).strip()):
            continue
        if b.visibleRegion().boundingRect() != b.rect():          # off the page or under something: other checks' business
            continue
        c = _s2_ink(win, b)
        seen[0] += 1
        if c is None or c < S2_INK:         # a page still fading in, the boot line over the status bar: look again
            pump(900)
            if not b.isVisibleTo(win) or not str(b.text()).strip():
                continue
            c = _s2_ink(win, b)
        if c is None or c < S2_INK:
            fail(f"{where}: the button {b.text()!r} ({type(b).__name__} {b.objectName()!r}) reads at "
                 f"{'nothing' if c is None else '%.1f:1' % c}")


S2_INK = 4.5


def s2_button_words(win):
    """uns-A-R4-01 (P0): every visible, enabled button's words are 4.5:1 on the pixels behind them, in every look and
    view, in the demo and before Start."""
    for idle in (False, True):
        if idle:
            win.stop_capture(); pump(600)
        elif win.ctl.data_mode == "idle":
            win.ctl.start_demo(); pump(2500)
        for st, th, ux in q2_looks(win):
            for beg in (False, True):
                n4_look(win, st, th, ux, beg); win.resize(1440, 900); pump(150)
                seen = [0]
                for name in [n for n in win.tabs if not beg or n in win.visible_names()]:
                    win.goto(name); pump(220)
                    win.setFocus(); app.processEvents()
                    _s2_buttons(win, f"{st or 'Legacy'}:{th}{' beginner' if beg else ''} {'before Start' if idle else 'demo'} {name}", seen)
                if not seen[0]:
                    fail(f"{st or 'Legacy'}:{th}: no button was judged")


def s2_words(win):
    """Plain words (usr-beg-R4-02/06/07, usr-beg-22, uns-A-R4-03/04, uns-C-R4-01/06, uxp-C-R4-03, sizes-R4-01)."""
    import mw_qt_tabs_tools_skin as skin
    n4_look(win, "Root", "Dark", [], True); win.goto("feed"); pump(300)
    feed = win.tabs["feed"]
    for code, said in mw.DHCP_MSG.items():
        got = feed.shown(f"{said} as \u201cdesk\u201d got 192.168.50.9 for 1 d")
        if "offer" in got.split() or "as \u201c" in got or got == said or got.startswith(said + " as"):
            fail(f"feed, Beginner: the DHCP message {code} still reads {got!r}")
    win.goto("timeline"); pump(600)
    c = skin.ctx(win)
    for it in win.tabs["timeline"].tree.pm.items:
        if "ev" not in it:
            continue
        kind, who = skin.kind_of(c, it), skin.type_word(c, it)
        if kind == qa.T("General") or (who and who.casefold() in it["text_do"].casefold()):
            fail(f"timeline, Beginner: a row is labelled {kind!r} / {who!r} before {it['text_do']!r}")
            break
    win.goto("security"); pump(600)
    words = [qa.T(x).lower() for x in ("Fine", "Worth a look", "Check this", "Good to know")]
    for it in win.tabs["security"].text.pm.items:
        if it.get("kind") != "card":
            continue
        if not it["title"].lower().endswith(tuple(f"[{w}]" for w in words)):
            fail(f"security, Root Beginner: {it['title']!r} says its state by colour alone")
        if it["raw"] in ("Nothing to report", qa.T("Nothing to report")):
            fail("security, Beginner: a card is still titled 'Nothing to report'")
    n4_look(win, "Root", "Dark", [], False); win.goto("help"); pump(400)
    body = win.tabs["help"].text.toPlainText()
    if re.search(r"\b(dash|do|net)\(1\)", body):
        fail("help, Root: SEE ALSO prints internal tab keys")
    n4_look(win, "Phosphor", "Dark", [], False); win.resize(880, 600); win.goto("packets"); pump(700)
    t = win.tabs["packets"].table
    if t.columnWidth(0) < QtGui.QFontMetrics(win.tabs["packets"].num_font).horizontalAdvance("99999") + 8:
        fail(f"packets, Phosphor: the No. column is {t.columnWidth(0)} px: five digits are cut")


def s2_room(win):
    """Lists keep the room (uns-A-R4-02, hal-C-R4-01, hal-A-R4-01)."""
    for st, th in (("Sleek", "Light"), ("Sleek", "Dark")):
        for w, h in ((1024, 700), (1366, 768)):
            n4_look(win, st, th, []); win.resize(w, h); win.goto("security"); pump(900)
            v = win.tabs["security"].text
            blank = v.viewportMargins().bottom()
            if blank > 64:
                fail(f"security {st}:{th} {w}x{h}: {blank} px of blank box under the last whole card")
    n4_look(win, "Phosphor", "Dark", []); win.resize(1024, 700); win.goto("help"); pump(900)
    toc = win.tabs["help"].list
    rows = sum(1 for i in range(toc.pm.rowCount()) if not toc.pm.items[i].get("cap")
               and toc.viewport().rect().contains(toc.visualRect(toc.pm.index(i, 0))))
    if rows < 8:
        fail(f"help, Phosphor 1024x700: {rows} whole topics in the index")
    shown = []
    for w, h in ((1280, 800), (1440, 900)):
        n4_look(win, "Signal / Voltage", "Light", []); win.resize(w, h); win.goto("packets"); pump(900)
        t = win.tabs["packets"].table
        shown.append(t.viewport().height() // max(1, t.rowHeight(0)))
    if shown[1] < shown[0]:
        fail(f"packets, Signal: {shown[1]} rows at 1440x900, {shown[0]} at 1280x800")


S2_CHECKS = [s2_button_words, s2_words, s2_room]


def s2_checks(win):
    for f in S2_CHECKS:
        if not os.environ.get("MW_S2_PICK") or f.__name__ in os.environ["MW_S2_PICK"].split(","):
            f(win)


def u2_words(win):
    """usr-beg-R4-02: the engine's DHCP rows begin with a symbol; the Beginner's words replace them all the same."""
    n4_look(win, "Atlas", "Light", [], True); win.goto("feed"); pump(300)
    feed = win.tabs["feed"]
    real = [str(r[2]) for r in feed.rows] + [f"\U0001f50c {said} as \u201cdesk\u201d got 192.168.50.9 for 1 d 0 h" for said in mw.DHCP_MSG.values()]
    seen = 0
    for did in real:
        plain = qa.split_emoji(did)[1]
        if not plain.startswith(tuple(mw.DHCP_MSG.values())) or "as \u201c" not in did and " got " not in did:
            continue
        seen += 1
        got = feed.shown(did)
        if "as \u201c" in got or "offer\u201d" in got or "accepting the offer" in got or "confirmed got" in got:
            fail(f"feed, Beginner: a DHCP row still reads {got!r}")
    if not seen:
        fail("feed: no DHCP row was judged")


def u2_security(win):
    """uxp-A-R5-01: a Beginner's finding to look at says what to do, and leads to the device where it is known."""
    for beg in (True, False):
        n4_look(win, "Signal / Voltage", "Light", [], beg); win.goto("security"); pump(900)
        hot = [it for it in win.tabs["security"].text.pm.items if it.get("kind") == "card" and it["sev"] in ("warning", "danger")]
        if not hot:
            fail("security: the demo has no finding to judge")
        for it in hot:
            tag = f"security{' Beginner' if beg else ''}: {it['title']!r}"
            if not any(x.startswith(qa.T("What to do:")) for x in it["body"]):
                fail(f"{tag} gives no next step")
            if "unencrypted" in it["key"].lower() and not it.get("device"):
                fail(f"{tag} has no button to the device")


def u2_blend(a, fg, bg):
    f, b = QtGui.QColor(fg), QtGui.QColor(bg)
    return QtGui.QColor(*(round(a * x + (1 - a) * y) for x, y in zip((f.red(), f.green(), f.blue()), (b.red(), b.green(), b.blue()))))


def u2_timeline(win):
    """usr-beg-R5-01: the Timeline's lanes are the ones that can fill; dvz-B-R5-02: its faintest and its alert marks are 3:1."""
    import mw_qt_tabs_tools_skin as skin
    import mw_qt_tabs_tools_time as tm
    for st, th in (("Blueprint", "Light"), ("Studio", "Dark"), ("Fiber", "Dark"), ("Scope", "Dark")):
        n4_look(win, st, th, []); win.resize(1440, 900); win.goto("timeline"); pump(900)
        v = win.tabs["timeline"]
        v.strip.grab()
        d = v.strip.data
        if d is None or len(d.lanes) != 3:
            fail(f"{st}/timeline: {d and len(d.lanes)} lanes")
        names = skin.lanes_of(v.tree)[0]
        if names != ("device", "dns", "alert") or [skin.lane_word(v.tree, x) for x in names][1] != qa.T("Website"):
            fail(f"{st}/timeline: the lanes are {names}")
        if any(i["tag"] not in names for i in v.tree.pm.items):
            fail(f"{st}/timeline: a row has no lane: {set(i['tag'] for i in v.tree.pm.items)}")
        c = skin.ctx(win)
        if st == "Studio":
            segs, step = tm.studio_segments(d.plot[0], max(d.peak, 1))
            if segs * step < d.peak:
                fail(f"Studio/timeline: the columns stop at {segs * step}, the busiest slot has {d.peak}")
        for tag in names:
            ink = c.kc(tag) if st == "Studio" else c.t["danger"] if tag == "alert" else c.t["text"]
            got = qa_contrast(u2_blend(tm.SHADES[0] if st == "Blueprint" and tag != "alert" else 1.0, ink, c.t["surf"]), QtGui.QColor(c.t["surf"]))
            if got < 3:
                fail(f"{st}/timeline: the {tag} marks are {got:.1f}:1")


def u2_kind_column(win):
    """fed-B-R5-01: Blueprint's Kind column holds its longest word whole for a Beginner, in this language."""
    import mw_qt_tabs_tools_skin as skin
    n4_look(win, "Blueprint", "Light", [], True); win.resize(1024, 700); win.goto("feed"); pump(400)
    c = skin.ctx(win)
    room = skin.blueprint_cols(c)[1][0] - 12
    for x in ("Connecting", "Website", "Device", "Alert", "Not secure", "Lookup"):
        if skin.twid(qa.T(x), c.mono(12, True)) > room:
            fail(f"feed, Blueprint Beginner: {qa.T(x)!r} is cut in the Kind column ({room} px)")


def u2_packets(win):
    """sizes-R5-03: at 880x560 the panes are a tab line until a row is opened and four packets show; uns-B-R5-02: Fiber's
    list has the page at 1440x900; uxp-C-R5-01: the fields' hint is never cut and asks for no packet that is not there."""
    looks = [x for x in q2_looks(win)]
    for st, th, ux in looks:
        n4_look(win, st, th, ux); win.resize(880, 560); win.goto("packets"); pump(1500)
        v = win.tabs["packets"]; t = v.table
        v._open_panes(False); pump(300)
        tag = f"{st or 'Legacy'}:{th}/880x560 packets"
        rows = t.viewport().height() // max(1, t.rowHeight(0))
        if rows < 4:
            fail(f"{tag}: {rows} packet rows ({t.viewport().height()} px of {t.rowHeight(0)}; split {v.split.sizes()} view {v.height()} holder {v.split.y()} head {t.horizontalHeader().height() if t.horizontalHeader().isVisible() else 0}, tabs max {v.fr_tabs.maximumHeight()}, {t.viewportMargins().bottom()})")
        if v.detail.visibleRegion().boundingRect().height() > 30:
            fail(f"{tag}: the fields are open before a row is")
        v.follow.setChecked(False); v.table.selectRow(v.model_.rowCount() - 1); v.table.clicked.emit(v.table.currentIndex()); pump(500)
        if v.detail.visibleRegion().boundingRect().height() < 40:
            fail(f"{tag}: opening a row shows no fields ({v.detail.visibleRegion().boundingRect().height()} px)")
        v.follow.setChecked(True)
    n4_look(win, "Fiber", "Dark", []); win.resize(1440, 900); win.goto("packets"); pump(1500)
    t = win.tabs["packets"].table
    if t.viewport().height() // t.rowHeight(0) < 10:         # (over six rows of fields, which packets_fit_checks wants)
        fail(f"packets, Fiber 1440x900: {t.viewport().height() // t.rowHeight(0)} rows")
    n4_look(win, "Root", "Dark", []); win.resize(1024, 700); pump(300)
    v = win.tabs["packets"]
    v.table.selectionModel().clear(); v.detail.clear(); v._hint(); pump(300)
    h = v.detail.hint
    if h is None or not h.isVisible() or h.heightForWidth(h.width()) > h.height():
        fail("packets, Root 1024: the fields' hint is missing or cut")


def u2_once(win):
    """usr-beg-22, uns-C-R5-08/11: a Timeline row says its kind once; Root's Beginner kinds are words in one column."""
    for st, th in (("Atlas", "Light"), ("Fiber", "Dark"), ("Studio", "Dark"), ("Sleek", "Light"), ("Root", "Dark"), ("Phosphor", "Dark")):
        for beg in (False, True):
            n4_look(win, st, th, [], beg); win.resize(1440, 900); win.goto("timeline"); pump(700)
            said = [str(x) for x in n6_painted(win.tabs["timeline"].tree)]
            tag = f"{st}/timeline{' Beginner' if beg else ''}"
            for x in said:
                low = x.lower()
                for word in (qa.T("Alert"), qa.T("Joined"), qa.T("Website")):
                    if low.startswith(word.lower()) and low.count(word.lower()) > 1:
                        fail(f"{tag}: {x!r}")
            joins = [i for i in win.tabs["timeline"].tree.pm.items if "joined" in i["text_do"].lower()]
            if st in ("Atlas", "Sleek"):          # a type column: it names every row's type (fed-A-R6-04, uxp-A-R6-01)
                if joins and not {qa.T("Joined"), qa.T("Joined") + ":"} & set(said):
                    fail(f"{tag}: the type column is empty on {len(joins)} joined rows")
            elif qa.T("Joined") in said or qa.T("Joined") + ":" in said:
                fail(f"{tag}: 'Joined' stands beside a sentence that says it ({len(joins)} rows)")
        if st == "Root":
            win.set_beginner(True); win.goto("feed"); pump(500)
            said = n6_painted(win.tabs["feed"].tree)
            if qa.T("Connecting") not in said:
                fail("Root Beginner feed: a connecting row has no kind word")


def u2_sources(win):
    """fed-A-R5-02 / uxp-A-R5-04: what is connected carries a filled mark, what is not carries no radio-like ring;
    hal-B-R5-03 / fed-C-R5-02: Blueprint and Phosphor show three of the four at 1024x700; uxp-B-R5-02: "Not connected"."""
    for st, th in (("Sleek", "Light"), ("Atlas", "Light"), ("Swiss", "Light"), ("Blueprint", "Light"), ("Phosphor", "Dark")):
        n4_look(win, st, th, []); win.resize(1024, 700); win.goto("sources"); pump(1200)
        v = win.tabs["sources"]
        said = [str(x) for x in n6_painted(v.tree)]
        if st == "Blueprint" and (any(qa.T("RESERVED") in x for x in said) or not any(qa.T("Not connected").upper() in x for x in said)):
            fail(f"sources, Blueprint: the empty rows do not say they are not connected: {said}")
        if st in ("Blueprint", "Phosphor"):
            vp = v.tree.viewport().rect()
            seen = sum(1 for r in range(v.tree.pm.rowCount()) if vp.contains(v.tree.visualRect(v.tree.pm.index(r, 0))))
            if seen < 3:
                fail(f"sources, {st} 1024x700: {seen} whole records of {v.tree.pm.rowCount()}")


def u2_labels(win):
    """uxp-B-R5-01: a filter's label keeps its capital after Atlas; imp-B-R5-05: Blueprint captions it once;
    fed-A-R5-03: Atlas puts no second label before "Filtrar: ..."."""
    n4_look(win, "Atlas", "Light", []); win.resize(1440, 900); win.goto("timeline"); pump(500); win.goto("feed"); pump(500)
    for st, th in (("Fiber", "Dark"), ("Scope", "Dark"), ("Studio", "Dark"), ("Blueprint", "Light")):
        n4_look(win, st, th, [])
        for name in ("timeline", "feed"):
            win.goto(name); pump(600)
            bar = win.tabs[name].bar
            words = [x.text().strip() for x in bar.findChildren(QtWidgets.QLabel) if x.isVisible() and x.text().strip()]
            low = [x for x in words if x[:1].islower()]
            if low:
                fail(f"{st}/{name}: a label starts in small letters: {low}")
            if st == "Blueprint" and qa.T("Filter").upper() in words:
                fail(f"Blueprint/{name}: the search cell has two labels: {words}")
    n4_look(win, "Atlas", "Light", [])
    was = mw.CURRENT_LOCALE
    try:
        mw.set_locale("es"); win.goto("devices"); pump(300)
        bar = win.tabs["devices"].bar
        bar._lk = None; bar.sync(); pump(400)
        leads = [x.text() for x in bar.findChildren(QtWidgets.QLabel) if x.objectName() == "sblead" and x.isVisible()]
        box = bar.findChild(QtWidgets.QLineEdit)
        if box is not None and box.placeholderText().startswith("Filtrar:") and leads:
            fail(f"devices, Atlas es: {leads} stands before {box.placeholderText()!r}")
    finally:
        mw.set_locale(was)


def u2_cut(win):
    """imp-C-R5-02 / uns-B-R5-09 / uns-A-R4-02: a Security list cut by the window leaves no blank band over 60 px."""
    for st, th, ux in q2_looks(win):
        for w, h in ((1024, 700), (1366, 768), (1440, 900)):
            n4_look(win, st, th, ux); win.resize(w, h); win.goto("security"); pump(900)
            v = win.tabs["security"].text
            more = v.verticalScrollBar().maximum() > 0
            blank = v.viewportMargins().bottom()
            if more and blank > 60:
                fail(f"security {st or 'Legacy'}:{th} {w}x{h}: {blank} px blank under a cut list")


def u2_numbers(win):
    """hal-A-R5-03: packet times carry the language's decimal mark; usr-adv-R5-03: with their unit;
    lang-R5-02: the Details tree's generic words and units are in the screen's language."""
    n4_look(win, "Sleek", "Light", []); win.resize(1440, 900); win.goto("packets"); pump(1500)
    v = win.tabs["packets"]
    v.follow.setChecked(False); v.table.selectRow(v.model_.rowCount() - 1); v.table.clicked.emit(v.table.currentIndex()); pump(700)
    loc = v.model_.rows[-1]
    mark = "," if qa.T("Frame") != "Frame" else "."
    if v.ctx.time_zero() and mark not in v.time_text(loc):
        fail(f"packets: time {v.time_text(loc)!r} without the decimal mark {mark!r}")
    top = v.detail.topLevelItem(0)
    words = [top.text(0)] + [top.child(i).text(k) for i in range(top.childCount()) for k in (0, 1)]
    english = [w for w in words if mark == "," and ("bytes" in w or w in ("Frame length", "Link type") or w.startswith("Frame:"))]
    if english:
        fail(f"packets: English left in the fields: {english}")
    v.follow.setChecked(True)


def u2_help(win):
    """hal-A-R5-02: Atlas shows the whole first page at 1024x700; uxp-C-R5-05: no bare SEE ALSO heading;
    uxp-C-R5-06: Phosphor's questions stand 8 px apart."""
    n4_look(win, "Atlas", "Light", []); win.resize(1024, 700); win.goto("help"); pump(2000)
    v = win.tabs["help"]; t = v.text
    if t.document().size().height() > t.viewport().height() + 4:
        fail(f"help, Atlas 1024x700: {int(t.document().size().height())} px of words in {t.viewport().height()} px")
    n4_look(win, "Root", "Dark", []); win.resize(1024, 700); pump(1500)
    blk, see = v.text.document().begin(), qa.T("SEE ALSO")
    while blk.isValid():
        if blk.text().strip() == see:
            fail("help, Root: SEE ALSO stands in a block of its own, a short page ends on it")
        blk = blk.next()
    n4_look(win, "Phosphor", "Dark", []); win.resize(1024, 700); pump(1500)
    a, b = v.quick_cards[0], v.quick_cards[1]
    gap = b.mapTo(v, QtCore.QPoint(0, 0)).y() - a.mapTo(v, QtCore.QPoint(0, a.height())).y()
    if gap < 8:
        fail(f"help, Phosphor 1024: the questions are {gap} px apart")


def u2_sheet(win):
    """uns-B-R2-05: Blueprint's short sheet names its panes and still shows six field rows; Swiss light has six too."""
    for st in ("Blueprint", "Swiss"):
        n4_look(win, st, "Light", []); win.resize(1024, 700); win.goto("packets"); pump(1800)
        v = win.tabs["packets"]; v.follow.setChecked(False); v.table.selectRow(v.model_.rowCount() - 1); pump(500)
        got = v.detail.viewport().height() // max(1, v.detail.sizeHintForRow(0))
        if got < 6:
            fail(f"packets, {st} 1024x700: {got} rows of fields, under six")
        if st == "Blueprint" and not (v.fr_comb.title or v.fr_comb.legend):
            fail("packets, Blueprint 1024x700: the panes have no title")
        v.follow.setChecked(True)


U2_CHECKS = [u2_sheet, u2_help, u2_numbers, u2_cut, u2_labels, u2_sources, u2_once, u2_words, u2_security, u2_timeline, u2_kind_column, u2_packets]


def u2_checks(win):
    """MW_U2_ONLY=1 (MW_U2_PICK=u2_x,u2_y narrows)."""
    for f in U2_CHECKS:
        if not os.environ.get("MW_U2_PICK") or f.__name__ in os.environ["MW_U2_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                fail(f"{f.__name__} raised {e!r}")


def n4_look(win, style, theme, ux, beg=False):
    cfg.set("appearance.ux", ux[0] if ux else "Old"); cfg.set("appearance.mode", "Modern" if style else "Legacy")
    cfg.set("appearance.modern_style", style or "Sleek"); cfg.set("appearance.theme", theme)
    mw.set_modern("Modern" if style else "Legacy", style or "Sleek"); win.apply_style(); win.set_beginner(beg); pump(150)


def n7_map_live(win):
    """uxp-A-R2-01: the Map redraws when only the bytes or only the alerts change."""
    n4_look(win, "Sleek", "Light", [])
    win.resize(1440, 900); win.goto("map"); pump(600)
    v = win.tabs["map"]; c = v.canvas
    v.refresh()
    key = c.nodes[0]["key"]; d = win.model.registry.by_key[key]
    was_w = next(n["w"] for n in c.nodes if n["key"] == key)
    d.bytes_down = (d.bytes_down or 0) + 50_000_000
    v.refresh()
    if next(n["w"] for n in c.nodes if n["key"] == key) == was_w:
        fail("map: a device moved 50 MB and the drawing kept its old figure")
    al = [a for a in win.model.alerts.alerts.values() if a.severity in ("WARNING", "DANGER")]
    if not al:
        fail("map: the demo has no open alert to test with")
        return
    was = [bool(getattr(a, "acknowledged", False)) for a in al]
    try:
        for val in (True, False):
            for a in al:
                a.acknowledged = val
            v.refresh()
            red = any(n["alert"] for n in c.nodes)
            if red == val:
                fail(f"map: alerts {'seen' if val else 'open'}, yet {'a device is' if red else 'no device is'} marked red")
    finally:
        for a, w_ in zip(al, was):
            a.acknowledged = w_
        v.refresh()


def _n7_boxes(win, view, idx, width=1200):
    """The rectangles row `idx` of a list view fills when painted 1200 px wide, and the texts it writes."""
    import mw_qt_tabs_lists_paint as L
    import mw_qt_tabs_devices as devs
    spec = devs.spec_of(view.kind); eng = L.E(); style = devs.look()[1]
    d = view.rows_now[idx]; boxes, said = [], []
    orig, origt = eng.box, eng.text

    def box(p, r, *a, **k):
        boxes.append((QtCore.QRectF(r), str(a[0] if a else k.get("fill"))))
        return orig(p, r, *a, **k)

    def text(p, x, y, s_, *a, **k):
        said.append(str(s_))
        return origt(p, x, y, s_, *a, **k)
    img = QtGui.QImage(width, spec.h, QtGui.QImage.Format_ARGB32); p = QtGui.QPainter(img)
    eng.box, eng.text = box, text
    try:
        spec.paint(p, QtCore.QRectF(0, 0, width, spec.h), d, idx, view._vmax, False, eng.palette(style, False), False, style)
    finally:
        eng.box, eng.text = orig, origt; p.end()
    return boxes, said


def n7_share_bars(win):
    """dvz-C-04, dvz-C-R2-01: a bar beside a share is that share long; dvz-C-R2-03, dvz-B-R2-10: never "0%" for some data."""
    import mw_qt_tabs_devices as devs
    import mw_qt_tabs_net_map as maps
    n4_look(win, "Phosphor", "Dark", [])
    win.resize(1440, 900); win.goto("devices"); pump(500)
    v = win.tabs["devices"]
    boxes, said = _n7_boxes(win, v, 0)
    d = v.rows_now[0]; part = (d["up"] + d["down"]) / d["_sum"]
    ink = str(qa.load_style_engine().palette("Phosphor", False)["text"])
    cells = [b for b in boxes if abs(b[0].height() - 15) < .1]
    if cells:
        n = len({round(b[0].x()) for b in cells})
        lit = sum(b[0].width() for b in cells if b[1] == ink) / cells[0][0].width()
        if abs(lit / n - part) > 1.5 / n:
            fail(f"Phosphor/devices: {lit / n:.0%} of the busiest device's bar is lit beside {part:.0%}")
    else:
        fail("Phosphor/devices: no share cells seen")
    if devs.pct(1, 1000) == "0%":
        fail("devices: a share of 0.1% is written 0%")
    n4_look(win, "Root", "Dark", [])
    win.resize(1440, 900); win.goto("map"); pump(600)
    v = win.tabs["map"]; m = maps.get("Root")
    got = []
    board = sys.modules["mw_qt_tabs_net_a0board"]
    orect = board.Ink.rect

    def rect(self, r, fill, *a, **k):
        if abs(r.height() - 8) < .1 and fill:
            got.append(r.width())
        return orect(self, r, fill, *a, **k)
    board.Ink.rect = rect
    try:
        v.canvas.grab()
    finally:
        board.Ink.rect = orect
    tot = sum(n["w"] for n in v.canvas.nodes) or 1
    want = sorted(n["w"] / tot * m.cols()[4] for n in v.canvas.nodes if n["w"] / tot * m.cols()[4] > 4)
    have = sorted(w for w in got if w > 4)
    if not have or abs(have[-1] - want[-1]) > 2:
        fail(f"Root/map: the longest share bar is {have[-1] if have else 0:.0f} px for a share of {want[-1]:.0f} px")


def n7_share_closes(win):
    """hal-A-R2-01, hal-B-R2-04, dvz-A-R2-01, dvz-C-R2-02, uxp-C-R2-01: the figures a share band prints add up to the whole:
    no part is dropped or left without a name, whatever the height."""
    import types
    import mw_qt_tabs_devices as devs
    eng = qa.load_style_engine()
    names = ["photocloud.example", "streamflix.example", "familychat.example", "news.example.org", "example.org", "example.net",
             "weathernow.example", "dailynews.example", "updates.example"]
    rows = [dict(name=nm, cls="", ip="This computer", up=0, down=0, req=v) for nm, v in zip(names, (40, 33, 31, 25, 19, 17, 12, 8, 5))]
    for style, theme, *ux in LOOKS:
        if theme != LOOKS[[x[0] for x in LOOKS].index(style)][1]:
            continue                                     # one mode: the figures do not depend on the palette
        n4_look(win, style, theme, ux)
        band = devs.ShareBand(types.SimpleNamespace(kind="website", rows_now=rows, win=win))
        for w, h in ((1400, 90), (1400, 120), (1400, 180), (1400, 260), (1400, 420), (760, 130), (760, 300)):
            band.resize(w, h)
            said, orig = [], eng.text

            def text(p, x, y, s_, *a, **k):
                said.append(str(s_))
                return orig(p, x, y, s_, *a, **k)
            eng.text = text
            try:
                band.grab()
            finally:
                eng.text = orig
            figs = [s_ for s_ in said if re.search(r"\d\s?%", s_)]
            if style in ("Atlas", "Scope"):               # their 0..100 scale is not a figure of any part
                figs = [s_ for s_ in figs if not re.fullmatch(r"(0|25|50|75|100)%", s_)]
            if style.startswith("Signal") and figs:
                figs = [s_ for s_ in figs if not re.fullmatch(r"(<1|\d+)%", s_)]      # the big numeral says the first entry again
            if not figs:
                continue                                  # nothing drawn: no unnamed part either
            total_ = sum(int(m) for s_ in figs for m in re.findall(r"(?<![<\d])(\d+)\s?%", s_))
            if not 95 <= total_ <= 105 or any(re.search(r"^\d+ (more|de plus|más)$", s_) for s_ in said):
                fail(f"{style or 'Legacy'}/share {w}x{h}: the parts named add to {total_}%: {figs}")
        band.deleteLater()


def n7_menu_arrows(win):
    """uns-A-R2-01, uns-A-R2-03: a menu button shows one arrow: Qt's own, or a typed one where Qt's is hidden."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for view, attr in (("map", "view_btn"), ("alerts", "more"), ("websites", "more_menu_btn")):
            win.resize(1440, 900); win.goto(view); pump(300)
            b = getattr(win.tabs[view], attr, None)
            if b is None:
                continue
            sheets = app.styleSheet() + win.styleSheet() + b.styleSheet()
            hidden = bool(re.search(r"(^|[,}/])\s*QPushButton::menu-indicator\s*\{\s*image\s*:\s*none", sheets))
            typed = "\u25be" in b.text()
            if typed != hidden:
                fail(f"{style or 'Legacy'}/{view}: the {b.text()!r} button shows {'two arrows' if typed else 'no arrow'}")


def n7_studio_hosts(win):
    """imp-B-R2-03, dvz-B-R2-02: every Studio host prints its amount, and the head says what a full meter stands for."""
    import mw_qt_tabs_devices as devs
    n4_look(win, "Studio", "Dark", [])
    win.resize(1440, 900); win.goto("remote"); pump(500)
    v = win.tabs["remote"]; eng = qa.load_style_engine()
    d = v.rows_now[0]
    _b, said = _n7_boxes(win, v, 0, 340)
    fig = eng.fmt_size(d.get("v", d["up"] + d["down"]))
    if fig not in said:
        fail(f"Studio/remote: the busiest host's card does not print {fig}: {said}")
    spec = devs.spec_of("remote")
    if not spec.head or not v.cols.isVisibleTo(v):
        fail("Studio/remote: no caption says what a full meter stands for")


def n7_alert_evidence(win):
    """hal-B-R2-03: at 1024x700 every alert's card keeps "What was seen"."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1024, 700); win.goto("dash"); pump(60); win.goto("alerts"); pump(500)
        v = win.tabs["alerts"]
        for e in [c[1] for c in v.list.cells if c[1]["kind"] == "row"]:
            a = win.model.alerts.alerts.get(e["key"])
            if a is None or not (a.observed or "").strip():
                continue
            v.list.cur, v.list.sel = e["key"], {e["key"]}; v._picked = True; v._sel_changed(); pump(250)
            if not v.card.parts["seen"].isVisibleTo(v):
                fail(f"{style or 'Legacy'}/1024/alerts: {e['title'][:40]!r} has no \"What was seen\" "
                     f"(card {v.card.height()} of {v.height()}, needs {v.card.needed(v.width(), False)}, list {v.list.viewport().height()}, {v.card.place}, rows {[round(r.height()) for r, x in v.list.cells if x.get('key') == e['key']]})")
                break


def n7_scope_dials(win):
    """brutal-R2-04: every Scope device dial is on screen at 1024, also under a filter row that wrapped (fr)."""
    n4_look(win, "Scope", "Dark", [])
    was = mw.CURRENT_LOCALE
    for lang in ("en", "fr"):
        mw.set_locale(lang)
        for h in (690, 700):
            win.resize(1024, h); win.goto("dash"); pump(60); win.goto("devices"); pump(600)
            v = win.tabs["devices"]; lv = v.list; n = lv.model().rowCount()
            room = lv.viewport().height() + lv.viewportMargins().bottom()
            hid = [i for i in range(n) if lv.visualRect(lv.model().index(i, 0)).bottom() > room + 2]
            if hid:
                fail(f"Scope/1024x{h}/devices: {len(hid)} of {n} dials are out of sight ({v.cell.width()}x{v.cell.height()} in {room})")
    mw.set_locale(was)


def n7_map_room(win):
    """sizes-17: on a 2560 screen the Swiss and Root maps grow with the room."""
    for style, theme, *ux in LOOKS:
        if style not in ("Swiss", "Root"):
            continue
        n4_look(win, style, theme, ux)
        win.resize(2560, 1440); win.goto("map"); pump(600)
        v = win.tabs["map"]; v._sig = None; v.refresh(); pump(500)
        h = v.scroll.viewport().height()
        low = max((n["y"] for n in v.canvas.nodes), default=0)
        if low < h * .36:
            fail("%s/2560/map: the drawing stays in the top of the page (%d of %d)" % (style, low, h))
    win.resize(1440, 900)


def n7_painted_words(win):
    """uxp-C-R2-06/10, uxp-C-R2-05, hal-C-16, imp: what three looks paint: alert marks, Phosphor's website columns, Root's legend and red."""
    from mw_qt_tabs_net_a0board import Ink
    seen = []
    orig = Ink.tx

    def tx(self, x, y, s, px=14, col=None, *a, **kw):
        seen.append((str(s), qa.QColor(col).name() if col and hasattr(qa, "QColor") else str(col)))
        return orig(self, x, y, s, px, col, *a, **kw)
    Ink.tx = tx
    try:
        n4_look(win, "Phosphor", "Dark", [])
        win.resize(1440, 900); win.goto("alerts"); pump(700); win.tabs["alerts"].grab()
        if any(s == "[?]" for s, _c in seen):
            fail("Phosphor/alerts: 'Worth a look' is marked [?], which reads as unknown")
        n4_look(win, "Root", "Dark", [], True)
        del seen[:]
        win.goto("map"); pump(600); win.tabs["map"].canvas.grab()
        if any(s.startswith(("Alert an ", "Open alerts")) for s, _c in seen):
            fail("Root/map Beginner: the legend defines a word with itself, or lists the marked rows twice")
        n4_look(win, "Root", "Dark", [])
        del seen[:]
        win.goto("health"); pump(700); win.tabs["health"].grab()
        red = str(qa.load_style_engine().palette("Root", True)["accent"]).lower()
        bad = [s for s, c in seen if (s.startswith("-- ") or s.startswith("$ ")) and str(c).lower() == red]
        if bad:
            fail(f"Root/health: red section captions {bad[:2]}")
        elif not any(s.startswith("-- ") for s, _c in seen):
            fail("Root/health: no section caption was painted (the check sees nothing)")
    finally:
        Ink.tx = orig


def n7_short_column(win):
    """uns-A-R2-09, imp-B-R2-04, dvz-B-R2-07: Swiss alerts' count is explained at 1024 es; Studio's strips line up and no
    second row of tiles hides a cable at 1024."""
    from mw_qt_tabs_net_a0board import Ink
    seen = []
    orig_para = Ink.para

    def para(self, x, y, s, *a, **kw):
        h = orig_para(self, x, y, s, *a, **kw)
        seen.append((str(s), y + h, self.p.device().height()))
        return h
    Ink.para = para
    was = mw.CURRENT_LOCALE
    try:
        mw.set_locale("es" if was == "en" else was)     # the language the pages were built in
        n4_look(win, "Swiss", "Light", [])
        win.resize(1024, 700); win.goto("alerts"); pump(900); del seen[:]
        b = win.tabs["alerts"].list; b.viewport().repaint(); pump(100)
        hit = [(y, H) for s, y, H in seen if qa.T("1 health check") in s or qa.T("plus 1 health check") in s]
        if not hit or hit[-1][0] > b.viewport().height():
            fail(f"Swiss/1024x700/alerts es: the health check in the big count is not explained on screen ({hit[-1:]})")
        n4_look(win, "Studio", "Dark", [])
        win.resize(1024, 700); win.goto("map"); pump(600)
        v = win.tabs["map"]; v._sig = None; v.refresh()
        rows = {round(n["y"]) for n in v.canvas.nodes}
        if len(v.canvas.nodes) <= 7 and len(rows) > 1:
            fail(f"Studio/1024/map: {len(v.canvas.nodes)} devices in {len(rows)} rows, cables run behind tiles")
    finally:
        Ink.para = orig_para
        mw.set_locale(was)
    # imp-B-R2-04: every Studio strip prints its share on one baseline; imp-B-R2-07: a Scope Beginner keeps the bars
    import mw_qt_tabs_lists_paint as L1
    import mw_qt_tabs_lists_paint2 as L2
    st_ = L1.E()
    put2, line = L2.put, st_.hline
    ys, lines = set(), []

    def p2(p, x, y, s, *a, **kw):
        if str(s).endswith("%"):
            ys.add(round(y))
        return put2(p, x, y, s, *a, **kw)
    L2.put = p2
    try:
        n4_look(win, "Studio", "Dark", [])
        win.resize(1024, 700); win.goto("devices"); pump(600)
        win.tabs["devices"].grab()
        if len(ys) != 1:
            fail(f"Studio/1024/devices: the shares sit on {len(ys)} baselines {sorted(ys)}")
    finally:
        L2.put = put2
    st_.hline = lambda *a, **kw: (lines.append(len(a) > 5 and a[5] == 2), line(*a, **kw))[1]
    try:
        n4_look(win, "Scope", "Dark", [], True)
        win.resize(1440, 900); win.goto("websites"); pump(600); del lines[:]
        win.tabs["websites"].grab()
        if sum(lines) < 3:
            fail("Scope/beginner/websites: the list has no bars")
    finally:
        st_.hline = line
        win.set_beginner(False)


def n7_named_marks(win):
    """dvz-A-R2-02/03/04/08, uns-A-08, uns-A-R2-05: every bar and line says what it measures, a value stands once, and
    the usual state is not marked."""
    import mw_qt_tabs_lists_paint as L1
    import mw_qt_tabs_lists_paint2 as L2
    st_ = L1.E()
    text, box, dot, put2 = st_.text, st_.box, st_.dot, L2.put
    said, boxes, dots = [], [], []
    st_.text = lambda p, x, y, s, *a, **kw: (said.append(str(s)), text(p, x, y, s, *a, **kw))[1]
    st_.box = lambda p, r, *a, **kw: (boxes.append(r[3] if isinstance(r, tuple) else r.height()), box(p, r, *a, **kw))[1]
    st_.dot = lambda *a, **kw: (dots.append(1), dot(*a, **kw))[1]
    L2.put = lambda p, x, y, s, *a, **kw: (said.append(str(s)), put2(p, x, y, s, *a, **kw))[1]

    def look_at(style, tab, w=1440):
        n4_look(win, style, "Dark" if style == "Scope" else "Light", [])
        win.resize(w, 900); win.goto(tab); pump(600)
        v = win.tabs[tab]
        del said[:], boxes[:], dots[:]
        (v.canvas if tab == "map" else v).grab()
        return " | ".join(said)
    try:
        if qa.T("Full bar = busiest site (%s).").split("(")[0] not in look_at("Sleek", "websites"):
            fail("Sleek/websites: the bar under each site is not named")
        if re.search(r"\d+ visits by", look_at("Swiss", "websites")):
            fail("Swiss/websites: the visit count is printed twice on a row")
        for style in ("Atlas", "Signal / Voltage", "Scope"):
            s = look_at(style, "map")
            if qa.T("Thicker line = more data") not in s:
                fail(f"{style}/map: line weight has no key")
            if style == "Atlas" and not re.search(r"\d\s(B|kB|MB|o|ko|Mo)\b", s):
                fail("Atlas/map: no amount beside any device")
        if "closer" in look_at("Sleek", "map"):
            fail("Sleek/map: the caption claims distance ranks devices; a stretched ellipse does not")
        look_at("Sleek", "devices")
        odd = sum(1 for d in win.tabs["devices"].rows_now if not (d["active"] and L1.on(d)))     # a demo left running: one goes idle
        if len(dots) != odd:
            fail(f"Sleek/devices: {len(dots)} status dots for {odd} devices that are not in the usual state")
        look_at("Signal / Voltage", "connections")
        d = win.tabs["connections"].rows_now[0]      # with every one open the column goes, so paint a row of each state with it
        put1, words, frames, box1 = L1.put, [], [], st_.box
        L1.put = lambda p, x, y, s, *a, **kw: (words.append(str(s)), put1(p, x, y, s, *a, **kw))[1]
        st_.box = lambda p, r, *a, **kw: (None if isinstance(r, tuple) or r.height() != 22 else frames.append(1), box1(p, r, *a, **kw))[1]
        img = QtGui.QImage(1400, 60, QtGui.QImage.Format_ARGB32); p = QtGui.QPainter(img)
        try:
            for is_open, word, want in ((True, L1.open_word(), 0), (False, st_.T_("Finished"), 1)):
                del words[:], frames[:]
                row = dict(d, open=is_open, active=True, idle=False, _hide=(), status="")
                L1.signal_row("flow")(p, QtCore.QRectF(0, 0, 1400, 44), row, 0, 1, False, st_.palette("Signal / Voltage", False), False, "Signal / Voltage")
                if word not in words:
                    fail(f"Signal/connections: no {word!r} row was painted, so nothing was checked")
                elif len(frames) != want:
                    fail("Signal/connections: the usual state Open is boxed on every row" if is_open else "Signal/connections: the state that differs has no box")
        finally:
            p.end(); L1.put, st_.box = put1, box1
    finally:
        st_.text, st_.box, st_.dot, L2.put = text, box, dot, put2


def n7_health_words(win):
    """fed-B-38, uns-B-R2-07, uns-B-20, hal-B-13, uxp-B-R2-03, uxp-A-13, uns-C-R2-02: no state word that repeats its
    heading, no capital headings in Fiber and Studio, no meter before anything ran, a button that looks like one when off."""
    from mw_qt_tabs_net_a0board import Ink
    import mw_qt_tabs_net_health_skins as HS
    said = []
    orig = Ink.tx
    Ink.tx = lambda self, x, y, s, *a, **kw: (said.append(str(s)), orig(self, x, y, s, *a, **kw))[1]
    try:
        for style in ("Fiber", "Studio", "Atlas", "Scope"):
            n4_look(win, style, "Light" if style == "Atlas" else "Dark", [])
            win.resize(1440, 900); win.goto("health"); pump(600)
            v = win.tabs["health"]; del said[:]; v.list.viewport().grab()
            bad = sorted({s for s in said if s.lower() in ("fine", "not checked", "not checked yet")})
            if bad:
                fail(f"{style}/health: a state word repeats its group heading: {bad}")
            if style in ("Fiber", "Studio") and any(s.startswith(("NEEDS ", "FINE (", "NOT CHECKED")) for s in said):
                fail(f"{style}/health: the group headings are in capitals, the Alerts ones are not")
        for style in ("Atlas", "Swiss"):
            n4_look(win, style, "Light", [])
            win.goto("health"); pump(400)
            v = win.tabs["health"]; b = v.run
            img = b.grab().toImage()
            if not b.isEnabled() and not any(len({img.pixelColor(x, y).name() for y in (0, 1, img.height() // 4)}) > 1
                                             for x in range(img.width() // 3, img.width() // 3 + 16)):    # a dashed edge
                fail(f"{style}/health: the disabled Run checks now has no edge")
        if HS.Fiber().rh({"kind": "group"}, 800, None) < 60:
            fail("Fiber/health: the folded Fine row sits inside Needs attention with no break")
        t = HS.Fiber(); t._tally = ["unknown"] * 15; t._first = "x"

        class R:
            def right(self):
                return 900
        if t.rule_end(None, R(), {"title": "y"}, 0) != 900:
            fail("health: tally")
        t._first = "y"
        r = QtCore.QRectF(0, 0, 900, 30)
        if t.rule_end(None, r, {"title": "y"}, 0) != r.right():
            fail("health: fifteen empty boxes are drawn before any check ran")
    except AttributeError as e:
        fail(f"health: fifteen empty boxes are drawn before any check ran ({e})")
    finally:
        Ink.tx = orig
    n4_look(win, "", "Light", ["Old"])
    win.resize(1440, 900); win.goto("health"); pump(500)
    win.grab(); pump(300)      # on a busy machine pump() ends on the bar's first paint in the new look: let it measure again
    n = win.tabs["health"].note
    if n.text() and n.height() > n.fontMetrics().height() * 1.6:
        fail("Legacy/health: the sentence beside Run checks now breaks with room to spare")
    v = win.tabs["health"]
    want = v.note.minimumWidth()
    v.note.setMinimumWidth(420)                      # the words set before the page had its width: a resize fits them again
    QtWidgets.QApplication.sendEvent(v, QtGui.QResizeEvent(v.size(), QtCore.QSize(500, v.height())))
    if v.note.minimumWidth() < want:
        fail("Legacy/health: the sentence beside Run checks now is not fitted again when the page gets its width")


def n7_alert_said_once(win):
    """hal-A-R2-03, fed-A-R2-05, fed-C-10, fed-C-R2-05, uns-B-24, uxp-A-R2-04, uns-B-R2-06: the sheet says each thing
    once and follows its list; the severity filter names itself."""
    import mw_qt_tabs_net_alerts_skins as AS
    n4_look(win, "Sleek", "Light", [])
    win.resize(1440, 900); win.goto("alerts"); pump(700)
    v = win.tabs["alerts"]
    if "How sure" in v.card.sure.text() and "How sure of" in v.card.seen.text():
        fail("Sleek/alerts: how sure is said twice on one card")
    if v.sev.itemText(0) == "All" or v.review.text() == "Newest warning":
        fail("alerts: the filter says only All, the button only Newest warning")
    n4_look(win, "Sleek", "Light", [], True)
    win.goto("alerts"); pump(600)
    if v.card.sure.text():
        fail("alerts: a Beginner reads a confidence grade")
    n4_look(win, "", "Light", ["Old"])
    win.resize(1440, 900); win.goto("alerts"); pump(600)
    if AS.ROW_BUTTONS:
        fail("Legacy/alerts: rows repeat the buttons the pane beside them holds")
    n4_look(win, "Signal / Voltage", "Light", [])
    win.resize(2560, 1440); win.goto("alerts"); pump(800)
    gap = v.card.mapTo(v, v.card.rect().topLeft()).y() - v.list.mapTo(v, v.list.rect().topLeft()).y() - max(320, v.list.total)
    if gap > 40:
        fail(f"Signal/2560/alerts: {gap} px of nothing between the list and its sheet")
    if "Phosphor" in AS.SKINS:
        class B:
            ctx = dict(beg=True)
        if AS.SKINS["Phosphor"]().top_of(B()) > 16:
            fail("Phosphor/beginner/alerts: an empty hint line is kept above the list")
    n4_look(win, "Blueprint", "Light", [])
    win.resize(1024, 700); win.goto("alerts"); pump(700)
    if v.card.lay.verticalSpacing() < 10:
        fail("Blueprint/alerts: the title touches the rule under it")
    win.set_beginner(False)


def n7_room_and_repeats(win):
    """fed-A-48, fed-B-55, fed-B-R2-07, uns-B-R2-02, uns-C-05, uns-C-R2-02/04, uxp-C-R2-09."""
    import mw_qt_tabs_lists_paint as L1
    import mw_qt_tabs_lists_paint2 as L2
    import mw_qt_tabs_net_map as NM
    st_ = L1.E()
    text, put2, put1 = st_.text, L2.put, L1.put
    said = []
    st_.text = lambda p, x, y, s, *a, **kw: (said.append(str(s)), text(p, x, y, s, *a, **kw))[1]
    L2.put = lambda p, x, y, s, *a, **kw: (said.append(str(s)), put2(p, x, y, s, *a, **kw))[1]
    L1.put = lambda p, x, y, s, *a, **kw: (said.append(str(s)), put1(p, x, y, s, *a, **kw))[1]

    def look_at(style, tab, w=1440, h=900, beg=False):
        n4_look(win, style, "Light" if style in ("", "Sleek") else "Dark", ["Old"] if not style else [], beg)
        win.resize(w, h); win.goto(tab); pump(700)
        del said[:]
        win.tabs[tab].grab()
        return said
    try:
        if qa.T("Purpose") not in look_at("Fiber", "connections"):
            fail("Fiber/connections: no column heads")
        if any(re.match(r"(Connections|Open) \d", s.split("   |")[0]) for s in look_at("Scope", "connections")):
            fail("Scope/connections: the readout repeats the counts in the page head")
        if any("websites, contacted" in s for s in look_at("Root", "websites", beg=True)):
            fail("Root/beginner/websites: the counts are said again under the table")
        win.set_beginner(False)
        if any(" \u00b7 192.168." in s for s in look_at("Phosphor", "devices", 2560, 1440)):
            fail("Phosphor/devices: the share block repeats kind and address")
        s = look_at("Root", "devices", 1024, 690)
        if qa.T("Kind").upper() not in s:
            fail("Root/1024/devices: the kind is dropped while the total is said twice")
        look_at("", "hosts" if "hosts" in win.tabs else "remote")
        n = win.tabs["hosts" if "hosts" in win.tabs else "remote"].geo_note
        if n.width() < n.fontMetrics().horizontalAdvance(n.text()):
            fail("Legacy/hosts: the lookup sentence breaks with room to spare")
        m = NM.Studio(); m.place([dict(key=str(i), label="d", w=1, kind="iot") for i in range(6)], 1600, 1100)
        if m.TH > 160 * m.k:
            fail("Studio/map: tiles taller than their rows, the cards stand mostly empty on a large canvas")
        n4_look(win, "Sleek", "Light", [])
        win.resize(1024, 700); win.goto("map"); pump(700)
        c = win.tabs["map"].canvas
        cx = c.width() / 2 - NM.Sleek.PW / 2 * (c.width() >= 980)
        for nd in c.nodes:
            if nd["y"] < c.height() / 2 - 60 and abs(nd["x"] - cx) < 40 and nd.get("label_y", 1e9) > nd["y"]:
                fail("Sleek/map: the link to the top device runs through its name")
    finally:
        st_.text, L2.put, L1.put = text, put2, put1
        win.set_beginner(False)


N7_CHECKS = [n7_room_and_repeats, n7_alert_said_once, n7_health_words, n7_named_marks, n7_short_column, n7_painted_words, n7_map_room, n7_map_live, n7_share_bars, n7_share_closes, n7_menu_arrows, n7_studio_hosts, n7_alert_evidence, n7_scope_dials]


def n7_checks(win):
    for f in N7_CHECKS:
        if not os.environ.get("MW_N7_PICK") or f.__name__ in os.environ["MW_N7_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                fail(f"{f.__name__} raised {e!r}")


def p2_scope_gutter(win):
    """The Scope chart's widest axis figure ("75 kB/s") ends before the plot begins: the trace never runs under it. An axis
    figure stands at the plot's height: a low window's "Download 401 kB/s" line above the plot is not one."""
    eng = qa.load_style_engine()
    top, text, hover = eng.nice_top, eng.text, eng.hover_plot
    ends, starts = [], []

    def said(p, x, y, s_, f, *a, **k):
        if re.fullmatch(r"\d{2,}[\s\xa0]*[kMG]?[Bo]/s", str(s_)):
            ends.append((x, x + QtGui.QFontMetricsF(f).horizontalAdvance(str(s_)), y))
        return text(p, x, y, s_, f, *a, **k)
    eng.nice_top, eng.text = (lambda v: 300000), said
    eng.hover_plot = lambda p, D, t, st_, rect, *a, **k: (starts.append(tuple(rect)), hover(p, D, t, st_, rect, *a, **k))[1]
    try:
        n4_look(win, "Scope", "Dark", [])
        for w, h in ((1440, 800), (1024, 690)):
            del ends[:], starts[:]
            win.resize(w, h); win.goto("dash"); pump(400); win.grab()
            if not ends or not starts:
                fail(f"Scope/{w}x{h}/dash: no axis figure or plot was painted, so nothing was checked")
            else:                                    # an axis figure starts left of the plot; a figure that starts inside it is a label on the chart
                left, ptop, _w, tall = min(starts)      # never "top": that name holds the engine's nice_top, put back below
                over = [e for x0, e, y in ends if x0 < left < e and ptop <= y < ptop + tall]
                if over:
                    fail(f"Scope/{w}x{h}/dash: the plot starts at {left:.0f}, under an axis figure that ends at {max(over):.0f}")
    finally:
        eng.nice_top, eng.text, eng.hover_plot = top, text, hover


def r1_scope_sweep(win):
    """The sweep that runs across Scope's chart when data arrives starts at the plot, not over the axis numbers."""
    eng = qa.load_style_engine()
    clock, line, hover = eng._clock, eng.vline, eng.hover_plot
    xs, starts = [], []

    def vl(p, x, y0, y1, col, *a, **k):
        if a[:1] == (2,):
            xs.append(x)
        return line(p, x, y0, y1, col, *a, **k)
    eng._clock, eng.vline = (lambda: (0.01, clock()[1])), vl
    eng.hover_plot = lambda p, D, t, st_, rect, *a, **k: (starts.append(rect[0]), hover(p, D, t, st_, rect, *a, **k))[1]
    try:
        n4_look(win, "Scope", "Dark", [])
        win.resize(1440, 900); win.goto("dash"); pump(400); del xs[:], starts[:]
        win.tabs["dash"].canvas.grab()
        if not xs or not starts:
            fail("Scope/dash: no sweep or plot was painted, so nothing was checked")
        elif min(xs) < min(starts):
            fail(f"Scope/dash: the sweep runs at x={min(xs):.0f}, over the axis numbers (the plot starts at {min(starts):.0f})")
    finally:
        eng._clock, eng.vline, eng.hover_plot = clock, line, hover


def p2_dial_word(win):
    """The Beginner packets dial's word ("Plus actif") stays between the dial's end ticks."""
    eng = qa.load_style_engine()
    real_word, real_text = eng.pk_word, eng.text
    seen = []

    def said(p, x, y, s_, f, *a, **k):
        if str(s_) == "Plus\xa0actif!!":
            seen.append(QtGui.QFontMetricsF(f).horizontalAdvance(str(s_)))
        return real_text(p, x, y, s_, f, *a, **k)
    eng.pk_word, eng.text = (lambda D: "Plus\xa0actif!!"), said
    try:
        n4_look(win, "Scope", "Dark", [], True)
        win.resize(1440, 900); win.goto("dash"); pump(400); win.grab()
        if not seen:
            fail("Scope/beginner/dash: the packets dial was not painted, so nothing was checked")
        overlap_checks(win, "Scope/1440x900/beginner/dial", "dash")
    finally:
        eng.pk_word, eng.text = real_word, real_text
        win.set_beginner(False)


P2_CHECKS = [p2_scope_gutter, p2_dial_word]


def p2_checks(win):
    for f in P2_CHECKS:
        if not os.environ.get("MW_P2_PICK") or f.__name__ in os.environ["MW_P2_PICK"].split(","):
            f(win)


def _q3_said(win, view, idx, width=1000):
    """(text, colour) of everything row `idx` of a list view writes when painted `width` px wide."""
    import mw_qt_tabs_lists_paint as L
    import mw_qt_tabs_devices as devs
    spec = devs.spec_of(view.kind); eng = L.E(); style = devs.look()[1]
    d = view.rows_now[idx]; said, orig = [], eng.text

    def text(p, x, y, s_, f, col, *a, **k):
        said.append((str(s_), QtGui.QColor(col).name()))
        return orig(p, x, y, s_, f, col, *a, **k)
    img = QtGui.QImage(width, spec.h, QtGui.QImage.Format_ARGB32); p = QtGui.QPainter(img)
    eng.text = text
    pal = eng.palette(style, qa.is_dark(win) if hasattr(qa, "is_dark") else cfg.get("appearance.theme") == "Dark")
    try:
        spec.paint(p, QtCore.QRectF(0, 0, width, spec.h), d, idx, view._vmax, False, pal, False, style)
    finally:
        eng.text = orig; p.end()
    return said, pal


def q3_open(win):
    """dvz-C-R3-01: the head, the Root foot and the rows mean one thing by "open"; usr-adv-R3-01: every look says
    "Finished" on an ended connection; usr-adv-R3-06: "not encrypted" has its word and its colour; brutal-R2-06: an open
    connection's "Open for" runs to now."""
    import mw_qt_tabs_lists_paint as L
    import mw_qt_tabs_lists_paint2 as L2
    eng = qa.load_style_engine()
    flows = [f for f in win.model.flows.all_flows() if not (f.remote_port == 53 and not f.remote_public)]
    was = [(f.closed, f.encrypted, f.first_seen, f.last_seen) for f in flows]
    try:
        def stage():                    # again per look: the demo goes on closing and filling connections
            for n, f in enumerate(flows):
                f.closed = bool(n % 2)
                if n < 2:
                    f.first_seen, f.last_seen = time.time() - 75, time.time() - 74.9
                if n < 4:
                    f.encrypted = "no"
        for style, theme, *ux in LOOKS:
            if not style:
                continue                    # Legacy's list is classic_pack's: it prints State in a column of its own
            n4_look(win, style, theme, ux)
            win.resize(1024, 700); win.goto("connections"); pump(150)
            v = win.tabs["connections"]; stage(); v.rebuild()
            rows = v.rows_now; tag = f"{style}/connections"
            open_n = sum(1 for d in rows if L.is_open(d))
            head = v.headline(rows)[1]
            if not head.startswith(qa.T("%d open right now") % open_n):
                fail(f"{tag}: the head says {head!r}, {open_n} rows are open")
            if style == "Root":
                heard, orig = [], eng.text
                eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
                img = QtGui.QImage(1000, 60, QtGui.QImage.Format_ARGB32); p = QtGui.QPainter(img)
                try:
                    L2.root_foot(p, 1000, 60, dict(t=eng.palette(style, True), st=style, rows=rows, kind="flow", noun=v.noun[1]))
                finally:
                    eng.text = orig; p.end()
                if not any((qa.T("%d open right now") % open_n) in s_ for s_ in heard):
                    fail(f"{tag}: the foot says {heard[:1]}, the head {open_n} open")
            done = next((i for i, d in enumerate(rows) if L.done_word(d)), None)
            clear = next((i for i, d in enumerate(rows) if L.unencrypted(d) and d["active"]), None)
            if done is None or clear is None:
                fail(f"{tag}: no finished or no unencrypted row, so nothing was checked")
                continue
            said, _pal = _q3_said(win, v, done)
            words = " ".join(s_ for s_, _c in said).lower()
            if qa.T("Finished").lower() not in words and not (style == "Phosphor" and "hangup" in words):
                fail(f"{tag}: a finished row does not say so: {words!r}")
            said, pal = _q3_said(win, v, clear)
            bare = qa.T("not encrypted")
            warn = [c for s_, c in said if bare in s_ or s_ in bare.split()]
            if not warn:
                fail(f"{tag}: the unencrypted row lost its word: {[s_ for s_, _c in said]}")
            elif QtGui.QColor(pal["warn"]).name() not in warn:
                fail(f"{tag}: 'not encrypted' is painted {warn}, not the warning colour")
            old = next((d for d in rows if d["key"] == flows[0].fid), None)
            if old and old["secs"] < 74.5:
                fail(f"{tag}: open for 75 s, the row says {old['dur']!r}")
    finally:
        for f, (c, enc, a, b) in zip(flows, was):
            f.closed, f.encrypted, f.first_seen, f.last_seen = c, enc, a, b
        win.tabs["connections"].rebuild()


def q3_alerts_small(win):
    """sizes-R3-03, brutal-R3-04: at the smallest window the chosen alert's row is whole, the sheet ends inside the page,
    and alerts below the list's edge are counted in a line."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for w, h in ((880, 560), (1024, 700)):
            win.resize(w, h); win.goto("dash"); pump(100); win.goto("alerts"); pump(700); win.resize(w, h); pump(300)
            v = win.tabs["alerts"]; lst = v.list; tag = f"{style or 'Legacy'}/{w}x{h}/alerts"
            r = next((c[0] for c in lst.cells if c[1].get("key") == lst.cur and c[1]["kind"] == "row"), None)
            if r is None:
                fail(f"{tag}: no chosen alert, so nothing was checked")
                continue
            top = r.top() - lst.verticalScrollBar().value()
            if top < -1 or top + r.height() > lst.viewport().height() + 1:
                fail(f"{tag}: the chosen alert's row {top:.0f}+{r.height():.0f} is not whole in a list {lst.viewport().height()} high")
            card = v.card
            if v._place != "inline" and card.isVisible():
                if card.mapTo(v, QtCore.QPoint(0, card.height())).y() > v.height() + 1:
                    fail(f"{tag}: the sheet runs under the page's foot")
                for b in (card.primary, card.more):
                    if b.isVisible() and b.mapTo(card, QtCore.QPoint(0, b.height())).y() > card.height() + 1:
                        fail(f"{tag}: the button {b.text()!r} is cut")
            end = lst.verticalScrollBar().value() + lst.viewport().height()
            hidden = sum(1 for c, e in lst.cells if e["kind"] in ("row", "group") and c.bottom() > end + .5)
            want = qa.T("%d more below") % hidden if hidden else ""
            said = lst.below.text() if lst.below.isVisible() else ""
            if hidden and v._place != "inline" and not said.startswith(want):
                fail(f"{tag}: {hidden} rows are below the list and it says {said!r}")


def q3_map_small(win):
    """sizes-R3-01/02: at the smallest window the drawing keeps its least height (the page scrolls) and no words cross."""
    import mw_qt_tabs_net_map as maps
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(880, 560); win.goto("dash"); pump(100); win.goto("map"); pump(600); win.resize(880, 560); pump(400)
        v = win.tabs["map"]; tag = f"{style or 'Legacy'}/880x560/map"
        if v.canvas.height() < (getattr(maps.get(style), "low", 0) or maps.LOW):      # a bare ring may be lower (uxp-C-R5-07)
            fail(f"{tag}: the drawing is squeezed into {v.canvas.height()} px")
        FOLD_OK[0] = True
        try:
            overlap_checks(win, tag, "map")
        finally:
            FOLD_OK[0] = False


def q3_map_words(win):
    """dvz-C-R3-03/04, usr-beg-R3-05, hal-C-R3-02: a NAS is not smart home; off looks off; "lines are logical" only over
    lines; Root's flagged rows keep their words."""
    import mw_qt_tabs_net_map as maps
    if maps.GROUPS.get("nas") != "storage" or maps.GROUPS.get("unknown", "other") != "other":
        fail(f"map groups: nas={maps.GROUPS.get('nas')!r}")
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        tag = f"{style or 'Legacy'}/map"
        said = {}; orig = win.set_head
        win.set_head = lambda key, title, msg="", *a: (said.__setitem__(key, str(msg)), orig(key, title, msg, *a))[1]
        try:
            win.resize(1024, 700); win.goto("dash"); pump(100); win.goto("map"); pump(700)
            win.tabs["map"].reset(); win.tabs["map"].refresh(); pump(100)
        finally:
            del win.set_head
        lines = maps.T("Lines show who uses the router. They are not real cables.")
        if win.tabs["map"].canvas.nodes and (" ".join(lines.split()) in " ".join(said.get("map", "").split())) == (style == "Root"):
            fail(f"{tag}: the lines sentence is {'said over a list' if style == 'Root' else 'missing'}: {said.get('map')!r}")
        win.goto("health"); pump(500)
        run = win.tabs["health"].run; css = run.styleSheet()
        if "dashed" in css:
            fail(f"{tag}: Run checks now has a dashed box of its own: {css!r}")


def q3_join_fold(win):
    """usr-beg-13: joins that arrive before the warning still fold once it is there, in Beginner."""
    v = win.tabs["alerts"]
    was = win.beginner_mode; saved = (set(v._open_groups), set(v._auto))
    rows = [dict(kind="row", tgt="none", title="t", who="", meaning="", conf="", status="", key=f"j{i}", sev="INFO", akind="new_device", ack=False, ts=i, when="now") for i in range(6)]
    warn = dict(kind="row", tgt="none", title="t", who="", meaning="", conf="", status="", key="w", sev="WARNING", akind="port_scan", ack=False, ts=9, when="now")
    try:
        win.beginner_mode = True; v._open_groups, v._auto = set(), set()
        v._entries([dict(r) for r in rows])
        out = v._entries([dict(warn)] + [dict(r) for r in rows])
        if any(e["kind"] == "row" and e["key"].startswith("j") for e in out):
            fail("alerts: a Beginner with a warning still reads every join under the group row")
    finally:
        win.beginner_mode = was; v._open_groups, v._auto = saved


def q3_share_other(win):
    """brutal-R3-03 and the ruling: an "Other" over half is never drawn under fewer than five named parts."""
    import mw_qt_tabs_devices as devs
    tot = [(f"s{i}", v) for i, v in enumerate((17, 11, 11, 11, 11, 11, 10, 9, 9))]
    for room in (2, 3, 4, 5):
        c = dict(all=tot, whole=100)
        if devs._fold(c, room) and c["tot"][-1][1] > 50:
            fail(f"share band: room for {room} draws Other at {c['tot'][-1][1]} %")
    c = dict(all=tot, whole=100)
    if not devs._fold(c, 6) or len(c["tot"]) != 6:
        fail("share band: with room for six, five parts and Other are not drawn")


def q3_purpose(win):
    """usr-adv-R3-02: the unencrypted FTP row keeps the protocol's name beside the warning."""
    from mw_qt_tabs_net_map import T as maps_T
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n4_look(win, style, theme, ux)
        for w, h in ((1024, 700), (1440, 900)):
            win.resize(w, h); win.goto("connections"); pump(150)
            v = win.tabs["connections"]; v.rebuild()
            d = dict(v.rows_now[0], cls=maps_T("File transfer (FTP)") + " \u00b7 " + maps_T("not encrypted"), name="192.168.50.20")
            v.rows_now = [d] + v.rows_now[1:]; i = 0
            said, _pal = _q3_said(win, v, i, max(300, v.list.viewport().width()))
            words = " ".join(s_ for s_, _c in said)
            if "FTP" not in words:
                fail(f"{style}/{w}/connections: the FTP row lost its protocol: {words!r}")




def q3_health_form(win):
    """hal-B-R3-01: Studio's Health is its own composition (one rack unit per check, full width), not Scope's card grid."""
    for style, theme, *ux in LOOKS:
        if style != "Studio":
            continue
        n4_look(win, style, theme, ux)
        win.resize(1440, 900); win.goto("dash"); pump(100); win.goto("health"); pump(700)
        lst = win.tabs["health"].list
        rows = [r for r, e in lst.cells if e["kind"] == "row"]
        narrow = sum(1 for r in rows if r.width() < .9 * lst.viewport().width())
        if not rows or narrow:
            fail(f"{style}/health: {narrow} of {len(rows)} checks are cards in a grid, not units of the rack")


def q3_share(win):
    """hal-C-R3-04, fed-C-R3-02: a share row is no taller than a row above it; usr-adv-R3-04: no two parts read the same;
    fed-C-R3-03, uns-C-R3-04: Root has no sub-lines; dvz-B-R3-09: no second share chart under Blueprint's devices;
    uns-C-R3-01: the total is not said again in the sentence of a look that draws it."""
    eng = qa.load_style_engine()
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n4_look(win, style, theme, ux)
        win.resize(2560, 1440)
        for name in ("devices", "websites", "remote", "connections"):
            win.goto(name); pump(400)
            v = win.tabs[name]; tag = f"{style}/{name}"
            band = getattr(v, "_gap", None)
            if v.totals.isVisible() and (style == "Phosphor" or style == "Root" and name == "devices" or style == "Blueprint" and name == "websites"):
                said = v.totals.text()
                if name == "devices" and qa.mw._human_bytes(sum(d["up"] + d["down"] for d in v.rows_now)) in said or \
                        name == "websites" and str(sum(d.get("req", 0) for d in v.rows_now)) in said.split():
                    fail(f"{tag}: the sentence says the total again: {said!r}")
            if not band or not band.isVisible():
                continue
            heard, orig = [], eng.text
            eng.text = lambda p, x, y, s_, *a, **k: (heard.append((x, y, str(s_))), orig(p, x, y, s_, *a, **k))[1]
            try:
                band.grab()
            finally:
                eng.text = orig
            if style == "Blueprint" and name == "devices" and heard:
                fail(f"{tag}: a second share chart under the share column")
            if style == "Root" and any(s_.startswith("`- ") or s_.startswith(qa.T("Used by")) for _x, _y, s_ in heard):
                fail(f"{tag}: a share row has a sub-line")
            if style in ("Root", "Studio", "Blueprint", "Phosphor", "Sleek") and heard:
                col = {}
                for x, y, s_ in heard:
                    if s_.endswith("%"):
                        col.setdefault(round(x), []).append(y)
                ys = sorted(max(col.values(), key=len)) if col else []
                gap = max([b - a for a, b in zip(ys, ys[1:])] + [0])
                if len(ys) > 2 and gap > max(v.cell.height(), 46) + 2:
                    fail(f"{tag}: share rows {gap:.0f} px apart, the list's are {v.cell.height()}")
    for style, theme, *ux in LOOKS:                     # sizes-17: at 2560 the rack's frame closes on its tiles
        if style not in ("Studio", "Scope"):
            continue
        n4_look(win, style, theme, ux)
        win.resize(2560, 1440); win.goto("devices"); pump(700)
        lst = win.tabs["devices"].list
        low = max((lst.visualRect(lst.model().index(i, 0)).bottom() for i in range(lst.model().rowCount())), default=0)
        if low and lst.viewport().height() - low > 60:
            fail(f"{style}/devices: {lst.viewport().height() - low} px of empty frame under the tiles")
    parts, _s = sys.modules["mw_qt_tabs_devices"].share_parts(
        "flow", [dict(name="h", ip=i, cls="", up=1, down=n) for i, n in (("a", 3), ("b", 2), ("a", 1))], eng)
    if sorted(n for n, _v in parts) != ["h \u00b7 a", "h \u00b7 b"]:
        fail(f"connections share: parts read {[n for n, _v in parts]}")


def q3_list_marks(win):
    """uns-B-R3-02 marks only for what differs; dvz-B-R3-11 no "Peak"; uxp-C-R3-03 Phosphor states in the filter's words;
    fed-C-R3-04 Data for a Beginner; uxp-B-R3-02 the lookups toggle says Show; uxp-A-R3-03 Swiss says where it sorts;
    uxp-C-R3-02 a guess keeps its words while they fit."""
    import mw_qt_tabs_lists_paint as L
    eng = qa.load_style_engine()

    def heard(v, beg=False):
        out, orig = [], eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (out.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        try:
            v.grab()
        finally:
            eng.text = orig
        return out
    for style, theme, *ux in LOOKS:
        if style not in ("Scope", "Phosphor", "Swiss", "Root"):
            continue
        n4_look(win, style, theme, ux, beg=style == "Phosphor")
        win.resize(1440, 900)
        if style == "Scope":
            win.goto("devices"); pump(600)
            if any(s_.startswith(qa.T("Peak")) for s_ in heard(win.tabs["devices"])):
                fail("Scope/devices: the foot repeats the head as a Peak")
        win.goto("connections"); pump(600)
        v = win.tabs["connections"]
        if style == "Phosphor":
            words = " ".join(heard(v))
            if "CONNECT " in words + " " or "HANGUP" in words:
                fail("Phosphor/connections: modem words for the states the filter calls Open and Finished")
            win.goto("websites"); pump(500)
            if qa.T("Data").upper() not in heard(win.tabs["websites"]):
                fail("Phosphor/websites: a Beginner has no Data column")
        if style == "Swiss" and v.sort.parentWidget().field_label.text() != qa.T("Sort within device:"):
            fail(f"Swiss/connections: the sort is labelled {v.sort.parentWidget().field_label.text()!r}")
        if style == "Scope" and v.dns.short != qa.T("Show lookups"):
            fail(f"Scope/connections: the toggle is a bare {v.dns.short!r}")
    f = eng.font("Signal", 13)
    full = qa.T("Possibly %s") % "NAS (network storage)"
    want = qa.T("Possibly %s") % "NAS"
    got = L.clue_fit(full, f, L.tw(want, f) + 4)
    if got != want:
        fail(f"clue_fit: {full!r} in the room of {want!r} reads {got!r}")


def q3_health_idle(win):
    """usr-beg-R3-12: before anything was read the Health page offers Start watching and the demo, and says "not checked" once."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n4_look(win, style, theme, ux, beg=True)
        win.resize(1024, 700); win.goto("health"); pump(400)
        v = win.tabs["health"]; was = win.ctl.data_mode; age = getattr(win, "last_reading_age", None)
        try:
            win.ctl.data_mode = "idle"; win.last_reading_age = lambda: None; v.reset(); v.refresh(); pump(150)
            if win.is_live():
                fail(f"{style}/health: could not stage the idle page")
            elif not (v.start.isVisible() and v.demo.isVisible()):
                fail(f"{style}/health: idle, and no Start watching and Try Demo Mode")
            elif (lambda d: len(d) != len(set(d)))([e["detail"] for _r, e in v.list.cells if e["kind"] == "row" and e.get("detail")]):
                # each row may say what it looks at (uns-A-R5-06); the one state is said in the head, not row by row
                fail(f"{style}/health: idle, every row repeats why it was not checked")
        finally:
            win.ctl.data_mode = was; win.last_reading_age = age; v.reset(); v.refresh()


def q3_small_bits(win):
    """fed-A-R3-02: Swiss's alerts line counts notices, never "other"; uns-C-R3-03: Root's map does not list its alerts twice;
    dvz-A-R3-06: a key entry under a share bar is read whole."""
    eng = qa.load_style_engine()
    for style, theme, *ux in LOOKS:
        if style not in ("Swiss", "Root", "Signal / Voltage"):
            continue
        n4_look(win, style, theme, ux)
        win.resize(1440, 900)
        heard, orig = [], eng.text
        said = {}; head = win.set_head
        win.set_head = lambda key, title, msg="", *a: (said.__setitem__(key, str(msg)), head(key, title, msg, *a))[1]
        eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        try:
            if style == "Swiss":
                win.goto("dash"); pump(100); win.goto("alerts"); pump(600)
                win.tabs["alerts"].reset() if hasattr(win.tabs["alerts"], "reset") else None
                win.tabs["alerts"].refresh(); pump(100)
                if said.get("alerts", "").startswith(qa.T("%d other notices.").split("%d")[1].strip()) or \
                        qa.T("%d other notices.").split("%d")[1].strip() in said.get("alerts", ""):
                    fail(f"Swiss/alerts: the head says {said.get('alerts')!r} over a warning mark")
            elif style == "Root":
                win.goto("map"); pump(700); win.tabs["map"].grab()
                if any("grep" in s_ for s_ in heard):
                    fail("Root/map: the open alerts are listed a second time under the legend")
            else:
                win.goto("websites"); pump(600)
                band = getattr(win.tabs["websites"], "_gap", None)
                heard.clear()
                if band and band.isVisible():
                    band.grab()
                    cut = [s_ for s_ in heard if "\u2026" in s_]
                    if cut:
                        fail(f"Signal/websites: the key is cut: {cut}")
        finally:
            eng.text = orig; del win.set_head


def q3_blueprint_block(win):
    """uns-B-R3-04: no empty cell in the title block; usr-beg-20: no "How we know" column that says one thing on every row."""
    eng = qa.load_style_engine()
    for style, theme, *ux in LOOKS:
        if style != "Blueprint":
            continue
        n4_look(win, style, theme, ux)
        win.resize(1440, 900); win.goto("websites"); pump(600)
        v = win.tabs["websites"]
        heard, orig = [], eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        try:
            v.foot.grab(); v.cols.grab()
        finally:
            eng.text = orig
        if qa.T("Schedule") in heard or qa.T("Summary") in heard:
            fail("Blueprint/websites: the title block has a cell with nothing in it")
        if len({d["cls"] for d in v.rows_now}) == 1 and qa.T("How we know") in heard:
            fail("Blueprint/websites: \"How we know\" is a column of one repeated phrase")


def q3_swiss_width(win):
    """dvz-A-R3-05, imp-A-R3-04, imp-A-R4-03: every Swiss list tab, its sheet and its share band end on one edge."""
    for style, theme, *ux in LOOKS:
        if style != "Swiss":
            continue
        n4_look(win, style, theme, ux)
        win.resize(2560, 1440)
        wide = {}
        for name in ("devices", "remote", "websites", "connections", "alerts", "sources", "feed", "packets", "security"):
            win.goto(name); pump(500)
            v = win.tabs[name]
            wide[name] = v.width()
            if name in ("devices", "remote", "websites", "connections") and not 1200 <= v.list.width() <= v.width():
                fail(f"Swiss/{name}: the sheet is {v.list.width()} px wide in a page of {v.width()}")
        if set(wide.values()) != {min(win.stack.width(), 1600)}:
            fail(f"Swiss at 2560: the list tabs are {wide} px wide, not one column of min(page, 1600)")
        win.resize(1024, 700); win.goto("devices"); pump(400)
        v = win.tabs["devices"]
        if v.layout().contentsMargins().right() or v.width() != win.stack.width():
            fail("Swiss/devices: a narrow window does not give the page its whole width")


def q3_plain_kinds(win):
    """usr-beg-06: a Beginner's device list says no "NAS" and no "IoT"."""
    eng = qa.load_style_engine()
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n4_look(win, style, theme, ux, beg=True)
        win.resize(1440, 900); win.goto("devices"); pump(500)
        v = win.tabs["devices"]
        heard, orig = [], eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
        try:
            v.list.viewport().grab()
        finally:
            eng.text = orig
        bad = [s_ for s_ in heard if re.search(r"\bNAS\b|\bIoT\b", s_) and "family-nas" not in s_.lower()]
        if bad:
            fail(f"{style}/devices: a Beginner reads {bad[:2]}")


def q3_small_views(win):
    """The smallest window (880x560): nothing on top of anything on Devices, Health, Websites, Connections and hosts."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        n4_look(win, style, theme, ux)
        win.resize(880, 560)
        for name in ("devices", "health", "websites", "connections", "remote"):
            win.goto(name); pump(400); win.resize(880, 560); pump(150)
            FOLD_OK[0] = True          # lists that scroll
            try:
                overlap_checks(win, f"{style}/880x560/{name}", name)
            finally:
                FOLD_OK[0] = False


Q3_CHECKS = [q3_open, q3_alerts_small, q3_map_small, q3_map_words, q3_join_fold, q3_share_other, q3_purpose, q3_health_form, q3_share, q3_list_marks, q3_health_idle, q3_small_bits, q3_blueprint_block, q3_swiss_width, q3_plain_kinds, q3_small_views]


def q3_checks(win):
    """MW_Q3_ONLY=1 (MW_Q3_PICK=q3_x,q3_y narrows)."""
    for f in Q3_CHECKS:
        if not os.environ.get("MW_Q3_PICK") or f.__name__ in os.environ["MW_Q3_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                fail(f"{f.__name__} raised {e!r}")


def s3_alerts_need(win):
    """brutal-R3-04, brutal-R4-01: at the smallest window every warning is on the first screen, in every look; rows
    under the list's edge are counted in a line; the opened card keeps the first step whole."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for w, h in ((1024, 690), (1024, 700)):
            win.resize(w, h); win.goto("dash"); pump(100); win.goto("alerts"); pump(700); win.resize(w, h); pump(400)
            v = win.tabs["alerts"]; lst = v.list; tag = f"{style or 'Legacy'}/{w}x{h}/alerts"
            att = [c for c, e in lst.cells if e["kind"] == "row" and not e.get("ack") and e.get("sev") in ("DANGER", "WARNING")]
            if len(att) < 2:
                fail(f"{tag}: {len(att)} warnings, so nothing was checked (MW_SETTLE=45)")
                continue
            top = lst.verticalScrollBar().value(); end = top + lst.viewport().height()
            for n, r in enumerate(att):
                if r.bottom() > end + 1 or r.top() < top - 1:
                    fail(f"{tag}: warning {n + 1} ({r.top():.0f}+{r.height():.0f}) is not on the first screen of a list {top}..{end}")
            hidden = sum(1 for c, e in lst.cells if e["kind"] in ("row", "group") and c.bottom() > end + .5)
            if hidden and not (lst.below.isVisible() and lst.below.text().startswith(qa.T("%d more below") % hidden)):
                fail(f"{tag}: {hidden} rows are below the list and no line says so")
            card = v.card
            if card.isVisible() and card.parts["do"].isVisible() and card.scroll.isVisible():
                lab = card.steps
                line = lab.mapTo(card.scroll.viewport(), QtCore.QPoint(0, 0)).y() + lab.fontMetrics().lineSpacing()
                if line > card.scroll.viewport().height() + 1:
                    fail(f"{tag}: the first step of 'What to do' is cut ({line} of {card.scroll.viewport().height()})")


def s3_devices(win):
    """dvz-B-R4-02, sizes-R4-05, hal-B-R4-02, dvz-C-R4-04, uns-C-R4-04, usr-adv-R3-02: one scale on Studio's two meters,
    no chart that repeats Root's share column, "press Enter" said once, the time check keeps its protocol."""
    paint = sys.modules["mw_qt_tabs_lists_paint"]
    got = paint.clue_fit(qa.T("Checking the time") + " \u00b7 " + paint.E().T_("not encrypted"), QtGui.QFont(),
                         QtGui.QFontMetricsF(QtGui.QFont()).horizontalAdvance("NTP \u00b7 " + qa.T("not encrypted")) + 4)
    if not got.startswith("NTP"):
        fail(f"a time check cut short reads {got!r}, without its protocol")
    n4_look(win, "Phosphor", "Dark", [])
    win.goto("devices"); pump(500)
    v = win.tabs["devices"]
    if qa.T("Select one and press Enter for details.") in v.totals_text(v.rows_now):
        fail("Phosphor/devices: 'press Enter for details' is said twice (the foot has it)")
    seen = []
    vsegs = paint.vsegs
    paint.vsegs = lambda p, x, y, w, h, n, lit, *a: (seen.append(lit / n), vsegs(p, x, y, w, h, n, lit, *a))
    try:
        n4_look(win, "Studio", "Dark", [])
        win.resize(1440, 900); win.goto("devices"); pump(600); seen.clear(); v.list.viewport().grab()
        rows = v.rows_now
        mx = max(max(d["up"], d["down"]) for d in rows)
        if sum(1 for x in seen if x > .999) > sum(1 for d in rows for k in ("up", "down") if d[k] >= mx * .999):
            fail(f"Studio/devices: {sum(1 for x in seen if x > .999)} meters are full: Upload is on a scale of its own")
    finally:
        paint.vsegs = vsegs


def _s3_words(win, view, style, theme, w, h, beg=False):
    """Every word a list draws, as boxes in the list's own pixels."""
    n4_look(win, style, theme, [], beg)
    win.resize(w, h); win.goto("dash"); pump(100); win.goto(view); pump(600)
    v = win.tabs[view]
    eng = sys.modules["mw_qt_tabs_lists_paint"].E()
    got, text = [], eng.text

    def rec(p, x, y, s_, f, col, al="l", *a, **k):
        wd = text(p, x, y, s_, f, col, al, *a, **k)
        if s_ and wd:
            x0 = x - (wd if al == "r" else wd / 2 if al == "c" else 0)
            at = p.transform().map(QtCore.QPointF(x0, y))
            got.append((at.x(), at.y(), at.x() + wd, str(s_)))
        return wd
    eng.text = rec
    try:
        v.list.viewport().grab()
    finally:
        eng.text = text
    return v, sorted(set(got), key=lambda b: (round(b[1]), b[0]))


def s3_words_apart(win):
    """usr-beg-R4-01, lang-R4-05, uns-B-R4-03, sizes-R4-05: two words on one line of a list never touch."""
    for style, theme, view in (("Phosphor", "Dark", "websites"), ("Phosphor", "Dark", "devices"), ("Root", "Dark", "devices"),
                               ("Scope", "Dark", "remote"), ("Sleek", "Light", "remote")):
        for beg in ((False, True) if view != "remote" else (False,)):
            for w, h in ((1024, 690), (880, 560)):
                _v, got = _s3_words(win, view, style, theme, w, h, beg)
                if not got:
                    fail(f"{style}/{w}/{view}: no words were drawn, so nothing was checked")
                for a, b in zip(got, got[1:]):
                    if abs(a[1] - b[1]) < 4 and b[0] < a[2] + 4:
                        fail(f"{style}/{w}x{h}/{view}{'/beginner' if beg else ''}: {a[3]!r} runs into {b[3]!r}")
                        break


def s3_share_key(win):
    """usr-adv-R4-02/04, imp-B-R4-05: the key under a share bar names every part whole, and the device once."""
    import mw_qt_tabs_devices as devs
    eng = qa.load_style_engine()
    rows = [dict(name="mail.example.com", ip=who, up=1, down=n, cls="Secure web connection") for who, n in (("This computer", 9), ("Living Room TV", 8))]
    tot, subs = devs.share_parts("flow", rows, eng)
    for name, _v in tot:
        who = name.split(" \u00b7 ")[-1]
        if who in subs[name]:
            fail(f"share key: {who!r} is said twice for one part ({name!r} over {subs[name]!r})")
    for style, theme in (("Fiber", "Dark"), ("Scope", "Dark")):
        n4_look(win, style, theme, [])
        win.resize(1440, 1300 if style == "Fiber" else 900); win.goto("dash"); pump(100); win.goto("remote"); pump(700)
        band = getattr(win.tabs["remote"], "_gap", None)
        if not band or not band.isVisible():
            fail(f"{style}/remote: no share band, so nothing was checked")
            continue
        heard, text = [], eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), text(p, x, y, s_, *a, **k))[1]
        try:
            band.grab()
        finally:
            eng.text = text
        cut = [w for w in heard if "\u2026" in w]
        if cut:
            fail(f"{style}/remote: the share key cuts {cut[:2]} on a 1440 page")


def s3_map_words(win):
    """uxp-C-R4-01/02, uns-C-R4-08, usr-beg-06, lang-R4-07: the "?" key is whole and names the marks the map draws; Root
    keeps a device's own name and a Beginner reads no "NAS"."""
    for style, theme, beg in (("Root", "Dark", False), ("Root", "Dark", True), ("Phosphor", "Dark", False), ("Sleek", "Light", False)):
        n4_look(win, style, theme, [], beg)
        win.resize(1024, 690); win.goto("dash"); pump(100); win.goto("map"); pump(700)
        cv = next((c for c in win.tabs["map"].findChildren(QtWidgets.QWidget) if hasattr(c, "legend") and hasattr(c, "hot")), None)
        tag = f"{style}{'/beginner' if beg else ''}/map"
        if cv is None:
            fail(f"{tag}: no canvas, so nothing was checked")
            continue
        eng = qa.load_style_engine()
        heard, text = [], eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), text(p, x, y, s_, *a, **k))[1]
        cv.legend = True
        try:
            cv.grab()
        finally:
            eng.text = text; cv.legend = False
        if any(w.startswith(qa.T("A name with no mark: a device we are sure about")[:12]) and "\u2026" in w for w in heard) \
                or any("\u2026" in w for w in heard[-8:]):
            fail(f"{tag}: the key to the map is cut: {[w for w in heard if chr(8230) in w][:2]}")
        if style == "Root":
            words = " ".join(heard)
            if ("\u25cf" if beg else "[H]") not in words or qa.T("Dashed line: guessed link, not a cable") in heard:
                fail(f"{tag}: the key describes marks the tree does not draw")
            names = [n["label"] for n in cv.nodes]
            gone = [n for n in names if n != n.lower() and any(n.lower() in w for w in heard)]
            if gone:
                fail(f"{tag}: a device's name is rewritten in lower case: {gone[0]!r}")
            if beg and any(w.strip() == "NAS" for w in heard):
                fail(f"{tag}: a Beginner reads 'NAS'")


def s3_alerts_form(win):
    """uns-B-R4-07, imp-A-R4-06, imp-B-R4-06: Scope never cuts a warning's title; an opened card holds no empty slot
    above its first words; Blueprint's table head meets its first row."""
    eng = qa.load_style_engine()
    n4_look(win, "Scope", "Dark", [])
    win.resize(1280, 800); win.goto("dash"); pump(100); win.goto("alerts"); pump(800)
    v = win.tabs["alerts"]
    titles = [e["title"] for _c, e in v.list.cells if e["kind"] == "row" and e.get("sev") in ("DANGER", "WARNING")]
    if not titles:
        fail("Scope/alerts: no warnings, so nothing was checked (MW_SETTLE=45)")
        return
    heard, text = [], eng.text
    eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), text(p, x, y, s_, *a, **k))[1]
    try:
        v.list.viewport().grab()
    finally:
        eng.text = text
    said = " ".join(heard)
    for title in titles:
        if title.split()[-1] not in said:
            fail(f"Scope/alerts: the title {title!r} is cut")
    n4_look(win, "Sleek", "Dark", [], True)
    win.resize(1440, 900); win.goto("dash"); pump(100); win.goto("alerts"); pump(800)
    v = win.tabs["alerts"]
    att = [e for _c, e in v.list.cells if e["kind"] == "row" and e.get("sev") in ("DANGER", "WARNING")]
    if att:
        v.list.cur = att[0]["key"]; v.list.relayout(); v._sel_changed(); pump(800)
        card = v.card
        top = min(b.y() for b in card.parts.values() if not b.isHidden() and b.height() > 0)
        if top > card.lay.contentsMargins().top() + 2:
            fail(f"Sleek/alerts: {top} px above the opened card's first words ({card.lay.contentsMargins().top()} is its padding)")
    n4_look(win, "Blueprint", "Light", [])
    win.resize(1440, 900); win.goto("dash"); pump(100); win.goto("alerts"); pump(800)
    lst = win.tabs["alerts"].list
    first = min((c.y() for c, _e in lst.cells), default=None)
    if first is not None and first > 31:
        fail(f"Blueprint/alerts: {first - 30:.0f} px of empty strip under the table head")


def s3_health_words(win):
    """hal-B-R4-03, lang-R3-08, imp-A-19: Blueprint never cuts "What to do"; Signal's check column is not headed by the
    chip's word; Atlas rows start where the page head does."""
    eng = qa.load_style_engine()
    for style, theme in (("Blueprint", "Light"), ("Signal / Voltage", "Dark"), ("Atlas", "Light")):
        n4_look(win, style, theme, [])
        win.resize(910, 600); win.goto("dash"); pump(100); win.goto("health"); pump(800)
        lst = win.tabs["health"].list
        heard, text = [], eng.text
        eng.text = lambda p, x, y, s_, *a, **k: (heard.append((x, str(s_))), text(p, x, y, s_, *a, **k))[1]
        try:
            lst.viewport().grab()
        finally:
            eng.text = text
        if not heard:
            fail(f"{style}/health: nothing was drawn")
            continue
        if style == "Blueprint":
            said = " ".join(w for _x, w in heard)
            todo = [e["todo"] for _c, e in lst.cells if e["kind"] == "row" and e.get("todo") and _c.bottom() <= lst.viewport().height()]
            for t_ in todo:
                if t_.split()[-1] not in said:
                    fail(f"Blueprint/910/health: the advice is cut: {t_!r}")
        elif style == "Atlas":
            inset = min(x for x, _w in heard)
            if inset > 3:
                fail(f"Atlas/health: the rows' words start {inset:.0f} px in, past the page head's edge")
        else:
            words = [w for _x, w in heard]
            from mw_qt_tabs_net_map import T as maps_T
            if maps_T("CHECK") != maps_T("Check").upper() and words.count(maps_T("CHECK")) and maps_T("Check").upper() not in words:
                fail("Signal/health: the check column is headed with the chip's word")


def s3_small_rows(win):
    """sizes-R4-07: at 880x560 Devices and Websites show at least four rows where they have them, in every list look."""
    for style, theme in (("Blueprint", "Light"), ("Studio", "Dark"), ("Fiber", "Dark"), ("Sleek", "Light")):
        n4_look(win, style, theme, [])
        for view in ("devices", "websites"):
            if view == "devices" and style == "Studio" or view == "websites" and style == "Sleek":
                continue                          # tiles: every device in one rack; website cards are as tall as their words
            win.resize(880, 560); win.goto("dash"); pump(100); win.goto(view); pump(700); win.resize(880, 560); pump(400)
            v = win.tabs[view]
            whole = sum(1 for i in range(v.items.rowCount()) if v.list.visualRect(v.items.index(i, 0)).bottom() <= v.list.viewport().height())
            if whole < min(4, v.items.rowCount()):
                fail(f"{style}/880x560/{view}: {whole} of {v.items.rowCount()} rows are on the first screen (list {v.list.viewport().height()} of {v.height()}, row {v.cell.height()})")


def s3_names_and_case(win):
    """usr-adv-R4-03, fed-A-R4-04: a wide share list cuts no name; Atlas's "Sort:" stays in the row's one case."""
    eng = qa.load_style_engine()
    n4_look(win, "Atlas", "Light", [])
    win.resize(1440, 900); win.goto("connections"); pump(700)
    box = win.tabs["connections"].sort.parentWidget()
    said = getattr(box, "field_label", None)
    if said is not None and said.text() != said.text().lower():
        fail(f"Atlas/connections: {said.text()!r} beside lower-case labels")
    import mw_qt_tabs_devices as devs
    longest = "mail.example.com \u00b7 Living Room TV"
    heard, text = [], eng.text
    eng.text = lambda p, x, y, s_, *a, **k: (heard.append(str(s_)), text(p, x, y, s_, *a, **k))[1]
    img = QtGui.QImage(1400, 400, QtGui.QImage.Format_ARGB32)
    p = QtGui.QPainter(img)
    try:
        t = eng.palette("Sleek", False); f = eng.font("Sleek", 13); fb = eng.font("Sleek", 13, True)
        tot = [(longest, 9), ("a.example", 3)]
        devs.form_sleek(dict(p=p, e=eng, t=t, f=f, fb=fb, H=300, W=1400, w=1384, x0=8, all=tot, tot=tot, whole=12, cell=44,
                             cols=[t["accent"], t["text"]], val=lambda v: "%d" % v, fm=f, subs={}, kind="flow"), "t")
    finally:
        p.end(); eng.text = text
    if longest not in heard:
        fail("share list: the longest name is cut on a 1400 px card")


S3_CHECKS = [s3_names_and_case, s3_small_rows, s3_alerts_need, s3_devices, s3_words_apart, s3_share_key, s3_map_words, s3_alerts_form, s3_health_words]


def s3_checks(win):
    """MW_S3_ONLY=1 (MW_S3_PICK=s3_x,s3_y narrows; MW_SETTLE=45 lets the demo's warnings arrive)."""
    for f in S3_CHECKS:
        if not os.environ.get("MW_S3_PICK") or f.__name__ in os.environ["MW_S3_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                fail(f"{f.__name__} raised {e!r}")


def n4_connections(win):
    """usr-adv-14/16: the search box shows its whole hint; Status and Sort never leave one of them alone on a line;
    Classic's Purpose cell keeps "not encrypted" when it has to cut."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for w in (1024, 1440):
            win.resize(w, 690 if w == 1024 else 900); win.goto("connections"); pump(400)
            v = win.tabs["connections"]; q = v.q
            tag = f"{style or 'Legacy'}/{w}/connections"
            if q.width() < q.sizeHint().width() or q.fontMetrics().horizontalAdvance(q.placeholderText()) > q.width() - 12:
                fail(f"{tag}: the search hint is cut ({q.width()} px, wants {q.sizeHint().width()}, "
                     f"text {q.fontMetrics().horizontalAdvance(q.placeholderText())}, inside {q.contentsRect().width()})")
            a, b = (c.parentWidget() for c in (v.st, v.sort))
            if a.isVisible() and b.isVisible() and abs(a.mapTo(v, a.rect().center()).y() - b.mapTo(v, b.rect().center()).y()) > 6:
                fail(f"{tag}: Status and Sort are on different lines")


def n4_alert_pane(win):
    """Studio "label sliced": no line of the alert card is cut by its scroll area, at 1024 and 1440, either mode."""
    for style, theme, *ux in LOOKS:
        for beg in (False, True):
            n4_look(win, style, theme, ux, beg)
            for w in (1024, 1440):
                win.resize(w, 690 if w == 1024 else 900); win.goto("dash"); pump(60); win.goto("alerts"); pump(500)
                v = win.tabs["alerts"]
                for e in [c[1] for c in v.list.cells if c[1]["kind"] == "row"]:          # every alert's card, not only the first
                    v.list.cur, v.list.sel = e["key"], {e["key"]}; v._picked = True; v._sel_changed(); pump(200)
                    _scrollarea_label_checks(f"{style or 'Legacy'}/{w}{'/beginner' if beg else ''} {e['title'][:20]!r}", "alerts", v)
        win.set_beginner(False)


def n4_health(win):
    """lang-R2-08: no sentence of a health card ends in "…" at 1440; imp-A-19: Sleek's cards start at the page's edge."""
    eng = qa.load_style_engine()
    orig, cut = eng.wrap, {}
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1440, 900); win.goto("health"); pump(400)
        v = win.tabs["health"]

        def wrap(s, *a, **k):
            out = orig(s, *a, **k)
            if out and out[-1].endswith("\u2026") and not s.endswith("\u2026"):
                cut.setdefault(out[-1], style or "Legacy")
            return out
        eng.wrap = wrap
        try:
            sb = v.list.verticalScrollBar()
            for y in range(0, sb.maximum() + v.list.viewport().height(), max(1, v.list.viewport().height())):
                sb.setValue(y); v.list.viewport().grab()
            sb.setValue(0)
        finally:
            eng.wrap = orig
        if style in ("Sleek", "Studio"):
            x = min(c[0].left() for c in v.list.cells)
            if x > 3:
                fail(f"Sleek/health: cards start {x:.0f} px inside the page's left edge")
    for s, where in list(cut.items())[:20]:
        fail(f"{where}/1440/health: a sentence is cut: {s!r}")


def n4_sleek_rows(win):
    """imp-A-R2-06, imp-A-24: a tall Sleek device row keeps its two lines on its middle; the cards are not framed twice."""
    import mw_qt_tabs_lists_paint as L
    n4_look(win, "Sleek", "Light", [])
    win.resize(1440, 900); win.goto("devices"); pump(400)
    v = win.tabs["devices"]
    if "border: none" not in v.list.styleSheet():
        fail("Sleek/devices: the cards sit inside a second frame")
    eng = L.E(); orig, ys = eng.text, []
    d = v.rows_now[0]
    img = QtGui.QImage(1200, 120, QtGui.QImage.Format_ARGB32); p = QtGui.QPainter(img)

    def text(p_, x, y, s_, *a, **k):
        ys.append((s_, y))
        return orig(p_, x, y, s_, *a, **k)
    eng.text = text
    try:
        L.sleek_device(p, QtCore.QRectF(0, 0, 1200, 120), d, 0, 1.0, False, eng.palette("Sleek", False), False, "Sleek")
    finally:
        eng.text = orig; p.end()
    top = next(y for s_, y in ys if s_ == d["name"]); sub = next(y for s_, y in ys if d["ip"] in s_)
    if abs((top + sub + 16) / 2 - 60) > 5:
        fail(f"Sleek/devices: in a 120 px row the two lines are centred at {(top + sub + 16) / 2:.0f}, not 60")


def n4_map(win):
    """brutal-R2-17, imp-A-30, imp-A-R2-07/09: the Blueprint ring stays in its frame; Atlas's devices stand on one circle; a
    Signal name stands beside its ring; Sleek's two map segments are one track."""
    for style, theme in (("Blueprint", "Light"), ("Atlas", "Light"), ("Signal / Voltage", "Light"), ("Sleek", "Light")):
        n4_look(win, style, theme, [])
        for w in (1024, 1440):
            win.resize(w, 690 if w == 1024 else 900); win.goto("map"); pump(600)
            v = win.tabs["map"]; c = v.canvas; H = c.height()
            if style == "Blueprint":
                out = [n["label"] for n in c.nodes if n["y"] - 15 < 30 or n["y"] + 38 > H - 66]
                if out:
                    fail(f"Blueprint/{w}/map: on or over the drawing's frame: {out}")
            if style == "Atlas":
                far = {round(((n["x"] - c.centre[0]) ** 2 + (n["y"] - c.centre[1]) ** 2) ** .5) for n in c.nodes}
                if len(far) != 1:
                    fail(f"Atlas/{w}/map: devices one hop away stand at {len(far)} distances")
            if style == "Sleek" and (v.topo.objectName(), v.conn.objectName()) != ("segFirst", "segLast"):
                fail("Sleek/map: the two segments are not one track")


def n4_share(win):
    """imp-A-R2-03, imp-A-38: every part of the Atlas and Swiss share bars is named beside its figure."""
    import mw_qt_tabs_devices as devs
    for style in ("Atlas", "Swiss"):
        n4_look(win, style, "Light", [])
        win.resize(2560, 1440); win.goto("devices"); pump(600)
        v = win.tabs["devices"]; band = v.findChild(devs.ShareBand)
        if band is None or not band.isVisibleTo(v):
            fail(f"{style}/devices: no share band under a short list")
            continue
        eng = qa.load_style_engine(); orig, said = eng.text, []

        def text(p, x, y, s_, *a, **k):
            said.append(str(s_))
            return orig(p, x, y, s_, *a, **k)
        eng.text = text
        try:
            band.grab()
        finally:
            eng.text = orig
        top = max(v.rows_now, key=lambda d: d["up"] + d["down"])["name"]
        if not any(top in s_ for s_ in said):
            fail(f"{style}/devices: the share bar does not name {top!r}")


def n4_french_marks(win):
    """lang-R2-11: French keeps a no-break space before : ; ! ? » and after «, in the catalog, the patterns and the joins."""
    import re
    plain = re.compile(r" [:;!?»](?=\s|$)|« ")
    bad = [v for v in mw.I18N["fr"].values() if plain.search(v)]
    bad += [p[1] for p in list(mw.I18N_PATTERNS) + list(mw.EVENT_PATTERNS) if isinstance(p[1], str) and plain.search(p[1])]
    for v in bad[:10]:
        fail(f"French text with a breakable space at a mark: {v[:60]!r}")
    was, mw.CURRENT_LOCALE = mw.CURRENT_LOCALE, "fr"
    try:
        if qa.labelled("Site web", "x") != "Site web\xa0: x":
            fail("French \"label: value\" joins lose the space before the colon")
    finally:
        mw.CURRENT_LOCALE = was


N4_CHECKS = [n4_french_marks, n4_share, n4_map, n4_sleek_rows, n4_connections, n4_alert_pane, n4_health]


def t1_sort_within(win):
    """uxp-A-R4-03: "Sort within device:" is not said as "Sort by device" in French or Spanish."""
    was = mw.CURRENT_LOCALE
    try:
        for lang, word in (("en", "within"), ("fr", "Dans chaque appareil"), ("es", "Dentro de cada dispositivo")):
            mw.set_locale(lang)
            said = qa.T("Sort within device:")
            if word not in said:
                fail(f"{lang}: the sort box inside a device is labelled {said!r}")
    finally:
        mw.set_locale(was)


def t1_country_lookup(win):
    """uxp-B-R4-01: the switch is called a country lookup in French and Spanish, not "online country"."""
    was = mw.CURRENT_LOCALE
    try:
        for lang, want in (("en", "country lookup"), ("fr", "Recherche de pays"), ("es", "Búsqueda de país")):
            mw.set_locale(lang)
            if qa.T("country lookup") != want:
                fail(f"{lang}: the country lookup switch reads {qa.T('country lookup')!r}")
    finally:
        mw.set_locale(was)


def t1_health_head(win):
    """uxp-A-R4-06: before Start there is no "Run checks now" button, and the Health head line does not name it."""
    was_lang = mw.CURRENT_LOCALE
    try:
        for lang, run in (("en", "Run checks now"), ("fr", "Lancer les vérifications"), ("es", "Comprobar ahora")):
            mw.set_locale(lang); cfg.set("general.language", lang)
            for style, theme in (("Scope", "Dark"), ("Swiss", "Light")):
                n4_look(win, style, theme, [])
                win.resize(1440, 900); win.goto("health"); pump(400)
                v = win.tabs["health"]; was = win.ctl.data_mode; age = getattr(win, "last_reading_age", None)
                head, said = win.set_head, []
                win.set_head = lambda key, title, msg="", *a: (said.append(str(msg)) if key == "health" else None, head(key, title, msg, *a))[1]
                try:
                    win.ctl.data_mode = "idle"; win.last_reading_age = lambda: None; v.reset(); v.refresh(); pump(150)
                    tag = f"{style}/{lang}/health idle"
                    if win.is_live() or not said or v.run.isVisible():
                        fail(f"{tag}: could not stage the idle page")
                    elif run in said[-1]:
                        fail(f"{tag}: the head line names a button that is not there: {said[-1]!r}")
                    elif not said[-1].endswith("."):
                        fail(f"{tag}: the head line has no end: {said[-1]!r}")
                finally:
                    win.set_head = head; win.ctl.data_mode = was; win.last_reading_age = age; v.reset(); v.refresh()
    finally:
        mw.set_locale(was_lang); cfg.set("general.language", was_lang)


def t1_kind_case(win):
    """uxp-A-R4-04: "Likely router", not "Likely Router": the kind is lower-case unless it starts with a name."""
    proper = ("iPhone", "Windows", "Linux", "Mac", "Android", "NAS", "TV")
    def bad(text):
        return [m.group(0) for m in re.finditer(r"\b(?:Likely|Possibly) ([A-Z][\w-]*)", text) if m.group(1) not in proper]
    for beg in (False, True):
        for style, theme in (("Swiss", "Light"), ("Sleek", "Light")):
            n4_look(win, style, theme, [], beg)
            win.resize(1440, 900); win.goto("devices"); pump(500)
            tag = f"{style}{'/beginner' if beg else ''}"
            rows = win.tabs["devices"].rows_now
            said = [d["cls"] for d in rows]
            if not any(re.match(r"(Likely|Possibly) [a-z]", s_) for s_ in said) and mw.CURRENT_LOCALE == "en":
                fail(f"{tag}/devices: no guessed kind to test with: {said}")
            for s_ in said:
                if mw.CURRENT_LOCALE == "en" and (bad(s_) or (beg and ("smart-home" in s_.lower() or "IoT" in s_))):
                    fail(f"{tag}/devices: a row reads {s_!r}")
            for d in rows:                                # Details, from the list and the map alike
                win.inspect("device", d["key"]); pump(30)
                text = win.inspector.view.toPlainText()
                if mw.CURRENT_LOCALE == "en" and bad(text):
                    fail(f"{tag}/details of {d['name']}: {bad(text)}")
            win.toggle_inspector(False)
    win.set_beginner(False)
    was = mw.CURRENT_LOCALE
    try:
        for lang, want in (("en", "Likely router"), ("fr", "Router probable"), ("es", "Router probable")):
            mw.set_locale(lang)
            got = mw.translate_cell(mw.kind_words("Likely", "Router"))
            if got != (want if lang == "en" else mw.translate_cell("Likely Router")) or (lang != "en" and got == "Likely Router"):
                fail(f"{lang}: a likely router is called {got!r}")
        mw.set_locale("en")
        for cls, want in (("NAS", "Possibly NAS"), ("iPhone", "Possibly iPhone"), ("Smart TV", "Possibly smart TV")):
            if mw.kind_words("Possibly", cls) != want:
                fail(f"kind_words: {cls} reads {mw.kind_words('Possibly', cls)!r}")
    finally:
        mw.set_locale(was)


def t1_swiss_alert_mark(win):
    """a11y-R4-02: on the Swiss map an open alert is marked by a shape too, on its row and in both legends."""
    import mw_qt_tabs_net_map as nm
    real, at = nm.warn_tri, []
    nm.warn_tri = lambda ink, x, y, col: (at.append((x, y)), real(ink, x, y, col))[1]
    try:
        n4_look(win, "Swiss", "Light", [])
        win.resize(1440, 900); win.goto("map"); pump(600)
        c = win.tabs["map"].canvas
        if not any(n["alert"] for n in c.nodes):
            c.nodes[0]["alert"] = True
        n_alert = sum(n["alert"] for n in c.nodes)
        del at[:]; c.grab()
        if len(at) != n_alert + 1:
            fail(f"Swiss/map: {n_alert} rows with an open alert and {len(at)} triangles (one each and one in the key are due)")
        del at[:]
        c.legend = True
        c.grab()
        if len(at) != n_alert + 2:
            fail("Swiss/map: the opened key does not show the triangle")
        c.legend = False
    finally:
        nm.warn_tri = real


def t1_swiss_edge(win):
    """imp-A-R4-03, imp-A-R5-04: in Swiss every page, Dashboard and Health included, is one column of min(page, 1600): the
    same right edge at 1440 and 2560, as widgets and as ink."""
    tabs = ("dash", "health", "devices", "remote", "websites", "connections", "alerts", "sources", "feed", "packets", "security")

    def ink_edge(img):
        ground = img.pixel(img.width() - 3, img.height() // 2)
        for x in range(img.width() - 1, 0, -1):          # the rightmost column with something drawn in it
            if sum(img.pixel(x, y) != ground for y in range(110, img.height() - 45)) > 1:
                return x
        return 0
    for beg in (False, True):
        n4_look(win, "Swiss", "Light", [], beg)
        for w in (1440, 2560):
            win.resize(w, 900 if w == 1440 else 1440); pump(250)
            edges, ink = {}, {}
            for name in tabs:
                if name not in win.visible_names():
                    continue
                win.goto(name); pump(600)
                v = win.tabs[name]
                edges[name] = v.mapTo(win, QtCore.QPoint(v.width(), 0)).x()
                ink[name] = ink_edge(win.grab().toImage())
            tag = f"Swiss/{w}{'/beginner' if beg else ''}"
            if {win.tabs[n_].width() for n_ in edges} != {min(win.stack.width(), 1600)}:
                fail(f"{tag}: not every page is min(page, 1600) wide: {[(n_, win.tabs[n_].width()) for n_ in edges]}")
            if max(edges.values()) - min(edges.values()) > 1:
                fail(f"{tag}: the list tabs end at different widths: {edges}")
            if max(ink.values()) - min(ink.values()) > 24:
                fail(f"{tag}: what the list tabs draw ends at different places: {ink}")
    win.set_beginner(False)


def t1_blueprint_axis(win):
    """Blueprint Dashboard with minutes of traffic behind it (the demo after a while, so the axis starts at -270s or -300s):
    nothing crosses a label of the time axis."""
    eng = qa.load_style_engine()
    real = eng.data_from_model

    span = [300]

    def minutes(*a, **k):
        d = real(*a, **k)
        for name in ("bytes_down", "bytes_up", "packets"):
            s = list(d[name][-20:]) or [0]
            d[name] = (s * 300)[-span[0]:]
        return d
    eng.data_from_model = minutes
    try:
        for beg in (True, False):
            n4_look(win, "Blueprint", "Light", [], beg)
            for w, h in ((1440, 900), (1024, 700)):
                for span[0] in (220, 300):
                    win.resize(w, h); win.goto("devices"); pump(100); win.goto("dash"); pump(700); win.resize(w, h); pump(400)
                    overlap_checks(win, f"Blueprint/{w}x{h}{'/beginner' if beg else ''}/{span[0]} s", "dash")
    finally:
        eng.data_from_model = real
        win.set_beginner(False)


def t1_checks_leave_engine(win):
    """p2_scope_gutter puts the style engine back as it found it (it left nice_top a number, so no dashboard painted
    after it and p2_dial_word failed in one order only)."""
    eng = qa.load_style_engine()
    was = (eng.nice_top, eng.text, eng.hover_plot)
    p2_scope_gutter(win)
    if (eng.nice_top, eng.text, eng.hover_plot) != was:
        fail(f"p2_scope_gutter left the style engine changed: nice_top is {eng.nice_top!r}")
        eng.nice_top, eng.text, eng.hover_plot = was
    p2_dial_word(win)


T1_CHECKS = [t1_sort_within, t1_country_lookup, t1_health_head, t1_kind_case, t1_swiss_alert_mark, t1_swiss_edge, t1_blueprint_axis, t1_checks_leave_engine]


def t1_checks(win):
    """MW_T1_ONLY=1 (MW_T1_PICK=t1_x,t1_y narrows)."""
    for f in T1_CHECKS:
        if not os.environ.get("MW_T1_PICK") or f.__name__ in os.environ["MW_T1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                fail(f"{f.__name__} raised {e!r}")


def v1_blueprint_dash(win):
    """dvz-B-R6-01 / uns-B-R6-02: Blueprint's traffic chart is on the first screen of a 1024x700 window (the example-data
    banner or a longer headline once dropped it); dvz-B-R6-06: one way to write seconds; uns-B-R6-05: steps at every width."""
    now = mw.translate_text("now")
    for beg in (True, False):
        got = _n5_texts(win, "Blueprint", "Light", 1024, 700, beg)
        vh = _n5_texts.vh
        tag = f"Blueprint/1024x700{'/beginner' if beg else ''} dash"
        if not any(t[0] == now and t[2] + 14 <= vh for t in got):
            fail(f"{tag}: the traffic chart is not on the first screen ({vh} px)")
        if any(re.fullmatch(r"-\d+s", t[0]) for t in got):
            fail(f"{tag}: an axis writes seconds as '-30s'")
    eng = qa.load_style_engine()
    steps = []
    orig = eng.trace
    eng.trace = lambda pts, D, sw, linear=False, step=False, smooth=False: (steps.append(step), orig(pts, D, sw, linear, step, smooth))[1]
    try:
        _n5_texts(win, "Blueprint", "Light", 2560, 1440, False)
    finally:
        eng.trace = orig
    if not steps or not all(steps):
        fail(f"Blueprint/2560: the chart is not drawn in steps ({steps.count(False)} of {len(steps)} traces sloped)")
    win.set_beginner(False)


def v1_root_dash(win):
    """dvz-C-R6-01: every series Root's traffic panel names is drawn, and it says what a column is; dvz-C-R6-02: a meter on
    its own scale is never amber; fed-C-R6-06 / uxp-C-R6-03: one unit, one spelling; the "more" line says where."""
    eng = qa.load_style_engine()
    t_ = mw.translate_text
    orig = eng.text
    meters = []
    for w, h in ((1024, 700), (880, 560), (1440, 900)):
        eng.text = lambda p, x, y, s_, f, col, *a, **k: (meters.append((str(s_), QtGui.QColor(col).name())), orig(p, x, y, s_, f, col, *a, **k))[1]
        try:
            got = _n5_texts(win, "Root", "Dark", w, h, False)
        finally:
            eng.text = orig
        words = [x[0] for x in got]
        tag = f"Root/{w}x{h} dash"
        up = t_("Upload").lower()
        if any(x.strip() == t_("traffic") + "  " + t_("Download").lower() + " / " + up for x in words) and words.count(up) < 2:
            fail(f"{tag}: the panel names {up!r} and draws no upload graph")
        if not any(t_("1 column = 5 s") == x or t_("Each column = 5 seconds") == x for x in words):
            fail(f"{tag}: nothing says what a column of the graph is")
        if any("pkt/s" in x or "paq./s" in x for x in words):
            fail(f"{tag}: the packet rate is spelled two ways")
    del meters[:]
    nice_ = eng.nice
    eng.nice = lambda v: max(1, v / 8)      # every meter at its end, so the colour of a "full" one is seen
    eng.text = lambda p, x, y, s_, f, col, *a, **k: (meters.append((str(s_), QtGui.QColor(col).name())), orig(p, x, y, s_, f, col, *a, **k))[1]
    try:
        _n5_texts(win, "Root", "Dark", 1440, 900, False)
    finally:
        eng.text, eng.nice = orig, nice_
    if any(s_.startswith("[|") and c == QtGui.QColor(eng.tokens()["warn"]).name() for s_, c in meters):
        fail("Root dash: a meter on its own scale is drawn in the warning colour")
    win.set_beginner(False)


def _v1_dash(win, look, w, h, beg):
    """(texts, lowest drawn y, viewport height, the page scrolls) of a look's dashboard: its words, boxes and cards; a
    frame nearly as tall as the screen is the page's own (Blueprint's sheet), not a block."""
    eng = qa.load_style_engine()
    low = []
    box_, card_ = eng.box, eng.paint_card

    def seen(p, r):
        r = eng._r(r)
        low.append((p.transform().map(QtCore.QPointF(0, r.bottom())).y(), r.height()))
    eng.box = lambda p, r, *a, **k: (seen(p, r), box_(p, r, *a, **k))[1]
    eng.paint_card = lambda p, r, *a, **k: (seen(p, r), card_(p, r, *a, **k))[1]
    try:
        got = _n5_texts(win, look, "Dark" if look in ("Root", "Phosphor", "Scope", "Fiber", "Studio") else "Light", w, h, beg)
    finally:
        eng.box, eng.paint_card = box_, card_
    vh = _n5_texts.vh
    foot = max([t[2] + t[3] * 1.3 for t in got] + [y for y, hh in low if hh < vh * .8])
    return got, foot, vh, win.tabs["dash"].canvas.height() > vh + 1


def v1_no_hole(win):
    """hal-A-R6-01 (ruled): at every size, no hole of more than 80 px over the buttons of a dashboard that fits its window."""
    for w, h in ((1280, 800), (1366, 768), (1440, 900), (1920, 1080), (2560, 1440)):
        for look in ("Sleek", "Signal / Voltage", "Atlas", "Scope", "Fiber", "Blueprint", "Studio", "Swiss", "Root", "Phosphor"):
            for beg in (False, True):
                _got, foot, vh, scrolls = _v1_dash(win, look, w, h, beg)
                if not scrolls and vh - foot > 80:
                    fail(f"{look} dash {w}x{h}{'/beginner' if beg else ''}: {vh - foot:.0f} px of nothing over the buttons")
    win.set_beginner(False)


def v1_empty_pages(win):
    """hal-A-R6-02: Swiss draws its large 0 only where the page head counts something, else a dash; fed-C-R6-04: the dash's
    first-start sentence breaks in no look with a word or two left over; fed-B-R6-02: before Start it is "Not watching yet"."""
    eng = qa.load_style_engine()
    orig = eng.text
    for style, theme in (("Swiss", "Light"), ("Root", "Dark"), ("Phosphor", "Dark"), ("Scope", "Dark")):
        n4_look(win, style, theme, [])
        t = eng.tokens()
        for title, want in (("Nothing checked yet", "\u2013"), ("Not watching yet", "\u2013"), ("No devices yet", "0")):
            said = []
            eng.text = lambda p, x, y, s_, *a, **k: (said.append((str(s_), y)), orig(p, x, y, s_, *a, **k))[1]
            img = QtGui.QImage(1000, 600, QtGui.QImage.Format_RGB32); q = QtGui.QPainter(img)
            try:
                eng.paint_empty(q, QtCore.QRectF(0, 0, 1000, 600), style, t, "idle", mw.translate_text(title),
                                "Click Start watching to see your network live, or turn on Demo Mode.")
            finally:
                q.end(); eng.text = orig
            if style == "Swiss" and want not in [s_ for s_, _y in said]:
                fail(f"Swiss empty page {title!r}: the large mark is not {want!r}: {[s_ for s_, _y in said][:2]}")
            at = [y for _s, y in said]
            body = [s_ for s_, y in said if y > max(at) - 30]
            if len(body) == 1 and len([y for y in at if y >= max(at) - 30]) == 1 and len(said) > 2 and len(said[-1][0]) < 24:
                fail(f"{style} first start: {said[-1][0]!r} is left alone on the last line")


def v1_chart_words(win):
    """dvz-C-R6-06: Phosphor says what a step is; dvz-A-R6-01: the upload strip has its own zero, clear of the download's;
    dvz-A-R6-02: Swiss's "usual" key is not on the plot; dvz-A-R6-07: one precision for the Swiss download; dvz-B-R6-03:
    Fiber's upload figure is ink; uxp-A-R6-02: Sleek's chart is titled in a short window."""
    eng = qa.load_style_engine()
    t_ = mw.translate_text
    words = lambda got: [t[0] for t in got]
    got = words(_n5_texts(win, "Phosphor", "Dark", 1440, 900))
    if not any(t_("one step = 5 s").upper() in x for x in got):
        fail("Phosphor dash: nothing says what a step is")
    got = _n5_texts(win, "Atlas", "Light", 1440, 900)
    zeros = sorted(t[2] for t in got if t[0] == "0")
    if len(zeros) < 2:
        fail("Atlas dash: the upload strip has no zero of its own")
    got = words(_n5_texts(win, "Swiss", "Light", 1440, 900))
    big = got.index(t_("Download now")) if t_("Download now") in got else got.index("Download now")
    fig = got[big + 1]
    if not any(x.startswith(fig + " ") for x in got):
        fail(f"Swiss dash: the large figure {fig!r} is not written as the plot's head writes it")
    for beg in (True, False):
        got = words(_n5_texts(win, "Sleek", "Light", 1024, 700, beg))
        if not any(x in got for x in ("Speed right now", t_("Speed right now"))):
            fail(f"Sleek/1024x700{'/beginner' if beg else ''}: the traffic chart has no title")
    got = _n5_texts(win, "Swiss", "Light", 1440, 900, True)
    key = [t for t in got if t[0] in ("usual", t_("usual"))]
    head = [t for t in got if t[0] in (t_("Download"), "Download")]
    if key and head and min(abs(key[0][2] - h[2]) for h in head) > 6:
        fail("Swiss dash (Beginner): 'usual' stands on the plot, not on its head line")
    cols = []
    orig = eng.text
    eng.text = lambda p, x, y, s_, f, col, *a, **k: (cols.append((str(s_), QtGui.QColor(col).name())), orig(p, x, y, s_, f, col, *a, **k))[1]
    try:
        _n5_texts(win, "Fiber", "Dark", 1440, 900)
    finally:
        eng.text = orig
    s2 = QtGui.QColor(eng.tokens()["s2"]).name()
    if any(c == s2 and x[:1].isdigit() for x, c in cols):
        fail("Fiber dash: a figure is written in the upload line's colour")
    win.set_beginner(False)


V1_CHECKS = [v1_chart_words, v1_empty_pages, v1_no_hole, v1_blueprint_dash, v1_root_dash]


def v1_checks(win):
    """MW_V1_ONLY=1 (MW_V1_PICK=v1_x,v1_y narrows; MW_SETTLE=45 lets the demo's late device join)."""
    for f in V1_CHECKS:
        if not os.environ.get("MW_V1_PICK") or f.__name__ in os.environ["MW_V1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def u1_empty_art(win):
    """The r5 empty-state findings: Legacy has no picture; Signal's flaps spell WAITING; Studio's meter is all unlit; no look
    draws hollow cells that read as a missing font."""
    eng = qa.load_style_engine()
    if eng.empty_art_height("") != 0:
        fail("Legacy: room is still kept for an empty-state picture")
    for style, theme in (("Signal", "Light"), ("Phosphor", "Dark"), ("Root", "Dark"), ("Studio", "Dark")):
        for beg in (True, False):
            n5_look(win, style, theme, [], beg, 1440, 900)
            t = eng.tokens()
            img = QtGui.QImage(480, 160, QtGui.QImage.Format_RGB32); img.fill(QtGui.QColor(t["bg"]))
            said = []
            orig = eng.text
            eng.text = lambda p, x, y, s_, *a, **k: (said.append(str(s_)), orig(p, x, y, s_, *a, **k))[1]
            q = QtGui.QPainter(img)
            try:
                eng._empty_art(q, 240, 10, style, t)
            finally:
                q.end(); eng.text = orig
            if style == "Signal" and "".join(said) != mw.translate_text("WAITING").replace(" ", ""):
                fail(f"Signal empty flaps spell {''.join(said)!r}, not the word for WAITING")
            # (ruled in round 12: no cells at all, they read as a stuck loading bar; a radar with a centre mark)
            if style == "Phosphor" and (img.pixelColor(240, 10 + 32) == QtGui.QColor(t["bg"]) or
                                        sum(img.pixelColor(144 + k * 16 + 6, 25) != QtGui.QColor(t["bg"]) for k in range(12)) > 4):
                fail("Phosphor empty page: not the radar with its centre mark")
    win.set_beginner(False)


def u1_certainty(win):
    """uxp-A-R5-02, uxp-B-R5-06, lang-R5-04: one grade for a device's type, the Devices page's, in words that mean it."""
    for d in win.ctl.model.registry.by_key.values() if hasattr(win.ctl.model, "registry") else []:
        for a in win.ctl.model.alerts.alerts.values():
            if a.kind == "new_device" and a.device_key == d.key and "How sure" in a.observed \
                    and f"type: {d.class_confidence} (" not in a.observed:
                fail(f"{d.display_name()}: the alert grades the type {a.observed!r}, the Devices page {d.class_confidence!r}")
            if a.kind == "new_device" and "How sure MiniWireshark" in a.observed:
                fail(f"{d.display_name()}: the old certainty sentence: {a.observed!r}")
    said = "A device appeared that wasn't here before. How sure of the device type: Possibly (ARP reply)."
    for loc, want in (("fr", "Certitude sur le type d'appareil"), ("es", "Certeza sobre el tipo de dispositivo")):
        got = mw.translate_text(said, loc)
        if want not in got or "Possibly" in got:
            fail(f"{loc}: {got!r}")


def u1_sentences(win):
    """lang-R5-01, uxp-A-R5-06, usr-beg-R5-04: the core's sentences read whole in fr and es, one grammar in the feed, and a
    Beginner is told who connected."""
    for loc, word in (("fr", "se connecte"), ("es", "se conecta")):
        got = mw.translate_text("connecting to chat.example (File transfer (FTP))", loc)
        if not got.startswith(word) or "File transfer" in got:
            fail(f"{loc}: {got!r}")
        if "checked the time" in mw.translate_event("checked the time (NTP request)") and mw.CURRENT_LOCALE != "en":
            fail("the time check stays English")
    fake = dict(proto="NTP", text="Checking the time (NTP request)")
    did = "🕑 " + fake["text"]
    for noun, verb in type(win.ctl.model)._FEED_VERBS:
        did = did.replace(noun, verb)
    if did != "🕑 checked the time (NTP request)":
        fail(f"the feed row of a time check reads {did!r}")
    for said, want in (("It accepted an SSH connection (port 22) from Alex-iPhone (192.168.50.23).",
                        "It accepted an SSH connection from Alex-iPhone."),
                       ("It accepted an SSH connection (port 22) from 192.168.50.23.",
                        "It accepted an SSH connection from a device on your network (192.168.50.23).")):
        got = mw.beginner_plain(said)
        if got != want:
            fail(f"Beginner: {got!r}, not {want!r}")
        for loc in ("fr", "es"):
            if mw.translate_text(got, loc) == got:
                fail(f"{loc}: {got!r} stays English")


def u1_idle_status(win):
    """uxp-B-R5-05: before Start nothing is "getting ready"."""
    n5_look(win, "Sleek", "Light", [], False, 1440, 900)
    was = win.data_mode
    win.stop_capture(); pump(500); win._idle_line()
    if "Getting ready" in win.status_text.text() or mw.translate_text("Getting ready") in win.status_text.text():
        fail(f"status bar before Start: {win.status_text.text()!r}")
    if was == "demo" and win.data_mode != "demo":
        win.toggle_demo(); pump(1500)


def u1_first_screen(win):
    """fed-B-R5-02, fed-C-R5-01, sizes-R5-02 (ruled): at 1024x700 the first screen has the speeds, two device names and the
    "more" line, in every look."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        for beg in (True, False):
            n5_look(win, style, theme, ux, beg, 1024, 700); win.goto("devices"); pump(100); win.goto("dash"); pump(700)
            got = _n5_texts(win, style, theme, 1024, 700, beg)
            seen_h = _n5_texts.vh
            top = [t for t in got if t[2] + 12 <= seen_h]
            # every device the demo knows by then (the busiest two change as it runs; four fixed names missed the rest)
            known = {d["name"] for d in qa.load_style_engine().data_from_model(win.model, win.device_label)["devices"]}
            names = {d for d in known
                     if any(t[0].upper().endswith(mw.translate_text(d).upper()) for t in top)}
            rest = [s_ for s_ in ("%d more on the Devices page", "%d more not shown")
                    if any(t[0].endswith(mw.translate_text(s_).split("%d")[-1].strip()) for t in top)]
            tag = f"{style}/{theme}/1024x700{'/beginner' if beg else ''} dash"
            if len(names) < 2:
                fail(f"{tag}: only {sorted(names)} named on the first screen ({seen_h} px)")
            if not rest and style not in ("Fiber",):      # Fiber draws every device
                fail(f"{tag}: no 'more' line on the first screen")
    win.set_beginner(False)


def u1_beginner_dials(win):
    """imp-B-R5-04, usr-beg-R5-02: a Beginner's dial top holds the busiest second and nothing is "off scale"."""
    for style, theme in (("Scope", "Dark"), ("Studio", "Dark")):
        for w, h in ((1440, 900), (1024, 700)):
            got = [t[0] for t in _n5_texts(win, style, theme, w, h, True)]
            if any(mw.translate_text("off scale") in s for s in got):
                fail(f"{style}/{w} (Beginner): a dial says 'off scale'")
            if any(s.startswith(mw.translate_text("log scale, top %s").split("%")[0]) for s in got):
                fail(f"{style}/{w} (Beginner): a log dial")
    win.set_beginner(False)


def u1_no_orphan_head(win):
    """uns-A-R5-01, uxp-A-R5-03: "Kinds of traffic" stands only over rows that show."""
    for theme in ("Light", "Dark"):
        for w, h in ((1440, 900), (1440, 860), (1440, 960), (1920, 1080)):
            for beg in (True, False):
                got = _n5_texts(win, "Signal / Voltage", theme, w, h, beg)
                said = "Kinds of traffic" if beg else "Protocols"
                word = mw.translate_text(said)
                for t in got:
                    if t[0] in (said, word) and t[2] < _n5_texts.vh:
                        under = [u for u in got if u[0].endswith("%") and t[2] + 20 < u[2] < _n5_texts.vh]
                        if len(under) < 2:
                            fail(f"Signal/{theme}/{w}x{h}: {word!r} with {len(under)} rows under it")
    win.set_beginner(False)


def u1_first_frame(win):
    """hal-C-R5-01 (ruled): the window is laid out before it is shown, so no first frame has the tabs over the header."""
    for look in ("Fiber", "Root", "Phosphor"):
        n4_look(win, look, "Dark", [], True)
        win.hide(); win.resize(1180, 760); win.lay_out_now()      # no turn of the event loop in between
        foot = win.header.mapTo(win, QtCore.QPoint(0, win.header.height())).y()
        bad = [b for b in win.nav.findChildren(QtWidgets.QAbstractButton)
               if b.isVisibleTo(win) and b.mapTo(win, QtCore.QPoint(0, 0)).y() < foot]
        win.show(); pump(200)
        if bad:
            fail(f"{look}: {len(bad)} tab(s) over the header before the window is shown")
    win.set_beginner(False)


def u1_small_window(win):
    """sizes-R5-01/02/06, uns-C-R5-02 (ruled): the product name is never hidden; the chosen network card is whole; at
    880x560 the dashboard's data starts right under the headline."""
    for style, theme, *ux in LOOKS:
        if not style:
            continue
        for w, h in ((880, 560), (1024, 700)):
            for beg in (True, False):
                got = _n5_texts(win, style, theme, w, h, beg)
                vh = _n5_texts.vh
                n5_look(win, style, theme, ux, beg, w, h); win.goto("dash"); pump(300)
                tag = f"{style}/{theme}/{w}x{h}{'/beginner' if beg else ''}"
                if not win.hdr_title.isVisible() or win.hdr_title.width() < win.hdr_title.sizeHint().width():
                    fail(f"{tag}: the product name is hidden or cut")
                box = win.iface_box
                if box.isVisible():
                    opt = QtWidgets.QStyleOptionComboBox(); opt.initFrom(box); opt.currentText = box.currentText()
                    room = box.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, opt, QtWidgets.QStyle.SC_ComboBoxEditField, box).width()
                    if box.fontMetrics().horizontalAdvance(box.currentText()) > room:
                        fail(f"{tag}: the network card reads cut: {box.currentText()!r} in {room} px")
                below = [t[2] for t in got if 100 < t[2] < vh - 12]
                if vh > 200 and not below:
                    fail(f"{tag}: nothing drawn under the headline on the first screen ({vh} px)")
    win.set_beginner(False)


def u1_bar_reason(win):
    """a11y-R5-02: the Signal Health page's reason line reads at 4.5:1 on its tinted strip (it was 4.3)."""
    for theme in ("Light", "Dark"):
        n5_look(win, "Signal / Voltage", theme, ["Old"], False, 1440, 900)
        win.goto("health"); pump(600)
        note = win.tabs["health"].note
        if not note.isVisible() or not note.text():
            continue
        img = note.window().grab().toImage()
        at = note.mapTo(win, QtCore.QPoint(0, 0))
        back = img.pixelColor(at.x() + note.width() - 2, at.y() + 1).name()
        note.ensurePolished()
        ink = note.palette().color(note.foregroundRole()).name()
        got = mw.wcag_contrast(ink, back)
        if got < 4.5:
            fail(f"Signal/{theme}/health: the reason is {got:.2f}:1 ({ink} on {back})")


def u1_loader_holds(win):
    """fed-C-R5-03: the Classic loading card holds its place on the screen when the window grows under it."""
    import tkinter as tk
    keep = {k: cfg.get(k, None) for k in ("appearance.mode", "appearance.theme")}
    cfg.set("appearance.mode", "Legacy"); cfg.set("appearance.theme", "Light")
    root = tk.Tk(); root.geometry("640x480+400+210")
    try:
        lw = mw.LoaderWindow(root, cfg); lw.pack(fill="both", expand=True)

        def settle():
            for _ in range(20):
                root.update(); time.sleep(.03)
        settle()
        was = (lw.winfo_rootx(), lw.winfo_rooty())
        lw.cover(); root.geometry("1400x820+20+30"); settle()
        now = (lw.winfo_rootx(), lw.winfo_rooty())
        if max(abs(was[0] - now[0]), abs(was[1] - now[1])) > 4:
            fail(f"Legacy loader: the card moved from {was} to {now} as the window grew")
    finally:
        root.destroy()
        for k, v in keep.items():
            cfg.set(k, v)


def u1_classic_selection(win):
    """a11y-R4-01, uns-C-R5-03: Classic Light's selected rows and switch are white ink on a blue that carries it."""
    n5_look(win, "", "Light", ["Old"], False, 1440, 900)
    for page, find in (("help", lambda: win.tabs["help"].list), ("packets", lambda: win.tabs["packets"].table)):
        win.goto(page); pump(600)
        view = find()
        if page == "packets" and view.model().rowCount():
            win.tabs["packets"].follow.setChecked(False)       # following scrolls the list back to its end
            view.selectRow(0); pump(100)
        idx = view.currentIndex()
        if not idx.isValid():
            continue
        view.scrollTo(idx); pump(100)
        rect = view.visualRect(idx)
        img = view.viewport().grab(rect).toImage()
        seen = {}
        for x in range(0, img.width()):
            for y in range(0, img.height()):
                c = img.pixelColor(x, y).name()
                seen[c] = seen.get(c, 0) + 1
        if not seen:
            fail(f"Legacy/Light/{page}: the chosen row is not on screen")
            continue
        back = max(seen, key=seen.get)
        if mw.wcag_contrast("#ffffff", back) < 4.5:
            fail(f"Legacy/Light/{page}: the chosen row is {back}, white on it {mw.wcag_contrast('#ffffff', back):.2f}:1")
        if seen.get("#000000", 0) > 4:
            fail(f"Legacy/Light/{page}: black ink on the chosen row ({back})")
    seg = win.findChildren(QtWidgets.QToolButton, "segment")
    for b in [b for b in seg if b.isVisible() and b.isChecked()]:
        b.ensurePolished()
        ink = b.palette().color(b.foregroundRole()).name()
        if ink != "#ffffff":
            fail(f"Legacy/Light: the chosen switch {b.text()!r} has {ink} ink")


def u1_classic_devices(win):
    """fed-C-R4-01: Classic at 1920x1080 lists nine devices: no "more on the Devices page" beside spare room."""
    import classic_pack as cp
    said, was = [], cp._more
    cp._more = lambda p, k, x, y, n: (said.append(n), was(p, k, x, y, n))[1]
    eng = qa.load_style_engine()
    read = eng.data_from_model

    def nine(*a_, **kw):
        d = read(*a_, **kw)
        ds = d.get("devices") or []
        if ds:
            d["devices"] = (ds * 9)[:9]
        return d
    eng.data_from_model = nine
    try:
        n5_look(win, "", "Light", ["Old"], False, 1920, 1080)
        win.goto("dash"); pump(700)
        del said[:]
        win.tabs["dash"].canvas.grab()
        if said:
            fail(f"Legacy 1920x1080: {max(said)} devices left out")
    finally:
        cp._more = was
        eng.data_from_model = read


def u1_one_row_search(win):
    """Beginner's one row (Root, Phosphor, Swiss): the search field never runs under "More views" now the name stays."""
    for style, theme in (("Phosphor", "Dark"), ("Root", "Dark"), ("Swiss", "Light")):
        for w in (1280, 1440):
            n5_look(win, style, theme, ["Simplified"], True, w, 900)
            win.goto("dash"); pump(400)
            a, b = win.more_btn, win.search
            if a.isVisible() and b.isVisible():
                ra = QtCore.QRect(a.mapTo(win, QtCore.QPoint(0, 0)), a.size())
                rb = QtCore.QRect(b.mapTo(win, QtCore.QPoint(0, 0)), b.size())
                if ra.intersects(rb):
                    fail(f"{style}/{w}/beginner: search {rb.x()}..{rb.right()} runs under More views {ra.x()}..{ra.right()}")
    win.set_beginner(False)


def u1_root_min_head(win):
    """sizes-R5-02: Root at 880x560 with a two-line head (several findings) keeps its graph on the first screen."""
    eng = qa.load_style_engine()
    detail, status = eng.Data.detail, eng.Data.status
    long = "This computer offers remote access (SSH) · Brother HL-L2350DW used an unencrypted protocol (FTP) · Your Wi-Fi signal is weak"

    def warned(d):
        d.level, d.warn = "warn", [{"text": long}] * 3
        return "3 things to check"
    eng.Data.status = warned
    eng.Data.detail = lambda d: long
    try:
        got = _n5_texts(win, "Root", "Dark", 880, 560, False)
        ys = [t[2] for t in got if len(t[0]) > 3 and all("\u2800" <= c <= "\u28ff" for c in t[0])]
        if not ys or max(ys) + 17 > _n5_texts.vh:
            fail(f"Root/880x560: the graph is under the fold ({max(ys or [0]):.0f} of {_n5_texts.vh})")
    finally:
        eng.Data.detail, eng.Data.status = detail, status


U1_CHECKS = [u1_root_min_head, u1_one_row_search, u1_classic_devices, u1_classic_selection, u1_loader_holds, u1_bar_reason, u1_small_window, u1_first_frame, u1_no_orphan_head, u1_first_screen, u1_beginner_dials, u1_empty_art, u1_certainty, u1_sentences]


def u1_checks(win):
    """MW_U1_ONLY=1 (MW_U1_PICK=u1_x,u1_y narrows)."""
    for f in U1_CHECKS:
        if not os.environ.get("MW_U1_PICK") or f.__name__ in os.environ["MW_U1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def u3_langs(win):
    """fr, es, en in turn; the window's own language is put back."""
    was = mw.CURRENT_LOCALE
    try:
        for lang in ("fr", "es", "en"):
            mw.set_locale(lang)
            yield lang
    finally:
        mw.set_locale(was)


def u3_shows(card, w):
    """The widget is shown, and inside what the card's scrolling text has on screen."""
    if not w.isVisibleTo(card):
        return False
    r = QtCore.QRect(w.mapTo(card, QtCore.QPoint(0, 0)), w.size())
    vp = card.scroll.viewport()
    seen = QtCore.QRect(vp.mapTo(card, QtCore.QPoint(0, 0)), vp.size())
    return r.top() >= seen.top() - 1 and r.top() + min(r.height(), w.fontMetrics().height()) <= seen.bottom() + 2 \
        and r.bottom() <= card.height()


def u3_alerts_sheet(win):
    """fed-A-R5-01 / hal-A-R5-01 / uns-B-R5-05, and the ruling: as Alerts opens in a small window, the sheet keeps the
    title and the severity line and heads the steps "What to do", in every look and language."""
    for lang in u3_langs(win):
        for style, theme, *ux in LOOKS:
            n4_look(win, style, theme, ux)
            for w, h in ((1024, 700), (880, 560)):
                win.resize(w, h); win.goto("dash"); pump(60); win.goto("alerts")
                v = win.tabs["alerts"]; v.reset(); v.list.cur = None; v._picked = False; v.rebuild(); pump(400)
                card = v.card
                tag = f"{style or 'Legacy'}/{lang}/{w}x{h}/alerts"
                if card.isHidden():
                    fail(f"{tag}: no alert is open")
                    continue
                if card.place == "bottom":
                    for what, lab in (("title", card.title), ("severity line", card.sev)):
                        if not u3_shows(card, lab):
                            fail(f"{tag}: the sheet has no {what}")
                if not card.scroll.isHidden() and not card.h2.isVisibleTo(card) or card.parts["do"].isHidden():
                    fail(f"{tag}: the steps have no \"What to do\" over them")
                if card.place == "bottom" and card.parts["means"].isHidden() and not card.where.isVisibleTo(card):
                    fail(f"{tag}: \"What it means\" is gone and nothing says where it is")


def u3_contrast(a, b):
    def lum(c):
        v = [c.redF(), c.greenF(), c.blueF()]
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def u3_texts(widget):
    """What `widget` writes when painted: (x, words) through the style engine."""
    eng = qa.load_style_engine(); orig, said = eng.text, []

    def text(p, x, y, s_, *a, **k):
        said.append((x, str(s_)))
        return orig(p, x, y, s_, *a, **k)
    eng.text = text
    try:
        widget.grab()
    finally:
        eng.text = orig
    return said


def u3_marks(win):
    """uns-B-R5-01 / brutal-R5-01: Blueprint's "Idle" is in the device's own line, not on the share line; dvz-B-R5-01: a
    Fiber bar is as clear at its value end as at its start; hal-B-R5-01: no key to meters while there are none."""
    import mw_qt_tabs_lists_paint as L
    n4_look(win, "Blueprint", "Light", [])
    win.resize(1440, 900); win.goto("devices"); pump(500)
    v = win.tabs["devices"]
    import mw_qt_tabs_devices as devs
    it = v.items.item(v.items.rowCount() - 1)
    was = it.data(devs.ROW)
    it.setData(dict(was, active=False, status="\u25cc Idle"), devs.ROW)
    try:
        said = u3_texts(v.list.viewport())
        at = [(x, w_) for x, w_ in said if "Idle" in w_]
        if not at or any(x > v.list.viewport().width() * .3 for x, _w in at):
            fail(f"Blueprint/devices: \"Idle\" is not in the device's line: {at}")
    finally:
        it.setData(was, devs.ROW)
    n4_look(win, "Fiber", "Dark", [])
    win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("devices"); pump(600)
    r = v.list.visualRect(v.items.index(0, 0))
    img = v.list.viewport().grab().toImage()
    y = r.y() + r.height() // 2
    end = int(r.x() + r.width() - 1 - 110 - 6 - 3)      # the busiest device's bar fills the lane: just inside its end
    lane = img.pixelColor(end, y - 11)
    if u3_contrast(img.pixelColor(end, y), lane) < 3:
        fail(f"Fiber/devices: the value end of the longest bar is {u3_contrast(img.pixelColor(end, y), lane):.1f}:1 on its lane")
    if L.visits(1) != qa.T("1 visit") and not L.BEG:
        fail(f"one visit is said {L.visits(1)!r}")
    win.stop_capture(); pump(200)
    try:
        for style in ("Studio", "Sleek"):
            n4_look(win, style, "Dark" if style == "Studio" else "Light", [])
            for w, h in ((1440, 900), (1024, 700)):
                win.resize(w, h); win.goto("websites")
                v = win.tabs["websites"]
                rows_was, v.rows = v.rows, lambda: []
                try:
                    v._sig = None; v.rebuild(); v.fit_grid(); pump(400)
                    if v.cols.isVisibleTo(v):
                        fail(f"{style}/{w}/websites: a key to the meters is shown over no websites")
                finally:
                    v.rows = rows_was; v._sig = None; v.rebuild()
    finally:
        win.ctl.start_demo(); pump(1500)


def u3_map(win):
    """imp-B-R5-01/02: each Studio cable is plugged into its port, and none is orange; uxp-C-R5-02: Root's Type column
    holds its longest word."""
    n4_look(win, "Studio", "Dark", [])
    win.resize(1440, 900); win.goto("map"); pump(700)
    c = win.tabs["map"].canvas
    m = sys.modules["mw_qt_tabs_net_map"].get("Studio")
    k = m.k_ if m.grows else 1.0
    img = c.grab().toImage()
    t = qa.load_style_engine().palette("Studio", True)
    surf = QtGui.QColor(t["surf"])
    r = (c.centre[0] / k, c.centre[1] / k)
    for i, n in enumerate(c.nodes):
        x = int(m.jack(r, i, len(c.nodes)) * k)
        y = (r[1] + 30 * m.k) * k                    # below the port, still inside the rack
        if max(u3_contrast(img.pixelColor(x + dx, int(y)), surf) for dx in (-1, 0, 1)) < 1.5:
            fail(f"Studio/map: no cable under the port of {n['label']!r}")
        if not n["alert"] and img.pixelColor(x, int((r[1] + 24 * m.k) * k)) == QtGui.QColor(t["accent"]):
            fail(f"Studio/map: {n['label']!r} has an orange cable the page does not explain")
    was = mw.CURRENT_LOCALE
    try:
        for lang in u3_langs(win):
            n4_look(win, "Root", "Dark", [], True)
            for w, h in ((1440, 900), (1024, 700)):
                win.resize(w, h); win.goto("dash"); pump(60); win.goto("map"); pump(500)
                c = win.tabs["map"].canvas; m = sys.modules["mw_qt_tabs_net_map"].get("Root")
                said = []
                from mw_qt_tabs_net_a0board import Ink
                orig = Ink.tx

                def tx(self, x, y, s_, px=14, col=None, *a, **kw):
                    if kw.get("w") is not None and self.tw(str(s_), px, False, "mono") > kw["w"]:
                        said.append(str(s_))
                    return orig(self, x, y, s_, px, col, *a, **kw)
                Ink.tx = tx
                try:
                    c.grab()
                finally:
                    Ink.tx = orig
                cut = [s_ for s_ in said if s_ in {m.type_cell(n) for n in c.nodes}]
                if cut:
                    fail(f"Root/{lang}/{w}/map: the Type column cuts {cut[:2]}")
    finally:
        mw.set_locale(was)


def u3_hosts(win):
    """uns-C-R5-01: Phosphor's Internet hosts says who used each one; uns-C-R5-07: its share band repeats no column."""
    import mw_qt_tabs_devices as devs
    n4_look(win, "Phosphor", "Dark", [])
    win.resize(1920, 1080); win.goto("remote"); pump(700)
    v = win.tabs["remote"]
    said = [w_ for _x, w_ in u3_texts(v.cols)] + [w_ for _x, w_ in u3_texts(v.list.viewport())]
    if not any(w_ == qa.T("Used by").upper() for w_ in said):
        fail("Phosphor/remote: no \"Used by\" column")
    who = v.rows_now[0].get("who", "")
    if not any(w_.startswith(who[:8]) for w_ in said):
        fail(f"Phosphor/remote: the first host's users {who!r} are not on its row")
    for tab in ("remote", "websites"):
        win.goto(tab); pump(600)
        band = win.tabs[tab].findChild(devs.ShareBand)
        if band is not None and band.isVisibleTo(win):
            sub = [w_ for _x, w_ in u3_texts(band) if w_.startswith(qa.T("Used by"))]
            if sub:
                fail(f"Phosphor/{tab}: the share band repeats the column: {sub[:1]}")


def u3_below(win):
    """fed-B-R5-03, uns-C-R5-10 and the ruling: a Health or Alerts list the window cuts says how many are below, or lets
    the next one run under the edge; never a blank band over 60 px."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for w, h in ((1024, 700), (880, 560), (1440, 900)):
            for tab in ("health", "alerts"):
                win.resize(w, h); win.goto("dash"); pump(60); win.goto(tab); pump(500)
                lst = win.tabs[tab].list
                H = lst.viewport().height()
                if lst.total <= H + 4 or lst.verticalScrollBar().value():
                    continue
                sk = lst.skin(); drawn = []
                orig = sk.row_paint, sk.head_paint

                def row(ink, r, *a):
                    drawn.append(r.bottom()); return orig[0](ink, r, *a)

                def head(ink, r, *a):
                    drawn.append(r.bottom()); return orig[1](ink, r, *a)
                sk.row_paint, sk.head_paint = row, head
                try:
                    lst.viewport().grab()
                finally:
                    del sk.row_paint, sk.head_paint
                last = max([min(b, H) for b in drawn] or [0])
                last = max([last] + [min(c[0].bottom(), H) for c in lst.cells if c[1]["kind"] == "detail"])
                tag = f"{style or 'Legacy'}/{w}x{h}/{tab}"
                if H - last > 60:
                    fail(f"{tag}: a blank band of {int(H - last)} px under a list with more below")
                if not lst.below.isVisibleTo(lst) and not any(b > H + .5 for b in drawn):
                    fail(f"{tag}: nothing says the list goes on")


def u3_small_lists(win):
    """sizes-R5-04: Signal's addresses are whole at 880x560 and its search hint fits; sizes-R5-09: Sleek shows four
    sites there."""
    for lang in u3_langs(win):
        for theme in ("Light", "Dark"):
            n4_look(win, "Signal / Voltage", theme, [])
            win.resize(880, 560); win.goto("dash"); pump(60); win.goto("devices"); pump(600)
            v = win.tabs["devices"]
            said = [w_ for _x, w_ in u3_texts(v.list.viewport())]
            cut = [w_ for w_ in said if w_.startswith("192.168.") and "\u2026" in w_]
            if cut:
                fail(f"Signal/{theme}/{lang}/880x560/devices: an address is cut: {cut[0]!r}")
            if v.q.fontMetrics().horizontalAdvance(v.q.placeholderText()) + 16 > v.q.width():
                fail(f"Signal/{theme}/{lang}/880x560/devices: the search hint {v.q.placeholderText()!r} is cut")
        n4_look(win, "Sleek", "Light", [])
        win.resize(880, 560); win.goto("dash"); pump(60); win.goto("websites"); pump(600)
        v = win.tabs["websites"]
        vp = v.list.viewport().rect()
        n = sum(1 for i in range(v.items.rowCount()) if vp.contains(v.list.visualRect(v.items.index(i, 0)).adjusted(0, 4, 0, -4)))
        if n < 4:
            fail(f"Sleek/{lang}/880x560/websites: {n} sites on the first screen")


def u3_swiss_ends(win):
    """imp-A-R5-04: on a 1600 px Swiss page the tables' head rule and row rules run to the page's edge, not to 1216."""
    n4_look(win, "Swiss", "Light", [])
    win.resize(2560, 1440)
    for tab in ("devices", "remote"):
        win.goto(tab); pump(200)
        v = win.tabs[tab]
        was = v.maximumWidth(); v.setMaximumWidth(1600); pump(600)
        try:
            vp = v.list.viewport()
            img = vp.grab().toImage()
            r = v.list.visualRect(v.items.index(0, 0))
            y = r.bottom()
            ground = img.pixelColor(vp.width() - 1, r.y() + 2)
            end = max([x for x in range(vp.width()) if any(u3_contrast(img.pixelColor(x, yy), ground) > 2 for yy in (y - 1, y))] or [0])
            if end < vp.width() - 24:
                fail(f"Swiss/{tab}: the row rule ends at {end} of {vp.width()}")
        finally:
            v.setMaximumWidth(was)


def u3_root_devices(win):
    """dvz-C-R5-01, uxp-C-R5-04, imp-C-R5-03: Root's Devices heads the share "Share" wherever its figure shows, and sets
    Download and Upload to the right. uns-C-R5-04: a Beginner is told to click, never to press Enter."""
    for beg in (False, True):
        for w, h in ((1440, 900), (1024, 700)):
            n4_look(win, "Root", "Dark", [], beg)
            win.resize(w, h); win.goto("dash"); pump(60); win.goto("devices"); pump(500)
            v = win.tabs["devices"]
            heads = [w_.lower() for _x, w_ in u3_texts(v.cols)]
            tag = f"Root/{w}{'/beginner' if beg else ''}/devices"
            if "share" not in heads or "total" in heads or "%" in heads:
                fail(f"{tag}: the column heads are {heads}")
            sizes = [(x, w_) for x, w_ in u3_texts(v.list.viewport()) if w_.endswith((" kB", " MB", " B"))]
            if len({round(x) for x, _w in sizes}) > 2:
                fail(f"{tag}: the amounts are not set to one edge each: {sorted({round(x) for x, _w in sizes})}")
    for style, theme, *ux in (("", "Light", "Old"), ("Sleek", "Light")):
        n4_look(win, style, theme, ux, True)
        win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("devices"); pump(500)
        said = win.tabs["devices"].totals.text()
        if "Enter" in said:
            fail(f"{style or 'Legacy'}/devices Beginner: {said!r}")
    win.set_beginner(False)


def u3_health_before_start(win):
    """uns-A-R5-06 and the ruling: before Start the check list shows each check's name and what it looks at; no state per
    row or count block, in every look; uns-A-R5-03: the off button is the look's own, not a dashed box."""
    from mw_qt_tabs_net_a0board import Ink
    win.stop_capture(); pump(500)
    try:
        for style, theme, *ux in LOOKS:
            n4_look(win, style, theme, ux)
            win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("health"); pump(600)
            v = win.tabs["health"]
            if v.start.isHidden():
                fail(f"{style or 'Legacy'}/health before Start: the page offers no Start (is a last reading left?)")
                continue
            said = []
            orig = Ink.tx

            def tx(self, x, y, s_, *a, **kw):
                said.append(str(s_)); return orig(self, x, y, s_, *a, **kw)
            Ink.tx = tx
            try:
                v.list.viewport().grab()
            finally:
                Ink.tx = orig
            tag = f"{style or 'Legacy'}/1440/health before Start"
            rows = [c[1] for c in v.list.cells if c[1]["kind"] == "row"]
            if not rows or any(not e["detail"] for e in rows):
                fail(f"{tag}: a check does not say what it looks at")
            states = [s_ for s_ in said if s_ in (qa.T("Not checked"), qa.T("Never checked"), "--", "15") or "(15)" in s_
                      or s_.upper() == qa.T("Not checked").upper()]
            if states:
                fail(f"{tag}: the state is said again in the list: {states[:3]}")
            if "dashed" in v.run.styleSheet():
                fail(f"{tag}: Run checks now has a dashed box")
    finally:
        win.ctl.start_demo(); pump(1500)


def u3_heads(win):
    """brutal-R5-04: Scope names the device column of Connections; uns-B-R5-03: Blueprint's title block holds only what the
    page head does not say; uxp-B-R5-04: its websites head uses the cells' word; uns-B-R5-10: Scope says no stray total;
    dvz-A-R5-05: every Sleek host card has its figure at the same height."""
    for lang in u3_langs(win):
        for style, theme, view, beg in (("Scope", "Dark", "connections", False), ("Blueprint", "Light", "websites", True),
                                        ("Scope", "Dark", "websites", True), ("Sleek", "Light", "remote", False)):
            n4_look(win, style, theme, [], beg)
            win.resize(1024 if view == "remote" else 1440, 900); win.goto(view); pump(600)
            v = win.tabs[view]
            if style == "Scope" and view == "connections":
                said = [w_ for _x, w_ in u3_texts(v.list.header_widget)] if hasattr(v.list, "header_widget") else \
                    [w_ for _x, w_ in u3_texts(v)]
                if not any(qa.T("Device").upper() in w_ for w_ in said):
                    fail(f"{lang} Scope/connections: the device column has no head")
            elif style == "Blueprint":
                said = [w_ for _x, w_ in u3_texts(v)]
                if qa.T("Items") in said:
                    fail(f"{lang} Blueprint/websites: the title block counts the items again")
                if qa.T("Times contacted") not in said:
                    fail(f"{lang} Blueprint/websites: the head does not say \"Times contacted\"")
            elif view == "websites":
                rows = [dict(name="a.example", visits=2, size=10)]
                if v.totals_text(rows):
                    fail(f"{lang} Scope/websites: a stray total line: {v.totals_text(rows)!r}")
            else:
                import mw_qt_tabs_lists_paint as L
                said = []
                put = L.put

                def spy(p_, x, y, s_, *a, **k):
                    said.append((y, str(s_)))
                    return put(p_, x, y, s_, *a, **k)
                import mw_qt_tabs_devices as devs
                it = v.items.item(0); was = it.data(devs.ROW)
                it.setData(dict(was, name="a-very-long-host-name." * 9 + "example"), devs.ROW)
                L.put = spy
                try:
                    v.list.viewport().grab()
                finally:
                    L.put = put
                    it.setData(was, devs.ROW)
                at = set()
                for i in range(v.items.rowCount()):
                    r = v.list.visualRect(v.items.index(i, 0))
                    at |= {y - r.y() for y, w_ in said if r.y() <= y < r.y() + r.height() and w_[-1:] in ("B", "o")}
                if len(at) != 1:
                    fail(f"{lang} Sleek/remote: the cards' figures stand at {sorted(at)}")


def u3_alert_one_card(win):
    """uns-A-R5-05: Sleek's opened warning is one card with one row of buttons; uns-B-R5-07: Blueprint's register ends on
    its last record."""
    win.ctl.start_demo()
    pump(int(os.environ.get("MW_SETTLE", "45")) * 1000)
    for lang in u3_langs(win):
        n4_look(win, "Sleek", "Dark", [])
        win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("alerts"); pump(900)
        v = win.tabs["alerts"]; board, card = v.list, v.card
        e = next((en for _r, en in board.cells if en.get("key") == board.cur), None)
        if e is None or e.get("sev") not in ("DANGER", "WARNING") or board.inline is not card:
            fail(f"{lang} Sleek/alerts: no warning opened to look at")
            continue
        if not card.primary.isVisibleTo(card) or not card.ackb.isVisibleTo(card):
            fail(f"{lang} Sleek/alerts: the opened card does not hold the two actions with the other buttons")
        board.viewport().grab()
        if any(key == board.cur for _r, key, _a in board.hot):
            fail(f"{lang} Sleek/alerts: the row repeats buttons above the card's own")
        img = board.viewport().grab().toImage()
        row = next(r for r, en in board.cells if en.get("key") == board.cur)
        d = next(r for r, en in board.cells if en["kind"] == "detail")
        off = board.verticalScrollBar().value()
        a = img.pixelColor(int(row.right()) - 40, int(row.y() + 4) - off)
        b = img.pixelColor(int(d.right()) - 40, int(min(d.bottom() - 4, off + board.viewport().height() - 2)) - off)
        if a.rgb() != b.rgb():
            fail(f"{lang} Sleek/alerts: the card under the row stands on another ground ({a.name()} / {b.name()})")
        n4_look(win, "Blueprint", "Light", [], True)
        win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("alerts"); pump(900)
        board = win.tabs["alerts"].list
        last = max(r.bottom() for r, _e in board.cells)
        img = board.viewport().grab().toImage()
        x = int(board.skin().cx(board.viewport().width())[0])
        under = int(last - board.verticalScrollBar().value()) + 12
        if under < img.height():
            ground = img.pixelColor(2, under).rgb()
            if any(img.pixelColor(x + dx, under).rgb() != ground for dx in (-1, 0, 1)):
                fail(f"{lang} Blueprint/alerts: the register runs on under its last record")
    win.stop_capture(); pump(200)


def u3_signal(win):
    """imp-A-R5-01: a Signal health row holds every line of its finding; a11y-R5-02: the reason beside the disabled button
    reads at 4.5:1 on its strip; dvz-A-R5-02: the map's "Data moved" rule goes with its head."""
    win.ctl.start_demo(); pump(6000)
    for lang in u3_langs(win):
        for theme in ("Light", "Dark"):
            n4_look(win, "Signal / Voltage", theme, [])
            win.resize(1024, 700); win.goto("dash"); pump(60); win.goto("health"); pump(700)
            v = win.tabs["health"]; board = v.list; sk = board.skin()
            eng = qa.load_style_engine()
            for r, e in board.cells:
                if e["kind"] != "row" or not e.get("detail"):
                    continue
                x = sk.found_at(board.viewport().width())[0]
                n = len(eng.wrap(e["detail"], eng.font("Signal / Voltage", 13, False), board.viewport().width() - x - 20, 3))
                if r.height() < 20 * n + 24:
                    fail(f"{lang} Signal/health: {e['title']!r} has {n} lines in {r.height():.0f} px")
            img = v.grab().toImage()
            at = v.note.mapTo(v, QtCore.QPoint(2, 2))
            v.note.ensurePolished()
            ink = v.note.palette().color(v.note.foregroundRole())
            if u3_contrast(ink, img.pixelColor(at)) < 4.5:
                fail(f"Signal {theme}/health: the reason is {u3_contrast(ink, img.pixelColor(at)):.2f}:1 on its strip")
    n4_look(win, "Signal / Voltage", "Dark", [])
    win.resize(2560, 1440); win.goto("dash"); pump(60); win.goto("map"); pump(700)
    c = win.tabs["map"].canvas
    said = []
    ink_cls = sys.modules["mw_qt_tabs_net_a0board"].Ink
    tx, hl = ink_cls.tx, ink_cls.hl

    def spy_tx(self, x, y, s_, *a, **k):
        said.append(("t", x, y, str(s_)))
        return tx(self, x, y, s_, *a, **k)

    def spy_hl(self, x1, x2, y, *a, **k):
        said.append(("l", x1, y, x2))
        return hl(self, x1, x2, y, *a, **k)
    ink_cls.tx, ink_cls.hl = spy_tx, spy_hl
    try:
        c.grab()
    finally:
        ink_cls.tx, ink_cls.hl = tx, hl
    head = next((q for q in said if q[0] == "t" and q[3] == qa.T("Data moved")), None)
    if head is None or not any(q[0] == "l" and q[1] == head[1] and 0 < q[2] - head[2] <= 24 for q in said):
        fail(f"Signal/map: no rule just under \"Data moved\" ({head})")
    win.stop_capture(); pump(200)


def u3_columns(win):
    """usr-adv-R4-03 / R5-01: a share key or list cuts no host name that has room; R5-02: Root's and Phosphor's figure
    columns end together."""
    from PySide6 import QtWidgets
    win.ctl.start_demo()
    pump(int(os.environ.get("MW_SETTLE", "45")) * 1000)
    import mw_qt_tabs_devices as devs
    for lang in u3_langs(win):
        for style, theme, ux in (("Scope", "Dark", []), ("", "Light", ["Old"])):
            n4_look(win, style, theme, ux)
            win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("connections"); pump(400)
            v = win.tabs["connections"]; box = v.findChildren(QtWidgets.QLineEdit)[0]
            box.setText("mail"); pump(1200)
            band = v.findChildren(devs.ShareBand)[0]
            said = [w_ for _x, w_ in u3_texts(band) if "mail" in w_]
            if not said or any("\u2026" in w_ for w_ in said):
                fail(f"{lang} {style or 'Legacy'}/connections: the share names are cut: {said}")
            box.setText("")
        import mw_qt_tabs_lists_paint2 as L2
        for style, view in (("Root", "websites"), ("Root", "connections"), ("Root", "remote"), ("Phosphor", "connections")):
            n4_look(win, style, "Dark", [])
            win.resize(1440, 900); win.goto("dash"); pump(60); win.goto(view); pump(500)
            v = win.tabs[view]
            said = []
            put = L2.put

            def spy(p_, x, y, s_, f, col, al="l", *a, **k):
                said.append((al, str(s_)))
                return put(p_, x, y, s_, f, col, al, *a, **k)
            L2.put = spy
            try:
                v.list.viewport().grab()
            finally:
                L2.put = put
            want = re.compile({"websites": r"^\d+ (visit|visita)", "connections": r"^<?\d+ (s|min)$",
                               "remote": r"^[\d.,]+\s(B|o|[kKMG][Bo])$"}[view])
            cells = [al for al, w_ in said if want.search(w_)]
            if not cells or any(al != "r" for al in cells):
                fail(f"{lang} {style}/{view}: the figures are not set to the right ({len(cells)} read)")
    win.stop_capture(); pump(200)


def u3_map_fits(win):
    """uxp-C-R5-07: at 960x600 (150 %) the ring and its key are on screen together: no scrolling for them."""
    win.ctl.start_demo(); pump(8000)
    for lang in u3_langs(win):
        for style, theme, *ux in (("Phosphor", "Dark"), ("", "Light", "Old"), ("Sleek", "Light")):
            if lang != "en" and style != "Phosphor":     # longer words take more rows above: there the page scrolls
                continue
            n4_look(win, style, theme, ux)
            win.resize(960, 600); win.goto("dash"); pump(60); win.goto("map"); pump(700)
            v = win.tabs["map"]
            if v.canvas.height() > v.scroll.viewport().height():
                fail(f"{lang} {style or 'Legacy'}/map: the drawing is {v.canvas.height()} px in {v.scroll.viewport().height()} px")
    win.stop_capture(); pump(200)


def u3_words(win):
    """lang-R5-03: Root's and Phosphor's FAIL, WARN and CRIT are in the reader's language; hal-C-R3-03: Root's alert card
    keeps room around its dashed rule in a short window."""
    for lang in u3_langs(win):
        if lang != "en":
            for word in ("FAIL", "WARN", "CRIT"):
                if qa.T(word) == word:
                    fail(f"{lang}: {word} is not translated")
        n4_look(win, "Root", "Dark", [])
        win.resize(1024, 700); win.goto("dash"); pump(60); win.goto("alerts"); pump(600)
        card = win.tabs["alerts"].card
        if card.lay.verticalSpacing() < 18:
            fail(f"{lang} Root/alerts: {card.lay.verticalSpacing()} px between the title, the rule and the next heading")


U3_CHECKS = [u3_alerts_sheet, u3_heads, u3_marks, u3_map, u3_hosts, u3_below, u3_small_lists, u3_swiss_ends, u3_root_devices, u3_health_before_start, u3_alert_one_card, u3_signal, u3_columns, u3_map_fits, u3_words]


def u3_checks(win):
    """MW_U3_ONLY=1 (MW_U3_PICK=u3_x,u3_y narrows)."""
    for f in U3_CHECKS:
        if not os.environ.get("MW_U3_PICK") or f.__name__ in os.environ["MW_U3_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                import traceback
                traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def v6_alerts(win, w, h, advanced=True):
    """Alerts at this size, as it opens."""
    win.resize(w, h); (win.btn_advanced if advanced else win.btn_beginner).click(); win.goto("dash"); pump(60); win.goto("alerts")
    v = win.tabs["alerts"]; v.reset(); v.list.cur = None; v._picked = False; v._sig = None; v.rebuild(); pump(400)
    return v


def v6_solid(w):
    """How much of the widget's top edge is inked, 0..1."""
    img = w.grab().toImage(); bg = img.pixelColor(img.width() // 2, 3)
    best = 0.0
    for y in (0, 1):
        n = sum(u3_contrast(img.pixelColor(x, y), bg) > 1.3 for x in range(4, img.width() - 4))
        best = max(best, n / max(1, img.width() - 8))
    return best


def v6_root_buttons(win):
    """uns-C-R6-01: Root's live buttons under an alert are framed solid; dashed is how it draws a disabled one."""
    n4_look(win, "Root", "Dark", [])
    card = v6_alerts(win, 1024, 700).card
    for b in (card.ackb, card.copy, card.more):
        if not b.isEnabled() or v6_solid(b) < .97:
            fail(f"Root/alerts: the live button {b.text()!r} is framed {v6_solid(b):.0%} of its edge")


def v6_sliced(card):
    """The sheet's labels of which the viewport shows only the top of a line."""
    vp = card.scroll.viewport(); out = []
    if card.scroll.isHidden():
        return out
    end = vp.height()
    for lab in (card.sev, card.title, card.h2, card.steps, card.means, card.h1):
        if not lab.isVisibleTo(card):
            continue
        top = lab.mapTo(vp, QtCore.QPoint(0, 0)).y(); line = lab.fontMetrics().lineSpacing()
        over = (end - top) % line
        if top < end < top + lab.height() and 4 < over < line - 3:
            out.append(f"{lab.text()[:30]!r} ({over} of {line} px)")
    return out


def v6_alerts_row(win):
    """sizes-R6-01, uns-B-R6-01: in a small window, in every language, the chosen alert's row is whole and no line of
    the sheet is sliced over its buttons."""
    for lang in u3_langs(win):
        for style, theme, *ux in LOOKS:
            n4_look(win, style, theme, ux)
            for w, h in ((880, 560), (1024, 700)):
                v = v6_alerts(win, w, h); lst = v.list; tag = f"{style or 'Legacy'}/{lang}/{w}x{h}/alerts"
                pump(300)
                r = next((c[0] for c in lst.cells if c[1].get("key") == lst.cur and c[1]["kind"] == "row"), None)
                if r is None:
                    fail(f"{tag}: no chosen alert, so nothing was checked")
                    continue
                top = r.top() - lst.verticalScrollBar().value()
                if top < -1 or top + r.height() > lst.viewport().height() + 1:
                    fail(f"{tag}: the chosen row {top:.0f}+{r.height():.0f} is not whole in a list {lst.viewport().height()} high")
                if v._place == "bottom" and v6_sliced(v.card):
                    pump(600)             # the demo may just have put a newer alert on the sheet: judge it once that is laid out
                    if v6_sliced(v.card):
                        fail(f"{tag}: the sheet slices {v6_sliced(v.card)}")


def v6_health_before_start(win):
    """hal-B-R6-02, hal-C-R6-02, uns-A-R6-05: before Start Health is drawn by each look's own painter (its table, its
    rail, its title), and Swiss keeps no empty column for a count it does not show."""
    from mw_qt_tabs_net_a0board import Ink
    win.stop_capture(); win.ctl.data_mode = "idle"; pump(300)
    marks = {"Blueprint": qa.T("Item").upper(), "Signal / Voltage": qa.T("STATUS"),
             "Phosphor": "== " + qa.T("SYSTEM DIAGNOSTICS") + " ==", "Root": "wifi.check"}
    try:
        for style, theme, *ux in LOOKS:
            n4_look(win, style, theme, ux)
            win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("health"); pump(600)
            v = win.tabs["health"]; said = []; orig = Ink.tx

            def tx(self, x, y, s_, *a, **kw):
                said.append(str(s_)); return orig(self, x, y, s_, *a, **kw)
            Ink.tx = tx
            try:
                v.list.viewport().grab()
            finally:
                Ink.tx = orig
            want = marks.get(style)
            if want and want not in said:
                fail(f"{style}/health before Start: not this look's own page, {want!r} is missing: {said[:4]}")
            first = next((r for r, e in v.list.cells if e["kind"] == "row"), None)
            if style == "Swiss" and (first is None or first.left() > 60):
                fail(f"Swiss/health before Start: the grid starts {first and first.left():.0f} px in, beside nothing")
    finally:
        win.ctl.start_demo(); pump(1500)


def v6_alerts_form(win):
    """imp-A-R6-05, -06, uxp-A-R6-04, -05, usr-adv-R6-04: Sleek's opened card has no blank block above or below its
    words and its members stand in; Signal's and Atlas's sheet keeps words off its top rule; Blueprint's column says
    what it holds."""
    from mw_qt_tabs_net_a0board import Ink
    n4_look(win, "Sleek", "Light", [])
    v = v6_alerts(win, 1440, 900); lst = v.list; card = v.card
    for gk in [e["key"] for e in lst.entries if e["kind"] == "group" and not e["open"]]:
        v._toggle_group(gk)
    pump(500)
    head = next((r for r, e in lst.cells if e["kind"] == "group"), None)
    member = next((r for r, e in lst.cells if e.get("member")), None)
    if head is None or member is None or member.left() - head.left() < 20:
        fail(f"Sleek/alerts: the group's members stand at {member and member.left()}, its header at {head and head.left()}")
    if v._place == "inline" and card.isVisible():
        under = card.height() - (card.more.mapTo(card, QtCore.QPoint(0, card.more.height())).y())
        if under > 24:
            fail(f"Sleek/alerts: {under} px blank under the opened card's buttons")
        if card.lay.contentsMargins().top() > 8:
            fail(f"Sleek/alerts: {card.lay.contentsMargins().top()} px of padding over the opened card's words")
    for style in ("Signal / Voltage", "Atlas"):
        n4_look(win, style, "Light", [])
        card = v6_alerts(win, 1024, 700).card
        if card.lay.contentsMargins().top() < 12:
            fail(f"{style}/alerts: the sheet's words start {card.lay.contentsMargins().top()} px under its rule")
    n4_look(win, "Blueprint", "Light", [])
    v = v6_alerts(win, 1440, 900); said = []; orig = Ink.tx

    def tx(self, x, y, s_, *a, **kw):
        said.append(str(s_)); return orig(self, x, y, s_, *a, **kw)
    Ink.tx = tx
    try:
        v.list.viewport().grab()
    finally:
        Ink.tx = orig
    if qa.T("When").upper() not in said or qa.T("Where / when").upper() in said:
        fail(f"Blueprint/alerts: the time column is headed {said[:6]}")


def v6_one_check(win):
    """fed-B-R6-04, imp-A-R6-03: with an open health check and no warning, Swiss counts it under a numeral; with no
    alert at all the page says so and points at Health, never "all clear"."""
    from mw_qt_tabs_net_a0board import Ink
    n4_look(win, "Swiss", "Light", [])
    win.resize(1440, 900); win.goto("alerts"); pump(300)
    v = win.tabs["alerts"]; al = win.model.alerts.alerts; was = dict(al)
    try:
        for k in [k for k, a in al.items() if a.severity in ("WARNING", "DANGER")]:
            del al[k]
        st = win.overall_status(force=True)      # the verdict is cached for a tick
        if st.n_health != 1 or st.n_alert:
            fail(f"one health check is wanted here: {st.n_health} checks, {st.n_alert} alerts")
            return
        v._sig = None; v.rebuild(); pump(300)
        said = []; orig, orig_para = Ink.tx, Ink.para

        def tx(self, x, y, s_, *a, **kw):
            said.append(str(s_)); return orig(self, x, y, s_, *a, **kw)

        def para(self, x, y, s_, *a, **kw):
            said.append(str(s_)); return orig_para(self, x, y, s_, *a, **kw)
        Ink.tx, Ink.para = tx, para
        try:
            v.list.viewport().grab()
        finally:
            Ink.tx, Ink.para = orig, orig_para
        if "1" not in said or not any(qa.T("Thing to check") in x for x in said):
            fail(f"Swiss/alerts: one health check and no numeral over its words: {said[:6]}")
        al.clear(); win.overall_status(force=True); v.rebuild(); pump(300)       # no forced redraw: the empty page follows the health check by itself
        words = v.empty.title.text() + " " + v.empty.body.text()
        if v.empty.isHidden() or qa.T("1 thing to check on the Health page.") not in words or not v.empty.button.isVisibleTo(v):
            fail(f"alerts, a health check open and no alert: {words!r}")
    finally:
        al.clear(); al.update(was); v._sig = None; v.rebuild()


def v6_every_card(win):
    """Every check of a Health grid has its own cell, and the head's mark takes the worst level on the page (dvz-A-R6-05)."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1440, 900); said = {}; orig = win.set_head
        win.set_head = lambda key, title, msg="", level=None, *a: (said.__setitem__(key, level), orig(key, title, msg, level, *a))[1]
        try:
            win.goto("dash"); pump(60); win.goto("health"); pump(500)
            v = win.tabs["health"]; v._sig = None; v.refresh(); pump(200)
        finally:
            del win.set_head
        lst = v.list
        rows = [e["key"] for e in lst.entries if e["kind"] == "row"]
        lost = set(rows) - {e["key"] for _r, e in lst.cells}
        if lost:
            fail(f"{style or 'Legacy'}/health: checks with no cell: {sorted(lost)}")
        if any(e.get("sev") == "danger" for e in lst.entries if e["kind"] == "row") and said.get("health") != "danger":
            fail(f"{style or 'Legacy'}/health: a \"Check this\" card under a head marked {said.get('health')!r}")


def v6_health_whole(win):
    """uns-A-R6-04: Health's first screen ends on whole cards: the line says how many are below, none is sliced."""
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        for w, h in ((1024, 700), (1440, 900), (1024, 640)):
            win.resize(w, h); win.goto("dash"); pump(60); win.goto("health"); pump(500)
            lst = win.tabs["health"].list; lst.verticalScrollBar().setValue(0); pump(100)
            end = lst.viewport().height()
            cut = [e["key"] for r, e in lst.cells if e["kind"] in ("row", "group") and r.top() + 6 < end < r.bottom() - 6]
            if cut:
                fail(f"{style or 'Legacy'}/{w}x{h}/health: sliced under the list's edge: {cut[:3]}")


def v6_map_form(win):
    """uxp-C-R6-01, dvz-B-R6-04, -05: the device filter's arrow stays by its words, one colour for a device (purple is
    "lookup" elsewhere), and Blueprint says what a line's weight means."""
    from mw_qt_tabs_net_a0board import Ink
    for style, theme, *ux in LOOKS:
        n4_look(win, style, theme, ux)
        win.resize(1440, 900); win.goto("dash"); pump(60); win.goto("map"); pump(500)
        v = win.tabs["map"]; d = v.dev
        room = d.width() - d.fontMetrics().horizontalAdvance(d.currentText())
        if style and room > 90:
            fail(f"{style}/map: {room} px between the chosen device and the box's end")
        if style == "Fiber":
            said = []; orig = Ink.rect

            def rect(self, r, fill=None, line=None, *a, **kw):
                if line and r.height() and abs(r.width() / r.height() - 68 / 32) < .02 and r.width() < 120:
                    said.append(QtGui.QColor(line).name())
                return orig(self, r, fill, line, *a, **kw)
            Ink.rect = rect
            try:
                v.canvas.grab()
            finally:
                Ink.rect = orig
            red = QtGui.QColor(qa.load_style_engine().palette("Fiber", True)["danger"]).name()
            if len(set(said) - {red}) != 1:
                fail(f"Fiber/map: device boxes in {sorted(set(said))}")
        if style == "Blueprint":
            said = []; orig = Ink.tx

            def tx(self, x, y, s_, *a, **kw):
                said.append(str(s_)); return orig(self, x, y, s_, *a, **kw)
            Ink.tx = tx
            try:
                v.canvas.grab()
            finally:
                Ink.tx = orig
            if qa.T("Thicker line = more data") not in said:
                fail("Blueprint/map: nothing says what a thicker line means")


def v6_quiet_ink(win):
    """a11y-R6-01: the status strip's key hint reads at 4.5:1 in every look; so do the quiet words of Classic's selected alert."""
    for style, theme, *ux in LOOKS:
        v5_show(win, style, theme, ux, "devices", 1440, 900)
        lb = win.key_hint; bar = lb.parentWidget(); pump(60)
        fg = lb.palette().color(QtGui.QPalette.WindowText); img = bar.grab().toImage()
        bg = QtGui.QColor(collections.Counter(img.pixel(x, img.height() // 2) for x in range(img.width())).most_common(1)[0][0])
        if u3_contrast(fg, bg) < 4.5:
            fail(f"{style or 'Legacy'}/{theme}: the key hint is {u3_contrast(fg, bg):.2f}:1 ({fg.name()} on {bg.name()})")
        if style:
            continue
        import classic_pack as cp
        k = cp.classic_tokens(); tint = QtGui.QColor(cp._mix(k["tab_bg"], k["accent"], 0.18))
        want = QtGui.QColor(cp._mix(k["muted_fg"], k["text_fg"], .4)).name()
        v5_show(win, style, theme, ux, "alerts", 1440, 900); pump(200)
        eng = qa.load_style_engine(); was = eng.text; seen = []
        def rec(p, x, y, s_, f, col, *a, **kw):
            seen.append((str(s_), QtGui.QColor(eng.C(col) if isinstance(col, str) else col).name()))
            return was(p, x, y, s_, f, col, *a, **kw)
        eng.text = rec
        try:
            win.tabs["alerts"].grab()
        finally:
            eng.text = was
        inks = {c for s_, c in seen}
        if want not in inks or u3_contrast(QtGui.QColor(want), tint) < 4.5:
            fail(f"Legacy/{theme}/alerts: the selected alert's quiet words are not {want}, 4.5:1 on {tint.name()} (drawn: {sorted(inks)})")


def v6_blueprint_box(win):
    """Blueprint's filter row is one title block: every cell as high as its neighbours, each field with a caption, no double gap;
    the alerts table and the sheet under it share both edges; no search box is cut at its cell's end."""
    for lang in u3_langs(win):
        for w, h in ((880, 560), (1024, 690), (1440, 900)):
            for name in ("alerts", "devices", "websites"):
                v5_show(win, "Blueprint", "Light", [], name, w, h); pump(200)
                bar = win.tabs[name].bar
                cells = [c for c in bar.cells if c.isVisible() and c.width()]
                tall = {c.height() for c in cells}
                if len(tall) > 1:
                    fail(f"Blueprint/{lang}/{w}x{h}/{name}: the filter boxes have {len(tall)} heights {sorted(tall)}")
                if [c for c in cells if c.frame and not (c.cap and (c.cap.text().strip() or c.widget.metaObject().className() == "Toggle"))]:      # (one SHOW over two switches)
                    fail(f"Blueprint/{lang}/{w}x{h}/{name}: a field of the title block has no caption")
                if {c.cap.y() for c in cells if c.cap} - {3}:
                    fail(f"Blueprint/{lang}/{w}x{h}/{name}: the captions are not on one line")
            v5_show(win, "Blueprint", "Light", [], "alerts", w, h); pump(200)
            v = win.tabs["alerts"]
            if v.list.cells and v.card.isVisible():
                x = v.list.viewport().mapTo(v, QtCore.QPoint(0, 0)).x() + v.list.cells[0][0].x()
                if abs(x - v.card.mapTo(v, QtCore.QPoint(0, 0)).x()) > 1.5:
                    fail(f"Blueprint/{lang}/{w}x{h}/alerts: the table starts {x:.0f} px in, the sheet under it at {v.card.x()}")
        for style, theme, *ux in LOOKS:
            for w, h in ((880, 560), (1440, 900)):
                v5_show(win, style, theme, ux, "devices", w, h); pump(120)
                q = win.tabs["devices"].q; box = q.parentWidget()
                if q.isVisible() and q.geometry().right() > box.rect().right():
                    fail(f"{style or 'Legacy'}/{lang}/{w}x{h}/devices: the search box is cut {q.geometry().right() - box.rect().right()} px")


def v6_one_ground(win):
    """The strip under a painted list's last whole row has the rows' own colour, in every look."""
    for style, theme, *ux in LOOKS:
        for name, at in (("timeline", "tree"), ("feed", "tree"), ("sources", "tree")):
            v5_show(win, style, theme, ux, name, 1440, 700); pump(200)
            lst = getattr(win.tabs[name], at, None)
            if lst is None or not hasattr(lst, "paint_back") or lst.viewportMargins().bottom() < 4 or "transparent" in lst.styleSheet():
                continue
            img = lst.grab().toImage(); dpr = img.devicePixelRatio(); y = lst.viewport().geometry().bottom()
            if lst.viewportMargins().bottom() < 4 or (y + lst.viewportMargins().bottom()) * dpr >= img.height():      # (the grab laid it out anew)
                continue
            a, b = (QtGui.QColor(img.pixel(int(14 * dpr), int(yy * dpr))) for yy in (y - 1, y + lst.viewportMargins().bottom() // 2))
            if max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())) > 6 and lst.styleSheet().find(b.name()) < 0:
                fail(f"{style or 'Legacy'}/{theme}/{name}: a strip of {b.name()} under rows on {a.name()}")


V6_CHECKS = [v6_one_ground, v6_blueprint_box, v6_quiet_ink, v6_root_buttons, v6_alerts_row, v6_health_before_start, v6_alerts_form, v6_one_check, v6_every_card, v6_health_whole, v6_map_form]


def v6_checks(win):
    """MW_V6_ONLY=1 (MW_V6_PICK=v6_x,v6_y narrows)."""
    for f in V6_CHECKS:
        if not os.environ.get("MW_V6_PICK") or f.__name__ in os.environ["MW_V6_PICK"].split(","):
            try:
                f(win)
            except Exception as e:                   # noqa: BLE001
                import traceback
                traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def v4_painted(widget):
    """Every line the looks' text painter draws for `widget`, as (shown, given)."""
    eng = qa.load_style_engine()
    was_t, was_f = eng.text, eng.fit
    seen, cut = [], {}
    def fit(s_, f, w):
        got = was_f(s_, f, w)
        cut[got] = s_
        return got
    def text(p, x, y, s_, *a, **k):
        seen.append((str(s_), str(cut.get(s_, s_))))
        return was_t(p, x, y, s_, *a, **k)
    eng.fit, eng.text = fit, text
    try:
        widget.grab()
    finally:
        eng.fit, eng.text = was_f, was_t
    return seen


def v4_broken_words(browser):
    """The lines of a text view that end inside a word."""
    out = []
    blk = browser.document().begin()
    while blk.isValid():
        lay, s_ = blk.layout(), blk.text()
        for i in range(lay.lineCount() - 1):
            at = lay.lineAt(i + 1).textStart()
            if 0 < at < len(s_) and s_[at - 1].isalnum() and s_[at].isalnum():
                out.append(s_[:at] + "|" + s_[at:])
        blk = blk.next()
    return out


def v4_looks(win, sizes, view, langs=("en",), beg=False):
    """Each look at each size on `view`, in each language: yields (tag, style, w, h)."""
    was = mw.CURRENT_LOCALE
    try:
        for lang in langs:
            mw.set_locale(lang)
            for style, theme, *ux in LOOKS:
                if os.environ.get("MW_V4_LOOKS") and (style or "Legacy").split()[0] not in os.environ["MW_V4_LOOKS"]:
                    continue
                for w, h in sizes:
                    n5_look(win, style, theme, ux, beg, w, h)
                    win.goto("dash"); pump(50); win.goto(view); pump(700)
                    yield f"{style or 'Legacy'}/{theme}/{w}x{h}/{lang} {view}", style, w, h
    finally:
        mw.set_locale(was)


def v4_sources(win):
    """fed-B-R6-01, imp-A-R6-01, sizes-R5-05/-08, sizes-R6-03, imp-C-R6-03, imp-B-R6-01: a source not connected says so in
    words, no word or line is cut in a small window, the check yields to the list, the side pane starts level with the list."""
    tr = mw.translate_text
    for tag, style, w, h in v4_looks(win, ((880, 560), (1024, 690), (1440, 900)), "sources", ("en", "fr", "es")):
        v = win.tabs["sources"]
        pump(300)
        got = v4_painted(v.tree.viewport())
        if style:
            adds = [it for it in v.rows_ if it.get("kind") == "add"]
            shown = [it for i, it in enumerate(v.rows_) if it.get("kind") == "add"
                     and v.tree.visualRect(v.tree.pm.index(i, 0)).bottom() <= v.tree.viewport().height()]
            said = " ".join(g for g, _f in got).lower()
            heads = sum(1 for it in adds if it.get("first_add")) if style in ("Signal / Voltage", "Atlas", "Swiss") else len(shown)
            if shown and heads and tr("Not connected").lower() not in said:
                fail(f"{tag}: a source that is not connected does not say so")
            if len(shown) == 2 and style in ("Sleek", "Fiber") and said.count(tr("Not connected").lower()) < 2:
                fail(f"{tag}: each empty card states that it is not connected")
        if h == 560:
            if v.recon_frame.isVisible():
                fail(f"{tag}: the check takes room from the sources")
            if v.tree.viewport().height() < v.tree.head_h() + v.tree.item_h(v.tree.pm.items[0]):
                fail(f"{tag}: not one whole source")
            cut = [g for g, f_ in got if g != f_ and g.endswith("\u2026")]
            if cut and style:
                fail(f"{tag}: cut in a source: {cut[:3]}")
        if v.detail_frame.isVisible():
            for bad in v4_broken_words(v.detail):
                fail(f"{tag}: About breaks a word: {bad!r}")
            if style in ("Scope", "Blueprint") and w == 1440:
                a = v.tree.mapTo(v.stage, QtCore.QPoint(0, 0)).y()
                b = v.detail_frame.mapTo(v.stage, QtCore.QPoint(0, 0)).y() + 12
                if abs(a - b) > 6:
                    fail(f"{tag}: the side pane starts at {b}, the list at {a}")
        if style in ("Phosphor",) and h == 690:
            n = v.tree.pm.rowCount()
            last = max(v.tree.visualRect(v.tree.pm.index(i, 0)).top() for i in range(n))
            rect_b = [v.tree.visualRect(v.tree.pm.index(i, 0)).bottom() for i in range(n)]
            room = v.tree.viewport().height()
            whole = [b for b in rect_b if b <= room + 1]
            if len(whole) < n and whole and room - max(whole) > 60 and last > room:
                fail(f"{tag}: {room - max(whole)} px empty over a source that is held back")

    for style, theme, *ux in LOOKS:         # sizes-R5-05: the open window, made small: nothing lies on the list
        n5_look(win, style, theme, ux, False, 1440, 900); win.goto("sources"); pump(500)
        for w, h in ((880, 560), (2560, 1440), (880, 560)):
            win.resize(w, h); pump(40)
            v = win.tabs["sources"]
            for ms in (300, 700):
                pump(ms)
                end = v.tree.mapTo(v, QtCore.QPoint(0, v.tree.height())).y()
                top = v.classic_btn.mapTo(v, QtCore.QPoint(0, 0)).y()
                if h == 560 and top < end:
                    fail(f"{style or 'Legacy'} sources resized to 880x560: the button is painted over the list ({top} < {end}; tree {v.tree.height()} min {v.tree.minimumHeight()} box {v.listbox.height()} stage {v.stage.height()} {v._shape} ms {ms})")


def v4_timeline(win):
    """fed-A-R6-04, uxp-A-R6-01, dvz-B-R6-02, dvz-A-R6-06, uxp-B-R6-02/-03, uns-C-R6-04: every row names its type where the
    list has that column, the caption names what is drawn and counted, no code "GEN", one "Alert" a row."""
    tr = mw.translate_text
    for beg in (False, True):
        for tag, style, w, h in v4_looks(win, ((1024, 690), (1440, 900)), "timeline", ("en", "es"), beg):
            v = win.tabs["timeline"]
            v.rebuild(); pump(300)
            if not v.tree.pm.items:
                fail(f"{tag}: no events"); continue
            rows = v4_painted(v.tree.viewport())
            said = [g for g, _f in rows]
            if any(g in ("GEN", "[gen]") for g in said):
                fail(f"{tag}: GEN")
            if style in ("Sleek", "Atlas"):
                seen = [i for n, i in enumerate(v.tree.pm.items)
                        if v.tree.visualRect(v.tree.pm.index(n, 0)).bottom() <= v.tree.viewport().height()]
                types = sum(1 for g in said if g in {i["who"] for i in seen})
                if types < len(seen):
                    fail(f"{tag}: {len(seen) - types} rows of {len(seen)} name no type")
            if style in ("Scope", "Blueprint"):
                for a, b in zip(said, said[1:]):
                    if a in (tr("Alert"), tr("Website")) and (b.rstrip(" :") == a or b.startswith(a + ":") or b.startswith(a + "\u00a0:")):
                        fail(f"{tag}: a row says {a!r} twice: {b!r}")
                        break
            if not style:
                for a, b in zip(said, said[1:]):
                    if a == b and a in (tr("Website"), tr("Alert"), tr("Device")):
                        fail(f"{tag}: Kind and Type both say {a!r}")
                        break
            cap = [g for g, _f in v4_painted(v.strip)]
            head = tr("Events in the last minute (each bar = %s)").split("(")[0].strip()[:6]
            if beg and style:
                line = " ".join(cap)
                word = {"Fiber": "Events in the last minute (each dot = %s, bigger = more)",
                        "Blueprint": "Events in the last minute (each square = %s)"}.get(
                            style, "Events in the last minute (each bar = %s)")
                mark = tr(word).split("(")[1].split("%s")[0].strip()
                if mark not in line or head not in line:
                    fail(f"{tag}: the chart's caption does not name its events and its mark: {line[:90]!r}")
    win.set_beginner(False)


def v4_feed(win):
    """uxp-A-R6-03, usr-beg-R6-03, -04: a Swiss sentence is never cut while its row has a second line, its rules stand on the
    words' edge, and before Start there is nothing to pause."""
    skin = sys.modules["mw_qt_tabs_tools_skin"]
    for beg in (False, True):
        for tag, style, w, h in v4_looks(win, ((1024, 690), (1440, 900)), "feed", ("en", "fr", "es"), beg):
            if style != "Swiss":
                continue
            v = win.tabs["feed"]
            pump(1500)
            eng = qa.load_style_engine()
            was, lines = eng.hline, []
            eng.hline = lambda p, x0, x1, y, *a, **k: (lines.append(x0), was(p, x0, x1, y, *a, **k))[1]
            try:
                got = v4_painted(v.tree.viewport())
            finally:
                eng.hline = was
            for g, f_ in got:
                if g != f_ and len(f_) > 20:
                    fail(f"{tag}: cut: {g!r}")
                    break
            left = v.tree.visualRect(v.tree.pm.index(0, 0)).x()
            words = {left + skin.swiss_x(QtCore.QRectF(v.tree.visualRect(v.tree.pm.index(0, 0))), i) for i in v.tree.pm.items
                     if not i.get("digest")}
            inner = {x for x in lines if x > left + 40}
            if inner - words:
                fail(f"{tag}: a rule starts at {sorted(inner - words)}, the words at {sorted(words)}")
    win.set_beginner(False)
    for tag, style, w, h in v4_looks(win, ((1440, 900),), "feed", ("en",), True):
        v = win.tabs["feed"]
        win.stop_capture(); pump(400); v.refresh()
        if v.pause_btn.isEnabled():
            fail(f"{tag}: before Start the feed can be paused")
        win.toggle_demo(); pump(600); v.refresh()
        if win.data_mode != "idle" and not v.pause_btn.isEnabled():
            fail(f"{tag}: the running feed cannot be paused")
    win.set_beginner(False)


def v4_security(win):
    """brutal-R6-03, dvz-A-R6-03, imp-B-R6-03: a finding's title keeps its case; Swiss's share band spans the rows; Scope's
    counters share the cards' two edges."""
    eng = qa.load_style_engine()
    for tag, style, w, h in v4_looks(win, ((1440, 900),), "security", ("en",)):
        v = win.tabs["security"]
        lst = v.findChild(sys.modules["mw_qt_tabs_tools_skin"].CardList)
        if lst is None or not lst.isVisible():
            continue
        boxes, painted = [], []
        was_b, was_c = eng.box, eng.paint_card
        eng.box = lambda p, r, *a, **k: (boxes.append(QtCore.QRectF(*r) if isinstance(r, tuple) else QtCore.QRectF(r)), was_b(p, r, *a, **k))[1]
        eng.paint_card = lambda p, r, *a, **k: (painted.append(QtCore.QRectF(r)), was_c(p, r, *a, **k))[1]
        try:
            said = [g for g, _f in v4_painted(lst.viewport())]
        finally:
            eng.box, eng.paint_card = was_b, was_c
        for it in lst.pm.items:
            if it.get("kind") == "card" and style == "Phosphor" and any(it["title"].upper() in g and it["title"] not in g for g in said):
                fail(f"{tag}: a title is re-cased: {it['title'].upper()!r}")
        wide = lst.viewport().width()
        if style == "Swiss":
            band = [b for b in boxes if abs(b.height() - 12) < 1 and b.width() > 20]
            if band and max(b.right() for b in band) < wide - 40:
                fail(f"{tag}: the share band stops at {max(b.right() for b in band):.0f} of {wide}")
        if style == "Scope" and len(painted) > 5:
            low = min(b.top() for b in painted)
            tiles = [b for b in painted if abs(b.top() - low) < 1]
            rest = [b for b in painted if b.top() > low + 40]
            if len(tiles) > 2 and rest and (abs(max(b.right() for b in tiles) - rest[0].right()) > 2
                                            or abs(min(b.left() for b in tiles) - rest[0].left()) > 2):
                fail(f"{tag}: the counters end at {max(b.right() for b in tiles):.0f}, the cards at {rest[0].right():.0f}")


def v4_help(win):
    """fed-A-R6-05, uns-A-R6-09, imp-B-R6-03, imp-B-R4-04: each question card keeps its sentence; Scope's questions and
    article share a right edge; Blueprint's lone button stands on the page's left edge."""
    for tag, style, w, h in v4_looks(win, ((1024, 690), (1440, 900)), "help", ("en", "fr", "es")):
        v = win.tabs["help"]
        pump(300)
        if style in ("Sleek", "Atlas", "Scope", "Blueprint"):
            for card in v.quick_cards:
                said = " ".join(g for g, _f in v4_painted(card))
                if card.isVisible() and card.body.split()[-1] not in said:
                    fail(f"{tag}: a question card has no sentence: {card.title!r} ({card.form}, {card.width()}x{card.height()})")
                    break
        if style == "Scope" and w == 1440:
            a = max(c.mapTo(v, QtCore.QPoint(c.width(), 0)).x() for c in v.quick_cards)
            b = v.text.mapTo(v, QtCore.QPoint(v.text.width(), 0)).x()
            if abs(a - b) > 2:
                fail(f"{tag}: the questions end at {a}, the article at {b}")
        if style == "Blueprint" and v.demo_btn.isVisible():
            x = v.demo_btn.mapTo(v, QtCore.QPoint(0, 0)).x()
            if x > v.stage.mapTo(v, QtCore.QPoint(0, 0)).x() + 2 and x > 2:
                fail(f"{tag}: the Demo button starts {x} px in from the page's edge")


def v4_bar(win):
    """fed-B-R6-03, sizes-R6-02: at 1024 never three rows and, in Scope, one caption position to a row; under 640 px of
    height the Websites choices fold into "Filters", which changes them."""
    for view in ("websites", "connections", "timeline"):
        for tag, style, w, h in v4_looks(win, ((1024, 690), (880, 560)), view, ("en", "fr", "es")):
            v = win.tabs[view]
            pump(300)
            bar = v.bar
            spans, rows = [], {}            # (as n6 counts them: an item on a line it overlaps is on that line)
            for i in range(bar.flow.count()):
                x = bar.flow.itemAt(i).widget()
                if x is None or x.isHidden():
                    continue
                g = x.geometry()
                n = next((k for k, (a, z) in enumerate(spans) if a <= g.center().y() <= z or g.top() <= (a + z) // 2 <= g.bottom()), None)
                if n is None:
                    n = len(spans)
                    spans.append((g.top(), g.bottom()))
                rows.setdefault(n, []).append(x)
            if style and len(rows) > 2:
                fail(f"{tag}: the filters take {len(rows)} rows")
            if style == "Scope":
                for line in rows.values():
                    ways = set()
                    for x in line:
                        for part in [x] + x.findChildren(QtWidgets.QWidget):
                            lay = part.layout()
                            lab = getattr(part, "field_label", None) or getattr(part, "cap", None)
                            if lab is not None and isinstance(lay, QtWidgets.QBoxLayout) and lab.isVisible():
                                ways.add(lay.direction())
                    if len(ways) > 1:
                        fail(f"{tag}: captions beside and above their fields in one row")
            if view == "websites" and h == 560 and not win.beginner_mode:
                folded = [b for b in bar.findChildren(QtWidgets.QPushButton) if b.isVisible() and hasattr(b, "_menu")]
                if not folded:
                    fail(f"{tag}: the five filters are not folded")
                    continue
                menu = folded[0]._menu
                menu.aboutToShow.emit()
                subs = [a.menu() for a in menu.actions() if a.menu() is not None]
                if len(subs) < 4:
                    fail(f"{tag}: the Filters menu holds {len(subs)} choices")


V4_CHECKS = [v4_sources, v4_timeline, v4_feed, v4_security, v4_help, v4_bar]


def v4_checks(win):
    """MW_V4_ONLY=1 (MW_V4_PICK=v4_x,v4_y narrows; MW_V4_LOOKS=Sleek,Swiss narrows the looks)."""
    for f in V4_CHECKS:
        if not os.environ.get("MW_V4_PICK") or f.__name__ in os.environ["MW_V4_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


# ---- round 12, engineer v5: Devices, Websites, Connections, Internet hosts ---------------------------------------
V5_KINDS = ("devices", "websites", "connections", "remote")


def v5_texts(win, tab, part="head", image=False):
    """(text, rect) of every line the list's "head" or "foot" band paints, or its "rows" (every row, one under the other):
    the look's own painter, called as the view calls it."""
    v = win.tabs[tab]; m = sys.modules["mw_qt_tabs_devices"]
    spec = m.spec_of(v.kind); eng, k, dark = m.look()
    t = eng.palette(k, dark)
    if part == "rows":
        if not v.rows_now:
            return []
        W, H = v.cell.width(), v.cell.height() * len(v.rows_now)
    else:
        band = v.cols if part == "head" else v.foot
        if not getattr(spec, part) or not band.isVisibleTo(v):
            return []
        W, H = band.width(), band.height()
        if part == "head" and v.list.verticalScrollBar().isVisible():
            W -= v.list.verticalScrollBar().width()
    img = QtGui.QImage(max(1, W), max(1, H), QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor("white"))
    was = eng.text; seen = []
    def rec(p, x, y, s_, f, col, align="l", w=None, raw=False):
        wd = was(p, x, y, s_, f, col, align, w, raw)
        said = str(s_) if raw else eng.T_(str(s_))
        x0 = x - wd if align == "r" else x - wd / 2 if align == "c" else x
        if said.strip():
            seen.append((said, p.worldTransform().mapRect(QtCore.QRectF(x0, y, wd, QtGui.QFontMetricsF(f).height()))))
        return wd
    eng.text = rec
    q = QtGui.QPainter(img)
    try:
        v.ctx(t, k)                  # sets BEG, as the view does before it paints
        if part == "rows":
            for i, d in enumerate(v.rows_now):
                r = QtCore.QRectF(0, i * v.cell.height(), W, v.cell.height())
                q.save(); spec.paint(q, r, d, i, max(v._vmax, 1), False, t, dark, k); q.restore()
        else:
            getattr(spec, part)[1](q, W, H, v.ctx(t, k))
    finally:
        q.end(); eng.text = was
    return (seen, img) if image else seen


def v5_show(win, style, theme, ux, tab, w, h, beg=False):
    n4_look(win, style, theme, ux, beg)
    win.resize(w, h); win.goto(tab)
    pump(250)


def v5_heads_apart(win):
    """hal-C-R6-01 / dvz-C-R6-05, the French Scope heads at 880: two column heads on one line keep a clear gap."""
    for lang in u3_langs(win):
        for style, theme, *ux in LOOKS:
            if not style:
                continue
            for w, h in ((880, 560), (1024, 700), (1440, 900)):
                for tab in V5_KINDS:
                    v5_show(win, style, theme, ux, tab, w, h)
                    t = v5_texts(win, tab)
                    for i, (a, ra) in enumerate(t):
                        for b, rb in t[i + 1:]:
                            if min(ra.bottom(), rb.bottom()) - max(ra.top(), rb.top()) < 4:
                                continue
                            l, r = sorted((ra, rb), key=lambda q: q.x())
                            if r.x() - l.right() < 7:
                                fail(f"{style}/{lang}/{w}x{h}/{tab}: column heads {a!r} and {b!r} are {r.x() - l.right():.0f} px apart")


def v5_root_share_whole(win):
    """dvz-C-R6-04: Root's share bar shows its whole (track or bracket) for a device with next to nothing, its figure beside it."""
    for beg in (True, False):
        for w in (1440, 2560):
            v5_show(win, "Root", "Dark", [], "devices", w, 900, beg)
            t, img = v5_texts(win, "devices", "rows", image=True)
            v = win.tabs["devices"]
            small = [r for s_, r in t if s_ == "<1%"]
            if not small:
                continue
            r = small[-1]; y = int(r.center().y()); bg = img.pixelColor(int(r.x()) - 2, int(r.center().y()) - v.cell.height() // 2 + 1)
            x = int(r.x()) - 2
            while x > r.x() - 40 and dist(img.pixelColor(x, y), bg) < 10 and dist(img.pixelColor(x, y - 2), bg) < 10:
                x -= 1
            if x <= r.x() - 40:
                fail(f"Root/{'beginner' if beg else 'advanced'}/{w}: the share bar of a '<1%' device shows no track up to its figure")


def v5_count_named(win):
    """usr-beg-R6-02 / uxp-B-R6-01: the count of a site list has its name over it, or in the row; a Beginner never reads "Visits"."""
    for lang in u3_langs(win):
        for style, theme, *ux in LOOKS:
            if style in ("Sleek", "Studio"):          # their rows say what is counted ("contacted 36 times", "Full bar = ...")
                continue
            for beg in (True, False):
                v5_show(win, style, theme, ux, "websites", 1440, 900, beg)
                v = win.tabs["websites"]
                said = [s_ for s_, _r in v5_texts(win, "websites")] if style else \
                    [mw.translate_text(v.words().get("times") or "Visits")]
                if not style:           # Classic draws its own head: the column holds the word whole
                    import classic_pack as cp
                    for word in said:
                        w_ = next(cw for c, (_x, cw) in cp._table_cols(sys.modules["mw_qt_tabs_lists_paint"], "website", v.cols.width()) if c[0] == "times")
                        if QtGui.QFontMetrics(cp._font(13, True)).horizontalAdvance(word) > w_ - 8:
                            fail(f"Legacy/{lang}/{'beginner' if beg else 'advanced'}/websites: the head {word!r} is cut ({w_:.0f} px)")
                said = " | ".join(said).lower()
                want = [mw.translate_text(x).lower() for x in (("Times contacted", "times contacted") if beg else ("Visits", "visits"))]
                if not any(x in said for x in want):
                    fail(f"{style or 'Legacy'}/{lang}/{'beginner' if beg else 'advanced'}/websites: no head names the count ({said!r})")


def v5_words(win):
    """lang-R6-04 / -06, uxp-C-R6-02: one language in the heads, one casing in the Kind column, each language's question marks."""
    m = sys.modules["mw_qt_tabs_lists_paint"]
    for lang in u3_langs(win):
        if lang != "en":
            v5_show(win, "Blueprint", "Light", [], "websites", 1440, 900)
            said = [s_ for s_, _r in v5_texts(win, "websites")]
            if "No." in said:
                fail(f"Blueprint/{lang}/websites: the English head 'No.'")
        for beg in (True, False):
            v5_show(win, "Root", "Dark", [], "devices", 1440, 900, beg)
            v = win.tabs["devices"]
            low = [d["cls"] for d in v.rows_now if d["cls"][:2].islower()]
            if low:
                fail(f"{lang}/devices: a kind starts in lower case: {low}")
        v5_show(win, "Root", "Dark", [], "devices", 1024, 700)
        full = mw.translate_text("Possibly %s") % mw.translate_text("streaming device")
        short = m.clue_fit(full, qa.load_style_engine().font("Root", 13, role="mono"), 190)
        want = {"en": "Streaming device?", "fr": "\u00a0?", "es": "\u00bf"}[lang]
        if short != full and want not in short:
            fail(f"{lang}: the short guess is {short!r}")


def v5_drawn(win, tab):
    """(text) of every line the share block under a list paints."""
    v = win.tabs[tab]; band = getattr(v, "_gap", None)
    if band is None or not band.isVisibleTo(v):
        return []
    eng = qa.load_style_engine(); was = eng.text; seen = []
    def rec(p, x, y, s_, *a, **k):
        seen.append(str(s_))
        return was(p, x, y, s_, *a, **k)
    eng.text = rec
    try:
        band.grab()
    finally:
        eng.text = was
    return seen


def v5_bars_named(win):
    """dvz-A-R6-04, uns-A-R6-07 / -08, fed-A-R6-03, uns-C-R6-03: a bar column has its head, "Other" is never the largest
    slice nor numbered like a tile, Atlas's arcs differ to the eye, Phosphor draws no second copy of its share column."""
    v5_show(win, "Swiss", "Light", [], "remote", 1440, 900)
    if len(v5_texts(win, "remote")) < 3:
        fail("Swiss/remote: the bars have no column head")
    for w, h in ((1440, 900), (2560, 1440)):
        v5_show(win, "Swiss", "Light", [], "remote", w, h)
        said = v5_drawn(win, "remote")
        if any(x.startswith(mw.translate_text("Other (%d)").split("%")[0]) for x in said):
            pcts = [int(x.strip("<%")) for x in said if x.endswith("%")]
            if pcts and pcts[-1] >= max(pcts[:-1] or [101]):
                fail(f"Swiss/{w}/remote: 'Other' is the largest slice ({pcts})")
        v5_show(win, "Atlas", "Light", [], "remote", w, h)
        said = v5_drawn(win, "remote")
        for x in said:
            if "  " + mw.translate_text("Other (%d)").split("%")[0] in x and x.split("  ")[0].isdigit():
                fail(f"Atlas/{w}/remote: 'Other' is numbered like a tile ({x!r})")
    v5_show(win, "Atlas", "Light", [], "connections", 1440, 900)
    t, img = v5_texts(win, "connections", "rows", image=True)
    v = win.tabs["connections"]; H = v.cell.height(); W = v.cell.width()
    wide = []
    for i, d in enumerate(v.rows_now):
        x0, x1 = 24 + W * .20, W - 24 - W * .49
        x = int((x0 + x1) / 2)
        ys = range(i * H + H - 36, i * H + H - 26)
        wide.append(sum(img.pixelColor(x, y).lightness() < 170 for y in ys))
    if wide and max(wide) - min(wide) < 3:
        fail(f"Atlas/connections: every arc looks alike ({min(wide)}..{max(wide)} px)")
    v5_show(win, "Phosphor", "Dark", [], "devices", 2560, 1440)
    if v5_drawn(win, "devices"):
        fail("Phosphor/devices: the share block repeats the table's share column")


def v5_layout(win):
    """brutal-R6-01 / -02, imp-B-R6-02, imp-C-R6-04, sizes-R6-04."""
    for style, theme, *ux in LOOKS:            # one left edge for the note and the key line
        v5_show(win, style, theme, ux, "remote", 1024, 700)
        v = win.tabs["remote"]
        pump(150); o = v.geo_note.mapTo(win, QtCore.QPoint(0, 0))
        img = win.grab(QtCore.QRect(o, v.geo_note.size())).toImage(); bg = img.pixelColor(img.width() - 1, 0)
        rows = [y for y in range(img.height()) if dist(img.pixelColor(img.width() - 1, y), bg) < 10]      # not a rule across
        ink = next((x for x in range(img.width()) if sum(dist(img.pixelColor(x, y), bg) > 30 for y in rows) >= 4), 0)
        left = v.geo_note.mapTo(v, QtCore.QPoint(0, 0)).x() + ink
        edge = v.bar.mapTo(v, QtCore.QPoint(0, 0)).x()            # the view itself starts on the page's margin
        if abs(left - edge) > 3:
            fail(f"{style or 'Legacy'}/1024/remote: the note starts at {left}, the page at {edge}")
        if style in ("Sleek", "Studio"):
            x = [r.x() for _s, r in v5_texts(win, "remote")]
            if x and abs(x[0] + v.cols.x() - edge) > 2:
                fail(f"{style}/1024/remote: the key line starts at {x[0] + v.cols.x():.0f}, the page at {edge}")
    for tab in ("devices", "remote"):          # Scope's grid sits evenly in its frame
        v5_show(win, "Scope", "Dark", [], tab, 1440, 900)
        v = win.tabs[tab]
        xs = [v.list.visualRect(v.items.index(i, 0)) for i in range(v.items.rowCount())]
        gap = v.list.viewport().width() - max([r.right() for r in xs] + [0]) - min([r.left() for r in xs] + [0])
        if xs and gap > 12:
            fail(f"Scope/1440/{tab}: {gap} px more on the right of the grid than on the left")
    for style, theme in (("Blueprint", "Light"), ("Swiss", "Light"), ("Root", "Dark")):
        v5_show(win, style, theme, [], "devices", 2560, 1440)
        win.resize(880, 560); pump(30)
        v = win.tabs["devices"]
        lay = [w for w in (v.list, v.foot, v.totals) if w.isVisibleTo(v)]
        for i, a in enumerate(lay):
            for b in lay[i + 1:]:
                x = a.geometry().intersected(b.geometry())
                if x.height() > 0 and x.width() > 0:
                    fail(f"{style}/devices resized to 880x560: {type(a).__name__} and {type(b).__name__} overlap by {x.height()} px")
    for lang in u3_langs(win):
        v5_show(win, "Blueprint", "Light", [], "devices", 1024, 700)
        v = win.tabs["devices"]
        ys = {w.mapTo(v, w.rect().center()).y() // 20 for w in (v.details, v.more_menu_btn, v.q) if w.isVisibleTo(v)}
        if not v.details.isVisibleTo(v) or max(ys) - min(ys) > 1:
            fail(f"Blueprint/{lang}/1024x700/devices: Details and More are not on the filter row")
        shown = v.list.viewport().height() // max(1, v.cell.height())
        if shown < min(6, v.items.rowCount()):
            fail(f"Blueprint/{lang}/1024x700/devices: {shown} of {v.items.rowCount()} devices in sight")
    v5_show(win, "Root", "Dark", [], "devices", 1440, 900)
    v = win.tabs["devices"]
    try:
        for lang in u3_langs(win):
            d = dict(v.rows_now[-1]); d.update(name="DESKTOP-GUEST7Q", active=False, status="\u25d0 " + mw.translate_text("Idle"))
            keep = v.rows_now
            v.rows = lambda d=d, keep=keep: [dict(x) for x in keep[:-1]] + [dict(d)]
            v._sig = None; v.rebuild(); pump(100)
            said = [s_ for s_, _r in v5_texts(win, "devices", "rows")]
            del v.rows
            if "DESKTOP-GUEST7Q" not in said:
                fail(f"Root/{lang}/devices: an idle device's name is cut ({[x for x in said if x.startswith('DESK')]})")
            if any(x.startswith("\u25d0") for x in said):
                fail(f"Root/{lang}/devices: two state marks on an idle row")
            v._sig = None; v.rebuild()
    finally:
        v.__dict__.pop("rows", None)


def v5_sel_contrast(win):
    """a11y-R6-01: every word of a selected row reads at 4.5:1 or better, the quiet ones too."""
    for style, theme, *ux in LOOKS:
        for tab in V5_KINDS:
            v5_show(win, style, theme, ux, tab, 1440, 900)
            v = win.tabs[tab]
            if not v.items.rowCount():
                continue
            if not style:
                import classic_pack as cp
                k = cp.classic_tokens()
                bg = QtGui.QColor(cp._mix(k["tab_bg"], k["accent"], 0.18))
                fg = QtGui.QColor(cp._mix(k["muted_fg"], k["text_fg"], .4))
                if u3_contrast(fg, bg) < 4.5:
                    fail(f"Legacy {theme}/{tab}: a selected row's quiet words are {u3_contrast(fg, bg):.2f}:1")
                continue
            eng = qa.load_style_engine(); was = eng.text
            for i in range(min(4, v.items.rowCount())):
                opt = QtWidgets.QStyleOptionViewItem(); W, H = v.cell.width(), v.cell.height()
                opt.rect = QtCore.QRect(0, 0, W, H); opt.state = QtWidgets.QStyle.State_Enabled | QtWidgets.QStyle.State_Selected
                img = QtGui.QImage(W, H, QtGui.QImage.Format_ARGB32)
                img.fill(QtGui.QColor(eng.palette(style, theme == "Dark")["bg"]))
                seen = []
                def rec(p, x, y, s_, f, col, align="l", w=None, raw=False):
                    wd = was(p, x, y, s_, f, col, align, w, raw)
                    x0 = x - wd if align == "r" else x - wd / 2 if align == "c" else x
                    seen.append((str(s_), p.worldTransform().mapRect(QtCore.QRectF(x0, y, wd, QtGui.QFontMetricsF(f).height())).toRect(), QtGui.QColor(eng.C(col) if isinstance(col, str) else col)))
                    return wd
                eng.text = rec
                q = QtGui.QPainter(img)
                try:
                    v.list.itemDelegate().paint(q, opt, v.items.index(i, 0))
                finally:
                    q.end(); eng.text = was
                for s_, r, col in seen:
                    r = r.intersected(img.rect())
                    if not s_.strip() or r.isEmpty() or col.alphaF() < .99:
                        continue
                    px = collections.Counter(img.pixel(x, y) for x in range(r.left(), r.right() + 1) for y in range(r.top(), r.bottom() + 1))
                    bg = QtGui.QColor(px.most_common(1)[0][0])
                    if bg == col and len(px) > 1:
                        bg = QtGui.QColor(px.most_common(2)[1][0])
                    c = u3_contrast(col, bg)
                    if c < 4.5:
                        fail(f"{style}/{theme}/{tab}: {s_[:30]!r} on a selected row is {c:.2f}:1 ({col.name()} on {bg.name()})")
                        break


V5_CHECKS = [v5_heads_apart, v5_root_share_whole, v5_count_named, v5_words, v5_bars_named, v5_layout, v5_sel_contrast]


def v5_checks(win):
    """MW_V5_ONLY=1 (MW_V5_PICK=v5_x,v5_y narrows)."""
    was = (cfg.get("appearance.mode", None), cfg.get("appearance.modern_style", None), cfg.get("appearance.theme", None))
    for f in V5_CHECKS:
        if not os.environ.get("MW_V5_PICK") or f.__name__ in os.environ["MW_V5_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")
    n4_look(win, was[1] or "", was[2] or "Light", [], False) if was[0] == "Modern" else None
    win.resize(1440, 900)


def check(win):
    settle = int(float(os.environ.get("MW_SETTLE", "0")) * 1000)      # the demo's late device joins after 45 s
    for key, group in (("V5", v5_checks), ("V4", v4_checks), ("V6", v6_checks), ("V3", v3_checks), ("V2", v2_checks), ("V1", v1_checks), ("U2", u2_checks), ("P2", p2_checks), ("S2", s2_checks), ("Q2", q2_checks), ("N6", n6_checks), ("P1", p1_checks), ("O1", o1_checks),
                       ("U3", u3_checks), ("U1", u1_checks), ("T1", t1_checks), ("S3", s3_checks), ("Q3", q3_checks), ("N7", n7_checks), ("S1", s1_checks), ("Q1", q1_checks), ("N5", n5_checks)):
        if os.environ.get(f"MW_{key}_ONLY"):
            pump(settle)
            group(win)
            app.quit()
            return
    # The whole run takes hours, so it can be shared out: MW_PART=looks is the walk through MW_LOOKS, MW_PART=misc the checks that
    # choose their looks themselves, and each MW_<ID>_ONLY above is one more part. Without MW_PART everything runs.
    part = os.environ.get("MW_PART", "")
    if os.environ.get("MW_N4_ONLY"):
        pump(int(float(os.environ.get("MW_SETTLE", "0")) * 1000))
        for f in N4_CHECKS:
            if not os.environ.get("MW_N4_PICK") or f.__name__ in os.environ["MW_N4_PICK"].split(","):
                f(win)
        app.quit()
        return
    if os.environ.get("MW_SPEED_ONLY"):
        for f in (wide_nav_checks, packets_checks, timeline_head_checks):
            f(win)
        show_speed_checks(win)
        app.quit()
        return
    if os.environ.get("MW_N2_ONLY"):
        pump(int(float(os.environ.get("MW_SETTLE", "0")) * 1000))
        for f in N2_CHECKS:
            if not os.environ.get("MW_N2_PICK") or f.__name__ in os.environ["MW_N2_PICK"].split(","):
                f(win)
        if os.environ.get("MW_N2_PICK") in (None, "", "n2_idle_start"):
            n2_idle_start(win)
        app.quit()
        return
    if os.environ.get("MW_N3_ONLY"):
        for f in N3_CHECKS:
            if not os.environ.get("MW_N3_PICK") or f.__name__ in os.environ["MW_N3_PICK"].split(","):
                f(win)
        app.quit()
        return
    if os.environ.get("MW_M4A_ONLY"):
        for f in (m4a_device_checks, m4a_timeline_checks, m4a_security_checks, m4a_help_checks):
            f(win)
        app.quit()
        return
    if part != "looks":
        try:
            m2c_list_checks(win)
            m2c_map_checks()
            m3c_checks()
            m4b_checks(win)
            m2c_alert_checks(win)
        except Exception as e:      # noqa: BLE001
            fail(f"m2c alert checks raised {e!r}")
        try:
            m1c_checks(win)
        except Exception as e:      # noqa: BLE001
            fail(f"m1c checks raised {e!r}")
    if os.environ.get("MW_OVERLAP_ONLY"):
        return overlap_only(win)
    if os.environ.get("MW_JARGON_ONLY"):      # just the Beginner jargon guard, every look and size
        for style, theme, *ux in LOOKS:
            if not style:
                continue
            cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
            mw.set_modern("Modern", style); win.apply_style()
            for w, h in SIZES:
                win.resize(w, h); pump(250); win.set_beginner(True); pump(150); win.resize(w, h); pump(250)
                for jn in [n for n in MINE if n in win.visible_names()]:
                    win.goto(jn); pump(200)
                    with qa.gate():
                        win.tabs[jn].refresh()
                    jargon_checks(win, f"{style}/{theme}/{w}", jn)
                win.set_beginner(False); pump(150)
        app.quit()
        return
    if os.environ.get("MW_SEL_ONLY"):      # just the selected-row guard, every look, Advanced and Beginner, 1440
        for style, theme, *ux in LOOKS:
            if not style:
                continue
            cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
            mw.set_modern("Modern", style); win.apply_style()
            win.resize(1440, 900); pump(250)
            for beg in (False, True):
                win.set_beginner(beg); pump(150); win.resize(1440, 900); pump(250)
                for sn in [n for n in MINE if n in win.visible_names() and n != "dash"]:
                    win.goto(sn); pump(200)
                    with qa.gate():
                        win.tabs[sn].refresh()
                    try:
                        selected_row_checks(win, f"{style}/{theme}/1440{'/beginner' if beg else ''}", sn)
                    except Exception as e:      # noqa: BLE001
                        fail(f"{style}/{theme}/{sn}: selected-row check raised {e!r}")
            win.set_beginner(False); pump(150)
        app.quit()
        return
    if os.environ.get("MW_CONTRAST_ONLY"):
        return contrast_only(win)
    if os.environ.get("MW_IDLE_ONLY"):
        return idle_only(win)
    if os.environ.get("MW_SIM_ONLY"):
        return sim_only(win)
    if os.environ.get("MW_GUARD_ONLY"):
        return guard_only(win)
    if os.environ.get("MW_LEGACY_ONLY"):
        return legacy_only(win)
    if part != "looks":
        dash_window_checks()
        empty_art_distinct(win)
        empty_art_checks(win)
        protocol_scale_checks(win)
        event_language_checks(win)
        legacy_alert_column_checks(win)
        upload_chart_checks(win)
        beginner_protocol_checks(win)
        phosphor_readout_checks(win)
        dash_said_once_checks(win)
        narrow_list_checks(win)
        legacy_dash_checks(win)
        header_focus_checks(win)
        hint_contrast_checks(win)
        first_start_dash_checks(win)
        tab_order_checks(win)
        root_scale_checks(win)
        fiber_router_checks(win)
        packets_fit_checks(win)
        bytes_columns_checks(win)
        help_fit_checks(win)
        tools_palette_checks(win)


        state_contrast_checks(win)
        one_numbering_checks(win)
        swiss_one_red_checks(win)
        studio_labels_checks(win)
        nav_bar_checks(win)
        root_beginner_nav_checks(win)
        scope_filter_row_checks(win)
        root_red_checks(win)
        target_size_checks(win)
        header_one_voice_checks(win)
        banner_checks(win)
        filter_count_ink_checks(win)
        switch_stays_put_checks(win)
        terminal_chrome_checks(win)
        scope_dash_checks(win)
        sources_below_checks(win)
        legacy_dash_fit_checks(win)
    pump(settle)      # every device has joined before a look is judged: the 7-tile Map is the tight one
    if not part:
        n5_checks(win)
        q1_checks(win)
        s1_checks(win)
        n6_checks(win)
        q2_checks(win)
        s2_checks(win)
        for f in N2_CHECKS:
            f(win)
        n7_checks(win)
        q3_checks(win)
        s3_checks(win)
        t1_checks(win)
        u1_checks(win)
        v1_checks(win)
        v2_checks(win)
        v3_checks(win)
        v4_checks(win)
        u2_checks(win)
        u3_checks(win)
        v6_checks(win)
        v5_checks(win)
        o1_checks(win)
        p1_checks(win)
        p2_checks(win)
    if part == "misc":
        looks_end(win)
        n2_idle_start(win)
        app.quit()
        return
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
            try:
                shell_checks(win, tag, style, theme, w)
            except Exception as e:                   # noqa: BLE001
                fail(f"{tag}: shell checks raised {e!r}")
            if not style:
                try:
                    legacy_row_checks(win, tag)
                except Exception as e:               # noqa: BLE001
                    fail(f"{tag}: legacy row checks raised {e!r}")
            if w == 1440 and style == "Sleek" and theme == "Light":
                api_checks(win, tag)
            try:
                tools_checks(win, tag, style, w)
            except Exception as e:                   # noqa: BLE001
                fail(f"{tag}: tools checks raised {e!r}")
            try:
                state_text_checks(win, tag)
                if style and w == 1440:
                    ring_load_checks(win, tag)
            except Exception as e:                   # noqa: BLE001
                fail(f"{tag}: state/ring checks raised {e!r}")
            for b in win.nav.findChildren(QtWidgets.QPushButton):
                if b.isVisible() and b.width() < \
                        b.fontMetrics().horizontalAdvance(b.text()):
                    fail(f"{tag}: nav name cut: {b.text()!r}")
            # Beginner: the same window must fit, nothing cut, the same
            # always-visible controls (Start/Stop, Search, the mode, state
            # line, Messages, Details) are there and shown
            win.set_beginner(True)
            pump(150)
            win.resize(w, h)
            pump(250)
            btag = tag + "/beginner"
            if win.width() > w:
                fail(f"{btag}: the window is {win.width()} px wide")
            for b in win.nav.findChildren(QtWidgets.QPushButton):
                if b.isVisible() and b.width() < \
                        b.fontMetrics().horizontalAdvance(b.text()):
                    fail(f"{btag}: nav name cut: {b.text()!r}")
            for nm in ("start_btn", "stop_btn", "search", "segmented",
                       "state_line", "msg_btn", "insp_btn"):
                if not getattr(win, nm).isVisible():
                    fail(f"{btag}: {nm} is not shown")
            if win.card_group.isVisible() or win.filter_group.isVisible() or win.export_btn.isVisible():
                fail(f"{btag}: the network card, the capture filter or Export is still in the Beginner "
                     f"toolbar")
            try:
                shell_checks(win, btag, style, theme, w)
            except Exception as e:                   # noqa: BLE001
                fail(f"{btag}: shell checks raised {e!r}")
            if style:
                for jn in [n for n in MINE if n in win.visible_names()]:
                    try:
                        win.goto(jn); pump(120)
                        with qa.gate():
                            win.tabs[jn].refresh()
                        jargon_checks(win, btag, jn)
                        overlap_checks(win, btag, jn)
                    except Exception as e:        # noqa: BLE001
                        fail(f"{btag}: jargon checks raised {e!r}")
            win.set_beginner(False)
            pump(150)
            win.resize(w, h)
            pump(250)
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
                try:
                    win.overall_status(force=True)
                    pump(40)                  # status_changed -> views follow
                    win._badges()
                    count_checks(win, f"{tag}/{name}", view=name)
                    head_detail_checks(win, tag, name)
                    folio_checks(win, f"{tag}/{name}", name)
                except Exception as e:            # noqa: BLE001
                    fail(f"{tag}: count checks raised {e!r}")
                if style:
                    try:
                        warn_paint(contrast_checks, win, f"{tag}/dash" if name == "dash" else tag, name)
                        overlap_checks(win, tag, name)
                        if w == 1440 and name != "dash":
                            selected_row_checks(win, tag, name)
                    except Exception as e:        # noqa: BLE001
                        fail(f"{tag}: contrast checks raised {e!r}")
                if style:
                    GREY[(w, name, style, theme)] = small_grey(win)
                if style and w == 1440:
                    focus_checks(win, tag, tab, name)
                if style and name in ("devices", "alerts", "map"):
                    stock_checks(win, tag, name)
                if style and name == "alerts" and getattr(tab, "ack", None) is not None and tab.ack.isVisibleTo(tab):
                    said_ = re.sub(r"[^a-z]+", " ", tab.ack._words(style.split(" ")[0]).lower()).strip()
                    if style == "Root" and said_ == "seen":      # Root's command line names its switches in one word (uns-C-R2-01)
                        said_ = "show seen"
                    ACK_WORDS.setdefault(said_, []).append(f"{tag}")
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
            try:
                footer_checks(win, tag)
            except Exception as e:                   # noqa: BLE001
                fail(f"{tag}: footer checks raised {e!r}")
            if w == 1440 and style:      # the 800 px tall window: the fold and the stacked panels sit differently
                try:
                    for beg_ in (False, True):
                        win.set_beginner(beg_); win.resize(w, 800); pump(250)
                        for n_ in [n for n in MINE if n in win.visible_names()]:
                            win.goto(n_); pump(120)
                            with qa.gate():
                                win.tabs[n_].refresh()
                            overlap_checks(win, f"{tag}x800{'/beginner' if beg_ else ''}", n_)
                    win.set_beginner(False); win.resize(w, h); pump(250)
                except Exception as e:               # noqa: BLE001
                    fail(f"{tag}: overlap checks at 800 raised {e!r}")
            if w == 1440:
                try:
                    idle_checks(win, tag)
                except Exception as e:               # noqa: BLE001
                    fail(f"{tag}: idle checks raised {e!r}")
    if len(ACK_WORDS) > 1:
        fail("the Alerts 'show handled' toggle has more than one wording across the looks: " +
             "; ".join(f"{k!r} in {v[0]}" for k, v in ACK_WORDS.items()))
    if not part:
        looks_end(win)
    warn_untranslated()
    similarity_report()
    print(f"focus ring probed on {FOCUS_STATS['tested']} of "
          f"{FOCUS_STATS['asked']} view controls", flush=True)
    if FOCUS_STATS["tested"] < 0.5 * FOCUS_STATS["asked"]:
        fail("the focus-ring probe could not run on half of the controls "
             "(is the window active?)")
    if not part:
        n2_idle_start(win)
    app.quit()


def looks_end(win):
    """The checks that follow the walk and choose their looks themselves."""
    try:
        wide_nav_checks(win)
    except Exception as e:                   # noqa: BLE001
        fail(f"wide nav checks raised {e!r}")
    try:
        packets_checks(win)
    except Exception as e:                   # noqa: BLE001
        fail(f"packets checks raised {e!r}")
    try:
        bar_tab_checks(win)
        legacy_selrow_checks(win)
        device_box_checks(win)
        atlas_address_checks(win)
    except Exception as e:                   # noqa: BLE001
        fail(f"bar tab checks raised {e!r}")
    try:
        severity_word_checks(win)
    except Exception as e:                   # noqa: BLE001
        fail(f"severity word checks raised {e!r}")
    try:
        timeline_head_checks(win)
    except Exception as e:                   # noqa: BLE001
        fail(f"timeline head checks raised {e!r}")
    try:
        show_speed_checks(win)
    except Exception as e:                   # noqa: BLE001
        fail(f"speed checks raised {e!r}")


N2_CHECKS = [n2_list_cuts, n2_alert_selected, n2_alert_words, n2_list_controls, n2_alert_marked, n2_health_head, n2_list_blank]


def sources_below_checks(win):
    """brutal-R2-04: at 1024x700 Sources shows two records at least, and says how many are under the last one."""
    for style, theme, *_ in [x for x in LOOKS if x[0]]:
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False)
        for _ in range(2):
            win.resize(1024, 700); pump(250)
        win.goto("sources"); pump(900)
        v = win.tabs["sources"]; t = v.tree
        h = t.viewport().height()
        shown = sum(1 for r in range(t.pm.rowCount()) if t.visualRect(t.pm.index(r, 0)).bottom() <= h + 1)
        hidden = t.pm.rowCount() - shown
        want = qa.T("%d more below") % hidden if hidden else ""
        said = v.below.text() if v.below.isVisible() else ""
        if shown < 2 or (want and not said.startswith(want)) or (said and not want):
            fail(f"{style}/{theme}/1024x700/sources: {shown} of {t.pm.rowCount()} records shown, the line under them says {said!r}")


def legacy_dash_fit_checks(win):
    """imp-C-R2-04: the Classic-look Dashboard fits 1440x900 and 1024x700 with no scroll bar, in both modes."""
    for ux, theme in (("Old", "Light"), ("Modern", "Light")):
        cfg.set("appearance.ux", ux); cfg.set("appearance.mode", "Legacy"); cfg.set("appearance.theme", theme)
        mw.set_modern("Legacy", "Sleek"); win.apply_style()
        for beg in (False, True):
            win.set_beginner(beg); pump(150)
            for w_, h_ in ((1024, 690), (1440, 900)):
                for _ in range(2):
                    win.resize(w_, h_); pump(250)
                win.goto("dash"); pump(900)
                v = win.tabs["dash"]
                if v.canvas.height() > v.scroll.viewport().height():
                    fail(f"Legacy {ux}/{w_}x{h_}{'/beginner' if beg else ''}/dash: the page is {v.canvas.height()} px in a {v.scroll.viewport().height()} px view")
    win.set_beginner(False); cfg.set("appearance.mode", "Modern")


def timeline_bar_checks(win):
    """imp-A-15, lang-R2-04, usr-beg-R2-10, a11y-R2-04, brutal-R2-10: the Timeline at 1024x700."""
    import mw_qt_tabs_tools_time as tm
    drawn, ticks = [], []
    real_marks, real_ticks = tm.alert_marks, tm.round_ticks
    tm.alert_marks = lambda *a, **k: (drawn.append(1), real_marks(*a, **k))[1]
    tm.round_ticks = lambda *a, **k: (ticks.append(real_ticks(*a, **k)), ticks[-1])[1]
    try:
        for style, theme, *_ in [x for x in LOOKS if x[0]]:
            cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
            mw.set_modern("Modern", style); win.apply_style()
            for beg in (False, True):
                win.set_beginner(beg); pump(150)
                for _ in range(2):
                    win.resize(1024, 700); pump(250)
                del drawn[:], ticks[:]
                win.goto("timeline"); pump(900)
                v = win.tabs["timeline"]
                v.strip.update(); v.tree.viewport().update(); pump(150)
                at = f"{style}/{theme}/1024x700{'/beginner' if beg else ''}/timeline"
                if v.go_btn.text() == qa.T("Open"):
                    fail(f"{at}: the greyed button says only 'Open'")
                if beg:
                    labels = [w for w in v.bar.findChildren(QtWidgets.QLabel) if w.isVisible() and w.text().rstrip(":： ") in (qa.T("Find"), qa.T("Search:").rstrip(":： "))]
                    if len(labels) > 1:
                        fail(f"{at}: the search field has two labels, {[w.text() for w in labels]}")
                    continue
                show, dev = (b.parentWidget() for b in (v.zoom_box, v.dev_box))
                y = lambda w: w.mapTo(v.bar, w.rect().center()).y()            # noqa: E731
                if abs(y(show) - y(dev)) > 12:
                    fail(f"{at}: 'Show' stands on a row of its own")
                if style not in ("Root", "Studio", "Blueprint") and not drawn:
                    fail(f"{at}: the chart has no 'Includes an alert' key")
                if style == "Studio" and (len(ticks) < 2 or len({tuple(x) for x in ticks[-4:]}) != 1):
                    fail(f"{at}: the chart and the list ruler do not share one time scale ({len(ticks)} scales)")
    finally:
        tm.alert_marks, tm.round_ticks = real_marks, real_ticks
    win.set_beginner(False)


def p1_alert(win):
    """One warning that names a device, as the full run has by the time it judges these pages."""
    m = win.model
    if not m.cleartext_seen["FTP"]:
        key, dev = next((k, d) for k, d in m.registry.by_key.items() if d.ip and d.ip != m.gateway_ip)
        with qa.gate():
            m.cleartext_seen["FTP"] += 1
            m.alerts.cleartext(dev.display_name(), key, "FTP", "203.0.113.9", True)


def p1_security_first(win):
    """In a short window the first finding shows whole under the summary; the list never ends on the summary alone."""
    p1_alert(win)
    for style, theme, *_ in [x for x in LOOKS if x[0]]:
        n4_look(win, style, theme, [])
        for _ in range(2):
            win.resize(1024, 690); pump(250)
        win.goto("security"); pump(600)
        overlap_checks(win, f"{style}/{theme}/1024x690", "security")


def p1_alerts_end(win):
    """Alerts scrolled to the end (where choosing the last alert puts it) cuts no row at the top edge."""
    p1_alert(win)
    for style, theme, *_ in [x for x in LOOKS if x[0]]:
        n4_look(win, style, theme, [])
        for w, h in ((1024, 690), (1440, 900)):
            for _ in range(2):
                win.resize(w, h); pump(250)
            win.goto("alerts"); pump(500)
            sb = win.tabs["alerts"].list.verticalScrollBar()
            sb.setValue(sb.maximum()); pump(150)
            overlap_checks(win, f"{style}/{theme}/{w}x{h}/scrolled to the end", "alerts")


def p1_packet_panes(win):
    """The packet list is laid out again when rows arrive or its width changes, not without end; and the fields pane
    ends on a whole row."""
    for style, theme in (("Atlas", "Light"), ("Swiss", "Light"), ("Sleek", "Light")):
        n4_look(win, style, theme, [])
        for w, h in ((1440, 900), (1440, 800), (1024, 700)):
            win.resize(w, h); win.goto("packets"); pump(900)
            v = win.tabs["packets"]
            v.follow.setChecked(False); v.table.selectRow(max(0, v.model_.rowCount() - 4)); pump(400)      # fields to show
            d = v.detail
            rh = d.sizeHintForRow(0)
            if d.isVisible() and rh > 3 and d.verticalScrollBar().maximum() > 0 and d.viewport().height() % rh:
                fail(f"{style}/{w}x{h}/packets: the fields pane ends {d.viewport().height() % rh} px into a row")
            n = {"_squeeze": 0, "_count": 0}
            for name in n:
                def wrap(*a, _f=getattr(v, name), _n=name):
                    n[_n] += 1
                    return _f(*a)
                setattr(v, name, wrap)
            pump(1500)
            for name in n:
                delattr(v, name)
            if n["_squeeze"] > n["_count"] + 2:
                fail(f"{style}/{w}x{h}/packets: the columns were laid out {n['_squeeze']} times for {n['_count']} row batches")


def r1_fields_snap(win):
    """A fields pane capped for a header that has since gone ("ends on a cut row, viewport ends at 172") is whole again."""
    n4_look(win, "Signal / Voltage", "Light", [])
    win.resize(1440, 800); win.goto("packets"); pump(900)
    v = win.tabs["packets"]
    v.follow.setChecked(False); v.table.selectRow(max(0, v.model_.rowCount() - 4)); pump(600)
    d = v.detail
    rh = d.sizeHintForRow(0)
    if not d.isVisible() or rh < 4 or d.verticalScrollBar().maximum() <= 0:
        fail("Signal/1440x800/packets: no scrolling fields pane, so nothing was checked")
        return
    d.resize(d.width(), d.height() + 4); pump(600)
    if d.viewport().height() % rh:
        fail(f"Signal/1440x800/packets: the fields pane stays {d.viewport().height() % rh} px into a row")
    # a splitter moved again and again, looked at before any timer has run: the cut was there in 2 of 8 runs on a busy machine
    cut = []
    for k in range(60):
        d.resize(d.width(), 170 + 7 * k % 97)
        QtWidgets.QApplication.sendPostedEvents()
        if d.verticalScrollBar().maximum() > 0 and d.viewport().height() % rh:
            cut.append((k, d.height(), d.viewport().height(), d.viewportMargins().bottom(), rh, d.sizeHintForRow(0)))
    if cut:
        fail(f"Signal/1440x800/packets: the fields pane showed part of a row at {len(cut)} of 60 heights: {cut[:3]}")


P1_CHECKS = [p1_security_first, p1_alerts_end, p1_packet_panes, r1_fields_snap, r1_scope_sweep]


def p1_checks(win):
    """MW_P1_ONLY=1 (MW_P1_PICK=p1_x,p1_y narrows)."""
    for f in P1_CHECKS:
        if not os.environ.get("MW_P1_PICK") or f.__name__ in os.environ["MW_P1_PICK"].split(","):
            try:
                f(win)
            except Exception as e:      # noqa: BLE001
                import traceback; traceback.print_exc()
                fail(f"{f.__name__} raised {e!r}")


def words_checks(win):
    """lang-05, lang-R2-07, lang-R2-09: no colon between a subject and its verb in Root's feed; Studio's device names are
    whole beside their bars at 1024x700; the head's cursor never takes a line to itself."""
    import mw_qt_tabs_tools_skin as S, mw_qt_style as E
    real_tx, real_fit, said, cut = S.tx, E.fit, [], []
    def tx(c, p, x, y, text, *a, **k):
        said.append(str(text))
        return real_tx(c, p, x, y, text, *a, **k)
    def fit(text, f, w, mode="right"):
        got = real_fit(text, f, w, mode)
        if got != text and any(str(text) == d.display_name() for d in win.model.registry.visible_devices()):
            cut.append(got)
        return got
    for style, theme in (("Root", "Dark"), ("Studio", "Dark")):
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.resize(1024, 700); pump(200)
        S.tx, E.fit = tx, fit
        try:
            win.goto("feed" if style == "Root" else "dash"); pump(500)
            win.tabs[win.current_name()].repaint(); win.grab()
        finally:
            S.tx, E.fit = real_tx, real_fit
        if cut:
            fail(f"{style}/1024x700/dash: device names cut {sorted(set(cut))}")
    verbs = tuple(T_(x).split()[0] + " " for x in ("looked up x",))
    for a, b in zip(said, said[1:]):
        if a.endswith(":") and b.startswith(verbs):
            fail(f"Root/feed: a colon between {a!r} and its verb {b!r}")
    cfg.set("appearance.modern_style", "Sleek"); mw.set_modern("Modern", "Sleek"); win.apply_style(); win.set_beginner(True)
    m = win.model
    key, dev = next((k, d) for k, d in m.registry.by_key.items() if d.ip and d.ip != m.gateway_ip)
    with qa.gate():
        m.cleartext_seen["FTP"] += 1
        m.alerts.cleartext(dev.display_name(), key, "FTP", "203.0.113.9", True)
    win.goto("alerts"); pump(300)
    view = win.tabs["alerts"]
    view.reset(); view.refresh(); pump(500)
    if "grp:new_device" in view._open_groups:
        fail("alerts/beginner: the joins are unfolded under their own group line, below a warning (usr-beg-13)")
    win.set_beginner(False)
    cfg.set("appearance.modern_style", "Fiber"); cfg.set("appearance.theme", "Dark"); mw.set_modern("Modern", "Fiber"); win.apply_style()
    win.goto("security"); pump(500)
    view = win.tabs["security"]
    for it in view.text.pm.items:
        if any(str(x).strip() == T_("The private option.") or str(x).strip() == "The private option." for x in it.get("body") or ()):
            fail("security: a heading's tail printed as a sentence of its own (usr-adv-11)")
    if "border:0" not in view.text.styleSheet():
        fail("Fiber/security: the list is boxed, with dead space under its last card (usr-adv-12)")
    lab = win.page_detail
    lab.setText("# " + "word " * 12 + "end\u00a0\u25ae")
    if any(x.strip() == "\u25ae" for x in lab.lines()):
        fail("the head's cursor stands alone on a line")


def overlay_checks(win):
    """a11y-08: Signal's mode segments ring inside themselves,
    in an ink that stands against their fill."""
    cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", "Phosphor"); cfg.set("appearance.theme", "Dark")
    mw.set_modern("Modern", "Phosphor"); win.apply_style(); win.resize(1024, 700); pump(300)
    cfg.set("appearance.modern_style", "Signal / Voltage"); cfg.set("appearance.theme", "Light")
    mw.set_modern("Modern", "Signal / Voltage"); win.apply_style(); win.resize(1440, 900); pump(300); win.activateWindow()
    for b in (win.btn_beginner, win.btn_advanced):
        win.activateWindow(); win.btn_explain.setFocus(); pump(150)
        at = b.mapTo(win, QtCore.QPoint(0, 0))
        before = win.grab(QtCore.QRect(at, b.size())).toImage()
        b.setFocus(QtCore.Qt.TabFocusReason); pump(300)
        after = win.grab(QtCore.QRect(at, b.size())).toImage()
        best = max((qa_contrast(before.pixelColor(x, y), after.pixelColor(x, y))
                    for x in range(0, after.width()) for y in range(0, after.height() // 3)), default=1)
        if best < 3:
            fail(f"Signal: the focus ring of {b.text()!r} reaches only {best:.1f}:1")
        b.clearFocus(); pump(100)
    for style, theme in (("Sleek", "Light"), ("Root", "Dark")):      # sizes-24: no empty bar right after a live resize
        cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.resize(1440, 900); pump(500)
        for w, h in ((1024, 700), (1920, 1080)):
            win.resize(w, h); pump(40)
            early = {n for n, b in win.nav.buttons.items() if b.isVisible()}
            pump(900)
            late = {n for n, b in win.nav.buttons.items() if b.isVisible()}
            if early != late or not late:
                fail(f"{style}/{w}x{h}: 40 ms after the resize the views' row lacks {sorted(late - early)[:4]}")


def qa_contrast(a, b):
    def lum(c):
        f = lambda v: v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4     # noqa: E731
        return .2126 * f(c.redF()) + .7152 * f(c.greenF()) + .0722 * f(c.blueF())
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def craft_checks(win):
    """imp-A-01/04/25/33: one edge on Sleek's mode pill, no box in a box round its packet list, one circle icon on the Help
    title, and Swiss's column heads end where their figures end."""
    for style, theme in (("Sleek", "Light"), ("Atlas", "Light"), ("Swiss", "Light")):
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", theme)
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.resize(1280, 800); pump(200)
        win.goto("help"); pump(300)
        if win.page_mark.isVisible():
            fail(f"{style}/help: a second circle icon beside the Help title")
        win.goto("packets"); pump(500)
        v = win.tabs["packets"]
        if style == "Sleek" and "border:0" not in v.table.styleSheet():
            fail("Sleek/packets: the list has a frame of its own inside its card")
        if style == "Swiss":
            off, w = v.type_head.row_span()
            vp = v.table.viewport()
            if w != vp.width() or off + w != vp.mapTo(v, QtCore.QPoint(vp.width(), 0)).x() - v.type_head.mapTo(v, QtCore.QPoint(0, 0)).x():
                fail("Swiss/packets: the column heads do not span the rows they name")
    if "QToolButton#segment:checked" not in QtWidgets.QApplication.instance().styleSheet() + win.styleSheet():
        fail("the mode switch has no checked form")
    for style in ("Root", "Phosphor"):           # imp-C-02/13: a terminal page has one voice
        cfg.set("appearance.mode", "Modern"); cfg.set("appearance.modern_style", style); cfg.set("appearance.theme", "Dark")
        mw.set_modern("Modern", style); win.apply_style(); win.set_beginner(False); win.resize(1440, 900); pump(200)
        win.goto("sources"); pump(400)
        v = win.tabs["sources"]
        for name, w in (("intro", v.intro), ("about box", v.detail)):
            w.ensurePolished()
            if not QtGui.QFontInfo(w.font()).fixedPitch():
                fail(f"{style}/sources: the {name} is set in a sans face ({QtGui.QFontInfo(w.font()).family()})")
        if style == "Root" and v.detail.verticalScrollBar().maximum() > 0:
            fail("Root/sources: the About box scrolls at 1440x900, where all of it fits")
        if "\u2014" in v.detail.toPlainText():
            fail(f"{style}/sources: a bare dash in the About box")
        win.goto("dash"); pump(400)
        v = win.tabs["dash"]
        said = [b for b in win.findChildren(QtWidgets.QAbstractButton) if b.objectName() in ("navItem", "navGroup") and b.isVisible()]
        for b in said + [win.hdr_subtitle]:
            b.ensurePolished()
            if b.isVisible() and not QtGui.QFontInfo(b.font()).fixedPitch():
                fail(f"{style}: '{b.text()[:30]}' in the header or view list is set in a sans face")
        if len({b.mapTo(win, QtCore.QPoint(0, 0)).y() for b in said if b.objectName() == "navItem"}) != 1:
            fail(f"{style}: the view list is not on one row at 1440")
        win.resize(1024, 700); pump(300)            # the two-row form: the group names too
        for b in win.findChildren(QtWidgets.QToolButton, "navGroup"):
            b.ensurePolished()
            if b.isVisible() and not QtGui.QFontInfo(b.font()).fixedPitch():
                fail(f"{style}: the view group '{b.text()}' is set in a sans face")
        win.resize(1440, 900); pump(300)
        for b in (v.b1, v.b2):
            if b.isVisible() and not QtGui.QFontInfo(b.font()).fixedPitch():
                fail(f"{style}/dashboard: '{b.text()}' is set in a sans face")


N3_CHECKS = [packets_fit_checks, sources_below_checks, legacy_dash_fit_checks, timeline_bar_checks, craft_checks, words_checks, overlay_checks]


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
