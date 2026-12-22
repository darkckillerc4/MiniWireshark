"""Health: ten instrument/checklist compositions (helper; registers nothing). Skins for mw_qt_tabs_net_a0board.Board.

Entry: kind row|group|head; key, sev danger|warning|info|ok|unknown, title, detail, todo (attention rows only), word, n.
Not one of them reuses the Alerts row: Health is a panel of readings, not a list of events.
"""
import sys

from PySide6.QtCore import QRectF, Qt

from mw_qt_app import T


def B():
    return sys.modules["mw_qt_tabs_net_a0board"]


FRAC = {"ok": 1.0, "info": .75, "warning": .45, "danger": .18, "unknown": 0.0}
def short(k):
    return {"danger": T("FIX"), "warning": T("CHECK"), "info": T("INFO"), "ok": T("OK"), "unknown": "--"}[k]


def word(k):
    if isinstance(k, dict):                  # an old result shown after Stop is "Not live", never "Not checked"
        if k.get("stale") and k["sev"] == "unknown":
            return T("Was fine") if k.get("last") else ""      # the section title says "not checked now" once; a row shows its last result, dimmed
        k = k["sev"]
    return {"danger": T("Needs attention"), "warning": T("Look at this"), "info": T("Info"), "ok": T("Fine"), "unknown": T("Not checked")}[k]


def loud(e):
    return e["sev"] in ("danger", "warning")


def col(ink, e):
    return B().sevcol(ink.t, e["sev"])


def tail(e):
    return e.get("todo") or ""


class Base(B().Skin):
    idle_radius = 8
    compact_idle = None          # a look that lists the idle (not live) checks as one compact line each sets "card" | "rule" | "mono"

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if not cls.__dict__.get("compact_idle"):
            return
        rh0, paint0 = cls.rh, cls.row_paint
        cls.rh = lambda self, e, cw, board: self.idle_rh(e, cw) if e.get("idle") else rh0(self, e, cw, board)
        cls.row_paint = lambda self, ink, r, e, st: self.idle_paint(ink, r, e, st) if e.get("idle") else paint0(self, ink, r, e, st)

    def idle_rh(self, e, cw):
        return 50

    def idle_paint(self, ink, r, e, st):
        """Not live: the check's whole name over its last reading, said in words ("Was fine at the last check" / "Never checked")."""
        t = ink.t; mono = "mono" if self.compact_idle == "mono" else None
        if self.compact_idle == "card":
            ink.rect(r.adjusted(0, 1, 0, -1), t["surf"], t["select"] if st.sel else t["border"], 1, self.idle_radius)
        else:
            ink.hl(r.x(), r.right(), r.bottom() - .5, t["border"] if self.compact_idle == "rule" else t["text"], 1, 1 if self.compact_idle == "rule" else .3)
            if st.sel:
                ink.rect(r, t["select"], None, 1, 0, .3)
        x = r.x() + 12
        ink.sev(x, r.y() + 17, "unknown", False, 14)
        ink.tx(x + 22, r.y() + 8, e["title"], 13, t["text"] if self.compact_idle != "card" else t["muted"], False, mono, w=r.width() - 48)
        ink.tx(x + 22, r.y() + 28, T("Was fine at the last check") if e.get("last") else T("Never checked"), 12, t["muted"], False, mono, w=r.width() - 48)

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
    compact_idle = 'card'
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
        t = ink.t
        ink.e.paint_elevation(ink.p, r, ink.style, t, 1, 12, ink.dark)
        ink.rect(r, t["warn_bg"] if e["sev"] == "warning" else t["danger_bg"] if e["sev"] == "danger" else t["surf"],
                 t["select"] if st.sel else t["border"], 2 if st.sel else 1, 12)
        x = r.x() + 18
        tls = self.wrapped(None, e["title"], 15, r.width() - 36, 2, None, True); dy = 20 * (len(tls) - 1)
        self.multi(ink, x, r.y() + 14, tls, 15, t["text"], 20, True)
        ink.sev(x, r.y() + 48 + dy, e["sev"], False, 16); ink.tx(x + 24, r.y() + 41 + dy, word(e), 13, t["text"], True)
        h = ink.para(x, r.y() + 68 + dy, e["detail"], 13, t["muted"] if e["sev"] in ("ok", "unknown") else t["text"], r.width() - 36, 8)
        if tail(e):
            ink.para(x, r.y() + 78 + dy + h, T("What to do") + ": " + e["todo"], 13, t["text"], r.width() - 36, 8, True)


# ---------------------------------------------------------------- Signal: status board
class Signal(Base):
    compact_idle = 'mono'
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
        ink.tx(44, r.y() + 12, word(e).upper(), 12, t["text"], True, "mono", w=116)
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
        ink.rect(QRectF(self.m, 14, W - 2 * self.m, 172), None, t["text"], 1.5); ink.rect(QRectF(self.m + 4, 18, W - 2 * self.m - 8, 164), None, t["text"], .8)
        ink.tx(self.m + 22, 30, T("The checks, counted").upper(), 12, t["text"], True, "serif")
        order = ("danger", "warning", "ok", "unknown"); cw = (W - 2 * self.m - 44) / 4
        idle = bool(board.ctx.get("stale"))
        if idle and not c.get("danger") and not c.get("warning"):   # not watching: one truth, two counts that never overlap
            ink.hl(self.m + 22, W - self.m - 22, 52, t["text"], 1)
            for i, (n, lab) in enumerate(((board.ctx.get("last_ok", 0), T("Fine at the last check")), (max(0, c.get("unknown", 0) - board.ctx.get("last_ok", 0)), T("Never checked")))):
                x = self.m + 22 + i * 2 * cw
                if i:
                    ink.vl(x - 12, 64, 170, t["border"], 1)
                ink.tx(x, 62, "%d" % n, 54, t["text"] if n else t["muted"], True, "serif", num=True)
                ink.tx(x + 2, 132, lab, 15, t["text"], True, "serif", w=2 * cw - 30)
            return
        ink.hl(self.m + 22, W - self.m - 22, 52, t["text"], 1)
        cnt = lambda k_: c.get(k_, 0) + (c.get("info", 0) if k_ == "ok" else 0)   # noqa: E731
        order = tuple(k_ for k_ in order if cnt(k_)) or order      # a tile that counts nothing is noise: hidden
        cw = (W - 2 * self.m - 44) / len(order)
        for i, k in enumerate(order):                                # one chip per count that has something in it
            x = self.m + 22 + i * cw; n = cnt(k)   # Fine = ok + info: the same 10 as the list
            if i:
                ink.vl(x - 12, 64, 170, t["border"], 1)
            ink.tx(x, 62, "%d" % n, 54, t["text"] if n and not (idle and k != "unknown") else t["muted"], True, "serif", num=True)
            ink.sev(x + 2, 140, k, False, 16)
            ink.tx(x + 26, 132, T("Not live") if k == "unknown" and board.ctx.get("stale") else word(k), 15, t["text"], True, "serif", w=cw - 44)
            ink.rect(QRectF(x, 160, (cw - 36) * (n / max(1, board.ctx.get("total", 1))), 4), B().sevcol(t, k)) if n else None

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 12, e["title"].upper(), 12, t["text"], True, "serif")
        ink.hl(r.x(), r.right(), r.bottom() - 4, t["text"], 1.5); ink.hl(r.x(), r.right(), r.bottom() - 1, t["text"], .8)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e)
        if st.sel:
            ink.rect(r, t["select"], None, 1, 0, .3)
        w = ink.tw(word(e), 14, True, "serif")
        ink.tx(r.x() + 6, r.y() + 6, e["title"], 16, t["text"], loud(e), "serif", w=r.width() - w - 60)
        x0 = r.x() + 12 + ink.tw(e["title"], 16, loud(e), "serif"); x1 = r.right() - w - 30
        if x1 > x0 + 20:
            ink.hl(x0, x1, r.y() + 20, t["muted"], 1.2, None, [1, 4])
        ink.sev(r.right() - w - 26, r.y() + 14, e["sev"], False, 16)
        ink.tx(r.right() - 4, r.y() + 6, word(e), 14, c if False else t["text"], True, "serif", align="r")
        dl = self.wrapped(None, e["detail"], 13, r.width() - 20, 3, "serif")
        self.multi(ink, r.x() + 6, r.y() + 30, dl, 13, t["muted"], 18, False, "serif")
        if tail(e):
            ink.tx(r.x() + 6, r.y() + 32 + 18 * len(dl), T("What to do") + ": " + e["todo"], 13, t["text"], True, "serif", w=r.width() - 20)
        ink.hl(r.x(), r.right(), r.bottom() - 1, t["border"], 1)


# ---------------------------------------------------------------- Scope: dial readouts, 3 per row
class Scope(Base):
    compact_idle = 'card'
    idle_radius = 3
    """Readout panels. One state chip per card (FINE, or what is wrong): the card says it once, the section title groups it; the
    chip is the only lamp, no dial, because nothing here is measured on a continuous range."""
    m, gap, head_h, minw = 14, 8, 24, 260
    idle_minw = 420            # the not-live chips hold whole check names: 3 across, not 5 cut ones

    def span(self, e):
        return loud(e)                                          # a problem is never one card squeezed in a three-column grid

    def _ls(self, e, cw):
        W = cw - 28
        return (self.wrapped(None, e["detail"], 12, W, 9, "mono"), self.wrapped(None, e["title"], 14, W, 4, None, True),
                self.wrapped(None, T("What to do") + ": " + e["todo"], 12, W, 9, "mono", True) if tail(e) else [])

    def idle_rh(self, e, cw):
        return 50

    def idle_paint(self, ink, r, e, st):
        """Not live: a readout cell, the check's whole name over its last reading (two lines, so the cell is not a bare label)."""
        t = ink.t
        ink.rect(r.adjusted(0, 1, 0, -1), t["surf"], t["select"] if st.sel else t["border"], 1, self.idle_radius)
        ink.sev(r.x() + 14, r.y() + 17, "unknown", False, 14)
        ink.tx(r.x() + 34, r.y() + 8, e["title"], 13, t["text"], True, "mono", w=r.width() - 48)
        ink.tx(r.x() + 34, r.y() + 28, T("Was fine at the last check") if e.get("last") else T("Never checked"), 12, t["muted"], False, "mono", w=r.width() - 48)

    @staticmethod
    def _bare(e):
        """A check that has not run carries no state chip: the section title says so once (a chip on every tile reads as a button)."""
        return e["sev"] == "unknown"

    def rh(self, e, cw, board):
        dl, hl, tl = self._ls(e, cw)
        return 12 + (0 if self._bare(e) else 32) + 20 * len(hl) + 8 + 16 * len(dl) + (6 + 16 * len(tl) if tl else 0) + 12

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 5, e["title"].upper(), 12, t["accent"], True, "mono")
        ink.hl(r.x() + ink.tw(e["title"].upper(), 12, True, "mono") + 10, r.right(), r.y() + 13, t["border"], 1)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e)
        ink.rect(r, t["raised"], t["select"] if st.sel else t["border"], 2, 3); ink.rect(r.adjusted(4, 4, -4, -4), None, t["border"], 1)
        k = e["sev"]
        labs = (T("Fine").upper(),)
        if e.get("beg") and k != "unknown":      # a Beginner reads one plain word, not an OK / CHECK / FIX instrument
            wd = word(e).upper(); q = QRectF(r.x() + 14, r.y() + 12, ink.tw(wd, 12, True, "mono") + 20, 22)
            ink.rect(q, c if loud(e) else None, c, 1, 2)      # only a problem is filled: twelve solid "Fine" chips outshone it
            ink.tx(q.center().x(), q.y() + 4, wd, 12, t["bg"] if loud(e) else c, True, "mono", align="c")
        if k != "unknown" and not e.get("beg"):          # one state per card: only the lit word, never three chips (the other two say nothing)
            lab = word(e).upper() if loud(e) else labs[0]     # "NEEDS ATTENTION", not "FIX": a chip is not a button
            q = QRectF(r.x() + 14, r.y() + 12, ink.tw(lab, 12, True, "mono") + 20, 22)
            ink.rect(q, c if loud(e) else None, c, 1, 2)
            ink.tx(q.center().x(), q.y() + 4, lab, 12, t["bg"] if loud(e) else c, True, "mono", align="c")
        if k == "unknown" and not self._bare(e):
            q = QRectF(r.x() + 14, r.y() + 12, min(r.width() - 28, ink.tw(word(e).upper(), 12, False, "mono") + 20), 22)
            ink.rect(q, None, t["border"], 1, 2); ink.tx(q.center().x(), q.y() + 4, word(e).upper(), 12, t["muted"], False, "mono", align="c")
        dl, hl, tl = self._ls(e, r.width())
        y = r.y() + 12 + (0 if self._bare(e) else 32)
        for ln in hl:
            ink.tx(r.x() + 14, y, ln, 14, t["text"], True); y += 20
        y += 8
        self.multi(ink, r.x() + 14, y, dl, 12, t["muted"] if not loud(e) else t["text"], 16, False, "mono")
        y += 16 * len(dl) + 6
        self.multi(ink, r.x() + 14, y, tl, 12, t["text"], 16, True, "mono")


# ---------------------------------------------------------------- Fiber: one trunk line, a splice node per check
class Fiber(Base):
    """No cards: a single fibre runs down the page and every check is a node spliced onto it (the node takes the
    state's colour, the fibre dims after the last node). Title left, state word + finding right of the line."""
    compact_idle = 'rule'
    m, gap, head_h = 16, 0, 36
    TX = 40                                                    # text inset from the trunk

    def _cw(self, cw):
        return max(120, cw - self.TX - 10)

    def _split(self, cw):
        return int(self._cw(cw) * .34)

    def _ls(self, e, cw):
        sp = self._split(cw); w2 = self._cw(cw) - sp - 12
        return (self.wrapped(None, e["title"], 15, sp - 12, 3, None, True), self.wrapped(None, e["detail"], 13, w2, 8),
                self.wrapped(None, T("What to do") + ": " + e["todo"], 13, w2, 8, None, True) if tail(e) else [])

    def idle_rh(self, e, cw):
        return 30

    def rh(self, e, cw, board):
        tl, dl, td = self._ls(e, cw)
        return int(16 + max(20 * len(tl), 20 + 18 * len(dl) + (6 + 18 * len(td) if td else 0)) + 10)

    def _trunk(self, ink, r, y0=None, y1=None):
        ink.vl(r.x() + 12, r.y() if y0 is None else y0, r.bottom() if y1 is None else y1, ink.t["accent"], 2, .55)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        self._trunk(ink, r, r.y() + 16)
        ink.rect(QRectF(r.x() + 6, r.y() + 10, 12, 12), t["accent"], None, 1, 2)             # a section is a square splice box
        ink.tx(r.x() + self.TX, r.y() + 8, e["title"].upper(), 12, t["accent"], True)

    def idle_paint(self, ink, r, e, st):
        t = ink.t
        self._trunk(ink, r)
        ink.dot(r.x() + 12, r.center().y(), 4, t["muted"], None, .6)
        ink.tx(r.x() + self.TX, r.center().y() - 9, e["title"], 13, t["muted"], False, w=r.width() - self.TX - 140)
        ink.tx(r.right() - 10, r.center().y() - 8, T("Was fine") if e.get("last") else T("Never checked"), 12, t["muted"], False, align="r", w=120)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = col(ink, e); x = r.x(); sp = self._split(r.width())
        if st.sel:
            ink.rect(r.adjusted(22, 2, 0, -2), t["select"], None, 1, 6, .25)
        last = st.board.entries and st.board.entries[-1]["key"] == e["key"]
        self._trunk(ink, r, None, r.y() + 24 if last else None)              # the fibre ends at its last node
        ink.dot(x + 12, r.y() + 24, 11, c, None, .18)
        ink.dot(x + 12, r.y() + 24, 6, c)
        tl, dl, td = self._ls(e, r.width())
        self.multi(ink, x + self.TX, r.y() + 14, tl, 15, t["text"], 20, True)
        x2 = x + self.TX + sp
        ink.tx(x2, r.y() + 14, word(e) or "--", 13, c if loud(e) else t["text"], True)
        y = r.y() + 34
        self.multi(ink, x2, y, dl, 13, t["muted"] if not loud(e) else t["text"], 18)
        y += 18 * len(dl) + 6
        self.multi(ink, x2, y, td, 13, t["text"], 18, True)
        ink.hl(x + self.TX, r.right(), r.bottom() - .5, t["border"], 1, .6)


# ---------------------------------------------------------------- Blueprint: an inspection checklist
class Blueprint(Base):
    """A ledger: item no. | status | check | finding. A Beginner has no item numbers; a table of checks that are
    not live has no finding column (there is nothing to find), so no column is ever an empty strip."""
    m, gap, head_h, top = 12, 0, 28, 30
    _beg = False
    _idle = False

    def _mode(self, board):
        rows = [x for x in board.entries if x["kind"] == "row"]
        self._beg = bool(rows and rows[0].get("beg"))
        self._idle = bool(rows) and all(x.get("idle") for x in rows)

    def cx(self, W):
        w = W - 2 * self.m; m = self.m
        if self._idle:
            return [m, m + 50, m + 200, m + w]
        if self._beg:
            return [m, m + 190, m + 430, m + w]
        return [m, m + 50, m + 200, m + 440, m + w]

    def _cols(self):
        """(status, check, finding) column indexes; finding is None when idle."""
        return (1, 2, None) if self._idle else (0, 1, 2) if self._beg else (1, 2, 3)

    def _ls(self, e, cw):
        c = self.cx(cw); si, ci, fi = self._cols()
        tl = self.wrapped(None, e["title"], 14, c[ci + 1] - c[ci] - 14, 2, None, loud(e))
        dl = self.wrapped(None, e["detail"], 13, c[fi + 1] - c[fi] - 14, 3) if fi is not None else []
        return tl, dl

    def rh(self, e, cw, board):
        self._mode(board)
        tl, dl = self._ls(e, cw + 2 * self.m)
        return 20 + 18 * max(1, len(tl), len(dl)) + (22 if tail(e) else 0)

    def decor(self, ink, board, W, H):
        self._mode(board)
        t = ink.t; c = self.cx(W)
        ink.rect(QRectF(c[0], 4, W - 2 * self.m, 26), t["raised"], t["text"], 1.2)
        if self._idle:
            labs = (T("Item"), T("Status"), T("Check"))
        elif self._beg:
            labs = (T("Status"), T("Check"), T("What we found"))
        else:
            labs = (T("Item"), T("Status"), T("Check"), T("Finding"))
        for i, (x, s_) in enumerate(zip(c, labs)):
            ink.tx(x + 8, 9, s_.upper(), 12, t["text"], True, w=c[i + 1] - x - 10)
        for x in c[1:-1]:
            ink.vl(x, 4, 30, t["text"], 1)
        ink.rect(QRectF(c[0], 30, W - 2 * self.m, max(H - 56, 0)), None, t["text"], 1.2)
        for x in c[1:-1]:
            ink.vl(x, 30, max(H - 26, 30), t["text"], .8, .6)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        band = r.adjusted(0, -4, 0, 0)       # also covers the 4 px gap above the first band
        ink.rect(band, t["bg"]); ink.rect(band, t["select"], t["text"], 1, 0, .25)      # an opaque band: no column rule shows through a group row
        ink.tx(r.x() + 8, r.y() + 6, e["title"].upper(), 12, t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t; c = self.cx(st.W); k = e["sev"]; si, ci, fi = self._cols()
        if st.sel:
            ink.rect(r, t["select"], None, 1, 0, .35)
        ink.hl(r.x(), r.right(), r.bottom(), t["text"], .8, .6)
        if not self._beg:
            ink.tx(c[0] + 8, r.y() + 10, "%02d" % e["n"], 13, t["muted"], False, "mono", num=True)
        ink.sev(c[si] + 18, r.y() + 18, k, False, 16)                   # the state's own mark, not a form checkbox
        wd = (T("Was fine") if e.get("last") else T("Never checked")) if e.get("idle") else word(e)
        ink.tx(c[si] + 34, r.y() + 10, wd, 13, t["text"] if loud(e) else t["muted"], loud(e), w=c[si + 1] - c[si] - 40)
        tl, dl = self._ls(e, st.W)
        self.multi(ink, c[ci] + 8, r.y() + 10, tl, 14, t["text"], 18, loud(e))
        if fi is not None:
            self.multi(ink, c[fi] + 8, r.y() + 10, dl, 13, t["text"], 18)
            if tail(e):
                ink.tx(c[fi] + 8, r.y() + 12 + 18 * max(1, len(tl), len(dl)), T("What to do") + ": " + e["todo"], 13, t["text"], True, w=c[fi + 1] - c[fi] - 14)


# ---------------------------------------------------------------- Studio: channel meters
class Studio(Base):
    compact_idle = 'card'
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
        ink.tx(r.x() + 12, y, word(e) if k != "unknown" else (word(e) if e.get("stale") else T("Not checked yet")), 13, c if loud(e) else t["muted"] if k == "unknown" else t["text"], True)
        y += 28                             # the state in words, then the sentence: a strip that only repeated the word carried no data
        self.multi(ink, r.x() + 12, y, dl, 12, t["muted"] if not loud(e) else t["text"], 16)
        y += 16 * len(dl) + 6
        self.multi(ink, r.x() + 12, y, ol, 12, t["text"], 16, True)


# ---------------------------------------------------------------- Swiss: a typographic checklist in two columns
class Swiss(Base):
    compact_idle = 'rule'
    """A big count on the left (how many need a look), the checks as a ruled two-column grid on the right."""
    m, gap, head_h, minw, left = 24, 32, 44, 340, 230

    def span(self, e):
        return loud(e)                 # the problem takes the whole column: its advice is read in full

    @staticmethod
    def _lab(e):
        """The card's small state word; the section title already says "Needs attention", so it is not said again inside."""
        return "" if e["sev"] == "danger" else word(e)

    @staticmethod
    def _det(e):
        return "" if e["sev"] == "unknown" else e["detail"]        # a check that has not run: its name and state only

    def rh(self, e, cw, board):
        tl = len(self.wrapped(None, e["title"], 17, cw - 14, 2, None, True))
        off = 0 if self._lab(e) else 18
        if not self._det(e) and not tail(e):
            return 48 + 22 * tl - off      # a check that has not run: its name only
        return 76 + 22 * tl - off + 18 * (len(self.wrapped(None, self._det(e), 13, cw - 14, 2)) - 1) + (22 if tail(e) else 0)

    def _counts(self, board):
        c = {}
        for e in board.entries:
            if e["kind"] == "row":
                c[e["sev"]] = c.get(e["sev"], 0) + 1
        return c

    def decor(self, ink, board, W, H):
        t = ink.t; c = self._counts(board); n = c.get("danger", 0) + c.get("warning", 0)
        stale = board.ctx.get("stale", 0)
        nothing = not n and not c.get("ok") and not c.get("info") and c.get("unknown")     # no live verdict: "0 need a look" would read as all fine
        lok = board.ctx.get("last_ok", 0) if stale else 0
        if nothing and lok:            # idle: the last readings, said once ("not checked now" is the list's title); the counts never overlap
            ink.tx(self.m, 8, "%d" % lok, 64, t["text"], True, num=True)
            ink.para(self.m, 84, T("Fine at the last check"), 16, t["muted"], self.left - 40, 2, True)
            c["unknown"] = max(0, c["unknown"] - lok)
        elif nothing:                  # idle: a quiet count of checks that are not running, not a dash or a verdict
            ink.tx(self.m, 8, "%d" % c["unknown"], 64, t["muted"], True, num=True)
            ink.para(self.m, 84, T("Not live") if stale else T("Not checked"), 16, t["muted"], self.left - 40, 2, True)
        else:
            ink.tx(self.m, 8, "%d" % n, 112, t["text"], True, num=True)
            ink.rect(QRectF(self.m, 130, 96, 8), t["danger"] if n else t["good"])
            ink.para(self.m, 150, T("need a look") if n != 1 else T("needs a look"), 16, t["text"], self.left - 40, 2, True)
        y = 196
        c["ok"] = c.get("ok", 0) + c.pop("info", 0)           # one "Fine" count, the same as the list's "Fine (12)"
        for k, lab in (("ok", T("Fine")), ("unknown", T("Never checked") if lok else T("Not live") if stale else T("Not checked"))):
            if c.get(k) and not (nothing and k == "unknown" and not lok):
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
        lab = self._lab(e); off = 0 if lab else 18
        if lab:
            ink.tx(r.x() + (14 if loud(e) else 0), r.y() + 10, lab, 12, t["muted"])
        tls = self.wrapped(None, e["title"], 17, r.width() - 14, 2, None, True)
        self.multi(ink, r.x() + (14 if loud(e) else 0), r.y() + 28 - off, tls, 17, t["text"], 22, True)
        dy = 22 * (len(tls) - 1)
        h = ink.para(r.x() + (14 if loud(e) else 0), r.y() + 54 - off + dy, self._det(e), 13, t["muted"] if not loud(e) else t["text"], r.width() - 14, 2)
        if tail(e):
            ink.tx(r.x() + 14, r.y() + 58 - off + dy + h, T("What to do") + ": " + e["todo"], 13, t["text"], True, w=r.width() - 14)


# ---------------------------------------------------------------- Root: systemctl status
class Root(Base):
    m, gap, head_h, row = 8, 0, 26, 22

    X1, X2 = 130, 440                       # name column, detail column (the status word needs 11 characters: "not run yet")

    def _x2(self, e):
        return 178 if e.get("beg") else self.X2       # Beginner: the plain title on one line, the detail under it

    def _ls(self, e, cw):
        return self.wrapped(None, e["detail"], 14, cw - 2 * self.m - self._x2(e) - 12, 3, "mono")

    def rh(self, e, cw, board):
        if e.get("idle"):
            return 30                        # the stopped page is a calm, roomy list, not a cramped one
        lines = max(1, len(self._ls(e, cw))) + (1 if e.get("beg") else 0)
        return 4 + 18 * max(lines, 2) + (20 if tail(e) else 0)      # two lines at least: the name, its unit under it

    def head_paint(self, ink, r, e, st):
        if e.get("beg"):                    # a plain word, not a command
            ink.tx(r.x(), r.y() + 5, "-- %s --" % e["title"], 14, ink.t["accent"], True, "mono"); return
        ink.tx(r.x(), r.y() + 5, "$ systemctl status --failed" if e["key"] == "h:att" else "-- %s --" % e["title"], 14,
               ink.t["muted"] if e.get("stale") else ink.t["accent"], True, "mono")      # "Not live" is a calm state, not an alarm

    def row_paint(self, ink, r, e, st):
        t = ink.t; k = e["sev"]; y = r.y() + (4 if e.get("idle") else 0)
        c = {"danger": t["danger"], "warning": t["warn"], "info": t["muted"], "ok": t["text"], "unknown": t["muted"]}[k]
        fg = t["text"]
        if loud(e) and not st.sel:                  # the failing check stands in its own box
            ink.rect(QRectF(r.x() - 4, r.y(), r.width() + 8, r.height() - 2), None, c, 1.5)
        if st.sel:
            ink.rect(QRectF(r.x() - 4, y, r.width() + 8, r.height()), t["text"]); c = fg = t["bg"]
        ink.dot(r.x() + 7, y + 11, 5, c) if k in ("ok", "info") else (ink.rect(QRectF(r.x() + 2, y + 6, 10, 10), None, c, 1.5) if k == "unknown" else ink.dot(r.x() + 7, y + 11, 5, c))
        wd = {"danger": "FAIL", "warning": "warn", "ok": "ok", "info": "ok", "unknown": "--"}[k]     # as a unit list prints them
        if e.get("beg"):
            wd = word(e)
        elif e.get("stale") and k == "unknown":
            wd = T("was fine") if e.get("last") else T("not run yet")
        ink.tx(r.x() + 22, y + 2, wd, 14, c, k in ("danger", "warning"), "mono", w=self.X1 - 30 if not e.get("beg") else 150)
        nx = r.x() + self.X1
        dl = self._ls(e, r.width() + 2 * self.m)
        if e.get("beg"):
            nx = r.x() + 178
            ink.tx(nx, y + 2, e["title"], 14, fg, True, "mono", w=r.width() - 190)
            self.multi(ink, nx, y + 20, self.wrapped(None, e["detail"], 14, r.width() - 190, 3, "mono"), 14, t["muted"] if not loud(e) else fg, 18, False, "mono")
            if tail(e):
                ink.tx(nx, y + 22 + 18 * max(1, len(dl)), "-> " + e["todo"], 14, fg, False, "mono", w=r.width() - 190)
            return
        if e.get("idle"):                    # plain name first; the dotted name only as a dim suffix when it fits
            ink.tx(nx, y + 2, e["title"], 14, fg, False, "mono", w=r.width() - self.X1 - 12)
            return
        ink.tx(nx, y + 2, e["title"], 14, fg, loud(e), "mono", w=self.X2 - self.X1 - 12)          # plain words first
        ink.tx(nx, y + 20, e["key"] + ".check", 12, fg if st.sel else t["muted"], False, "mono", w=self.X2 - self.X1 - 12)
        self.multi(ink, r.x() + self.X2, y + 2, dl, 14, fg, 18, False, "mono")
        if tail(e):
            ink.tx(r.x() + self.X2, y + 4 + 18 * max(2, len(dl)), "-> " + e["todo"], 14, fg, False, "mono", w=r.width() - self.X2 - 12)


# ---------------------------------------------------------------- Phosphor: SYSTEM DIAGNOSTICS
class Phosphor(Base):
    m, gap, head_h, top, row = 22, 0, 28, 52, 26

    def _ls(self, e, cw):
        W = cw - 2 * self.m
        return (self.wrapped(None, e["title"].upper(), 14, 240 if e.get("beg") else 280, 2, "mono", loud(e)),
                self.wrapped(None, e["detail"], 14, W - (440 if e.get("beg") else 380), 3, "mono"))

    def rh(self, e, cw, board):
        tl, dl = self._ls(e, cw)
        return 12 + 20 * max(1, len(tl), len(dl)) + (20 if tail(e) else 0)

    def decor(self, ink, board, W, H):
        t = ink.t
        beg = self._hbeg = any(x.get("beg") for x in board.entries[:1])
        ink.tx(self.m, 12, (T("NETWORK CHECK-UP") if beg else "== " + T("SYSTEM DIAGNOSTICS") + " =="), 18, t["accent"], True, "mono")
        p = ink.p; p.setPen(ink.e.pen(t["muted"], 1, [3, 3])); p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(self.m - 10, 46, W - 2 * self.m + 20, max(H - 56, 20)))

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x(), r.y() + 6, e["title"].upper() if getattr(self, "_hbeg", False) else "== %s ==" % e["title"].upper(), 14, ink.t["accent"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; k = e["sev"]; y = r.y()
        tag = {"danger": "[FAIL]", "warning": "[WARN]", "ok": "[ OK ]", "info": "[INFO]", "unknown": "[ -- ]"}[k]
        if k == "unknown" and e.get("stale") and e.get("last"):
            tag = "[ ok ]"                            # fine at its last check (lower case: a reading, not live) vs "[ -- ]": never checked
        if e.get("beg"):                              # plain words for a beginner, not a log level
            tag = {"danger": T("Needs attention"), "warning": T("Look at this"), "ok": T("Fine"), "info": T("Fine"),
                   "unknown": (T("Was fine") if e.get("last") else T("Never checked")) if e.get("stale") else T("Not checked")}[k].upper()
        fg = t["text"]
        if st.sel or loud(e):
            c0 = t["accent"] if st.sel else t["danger"] if k == "danger" else t["muted"]
            if st.sel:
                ink.rect(QRectF(r.x() - 8, y, r.width() + 16, r.height()), c0, None, 1, 0, .14)      # a selection wash; a problem is an outline and red words, never a filled slab
            ink.rect(QRectF(r.x() - 8, y, r.width() + 16, r.height()), None, c0, 1)
            if st.sel:
                ink.tx(r.x() - 6, y + 4, ">", 14, t["accent"], True, "mono")
        elif k in ("info", "unknown"):
            fg = t["muted"]
        ink.tx(r.x(), y + 4, tag, 14, t["danger"] if k == "danger" and not st.sel else fg, True, "mono")
        tl, dl = self._ls(e, r.width() + 2 * self.m)
        tx0 = r.x() + (176 if e.get("beg") else 76)
        self.multi(ink, tx0, y + 4, tl, 14, fg, 20, loud(e), "mono")
        self.multi(ink, r.x() + (430 if e.get("beg") else 370), y + 4, dl, 14, fg, 20, False, "mono")
        if tail(e):
            ink.tx(tx0, y + 6 + 20 * max(1, len(tl), len(dl)), ("" if e.get("beg") else "> ") + e["todo"], 14, fg, False, "mono", w=r.width() - 90)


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
        ink.tx(36, y + 8, word(e), 13, col(ink, e), True, w=132)
        ink.tx(180, y + 8, e["title"], 13, t["text"], True, w=252)
        h = ink.para(440, y + 8, e["detail"], 13, t["muted"] if e["sev"] in ("ok", "unknown") else t["text"], W - 460, 3)
        if tail(e):
            ink.tx(180, y + 12 + max(h, 18), T("What to do") + ": " + e["todo"], 13, t["text"], False, w=W - 200)


SKINS = {"": Classic, "Sleek": Sleek, "Signal": Signal, "Atlas": Atlas, "Scope": Scope, "Fiber": Fiber, "Blueprint": Blueprint,
         "Studio": Studio, "Swiss": Swiss, "Root": Root, "Phosphor": Phosphor}
