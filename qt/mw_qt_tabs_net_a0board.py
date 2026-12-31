"""The painted board shared by Alerts and Health (helper; registers nothing).

`Board` is a scrolling, keyboard-driven, painted list. What it LOOKS like is a Skin per
(view, style): different geometry (list, grid, spine, register, launcher), not just paint.
Skins for Alerts live in mw_qt_tabs_net_alerts_skins.py, for Health in mw_qt_tabs_net_health_skins.py
(fetched lazily: files load in name order, so never at import time).
"""
import sys
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPainterPath, QFontMetricsF

from mw_qt_app import T, load_style_engine

SEV = {"DANGER": "danger", "WARNING": "warning", "INFO": "info", "ok": "ok", "unknown": "unknown"}


def eng():
    return load_style_engine()


def look(win=None):
    e = eng()
    st = (e.STATE.get("style") if e else "")
    dark = bool(e.STATE.get("dark")) if e else False
    return e, st, dark, (e.palette(st, dark) if e else {})


def sys_word(k):
    return {"danger": T("Check this"), "warning": T("Worth a look"), "info": T("Good to know"), "ok": T("Fine"), "unknown": T("Not checked")}.get(k, "")


def sevcol(t, k):
    return {"danger": t["danger"], "warning": t["warn_dot"], "info": t["info"], "ok": t["good"], "unknown": t["muted"]}.get(SEV.get(k, k), t["muted"])


class Ink:
    """Small painting kit bound to one painter + the live style."""

    def __init__(self, p, e, style, dark, t, hot=None):
        self.p, self.e, self.style, self.dark, self.t = p, e, style, dark, t
        self.beg = False                              # set by the board: Beginner draws no shell brackets
        self.edge = None                              # a row running under the list's edge: no line is sliced there
        self.hot = hot if hot is not None else []     # clickable rects painted this frame: (QRectF, key, action)

    def btn(self, x, y, label, key, act, primary=False, h=26, w_max=None):
        """An in-row action in the style's own form. Returns its width; registers the hit rect."""
        e, st, t = self.e, self.style, self.t
        if st in ("Root", "Phosphor"):
            s = label if self.beg else "[ %s ]" % label
            lead = t["text"] if st == "Root" else t["accent"]      # Root: red is for danger, not for links
            bold = bool(primary and (self.beg or st == "Root"))
            f = self.f(14, bold, "mono"); w = QFontMetricsF(f).horizontalAdvance(s) + 4
            self.tx(x, y + (h - QFontMetricsF(f).height()) / 2, s, 14, lead if primary else t["text"], bold, "mono")
            if self.beg:
                self.hl(x, x + w - 4, y + (h + QFontMetricsF(f).height()) / 2 + 1, lead if primary else t["muted"], 1)
        else:
            f = self.f(13, True); w = QFontMetricsF(f).horizontalAdvance(label) + 24
            r = QRectF(x, y, w, h)
            rad = e.METRICS[st]["radius"] if st not in ("Signal", "Atlas", "Swiss", "Blueprint") else 0
            if st == "Swiss":
                self.rect(r, t["text"] if primary else None, t["text"], 1)
                col = t["bg"] if primary else t["text"]
            elif primary:
                self.rect(r, t["accent"], None, 1, rad); col = t["on_accent"]
            else:
                self.rect(r, None, t["edge"], 1.5, rad); col = t["text"]
            self.tx(x + 12, y + (h - QFontMetricsF(f).height()) / 2, label, 13, col, True)
        self.hot.append((QRectF(x, y, w, h), key, act))
        return w

    def f(self, px, bold=False, role=None, num=False):
        return (self.e.num_font(self.style, px, bold, role=role) if num else self.e.font(self.style, px, bold, role=role))

    def tx(self, x, y, s, px=14, col=None, bold=False, role=None, w=None, align="l", num=False):
        """Text with its top at y, elided on the right to w. Returns the width drawn."""
        if not s:
            return 0
        f = self.f(px, bold, role, num)
        if self.edge is not None and y + QFontMetricsF(f).height() > self.edge:
            return 0
        if w is not None:
            s = self.e.fit(s, f, w)
        if align == "r":
            pass
        return self.e.text(self.p, x, y, s, f, col or self.t["text"], align, raw=True)

    def para(self, x, y, s, px, col, w, n=2, bold=False, role=None, lh=None):
        """Wrapped text (at most n lines). Returns the height used."""
        f = self.f(px, bold, role)
        lh = lh or QFontMetricsF(f).height() + 2
        for i, ln in enumerate(self.e.wrap(s, f, w, n)):
            if self.edge is None or y + i * lh + QFontMetricsF(f).height() <= self.edge:
                self.e.text(self.p, x, y + i * lh, ln, f, col, raw=True)
        return lh * len(self.e.wrap(s, f, w, n))

    def tw(self, s, px, bold=False, role=None, num=False):
        return QFontMetricsF(self.f(px, bold, role, num)).horizontalAdvance(s)

    def lh(self, px, role=None):
        return QFontMetricsF(self.f(px, False, role)).height()

    def sev(self, x, cy, k, word=False, size=16):
        key = SEV.get(k, k)
        if not word and key in ("unknown", "info"):
            # no empty circles: "not checked" is a dash (no reading), "info" a small solid dot (a notice, not a problem)
            c = self.t["muted"] if key == "unknown" else self.t["info"]
            if key == "unknown":
                self.rect(QRectF(x + 3, cy - 1, size - 6, 2), c)
            else:
                self.dot(x + size / 2, cy, 4, c)
            return size
        return self.e.paint_sev(self.p, QRectF(x, cy - size / 2, 220, size), k, self.style, self.t, word=word, dark=self.dark)

    def chev(self, x, cy, open_, col=None, s=5):
        """A drawn chevron (two strokes), down when open: never a filled triangle that reads as a typed glyph."""
        pa = QPainterPath()
        if open_:
            pa.moveTo(x - s, cy - s / 2); pa.lineTo(x, cy + s / 2); pa.lineTo(x + s, cy - s / 2)
        else:
            pa.moveTo(x - s / 2, cy - s); pa.lineTo(x + s / 2, cy); pa.lineTo(x - s / 2, cy + s)
        self.p.save(); self.p.setRenderHint(QtGui.QPainter.Antialiasing)
        self.p.setPen(QtGui.QPen(self.e.C(col or self.t["muted"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        self.p.setBrush(Qt.NoBrush); self.p.drawPath(pa); self.p.restore()

    def rect(self, r, fill=None, line=None, w=1, radius=0, a=None):
        self.e.box(self.p, r, fill, line, w, radius, a)

    def hl(self, x0, x1, y, col, w=1, a=None, dash=None):
        self.e.hline(self.p, x0, x1, y, col, w, a, dash)

    def vl(self, x, y0, y1, col, w=1, a=None, dash=None):
        self.e.vline(self.p, x, y0, y1, col, w, a, dash)

    def dot(self, x, y, r, col, ring=None, a=None):
        self.e.dot(self.p, x, y, r, col, ring, a)


class Skin:
    """Geometry + painters for one (view, style). Subclass and override."""
    indent = 0           # how far the members of an open group stand in from their header
    m = 16               # side margin
    gap = 8
    head_h = 34
    row = 48
    top = 0              # space above the first entry for the decor
    bottom = 24
    minw = 0             # grid: min cell width (0 = one column)
    left = 0             # extra left inset for the list (Swiss numeral column, Atlas margin)
    pinned = False       # the decor stays put while the list scrolls (it is a column of its own, not the list's head)

    def top_of(self, board):                     # the decor's height can depend on the page (Beginner, few rows)
        return self.top

    board_idle = False
    idle_minw = 0        # a look whose not-live chips need more width than its cards (full check names, never cut)

    def cols(self, W):
        mw = self.idle_minw if (self.board_idle and self.idle_minw) else self.minw
        return 1 if not mw else max(1, int((W - 2 * self.m + self.gap) // (mw + self.gap)))

    def rh(self, e, cw, board):
        return self.row

    def span(self, e):                           # True: this entry takes a whole row of the grid
        return False

    def decor(self, ink, board, W, H):           # painted in content coordinates, under the entries
        pass

    def head_paint(self, ink, r, e, st):
        pass

    def row_paint(self, ink, r, e, st):
        pass

    def detail_paint(self, ink, r):              # what joins an opened card to its row
        pass


class Board(QtWidgets.QAbstractScrollArea):
    changed = QtCore.Signal()                 # the selection moved
    opened = QtCore.Signal(str)               # Enter / double-click on a row
    toggled = QtCore.Signal(str)              # a group row was opened or closed
    acted = QtCore.Signal(str, str)           # an in-row button: (key, action)

    def __init__(self, win, view, name):
        super().__init__()
        self.win, self.view = win, view
        self.entries, self.cells, self.total = [], [], 0
        self.sel, self.cur, self.hover = set(), None, None
        self.hot = []
        self.ctx = {}
        self.skins = {}
        self.inline = None                    # a widget that opens under the current row (a look without a pane)
        self._pad = 0
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(name)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.horizontalScrollBar().setRange(0, 0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.verticalScrollBar().setSingleStep(24)
        self._last = 0
        self._aligned = False
        self._shape = None
        self.verticalScrollBar().valueChanged.connect(self._snap)
        self.below = QtWidgets.QLabel(self); self.below.setAlignment(Qt.AlignCenter); self.below.hide()

    # --- skins -----------------------------------------------------------
    def skin(self):
        _e, style, _d, _t = look()
        mod = sys.modules.get("mw_qt_tabs_net_%s_skins" % self.view)
        if mod is None:
            return Skin()
        sk = self.skins.get(style)
        if sk is None:
            sk = self.skins[style] = mod.SKINS.get(style, mod.SKINS["Sleek"])()
        return sk

    # --- data ------------------------------------------------------------
    def set_entries(self, entries, ctx=None):
        self.entries = entries
        self.ctx = ctx or {}
        kept = ("row", "group") if self.view == "health" else ("row",)     # Health's fold row keeps the keyboard where it is
        keys = {e["key"] for e in entries if e["kind"] in kept}
        self.sel &= keys
        if self.cur not in keys:
            self.cur = None
        self.relayout()

    def rows(self):
        return [c for c in self.cells if c[1]["kind"] in ("row", "group")]

    def relayout(self):
        sk = self.skin()
        W = max(self.viewport().width(), 100)
        sk.board_idle = bool(self.ctx.get("stale")); sk.board_plan = bool(self.ctx.get("plan"))
        cols = sk.cols(W)
        inner = W - 2 * sk.m - sk.left
        cw = (inner - sk.gap * (cols - 1)) / cols
        y, cells, line, x0 = sk.top_of(self) + sk.m / 2, [], [], sk.m + sk.left
        self.cols = cols

        def flush():
            nonlocal y, line
            if line:
                hh = max(h for _r, _e, h in line)
                for i, (_r, e, _h) in enumerate(line):
                    in_ = sk.indent if e.get("member") else 0      # nesting is shown by position
                    cells.append((QRectF(x0 + i * (cw + sk.gap) + in_, y, cw - in_, hh), e))
                y += hh + sk.gap
                line = []
        for e in self.entries:
            if e["kind"] == "head":
                flush()
                cells.append((QRectF(x0, y, inner, sk.head_h), e)); y += sk.head_h + sk.gap / 2
            elif cols > 1 and sk.span(e):
                flush()
                cells.append((QRectF(x0, y, inner, sk.rh(e, inner, self)), e)); y += cells[-1][0].height() + sk.gap
            else:
                h = sk.rh(e, cw, self)
                line.append((None, e, h))
                if len(line) >= cols:
                    flush()
            if self.inline is not None and e["kind"] == "row" and e["key"] == self.cur and not self.inline.isHidden():
                flush()
                room = self.viewport().height() + self._pad - cells[-1][0].height() - 24
                hh = max(140, min(self.inline.needed(int(inner), False), room))
                cells.append((QRectF(x0, y - sk.gap + 2, inner, hh), dict(kind="detail", key="detail", of=e["key"])))
                y += hh + 2
        flush()
        y -= self._make_room(cells)
        self.total = int(y + sk.bottom)
        self.cells = cells
        # the first screen ends on a card boundary: a half-drawn last card reads as cut-off, so the viewport gives up
        # the few pixels under the last whole card (only while the list scrolls, and only a little)
        full = self.viewport().height() + self._pad
        pad, said0 = 0, 20
        if self.total > full + 4 and any(c[1]["kind"] == "detail" for c in cells):
            pad = 20                                        # the line, under an opened card too (brutal-R4-01)
        elif self.total > full + 4:
            said = 20                                       # the line that says how many are below
            fit = max([c[0].bottom() for c in cells if c[0].bottom() <= full - said] or [0])
            if self.view == "health" and 0 < full - said - fit:
                fit = self._share_out(cells, fit, full - said)
            # never a blank band over 60 px (fed-B-R5-03, uns-C-R5-10): past that the next one runs under the edge
            if fit > 0.5 * full and said <= full - fit <= 60:
                pad = int(full - fit)
            elif full > 3 * said:
                pad = said
        if pad > said0 and self.view == "alerts":      # sizes-R6-01: never at the price of the chosen row
            own = next((r.height() for r, e in cells if e["key"] == self.cur and e["kind"] == "row"), 0)
            if own:
                pad = max(said0, min(pad, int(full - own - 10)))
        if pad != self._pad:
            self._pad = pad
            self.setViewportMargins(0, 0, 0, pad)
        sb = self.verticalScrollBar()
        # the end of a scrolling list is a row top too: scrolled to the end (the chosen alert is the last one), the row
        # at the top edge was cut through the middle. The room under the last row is left blank
        end = max(0, self.total - self.viewport().height())
        top = next((t for t in self._tops() if t >= end), None) if end else None
        self._aligned = top is not None
        sb.setRange(0, end if top is None else top); sb.setPageStep(self.viewport().height())
        # the list or the sheet under it changed height (or another alert is chosen): the chosen one is on screen again.
        # A reader's own scrolling changes none of these, so it is never undone
        shape = (self.viewport().height(), self.total, self.cur)
        if self.view == "alerts" and shape != self._shape:
            self._shape = shape
            self._keep_selected()
        self._place_inline()
        self._say_below()
        self.viewport().update()

    def _share_out(self, cells, fit, end):
        """uns-A-R6-04: the first screen of Health ends on a whole card. The lines of cards above share the room the
        next one would have been sliced in (no card cut, no blank band); returns where the last whole one now ends."""
        slack = end - fit
        tops = sorted({r.top() for r, e in cells if e["kind"] in ("row", "group") and r.bottom() <= fit + .5})
        if not tops or slack > 120 * len(tops):
            return fit
        more = slack / len(tops)
        for i, (r, e) in enumerate(cells):
            over = sum(1 for t in tops if t < r.top())
            cells[i] = (QRectF(r.x(), r.y() + over * more, r.width(), r.height() + (more if r.top() in tops else 0)), e)
        self.total += int(slack)
        return end

    chosen = False                # the reader picked a row (the view says so)

    def attention(self, cells=None):
        """The warnings not yet seen: their rectangles, top to bottom."""
        return [r for r, e in (self.cells if cells is None else cells)
                if e["kind"] == "row" and not e.get("ack") and e.get("sev") in ("DANGER", "WARNING")]

    def _make_room(self, cells):
        """brutal-R4-01: a card opened under its row gives height back (it scrolls) until every warning is on the first
        screen; returns how much the rows under it moved up."""
        i = next((n for n, (_r, e) in enumerate(cells) if e["kind"] == "detail"), None)
        att = self.attention(cells) if self.view == "alerts" and not self.chosen else []      # the reader's own pick keeps its room
        if i is None or not att:
            return 0
        r, e = cells[i]
        over = att[-1].bottom() - (self.viewport().height() + self._pad - 22)
        floor = self.inline.least(int(r.width())) if hasattr(self.inline, "least") else 110
        cut = min(over, r.height() - floor)
        if cut <= 0 or over > cut:                       # too many warnings to fit anyway: the card keeps its room
            return 0
        cells[i] = (QRectF(r.x(), r.y(), r.width(), r.height() - cut), e)
        for n in range(i + 1, len(cells)):
            cells[n] = (cells[n][0].translated(0, -cut), cells[n][1])
        return cut

    def _say_below(self):
        """brutal-R3-04: empty room under the last whole one read as the end of the list, with more below it."""
        end = self.verticalScrollBar().value() + self.viewport().height()
        n = sum(1 for r, en in self.cells if en["kind"] in ("row", "group") and r.bottom() > end + .5)
        if not n or self._pad < 16:
            self.below.hide()
            return
        e, _style, _dark, t = look()
        if e is not None:
            self.below.setStyleSheet("background:%s;color:%s;" % (t["bg"], t["muted"]))
        self.below.setText(T("%d more below") % n + "  \u2193")
        self.below.setGeometry(self.viewport().x(), self.viewport().geometry().bottom() + 1, self.viewport().width(), self._pad)
        self.below.show(); self.below.raise_()

    def _keep_selected(self):
        i = next((n for n, (_r, en) in enumerate(self.cells) if en.get("key") == self.cur and en["kind"] in ("row", "group")), None)
        if i is None:
            return
        r = self.cells[i][0]; sb = self.verticalScrollBar(); h = self.viewport().height()
        low = max([c[0].bottom() for c in self.cells if c[1].get("of") == self.cur] + [r.bottom()])
        head = self.cells[i - 1][0] if i and self.cells[i - 1][1]["kind"] == "head" else r
        if low <= h:
            to = 0                                          # it shows from the very top, its group head included
        elif low - head.top() + self.skin().m / 2 <= h:
            to = int(head.top() - self.skin().m / 2)
        else:
            to = int(r.top() - 8)
        self._snapping = True                               # exact: the row-step snap would move it past the head
        try:
            sb.setValue(max(0, to))
        finally:
            self._snapping = False
        self._last = sb.value()

    def _place_inline(self):
        if self.inline is None:
            return
        off = self.verticalScrollBar().value()
        for r, en in self.cells:
            if en["kind"] == "detail":
                self.inline.setGeometry(int(r.x()), int(r.y()) - off, int(r.width()), int(r.height()))
                return
        self.inline.setGeometry(0, -10000, self.inline.width(), self.inline.height())      # no row to hang from

    def scrollContentsBy(self, dx, dy):
        self._place_inline()
        self._say_below()
        self.viewport().update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.relayout()

    # --- per-row scrolling ---------------------------------------------------
    def _tops(self):
        m = self.skin().m / 2
        return sorted({int(c[0].top() - m) for c in self.cells if c[0].top() - m > 0})

    def _snap(self, v):
        """A scrolling list moves a whole row at a time: the top edge always lands on a row (or heading) top, in the
        direction the user scrolled, so no row is ever sliced by the edge of the list. The end of the list is exact."""
        sb = self.verticalScrollBar(); last, self._last = self._last, v
        if getattr(self, "_snapping", False) or v <= 0 or v >= sb.maximum():
            return
        tops = self._tops()
        if not tops or v in tops:
            return
        if v > last:
            t = next((x for x in tops if x >= v), sb.maximum())
        else:
            t = max([x for x in tops if x <= v] or [0])
        t = min(t, sb.maximum())
        if t != v:
            self._snapping = True
            try:
                sb.setValue(t)
            finally:
                self._snapping = False
            self._last = t

    def _shown(self, r, off, H):
        """True when the cell is whole inside the window [off, off+H]; a list that scrolls never draws a sliced row
        (the blank strip under the last whole row is the viewport's own background)."""
        return r.bottom() <= off + H + 0.5 and (
            r.top() >= off - 1 or not self._aligned and off >= self.verticalScrollBar().maximum())

    # --- painting --------------------------------------------------------
    def paintEvent(self, _ev):
        e, style, dark, t = look()
        p = QtGui.QPainter(self.viewport())
        if e is None:
            p.end(); return
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            p.fillRect(self.viewport().rect(), e.C(t["bg"]))
            sk = self.skin(); self.hot = []; ink = Ink(p, e, style, dark, t, self.hot); ink.beg = bool(self.ctx.get("beg"))
            off = self.verticalScrollBar().value()
            W = self.viewport().width()
            if sk.pinned:
                sk.decor(ink, self, W, self.viewport().height())
            p.translate(0, -off)
            if not sk.pinned:
                sk.decor(ink, self, W, max(self.total, self.viewport().height()))
            vis = QRectF(0, off - 120, W, self.viewport().height() + 240)
            focus = self.hasFocus()
            H = self.viewport().height(); scrolls = self.total > H + 4
            cells = self.cells
            # whole rows only, unless that leaves a blank band over 60 px: then the next one runs under the edge
            under = scrolls and off + H - max([c[0].bottom() for c in cells if c[0].bottom() <= off + H + .5 and c[1]["kind"] != "head"] or [off]) > 60
            for i, (r, en) in enumerate(cells):
                if not r.intersects(vis):
                    continue
                if en["kind"] == "detail":
                    sk.detail_paint(ink, r)
                    continue
                runs = under and r.top() >= off - 1 and r.top() < off + H        # it runs under the edge, cut
                if scrolls and not runs and not self._shown(r, off, H):
                    continue
                if scrolls and en["kind"] == "head":      # a heading never ends the list without its first row
                    nxt = next((c for c in cells[i + 1:] if c[1]["kind"] != "head"), None)
                    if nxt is not None and not under and not self._shown(nxt[0], off, H):
                        continue
                if en["kind"] == "head":
                    sk.head_paint(ink, r, en, None)
                else:
                    st = types.SimpleNamespace(sel=en["key"] in self.sel, cur=(en["key"] == self.cur), focus=focus,
                                               hover=(en["key"] == self.hover), W=W, board=self, i=en.get("i", 0), ctx=self.ctx)
                    ink.edge = off + H if runs else None
                    sk.row_paint(ink, r, en, st)
                    ink.edge = None
                    bar = getattr(sk, "sel_bar", None)      # a tint alone is 1.0 to 1.1 : 1 in some looks: a solid edge bar
                    if bar and st.sel:
                        ink.rect(QRectF(max(0, r.x() + bar[1]), r.y() + 2, 4, r.height() - 5), t[bar[0]], None, 1, 0, 1)
                    if st.cur and focus:      # the keyboard ring: 2 px, from the shell's focus token
                        ring = self.win.tok("focus")
                        p.setBrush(Qt.NoBrush); p.setPen(e.pen(ring, 2))
                        p.drawRect(r.adjusted(1, 1, -1, -1))
        finally:
            p.end()

    # --- input -----------------------------------------------------------
    def _at(self, pos):
        y = pos.y() + self.verticalScrollBar().value()
        for r, en in self.cells:
            if en["kind"] not in ("head", "detail") and r.contains(pos.x(), y):
                return en
        return None

    def _select(self, en, add=False):
        k = en["key"]
        if add:
            self.sel ^= {k}
        else:
            self.sel = {k}
        self.cur = k
        self.changed.emit(); self._reveal(); self.viewport().update()

    def _reveal(self):
        for r, en in self.cells:
            if en.get("key") == self.cur:
                sb = self.verticalScrollBar(); h = self.viewport().height()
                low = max([c[0].bottom() for c in self.cells if c[1].get("of") == self.cur] + [r.bottom()])
                if r.top() < sb.value():
                    sb.setValue(int(r.top() - 8))
                elif low > sb.value() + h:
                    sb.setValue(int(min(low - h + 8, r.top() - 8)))
                first = next((c for c in self.cells if c[1]["kind"] != "head"), None)
                if first is not None and first[1].get("key") == self.cur and low <= h:
                    sb.setValue(0)

    def mousePressEvent(self, ev):
        self.setFocus()
        cy = ev.position().y() + self.verticalScrollBar().value()
        for r, key, act in self.hot:
            if r.contains(ev.position().x(), cy):
                self.cur = key; self.sel = {key}; self.changed.emit(); self.acted.emit(key, act); return
        en = self._at(ev.position())
        if en:
            self._select(en, bool(ev.modifiers() & Qt.ControlModifier))
            if en["kind"] == "group":
                self.toggled.emit(en["key"])

    def mouseDoubleClickEvent(self, ev):
        en = self._at(ev.position())
        if en and en["kind"] == "row":
            self.opened.emit(en["key"])

    def mouseMoveEvent(self, ev):
        en = self._at(ev.position())
        k = en["key"] if en else None
        if k != self.hover:
            self.hover = k; self.viewport().update()
        self.setToolTip(en.get("tip", "") if en else "")

    def leaveEvent(self, _ev):
        self.hover = None; self.viewport().update()

    def keyPressEvent(self, ev):
        rows = self.rows(); keys = [c[1]["key"] for c in rows]
        k = ev.key()
        if not keys or k not in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End,
                                 Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_PageUp, Qt.Key_PageDown):
            super().keyPressEvent(ev); return
        i = keys.index(self.cur) if self.cur in keys else -1
        if k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and i >= 0:
            en = rows[i][1]
            if en["kind"] == "group":
                self.toggled.emit(en["key"])
            elif k != Qt.Key_Space:
                self.opened.emit(en["key"])
            return
        step = {Qt.Key_Down: 1, Qt.Key_Right: 1 if self.cols > 1 else 0, Qt.Key_Up: -1, Qt.Key_Left: -1 if self.cols > 1 else 0,
                Qt.Key_PageDown: 6, Qt.Key_PageUp: -6}.get(k)
        if k in (Qt.Key_Down, Qt.Key_Up) and self.cols > 1:
            step = self.cols * (1 if k == Qt.Key_Down else -1)
        if k == Qt.Key_Home:
            j = 0
        elif k == Qt.Key_End:
            j = len(keys) - 1
        elif step:
            j = max(0, min(len(keys) - 1, (i if i >= 0 else (0 if step > 0 else 0)) + step if i >= 0 else 0))
        else:
            return
        self._select(rows[j][1])

    def focusInEvent(self, ev):
        super().focusInEvent(ev)
        if self.cur is None and self.rows():
            self._select(self.rows()[0][1])
        self.viewport().update()

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev); self.viewport().update()
