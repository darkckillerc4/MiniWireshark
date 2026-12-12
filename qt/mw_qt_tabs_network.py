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
from mw_qt_app import QtTab, register_tab, T, load_style_engine

base = sys.modules["mw_qt_tabs_devices"]          # loaded first (name order)
CLASSIC = base.CLASSIC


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


class Canvas(QtWidgets.QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.nodes, self.centre, self.radius, self.sel = [], (0, 0), 10, None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(T("Network map"))
        self.setMouseTracking(True)

    def paintEvent(self, _ev):
        eng = load_style_engine()
        if eng is None:
            return
        p = QtGui.QPainter(self)
        try:
            eng.paint_map(p, self.width(), self.height(), self.nodes, self.centre, self.radius, self.sel)
        finally:
            p.end()

    def resizeEvent(self, _ev):
        self.view.relayout()

    def _at(self, pos):
        best = min(self.nodes, key=lambda n: (n["x"] - pos.x()) ** 2 + (n["y"] - pos.y()) ** 2, default=None)
        if best and (best["x"] - pos.x()) ** 2 + (best["y"] - pos.y()) ** 2 < 20 ** 2:
            return best
        return None

    def mousePressEvent(self, ev):
        n = self._at(ev.position())
        self.sel = n["key"] if n else None
        self.update()

    def mouseDoubleClickEvent(self, ev):
        n = self._at(ev.position())
        if n:
            self.view.win.inspect("device", n["key"])

    def mouseMoveEvent(self, ev):
        n = self._at(ev.position())
        self.setToolTip(n["info"] if n else "")

    def keyPressEvent(self, ev):
        keys = [n["key"] for n in self.nodes]
        if ev.key() in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Left, Qt.Key_Up) and keys:
            i = keys.index(self.sel) if self.sel in keys else -1
            self.sel = keys[(i + (1 if ev.key() in (Qt.Key_Right, Qt.Key_Down) else -1)) % len(keys)]
            self.update()
        elif ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.sel:
            self.view.win.inspect("device", self.sel)
        else:
            super().keyPressEvent(ev)


@register_tab
class MapView(QtTab):
    name = "map"
    page_head = False

    def build(self):
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.head = base.Head(); lay.addWidget(self.head)
        bar = QtWidgets.QWidget(); bar.setObjectName("toolbar"); fl = qa.FlowLayout(bar)
        self.topo = QtWidgets.QRadioButton(T("Topology (your LAN)")); self.topo.setChecked(True)
        self.conn = QtWidgets.QRadioButton(T("Connections (device → website → remote host)"))
        self.conn.setEnabled(False); self.conn.setToolTip(T(CLASSIC))
        fl.addWidget(self.topo); fl.addWidget(self.conn)
        lab = QtWidgets.QLabel(T("Device:")); fl.addWidget(lab)
        self.dev = QtWidgets.QComboBox(); self.dev.setAccessibleName(T("Show one device")); lab.setBuddy(self.dev)
        self.dev.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.dev.setMinimumContentsLength(12)
        self.dev.addItem(T("All devices"), "All devices"); self._choices = ["All devices"]
        self.dev.currentIndexChanged.connect(self.relayout); fl.addWidget(self.dev)
        self.off = QtWidgets.QCheckBox(T("Include offline devices")); self.off.toggled.connect(self.relayout)
        fl.addWidget(self.off)
        self.show_btn = later(fl, "Show ▾")
        self.reset_btn = later(fl, "Reset view")
        self.forget = later(fl, "Forget dragged positions")
        self.list_btn = later(fl, "List view")
        lay.addWidget(bar)
        self.canvas = Canvas(self); lay.addWidget(self.canvas, 1)
        self.legend = QtWidgets.QLabel(T("Letter = how sure a device is real: H high, M medium, L low, ? unconfirmed · "
                                         "hollow = offline · dashed line = logical (inferred) · ring = open alert"))
        self.legend.setObjectName("muted"); self.legend.setWordWrap(True); lay.addWidget(self.legend)
        self._sig = None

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
        grow = max(1.0, min(w, h) * .38 / max(radius, 1))  # round 8: the ring fills the page
        pos = {k: (cx + (x - cx) * grow, cy + (y - cy) * grow) for k, (x, y) in pos.items()}
        radius *= grow
        alerted = {a.device_key for a in m.alerts.alerts.values()
                   if a.severity in ("WARNING", "DANGER") and not getattr(a, "acknowledged", False)}
        nodes = []
        for d in devs:
            x, y = pos[d.key]
            letter = d.confidence[:1] if d.confidence != mw.CONFIDENCE_UNCONFIRMED else "?"
            nodes.append(dict(key=d.key, x=x, y=y, label=self.win.device_label(d), letter=letter,
                              hollow=d.live and d.state not in (mw.STATE_ACTIVE, mw.STATE_IDLE),
                              alert=d.key in alerted,
                              info=f"{self.win.device_label(d)}\n{d.ip or d.mac} · {d.confidence} confidence · "
                                   f"{mw.STATE_LABEL.get(d.state, d.state)}"))
        c = self.canvas
        c.nodes, c.centre, c.radius = nodes, (cx, cy), radius
        on = sum(not n["hollow"] for n in nodes)
        self.head.title = T("1 device around your router") if len(nodes) == 1 else \
            T("%d devices around your router") % len(nodes)
        self.head.detail = T("%d online. Lines are logical: they show who uses the router, not the cables.") % on
        self.head.warn = bool(alerted & {n["key"] for n in nodes})
        self.head.update(); c.update()

    def refresh(self):
        sig = tuple((k, d.state, d.confidence) for k, d in list(self.model.registry.by_key.items()))
        if sig != self._sig:
            self._sig = sig
            self.relayout()

    def reset(self):
        self._sig = None

    def on_style(self):
        self.head.update(); self.canvas.update()

    def controls(self):
        return [("map.topology", self.topo), ("map.connections", self.conn), ("map.device", self.dev),
                ("map.offline", self.off), ("map.show", self.show_btn), ("map.reset", self.reset_btn),
                ("map.forget", self.forget), ("map.list", self.list_btn), ("map.canvas", self.canvas)]

    def first_focus(self):
        return self.canvas


@register_tab
class HealthView(QtTab):
    name = "health"
    page_head = False
    ORDER = {"Needs attention": 0, "Degraded": 1, "Partly checked": 2, "Info": 3, "Healthy": 4, "Unknown": 5}

    def build(self):
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.head = base.Head(); lay.addWidget(self.head)
        bar = QtWidgets.QWidget(); bar.setObjectName("toolbar"); fl = qa.FlowLayout(bar)
        self.run = later(fl, "Run checks now")
        self.note = QtWidgets.QLabel(""); self.note.setObjectName("muted"); self.note.setWordWrap(True)
        self.note.setMinimumWidth(420)
        fl.addWidget(self.note)
        lay.addWidget(bar)
        self.items = QtGui.QStandardItemModel(self)
        self.list = QtWidgets.QListView(); self.list.setObjectName("healthList"); self.list.setModel(self.items)
        self.list.setItemDelegate(base.RowDelegate(self.list, "paint_alert_row", "ALERT_H"))
        self.list.setUniformItemSizes(True); self.list.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.list.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.list.setAccessibleName(T("Network health checks"))
        lay.addWidget(self.list, 1)
        self.app = CoreApp(self.win)
        self._sig = None

    def refresh(self):
        labels = dict(qa.mw.HealthTab.CHECKS)
        try:
            res = self.app.health_summary()
            note = self.app.health_note()
            why = self.app.health_checks_blocked()
        except Exception:                            # noqa: BLE001
            qa.mw.LOG.exception("Qt health")
            res, note, why = {}, "", ""
        rows = sorted(((k, st, txt) for k, (st, txt) in res.items() if k in labels and k != "overall"),  # Overall is the headline
                      key=lambda r: (self.ORDER.get(r[1], 9), list(labels).index(r[0])))
        bad = [r for r in rows if r[1] in ("Needs attention", "Degraded")]
        self.head.title = T("Your network looks healthy") if not bad else (
            T("1 thing needs a look") if len(bad) == 1 else T("%d things need a look") % len(bad))
        self.head.detail = ((T(labels[bad[0][0]]) + ": " + T(bad[0][2])) if len(bad) == 1 else  # the advice, whole
                            ", ".join(T(labels[r[0]]) for r in bad[:3]) if bad else
                            T("%d checks, none with a problem") % len(rows))
        self.head.warn = bool(bad); self.head.update()
        self.note.setText(T(note) if note else "")
        self.run.setToolTip(T(why) if why else T(CLASSIC))
        sig = tuple(rows)
        if sig == self._sig:
            return
        self._sig = sig
        self.items.clear()
        for i, (k, st, txt) in enumerate(rows):
            d = dict(key=k, sev=st, when="", reason=T(labels[k]), who=T(txt), conf="", count=1, status="", ack=False)
            it = QtGui.QStandardItem(d["reason"])
            it.setData(k, base.KEY); it.setData(d, base.ROW); it.setData(i, base.RANK)
            it.setToolTip("%s: %s\n%s" % (d["reason"], T(st), d["who"]))
            it.setAccessibleDescription("%s, %s" % (T(st), d["who"]))
            self.items.appendRow(it)

    def reset(self):
        self._sig = None

    def on_style(self):
        self._sig = None
        self.list.doItemsLayout(); self.head.update()
        self.refresh()

    def controls(self):
        return [("health.run", self.run), ("health.list", self.list)]

    def first_focus(self):
        return self.list
