"""Alerts: ten compositions (helper; registers nothing). One Skin per style; see mw_qt_tabs_net_a0board.

Entry: kind row|group|head; key, sev DANGER|WARNING|INFO, title, meaning, who, when, ago, ts, count, ack, group, open,
act_label, target.
"""
import sys
import time

from PySide6.QtCore import QRectF
from PySide6.QtGui import QFontMetricsF

from mw_qt_app import T


def B():
    return sys.modules["mw_qt_tabs_net_a0board"]


def serious(e):
    return e["sev"] in ("DANGER", "WARNING") and not e["ack"] and not e.get("group")


def lum(c):
    c = c.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4)) if len(c) >= 6 else (128, 128, 128)
    return .299 * r + .587 * g + .114 * b


def on(col, t):
    """Whichever of the page's own inks reads best on a filled block of colour col."""
    return max((t["bg"], t["text"], t["on_accent"]), key=lambda k: wcag(k, col))


def wcag(a, b):
    """WCAG contrast ratio of two #rrggbb colours."""
    def rl(c):
        c = c.lstrip("#")
        v = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)] if len(c) >= 6 else [.5] * 3
        v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    la, lb = rl(a), rl(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def tone(t, e):
    k = {"DANGER": "danger", "WARNING": "warning", "INFO": "info"}[e["sev"]]
    return B().sevcol(t, k)


SEV_WORDS = {"DANGER": "Check this", "WARNING": "Worth a look", "INFO": "Good to know"}    # M-258: the words of Security and Health


def wordof(e):
    return T(SEV_WORDS[e["sev"]])


def words_w(px, bold=False, role=None, upper=False, least=0):
    """The width of the widest level word (also "Seen", "Joined") in the shown language: cells are sized to it, never cut."""
    eng, style, _d, _t = B().look()
    fm = QFontMetricsF(eng.font(style, px, bold, role=role))
    say = [T(w) for w in SEV_WORDS.values()] + [T("Seen"), T("Joined")]
    return int(max([least] + [fm.horizontalAdvance(w.upper() if upper else w) + 2 for w in say]))


def meta(e):
    s = e["who"] if e.get("who") else ""
    if e["count"] > 1 and not e.get("group"):
        s += (" · " if s else "") + (T("seen %d times") % e["count"])
    return s


ROW_BUTTONS = True     # set by the view: False where the detail pane is always on the page and holds the actions


def buttons(ink, x, y, e, avail=10 ** 6):
    """The two in-row actions of a serious alert: the main one and "Mark as seen"."""
    if not ROW_BUTTONS:
        return
    w = ink.btn(x, y, e["act_label"], e["key"], "primary", True)
    lab = T("Mark as seen")
    pad = 4 if ink.style in ("Root", "Phosphor") else 24
    need = ink.tw(("[ %s ]" if pad == 4 and not ink.beg else "%s") % lab, 14 if pad == 4 else 13, pad != 4, "mono" if pad == 4 else None) + pad
    if w + 10 + need <= avail - 8:
        ink.btn(x + w + 10, y, lab, e["key"], "ack", False)


class Base(B().Skin):
    meaning_px = 13

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        rh0 = cls.__dict__.get("rh")
        if rh0:          # without the in-row actions a serious row is that much shorter
            cls.rh = lambda self, e, cw, board: rh0(self, e, cw, board) - (32 if serious(e) and not ROW_BUTTONS else 0)

    def titn(self, e, px, w, n=2, bold=True, role=None):
        """Lines a serious alert's title needs (wrapped, never elided)."""
        if not serious(e):
            return 1
        eng, style, _d, _t = B().look()
        return max(1, len(eng.wrap(e["title"], eng.font(style, px, bold, role=role), w, n)))

    def wrapn(self, board, e, px, w, n=2, role=None):
        if not e.get("meaning") or not serious(e):
            return 0
        eng, style, _d, _t = B().look()
        f = eng.font(style, px, False, role=role)
        return len(eng.wrap(e["meaning"], f, w, n))


# --------------------------------------------------------------------------- Sleek: cards under sticky-style headers
class Sleek(Base):
    m, gap, head_h, indent = 16, 8, 34, 24

    @staticmethod
    def opened(e, board):
        """The row whose card is open under it: the two are one card (uns-A-R5-05)."""
        return board is not None and e["key"] == board.cur and board.inline is not None and not board.inline.isHidden()

    def rh(self, e, cw, board):
        if serious(e):         # opened, its buttons stand with the card's own, in one row at the bottom
            return 30 + 8 + 20 * self.wrapn(board, e, 13, cw - 64) + (6 if self.opened(e, board) else 42)
        return 44

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x() + 4, r.y() + 8, e["title"], 14, t["text"], True)
        ink.hl(r.x() + 4, r.right(), r.bottom() - 2, t["border"], 1)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e)
        under = next((c for c, en in st.board.cells if en.get("of") == e["key"]), None) if self.opened(e, st.board) else None
        ground = r if under is None else QRectF(r.x(), r.y(), r.width(), under.bottom() - r.y())
        ink.e.paint_elevation(ink.p, ground, ink.style, t, 1 if s else 0, 12, ink.dark)
        ink.rect(ground, t["warn_bg"] if s and e["sev"] == "WARNING" else t["danger_bg"] if s else t["surf"],
                 t["select"] if st.sel else t["border"], 2 if st.sel else 1, 12)
        if st.sel:                                    # a bar as well as the ring: a pale ring alone is 1.1:1 (hal-A-R2-03)
            ink.rect(QRectF(r.x() + 1, r.y() + 8, 4, ground.height() - 16), t["accent"], None, 1, 2)      # the whole card (uxp-A-R6-05)
        one = not s and not meta(e)                       # a one-line row: its mark and time sit level with the title
        cy = r.y() + (15 if one else 22)
        ink.chev(r.x() + 20, cy, e.get("open"), t["muted"]) if e.get("group") else ink.sev(r.x() + 14, cy, e["sev"])
        ink.tx(r.x() + 44, r.y() + (11 if s else 6), e["title"], 14, t["text"], s or e.get("group"), w=r.width() - 130)
        ink.tx(r.right() - 14, r.y() + (7 if one else 12), e["ago"], 12, t["muted"], align="r", num=True)
        if s:
            h = ink.para(r.x() + 44, r.y() + 36, e["meaning"], 13, t["text"], r.width() - 64, 2)
            if under is None:
                buttons(ink, r.x() + 44, r.y() + 40 + h, e, r.width() - 60)
        elif meta(e):
            ink.tx(r.x() + 44, r.y() + 26, meta(e), 12, t["muted"], w=r.width() - 60)


# --------------------------------------------------------------------------- Signal: departure board
class Signal(Base):
    sel_bar = ("text", 0)
    m, gap, head_h, top = 0, 0, 30, 30
    bottom = 8

    def rh(self, e, cw, board):
        return 38 if not serious(e) else 34 + 20 * self.wrapn(board, e, 13, cw * .6) + 40

    def decor(self, ink, board, W, H):
        t = ink.t
        ink.rect(QRectF(0, 0, W, 28), t["text"])
        x1, x2, x3 = 18, self._tx0(), W * .70
        where = any(x.get("who") for x in board.entries)
        for x, s in ((x1, T("STATUS")), (x2, T("WHAT HAPPENED")), (x3, T("WHERE") if where else ""), (W - 16, T("WHEN"))):
            ink.tx(x, 6, s.upper(), 12, t["bg"], True, "mono", align="r" if x == W - 16 else "l")

    @staticmethod
    def _tx0():
        return 18 + words_w(13, True, "mono", True, 84) + 16 + 12      # tag, then the words column

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.rect(QRectF(0, r.y(), r.right() + 2000, r.height()), t["raised"])
        ink.hl(0, 4000, r.y() + 1, t["text"], 2)
        ink.tx(18, r.y() + 7, e["title"].upper(), 13, t["text"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); W = st.W
        c = tone(t, e); y = r.y()
        if st.sel:
            ink.rect(QRectF(0, y, W, r.height()), t["select"], None, 1, 0, 0.35)
        ink.hl(0, W, r.bottom() - 0.5, t["text"], 1, 0.3)
        tx = self._tx0()
        blk = QRectF(18, y + 6, tx - 18 - 12, 24)
        if s:                                            # outlined, in the level's colour: only buttons are filled
            ink.rect(blk, None, c, 2)
            ink.tx(blk.x() + 8, blk.y() + 4, wordof(e).upper(), 13, t["text"], True, "mono", w=blk.width() - 12)
        elif e.get("group") or e["ack"] or e["sev"] != "INFO":
            ink.rect(blk, None, t["text"], 1)
            ink.tx(blk.x() + 8, blk.y() + 4, (T("Seen") if e["ack"] else wordof(e)).upper() if not e.get("group") else T("Joined").upper(), 13, t["text"], False, "mono", w=blk.width() - 12)
        if e.get("group"):
            ink.chev(tx + 6, y + 18, e.get("open"), t["text"])
        ink.tx(tx + (14 if e.get("group") else 0), y + 8, e["title"], 14, t["text"], s, w=W * .70 - 150)
        ink.tx(W * .70, y + 9, e["who"], 13, t["text"], False, "mono", w=W * .30 - 100)
        ink.tx(W - 16, y + 9, e["when"], 13, t["text"], False, "mono", align="r", num=True)
        if s:
            h = ink.para(tx, y + 34, e["meaning"], 13, t["text"], W * .6, 2)
            buttons(ink, tx, y + 38 + h, e, W)


# --------------------------------------------------------------------------- Atlas: the log book
class Atlas(Base):
    sel_bar = ("text", -44)
    m, gap, head_h, left = 18, 0, 38, 62

    _beg = False

    def rh(self, e, cw, board):
        self._beg = bool(board.ctx.get("beg"))
        return 62 if not serious(e) else 62 + 18 * self.wrapn(board, e, 14, cw - 16, 3, "serif") + 36

    def decor(self, ink, board, W, H):
        t = ink.t; x = self.m + self.left - 12
        ink.vl(x, 8, H, t["text"], 1); ink.vl(x + 3, 8, H, t["text"], 1)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 12, e["title"].upper(), 12, t["text"], True, "serif")
        ink.hl(r.x(), r.right(), r.bottom() - 4, t["text"], 1.5); ink.hl(r.x(), r.right(), r.bottom() - 1, t["text"], 0.8)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e)
        if st.sel:
            ink.rect(QRectF(r.x() - self.left + 4, r.y(), r.width() + self.left, r.height()), t["select"], None, 1, 0, 0.3)
        if not e.get("group"):                               # the margin: the mark of how serious, no section numbers
            ink.sev(r.x() - 32, r.y() + 19, e["sev"] if not e["ack"] else "unknown", size=16 if s else 12)
        x = r.x() + 4
        if e.get("group"):
            ink.chev(x + 4, r.y() + 20, e.get("open"), t["text"]); x += 16
        ink.tx(x, r.y() + 8, e["title"], 15, t["text"], s, "serif", w=r.width() - 90)
        ink.tx(x, r.y() + 30, (e["ago"] + ("  ·  " + meta(e) if meta(e) else "")).upper(), 12, t["muted"], False, "serif", w=r.width() - 20)
        if s:
            h = ink.para(x, r.y() + 54, e["meaning"], 14, t["text"], r.width() - 24, 3, False, "serif")
            buttons(ink, x, r.y() + 58 + h, e, r.width())
        ink.hl(r.x(), r.right(), r.bottom() - 4, t["border"], 1); ink.hl(r.x(), r.right(), r.bottom() - 1, t["border"], 1)


# --------------------------------------------------------------------------- Scope: a time plot over dense readout lines
class Scope(Base):
    sel_bar = ("accent", 0)
    m, gap, head_h, top = 14, 2, 26, 138

    @staticmethod
    def lane(board):
        """The DANGER / WARNING / INFO time lane is an instrument for Advanced; a Beginner or a page with a few events has no use for it."""
        c = board.ctx
        ts = [e["ts"] for e in board.entries if e.get("kind") == "row" and e.get("ts")]
        # a strip with no marks, or with every mark piled at one instant, says nothing: hide it
        if board.window().height() < 660:        # sizes-R3-03: in a short window the alerts themselves need the room
            return False
        return not c.get("beg") and c.get("nrows", 9) >= 4 and len(ts) >= 2 and max(ts) - min(ts) >= 120

    def top_of(self, board):
        return self.top if self.lane(board) else 0

    def _title(self, e, cw):
        """A serious alert's title wraps to a second line: what it names is never cut (uns-B-R4-07)."""
        eng, style, _d, _t = B().look()
        f = eng.font(style, 13, serious(e), role="mono")
        return eng.wrap(e["title"], f, cw - 108 - cw * .2 - 24, 2 if serious(e) else 1)

    def rh(self, e, cw, board):
        return 30 if not serious(e) else 30 + 18 * self.wrapn(board, e, 13, cw - 40, 2, "mono") + 36 + 18 * (len(self._title(e, cw)) - 1)

    def decor(self, ink, board, W, H):
        t = ink.t; c = board.ctx
        if not self.lane(board):
            return
        r = QRectF(self.m, 12, W - 2 * self.m, 114)
        ink.rect(r, t["raised"], t["border"], 2)
        ink.rect(r.adjusted(4, 4, -4, -4), None, t["border"], 1)
        t0, t1 = c.get("t0", time.time() - 3600), c.get("t1", time.time())
        span = max(t1 - t0, 60)
        lw = words_w(12, True, "mono", True, 70)
        px0, px1 = r.x() + 22 + lw, r.right() - 16
        for i, k in enumerate(("DANGER", "WARNING", "INFO")):
            y = r.y() + 26 + i * 28
            ink.hl(px0, px1, y, t["muted"], 1, 0.35, [2, 4])
            ink.tx(r.x() + 14, y - 8, T(SEV_WORDS[k]).upper(), 12, t["accent"], True, "mono", w=lw)
        for i in range(0, 11):
            x = px0 + (px1 - px0) * i / 10
            ink.vl(x, r.y() + 12, r.bottom() - 22, t["muted"], 1, 0.18)
        for e in board.entries:
            if e["kind"] != "row" or not e.get("ts"):
                continue
            x = px0 + (px1 - px0) * min(1, max(0, (e["ts"] - t0) / span))
            y = r.y() + 26 + ("DANGER", "WARNING", "INFO").index(e["sev"]) * 28
            col = B().sevcol(t, {"DANGER": "danger", "WARNING": "warning", "INFO": "info"}[e["sev"]])
            ink.dot(x, y, 4.5 if e["sev"] != "INFO" else 3.5, col, t["raised"])
        ink.tx(px0, r.bottom() - 20, time.strftime("%H:%M", time.localtime(t0)), 12, t["muted"], False, "mono", num=True)
        ink.tx(px1, r.bottom() - 20, time.strftime("%H:%M", time.localtime(t1)), 12, t["muted"], False, "mono", align="r", num=True)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 5, e["title"].upper(), 12, t["accent"], True, "mono")
        ink.hl(r.x() + ink.tw(e["title"].upper(), 12, True, "mono") + 10, r.right(), r.y() + 13, t["border"], 1)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); c = tone(t, e)
        if st.sel:
            ink.rect(r, t["select"], None, 1, 0, 0.35)
        ink.rect(QRectF(r.x(), r.y() + 3, 3, 24), c if not e["ack"] else t["muted"])
        if e.get("group"):
            ink.chev(r.x() + 18, r.y() + 15, e.get("open"), t["accent"])
        else:
            ink.sev(r.x() + 10, r.y() + 15, e["sev"], size=14)
        ink.tx(r.x() + 34, r.y() + 6, e["ago"], 13, t["muted"], False, "mono", num=True, w=70)
        title = self._title(e, r.width())
        for k, line in enumerate(title):
            ink.tx(r.x() + 108, r.y() + 6 + 18 * k, line, 13, t["text"], s, "mono", w=r.width() * .8 - 132)
        ink.tx(r.right() - 8, r.y() + 6, e["who"], 13, t["muted"], False, "mono", align="r", w=r.width() * .2)
        if s:
            below = r.y() + 18 * (len(title) - 1)
            h = ink.para(r.x() + 108, below + 30, e["meaning"], 13, t["text"], r.width() - 130, 2, False, "mono")
            buttons(ink, r.x() + 108, below + 34 + h, e, r.width())
        ink.hl(r.x(), r.right(), r.bottom() - 1, t["border"], 1, 0.6, [1, 3])


# --------------------------------------------------------------------------- Fiber: a spine with nodes
class Fiber(Base):
    m, gap, head_h, left = 16, 10, 34, 40

    def detail_paint(self, ink, r):
        x = self.m + 10
        ink.hl(x, r.x(), r.y() + 22, ink.t["accent"], 2, 0.7)
        ink.dot(x, r.y() + 22, 3.5, ink.t["accent"], ink.t["bg"])

    def rh(self, e, cw, board):
        return 48 if not serious(e) else 34 + 20 * self.wrapn(board, e, 13, cw - 40) + 46

    def decor(self, ink, board, W, H):
        t = ink.t; x = self.m + 10
        ink.vl(x, 0, H, t["accent"], 6, 0.12); ink.vl(x, 0, H, t["accent"], 2, 0.7)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        w = ink.tw(e["title"], 13, True) + 20
        ink.rect(QRectF(r.x() - self.left + 24, r.y() + 4, w, 24), t["raised"], t["accent"], 1, 12)
        ink.tx(r.x() - self.left + 34, r.y() + 8, e["title"], 13, t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); c = tone(t, e); x = self.m + 10
        cy = r.y() + 22
        if s:
            ink.dot(x, cy, 12, c, None, 0.18)
        ink.dot(x, cy, 6 if s else 4.5, c if not e["ack"] else t["muted"], t["bg"])
        ink.rect(r, t["warn_bg"] if s else t["surf"], t["select"] if st.sel else t["border"], 2 if st.sel else 1, 10)
        if e.get("group"):
            ink.chev(r.x() + 14, cy, e.get("open"), t["accent"])
        ink.tx(r.x() + (28 if e.get("group") else 14), r.y() + 11, e["title"], 14, t["text"], s, w=r.width() - 120)
        ink.tx(r.right() - 12, r.y() + 12, e["ago"], 12, t["muted"], align="r", num=True)
        if s:
            h = ink.para(r.x() + 14, r.y() + 36, e["meaning"], 13, t["text"], r.width() - 30, 2)
            buttons(ink, r.x() + 14, r.y() + 40 + h, e, r.width())


# --------------------------------------------------------------------------- Blueprint: a revision register
class Blueprint(Base):
    sel_bar = ("accent", 0)
    m, gap, head_h, top = 12, 0, 28, 24          # top + m/2 = the foot of the head band: no sliver under it

    def rh(self, e, cw, board):
        if not serious(e):
            return 36
        w = cw - 2 * self.m
        return 18 + 18 * self.titn(e, 14, w * .78 - 210 - 34, 3) + 18 * self.wrapn(board, e, 13, w * .78 - 210 - 20, 2) + 40

    _beg = False

    def cx(self, W):
        w = W - 2 * self.m
        if self._beg:                    # no REV column for a Beginner: it is drawing jargon
            return [self.m, self.m, self.m, self.m + words_w(13, True, least=104) + 14, self.m + w * .78, self.m + w]
        return [self.m, self.m + 54, self.m + 54, self.m + 54 + words_w(13, True, least=104) + 14, self.m + w * .78, self.m + w]

    def decor(self, ink, board, W, H):
        t = ink.t; self._beg = bool(board.ctx.get("beg")); c = self.cx(W)
        ink.rect(QRectF(c[0], 4, W - 2 * self.m, 26), t["raised"], t["text"], 1.2)
        for i, (x, s) in enumerate(zip(c[:5], ("" if self._beg else T("No."), "", T("Status"), T("What happened"), T("When")))):
            ink.tx(x + 8, 9, s.upper(), 12, t["text"], True, w=c[i + 1] - x - 10)
        for x in (c[2:5] if not self._beg else c[3:5]):
            ink.vl(x, 4, 30, t["text"], 1)
        # the register ends on its last record: ruled room under it reads as a row that failed to load (uns-B-R5-07)
        yb = max([q[0].bottom() for q in board.cells] or [max(H - 26, 30)]) + 1
        ink.rect(QRectF(c[0], 30, W - 2 * self.m, max(yb - 30, 0)), None, t["text"], 1.2)
        for x in (c[2:5] if not self._beg else c[3:5]):
            ink.vl(x, 30, max(yb, 30), t["text"], 0.8, 0.6)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.rect(QRectF(r.x(), r.y(), r.width(), r.height()), t["bg"])      # a caption spans the sheet: no column rule through its words
        ink.rect(QRectF(r.x(), r.y(), r.width(), r.height()), t["select"], t["text"], 1, 0, 0.25)
        ink.tx(r.x() + 8, r.y() + 6, e["title"].upper(), 12, t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); c = self.cx(st.W)
        if st.sel:
            ink.rect(r, t["select"], None, 1, 0, 0.35)
        ink.hl(r.x(), r.right(), r.bottom(), t["text"], 0.8, 0.6)
        ink.tx(c[0] + 8, r.y() + 9, "" if self._beg else "%03d" % e.get("num", e["n"]) if not e.get("group") else "---", 13, t["muted"], False, "mono", num=True)
        stt = (T("Seen") if e["ack"] else wordof(e)) if not e.get("group") else T("Joined")
        ink.tx(c[2] + 8, r.y() + 9, stt, 13, t["text"], s, w=c[3] - c[2] - 12)
        if s:
            ink.rect(QRectF(c[2] - 2, r.y(), 3, r.height()), t["danger"] if e["sev"] == "DANGER" else t["warn_dot"])
        if e.get("group"):
            ink.chev(c[3] + 14, r.y() + 18, e.get("open"), t["text"])
        rep = " · ×%d" % e["count"] if e["count"] > 1 and not e.get("group") else ""
        ink.tx(c[4] + 8, r.y() + 9, e["ago"] + (" · " + e["who"] if e["who"] else "") + rep, 12, t["text"], False, w=c[5] - c[4] - 14)
        if s:
            h0 = ink.para(c[3] + 8, r.y() + 9, e["title"], 14, t["text"], c[4] - c[3] - 34, 3, True)
            h = ink.para(c[3] + 8, r.y() + 13 + h0, e["meaning"], 13, t["text"], c[4] - c[3] - 20, 2)
            buttons(ink, c[3] + 8, r.y() + 17 + h0 + h, e, c[5] - c[3])
        else:
            ink.tx(c[3] + (26 if e.get("group") else 8), r.y() + 9, e["title"], 14, t["text"], False, w=c[4] - c[3] - 34)


# --------------------------------------------------------------------------- Studio: a clip launcher
class Studio(Base):
    """Channel strips: a problem is a full-width strip (title, advice, action side by side); notices are fader tiles."""
    sel_bar = ("accent", -8)
    m, gap, head_h = 16, 10, 28
    minw = 260

    def span(self, e):
        return True                    # a notice is one compact line of the rack, a problem a taller strip

    def _cols(self, W):
        c1 = int(min(400, max(220, (W - 150) * .42)))
        return c1, int(W - c1 - 90)

    def rh(self, e, cw, board):
        if not serious(e):
            return 40
        c1, c2 = self._cols(cw)
        eng, style, _d, _t = B().look()
        n1 = len(eng.wrap(e["title"], eng.font(style, 15, True), c1 - 16, 4))
        n2 = len(eng.wrap(e.get("meaning") or "", eng.font(style, 13), c2 - 20, 6)) if e.get("meaning") else 0
        if not ROW_BUTTONS:                                # no action row: a short window keeps its room for the sheet
            return int(max(70, 32 + max(n1 * 20, n2 * 18) + 10)) + 32      # Base takes the 32 off again
        return int(max(110, 38 + max(n1 * 20, n2 * 18) + 52))

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.tx(r.x(), r.y() + 5, e["title"], 13, t["muted"], True)
        ink.hl(r.x() + ink.tw(e["title"], 13, True) + 10, r.right(), r.y() + 13, t["rail"], 2)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); c = tone(t, e)
        if not s:                                          # one line: tag, title, time
            ink.rect(r, t["surf"], t["select"] if st.sel else t["border"], 2 if st.sel else 1.2, 4)
            ink.rect(QRectF(r.x() + 1, r.y() + 1, 4, r.height() - 2), c if not e["ack"] else t["rail"], None, 1, 1)
            ink.tx(r.x() + 16, r.y() + 12, wordof(e) if not e.get("group") else T("Joined"), 12, t["muted"], True)
            rx = r.right() - 14
            if e.get("group"):
                ink.chev(rx - 4, r.y() + 20, e.get("open"), t["muted"]); rx -= 28
            ago = ink.tw(e["ago"], 12)
            ink.tx(rx, r.y() + 12, e["ago"], 12, t["muted"], num=True, align="r")
            tx = 16 + words_w(12, True, least=66) + 14
            ink.tx(r.x() + tx, r.y() + 10, e["title"], 14, t["text"], False, w=max(40, r.width() - tx - ago - 52))
            return
        ink.e.paint_elevation(ink.p, r, ink.style, t, 1, 6, ink.dark)
        ink.rect(r, t["surf"], t["select"] if st.sel else t["border"], 2 if st.sel else 1.2, 6)
        ink.rect(QRectF(r.x() + 1, r.y() + 1, r.width() - 2, 3), c if not e["ack"] else t["rail"], None, 1, 1)   # a thin edge: the title is what is read
        top, word = (38, 16) if ROW_BUTTONS else (32, 12)
        ink.tx(r.x() + 12, r.y() + word, wordof(e) if not e.get("group") else T("Joined"), 12, t["muted"], True)
        c1, c2 = self._cols(r.width())
        ink.para(r.x() + 12, r.y() + top, e["title"], 15, t["text"], c1 - 16, 4, True)
        ink.vl(r.x() + c1 + 8, r.y() + 30, r.bottom() - 12, t["rail"], 1)
        ink.para(r.x() + c1 + 22, r.y() + top, e.get("meaning") or "", 13, t["muted"], c2 - 20, 6)
        if ROW_BUTTONS:
            ink.tx(r.x() + 12, r.bottom() - 28, e["ago"], 12, t["muted"], num=True)
        else:                                              # no action row under it: the time sits beside the word
            ink.tx(r.right() - 12, r.y() + word, e["ago"], 12, t["muted"], num=True, align="r")
        buttons(ink, r.x() + c1 + 22, r.bottom() - 40, e, c2)


# --------------------------------------------------------------------------- Swiss: a big numeral and a ruled list
class Swiss(Base):
    sel_bar = ("text", -12)
    m, gap, head_h, left, top = 24, 0, 40, 150, 0
    pinned = True                                # the big count never slides off the top with the list

    def rh(self, e, cw, board):
        if not serious(e):
            eng, style, _d, _t = B().look()
            n = len(eng.wrap(e["title"], eng.font(style, 17, True), cw - 24, 2))
            return 64 + 22 * (n - 1)
        return 54 + 22 * (self.titn(e, 17, cw - 8, 4) - 1) + 20 * self.wrapn(board, e, 14, cw - 8, 4) + 40 + (32 if cw < 420 and ROW_BUTTONS else 0)      # buttons on two lines in a narrow row

    def decor(self, ink, board, W, H):
        t = ink.t; c = board.ctx
        n = c.get("n_alert", 0)                      # the big number is the headline's number (alerts + health checks); the lines under it add up to it
        total = "%d" % (n + c.get("n_health", 0))
        nh = c.get("n_health", 0)
        if nh and not n:                             # no warning stands beside it: a numeral over notices counted nothing on this page
            ink.para(self.m, 16, T("1 health check") if nh == 1 else T("%d health checks") % nh, 14, t["text"], self.left - 40, 3, True)
            return
        short = board.viewport().height() < 300     # a short column: a smaller numeral, so the lines that explain it are all on screen
        tight = board.viewport().height() < 240      # a warning's taller sheet under a long language: smaller again
        d = 64 if tight else 48 if short else 0
        px = 56 if tight else 72 if short else 120
        while px > 56 and ink.tw(total, px, True, num=True) > self.left - 30:
            px -= 4
        if board.viewport().height() < 200:          # no room for the words under it: no bare numeral either, the head says it
            return
        ink.tx(self.m, 8 + (120 - d - px), total, px, t["text"], True, num=True)
        ink.rect(QRectF(self.m, 136 - d, 96, 8), t["accent"] if n + nh else t["muted"])
        y = 156 - d + ink.para(self.m, 156 - d, T("Things to check"), 14, t["text"], self.left - 40, 2, True) + 4      # what the big number counts
        if n or not nh:                             # no "0 alerts" line over the one thing that is counted
            y += ink.para(self.m, y, T("1 alert") if n == 1 else T("%d alerts") % n, 13, t["muted"], self.left - 40, 4, False) + 4
        if nh:                                      # what else makes the one number on the other pages
            said = (T("1 health check") if nh == 1 else T("%d health checks") % nh) if not n else (
                T("plus 1 health check") if nh == 1 else T("plus %d health checks") % nh)
            ink.para(self.m, y, said, 13, t["muted"], self.left - 40, 3, False)

    def head_paint(self, ink, r, e, st):
        t = ink.t
        ink.rect(QRectF(r.x(), r.y() + 6, r.width(), 3), t["text"])
        ink.tx(r.x(), r.y() + 16, e["title"], 14, t["text"], True)

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e)
        if st.sel:
            ink.rect(QRectF(r.x() - 8, r.y(), r.width() + 8, r.height()), t["select"], None, 1, 0, 0.3)
        ink.hl(r.x(), r.right(), r.y() + 0.5, t["text"], 1)
        ink.tx(r.x(), r.y() + 10, (wordof(e) if not e.get("group") else T("Joined")), 12, t["muted"], False)
        ink.tx(r.right(), r.y() + 10, e["ago"], 12, t["muted"], align="r", num=True)
        x = r.x()
        if e.get("group"):
            ink.chev(x + 5, r.y() + 36, e.get("open"), t["text"]); x += 16
        if s:
            h0 = ink.para(x, r.y() + 28, e["title"], 17, t["text"], r.width() - x + r.x(), 4, True, lh=22)
            h = ink.para(x, r.y() + 32 + h0, e["meaning"], 14, t["text"], r.width() - 8, 4)
            buttons(ink, x, r.y() + 36 + h0 + h, e, 0 if r.width() < 420 else r.width())
            if r.width() < 420:                      # a narrow column: the second action goes under the first
                if ROW_BUTTONS:
                    ink.btn(x, r.y() + 36 + h0 + h + 32, T("Mark as seen"), e["key"], "ack", False)
        else:
            h0 = ink.para(x, r.y() + 28, e["title"], 17, t["text"], r.width() - x + r.x(), 2, True, lh=22)
            if meta(e):
                ink.tx(x, r.y() + 6 + h0 + 22, meta(e), 13, t["muted"], w=r.width())


def section_line(ink, r, e, st, h):
    """M-168: "-- + Devices that joined your network (6) --", with no time, level or number of its own."""
    t = ink.t
    if st.sel:
        ink.rect(QRectF(r.x() - 4, r.y(), r.width() + 8, h), None, t["accent"], 1)
    s = "-- [%s] %s%s --" % ("-" if e.get("open") else "+", e["title"], " (%d)" % e["count"] if e.get("open") else "")
    ink.tx(r.x(), r.y() + (h - 18) / 2, s, 14, t["text"], True, "mono", w=r.width())


# --------------------------------------------------------------------------- Root: journalctl
class Root(Base):
    m, gap, head_h, row = 8, 0, 26, 22

    _beg = False

    def _tx(self):
        return 86 + words_w(14, True, "mono", least=132) + 6 if self._beg else 176

    def rh(self, e, cw, board):
        self._beg = bool(board.ctx.get("beg"))
        if not serious(e):
            return 22
        return 8 + 20 * self.titn(e, 14, cw - self._tx(), 3, True, "mono") + 20 * self.wrapn(board, e, 14, cw - self._tx() - 14 - 28, 3, "mono") + 36

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x(), r.y() + 5, "-- %s --" % e["title"], 14, ink.t["muted"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); y = r.y()
        if e.get("group"):
            section_line(ink, r, e, st, 22)
            return
        lvl = {"DANGER": T("CRIT"), "WARNING": T("WARN"), "INFO": "info"}[e["sev"]]      # in the reader's language (lang-R5-03)
        col = {"DANGER": t["danger"], "WARNING": t["warn"], "INFO": t["muted"]}[e["sev"]]
        if st.sel:
            ink.rect(QRectF(r.x() - 4, y, r.width() + 8, 22), t["text"]); col = t["bg"]; fg = t["bg"]
        else:
            fg = t["text"] if e["sev"] != "INFO" else t["muted"]
        ink.tx(r.x(), y + 2, e["when"], 14, fg if st.sel else t["muted"], False, "mono", num=True, w=80)
        if self._beg:                       # plain words for a Beginner, not a log level
            lvl = (T("Seen") if e["ack"] else wordof(e)).lower()
            ink.tx(r.x() + 86, y + 2, lvl, 14, col, e["sev"] != "INFO", "mono", w=self._tx() - 92)
        else:
            ink.tx(r.x() + 86, y + 2, ("[!]" if e["sev"] != "INFO" else " - ") + " " + (lvl if not e["ack"] else "ok  "), 14, col, e["sev"] != "INFO", "mono")
        title = e["title"] + ((" -- " + e["who"]) if e["who"] and e["who"] not in e["title"] else "")
        if s:
            h0 = ink.para(r.x() + self._tx(), y + 2, title, 14, fg, r.width() - self._tx(), 3, True, "mono")
            h = ink.para(r.x() + self._tx(), y + 6 + h0, ("" if self._beg else "-> ") + e["meaning"], 14, t["text"], r.width() - self._tx() - 14 - 28, 3, False, "mono")
            buttons(ink, r.x() + self._tx(), y + 10 + h0 + h, e, r.width() - self._tx())
        else:
            ink.tx(r.x() + self._tx(), y + 2, title, 14, fg, False, "mono", w=r.width() - self._tx())


# --------------------------------------------------------------------------- Phosphor: a BBS message menu
class Phosphor(Base):
    m, gap, head_h, top, row = 22, 0, 28, 52, 26

    _beg = False

    def top_of(self, board):                # a Beginner has no key hint: no empty line kept for it
        return 8 if board.ctx.get("beg") else self.top

    def _tx(self):
        return words_w(14, True, "mono", True, 140) + 10 if self._beg else 76

    def rh(self, e, cw, board):
        self._beg = bool(board.ctx.get("beg"))
        if not serious(e):
            return 26
        return 8 + 20 * self.titn(e, 14, cw - self._tx() - 90, 3, True, "mono") + 20 * self.wrapn(board, e, 14, cw - self._tx() - 90, 3, "mono") + 38

    def decor(self, ink, board, W, H):
        t = ink.t
        if not board.ctx.get("beg"):         # key hints are for Advanced; a Beginner just clicks
            ink.tx(self.m, 16, T("Up/Down select, Enter open"), 12, t["muted"], False, "mono", w=W - 2 * self.m)

    def head_paint(self, ink, r, e, st):
        ink.tx(r.x(), r.y() + 6, e["title"].upper() if self._beg else "== %s ==" % e["title"].upper(), 14, ink.t["accent"], True, "mono")

    def row_paint(self, ink, r, e, st):
        t = ink.t; s = serious(e); y = r.y()
        if e.get("group"):
            section_line(ink, r, e, st, 26)
            return
        fg = t["text"]
        if st.sel:
            ink.rect(QRectF(r.x() - 8, y, r.width() + 16, 26), t["accent"], None, 1, 0, .14)      # a quiet wash, never a slab
            ink.rect(QRectF(r.x() - 8, y, r.width() + 16, 26), None, t["accent"], 1)
            if not self._beg:
                ink.tx(r.x() - 6, y + 4, ">", 14, t["accent"], True, "mono")
        elif e["sev"] == "INFO":
            fg = t["muted"]
        tag = "[!!]" if e["sev"] == "DANGER" else "[!]" if e["sev"] == "WARNING" else "[i]"
        if self._beg:                        # a plain word, not a list number and a bracket code
            ink.tx(r.x(), y + 4, (T("Seen") if e["ack"] else wordof(e)).upper(), 14, fg, True, "mono", w=self._tx() - 10)
        else:
            ink.tx(r.x(), y + 4, "%02d" % e.get("num", e["n"]), 14, fg, False, "mono", num=True)
            ink.tx(r.x() + 34, y + 4, tag, 14, fg if st.sel or e["sev"] == "INFO" else t["danger"] if e["sev"] == "DANGER" else t["warn"], True, "mono")
        title = e["title"]
        ink.tx(r.right(), y + 4, e["when"], 14, fg if st.sel else t["muted"], False, "mono", align="r", num=True)
        if s:
            h0 = ink.para(r.x() + self._tx(), y + 4, title, 14, fg, r.width() - self._tx() - 90, 3, True, "mono")
            h = ink.para(r.x() + self._tx(), y + 8 + h0, e["meaning"], 14, t["text"], r.width() - self._tx() - 90, 3, False, "mono")
            buttons(ink, r.x() + self._tx(), y + 12 + h0 + h, e, r.width() - self._tx())
        else:
            ink.tx(r.x() + self._tx(), y + 4, title, 14, fg, False, "mono", w=r.width() - self._tx() - 90)


SKINS = {"Sleek": Sleek, "Signal": Signal, "Atlas": Atlas, "Scope": Scope, "Fiber": Fiber, "Blueprint": Blueprint,
         "Studio": Studio, "Swiss": Swiss, "Root": Root, "Phosphor": Phosphor}


def _classic_skin():             # Legacy on Qt: Classic's flat, square rows
    import mw_qt_app as qa
    cp = qa.load_addon("classic_pack")
    if cp is not None:
        SKINS[""] = cp.alerts_skin(sys.modules[__name__])


_classic_skin()
