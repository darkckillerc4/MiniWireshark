"""MiniWireshark V6 Modern on Qt: the Happening, Timeline, Packets and Help
views (the UX thread's region; see CONTRACT.md).

Each view reads the core's model and formats rows with the core's own
helpers (translate_event, timeline_text, timeline_match, FeedTab.digest,
DisplayFilter, help_topics), so the words and rules are the Tk window's.
"""
from __future__ import annotations

import re
import collections
import contextlib
import time
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, T, gate, register_tab


def mw():
    return qa.mw


def bars():
    import sys
    return sys.modules.get("mw_qt_tabs_bar") or __import__("mw_qt_tabs_bar")


def mono_face(view):
    """Root and Phosphor: the style sheet line for their mono face, else nothing."""
    c = sk().ctx(view.win)
    return "font-family: %s;" % c.eng.rich_css(c.st, "mono") if not c.legacy and c.st in ("Root", "Phosphor") else ""


def toolbar(parent_layout):
    """The style's own toolbar (mw_qt_tabs_bar): its controls wrap when the width runs out."""
    bar = bars().StyleBar()
    parent_layout.addWidget(bar)
    return bar


def pair(text, widget):
    """A label and its control, kept on one line when a toolbar wraps."""
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lbl = label(text)
    lbl.setBuddy(widget)
    if not widget.accessibleName():      # a screen reader says the label
        widget.setAccessibleName(T(text).rstrip(":： ").strip())
    lay.addWidget(lbl)
    lay.addWidget(widget)
    return w


def label(text, muted=False):
    lbl = QtWidgets.QLabel(T(text))
    if muted:
        lbl.setWordWrap(True)          # a sentence wraps, never widens
    if muted:
        lbl.setObjectName("muted")
    return lbl


def combo(values, current=None):
    box = QtWidgets.QComboBox()
    for v in values:
        box.addItem(qa.split_emoji(T(v))[1], v)   # shown translated and
                                             # without its emoji; kept English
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
    hdr.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
    t.installEventFilter(QUIET)
    return t


class QuietFocus(QtCore.QObject):
    """A list given the focus by the window (a view opening), not by the
    user, shows no current row: the outline appears with the user's first
    key or click."""

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.FocusIn and ev.reason() not in (
                Qt.TabFocusReason, Qt.BacktabFocusReason,
                Qt.ShortcutFocusReason, Qt.MouseFocusReason):
            sm = obj.selectionModel()
            if sm is not None and not sm.hasSelection():
                QtCore.QTimer.singleShot(0, lambda o=obj: o.selectionModel(
                ).clearCurrentIndex() if not o.selectionModel(
                ).hasSelection() else None)
        return False


QUIET = QuietFocus()


def dot_icon(color, size=10):
    """A filled dot: a category or a level, beside its word (colour is
    never the only sign)."""
    pm = QtGui.QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(color))
    p.drawEllipse(QtCore.QRectF(2, 2, size * 2 - 4, size * 2 - 4))
    p.end()
    pm.setDevicePixelRatio(2.0)
    return QtGui.QIcon(pm)


ACRONYMS = ("dhcp", "dns", "arp", "mdns", "upnp", "ip", "mac", "tls",
            "http", "https", "ssdp", "nbns", "llmnr", "ntp", "vpn")


def acronyms(text):
    """"Dhcp lease" -> "DHCP lease": a label's protocol words in capitals
    (a label, not data)."""
    return " ".join(w.upper() if w.lower() in ACRONYMS else w
                    for w in str(text).split(" "))


def cap_first(text):
    """"new device" -> "New device" (a label's first letter only; the
    rest, which may be data, is kept as it is)."""
    text = str(text)
    return text[:1].upper() + text[1:]


def strip_symbol(text):
    """"🔎 192.168.50.40 said…" -> "192.168.50.40 said…" (the category
    column carries the meaning the symbol carried)."""
    return qa.split_emoji(str(text))[1]


def empty_line():
    lbl = QtWidgets.QLabel()
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    return lbl


# ---------------------------------------------------------------------------
#  Happening (the live feed)
# ---------------------------------------------------------------------------
def sk():
    """The painting kit (a helper module, fetched at use: BACKLOG R1)."""
    import sys
    return sys.modules.get("mw_qt_tabs_tools_skin") or __import__(
        "mw_qt_tabs_tools_skin")


def event_kind(kind, sev=None, text=""):
    """A timeline event's kind -> the feed's kind tag (one list of kinds
    and colours for both views). An alert of INFO weight (a device
    joined) is news about a device, not an Alert."""
    k = str(kind).lower()
    if "alert" in k:
        if sev == "INFO":
            return "device"
        return "alert"
    if any(w in k for w in ("website", "dns", "visit", "site")):
        return "dns"
    if any(w in k for w in ("device", "dhcp", "lease", "name", "address",
                            "mac", "join", "left", "vendor")):
        return "device"
    return "other"


TAG_WORD = {"dns": "Lookup", "secure": "Secure", "unsecure": "Not secure",
            "device": "Device", "other": "General", "alert": "Alert"}

import re as _re
REPEATS = _re.compile(r"\A(.*?)(\s+\(\u00d7\d+\))?\Z", _re.S)
ARP_SAID = _re.compile(r"\bis at [0-9a-f]{2}(:[0-9a-f]{2}){5}", _re.I)
CHATTER = _re.compile(
    r"said which device it is|asked the network which device has|"
    r"\bis at [0-9a-f]{2}(:[0-9a-f]{2}){5}|time server|\bNTP\b|"
    r"multicast|announced itself|router advertisement|keep-?alive", _re.I)


DHCP_PLAIN = {      # the address messages (mw.DHCP_MSG) in a newcomer's words
    "asking for an address": "is joining and asking for a network address",
    "offering an address": "is offering a network address",
    "accepting the offer": "is joining and asking for a network address",
    "declining": "turned down the network address it was offered",
    "confirmed": "gave a device its network address",
    "refused": "refused a request for a network address",
    "releasing": "is leaving and giving back its network address",
    "asking for info": "is asking for network settings",
}
DHCP_SAID = re.compile("^(%s)(?: as \u201c.*?\u201d)?(?: got [0-9.]+)?(?: for .*)?$" % "|".join(DHCP_PLAIN))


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
        self.seq = 0
        self.rows = collections.deque(maxlen=self.ROWS_KEEP)
        self._beg = bool(self.win.beginner_mode)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        bar = self.bar = toolbar(lay)
        self.speed_box = combo(list(m.FEED_SPEEDS), self.speed)
        qa.fit_combo(self.speed_box)
        bar.addWidget(qa.field(T("Feed speed:"), self.speed_box))
        self.speed_box.currentIndexChanged.connect(
            lambda _i: setattr(self, "speed", self.speed_box.currentData()))
        self.pause_btn = QtWidgets.QPushButton()
        self.pause_btn.clicked.connect(self.toggle_pause)
        bar.addWidget(self.pause_btn, essential=True)
        self.now_btn = QtWidgets.QPushButton(T("Jump to now"))
        self.now_btn.clicked.connect(self.jump_to_now)
        bar.addWidget(self.now_btn)
        self.q = QtWidgets.QLineEdit()
        self.q.setClearButtonEnabled(True)
        self.q.setFixedWidth(180)
        self.q.setAccessibleName(T("Show only"))
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150)
        self._soon.timeout.connect(self.refilter)
        self.q.textChanged.connect(lambda _t: self._soon.start())
        self.q.setPlaceholderText(T("Name, word or address"))
        bar.addWidget(qa.field(T("Show only:"), self.q))
        bar.lead, bar.one_label = {"Atlas": ""}, True      # one label, "Show only": "Index"/"Find:" would be a second one (M-229)
        self.chatter = bars().Toggle(T("Show background messages"), T("Show background messages"))
        self.chatter.setChecked(not self._beg)
        self.chatter.setToolTip(T(
            "Routine background messages between devices (name lookups on "
            "the local network, clock checks). Off keeps the list to what "
            "matters."))
        self.chatter.toggled.connect(lambda _b: self.refilter())
        bar.addWidget(self.chatter)
        hint = self.speed_hint = label("“Calm” groups busy moments; “Full speed” shows "
                                       "every line.", True)      # names a control only Advanced has
        hint.setVisible(not self._beg)
        hint.setMaximumWidth(640)
        lay.addWidget(hint)
        self.hint = empty_line()
        self.hint.hide()
        lay.addWidget(self.hint)
        self.tree = sk().FeedList(self.win, "feedList")
        self.tree.setAccessibleName(T("Happening"))
        self.tree.viewport().installEventFilter(self)
        self.tree.activated.connect(self._activated)
        self.tree.clicked.connect(self._clicked)
        sk().attach_empty(self.win, self.tree, "nodata", T("Nothing yet"), "")
        lay.addWidget(self.tree, 1)
        self.timer = QtCore.QTimer(self, singleShot=True)
        self.timer.timeout.connect(self._flush_tick)
        self.timer.start(300)
        self.update_pause_label()
        self.tree.restyle()
        self._blink = QtCore.QTimer(self, interval=500)
        self._blink.timeout.connect(self._cursor)
        self._blink.start()

    def _cursor(self):
        """Phosphor's block cursor blinks; nothing else animates."""
        if self.is_shown() and self.win.style_name() == "Phosphor" and \
                not self.tree.pm.items == [] and \
                not sk().eng().reduced_motion():
            self.tree.viewport().update()

    def first_focus(self):
        return self.tree

    def controls(self):
        return [("feed.speed", self.speed_box), ("feed.pause", self.pause_btn),
                ("feed.now", self.now_btn), ("feed.filter", self.q),
                ("feed.chatter", self.chatter), ("feed.list", self.tree)]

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
        m = mw()
        did, times = REPEATS.match(str(did)).groups()      # "... (×2)": translate the sentence, keep the count
        if self.win.beginner_mode:
            got = DHCP_SAID.match(strip_symbol(did))       # the real rows begin with a symbol ("\U0001f50c accepting ...")
            if got:                                             # "accepting the offer": what offer? (usr-beg-R4-02)
                return T(DHCP_PLAIN[got.group(1)]) + (times or "")
            did = m.beginner_plain(did)
        out = m.translate_event(did)
        if self.win.beginner_mode:
            out = m.plain_event_text(out)
        return out + (times or "")

    def _match(self, row):
        q = self.q.text().strip().lower()
        if self.digest_line(row):
            return True
        if not self.chatter.isChecked() and CHATTER.search(str(row[2])):
            return False
        return not q or q in f"{row[1]} {row[2]}".lower() or \
            q in self.shown(row[2]).lower()

    @staticmethod
    def digest_line(row):
        return str(row[1]) == "…"

    def _item(self, row, c):
        tag, who, did, when = row[:4]
        if self.digest_line(row):
            said = strip_symbol(self.shown(did))
            if self.win.beginner_mode:          # no speed control here: don't ask for one (M-229)
                said = re.split(r" \u2014 |: ", said)[0]
            return dict(digest=True, row=row, text=said, a11y=said)
        who_s = T(strip_symbol(who))
        do_s = strip_symbol(self.shown(did))
        sep = ""
        if do_s.startswith(who_s):
            sentence = do_s
            do_only = do_s[len(who_s):].lstrip()
        elif do_s[:1].isupper() and not do_s[1:2].isupper():
            sentence = qa.labelled(who_s, do_s)      # a noun phrase, not a verb
            do_only, sep = do_s, qa.labelled("")
        else:
            sentence = f"{who_s} {do_s}"
            do_only = do_s
        return dict(tag=tag, who=who_s, text_do=do_only, text=sentence, sep=sep,
                    when=str(when), kc=c.kc(tag), n=row[4] if len(row) > 4
                    else 0, t=sk().clock_secs(when), row=row,
                    a11y=qa.labelled(sk().kind_word(tag), f"{sentence}, {when}"),
                    tip=sentence)

    def _fold_arp(self, items):
        """Sleek: a run of three or more address announcements is one line, the lines it stands for in its tooltip (M-078)."""
        if self.win.style_name() != "Sleek":
            return items
        out, run = [], []
        for it in items + [None]:
            if it is not None and not it.get("digest") and ARP_SAID.search(str(it["row"][2])):
                run.append(it)
                continue
            if len(run) >= 3:
                n = len({str(x["row"][1]) for x in run})
                s = T("%d devices announced their address") % n if n > 1 else T("%s announced its address %d times") % (run[0]["who"], len(run))
                out.append(dict(run[0], who="", sep="", text=s, text_do=s, a11y=s,
                                tip="\n".join(x["text"] for x in run[:12])))
            else:
                out.extend(run)
            run = []
            if it is not None:
                out.append(it)
        return out

    def _group(self, items, c):
        """Beginner: repeats from one device become one line
        ("12 lookups from Alex-iPhone")."""
        items = self._fold_arp(items)
        if not self.win.beginner_mode:
            return items
        out, i = [], 0
        while i < len(items):
            it = items[i]
            j = i
            while j + 1 < len(items) and not items[j + 1].get("digest") \
                    and not it.get("digest") and items[j + 1]["tag"] == \
                    it["tag"] and items[j + 1]["who"] == it["who"] and \
                    it["tag"] in ("dns", "other"):
                j += 1
            n = j - i + 1
            if n >= 3 and not it.get("digest"):
                word = "%d lookups from %s" if it["tag"] == "dns" else \
                    "%d background messages from %s"
                s = T(word) % (n, it["who"])
                g = dict(it, text=s, text_do=s.replace(it["who"], "").strip()
                         if False else s, a11y=s, tip=s)
                g["who"] = it["who"]
                out.append(g)
            else:
                out.extend(items[i:j + 1])
            i = j + 1
        return out

    def _decorate(self, items):
        """Time position for the lanes (Studio) and the lane before (Scope)."""
        ts = [it["t"] for it in items if not it.get("digest")]
        if ts:
            top = max(ts)
            span = max(60, top - min(ts))
            for it in items:
                if not it.get("digest"):
                    age = (top - it["t"]) % 86400
                    it["frac"] = max(0.0, 1 - age / span)
        prev = None
        for it in items:
            if it.get("digest"):
                continue
            it["prev_lane"] = prev
            prev = sk().LANE_OF.get(it["tag"], 3)
        return items

    def _rebuild(self):
        c = sk().ctx(self.win)
        sel = self._selected_seq()
        rows = [r for r in reversed(self.rows) if self._match(r)]
        items = self._decorate(self._group(
            [self._item(r, c) for r in rows], c))
        bar = self.tree.verticalScrollBar()
        y = bar.value()
        self.tree.set_items(items)
        bar.setValue(y)
        if sel is not None:
            for i, it in enumerate(items):
                if it.get("n") == sel:
                    self.tree.setCurrentIndex(self.tree.pm.index(i))
                    break
        self.refresh()

    def _selected_seq(self):
        i = self.tree.currentIndex()
        if not i.isValid():
            return None
        return (i.data(Qt.UserRole) or {}).get("n")

    def _clicked(self, idx):
        it = idx.data(Qt.UserRole)
        if it and it.get("digest"):
            self.full_speed()

    def full_speed(self):
        m = mw()
        full = [k for k, v in m.FEED_SPEEDS.items() if not v["digest"]]
        i = self.speed_box.findData(full[0]) if full else -1
        if i >= 0:
            self.speed_box.setCurrentIndex(i)

    def refilter(self):
        self._rebuild()

    def on_events(self, kind, events):
        if kind != "feed":
            return
        self.buffer.extend(events)
        if len(self.buffer) > 1500:
            del self.buffer[:-1500]

    def _can_pause(self):
        """Before Start there is no feed to pause (usr-beg-R6-04)."""
        self.pause_btn.setEnabled(self.paused or self.ctl.data_mode != "idle")

    def toggle_pause(self):
        self.paused = not self.paused
        self.update_pause_label()

    def update_pause_label(self):
        n = len(self.buffer)
        if self.paused:
            text = (strip_symbol(T("▶  Resume")) + f" ({n} " + T("waiting")
                    + ")") if n else strip_symbol(T("▶  Resume"))
        else:
            text = strip_symbol(T("⏸  Pause feed"))
        self.pause_btn.setText(text)
        self._can_pause()
        if self.holding() and not self.paused:
            self.hint.setText(T(
                "Paused while the pointer is over the list — move it away "
                "to resume") + (f" ({n} " + T("waiting") + ")" if n else ""))
            self.hint.show()
        else:
            self.hint.hide()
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
        if self.paused or self.holding():
            self.update_pause_label()
            return 300
        buf, self.buffer = self.buffer, []
        if buf:
            if cfg["digest"] or len(buf) > cfg["max_rows"]:
                rows = m.FeedTab.digest(buf, cfg["max_rows"])
            else:
                rows = [(b["tag"], b["who"], b["did"], b["when"])
                        for b in buf]
            fresh = False
            for row in rows:
                self.seq += 1
                row = tuple(row) + (self.seq,)
                self.rows.append(row)
                fresh = fresh or self._match(row)
            if fresh:
                self._rebuild()
        return cfg["interval"]

    def holding(self):
        """The pointer over a list that has lines holds it still; over an
        empty list there is nothing to hold, so new lines come in."""
        return self.hover and self.tree.pm.rowCount() > 0

    def refresh(self):
        if hasattr(self, "bar"):
            self.bar.set_beginner(bool(self.win.beginner_mode))
        self._can_pause()
        if bool(self.win.beginner_mode) != self._beg:    # the mode changed
            self._beg = bool(self.win.beginner_mode)
            self.speed_hint.setVisible(not self._beg)
            self.chatter.blockSignals(True)
            self.chatter.setChecked(not self._beg)
            self.chatter.blockSignals(False)
            self._rebuild()
            return
        self.tree.now_moved()
        if self.holding() and not self.paused:
            return
        if self.tree.pm.rowCount():
            sk().show_empty(self.tree, False)
            return
        if self.rows and (self.q.text().strip() or
                          not self.chatter.isChecked()):
            sk().show_empty(self.tree, True, "filtered", T(
                "Nothing matches"), T("Everything is hidden by “Show "
                                      "only” or by the technical-chatter "
                                      "switch. Clear them to see it."))
        elif self.ctl.data_mode in ("offline", "session"):
            sk().show_empty(self.tree, True, "nodata", T(
                "This feed is for live watching"), T(
                "It shows what happens while MiniWireshark is watching "
                "live. For this capture, see the Timeline, Devices and "
                "Connections tabs."))
        elif self.ctl.data_mode == "idle":
            sk().show_empty(self.tree, True, "idle", T("Not watching yet"),
                            T("Start watching and what your devices do "
                              "will appear here as it happens."))
        else:
            sk().show_empty(self.tree, True, "nodata", T("Nothing yet"), T(
                "This feed fills in as soon as devices do something."))

    def on_style(self):
        self.tree.restyle()
        self._rebuild()
        QtCore.QTimer.singleShot(0, self._fit_hint)

    def showEvent(self, ev):
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self._fit_hint)

    def _fit_hint(self):
        """The search field shows its whole hint (es cut "Nombre, palabra o dire…", uns-B-R2-12)."""
        q = self.q
        q.ensurePolished()
        q.setFixedWidth(max(180, q.fontMetrics().horizontalAdvance(q.placeholderText()) + 52))

    def _activated(self, idx):
        it = idx.data(Qt.UserRole)
        if it and it.get("digest"):
            self.full_speed()
        elif it:
            self.q.setText(str(it["row"][1]))

    def reset(self):
        self.buffer.clear()
        self.rows.clear()
        self.tree.set_items([])
        self.refresh()


# ---------------------------------------------------------------------------
#  Timeline
# ---------------------------------------------------------------------------
SEV_WORD = {"INFO": "Good to know", "WARNING": "Worth a look", "DANGER": "Check this"}


def tmod(name):
    import sys
    return sys.modules.get(name) or __import__(name)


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
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        head = QtWidgets.QHBoxLayout()       # the purpose and the count:
        head.setSpacing(16)                  # one line
        intro = label("Devices joining and leaving, name changes, first "
                      "visits to websites, alerts, in order. Double-click a "
                      "row to jump to it.", True)
        self.intro = intro                   # as wide as its words (fit in showEvent): it wrapped with room to spare
        head.addWidget(intro, 100, Qt.AlignBottom)
        self.status = empty_line()
        self.status.setWordWrap(False)
        head.addWidget(self.status, 0, Qt.AlignLeft | Qt.AlignBottom)     # the count shares the description's last baseline (imp-B-R3-01)
        head.addStretch(1)
        self.go_btn = QtWidgets.QPushButton(T("Open selected"))       # names what it opens (usr-beg-R2-10); one click selects, this (or Enter, or a double-click) goes there (M-260)
        self.go_btn.setToolTip(T("Go to what the selected event is about"))
        self.go_btn.setEnabled(False)
        head.addWidget(self.go_btn, 0, Qt.AlignRight | Qt.AlignTop)
        lay.addLayout(head)
        bar = self.bar = toolbar(lay)
        self.q = QtWidgets.QLineEdit()
        self.q.setClearButtonEnabled(True)
        self.q.setPlaceholderText(T("Name or word"))       # a blank pill read as a loading skeleton (uns-A-R2-06)
        bar.addWidget(qa.field(T("Search:"), self.q))
        self.q.setAccessibleName(T("Search"))
        self.type_box = combo(self.TYPES)
        self.sev_box = combo(self.SEVS)
        self.dev_box = QtWidgets.QComboBox()
        self.dev_box.addItem(T("All devices"), None)
        self.dev_box.setMinimumWidth(150)       # one row of filters: a long device name is cut in the box, whole in its list
        self.dev_box.setMaximumWidth(200)
        self.dev_box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.zoom_box = combo(self.ZOOMS, "Full session")
        for text, box in (("Type:", self.type_box),
                          ("Severity:", self.sev_box),
                          ("Device:", self.dev_box),
                          ("Range:", self.zoom_box)):
            box.setAccessibleName(T(text).rstrip(":").rstrip())
            if box is not self.dev_box:
                qa.fit_combo(box)
            if box is self.type_box:
                box.setMaximumWidth(180)
            bar.addWidget(qa.field(T(text), box))
            box.currentIndexChanged.connect(lambda _i: self.rebuild())
        bar.keep_together(self.dev_box.parentWidget(), self.zoom_box.parentWidget())      # never "Show" alone on row 2 (imp-A-15)
        self.pause = bars().Toggle(T("Pause live updates"), T("Pause"))
        bar.addWidget(self.pause)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150)
        self._soon.timeout.connect(self.rebuild)
        self.q.textChanged.connect(lambda _t: self._soon.start())
        self.strip = Strip(self)
        lay.addWidget(self.strip)
        self.tree = sk().FeedList(self.win, "timelineList",
                                  heads=("Type", "What happened"))
        self.tree.setAccessibleName(T("Timeline"))
        self.tree.strip = self.strip
        self.tree.activated.connect(self._open)
        self.tree.selectionModel().currentChanged.connect(lambda i, _p: self.go_btn.setEnabled(i.isValid()))
        self.go_btn.clicked.connect(lambda *_: self.tree.currentIndex().isValid() and self._open(self.tree.currentIndex()))
        sk().attach_empty(self.win, self.tree, "nodata", T("Nothing yet"), "")
        lay.addWidget(self.tree, 1)
        self.pending = []
        self.listed = {}
        self.tree.restyle()
        self.rebuild()

    def first_focus(self):
        return self.tree

    def controls(self):
        return [("timeline.search", self.q), ("timeline.type", self.type_box),
                ("timeline.severity", self.sev_box),
                ("timeline.device", self.dev_box),
                ("timeline.zoom", self.zoom_box),
                ("timeline.pause", self.pause), ("timeline.strip", self.strip),
                ("timeline.list", self.tree), ("timeline.open", self.go_btn)]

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

    def _item(self, e, c, n=0):
        m = mw()
        old = e.get("live", True) is False and time.time() - e["when"] > 86400
        sev = e["severity"]
        tag = event_kind(e["kind"], sev)
        if tag == "other":          # a network, identity or service event is news about a device: the Timeline has no "Other" (usr-beg-R5-01)
            tag = "device"
        what = strip_symbol(m.translate_event(m.timeline_text(self.model, e)))
        if self.win.beginner_mode:
            what = m.plain_event_text(what)
        typ = acronyms(cap_first(m.translate_text(e["kind"])))
        if str(e["kind"]).lower() == "alert" and sev == "INFO":      # "device joined": an info tone, never a red Alert
            typ = T("Joined") if "joined" in str(e.get("text", "")).lower() else T("Notice")
        beg = self.win.beginner_mode
        joined = "joined" in str(e.get("text", "")).lower()
        if joined and str(e["kind"]).lower() == "new device":
            typ = T("Joined")                                    # one word for one thing, as the alert has it (uxp-A-R5-05)
        said = joined or beg and str(e["kind"]).lower().startswith("dhcp")     # the sentence says it: no "Joined:" (usr-beg-22)
        if beg and str(e["kind"]).lower().startswith("dhcp"):
            typ = T("Address given")                                  # not the protocol's own "DHCP lease"
        when = m.fmt_clock(e["when"], with_date=old)
        sw = T(SEV_WORD.get(sev, sev))
        return dict(tag=tag, who=typ, text_do=what, text=what if said else qa.labelled(typ, what),
                    sep="", said=said, when=when, kc=c.kc(tag), t=e["when"], sev=sev,
                    n=n, ev=e,
                    a11y=qa.labelled(f"{typ}, {sw}, {when}", what), tip=what)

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

    def _decorate(self, items):
        prev = None
        for it in items:
            it["prev_lane"] = prev
            prev = sk().tl_lane(it["tag"])
        if items:
            top = max(i["t"] for i in items)
            span = max(60, top - min(i["t"] for i in items))
            for it in items:
                it["frac"] = max(0.0, 1 - (top - it["t"]) / span)
        return items

    def rebuild(self):
        c = sk().ctx(self.win)
        with gate():
            f = self._filters()
            rows = [e for e in self.model.timeline if self._match(e, f)]
            kept = rows[-self.ROWS_KEEP:]
            items = [self._item(e, c, len(kept) - i)
                     for i, e in enumerate(reversed(kept))]
        self.tree.set_items(self._decorate(items))
        # held, not only their ids, so an id is never a reused one
        self.listed = {id(e): e for e in kept}
        self.pending = []
        self._status()
        self.strip.sync()

    def on_style(self):
        self.tree.restyle()
        self.strip.restyle()
        self.rebuild()
        QtCore.QTimer.singleShot(0, self._fit_filters)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        QtCore.QTimer.singleShot(0, self._fit_filters)
        QtCore.QTimer.singleShot(0, self.strip.restyle)

    def showEvent(self, ev):
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self._fit_filters)

    # (short pause word?, search width, device box min/max, boxes only as wide as their choice?), from roomy to tight
    FILTER_FITS = ((False, 150, 150, 200, False), (True, 150, 150, 200, False), (True, 110, 120, 150, False),
                   (True, 110, 100, 130, True), (True, 70, 90, 110, True))

    def _box_need(self, box, text):
        """The width at which `text` is whole in `box` (es "All devices" was cut mid-letter)."""
        box.ensurePolished()
        opt = QtWidgets.QStyleOptionComboBox()
        box.initStyleOption(opt)
        field = box.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, opt, QtWidgets.QStyle.SC_ComboBoxEditField, box)
        return box.fontMetrics().horizontalAdvance(text) + max(0, box.width() - field.width()) + 6

    def _fit_filters(self):
        """One row of filters where it can be one (M-080, also in French and Spanish): the words and boxes tighten
        step by step before anything wraps. Nothing is hidden."""
        self.bar.sync()
        self.q.ensurePolished()
        hint = self.q.fontMetrics().horizontalAdvance(self.q.placeholderText()) + 56     # the hint whole (a11y-R3-04)
        flow = self.bar.flow
        cells = [flow.itemAt(i).widget() for i in range(flow.count())]
        cells = [w for w in cells if w is not None and not w.isHidden()]
        self.intro.setVisible(self.win.height() >= 640)     # the smallest windows give the height to the events
        self.strip.sync()
        self.intro.ensurePolished()
        self.intro.setMaximumWidth(self.intro.fontMetrics().horizontalAdvance(self.intro.text()) + 8)     # (uns-C-R2-02)
        # where no step fits (a narrow window), two rows at full size beat two rows of squeezed boxes
        for short, search, lo, hi, snug in self.FILTER_FITS + self.FILTER_FITS[1:2]:
            self.pause.setText(T("Pause") if short else T("Pause live updates"))
            self.pause.setAccessibleName(T("Pause live updates"))
            self.q.setFixedWidth(max(search, hint))
            need = self._box_need(self.dev_box, self.dev_box.itemText(0))
            for box, most in ((self.type_box, 180), (self.sev_box, 16777215), (self.zoom_box, 16777215)):
                if snug:       # the chosen words whole, no room for the longest of the others (imp-A-15: "Show" alone on row 2)
                    box.setFixedWidth(self._box_need(box, box.currentText()))
                else:
                    box.setMinimumWidth(0); box.setMaximumWidth(most)
            self.dev_box.setMinimumWidth(max(lo, need))
            self.dev_box.setMaximumWidth(max(hi, need))
            for w in cells:
                for part in [w] + w.findChildren(QtWidgets.QWidget):
                    if part.layout() is not None:
                        part.layout().invalidate()
                        part.layout().activate()
                w.updateGeometry()
            flow.invalidate()
            m = flow.contentsMargins()
            tallest = max((w.sizeHint().height() for w in cells), default=0)
            if flow.heightForWidth(self.bar.width()) <= tallest + m.top() + m.bottom():
                break
        flow.invalidate()
        flow.activate()
        self.bar.updateGeometry()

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
            new = [e for e in events if self.listed.get(id(e)) is not e]
            self.listed.update((id(e), e) for e in new)
            if len(self.listed) > 4 * self.ROWS_KEEP:
                self.listed = {id(e): e for e in
                               list(self.model.timeline)[-self.ROWS_KEEP:]}
        if new:
            self.rebuild()
        else:
            self._status()

    def refresh(self):
        if hasattr(self, "bar"):
            self.bar.set_beginner(bool(self.win.beginner_mode))
        if self.pending and not self.pause.isChecked():
            ev, self.pending = self.pending, []
            self._add(ev)
        self.tree.now_moved()
        if self.dev_box.count() <= 1 and self.model.registry.by_key:
            self._fill_devices()
        self.strip.sync()

    def _status(self):
        n = self.tree.pm.rowCount()
        total = len(self.model.timeline)
        self.status.setText(qa.count_text(n, total, "event", "events")
                            if total else "")
        if n:
            sk().show_empty(self.tree, False)
        elif total:
            sk().show_empty(self.tree, True, "filtered", T(
                "Nothing matches these filters"), T(
                "Try a wider time range, or clear the search."))
        elif self.ctl.data_mode == "idle":
            sk().show_empty(self.tree, True, "idle", T("Not watching yet"),
                            T("Start watching and every join, leave and "
                              "alert is listed here, in order."))
        else:
            sk().show_empty(self.tree, True, "nodata", T("Nothing yet"), T(
                "Events appear here as devices join, leave or change."))

    def select_span(self, t0, t1):
        """A double-click on the chart: the first row inside that span."""
        for i, it in enumerate(self.tree.pm.items):
            if t0 <= it["t"] < t1:
                idx = self.tree.pm.index(i)
                self.tree.setCurrentIndex(idx)
                self.tree.scrollTo(idx, QtWidgets.QAbstractItemView.PositionAtCenter)
                self.tree.setFocus(Qt.OtherFocusReason)
                return

    def _open(self, idx):
        it = idx.data(Qt.UserRole)
        e = (it or {}).get("ev")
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
        self.listed = {}
        self.tree.set_items([])
        self.dev_box.blockSignals(True)
        self.dev_box.clear()
        self.dev_box.addItem(T("All devices"), None)
        self.dev_box.blockSignals(False)
        self._status()
        self.strip.sync()


class Strip(QtWidgets.QWidget):
    """Events over the session, the Timeline's hero: 60 bars on a time
    axis ending now (from 30 s before the first event, one minute at
    least), drawn in the look's own composition
    (mw_qt_tabs_tools_time). Hover: that bar's time and count.
    Double-click: the first row in that span."""

    BINS = 60

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("timelineStrip")
        self.setFocusPolicy(Qt.TabFocus)
        self.setMouseTracking(True)
        self.setAccessibleName(T("Events over time"))
        self.data = None
        self.restyle()

    def restyle(self):
        c = sk().ctx(self.view.win)
        self.setFixedHeight(tmod("mw_qt_tabs_tools_time").height_for(
            "" if c.legacy else c.st, self.view.win.height() < 760))
        self.update()

    def sync(self):
        d = self.compute()
        self.data = d
        self.setVisible(d is not None and self.view.win.height() >= 640)     # the smallest windows: whole rows before the chart
        self.update()

    def compute(self):
        with gate():
            tl = list(self.view.model.timeline)
            now = self.view.model.now()
        if not tl:
            return None
        span = now - tl[0]["when"]
        # the axis starts 30 s before the first event (one minute at least), not five empty minutes back
        window = max(60.0, span + 30.0)
        if self.view.win.beginner_mode:      # M-146: whole minutes, never more than the last five (5 s a bar)
            window = 60.0 * min(5, -(-window // 60))
        t0 = now - window
        width = window / self.BINS
        n = self.BINS
        bins = [[0, 0, 0] for _ in range(n)]
        lanes = [[0] * n for _ in sk().TL_LANES]
        rank = {"INFO": 0, "WARNING": 1, "DANGER": 2}
        for e in tl:
            i = int((e["when"] - t0) // width)
            if not 0 <= i < n:
                continue
            bins[i][rank.get(e["severity"], 0)] += 1
            lanes[sk().tl_lane(event_kind(e["kind"], e["severity"]))][i] += 1
        return tmod("mw_qt_tabs_tools_time").Data(bins, lanes, t0, now, width)

    def paintEvent(self, _ev):
        win = self.view.win
        d = self.data
        if d is None:
            return
        c = sk().ctx(win)
        tm = tmod("mw_qt_tabs_tools_time")
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect())
        sk().back_for(c, p, r)
        key = "" if c.legacy else c.st
        sk().tx(c, p, r.x() + 8, r.y() + 10, tm.cap_text(d, T, c.beg, key), c.f(12),
                c.t["muted"], r.width() - 16) if key not in (
                    "Swiss", "Root") else None
        if key == "Swiss":
            sk().tx(c, p, r.right() - 10, r.y() + 10, tm.cap_text(d, T, c.beg, key),
                    c.f(12), c.t["muted"], al="r")
        tree = self.view.tree
        if key == "Studio" and tree.isVisible():              # the chart's plot stands exactly over the list's lanes
            _nw, lx, lw, _tw = sk().studio_geo(tree, c, QtCore.QRectF(tree.viewport().rect()))
            x0 = tree.viewport().mapTo(self.view, QtCore.QPoint(int(lx) + 7, 0)).x() - self.x()
            d.edges = (x0, x0 + lw - 14)
        tm.CHART.get(key, tm.ch_signal)(c, p, r, d, T)
        if key not in ("", "Root", "Blueprint"):        # (those three print their own key)
            right = r.right() - 10
            if key == "Swiss":
                right -= sk().twid(tm.cap_text(d, T, c.beg, key), c.f(12)) + 24
            tm.alert_marks(c, p, r, d, T, right)
        c.eng.hline(p, r.x(), r.right(), r.bottom() - .5, c.t["border"], 1)
        if self.hasFocus():
            p.setPen(QtGui.QPen(QtGui.QColor(win.tok("focus")), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(1, 1, self.width() - 2, self.height() - 2)
        p.end()

    def _bin_at(self, x):
        d = self.data
        if d is None:
            return None
        plot = getattr(d, "plot", None)        # the chart as it was drawn
        left, w = (plot[0].x(), plot[0].width()) if plot else (34, self.width() - 44)
        i = int((x - left) / (max(1, w) / len(d.bins)))
        return i if 0 <= i < len(d.bins) else None

    def mouseMoveEvent(self, ev):
        i = self._bin_at(ev.position().x())
        d = self.data
        if i is None or d is None:
            return
        b = d.bins[i]
        t0 = d.t0 + i * d.width
        QtWidgets.QToolTip.showText(
            ev.globalPosition().toPoint(),
            qa.labelled(qa.mw.fmt_clock(t0), f"{sum(b)} ") + T("events") +
            (f" ({b[1]} " + T("warnings") + ")" if b[1] else "") +
            (f" ({b[2]} " + T("dangers") + ")" if b[2] else ""), self)

    def mouseDoubleClickEvent(self, ev):
        i = self._bin_at(ev.position().x())
        d = self.data
        if i is not None and d is not None:
            self.view.select_span(d.t0 + i * d.width,
                                  d.t0 + (i + 1) * d.width)


# ---------------------------------------------------------------------------
#  Packets (Advanced)
# ---------------------------------------------------------------------------
class WholeRowsTable(QtWidgets.QTableView):
    """A table whose rows area is a whole number of rows tall (the rest
    is an empty margin under the last row), so no row is ever cut, at
    either end, whatever the pane's height."""

    base_rh = 0
    bar_col = None

    def updateGeometries(self):
        super().updateGeometries()          # sets the header's top margin
        m = self.viewportMargins()
        vh = self.verticalHeader()
        base = self.base_rh or vh.defaultSectionSize() or 24
        inner = self.height() - 2 * self.frameWidth() - m.top()
        if self.horizontalScrollBar().isVisible():
            inner -= self.horizontalScrollBar().height()
        if self.isVisible() and 0 < self.viewport().height() + m.bottom() - inner <= 4:    # a sheet's 1 px frame: frameWidth() still says 2
            inner = self.viewport().height() + m.bottom()
        # rows share the height exactly (a few px taller than the look's row), so no blank strip is left under the last one
        n = max(1, inner // base) if inner > 0 else 1
        rh = max(base, inner // n)
        if self.base_rh and vh.defaultSectionSize() != rh and inner > base:
            vh.setDefaultSectionSize(rh)
        spare = max(0, inner - rh * n) if inner > 0 else 0
        self._rh = self.rowHeight(0) if self.model() and self.model().rowCount() else rh
        if m.bottom() != spare:
            self.setViewportMargins(m.left(), m.top(), m.right(), spare)

    def paintEvent(self, ev):
        mdl = self.model()
        if mdl is not None and mdl.rowCount() and self.rowHeight(0) != getattr(self, "_rh", 0):
            self._rh = self.rowHeight(0)
            QtCore.QTimer.singleShot(0, self.updateGeometries)   # rows added or the look set another height
        super().paintEvent(ev)
        cur = self.currentIndex()
        self._hold_selected(cur)
        if self.bar_col and cur.isValid() and self.selectionModel().hasSelection():
            p = QtGui.QPainter(self.viewport())
            p.fillRect(0, self.rowViewportPosition(cur.row()), 3, self.rowHeight(cur.row()), QtGui.QColor(self.bar_col))
            p.end()

    _seen = None

    def scrollTo(self, index, hint=QtWidgets.QAbstractItemView.EnsureVisible):
        super().scrollTo(index, hint)
        self._hold_selected(self.currentIndex())     # seen now: the pane may change height before the next paint

    def _hold_selected(self, cur):
        """A selected row that was whole in view stays so when the pane or the rows change height (not when the user
        scrolls away from it)."""
        if not (cur.isValid() and self.selectionModel().isSelected(cur)):
            self._seen = None
            return
        y, h, vp = self.rowViewportPosition(cur.row()), self.rowHeight(cur.row()), self.viewport().height()
        now = (cur.row(), self.verticalScrollBar().value(), vp, h)
        whole = 0 <= y and y + h <= vp + 1
        if not whole and self._seen and self._seen[:2] == now[:2] and self._seen[2:] != now[2:]:
            row = QtCore.QPersistentModelIndex(cur)
            QtCore.QTimer.singleShot(0, lambda: row.isValid() and self.scrollTo(self.model().index(row.row(), 0)))
        self._seen = now if whole else None


class HexView(QtWidgets.QPlainTextEdit):
    """The packet's bytes: 16 a row, 8 where 16 do not fit (never a sideways bar over the last line), and the view
    ends on a whole line."""

    raw = b""
    per = 16
    rewrapped = None                        # called after the rows changed length (the marked bytes move)

    def show_bytes(self, raw):
        self.raw = raw
        self._write()

    def clear(self):
        self.raw = b""
        super().clear()

    def _write(self):
        if self.per == 16:
            text = mw().hex_dump_lines(self.raw)
        else:
            rows = []
            for i in range(0, len(self.raw), 8):
                chunk = self.raw[i:i + 8]
                asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                rows.append(f"{i:04x}  {' '.join(f'{b:02x}' for b in chunk):<23}  {asc}")
            text = "\n".join(rows)
        self.setPlainText(text)
        QtCore.QTimer.singleShot(0, self.fit)
        if self.rewrapped:
            self.rewrapped()

    def fit(self):
        fm = self.fontMetrics()
        margin = 2 * self.document().documentMargin()
        bar = self.verticalScrollBar().sizeHint().width()
        room = self.width() - 2 * self.frameWidth() - bar - margin
        per = 16 if fm.horizontalAdvance("0" * 71) <= room else 8
        if per != self.per:
            self.per = per
            if self.raw:
                self._write()
        line = self.blockBoundingRect(self.document().firstBlock()).height() if self.raw else fm.lineSpacing()
        avail = self.viewport().height() + self.viewportMargins().bottom() - self.document().documentMargin()
        spare = int(avail % line) if avail > line > 0 else 0
        if self.viewportMargins().bottom() != spare:
            self.setViewportMargins(0, 0, 0, spare)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()


class LeftText(QtWidgets.QStyledItemDelegate):
    """Addresses are names, not figures: left-aligned in every look (the shell's table delegate right-aligns anything that looks like a number, which pushed an IP to the far side of its column)."""

    def __init__(self, parent=None, elide=Qt.ElideMiddle):
        super().__init__(parent)
        self.elide = elide

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.displayAlignment = Qt.AlignLeft | Qt.AlignVCenter
        option.textElideMode = self.elide


class SelectedBar(QtWidgets.QStyledItemDelegate):
    """A table's first cell with an accent bar down its left edge while its row is chosen."""

    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def paint(self, p, opt, idx):
        super().paint(p, opt, idx)
        if opt.state & QtWidgets.QStyle.State_Selected:
            p.fillRect(QtCore.QRect(opt.rect.x(), opt.rect.y(), 3, opt.rect.height()), QtGui.QColor(sk().ctx(self.view.win).t["accent"]))


class DetailTree(QtWidgets.QTreeWidget):
    """The field names' column takes its longest name while the values have their room; where both do not fit, both are
    cut at their end, never in the middle (uns-B-R6-03, imp-A-R6-02)."""

    hint = None

    def say(self, text, ink=None):
        """A sentence over the empty pane, on as many lines as it needs; "" takes it away."""
        if self.hint is None:
            if not text:
                return
            self.hint = QtWidgets.QLabel(self.viewport())
            self.hint.setWordWrap(True)
            self.hint.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            self.hint.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hint.setText(text)
        if ink:
            self.hint.setStyleSheet("background: transparent; border: 0; padding: 4px 6px; color: %s;" % ink)
        self.hint.setVisible(bool(text))
        self.hint.setGeometry(self.viewport().rect())
        if text:
            self.setAccessibleDescription(text)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_names()
        if self.hint is not None:
            self.hint.setGeometry(self.viewport().rect())

    def fit_names(self):
        """The first column: after the pane's width or the fields change, or a branch opens."""
        w = self.viewport().width()
        step = 12 if w < 320 else 20          # a narrow pane gives the branches' indent to the names
        if self.indentation() != step:
            self.setIndentation(step)
        name = value = 0
        it = QtWidgets.QTreeWidgetItemIterator(self)
        while it.value():
            item = it.value()
            it += 1
            if item.isFirstColumnSpanned():
                continue
            depth, up = 1, item.parent()
            while up is not None:
                if not up.isExpanded():
                    break
                depth, up = depth + 1, up.parent()
            if up is not None:          # inside a closed branch
                continue
            name = max(name, self._words(item, 0) + depth * self.indentation())      # (not the size hint: it is 0 wide)
            value = max(value, self._words(item, 1))
        if not name:
            self.setColumnWidth(0, int(max(120, min(150, w * .54), min(260, w * .46))))
        elif name + value <= w:
            self.setColumnWidth(0, max(name, min(int(w * .46), 260, w - value)))
        else:                           # the name whole while a value keeps what it needs, or 40 % of the pane
            self.setColumnWidth(0, min(name, max(w - value, int(w * .6))))

    def _words(self, item, col):
        """The width a cell's words need, with the cell's padding (a look's sheet may add to it)."""
        f = item.data(col, Qt.FontRole)
        pad = 2 * (self.style().pixelMetric(QtWidgets.QStyle.PM_FocusFrameHMargin, None, self) + 1) + 8
        return QtGui.QFontMetrics(f if f is not None else self.font()).horizontalAdvance(item.text(col)) + pad

    def showEvent(self, ev):
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self.fit_names)     # the look's sheet is on it now
        if not getattr(self, "_watching", False):
            self._watching = True
            self.verticalScrollBar().rangeChanged.connect(lambda *_: self._whole())     # rows arrive after the pane was sized
            self.itemExpanded.connect(lambda *_: self.fit_names())
            self.itemCollapsed.connect(lambda *_: self.fit_names())
        self._whole()

    def _whole(self):
        """The viewport ends on a whole row, whatever height the splitter gives the pane: the rest is margin inside the frame, so
        panes side by side keep one top and one foot. (Capping the pane's own height could give up on a busy machine with 4 px
        of a row showing, answer the splitter without end, and left the pane floating in its box.)"""
        rh = self.sizeHintForRow(0)
        if rh < 4 or getattr(self, "_in_whole", False):
            return
        sb = self.verticalScrollBar()
        self._in_whole = True
        try:
            for _ in range(3):          # (the margin can bring a header's or a bar's change with it: measure again)
                m = self.viewportMargins()
                full = self.viewport().height() + m.bottom()
                rest = full % rh if sb.maximum() > 0 and full > rh else 0
                if rest == m.bottom():
                    break
                m.setBottom(rest)
                self.setViewportMargins(m)
                if self.verticalScrollMode() == QtWidgets.QAbstractItemView.ScrollPerPixel:
                    sb.setMaximum(sb.maximum() + rest)      # the last row can still be brought fully into view
        finally:
            self._in_whole = False

    def updateGeometries(self):
        if getattr(self, "_in_whole", False):
            return
        super().updateGeometries()      # (also when the header comes or goes: the cap was for the other frame)
        if self.isVisible():
            self._whole()


class TrafficStrip(QtWidgets.QWidget):
    """Scope: packets per slice of time, a trace across the whole width above
    the list, the selected packet marked on it."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedHeight(84)
        self.setAccessibleName(T("Packets over time"))

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        e, t = c.eng, c.t
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height()
        e.box(p, QtCore.QRectF(0.5, 0.5, W - 1, H - 1), t["bg"], t["border"], 1)
        rows = v.model_.rows                    # every listed packet: the strip is "packets over time", not the last 600 (dvz-B-R4-05)
        for gy in (H * .25, H * .5, H * .75):          # graticule
            e.hline(p, 1, W - 1, gy, t["border"], 1, .5, dash=[2, 4])
        if len(rows) > 2:
            t0, t1 = rows[0]["time"], rows[-1]["time"]
            span = max(1e-6, t1 - t0)
            n = max(20, int(W / 6))
            bins = [0] * n
            for d in rows:
                bins[max(0, min(n - 1, int((d["time"] - t0) / span * n)))] += 1      # a late packet can be older than the first
            top = max(bins) or 1
            bw = (W - 16) / n
            for i, b in enumerate(bins):
                if b:
                    h = (H - 30) * b / top      # the bars keep clear of the caption line above them
                    e.box(p, QtCore.QRectF(8 + i * bw, H - 6 - h, max(1.5, bw - 1), h), t["accent"])
            cur = v.table.currentIndex()
            if cur.isValid() and cur.row() < len(v.model_.rows):
                d = v.model_.rows[cur.row()]
                if t0 <= d["time"] <= t1:
                    x = 8 + (d["time"] - t0) / span * (W - 16)
                    p.setPen(QtGui.QPen(QtGui.QColor(t["text"]), 1.5))
                    p.drawLine(QtCore.QPointF(x, 21), QtCore.QPointF(x, H - 4))      # starts under the caption and the axis label
                    right = x < W - 120
                    sk().tx(c, p, x + (5 if right else -5), 28, T("selected"), c.mono(11), t["text"], None, "l" if right else "r")
            f = c.mono(11)
            each = span / n              # a bar is a slice of the capture, not a second: say which (dvz-B-R2-03, dvz-B-16)
            slice_ = "%d ms" % round(each * 1000) if each < 1 else "%d s" % round(each)
            sk().tx(c, p, 10, 11, T("Packets over time (tallest bar: %d packets in %s)") % (top, slice_), f, t["muted"])
            sk().tx(c, p, W - 10, 11, "-%.0f s \u2192 " % span + T("now"), f, t["muted"], None, "r")
        p.end()


class Leader(QtWidgets.QWidget):
    """Blueprint: a dashed callout leader from the selected packet down to its
    dimension sheet, a lettered circle at each end."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)

    def paintEvent(self, _ev):
        v = self.view
        if getattr(v, "_mode", "") not in ("comb", "drawing") or not v.fr_comb.isVisible():
            return
        idx = v.table.currentIndex()
        if not idx.isValid():
            return
        rc = v.table.visualRect(idx)
        if not v.table.viewport().rect().contains(rc.center()):
            return
        c = sk().ctx(v.win)
        t = c.t
        if v._mode == "drawing":                # the drawing is above the schedule: the leader runs up
            gx = 12    # the leader keeps to the margin, never over the table
            rowc = v.table.viewport().mapTo(v, QtCore.QPoint(0, rc.center().y()))
            a = QtCore.QPoint(gx, rowc.y())
            b = QtCore.QPoint(gx, v.fr_comb.mapTo(v, QtCore.QPoint(0, v.fr_comb.height() - 12)).y())
            if b.y() >= a.y() - 12:
                return
            col = QtGui.QColor(t["accent"])
            p = QtGui.QPainter(self)
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            pen = QtGui.QPen(col, 1.5)
            pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(a, QtCore.QPoint(a.x(), b.y() + 9))
            p.setPen(QtGui.QPen(col, 1.5))
            p.drawLine(QtCore.QPoint(gx, rowc.y()), QtCore.QPoint(v.table.viewport().mapTo(v, QtCore.QPoint(0, 0)).x() - 2, rowc.y()))
            p.setBrush(col)
            p.drawEllipse(QtCore.QPointF(a.x(), a.y()), 3, 3)
            p.setBrush(QtGui.QColor(t["bg"]))
            p.drawEllipse(QtCore.QPointF(b.x(), b.y()), 9, 9)
            sk().tx(c, p, b.x(), b.y(), "A", c.mono(11, True), t["accent"], None, "c")
            p.end()
            return
        a = v.table.viewport().mapTo(v, QtCore.QPoint(150, rc.bottom()))
        b = v.fr_comb.mapTo(v, QtCore.QPoint(150, 12))
        if b.y() <= a.y() + 12:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        col = QtGui.QColor(t["accent"])
        pen = QtGui.QPen(col, 1.5)
        pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.drawLine(a, QtCore.QPoint(a.x(), b.y() - 9))
        p.setPen(QtGui.QPen(col, 1.5))
        p.setBrush(col)
        p.drawEllipse(QtCore.QPointF(a.x(), a.y()), 3, 3)
        p.setBrush(QtGui.QColor(t["bg"]))
        p.drawEllipse(QtCore.QPointF(b.x(), b.y()), 9, 9)
        sk().tx(c, p, b.x(), b.y(), "A", c.mono(11, True), t["accent"], None, "c")
        p.end()


class PacketModel(QtCore.QAbstractTableModel):
    COLS = ("No.", "Time", "Source", "Destination", "Protocol", "Length",
            "Conn.", "Info")

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.rows = []
        self.merged = False              # a narrow list: Source and Destination share column 2

    def rowCount(self, _p=QtCore.QModelIndex()):
        return len(self.rows)

    def columnCount(self, _p=QtCore.QModelIndex()):
        return len(self.COLS)

    def headerData(self, s, orient, role=Qt.DisplayRole):
        if orient != Qt.Horizontal:
            return None
        if role == Qt.DisplayRole:
            if s == 1:
                return self.view.time_head()
            if s == 2 and self.merged:
                return T("From \u2192 to")
            return T(self.COLS[s])
        if role == Qt.TextAlignmentRole:          # over its data
            return int((Qt.AlignRight if s in (0, 1, 5, 6) else
                        Qt.AlignLeft) | Qt.AlignVCenter)
        return None

    def data(self, idx, role=Qt.DisplayRole):
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter) if idx.column() in \
                (0, 1, 5, 6) else int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.FontRole and getattr(self.view, "mono_font", None) is not None:
            return self.view.mono_font          # Phosphor: one mono face in every cell
        if role == Qt.FontRole and idx.column() in (0, 1, 5, 6):
            return self.view.num_font
        if role == Qt.ToolTipRole and idx.column() == 0 and getattr(self.view, "_mode", "") == "mail":
            d = self.rows[idx.row()]            # the one-line row has no number column: it is here and in the reading pane
            return "%s %s  \u00b7  %s" % (T("No."), d["no"], self.data(idx.siblingAtColumn(7)))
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
        return max(0, extra)

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()


def pk():
    import sys
    return sys.modules.get("mw_qt_tabs_tools_packets") or __import__(
        "mw_qt_tabs_tools_packets")


def quiet_head(view, line):
    """A page that is not about alerts: its own one-line purpose in the page head, not the overall "3 things to check" chip."""
    win = view.win
    label = qa.split_emoji(win.tab_label(view.name))[1]
    win.set_head(view.name, label, T(line), "notice")



class _WantsHeight(QtWidgets.QTextBrowser):
    """A text card that asks for the height of its words (sizeHint) but can be given less: it then ends on a whole paragraph and scrolls."""
    want_h = 0

    def sizeHint(self):
        sh = super().sizeHint()
        return QtCore.QSize(sh.width(), self.want_h or sh.height())

    def minimumSizeHint(self):
        return QtCore.QSize(60, 60)


@register_tab
class PacketsView(QtTab):
    name = "packets"
    advanced = True

    def build(self):
        m = mw()
        self.ctx = m.FilterContext(self.ctl)
        self.filter = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        bar = self.bar = toolbar(lay)
        self.expr = QtWidgets.QLineEdit()
        self.expr.setMinimumWidth(260)
        self.expr.setObjectName("filterExpr")
        # also in its own sheet: leaving a look whose sheet set a min-width reset the widget's to 0, and the field shrank to 140 px (M-242)
        self.expr.setStyleSheet("QLineEdit#filterExpr { min-width: 230px; }")
        self.expr.setClearButtonEnabled(True)
        self.expr.setAccessibleName(T("Display filter"))
        self.expr.setPlaceholderText(T("Example: port:443"))
        self.expr.setToolTip(T("The capture filter limits what is recorded; this one only hides rows.") + "\n" + T(
            "Terms are ANDed, “or” separates alternatives, -term or not "
            "term negates. Fields: proto: ip: src: dst: port: sport: "
            "dport: site: device: dir: mac: stream: sev: len>N len<N, the "
            "word “marked”, or any word."))
        self.expr.returnPressed.connect(self.apply)
        self.apply_btn = QtWidgets.QPushButton(T("Apply"))
        self.apply_btn.clicked.connect(self.apply)
        pair_w = QtWidgets.QWidget()               # Apply stands beside its own field, never past the switch
        pl = QtWidgets.QHBoxLayout(pair_w)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(8)
        pl.addWidget(self.expr, 1)
        pl.addWidget(self.apply_btn)
        self.syntax_btn = QtWidgets.QToolButton(text="?")      # the codes, one click away (M-256): a tooltip on the field was hidden knowledge
        self.syntax_btn.setAccessibleName(T("How to write a filter"))
        self.syntax_btn.setToolTip(self.expr.toolTip())
        self.syntax_btn.setFocusPolicy(Qt.StrongFocus)
        self.syntax_btn.setCursor(Qt.PointingHandCursor)
        self.syntax_btn.setFixedSize(qa.CONTROL_H, qa.CONTROL_H)
        self.syntax_btn.clicked.connect(lambda *_: QtWidgets.QToolTip.showText(
            self.syntax_btn.mapToGlobal(QtCore.QPoint(0, self.syntax_btn.height())), self.expr.toolTip(), self.syntax_btn))
        pl.addWidget(self.syntax_btn)
        self.count_inline = empty_line()
        self.count_inline.setWordWrap(False)
        self.count_inline.hide()
        pl.addWidget(self.count_inline)
        bar.addWidget(pair_w, role="filter")
        self.follow = bars().Toggle(T("Follow new packets"), T("Follow new packets"))
        self.follow.setChecked(True)
        bar.addWidget(self.follow)
        only = T("Show only:")                   # one label in every look; Blueprint and Scope caption the field themselves
        bar.lead = {"Root": "$ tshark -Y", "Phosphor": T("FILTER") + ">", "Atlas": T("Show only") + " \u2014",
                    "Signal": only, "Sleek": only, "Fiber": only, "Studio": only, "Swiss": only, "": only}
        self.err = empty_line()
        self.err.hide()                     # shown only with an error
        lay.addWidget(self.err)
        self.model_ = PacketModel(self)
        self.table = WholeRowsTable()
        self.table.setObjectName("packetTable")
        self.table.setModel(self.model_)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(
            QtWidgets.QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setVerticalScrollMode(          # whole rows, never cut
            QtWidgets.QAbstractItemView.ScrollPerItem)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.num_font = QtGui.QFont(self.table.font())
        self.num_font.setStyleHint(QtGui.QFont.Monospace)
        if hasattr(QtGui.QFont, "Tag"):              # tabular digits
            with contextlib.suppress(Exception):
                self.num_font.setFeature(QtGui.QFont.Tag("tnum"), 1)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)    # a squeezed list shortens its columns, never scrolls sideways
        self.table.viewport().installEventFilter(self)
        self._widths()
        self.table.selectionModel().currentRowChanged.connect(self._picked)
        self.table.clicked.connect(lambda *_: self._open_panes())
        self.table.activated.connect(lambda *_: self._open_panes())
        self.detail = DetailTree()
        self.detail.setObjectName("packetDetail")
        self.detail.setTextElideMode(Qt.ElideRight)
        self.detail.setItemDelegateForColumn(1, LeftText(self.detail, Qt.ElideRight))
        self.detail.setHeaderLabels([T("Field"), T("Value")])
        self.detail.setColumnWidth(0, 260)
        self.detail.setUniformRowHeights(True)
        self.detail.currentItemChanged.connect(self._field_picked)
        self.hex = HexView()
        self.hex.rewrapped = lambda: self._field_picked(self.detail.currentItem(), None)
        self.hex.setObjectName("packetHex")
        self.hex.setReadOnly(True)
        self.hex.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.hex.setAccessibleName(T("Packet bytes"))
        self.hex.setPlaceholderText(T("The packet's bytes appear here."))
        sk().attach_empty(self.win, self.table, "nodata", T("No packets yet"), "")
        self.table.keeps_empty = True
        self.frames = [sk().cards().CardFrame(self.win, T(t), w) for t, w in (
            ("Packets", self.table), ("Details", self.detail),
            ("Bytes", self.hex))]
        self.frames[0].installEventFilter(self)
        self.tabs_w = QtWidgets.QTabWidget()                  # Signal: details | bytes
        self.tabs_w.setObjectName("packetTabs")
        self.tabs_w.setAccessibleName(T("Details and bytes"))
        self.tabs_w.installEventFilter(self)
        self.tabs_w.tabBarClicked.connect(lambda i: self._open_panes(not (self._opened and i == self.tabs_w.currentIndex())))
        self.fr_tabs = sk().cards().CardFrame(self.win, "", self.tabs_w)
        self.fr_tabs.installEventFilter(self)
        self.comb_split = QtWidgets.QSplitter(Qt.Horizontal)  # Blueprint: one sheet
        self.comb_split.setChildrenCollapsible(False)
        self.fr_comb = sk().cards().CardFrame(self.win, T("Details and bytes"), self.comb_split)
        self.strip = TrafficStrip(self)                        # Scope
        P = pk()
        self.ticket = P.Ticket(self)                           # Signal: the boarding pass
        self.summary = P.Summary(self)                         # Sleek: the reading pane's header
        self.bridge = P.Bridge(self)                           # Studio: the meter bridge
        self.dl_mail, self.dl_flap = P.MailDelegate(self), P.FlapDelegate(self)
        self.dl_meter = P.MeterDelegate(self)
        self.dl_rail, self.dl_type, self.dl_log = P.RailDelegate(self), P.TypeDelegate(self), P.LogDelegate(self)
        self.dl_proto = sk().ProtoDelegate(self)
        self.dl_pair = P.pair_delegate(self, LeftText)
        self.dl_left = LeftText(self.table)
        self.dl_first = SelectedBar(self)
        self.dl_left_end = LeftText(self.table, Qt.ElideRight)   # Phosphor: a name is cut at its end, never in the middle
        self.read_box = QtWidgets.QWidget()                    # Sleek: summary, fields, bytes in one card
        self.read_lay = QtWidgets.QVBoxLayout(self.read_box)
        self.read_lay.setContentsMargins(0, 0, 0, 0)
        self.read_lay.setSpacing(6)
        self.read_lay.addWidget(self.summary)
        self.lab_det, self.lab_hex = QtWidgets.QLabel(T("Details")), QtWidgets.QLabel(T("Bytes"))
        for lb in (self.lab_det, self.lab_hex):
            lb.setObjectName("muted")
        self.read_lay.addWidget(self.lab_det)
        self.read_lay.addWidget(self.lab_hex)
        self.fr_read = sk().cards().CardFrame(self.win, T("Selected packet"), self.read_box)
        self.board_bottom = QtWidgets.QWidget()                # Signal: ticket | tabs
        bl = QtWidgets.QHBoxLayout(self.board_bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(12)
        self.board_lay = bl
        self.console = QtWidgets.QWidget()                     # Studio: the bridge over the desk
        cl_ = QtWidgets.QVBoxLayout(self.console)
        cl_.setContentsMargins(0, 0, 0, 0)
        cl_.setSpacing(8)
        cl_.addWidget(self.bridge)
        self.console_lay = cl_
        self.holder = QtWidgets.QVBoxLayout()
        self.holder.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self.holder, 1)
        self.split = None
        self.leader = Leader(self)
        self.leader.hide()
        self.table.selectionModel().currentRowChanged.connect(lambda *_: (
            self.strip.update(), self.leader.update(), self.ticket.update(), self.summary.update()))
        self.table.verticalScrollBar().valueChanged.connect(lambda *_: self.leader.update())
        self.model_.modelReset.connect(self.strip.update)
        self.model_.modelReset.connect(self.bridge.update)
        self.model_.rowsInserted.connect(lambda *_: (self.strip.update(), self.bridge.update()))
        self.count = empty_line()
        lay.addWidget(self.count)
        self.on_style()

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Paint and isinstance(obj, QtWidgets.QWidget) and self._crossed(obj):
            return True
        # width only: the squeeze itself sends the viewport a resize of the same width, which ran it again, without end
        if ev.type() == QtCore.QEvent.Resize and obj is self.table.viewport() and ev.size().width() != self._squeezed_at:
            QtCore.QTimer.singleShot(0, self._squeeze)
        if ev.type() == QtCore.QEvent.Resize and obj is self.table.viewport() and ev.size().height() < ev.oldSize().height():
            i = self.table.currentIndex()        # the pane under the list grew: a selected row in sight stays in sight
            if i.isValid() and self.table.selectionModel().isSelected(i) \
                    and 0 <= self.table.rowViewportPosition(i.row()) < ev.oldSize().height():
                QtCore.QTimer.singleShot(0, self._show_selected)
        if ev.type() == QtCore.QEvent.Resize and obj is self.tabs_w:
            QtCore.QTimer.singleShot(0, self._fit_ticket)
        return super().eventFilter(obj, ev)

    _base = {}
    _squeezed_at = -1
    _num_w = {}
    _dropped = ()

    def _squeeze(self):
        """Who gives way, in order (usr-adv-R6-01): the figure columns go down to their words; the sentence about the
        packet gives down to 180 px; the names give down to what nine rows in ten need; then Conn., Length and Time step
        out (all in the packet's details), Source and Destination share one column, and No. goes last (fed-B-R2-02).
        From 1280 px of window Time and Length always stay. A name is cut while another column has room only past that."""
        t = self.table
        self._squeezed_at = t.viewport().width()
        if self._mode == "mail":
            self._mail_rows()
        if self._mode in self.ONE_COL or not self._base:
            return
        self._merge(False)
        for i in self._dropped:
            t.setColumnHidden(i, False)
        self._dropped = []
        for i, w in self._base.items():
            if not t.isColumnHidden(i):
                t.setColumnWidth(i, w)
        avail = t.viewport().width()
        info = [i for i in range(t.model().columnCount()) if not t.isColumnHidden(i)][-1]
        names = [i for i in (2, 3) if not t.isColumnHidden(i)]
        if info != 7 or len(names) < 2:
            return
        head = {i: self.head_need(i) for i in range(8)}
        full = {i: max(self.text_need(i), head[i]) for i in names}
        need = {i: max(self.text_need(i, .9), head[i]) for i in names}
        keep = 180 if t.model().rowCount() else head[info]     # no rows: the heads alone
        fig = [i for i in (0, 1, 4, 5, 6) if not t.isColumnHidden(i)]
        floor = {i: head[i] for i in fig}
        for i in (0, 1):
            floor[i] = max(head[i], self._num_w.get(i, 0))
        floor[4] = max(head[4], self.text_need(4) + 8)

        def used():
            return sum(t.columnWidth(i) for i in fig if not t.isColumnHidden(i))

        def short():
            return used() + sum(need.values()) + keep - avail

        def drop(i):
            t.setColumnHidden(i, True)
            self._dropped.append(i)
        for i in (6, 5, 4, 1, 0):
            if i in floor and short() > 0:
                t.setColumnWidth(i, t.columnWidth(i) - min(short(), max(0, t.columnWidth(i) - floor[i])))
        stay = self.win.width() >= 1280
        for i in (6,) if stay else (6, 5, 1):
            if i in fig and short() > 0:
                drop(i)
        if short() > 0 and self._mode != "board":
            self._merge(True)
            drop(3)
            full = {2: self.pair_need()}
            need = {2: self.pair_need(.9)}
            for i in (1, 5, 6):             # one column for both ends can give back the room of a figure
                if i in self._dropped and used() + t.columnWidth(i) + need[2] + keep <= avail:
                    t.setColumnHidden(i, False)
                    self._dropped.remove(i)
        wide = self.text_need(info, .9) - (avail - sum(full.values()) - used())
        for i in (6, 5, 4, 1, 0):            # the sentence takes the figure columns' spare width before it is cut (fed-C-20)
            if i in floor and wide > 0 and not t.isColumnHidden(i):
                give = min(wide, max(0, t.columnWidth(i) - floor[i]))
                t.setColumnWidth(i, t.columnWidth(i) - give)
                wide -= give
        room = avail - used() - keep
        if sum(need.values()) > room:                       # the sentence gives before a name is cut: it repeats the protocol
            keep = max(min(keep, 180 if stay else 120), keep - (sum(need.values()) - room))      # (under 120 it no longer reads)
            room = avail - used() - keep
        if sum(need.values()) > room:                       # even then: the names share what there is
            if 3 in need:
                need = dict(zip((2, 3), pk().pair_widths(need[2], need[3], room)))
            else:
                need = {2: room}
        else:                                               # the tenth row's longer name, while there is room
            more = room - sum(need.values())
            for i in need:
                give = max(0, min(more, full[i] - need[i]))
                need[i] += give
                more -= give
        spare = avail - used() - sum(need.values()) - max(keep, self.text_need(info, .75))
        for i, w in need.items():                           # room left over: the look's own widths come back
            back = min(max(0, self._base[i] - w), max(0, spare)) if 3 in need else 0
            spare -= back
            t.setColumnWidth(i, w + back)

    def _mail_rows(self):
        """Sleek: one line a packet while the newest rows' sentences fit behind the names, else two, the sentence on the
        second (usr-adv-R6-02)."""
        t, P = self.table, pk()
        high = P.MAIL_TWO if P.mail_need(self) > t.viewport().width() else P.MAIL_ROW
        if t.base_rh != high:
            t.base_rh = high
            t.verticalHeader().setDefaultSectionSize(high)
            t.updateGeometries()
            QtCore.QTimer.singleShot(0, self._show_selected)

    def _crossed(self, card):
        """A card with no title whose content starts above its own top edge is not drawn: the edge ran through the column
        heads and the tabs (uns-A-R6-01, fed-A-R6-01). Nor is one round the closed tab line (hal-B-R6-01)."""
        frames = getattr(self, "frames", None)
        if not frames or card not in (frames[0], getattr(self, "fr_tabs", None)) or card.title or card.legend:
            return False
        if card is self.fr_tabs and getattr(self, "_tiny_now", False):
            return True
        return card.lay.contentsMargins().top() < 13           # (the card's edge stands 12 px down)

    def _merge(self, on):
        """Source and Destination in one column, or each in its own."""
        if self.model_.merged != on:
            self.model_.merged = on
            self.table.setItemDelegateForColumn(2, self.dl_pair if on else self.dl_left_end)
            self.model_.headerDataChanged.emit(Qt.Horizontal, 2, 2)
        if not on and 3 in self._dropped:
            self.table.setColumnHidden(3, False)

    def head_need(self, col):
        """A column head whole: the looks that set capitals in bold are wider than the section's own size hint says (lang-R3-01)."""
        hdr = self.table.horizontalHeader()
        need = hdr.sectionSizeFromContents(col).width() + 4
        if self._mode not in ("board", "strip"):
            return need
        hdr.ensurePolished()
        f = QtGui.QFont(hdr.font())
        f.setBold(True)
        text = str(self.model_.headerData(col, Qt.Horizontal))
        if self._mode == "board":
            return max(need, QtGui.QFontMetrics(f).horizontalAdvance(text.upper()) + 26)
        f = QtGui.QFont(sk().ctx(self.win).mono(12, True))        # Scope's heads are mono, wider than the section says (dvz-B-R3-12)
        return max(need, QtGui.QFontMetrics(f).horizontalAdvance(text) + 22)

    def cell_metrics(self, col):
        """The face that draws a column's words: Signal's flaps are mono, wider than the table's own font."""
        if self._mode == "board":
            c = sk().ctx(self.win)
            return QtGui.QFontMetrics(c.mono(13, col in (4, 5)) if col != 7 else c.f(13))
        return self.table.fontMetrics()

    def pair_need(self, share=1.0):
        """The width at which `share` of the newest rows have both ends of their line whole."""
        m, fm = self.model_, self.table.fontMetrics()
        n = m.rowCount()
        got = sorted(fm.horizontalAdvance(pk().arrow_text(self, m.rows[r])) for r in range(max(0, n - 200), n))
        return (got[int((len(got) - 1) * share)] if got else 120) + 34

    def text_need(self, col, share=1.0):
        """The width at which `share` of the newest rows' words in `col` are whole."""
        m, fm = self.model_, self.cell_metrics(col)
        n = m.rowCount()
        widths = sorted(fm.horizontalAdvance(str(m.data(m.index(r, col)) or "")) for r in range(max(0, n - 200), n))
        return (widths[int((len(widths) - 1) * share)] if widths else 0) + 34          # the cell's own padding (Studio 14 a side)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "leader"):
            self.leader.setGeometry(self.rect())
            self.leader.raise_()
            QtCore.QTimer.singleShot(0, self._retier)
            QtCore.QTimer.singleShot(0, self._fit_ticket)
            QtCore.QTimer.singleShot(50, self._six_rows)
            QtCore.QTimer.singleShot(50, self._pane_sizes)      # (opened or closed, for the new height)
            self._gutters()

    def _gutters(self):
        """Boxes side by side stand as far apart as boxes one over the other (17 px, 5 before); a narrow window keeps the room.
        Blueprint's one sheet stays joined."""
        if self.split is None:
            return
        gap = 16 if self.win.width() >= 1280 else 5
        for w in [self.split] + self.split.findChildren(QtWidgets.QSplitter):
            if isinstance(w, QtWidgets.QSplitter) and w is not self.comb_split and w.orientation() == Qt.Horizontal and w.handleWidth() != gap:
                w.setHandleWidth(gap)

    def first_focus(self):
        return self.table

    def _fit_ticket(self):
        """Signal, short: the one-line pass takes what the two tabs leave."""
        if self.ticket.strip and self.tabs_w.cornerWidget(Qt.TopRightCorner) is self.ticket:
            bar = self.tabs_w.tabBar()
            self.ticket.setFixedSize(max(200, self.tabs_w.width() - bar.sizeHint().width() - 12), bar.sizeHint().height())
            QtCore.QCoreApplication.sendEvent(self.tabs_w, QtCore.QEvent(QtCore.QEvent.LayoutRequest))   # now: it was placed for its old width, half outside the window until a later turn

    def controls(self):
        return [("packets.filter", self.expr), ("packets.apply",
                                                self.apply_btn),
                ("packets.syntax", self.syntax_btn),
                ("packets.follow", self.follow),
                ("packets.table", self.table),
                ("packets.detail", self.detail),
                ("packets.hex", self.tabs_w if self.tabs_w.indexOf(self.frames[2].inner) >= 0 else self.hex)]

    def addr(self, ip, mac):
        if ip:
            return self.ctl.model.cache.get(ip) or ip
        return mac or ""

    def time_head(self):
        """Seconds since the capture began are not a clock time: "Hora (s)" read "hour (seconds)" (usr-adv-R6-03)."""
        return T("Time (s)") if self.ctx.time_zero() else T("Time")

    def time_word(self):
        return T("Elapsed time") if self.ctx.time_zero() else T("Time")

    def time_text(self, d):
        t0 = self.ctx.time_zero()
        return f"{d['time'] - t0:.3f}".replace(".", mw()._decimal_mark()) if t0 else mw().fmt_clock(d["time"])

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
            self._to_end()

    def on_rows(self, rows):
        with gate():
            self.ctx._alert_cache = None
            new = [d for d in rows if self._keep(d)]
        sb = self.table.verticalScrollBar()
        was = sb.value()
        i = self.table.currentIndex()
        if new and not self.follow.isChecked() and i.isValid() and self.table.selectionModel().isSelected(i) \
                and i.row() < self.model_.rowCount() + len(new) - self.ctl.max_rows:
            self._keep_open(self.model_.rows[i.row()])     # the packet being read is leaving the list: it stays open (usr-adv-R3-07)
        gone = self.model_.append(new, self.ctl.max_rows)
        if new and self.follow.isChecked() and self.is_shown():
            self._to_end()
        elif gone:      # Follow off: the oldest rows left the top, so the view goes up with its row, not on past it (to the pixel: a
            px = self.table.verticalScrollMode() == QtWidgets.QAbstractItemView.ScrollPerPixel    # part row at the top stays a part row)
            self.table.updateGeometries()
            sb.setValue(max(0, was - gone * (self.table.rowHeight(0) if px else 1)))
        if new:
            self._count()                   # the counter keeps up

    kept = None              # the open packet, once it has left the list

    def _keep_open(self, d):
        """Its fields and bytes stay; no row is lit, and a line says why. Left alone, the selection moved on to the next
        packet by itself."""
        sm = self.table.selectionModel()
        sm.blockSignals(True)
        sm.clear()
        sm.blockSignals(False)
        self.kept = d
        self.err.setText(T("Packet %d is no longer in the list; its details stay open.") % d["no"])
        self.err.show()
        self.table.viewport().update()

    def shown_packet(self):
        """The packet the panes show: the selected row's, or the one kept after it left the list."""
        i = self.table.currentIndex()
        if i.isValid() and i.row() < len(self.model_.rows):
            return self.model_.rows[i.row()]
        return self.kept

    def _to_end(self):
        """Follow: the newest packet in view, every row whole."""
        # the table is a whole number of rows tall (WholeRowsTable), so
        # the newest row at the bottom leaves the top row whole too
        self.table.scrollToBottom()

    def _low(self):
        """A short laptop screen (600 to 679 px): tighter rows, so five packets and three fields fit under each other."""
        return 600 <= self.win.height() < 680

    def _six_rows(self):
        """A split with the list over the fields moves until the list shows six whole rows and the fields at least three;
        the fields then take what the list can spare, up to six of their own (M-147, hal-B-R6-01)."""
        t = self.table
        if self.split is None or not t.isVisible() or getattr(self, "_tiny_now", False):
            return
        pane = self.detail if self.detail.isVisible() else self.hex
        if not pane.isVisible():
            return
        for sp in [self.split] + self.split.findChildren(QtWidgets.QSplitter):
            if not isinstance(sp, QtWidgets.QSplitter) or sp.orientation() != Qt.Vertical or sp.count() != 2:
                continue
            holds = [[sp.widget(i).isAncestorOf(w) for i in (0, 1)] for w in (t, pane)]
            if any(holds[0]) and any(holds[1]) and holds[0] != holds[1]:
                break
        else:
            return
        lrow = max(t.base_rh, 20)
        drow = max(18, self.detail.sizeHintForRow(0))
        listed = t.viewport().height() + t.viewportMargins().bottom()
        fields = pane.viewport().height() + pane.viewportMargins().bottom()
        move = 6 * lrow - listed                                    # px the list wants (negative: it can spare)
        if move > 0:
            move = min(move, max(0, fields - 3 * drow))
        if fields - move < 3 * drow:                                # the fields' floor; the list keeps five
            move = -min(3 * drow - (fields - move) - move, max(0, listed - 5 * lrow)) if move < 0 else \
                -min(3 * drow - fields, max(0, listed - 5 * lrow))
        elif move <= 0 and self.detail.isVisible() and self.detail.model().rowCount():
            move = -min(-move, max(0, 6 * drow + 2 - fields))
        sizes = sp.sizes()
        own = 0 if holds[0][0] else 1
        if move:
            sizes[own] += move
            sizes[1 - own] -= move
            sp.setSizes(sizes)
            t.updateGeometries()

    def _first_sizes(self):
        """The panes open 55/45 (list over details), never a 190 px strip; the user's drag is kept after that."""
        sp = self.split
        if sp is None or getattr(self, "_sized", True) or sp.height() < (100 if getattr(self, "_tiny_now", False) else 240) or sp.width() < 400:
            return
        self._sized = True
        if getattr(self, "_tiny_now", False):
            self._pane_sizes()
            return
        W, H = sp.width(), sp.height()
        mode = getattr(self, "_mode", "stack")
        if mode == "drawing":                   # the drawing takes a third, the schedule the rest (M-117)
            m_ = self.fr_comb.lay.contentsMargins()
            six = 6 * 22 + m_.top() + m_.bottom() + 2 * self.detail.frameWidth() + 4     # six field rows (22 px with their line) and their frame
            top = int(H * .3) if self._tiny_now else int(H * .44) if self._tier_now == "short" else six
            sp.setSizes([top, H - top])
            self.comb_split.setSizes([int(W * .5), int(W * .5)])
        elif mode == "type":
            sp.setSizes([int(H * .56), int(H * .44)])
            sp.widget(1).setSizes([int(W * .42), int(W * .58)])
        elif mode == "tty":
            sp.setSizes([int(H * .5), int(H * .5)] if self._tier_now == "short" else [int(H * .56), int(H * .44)])
            sp.widget(1).setSizes([int(W * .58), int(W * .42)])
        elif mode == "margin" and self._tier_now == "short":
            sp.setSizes([int(W * .68), int(W * .32)])
        elif mode == "margin":
            k = .69 if W < 1600 else .6                   # narrow: the list needs both addresses, the time and the length
            sp.setSizes([int(W * k), int(W * (1 - k))])
            sp.widget(1).setSizes([int(H * .58), int(H * .42)])
        elif mode == "rail":
            sp.setSizes([int(H * .5), int(H * .5)] if self._tier_now == "short" else [int(H * .74), int(H * .26)])      # (the list, not a pane of zeros, takes the height: fed-B-09)
            if isinstance(sp.widget(1), QtWidgets.QSplitter):
                sp.widget(1).setSizes([int(W * .45), int(W * .55)])
        elif mode == "log":
            k = .5
            sp.setSizes([int(H * k), int(H * (1 - k))])
            if isinstance(sp.widget(1), QtWidgets.QSplitter):
                sp.widget(1).setSizes([int(W * .45), int(W * .55)])
        elif mode in ("tabs", "comb"):
            sp.setSizes([int(H * .58), int(H * .42)])
            if mode == "comb":
                self.comb_split.setSizes([int(W * .45), int(W * .55)])
        elif mode == "mail":
            k = .58 if W < 1600 else .45 if self._tier_now == "short" else .4   # the list's words first (usr-adv-R6-02)
            if W >= 1600:
                k = max(k, min(.5, 660 / W))        # both names of a pair whole before the card gets empty room (imp-A-R4-02)
            sp.setSizes([int(W * k), int(W * (1 - k))])
            if self._tier_now == "short" and isinstance(sp.widget(1), QtWidgets.QSplitter):
                sp.widget(1).setSizes([1, H])       # the header card at its own height, the rest to the tabs
        elif mode == "board":
            k = .55 if self._tier_now == "short" else .6
            sp.setSizes([int(H * k), int(H * (1 - k))])
        elif mode == "console":
            inner = self._desk
            k = .3 if W < 1600 else .4              # narrow: the list needs both names, the time and the length
            inner.setSizes([int(W * k), int(W * (1 - k))])
            if isinstance(inner.widget(0), QtWidgets.QSplitter):
                inner.widget(0).setSizes([int(H * .5), int(H * .5)])
        elif mode == "strip" and getattr(self, "_shape_now", (False, False))[1]:
            k = .53 if self._tier_now == "short" else .6      # short: six packets over six fields (M-147)
            sp.layout().itemAt(sp.layout().count() - 1).widget().setSizes([int(H * k), int(H * (1 - k))])
        elif mode == "strip":
            inner = sp.layout().itemAt(sp.layout().count() - 1).widget()
            k = .7 if W < 1600 else .62
            inner.setSizes([int(W * k), int(W * (1 - k))])
            inner.widget(1).setSizes([int(H * .43), int(H * .57)])
        elif mode == "stack":
            sp.setSizes([int(H * .58), int(H * .42)])
            inner = sp.widget(1)
            inner.setSizes([int(W * .45), int(W * .55)])
        elif mode == "stack3":
            sp.setSizes([int(H * .5), int(H * .26), int(H * .24)])
        elif mode == "stack3b":
            sp.setSizes([int(H * .44), int(H * .26), int(H * .30)])
        elif mode == "stackr":
            sp.setSizes([int(H * .58), int(H * .42)])
            sp.widget(1).setSizes([int(W * .55), int(W * .45)])
        elif mode == "bottom":
            sp.setSizes([int(H * .62), int(H * .38)])
            sp.widget(0).setSizes([int(W * .6), int(W * .4)])
        elif mode == "left":
            sp.setSizes([int(W * .3), int(W * .7)])
            sp.widget(1).setSizes([int(H * .6), int(H * .4)])
        elif mode == "left2":
            sp.setSizes([int(W * .42), int(W * .58)])
            sp.widget(0).setSizes([int(H * .5), int(H * .5)])
        elif mode == "right":
            sp.setSizes([int(W * .5), int(W * .5)])
            sp.widget(1).setSizes([int(H * .5), int(H * .5)])
        elif mode == "cols3b":
            sp.setSizes([int(W * .27), int(W * .38), int(W * .35)])
        else:
            sp.setSizes([int(W * .38), int(W * .27), int(W * .35)])

    _opened = False

    def _pane_sizes(self):
        """Under 600 px of window height the panes are one line, their two tabs and no frame, until a tab or a row is
        clicked; opened they show four fields at least and the list keeps three rows (hal-B-R6-01)."""
        sp = self.split
        if sp is None or not getattr(self, "_tiny_now", False):
            return
        bar = self.tabs_w.tabBar().sizeHint().height()
        lay = self.fr_tabs.lay
        if not self._opened:
            lay.setContentsMargins(8, 0, 8, 0)
            self.tabs_w.setMaximumHeight(bar)
            line = bar
        else:
            lay.setContentsMargins(8, 1, 8, 1)       # opened in the smallest windows: every pixel is a row's
            self.tabs_w.setMaximumHeight(16777215)
            line = bar + 2
        self.fr_tabs.setMaximumHeight(16777215 if self._opened else line)
        self.fr_tabs.update()
        sp.setHandleWidth(1)
        H = sp.height() - 1
        if not self._opened:
            sp.setSizes([H - line, line])
            return
        t = self.table                               # what the list's card spends on its head and frames, as laid out now
        three = sp.widget(0).height() - t.viewport().height() - t.viewportMargins().bottom() + 3 * max(t.base_rh, 20)
        rows4 = 4 * max(18, self.detail.sizeHintForRow(0)) + 2 * self.detail.frameWidth() + 2
        self.detail.setMinimumHeight(rows4)          # (the panes' own size hints asked for more and took the list's
        self.hex.setMinimumHeight(rows4)             # third row)
        four = line + rows4 + 4
        top = min(max(int(H * .4), three), H - four)
        sp.setSizes([top, H - top])

    def _open_panes(self, on=True):
        if getattr(self, "_tiny_now", False):
            self._opened = on
            self._pane_sizes()
            if on:
                QtCore.QTimer.singleShot(0, self._show_selected)

    def _hex_floor(self):
        """Six lines of bytes in a short window, once there is a packet: an empty box gives its height to the list's words."""
        if getattr(self, "_tiny_now", False):        # the opened panes set their own (_pane_sizes)
            return
        six = (3 if self._low() else 6) * QtGui.QFontMetrics(self.hex.font()).lineSpacing() + 2 * self.hex.frameWidth() + 4
        self.hex.setMinimumHeight(six if getattr(self, "_tier_now", "") == "short" and self.model_.rowCount() else 0)

    def refresh(self):
        self._first_sizes()
        self._hex_floor()
        QtCore.QTimer.singleShot(0, self._six_rows)
        self._count()

    def _count(self):
        shown, total = self.model_.rowCount(), self.ctl.count
        for strip in (self.strip, self.bridge):      # no empty frame over an empty list (hal-B-R3-02, uns-B-R3-05)
            if strip.parentWidget() is not None and strip.isHidden() == bool(total):
                strip.setVisible(bool(total))
        self._empty_panes()
        hint = self.detail.hint
        if hint is not None and not hint.isHidden():
            self._hint()
        self.count.setText(qa.count_text(shown, max(total, shown),
                                         "packet", "packets"))
        self.count_inline.setText(self.count.text())
        QtCore.QTimer.singleShot(0, self._squeeze)          # names that came with these rows
        if shown:
            sk().show_empty(self.table, False)
        elif self.filter is not None and total:
            sk().show_empty(self.table, True, "filtered", T(
                "No packet matches this filter"), T(
                "Edit or clear the display filter to see packets again."))
        elif self.ctl.data_mode == "idle":
            sk().show_empty(self.table, True, "idle", T("Not watching yet"),
                            T("Start watching and every packet is listed "
                              "here, with its fields and bytes."))
        else:
            sk().show_empty(self.table, True, "nodata", T("No packets yet"),
                            T("Packets appear here as they arrive."))

    def _empty_panes(self):
        """With no packet there is nothing to select: no empty Field / Value table and no empty byte box, one sentence
        instead (uns-A-R6-06)."""
        if getattr(self, "frames", None) is None or self.split is None:
            return
        empty = not self.model_.rowCount()
        self.detail.header().setVisible(not empty and self._head_wanted)
        box = self.frames[2].inner
        at = self.tabs_w.indexOf(box)
        if at >= 0:
            self.tabs_w.setTabVisible(at, not empty)
        elif self.read_lay.indexOf(box) >= 0:               # Sleek's card: its header says the sentence
            for w in (box, self.frames[1].inner, self.lab_det, self.lab_hex):
                w.setVisible(not empty and (w not in (self.lab_det, self.lab_hex) or self._tier_now != "short"))
        elif box.parentWidget() is self.comb_split:
            box.setVisible(not empty)
        else:
            self.frames[2].setVisible(not empty)

    def _hint(self):
        """The fields pane's one sentence: wrapped, never cut, and with no packet it asks for no selection (uxp-C-R5-01)."""
        if self.win.style_name() == "Sleek":        # the pane's header over the tree says it: once (fed-A-R2-04)
            return
        self.detail.say(T("Select a packet in the list to see its fields.") if self.model_.rowCount()
                        else T("Fields and bytes of a packet show here."), self.win.tok("muted_fg"))

    LAYOUT = {"Sleek": "mail", "Signal / Voltage": "board", "Atlas": "margin",
              "Scope": "strip", "Fiber": "rail", "Blueprint": "drawing",
              "Studio": "console", "Swiss": "type", "Root": "log",
              "Phosphor": "tty", "": "stack"}
    ONE_COL = ("mail", "rail", "type", "log")

    def _tier(self):
        """The arrangement a short window needs (M-147: six rows of packets, fields and bytes at 1024x700)."""
        st, h = self.win.style_name(), self.win.height()
        # a 1366x768 laptop is short too; the two terminal looks already hold six rows of each at that height
        return "short" if h < (760 if st in ("Root", "Phosphor") else 801) else ""      # (800 too: Signal showed 3 field rows at 1440x800)

    def _retier(self):
        narrow = self._mode in ("margin", "mail") and self.width() < 1100
        if self.split is not None and narrow != getattr(self, "_narrow_now", False):    # Atlas, resized across 1100 px
            self._narrow_now = narrow
            self.frames[2].setMinimumWidth(360 if narrow else 500)
            self._sized = False
            QtCore.QTimer.singleShot(0, self._first_sizes)
        if self.split is not None and (self._tier() != getattr(self, "_tier_now", "") or self._wide() != getattr(self, "_wide_now", False)
                                       or (self.win.height() < 600) != getattr(self, "_tiny_now", False)
                                       or self._low() != getattr(self, "_low_now", False)
                                       or (self._strip_pass(), self._narrow_scope()) != getattr(self, "_shape_now", (False, False))):
            self._relayout()
            self._table_mode(self._mode)
            self._frame_margins()
            QtCore.QTimer.singleShot(0, self._first_sizes)
            QtCore.QTimer.singleShot(0, self.table.updateGeometries)

    def _strip_pass(self):
        """Signal under 1000 px: the pass stays one line beside the tabs, so a bigger window never lists fewer packets
        than a smaller one (hal-A-R4-01)."""
        return self.LAYOUT.get(self.win.style_name()) == "board" and self.win.height() < 1000 and not self._wide()

    def _narrow_scope(self):
        """Scope under 1100 px: the fields and bytes share tabs under the list, so both ends of a row are read (usr-adv-R4-06)."""
        return self.LAYOUT.get(self.win.style_name()) == "strip" and self.width() < 1100 and self.win.height() >= 600

    def _wide(self):
        """Signal on a wide page: Details and Bytes side by side, both in sight (usr-adv-09)."""
        return self.LAYOUT.get(self.win.style_name()) == "board" and not self._tier() and self.width() >= 1500

    def _relayout(self):
        """Each look arranges the three panes its own way."""
        mode, tier = self.LAYOUT.get(self.win.style_name(), "stack"), self._tier()
        wide, tiny = self._wide(), self.win.height() < 600
        if (tiny == getattr(self, "_tiny_now", False) and self._low() == getattr(self, "_low_now", False) and getattr(self, "_mode", None) == mode and self.split is not None and tier == getattr(self, "_tier_now", "")
                and wide == getattr(self, "_wide_now", False)
                and (self._strip_pass(), self._narrow_scope()) == getattr(self, "_shape_now", (False, False))):
            return
        self._shape_now = passed, narrow_scope = self._strip_pass(), self._narrow_scope()
        self._mode, self._tier_now, self._wide_now, self._tiny_now = mode, tier, wide, tiny
        self._low_now = self._low()
        short = tier == "short"
        # a short window never gives the bytes less than six lines (M-147: Scope's strip left them 2 px short)
        self._hex_floor()
        S = QtWidgets.QSplitter
        f_tab, f_det, f_hex = self.frames
        self.tabs_w.clear()                     # the panes go back to their own frames
        for w_ in (self.fr_read, self.board_bottom, self.console):
            w_.setParent(None)
        for f in self.frames:
            self.read_lay.removeWidget(f.inner)
            f.setParent(None)
            f.lay.addWidget(f.inner)
            f.inner.show()                      # a tab page is hidden when it leaves the tabs
        self.tabs_w.setCornerWidget(None, Qt.TopRightCorner)    # (Signal's strip and Fiber's count sit there when short)
        for w_ in (self.fr_tabs, self.fr_comb, self.strip, self.ticket, self.bridge):
            w_.setParent(None)
        old_desk = getattr(self, "_desk", None)
        if old_desk is not None:                # the console's inner splitter goes with the look
            old_desk.hide()
            old_desk.setParent(None)
            old_desk.deleteLater()
            self._desk = None
        st_ = self.win.style_name()
        f_tab.title = "" if st_ == "Swiss" or (tiny and mode == "log") else T("Captured packets") if st_ == "Atlas" else T("Packets")   # the page head already says it (M-175)
        self.apply_btn.setStyleSheet("QPushButton { border:1px solid %s; min-height:26px; max-height:26px; padding:0 12px; text-decoration:none; }"
                                     % self.win.tok("muted") if st_ in ("Atlas", "Swiss") else "")      # a button, not an underlined word
        quiet_head(self, "Every packet, with its fields and bytes.")
        if getattr(self, "type_head", None) is None:
            self.type_head = pk().TypeHead(self)
            f_tab.lay.insertWidget(0, self.type_head)
        self.type_head.mode = {"rail": "rail", "log": "log"}.get(mode, "type")
        self.type_head.setVisible(mode in ("type", "rail", "log"))      # names the figures in the one-column lists (Swiss, Fiber, Root)
        self.type_head.update()
        self.fr_tabs.setMaximumHeight(16777215)
        self.tabs_w.setMaximumHeight(16777215)
        self.detail.setMinimumHeight(0)
        self._opened = False
        if self.split is not None:
            self.split.hide()
            self.split.setParent(None)
            if self.split is not self.console:
                self.split.deleteLater()

        def sp(orient, *ws):
            w = S(orient)
            w.setChildrenCollapsible(False)
            for x in ws:
                w.addWidget(x)
            return w
        V, H = Qt.Vertical, Qt.Horizontal
        self.lab_det.setVisible(not short)
        self.lab_hex.setVisible(not short)
        self.ticket.set_strip(passed)
        if tiny:    # 880x560: the list, and under it one tab line until a row is opened (sizes-R5-03); every look alike
            self.tabs_w.addTab(f_det.inner, T("Details"))
            self.tabs_w.addTab(f_hex.inner, T("Bytes"))
            self.fr_tabs.show()
            f_tab.title = ""
            top = sp(V, f_tab, self.fr_tabs)
            top.setStretchFactor(0, 1)
        elif mode == "mail" and short:            # the header card over one box with two tabs: both panes keep six rows
            self.tabs_w.addTab(f_det.inner, T("Details"))
            self.tabs_w.addTab(f_hex.inner, T("Bytes"))
            self.fr_read.show()
            self.fr_tabs.show()
            right = sp(V, self.fr_read, self.fr_tabs)
            right.setStretchFactor(1, 1)
            top = sp(H, f_tab, right)
            top.setStretchFactor(0, 2)
            top.setStretchFactor(1, 3)
        elif mode == "mail":
            self.read_lay.insertWidget(2, f_det.inner, 3)
            self.read_lay.insertWidget(4, f_hex.inner, 2)      # after the "Bytes" label
            for w_ in (f_det.inner, f_hex.inner, self.fr_read):
                w_.show()
            top = sp(H, f_tab, self.fr_read)
            top.setStretchFactor(0, 2)
            top.setStretchFactor(1, 3)
        elif mode == "board":
            if not wide:
                self.tabs_w.addTab(f_det.inner, T("Details"))
                self.tabs_w.addTab(f_hex.inner, T("Bytes"))
            if passed:                          # the pass becomes one line beside the tabs
                self.tabs_w.setCornerWidget(self.ticket, Qt.TopRightCorner)
                f_tab.title = ""
                QtCore.QTimer.singleShot(0, self._fit_ticket)
            else:
                self.board_lay.addWidget(self.ticket)
            if wide:
                for f in (f_det, f_hex):
                    self.board_lay.addWidget(f, 1)
                    f.show()
                self.fr_tabs.hide()
            else:
                self.board_lay.addWidget(self.fr_tabs, 1)
                self.fr_tabs.show()
            self.ticket.show()
            top = sp(V, f_tab, self.board_bottom)
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "console":
            if short:                           # one rack module, two tabs
                self.tabs_w.addTab(f_det.inner, T("Details"))
                self.tabs_w.addTab(f_hex.inner, T("Bytes"))
                desk = sp(H, self.fr_tabs, f_tab)
                self.fr_tabs.show()
            else:
                desk = sp(H, sp(V, f_det, f_hex), f_tab)
            desk.setStretchFactor(1, 3)
            self._desk = desk
            if not short:                       # a short window gives the protocol strip's room to the list
                self.console_lay.addWidget(self.bridge, 0)
                self.bridge.show()
            self.console_lay.addWidget(desk, 1)
            top = self.console
            top.show()                          # it was hidden when another look took over
        elif mode == "tabs":
            self.tabs_w.addTab(f_det.inner, T("Details"))
            self.tabs_w.addTab(f_hex.inner, T("Bytes"))
            top = sp(V, f_tab, self.fr_tabs)
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "strip":
            col = QtWidgets.QWidget()
            cl = QtWidgets.QVBoxLayout(col)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(8)
            if not short:                       # under 800 px the strip leaves its room to the panes
                cl.addWidget(self.strip)
                self.strip.show()
            if narrow_scope:
                self.tabs_w.addTab(f_det.inner, T("Details"))
                self.tabs_w.addTab(f_hex.inner, T("Bytes"))
                self.fr_tabs.show()
                cl.addWidget(sp(V, f_tab, self.fr_tabs), 1)
            else:
                cl.addWidget(sp(H, f_tab, sp(V, f_hex, f_det)), 1)
            top = col
        elif mode == "comb":
            self.comb_split.addWidget(f_det.inner)
            self.comb_split.addWidget(f_hex.inner)
            top = sp(V, f_tab, self.fr_comb)
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
            top.splitterMoved.connect(lambda *_: self.leader.update())
        elif mode == "stack":
            top = sp(V, f_tab, sp(H, f_det, f_hex))
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "drawing":                 # Blueprint: the drawing (fields beside bytes) over the schedule of packets
            self.comb_split.addWidget(f_det.inner)
            self.comb_split.addWidget(f_hex.inner)
            top = sp(V, self.fr_comb, f_tab)
            top.setStretchFactor(0, 2)
            top.setStretchFactor(1, 3)
            top.splitterMoved.connect(lambda *_: self.leader.update())
        elif mode == "type":                    # Swiss: a type-only list over two columns of the grid
            top = sp(V, f_tab, sp(H, f_det, f_hex))
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "tty":                     # Phosphor: terminal lines, bytes and fields under them
            top = sp(V, f_tab, sp(H, f_hex, f_det))
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "margin" and short:        # Atlas, short: the margin holds one box with two tabs
            self.tabs_w.addTab(f_det.inner, T("Details"))
            self.tabs_w.addTab(f_hex.inner, T("Bytes"))
            self.fr_tabs.show()
            top = sp(H, f_tab, self.fr_tabs)
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "margin":                  # Atlas: the plate, the bytes as a marginal figure
            top = sp(H, f_tab, sp(V, f_det, f_hex))     # the list takes the plate; fields over bytes in the margin (a pro reads the fields)
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "rail":                    # Fiber: the conversation lane across the width, the fields and the bytes in one row under it
            if short:
                self.tabs_w.addTab(f_det.inner, T("Details"))
                self.tabs_w.addTab(f_hex.inner, T("Bytes"))
                top = sp(V, f_tab, self.fr_tabs)
                self.fr_tabs.show()
            else:
                top = sp(V, f_tab, sp(H, f_det, f_hex))
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2 if short else 0)        # a taller window gives its height to the list (uns-B-R5-02)
        elif mode == "log":                     # Root: the log on top; under it the bytes at the left, the fields at the right
            top = sp(V, f_tab, sp(H, f_hex, f_det))
            top.setStretchFactor(0, 1)
            top.setStretchFactor(1, 1)
        elif mode == "stack3":
            top = sp(V, f_tab, f_det, f_hex)
            for i, k in enumerate((6, 3, 2)):
                top.setStretchFactor(i, k)
        elif mode == "stack3b":
            top = sp(V, f_tab, f_hex, f_det)
            for i, k in enumerate((6, 2, 3)):
                top.setStretchFactor(i, k)
        elif mode == "stackr":
            top = sp(V, f_tab, sp(H, f_hex, f_det))
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "bottom":
            top = sp(V, sp(H, f_tab, f_det), f_hex)
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        elif mode == "left":
            top = sp(H, f_det, sp(V, f_tab, f_hex))
            top.setStretchFactor(1, 3)
        elif mode == "left2":
            top = sp(H, sp(V, f_det, f_hex), f_tab)
            top.setStretchFactor(1, 3)
        elif mode == "cols3b":
            top = sp(H, f_det, f_tab, f_hex)
            for i, k in enumerate((3, 5, 3)):
                top.setStretchFactor(i, k)
        elif mode == "right":
            top = sp(H, f_tab, sp(V, f_det, f_hex))
            top.setStretchFactor(0, 3)
            top.setStretchFactor(1, 2)
        else:
            top = sp(H, f_tab, f_det, f_hex)
            for i, k in enumerate((5, 3, 3)):
                top.setStretchFactor(i, k)
        self.split = top
        self._gutters()
        if tiny:
            f_tab.title = ""
        if short and (mode in ("stack", "drawing") or narrow_scope):       # the page head says "Packets": the line buys a row (M-175)
            f_tab.title = ""
        # a short sheet names its two panes on its own top rule, which costs no field row (uns-B-R2-05)
        low = mode == "drawing" and self.win.height() < 860
        self.fr_comb.title = "" if low else T("Details and bytes")
        self.fr_comb.legend = T("Details and bytes") if low and self.win.height() >= 600 else ""
        self.fr_comb.restyle()
        self.detail.setStyleSheet("QTreeView::item { height: 18px; padding-top: 0; padding-bottom: 0; }" if short else "")
        self._head_wanted = not (mode in ("drawing", "rail") or short)      # (Fiber: that line is one more packet)
        self.detail.header().setVisible(self._head_wanted)
        if mode == "rail":                      # the page head says "packets"
            f_tab.title = ""
        inline = short and mode in ("log", "board", "stack", "rail") or tiny or self._low()   # short: the count ends the filter line; its own row cost the fields one
        narrowest = 150 if tiny else 260             # 880x560: the filter line stays one line in French and Spanish too,
        self.expr.setMinimumWidth(narrowest)         # and its second one gave the list's third row away
        self.expr.setStyleSheet("QLineEdit#filterExpr { min-width: %dpx; }" % (150 if tiny else 230))
        self.count_inline.setVisible(inline)
        self.count.setVisible(not inline)
        self.detail.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff if short else Qt.ScrollBarAsNeeded)
        self.layout().setSpacing(2 if tiny else 4 if short else 8)
        if self._low() or tiny:
            self.detail.setStyleSheet("QTreeView::item { min-height: 20px; height: 20px; padding-top: 0; padding-bottom: 0; }")
        self.leader.setVisible(mode in ("comb", "drawing") and not tiny)
        self.leader.setGeometry(self.rect())
        self.leader.raise_()
        if mode == "drawing":                   # Blueprint: no head row on the fields and 20 px rows, so six of them show (M-117 M-183)
            self.detail.setStyleSheet("QTreeView::item { min-height: 20px; height: 20px; padding-top: 0; padding-bottom: 0; }")
        if short and (mode == "log" or narrow_scope):      # Root, Scope's tabs, short: the fields' frame closes up round six of them
            self.detail.setStyleSheet("QTreeView::item { min-height: 20px; height: 20px; padding-top: 0; padding-bottom: 0; }")
        mm = self.fr_comb.lay.contentsMargins()
        self.fr_comb.setMinimumHeight(6 * 22 + mm.top() + mm.bottom() + 6 if mode == "drawing" and not short else 0)
        f_det.setMinimumHeight(84); f_hex.setMinimumHeight(72); f_tab.setMinimumHeight(80 if tiny else 110)   # short windows: the panes shrink and scroll inside their frames
        # 16 bytes a row and their letters, whole: a sideways scroll bar lay over the last line; a field and its value
        line = QtGui.QFontMetrics(self.hex.font()).horizontalAdvance("0" * 71) + 44
        narrow = short and mode == "strip" or mode == "mail" and self.width() < 1100 or mode in ("margin", "console", "strip") and self.width() < 1600    # 8 bytes a row there (HexView), so the list keeps its addresses whole
        f_hex.setMinimumWidth(max(500, line) if mode == "log" else 300 if narrow and mode in ("console", "strip") else 360 if narrow else 500)
        f_det.setMinimumWidth(300 if narrow and mode in ("console", "strip") else 320)
        self._narrow_now = mode in ("margin", "mail") and self.width() < 1100
        for f in (f_det, f_hex):                # Root, short: the rows start right under the frame's title
            f.tight = short and mode == "log"
            f.restyle()
        self._row_hints()
        self._sized = False
        self.holder.addWidget(top)
        self._empty_panes()

    def _widths(self, mode=""):
        """Column widths; a header always fits its (translated, capitalised) words."""
        hdr = self.table.horizontalHeader()
        fm = hdr.fontMetrics()
        base = (52, 70, 170, 170, 78, 60, 52)
        if mode == "board":
            base = (80, 96, 230, 230, 120, 90, 80)
        elif mode == "console":
            base = (56, 76, 130, 130, 92, 76, 56)
        elif mode == "margin":              # Atlas: the table shares the plate with the bytes, so Source and Destination get what a
            base = (50, 66, 144, 144, 62, 54, 0)      # name like Living-Room-TV.local needs and Info keeps the rest
        for i, w in enumerate(base):
            head = str(self.model_.headerData(i, Qt.Horizontal))
            hw = int(fm.horizontalAdvance(head) * 1.1) + 22 if mode == "margin" else int(fm.horizontalAdvance(head.upper()) * 1.2) + 28
            self.table.setColumnWidth(i, max(w, hw))
        # No. and Time: five digits (and three decimals), never "1…" / "100…": a capture grows past 999 rows and 100 s
        faces = [QtGui.QFontMetrics(f) for f in (self.num_font, getattr(self, "mono_font", None)) if f is not None]
        self._num_w = {}
        for col, sample in ((0, "99999"), (1, "99999.999")):
            nw = self._num_w[col] = max(m.horizontalAdvance(sample) for m in faces) + 26
            if self.table.columnWidth(col) < nw:
                self.table.setColumnWidth(col, nw)
        self._base = {i: self.table.columnWidth(i) for i in range(7)}

    def _table_mode(self, mode):
        """The list's own form per look: delegates, columns, row height."""
        t = self.table
        hdr = t.horizontalHeader()
        self._merge(False)
        self._dropped = []
        for i in range(8):
            t.setColumnHidden(i, False)
            t.setItemDelegateForColumn(i, None)
        hdr.setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        hdr.setStretchLastSection(True)
        hdr.setVisible(True)
        base = {"mail": 30, "board": 32, "console": 36, "rail": 28, "type": 46, "log": 22,
                "tty": 20}.get(mode) or \
            qa.TABLE_SPEC.get(self.win.style_name(), {}).get("row", 28)
        if getattr(self, "_tier_now", "") == "short" and mode in ("console", "rail", "board"):
            base = 28
        self.dl_rail.ROW = base if mode == "rail" else self.dl_rail.ROW
        if mode == "strip" and self._narrow_scope():
            base = 24                          # six packets over six fields at 1024x700 (M-147)
        if mode == "drawing":
            base = 24                          # Blueprint: at least 12 rows of the schedule at 1440x900 (M-117)
        if mode == "type" and not self.win.beginner_mode:
            base = 30                          # Advanced Swiss: compact one-line rows (a pro scans a capture), see type_compact
            if getattr(self, "_tier_now", "") == "short":
                base = 24                      # six packets at 1024x700, in every language
        self.dl_type.ROW = base if mode == "type" else self.dl_type.ROW
        # Sleek's list stands in a card: a second frame inside it was a box in a box (imp-A-04)
        t.setStyleSheet("QTableView { border:0; }" if mode == "mail" else "")
        if (getattr(self, "_tiny_now", False) or self._low()) and mode != "mail":
            base = min(base, 24)               # 880x560 and short laptops: a row or two more (sizes-R5-03, hal-B-R6-01)
            self.dl_rail.ROW = min(self.dl_rail.ROW, 28)
        if getattr(self, "_tiny_now", False) and mode != "mail":
            base = 22                          # three rows stay under the opened panes
        t.base_rh = base                       # the row height the look wants; the table shares its height out whole
        t.verticalHeader().setDefaultSectionSize(base)
        one = {"mail": self.dl_mail, "rail": self.dl_rail, "type": self.dl_type, "log": self.dl_log}
        if mode in one:
            for i in range(1, 8):
                t.setColumnHidden(i, True)
            hdr.setVisible(False)
            hdr.setStretchLastSection(False)
            hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
            t.setItemDelegateForColumn(0, one[mode])
            t.setShowGrid(False)
            t.setAlternatingRowColors(False)
            return
        self._widths(mode)
        if mode == "board":
            for i in range(8):
                t.setItemDelegateForColumn(i, self.dl_flap)
            t.setShowGrid(False)
            t.setAlternatingRowColors(False)
            return
        t.setAlternatingRowColors(mode != "tty")
        t.setItemDelegateForColumn(4, self.dl_proto)
        if mode == "strip":                      # Scope: the chosen row has a bar, not only a third zebra shade (usr-adv-R4-01)
            t.setItemDelegateForColumn(0, self.dl_first)
        for col in (2, 3):
            t.setItemDelegateForColumn(col, self.dl_left_end)      # a long name is cut at its end, never in the middle
        if mode == "tty":                        # terminal lines with a mono header row that names every column
            t.setShowGrid(False)
            for i, w_ in enumerate((60, 84, 210, 210, 78, 84, 64)):
                head = str(self.model_.headerData(i, Qt.Horizontal))
                t.setColumnWidth(i, max(w_, int(hdr.fontMetrics().horizontalAdvance(head) * 1.25) + 24,
                                        self._num_w.get(i, 0)))          # never "151..." past 9999 packets (sizes-R4-01)
            self._base = {i: t.columnWidth(i) for i in range(7)}
            t.setItemDelegateForColumn(1, self.dl_left_end)
            t.setItemDelegateForColumn(7, self.dl_left_end)
        if mode == "margin":
            t.setColumnHidden(6, True)           # Atlas: the connection number is in the details; its room goes to the addresses
        if mode in ("console", "strip"):
            t.setColumnHidden(6, True)           # a list beside its panes: never a column that a narrower window shows and a wider one not
            t.setItemDelegateForColumn(5, self.dl_meter)
        QtCore.QTimer.singleShot(0, self._squeeze)      # the look's base widths again: fit them to the names, rows or no rows

    def on_style(self):
        c = sk().ctx(self.win)
        grid = qa.TABLE_GRID.get(self.win.style_name())
        self.table.setShowGrid(grid is not None)
        if grid is not None:
            self.table.setGridStyle(grid)
        self.num_font = c.nf(13)
        # the bytes stand in columns, so a fixed-pitch face in every look; a sheet, because the app's "QWidget {font-family}" beats setFont
        self.hex.setStyleSheet("QPlainTextEdit { font-family:'Cascadia Mono','Consolas','Menlo','DejaVu Sans Mono',monospace;"
                               " font-size:%dpx; }" % c.mono(12).pixelSize())
        self.hex.ensurePolished()
        QtCore.QTimer.singleShot(0, self.hex.fit)
        phos = self.win.style_name() == "Phosphor"
        self.mono_font = c.mono(12) if phos else None
        self.detail.setFont(c.mono(12) if phos else self.table.font())
        self.detail.header().setFont(c.mono(12, True) if phos else self.table.font())
        self.detail.setItemDelegateForColumn(1, LeftText(self.detail, Qt.ElideRight))
        self._relayout()
        self._table_mode(self._mode)
        QtCore.QTimer.singleShot(200, self._show_selected)
        self._frame_margins()
        self.table.bar_col = c.t["accent"] if phos else None    # Phosphor: the selected line carries a bright bar
        self.table.model().layoutChanged.emit()
        if not self.table.selectionModel().hasSelection():
            self.detail.clear()
            self._hint()
            self.hex.clear()
        for w_ in (self.ticket, self.summary, self.bridge):
            w_.update()
        QtCore.QTimer.singleShot(0, self.table.updateGeometries)

    def _frame_margins(self):
        """Each plate's margins for its title and the window's height: after a look change and after a resize (a plate
        restyled for a tall window kept a title's head room and cost a short one its sixth row)."""
        phos = self.win.style_name() == "Phosphor"
        for f in self.frames + [self.fr_read, self.fr_tabs]:
            f.restyle()
        if self._tier_now == "short":                 # tight plates: the rows get the height
            for f in self.frames + [self.fr_tabs]:
                m = f.lay.contentsMargins()
                top = 20 if self._mode == "rail" and not f.title else m.top()
                if self._mode == "rail" and f is self.fr_tabs:
                    top = 8                      # the tabs are the plate's own head
                f.lay.setContentsMargins(min(m.left(), 10), top, min(m.right(), 10), min(m.bottom(), 4 if self._mode == "rail" else 6))
        if self._tier_now == "short" and self._mode == "drawing":      # Blueprint: the sheet's air goes to the field rows
            m = self.fr_comb.lay.contentsMargins()
            self.fr_comb.lay.setContentsMargins(m.left(), 20 if self.fr_comb.legend else 8, m.right(), 6)
        if self._tier_now == "short" and self._mode == "board":        # Signal: the boards' air goes to the field rows
            for f in (self.frames[0], self.fr_tabs):
                m = f.lay.contentsMargins()
                f.lay.setContentsMargins(m.left(), 6, m.right(), 4)
        if self._mode == "rail" and not self._tier_now and not getattr(self, "_tiny_now", False):
            m = self.frames[0].lay.contentsMargins()
            self.frames[0].lay.setContentsMargins(m.left(), m.top(), m.right(), 8)
        if getattr(self, "_tiny_now", False):      # 880x560: no air round the list or the tab line
            for f, top in ((self.frames[0], 4), (self.fr_tabs, 3)):
                m = f.lay.contentsMargins()
                f.lay.setContentsMargins(min(m.left(), 8), top, min(m.right(), 8), 3)
        if self._mode == "margin" and self._tier_now == "short" and not getattr(self, "_tiny_now", False):
            m = self.fr_tabs.lay.contentsMargins()          # Atlas: the tabs stand under the double rule, not on it (fed-A-R6-02)
            self.fr_tabs.lay.setContentsMargins(m.left(), 24, m.right(), m.bottom())
        if phos:                                   # no empty line under a box's caption, 6 px inside its rules
            for f in self.frames[1 if getattr(self, "_tiny_now", False) else 0:]:      # (880x560: the list has no caption)
                f.lay.setContentsMargins(7, 23, 7, 7)

    def _picked(self, cur, _prev):
        if self.kept is not None:
            self.kept = None
            self.err.hide()
        self.detail.clear()
        self.detail.say("")
        if not cur.isValid():
            self._hint()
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
        for it_ in items:                       # a protocol's name with no value takes the whole line ("Internet P... version 4")
            if not it_.text(1):
                it_.setFirstColumnSpanned(True)
        if getattr(self, "mono_font", None) is not None:                 # Phosphor: one mono face, in every field
            it_ = QtWidgets.QTreeWidgetItemIterator(self.detail)
            while it_.value():
                for col_ in (0, 1):
                    it_.value().setFont(col_, self.mono_font)
                it_ += 1
        self._row_hints()
        self.detail.expandToDepth(0)
        self.detail.fit_names()
        self._raw = d.get("raw") or b""
        self.hex.show_bytes(self._raw)

    def _row_hints(self):
        """Field rows of 20 px in the smallest windows (four of them have to fit), 22 elsewhere."""
        size = QtCore.QSize(0, 20 if getattr(self, "_tiny_now", False) else 22)
        it = QtWidgets.QTreeWidgetItemIterator(self.detail)
        while it.value():
            it.value().setSizeHint(0, size)
            it += 1

    def _field_picked(self, cur, _prev):
        """A field is selected: its bytes are marked in the byte pane."""
        rng = cur.data(0, Qt.UserRole) if cur is not None else None
        sel = []
        if rng and getattr(self, "_raw", b""):
            off, ln = rng
            ln = max(1, int(ln))
            fmt = QtGui.QTextCharFormat()
            fmt.setBackground(QtGui.QColor(self.win.tok("accent")))
            fmt.setForeground(QtGui.QColor(self.win.tok("accent_fg")
                                           if self.win.tok("accent_fg")
                                           else "#ffffff"))
            per = self.hex.per
            asc = 3 * per + 7                   # offset, two spaces, the hex, two spaces: where the letters start
            for i in range(int(off), min(int(off) + ln, len(self._raw))):
                line, col = divmod(i, per)
                for base in (6 + 3 * col, asc + col):
                    start = line * (asc + per + 1) + base
                    cur_ = self.hex.textCursor()
                    cur_.setPosition(start)
                    cur_.setPosition(start + (2 if base < asc else 1),
                                     QtGui.QTextCursor.KeepAnchor)
                    es = QtWidgets.QTextEdit.ExtraSelection()
                    es.cursor, es.format = cur_, fmt
                    sel.append(es)
        self.hex.setExtraSelections(sel)

    @staticmethod
    def _dis_items(dis):
        """The core's Dissection (nodes of fields with children) as a
        tree; the same tree as Dissection.text(), which the Tk pane
        shows."""
        def said(v):
            """The generic words and the byte unit in the screen's
            language (lang-R5-02); protocol names stay as they are."""
            v = str(v)
            if v in ("yes", "no", "not checked"):
                return T(v)
            for word in ("(broadcast)", "(multicast)"):
                if v.endswith(word):
                    return v[:-len(word)] + "(%s)" % T(word[1:-1])
            return re.sub(r"\b(\d+) bytes\b",
                          lambda g: mw().format_size(int(g[1])) if int(g[1]) < 1000
                          else "%s %s" % (g[1], mw().format_size(1).split()[1]), v)

        def add(parent, fields):
            for f in fields:
                w = f"  ⚠ {f.warning}" if f.warning else ""
                name = str(f.name)          # "Source" the sender's address, not a news source
                it = QtWidgets.QTreeWidgetItem([T("Source address" if name == "Source" and mw().CURRENT_LOCALE != "en" else name),
                                                said(f.value) + w])
                it.setData(0, Qt.UserRole, (f.offset, f.length))
                it.setSizeHint(0, QtCore.QSize(0, 22))
                it.setToolTip(1, said(f.value))
                parent.addChild(it)
                add(it, f.children)
        out = []
        for n in dis.nodes:
            title = said(n.title)
            if title.startswith("Frame: "):
                title = qa.labelled(T("Frame"), title[7:])
            head = title + (f"  [{n.how}]" if n.how else "")
            if n.warning:
                head += f"  ⚠ {n.warning}"
            top = QtWidgets.QTreeWidgetItem([head, ""])
            top.setData(0, Qt.UserRole, (n.offset, n.length))
            top.setSizeHint(0, QtCore.QSize(0, 22))
            add(top, n.fields)
            out.append(top)
        return out

    def _show_selected(self):
        """The selected packet is on screen after a build or a new selection (M-083: #295 was chosen and out of view)."""
        i = self.table.currentIndex()
        if i.isValid() and self.table.selectionModel().isSelected(i):
            self.table.scrollTo(i)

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
        self.kept = None
        self.err.hide()
        self.model_.set_rows([])
        self.detail.clear()
        self.hex.clear()
        self._hint()
        self._count()


# ---------------------------------------------------------------------------
#  Security
# ---------------------------------------------------------------------------
def cm():
    import sys
    return sys.modules.get("mw_qt_tabs_tools_cards") or __import__(
        "mw_qt_tabs_tools_cards")


def finding_device(model, title):
    """The registry key of the device a Security finding is about, or None
    where the finding names none that is known (the newest first)."""
    reg = model.registry
    m = mw()
    is_ = lambda name: title in (name, T(name))       # noqa: E731  (the core writes its titles translated)

    def by_ip(ips):
        for ip in ips:
            for key, dev in list(reg.by_key.items()):
                if ip and dev.ip == ip:
                    return key
        return None

    if is_("Device identity checks (ARP)"):
        if len(reg.gw_macs | reg.gw_candidates) > 1:
            return by_ip([model.gateway_ip])
        return by_ip([ip for ip, macs in reg.ip_macs.items() if len(macs) > 1])
    if is_("Who is handing out addresses (DHCP)?"):
        return by_ip([ip for ip in sorted(model.dhcp_servers) if ip != model.gateway_ip])
    if is_("Who is doing your DNS lookups (finding website addresses)?"):
        return by_ip([ip for ip in model.dns.servers if ip != model.gateway_ip and m.is_private_ip(ip)])
    if is_("Unencrypted web traffic"):
        for f in sorted(model.flows.all_flows(), key=lambda f: -f.last_seen):
            if f.remote_port == 80 and f.device_key in reg.by_key:
                return f.device_key
    if is_("Other unencrypted protocols"):
        for aid in reversed(list(model.alerts.order)):
            a = model.alerts.alerts.get(aid)
            if a is not None and a.kind.startswith("cleartext") and "(HTTP)" not in a.reason and a.device_key in reg.by_key:
                return a.device_key
    if is_("Devices on your Wi-Fi"):
        return next((key for key, d in list(reg.by_key.items()) if d.type == "unknown" and not d.vendor), None)
    return None


@register_tab
class SecurityView(QtTab):
    """The Security check: the core's own page writer (SecurityTab.render
    and emit), its words and its folding, as cards in the look's own
    composition, worst first."""
    name = "security"

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(qa.note(T(
            "What MiniWireshark noticed, in plain words. Unusual is not "
            "the same as dangerous."), 720))
        bar = self.bar = toolbar(lay)
        seg = QtWidgets.QFrame()                # both states named, the current one lit (M-030, M-266): a "Less detail" button did not say which was on
        seg.setObjectName("segmented")
        sl = QtWidgets.QHBoxLayout(seg)
        sl.setContentsMargins(2, 2, 2, 2)
        sl.setSpacing(2)
        self.plain_btn = QtWidgets.QToolButton(text=T("Plain"))
        self.fold_btn = QtWidgets.QToolButton(text=T("Detailed"))
        for b, closed in ((self.plain_btn, True), (self.fold_btn, False)):
            b.setObjectName("segment")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.StrongFocus)
            b.clicked.connect(lambda _c=False, closed=closed: self.set_fold(closed))
            sl.addWidget(b)
        bar.addWidget(seg, essential=True)
        # the three reports are only in the classic window: one sentence names them beside the one button that goes there
        # (three buttons that could never be pressed read as broken, usr-beg-R3-01); Beginner has none of it
        self.away = QtWidgets.QWidget()
        away = QtWidgets.QHBoxLayout(self.away)
        away.setContentsMargins(0, 0, 0, 0)
        away.setSpacing(8)
        self.away_note = QtWidgets.QLabel(T("The list of what MiniWireshark sent and the privacy summary are in "
                                            "the classic window."))      # the router port check has its own card (uns-C-R5-05)
        self.away_note.setProperty("muted", True)
        self.away_note.setWordWrap(True)
        self.away_note.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)
        self.away_btn = QtWidgets.QPushButton(T("Open the classic window"))
        self.away_btn.clicked.connect(lambda *_: self.win.open_classic())
        away.addWidget(self.away_note, 100)       # its own width where there is room, wrapped where not
        away.addWidget(self.away_btn, 0, Qt.AlignVCenter)
        away.addStretch(1)
        lay.addWidget(self.away)
        self.text = sk().CardList(self.win, "securityList", "security")
        self.text.setAccessibleName(T("Security"))
        sk().attach_empty(self.win, self.text, "pending", T("Nothing to show"), "")
        lay.addWidget(self.text, 1)
        self.shim = None
        self._sig = None
        self.text.restyle()

    def first_focus(self):
        return self.text

    def controls(self):
        return [("security.classic", self.away_btn),
                ("security.plain", self.plain_btn),
                ("security.fold", self.fold_btn),
                ("security.text", self.text)]

    def set_fold(self, closed):
        self.win.set_fold("security", closed)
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
        self._reword(shim)
        return shim, fold.text

    def _reword(self, shim):
        """The core's words for its own window, made true here: no button is "above" to run the router check
        (uxp-C-R2-08), and a count reads as a count, never "1 device(s)" (fed-A-44)."""
        m = mw()
        n = sum(1 for d in self.model.registry.by_key.values() if d.type == "unknown" and not d.vendor)
        swaps = (("Not checked. Use “Check my router's port forwarding” above (Active Mode, on a network you "
                  "trust). It asks your router only, and every request appears in the ledger.",
                  T("Not checked. Open the classic window to run this check. It asks your router only, and every "
                    "request appears in the ledger.")),
                 (f"{n} device(s) couldn't be identified.",
                  T("1 device couldn't be identified.") if n == 1 else T("%d devices couldn't be identified.") % n))
        for old, new in swaps:
            for said in (old, m.translate_text(old)):
                shim.parts = [(t.replace(said, new), tags) for t, tags in shim.parts]

    def on_style(self):
        self._sig = None
        # Fiber: no box round the list; the room under its last whole card was a dead band inside it (usr-adv-12)
        self.text.setStyleSheet("QListView, QTreeView, QTableView { border:0; background:transparent; }"
                                if self.win.style_name() == "Fiber" else "")
        self.text.restyle()
        # the two terminal looks draw a plain button as words: this one is boxed, so it reads as a button
        self.away_btn.setStyleSheet("QPushButton { border:1px solid %s; min-height:26px; padding:0 10px; }" % self.win.tok("muted")
                                    if self.win.style_name() in ("Root", "Phosphor") else "")
        with gate():
            self.refresh()

    def refresh(self):
        if hasattr(self, "bar"):
            self.bar.set_beginner(bool(self.win.beginner_mode))
        self.away.setVisible(not self.win.beginner_mode)
        self.away_note.ensurePolished()
        self.away_note.setMaximumWidth(self.away_note.fontMetrics().horizontalAdvance(self.away_note.text()) + 8)
        shim, fold = self._page()
        closed = self.win.fold_closed("security")
        self.plain_btn.setChecked(closed)
        self.fold_btn.setChecked(not closed)
        self.fold_btn.setToolTip(fold.lstrip("\u25b8\u25be ") if closed else "")      # how much more there is
        cards = cm().parse(shim.parts, bool(self.win.beginner_mode), self.win.style_name() == "Root")
        for d in cards:                 # M-250: a finding about a device this page knows gets a button to it
            if d["sev"] in ("warning", "danger"):
                d["device"] = finding_device(self.model, d.get("key", d["raw"]))
        never = self.win.data_mode == "idle" and self.win.last_reading_age() is None
        if never:                       # nothing was ever read: no verdict about it (M-277)
            cards = []
        stt = self.win.overall_status()
        own = cm().counts(cards)
        own_n = own["danger"] + own["warning"]
        # the page states its own count, then how it relates to the one total
        head = (T("1 thing to look at here") if own_n == 1 else T("%d things to look at here") % own_n) \
            if own_n else T("Nothing to look at here")
        if never:
            head = T("Nothing checked yet")
        here = head
        other = stt.count - own_n                     # the rest of the overall count lives on other pages: say so, not "N in all"
        if stt.count and other > 0 and not never:
            n_al = getattr(stt, "n_alert", 0)          # "1 more" of what, and where? name the pages (uxp-A-R4-05)
            if n_al >= other:
                head += " · " + (T("1 more on the Alerts page") if other == 1 else T("%d more on the Alerts page") % other)
            elif not n_al:
                head += " · " + (T("1 more on the Health page") if other == 1 else T("%d more on the Health page") % other)
            else:
                head += " · " + T("%d more on the Alerts and Health pages") % other
        # the head's mark is this page's own result: an amber triangle beside "Nothing to look at here" said two things
        level = stt.level if never else "danger" if own["danger"] else "warn" if own["warning"] else "ok"
        if self.win._heads.get("security", ("", "", "", ""))[1:] != (head, level):      # the page head states the same count as the card under it, never the overall total beside it
            self.win.set_head("security", qa.split_emoji(self.win.tab_label("security"))[1], head, level)
        sig = (tuple(shim.parts), bool(self.win.beginner_mode), head,
               self.win.style_name(), tuple(d.get("device") for d in cards))
        if sig == self._sig:
            return
        self._sig = sig
        items = [dict(kind="hero", n=cm().counts(cards), headline=here,
                      cards=cards, noselect=True, a11y=here)] + cards if \
            cards else []
        bar = self.text.verticalScrollBar()
        y = bar.value()
        self.text.set_items(items)
        bar.setValue(y)
        sk().show_empty(self.text, not cards, "pending", T(
            "Nothing to show yet"), T("The checks appear here once "
                                      "MiniWireshark has watched for a "
                                      "moment."))

    def reset(self):
        self._sig = None


# ---------------------------------------------------------------------------
#  Sources (Advanced)
# ---------------------------------------------------------------------------
@register_tab
class SourcesView(QtTab):
    name = "sources"
    advanced = True

    ADD = (("Pi-hole", "Shows the lookups of every device on your network, "
            "not only this computer's. Read-only."),
           ("AdGuard Home", "Shows the lookups of every device on your "
            "network, not only this computer's. Read-only."))

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.intro = qa.note(T(
            "Where MiniWireshark's information comes from. What this "
            "computer sees itself is “Seen by this computer”; what a "
            "connected helper tells it is “Told by a helper”, shown beside "
            "it and never added to it."), 760)
        lay.addWidget(self.intro)
        self.tree = sk().CardList(self.win, "sourcesList", "sources")
        self.tree.setAccessibleName(T("Sources"))
        self.recon = QtWidgets.QTextBrowser()
        self.recon.setObjectName("sourcesRecon")
        self.recon.setAccessibleName(T("Reported vs observed"))
        self.recon.setFrameShape(QtWidgets.QFrame.NoFrame)      # the card is the frame: no box in a box
        self.recon.setStyleSheet("QTextBrowser { border:0; background:transparent; }")
        self.recon.document().setDocumentMargin(0)      # its words start under the card's heading (imp-C-R4-04)
        self.recon_frame = sk().cards().CardFrame(
            self.win, T("Reported vs observed"), self.recon)
        self.detail = _WantsHeight()
        self.detail.setObjectName("sourcesDetail")
        self.detail.setAccessibleName(T("About this source"))
        self.detail.setFrameShape(QtWidgets.QFrame.NoFrame)     # the card is the frame: no box in a box
        self.detail.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)     # as tall as its words: nothing to scroll, no line ending on a label
        self.detail.setStyleSheet("QTextBrowser { border:0; background:transparent; }")
        self.detail_frame = sk().cards().CardFrame(
            self.win, T("About this source"), self.detail)
        self.joins = hm().Joins(self)
        # no source editor in this window: one line under the list says where it is, with the way there (M-119)
        self.listbox = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(self.listbox)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(self.tree, 1)
        more = qa.FlowLayout(spacing=10)
        said_ = QtWidgets.QLabel(T("To add or change a source, open the classic window."))
        said_.setObjectName("muted")
        self.classic_btn = QtWidgets.QPushButton(T("Open the classic window"))
        self.classic_btn.setObjectName("helpAction")
        self.classic_btn.setToolTip(T("This window closes."))
        self.classic_btn.clicked.connect(lambda _c=False: self.win.open_classic())
        more.addWidget(self.classic_btn)
        more.addWidget(said_)
        self.below = QtWidgets.QLabel()         # a list that ends on a whole card looks finished: say how many are under it
        self.below.setObjectName("sourcesBelow")
        self.below.setStyleSheet("QLabel { font-weight:600; }")
        more.addWidget(self.below)
        self.below.hide()
        self.tree.verticalScrollBar().valueChanged.connect(lambda *_: self._more_below())
        self.tree.verticalScrollBar().rangeChanged.connect(lambda *_: QtCore.QTimer.singleShot(0, self._more_below))
        box.addLayout(more)
        box.addStretch(0)
        self.buttons = [self.classic_btn]
        self.parts = {"L": self.listbox, "R": self.recon_frame,
                      "D": self.detail_frame, "J": self.joins}
        self.stage = QtWidgets.QWidget()
        lay.addWidget(self.stage, 1)
        self._form = self._shape = None
        self.rows_ = []
        self.tree.selectionModel().currentChanged.connect(
            lambda *_: self._about())
        self._compose()
        self._sig = None
        self.tree.restyle()
        quiet_head(self, "Where each piece of information comes from.")

    def _compose(self):
        h = hm()
        st = self.win.style_name()
        form = st if st in h.SRC_FORMS else "Signal / Voltage"
        # a narrow Swiss page: the list takes the width, the check and the detail go under it (M-226)
        shape = "Swiss narrow" if form == "Swiss" and 0 < self.width() < 900 else form
        if form == "Root" and 0 < self.height() < 640:
            shape = "Root short"
        if form == "Atlas" and 0 < self.height() < 640:
            shape = "Atlas short"
        tiny = self.win.height() < 640
        if tiny:                # the list says each source's facts itself, so the "About" card gives way
            shape = "tiny stacked"      # their titles and words were cut beside the check (sizes-R4-04, sizes-R5-08)
        if tiny:            # before the layout runs: the tall window's floor held the list over its button for a frame (sizes-R5-05)
            self.tree.setMinimumHeight(min(60, self.tree.minimumHeight()))
        # Studio draws a card 12 px inside its frame: the register starts where the bus's card does (fed-B-16)
        # the list's cards and the pane beside them share a top edge (fed-B-16, fed-A-R4-05)
        top = {"Studio": 12, "Sleek": 6, "Atlas": 11, "Scope": 12, "Blueprint": 12, "Fiber": 4, "Swiss": 8 if shape == "Swiss" else 0}.get(form, 0)      # (imp-A-R5-03)
        self.listbox.layout().setContentsMargins(0, top, 0, 0)
        self.tree.setStyleSheet("QListView { border:0; background:transparent; }" if form == "Sleek" else "")      # no square box round round cards (imp-A-R4-07)
        # a window too short for both: the check is the list's last row, so the sources come first (sizes-R6-03)
        self.recon_frame.setVisible(shape != "tiny stacked")
        self.recon_frame.setMaximumHeight(16777215)
        if form != self._form or shape != self._shape:
            self._form, self._shape = form, shape
            h.compose(self.stage, self.parts, h.SRC_FORMS[shape])
            if getattr(self, "rows_", None):
                self._about()
        self.detail_frame.setVisible(form in h.SRC_ABOUT and not tiny)
        w = 0 if tiny else h.SRC_W.get(form, 0)
        self.recon_frame.setMinimumWidth(280 if shape in ("Swiss", "Atlas") else 0)      # "Reported vs observed" whole in fr/es
        self.detail_frame.setMinimumWidth(w or (280 if form == "Atlas" else 0))      # no word is broken in its values (imp-A-R6-01)
        self.detail_frame.setMaximumWidth(w or 16777215)
        c = sk().ctx(self.win)                  # the check reads in the look's own type, never a second system
        mono = form in ("Root", "Phosphor", "Scope", "Blueprint", "Signal / Voltage")
        f = c.mono(13) if mono else QtGui.QFont(QtWidgets.QApplication.font())      # the font object, not its family name: a stack's first family may not be installed
        if form == "Swiss":
            f.setPixelSize(13)
        self.recon.setFont(f)
        self.recon.document().setDefaultFont(f)
        self.recon.setStyleSheet("QTextBrowser { border:0; background:transparent; }")
        self.detail_frame.setMinimumHeight(150)         # its text scrolls: a short window shrinks the card, never lets it ride over the list
        self.joins.setVisible(form == "Fiber" and not tiny)

    def _about(self):
        """The selected source in plain words (Sleek's right-hand pane)."""
        face = mono_face(self).replace('"', "'")       # rich text takes no face from the style sheet
        div = f'<div style="font-size:15px; {face}">'
        i = self.tree.currentIndex()
        rows = getattr(self, "rows_", [])
        if not rows:
            self.detail.setHtml("")
            return
        d = rows[i.row()] if i.isValid() and i.row() < len(rows) else rows[0]
        if d.get("kind") == "add":
            self.detail.setHtml(
                f"{div}<h3>{qa.QtInspector._esc(d['name'])}</h3>"
                f"<p>{qa.QtInspector._esc(d['gives'])}</p><p style='color:{self.win.tok('muted_fg')}'>"
                + qa.QtInspector._esc(T("To add or change a source, open the classic window.")) + "</p></div>")
            return
        esc = qa.QtInspector._esc
        ln = [(T("Gives"), d.get("gives", "")), (T("Evidence"), d.get("evidence", "")),
              (T("Status"), d.get("status", "")), (T("Updated"), d.get("updated", "")),
              (T("Details"), d.get("details", ""))]
        said = (T("MiniWireshark sees this itself, so it is shown as fact.")
                if d.get("observed") else
                T("A helper told us this. It is shown beside what this computer sees, never added to it."))
        brk, gap = ("&nbsp; ", 1) if self._form == "Root" else ("<br>", 10)     # a man page: a fact a line, and it all fits (M-186, imp-C-13)
        if self._shape == "Swiss narrow":       # beside the check, three facts to a line: nothing to scroll (uns-A-R2-11)
            cells = [f"<td width='33%' style='padding:0 8px 6px 0'><span style='color:{self.win.tok('muted_fg')}'>{esc(k)}"
                     f"</span><br><b>{esc(str(v))}</b></td>" for k, v in ln if v and v != "\u2014"]
            self.detail.setHtml(f"<div style='{face}'><b style='font-size:15px'>{esc(d.get('name', ''))}</b>"
                                "<table width='100%' cellspacing='0' cellpadding='0'>"
                                + "".join("<tr>%s</tr>" % "".join(cells[i:i + 3]) for i in range(0, len(cells), 3))
                                + "</table></div>")
            return
        short = self._form == "Atlas" and 0 < self.height() < 640     # a short plate: a fact a line, nothing to scroll (uns-A-R2-11)
        if short:       # ...label and value in two columns: run together, the value wrapped back under the label (fed-A-R5-04)
            rows_html = "".join(f"<tr><td style='padding:0 10px 3px 0; color:{self.win.tok('muted_fg')}'>{esc(k)}</td>"
                                f"<td style='padding:0 0 3px 0'><b>{esc(str(v))}</b></td></tr>" for k, v in ln if v and v != "\u2014")
            self.detail.setHtml(f"{div}<p style='margin:0 0 4px 0'><b>{esc(d.get('name', ''))}</b></p>"
                                f"<table cellspacing='0' cellpadding='0'>{rows_html}</table>"
                                f"<p style='color:{self.win.tok('muted_fg')}'>{esc(said)}</p></div>")
            return
        wide = max(len(k) for k, _v in ln)
        pad = (lambda k: "&nbsp;" * (wide - len(k))) if self._form == "Root" else (lambda k: "")     # a mono page: values in one column (imp-C-R3-07)
        body = "".join(f"<p style='margin:0 0 {gap}px 0'><span style='color:{self.win.tok('muted_fg')}'>"
                       f"{esc(k)}</span>{pad(k)}{brk}<b>{esc(str(v))}</b></p>" for k, v in ln if v and v != "—")
        head = f"<h3>{esc(d.get('name', ''))}</h3>"
        self.detail.setHtml(f"{div}{head}{body}"
                            f"<p style='color:{self.win.tok('muted_fg')}'>{esc(said)}</p></div>")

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
        seen, told = T("Seen by this computer"), T("Told by a helper")
        out = [dict(name=tr("This computer's network card"),
                    gives=tr("Packets on the wire"), evidence=seen,
                    observed=True,
                    status=tr({"live": "Watching", "idle": "Stopped",
                               "offline": "Reading a file, not live",
                               "session": "Saved session, not live",
                               "demo": "Demo data"}.get(mode, mode)),
                    live=mode in ("live", "demo"), demo=mode == "demo",
                    updated=T("now") if mode in ("live", "demo") else "—",
                    details=tr(m.VANTAGE_TEXT.get(v, ("",))[0]))]
        pm = app.procmap
        bits = []
        if pm.available:
            bits.append(T("Which programs use the network") + (" (" + T("some need admin") + ")"
                                            if pm.needs_admin else ""))
        out.append(dict(
            name=tr("This computer's operating system"),
            gives=tr("Programs, listening ports, ARP cache, Wi-Fi"),
            evidence=seen, observed=True,
            status=tr("Available") if bits else "—", live=bool(bits),
            updated=m.fmt_clock(pm.at) if pm.at else "—",
            details=", ".join(bits) or T("Needs live capture") + (
                "" if pm.available else " " + T("and the optional psutil "
                                                "component"))))
        for sp in m.connector_specs(app.config.get("connectors.list", [])):
            kind = m.CONNECTOR_KINDS.get(sp.get("kind"))
            paused = not sp.get("enabled", True)
            out.append(dict(
                name=f"{sp.get('name') or (kind.title if kind else '?')} — "
                     f"{sp.get('url', '')}",
                gives=tr("Lookups and device names of every client"),
                evidence=told, observed=False, live=False,
                status=tr("Paused") if paused
                else T("Not asked from this window yet"),
                updated="—", details=""))
        if len(out) <= 2:                       # no helper yet: the two kinds, as records waiting to be filled
            for nm, why in self.ADD:
                out.append(dict(kind="add", name=nm, gives=T(why),
                                evidence="", status=T("Not connected"), updated="—",
                                details="", observed=False, live=False, first_add=nm == self.ADD[0][0]))
        for d in out:
            d["a11y"] = "%s: %s, %s" % (d["name"], d["evidence"], d["status"])
            d["tip"] = d["details"] or d["gives"]
        return out

    def refresh(self):
        if hasattr(self, "bar"):
            self.bar.set_beginner(bool(self.win.beginner_mode))
        rows = self.rows()
        text = mw().translate_lines(self.win.reconciliation_text())
        sig = (tuple(tuple(r.items()) for r in rows), text,
               self.win.style_name(), self._shape)
        if sig == self._sig:
            return
        self._sig = sig
        self.rows_ = rows
        note = [dict(kind="note", text=text, name=T("Reported vs observed"), a11y=text, tip="")]
        self.tree.set_items(rows + (note if self._shape == "tiny stacked" else []))
        self._about()
        self.recon.setPlainText(text)
        self._fit()

    def _fit(self):
        n = self.tree.pm.rowCount()
        h = sum(self.tree.item_h(it) for it in self.tree.pm.items)
        full = h + self.tree.head_h() + 4 if n else 60
        first = self.tree.item_h(self.tree.pm.items[0]) if n else 60
        self.tree.setMaximumHeight(full)                    # whole rows when there is room, a scrolling list (never a panel riding over it) when there is not
        # every source on screen: the list is only squeezed when it would take over half the page (the detail card scrolls first)
        least = min(full, 2 * first + self.tree.head_h() + 4)
        if self._form in ("Phosphor", "Blueprint"):     # stacked: the list takes what the check under it leaves (fed-C-R5-02, hal-B-R5-03)
            room = self.stage.height() - self.recon_frame.sizeHint().height() - 46
            least = max(first + self.tree.head_h() + 4, min(full, room))
        self.tree.setMinimumHeight(full if self.height() >= 480 and full <= self.height() * .45 else least)
        if self.win.height() < 640:         # the list scrolls in what is left: its button never lies over it
            self.tree.setMinimumHeight(min(full, 60))
        self.tree.want_h = full
        self.tree.updateGeometry()
        lay = self.listbox.layout()         # now, not one event later: a list kept at its tall height ran over its button (sizes-R5-05)
        lay.invalidate()
        lay.activate()
        doc = self.recon.document()
        doc.setTextWidth(self.recon.viewport().width() or 800)
        need = min(220, int(doc.size().height()) + 14)
        self.recon.setMinimumHeight(0)
        self.recon_frame.setMinimumHeight(0)
        self.recon.setFixedHeight(need)
        # Sleek's side card ends after its words, at the top of the column (brutal-R2-16: a full-height card held three lines)
        self.recon_frame.setMaximumHeight(self.recon_frame.sizeHint().height() if self._form == "Sleek" else 16777215)
        dd = self.detail.document()                 # the About card is as tall as its words, never a tall empty box
        dd.setTextWidth(self.detail.viewport().width() or 360)
        cap = 460
        dh = min(cap, int(dd.size().height()) + 28)
        self.detail.setMaximumHeight(dh)
        if self.detail.want_h != dh:           # its natural height when there is room (sizeHint)
            self.detail.want_h = dh
            self.detail.updateGeometry()
        self.detail.setMinimumHeight(0)       # a short window gives it less than its words: it then ends on a whole paragraph and scrolls (_snap_about)
        m = self.detail_frame.layout().contentsMargins()
        self.detail_frame.setMaximumHeight(dh + m.top() + m.bottom() + 8)
        self.joins.update()
        QtCore.QTimer.singleShot(0, self._snap_about)
        QtCore.QTimer.singleShot(120, self._snap_about)
        QtCore.QTimer.singleShot(400, self._snap_about)     # (a look that stacks three parts settles later: a line stayed sliced)

    def _more_below(self):
        t = self.tree
        h = t.viewport().height()
        n = sum(1 for r in range(t.pm.rowCount()) if t.visualRect(t.pm.index(r, 0)).bottom() > h + 1)
        self.below.setText(T("%d more below") % n + "  \u2193" if n else "")
        self.below.setVisible(bool(n))

    def _snap_about(self):
        """The About card never slices a line (Atlas at 1024 px cut 'Status / Demo data' at the card's border): if the card holds less than its
        text it ends on the last whole paragraph that fits and scrolls the rest, with its scroll bar showing."""
        self._more_below()
        d = self.detail
        if not d.isVisible():
            return
        if self._form == "Studio" and self.recon_frame.isVisible():
            # the left bus starts with the register and ends with the check under it (imp-B-R2-02, M-115)
            h = self.recon_frame.mapTo(self.stage, QtCore.QPoint(0, self.recon_frame.height())).y()
            if h > 150:
                d.setMaximumHeight(16777215)
                self.detail_frame.setMaximumHeight(h)
                self.detail_frame.setMinimumHeight(h)
                self.detail_frame.layout().activate()
        d.setViewportMargins(0, 0, 0, 0)
        if d.viewport().height() < 30:
            return
        doc = d.document()
        doc.setTextWidth(d.viewport().width())
        d.verticalScrollBar().setValue(0)
        vp, total = d.viewport().height(), doc.size().height()
        if self._form == "Swiss" and 0 < total - vp <= 24:      # a line short: the list above gives it, nothing scrolls (uns-A-R2-11)
            d.setMinimumHeight(int(total + .999) + d.height() - vp)
            return
        if total <= vp + 1:
            d.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            return
        lay, best, blk = doc.documentLayout(), 0.0, doc.begin()
        while blk.isValid():
            r = lay.blockBoundingRect(blk)
            if r.bottom() <= vp + 0.5:
                best = r.bottom()
            blk = blk.next()
        d.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        if best > 40:
            d.setViewportMargins(0, 0, 0, max(0, int(vp - best - 2)))      # the visible part ends on a whole paragraph, the card keeps its height

    def on_style(self):
        face = mono_face(self)                                  # the terminal looks: one voice on the whole page (imp-C-02, imp-C-13)
        self.intro.setStyleSheet("QLabel { %s }" % face if face else "")
        self.detail.setStyleSheet("QTextBrowser { border:0; background:transparent; %s }" % face)
        self._compose()
        self.tree.restyle()
        for fr in [self.recon_frame, self.detail_frame]:
            fr.restyle()
        self._sig = None

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._compose()
        QtCore.QTimer.singleShot(0, self._fit)
        QtCore.QTimer.singleShot(80, self._fit)         # once the columns have settled: the words are measured at their final width

    def showEvent(self, ev):
        super().showEvent(ev)
        QtCore.QTimer.singleShot(80, self._fit)

    def reset(self):
        self._sig = None


# ---------------------------------------------------------------------------
#  Help / About
# ---------------------------------------------------------------------------
def hm():
    import sys
    return sys.modules.get("mw_qt_tabs_tools_help") or __import__(
        "mw_qt_tabs_tools_help")


@register_tab
class HelpView(QtTab):
    name = "help"

    QUICK = (
        ("My Wi-Fi feels slow",
         "Find out which device is using the connection.",
         "Slow Wi-Fi is usually one device using most of the connection. "
         "The Devices list shows who is using the most right now: a phone "
         "or TV updating, a computer backing up, a video call. Open that "
         "device for details.",
         (("Show me the devices", "devices"),)),
        ("Is that device mine?",
         "Names, makers and when each device joined.",
         "Every device on your network is listed with its name and its "
         "maker. A name you do not recognise is worth a look: open it to "
         "see its maker and when it joined, then give it a name you will "
         "remember. Unusual is not the same as dangerous.",
         (("Show me the devices", "devices"),)),
        ("Is someone on my network?",
         "New devices are announced as they join.",
         "A new device is announced in Alerts the first time it joins. If "
         "you see one you do not know, open it to see its maker and the "
         "time it joined. If it still looks wrong, change your Wi-Fi "
         "password in your router's settings.",
         (("Show me the alerts", "alerts"),)),
    )

    def build(self):
        m = mw()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)          # the last row never sits on the footer
        lay.setSpacing(10)
        head = self.ver = QtWidgets.QLabel(f"MiniWireshark {m.SCRIPT_VERSION}")
        head.setObjectName("muted")
        bar = self.bar = toolbar(lay)
        bar.addWidget(head)
        self.demo_btn = QtWidgets.QPushButton(T("Demo Mode"))
        self.demo_btn.clicked.connect(self.win.toggle_demo)
        bar.addWidget(self.demo_btn)
        self.folder_btn = QtWidgets.QPushButton(T("Open data folder"))
        self.folder_btn.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(str(m.PATHS.data))))
        self.logs_btn = QtWidgets.QPushButton(T("Open logs"))
        self.logs_btn.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl.fromLocalFile(str(m.PATHS.logs))))
        self.folder_btn.setObjectName("helpAction")
        self.logs_btn.setObjectName("helpAction")
        # the three questions people actually ask
        self.cards = QtWidgets.QWidget()
        cl = QtWidgets.QHBoxLayout(self.cards)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(12)
        self.quick_cards = []
        for i, (title, line, _body, _show) in enumerate(self.QUICK):
            card = hm().QuickCard(self.win, T(title), T(line))
            card.clicked.connect(lambda _b=False, i=i: self.open_topic(
                self.QUICK[i][0]))
            cl.addWidget(card, 1)
            self.quick_cards.append(card)
        for card in self.quick_cards:
            card.peers = self.quick_cards
        cl.addStretch(0)
        for i, card in enumerate(self.quick_cards):
            card.idx = i + 1
        self.stage = QtWidgets.QWidget()            # the look arranges the parts in here
        lay.addWidget(self.stage, 1)
        left = QtWidgets.QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        self.q = QtWidgets.QLineEdit()
        self.q.setAccessibleName(T("Search help"))
        self.q.setPlaceholderText(T("Search help"))
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(lambda _t: self.refill())
        self.q.returnPressed.connect(self._open_first)
        left.addWidget(self.q)
        self.list = hm().make_toc(self.win)
        self.list.setAccessibleName(T("Help topics"))
        self.list.setObjectName("helpTopics")
        left.addWidget(self.list, 1)
        lw = self.toc_part = QtWidgets.QWidget()
        lw.setLayout(left)
        col = QtWidgets.QVBoxLayout()
        col.setContentsMargins(8, 0, 0, 0)
        self.text = _WantsHeight()              # it asks for its words' height, or the buttons' flow layout gave it 192 px
        self.text.setObjectName("helpText")
        self._scrolled = False                  # has the person scrolled this article? Until then it stays at its top
        bar = self.text.verticalScrollBar()
        bar.actionTriggered.connect(lambda _a: setattr(self, "_scrolled", True))
        bar.valueChanged.connect(lambda v: v and not self._scrolled and QtCore.QTimer.singleShot(0, self._top_of_article))
        self.text.setAccessibleName(T("Help article"))
        self.text.document().setDocumentMargin(20)
        self.text.setLineWrapMode(QtWidgets.QTextEdit.WidgetWidth)
        self.text.setWordWrapMode(
            QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text.setOpenLinks(False)
        col.addWidget(self.text, 100)
        # the article is as tall as its text (up to the page): its buttons follow it, no blank card below
        self.text.document().documentLayout().documentSizeChanged.connect(self._fit_text)
        self.show_bar = qa.FlowLayout(spacing=8)       # buttons wrap; none is ever narrower than its words (M-218)
        self.show_bar.setContentsMargins(20, 0, 0, 0)
        col.addLayout(self.show_bar)
        tr = self.trouble = qa.FlowLayout(spacing=8)
        tr.setContentsMargins(20, 0, 0, 0)
        trl = QtWidgets.QLabel(qa.labelled(T("Troubleshooting")))
        trl.setObjectName("muted")
        tr.addWidget(trl)
        tr.addWidget(self.folder_btn)
        tr.addWidget(self.logs_btn)
        self.trouble_btn = QtWidgets.QPushButton(T("More"))     # Beginner: the two support actions fold under one button (M-109)
        self.trouble_btn.setObjectName("helpAction")
        menu = QtWidgets.QMenu(self.trouble_btn)
        menu.addAction(T("Open data folder"), self.folder_btn.click)
        menu.addAction(T("Open logs"), self.logs_btn.click)
        self.trouble_btn.setMenu(menu)
        tr.addWidget(self.trouble_btn)
        col.addLayout(tr)
        self.trouble_label = trl
        col.addStretch(1)
        holder = self.art_part = QtWidgets.QWidget()
        holder.setLayout(col)
        self.parts = {"Q": self.cards, "T": lw, "A": holder}
        self.topic = None
        self._show = {}
        self.list.restyle()
        self.list.selectionModel().currentChanged.connect(self._picked)
        self._form = None
        self._compose()
        self.refill()
        self.open_topic("Start here")
        quiet_head(self, "Plain answers, and how to read each screen.")

    def _compose(self):
        """Each look arranges questions, index and article its own way."""
        h = hm()
        st = self.win.style_name()
        form = st if st in h.HELP_FORMS else "Sleek"
        if form != self._form:
            self._form = self._shape = form
            h.compose(self.stage, self.parts, h.HELP_FORMS[form])
            QtCore.QTimer.singleShot(0, self._swiss_shape)
        qf = h.HELP_Q.get(form, "card")
        cl = self.cards.layout()
        across = qf in ("card", "tile", "pill", "node", "strip", "ask")
        across = across and form != "Studio"
        cl.setDirection(QtWidgets.QBoxLayout.LeftToRight if across
                        else QtWidgets.QBoxLayout.TopToBottom)
        cl.setSpacing(12 if across else {"Studio": 4, "Phosphor": 8}.get(form, 0))     # (uxp-C-R5-06)
        for card in self.quick_cards:
            card.compact = form == "Studio"          # preset keys: the question alone
            card.set_form(qf)
        self.cards.setMinimumHeight(0)          # (Swiss short's floor stayed on every look chosen after it and took the article's room)
        self.art_part.setMinimumWidth(0)
        self._toc_size()
        self.art_part.setMaximumWidth({"": 1120, "Sleek": 680, "Atlas": 760, "Swiss": 760, "Scope": 828}.get(form, 820))      # a readable measure
        self._wrap_article()
        # the questions, the index and the article are one block with one pair of edges, in the middle of a wide page
        # (imp-B-R2-09, hal-A-R2-05)
        block = {"Sleek": 1012, "Scope": 1090, "Signal / Voltage": 1136, "Atlas": 1124, "Blueprint": 1112, "Studio": 1084}
        self._block = block.get(form, 0)
        self._centre()
        self.art_part.layout().setContentsMargins(0, 0, 0, 0)      # one left edge with the questions over it (hal-C-14, imp-B-R4-03)
        if form == "Fiber":
            self.cards.setFixedWidth(250)
        else:
            self.cards.setMinimumWidth(0)
            self.cards.setMaximumWidth(1120 if form == "" else 16777215)

    def _centre(self):
        extra = max(0, self.width() - self._block) if getattr(self, "_block", 0) else 0
        left = extra // 2
        if getattr(self, "_form", "") == "Root" and self.win.width() >= 1024:      # one left edge: the column and the page beside it
            left, extra = 0, max(0, self.width() - 300 - 16 - 820)
        self.stage.setContentsMargins(left, 0, extra - left, 0)
        # the smallest window: the version line and its Demo button (both said at the foot too) give the article their row
        self.bar.setVisible(not self._tiny())

    def _wrap_article(self):
        """Lines of about 70 characters where the look's article box is wider than that (M-104, M-164); returns the width."""
        w, m = self.text.viewport().width(), hm().HELP_MEASURE.get(self._form)
        short = self._form == "Signal / Voltage" and self.win.height() < 760       # there the second paragraph must stay on screen
        if not m or w <= m or short:        # a narrower box wraps at its own width
            self.text.setLineWrapMode(QtWidgets.QTextEdit.WidgetWidth)
            return w
        self.text.setLineWrapMode(QtWidgets.QTextEdit.FixedPixelWidth)
        self.text.setLineWrapColumnOrWidth(m)
        return m

    def _toc_size(self):
        h, form = hm(), self._form
        big = 16777215
        tw = h.HELP_T.get(form, 268)
        t = self.toc_part
        t.setMinimumWidth(0)
        t.setMaximumWidth(big)
        t.setMinimumHeight(0)
        t.setMaximumHeight(big)
        if self._tiny():
            tw = min(tw or 240, 240)
        if form == "Root":
            t.setMaximumHeight(210)
            t.setMinimumHeight(88)             # a short window: the topic list scrolls, never covers the article
            QtCore.QTimer.singleShot(0, self._fit_root)
        else:
            self.list.setMinimumHeight(0)
            self.list.setMaximumHeight(big)
            t.setFixedWidth(tw)

    def _root_cards(self):
        """Root shows the three questions as lines above the list in Advanced; in Beginner the list's own first group carries them (one place, five rows)."""
        return self.win.style_name() == "Root" and not self.win.beginner_mode and not self._tiny()

    def _tiny(self):
        """The smallest windows (880x560 is allowed): the article needs the whole page (sizes-R3-04)."""
        return self.win.height() < 640

    def _sync_cards(self):
        want = not self._tiny() and not (self.win.style_name() == "Root" and self.win.beginner_mode)
        if self.cards.isHidden() == want:        # hidden cards' questions are listed with the topics (refill)
            self.cards.setVisible(want)
            self.refill()
            QtCore.QTimer.singleShot(0, self._fit_root)
            QtCore.QTimer.singleShot(150, self._fit_root)

    def _fit_text(self, size=None):
        self._support_buttons()
        self._sync_cards()
        margin = 8 if self._tiny() or self._tight else 14 if self._form == "Atlas" and self.win.height() < 760 else 20
        if self.text.document().documentMargin() != margin:
            self.text.document().setDocumentMargin(margin)
        QtCore.QTimer.singleShot(0, self._swiss_shape)     # (composing inside the article's layout signal left two compositions on top of each other)
        self._sleek_reader()
        doc = self.text.document()
        w = self._wrap_article()
        if w > 100 and abs(doc.textWidth() - w) > 1:
            doc.setTextWidth(w)
        want = max(150, int(doc.size().height()) + 36)
        self.text.setMaximumHeight(want)
        if want != self.text.want_h:
            self.text.want_h = want
            self.text.updateGeometry()
        self._fit_root()
        QtCore.QTimer.singleShot(0, self._short_window)     # (not here: this can run inside the article's own layout signal)
        QtCore.QTimer.singleShot(0, self._top_of_article)

    _tight = False          # Swiss in the smallest window: see _swiss_shape

    def _support_buttons(self):
        """Beginner, and a window too small for them: the two support actions fold under one button."""
        fold = bool(self.win.beginner_mode) or self._tight or self._tiny()
        for b, shown in ((self.folder_btn, not fold), (self.logs_btn, not fold), (self.trouble_btn, fold)):
            b.setVisible(shown)
        # the smallest window: "More" stands beside the Show me buttons, not on a row of its own
        self.trouble_label.setVisible(not self._tiny())
        home, other = (self.show_bar, self.trouble) if self._tiny() else (self.trouble, self.show_bar)
        if other.indexOf(self.trouble_btn) >= 0:
            other.takeAt(other.indexOf(self.trouble_btn))
            home.addWidget(self.trouble_btn)
            self.art_part.updateGeometry()

    def _top_of_article(self):
        """In a pane squeezed for a moment (a look or size change) Qt scrolls to keep its cursor in view; no one did,
        and the whole-paragraph snap leaves scrolled text alone, cut at the old height."""
        sb = self.text.verticalScrollBar()
        if not self._scrolled and sb.value():
            sb.setValue(0)
        snap = self.text.findChild(qa.TextSnap)
        if snap is not None and sb.value() == 0:
            snap.soon()

    STACKED = ("", "Sleek", "Signal / Voltage", "Atlas", "Scope", "Blueprint", "Root")   # the questions stand over the article

    def _article_need(self):
        """The article's height up to the end of its first real paragraph (the title alone is no article)."""
        doc = self.text.document()
        lay, blk = doc.documentLayout(), doc.begin()
        while blk.isValid():
            if len(blk.text()) > 60:
                return int(lay.blockBoundingRect(blk).bottom()) + 24
            blk = blk.next()
        return 200

    def _short_window(self):
        """When the questions, a readable article and its buttons do not fit one column, the questions close up to
        their titles (and Root puts its topic list beside the page): the article never shows its title alone."""
        if self._form == "Phosphor" and self.stage.height():      # hal-C-R4-01: four topics showed under three tall answers
            short = self.stage.height() < 560
            if short != self.quick_cards[0].compact:
                for card in self.quick_cards:
                    card.compact = short
                for card in self.quick_cards:
                    card.set_form(card.form)
            return
        if self._form not in self.STACKED or not self.stage.height() or self.text.width() < 100:
            return
        cards = self.quick_cards
        was = cards[0].compact
        for card in cards:
            card.compact = False
        full = [card._need() or card.height() for card in cards]
        for card in cards:
            card.compact = was
        width = max(200, self.art_part.width() - 8)
        buttons = self.show_bar.heightForWidth(width) + self.trouble.heightForWidth(width) + 16
        qh = sum(full) if self._form == "Root" else max(full)
        if self._form == "Root":                # the topic list stands between: the search field, a heading and six topics
            rows = sum(self.list.item_h(it) for it in self.list.pm.items[:7]) + self.q.sizeHint().height() + 14
            qh = (sum(full) if self._root_cards() else 0) + rows
        room = self.stage.height() - qh - 14 - buttons
        short = room < self._article_need()
        whole = int(self.text.document().size().height()) + 4
        if not short and self._form == "Atlas" and room < whole:     # closing the questions up shows the whole article (hal-A-R5-02)
            for card in cards:
                card.compact = True
            small = [card._need() or card.height() for card in cards]
            for card in cards:
                card.compact = was
            short = room + qh - max(small) >= whole
        want = "Root short" if self._form == "Root" and (short or self.win.width() >= 1024) else self._form
        if want != self._shape:
            self._shape = want
            h = hm()
            h.compose(self.stage, self.parts, h.HELP_FORMS[want])
            self._toc_size()
        if short != was:
            for card in cards:
                card.compact = short
            for card in cards:
                card.set_form(card.form)

    def _sleek_reader(self):
        """Sleek (M-017): a reader 720 px wide at most, the plain topic list right beside it, no frame round either."""
        sleek = self._form == "Sleek"
        for w in (self.cards, self.art_part):
            if sleek and self.stage.width() > 0:
                w.setFixedWidth(max(420, min(720, self.stage.contentsRect().width() - 268 - 24)))
            elif self._form not in ("", "Fiber", "Root"):
                w.setMinimumWidth(0)
                if w is self.cards:
                    w.setMaximumWidth(16777215)
        bare = "border:0; background:transparent;" if sleek else ""
        for w, sel in ((self.text, "QTextBrowser"), (self.list, "QAbstractScrollArea")):
            want = "%s { %s }" % (sel, bare) if bare else ""
            if self._form == "Atlas" and w is self.text:
                want = "QTextBrowser { padding-bottom:10px; }"          # the last line clears the plate's rule (hal-A-R4-05)
            if w.styleSheet() != want:
                w.setStyleSheet(want)

    def _swiss_shape(self):
        """A short Swiss window: the three questions move over the topic list, so the article keeps the whole column
        (it showed its title and nothing else at 1024x700)."""
        if self._form != "Swiss" or not self.stage.height():
            if self._tight:
                self._tight = False
                self.text.document().setDocumentMargin(20)
                self._support_buttons()
            return
        want = "Swiss short" if self.stage.height() < 560 else "Swiss"
        # over the index the questions keep their full height; the index is what scrolls
        self.cards.setMinimumHeight(sum(c.height() for c in self.quick_cards))      # (in the tall shape too: two ran into each other)
        if want != self._shape:
            self._shape = want
            h = hm()
            h.compose(self.stage, self.parts, h.HELP_FORMS[want])
        # a small window: the index gives up width, so the buttons stand two to a line and the article keeps its height
        tw = min(hm().HELP_T["Swiss"], 240 if self._tiny() else 9999)
        if want == "Swiss short":
            tw = min(tw, max(220, int(self.stage.width() * .4)))
        if self.toc_part.width() != tw or self.toc_part.maximumWidth() != tw:
            self.toc_part.setFixedWidth(tw)
        # the smallest window, in a language with long button words: the first paragraph and two rows of buttons under it
        # do not fit, so the support actions fold and the article's margin closes up
        doc = self.text.document()
        need = self._article_need() + 2 * (20 - doc.documentMargin())      # as with the wide margin, so it cannot flip back
        width = max(200, self.art_part.width() - 8)
        row = self.folder_btn.sizeHint().height()
        tight = want == "Swiss short" and self.stage.height() < need + self.show_bar.heightForWidth(width) + 2 * row + 8
        if tight != self._tight:
            self._tight = tight
            doc.setDocumentMargin(8 if tight else 20)
            self._support_buttons()
            QtCore.QTimer.singleShot(0, self._fit_text)

    ROOT_TEXT_MIN = 64          # about three lines of the article, which scrolls

    def _fit_root(self):
        """Root stacks questions, topic list and article in one column that cannot scroll (M-190). The buttons under the
        article keep their place, the article scrolls in what is left, and the topic list takes at most 40 % of the height,
        in whole rows, never ending on a heading whose items are scrolled out of sight."""
        if self._form != "Root" or not self.stage.height():
            return
        t, lst = self.toc_part, self.list
        H = self.stage.height()
        if self._shape == "Root short":
            for card in self.quick_cards:
                card.setFixedHeight(24)
            lst.setMinimumHeight(0)
            lst.setMaximumHeight(16777215)
            t.setMinimumHeight(0)
            t.setMaximumHeight(16777215)
            t.setFixedWidth(240 if self._tiny() else 300)
            self.text.setMinimumHeight(self.ROOT_TEXT_MIN)
            return
        t.setMinimumWidth(0)
        t.setMaximumWidth(16777215)
        short = H < 560                                  # a 768 px laptop too: the page's text comes before the spacing
        for card in self.quick_cards:           # a short window: the three questions close up
            card.setFixedHeight(24 if short else 38)
        width = max(200, self.art_part.width() - 8)
        buttons = self.show_bar.heightForWidth(width) + self.trouble.heightForWidth(width)
        # the article keeps its first paragraph whole (NAME and DESCRIPTION alone were an empty page); the list gives way
        need = max(self.ROOT_TEXT_MIN, self._article_need() + 2 * self.text.frameWidth())
        lay = self.stage.layout()
        gaps = lay.spacing() * 2 if lay is not None else 12
        left = t.layout()
        fw = lst.frameWidth() * 2 if hasattr(lst, "frameWidth") else 0
        head = self.q.sizeHint().height() + (left.spacing() if left is not None and left.spacing() > 0 else 6)
        over = (self.cards.sizeHint().height() if self.cards.isVisibleTo(self) else 0) + buttons + gaps + head + fw + 12
        room = H - over - need
        items = lst.pm.items
        budget = min(room, int(H * (.3 if short else .4)) - head - fw, 320 if self.win.beginner_mode else 180)
        # what the whole article leaves free under it is the list's too (hal-C-17)
        budget = max(budget, H - over - max(need, self.text.want_h))
        rows, used = 0, 0
        for i, it in enumerate(items):
            h = lst.item_h(it)
            if used + h > budget:
                break
            used += h
            rows = i + 1
        while rows and items[rows - 1].get("cap"):      # never end on a heading with no item under it
            rows -= 1
            used -= lst.item_h(items[rows])
        if rows < min(2, len(items)):                   # never less than a heading and one topic
            used = sum(lst.item_h(it) for it in items[:2])
        lst.setMinimumHeight(used + fw)
        lst.setMaximumHeight(used + fw)
        t.setMinimumHeight(0)
        t.setMaximumHeight(16777215)
        self.text.setMinimumHeight(max(self.ROOT_TEXT_MIN, min(need, H - over - used)))

    def showEvent(self, ev):
        super().showEvent(ev)
        QtCore.QTimer.singleShot(0, self._fit_text)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._form and self._tiny() != getattr(self, "_tiny_was", False):
            self._tiny_was = self._tiny()
            self._toc_size()
        self._centre()
        QtCore.QTimer.singleShot(0, self._fit_text)

    def first_focus(self):
        return self.list

    def controls(self):
        support = [("help.support", self.trouble_btn)] if self.win.beginner_mode else \
            [("help.data", self.folder_btn), ("help.logs", self.logs_btn)]
        return [("help.demo", self.demo_btn), *support, ("help.search", self.q),
                ("help.topics", self.list), ("help.text", self.text)]

    BEGINNER_NAMES = {"Evidence marks": "What the marks mean",
                      "Quiet and Active": "How closely it watches",
                      "Full Power": "Watching in more detail",
                      "Devices and the Inspector": "Your devices, and the details panel",
                      "What this computer can see": "What this computer can and cannot see"}

    def _name(self, title):
        """A topic's name as shown: plain words in Beginner, the technical name in Advanced."""
        if self.win.beginner_mode and title in self.BEGINNER_NAMES:
            return T(self.BEGINNER_NAMES[title])
        return mw().translate_text(title)

    def topics(self):
        """The quick answers first, then the core's topics."""
        quick = [dict(title=t, group="Quick answers", body=b, quick=True,
                      show=tuple((lbl, tab, "") for lbl, tab in sh))
                 for t, _l, b, sh in self.QUICK]
        return quick + list(mw().help_topics())

    def _size(self, tp):
        """How long the topic's text is, as `ls -h` would print it (Root's listing column; a real number, M-143)."""
        if self.win.style_name() != "Root":
            return ""
        m, b = mw(), tp["body"]
        if not isinstance(b, str):
            try:
                with gate():
                    b = m.help_body(tp, self.win)
            except Exception:                        # noqa: BLE001
                m.LOG.exception("Qt help size %s", tp["title"])
                return ""
        n = len(b)
        return str(n) if n < 1000 else "%.1fk" % (n / 1000.0)

    def _matches(self, q):
        m = mw()
        ql = m.search_fold(q.lower()) if hasattr(m, "search_fold") \
            else q.lower()
        out = []
        for tp in self.topics():
            title = tp["title"]
            hay = f"{title} {m.translate_text(title)} {self._name(title)}".lower()
            if hasattr(m, "search_fold"):
                hay = m.search_fold(hay)
            if ql in hay:
                out.append(tp)
        return out

    def refill(self):
        m = mw()
        q = self.q.text().strip()
        items, n = [], 0
        topics = self._matches(q) if q else self.topics()
        if not q and self.cards.isVisibleTo(self):       # the three questions are the cards above: not listed twice
            topics = [tp for tp in topics if not tp.get("quick")]
        group = None
        for tp in topics:
            n += 1
            if not q and tp["group"] != group:
                group = tp["group"]
                items.append(dict(cap=True, noselect=True,
                                  text=m.translate_text(group), a11y=group))
            items.append(dict(key=tp["title"], n=n, size=self._size(tp),
                              text=self._name(tp["title"]),
                              a11y=self._name(tp["title"])))
        if not topics:
            items.append(dict(cap=True, noselect=True,
                              text=T("No topic matches."), a11y=""))
        self.list.selectionModel().blockSignals(True)
        self.list.set_items(items)
        self.list.selectionModel().blockSignals(False)
        self._mark()

    def _mark(self):
        for i, it in enumerate(self.list.pm.items):
            if self.topic and it.get("key") == self.topic["title"]:
                self.list.selectionModel().blockSignals(True)
                self.list.setCurrentIndex(self.list.pm.index(i))
                self.list.selectionModel().blockSignals(False)
                self.list.viewport().update()
                return

    def _picked(self, cur, _prev):
        it = cur.data(Qt.UserRole) if cur.isValid() else None
        if it and it.get("key"):
            self.open_topic(it["key"])

    def _open_first(self):
        for it in self.list.pm.items:
            if it.get("key"):
                self.open_topic(it["key"])
                return

    def on_style(self):
        self._compose()
        self._sync_cards()
        self.refill()                                # Root leaves the three quick answers out of the list
        QtCore.QTimer.singleShot(0, self._fit_root)
        QtCore.QTimer.singleShot(200, self._fit_root)
        self.list.restyle()
        for card in self.quick_cards:
            card.update()
        if self.topic is not None:
            self.open_topic(self.topic["title"])     # links take the colour

    def open_topic(self, title):
        m = mw()
        topics = self.topics()
        tp = next((x for x in topics if x["title"] == title), None)
        if tp is None:
            return False
        self.topic = tp
        n = topics.index(tp) + 1
        if tp.get("quick"):
            body = T(tp["body"])
            shown = T(tp["title"])
        else:
            shown = self._name(tp["title"])
            try:
                with gate():
                    raw = m.help_body(tp, self.win)
                    # this window's Dashboard has neither Tk Classic's three questions nor its cards, in any look
                    raw = raw.replace(m.QUICK_START[0][1], m.QUICK_START_MODERN)
                    body = m.translate_lines(raw)
            except Exception:                        # noqa: BLE001
                m.LOG.exception("Qt help %s", title)
                b = tp["body"]
                body = m.translate_lines(b if isinstance(b, str) else "")
        for lead in (shown, tp["title"], m.translate_text(tp["title"])):          # the heading already says it
            if body.lstrip().lower().startswith(lead.lower() + "."):
                body = body.lstrip()[len(lead) + 1:].lstrip()
                break
        esc = qa.QtInspector._esc
        c = sk().ctx(self.win)
        voice = "font-family:%s;font-size:14px" % c.eng.rich_css(c.st, "mono") if c.st in ("Root", "Phosphor") else "font-size:15px"
        if c.st == "Atlas":                  # the field guide's one voice: serif, as its headings and index (imp-A-25)
            voice = "font-family:%s;font-size:15px" % c.eng.rich_css(c.st, "serif")
        if c.st == "Root" and not c.beg:
            voice += ";margin-left:32px"
        head_ = hm().heading_html(c, shown, n)
        if c.st == "Root" and not c.beg:
            head_ += "<div style='font-family:%s;font-size:13px;font-weight:700'>%s</div>" % (c.eng.rich_css(c.st, "mono"), esc(T("DESCRIPTION")))
        html = [head_,
                "".join("<p style='white-space:pre-wrap;line-height:150%%;margin:0 0 12px 0;%s'>%s</p>" % (voice, esc(para))
                        for para in re.split(r"\n\s*\n", body.strip()) if para.strip())]
        # named as the buttons under it name the places: "dash(1), do(1)" are keys nobody can read (uns-C-R4-01)
        refs = [re.sub(r"\s+", "-", re.sub(r"^(the|le|la|el)\s+|^l['\u2019]", "", m.translate_text(l_).strip().lower()))
                for l_, t, _a in (tp.get("show") or ()) if t != "tour"]
        if c.st == "Root" and not c.beg and refs:       # a man page ends by naming where to go next (M-004); the buttons under it go there
            mono = c.eng.rich_css(c.st, "mono")
            # one paragraph, so a short page never ends on the bare heading (uxp-C-R5-05)
            html.append("<p style='margin:0 0 0 32px;text-indent:-32px;font-family:%s;font-size:14px'><b>%s</b><br>%s</p>"
                        % (mono, esc(T("SEE ALSO")), esc(", ".join("%s(1)" % r_ for r_ in dict.fromkeys(refs)))))
        while self.show_bar.count():
            w = self.show_bar.takeAt(0).widget()
            if w is not None and w is not self.trouble_btn:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._show = {}
        for i, (lbl, tab, _attr) in enumerate(tp.get("show") or ()):
            if tab == "tour":
                continue
            btn = QtWidgets.QPushButton(
                qa.labelled(T("Show me"), T(lbl) if tp.get("quick")
                            else m.translate_text(lbl)))
            btn.setObjectName("helpAction")          # a button looks like one in every look (Root and Phosphor draw bare words otherwise)
            btn.clicked.connect(lambda _b=False, tab=tab: self._go(tab))
            self.show_bar.addWidget(btn)
        if self._tiny():
            self.show_bar.addWidget(self.trouble_btn)
        acc = self.win.tok("accent")
        link = qa.reach(acc, self.win.tok("text_fg"),
                        self.win.tok("card_bg"), 4.5)
        self.text.document().setDefaultStyleSheet(
            f"a {{ color:{link}; text-decoration:none; font-weight:600; }}"
            "div { font-size:15px; }")
        self._scrolled = False
        self.text.setHtml("".join(html))
        QtCore.QTimer.singleShot(0, self._fit_text)
        self._mark()
        return True

    def _go(self, tab):
        if tab in self.win.tabs:
            self.win.goto(tab)

    def refresh(self):
        if hasattr(self, "bar"):
            self.bar.set_beginner(bool(self.win.beginner_mode))
        if getattr(self, "_beg_names", None) != bool(self.win.beginner_mode):   # Beginner and Advanced name some topics differently
            first = self._beg_names is None if hasattr(self, "_beg_names") else True
            self._beg_names = bool(self.win.beginner_mode)
            if not first:
                self._fit_text()                       # which support buttons show (M-109)
                self.refill()
                if self.topic is not None:
                    self.open_topic(self.topic["title"])
        demo = self.ctl.data_mode == "demo"
        self.demo_btn.setText(T("Exit demo") if demo else T("Demo Mode"))
        said = "MiniWireshark %s" % mw().SCRIPT_VERSION + (" \u00b7 " + T("Example data is on") if demo else "")
        if self.ver.text() != said:
            self.ver.setText(said)
