"""Packets: the parts that give three looks their own page (round K).

* Sleek   "mail": a two-line list at the left, a reading pane at the right
  (the packet's summary card, its fields, its bytes).
* Signal  "board": a departure board of split-flap tiles, with the selected
  packet as a boarding-pass ticket beside the Details / Bytes tabs.
* Studio  "console": a meter bridge of protocol channels over the list; a
  channel is a filter, its meter the share of recent packets.

A helper module of mw_qt_tabs_tools (the views stay there)."""
from __future__ import annotations

import itertools
import sys

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRectF

from mw_qt_app import T


def sk():
    return sys.modules.get("mw_qt_tabs_tools_skin") or __import__(
        "mw_qt_tabs_tools_skin")


def mix(a, b, k):
    """Colour a, k of the way to colour b."""
    ca, cb = QtGui.QColor(a), QtGui.QColor(b)
    return QtGui.QColor(*(int(x + (y - x) * k) for x, y in (
        (ca.red(), cb.red()), (ca.green(), cb.green()), (ca.blue(), cb.blue()))))


def kind_col(c, proto):
    kind = sk().PROTO_KIND.get(str(proto).upper(), "other")
    return c.kc(kind)


def arrow_text(view, d):
    return "%s  →  %s" % (view.addr(d["src_ip"], d["src_mac"]),
                               view.addr(d["dst_ip"], d["dst_mac"]))


# ---------------------------------------------------------------------------
#  Sleek: a mail-style list row (two lines, one wide column)
# ---------------------------------------------------------------------------
class MailDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def paint(self, p, opt, idx):
        v = self.view
        rows = v.model_.rows
        if idx.column() != 0 or idx.row() >= len(rows):
            return
        d = rows[idx.row()]
        c = sk().ctx(v.win)
        e, t, tx = c.eng, c.t, sk().tx
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        r = QRectF(opt.rect)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(opt.rect, QtGui.QColor(t["bg"]))
        card = r.adjusted(6, 3, -6, -3)
        col = kind_col(c, d["proto"])
        if sel:
            e.box(p, card, mix(t["surf"], t["accent"], .14), t["accent"], 1.2, 10)
        else:
            e.hline(p, r.x() + 16, r.right() - 16, r.bottom() - .5, t["border"], 1, .6)
        x0, w = card.x() + 14, card.width() - 28
        y1, y2 = card.y() + card.height() * .34, card.y() + card.height() * .72
        proto = str(d["proto"])
        pf = c.f(12, True)
        cw = min(w * .3, sk().twid(proto, pf) + 18)
        e.box(p, QRectF(x0, y1 - 10, cw, 20), mix(t["bg"], col, .16), None, 1, 10)
        tx(c, p, x0 + cw / 2, y1, proto, pf, t["text"], cw - 6, "c")
        tw = 64
        tx(c, p, x0 + w, y1, v.time_text(d), c.nf(12), t["muted"], tw, "r")
        tx(c, p, x0 + cw + 10, y1, arrow_text(v, d), c.f(13, True), t["text"], w - cw - tw - 24)
        info = v.model_.data(idx.siblingAtColumn(7))
        tx(c, p, x0, y2, "#%s  ·  %s" % (d["no"], info), c.f(12), t["muted"], w)
        p.restore()

    def sizeHint(self, opt, idx):
        return QtCore.QSize(opt.rect.width(), 56)


class Summary(QtWidgets.QWidget):
    """Sleek: the selected packet as a card header (protocol chip, who to whom, size and time)."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedHeight(84)
        self.setAccessibleName(T("Selected packet"))

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        e, t, tx = c.eng, c.t, sk().tx
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height()
        i = v.table.currentIndex()
        if not i.isValid() or i.row() >= len(v.model_.rows):
            tx(c, p, 4, H / 2, T("Select a packet above to see its fields."), c.f(14), t["muted"], W - 8)
            p.end()
            return
        d = v.model_.rows[i.row()]
        col = kind_col(c, d["proto"])
        proto = str(d["proto"])
        pf = c.f(13, True)
        cw = sk().twid(proto, pf) + 20
        e.box(p, QRectF(4, 10, cw, 24), mix(t["bg"], col, .18), None, 1, 12)
        tx(c, p, 4 + cw / 2, 22, proto, pf, t["text"], cw - 6, "c")
        tx(c, p, 4 + cw + 12, 22, "#%s" % d["no"], c.nf(14, True), t["muted"])
        tx(c, p, 4, 52, arrow_text(v, d), c.f(16, True), t["text"], W - 8)
        tx(c, p, 4, 74, "%s %s  ·  %s %s" % (T("Length"), d["length"], T("Time"), v.time_text(d)),
           c.nf(13), t["muted"], W - 8)
        p.end()


# ---------------------------------------------------------------------------
#  Signal: split-flap tiles and the boarding-pass ticket
# ---------------------------------------------------------------------------
class FlapDelegate(QtWidgets.QStyledItemDelegate):
    """Every cell is a flap tile: a dark block, a hairline across the middle, mono capitals."""

    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def paint(self, p, opt, idx):
        v = self.view
        c = sk().ctx(v.win)
        e, t, tx = c.eng, c.t, sk().tx
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(opt.rect, QtGui.QColor(t["bg"]))
        r = QRectF(opt.rect).adjusted(2, 3, -2, -3)
        tile = t["accent"] if sel else (t["surf"] if c.dark else t["text"])
        ink = t["on_accent"] if sel else (t["text"] if c.dark else t["bg"])
        e.box(p, r, tile, t["border"] if c.dark and not sel else None, 1, 2)
        for hx in (r.x() + 3.5, r.right() - 3.5):               # the flap's hinge pins
            e.dot(p, hx, r.center().y(), 1.5, t["bg"], a=.8)
        col = idx.column()
        txt = str(idx.data() or "")
        al = "r" if col in (0, 1, 5, 6) else "l"
        f = c.mono(14, True)
        cy = r.center().y()
        if col == 4:
            k = kind_col(c, txt)
            ink = ink if sel else (k if c.dark else mix(k, "#ffffff", .35))
        x = r.right() - 10 if al == "r" else r.x() + 10
        tx(c, p, x, cy, txt.upper() if col in (2, 3, 4, 7) else txt, f, ink, r.width() - 20, al)
        p.restore()


class Ticket(QtWidgets.QWidget):
    """Signal: the selected packet as a boarding pass (big number, from, to, size), a perforation at its edge."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedWidth(300)
        self.setAccessibleName(T("Selected packet"))

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        e, t, tx = c.eng, c.t, sk().tx
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height()
        ink = t["bg"] if not c.dark else t["text"]
        tile = t["text"] if not c.dark else t["surf"]
        e.box(p, QRectF(0.5, 0.5, W - 1, H - 1), tile, t["border"] if c.dark else None, 1, 2)
        for y in range(10, H - 8, 12):              # the perforation along the right edge
            e.dot(p, W - 1, y, 2.2, t["bg"])
        mu = mix(ink, tile, .35)
        i = v.table.currentIndex()
        if not i.isValid() or i.row() >= len(v.model_.rows):
            tx(c, p, 16, H / 2, T("No packet selected"), c.mono(13, True), mu, W - 40)
            p.end()
            return
        d = v.model_.rows[i.row()]
        k = kind_col(c, d["proto"])
        tx(c, p, 16, 20, T("No."), c.mono(12, True), mu)
        tx(c, p, 16, 48, str(d["no"]), c.mono(28, True), ink, W - 140)
        pr = str(d["proto"]).upper()
        pw = sk().twid(pr, c.mono(14, True)) + 18
        e.box(p, QRectF(W - 28 - pw, 12, pw, 26), k)
        tx(c, p, W - 28 - pw / 2, 25, pr, c.mono(14, True), t["on_accent"], pw - 4, "c")
        tx(c, p, W - 28, 54, "%s %s" % (d["length"], "B"), c.mono(14, True), ink, 120, "r")
        e.hline(p, 16, W - 24, 70, mu, 1, .6, dash=[3, 3])
        y = 90
        for lab, val in ((T("Source"), v.addr(d["src_ip"], d["src_mac"])),
                         (T("Destination"), v.addr(d["dst_ip"], d["dst_mac"]))):
            tx(c, p, 16, y, lab.upper(), c.mono(12, True), mu)
            tx(c, p, 16, y + 20, str(val).upper(), c.mono(14, True), ink, W - 44)
            y += 50
        e.hline(p, 16, W - 24, y - 8, mu, 1, .6, dash=[3, 3])
        tx(c, p, 16, y + 12, T("Time").upper(), c.mono(12, True), mu)
        tx(c, p, W - 28, y + 12, v.time_text(d), c.mono(14, True), ink, 160, "r")
        p.end()


# ---------------------------------------------------------------------------
#  Studio: the meter bridge (a channel per protocol; a click filters to it)
# ---------------------------------------------------------------------------
class Bridge(QtWidgets.QWidget):
    CH = 7

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedHeight(112)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._hit = []
        self._hover = -1
        self.setAccessibleName(T("Protocols"))
        self.setToolTip(T("Click a protocol to list only its packets."))

    def counts(self):
        v = self.view
        rows = list(itertools.islice(reversed(v.ctl.all_rows), 1500))
        out = {}
        for d in rows:
            out[d["proto"]] = out.get(d["proto"], 0) + 1
        return sorted(out.items(), key=lambda kv: -kv[1])[:self.CH], max(1, len(rows))

    def current(self):
        s = self.view.expr.text().strip().lower()
        return s[6:].strip().upper() if s.startswith("proto:") else ""

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        e, t, tx = c.eng, c.t, sk().tx
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height()
        e.box(p, QRectF(0.5, 0.5, W - 1, H - 1), mix(t["bg"], t["surf"], .8), t["border"], 1, 6)
        chans, total = self.counts()
        cur = self.current()
        self._hit = []
        gap, pad = 6, 8
        cw = min(190, (W - 2 * pad - gap * (self.CH - 1)) / self.CH)
        top = max([n for _, n in chans] or [1])
        for i, (proto, n) in enumerate(chans):
            r = QRectF(pad + i * (cw + gap), 8, cw, H - 16)
            self._hit.append((r, str(proto)))
            on = str(proto).upper() == cur
            e.box(p, r, mix(t["surf"], t["accent"], .2) if on else t["surf"],
                  t["accent"] if on else (t["muted"] if i == self._hover else t["border"]), 1.4 if on else 1, 4)
            col = kind_col(c, proto)
            segs, lit = 8, max(1, round(8 * n / top))
            mx, my, mw_ = r.x() + 12, r.y() + 10, 12
            sh = (r.height() - 40) / segs
            for s in range(segs):
                y = my + (segs - 1 - s) * sh
                e.box(p, QRectF(mx, y, mw_, sh - 2), col if s < lit else mix(t["bg"], t["muted"], .22), None, 1, 1)
            tx(c, p, r.x() + 32, r.y() + 20, str(proto).upper(), c.f(12, True), t["text"], r.width() - 38)
            tx(c, p, r.x() + 32, r.y() + 42, "%d%%" % round(100 * n / total), c.nf(14, True), col, r.width() - 38)
            tx(c, p, r.x() + 32, r.y() + 64, "%d" % n, c.nf(12), t["muted"], r.width() - 38)
        if not chans:
            tx(c, p, 16, H / 2, T("No packets yet"), c.f(13), t["muted"], W - 32)
        p.end()

    def _at(self, pos):
        for i, (r, _p) in enumerate(self._hit):
            if r.contains(QtCore.QPointF(pos)):
                return i
        return -1

    def mouseMoveEvent(self, ev):
        i = self._at(ev.position().toPoint())
        if i != self._hover:
            self._hover = i
            self.update()

    def leaveEvent(self, _ev):
        self._hover = -1
        self.update()

    def mousePressEvent(self, ev):
        i = self._at(ev.position().toPoint())
        if i < 0:
            return
        proto = self._hit[i][1]
        v = self.view
        v.expr.setText("" if self.current() == proto.upper() else "proto:%s" % proto.lower())
        v.apply()
        self.update()


class MeterDelegate(QtWidgets.QStyledItemDelegate):
    """Studio: the Length column is a channel level (a thin meter under the figure)."""

    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def paint(self, p, opt, idx):
        super().paint(p, opt, idx)
        try:
            n = int(idx.data() or 0)
        except (TypeError, ValueError):
            return
        c = sk().ctx(self.view.win)
        r = QRectF(opt.rect)
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        w = (r.width() - 16) * min(1.0, n / 1514.0)
        p.save()
        c.eng.box(p, QRectF(r.x() + 8, r.bottom() - 7, r.width() - 16, 3), mix(c.t["bg"], c.t["muted"], .25), None, 1, 1)
        c.eng.box(p, QRectF(r.x() + 8, r.bottom() - 7, w, 3), c.t["accent"] if not sel else c.t["on_accent"], None, 1, 1)
        p.restore()


# ---------------------------------------------------------------------------
#  Round N: one-column list forms for Fiber (rail), Swiss (type) and Root (log)
# ---------------------------------------------------------------------------
class _OneCol(QtWidgets.QStyledItemDelegate):
    ROW = 48

    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def sizeHint(self, opt, idx):
        return QtCore.QSize(opt.rect.width(), self.ROW)

    def setup(self, p, opt, idx):
        v = self.view
        rows = v.model_.rows
        if idx.column() != 0 or idx.row() >= len(rows):
            return None
        c = sk().ctx(v.win)
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        return rows[idx.row()], c, sel, QRectF(opt.rect)


class RailDelegate(_OneCol):
    """Fiber: a vertical rail down the list, a node per packet, and a line that
    runs from the sender to the receiver."""
    ROW = 52

    def paint(self, p, opt, idx):
        got = self.setup(p, opt, idx)
        if got is None:
            return
        d, c, sel, r = got
        v, e, t, tx = self.view, c.eng, c.t, sk().tx
        p.fillRect(opt.rect, QtGui.QColor(mix(t["bg"], t["accent"], .12) if sel else t["bg"]))
        col = kind_col(c, d["proto"])
        rx = r.x() + 20
        pen = QtGui.QPen(QtGui.QColor(t["border"]), 1.5)
        p.setPen(pen)
        p.drawLine(QtCore.QPointF(rx, r.y()), QtCore.QPointF(rx, r.bottom()))
        e.dot(p, rx, r.center().y(), 6 if sel else 4.5, col)
        x0, w = rx + 22, r.width() - 44 - 20
        y1, y2 = r.y() + r.height() * .34, r.y() + r.height() * .74
        half = w * .42
        src = v.addr(d["src_ip"], d["src_mac"])
        dst = v.addr(d["dst_ip"], d["dst_mac"])
        sf = c.f(13, True)
        sw = min(half, sk().twid(src, sf))
        tx(c, p, x0, y1, src, sf, t["text"], half)
        tx(c, p, x0 + half + 34, y1, dst, sf, t["text"], w - half - 34 - 56)
        ly = y1
        q = QtGui.QPen(QtGui.QColor(col), 1.6)
        p.setPen(q)
        lx0, lx1 = x0 + sw + 10, x0 + half + 24
        if lx1 - lx0 > 16:
            p.drawLine(QtCore.QPointF(lx0, ly), QtCore.QPointF(lx1, ly))
            p.drawLine(QtCore.QPointF(lx1, ly), QtCore.QPointF(lx1 - 5, ly - 4))
            p.drawLine(QtCore.QPointF(lx1, ly), QtCore.QPointF(lx1 - 5, ly + 4))
        tx(c, p, x0 + w, y1, str(d["length"]), c.nf(12), t["muted"], 52, "r")
        info = v.model_.data(idx.siblingAtColumn(7))
        tx(c, p, x0, y2, "%s  %s" % (d["proto"], info), c.f(12), t["muted"], w)
        p.restore()


class TypeHead(QtWidgets.QWidget):
    """Swiss: one small caption line over the type list that names what each
    column of figures is (number, who to whom, length, time)."""

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setFixedHeight(22)

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        t, tx = c.t, sk().tx
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        f, mu = c.f(11, True), t["muted"]
        W, y = self.width(), self.height() / 2 - 1
        tx(c, p, 70, y, T("No."), f, mu, 66, "r")
        tx(c, p, 90, y, T("From \u2192 to, protocol and what it is"), f, mu, W - 180)
        tm = T("Time") + (" (s)" if v.ctx.time_zero() else "")
        tx(c, p, W - 10, y, T("Length") + " / " + tm, f, mu, 150, "r")
        c.eng.hline(p, 0, W, self.height() - .5, t["text"], 1)
        p.end()


class TypeDelegate(_OneCol):
    """Swiss: type only. The packet number set large in the left margin, who to
    whom in bold, the plain-English line under it, a hairline between rows."""
    ROW = 46

    def paint(self, p, opt, idx):
        got = self.setup(p, opt, idx)
        if got is None:
            return
        d, c, sel, r = got
        v, e, t, tx = self.view, c.eng, c.t, sk().tx
        if sel:
            p.fillRect(opt.rect, QtGui.QColor(t["text"]))
        else:
            p.fillRect(opt.rect, QtGui.QColor(t["bg"]))
        fg = t["bg"] if sel else t["text"]
        mu = t["bg"] if sel else t["muted"]
        e.hline(p, r.x(), r.right(), r.bottom() - .5, t["text"] if not sel else fg, 1)
        tx(c, p, r.x() + 70, r.center().y(), str(d["no"]), c.nf(24, True), fg, 66, "r")
        x0, w = r.x() + 90, r.width() - 90 - 76
        y1, y2 = r.y() + r.height() * .34, r.y() + r.height() * .74
        tx(c, p, x0, y1, arrow_text(v, d), c.f(14, True), fg, w)
        info = v.model_.data(idx.siblingAtColumn(7))
        tx(c, p, x0, y2, "%s  /  %s" % (d["proto"], info), c.f(12), mu, w)
        tx(c, p, r.right() - 10, y1, "%s B" % d["length"], c.nf(13, True), fg, 64, "r")
        tx(c, p, r.right() - 10, y2, v.time_text(d) + (" s" if v.ctx.time_zero() else ""), c.nf(12), mu, 72, "r")
        p.restore()


class LogDelegate(_OneCol):
    """Root: one log line per packet, as the shell would print it."""
    ROW = 22

    def paint(self, p, opt, idx):
        got = self.setup(p, opt, idx)
        if got is None:
            return
        d, c, sel, r = got
        v, t, tx = self.view, c.t, sk().tx
        p.fillRect(opt.rect, QtGui.QColor(t["text"] if sel else t["bg"]))
        fg = t["bg"] if sel else t["text"]
        mu = t["bg"] if sel else t["muted"]
        f = c.mono(12)
        cy = r.center().y()
        x = r.x() + 8
        tx(c, p, x + 44, cy, str(d["no"]), f, mu, 46, "r")
        tx(c, p, x + 56, cy, v.time_text(d), f, mu, 70)
        w = r.width() - 8
        tx(c, p, x + 132, cy, "%s > %s" % (v.addr(d["src_ip"], d["src_mac"]),
                                           v.addr(d["dst_ip"], d["dst_mac"])), f, fg, min(w * .36, 360))
        x2 = x + 132 + min(w * .36, 360) + 10
        tx(c, p, x2, cy, str(d["proto"]).lower(), f, mu if sel else kind_col(c, d["proto"]), 54)
        tx(c, p, x2 + 58, cy, str(d["length"]), f, mu, 44, "r")
        info = v.model_.data(idx.siblingAtColumn(7))
        tx(c, p, x2 + 112, cy, info, f, fg, r.right() - x2 - 118)
        p.restore()
