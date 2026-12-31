"""MiniWireshark V6 Modern on Qt: the Alerts view (themes thread; see CONTRACT.md).

An inbox with meaning and a next step: alerts grouped by how serious they are, each with what it means in
plain English and a real action, and a detail card for the chosen one. Words and filters are the core's
AlertsTab (values, _visible, related_name); the headline is the window's one verdict (win.overall_status).
Each style composes the board its own way (mw_qt_tabs_net_alerts_skins).
"""
import sys
import time
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T, load_style_engine

CLASSIC = "Opens in the classic window for now."


def bars():
    import sys
    m = sys.modules.get("mw_qt_tabs_bar")
    if m is None:
        import mw_qt_tabs_bar as m
    return m


def nb():
    return sys.modules["mw_qt_tabs_net_a0board"]


def txt():
    return sys.modules["mw_qt_tabs_net_text"]


# Where the chosen alert's detail sits, by look (the lists differ; so must the page): a pane at the right, a sheet
# along the bottom, or a card that opens under the row itself. One widget, moved; keyboard and controls are the same.
PLACE = {"Sleek": "inline", "Fiber": "inline", "Signal": "bottom", "Atlas": "bottom", "Blueprint": "bottom",
         "Root": "bottom", "Phosphor": "right", "Scope": "right", "Studio": "right", "Swiss": "right", "": "right"}

# The grid of each arrangement: section -> (row, column, columns it spans)
GRIDS = {
    "right": {"head": (0, 0, 1), "means": (1, 0, 1), "do": (2, 0, 1), "seen": (3, 0, 1)},
    "Root": {"head": (0, 0, 1), "means": (1, 0, 1), "do": (2, 0, 1), "seen": (3, 0, 1)},       # a pager: one column
    "Signal": {"head": (0, 0, 3), "means": (1, 0, 1), "do": (1, 1, 1), "seen": (1, 2, 1)},   # ticket stubs
    "Blueprint": {"head": (0, 0, 3), "means": (1, 0, 1), "do": (1, 1, 1), "seen": (1, 2, 1)},  # title-block cells
    "Atlas": {"head": (0, 0, 2), "means": (1, 0, 1), "do": (1, 1, 1), "seen": (2, 0, 1)},      # two columns of text
    "inline": {"head": (0, 0, 2), "means": (1, 0, 1), "do": (1, 1, 1), "seen": (2, 0, 2)},
}


def look_now():
    eng = load_style_engine()
    return (eng.STATE.get("style") or "") if eng else ""


class Sheet(QtWidgets.QWidget):
    """The scrolling text of the detail; the card draws this look's own rules between its sections."""

    def __init__(self, card):
        super().__init__()
        self.card = card

    def paintEvent(self, ev):
        self.card.paint_rules(self)


class DetailCard(QtWidgets.QFrame):
    """The chosen alert: what it means, how sure, what to do, and the real buttons. The frame is the style's card."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("alertDetail")
        self.place = "right"
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(2, 2, 2, 2); outer.setSpacing(2)
        sc = QtWidgets.QScrollArea(); sc.setFrameShape(QtWidgets.QFrame.NoFrame); sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.viewport().setAutoFillBackground(False)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget#alertDetailInner { background: transparent; }")
        inner = Sheet(self); inner.setAutoFillBackground(False); inner.setObjectName("alertDetailInner")
        sc.setWidget(inner); outer.addWidget(sc, 100); self.scroll = sc; self.inner = inner
        inner.installEventFilter(self)
        lay = QtWidgets.QGridLayout(inner); lay.setVerticalSpacing(8); lay.setHorizontalSpacing(28)
        self.lay = lay
        self.sev = QtWidgets.QLabel()
        self.title = QtWidgets.QLabel(); self.title.setWordWrap(True)
        f = self.title.font(); f.setPixelSize(18); f.setBold(True); self.title.setFont(f)
        self.sure = QtWidgets.QLabel(); self.sure.setWordWrap(True)
        self.h1 = self._h(T("What it means")); self.means = self._body()
        self.h2 = self._h(T("What to do")); self.steps = self._body()
        self.h3 = self._h(T("What was seen")); self.seen = self._body(); self.seen.setObjectName("muted")
        self.where = QtWidgets.QLabel(); self.where.setObjectName("muted"); self.where.hide()      # what Details has, beside it
        self.primary = QtWidgets.QPushButton(); self.primary.setObjectName("alertAct")      # the card's own look, never the loud solid CTA
        self.ackb = QtWidgets.QPushButton(T("Mark as seen"))
        self.copy = QtWidgets.QPushButton(T("Copy report"))
        self.more = QtWidgets.QPushButton(T("Details"))
        self.note = self._body(); self.note.setObjectName("muted"); self.note.setText(T(txt().DISCLAIMER))
        self.parts = {}
        for name, ws in (("head", (self.sev, self.title, self.sure)), ("means", (self.h1, self.means)),
                         ("do", (self.h2, self.steps)), ("seen", (self.h3, self.seen))):
            box = self.parts[name] = QtWidgets.QWidget(inner); box.setAutoFillBackground(False)
            v = QtWidgets.QVBoxLayout(box); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(5)
            for w in ws:
                v.addWidget(w)
            v.addStretch(1)
        # the real buttons live outside the scrolling text, right under it (never cut off, in any language); the
        # text takes only the height it needs, so no void opens between the words and the actions
        foot = qa.FlowLayout(spacing=8); foot.setContentsMargins(14, 4, 14, 8)
        for b in (self.primary, self.ackb, self.copy, self.more):
            b.setMinimumHeight(30); foot.addWidget(b)
        self.where.setMinimumHeight(30); foot.addWidget(self.where)
        outer.addLayout(foot); self.foot = foot
        under = QtWidgets.QVBoxLayout(); under.setContentsMargins(14, 0, 14, 8); under.addWidget(self.note); self.under = under
        outer.addLayout(under); outer.addStretch(1)
        self.primary.clicked.connect(lambda: view._primary(self.key))
        self.ackb.clicked.connect(lambda: view._ack_keys([self.key]))
        self.copy.clicked.connect(lambda: view._copy(self.key))
        self.more.clicked.connect(lambda: view._open_key(self.key))
        self.key = None
        self._styled = None
        self._grid = None
        self.arrange("right", "")
        self.set_margins()

    def arrange(self, place, st, short=False):
        """Put the four sections where this look wants them. A sheet on a short page stands its three texts side by side."""
        self.place = place
        kind = place if place != "bottom" else "Signal" if short or st not in GRIDS else st
        grid = GRIDS.get(kind, GRIDS["right"])
        if place == "right":
            # wider on a wide page: the same words in fewer lines, so less of them falls below a short window
            self.setMinimumWidth(max(280, min(380, int(self.view.width() * .26)))); self.setMaximumWidth(380)
            self.setMinimumHeight(0); self.setMaximumHeight(16777215)
        else:
            self.setMinimumWidth(0); self.setMaximumWidth(16777215)
            if place == "inline":            # a sheet's fixed height from the last look must not hold the opened card
                self.setMinimumHeight(0); self.setMaximumHeight(16777215)
        if grid is self._grid:
            return
        self._grid = grid
        for box in self.parts.values():
            self.lay.removeWidget(box)
        for name, (r, c, span) in grid.items():
            self.lay.addWidget(self.parts[name], r, c, 1, span, Qt.AlignTop)
        n = max(c + span for _r, c, span in grid.values())
        for c in range(3):
            self.lay.setColumnStretch(c, 1 if c < n else 0)
        self.inner.update()

    def needed(self, width, note=True, evidence=True):
        """The height that shows every word and button at this width; evidence=False: without "What was seen"."""
        w = max(200, width - 4)
        seen = self.parts["seen"]; was = not seen.isHidden()
        for box in self.parts.values():         # each section keeps its own height cache: the last alert's words, else
            box.layout().invalidate()
        seen.setVisible(evidence); self._spread(not evidence); self.lay.invalidate()
        h = self.lay.totalHeightForWidth(w) + self.foot.heightForWidth(w) + 4 + 4 * 2 + (0 if note or self.place == "inline" else 8)
        seen.setVisible(was); self._spread(not was)
        if note:
            h += self.note.heightForWidth(w - 28) + 8
        return h + 4

    def fit_text(self):
        """The scrolling text is as tall as its words (and no taller), and never ends inside a sentence: where the card
        cannot be tall enough, the standing disclaimer (also the count's tooltip) steps aside first, then the whole
        "What was seen" section (Details shows it)."""
        seen = self.parts["seen"]
        for box in self.parts.values():         # each section keeps its own height cache: the last alert's words, else
            box.layout().invalidate()
        short = getattr(self, "is_compact", False)         # a very short window: "What was seen" is under Details
        seen.setVisible(not short); self._spread(short); self._say_where(); self.lay.invalidate()
        w = max(200, self.width() - 4)          # from the card: the scroll area inside may still have its old width
        if self.place == "inline":
            self._inline_fit(w)
        h = max(self.lay.totalHeightForWidth(w), self.inner.height() if self.inner.height() > self.scroll.viewport().height()
                and abs(self.inner.width() - w) <= self.scroll.verticalScrollBar().sizeHint().width() + 2 else 0)      # the sheet as laid out, where that is already taller
        if h <= 0:
            return
        fixed = self.foot.heightForWidth(max(200, self.width() - 4)) + 16      # margins, gaps and the note's foot margin
        if self.place == "bottom" and self.height() < h + fixed <= min(int(.5 * self.view.height()), getattr(self, "limit", 0) or 9999):
            self.setFixedHeight(h + fixed)      # the words settled taller than measured: the sheet grows before any are dropped
        elif h + fixed > self.height() and self.height() > 100:
            seen.setVisible(False); self._spread(True); self._say_where(); self.lay.invalidate()   # the steps take its column: fewer lines
            h = self.lay.totalHeightForWidth(w)
        self._room(h, fixed)
        for lay in (self.lay, self.layout()):       # at once: the first frame showed the sheet as it was before a section stepped aside
            if lay is not None:
                lay.activate()
        QtCore.QTimer.singleShot(0, lambda: self._settle(fixed))

    def _inline_fit(self, w):
        """An opened card that gave height to the warnings under it keeps the steps whole: the evidence (Details has
        it), then how sure step aside. "What to do" keeps its heading."""
        self.h2.show()
        room = self.height() - self.foot.heightForWidth(max(200, self.width() - 4)) - 16
        for part in (self.parts["seen"], self.parts["head"]):
            if self.height() <= 100:
                return
            for box in self.parts.values():
                box.layout().invalidate()
            self.lay.invalidate()
            if self.lay.totalHeightForWidth(w) <= room:
                return
            part.hide()
            self._say_where()
        self.lay.invalidate()
        if self.lay.totalHeightForWidth(w) > room:      # still short: the margins give way before the steps do
            self.set_margins(True)

    def _say_where(self):
        """One line, where a section gave way to a short window: Details has it."""
        means = self.parts["means"].isHidden() and not (self.place == "inline")
        seen = self.parts["seen"].isHidden() and bool(self.seen.text())
        self.where.setText(T("More under Details.") if means or seen else ""); self.where.setVisible(means or seen)

    def least(self, width):
        """An opened card at its smallest: the steps under their heading and the buttons, at the short margins."""
        m = self.lay.contentsMargins(); w = max(200, width - 4 - m.left() - m.right()); f = self.foot.contentsMargins()
        steps = min(self.steps.heightForWidth(w), 2 * self.steps.fontMetrics().lineSpacing())      # longer ones scroll
        return self.h2.sizeHint().height() + steps + self.foot.heightForWidth(max(200, width - 4)) - f.top() - f.bottom() + 6 + 22      # margins and gaps around the three

    def stub(self):
        """The least a compact sheet can be: title, severity, "What to do" and its first line, the buttons. The rest
        of the steps scrolls, so the chosen row and every warning keep their room (sizes-R3-03, brutal-R4-01)."""
        m = self.lay.contentsMargins(); w = max(200, self.width() - 4 - m.left() - m.right())
        return m.top() + m.bottom() + self.parts["head"].layout().totalHeightForWidth(w) + max(0, self.lay.verticalSpacing()) \
            + self.h2.sizeHint().height() + self.steps.fontMetrics().lineSpacing() + self.foot.heightForWidth(max(200, self.width() - 4)) + 14

    def uncompact(self, st):
        self.is_compact = False; self.where.hide()
        for box in self.parts.values():
            box.layout().setSpacing(5)
        self.parts["means"].show(); self.parts["seen"].setVisible(bool(self.seen.text()))
        self._grid = None; self.arrange("bottom", st, True)

    def compact(self, e, means=True):
        """The sheet for a very short window: the title and how serious it is stay, always, then what to do. The
        disclaimer goes first (_room), then "What it means" (a warning's row says it), then "What was seen"; a line
        says Details has them. Returns the height that shows it all."""
        self.is_compact = True
        self.parts["head"].setVisible(True); self.sev.setVisible(True); self.title.setVisible(True); self.sure.hide()
        self.parts["means"].setVisible(means and not (e and e["sev"] in ("DANGER", "WARNING")))
        grid = {"head": (0, 0, 3), "means": (1, 0, 3), "do": (2, 0, 3), "seen": (3, 0, 3)}
        for box in self.parts.values():
            self.lay.removeWidget(box)
        for name, (r, c, span) in grid.items():
            self.lay.addWidget(self.parts[name], r, c, 1, span, Qt.AlignTop)
        self._grid = grid
        self.parts["seen"].setVisible(False); self._say_where()
        for box in self.parts.values():
            box.layout().setSpacing(1)
        return self.needed(self.width(), False, False)

    def _whole_lines(self, most):
        """The tallest height up to `most` that no line of the sheet's text crosses."""
        spans = []
        for lab in (self.sev, self.title, self.sure, self.h1, self.means, self.h2, self.steps, self.h3, self.seen):
            if lab.isHidden() or lab.parentWidget().isHidden() or not lab.text():
                continue
            top = lab.mapTo(self.inner, QtCore.QPoint(0, 0)).y(); line = lab.fontMetrics().lineSpacing()
            spans += [(top + i * line, top + (i + 1) * line) for i in range(max(1, round(lab.height() / line)))]
        if not (self.parts["do"].isHidden() or self.h2.isHidden()):      # a heading never ends the sheet by itself
            a = self.h2.mapTo(self.inner, QtCore.QPoint(0, 0)).y()
            spans.append((a, self.steps.mapTo(self.inner, QtCore.QPoint(0, 0)).y() + self.steps.fontMetrics().lineSpacing()))
        while most > 0 and any(a < most < b - 1 for a, b in spans):
            most -= 1
        return most

    def _room(self, h, fixed):
        room = self.height() - fixed
        whole = self._whole_lines(room) if 0 < room < h else h
        self.scroll.setMaximumHeight(whole if whole < min(room, h) else whole + 2)
        self.note.setVisible(self.height() >= h + 2 + fixed + self.note.heightForWidth(max(200, self.width() - 32)) + 12)

    def _settle(self, fixed):
        """The sheet as Qt then laid it out (a scroll bar narrows it, fonts arrive late) can be taller than measured."""
        if self.inner.height() <= self.scroll.viewport().height():
            return
        self.lay.invalidate(); self.lay.activate()
        h = self.lay.totalHeightForWidth(max(200, self.scroll.viewport().width()))
        # a section hidden a moment ago can still be in the inner height: the second step was cut though it had room (Fiber, 1024)
        self._room(h if 0 < h <= self.height() - fixed else max(h, self.inner.height()), fixed)
        self.layout().activate()
        have = self.scroll.height(); whole = self._whole_lines(have)     # the layout can give less than was reckoned
        if 0 < whole < have:
            self.scroll.setMaximumHeight(whole)

    def _spread(self, on):
        """In a three-column sheet, "What to do" takes the column of the hidden "What was seen"."""
        grid = self._grid or {}
        if grid.get("seen", (0, 0, 0))[:2] != (1, 2):
            return
        r, c, span = grid["do"]
        span = 2 if on else span
        i = self.lay.indexOf(self.parts["do"])
        if i >= 0 and self.lay.getItemPosition(i)[3] != span:
            self.lay.removeWidget(self.parts["do"])
            self.lay.addWidget(self.parts["do"], r, c, 1, span, Qt.AlignTop)
            self.inner.update()

    def eventFilter(self, obj, ev):
        # the words can grow after the last fit (a wrap settles late): a sheet that then overflows is fitted again
        if obj is self.inner and ev.type() == QtCore.QEvent.Resize and not self.parts["seen"].isHidden() \
                and self.inner.height() > self.scroll.viewport().height():
            QtCore.QTimer.singleShot(0, self.fit_text)
        return False

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_text()

    def _h(self, s):
        l = QtWidgets.QLabel(s); f = l.font(); f.setBold(True); f.setPixelSize(14); l.setFont(f)
        return l

    def _body(self):
        l = QtWidgets.QLabel(); l.setWordWrap(True); l.setTextFormat(Qt.PlainText)
        return l

    def set_margins(self, short=False):
        eng = load_style_engine(); st = (eng.STATE.get("style") or "") if eng else ""
        pad = eng.card_metrics(st)["pad"] if eng else 16
        pad = max(pad, 14)
        top = 6 if short else pad
        if self.place == "inline":      # the row above already ends in its own air (imp-A-R6-05)
            top = min(top, 4)
        elif self.place == "bottom" and st in ("Signal", "Atlas"):
            top = max(top, 12)          # words do not hug the sheet's heavy top rule (imp-A-R6-06)
        self.lay.setContentsMargins(pad, top, pad, 2 if short else 6)
        # a rule between title and cells: room both sides, in a short window too (hal-C-R3-03)
        self.lay.setVerticalSpacing(12 if st == "Blueprint" else 18 if st == "Root" else 2 if short else 8)
        self.foot.setContentsMargins(pad, 2 if short else 4, pad, 4 if short else 8); self.under.setContentsMargins(pad, 0, pad, 8)

    def paint_rules(self, sheet):
        """Rules between the sections: ticket perforations, atlas column rules, title-block cells, pager dashes."""
        st = look_now()
        eng = load_style_engine()
        if eng is None or st not in ("Signal", "Atlas", "Blueprint", "Root") or self.place != "bottom" or getattr(self, "is_compact", False):
            return
        t = eng.palette(st, bool(eng.STATE.get("dark")))
        C = QtGui.QColor
        p = QtGui.QPainter(sheet)
        try:
            W, H = sheet.width(), sheet.height()
            means, do, head = (self.parts[k].geometry() for k in ("means", "do", "head"))
            if st == "Signal":
                p.setPen(QtGui.QPen(C(t["muted"]), 2, Qt.DashLine))
                for k in ("do", "seen"):
                    if not self.parts[k].isHidden():
                        x = self.parts[k].geometry().left() - 14
                        p.drawLine(x, means.top(), x, H - 6)
            elif st == "Atlas":
                p.setPen(QtGui.QPen(C(t["border"]), 1))
                p.drawLine(do.left() - 14, means.top(), do.left() - 14, H - 6)
            elif st == "Blueprint":
                p.setPen(QtGui.QPen(C(t["text"]), 1))
                y = head.bottom() + max(1, self.lay.verticalSpacing() // 2)     # between head and cells, never through a word
                p.drawLine(0, y, W, y)
                for k in ("do", "seen"):
                    if not self.parts[k].isHidden():
                        x = self.parts[k].geometry().left() - 14
                        p.drawLine(x, y, x, H)
            else:
                p.setPen(QtGui.QPen(C(t["edge"]), 1, Qt.DashLine))
                for k in ("means", "do", "seen"):
                    if not self.parts[k].isHidden():
                        y = self.parts[k].geometry().top() - max(2, self.lay.verticalSpacing() // 2)
                        p.drawLine(14, y, W - 14, y)
        finally:
            p.end()

    HEADS = {}

    def restyle(self, eng, st, t):
        """The inspector in the voice of the style: headings, action buttons, rules (not one card for all twelve)."""
        key = (st, t.get("accent"), t.get("bg"))
        if key == self._styled:
            return
        self._styled = key
        g = lambda k, fb="#888888": t.get(k) or fb          # noqa: E731
        text, mut, acc = g("text"), g("muted"), g("accent")
        have = set(QtGui.QFontDatabase.families())

        def fam(role):                      # a style sheet takes one family: the first of the look's stack that is installed
            stack = eng.font_stack(st, role)
            for f in stack:
                if f in have:
                    return '"%s"' % f
            return next((f for f in stack if f in ("monospace", "serif", "sans-serif")), "sans-serif")
        mono, serif = fam("mono"), fam("serif")
        for w, base in ((self.h1, "What it means"), (self.h2, "What to do"), (self.h3, "What was seen")):
            b = T(base)
            w.setText({"Root": "-- %s --" % b.lower(), "Phosphor": "== %s ==" % b.upper(), "Blueprint": b.upper(),
                       "Swiss": b, "Atlas": b}.get(st, b))
        look = {
            "Root": "QLabel{font-family:%s;} QPushButton{background:transparent;border:1px solid %s;font-family:%s;color:%s;padding:2px 8px;}"
                    "QPushButton:disabled{color:%s;border-style:dashed;}" % (mono, mut, mono, text, mut),      # dashed says "off" (uns-C-R6-01)
            "Phosphor": "QLabel{font-family:%s;} QPushButton{background:transparent;border:none;font-family:%s;color:%s;padding:2px 4px;}"
                        "QPushButton:disabled{color:%s;}" % (mono, mono, acc, mut),
            "Swiss": "QPushButton{background:transparent;border:1px solid %s;border-radius:0;color:%s;font-weight:bold;padding:3px 12px;}"
                     "QPushButton:disabled{color:%s;border-color:%s;}" % (text, text, mut, mut),
            "Atlas": "QLabel{font-family:%s;} QPushButton{background:transparent;border:none;font-family:%s;font-style:italic;"
                     "text-decoration:underline;padding:3px 4px;} QPushButton:disabled{color:%s;}" % (serif, serif, mut),
            "Blueprint": "QLabel{font-family:%s;} QPushButton{background:transparent;border:1px solid %s;border-radius:0;font-family:%s;padding:4px 10px;}"
                         "QPushButton:disabled{color:%s;border-color:%s;}" % (mono, text, mono, mut, mut),
            "Scope": "QPushButton{background:transparent;border:1px solid %s;border-radius:2px;color:%s;padding:4px 12px;}"
                     "QPushButton:disabled{color:%s;border-color:%s;}" % (acc, acc, mut, mut),
            "Studio": "QPushButton{background:%s;border:1px solid #000;border-bottom:2px solid #000;border-radius:3px;padding:4px 12px;}"
                      "QPushButton:disabled{color:%s;}" % (g("raised"), mut),
            "Fiber": "QPushButton{background:transparent;border:1px solid %s;border-radius:14px;color:%s;padding:4px 14px;}"
                     "QPushButton:disabled{color:%s;border-color:%s;}" % (acc, acc, mut, mut),
            "Signal": "QPushButton{background:transparent;border:2px solid %s;border-radius:0;font-weight:bold;padding:3px 10px;}"
                                "QPushButton:disabled{color:%s;border-color:%s;}" % (text, mut, mut),
        }.get(st, "QPushButton{background:transparent;border:1px solid %s;border-radius:8px;color:%s;padding:4px 12px;}"
                  "QPushButton:disabled{color:%s;border-color:%s;}" % (acc, acc, mut, mut))
        key_ = text if st in ("Root", "Swiss") else acc       # red is for danger there: the main action is an ink key
        look += ("QPushButton#alertAct{background:%s;color:%s;border:1px solid %s;font-weight:bold;font-style:normal;"
                 "text-decoration:none;font-size:13px;padding:4px 12px;margin:0;}" % (key_, g("on_accent") if key_ == acc else g("bg"), key_))
        self.setStyleSheet(look)

    def classic(self):
        """Classic after a Modern look: drop that look's style sheet and its "== HEADING ==" marks."""
        if self._styled is None:
            return
        self._styled = None
        self.setStyleSheet("")
        for w, base in ((self.h1, "What it means"), (self.h2, "What to do"), (self.h3, "What was seen")):
            w.setText(T(base))

    def paintEvent(self, _ev):
        eng = load_style_engine()
        if eng is None:
            return
        st = eng.STATE.get("style") or ""; dark = bool(eng.STATE.get("dark"))
        t = eng.palette(st, dark)
        if st:
            self.restyle(eng, st, t)
        else:
            self.classic()
        p = QtGui.QPainter(self)
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            w, h = self.width(), self.height()
            C = QtGui.QColor
            if st == "Root":                                   # a pager: no frame, one dashed rule above
                p.setPen(QtGui.QPen(C(t["edge"]), 1, Qt.DashLine)); p.drawLine(0, 1, w, 1)
            elif st == "Phosphor":
                p.setPen(QtGui.QPen(C(t["accent"]), 1)); p.setBrush(Qt.NoBrush); p.drawRect(QtCore.QRectF(1.5, 1.5, w - 3, h - 3))
            elif st == "Swiss":                                # a ruled column: heavy rule on top, hairline on the left
                p.fillRect(QtCore.QRectF(0, 0, w, 3), C(t["text"])); p.fillRect(QtCore.QRectF(0, 3, 1, h), C(t["line"]))
            elif st == "Atlas":                                # a sheet under a double rule
                p.setPen(QtGui.QPen(C(t["text"]), 1)); p.drawLine(0, 1, w, 1); p.drawLine(0, 4, w, 4)
            elif st == "Signal":                     # the ticket strip: a solid heavy edge on the board's ink
                p.fillRect(QtCore.QRectF(0, 0, w, h), C(t["panel"])); p.fillRect(QtCore.QRectF(0, 0, w, 3), C(t["text"]))
            elif st == "Blueprint":                            # a title block: boxed (its cells: paint_rules)
                p.setPen(QtGui.QPen(C(t["text"]), 1)); p.setBrush(Qt.NoBrush); p.drawRect(QtCore.QRectF(.5, .5, w - 1, h - 1))
            elif st == "Scope":                                # a panel with corner ticks and an accent label bar
                p.fillRect(QtCore.QRectF(0, 0, w, h), C(t["panel"])); p.setPen(QtGui.QPen(C(t["accent"]), 1))
                for (x, y, dx, dy) in ((1, 1, 1, 1), (w - 2, 1, -1, 1), (1, h - 2, 1, -1), (w - 2, h - 2, -1, -1)):
                    p.drawLine(x, y, x + dx * 10, y); p.drawLine(x, y, x, y + dy * 10)
            elif not (st == "Sleek" and self.place == "inline"):     # there the list's row card goes on under it
                eng.paint_card(p, QtCore.QRectF(1, 1, w - 2, h - 2), st, t, None, None, False, dark)
        finally:
            p.end()

    def show_entry(self, e, steps, meaning, seen, act, ackd):
        self.key = e["key"]
        self.sev.setText(T({"DANGER": "Check this", "WARNING": "Worth a look", "INFO": "Good to know"}[e["sev"]]) + "  ·  " + e["ago"])
        # said once: not above a "What was seen" that says how sure the identification is; a Beginner gets no grade
        sure = T("How sure: %s") % T(e["conf"]) if e["conf"] and not self.view.win.beginner_mode \
            and "How sure of" not in (seen or "") else ""
        if self.place == "bottom" and sure:          # a sheet is short: one line, not two
            self.sev.setText(self.sev.text() + "  ·  " + sure)
        self.title.setText(e["title"])
        self.sure.setText(sure); self.sure.setVisible(bool(sure) and self.place != "bottom")
        self.means.setText(meaning)
        self.steps.setText("\n".join("%d.  %s" % (i + 1, s) for i, s in enumerate(steps)))
        if seen and self.view.win.beginner_mode:
            seen = qa.mw.beginner_plain(seen)
        self.seen.setText(T(seen) if seen else ""); self.parts["seen"].setVisible(bool(seen))
        self.primary.setText(act); self.ackb.setEnabled(not ackd)
        self.ackb.setText(T("Mark as seen") if not ackd else T("Seen"))
        self.primary.setToolTip(act); self.ackb.setToolTip(T("Already seen") if ackd else self.ackb.text())
        # opened under its own row, the card repeats nothing the row already shows: title, time, meaning, two buttons
        under = self.place == "inline"
        shown = under and e["sev"] in ("DANGER", "WARNING") and not ackd
        self.sev.setVisible(not under); self.title.setVisible(not under)
        self.parts["means"].setVisible(not shown)
        twice = shown and self.view.win.style_name() != "Sleek"      # Sleek's opened row hands them down (uns-A-R5-05)
        self.primary.setVisible(not twice); self.ackb.setVisible(not twice)
        if under:           # an empty half is not kept: without the meaning, "What to do" takes the left column
            self.lay.removeWidget(self.parts["do"])
            self.lay.addWidget(self.parts["do"], 1, 0 if shown else 1, 1, 2 if shown else 1, Qt.AlignTop)
            self._grid = None
        self.inner.updateGeometry()
        self.fit_text()
        QtCore.QTimer.singleShot(0, self.fit_text)


def parts_text(st):
    """'2 alerts + 1 health check = 3 things to check': what each part of the one count is."""
    if not st.count:
        return ""
    bits = []
    if st.n_alert:
        bits.append(T("1 alert") if st.n_alert == 1 else T("%d alerts") % st.n_alert)
    if st.n_health:
        bits.append(T("1 health check") if st.n_health == 1 else T("%d health checks") % st.n_health)
    if len(bits) == 1:                              # one kind only: "1 thing to check (1 health check)", no equals sign in prose
        return st.headline + " (" + bits[0] + ")"
    return " + ".join(bits) + " = " + st.headline


@register_tab
class AlertsView(QtTab):
    name = "alerts"
    page_head = True

    SEVS = (("All", "All severities"), ("DANGER", "Check this"), ("WARNING", "Worth a look"), ("INFO", "Good to know"))

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = self.bar = bars().StyleBar(self)
        fl = bar
        self.ack = bars().Toggle(T("Show seen"), T("Show seen")); self.ack.setChecked(False)
        self.ack.toggled.connect(self.rebuild); fl.addWidget(self.ack)
        self.sev = QtWidgets.QComboBox()
        for _v, lab in self.SEVS:
            self.sev.addItem(T(lab))
        self.sev.setAccessibleName(T("Severity")); self.sev.currentIndexChanged.connect(self.rebuild)
        fl.addWidget(self.sev)
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText(T("Search alerts"))
        self.q.setAccessibleName(T("Search alerts")); self.q.setClearButtonEnabled(True); self.q.setMinimumWidth(160)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150, timeout=self.rebuild)
        self.q.textChanged.connect(lambda _s: self._soon.start())
        fl.addWidget(self.q)
        self.inv = QtWidgets.QPushButton(T("Investigate…")); self.inv.setEnabled(False); self.inv.setToolTip(T(CLASSIC))
        self.inv.hide()                              # not wired yet: it lives in the More menu, not as a dead button in the bar
        self.review = QtWidgets.QPushButton(T("Go to newest")); self.review.setToolTip(T("Go to the newest warning you have not seen"))
        self.review.clicked.connect(self._review); fl.addWidget(self.review)
        self.ackb = QtWidgets.QPushButton(T("Mark as seen")); self.ackb.clicked.connect(self._acknowledge); fl.addWidget(self.ackb)
        self.details = QtWidgets.QPushButton(T("Details")); self.details.clicked.connect(self._open); fl.addWidget(self.details)
        self.more = QtWidgets.QPushButton(T("More")); self.more.setMenu(self._more_menu()); fl.addWidget(self.more)
        self.count = QtWidgets.QLabel(""); self.count.setObjectName("muted"); fl.addWidget(self.count); self.count.hide()   # one count: the page head's
        self.count.setToolTip(T(txt().DISCLAIMER)); self.count.setAccessibleDescription(T(txt().DISCLAIMER))
        self.bar.mark(self.ackb, essential=True); self.bar.mark(self.ack, essential=True)
        lay.addWidget(bar)
        body = QtWidgets.QWidget(); bl = QtWidgets.QHBoxLayout(body); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(0)
        self.list = nb().Board(self.win, "alerts", T("Alerts"))
        self.list.changed.connect(self._user_sel); self.list.opened.connect(self._open_key)
        self.list.toggled.connect(self._toggle_group); self.list.acted.connect(self._acted)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda pos: self._more_menu().exec(self.list.viewport().mapToGlobal(pos)))
        bl.addWidget(self.list, 1)
        self.card = DetailCard(self); bl.addWidget(self.card, 0); bl.addStretch(0)         # takes what a short list and its sheet leave
        self.card.setContentsMargins(0, 0, 0, 0)
        self.split = bl; self._place = "right"
        lay.addWidget(body, 1)
        self.empty = self.win.empty_state(self, "nodata", "All clear", "Anything unusual on your network shows up here.")
        lay.addWidget(self.empty, 1); self.empty.hide()
        self.body = body
        self._sig = None; self._open_groups = set(); self._auto = set(); self._rows = {}

    # ---- data ----------------------------------------------------------
    def _more_menu(self):
        m = QtWidgets.QMenu(self)
        m.addAction(T("Details"), self._open)
        m.addAction(T("Mark as seen"), self._acknowledge)
        a_ = m.addAction(T("Investigate…")); a_.setEnabled(False); a_.setToolTip(T(CLASSIC))
        m.addAction(T("Go to related"), self._related)
        m.addAction(T("Copy report"), lambda: self._copy(None))
        for lab in ("Mark expected", "Mute this type", "Mute for this device", "Snooze"):
            a = m.addAction(T(lab)); a.setEnabled(False); a.setToolTip(T(CLASSIC))
        m.setToolTipsVisible(True)
        return m

    def _shim(self):
        mw = qa.mw
        sh = types.SimpleNamespace(
            model=self.model, app=types.SimpleNamespace(SEVERITY_ICON=mw.MiniWireshark.SEVERITY_ICON),
            show_ack_var=types.SimpleNamespace(get=self.ack.isChecked),
            sev_var=types.SimpleNamespace(get=lambda: self.SEVS[max(0, self.sev.currentIndex())][0]),
            q_var=types.SimpleNamespace(get=self.q.text))
        sh.related_name = lambda dev: mw.AlertsTab.related_name(sh, dev)
        return sh

    def rows(self):
        tab = qa.mw.AlertsTab; sh = self._shim(); out = []
        rank = {"DANGER": 0, "WARNING": 1}
        alerts = sorted(self.model.alerts.alerts.values(), key=lambda a: (
            rank.get(a.severity, 2) if not a.acknowledged else 3, -(a.last_seen or a.when or 0)))
        for a in alerts:
            if not tab._visible(sh, a):
                continue
            v = tab.values(sh, a)
            out.append(self._row(a, v))
        return out

    def _row(self, a, v):
        who = str(v[3] or "").strip()
        who = "" if who in ("—", "-", "–") else who
        title = str(v[2] or a.reason)
        low = title.lower()
        if who and (who.lower() in low or "(" in title):
            who = ""                      # never the same name twice
        meaning, _steps, _tgt = txt().MEANING.get(a.kind, txt().GENERIC)
        meaning = T(meaning) if a.kind in txt().MEANING else T(a.interpretation or meaning)
        ts = a.last_seen or a.when or 0
        when = str(v[1])
        return dict(kind="row", key=a.id, akind=a.kind, sev=a.severity if a.severity in ("DANGER", "WARNING") else "INFO",
                    title=title, who=who, when=when, ago=when, ts=ts, conf=str(v[4] or ""), count=int(a.count or 1),
                    status=T(str(v[6])), ack=bool(a.acknowledged), meaning=meaning,
                    tgt=txt().MEANING.get(a.kind, txt().GENERIC)[2], tip="%s\n%s, %s" % (title, who, when))

    @staticmethod
    def _group_title(akind, n, is_open):
        """Closed: how many are folded in. Open: a plain label, because the list below is the count (never "6" above six rows)."""
        if akind == "new_device":
            return T("Devices that joined your network") if is_open else T("%d devices joined your network") % n
        return T("Similar notices") if is_open else T("%d similar notices") % n

    def _entries(self, rows):
        """Sections: needs attention, new notices (the repeats folded), already handled."""
        sec = {"att": [], "info": [], "done": []}
        for r in rows:
            (sec["done"] if r["ack"] else sec["att"] if r["sev"] != "INFO" else sec["info"]).append(r)
        out = []; n = 0

        def add(title, items, fold=False):
            nonlocal n
            if not items:
                return
            out.append(dict(kind="head", key="h:" + title, title=title % len(items) if "%d" in title else title))
            if fold:
                byk = {}
                for r in items:
                    byk.setdefault(r["akind"], []).append(r)
                done = set()
                for r in items:
                    grp = byk[r["akind"]]
                    if len(grp) >= 3:
                        gk = "grp:" + r["akind"]
                        if gk in done:
                            continue
                        done.add(gk)
                        if gk not in self._auto:             # until the reader opens or shuts it: open, so the page is not a blank
                            # a Beginner with a warning above reads one line, not six joins, even when the warning came after them (usr-beg-13)
                            busy = sec["att"] and getattr(getattr(self, "win", None), "beginner_mode", False)
                            (self._open_groups.add if len(grp) <= 12 and not busy else self._open_groups.discard)(gk)
                        n += 1
                        newest = max(grp, key=lambda x: x["ts"])
                        out.append(dict(kind="group", key=gk, sev="INFO", i=n, n=n, akind=r["akind"], count=len(grp), group=True,
                                        open=gk in self._open_groups, ack=False, ts=newest["ts"], when=newest["when"], ago=newest["when"],
                                        who="", meaning="", conf="", status="", act_label="", tgt="none",
                                        title=self._group_title(r["akind"], len(grp), gk in self._open_groups),
                                        tip=T("Click to show or hide them")))
                        if gk in self._open_groups:
                            for m in grp:
                                n += 1; out.append(dict(m, i=n, n=n, member=True))
                        continue
                    n += 1; out.append(dict(r, i=n, n=n))
            else:
                for r in items:
                    n += 1; out.append(dict(r, i=n, n=n))
        add(T("Needs attention (%d)"), sec["att"])
        add(T("Notices (%d)"), sec["info"], True)
        add(T("Seen (%d)"), sec["done"])
        k_ = 0                                           # margin numerals count notices only: a group header takes none
        for e in out:
            if e["kind"] in ("head", "group"):
                e["num"] = 0
            else:
                k_ += 1; e["num"] = k_
        for e in out:
            if e["kind"] == "row":
                e["act_label"] = {"device": T("See the device"), "website": T("See the website"), "none": T("Show details")}[e["tgt"]]
        return out

    def refresh(self):
        self.rebuild()

    def on_events(self, kind, _events):
        if kind == "alerts":
            self.rebuild()

    def _head(self, rows, serious, new):
        st = self.win.overall_status()
        parts = parts_text(st)
        others = max(0, len(new) - len(serious))
        if parts and look_now() == "Swiss":         # the big numeral says the warnings: this line counts the notices, and
            detail = (T("1 notice.") if others == 1 else T("%d notices.") % others) if others else ""       # claims no warning (fed-A-R3-02)
        elif parts:                                 # "2 alerts + 1 health check = 3 things to check"
            detail = parts + (". " + (T("%d other notices.") % others) if others else "")
        elif serious:
            detail = st.headline
        elif new:
            kinds = {r["akind"] for r in rows if not r["ack"]}
            what = T("new devices joined") if kinds == {"new_device"} else T("worth a look when you have a minute")
            detail = T("Nothing urgent. %d notices: %s.") % (len(new), what)
        else:
            detail = st.headline if st.level != "ok" else T("Nothing urgent.")
        title = qa.split_emoji(self.win.tab_label("alerts"))[1] if hasattr(qa, "split_emoji") else T("Alerts")
        self.win.set_head("alerts", title, detail, "notice" if parts and look_now() == "Swiss" else st.level if serious or st.level in ("warn", "danger") else (
            "notice" if new and st.level == "ok" else st.level))

    def rebuild(self):
        rows = self.rows()
        allx = list(self.model.alerts.alerts.values())
        new = [a for a in allx if not a.acknowledged]
        serious = [a for a in new if a.severity in ("DANGER", "WARNING")]
        self._head(rows, serious, new)
        st = self.win.overall_status()
        beg = bool(self.win.beginner_mode)
        self.bar.set_beginner(beg)
        sys.modules["mw_qt_tabs_devices"].menu_arrow(self.more, T("More"))
        self._narrow_bar()
        self.review.setEnabled(bool(serious))
        sig = (tuple((d["key"], d["when"], d["count"], d["ack"]) for d in rows), frozenset(self._open_groups), beg,
               qa.mw.CURRENT_LOCALE if hasattr(qa.mw, "CURRENT_LOCALE") else "", st.n_health, self.ctl.data_mode)
        if sig == self._sig:
            return
        self._sig = sig
        self._rows = {d["key"]: d for d in rows}
        ents = self._entries(rows)
        ts = [d["ts"] for d in rows if d["ts"]]
        ctx = dict(beg=beg, nrows=len([d for d in rows if not d.get('group')]), t0=min(ts + [time.time() - 3600]), t1=max(ts + [time.time()]),
                   serious=st.count, n_alert=st.n_alert, n_health=st.n_health, parts=parts_text(st),
                   headline=st.headline if st.count else T("Nothing needs attention"))
        self.list.set_entries(ents, ctx)
        cur_e = next((e for e in ents if e["key"] == self.list.cur), None)
        if self.list.cur is None or (not getattr(self, "_picked", False) and cur_e
                                     and any(e["kind"] == "row" and not e["ack"] and e["sev"] != "INFO" for e in ents)):
            first = next((e for e in ents if e["kind"] == "row" and not e["ack"] and e["sev"] != "INFO"), None) or \
                next((e for e in ents if e["kind"] == "row"), None)
            if first:
                self.list.cur = first["key"]; self.list.sel = {first["key"]}
        self._sel_changed()
        has = bool(rows)
        self.body.setVisible(has); self.empty.setVisible(not has)
        if not has:
            if self.q.text().strip() or self.sev.currentIndex():
                self.empty.kind = "filtered"
                self.empty.set("No alerts match.", "Clear the search or pick All severities.", (T("Clear filters"), self._clear))
            elif st.n_health and self.ctl.data_mode in ("live", "demo"):      # never "all clear" over an open check (fed-B-R6-04)
                self.empty.kind = "nodata"
                self.empty.set("No alerts.", T("1 thing to check on the Health page.") if st.n_health == 1
                               else T("%d things to check on the Health page.") % st.n_health,
                               (T("Open Health"), lambda: self.win.goto("health")))
            else:
                self.empty.kind = "nodata" if self.ctl.data_mode in ("live", "demo") else "idle"
                self.empty.set("All clear" if self.ctl.data_mode in ("live", "demo") else "Not watching yet",
                               "Anything unusual on your network shows up here." if self.ctl.data_mode in ("live", "demo")
                               else "Start watching and unusual things on your network will show up here.", None)

    def _clear(self):
        self.q.clear(); self.sev.setCurrentIndex(0)

    # ---- selection and actions ----------------------------------------
    def _selected_keys(self):
        al = self.model.alerts.alerts
        ks = [k for k in self.list.sel if k in al]
        for k in list(self.list.sel):
            if k.startswith("grp:"):
                ks += [m["key"] for m in self._rows.values() if m["akind"] == k[4:] and not m["ack"] and m["sev"] == "INFO"]
        return ks

    def _selected(self):
        al = self.model.alerts.alerts
        return [al[k] for k in self._selected_keys() if k in al]

    def narrow(self):
        w = self.window().width() if self.window() is not None else 1440
        return w < 1100

    def _user_sel(self, *_a):
        self._picked = True                  # the reader chose: never move the selection under them
        self._sel_changed()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "details"):
            self._narrow_bar()
        if self._sig is not None and hasattr(self, "card"):
            self._sel_changed()

    def _narrow_bar(self):
        """A narrow window: the sheet's own Details button (and More) do that job, and the bar keeps to one row (58 px of
        list in French)."""
        show = not self.narrow()
        self.q.setPlaceholderText(T("Search alerts") if show else T("Search"))    # whole in the short box
        hint = self.q.fontMetrics().horizontalAdvance(self.q.placeholderText()) + 48
        self.q.setMinimumWidth(max(160, hint) if show else 100)
        self.q.setMaximumWidth(16777215 if show else 115)
        if self.details.isVisibleTo(self) != show:
            self.details.setVisible(show)
        self._one_row()

    def _one_row(self):
        """sizes-R6-01: a narrow page whose sheet holds "Mark as seen" (More has it too) gives up the bar's own before
        the bar takes a second row from the list."""
        self.ackb.setVisible(True)
        if self.narrow() and PLACE.get(look_now(), "right") != "inline" and self.width() > 200 \
                and self.bar.flow.heightForWidth(self.width()) > 2 * self.more.sizeHint().height():
            self.ackb.setVisible(False)

    def _put_card(self):
        """The one detail card goes where this look shows it."""
        st = look_now()
        place = PLACE.get(st, "right")
        if place == "right" and self.narrow():
            place = "bottom"                    # never a hidden drawer: what it means and what to do stay on the page
        skins = sys.modules.get("mw_qt_tabs_net_alerts_skins")
        if skins is not None:
            skins.ROW_BUTTONS = place == "inline"       # Legacy too: the pane holds them (fed-C-10)
        card = self.card
        if place != self._place:
            self._place = place
            card.hide()
            self.split.removeWidget(card)
            self.list.inline = None
            if place == "inline":
                card.setParent(self.list.viewport()); self.list.inline = card
            else:
                card.setParent(self.body); self.split.insertWidget(1, card, 0)
            prev = self.list
            for b in (card.primary, card.ackb, card.copy, card.more):
                QtWidgets.QWidget.setTabOrder(prev, b); prev = b
        self.split.setDirection(QtWidgets.QBoxLayout.TopToBottom if place == "bottom" else QtWidgets.QBoxLayout.LeftToRight)
        card.arrange(place, st)
        return place

    def _sel_changed(self, *_a):
        self.list.chosen = getattr(self, "_picked", False)
        keys = self._selected_keys()
        al = self.model.alerts.alerts
        fresh = any(not al[x].acknowledged for x in keys)
        self.ackb.setEnabled(fresh); self.details.setEnabled(bool(keys))
        self.ackb.setToolTip(T("Mark the chosen alerts as seen") if fresh else
                             T("Already seen") if keys else T("Choose an alert first"))
        self.details.setToolTip("" if keys else T("Choose an alert first"))
        k = self.list.cur
        a = al.get(k)
        d = self._rows.get(k)
        self._put_card()
        if a is None or d is None:
            self.card.setVisible(False); self.list.relayout(); return
        self.card.setVisible(True)
        dev = self.model.registry.by_key.get(a.device_key)
        mine = a.reason.startswith("This computer ") or bool(
            dev and (dev.device_class == "This computer" or (dev.ip and dev.ip in self.model.my_ips)))
        steps = [T(s) for s in txt().steps_for(a, mine)]
        seen = (a.observed or "").strip()
        self.card.show_entry(d, steps, d["meaning"], seen, d["act_label"] if "act_label" in d else T("Show details"), a.acknowledged)
        e = next((c[1] for c in self.list.cells if c[1].get("key") == k and c[1].get("kind") == "row"), None)
        if e:
            self.card.primary.setText(e["act_label"])
        self._size_card()
        QtCore.QTimer.singleShot(0, self._size_card)        # again once the look's fonts have reached the labels

    def _size_card(self):
        """A sheet or an opened card is as tall as its words; a sheet takes at most 40 % of the page and scrolls."""
        card = self.card
        eng = load_style_engine()
        st = look_now()
        if card.isHidden():
            return
        if eng is not None and st:
            card.restyle(eng, st, eng.palette(st, bool(eng.STATE.get("dark"))))
        for w in card.findChildren(QtWidgets.QWidget):
            w.ensurePolished()
        for name in ("head", "means"):
            if self._place == "bottom":
                card.parts[name].setVisible(True)
        card.is_compact = False; card.limit = 0; card.h2.show(); card.parts["do"].show(); card.scroll.show(); card.where.hide()
        for box in card.parts.values():
            box.layout().setSpacing(5)
        card.parts["seen"].setVisible(bool(card.seen.text()))
        if self._place == "inline":      # opened under its row: in a short window "How sure" gives up its two lines
            r = next((c[0].height() for c in self.list.cells if c[1].get("key") == self.list.cur and c[1]["kind"] == "row"), 0)
            card.parts["head"].setVisible(not all(w.isHidden() for w in (card.sev, card.title, card.sure)))      # an empty slot adds a gap
            if card.needed(self.list.viewport().width()) + 16 > self.list.viewport().height() - r - 24:
                card.parts["head"].setVisible(False)
        if self._place == "bottom":
            cap = int(.4 * max(self.height(), 300))
            card.arrange("bottom", st); card.set_margins()
            full = card.needed(self.width())
            if full > cap:
                card.arrange("bottom", st, True); card.set_margins(True)
                full = card.needed(self.width())
            if full > cap:                  # the disclaimer steps aside; the evidence may take up to half the page (hal-B-R2-03)
                whole = card.needed(self.width(), False)
                full = whole if whole <= int(.5 * self.height()) else max(card.needed(self.width(), False, False), min(whole, cap))
            row = self._row_room()
            avail = self.height() - (self.bar.flow.heightForWidth(self.width()) or max(self.bar.height(), self.body.y()))     # the bar as it is about to stand
            # brutal-R3-04: as the page opens, every warning is on the first screen while the sheet's buttons still fit under
            # them; an alert the reader chose gets its room back, "What was seen" included (hal-B-R2-03)
            card.compact(self._rows.get(self.list.cur), False)      # the smallest sheet: title, first step, buttons
            floor = card.stub()
            card.uncompact(st)
            for r_ in reversed([] if getattr(self, "_picked", False) else self.list.attention()):
                if int(r_.bottom()) + 24 <= avail - floor:
                    row = max(row, int(r_.bottom()) + 24)
                    break
            if row > avail - card.stub():       # no room for both as they are: the chosen row alone, not its section's head
                row = min(row, self._row_room(True))
            most = avail - row      # sizes-R3-03: the chosen alert's row is not the sheet's to take
            if row and full > most:
                card.arrange("bottom", st, True); card.set_margins(True)
                full = card.needed(self.width(), False, False)
                if full > most:                 # a very short window: what gives way is said in compact()
                    full = card.compact(self._rows.get(self.list.cur))
                    if full > most:
                        full = card.compact(self._rows.get(self.list.cur), False)
                    full = most             # sizes-R6-01: the row is whole; the sheet scrolls in what is left
                    full = max(full, card.foot.heightForWidth(max(200, self.width() - 4)) + 58)      # the title, over the buttons
            self.list.setMinimumHeight(min(row, max(0, avail - max(56, full))))
            card.limit = avail - self.list.minimumHeight()      # fit_text never grows the sheet into the row
            card.setFixedHeight(max(56, full))
        else:
            card.set_margins()
            self.list.setMinimumHeight(0)
        self.list.relayout()
        # a sheet follows a short list instead of standing at the foot of an empty page (fed-A-R2-05)
        self.list.setMaximumHeight(max(320, self.list.total + 4) if self._place == "bottom" else 16777215)
        card.fit_text()
        if self._place == "inline":
            self.list._reveal()

    def _row_room(self, tight=False):
        """What the list needs to show the chosen row whole; tight: the row scrolled to the top, and the line under it."""
        r = next((c[0] for c in self.list.cells if c[1].get("key") == self.list.cur and c[1]["kind"] in ("row", "group")), None)
        sk = self.list.skin()
        if tight and r is not None:
            return int(r.height()) + 34
        return int(r.height() + sk.top_of(self.list)) + 38 if r is not None else 0     # its margins and the "N more below" line

    def _toggle_group(self, key):
        self._open_groups ^= {key}; self._auto.add(key)
        self._sig = None; self.rebuild()

    def _acted(self, key, act):
        if act == "ack":
            self._ack_keys([key])
        else:
            self._primary(key)

    def _primary(self, key):
        a = self.model.alerts.alerts.get(key)
        if a is None:
            return
        tgt = txt().MEANING.get(a.kind, txt().GENERIC)[2]
        refs = a.refs or {}
        if tgt == "device" and (refs.get("device") in self.model.registry.by_key or a.device_key in self.model.registry.by_key):
            self.win.show_device(refs.get("device") if refs.get("device") in self.model.registry.by_key else a.device_key)
        elif tgt == "website" and refs.get("website"):
            self.win.goto("websites", refs["website"])
        else:
            self.win.inspect("alert", key)

    def _ack_keys(self, keys):
        al = self.model.alerts.alerts
        for k in keys:
            if k in al:
                al[k].acknowledged = True
        self._sig = None
        self.win.overall_status(force=True)
        self.rebuild()

    def _copy(self, key):
        al = self.model.alerts.alerts
        a = al.get(key) if key else (self._selected() or [None])[0]
        if a is None:
            return
        info = txt().MEANING.get(a.kind, txt().GENERIC)
        body = "\n".join([a.reason, "", qa.labelled(T("What it means"), "") + (T(info[0]) if a.kind in txt().MEANING else T(a.interpretation)),
                          qa.labelled(T("What was seen"), a.observed or ""), T("How sure: %s") % T(a.confidence or "")])
        QtWidgets.QApplication.clipboard().setText(body)
        self.win.statusBar().showMessage(T("Report copied"), 3000) if hasattr(self.win, "statusBar") else None

    def _open_key(self, key=None):
        key = key or self.list.cur
        if key and key in self.model.alerts.alerts:
            self.win.inspect("alert", key)

    def _open(self):
        self._open_key(self.list.cur)

    def _acknowledge(self):
        self._ack_keys(self._selected_keys())

    def _review(self):
        new = [c[1] for c in self.list.rows()
               if c[1]["kind"] == "row" and not c[1]["ack"] and c[1]["sev"] in ("DANGER", "WARNING")]
        if new:
            d = max(new, key=lambda x: x["ts"])
            self.list._select(d)
            self.win.inspect("alert", d["key"])

    def _related(self):
        sel = self._selected()
        if not sel:
            return
        a = sel[0]; refs = a.refs or {}
        if refs.get("device") in self.model.registry.by_key:
            self.win.show_device(refs["device"])
        elif refs.get("website"):
            self.win.goto("websites", refs["website"])
        elif a.device_key in self.model.registry.by_key:
            self.win.show_device(a.device_key)

    def reset(self):
        self._sig = None; self._open_groups = set(); self._auto = set()
        self.list.set_entries([])

    def on_style(self):
        self._sig = None
        self.list.skins = {}; self.card.set_margins(); self.card.update()
        eng = load_style_engine()
        if eng is not None and not (eng.STATE.get("style") or ""):
            self.card.classic()
        self.rebuild()
        self.list.relayout()

    def controls(self):
        return [("alerts.ack", self.ack), ("alerts.severity", self.sev), ("alerts.search", self.q),
                ("alerts.review", self.review), ("alerts.acknowledge", self.ackb),
                *([] if self.narrow() else [("alerts.details", self.details)]), ("alerts.more", self.more),
                ("alerts.list", self.list)]

    def first_focus(self):
        return self.list
