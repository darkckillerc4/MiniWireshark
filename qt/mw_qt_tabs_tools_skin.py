"""Painting kit for the tools views (Happening, Timeline, Security, Sources,
Help, Packets): one Ctx per look, a painted list view, and the ten
Happening compositions (BACKLOG TL-01). A helper module: it registers
nothing and is fetched lazily as sys.modules["mw_qt_tabs_tools_skin"]."""
from __future__ import annotations

import sys
import time

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRectF

import mw_qt_app as qa
from mw_qt_app import T

STYLES = ("Sleek", "Signal / Voltage", "Atlas", "Scope", "Fiber",
          "Blueprint", "Studio", "Swiss", "Root", "Phosphor")


def eng():
    return qa.load_style_engine()


class Ctx:
    """Everything a painter needs for one look."""

    def __init__(self, win):
        self.win = win
        self.eng = eng()
        self.legacy = not win.style_name()
        self.st = win.style_name()
        self.dark = bool(win.shell_k.get("dark", False))
        self.t = self.eng.palette(self.eng.style_key(self.st), self.dark)     # "Signal / Voltage" is "Signal" to the engine (else it got Sleek's colours)
        self.beg = bool(win.beginner_mode)
        self._kc = {}

    def f(self, px, bold=False, role=None):
        return self.eng.font(self.st, px, bold, role=role)

    def nf(self, px, bold=False):
        return self.eng.num_font(self.st, px, bold)

    def mono(self, px, bold=False):
        return self.eng.font(self.st, px, bold, role="mono")

    def serif(self, px, bold=False):
        return self.eng.font(self.st, px, bold, role="serif")

    def disp(self, px, bold=True):
        return self.eng.head_font(self.st, px, bold)

    def kc(self, tag):
        """The colour of a kind (one set for every view of this look; the
        colour-blind and high-contrast adaptations come from the shell)."""
        c = self._kc.get(tag)
        if c:
            return c
        t = self.t
        if tag in ("alert", "unsecure"):
            c = t["danger"] if tag == "alert" else t["warn_dot"]
        else:
            cfg = self.win.config
            adapted = bool(cfg.get("appearance.high_contrast", False)) or \
                cfg.get("accessibility.colorblind", "Off") not in (
                    "Off", "", None)
            c = qa.kind_colours(self.dark, self.win.theme, adapted).get(tag)
            if not c:
                ks = self.eng.kind_set(self.eng.style_key(self.st), self.dark)
                c = ks.get({"dns": "lookup"}.get(tag, tag)) or t["muted"]
        self._kc[tag] = c
        return c

    def sev_col(self, sev):
        t = self.t
        return {"DANGER": t["danger"], "WARNING": t["warn_dot"]}.get(
            str(sev).upper(), t["muted"])


_CTX = {}


def ctx(win):
    key = (win.style_name(), bool(win.shell_k.get("dark")),
           bool(win.beginner_mode), id(win.shell_k),
           id(getattr(win, "classic_k", None)))   # Legacy: Classic's own colours
    c = _CTX.get("c")
    if c is None or _CTX.get("k") != key:
        c = _CTX["c"] = Ctx(win)
        _CTX["k"] = key
    return c


def tx(c, p, x, cy, s, f, col, w=None, al="l"):
    """Text centred on cy, elided on the right to w; s is already shown
    text (translated or data)."""
    if w is not None:
        if w <= 4:
            return 0
        s = c.eng.fit(s, f, w)
    y = cy - QtGui.QFontMetricsF(f).height() / 2
    return c.eng.text(p, x, y, s, f, col, al, raw=True)


def tint(p, r, col, a, radius=0):
    """A translucent fill (eng.box's alpha is for the line only)."""
    q = QtGui.QColor(col)
    q.setAlphaF(a)
    p.setPen(Qt.NoPen)
    p.setBrush(q)
    if radius:
        p.drawRoundedRect(r, radius, radius)
    else:
        p.drawRect(r)
    p.setBrush(Qt.NoBrush)


def twid(s, f):
    return QtGui.QFontMetricsF(f).horizontalAdvance(s)


def icon(c, p, name, cx, cy, size, col):
    ic = qa.pack_icon(name, col, size) if name else None
    if ic is not None:
        ic.paint(p, QtCore.QRect(int(cx - size / 2), int(cy - size / 2),
                                 size, size))
        return True
    return False


KIND_ICON = {"dns": "globe", "secure": "shield", "device": "devices",
             "other": "pulse", "alert": "bell", "unsecure": "bell"}
KIND_WORD = {"dns": "Lookup", "secure": "Secure", "unsecure": "Not secure",
             "device": "Device", "other": "Other", "alert": "Alert"}
KIND_CODE = {"dns": "DNS", "secure": "SEC", "unsecure": "SEC",
             "device": "DEV", "other": "OTH", "alert": "ALR"}
LANES = ("device", "dns", "secure", "other", "alert")
TL_LANES = ("device", "dns", "alert")       # the Timeline holds joins and names, first visits and alerts: no other lane can fill (usr-beg-R5-01)


def tl_lane(tag):
    return 1 if tag == "dns" else 2 if tag == "alert" else 0


def lanes_of(view):
    """(the lanes, the lane of a tag) for this list: the Timeline's three, or Happening's five."""
    if getattr(view, "strip", None) is not None:
        return TL_LANES, tl_lane
    return LANES, lambda tag: LANE_OF.get(tag, 3)


def lane_word(view, tag):
    return T("Website") if tag == "dns" and getattr(view, "strip", None) is not None else kind_word(tag)
LANE_OF = {"device": 0, "dns": 1, "secure": 2, "unsecure": 2, "other": 3,
           "alert": 4}


def kind_word(tag):
    return T(KIND_WORD.get(tag, "Other"))


def beg_kind(tag):
    """The kind a Beginner reads: a plain word, or nothing for the catch-all ("General" says nothing to a home user)."""
    return "" if tag not in KIND_WORD or tag == "other" else T(KIND_WORD[tag])


def website_row(it):
    """A Timeline name lookup: its plate says the Timeline's own word, "Website", not "Lookup" (uns-A-R4-03, uxp-B-R4-04)."""
    return "ev" in it and it["tag"] == "dns"


def kind_of(c, it):
    """The kind a row is labelled with. A connecting line says so in both modes, never "General" (usr-beg-R4-07)."""
    if website_row(it):
        return it["who"]
    if it["tag"] == "other" and "row" in it and "connect" in str(it["row"][2]).lower():
        return T("Connecting")
    if not c.beg:
        return kind_word(it["tag"])
    return beg_kind(it["tag"])


def beg_text(it):
    """The sentence without a leading "Alert: " the kind column already says."""
    s = it["text"]; k = it["who"] if website_row(it) else beg_kind(it["tag"])
    head = qa.labelled(k) if k else ""
    return s[len(head):].lstrip() if k and s.startswith(head) else s


def type_word(c, it):
    """The Type beside a Kind column; a Beginner's Timeline drops one that only says the Kind again (M-146)."""
    again = c.beg and ("ev" in it and it["who"].casefold() == kind_word(it["tag"]).casefold() or website_row(it)
                       or bool(it["who"]) and it["who"].casefold() in str(it.get("text_do", "")).casefold() and "ev" in it)
    return "" if again or it.get("said") else it["who"]


def once(c, it):
    """The type to print before a sentence, in any mode: nothing when the sentence, or the kind beside it, says it
    already (usr-beg-22, uns-C-R5-11)."""
    who = type_word(c, it)
    if "ev" in it and who and (who.casefold() == kind_word(it["tag"]).casefold() or who.casefold() in it["text_do"].casefold()):
        return ""
    return who


def clock_secs(s):
    try:
        h, m, sec = (int(x) for x in str(s).split(":")[:3])
        return h * 3600 + m * 60 + sec
    except Exception:                                # noqa: BLE001
        return 0


# ---------------------------------------------------------------------------
#  the painted list
# ---------------------------------------------------------------------------
class PaintModel(QtCore.QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.items = []

    def rowCount(self, _p=QtCore.QModelIndex()):
        return len(self.items)

    def data(self, idx, role=Qt.DisplayRole):
        if not idx.isValid():
            return None
        it = self.items[idx.row()]
        if role == Qt.DisplayRole:
            return it.get("a11y") or it.get("text", "")
        if role == Qt.ToolTipRole:
            return it.get("tip") or it.get("text", "")
        if role == Qt.UserRole:
            return it
        return None

    def set_items(self, items):
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def flags(self, idx):
        it = self.items[idx.row()] if idx.isValid() else {}
        if it.get("noselect"):
            return Qt.ItemIsEnabled
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable


class PaintDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def sizeHint(self, opt, idx):
        # asked once a row in every layout: the item is read from the list itself (idx.data wraps and unwraps it)
        v = self.view
        items = v.pm.items
        it = items[idx.row()] if idx.row() < len(items) else {}
        return QtCore.QSize(v.viewport().width(), v.item_h(it))

    def paint(self, p, opt, idx):
        it = idx.data(Qt.UserRole)
        if it is None:
            return
        v = self.view
        c = v.c()
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        hov = bool(opt.state & QtWidgets.QStyle.State_MouseOver)
        p.save()
        p.setClipRect(opt.rect)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        try:
            v.paint_item(c, p, QRectF(opt.rect), it, sel, hov, idx.row())
            if sel and isinstance(v, FeedList):      # a tint alone is 1.07-1.42:1: the chosen row also carries a bar (M-288)
                p.fillRect(QRectF(opt.rect.x(), opt.rect.y() + 2, 3, opt.rect.height() - 4), QtGui.QColor(v.win.tok("focus")))
        finally:
            p.restore()


class HeadBand(QtWidgets.QWidget):
    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _ev):
        v = self.view
        c = v.c()
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        v.paint_head(c, p, QRectF(self.rect()))
        p.end()


class PaintView(QtWidgets.QListView):
    """A list whose rows are painted by the look's own painter.
    Subclass hooks: c(), item_h(it), paint_item(...), head_h(),
    paint_head(...)."""

    def __init__(self, win, name):
        super().__init__()
        self.win = win
        self.setObjectName(name)
        self.pm = PaintModel()
        self.setModel(self.pm)
        self.setItemDelegate(PaintDelegate(self))
        self.setUniformItemSizes(False)
        self.setVerticalScrollMode(self.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalScrollBar().valueChanged.connect(lambda *_: self._snap())
        self.setSelectionMode(self.SelectionMode.SingleSelection)
        self.setMouseTracking(True)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self.band = HeadBand(self)
        self.band.hide()
        self.setSpacing(0)

    # ---- hooks
    def c(self):
        return ctx(self.win)

    def item_h(self, it):
        return 40

    def head_h(self):
        return 0

    def paint_head(self, c, p, r):
        pass

    def paint_item(self, c, p, r, it, sel, hov, row):
        pass

    def paint_back(self, c, p, r):
        """The ground under the rows (per look)."""
        p.fillRect(r, QtGui.QColor(c.t["bg"]))

    # ---- plumbing
    def restyle(self):
        # the frame round the rows (under the last whole row, beside the scroll bar) is the rows' own ground, not a paler strip
        px = QtGui.QImage(16, 16, QtGui.QImage.Format_RGB32); px.fill(QtGui.QColor(self.c().t["bg"]))
        q = QtGui.QPainter(px); self.paint_back(self.c(), q, QRectF(0, 0, 16, 16)); q.end()
        ground = "QListView { background:%s; }" % px.pixelColor(9, 9).name()
        if self.styleSheet() != ground:
            self.setStyleSheet(ground)
        h = self.head_h()
        self.setViewportMargins(0, h, 0, 0)
        self.band.setVisible(h > 0)
        self._place()
        self.pm.layoutChanged.emit()
        self.viewport().update()
        self.band.update()

    def _place(self):
        # the header ends where the rows end: never under the scroll bar
        self.band.setGeometry(self.viewport().x(), 0, self.viewport().width(), self.head_h())      # over the rows, not the frame (imp-B-R5-03)

    SNAP_MAX = 48               # a list scrolls by whole rows; the strip left under the last whole row stays under this many px

    def updateGeometries(self):
        super().updateGeometries()
        if hasattr(self, "band"):
            self._place()
            self._snap()

    def _snap(self):
        """End the viewport on a whole row: when the rows do not all fit, shrink the
        viewport (bottom margin) to the last whole row so no line is ever cut."""
        if getattr(self, "_snapping", False) or not self.pm.items:
            return
        rs = self.findChild(qa.RowSnap)
        if rs is not None:      # the shell's RowSnap ends this list on a whole row (two snappers fight over the margin): let it re-measure now
            rs.now()
            return
        self._snapping = True
        try:
            hh = self.head_h()
            full = self.height() - hh
            total = 0
            for it in self.pm.items:            # only as far as it takes to know they do not all fit
                total += self.item_h(it)
                if total > full:
                    break
            m = 0
            if total > full and full > 0:
                self.setVerticalScrollMode(self.ScrollMode.ScrollPerItem)
                bottom, last = 0, -1
                for r in range(max(0, self.indexAt(QtCore.QPoint(4, 1)).row()), self.pm.rowCount()):
                    rc = self.visualRect(self.pm.index(r, 0))
                    if rc.isValid() and rc.top() > full:
                        break
                    if rc.isValid() and rc.top() >= 0 and rc.bottom() + 1 <= full and rc.bottom() + 1 > bottom:
                        bottom, last = rc.bottom() + 1, r
                dropped = False
                while last > 0 and (self.pm.items[last].get("cap") or self.pm.items[last].get("noselect")) and not self.pm.items[last].get("key"):
                    last -= 1       # a heading must have an item under it: end on the item above it instead
                    rc = self.visualRect(self.pm.index(last, 0))
                    bottom, dropped = rc.bottom() + 1, True
                if bottom and (full - bottom <= self.SNAP_MAX or dropped):
                    m = full - bottom
            if self.viewportMargins().bottom() != m:
                self.setViewportMargins(0, hh, 0, m)
        finally:
            self._snapping = False

    def set_items(self, items):
        self.pm.set_items(items)
        self.doItemsLayout()
        rs = self.findChild(qa.RowSnap)      # end on a whole row now, not a tick later (a check or a screenshot may come first)
        if rs is not None:
            rs.fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place()
        w = self.viewport().width()
        if w != getattr(self, "_laid_w", None):     # rows are as wide as the list: a change of height alone moves nothing
            self._laid_w = w
            self.doItemsLayout()

    def paintEvent(self, ev):
        p = QtGui.QPainter(self.viewport())
        self.paint_back(self.c(), p, QRectF(self.viewport().rect()))
        p.end()
        super().paintEvent(ev)
        if self.hasFocus():
            q = QtGui.QPainter(self.viewport())
            q.setPen(QtGui.QPen(QtGui.QColor(self.win.tok("focus")), 2))
            q.setBrush(Qt.NoBrush)
            q.drawRect(self.viewport().rect().adjusted(1, 1, -1, -1))
            q.end()

    def focusInEvent(self, ev):
        super().focusInEvent(ev)
        self.viewport().update()

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        self.viewport().update()


# ---------------------------------------------------------------------------
#  Happening: ten compositions
# ---------------------------------------------------------------------------
def _base_sel(c, p, r, sel, hov, radius=0, inset=0):
    t = c.t
    if sel or hov:
        rr = r.adjusted(inset, inset / 2, -inset, -inset / 2)
        c.eng.box(p, rr, t["select"] if sel else t["raised"], None, 0,
                  radius=radius)


def _hair(c, p, r, col=None, a=None, dash=None, x0=0):
    c.eng.hline(p, r.x() + x0, r.right(), r.bottom() - 0.5,
                col or c.t["border"], 1, a, dash)


def text_right(r, it):
    """Where a row's words may end: short of the severity mark's column when the row carries one."""
    return r.right() - (30 if it.get("sev") in ("WARNING", "DANGER") else 0)


def f_sleek(c, p, r, it, sel, hov, row, rail=False):
    t = c.t
    if sel or hov:
        c.eng.box(p, r.adjusted(6, 2, -6, -2), t["select"] if sel
                  else t["raised"], None, 0, radius=14)
    col = it["kc"]
    cy = r.center().y()
    tx(c, p, r.x() + 86, cy, it["when"], c.nf(12), t["muted"], 70, al="r")
    cx = r.x() + 112
    if rail:                            # the Timeline: one line through time, a dot per event
        c.eng.vline(p, cx, r.y(), r.bottom(), t["border"], 2)
        c.eng.dot(p, cx, cy, 6, col, ring=t["bg"])
    else:
        c.eng.dot(p, cx, cy, 13, col, a=.18)
        if not icon(c, p, KIND_ICON.get(it["tag"]), cx, cy, 15, col):
            tx(c, p, cx, cy, (it["who"][:1] or "?").upper(), c.f(13, True), col, al="c")
    x = cx + 26
    right = text_right(r, it) - 20
    if rail:
        w = tx(c, p, x, cy, it["who"], c.f(12, True), t["muted"], 130)      # a column: every row names its type (fed-A-R6-04)
        x += max(110, w + 14)
        tx(c, p, x, cy, it["text_do"], c.f(14), t["text"], right - x)
    else:
        w = tx(c, p, x, cy, it["who"] + it.get("sep", ""), c.f(14, True), t["text"], 220)
        gap = 8 if it["who"] else 0                # a grouped line has no name: it starts on the names' edge (fed-A-R3-03)
        tx(c, p, x + w + gap, cy, it["text_do"], c.f(14), t["text"], right - x - w - gap)


def f_signal(c, p, r, it, sel, hov, row):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    elif row % 2:
        c.eng.box(p, r, t["raised"])
    _hair(c, p, r, t["text"], .25)
    cy = r.center().y()
    tx(c, p, r.x() + 16, cy, it["when"], c.nf(14, True), t["text"])
    x = r.x() + 130
    w = 96
    if not kind_of(c, it):
        ink = t["text"]
    elif it["tag"] in ("alert", "unsecure"):      # only a warning is filled; the other kinds are framed words, not five colours (M-177)
        col = it["kc"]
        c.eng.box(p, QRectF(x, cy - 12, w, 24), col)
        ink = max((t["on_accent"], t["text"], t["bg"]), key=lambda k: c.eng.contrast(k, col))
    else:
        c.eng.box(p, QRectF(x, cy - 12, w, 24), None, t["text"], 1)
        ink = t["text"]
    tx(c, p, x + w / 2, cy, kind_of(c, it).upper(), c.f(12, True), ink, al="c")
    x += w + 16
    if "ev" not in it:                  # the Timeline's Kind says it: no Type column that repeats it (fed-A-R2-03)
        tx(c, p, x, cy, type_word(c, it), c.f(14, True), t["text"], 170)
        x += 186
    tx(c, p, x, cy, it["text_do"], c.f(14), t["text"], text_right(r, it) - x - 14)


def f_atlas(c, p, r, it, sel, hov, row):
    t = c.t
    if sel or hov:
        c.eng.box(p, r, t["select"] if sel else t["raised"])
    cy = r.center().y()
    mx = r.x() + 120
    tx(c, p, mx - 14, cy, it["when"], c.serif(13), t["muted"], al="r")
    c.eng.vline(p, mx, r.y(), r.bottom(), t["text"], 1)
    c.eng.vline(p, mx + 3, r.y(), r.bottom(), t["text"], 1)
    c.eng.hline(p, mx + 3, r.right() - 16, r.bottom() - 0.5, t["border"], 1,
                dash=[1, 3])
    x = mx + 18
    if "ev" in it:              # the Timeline's columns, "Type | What happened": every row names its type (uxp-A-R6-01)
        w1 = max(120, tx(c, p, x, cy, it["who"], c.serif(15, True), t["text"], 200) + 6)
    else:
        w1 = tx(c, p, x, cy, it["who"] + it.get("sep", ""), c.serif(15, True), t["text"], 200) if it["who"] else -8
    tx(c, p, x + w1 + 8, cy, it["text_do"], c.serif(15), t["text"],
       text_right(r, it) - x - w1 - 28)


LANE_W = 60


def lane_w(c):
    """A Scope lane is as wide as the longest kind word over it needs, in this language ("Appare… Recher…" named nothing)."""
    return LANE_W if c.beg else max(LANE_W, int(max(twid(kind_word(ln), c.mono(11)) for ln in LANES)) + 16)


def scope_words(c, r):
    """Scope's list without lanes (the kind as a word): for a Beginner, and under 1100 px, where the lanes took half the
    line and cut every sentence (hal-B-R4-01)."""
    return c.beg or r.width() < 1100


def f_scope(c, p, r, it, sel, hov, row, lanes=(LANES, None)):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    cy = r.center().y()
    tx(c, p, r.x() + 12, cy, it["when"], c.mono(13), t["muted"])
    gx = r.x() + 100
    words = scope_words(c, r)
    names, lane_of = lanes
    lw = 0 if words else lane_w(c)          # a Beginner reads the word; diamonds in lanes with no heads said nothing (hal-B-R2-05)
    for i in range(0 if words else len(names)):
        c.eng.vline(p, gx + i * lw + lw / 2, r.y(), r.bottom(),
                    t["border"], 1, .7)
    lane = lane_of(it["tag"]) if lane_of else LANE_OF.get(it["tag"], 3)
    px_ = gx + lane * lw + lw / 2
    s = 5
    path = QtGui.QPainterPath()
    path.moveTo(px_, cy - s)
    path.lineTo(px_ + s, cy)
    path.lineTo(px_, cy + s)
    path.lineTo(px_ - s, cy)
    path.closeSubpath()
    if not words:
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(it["kc"]))
        p.drawPath(path)
    x = gx + len(names) * lw + 14
    if words:
        tx(c, p, x, cy, kind_of(c, it), c.mono(13), t["muted"], 90)
        x += 100
    # the kind's word is in the row: it is not said a second time before the sentence (uxp-B-R6-03)
    who = (once(c, it) if "ev" in it else type_word(c, it)) if words else type_word(c, it)
    who = "" if words and website_row(it) else who
    w1 = tx(c, p, x, cy, who + it.get("sep", ""), c.mono(13, True), t["accent"], 170) if who else -8
    tx(c, p, x + w1 + 8, cy, it["text_do"], c.mono(13), t["text"],
       text_right(r, it) - x - w1 - 20)


def f_fiber(c, p, r, it, sel, hov, row):
    t = c.t
    sx = r.x() + 128
    c.eng.vline(p, sx, r.y(), r.bottom(), t["accent"], 2, .45)
    cy = r.center().y()
    tx(c, p, sx - 22, cy, it["when"], c.nf(12), t["muted"], al="r")
    col = it["kc"]
    c.eng.dot(p, sx, cy, 12, col, ring=t["bg"], a=.25)
    c.eng.dot(p, sx, cy, 9, t["surf"], ring=None)
    icon(c, p, KIND_ICON.get(it["tag"]), sx, cy, 13, col)
    x = sx + 26
    cr = QRectF(x, r.y() + 6, r.right() - x - 20, r.height() - 12)
    c.eng.box(p, cr, t["raised"] if (sel or hov) else t["surf"],
              col if sel else t["border"], 1.5 if sel else 1, radius=10)
    who = once(c, it) if "ev" in it else it["who"]
    w1 = tx(c, p, x + 14, cy, who + it.get("sep", ""), c.f(14, True),
            t["text"], 200) if who else -8
    tx(c, p, x + 14 + w1 + 8, cy, it["text_do"], c.f(14), t["text"],
       cr.width() - w1 - 38)


def blueprint_cols(c):
    """Head and rows share these: (width, heading) per ruled column, each at least as wide as its translated heading
    ("CATÉGORIE" ran into "DESCRIPTION"). Beginner: When | Kind in words | What happened; no register numbers or codes."""
    cols = ((84, "When"), (84, "Kind")) if c.beg else ((74, "No."), (84, "When"), (84, "Kind"))
    fm = QtGui.QFontMetrics(c.mono(12, True))
    words = [T(x) for x in list(KIND_WORD.values()) + ["Connecting", "Website"]]      # the words the column holds, not only its head
    return [(max(w, fm.horizontalAdvance(T(s).upper()) + 16, *([fm.horizontalAdvance(x) + 22 for x in words] if s == "Kind" else [0])), s)
            for w, s in cols]


def f_blueprint(c, p, r, it, sel, hov, row):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    cy = r.center().y()
    ink = t["text"]
    cols = [w for w, _s in blueprint_cols(c)]
    x = r.x() + 12
    xs = [x]
    for w in cols:
        x += w
        xs.append(x)
    c.eng.hline(p, r.x() + 12, r.right() - 12, r.bottom() - .5, ink, 1, .35)
    for xx in xs:
        c.eng.vline(p, xx, r.y(), r.bottom(), ink, 1, .35)
    c.eng.vline(p, r.right() - 12, r.y(), r.bottom(), ink, 1, .35)
    if c.beg:
        tx(c, p, xs[0] + 8, cy, it["when"], c.mono(12), ink)
        tx(c, p, xs[1] + 8, cy, kind_of(c, it), c.mono(12, True), ink, cols[1] - 12)
    else:
        tx(c, p, xs[0] + 8, cy, "R-%04d" % it.get("n", 0), c.mono(12), t["muted"])
        tx(c, p, xs[1] + 8, cy, it["when"], c.mono(12), ink)
        tx(c, p, xs[2] + 8, cy, kind_of(c, it), c.mono(12, True), ink, cols[2] - 12)
    said, head = beg_text(it) if c.beg else it["text"], qa.labelled(kind_of(c, it))
    if said.startswith(head):                        # the Kind column says it: once (uxp-B-R6-03)
        said = said[len(head):].lstrip()
    tx(c, p, xs[-1] + 10, cy, said, c.mono(13), ink,
       text_right(r, it) - xs[-1] - 26)


STUDIO_SPAN = 120           # the feed's lanes: the last two minutes, ending now
STUDIO_SPANS = (32, 40, 64, 80, STUDIO_SPAN)     # seconds, never under 30: each divides into the ruler's eight steps
STUDIO_MARK = 34            # the column the severity mark sits in, right of the clock time


def studio_geo(view, c, r):
    """(name column, lane x, lane width, time column) for a row or the head band of width r: one geometry, so the ruler and the rows agree."""
    items = view.pm.items
    key = (id(items), len(items), c.st)
    if getattr(view, "_geo_key", None) != key:
        fn, ft = c.f(13, True), c.nf(12)
        rows = [i for i in items if not i.get("digest")]
        nw = max([twid(i["who"], fn) for i in rows] or [0]) + 34
        tw = max([twid(i["when"], ft) for i in rows] or [twid("00:00:00", ft)]) + 6
        view._geo_key, view._geo_val = key, (min(240, max(130, int(nw))), int(tw))
    nw, tw = view._geo_val
    nw = min(nw, int(r.width() * .28))
    lx = r.x() + nw + 14
    return nw, lx, r.right() - STUDIO_MARK - tw - 10 - lx, tw


def studio_domain(view):
    """(t0, t1) of the lanes: the Timeline's rows share the chart's own window above them; the feed's reaches back to
    its oldest row on screen (a fixed two minutes held every mark in its last 40 px, uns-B-R2-01). None until there
    is a chart."""
    if view.strip is not None:
        d = view.strip.data
        return (d.t0, d.t1) if d is not None else None
    now = clock_secs(qa.mw.fmt_clock(view.win.model.now()))
    top = view.indexAt(QtCore.QPoint(4, 4)).row()
    seen = view.pm.items[max(0, top):max(0, top) + view.viewport().height() // FEED_H["Studio"] + 1]
    ages = [(now - i["t"]) % 86400 for i in seen if not i.get("digest") and "t" in i]
    oldest = max([a for a in ages if a <= 43200] or [0])
    return (now - next((s for s in STUDIO_SPANS if s >= oldest), STUDIO_SPAN), now)


def studio_frac(view, it):
    """Where in the lane this event happened: 0 = the left edge, 1 = now; under 0 = older than the lane."""
    dom = studio_domain(view)
    if dom is None:
        return 1.0
    t0, t1 = dom
    if view.strip is None:              # clock seconds: an age across midnight wraps, a row a moment ahead is "now"
        age = (t1 - it["t"]) % 86400
        return 1 - (0 if age > 43200 else age) / (t1 - t0)
    return min(1.0, (it["t"] - t0) / max(1e-6, t1 - t0))


def span_word(secs):
    s = int(round(secs))
    if s < 180:
        return "-%ds" % s
    if s < 3600:
        return "-%d:%02d" % divmod(s, 60)
    return "-%dh%02d" % divmod(s // 60, 60)


def f_studio(c, p, r, it, sel, hov, row, view):
    """A DAW track: the name, a lane with the event as a pill where it happened in time, what it was beside the pill, the clock time."""
    t = c.t
    cy = r.center().y()
    nw, lx, lw, tw = studio_geo(view, c, r)
    hr = QRectF(r.x() + 6, r.y() + 3, nw, r.height() - 6)
    c.eng.box(p, hr, t["raised"], t["border"], 1, radius=4)
    c.eng.box(p, QRectF(hr.x(), hr.y(), 5, hr.height()), it["kc"], radius=2)
    name = once(c, it) or lane_word(view, it["tag"]) if "ev" in it else it["who"]      # "Joined | X joined": the lane instead
    tx(c, p, r.x() + 20, cy, name, c.f(13, True), t["text"], nw - 22)
    lane = QRectF(lx, r.y() + 3, lw, r.height() - 6)
    c.eng.box(p, lane, t["raised"] if (sel or hov) else t["surf"], t["accent"] if sel else t["border"], 2 if sel else 1, radius=3)
    frac = studio_frac(view, it)
    x = lx + 3 + (lw - 14) * max(0.0, frac)
    f = c.f(13)
    s = ("\u2039 " if frac < 0 else "") + it["text_do"]      # a chevron: older than the lane
    room = lane.width() - 16
    end = lx + 8 + min(room, twid(s, f))
    for k in range(1, 8):                                    # the grid only where no words are
        if lx + lw * k / 8 > end + 6:
            c.eng.vline(p, lx + lw * k / 8, r.y() + 4, r.bottom() - 4, t["border"], 1, .5)
    # every sentence starts on one edge (a burst set them all against one tick, brutal-R3-05); the mark stands at its
    # time on the lane's foot, on a thin leader, under the words and never over them
    foot = lane.bottom() - 4
    c.eng.hline(p, lx + 8, x, foot, it["kc"], 1, .45)
    c.eng.box(p, QRectF(x, foot - 4, 9, 6), it["kc"], radius=2)
    tx(c, p, lx + 8, cy - 3, s, f, t["text"], room)
    tx(c, p, r.right() - STUDIO_MARK, cy, it["when"], c.nf(12), t["text"], al="r")


def f_swiss(c, p, r, it, sel, hov, row, new_minute=True):
    t = c.t
    ink = t["text"]
    if sel:
        c.eng.box(p, r, t["select"])
    if new_minute:                       # a full rule opens a minute; inside it the rule starts at the words
        c.eng.hline(p, r.x() + 8, r.right() - 8, r.y() + 1, ink, 2 if row == 0 else 1, None if row == 0 else .6)
    else:
        c.eng.hline(p, r.x() + swiss_x(r, it), r.right() - 8, r.y() + 1, ink, 1, .25)      # on the words' edge (usr-beg-R6-03)
    cy = r.y() + 33
    if it["when"].count(":") == 2 and len(it["when"]) == 8:
        big = c.nf(34, True)
        if new_minute:
            tx(c, p, r.x() + 16, cy, it["when"][:5], big, ink)
        x = r.x() + 16 + QtGui.QFontMetricsF(big).horizontalAdvance("00:00") + 6      # one place for every row's seconds
        tx(c, p, x, cy + 8, it["when"][5:], c.nf(14), t["muted"])
    else:
        tx(c, p, r.x() + 16, cy, it["when"], c.nf(20, True), ink, 190)
    x = r.x() + swiss_x(r, it)
    word_ = kind_of(c, it)
    alone = "ev" in it and (not c.beg or bool(type_word(c, it)))    # the Timeline says its Type once, above the sentence (uns-A-R2-02)
    if alone:
        word_ = it["who"]
    tx(c, p, x, r.y() + 20, word_[:1].upper() + word_[1:].lower() if not alone else word_, c.f(12, True),
       t["accent"] if it.get("sev") in ("WARNING", "DANGER") else t["muted"])
    said = it["text_do"] if alone else beg_text(it) if c.beg and "ev" in it else it["text"]
    room, f = text_right(r, it) - x - 24, c.f(17)
    if twid(said, f) <= room:
        tx(c, p, x, r.y() + 42, said, f, ink, room)
    else:                                    # the row has room for a second line: the sentence is never cut (uxp-A-R6-03)
        f = c.f(14)
        for j, ln in enumerate(c.eng.wrap(said, f, room, 2)):
            tx(c, p, x, r.y() + 38 + 17 * j, ln, f, ink, room)


def swiss_x(r, it=None):
    """Where the Swiss sentence starts: under a narrow list the big clock keeps only its own room (usr-beg-R4-03)."""
    return 150 if r.width() < 1100 and (it is None or len(it["when"]) == 8) else 220


def f_root(c, p, r, it, sel, hov, row):
    t = c.t
    f = c.mono(13)
    cy = r.center().y()
    if sel:
        c.eng.box(p, r, t["text"])
        fg = t["bg"]
        dim = t["bg"]
    else:
        fg = t["text"]
        dim = t["muted"]
    x = r.x() + 8
    x += tx(c, p, x, cy, it["when"], f, dim) + 10
    if c.beg:                   # one column of plain words, "Connecting" and "Website" as the others say (uns-C-R5-08)
        bold = c.mono(13, True)
        col = max(twid(T(w), bold) for w in list(KIND_WORD.values()) + ["Connecting", "Website"])
        tx(c, p, x, cy, kind_of(c, it), bold, fg if sel else it["kc"], col + 4)
        x += col + 12
    else:
        x += tx(c, p, x, cy, "[%s]" % ("con" if kind_of(c, it) == T("Connecting") else KIND_CODE.get(it["tag"], "oth").lower()), c.mono(13, True), fg if sel else it["kc"]) + 10
    who = once(c, it) if "ev" in it else type_word(c, it)
    mark = ":" if "ev" in it else it.get("sep", "")          # no colon between a subject and its verb (lang-05)
    w1 = tx(c, p, x, cy, (qa.labelled(who) if mark == ":" else who + mark), c.mono(13, True), fg, 220) if who else -8
    tx(c, p, x + w1 + 8, cy, it["text_do"], f, fg, text_right(r, it) - x - w1 - 24)


def f_phosphor(c, p, r, it, sel, hov, row):
    t = c.t
    ac = t["accent"]
    f = c.mono(13)
    if sel:
        c.eng.box(p, r, t["select"])
    if "ev" in it:          # the Timeline: one line an event on a tree rail, not the live screen's two-line prompts (M-081)
        cy = r.center().y()
        x = r.x() + 10
        x += tx(c, p, x, cy, it["when"], f, t["muted"]) + 10
        x += tx(c, p, x, cy, "├─", f, ac) + 8
        kw = kind_of(c, it) if c.beg else kind_word(it["tag"])
        if kw:
            x += tx(c, p, x, cy, kw.upper(), c.mono(13, True), ac) + 12
        who = once(c, it)
        said = qa.labelled(who, it["text_do"]) if who and not website_row(it) else it["text_do"]
        tx(c, p, x, cy, said, f, t["text"], text_right(r, it) - x - 40)
        return
    y1, y2 = r.y() + 13, r.y() + 32
    tx(c, p, r.x() + 10, y1, ">", c.mono(13, True), ac)
    x = r.x() + 28
    x += tx(c, p, x, y1, it["when"], f, t["muted"]) + 14
    kw = kind_of(c, it)
    if kw:
        x += tx(c, p, x, y1, kw.upper(), c.mono(13, True), ac) + 14
    if not (c.beg and it["who"] == kw):
        tx(c, p, x, y1, it["who"], f, t["text"], text_right(r, it) - x - 20)
    txt = c.eng.fit(it["text_do"], f, text_right(r, it) - r.x() - 80)
    tx(c, p, r.x() + 49, y2, txt, f, ac)          # a faint glow, then ink
    tx(c, p, r.x() + 48, y2, txt, f, t["text"])
    if row == 0 and (int(time.monotonic() * 2) % 2 == 0 or
                     c.eng.reduced_motion()):
        p.fillRect(QRectF(r.x() + 48 + twid(txt, f) + 4, y2 - 8, 8, 15),
                   QtGui.QColor(ac))
    c.eng.hline(p, r.x() + 10, r.right() - 10, r.bottom() - .5, t["border"],
                1, dash=[2, 4])


PLAIN_MARK = 100        # Legacy: the severity mark ends before the When column starts


def f_plain(c, p, r, it, sel, hov, row):
    """Legacy: the classic table row."""
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    elif row % 2:
        c.eng.box(p, r, t["raised"])
    cy = r.center().y()
    ink, quiet = t["text"], t["muted"]
    if sel:                              # grey words and tinted dots disappear into the selection blue
        from mw_qt_tabs_tools_help import row_ink
        ink = quiet = row_ink(c, t["select"])
    c.eng.dot(p, r.x() + 14, cy, 5, ink if sel else it["kc"])
    tx(c, p, r.x() + 28, cy, kind_of(c, it), c.f(13), ink, 90)
    at = 340
    if c.beg and "ev" in it:            # Classic Beginner's Timeline: Kind says it (uxp-C-R2-13)
        at = 130
    else:
        word = type_word(c, it)      # Tk's columns: Type stays, and is empty where it only says the Kind again (uns-C-R6-04)
        tx(c, p, r.x() + 130, cy, "" if word.casefold() == kind_of(c, it).casefold() else word, c.f(13), ink, 200)
    tx(c, p, r.x() + at, cy, it["text_do"], c.f(13), ink, r.width() - at - PLAIN_MARK - 8)
    tx(c, p, r.right() - 10, cy, it["when"], c.nf(13), quiet, al="r")


FEED_H = {"Sleek": 36, "Signal / Voltage": 46, "Atlas": 42, "Scope": 32,
          "Fiber": 54, "Blueprint": 30, "Studio": 46, "Swiss": 62,
          "Root": 22, "Phosphor": 44, "": 28}
FEED_PAINT = {"Sleek": f_sleek, "Signal / Voltage": f_signal, "Atlas": f_atlas,
              "Scope": f_scope, "Fiber": f_fiber, "Blueprint": f_blueprint,
              "Studio": None, "Swiss": f_swiss, "Root": f_root,
              "Phosphor": f_phosphor, "": f_plain}


def _band_text(c, p, r, labels):
    """labels: [(x, text, align)] on the band baseline."""
    f = c.f(12, True)
    cy = r.center().y()
    for x, s, al in labels:
        tx(c, p, x, cy, s, f, c.t["muted"], al=al)


def head_feed(c, p, r, heads=("Who", "What happened"), view=None):
    st, t = ("" if c.legacy else c.st), c.t
    cy = r.center().y()
    if st == "Signal / Voltage":
        c.eng.box(p, r, t["text"])
        f = c.mono(12, True)
        for x, s in (((16, "Time"), (130, "Kind"), (242, heads[1])) if heads[0] == "Type" else
                     ((16, "Time"), (130, "Kind"), (242, heads[0]), (428, heads[1]))):
            tx(c, p, r.x() + x, cy, T(s).upper(), f, t["bg"])
    elif st == "Scope":
        gx = r.x() + 100
        f = c.mono(12, True)
        tx(c, p, r.x() + 12, cy, T("Time").upper(), f, t["muted"])
        lw = lane_w(c)
        if scope_words(c, r):                       # initials mean nothing to a beginner: the kind is a word on every row
            tx(c, p, gx + 14, cy, T("What kind, and who"), f, t["accent"])
        else:
            for i, ln in enumerate(lanes_of(view)[0]):
                tx(c, p, gx + i * lw + lw / 2, cy,
                   lane_word(view, ln), c.mono(11), t["accent"], lw - 3, al="c")
        c.eng.hline(p, r.x(), r.right(), r.bottom() - .5, t["accent"], 1, .6)
    elif st == "Blueprint":
        x = r.x() + 12
        f = c.mono(12, True)
        for w, s in blueprint_cols(c) + [(0, "What happened" if c.beg else "Description")]:
            tx(c, p, x + 8, cy, T(s).upper(), f, t["text"])
            x += w
        c.eng.hline(p, r.x() + 12, r.right() - 12, r.bottom() - 1, t["text"],
                    1.5)
    elif st == "Studio":
        c.eng.box(p, r, t["raised"])
        nw, lx, lw, tw = studio_geo(view, c, r)
        f = c.nf(12)
        if view.strip is not None:                     # the chart right above carries the key and the clock: once (fed-B-R3-01)
            tx(c, p, r.right() - STUDIO_MARK, r.center().y(), T("Time"), c.f(12, True), t["muted"], al="r")
            tx(c, p, r.x() + 14, r.center().y(), T(heads[0]), c.f(12, True), t["muted"])
            tx(c, p, lx + 8, r.center().y(), T(heads[1]), c.f(12, True), t["muted"])
            return
        x = lx
        for tag in lanes_of(view)[0]:                                  # the key to the pills' colours
            c.eng.box(p, QRectF(x, r.y() + 6, 6, 12), c.kc(tag), radius=3)
            x += 12 + tx(c, p, x + 11, r.y() + 12, lane_word(view, tag), c.f(12), t["muted"]) + 14
        dom = studio_domain(view)
        span = dom[1] - dom[0] if dom else STUDIO_SPAN
        fm = QtGui.QFontMetricsF(f)
        if view.strip is not None and dom is not None:      # the Timeline: the chart's own clock ticks, in the same places
            tm = sys.modules["mw_qt_tabs_tools_time"]
            marks = [((x_ - dom[0]) / span, tm.clock(x_)) for x_ in tm.round_ticks(*dom)]
        else:
            marks = [(k / 8, span_word(span * (8 - k) / 8)) for k in range(8)]
        for frac, word in marks:
            xx = lx + 3 + (lw - 14) * frac + 4
            c.eng.vline(p, xx, r.bottom() - (3 if view.strip is not None else 9), r.bottom() - 1, t["muted"], 1)     # under its word
            # the Timeline's words stand on their ticks, as the chart's over them do (dvz-B-R2-11)
            half = fm.horizontalAdvance(word) / 2
            at = xx - half if view.strip is not None else xx + 4
            if at >= lx and at + 2 * half < lx + 7 + (lw - 14) - 11 - fm.horizontalAdvance(T("now")):      # never into "now"
                tx(c, p, at, r.bottom() - 11 if view.strip is not None else r.bottom() - 9, word, f, t["muted"])
        xx = lx + 3 + (lw - 14) + 4
        c.eng.vline(p, xx, r.bottom() - 14, r.bottom(), t["danger"], 2)
        tx(c, p, xx - 5, r.bottom() - 9, T("now"), f, t["text"], al="r")
        tx(c, p, r.right() - STUDIO_MARK, r.bottom() - 9, T("Time"), c.f(12, True), t["muted"], al="r")
        tx(c, p, r.x() + 14, r.bottom() - 9, T(heads[0]), c.f(12, True), t["muted"])
    elif st == "Swiss":
        c.eng.hline(p, r.x() + 8, r.right() - 8, r.bottom() - 1, t["text"], 3)
        tx(c, p, r.x() + 16, cy, T("Time"), c.f(12, True), t["muted"])
        tx(c, p, r.x() + swiss_x(r), cy, T(heads[1]), c.f(12, True), t["muted"])
    elif st == "Atlas":
        tx(c, p, r.x() + 106, cy, T("Time"), c.serif(13), t["muted"],
           al="r")
        tx(c, p, r.x() + 138, cy, T(heads[0]) + " / " + T(heads[1]),
           c.serif(13), t["muted"])
        c.eng.hline(p, r.x(), r.right(), r.bottom() - 4, t["text"], 1.5)
        c.eng.hline(p, r.x(), r.right(), r.bottom() - 1, t["text"], 1)
    elif st == "Root":
        cmd = "$ journalctl -u mw --reverse" if heads[0] == "Type" else "$ tail -f /var/log/mw/events"      # Timeline: the log read back, not followed
        tx(c, p, r.x() + 8, cy, T("Event log") if c.beg else cmd, c.mono(13),
           t["muted"])
    elif st == "Phosphor":
        tx(c, p, r.x() + 10, cy, ("" if c.beg else "> ") + T("HISTORY" if heads[0] == "Type" else "EVENT LOG"), c.mono(13, True),
           t["accent"])
        c.eng.hline(p, r.x() + 10, r.right() - 10, r.bottom() - .5,
                    t["accent"], 1, .5)
    elif st == "Fiber":
        tx(c, p, r.x() + 150, cy, T("Latest first"), c.f(12), t["muted"])
    elif st == "":
        f = c.f(12, True)
        c.eng.box(p, r, t["raised"])
        for x, s, al in (((28, "Kind", "l"), (130, heads[1], "l")) if c.beg and heads[0] == "Type" else
                         ((28, "Kind", "l"), (130, heads[0], "l"), (340, heads[1], "l"))):
            tx(c, p, r.x() + x, cy, T(s), f, t["text"], al=al)
        tx(c, p, r.right() - 10, cy, T("When"), f, t["text"], al="r")


HEAD_H = {"Signal / Voltage": 28, "Scope": 26, "Blueprint": 28, "Studio": 44,
          "Swiss": 28, "Atlas": 30, "Root": 24, "Phosphor": 28, "Fiber": 22,
          "": 26, "Sleek": 0}


def back_for(c, p, r):
    st = "" if c.legacy else c.st
    t = c.t
    flat = st in ("Atlas", "Signal / Voltage", "Swiss", "")
    p.fillRect(r, QtGui.QColor(t["surf"] if flat else t["bg"]))
    if st == "Blueprint":
        for x in range(0, int(r.width()), 24):
            c.eng.vline(p, r.x() + x, r.y(), r.bottom(), t["text"], 1, .05)
        for y in range(0, int(r.height()), 24):
            c.eng.hline(p, r.x(), r.right(), r.y() + y, t["text"], 1, .05)
    elif st == "Phosphor":
        for y in range(0, int(r.height()), 3):
            c.eng.hline(p, r.x(), r.right(), r.y() + y, "#000000", 1, .12)


class FeedList(PaintView):
    """The Happening stream (Timeline reuses it with event rows)."""

    strip = None            # the Timeline sets its chart here: the two share one time axis

    def __init__(self, win, name="feedList", heads=("Who", "What happened")):
        super().__init__(win, name)
        self.heads = heads
        self.verticalScrollBar().valueChanged.connect(lambda _v: self.viewport().update())      # Swiss: the first row shows its time

    def key(self):
        c = self.c()
        return "" if c.legacy else c.st

    _k = None               # the look the rows are measured for (read once per fill, not once per row)

    def restyle(self):
        self._k = None
        super().restyle()

    def set_items(self, items):
        self._k = None
        super().set_items(items)

    def item_h(self, it):
        if it.get("digest"):
            return 34
        if self._k is None:
            self._k = self.key()
        if self._k == "Phosphor" and "ev" in it:
            return 24
        return FEED_H.get(self._k, 40)

    def head_h(self):
        if self.key() == "Studio" and self.strip is not None:
            return 26
        return HEAD_H.get(self.key(), 0)

    def paint_head(self, c, p, r):
        head_feed(c, p, r, self.heads, self)

    def paint_back(self, c, p, r):
        back_for(c, p, r)

    def paint_item(self, c, p, r, it, sel, hov, row):
        if it.get("digest"):
            tx(c, p, r.x() + 16, r.center().y(), it["text"], c.f(13),
               c.t["muted"], r.width() - 32)
            c.eng.hline(p, r.x() + 12, r.right() - 12, r.bottom() - .5,
                        c.t["border"], 1, dash=[3, 3])
            return
        k = self.key()
        if k == "Sleek":
            f_sleek(c, p, r, it, sel, hov, row, rail="ev" in it)
        elif k == "Studio":
            f_studio(c, p, r, it, sel, hov, row, self)
        elif k == "Swiss":
            prev = self.pm.items[row - 1] if 0 < row < len(self.pm.items) else {}
            # the big hour:minute prints where a minute starts, and again on the first row on screen (M-079)
            f_swiss(c, p, r, it, sel, hov, row,
                    r.y() < 1 or prev.get("digest") or str(prev.get("when", ""))[:5] != str(it.get("when", ""))[:5])
        else:
            if k == "Scope":
                f_scope(c, p, r, it, sel, hov, row, lanes_of(self))
            else:
                FEED_PAINT[k](c, p, r, it, sel, hov, row)
        if it.get("sev") in ("WARNING", "DANGER"):      # shape + tone, in its own column: never over the time
            x = r.right() - (PLAIN_MARK if k == "" else 26 if k == "Studio" else 34)
            c.eng.paint_sev(p, QRectF(x, r.center().y() - 8, 16, 16), it["sev"],
                            c.st, c.t, word=False, dark=c.dark)

    def now_moved(self):
        """Studio's lanes are placed against "now": repaint them as time passes."""
        if self.key() == "Studio":
            self.viewport().update()
            self.band.update()


# ---------------------------------------------------------------------------
#  the shared empty state, laid over a list (so the list stays reachable)
# ---------------------------------------------------------------------------
class _Fill(QtCore.QObject):
    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Resize:
            es = getattr(obj, "_es", None)
            if es is not None:
                top = obj.viewportMargins().top()
                es.setGeometry(0, top, obj.width(), obj.height() - top)
                _hold(obj, es)
        return False


_FILL = _Fill()


def attach_empty(win, view, kind, title, body):
    es = win.empty_state(view, kind, title, body)
    es.hide()
    view._es = es
    view.installEventFilter(_FILL)
    return es


def _hold(view, es):
    """A view marked keeps_empty is never shorter than its empty state's words and button (hal-C-R2-01)."""
    if not getattr(view, "keeps_empty", False):
        return
    need = 0
    if not es.isHidden():
        es.layout().setContentsMargins(16, 8, 16, 8)      # a short list has no room for the roomy margins
        es._size_art()
        words = [es.title, es.body] + ([es.button] if not es.button.isHidden() else [])
        m = es.layout().contentsMargins()
        need = (view.viewportMargins().top() + m.top() + m.bottom() + 6
                + sum(max(w.height() if w is not es.button else w.sizeHint().height(), 0) + 8 for w in words))
    view.setMinimumHeight(need)
    box = view.parentWidget()
    if box is not None:                     # an explicit floor on the plate would beat what its layout asks for
        if need and box.minimumHeight():
            box._floor = box.minimumHeight()
        box.setMinimumHeight(0 if need else box.minimumHeight() or getattr(box, "_floor", 0))


def show_empty(view, shown, kind=None, title=None, body=None):
    es = getattr(view, "_es", None)
    if es is None:
        return
    if shown:
        if kind and es.kind != kind:
            es.kind = kind
        es.set(title, body)
        top = view.viewportMargins().top()
        es.setGeometry(0, top, view.width(), view.height() - top)
        es.show()
        es.raise_()
    else:
        es.hide()
    _hold(view, es)


# ---------------------------------------------------------------------------
#  Security cards and Sources rows (painters live in ..._cards)
# ---------------------------------------------------------------------------
def cards():
    return sys.modules.get("mw_qt_tabs_tools_cards") or __import__(
        "mw_qt_tabs_tools_cards")


class CardList(PaintView):
    """kind "security" (hero + cards) or "sources" (register rows)."""

    def __init__(self, win, name, kind):
        super().__init__(win, name)
        self.kind = kind
    want_h = 0
    SNAP_MAX = 130              # cards are tall: a gap under the last whole card is better than a card cut through

    def _snap(self):
        if self.kind == "sources" or self.findChild(qa.RowSnap) is not None:      # the security list scrolls by pixel unless the shell's RowSnap manages it
            super()._snap()

    @property
    def snap_blank(self):
        """Most a whole-card ending may leave empty under the cards or the sources, in any look: past it the next one runs
        under the edge, so a cut list is seen to go on (imp-C-R5-02, uns-B-R5-09, imp-C-R6-03)."""
        return 56

    def resizeEvent(self, ev):
        # the summary's height follows the list's height, and a list view keeps the heights it was first told
        if self.kind == "security" and ev.size().height() != ev.oldSize().height():
            self.scheduleDelayedItemsLayout()
        super().resizeEvent(ev)

    def sizeHint(self):                     # as tall as its rows: the layout offers that first, then shrinks the list (it scrolls) before anything is covered
        sh = super().sizeHint()
        return QtCore.QSize(sh.width(), self.want_h) if self.want_h else sh

    def key(self):
        return "" if self.c().legacy else self.c().st

    def item_h(self, it):
        cm = cards()
        if it.get("kind") == "hero":
            low = cm.HERO_LOW.get(self.key())
            h = low if low and self.height() < 360 else cm.HERO_H.get(self.key(), 100)
            # a short window: when the first finding does not fit under the summary, the summary is one line (it was
            # the only thing shown, over a finding cut through)
            first = self.pm.items[1] if len(self.pm.items) > 1 else None
            if first and first.get("kind") == "card" and h + self.item_h(first) > self.height() - 2 * self.frameWidth():
                return cm.HERO_ONE
            return h
        if it.get("kind") == "card":
            return int(cm.measure(self.c(), it, self.viewport().width())["h"])
        if it.get("kind") == "note":
            c = self.c()
            return 34 + 17 * len(c.eng.wrap(it["text"], c.f(13), max(120, self.viewport().width() - 40), 9))
        it["_low"] = self.win.height() < (1000 if self.key() == "Phosphor" else 760) and self.key() in cm.SRC_LOW
        if it["_low"]:          # a short window (Phosphor: under four full records): two-line records
            low_ = cm.SRC_LOW[self.key()]
            if self.viewport().width() > 100:
                low_ += (16 if self.key() == "Phosphor" else 17) * (len(cm.low_words(self.c(), it, self.viewport().width())) - 1)
            return low_ + (cm.ADD_SUB_H if it.get("first_add") and self.key() in cm.ADD_SUB else 0)
        if self.key() == "Blueprint" and self.viewport().width() > 100:
            if it.get("kind") != "add":
                return cm.blueprint_h(self.c(), it, self.viewport().width())
            two = len(self.c().eng.wrap(T("Not connected").upper() + " \u00b7 " + it["gives"], self.c().mono(12), self.viewport().width() - 120, 2))
            return 40 + 15 * two
        if it.get("kind") == "add":
            if self.key() == "Scope" and self.viewport().width() > 420:       # as tall as its words: "Read-only" was cut off
                lines = len(self.c().eng.wrap(it["gives"], self.c().mono(12), self.viewport().width() - 8 - 320, 9))
                return max(cm.ADD_H["Scope"], 56 + 16 * lines)
            more = 15 * (len(cm.low_words(self.c(), it, max(200, self.viewport().width()))) - 1) if self.key() in ("Root", "Phosphor") else 0
            return more + cm.ADD_H.get(self.key(), 56) + (cm.ADD_SUB_H if it.get("first_add") and self.key() in cm.ADD_SUB else 0)
        if self.key() == "Swiss" and self.viewport().width() > 100:
            return cm.swiss_h(self.c(), it, self.viewport().width())
        if self.key() == "Fiber" and self.viewport().width() > 100:
            return cm.fiber_h(self.c(), it, self.viewport().width())
        return cm.SRC_H.get(self.key(), 56)

    def paint_back(self, c, p, r):
        back_for(c, p, r)

    def head_h(self):
        return cards().SRC_HEAD_H.get(self.key(), 0) if self.kind == "sources" else 0

    def paint_head(self, c, p, r):
        fn = cards().SRC_HEAD.get(self.key())
        if fn is not None:
            fn(c, p, r)

    def set_items(self, items):
        super().set_items(items)
        for row, it in enumerate(items):
            if it.get("device"):            # a real button (keyboard, the look's own style) on the painted card (M-250)
                holder = QtWidgets.QWidget()
                btn = it["_btn"] = QtWidgets.QPushButton(T("Show me which device"), holder)
                btn.setObjectName("cardDevice")
                btn.setAccessibleName(qa.labelled(btn.text(), it["title"]))
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _c=False, key=it["device"]: self.win.inspect("device", key))
                if self.key() in ("Root", "Phosphor"):      # their quiet buttons read as one more line of the report
                    btn.setStyleSheet("QPushButton { border:1px solid %s; padding:2px 10px; }" % self.win.tok("muted"))
                btn.move(cards().SPEC[self.key()]["x"], 0)
                self.setIndexWidget(self.pm.index(row, 0), holder)
                holder.setAutoFillBackground(False)

    def paint_item(self, c, p, r, it, sel, hov, row):
        edge = self.viewport().height()
        if r.bottom() <= edge:
            return self._paint_card(c, p, r, it, sel, hov, row)
        whole = c.eng.text          # a card that runs under the edge: no line of it is drawn cut through

        def text(p_, x, y, s_, f, *a, **k):
            if y < edge < y + QtGui.QFontMetricsF(f).height():
                return twid(s_, f)
            return whole(p_, x, y, s_, f, *a, **k)
        c.eng.text = text
        try:
            self._paint_card(c, p, r, it, sel, hov, row)
        finally:
            c.eng.text = whole

    def _paint_card(self, c, p, r, it, sel, hov, row):
        cm = cards()
        k = self.key()
        if it.get("kind") == "hero":
            cm.hero(c, p, r, it, sel, hov, row)
        elif it.get("kind") == "card":
            m = cm.measure(c, it, r.width())
            cm.CARD[k](c, p, r, it, m, cm.SPEC[k], sel)
            btn = it.get("_btn")
            if btn is not None and "_end" in it:
                x, y = it["_end"]
                box_ = btn.parentWidget().pos()          # its left edge stands under the words
                at = QtCore.QPoint(round(x) - box_.x(), round(y) - box_.y() + 8)
                if btn.pos() != at or btn.size() != btn.sizeHint():     # its size is known once the look has styled it
                    btn.resize(btn.sizeHint())
                    btn.move(at)
        elif it.get("kind") == "add":
            cm.add_row(c, p, r, it, sel, row)
        elif it.get("kind") == "note":
            cm.r_note(c, p, r, it)
        else:
            cm.SRC[k](c, p, r, it, sel, hov, row)


# ---------------------------------------------------------------------------
#  Packets: the Protocol column in the look's own mark
# ---------------------------------------------------------------------------
PROTO_KIND = {"DNS": "dns", "MDNS": "dns", "LLMNR": "dns", "TLS": "secure",
              "TLSV1.3": "secure", "TLSV1.2": "secure", "QUIC": "secure",
              "HTTPS": "secure", "HTTP": "unsecure", "TELNET": "unsecure",
              "FTP": "unsecure", "ARP": "device", "DHCP": "device",
              "SSDP": "device", "NBNS": "device", "ICMP": "other"}


class ProtoDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def paint(self, p, opt, idx):
        super().paint(p, opt, idx)
        c = ctx(self.view.win)
        proto = str(idx.data() or "")
        kind = PROTO_KIND.get(proto.upper(), "other")
        col = c.kc(kind)
        st = "" if c.legacy else c.st
        r = QRectF(opt.rect)
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        # cover the plain text the base paint drew
        bg = idx.data(Qt.BackgroundRole)
        stripe = bool(opt.features & QtWidgets.QStyleOptionViewItem.Alternate)     # the row's stripe runs through this cell too (M-241)
        base = opt.palette.highlight() if sel else (
            bg if bg is not None else opt.palette.alternateBase() if stripe else opt.palette.base())
        p.fillRect(opt.rect, base)
        e, t = c.eng, c.t
        cy = r.center().y()
        fg = opt.palette.highlightedText().color().name() if sel else t["text"]
        x = r.x() + 8
        w = r.width() - 12
        if st == "Sleek":
            tint(p, QRectF(x - 2, cy - 10, min(w, twid(proto, c.f(12, True)) + 16), 20), col, .16, 10)
            tx(c, p, x + 6, cy, proto, c.f(12, True), fg, w - 12)
        elif st == "Signal / Voltage":
            ww = min(w, twid(proto, c.f(12, True)) + 14)
            e.box(p, QRectF(x - 2, cy - 10, ww, 20), col)
            tx(c, p, x - 2 + ww / 2, cy, proto, c.f(12, True), t["on_accent"], ww - 4, "c")
        elif st == "Atlas":
            f = c.serif(14)
            f.setItalic(True)
            e.vline(p, x + 1, cy - 7, cy + 7, col, 2.5)      # a margin tick in the protocol's colour: an underline read as a link
            tx(c, p, x + 9, cy, proto.lower(), f, fg, w - 9)
        elif st == "Scope":
            tx(c, p, x, cy, "[%s]" % proto, c.mono(12, True), col if not sel else fg, w)
        elif st == "Fiber":
            e.dot(p, x + 3, cy, 4, col)
            tx(c, p, x + 14, cy, proto, c.f(13), fg, w - 14)
        elif st == "Blueprint":
            ww = min(w, twid(proto, c.mono(12, True)) + 12)
            if sel:                                    # a box on every row was noise (usr-adv-07)
                e.box(p, QRectF(x - 2, cy - 10, ww, 20), None, fg, 1)
            tx(c, p, x + 4, cy, proto, c.mono(12, True), fg, ww - 8)
        elif st == "Studio":
            e.dot(p, x + 3, cy, 4, col)
            tx(c, p, x + 14, cy, proto.upper(), c.f(12, True), fg, w - 14)
        elif st == "Swiss":
            if kind == "secure":                       # one accent: the encrypted ones are red, the rest are black
                e.box(p, QRectF(x, cy - 5, 10, 10), t["accent"])
            elif kind in ("unsecure", "alert"):
                e.box(p, QRectF(x, cy - 5, 10, 10), fg)
            else:
                e.box(p, QRectF(x + .5, cy - 4.5, 9, 9), None, fg, 1.4)
            tx(c, p, x + 18, cy, proto, c.f(13, True), fg, w - 18)
        elif st == "Root":
            tx(c, p, x, cy, proto.lower(), c.mono(12), col if not sel else fg, w)
        elif st == "Phosphor":
            tx(c, p, x, cy, proto.upper(), c.mono(12, True), t["accent"] if not sel else fg, w)
        else:
            e.dot(p, x + 3, cy, 4, col)
            tx(c, p, x + 14, cy, proto, c.f(13), fg, w - 14)
        p.restore()
