"""Health: ten instrument/checklist compositions (helper; registers nothing). Skins for mw_qt_tabs_net_a0board.Board.

Entry: kind row|group|head; key, sev danger|warning|info|ok|unknown, title, detail, todo (attention rows only), word, n.
Not one of them reuses the Alerts row: Health is a panel of readings, not a list of events.
"""
import sys

from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import QFontMetricsF, QPainterPath

from mw_qt_app import T


def B():
    return sys.modules["mw_qt_tabs_net_a0board"]


FRAC = {"ok": 1.0, "info": .75, "warning": .45, "danger": .18, "unknown": 0.0}
SHORT = {"danger": "FIX", "warning": "CHECK", "info": "INFO", "ok": "OK", "unknown": "--"}


def word(k):
    return {"danger": T("Needs attention"), "warning": T("Look at this"), "info": T("Info"), "ok": T("Fine"), "unknown": T("Not checked")}[k]


def loud(e):
    return e["sev"] in ("danger", "warning")


def col(ink, e):
    return B().sevcol(ink.t, e["sev"])


def tail(e):
    return e.get("todo") or ""


class Base(B().Skin):
    def nlines(self, board, e, px, w, n=2, role=None):
        eng, style, _d, _t = B().look()
        return len(eng.wrap(e["detail"], eng.font(style, px, False, role=role), w, n)) if e.get("detail") else 0


    def wrapped(self, ink_or_none, s, px, w, n, role=None, bold=False):
        """Lines a string takes when wrapped (never cut mid-word): [] for nothing."""
        eng, style, _d, _t = B().look()
        return eng.wrap(s, eng.font(style, px, bold, role=role), w, n) if s else []

    def multi(self, ink, x, y, lines, px, col, lh, bold=False, role=None):
        for i, ln in enumerate(lines):
            ink.tx(x, y + i * lh, ln, px, col, bold, role)


# ---------------------------------------------------------------- Sleek: traffic-light cards, 3 columns
class Sleek(Base):
    m, gap, head_h, minw = 16, 12, 34, 290

    def span(self, e):
        return loud(e)                  # a problem gets the whole row: its advice is never squeezed or cut

    def _lines(self, board, e, w):
        eng, style, _d, _t = B().look()
        def n(s, px, bold=False):
            return len(eng.wrap(s, eng.font(style, px, bold), w, 8)) if s else 0
        return n(e.get("detail"), 13), (n(T("What to do") + ": " + e["todo"], 13, True) if tail(e) else 0)

    def rh(self, e, cw, board):
        d, t = self._lines(board, e, cw - 62)
        tl = len(self.wrapped(None, e["title"], 15, cw - 36, 2, None, True))
        return int(70 + 20 * (tl - 1) + 18 * d + (10 + 18 * t if t else 0) + 10)

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x() + 2, r.y() + 8, e["title"], 14, ink.t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e)
        ink.e.paint_elevation(ink.p, r, ink.style, t, 1, 12, ink.dark)
        ink.rect(r, t["warn_bg"] if e["sev"] == "warning" else t["danger_bg"] if e["sev"] == "danger" else t["surf"],
                 t["select"] if st.sel else t["border"], 2 if st.sel else 1, 12)
        x = r.x() + 18
        tls = self.wrapped(None, e["title"], 15, r.width() - 36, 2, None, True); dy = 20 * (len(tls) - 1)
        self.multi(ink, x, r.y() + 14, tls, 15, t["text"], 20, True)
        ink.sev(x, r.y() + 48 + dy, e["sev"], False, 16); ink.tx(x + 24, r.y() + 41 + dy, word(e["sev"]), 13, t["text"], True)
        h = ink.para(x, r.y() + 68 + dy, e["detail"], 13, t["muted"] if e["sev"] in ("ok", "unknown") else t["text"], r.width() - 36, 8)
        if tail(e):
            ink.para(x, r.y() + 78 + dy + h, T("What to do") + ": " + e["todo"], 13, t["text"], r.width() - 36, 8, True)


# ---------------------------------------------------------------- Signal: status board
class Signal(Base):
    m, gap, head_h, top = 0, 0, 30, 28

    def rh(self, e, cw, board):
        tl = len(self.wrapped(None, e["title"], 15, 220, 2, None, True))
        return 24 + 20 * max(1, self.nlines(board, e, 13, cw - 330), tl) + (22 if tail(e) else 0)

    def decor(self, ink, board, W, H):
        t = ink.t
        ink.rect(QRectF(0, 0, W, 28), t["text"])
        for x, s in ((18, T("STATUS")), (170, T("CHECK")), (400, T("WHAT WE FOUND"))):
            ink.tx(x, 6, s, 12, t["bg"], True, "mono")

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.hl(0, 4000, r.y() + 1, t["text"], 2)
        ink.tx(18, r.y() + 7, e["title"].upper(), 13, t["text"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e); W = st.W
        if st.sel:
            ink.rect(QRectF(0, r.y(), W, r.height()), t["select"], None, 1, 0, 0.35)
        ink.hl(0, W, r.bottom() - .5, t["text"], 1, .3)
        ink.rect(QRectF(0, r.y() + 1, 8, r.height() - 2), c)
        ink.sev(20, r.y() + 20, e["sev"], False, 16)
        ink.tx(44, r.y() + 12, word(e["sev"]).upper(), 12, t["text"], True, "mono", w=116)
        self.multi(ink, 170, r.y() + 10, self.wrapped(None, e["title"], 15, 220, 2, None, True), 15, t["text"], 20, True)
        h = ink.para(400, r.y() + 12, e["detail"], 13, t["text"], W - 420, 3)
        if tail(e):
            ink.tx(400, r.y() + 14 + h, T("What to do") + ": " + e["todo"], 13, t["text"], True, w=W - 420)


# ---------------------------------------------------------------- Atlas: compass rose and a gazetteer
class Atlas(Base):
    m, gap, head_h, top = 22, 0, 38, 200

    def rh(self, e, cw, board):
        return 36 + 18 * max(1, len(self.wrapped(None, e["detail"], 13, cw - 20, 3, "serif"))) + (20 if tail(e) else 0)

    def decor(self, ink, board, W, H):
        t = ink.t; c = board.ctx.get("counts", {})
        cx, cy, R = self.m + 110, 106, 74
        ink.rect(QRectF(self.m, 14, W - 2 * self.m, 172), None, t["text"], 1.5); ink.rect(QRectF(self.m + 4, 18, W - 2 * self.m - 8, 164), None, t["text"], .8)
        p = ink.p; p.setPen(ink.e.pen(t["border"], 1)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(cx, cy), R, R); p.drawEllipse(QPointF(cx, cy), R * .55, R * .55)
        for (dx, dy, key, lab) in ((0, -1, "danger", T("Needs attention")), (1, 0, "ok", T("Fine")), (0, 1, "unknown", T("Not checked")), (-1, 0, "warning", T("Look at this"))):
            n = c.get(key, 0); ln = R * (.35 + .65 * min(1, n / max(1, board.ctx.get("total", 1))))
            col = B().sevcol(t, key)
            ink.e.hline(p, cx, cx + dx * ln, cy, col, 4) if dy == 0 else ink.e.vline(p, cx, cy, cy + dy * ln, col, 4)
            tx_, ty_ = cx + dx * (R + 10), cy + dy * (R + 8)
            ink.tx(tx_ if dx >= 0 else tx_ - ink.tw(str(n), 14, True, "serif"), ty_ - 8, "%d" % n, 14, t["text"], True, "serif", num=True) if dy == 0 else \
                ink.tx(cx - ink.tw(str(n), 14, True, "serif") / 2, ty_ - (14 if dy < 0 else -2), "%d" % n, 14, t["text"], True, "serif", num=True)
        ink.tx(cx - 4, cy - 6, "N", 12, t["muted"], True, "serif")
        lx = self.m + 260
        ink.tx(lx, 28, T("Legend").upper(), 12, t["text"], True, "serif")
        for i, k in enumerate(("danger", "warning", "ok", "unknown")):
            y = 54 + i * 28
            ink.sev(lx, y + 8, k, False, 16)
            ink.tx(lx + 28, y, word(k), 14, t["text"], False, "serif")
            ink.tx(lx + 170, y, {"danger": T("North: something is wrong"), "warning": T("West: worth a look"), "ok": T("East: working"), "unknown": T("South: no reading yet")}[k], 13, t["muted"], False, "serif")

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 12, e["title"].upper(), 12, t["text"], True, "serif")
        ink.hl(r.x(), r.right(), r.bottom() - 4, t["text"], 1.5); ink.hl(r.x(), r.right(), r.bottom() - 1, t["text"], .8)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e)
        if st.sel:
            ink.rect(r, t["select"], None, 1, 0, .3)
        w = ink.tw(word(e["sev"]), 14, True, "serif")
        ink.tx(r.x() + 6, r.y() + 6, e["title"], 16, t["text"], loud(e), "serif", w=r.width() - w - 60)
        x0 = r.x() + 12 + ink.tw(e["title"], 16, loud(e), "serif"); x1 = r.right() - w - 30
        if x1 > x0 + 20:
            ink.hl(x0, x1, r.y() + 20, t["muted"], 1.2, None, [1, 4])
        ink.sev(r.right() - w - 26, r.y() + 14, e["sev"], False, 16)
        ink.tx(r.right() - 4, r.y() + 6, word(e["sev"]), 14, c if False else t["text"], True, "serif", align="r")
        dl = self.wrapped(None, e["detail"], 13, r.width() - 20, 3, "serif")
        self.multi(ink, r.x() + 6, r.y() + 30, dl, 13, t["muted"], 18, False, "serif")
        if tail(e):
            ink.tx(r.x() + 6, r.y() + 32 + 18 * len(dl), T("What to do") + ": " + e["todo"], 13, t["text"], True, "serif", w=r.width() - 20)
        ink.hl(r.x(), r.right(), r.bottom() - 1, t["border"], 1)


# ---------------------------------------------------------------- Scope: dial readouts, 3 per row
class Scope(Base):
    """Readout panels. A check has three honest states, so the scale is three lamps (OK / CHECK / FIX) with the
    current one lit: no dial, because nothing here is measured on a continuous range."""
    m, gap, head_h, minw = 14, 12, 26, 260

    def span(self, e):
        return loud(e)                                          # a problem is never one card squeezed in a three-column grid

    def _ls(self, e, cw):
        W = cw - 28
        return (self.wrapped(None, e["detail"], 12, W, 3, "mono"), self.wrapped(None, e["title"], 14, W, 2, None, True),
                self.wrapped(None, T("What to do") + ": " + e["todo"], 12, W, 3, "mono", True) if tail(e) else [])

    def rh(self, e, cw, board):
        dl, hl, tl = self._ls(e, cw)
        return 12 + 22 + 10 + 20 * len(hl) + 8 + 16 * len(dl) + (6 + 16 * len(tl) if tl else 0) + 12

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 5, e["title"].upper(), 12, t["accent"], True, "mono")
        ink.hl(r.x() + ink.tw(e["title"].upper(), 12, True, "mono") + 10, r.right(), r.y() + 13, t["border"], 1)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e)
        ink.rect(r, t["raised"], t["select"] if st.sel else t["border"], 2, 3); ink.rect(r.adjusted(4, 4, -4, -4), None, t["border"], 1)
        k = e["sev"]
        on = {"danger": 2, "warning": 1, "ok": 0, "info": 0, "unknown": -1}[k]
        w3 = min(66, (r.width() - 28 - 8) / 3)
        for i, lab in enumerate(() if k == "unknown" else ("OK", "CHECK", "FIX")):
            q = QRectF(r.x() + 14 + i * (w3 + 4), r.y() + 12, w3, 22)
            if i == on:
                ink.rect(q, c, None, 1, 2); ink.tx(q.center().x(), q.y() + 4, lab, 12, t["bg"], True, "mono", align="c")
            else:
                ink.rect(q, None, t["border"], 1, 2); ink.tx(q.center().x(), q.y() + 4, lab, 12, t["muted"], False, "mono", align="c")
        if k == "unknown":
            q = QRectF(r.x() + 14, r.y() + 12, min(r.width() - 28, ink.tw(word("unknown").upper(), 12, False, "mono") + 20), 22)
            ink.rect(q, None, t["border"], 1, 2); ink.tx(q.center().x(), q.y() + 4, word("unknown").upper(), 12, t["muted"], False, "mono", align="c")
        dl, hl, tl = self._ls(e, r.width())
        y = r.y() + 12 + 22 + 10
        for ln in hl:
            ink.tx(r.x() + 14, y, ln, 14, t["text"], True); y += 20
        y += 8
        self.multi(ink, r.x() + 14, y, dl, 12, t["muted"] if not loud(e) else t["text"], 16, False, "mono")
        y += 16 * len(dl) + 6
        self.multi(ink, r.x() + 14, y, tl, 12, t["text"], 16, True, "mono")


# ---------------------------------------------------------------- Fiber: a rack of LED strips
class Fiber(Base):
    m, gap, head_h = 16, 8, 34

    def rh(self, e, cw, board):
        return 58 + (20 if tail(e) else 0)

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x(), r.y() + 8, e["title"], 13, ink.t["accent"], True)
        ink.hl(r.x() + ink.tw(e["title"], 13, True) + 10, r.right(), r.y() + 17, ink.t["border"], 1)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e)
        ink.rect(r, t["surf"], t["select"] if st.sel else t["border"], 2 if st.sel else 1, 8)
        ink.rect(QRectF(r.x(), r.y() + 6, 4, r.height() - 12), c, None, 1, 2)           # the strand edge
        ink.tx(r.x() + 18, r.y() + 10, e["title"], 14, t["text"], True, w=r.width() * .3)
        n = 16 if loud(e) else 0; lit = int(round(n * FRAC[e["sev"]])); x0 = r.x() + 18; y = r.y() + 38     # LEDs only where a problem has a size
        for i in range(n):
            if i < lit:
                ink.dot(x0 + i * 15 + 5, y, 4.5, c); ink.dot(x0 + i * 15 + 5, y, 8, c, None, 0.12)
            else:
                ink.rect(QRectF(x0 + i * 15 + 1, y - 4, 8, 8), None, t["edge"], 1, 4, .5)
        tx = x0 + n * 15 + (20 if n else 0)
        if n:
            ink.sev(tx, r.y() + 20, e["sev"], False, 16); ink.tx(tx + 22, r.y() + 13, word(e["sev"]), 13, t["text"], True)
            ink.tx(tx, r.y() + 34, e["detail"], 13, t["muted"] if not loud(e) else t["text"], False, w=r.right() - tx - 12)
        else:
            ink.sev(tx, r.y() + 44, e["sev"], False, 16); ink.tx(tx + 22, r.y() + 36, word(e["sev"]), 13, t["text"], True)
            ink.tx(tx + 140, r.y() + 36, e["detail"], 13, t["muted"], False, w=r.right() - tx - 152)
        if tail(e):
            ink.tx(r.x() + 18, r.y() + 58, T("What to do") + ": " + e["todo"], 13, t["text"], True, w=r.width() - 30)


# ---------------------------------------------------------------- Blueprint: an inspection checklist
class Blueprint(Base):
    m, gap, head_h, top = 12, 0, 28, 30

    def _ls(self, e, cw):
        c = self.cx(cw)
        tl = self.wrapped(None, e["title"], 14, c[3] - c[2] - 14, 2, None, loud(e))
        dl = self.wrapped(None, word(e["sev"]) + ": " + e["detail"] if loud(e) else e["detail"], 13, c[4] - c[3] - 14, 3)
        return tl, dl

    def rh(self, e, cw, board):
        tl, dl = self._ls(e, cw + 2 * self.m)
        return 20 + 18 * max(1, len(tl), len(dl)) + (22 if tail(e) else 0)

    def cx(self, W):
        w = W - 2 * self.m
        return [self.m, self.m + 56, self.m + 100, self.m + 340, self.m + w * .9, self.m + w]

    def decor(self, ink, board, W, H):
        t = ink.t; c = self.cx(W)
        ink.rect(QRectF(c[0], 4, W - 2 * self.m, 26), t["raised"], t["text"], 1.2)
        for i, (x, s) in enumerate(zip(c[:5], (T("Item"), T("OK?"), T("Check"), T("Finding"), T("Sign")))):
            ink.tx(x + 8, 9, s.upper(), 12, t["text"], True, w=c[i + 1] - x - 10)
        for x in c[1:5]:
            ink.vl(x, 4, 30, t["text"], 1)
        ink.rect(QRectF(c[0], 30, W - 2 * self.m, max(H - 56, 0)), None, t["text"], 1.2)
        for x in c[1:5]:
            ink.vl(x, 30, max(H - 26, 30), t["text"], .8, .6)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.rect(r, t["select"], t["text"], 1, 0, .25); ink.tx(r.x() + 8, r.y() + 6, e["title"].upper(), 12, t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = self.cx(st.W)
        if st.sel:
            ink.rect(r, t["select"], None, 1, 0, .35)
        ink.hl(r.x(), r.right(), r.bottom(), t["text"], .8, .6)
        ink.tx(c[0] + 8, r.y() + 10, "%02d" % e["n"], 13, t["muted"], False, "mono", num=True)
        b = QRectF(c[1] + 12, r.y() + 9, 20, 20)                      # the sign-off box
        ink.rect(b, None, t["text"], 1.5)
        pp = ink.p; pp.setPen(ink.e.pen(t["text"], 2)); k = e["sev"]
        if k == "ok":
            pp.drawLine(QPointF(b.x() + 4, b.y() + 10), QPointF(b.x() + 9, b.y() + 15)); pp.drawLine(QPointF(b.x() + 9, b.y() + 15), QPointF(b.x() + 17, b.y() + 5))
        elif k in ("danger", "warning"):
            pp.drawLine(QPointF(b.x() + 5, b.y() + 5), QPointF(b.x() + 15, b.y() + 15)); pp.drawLine(QPointF(b.x() + 15, b.y() + 5), QPointF(b.x() + 5, b.y() + 15))
        elif k == "unknown":
            pp.drawLine(QPointF(b.x() + 5, b.y() + 10), QPointF(b.x() + 15, b.y() + 10))
        else:
            pp.drawEllipse(QPointF(b.center()), 4, 4)
        tl, dl = self._ls(e, st.W)
        self.multi(ink, c[2] + 8, r.y() + 10, tl, 14, t["text"], 18, loud(e))
        self.multi(ink, c[3] + 8, r.y() + 10, dl, 13, t["text"], 18)
        if tail(e):
            ink.tx(c[3] + 8, r.y() + 12 + 18 * max(1, len(tl), len(dl)), T("What to do") + ": " + e["todo"], 13, t["text"], True, w=c[4] - c[3] - 14)
        ink.tx(c[4] + 10, r.y() + 10, "—" if k in ("unknown",) else "MW", 13, t["muted"], False, "mono")
        if loud(e):
            ink.rect(QRectF(c[0], r.y(), 4, r.height()), t["danger"] if k == "danger" else t["warn_dot"])


# ---------------------------------------------------------------- Studio: channel meters
class Studio(Base):
    """A channel strip per check: a horizontal meter with a three-step scale (OK / CHECK / FIX) and the lit step."""
    m, gap, head_h, minw = 16, 10, 28, 380

    def span(self, e):
        return loud(e)

    def _ls(self, e, cw):
        W = cw - 24
        return (self.wrapped(None, e["title"], 13, W - 40, 2, None, True), self.wrapped(None, e["detail"], 12, W, 3),
                self.wrapped(None, T("What to do") + ": " + e["todo"], 12, W, 3, None, True) if tail(e) else [])

    def rh(self, e, cw, board):
        tl, dl, ol = self._ls(e, cw)
        return 12 + 18 * len(tl) + 8 + 18 + 18 + 16 * len(dl) + (6 + 16 * len(ol) if ol else 0) + 12

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 5, e["title"].upper(), 12, t["muted"], True)
        ink.hl(r.x() + ink.tw(e["title"].upper(), 12, True) + 10, r.right(), r.y() + 13, t["rail"], 2)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e); k = e["sev"]
        ink.e.paint_elevation(ink.p, r, ink.style, t, 1, 6, ink.dark)
        ink.rect(r, t["surf"], t["select"] if st.sel else t["border"], 2 if st.sel else 1.2, 6)
        tl, dl, ol = self._ls(e, r.width())
        y = r.y() + 12
        for ln in tl:
            ink.tx(r.x() + 12, y, ln, 13, t["text"], True); y += 18
        ink.sev(r.right() - 24, r.y() + 20, k, False, 16)
        y += 8
        on = {"danger": 2, "warning": 1, "ok": 0, "info": 0, "unknown": -1}[k]
        mw_ = r.width() - 24; seg = (mw_ - 8) / 3
        for i in range(3):                                           # three blocks = the scale; the current one is lit
            q = QRectF(r.x() + 12 + i * (seg + 4), y, seg, 10)
            ink.rect(q, c if i == on else None, None if i == on else t["rail"], 1, 2, None if i == on else .8)
        y += 14
        for i, lab in enumerate(("OK", "CHECK", "FIX")):
            ink.tx(r.x() + 12 + i * (seg + 4), y, lab, 11, t["text"] if i == on else t["muted"], i == on)
        if k == "unknown":
            ink.tx(r.right() - 12, y, word(k), 11, t["muted"], False, align="r")
        y += 18
        self.multi(ink, r.x() + 12, y, dl, 12, t["muted"] if not loud(e) else t["text"], 16)
        y += 16 * len(dl) + 6
        self.multi(ink, r.x() + 12, y, ol, 12, t["text"], 16, True)


# ---------------------------------------------------------------- Swiss: a typographic checklist in two columns
class Swiss(Base):
    """A big count on the left (how many need a look), the checks as a ruled two-column grid on the right."""
    m, gap, head_h, minw, left = 24, 32, 44, 340, 230

    def span(self, e):
        return loud(e)                 # the problem takes the whole column: its advice is read in full

    def rh(self, e, cw, board):
        tl = len(self.wrapped(None, e["title"], 17, cw - 14, 2, None, True))
        return 76 + 22 * tl + 18 * (len(self.wrapped(None, e["detail"], 13, cw - 14, 2)) - 1) + (22 if tail(e) else 0)

    def _counts(self, board):
        c = {}
        for e in board.entries:
            if e["kind"] == "row":
                c[e["sev"]] = c.get(e["sev"], 0) + 1
        return c

    def decor(self, ink, board, W, H):
        t = ink.t; c = self._counts(board); n = c.get("danger", 0) + c.get("warning", 0)
        ink.tx(self.m, 8, "%02d" % n, 112, t["text"], True, num=True)
        ink.rect(QRectF(self.m, 130, 96, 8), t["danger"] if n else t["good"])
        ink.para(self.m, 150, T("need a look") if n != 1 else T("needs a look"), 16, t["text"], self.left - 40, 2, True)
        y = 196
        for k, lab in (("ok", T("Fine")), ("info", T("Info")), ("unknown", T("Not checked"))):
            if c.get(k):
                ink.hl(self.m, self.left - 24, y, t["line"], 1)
                ink.tx(self.m, y + 6, lab, 13, t["muted"]); ink.tx(self.left - 24, y + 6, str(c[k]), 13, t["text"], True, align="r", num=True)
                y += 30

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.rect(QRectF(r.x(), r.y() + 6, r.width(), 3), t["text"]); ink.tx(r.x(), r.y() + 16, e["title"], 14, t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t
        if st.sel:
            ink.rect(QRectF(r.x() - 6, r.y(), r.width() + 12, r.height()), t["select"], None, 1, 0, .3)
        ink.hl(r.x(), r.right(), r.y() + .5, t["text"], 1)
        if loud(e):
            ink.rect(QRectF(r.x(), r.y(), 6, r.height()), col(ink, e))
        ink.tx(r.x() + (14 if loud(e) else 0), r.y() + 10, word(e["sev"]), 12, t["muted"])
        tls = self.wrapped(None, e["title"], 17, r.width() - 14, 2, None, True)
        self.multi(ink, r.x() + (14 if loud(e) else 0), r.y() + 28, tls, 17, t["text"], 22, True)
        dy = 22 * (len(tls) - 1)
        h = ink.para(r.x() + (14 if loud(e) else 0), r.y() + 54 + dy, e["detail"], 13, t["muted"] if not loud(e) else t["text"], r.width() - 14, 2)
        if tail(e):
            ink.tx(r.x() + 14, r.y() + 58 + dy + h, T("What to do") + ": " + e["todo"], 13, t["text"], True, w=r.width() - 14)


# ---------------------------------------------------------------- Root: systemctl status
class Root(Base):
    m, gap, head_h, row = 8, 0, 26, 22

    def _ls(self, e, cw):
        return self.wrapped(None, e["detail"], 14, cw - 2 * self.m - 330, 3, "mono")

    def rh(self, e, cw, board):
        return 4 + 18 * max(1, len(self._ls(e, cw))) + (20 if tail(e) else 0)

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x(), r.y() + 5, "$ systemctl status --failed" if e["key"] == "h:att" else "-- %s --" % e["title"], 14, ink.t["accent"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; k = e["sev"]; y = r.y()
        c = {"danger": t["danger"], "warning": t["warn"], "info": t["muted"], "ok": t["text"], "unknown": t["muted"]}[k]
        fg = t["text"]
        if st.sel:
            ink.rect(QRectF(r.x() - 4, y, r.width() + 8, r.height()), t["text"]); c = fg = t["bg"]
        glyph = {"danger": "x", "warning": "!", "ok": "*", "info": "i", "unknown": "?"}[k]
        ink.dot(r.x() + 7, y + 11, 5, c) if k in ("ok", "info") else (ink.rect(QRectF(r.x() + 2, y + 6, 10, 10), None, c, 1.5) if k == "unknown" else ink.dot(r.x() + 7, y + 11, 5, c))
        ink.tx(r.x() + 22, y + 2, {"danger": "failed", "warning": "degraded", "ok": "active", "info": "active", "unknown": "unknown"}[k], 14, c, k in ("danger", "warning"), "mono", w=90)
        ink.tx(r.x() + 118, y + 2, e["key"] + ".check", 14, fg, False, "mono", w=190)
        dl = self._ls(e, r.width() + 2 * self.m)
        self.multi(ink, r.x() + 318, y + 2, dl, 14, fg, 18, False, "mono")
        if tail(e):
            ink.tx(r.x() + 118, y + 4 + 18 * max(1, len(dl)), "-> " + e["todo"], 14, t["text"], False, "mono", w=r.width() - 130)


# ---------------------------------------------------------------- Phosphor: SYSTEM DIAGNOSTICS
class Phosphor(Base):
    m, gap, head_h, top, row = 22, 0, 28, 52, 26

    def _ls(self, e, cw):
        W = cw - 2 * self.m
        return (self.wrapped(None, e["title"].upper(), 14, 280, 2, "mono", loud(e)),
                self.wrapped(None, e["detail"], 14, W - 380, 3, "mono"))

    def rh(self, e, cw, board):
        tl, dl = self._ls(e, cw)
        return 12 + 20 * max(1, len(tl), len(dl)) + (20 if tail(e) else 0)

    def decor(self, ink, board, W, H):
        t = ink.t
        ink.tx(self.m, 12, "== " + T("SYSTEM DIAGNOSTICS") + " ==", 18, t["accent"], True, "mono")
        p = ink.p; p.setPen(ink.e.pen(t["muted"], 1, [3, 3])); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(self.m - 10, 46, W - 2 * self.m + 20, max(H - 56, 20)))

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x(), r.y() + 6, "== %s ==" % e["title"].upper(), 14, ink.t["accent"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; k = e["sev"]; y = r.y()
        tag = {"danger": "[FAIL]", "warning": "[WARN]", "ok": "[ OK ]", "info": "[INFO]", "unknown": "[ -- ]"}[k]
        fg = t["text"]
        if st.sel or loud(e):
            c0 = t["accent"] if st.sel else t["danger"] if k == "danger" else t["muted"]
            ink.rect(QRectF(r.x() - 8, y, r.width() + 16, r.height()), c0, None, 1, 0, .14)          # a wash and an outline, never a slab
            ink.rect(QRectF(r.x() - 8, y, r.width() + 16, r.height()), None, c0, 1)
            if st.sel:
                ink.tx(r.x() - 6, y + 4, ">", 14, t["accent"], True, "mono")
        elif k in ("info", "unknown"):
            fg = t["muted"]
        ink.tx(r.x(), y + 4, tag, 14, fg, True, "mono")
        tl, dl = self._ls(e, r.width() + 2 * self.m)
        self.multi(ink, r.x() + 76, y + 4, tl, 14, fg, 20, loud(e), "mono")
        self.multi(ink, r.x() + 370, y + 4, dl, 14, fg, 20, False, "mono")
        if tail(e):
            ink.tx(r.x() + 76, y + 6 + 20 * max(1, len(tl), len(dl)), "> " + e["todo"], 14, fg, False, "mono", w=r.width() - 90)


# ---------------------------------------------------------------- Classic (Legacy): flat, square table rows
def mix_hex(a, b, f):
    """a with a fraction f of b (a solid tint: ink.rect's alpha is for the line only)."""
    x, y = a.lstrip("#"), b.lstrip("#")
    return "#%02x%02x%02x" % tuple(round(int(x[i:i + 2], 16) * (1 - f) + int(y[i:i + 2], 16) * f) for i in (0, 2, 4))


class Classic(Base):
    m, gap, head_h, top, bottom = 0, 0, 28, 0, 8

    def rh(self, e, cw, board):
        n = max(1, self.nlines(board, e, 13, cw - 460, 3))
        return 16 + 18 * n + (22 if tail(e) else 0) + (0 if n > 1 or tail(e) else 2)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(12, r.y() + 6, e["title"], 13, t["text"], True)
        ink.hl(0, 4000, r.bottom() - 1.5, t["border"], 1)

    def row_paint(self, ink, r, e, st):
        t = ink.t; W = st.W; y = r.y()
        if st.sel:
            ink.rect(QRectF(0, y, W, r.height()), mix_hex(t["bg"], t["select"], .22), t["select"], 1, 0)
        ink.hl(0, W, r.bottom() - .5, t["border"], 1, .6)
        ink.sev(12, y + 17, e["sev"], False, 16)
        ink.tx(36, y + 8, word(e["sev"]), 13, col(ink, e), True, w=132)
        ink.tx(180, y + 8, e["title"], 13, t["text"], True, w=252)
        h = ink.para(440, y + 8, e["detail"], 13, t["muted"] if e["sev"] in ("ok", "unknown") else t["text"], W - 460, 3)
        if tail(e):
            ink.tx(180, y + 12 + max(h, 18), T("What to do") + ": " + e["todo"], 13, t["text"], False, w=W - 200)


SKINS = {"": Classic, "Sleek": Sleek, "Signal": Signal, "Atlas": Atlas, "Scope": Scope, "Fiber": Fiber, "Blueprint": Blueprint,
         "Studio": Studio, "Swiss": Swiss, "Root": Root, "Phosphor": Phosphor}
