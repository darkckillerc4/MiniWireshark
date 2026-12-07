"""MiniWireshark V6 Modern on Qt: the Happening, Timeline, Packets and Help
views (the UX thread's region; see CONTRACT.md).

Each view reads the core's model and formats rows with the core's own
helpers (translate_event, timeline_text, timeline_match, FeedTab.digest,
DisplayFilter, help_topics), so the words and rules are the Tk window's.
"""
from __future__ import annotations

import collections
import time
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, T, gate, register_tab


def mw():
    return qa.mw


def toolbar(parent_layout):
    """A row of controls that wraps when the width runs out."""
    holder = QtWidgets.QWidget()
    holder.setObjectName("toolbar")
    bar = qa.FlowLayout(holder)
    parent_layout.addWidget(holder)
    return bar


def pair(text, widget):
    """A label and its control, kept on one line when a toolbar wraps."""
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lbl = label(text)
    lbl.setBuddy(widget)
    lay.addWidget(lbl)
    lay.addWidget(widget)
    return w


def label(text, muted=False):
    lbl = QtWidgets.QLabel(T(text))
    if muted:
        lbl.setObjectName("muted")
    return lbl


def combo(values, current=None):
    box = QtWidgets.QComboBox()
    for v in values:
        box.addItem(T(v), v)                 # shown translated, kept English
    if current is not None:
        box.setCurrentIndex(max(0, list(values).index(current)))
    return box


def tree(columns):
    """A flat list view: columns [(title, width, stretch)]."""
    t = QtWidgets.QTreeWidget()
    t.setRootIsDecorated(False)
    t.setUniformRowHeights(True)
    t.setAlternatingRowColors(True)
    t.setColumnCount(len(columns))
    t.setHeaderLabels([T(c[0]) for c in columns])
    hdr = t.header()
    for i, (_title, width, stretch) in enumerate(columns):
        t.setColumnWidth(i, width)
        if stretch:
            hdr.setSectionResizeMode(i, QtWidgets.QHeaderView.Stretch)
    hdr.setStretchLastSection(False)
    t.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
    return t


def empty_line():
    lbl = QtWidgets.QLabel()
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    return lbl


# ---------------------------------------------------------------------------
#  Happening (the live feed)
# ---------------------------------------------------------------------------
TAG_TOKEN = {"dns": "feed_dns", "secure": "feed_secure",
             "unsecure": "feed_unsecure", "device": "feed_device",
             "other": "text_fg", "alert": "danger_fg"}
TAG_FALLBACK = {"dns": "#6a2ca0", "secure": "#0b5394", "unsecure": "#0b6b3a",
                "device": "#8a5a00", "other": "", "alert": "#a01a08"}


@register_tab
class FeedView(QtTab):
    name = "feed"
    ROWS_KEEP = 500

    def build(self):
        m = mw()
        self.speed = m.DEFAULT_FEED_SPEED
        self.paused = False
        self.hover = False
        self.buffer = []
        self.rows = collections.deque(maxlen=self.ROWS_KEEP)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = toolbar(lay)
        self.speed_box = combo(list(m.FEED_SPEEDS), self.speed)
        bar.addWidget(pair("Feed speed:", self.speed_box))
        self.speed_box.currentIndexChanged.connect(
            lambda _i: setattr(self, "speed", self.speed_box.currentData()))
        self.pause_btn = QtWidgets.QPushButton()
        self.pause_btn.clicked.connect(self.toggle_pause)
        bar.addWidget(self.pause_btn)
        self.now_btn = QtWidgets.QPushButton(T("Jump to now"))
        self.now_btn.clicked.connect(self.jump_to_now)
        bar.addWidget(self.now_btn)
        self.q = QtWidgets.QLineEdit()
        self.q.setClearButtonEnabled(True)
        self.q.setFixedWidth(160)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150)
        self._soon.timeout.connect(self.refilter)
        self.q.textChanged.connect(lambda _t: self._soon.start())
        bar.addWidget(pair("Show only:", self.q))
        hint = label("“Calm” groups busy moments so they're easy to read — "
                     "“Full speed” shows every line as it happens.", True)
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.hint = empty_line()
        lay.addWidget(self.hint)
        self.tree = tree([("Who", 260, False), ("What they did", 600, True),
                          ("When", 110, False)])
        self.tree.setObjectName("feedList")
        self.tree.viewport().installEventFilter(self)
        self.tree.itemActivated.connect(self._activated)
        lay.addWidget(self.tree, 1)
        self.timer = QtCore.QTimer(self, singleShot=True)
        self.timer.timeout.connect(self._flush_tick)
        self.timer.start(300)
        self.update_pause_label()

    def first_focus(self):
        return self.tree

    def controls(self):
        return [("feed.speed", self.speed_box), ("feed.pause", self.pause_btn),
                ("feed.now", self.now_btn), ("feed.filter", self.q),
                ("feed.list", self.tree)]

    def eventFilter(self, obj, ev):
        if obj is self.tree.viewport():
            if ev.type() == QtCore.QEvent.Enter:
                self.hover = True
                self.update_pause_label()
            elif ev.type() == QtCore.QEvent.Leave:
                self.hover = False
                self.update_pause_label()
        return super().eventFilter(obj, ev)

    # ---- rows ----------------------------------------------------------
    def shown(self, did):
        if self.win.beginner_mode:
            did = mw().beginner_plain(did)
        return mw().translate_event(did)

    def _match(self, row):
        q = self.q.text().strip().lower()
        return not q or q in f"{row[1]} {row[2]}".lower() or \
            q in self.shown(row[2]).lower()

    def _item(self, row):
        tag, who, did, when = row
        it = QtWidgets.QTreeWidgetItem([str(who), self.shown(did),
                                        str(when)])
        col = self.win.theme.get(TAG_TOKEN.get(tag, "")) or \
            TAG_FALLBACK.get(tag)
        if col:
            it.setForeground(1, QtGui.QBrush(QtGui.QColor(col)))
        it.setData(0, Qt.UserRole, row)
        return it

    def refilter(self):
        self.tree.clear()
        self.tree.addTopLevelItems([self._item(r) for r in
                                    reversed(self.rows) if self._match(r)])
        self.refresh()

    def on_events(self, kind, events):
        if kind != "feed":
            return
        self.buffer.extend(events)
        if len(self.buffer) > 1500:
            del self.buffer[:-1500]

    def toggle_pause(self):
        self.paused = not self.paused
        self.update_pause_label()

    def update_pause_label(self):
        n = len(self.buffer)
        if self.paused:
            text = (T("▶  Resume") + f" ({n} " + T("waiting") + ")") if n \
                else T("▶  Resume")
        else:
            text = T("⏸  Pause feed")
        self.pause_btn.setText(text)
        if self.hover and not self.paused:
            self.hint.setText(T(
                "Paused while the pointer is over the list — move it away "
                "to resume") + (f" ({n} " + T("waiting") + ")" if n else ""))
        else:
            self.refresh()

    def jump_to_now(self):
        self.paused = self.hover = False
        self.update_pause_label()
        self._flush()
        self.tree.scrollToTop()

    def _flush_tick(self):
        self.timer.start(self._flush())

    def _flush(self):
        m = mw()
        cfg = m.FEED_SPEEDS.get(self.speed,
                                m.FEED_SPEEDS[m.DEFAULT_FEED_SPEED])
        if self.paused or self.hover:
            self.update_pause_label()
            return 300
        buf, self.buffer = self.buffer, []
        if buf:
            if cfg["digest"] or len(buf) > cfg["max_rows"]:
                rows = m.FeedTab.digest(buf, cfg["max_rows"])
            else:
                rows = [(b["tag"], b["who"], b["did"], b["when"])
                        for b in buf]
            items = []
            for row in rows:
                self.rows.append(row)
                if self._match(row):
                    items.append(self._item(row))
            for it in items:
                self.tree.insertTopLevelItem(0, it)
            while self.tree.topLevelItemCount() > self.ROWS_KEEP:
                self.tree.takeTopLevelItem(self.tree.topLevelItemCount() - 1)
            self.refresh()
        return cfg["interval"]

    def refresh(self):
        if self.hover and not self.paused:
            return
        if self.tree.topLevelItemCount():
            text = ""
        elif self.ctl.data_mode in ("offline", "session"):
            text = T("This feed shows what happens while MiniWireshark is "
                     "watching live. For this capture, see the Timeline, "
                     "Devices and Connections tabs.")
        else:
            text = T("Nothing yet — this feed fills in as soon as "
                     "MiniWireshark is watching and devices do something.")
        self.hint.setText(text)
        self.hint.setVisible(bool(text))

    def _activated(self, item, _col):
        row = item.data(0, Qt.UserRole)
        if row:
            self.q.setText(str(row[1]))

    def reset(self):
        self.buffer.clear()
        self.rows.clear()
        self.tree.clear()
        self.refresh()


# ---------------------------------------------------------------------------
#  Timeline
# ---------------------------------------------------------------------------
SEV_TOKEN = {"WARNING": ("warn_fg", "#8a5a00"),
             "DANGER": ("danger_fg", "#a01a08")}


@register_tab
class TimelineView(QtTab):
    name = "timeline"
    ROWS_KEEP = 1500
    TYPES = ["All types", "Devices", "Websites", "Alerts", "DNS",
             "Network & capture"]
    SEVS = ["All", "INFO", "WARNING", "DANGER"]
    ZOOMS = ["Last 5 minutes", "Last hour", "Full session"]

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.intro(
            "\U0001F553  Timeline — devices joining and leaving, address "
            "and name changes, first visits to websites, DNS changes, "
            "capture events and alerts, in order. Double-click a row to "
            "jump to it."))
        bar = toolbar(lay)
        self.q = QtWidgets.QLineEdit()
        self.q.setClearButtonEnabled(True)
        self.q.setFixedWidth(170)
        bar.addWidget(pair("Search:", self.q))
        self.type_box = combo(self.TYPES)
        self.sev_box = combo(self.SEVS)
        self.dev_box = QtWidgets.QComboBox()
        self.dev_box.addItem(T("All devices"), None)
        self.dev_box.setMinimumWidth(180)
        self.zoom_box = combo(self.ZOOMS, "Full session")
        for text, box in (("Type:", self.type_box),
                          ("Severity:", self.sev_box),
                          ("Device:", self.dev_box),
                          ("Show:", self.zoom_box)):
            bar.addWidget(pair(text, box))
            box.currentIndexChanged.connect(lambda _i: self.rebuild())
        self.pause = QtWidgets.QCheckBox(T("Pause live updates"))
        bar.addWidget(self.pause)
        bar.addStretch(1)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150)
        self._soon.timeout.connect(self.rebuild)
        self.q.textChanged.connect(lambda _t: self._soon.start())
        self.strip = Strip(self)
        lay.addWidget(self.strip)
        self.status = empty_line()
        lay.addWidget(self.status)
        self.tree = tree([("Severity", 110, False), ("Time", 90, False),
                          ("Type", 140, False), ("What happened", 600, True)])
        self.tree.setObjectName("timelineList")
        self.tree.itemActivated.connect(self._open)
        lay.addWidget(self.tree, 1)
        self.pending = []
        self.rebuild()

    def first_focus(self):
        return self.tree

    def controls(self):
        return [("timeline.search", self.q), ("timeline.type", self.type_box),
                ("timeline.severity", self.sev_box),
                ("timeline.device", self.dev_box),
                ("timeline.zoom", self.zoom_box),
                ("timeline.pause", self.pause), ("timeline.strip", self.strip),
                ("timeline.list", self.tree)]

    def _filters(self):
        now = self.model.now()
        cutoff = {"Last 5 minutes": now - 300, "Last hour": now - 3600}.get(
            self.zoom_box.currentData(), 0)
        return cutoff, self.dev_box.currentData(), \
            self.q.text().strip().lower()

    def _match(self, e, f):
        cutoff, dev, q = f
        return mw().timeline_match(e, cutoff, self.sev_box.currentData(),
                                   self.type_box.currentData(), dev, q)

    def _item(self, e):
        m = mw()
        icon = m.MiniWireshark.SEVERITY_ICON.get(e["severity"], "•")
        old = e.get("live", True) is False and time.time() - e["when"] > 86400
        it = QtWidgets.QTreeWidgetItem([
            f"{icon} {e['severity']}", m.fmt_clock(e["when"], with_date=old),
            m.translate_text(e["kind"]),
            m.translate_event(m.timeline_text(self.model, e))])
        tok = SEV_TOKEN.get(e["severity"])
        if tok:
            col = self.win.theme.get(tok[0]) or tok[1]
            it.setForeground(0, QtGui.QBrush(QtGui.QColor(col)))
        it.setData(0, Qt.UserRole, e)
        return it

    def _fill_devices(self):
        cur = self.dev_box.currentData()
        self.dev_box.blockSignals(True)
        self.dev_box.clear()
        self.dev_box.addItem(T("All devices"), None)
        reg = self.model.registry
        devs = sorted(reg.visible_devices(),
                      key=lambda d: (d.display_name() or "").lower())
        for d in devs[:400]:
            self.dev_box.addItem(f"{d.display_name()}  [{d.ip or d.mac}]",
                                 d.key)
        i = self.dev_box.findData(cur)
        self.dev_box.setCurrentIndex(max(0, i))
        self.dev_box.blockSignals(False)

    def rebuild(self):
        with gate():
            f = self._filters()
            rows = [e for e in self.model.timeline if self._match(e, f)]
            items = [self._item(e) for e in
                     reversed(rows[-self.ROWS_KEEP:])]
        self.tree.clear()
        self.tree.addTopLevelItems(items)
        self.pending = []
        self._status()
        self.strip.update()

    def on_events(self, kind, events):
        if kind != "timeline":
            return
        if self.pause.isChecked() or not self.is_shown():
            self.pending.extend(events)
            del self.pending[:-self.ROWS_KEEP]
            return
        self._add(events)

    def _add(self, events):
        with gate():
            f = self._filters()
            items = [self._item(e) for e in events if self._match(e, f)]
        for it in items:
            self.tree.insertTopLevelItem(0, it)
        while self.tree.topLevelItemCount() > self.ROWS_KEEP:
            self.tree.takeTopLevelItem(self.tree.topLevelItemCount() - 1)
        self._status()
        self.strip.update()

    def refresh(self):
        if self.pending and not self.pause.isChecked():
            ev, self.pending = self.pending, []
            self._add(ev)
        if self.dev_box.count() <= 1 and self.model.registry.by_key:
            self._fill_devices()

    def _status(self):
        n = self.tree.topLevelItemCount()
        total = len(self.model.timeline)
        if n:
            self.status.setText(T("Showing") + f" {n:,} / {total:,}")
        elif total:
            self.status.setText(T("Nothing matches these filters."))
        else:
            self.status.setText(T("Nothing in this view yet."))

    def _open(self, item, _col):
        e = item.data(0, Qt.UserRole)
        if not e:
            return
        ref = e.get("ref") or ()
        dev = e.get("device") or (ref[1] if ref and ref[0] == "device"
                                  else None)
        if ref and ref[0] == "website":
            self.win.inspect("website", ref[1])
        elif ref and ref[0] == "alert":
            self.win.inspect("alert", ref[1])
        elif dev:
            self.win.inspect("device", dev)

    def reset(self):
        self.pending = []
        self.tree.clear()
        self.dev_box.blockSignals(True)
        self.dev_box.clear()
        self.dev_box.addItem(T("All devices"), None)
        self.dev_box.blockSignals(False)
        self._status()


class Strip(QtWidgets.QWidget):
    """Events per minute for the last hour, anti-aliased (the Tk strip's
    job; the style engine may restyle it)."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("timelineStrip")
        self.setFixedHeight(34)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(T("Events per minute"))

    def paintEvent(self, _ev):
        win = self.view.win
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = self.width(), self.height()
        with gate():
            tl = self.view.model.timeline
            now = self.view.model.now()
            bins = [0] * 60
            for e in reversed(tl):
                age = now - e["when"]
                if age > 3600:
                    break
                if age >= 0:
                    bins[59 - min(59, int(age // 60))] += 1
        peak = max(bins) or 1
        bw = w / 60.0
        acc = QtGui.QColor(win.tok("accent"))
        base = QtGui.QColor(win.tok("border"))
        p.setPen(QtGui.QPen(base, 1))
        p.drawLine(0, h - 1, w, h - 1)
        p.setPen(Qt.NoPen)
        p.setBrush(acc)
        for i, v in enumerate(bins):
            if v:
                bh = max(2.0, (h - 6) * v / peak)
                p.drawRoundedRect(QtCore.QRectF(i * bw + 1, h - 1 - bh,
                                                max(1.0, bw - 2), bh), 1, 1)
        if self.hasFocus():
            p.setPen(QtGui.QPen(acc, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(1, 1, w - 2, h - 2)
        p.end()


# ---------------------------------------------------------------------------
#  Packets (Advanced)
# ---------------------------------------------------------------------------
class PacketModel(QtCore.QAbstractTableModel):
    COLS = ("No.", "Time", "Source", "Destination", "Protocol", "Length",
            "Conn.", "Info")

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.rows = []

    def rowCount(self, _p=QtCore.QModelIndex()):
        return len(self.rows)

    def columnCount(self, _p=QtCore.QModelIndex()):
        return len(self.COLS)

    def headerData(self, s, orient, role=Qt.DisplayRole):
        if orient == Qt.Horizontal and role == Qt.DisplayRole:
            return T(self.COLS[s])
        return None

    def data(self, idx, role=Qt.DisplayRole):
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter) if idx.column() in \
                (0, 5, 6) else int(Qt.AlignLeft | Qt.AlignVCenter)
        if role != Qt.DisplayRole:
            return None
        d = self.rows[idx.row()]
        c = idx.column()
        if c == 0:
            return d["no"]
        if c == 1:
            return self.view.time_text(d)
        if c == 2:
            return self.view.addr(d["src_ip"], d["src_mac"])
        if c == 3:
            return self.view.addr(d["dst_ip"], d["dst_mac"])
        if c == 4:
            return d["proto"]
        if c == 5:
            return d["length"]
        if c == 6:
            return d.get("flow_id") or ""
        return mw().translate_event(d["text"])

    def append(self, new, limit):
        if not new:
            return
        n = len(self.rows)
        self.beginInsertRows(QtCore.QModelIndex(), n, n + len(new) - 1)
        self.rows.extend(new)
        self.endInsertRows()
        extra = len(self.rows) - limit
        if extra > 0:
            self.beginRemoveRows(QtCore.QModelIndex(), 0, extra - 1)
            del self.rows[:extra]
            self.endRemoveRows()

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()


@register_tab
class PacketsView(QtTab):
    name = "packets"
    advanced = True

    def build(self):
        m = mw()
        self.ctx = m.FilterContext(self.ctl)
        self.filter = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        bar = QtWidgets.QHBoxLayout()           # the filter takes the width
        bar.setSpacing(6)
        lay.addLayout(bar)
        bar.addWidget(label("Display filter:"))
        self.expr = QtWidgets.QLineEdit()
        self.expr.setMinimumWidth(160)
        self.expr.setObjectName("filterExpr")
        self.expr.setPlaceholderText("proto:dns  ip:192.168.1.20  "
                                     "port:443  -site:example.com")
        self.expr.setToolTip(T(
            "Terms are ANDed, “or” separates alternatives, -term or not "
            "term negates. Fields: proto: ip: src: dst: port: sport: "
            "dport: site: device: dir: mac: stream: sev: len>N len<N, the "
            "word “marked”, or any word."))
        self.expr.returnPressed.connect(self.apply)
        bar.addWidget(self.expr, 1)
        self.apply_btn = QtWidgets.QPushButton(T("Apply"))
        self.apply_btn.clicked.connect(self.apply)
        bar.addWidget(self.apply_btn)
        self.follow = QtWidgets.QCheckBox(T("Follow new packets"))
        self.follow.setChecked(True)
        bar.addWidget(self.follow)
        self.err = empty_line()
        lay.addWidget(self.err)
        self.model_ = PacketModel(self)
        self.table = QtWidgets.QTableView()
        self.table.setObjectName("packetTable")
        self.table.setModel(self.model_)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(
            QtWidgets.QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(22)
        hdr = self.table.horizontalHeader()
        for i, w in enumerate((70, 95, 180, 180, 80, 60, 55)):
            self.table.setColumnWidth(i, w)
        hdr.setStretchLastSection(True)
        self.table.selectionModel().currentRowChanged.connect(self._picked)
        split = QtWidgets.QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        self.detail = QtWidgets.QTreeWidget()
        self.detail.setObjectName("packetDetail")
        self.detail.setHeaderLabels([T("Field"), T("Value")])
        self.detail.setColumnWidth(0, 260)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)
        self.count = empty_line()
        lay.addWidget(self.count)

    def first_focus(self):
        return self.table

    def controls(self):
        return [("packets.filter", self.expr), ("packets.apply",
                                                self.apply_btn),
                ("packets.follow", self.follow),
                ("packets.table", self.table),
                ("packets.detail", self.detail)]

    def addr(self, ip, mac):
        if ip:
            return self.ctl.model.cache.get(ip) or ip
        return mac or ""

    def time_text(self, d):
        t0 = self.ctx.time_zero()
        return f"{d['time'] - t0:.3f}" if t0 else mw().fmt_clock(d["time"])

    def _keep(self, d):
        return self.filter is None or self.filter.match(d, self.ctx)

    def apply(self):
        m = mw()
        expr = self.expr.text().strip()
        try:
            self.filter = m.DisplayFilter(expr=expr) if expr else None
            self.err.setText("")
            self.err.hide()
        except ValueError as e:
            self.err.setText(T(str(e)))
            self.err.show()
            return
        with gate():
            self.ctx._alert_cache = None
            rows = [d for d in self.ctl.all_rows if self._keep(d)]
        self.model_.set_rows(rows[-self.ctl.max_rows:])
        self._count()
        if self.follow.isChecked():
            self.table.scrollToBottom()

    def on_rows(self, rows):
        with gate():
            self.ctx._alert_cache = None
            new = [d for d in rows if self._keep(d)]
        self.model_.append(new, self.ctl.max_rows)
        if new and self.follow.isChecked() and self.is_shown():
            self.table.scrollToBottom()

    def refresh(self):
        self._count()

    def _count(self):
        shown, total = self.model_.rowCount(), self.ctl.count
        self.count.setText(T("Packets") + f": {shown:,}" + (
            f" / {total:,}" if self.filter is not None else ""))

    def _picked(self, cur, _prev):
        self.detail.clear()
        if not cur.isValid():
            return
        d = self.model_.rows[cur.row()]
        try:
            with gate():
                dis = self.ctx.dissection(d)
            items = self._dis_items(dis)
        except Exception:                            # noqa: BLE001
            mw().LOG.exception("Qt packet detail")
            items = []
        if not items:
            items = [QtWidgets.QTreeWidgetItem([k, str(d.get(k, ""))]) for k
                     in ("no", "proto", "src_ip", "dst_ip", "sport",
                         "dport", "length", "text")]
        self.detail.addTopLevelItems(items)
        self.detail.expandToDepth(0)

    @staticmethod
    def _dis_items(dis):
        """The core's Dissection (nodes of fields with children) as a
        tree; the same tree as Dissection.text(), which the Tk pane
        shows."""
        def add(parent, fields):
            for f in fields:
                w = f"  ⚠ {f.warning}" if f.warning else ""
                it = QtWidgets.QTreeWidgetItem([str(f.name),
                                                f"{f.value}{w}"])
                parent.addChild(it)
                add(it, f.children)
        out = []
        for n in dis.nodes:
            head = n.title + (f"  [{n.how}]" if n.how else "")
            if n.warning:
                head += f"  ⚠ {n.warning}"
            top = QtWidgets.QTreeWidgetItem([head, ""])
            add(top, n.fields)
            out.append(top)
        return out

    def set_arg(self, arg):
        if isinstance(arg, str) and arg.startswith("no:"):
            no = int(arg[3:])
            for i, d in enumerate(self.model_.rows):
                if d["no"] == no:
                    self.follow.setChecked(False)
                    self.table.selectRow(i)
                    self.table.scrollTo(self.model_.index(i, 0))
                    break

    def reset(self):
        self.ctx = mw().FilterContext(self.ctl)
        self.model_.set_rows([])
        self.detail.clear()
        self._count()


# ---------------------------------------------------------------------------
#  Security
# ---------------------------------------------------------------------------
def later_button(text):
    """A control whose dialog is still in the classic window: shown,
    disabled, and it says why (design §7: a reason, never a mystery)."""
    b = QtWidgets.QPushButton(T(text))
    b.setEnabled(False)
    b.setToolTip(T("In the classic window for now (Settings → Appearance "
                   "→ Window engine: Tk)."))
    return b


@register_tab
class SecurityView(QtTab):
    """The Security check: the core's own page writer (SecurityTab.render
    and emit), its words and its folding, drawn as rich text."""
    name = "security"

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        head = QtWidgets.QLabel("🔒  " + T("Security check"))
        head.setObjectName("pageTitle")
        lay.addWidget(head)
        lay.addWidget(label("Friendly explanations of what I've noticed. "
                            "Unusual is not the same as dangerous.", True))
        bar = toolbar(lay)
        self.upnp_btn = later_button(
            "Check my router's port forwarding (UPnP)…")
        self.ledger_btn = later_button("What MiniWireshark sent…")
        self.posture_btn = later_button("Privacy posture…")
        for b in (self.upnp_btn, self.ledger_btn, self.posture_btn):
            bar.addWidget(b)
        self.fold_btn = QtWidgets.QPushButton()
        self.fold_btn.clicked.connect(self.toggle_fold)
        bar.addWidget(self.fold_btn)
        self.text = QtWidgets.QTextBrowser()
        self.text.setObjectName("securityText")
        lay.addWidget(self.text, 1)
        self.shim = None
        self._sig = None

    def first_focus(self):
        return self.text

    def controls(self):
        return [("security.upnp", self.upnp_btn),
                ("security.ledger", self.ledger_btn),
                ("security.posture", self.posture_btn),
                ("security.fold", self.fold_btn),
                ("security.text", self.text)]

    def toggle_fold(self):
        self.win.set_fold("security", not self.win.fold_closed("security"))
        self._sig = None
        with gate():
            self.refresh()

    def _page(self):
        """Run the core's writer against a text shim."""
        m = mw()
        shim = qa.TextShim()
        fold = types.SimpleNamespace(text="")
        page = types.SimpleNamespace(
            text=shim, app=self.win, model=self.model, unusual=None,
            ALWAYS=m.SecurityTab.ALWAYS, folded_titles=[],
            fold_btn=types.SimpleNamespace(
                configure=lambda **k: setattr(fold, "text", k.get("text",
                                                                  ""))))
        page._place_unusual = lambda: m.SecurityTab._place_unusual(page)
        page.emit = lambda secs: m.SecurityTab.emit(page, secs)
        m.SecurityTab.render(page)
        return shim, fold.text

    def refresh(self):
        shim, fold = self._page()
        self.fold_btn.setText(fold)
        sig = tuple(shim.parts)
        if sig == self._sig:
            return
        self._sig = sig
        w = self.win
        styles = {"h1": "font-size:13pt;font-weight:700",
                  "good": f"color:{w.tok('good_fg')}",
                  "warn": f"color:{w.tok('warn_fg')}",
                  "bad": f"color:{w.tok('danger_fg')}",
                  "dim": f"color:{w.tok('muted_fg')}",
                  "fold_h": "font-weight:700"}
        bar = self.text.verticalScrollBar()
        y = bar.value()
        self.text.setHtml(shim.html(styles))
        bar.setValue(y)

    def reset(self):
        self._sig = None


# ---------------------------------------------------------------------------
#  Sources (Advanced)
# ---------------------------------------------------------------------------
@register_tab
class SourcesView(QtTab):
    name = "sources"
    advanced = True

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.intro(
            "\U0001F50C  Sources — where MiniWireshark's information comes "
            "from. What this computer sees itself is “Observed”; what a "
            "connected helper tells it is “Reported”, shown beside it and "
            "never added to it."))
        lay.addWidget(label("Optional: connect your Pi-hole or AdGuard Home "
                            "to see the lookups of devices this computer "
                            "can't hear. Read-only — nothing is ever "
                            "changed on them.", True))
        bar = toolbar(lay)
        self.buttons = [later_button(t) for t in (
            "Add Pi-hole…", "Add AdGuard Home…", "Edit…", "Ask now",
            "Pause / resume", "Remove")]
        for b in self.buttons:
            bar.addWidget(b)
        split = QtWidgets.QSplitter(Qt.Vertical)
        self.tree = tree([("Source", 260, True), ("Gives", 230, False),
                          ("Evidence", 100, False), ("Status", 150, False),
                          ("Last update", 100, False),
                          ("Details", 380, True)])
        self.tree.setObjectName("sourcesList")
        split.addWidget(self.tree)
        box = QtWidgets.QWidget()
        bl = QtWidgets.QVBoxLayout(box)
        bl.setContentsMargins(0, 6, 0, 0)
        cap = QtWidgets.QLabel(T("Reported vs observed"))
        cap.setObjectName("pageTitle")
        bl.addWidget(cap)
        self.recon = QtWidgets.QTextBrowser()
        self.recon.setObjectName("sourcesRecon")
        bl.addWidget(self.recon, 1)
        split.addWidget(box)
        lay.addWidget(split, 1)
        self._sig = None

    def first_focus(self):
        return self.tree

    def controls(self):
        return [(f"sources.button{i}", b) for i, b in
                enumerate(self.buttons)] + [("sources.list", self.tree),
                                            ("sources.recon", self.recon)]

    def rows(self):
        m = mw()
        app, model = self.win, self.model
        mode = app.data_mode
        v = model.vantage.classify(offline=mode in ("offline", "session"))
        tr = m.translate_text
        out = [tuple(tr(x) for x in (
            "This computer's network card", "Packets on the wire",
            "◉ Observed", {"live": "✔ Watching", "idle": "Stopped",
                           "offline": "Reading a file, not live",
                           "session": "Saved session, not live",
                           "demo": "Demo data"}.get(mode, mode),
            "now" if mode == "live" else "—",
            m.VANTAGE_TEXT.get(v, ("",))[0]))]
        pm = app.procmap
        bits = []
        if pm.available:
            bits.append("programs" + (" (some need admin)"
                                      if pm.needs_admin else ""))
        out.append(tuple(tr(x) for x in (
            "This computer's operating system",
            "Programs, listening ports, ARP cache, Wi-Fi", "◉ Observed",
            "✔ Available" if bits else "—",
            m.fmt_clock(pm.at) if pm.at else "—",
            ", ".join(bits) or "Needs live capture" + (
                "" if pm.available else
                " and the optional psutil component"))))
        for sp in m.connector_specs(app.config.get("connectors.list", [])):
            kind = m.CONNECTOR_KINDS.get(sp.get("kind"))
            out.append((
                f"{sp.get('name') or (kind.title if kind else '?')} — "
                f"{sp.get('url', '')}",
                tr("Lookups and device names of every client"),
                tr("◈ Reported"),
                tr("⏸ Paused") if not sp.get("enabled", True)
                else T("Not asked from this window yet"), "—", ""))
        return out

    def refresh(self):
        rows = self.rows()
        text = mw().translate_lines(self.win.reconciliation_text())
        sig = (tuple(rows), text)
        if sig == self._sig:
            return
        self._sig = sig
        self.tree.clear()
        self.tree.addTopLevelItems(
            [QtWidgets.QTreeWidgetItem([str(c) for c in r]) for r in rows])
        self.recon.setPlainText(text)

    def reset(self):
        self._sig = None


# ---------------------------------------------------------------------------
#  Help / About
# ---------------------------------------------------------------------------
@register_tab
class HelpView(QtTab):
    name = "help"

    def build(self):
        m = mw()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        head = QtWidgets.QLabel("❓  " + T("Help / About") +
                                f" — MiniWireshark {m.SCRIPT_VERSION}")
        head.setObjectName("pageTitle")
        lay.addWidget(head)
        bar = toolbar(lay)
        self.demo_btn = QtWidgets.QPushButton()
        self.demo_btn.clicked.connect(self.win.toggle_demo)
        bar.addWidget(self.demo_btn)
        self.folder_btn = QtWidgets.QPushButton(T("Open data folder"))
        self.folder_btn.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(str(m.PATHS.data))))
        self.logs_btn = QtWidgets.QPushButton(T("Open logs"))
        self.logs_btn.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(str(m.PATHS.logs))))
        bar.addWidget(self.folder_btn)
        bar.addWidget(self.logs_btn)
        bar.addStretch(1)
        body = QtWidgets.QHBoxLayout()
        lay.addLayout(body, 1)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(label("Search help", True))
        self.q = QtWidgets.QLineEdit()
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(lambda _t: self.refill())
        self.q.returnPressed.connect(self._open_first)
        left.addWidget(self.q)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("helpTopics")
        self.list.currentItemChanged.connect(self._picked)
        left.addWidget(self.list, 1)
        lw = QtWidgets.QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(262)
        body.addWidget(lw)
        self.text = QtWidgets.QTextBrowser()
        self.text.setObjectName("helpText")
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(self._link)
        body.addWidget(self.text, 1)
        self.topic = None
        self._show = {}
        self.refill()
        self.open_topic("Start here")

    def first_focus(self):
        return self.list

    def controls(self):
        return [("help.demo", self.demo_btn), ("help.data", self.folder_btn),
                ("help.logs", self.logs_btn), ("help.search", self.q),
                ("help.topics", self.list), ("help.text", self.text)]

    def _matches(self, q):
        m = mw()
        ql = m.search_fold(q.lower()) if hasattr(m, "search_fold") \
            else q.lower()
        out = []
        for tp in m.help_topics():
            title = tp["title"]
            hay = f"{title} {m.translate_text(title)}".lower()
            if hasattr(m, "search_fold"):
                hay = m.search_fold(hay)
            if ql in hay:
                out.append(tp)
        return out

    def refill(self):
        m = mw()
        q = self.q.text().strip()
        self.list.blockSignals(True)
        self.list.clear()
        if q:
            hits = self._matches(q)
            for tp in hits:
                it = QtWidgets.QListWidgetItem(m.translate_text(tp["title"]))
                it.setData(Qt.UserRole, tp["title"])
                self.list.addItem(it)
            if not hits:
                it = QtWidgets.QListWidgetItem(T("No topic matches."))
                it.setFlags(Qt.NoItemFlags)
                self.list.addItem(it)
        else:
            group = None
            for tp in m.help_topics():
                if tp["group"] != group:
                    group = tp["group"]
                    cap = QtWidgets.QListWidgetItem(
                        m.translate_text(group).upper())
                    cap.setFlags(Qt.NoItemFlags)
                    f = cap.font()
                    f.setPointSizeF(max(8.0, f.pointSizeF() - 1))
                    cap.setFont(f)
                    self.list.addItem(cap)
                it = QtWidgets.QListWidgetItem(
                    "  " + m.translate_text(tp["title"]))
                it.setData(Qt.UserRole, tp["title"])
                self.list.addItem(it)
        self.list.blockSignals(False)
        self._mark()

    def _mark(self):
        for i in range(self.list.count()):
            it = self.list.item(i)
            if self.topic and it.data(Qt.UserRole) == self.topic["title"]:
                self.list.blockSignals(True)
                self.list.setCurrentRow(i)
                self.list.blockSignals(False)
                return

    def _picked(self, cur, _prev):
        if cur is not None and cur.data(Qt.UserRole):
            self.open_topic(cur.data(Qt.UserRole))

    def _open_first(self):
        for i in range(self.list.count()):
            t = self.list.item(i).data(Qt.UserRole)
            if t:
                self.open_topic(t)
                return

    def open_topic(self, title):
        m = mw()
        tp = next((x for x in m.help_topics() if x["title"] == title), None)
        if tp is None:
            return False
        self.topic = tp
        try:
            with gate():
                body = m.translate_lines(m.help_body(tp, self.win))
        except Exception:                            # noqa: BLE001
            m.LOG.exception("Qt help %s", title)
            b = tp["body"]
            body = m.translate_lines(b if isinstance(b, str) else "")
        esc = qa.QtInspector._esc
        html = [f"<h2>{esc(m.translate_text(tp['title']))}</h2>",
                "<div style='white-space:pre-wrap'>" + esc(body) + "</div>"]
        self._show = {}
        for i, (lbl, tab, _attr) in enumerate(tp.get("show") or ()):
            if tab == "tour":
                continue
            key = f"show:{i}"
            self._show[key] = tab
            html.append(f"<p><a href='{key}'>▶ {esc(T('Show me'))}: "
                        f"{esc(m.translate_text(lbl))}</a></p>")
        self.text.setHtml("".join(html))
        self._mark()
        return True

    def _link(self, url):
        tab = self._show.get(url.toString())
        if tab in self.win.tabs:
            self.win.goto(tab)

    def refresh(self):
        demo = self.ctl.data_mode == "demo"
        self.demo_btn.setText(T("⏹ Stop Demo Mode") if demo
                              else T("\U0001F3AE Try Demo Mode"))
