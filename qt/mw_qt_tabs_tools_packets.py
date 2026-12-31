"""Packets: the parts that give three looks their own page (round K).

* Sleek   "mail": a two-line list at the left, a reading pane at the right
  (the packet's summary card, its fields, its bytes).
* Signal  "board": a departure board of split-flap tiles, with the selected
  packet as a boarding-pass ticket beside the Details / Bytes tabs.
* Studio  "console": a meter bridge of protocol channels over the list; a
  channel is a filter, its meter the share of recent packets.

A helper module of mw_qt_tabs_tools (the views stay there)."""
from __future__ import annotations

import sys

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRectF

import mw_qt_app as qa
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


def pair_widths(a, b, room):
    """Widths for two names in `room`: the shorter one stays whole while it can, so neither end of a line is lost."""
    if a + b <= room:
        return a, b
    half = room / 2
    if a <= half:
        return a, int(room - a)
    if b <= half:
        return int(room - b), b
    return int(half), int(half)


def pair_delegate(view, base):
    """"source  →  destination" in one cell of a narrow list, each name cut on its own."""
    class Pair(base):
        def initStyleOption(self, option, index):
            super().initStyleOption(option, index)
            if index.row() >= len(view.model_.rows):
                return
            d, fm = view.model_.rows[index.row()], option.fontMetrics
            src, dst = view.addr(d["src_ip"], d["src_mac"]), view.addr(d["dst_ip"], d["dst_mac"])
            arrow = "  \u2192  "
            a, b = fm.horizontalAdvance(src) + 1, fm.horizontalAdvance(dst) + 1
            a, b = pair_widths(a, b, option.rect.width() - fm.horizontalAdvance(arrow) - 16)
            option.text = fm.elidedText(src, Qt.ElideRight, a) + arrow + fm.elidedText(dst, Qt.ElideRight, b)
            option.textElideMode = Qt.ElideRight
    return Pair(view.table)


# ---------------------------------------------------------------------------
#  Sleek: a mail-style list row (one line: chip, from to, info, time)
# ---------------------------------------------------------------------------
MAIL_ROW = 30
MAIL_TWO = 44                   # the sentence on its own line


def mail_need(view):
    """The width one line needs: chip, both names, the sentence and the time, for nine rows in ten of the newest."""
    rows = view.model_.rows
    key = (len(rows), rows[0]["no"] if rows else 0, rows[-1]["no"] if rows else 0, sk().ctx(view.win).f(13).key())
    if getattr(view, "_mail_need", (None,))[0] != key:
        c = sk().ctx(view.win)
        f, b, small = c.f(13), c.f(13, True), c.f(12)
        got = []
        for i in range(max(0, len(rows) - 200), len(rows)):
            d = rows[i]
            got.append(sk().twid(view.addr(d["src_ip"], d["src_mac"]) + "  \u2192  ", f)
                       + sk().twid(view.addr(d["dst_ip"], d["dst_mac"]), b)
                       + sk().twid(str(view.model_.data(view.model_.index(i, 7))), small))
        got.sort()                          # 14 + 68 + 10 | names | 14 | sentence | time (58) + 10 + 14
        view._mail_need = (key, got[(len(got) - 1) * 9 // 10] + 190 if got else 0)
    return view._mail_need[1]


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
        p.fillRect(opt.rect, QtGui.QColor(mix(t["bg"], t["accent"], .14) if sel else t["bg"]))
        if sel:
            p.fillRect(QRectF(r.x(), r.y(), 3, r.height()), QtGui.QColor(t["accent"]))
        e.hline(p, r.x() + 12, r.right() - 12, r.bottom() - .5, t["border"], 1, .6)
        two = r.height() >= MAIL_TWO - 2
        x, right, cy = r.x() + 14, r.right() - 14, r.center().y() - (8 if two else 0)
        col = kind_col(c, d["proto"])
        proto = str(d["proto"])
        pf = c.f(12, True)
        cw = 68
        pw = min(cw, sk().twid(proto, pf) + 16)
        e.box(p, QRectF(x, cy - 10, pw, 20), mix(t["bg"], col, .16), None, 1, 10)
        tx(c, p, x + pw / 2, cy, proto, pf, t["text"], pw - 4, "c")
        x += cw + 10
        ts = v.time_text(d)
        if ":" not in ts:
            ts += " s"                          # seconds since the capture began: said, never a bare number
        tw = sk().twid(ts, c.nf(12)) + 4               # its own width: what it does not use goes to the names (uxp-A-R2-03)
        tx(c, p, right, cy, ts, c.nf(12), t["muted"], tw, "r")
        right -= tw + 10
        src, dst = v.addr(d["src_ip"], d["src_mac"]), v.addr(d["dst_ip"], d["dst_mac"])
        f, b = c.f(13), c.f(13, True)
        room = right - x
        arrow = "  \u2192  "
        aw = sk().twid(arrow, f)
        sw, dw = pair_widths(sk().twid(src, f) + 1, sk().twid(dst, b) + 1, room - aw)
        tx(c, p, x, cy, src, f, t["text"], sw)
        tx(c, p, x + sw, cy, arrow, f, t["muted"])
        tx(c, p, x + sw + aw, cy, dst, b, t["text"], dw)
        said = str(v.model_.data(idx.siblingAtColumn(7)))
        if two:                                 # under the names, to the row's end: whole
            tx(c, p, r.x() + 14 + cw + 10, cy + 18, said, c.f(12), t["muted"], r.right() - 14 - (r.x() + 14 + cw + 10))
        elif right - (x + sw + aw + dw + 14) > 80:      # the info only where there is room for some words of it
            x += sw + aw + dw + 14
            tx(c, p, x, cy, said, c.f(12), t["muted"], right - x)
        p.restore()

    def sizeHint(self, opt, idx):
        return QtCore.QSize(opt.rect.width(), MAIL_ROW)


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
        d = v.shown_packet()
        if d is None:
            lines = e.wrap(T("Select a packet in the list to see its fields.") if v.model_.rowCount()
                           else T("Fields and bytes of a packet show here."), c.f(14), W - 8, 3)      # whole (uxp-C-R5-01)
            for k, ln in enumerate(lines):
                tx(c, p, 4, H / 2 + (k - (len(lines) - 1) / 2) * 19, ln, c.f(14), t["muted"], W - 8)
            p.end()
            return
        two = sk().twid(arrow_text(v, d), c.f(16, True)) > W - 8
        if self.height() != (106 if two else 84):
            self.setFixedHeight(106 if two else 84)
        col = kind_col(c, d["proto"])
        proto = str(d["proto"])
        pf = c.f(13, True)
        cw = sk().twid(proto, pf) + 20
        e.box(p, QRectF(4, 10, cw, 24), mix(t["bg"], col, .18), None, 1, 12)
        tx(c, p, 4 + cw / 2, 22, proto, pf, t["text"], cw - 6, "c")
        tx(c, p, 4 + cw + 12, 22, "#%s" % d["no"], c.nf(14, True), t["muted"])
        y = 74
        if two:                             # a narrow pane: who and to whom on their own lines, both whole
            tx(c, p, 4, 52, v.addr(d["src_ip"], d["src_mac"]) + "  \u2192", c.f(16, True), t["text"], W - 8)
            tx(c, p, 4, 74, v.addr(d["dst_ip"], d["dst_mac"]), c.f(16, True), t["text"], W - 8)
            y = 96
        else:
            tx(c, p, 4, 52, arrow_text(v, d), c.f(16, True), t["text"], W - 8)
        t_ = v.time_text(d)                                     # with units, as the list beside it has (usr-adv-R4-07)
        tx(c, p, 4, y, "%s %s %s  ·  %s %s" % (T("Length"), d["length"], byte_unit(), v.time_word(), t_ if ":" in t_ else t_ + " s"),
           c.nf(13), t["muted"], W - 8)
        p.end()


# ---------------------------------------------------------------------------
#  Signal: split-flap tiles and the boarding-pass ticket
# ---------------------------------------------------------------------------
class FlapDelegate(QtWidgets.QStyledItemDelegate):
    """A departure row: flap tiles that touch, a notch between columns, one hairline between rows (M-082).
    The selection is a bar and a tint, so the row stays readable."""

    def __init__(self, view):
        super().__init__(view.table)
        self.view = view

    def paint(self, p, opt, idx):
        v = self.view
        c = sk().ctx(v.win)
        t, tx = c.t, sk().tx
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing, False)
        tile = t["surf"] if c.dark else t["text"]
        ink = t["text"] if c.dark else t["bg"]
        if sel:
            tile = mix(tile, t["accent"], .14 if c.dark else .28)
        r = QRectF(opt.rect)
        p.fillRect(r, QtGui.QColor(tile))
        p.fillRect(QRectF(r.x(), r.bottom() - 1, r.width(), 1), QtGui.QColor(t["bg"]))     # the line between rows
        col = idx.column()
        hdr = v.table.horizontalHeader()
        if hdr.visualIndex(col) > 0:
            p.fillRect(QRectF(r.x(), r.y(), 1, r.height()), QtGui.QColor(t["bg"]))         # the notch between columns
        elif sel:
            p.fillRect(QRectF(r.x(), r.y(), 4, r.height() - 1), QtGui.QColor(t["accent"]))
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        txt = str(idx.data() or "")
        al = "r" if col in (0, 1, 5, 6) else "l"
        f = c.mono(13, col in (4, 5)) if col != 7 else c.f(13)        # mono for numbers, addresses, hosts; prose in the sans
        if col == 4 and not sel:          # on the chosen row's tint the kind colour fell to 4.0:1 (a11y-R4-01)
            k = kind_col(c, txt)
            ink = k if c.dark else mix(k, "#ffffff", .35)
        x = r.right() - 10 if al == "r" else r.x() + 10
        tx(c, p, x, r.center().y(), txt, f, ink, r.width() - 20, al)
        p.restore()


class Ticket(QtWidgets.QWidget):
    """Signal: the selected packet as a boarding pass (big number, from, to, size), a perforation at its edge."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.strip = False
        self.setFixedWidth(300)
        self.setAccessibleName(T("Selected packet"))

    def sizeHint(self):                  # QTabWidget places a corner widget by this, not by its fixed size
        return self.minimumSize() if self.strip and self.minimumWidth() else QtCore.QSize(300, 150)

    def set_strip(self, on):
        """A short window: the pass is one line (number, protocol, size, from and to)."""
        self.strip = on
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        if not on:
            self.setFixedWidth(300)
        self.updateGeometry()
        self.update()

    def _paint_strip(self, p, c):
        v, t, tx = self.view, c.t, sk().tx
        W, H = self.width(), self.height()
        ink = t["bg"] if not c.dark else t["text"]
        tile = t["text"] if not c.dark else t["surf"]
        c.eng.box(p, QRectF(0.5, 0.5, W - 1, H - 1), tile, t["border"] if c.dark else None, 1, 2)
        d = v.shown_packet()
        if d is None:
            tx(c, p, 12, H / 2, T("No packet selected"), c.mono(12, True), ink, W - 24)
            return
        head = "%s %s   %s   %s %s" % (T("No."), d["no"], str(d["proto"]).upper(), d["length"], byte_unit())
        hw = sk().twid(head, c.mono(13, True))
        tx(c, p, 10, H / 2, head, c.mono(13, True), ink, hw + 4)
        rest = "%s \u2192 %s" % (v.addr(d["src_ip"], d["src_mac"]), v.addr(d["dst_ip"], d["dst_mac"]))
        tx(c, p, 10 + hw + 18, H / 2, rest, c.mono(13, True), ink, W - hw - 38)

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        e, t, tx = c.eng, c.t, sk().tx
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height()
        ink = t["bg"] if not c.dark else t["text"]
        tile = t["text"] if not c.dark else t["surf"]
        if self.strip:
            self._paint_strip(p, c)
            p.end()
            return
        e.box(p, QRectF(0.5, 0.5, W - 1, H - 1), tile, t["border"] if c.dark else None, 1, 2)
        for y in range(10, H - 8, 12):              # the perforation along the right edge
            e.dot(p, W - 1, y, 2.2, t["bg"])
        mu = mix(ink, tile, .35)
        d = v.shown_packet()
        if d is None:
            tx(c, p, 16, H / 2, T("No packet selected"), c.mono(13, True), mu, W - 40)
            p.end()
            return
        k = kind_col(c, d["proto"])
        tx(c, p, 16, 20, T("No."), c.mono(12, True), mu)
        tx(c, p, 16, 48, str(d["no"]), c.mono(28, True), ink, W - 140)
        pr = str(d["proto"]).upper()
        pw = sk().twid(pr, c.mono(14, True)) + 18
        e.box(p, QRectF(W - 28 - pw, 12, pw, 26), k)
        tx(c, p, W - 28 - pw / 2, 25, pr, c.mono(14, True), t["on_accent"], pw - 4, "c")
        tx(c, p, W - 28, 54, "%s %s" % (d["length"], byte_unit()), c.mono(14, True), ink, 120, "r")
        e.hline(p, 16, W - 24, 70, mu, 1, .6, dash=[3, 3])
        y = 90
        for lab, val in ((T("Source"), v.addr(d["src_ip"], d["src_mac"])),
                         (T("Destination"), v.addr(d["dst_ip"], d["dst_mac"]))):
            tx(c, p, 16, y, lab.upper(), c.mono(12, True), mu)
            tx(c, p, 16, y + 20, str(val), c.mono(14, True), ink, W - 44)
            y += 50
        e.hline(p, 16, W - 24, y - 8, mu, 1, .6, dash=[3, 3])
        tx(c, p, 16, y + 12, v.time_word().upper(), c.mono(12, True), mu)
        tx(c, p, W - 28, y + 12, v.time_text(d) + (" s" if v.ctx.time_zero() else ""), c.mono(14, True), ink, 160, "r")
        p.end()


# ---------------------------------------------------------------------------
#  Studio: the meter bridge (a channel per protocol; a click filters to it)
# ---------------------------------------------------------------------------
class Bridge(QtWidgets.QWidget):
    CH = 7

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedHeight(44)                 # one line of chips: the rows belong to the list (usr-adv-06)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._hit = []
        self._hover = -1
        self.setAccessibleName(T("Protocols"))
        self.setToolTip(T("Click a protocol to list only its packets."))

    def counts(self):
        v = self.view
        rows = list(v.ctl.all_rows)          # every listed packet: a share of the last 1,500 was not said (dvz-B-R3-03)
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
        cw = (W - 2 * pad - gap * (max(1, len(chans)) - 1)) / max(1, len(chans))       # the chips share the whole strip
        for i, (proto, n) in enumerate(chans):
            r = QRectF(pad + i * (cw + gap), 8, cw, H - 16)
            self._hit.append((r, str(proto)))
            on = str(proto).upper() == cur
            e.box(p, r, mix(t["surf"], t["accent"], .2) if on else t["surf"],
                  t["accent"] if on else (t["muted"] if i == self._hover else t["border"]), 1.4 if on else 1, 4)
            cy = r.center().y() - 1
            name = str(proto).upper()
            tx(c, p, r.x() + 10, cy, name, c.f(12, True), t["text"], r.width() - 20)
            x = r.x() + 18 + sk().twid(name, c.f(12, True))
            pct = "<1%" if n / total < .01 else "%d%%" % round(100 * n / total)      # something is never "0%" (dvz-B-R3-07)
            tx(c, p, x, cy, pct, c.nf(13, True), t["text"], r.right() - x - 6)
            x += 8 + sk().twid(pct, c.nf(13, True))
            if sk().twid("%d" % n, c.nf(12)) <= r.right() - x - 8:
                tx(c, p, r.right() - 8 - sk().twid("%d" % n, c.nf(12)), cy, "%d" % n, c.nf(12), t["muted"], r.right() - x)
            bar = QRectF(r.x() + 10, r.bottom() - 5, r.width() - 20, 3)      # one colour, length = share: 10 % and 1 % read apart
            e.box(p, bar, mix(t["bg"], t["muted"], .22), None, 1, 1)
            e.box(p, QRectF(bar.x(), bar.y(), max(2, bar.width() * n / total), bar.height()), t["accent"], None, 1, 1)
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


def byte_unit():
    """"B", or "o" in French, as everywhere else in the app (lang-24)."""
    m = qa.mw
    return m._SI_UNITS.get(m.CURRENT_LOCALE, m._SI_UNITS["en"])[0]


def lane_geo(W):
    """Fiber, Packets: where the two rails and the name columns sit in a row of width W."""
    right = 200 if W > 700 else 120
    x1 = 84 + (min(284, max(176, int(W * .22))) if W > 700 else 96)      # a wide lane gives the sender 260 px
    return x1, max(x1 + 120, W - right - 16), right


LANE_TIME, LANE_FIGS = 82, 152          # px: the time slot; size and time together


class LaneDelegate(_OneCol):
    """Fiber: a conversation lane. Two rails run the whole height (this
    computer on the left, the other device on the right); every packet is an
    arrow between them, pointing the way it travelled, the protocol and what it
    says above the arrow, the packet's number and size in the left margin."""
    ROW = 30

    def paint(self, p, opt, idx):
        got = self.setup(p, opt, idx)
        if got is None:
            return
        d, c, sel, r = got
        v, e, t, tx = self.view, c.eng, c.t, sk().tx
        p.fillRect(opt.rect, QtGui.QColor(mix(t["bg"], t["accent"], .14) if sel else t["bg"]))
        if sel:
            p.fillRect(QRectF(r.x(), r.y(), 3, r.height()), QtGui.QColor(t["accent"]))
        e.hline(p, r.x() + 8, r.right() - 8, r.bottom() - .5, t["border"], 1, .5)
        x1, x2, rw = lane_geo(r.width())
        x1, x2 = r.x() + x1, r.x() + x2
        p.setPen(QtGui.QPen(QtGui.QColor(mix(t["border"], t["text"], .35)), 2))
        for x in (x1, x2):
            p.drawLine(QtCore.QPointF(x, r.y()), QtCore.QPointF(x, r.bottom()))
        mine = set(getattr(v.model, "my_ips", ()) or ())
        src, dst = d["src_ip"], d["dst_ip"]
        coming = dst in mine and src not in mine           # inbound: the arrow runs right to left
        me = T("This computer")
        if coming:
            ln, rn = me, v.addr(src, d["src_mac"])
        elif src in mine:
            ln, rn = me, v.addr(dst, d["dst_mac"])
        else:                                              # between two other devices: sender left, receiver right
            ln, rn = v.addr(src, d["src_mac"]), v.addr(dst, d["dst_mac"])
        col = kind_col(c, d["proto"])
        tx(c, p, r.x() + 14, r.y() + r.height() * .5, "#%s" % d["no"], c.nf(13, True), t["text"], 60)
        sf = c.f(12, True)
        tx(c, p, x1 - 12, r.y() + r.height() * .5, ln, sf, t["text"], x1 - 84 - 24, "r")
        tx(c, p, x2 + 12, r.y() + r.height() * .5, rn, sf, t["text"], rw - 12)
        info = v.model_.data(idx.siblingAtColumn(7))
        # what was said at the arrow's left end; size and time in two fixed slots at its right end, so they read down
        ink, y1 = t["text"] if sel else t["muted"], r.y() + r.height() * .34
        said = str(info or "")
        if said.endswith(" (%s)" % d["proto"]):              # "TLS  Encrypted data (TLS)" named it twice
            said = said[:-len(str(d["proto"])) - 3]
        tx(c, p, x1 + 14, y1, "%s  %s" % (d["proto"], said), c.f(12), ink, x2 - x1 - 28 - LANE_FIGS)
        tx(c, p, x2 - 14 - LANE_TIME, y1, "%s %s" % (d["length"], byte_unit()), c.nf(12), ink, LANE_FIGS - LANE_TIME, "r")
        tx(c, p, x2 - 14, y1, v.time_text(d) + (" s" if v.ctx.time_zero() else ""), c.nf(12), ink, LANE_TIME - 8, "r")
        ay = r.y() + r.height() * .76
        a0, a1 = (x2 - 4, x1 + 4) if coming else (x1 + 4, x2 - 4)
        p.setPen(QtGui.QPen(QtGui.QColor(col), 2.2))
        p.drawLine(QtCore.QPointF(a0, ay), QtCore.QPointF(a1, ay))
        k = 1 if a1 > a0 else -1
        p.drawLine(QtCore.QPointF(a1, ay), QtCore.QPointF(a1 - 6 * k, ay - 4.5))
        p.drawLine(QtCore.QPointF(a1, ay), QtCore.QPointF(a1 - 6 * k, ay + 4.5))
        e.dot(p, a0, ay, 3.5, col)
        p.restore()


RailDelegate = LaneDelegate


def type_compact(view):
    """Swiss packets: Advanced is a compact one-line list (30 px rows), Beginner keeps the two-line reading rows."""
    return not bool(getattr(view.win, "beginner_mode", False))


def type_need(view):
    """The widest "from -> to" and "protocol / what it is" among the newest rows (once per batch of rows)."""
    rows = view.model_.rows
    c = sk().ctx(view.win)
    key = (len(rows), rows[0]["no"] if rows else 0, rows[-1]["no"] if rows else 0, c.f(13, True).key())
    if getattr(view, "_type_need", (None,))[0] != key:
        new = range(max(0, len(rows) - 200), len(rows))
        who = max([sk().twid(arrow_text(view, rows[i]), c.f(13, True)) for i in new] or [200]) + 4
        said = sorted(sk().twid("%s  /  %s" % (rows[i]["proto"], view.model_.data(view.model_.index(i, 7))), c.f(12))
                      for i in new)                 # (three in four whole: one long sentence does not cut every name)
        what = (said[(len(said) - 1) * 3 // 4] if said else 200) + 4
        view._type_need = (key, who, what)
    return view._type_need[1:]


def type_geo(W, view):
    """Swiss compact row: number | from -> to | protocol and what it is | length | time (x of each, widths)."""
    xt, xl = W - 10, W - 108
    x0 = 90
    space = xl - 80 - x0 - 16
    who, what = type_need(view)
    w1 = max(200, int((xl - 90 - 90) * .46))
    if who > w1 or what > space - w1:                 # one side is cut at the look's share: give it what the other can spare
        w1 = min(who, max(int(space * .6), space - what))
        w1 = max(w1, min(int(space * .46), space - what))
    xm = x0 + w1 + 16
    return x0, w1, xm, max(60, xl - 80 - xm), xl, xt


class TypeHead(QtWidgets.QWidget):
    """Swiss: one small caption line over the type list that names what each
    column of figures is (number, who to whom, length, time)."""

    mode = "type"           # "type" (Swiss), "rail" (Fiber lane) or "log" (Root)

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setFixedHeight(22)

    def row_span(self):
        vp = self.view.table.viewport()
        off = vp.mapTo(self.view, QtCore.QPoint(0, 0)).x() - self.mapTo(self.view, QtCore.QPoint(0, 0)).x()
        return off, vp.width()

    def paintEvent(self, _ev):
        v = self.view
        c = sk().ctx(v.win)
        t, tx = c.t, sk().tx
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        f, mu = c.f(11, True), t["muted"]
        off, W = self.row_span()                        # the rows' own left and width: a scroll bar set the heads 6 px off (imp-A-33)
        y = self.height() / 2 - 1
        p.translate(off, 0)
        if self.mode == "rail":
            x1, x2, rw = lane_geo(W)
            tx(c, p, 14, y, T("Packet"), f, mu, 70)
            tx(c, p, x1 - 12, y, T("This computer or sender"), f, mu, x1 - 84 - 24, "r")
            tx(c, p, x1 + 14, y, T("What was said, and which way"), f, mu, x2 - x1 - 28 - LANE_FIGS)
            tx(c, p, x2 - 14 - LANE_TIME, y, T("Length"), f, mu, LANE_FIGS - LANE_TIME, "r")
            tx(c, p, x2 - 14, y, v.time_head(), f, mu, LANE_TIME - 8, "r")
            tx(c, p, x2 + 12, y, T("Other device or receiver"), f, mu, rw - 12)
            c.eng.hline(p, 0, W, self.height() - .5, t["border"], 1)
            p.end()
            return
        if self.mode == "log":
            f = c.mono(11)
            x2 = log_geo(W, v)[1]
            tx(c, p, 52, y, T("No."), f, mu, 46, "r")
            tx(c, p, 64, y, v.time_head(), f, mu, 86)
            tx(c, p, 8 + LOG_PAIR, y, T("From > to"), f, mu, 120)
            tx(c, p, x2, y, T("Protocol"), f, mu, 76)          # "Protocol" read "Protoc..." at 56
            tx(c, p, x2 + 124, y, T("Bytes"), f, mu, 54, "r")
            tx(c, p, x2 + 142, y, T("Info"), f, mu, 80)
            c.eng.hline(p, 0, W, self.height() - .5, t["border"], 1)
            p.end()
            return
        tx(c, p, 70, y, T("No."), f, mu, 66, "r")
        tm = v.time_head()
        if type_compact(v):        # Advanced: one line per packet, a column each, so a screenful of packets can be scanned
            x0, w1, xm, wm, xl, xt = type_geo(W, v)
            tx(c, p, x0, y, T("From \u2192 to"), f, mu, w1)
            tx(c, p, xm, y, T("Protocol and what it is"), f, mu, wm)
            tx(c, p, xl, y, T("Length") + " (%s)" % byte_unit(), f, mu, 90, "r")
            tx(c, p, xt, y, tm, f, mu, 90, "r")
            c.eng.hline(p, 0, W, self.height() - .5, t["text"], 1)
            p.end()
            return
        tx(c, p, 90, y, T("From \u2192 to, protocol and what it is"), f, mu, W - 180)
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
        if type_compact(v):
            x0, w1, xm, wm, xl, xt = type_geo(r.width(), v)
            cy = r.center().y()
            tx(c, p, r.x() + 70, cy, str(d["no"]), c.nf(15, True), fg, 66, "r")
            f = c.f(13, True)
            src, dst = v.addr(d["src_ip"], d["src_mac"]), v.addr(d["dst_ip"], d["dst_mac"])
            aw = sk().twid("  \u2192  ", f)
            sw, dw = pair_widths(sk().twid(src, f) + 1, sk().twid(dst, f) + 1, w1 - aw)
            tx(c, p, r.x() + x0, cy, src, f, fg, sw)
            tx(c, p, r.x() + x0 + sw, cy, "  \u2192  ", f, fg)
            tx(c, p, r.x() + x0 + sw + aw, cy, dst, f, fg, dw)
            info = v.model_.data(idx.siblingAtColumn(7))
            tx(c, p, r.x() + xm, cy, "%s  /  %s" % (d["proto"], info), c.f(12), mu, wm)
            tx(c, p, r.x() + xl, cy, str(d["length"]), c.nf(13, True), fg, 70, "r")     # the units are in the head (M-181)
            tx(c, p, r.x() + xt, cy, v.time_text(d), c.nf(12), mu, 90, "r")
            p.restore()
            return
        tx(c, p, r.x() + 70, r.center().y(), str(d["no"]), c.nf(24, True), fg, 66, "r")
        x0, w = r.x() + 90, r.width() - 90 - 76
        y1, y2 = r.y() + r.height() * .34, r.y() + r.height() * .74
        tx(c, p, x0, y1, arrow_text(v, d), c.f(14, True), fg, w)
        info = v.model_.data(idx.siblingAtColumn(7))
        tx(c, p, x0, y2, "%s  /  %s" % (d["proto"], info), c.f(12), mu, w)
        tx(c, p, r.right() - 10, y1, "%s %s" % (d["length"], byte_unit()), c.nf(13, True), fg, 64, "r")
        tx(c, p, r.right() - 10, y2, v.time_text(d) + (" s" if v.ctx.time_zero() else ""), c.nf(12), mu, 72, "r")
        p.restore()


LOG_PAIR = 144          # where "from > to" starts, after the number and the time ("Tiempo (s)" whole over it)


def log_geo(W, view):
    """Root's line: the width of "from > to" and where the protocol starts. The pair takes what its longest line needs
    while the sentence still fits, never less than the look's share (imp-C-R6-05)."""
    rows = view.model_.rows
    c = sk().ctx(view.win)
    f = c.mono(12)
    key = (len(rows), rows[0]["no"] if rows else 0, rows[-1]["no"] if rows else 0, f.key())
    if getattr(view, "_log_need", (None,))[0] != key:
        new = range(max(0, len(rows) - 200), len(rows))
        who = max([sk().twid("%s > %s" % (view.addr(rows[i]["src_ip"], rows[i]["src_mac"]),
                                          view.addr(rows[i]["dst_ip"], rows[i]["dst_mac"])), f) for i in new] or [0]) + 4
        said = sorted(sk().twid(str(view.model_.data(view.model_.index(i, 7))), f) for i in new)
        view._log_need = (key, who, (said[(len(said) - 1) * 9 // 10] if said else 200) + 6)
    who, what = view._log_need[1:]
    w = W - 8
    w1 = min(w * .36, 360)
    w1 = max(w1, min(who, w - LOG_PAIR - 10 - 142 - what))
    return w1, 8 + LOG_PAIR + w1 + 10


class LogDelegate(_OneCol):
    """Root: one log line per packet, as the shell would print it."""
    ROW = 22

    def paint(self, p, opt, idx):
        got = self.setup(p, opt, idx)
        if got is None:
            return
        d, c, sel, r = got
        v, t, tx = self.view, c.t, sk().tx
        inv = ("#a9afb8" if c.dark else t["text"])        # inverse video on a calmer ground (M-161): near-black words
        p.fillRect(opt.rect, QtGui.QColor(inv if sel else t["bg"]))
        fg = t["bg"] if sel else t["text"]
        mu = t["bg"] if sel else t["muted"]
        f = c.mono(12)
        cy = r.center().y()
        x = r.x() + 8
        tx(c, p, x + 44, cy, str(d["no"]), f, mu, 46, "r")
        tx(c, p, x + 56, cy, v.time_text(d), f, mu, 70)
        w1, x2 = log_geo(r.width(), v)
        x2 += r.x()
        tx(c, p, x + LOG_PAIR, cy, "%s > %s" % (v.addr(d["src_ip"], d["src_mac"]),
                                           v.addr(d["dst_ip"], d["dst_mac"])), f, fg, w1)
        tx(c, p, x2, cy, str(d["proto"]).lower(), f, mu if sel else kind_col(c, d["proto"]), 54)
        tx(c, p, x2 + 124, cy, str(d["length"]), f, mu, 44, "r")      # right edge, as the "Bytes" heading
        info = v.model_.data(idx.siblingAtColumn(7))
        tx(c, p, x2 + 142, cy, info, f, fg, r.right() - x2 - 148)
        p.restore()
