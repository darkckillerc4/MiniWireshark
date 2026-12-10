"""MiniWireshark V6 Modern on Qt: the Alerts view (themes thread; see CONTRACT.md).

Words and filters are the core's AlertsTab (values, _visible, related_name);
the style engine paints each alert in its style's form. Severity is always a
word or a mark as well as a colour.
"""
import sys
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T
KEY, ROW, RANK = Qt.UserRole + 1, Qt.UserRole + 2, Qt.UserRole + 3  # as in mw_qt_tabs_devices


def shared():
    """The Devices view's head and row delegate (that file is loaded by the shell as its own module)."""
    return sys.modules["mw_qt_tabs_devices"]

CLASSIC = "Opens in the classic window for now."


@register_tab
class AlertsView(QtTab):
    name = "alerts"
    page_head = False

    SEVS = (("All", "All"), ("DANGER", "Danger"), ("WARNING", "Warning"), ("INFO", "Info"))

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.head = shared().Head()
        lay.addWidget(self.head)
        note = QtWidgets.QLabel(T("Alerts are unusual behaviour, never a verdict that something is hacked. "
                                  "Each one keeps what was seen apart from what it might mean."))
        note.setObjectName("muted"); note.setWordWrap(True); note.setContentsMargins(16, 0, 16, 4)
        lay.addWidget(note)
        bar = QtWidgets.QWidget(); bar.setObjectName("toolbar")
        fl = qa.FlowLayout(bar)
        self.ack = QtWidgets.QCheckBox(T("Show acknowledged")); self.ack.setChecked(True)
        self.ack.toggled.connect(self.rebuild); fl.addWidget(self.ack)
        self.sev = QtWidgets.QComboBox()
        for _v, lab in self.SEVS:
            self.sev.addItem(T(lab))
        self.sev.setAccessibleName(T("Severity")); self.sev.currentIndexChanged.connect(self.rebuild)
        fl.addWidget(self.sev)
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText(T("Search alerts"))
        self.q.setAccessibleName(T("Search alerts")); self.q.setClearButtonEnabled(True); self.q.setMinimumWidth(200)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150, timeout=self.rebuild)
        self.q.textChanged.connect(lambda _s: self._soon.start())
        fl.addWidget(self.q)
        self.inv = QtWidgets.QPushButton(T("Investigate…")); self.inv.setEnabled(False); self.inv.setToolTip(T(CLASSIC))
        fl.addWidget(self.inv)
        self.review = QtWidgets.QPushButton(T("Review")); self.review.setToolTip(T("The newest serious alert first"))
        self.review.clicked.connect(self._review); fl.addWidget(self.review)
        self.ackb = QtWidgets.QPushButton(T("Acknowledge")); self.ackb.clicked.connect(self._acknowledge); fl.addWidget(self.ackb)
        self.details = QtWidgets.QPushButton(T("Details")); self.details.clicked.connect(self._open); fl.addWidget(self.details)
        self.more = QtWidgets.QPushButton(T("More")); self.more.setMenu(self._more_menu()); fl.addWidget(self.more)
        self.count = QtWidgets.QLabel(""); self.count.setObjectName("muted"); fl.addWidget(self.count)
        lay.addWidget(bar)
        self.items = QtGui.QStandardItemModel(self)
        self.list = QtWidgets.QListView(); self.list.setObjectName("alertsList")
        self.list.setModel(self.items)
        self.list.setItemDelegate(shared().RowDelegate(self.list, "paint_alert_row", "ALERT_H"))
        self.list.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.list.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.list.setAccessibleName(T("Alerts"))
        self.list.doubleClicked.connect(lambda _i: self._open()); self.list.activated.connect(lambda _i: self._open())
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.selectionModel().selectionChanged.connect(self._sel_changed)
        self.list.customContextMenuRequested.connect(lambda pos: self._more_menu().exec(self.list.viewport().mapToGlobal(pos)))
        lay.addWidget(self.list, 1)
        self.empty = QtWidgets.QLabel(""); self.empty.setObjectName("muted"); self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True); self.empty.hide()
        lay.addWidget(self.empty, 1)
        self._sig = None

    def _sel_changed(self, *_a):
        on = bool(self.list.selectionModel().selectedIndexes())
        self.ackb.setEnabled(on); self.details.setEnabled(on)

    def _more_menu(self):
        m = QtWidgets.QMenu(self)
        m.addAction(T("Details"), self._open)
        m.addAction(T("Acknowledge"), self._acknowledge)
        m.addAction(T("Go to related"), self._related)
        for lab in ("Mark expected", "Mute this type", "Mute for this device", "Snooze", "Copy report"):
            a = m.addAction(T(lab)); a.setEnabled(False); a.setToolTip(T(CLASSIC))
        m.setToolTipsVisible(True)
        return m

    def _shim(self):
        mw = qa.mw
        sh = types.SimpleNamespace(
            model=self.model, app=types.SimpleNamespace(SEVERITY_ICON=mw.MiniWireshark.SEVERITY_ICON),
            show_ack_var=types.SimpleNamespace(get=self.ack.isChecked),
            sev_var=types.SimpleNamespace(get=lambda: self.SEVS[max(0, self.sev.currentIndex())][0]),
            q_var=types.SimpleNamespace(get=self.q.text))
        sh.related_name = lambda dev: mw.AlertsTab.related_name(sh, dev)
        return sh

    def rows(self):
        tab = qa.mw.AlertsTab; sh = self._shim(); out = []
        # what needs attention first (new danger, then new warning), then the rest, newest first
        rank = {"DANGER": 0, "WARNING": 1}
        alerts = sorted(self.model.alerts.alerts.values(), key=lambda a: (
            rank.get(a.severity, 2) if not a.acknowledged else 3, -(a.last_seen or a.when or 0)))
        for a in alerts:
            if not tab._visible(sh, a):
                continue
            v = tab.values(sh, a)
            out.append(dict(key=a.id, sev=a.severity, when=str(v[1]), reason=str(v[2]), who=str(v[3]), conf=str(v[4]),
                            count=int(a.count or 1), status=T(str(v[6])), ack=bool(a.acknowledged)))
        return out

    def refresh(self):
        self.rebuild()

    def on_events(self, kind, _events):
        if kind == "alerts":
            self.rebuild()

    def rebuild(self):
        rows = self.rows()
        allx = list(self.model.alerts.alerts.values())
        new = [a for a in allx if not a.acknowledged]
        serious = [a for a in new if a.severity in ("DANGER", "WARNING")]
        # one count everywhere: what needs attention (the nav badge counts the same)
        self.head.title = (T("%d need attention") % len(serious) if len(serious) != 1 else T("1 needs attention"))             if serious else T("Nothing needs attention")
        self.head.detail = T("%d other new alerts, %d in total") % (len(new) - len(serious), len(allx))
        self.head.warn = bool(serious)
        self.head.update()
        self.count.setText(T("%d shown") % len(rows))
        self.review.setEnabled(bool(serious))
        sig = tuple((d["key"], d["when"], d["count"], d["ack"]) for d in rows)
        if sig == self._sig:
            return
        self._sig = sig
        keep = {i.data(KEY) for i in self.list.selectionModel().selectedIndexes()} if self.list.selectionModel() else set()
        self.items.clear()
        for i, d in enumerate(rows):
            it = QtGui.QStandardItem(d["reason"])
            it.setData(d["key"], KEY); it.setData(d, ROW); it.setData(i, RANK)
            it.setToolTip("%s\n%s, %s" % (d["reason"], d["who"], d["when"]))
            it.setAccessibleDescription("%s, %s, %s" % (d["sev"].title(), d["who"], d["status"]))
            self.items.appendRow(it)
            if d["key"] in keep:
                self.list.selectionModel().select(self.items.index(i, 0), QtCore.QItemSelectionModel.Select)
        self._sel_changed()
        has = bool(rows)
        self.list.setVisible(has); self.empty.setVisible(not has)
        if not has:
            self.empty.setText(T("No alerts match.") if (self.q.text().strip() or self.sev.currentIndex()) else
                               T("No alerts. Anything unusual on your network shows up here."))

    def _selected(self):
        al = self.model.alerts.alerts
        return [al[i.data(KEY)] for i in self.list.selectionModel().selectedIndexes() if i.data(KEY) in al]

    def _open(self):
        idx = self.list.currentIndex()
        if idx.isValid():
            self.win.inspect("alert", idx.data(KEY))

    def _acknowledge(self):
        for a in self._selected():
            a.acknowledged = True
        self._sig = None
        self.rebuild()

    def _review(self):
        for i in range(self.items.rowCount()):
            d = self.items.item(i).data(ROW)
            if not d["ack"] and d["sev"] in ("DANGER", "WARNING"):
                self.list.setCurrentIndex(self.items.index(i, 0))
                self.win.inspect("alert", d["key"])
                return

    def _related(self):
        sel = self._selected()
        if not sel:
            return
        a = sel[0]; refs = a.refs or {}
        if refs.get("device") in self.model.registry.by_key:
            self.win.show_device(refs["device"])
        elif refs.get("website"):
            self.win.goto("websites", refs["website"])
        elif a.device_key in self.model.registry.by_key:
            self.win.show_device(a.device_key)

    def reset(self):
        self._sig = None
        self.items.clear()

    def on_style(self):
        self._sig = None
        self.list.doItemsLayout(); self.head.update()
        self.rebuild()

    def controls(self):
        return [("alerts.ack", self.ack), ("alerts.severity", self.sev), ("alerts.search", self.q),
                ("alerts.investigate", self.inv), ("alerts.review", self.review), ("alerts.acknowledge", self.ackb),
                ("alerts.details", self.details), ("alerts.more", self.more), ("alerts.list", self.list)]

    def first_focus(self):
        return self.list
