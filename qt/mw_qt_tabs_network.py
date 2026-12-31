"""MiniWireshark V6 Modern on Qt: Map and Health (themes thread; see CONTRACT.md).

Map: the core's own ring layout (MapTab.layout_topology), drawn by the style
engine's paint_map; a click picks a device, a double-click opens it.
Health: the core's checks (MiniWireshark.health_summary), each painted in the
style's alert form; only a problem is loud.
"""
import sys
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T

base = sys.modules["mw_qt_tabs_devices"]          # loaded first (name order)
CLASSIC = base.CLASSIC


def board():
    return sys.modules["mw_qt_tabs_net_a0board"]


def _txt():
    return sys.modules["mw_qt_tabs_net_text"]


class _H(dict):
    def get(self, k, d=None):
        return _txt().HEALTH_DO.get(k, d)


HEALTH_DO = _H()


def later(fl, label):
    b = QtWidgets.QPushButton(T(label)); b.setToolTip(T(CLASSIC)); b.setEnabled(False)
    fl.addWidget(b)
    return b


class CoreApp:
    """The core app's plain-logic methods, run against the Qt window (what is
    not on the window comes from the core class; live-only probes are absent)."""

    def __init__(self, win):
        self._win = win
        self.health_culprit = None
        self.wifi = None                # no Wi-Fi probe in the Qt window yet: the check says Unknown
        self.iface_scores = {}
        self.current_iface_label = ""

    def __getattr__(self, n):
        if n != "_win" and hasattr(self._win, n):
            return getattr(self._win, n)
        if n.startswith("__"):
            raise AttributeError(n)
        v = getattr(qa.mw.MiniWireshark, n, None)  # shortcut: a Tk-only state the Qt window lacks reads as None (its "not set")
        return v.__get__(self) if callable(v) else v


def maps():
    return sys.modules["mw_qt_tabs_net_map"]


class Canvas(QtWidgets.QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.nodes, self.centre, self.radius, self.sel = [], (0, 0), 10, None
        self.hot, self.legend = [], False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(T("Network map"))
        self.setMouseTracking(True)

    def paintEvent(self, _ev):
        b = board()
        e, style, dark, t = b.look()
        if e is None:
            return
        p = QtGui.QPainter(self)
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing); p.setRenderHint(QtGui.QPainter.TextAntialiasing)
            self.hot = []
            ink = b.Ink(p, e, style, dark, t, self.hot)
            maps().paint(ink, style, self.nodes, self.centre, self.sel, self.width(), self.height(), self.legend,
                         beg=bool(getattr(getattr(self.view, "win", None), "beginner_mode", False)))
            if self.hasFocus():
                p.setBrush(Qt.NoBrush); p.setPen(e.pen(self.view.win.tok("focus"), 2)); p.drawRect(QtCore.QRectF(1, 1, self.width() - 2, self.height() - 2))
        finally:
            p.end()

    def resizeEvent(self, _ev):
        self.view.relayout()

    def _at(self, pos):
        row = next((n for n in self.nodes if n.get("hit") is not None and n["hit"].contains(pos)), None)
        if row:
            return row
        best = min(self.nodes, key=lambda n: (n["x"] - pos.x()) ** 2 + (n["y"] - pos.y()) ** 2, default=None)
        if best and (best["x"] - pos.x()) ** 2 + (best["y"] - pos.y()) ** 2 < 22 ** 2:
            return best
        return None

    def mousePressEvent(self, ev):
        self.setFocus()
        for r, _k, act in self.hot:
            if r.contains(ev.position()):
                self.legend = not self.legend; self.update(); return
        n = self._at(ev.position())
        self.sel = n["key"] if n else None
        self.update()

    def mouseDoubleClickEvent(self, ev):
        n = self._at(ev.position())
        if n:
            self.view.win.inspect("device", n["key"])

    def mouseMoveEvent(self, ev):
        n = self._at(ev.position())
        self.setToolTip(n["info"] if n else (T("What do the marks mean? Click the question mark.") if any(r.contains(ev.position()) for r, _k, _a in self.hot) else ""))

    def keyPressEvent(self, ev):
        keys = [n["key"] for n in self.nodes]
        if ev.key() in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Left, Qt.Key_Up) and keys:
            i = keys.index(self.sel) if self.sel in keys else -1
            self.sel = keys[(i + (1 if ev.key() in (Qt.Key_Right, Qt.Key_Down) else -1)) % len(keys)]
            n = next(x for x in self.nodes if x["key"] == self.sel)
            self.view.scroll.ensureVisible(int(n["x"]), int(n["y"]), 0, 60)
            self.update()
        elif ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.sel:
            self.view.win.inspect("device", self.sel)
        elif ev.key() in (Qt.Key_Question, Qt.Key_F1) or ev.text() == "?":
            self.legend = not self.legend; self.update()
        else:
            super().keyPressEvent(ev)


@register_tab
class MapView(QtTab):
    name = "map"
    page_head = True

    def build(self):
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        bar = self.bar = base.bars().StyleBar(self); fl = bar
        self.topo = QtWidgets.QRadioButton(T("Topology")); self.topo.setChecked(True)
        self.topo.setToolTip(T("Topology (your LAN)"))
        self.conn = QtWidgets.QRadioButton(T("Connections"))
        self.conn.setEnabled(False); self.conn.setToolTip(T(CLASSIC))
        self.topo.setObjectName("segFirst"); self.conn.setObjectName("segLast")
        fl.addWidget(self.topo); fl.addWidget(self.conn)
        self.dev = QtWidgets.QComboBox(); self.dev.setAccessibleName(T("Show one device"))
        self.dev.addItem(T("All devices"), "All devices"); self._choices = ["All devices"]
        self.dev.currentIndexChanged.connect(self.relayout)
        self.devf = qa.field(T("Device:"), self.dev)
        fl.addWidget(self.devf)
        self.off = base.bars().Toggle(T("Show offline devices"), T("offline devices")); self.off.toggled.connect(self.relayout)
        fl.addWidget(self.off)
        # the four classic-only commands live in one "View" menu: shown, explained, not live yet
        self.view_btn = QtWidgets.QPushButton(T("View")); self.view_btn.setAccessibleName(T("View options"))
        vm = QtWidgets.QMenu(self.view_btn); vm.setToolTipsVisible(True)
        for lab in ("Reset view", "Reset layout", "List view", "Show"):
            a = vm.addAction(T(lab)); a.setEnabled(False); a.setToolTip(qa.NOT_YET_text())
        self.view_btn.setMenu(vm)
        fl.addWidget(self.view_btn)
        lay.addWidget(bar)
        self.bar_widgets = []
        self.canvas = Canvas(self)
        self.scroll = QtWidgets.QScrollArea(); self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.setWidget(self.canvas); lay.addWidget(self.scroll, 1)      # a long schematic scrolls
        self.empty = self.win.empty_state(self, "nodata", "No devices yet", "Start watching and your devices appear around your router.")
        lay.addWidget(self.empty, 1); self.empty.hide()
        self._sig = None

    def _fit_dev(self, *_a):
        """As wide as the chosen words, so the arrow stays by them (uxp-C-R6-01); the open list keeps the longest whole."""
        d = self.dev; d.ensurePolished(); fm = d.fontMetrics()
        d.view().setMinimumWidth(max(fm.horizontalAdvance(d.itemText(i)) for i in range(d.count())) + 32)
        d.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        d.setMaximumWidth(16777215); d.setMinimumContentsLength(1)
        d.setFixedWidth(max(120, fm.horizontalAdvance(d.currentText()) + 56))
        self.devf.setMaximumWidth(16777215); self.devf.ensurePolished()
        self.devf.setMaximumWidth(self.devf.sizeHint().width())

    def _shim(self):
        mw = qa.mw
        sh = types.SimpleNamespace(KIND_ORDER=mw.MapTab.KIND_ORDER, _ui_scale=lambda: 1.0,
                                   _positions_store=lambda: (self.win.config.get("map.positions", {}) or {}).get(
                                       getattr(self.win, "network_fp", None) or "default", {}),
                                   model=self.model)
        return sh

    def relayout(self, *_a):
        mw = qa.mw; m = self.model; sh = self._shim()
        ch = mw.BaseTab.device_choices(sh)
        if ch != self._choices:
            cur = self.dev.currentData() or "All devices"
            self.dev.blockSignals(True); self.dev.clear()
            for c in ch:
                self.dev.addItem(T(c) if c == "All devices" else c, c)
            self.dev.setCurrentIndex(max(0, self.dev.findData(cur))); self.dev.blockSignals(False)
            self._choices = ch
        self._fit_dev()
        key = mw.BaseTab.device_key_from_choice(sh, self.dev.currentData())
        devs = [d for d in m.registry.by_key.values()
                if (not d.live) or d.state in (mw.STATE_ACTIVE, mw.STATE_IDLE) or
                (self.off.isChecked() and d.state == mw.STATE_INACTIVE)]
        if key:
            devs = [d for d in devs if d.key == key]
        gw = m.gateway_ip
        devs = sorted((d for d in devs if d.ip != gw or not gw), key=lambda d: d.display_name())[:400]
        w, h = max(self.canvas.width(), 200), max(self.canvas.height(), 160)
        # the core puts the ring at 36 % of the width (its list sits right); here it is the whole page
        pos, (cx, cy), radius = mw.MapTab.layout_topology(sh, devs, w / .72, h)
        grow = max(1.0, min(w, h) * .42 / max(radius, 1))  # the ring fills the page (0.42 of the short side)
        pos = {k: (cx + (x - cx) * grow, cy + (y - cy) * grow) for k, (x, y) in pos.items()}
        radius *= grow
        alerted = self._alerted()
        nodes = []
        for d in devs:
            x, y = pos[d.key]
            letter = d.confidence[:1] if d.confidence != mw.CONFIDENCE_UNCONFIRMED else "?"
            nodes.append(dict(key=d.key, x=x, y=y, label=mw.translate_cell(self.win.device_label(d)), letter=letter, kind=d.type or "unknown",
                              w=int((d.bytes_up or 0) + (d.bytes_down or 0)),
                              hollow=d.live and d.state not in (mw.STATE_ACTIVE, mw.STATE_IDLE),
                              alert=d.key in alerted,
                              info=f"{mw.translate_cell(self.win.device_label(d))}\n{d.ip or d.mac} · " + T("How sure: %s") % T(d.confidence) + " · "
                                   + T(mw.STATE_LABEL.get(d.state, d.state))))
        c = self.canvas
        _e, style, _d, _t = board().look()
        c.nodes = nodes
        room = self.scroll.viewport().height()
        low = (getattr(maps().get(style), "low", 0) or maps().LOW) if nodes else 0        # sizes-R3-01/02: a short window scrolls; the drawing is never squeezed
        c.centre = maps().place(style, nodes, c.width(), max(room, low)) if nodes else (cx, cy)
        tall = max(low, getattr(maps().get(style), "need_h", 0)) if nodes else 0
        if tall != c.minimumHeight():
            c.setMinimumHeight(tall)
        c.radius = radius
        on = sum(not n["hollow"] for n in nodes)
        st = self.win.overall_status()
        title = qa.split_emoji(self.win.tab_label("map"))[1]
        what = T("1 device around your router") if len(nodes) == 1 else T("%d devices around your router") % len(nodes)
        live = self.win.is_live() if hasattr(self.win, "is_live") else True
        maps().LIVE[0] = live
        lines = bool(nodes) and style != "Root"      # usr-beg-R3-05: said only over a drawing that has lines
        if live:
            msg = what + ". " + (T("%d online. Lines show who uses the router. They are not real cables.") if lines else T("%d online.")) % on
        else:                                        # nothing is watched: no "online"
            msg = what + ". " + (self.win.stale_text() or T("Not watching")) + "."
            if lines:
                msg += " " + T("Lines show who uses the router. They are not real cables.")
        if alerted & {n["key"] for n in nodes}:
            msg += " " + T("Red marks a device with an open alert.")
        self.win.set_head("map", title, msg,
                          "warn" if alerted & {n["key"] for n in nodes} else st.level)
        beg = bool(self.win.beginner_mode)
        base.menu_arrow(self.view_btn, T("View"))
        self.bar.set_beginner(beg)
        self.bar.mark(self.dev, essential=True)
        self.topo.setText(T("Who talks to whom") if beg else T("Topology (your LAN)"))
        self.scroll.setVisible(bool(nodes)); self.empty.setVisible(not nodes)
        if not nodes:
            from mw_qt_tabs_devices import offer_start
            idle = self.ctl.data_mode == "idle"
            if not idle:
                self.empty.set(action=self.empty._default_action())
            offer_start(self.empty, self.win, idle)
        c.update()

    def _alerted(self):
        return {a.device_key for a in list(self.model.alerts.alerts.values())
                if a.severity in ("WARNING", "DANGER") and not getattr(a, "acknowledged", False)}

    def refresh(self):
        # everything the drawing prints: each name and figure (as written, so a few bytes do not redraw), and the alerts
        fmt = qa.load_style_engine().fmt_size
        sig = (tuple((k, d.state, d.confidence, self.win.device_label(d), fmt((d.bytes_up or 0) + (d.bytes_down or 0)))
                     for k, d in list(self.model.registry.by_key.items())), frozenset(self._alerted()),
               bool(self.win.beginner_mode), self.win.is_live(), self.canvas.size().toTuple())
        if sig != self._sig:
            self._sig = sig
            self.relayout()

    def reset(self):
        self._sig = None

    def on_style(self):
        self.relayout()

    def controls(self):
        return [("map.topology", self.topo), ("map.connections", self.conn), ("map.device", self.dev),
                ("map.offline", self.off), ("map.view", self.view_btn), ("map.canvas", self.canvas)]

    def first_focus(self):
        return self.canvas


def tr_check(txt):
    """The core words a few checks with numbers inside; translate them by their template."""
    import re
    m = re.match(r"About ([\d.]+)% of TCP data packets looked re-sent \(possible congestion or weak Wi-Fi\)\. Detected approximately\.$", txt or "")
    if m:
        return qa.mw._local_numbers(T("About %s%% of TCP data packets looked re-sent (possible congestion or weak Wi-Fi). Detected approximately.")
                                    % m.group(1), getattr(qa.mw, "CURRENT_LOCALE", "en"))      # "0,0 %" in French, as the sizes
    return T(txt) if txt else ""


@register_tab
class HealthView(QtTab):
    name = "health"
    page_head = True
    SEV = {"Needs attention": "danger", "Degraded": "warning", "Info": "info", "Healthy": "ok",
           "Partly checked": "unknown", "Unknown": "unknown"}
    ORDER = {"danger": 0, "warning": 1, "unknown": 2, "ok": 3, "info": 4}

    def build(self):
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        bar = self.bar = base.bars().StyleBar(self); fl = bar
        self.run = QtWidgets.QPushButton(T("Run checks now")); self.run.setObjectName("primary")
        self.run.clicked.connect(self._run); fl.addWidget(self.run)
        self.note = QtWidgets.QLabel(""); self.note.setObjectName("muted"); self.note.setWordWrap(True)
        self.note.setMinimumWidth(420)
        fl.addWidget(self.note)
        self.start = QtWidgets.QPushButton(T("Start watching")); self.start.setObjectName("primary")
        self.start.clicked.connect(lambda: self.win.start_capture()); fl.addWidget(self.start)
        self.demo = QtWidgets.QPushButton(T("Try Demo Mode")); self.demo.clicked.connect(lambda: self.win.toggle_demo())
        fl.addWidget(self.demo)
        bar.mark(self.run, essential=True); bar.mark(self.start, essential=True)
        lay.addWidget(bar)
        self.list = board().Board(self.win, "health", T("Network health checks"))
        self.list.toggled.connect(self._toggle)
        lay.addWidget(self.list, 1)
        self.empty = self.win.empty_state(self, "nodata", "Nothing checked yet", "Start watching, then press Run checks now.")
        lay.addWidget(self.empty, 1); self.empty.hide()
        self.app = CoreApp(self.win)
        self._sig = None; self._open = False; self._why = ""

    def _fit_note(self):
        self.note.ensurePolished()                  # the look's own font, or a sentence breaks with room to spare
        room = max(420, self.width() - self.run.sizeHint().width() - 80)
        self.note.setMinimumWidth(max(420, min(room, self.note.fontMetrics().horizontalAdvance(self.note.text()) + 12)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit_note()      # also when the page gets its width after the words were set

    def _toggle(self, _k):
        self._open = not self._open
        self._sig = None; self.refresh()

    def _run(self):
        pr = getattr(self.ctl, "prober", None)
        if pr is None or self._why:
            return
        pr.run_now.set()
        self.win.set_busy(T("Checking your network..."))
        QtCore.QTimer.singleShot(4000, lambda: self.win.set_busy(None))

    def refresh(self):
        labels = dict(qa.mw.HealthTab.CHECKS)
        try:
            res = self.app.health_summary()
            note = self.app.health_note()
            why = self.app.health_checks_blocked()
        except Exception:                            # noqa: BLE001
            qa.mw.LOG.exception("Qt health")
            res, note, why = {}, "", ""
        demo = self.ctl.data_mode == "demo"
        self._why = T("Demo data: the checks use example data, so there is nothing to run.") if demo else (T(why) if why else "")
        if getattr(self.ctl, "prober", None) is None and not self._why:
            self._why = T("Checks run from the classic window for now.")
        self.run.setEnabled(not self._why)
        self.run.setToolTip(self._why or T("Check the router, DNS and the Internet now (a few tiny test connections)."))
        self.note.setText(self._why or (T(note) if note else ""))
        self._fit_note()
        rows = [(k, self.SEV.get(st, "unknown"), txt_) for k, (st, txt_) in res.items() if k in labels and k != "overall"]
        live = self.win.is_live() if hasattr(self.win, "is_live") else True
        age = getattr(self.win, "last_reading_age", None)
        never = not live and age is not None and age() is None  # nothing was ever read: there was no "last check"
        if never:
            rows = [(k, "unknown", "") for k, _sev, _t in rows]
        offer = never and self.ctl.data_mode == "idle"
        self.start.setVisible(offer); self.demo.setVisible(offer); self.run.setVisible(not offer)
        stale_ok = 0; self._stale = set(); self._last = {}
        if not live and not never:                               # nothing is being checked: an old "fine" is not a verdict
            for i_, r_ in enumerate(rows):
                if r_[1] in ("ok", "info"):
                    stale_ok += 1; self._stale.add(r_[0]); self._last[r_[0]] = r_[1]; rows[i_] = (r_[0], "unknown", r_[2])
                elif r_[1] == "unknown":             # never ran: still "Not live", one word, never "Not checked" beside it
                    self._stale.add(r_[0])
        order = list(labels)
        rows.sort(key=lambda r: (self.ORDER.get(r[1], 9), order.index(r[0])))
        n = len(rows); cnt = {k: sum(1 for r in rows if r[1] == k) for k in ("danger", "warning", "info", "ok", "unknown")}
        bad = cnt["danger"] + cnt["warning"]
        st = self.win.overall_status()
        title = qa.split_emoji(self.win.tab_label("health"))[1]
        if stale_ok and not bad:
            said = T("Checks only run while watching").lower() in self._why.lower()      # the line under the head already says it
            detail = ("" if said else T("Checks only run while watching") + ". ") + (T("%d of %d were fine at the last check") % (stale_ok, n))
            level = "notice"
        elif not rows or (cnt["unknown"] == n):
            left = T("%d of %d checks haven't run.") if offer else T("%d of %d checks haven't run. Start watching, then Run checks now.")     # uxp-A-R4-06: no button by that name before Start
            detail = T("Nothing checked yet") + ". " + (left % (cnt["unknown"], n) if n else "")
            level = "unknown"
        else:
            fine = cnt["ok"] + cnt["info"]
            own = T("1 thing to look at here") if bad == 1 else T("%d things to look at here") % bad      # this page's count, said as such: the total is in the chrome
            counts = [T("%d fine") % fine] + (
                [T("%d not checked yet") % cnt["unknown"]] if cnt["unknown"] else [])
            detail = ", ".join(counts)
            if bad:                                  # what needs a look comes first, its name right beside it (not after "not checked")
                names = [T(labels[r[0]]) for r in rows if r[1] in ("danger", "warning")][:2]
                detail = qa.labelled(own, ", ".join(names)) + " \u00b7 " + " \u00b7 ".join(counts)
                level = "danger" if cnt["danger"] else "warn"      # the worst level it counts (dvz-A-R6-05)
                if st.n_alert:
                    detail += ". " + (T("1 more thing is on the Alerts page") if st.n_alert == 1 else T("%d more things are on the Alerts page") % st.n_alert)
            elif st.n_alert:                         # the open items are alerts, not health checks
                detail = T("No health check needs attention") + ". " + detail + ". " + (
                    T("1 alert is on the Alerts page") if st.n_alert == 1 else T("%d alerts are on the Alerts page") % st.n_alert)
                level = st.level if st.level in ("warn", "danger") else "warn"
            elif cnt["unknown"]:
                detail = T("Nothing wrong so far") + ". " + detail; level = "notice"
            else:
                detail = T("Your network looks fine") + ". " + detail; level = "ok" if st.level == "ok" else st.level
        stale = self.win.stale_text() if hasattr(self.win, "stale_text") else ""
        if stale:
            detail = detail.strip().rstrip(".") + ". " + stale
        self.win.set_head("health", title, detail.strip(), level)
        sig = (tuple(rows), live, self._open, bool(self.win.beginner_mode), self._why, board().look()[1])
        if sig == self._sig:
            return
        self._sig = sig
        beg = bool(self.win.beginner_mode)
        ents = []; i = 0
        if offer:              # before Start: each check's name over what it looks at; the head says the state, once
            ents = [dict(kind="row", key=k, sev="unknown", title=T(_txt().BEG_TITLE[k]) if beg and k in _txt().BEG_TITLE else T(labels[k]),
                         detail=T(_txt().WATCHES.get(k, "")), todo="", n=n_, i=n_, beg=beg, stale=False, never=True, idle=False, last="", plan=True,
                         tip=T(_txt().WATCHES.get(k, ""))) for n_, k in enumerate(sorted((r[0] for r in rows), key=list(labels).index), 1)]
            self.list.set_entries(ents, dict(counts=cnt, total=n, stale=0, last_ok=0, plan=True))
            self.body_show(bool(rows))
            return
        def mk(k, sev, txt_):
            nonlocal i
            i += 1
            sev = "ok" if sev == "info" else sev       # a check that passed with a note is Fine: the mark and the word agree
            todo = T(HEALTH_DO.get(k, "")) if sev in ("danger", "warning") and HEALTH_DO.get(k) else ""
            title = T(_txt().BEG_TITLE[k]) if beg and k in _txt().BEG_TITLE else T(labels[k])
            if k in self._stale:                 # no figure under a Not live badge, and the sentence is said once (the page head), not on every row
                txt_ = ""
            elif beg and k == "vpn" and (txt_ or "").startswith("No VPN"):
                txt_ = T("No VPN in use.")      # there is no VPN to look fine
            elif beg and sev == "unknown" and live and k == "switch":
                txt_ = T("Nothing to report for a cable connection. This is normal on Wi-Fi.")     # uxp-A-R3-06
            elif beg and sev == "unknown" and live and k == "wifi":
                txt_ = tr_check(txt_)           # nothing was read: say that, not "it looks fine"
            elif never:                          # nothing was ever read: the head says so once (usr-beg-R3-12)
                txt_ = ""
            elif beg and sev == "unknown":       # a Beginner's tile always says something: when the check runs
                txt_ = T("Checked only while watching")
            elif beg:                            # a Beginner reads one plain sentence; the figures stay in the tooltip
                txt_ = T((_txt().BEG_BAD if sev in ("danger", "warning") else _txt().BEG_OK).get(k, "")) if sev != "unknown" else ""
            else:
                txt_ = tr_check(txt_)
            if todo and txt_:
                k_ = txt_.lower().find(todo.strip(" .").lower()[:16])
                if k_ >= 0:                      # the sentence already ends with this advice: keep it once (as What to do), never cut mid-word
                    txt_ = txt_[:k_].rstrip(" .:;,-\u2014") 
                    txt_ = txt_ + "." if txt_ else txt_
            return dict(kind="row", key=k, sev=sev, title=title, detail=txt_, todo=todo, n=i, i=i, beg=beg, stale=k in self._stale,
                        never=never,
                        idle=k in self._stale and sev == "unknown", last="ok" if self._last.get(k) == "info" else self._last.get(k, ""),
                        tip="%s\n%s" % (qa.labelled(title, board().sys_word(sev)), txt_ or T("Checks only run while watching.")))
        att = [r for r in rows if r[1] in ("danger", "warning")]; unk = [r for r in rows if r[1] == "unknown"]
        ok = [r for r in rows if r[1] == "ok"]; info = [r for r in rows if r[1] == "info"]
        stale_n = sum(1 for r in unk if r[0] in self._stale)
        fold = beg and board().look()[1] == "Fiber"
        sects = [("att", T("Needs attention (%d)"), att), ("unk", T("Last results, not checked now (%d)") if stale_n else T("Not checked (%d)"), unk), ("ok", T("Fine (%d)"), ok + info)]
        if fold:
            sects.insert(1, sects.pop())                     # the one folded row stays on the first screen
        for key, ttl, grp in sects:
            if grp and key == "ok" and fold:
                # M-134: a Beginner's Fiber page folds the fine checks into one row; what needs attention stays open
                say = T("1 check is fine") if len(grp) == 1 else T("%d checks are fine") % len(grp)
                ents.append(dict(kind="group", key="g:ok", sev="ok", title=say, open=self._open,
                                 act=T("Hide") if self._open else T("Show"), tip="",
                                 # a row's other fields too: another look may lay this entry out before the page rebuilds
                                 detail="", todo="", n=0, i=0, beg=True, stale=False, idle=False, last=""))
                if self._open:
                    ents += [mk(*r) for r in grp]
            elif grp:
                ents.append(dict(kind="head", key="h:" + key, title=ttl % len(grp), beg=beg, stale=key == "unk" and bool(stale_n)))
                ents += [mk(*r) for r in grp]
        self.list.set_entries(ents, dict(counts=cnt, total=n, stale=stale_n, last_ok=stale_ok))
        self.body_show(bool(rows))

    def body_show(self, has):
        self.list.setVisible(has); self.empty.setVisible(not has)

    def reset(self):
        self._sig = None

    def on_style(self):
        self._sig = None; self.list.skins = {}
        # Run checks now, when off, is the look's own disabled button: a dashed box read as a drop zone (uns-A-R5-03)
        self.refresh(); self.list.relayout()
        # Signal's controls stand on a tinted strip, where the muted ink reads under 4.5:1: the reason takes one
        # step stronger (a11y-R5-02)
        dark = bool(qa.load_style_engine().STATE.get("dark"))
        self.note.setStyleSheet("color:%s;" % ("#a9a9a2" if dark else "#4a463c")
                                if self.win.style_name() == "Signal / Voltage" else "")

    def controls(self):
        return [("health.run", self.run), ("health.list", self.list)]

    def first_focus(self):
        return self.list
