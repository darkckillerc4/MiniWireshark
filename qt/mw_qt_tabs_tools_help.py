"""Help: the table of contents, the quick-answer cards and the article
face, one composition per look (BACKLOG TL-06). A helper module."""
from __future__ import annotations

import sys

import shiboken6
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRectF

import mw_qt_app as qa
from mw_qt_app import T


def sk():
    return sys.modules.get("mw_qt_tabs_tools_skin") or __import__(
        "mw_qt_tabs_tools_skin")


TOC_H = {"Sleek": 36, "Signal / Voltage": 38, "Atlas": 34, "Scope": 32,
         "Fiber": 36, "Blueprint": 34, "Studio": 36, "Swiss": 44, "Root": 24,
         "Phosphor": 26, "": 28}
CAP_H = 30


def row_ink(c, ground):
    """The row's words on a selection colour: the text colour where it reads (4.5:1), else white or black, whichever does."""
    k = c.eng.contrast
    return c.t["text"] if k(c.t["text"], ground) >= 4.5 else max(("#ffffff", "#000000"), key=lambda x: k(x, ground))


def toc_item(c, p, r, it, sel, hov, row):
    st = "" if c.legacy else c.st
    t, e, tx = c.t, c.eng, sk().tx
    cy = r.center().y()
    if it.get("cap"):
        f = c.f(12, True) if st not in ("Root", "Phosphor", "Scope", "Blueprint") else c.mono(12, True)
        s = it["text"]
        if st in ("Root", "Phosphor", "Scope", "Blueprint", "Signal / Voltage", "Swiss"):
            s = s.upper()
        if st == "Root" and not c.beg:
            s = "# " + s
        if st == "Atlas":
            f = c.serif(13, True)
            s = s.title()
            e.hline(p, r.x() + 14, r.right() - 14, r.bottom() - 4, t["text"], 1)
        if st == "Swiss":
            e.hline(p, r.x() + 8, r.right() - 8, r.bottom() - 4, t["text"], 2)
        tx(c, p, r.x() + 14, cy + 2, s, f, t["muted"] if st != "Swiss" else t["text"], r.width() - 28)
        return
    n, text = it["n"], it["text"]
    ink = t["text"]

    def name(c_, p_, x, y, s_, f, col, w):
        """A topic's title, over two lines when the column is narrow: never cut to "What this computer can…" (M-109)."""
        lines = [s_] if sk().twid(s_, f) <= w else e.wrap(s_, f, max(40, w), 2)
        for k, ln in enumerate(lines):
            tx(c_, p_, x, y + (k - (len(lines) - 1) / 2) * 17, ln, f, col, w)
    on = sel
    if st == "Sleek":
        if on or hov:
            e.box(p, r.adjusted(6, 2, -6, -2), t["select"] if on else t["raised"], None, 0, radius=10)
        name(c, p, r.x() + 18, cy, text, c.f(13, on), ink, r.width() - 30)
        if on:
            e.box(p, QRectF(r.x() + 6, cy - 9, 3, 18), t["accent"], radius=2)
    elif st == "Signal / Voltage":
        if on:
            e.box(p, r, t["text"])
        e.hline(p, r.x(), r.right(), r.bottom() - .5, t["text"], 1, .25)
        name(c, p, r.x() + 16, cy, text, c.f(13, True), t["bg"] if on else ink, r.width() - 28)   # a reference list: no numbers
    elif st == "Atlas":
        if on:
            e.box(p, r, t["select"])
        name(c, p, r.x() + 14, cy, text, c.serif(14, on), ink, r.width() - 70)
        w = min(r.width() - 90, sk().twid(text, c.serif(14, on)))
        e.hline(p, r.x() + 20 + w, r.right() - 44, cy + 7, t["muted"], 1, dash=[1, 3])
    elif st == "Scope":
        if on:
            e.box(p, r.adjusted(4, 2, -4, -2), None, t["accent"], 1)
        if on and not c.beg:
            tx(c, p, r.x() + 14, cy, ">", c.mono(13, on), t["accent"])
        name(c, p, r.x() + 30, cy, text, c.mono(13, on), t["accent"] if on else ink, r.width() - 40)
    elif st == "Fiber":
        sx = r.x() + 20
        e.vline(p, sx, r.y(), r.bottom(), t["accent"], 2, .4)
        e.dot(p, sx, cy, 5 if not on else 7, t["accent"] if on else t["muted"], ring=t["bg"])
        name(c, p, sx + 18, cy, text, c.f(13, on), ink, r.width() - 50)
    elif st == "Blueprint":
        e.hline(p, r.x() + 8, r.right() - 8, r.bottom() - .5, ink, 1, .3)
        if on:
            e.box(p, r.adjusted(8, 1, -8, -1), None, ink, 1.5)
        name(c, p, r.x() + 16, cy, text, c.mono(13, on), ink, r.width() - 28)
    elif st == "Studio":
        if on:                                   # the lit row is the selection: no dot that says nothing (uns-B-R5-04)
            e.box(p, r.adjusted(4, 2, -4, -2), t["raised"], t["border"], 1, radius=3)
            e.dot(p, r.x() + 18, cy, 4, t["accent"])
        name(c, p, r.x() + 34, cy, text, c.f(13, True), ink if on else t["muted"], r.width() - 44)
    elif st == "Swiss":
        if on:
            e.box(p, QRectF(r.x() + 6, r.y() + 6, 5, r.height() - 12), t["accent"])
        name(c, p, r.x() + 22, cy, text, c.f(14, on), ink, r.width() - 34)
    elif st == "Root":
        if on:
            e.box(p, r, t["text"])
        fg = t["bg"] if on else t["text"]
        name(c, p, r.x() + 12, cy, text, c.mono(13), fg, r.width() - 24)     # titles, not slugs and unnamed sizes (uxp-C-R2-03)
    elif st == "Phosphor":
        if on:
            e.box(p, r, t["accent"])
        fg = t["bg"] if on else t["text"]
        name(c, p, r.x() + 10, cy, (text if c.beg else "[%d] %s" % (n, text.upper())), c.mono(13, True), fg, r.width() - 20)
    else:
        if on:
            e.box(p, r, t["select"])
        name(c, p, r.x() + 12, cy, text, c.f(13), row_ink(c, t["select"]) if on else ink, r.width() - 20)


def toc_back(c, p, r):
    sk().back_for(c, p, r)
    st = "" if c.legacy else c.st
    if st in ("Atlas", "Signal / Voltage", "Swiss", "Blueprint", "Root"):
        c.eng.vline(p, r.right() - .5, r.y(), r.bottom(), c.t["text"] if st != "Root" else c.t["muted"], 2 if st == "Swiss" else 1, None if st == "Swiss" else .5)


def make_toc(win):
    base = sk().PaintView

    class Toc(base):
        def item_h(self, it):
            k = "" if self.c().legacy else self.c().st
            if it.get("cap"):
                return CAP_H
            c = self.c()
            mono = k in ("Root", "Phosphor", "Scope", "Blueprint")
            text = it["text"].upper() if k == "Phosphor" and not c.beg else it["text"]
            room = self.viewport().width() - {"Sleek": 30, "Atlas": 70, "Fiber": 50, "Studio": 44, "Swiss": 34, "Phosphor": 20, "Scope": 40}.get(k, 28)
            f = c.mono(13, k == "Phosphor") if mono else c.serif(14, True) if k == "Atlas" else c.f(14 if k == "Swiss" else 13, k in ("Signal / Voltage", "Studio"))
            said = "[99] " + text if k == "Phosphor" and not c.beg else text      # as drawn, with its number
            two = self.viewport().width() > 80 and sk().twid(said, f) > room
            return TOC_H.get(k, 32) + ((18 if k == "Phosphor" else 14) if two else 0)

        def paint_back(self, c, p, r):
            toc_back(c, p, r)

        def paint_item(self, c, p, r, it, sel, hov, row):
            toc_item(c, p, r, it, sel, hov, row)

    return Toc(win, "helpTopics")


# a short window (compact cards): form -> (height around the lines, the question's face, the width its frame takes)
COMPACT_FORMS = {
    "card": (22, lambda c: c.serif(15, True) if c.st == "Atlas" else c.mono(13, True) if c.st == "Blueprint" else c.f(14, True), 26),
    "strip": (20, lambda c: c.mono(13, True) if c.st == "Scope" else c.f(14, True), 26),
    "tile": (24, lambda c: c.f(14, True), 28),
    "menu": (8, lambda c: c.mono(12, True), 20),         # Phosphor's lines in a short window: one row each, the index keeps the room
}


class QuickCard(QtWidgets.QAbstractButton):
    """A big "start here" card: the look's own frame, a title, one line."""

    def __init__(self, win, title, body):
        super().__init__()
        self.win = win
        nb = lambda s: s.replace(" ?", "\u00a0?").replace(" !", "\u00a0!").replace(" :", "\u00a0:")      # noqa: E731
        self.title, self.body = nb(title), nb(body)          # French: the mark never leaves its word (M-218)
        self.peers = ()
        self.setObjectName("helpCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(100)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                           QtWidgets.QSizePolicy.Fixed)
        self.setAccessibleName(title)
        self.setToolTip(body)
        self.setFocusPolicy(Qt.StrongFocus)
        self.form, self.idx = "card", 1
        self.compact = False                 # a short window: the question alone, the article keeps the room

    def set_form(self, form):
        """card (a box), row (a board line), strip (a tall channel), line
        (a ruled sentence, no box)."""
        self.form = form
        big = 16777215
        pol = QtWidgets.QSizePolicy
        if self.compact and form in COMPACT_FORMS:
            self.setMinimumWidth(0)
            self.setMaximumWidth(big)
            self.setSizePolicy(pol.Expanding, pol.Fixed)
            self.setFixedHeight(self._need())
        elif form == "strip":
            self.setMinimumWidth(0)             # Studio, Scope: three channels across the page
            self.setMaximumWidth(big)
            self.setFixedHeight(112 if self.win.style_name() == "Studio" else 128)
            self.setSizePolicy(pol.Expanding, pol.Fixed)
            self.fit_height()
        else:
            self.setMinimumWidth(0)
            self.setMaximumWidth(big)
            h = {"row": 58, "line": 38, "node": 78, "pill": 44, "ask": 40, "tile": 92, "vnode": 104}.get(form, 96)
            self.setFixedHeight(h)
            self.setSizePolicy(pol.Expanding, pol.Fixed)
            self.fit_height()
        self.update()

    def _need(self):
        """The height this card's words take at its width, so none is cut (M-191)."""
        c = sk().ctx(self.win)
        e, W, f = c.eng, max(120, self.width()), self.form
        st = self.win.style_name()
        n = lambda s, font, w, m: len(e.wrap(s, font, max(40, w), m))      # noqa: E731
        if self.compact and f in COMPACT_FORMS:
            side = [q for q in (self, *self.peers) if q.width() > 100] or [self]                  # side by side: one height
            said = max(len(self._short_body(c, q)) for q in side)
            return COMPACT_FORMS[f][0] + 18 * max(len(self._short_lines(c, q)) for q in side) + (16 * said + 4 if said else 0)
        if f == "vnode":            # the title's lines, the body's, and "Open" under them (fr: two and two, over each other)
            return max(104, 52 + 19 * n(self.title, c.f(15, True), W - 34, 2) + 16 * n(self.body, c.f(12), W - 34, 2))
        if f == "ask":
            return 40 if n(self.title, c.f(13, True), W - 44, 2) == 1 else 58
        if f == "pill":
            return 44 if n(self.title, c.f(14, True), W - 40, 2) == 1 else 62
        if f == "line" and st == "Swiss":
            k = max(n(self.title, c.f(15, True), W * .42, 3), n(self.body, c.f(13), W * .58 - 30, 3))
            return 20 + 18 * k
        if f in ("line", "menu") and st == "Phosphor":
            return 24 + 17 * n(self.title if c.beg else self.title.upper(), c.mono(13, True), W - 30, 2) + 15 * n(self.body, c.mono(11), W - 30, 3)
        if f == "strip":
            mono = st == "Scope"
            tf = c.mono(14, True) if mono else c.f(15, True)
            bf = c.mono(12) if mono else c.f(13)
            return (24 if mono else 30) + 20 * n(self.title, tf, W - 28, 3) + 6 + 17 * n(self.body, bf, W - 28, 5) + 32
        if f == "card":
            mono = st in ("Scope", "Blueprint", "Root", "Phosphor")
            tf = c.mono(14, True) if mono else c.serif(17, True) if st == "Atlas" else c.f(16, True)
            bf = c.mono(12) if mono else c.serif(14) if st == "Atlas" else c.f(13)
            return 46 + 21 * n(self.title, tf, W - 42, 3) + 17 * n(self.body, bf, W - 42, 3) + (20 if st == "Blueprint" else 0)
        return 0

    def _short_lines(self, c, card):
        """A compact card's words: the question alone, over two lines at most."""
        f, pad = COMPACT_FORMS[self.form][1:]
        return c.eng.wrap(card.title, f(c), max(40, card.width() - pad), 2)

    def _short_face(self, c):
        return c.mono(12) if c.st == "Blueprint" else c.serif(13) if c.st == "Atlas" else c.f(13)

    def _short_body(self, c, card):
        """A compact card still says its sentence, over two lines at most: a title alone in a box read as a tab head."""
        if self.form != "card":
            return []
        return c.eng.wrap(card.body, self._short_face(c), max(40, card.width() - COMPACT_FORMS[self.form][2]), 2)

    def _paint_compact(self, p, c):
        e, t = c.eng, c.t
        W, H = self.width(), self.height()
        hov = self.underMouse() or self.hasFocus()
        font = COMPACT_FORMS[self.form][1](c)
        lines = self._short_lines(c, self)
        ink, x = t["text"], 14
        if self.form == "tile":                      # Signal: the flap tile
            fill, ink = (t["surf"], t["text"]) if c.dark else (t["text"], t["bg"])
            r = QRectF(1, 2, W - 2, H - 4)
            e.box(p, r, t["accent"] if hov else fill, t["border"] if c.dark else None, 1, 2)
            if hov:
                ink = t["on_accent"]
        else:
            e.paint_card(p, QRectF(1, 1, W - 2, H - 2), c.st, t, selected=hov, dark=c.dark)
        said = self._short_body(c, self)
        y = H / 2 - 9 * (len(lines) - 1) - (8 * len(said) + 2 if said else 0)
        for ln in lines:
            sk().tx(c, p, x, y, ln, font, ink, W - x - 10)
            y += 18
        y += 3
        for ln in said:
            sk().tx(c, p, x, y, ln, self._short_face(c), t["muted"], W - x - 10)
            y += 16
        if self.hasFocus():
            p.setPen(QtGui.QPen(QtGui.QColor(self.win.tok("focus")), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(1, 1, W - 2, H - 2)

    def fit_height(self):
        h = self._need()
        if h and self.form in ("strip", "card") and not self.compact:          # side by side they share the tallest (imp-B-R3-02)
            floor = 96 if self.form == "card" else 112 if self.win.style_name() == "Studio" else 128
            h = max([floor] + [q._need() for q in self.peers])
            for q in self.peers:
                if q.form == self.form and q.height() != h:
                    q.setFixedHeight(h)
            return
        if h and h != self.height():
            self.setFixedHeight(h)
        if h and self.form == "line" and self.win.style_name() == "Swiss":      # the column that holds them grows with them
            box = self.parentWidget()
            need = sum(q.maximumHeight() for q in self.peers)
            if box.minimumHeight() != need:
                box.setMinimumHeight(need)
                box.updateGeometry()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            QtCore.QTimer.singleShot(0, self.fit_height)

    def sizeHint(self):
        return QtCore.QSize(260, 96)

    def _paint_other(self, p, c):
        """The non-card forms; each in its look's idiom."""
        e, t = c.eng, c.t
        st = "" if c.legacy else c.st
        W, H = self.width(), self.height()
        hov = self.underMouse() or self.hasFocus()
        tx, ink, mu = sk().tx, t["text"], t["muted"]
        if self.form == "tile":                      # Signal: a flap tile, the question in sentence case (M-104: no numbers, no capitals)
            fill, tink = (t["surf"], t["text"]) if c.dark else (t["text"], t["bg"])
            r = QRectF(1, 2, W - 2, H - 4)
            e.box(p, r, t["accent"] if hov else fill, t["border"] if c.dark else None, 1, 2)
            if hov:
                tink = t["on_accent"]
            lines = e.wrap(self.body, c.f(13), W - 32, 2)
            y = H / 2 - 9 * len(lines)
            tx(c, p, 16, y - 2, self.title, c.f(15, True), tink, W - 32)
            for i, ln in enumerate(lines):
                tx(c, p, 16, y + 22 + i * 17, ln, c.f(13), tink, W - 32)
        elif self.form == "ask":                     # Classic: a square button, the question and an arrow (M-164)
            r = QRectF(1, 2, W - 2, H - 4)
            e.box(p, r, t["raised"] if hov else t["surf"], t["accent"] if hov else t["border"], 1, radius=2)
            lines = e.wrap(self.title, c.f(13, True), W - 44, 2)
            for i, ln in enumerate(lines):
                tx(c, p, 12, H / 2 + (i - (len(lines) - 1) / 2) * 18, ln, c.f(13, True), ink, W - 44)
            tx(c, p, W - 12, H / 2, "\u2192", c.f(14, True), t["accent"], al="r")
        elif self.form == "row":                       # Signal: a board line
            if hov:
                e.box(p, QRectF(0, 0, W, H), t["text"])
                ink = mu = t["bg"]
            e.hline(p, 0, W, 1, t["text"], 2)
            tx(c, p, 8, 22, self.title, c.f(15, True), ink, W - 16)
            tx(c, p, 8, 42, self.body, c.f(12), mu, W - 16)
        elif self.form == "node":                    # Fiber: a node on a line, no box
            ac = t["accent"]
            r0 = 7 if hov else 5
            end = 64 if not hov else 96          # a short stub, not a slider track; it reaches out when pointed at
            e.hline(p, 8, end, 16, t["muted"], 2, .6)
            p.setPen(QtGui.QPen(QtGui.QColor(ac), 2))
            p.drawLine(QtCore.QPointF(end - 8, 10), QtCore.QPointF(end, 16))
            p.drawLine(QtCore.QPointF(end - 8, 22), QtCore.QPointF(end, 16))
            p.setPen(QtGui.QPen(QtGui.QColor(ac), 2))
            p.setBrush(QtGui.QColor(ac) if hov else QtGui.QColor(t["bg"]))
            p.drawEllipse(QRectF(8 - r0, 16 - r0, 2 * r0, 2 * r0))
            tx(c, p, 4, 42, self.title, c.f(15, True), ink, W - 16)
            tx(c, p, 4, 62, self.body, c.f(12), mu, W - 16)
        elif self.form == "vnode":                   # Fiber: the three questions, each its own node, at the page's left
            ac = t["accent"]
            e.dot(p, 10, 18, 8 if hov else 6, ac if hov else t["bg"], ring=ac)
            e.hline(p, 18, 40, 18, ac, 2, .5)
            for i, ln in enumerate(e.wrap(self.title, c.f(15, True), W - 34, 2)):
                tx(c, p, 30, 40 + i * 19, ln, c.f(15, True), ac if hov else ink, W - 34)
            n = len(e.wrap(self.title, c.f(15, True), W - 34, 2))
            for i, ln in enumerate(e.wrap(self.body, c.f(12), W - 34, 2)):
                tx(c, p, 30, 40 + n * 19 + 2 + i * 16, ln, c.f(12), mu, W - 34)
            tx(c, p, 30, H - 12, T("Open"), c.f(12, True), ac)
        elif self.form == "pill":                    # Sleek: a rounded ask-chip
            r = QRectF(1, 3, W - 2, H - 6)
            p.setPen(QtGui.QPen(QtGui.QColor(t["accent"] if hov else t["border"]), 1.5 if hov else 1))
            p.setBrush(QtGui.QColor(t["surf"]))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            lines = e.wrap(self.title, c.f(14, True), W - 40, 2)
            for i, ln in enumerate(lines):
                tx(c, p, 20, H / 2 + (i - (len(lines) - 1) / 2) * 19, ln, c.f(14, True), ink, W - 40)
        elif self.form == "strip":                   # Scope / Studio: a channel
            r = QRectF(1, 1, W - 2, H - 2)
            e.paint_card(p, r, st, t, selected=hov, dark=c.dark)
            if st == "Studio":
                tw = W - 28
            else:
                tw = W - 28
            tf = c.mono(14, True) if st == "Scope" else c.f(15, True)
            bf = c.mono(12) if st == "Scope" else c.f(13)
            y = 24 if st == "Scope" else 30
            tl = e.wrap(self.title, tf, tw, 3)
            for ln in tl:
                tx(c, p, 14, y, ln, tf, ink)
                y += 20
            y += 6
            for ln in e.wrap(self.body, bf, tw, max(1, min(5, int((H - 8 - y) // 17)))):
                tx(c, p, 14, y, ln, bf, mu)
                y += 17
            tx(c, p, 14, H - 16, T("Open"), c.f(12, True), t["accent"])     # a verb, not a fader
        else:                                        # line: Swiss / Root / Phosphor
            cy = H // 2
            if st == "Swiss":
                e.box(p, QRectF(0, cy - 5, 10, 10), t["accent"])
                for x, s_, f_, col, w_ in ((22, self.title, c.f(15, True), ink, W * .42 - 8), (22 + W * .42, self.body, c.f(13), mu, W * .58 - 30)):
                    lines = e.wrap(s_, f_, w_, 3)
                    for i, ln in enumerate(lines):
                        tx(c, p, x, cy + (i - (len(lines) - 1) / 2) * 18, ln, f_, col, w_)
                e.hline(p, 0, W, H - 1, t["text"], 1 if not hov else 3)
            elif st == "Root":
                tx(c, p, 4, cy, "" if c.beg else "$ faq", c.mono(13), mu)
                bx = 4 if c.beg else 62
                tx(c, p, bx, cy, self.title, c.mono(13, True), ink, W * .36)
                tx(c, p, bx + W * .36, cy, ("" if c.beg else "# ") + self.body, c.mono(12), mu, W * .64 - 70)
                if hov:
                    e.hline(p, 62, W - 4, H - 4, t["accent"], 1)
            else:
                tx(c, p, 4, cy, "" if c.beg else ">", c.mono(14, True), t["accent"])
                tl = e.wrap(self.title if c.beg else self.title.upper(), c.mono(13, True), W - 30, 2)
                y = 14
                for ln in tl:
                    tx(c, p, 24, y, ln, c.mono(13, True), t["accent"] if hov else ink, W - 30)
                    y += 17
                for ln in e.wrap(self.body, c.mono(11), W - 30, 3):
                    tx(c, p, 24, y, ln, c.mono(11), mu, W - 30)
                    y += 15
        if self.hasFocus():
            p.setPen(QtGui.QPen(QtGui.QColor(self.win.tok("focus")), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(1, 1, W - 2, H - 2)

    def paintEvent(self, _ev):
        c = sk().ctx(self.win)
        e, t = c.eng, c.t
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        if self.compact and self.form in COMPACT_FORMS:
            self._paint_compact(p, c)
            p.end()
            return
        if self.form != "card":
            self._paint_other(p, c)
            p.end()
            return
        r = QRectF(1, 8, self.width() - 2, self.height() - 10)
        hov = self.underMouse() or self.hasFocus()
        e.paint_card(p, r, c.st, t, selected=hov, dark=c.dark)
        st = "" if c.legacy else c.st
        x = r.x() + (16 if st not in ("Root", "Phosphor") else 12)
        tf = c.f(16, True) if st not in ("Atlas",) else c.serif(17, True)
        if st in ("Root", "Phosphor", "Scope", "Blueprint"):
            tf = c.mono(14, True)
        y = r.y() + 22
        for ln in e.wrap(self.title, tf, r.width() - 40, 3):
            sk().tx(c, p, x + 4, y, ln, tf, t["text"], r.width() - 40)
            y += 21
        bf = c.f(13) if st != "Atlas" else c.serif(14)
        if st in ("Root", "Phosphor", "Scope", "Blueprint"):
            bf = c.mono(12)
        y += 3
        for ln in e.wrap(self.body, bf, r.width() - 40, 3):
            sk().tx(c, p, x + 4, y, ln, bf, t["muted"])
            y += 17
        if st == "Blueprint":
            sk().tx(c, p, x + 4, self.height() - 16, T("Open"), c.f(12, True), t["accent"])
        if self.hasFocus():
            p.setPen(QtGui.QPen(QtGui.QColor(self.win.tok("focus")), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(1, 1, self.width() - 2, self.height() - 2)
        p.end()

    def enterEvent(self, ev):
        super().enterEvent(ev)
        self.update()

    def leaveEvent(self, ev):
        super().leaveEvent(ev)
        self.update()


def heading_html(c, title, n):
    """The article's heading, in the look's own face."""
    st = "" if c.legacy else c.st
    fam = lambda role: c.eng.rich_css(c.st, role)      # noqa: E731
    t = c.t
    esc = qa.QtInspector._esc
    ti = esc(title)
    if st == "Swiss":
        return (f"<div style='font-family:{fam('display')};font-size:24px;"
                f"font-weight:800;color:{t['text']}'><span style='background-color:"
                f"{t['accent']}'>&nbsp;&nbsp;&nbsp;</span>&nbsp;{ti}</div><hr>")
    if st == "Atlas":
        return (f"<div style='font-family:{fam('serif')};font-size:30px;"
                f"font-weight:700;color:{t['text']}'>{ti}</div><hr>")
    if st == "Root" and c.beg:
        return (f"<div style='font-family:{fam('mono')};font-size:16px;"
                f"font-weight:700;color:{t['text']}'>{ti}</div><br>")
    if st == "Root":
        return (f"<div style='font-family:{fam('mono')};font-size:13px;"
                f"font-weight:700;color:{t['text']}'>{esc(T('NAME'))}</div>"
                f"<div style='font-family:{fam('mono')};font-size:14px;"
                f"color:{t['text']}'>&nbsp;&nbsp;&nbsp;&nbsp;{ti} - "
                f"{esc(T('help page'))}</div><br>")
    if st == "Phosphor":
        return (f"<div style='font-family:{fam('mono')};font-size:16px;"
                f"font-weight:700;color:{t['accent']}'>{'' if c.beg else '&gt; '}{ti if c.beg else ti.upper()}</div>"
                f"<div style='font-family:{fam('mono')};color:{t['muted']}'>"
                f"{'-' * 40}</div><br>")
    if st == "Blueprint":
        return (f"<div style='font-family:{fam('mono')};font-size:22px;"
                f"font-weight:700;color:{t['text']}'>{ti.upper()}</div><hr>")
    if st == "Scope":
        return (f"<div style='font-family:{fam('mono')};font-size:20px;"
                f"font-weight:700;color:{t['accent']}'>{ti.upper()}</div><hr>")
    if st == "Studio":
        return (f"<div style='font-size:24px;font-weight:700;color:"
                f"{t['text']}'>{ti}</div><hr>")
    if st == "Fiber":
        return (f"<div style='font-size:26px;font-weight:700;color:"
                f"{t['text']}'>{ti}</div><div style='color:{t['accent']}'>"
                f"&#9473;&#9473;&#9473;&#9473;</div><br>")
    return (f"<div style='font-size:26px;font-weight:700;color:{t['text']}'>"
            f"{ti}</div><br>")


# ---------------------------------------------------------------------------
#  Composition: each look arranges the same parts its own way (round I)
# ---------------------------------------------------------------------------
# the article's line length, in px of the page it wraps in (the document's 20 px margins included)
HELP_MEASURE = {"": 680, "Signal / Voltage": 560}
FILL = {"D", "A", "T", "Q"}          # parts that take the column's whole height


def compose(host, parts, spec):
    """Rebuild `host`'s layout from `spec`: ("h"|"v", [child, ...], [stretch,
    ...]) where a child is a part's name or another spec. Parts are re-parented,
    never recreated, so focus, text and state survive a look change."""
    old = host.layout()
    if old is not None:
        # take every part out first, then drop the old boxes
        for w in parts.values():
            w.setParent(None)
        shiboken6.delete(old)          # (a layout dropped on a throwaway widget left a dead wrapper that the next one reused)

    def build(sp):
        kind, kids, stretch, *rest = sp
        lay = QtWidgets.QHBoxLayout() if kind == "h" else QtWidgets.QVBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(rest[0] if rest else 12)
        for i, k in enumerate(kids):
            s = stretch[i] if i < len(stretch) else 0
            if k is None:
                lay.addStretch(1)
            elif isinstance(k, str):
                if kind == "h" and k not in FILL:
                    lay.addWidget(parts[k], s, Qt.AlignTop)
                else:
                    lay.addWidget(parts[k], s)
                parts[k].show()
            else:
                lay.addLayout(build(k), s)
        return lay
    top = build(spec)
    host.setLayout(top)


# which parts sit where, per look. Q = quick answers, T = search + topic
# list, A = the article and its buttons
HELP_FORMS = {
    # Swiss in a short window: questions over the index, the article in the whole other column
    "Swiss short": ("h", [("v", ["Q", "T"], [0, 1], 8), "A"], [0, 1], 28),
    # Classic (Legacy): the three questions and the article share one column that fills the row, the index at its right
    # (on a very wide screen the pair stops growing and stands in the middle)
    "": ("h", [None, ("v", ["Q", "A"], [0, 1], 12), "T", None], [1, 100, 0, 1], 8),
    # calm cards: the three questions as cards over an index rail and one article
    "Sleek": ("h", [("v", ["Q", "A"], [0, 1], 12), "T"], [1, 0], 24),
    # departure board: the article is the board, the questions are its rows
    "Signal / Voltage": ("v", ["Q", ("h", ["T", "A"], [0, 1], 16)], [0, 1], 14),
    # field guide: the article, and a marginal column of stacked "see also" questions over the index
    "Atlas": ("v", ["Q", ("h", ["A", "T"], [1, 0], 24)], [0, 1], 14),
    # instrument: index | screen | channel strips of questions
    "Scope": ("h", ["T", ("v", ["Q", "A"], [0, 1], 12)], [0, 1], 12),
    # one fibre down the left (the questions as its stations), the article in the middle, the topic tree on the right
    "Fiber": ("h", [("v", ["Q", None], [0, 1], 0), "A", "T"], [0, 1, 0], 22),
    # drawing sheet: article and schedule side by side, the legend strip below both
    "Blueprint": ("v", ["Q", ("h", ["A", "T"], [1, 0])], [0, 1], 12),
    # mixing desk: a bank of preset keys (the questions) over the topic bus at the left, the article in all the rest
    # (hal-B-R4-04: three cards across over an article was Blueprint's page too)
    "Studio": ("h", [("v", ["Q", "T"], [0, 1], 8), "A"], [0, 1], 16),
    # grid: a wide numbered index in the left third; ruled questions over the article
    "Swiss": ("h", ["T", ("v", ["Q", "A"], [0, 1], 6)], [0, 1], 28),
    # man page: questions as shell lines, a full-width ls band, then the page
    "Root": ("v", ["Q", "T", "A"], [0, 0, 1], 6),
    # man page in a short window: the ls listing beside the page, so the page keeps the height
    "Root short": ("v", ["Q", ("h", ["T", "A"], [0, 1], 16)], [0, 1], 6),
    # menu screen: questions over the menu on the left, the text on the right
    "Phosphor": ("h", [("v", ["Q", "T"], [0, 1], 8), "A"], [0, 1], 14),
}
HELP_Q = {"": "ask", "Sleek": "card", "Signal / Voltage": "tile", "Atlas": "card",
          "Scope": "strip", "Fiber": "vnode", "Blueprint": "card",
          "Studio": "strip", "Swiss": "line", "Root": "line",
          "Phosphor": "menu"}
HELP_T = {"": 280, "Signal / Voltage": 300, "Atlas": 340, "Scope": 250, "Fiber": 260,
          "Blueprint": 280, "Studio": 250, "Swiss": 340, "Root": 0,
          "Phosphor": 320, "Sleek": 268}

SRC_FORMS = {
    # calm: the sources as open cards across the width; the check beside them, as tall as the list
    "Sleek": ("h", ["L", "R"], [3, 1], 18),
    # departure board: the check runs along the top as a ticker, the board of tiles under it, the selected row's detail last
    "Signal / Voltage": ("v", ["R", "L", None], [0, 0, 1], 12),
    # plate: a wide ledger of numbered plates, a narrow marginal-note column beside it carrying the detail and the check
    "Atlas": ("h", ["L", ("v", ["D", "R", None], [0, 0, 1], 18)], [3, 1], 28),
    # a short plate: the check under the ledger, so the marginal note has the column's height and nothing scrolls (uns-A-R2-11)
    "Atlas short": ("h", [("v", ["L", "R"], [1, 0], 12), ("v", ["D", None], [0, 1])], [3, 1], 28),
    # the smallest windows (880x560): the list has the whole width and the check is its last row
    "tiny stacked": ("v", ["L", "R"], [1, 0], 8),
    # instrument: register and the selected record side by side, the check under them
    "Scope": ("v", [("h", ["L", "D"], [3, 1], 12), "R", None], [0, 0, 1], 12),
    # nodes: every source a node, lines join them to one hub (the check), the selected node's detail under the hub
    "Fiber": ("h", [("v", ["L", None], [0, 1], 10), "J", ("v", ["R", "D", None], [0, 0, 1], 12)], [3, 0, 2], 0),
    # drawing sheet: the schedule over two panels, the title block (the check) at the bottom edge
    "Blueprint": ("v", [("h", ["L", "D"], [3, 1], 16), "R", None], [0, 0, 1], 12),
    # desk: the selected source's detail in a left bus, register over the check on the right
    "Studio": ("h", [("v", ["D", None], [0, 1]), ("v", ["L", "R", None], [0, 0, 1], 12)], [0, 1], 14),
    # grid: the check as a left third, register in the middle, the detail in a right third; no boxes
    "Swiss": ("h", [("v", ["R", None], [0, 1]), ("v", ["L", None], [0, 1]), ("v", ["D", None], [0, 1])], [2, 5, 2], 24),
    "Swiss narrow": ("v", ["L", ("h", ["R", "D"], [1, 2], 24), None], [0, 0, 1], 12),
    # terminal: register, check, then the selected record as a man page
    "Root": ("v", ["L", "R", "D", None], [0, 0, 0, 1], 8),
    # a short window: the check and the man page side by side under the register, so the page is not cut (M-186)
    "Root short": ("v", ["L", ("h", ["R", "D"], [1, 1], 12), None], [0, 0, 1], 8),
    # text-mode windows, one per source, then the log line and the status line
    "Phosphor": ("v", ["L", "R", None], [0, 0, 1], 10),
}
SRC_W = {"Studio": 260, "Swiss": 0}
SRC_ABOUT = {"Atlas", "Scope", "Fiber", "Blueprint", "Studio", "Swiss", "Root"}   # looks that show the "About this source" pane


class Joins(QtWidgets.QWidget):
    """Fiber, Sources: a line from each source node's port to the hub (the reported-vs-observed card)."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedWidth(96)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        e, t = c.eng, c.t
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        tree, hub = v.tree, v.recon_frame
        if not (tree.isVisible() and hub.isVisible()):
            p.end()
            return
        W = self.width()
        hy = hub.mapTo(self, QtCore.QPoint(0, 0)).y() + hub.height() / 2
        n = tree.pm.rowCount()
        pen = QtGui.QPen(QtGui.QColor(t["accent"]), 2)
        for i in range(n):
            if tree.pm.items[i].get("kind") == "add":       # a helper not connected has nothing to join
                continue
            rc = tree.visualRect(tree.pm.index(i, 0))
            y = tree.viewport().mapTo(self, QtCore.QPoint(0, rc.center().y())).y()
            path = QtGui.QPainterPath(QtCore.QPointF(0, y))
            path.cubicTo(W * .55, y, W * .45, hy, W, hy)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        e.dot(p, W - 1, hy, 6, t["accent"], ring=t["bg"])
        p.end()
