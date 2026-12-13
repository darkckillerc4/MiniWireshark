"""Help: the table of contents, the quick-answer cards and the article
face, one composition per look (BACKLOG TL-06). A helper module."""
from __future__ import annotations

import sys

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


def toc_item(c, p, r, it, sel, hov, row):
    st = "" if c.legacy else c.st
    t, e, tx = c.t, c.eng, sk().tx
    cy = r.center().y()
    if it.get("cap"):
        f = c.f(12, True) if st not in ("Root", "Phosphor", "Scope", "Blueprint") else c.mono(12, True)
        s = it["text"]
        if st in ("Root", "Phosphor", "Scope", "Blueprint", "Signal / Voltage", "Swiss"):
            s = s.upper()
        if st == "Root":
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
    on = sel
    if st == "Sleek":
        if on or hov:
            e.box(p, r.adjusted(6, 2, -6, -2), t["select"] if on else t["raised"], None, 0, radius=10)
        tx(c, p, r.x() + 18, cy, text, c.f(13, on), ink, r.width() - 30)
        if on:
            e.box(p, QRectF(r.x() + 6, cy - 9, 3, 18), t["accent"], radius=2)
    elif st == "Signal / Voltage":
        if on:
            e.box(p, r, t["text"])
        e.hline(p, r.x(), r.right(), r.bottom() - .5, t["text"], 1, .25)
        tx(c, p, r.x() + 12, cy, "%02d" % n, c.nf(14, True), t["bg"] if on else t["muted"])
        tx(c, p, r.x() + 46, cy, text, c.f(13, True), t["bg"] if on else ink, r.width() - 56)
    elif st == "Atlas":
        if on:
            e.box(p, r, t["select"])
        tx(c, p, r.x() + 14, cy, text, c.serif(14, on), ink, r.width() - 70)
        w = min(r.width() - 90, sk().twid(text, c.serif(14, on)))
        e.hline(p, r.x() + 20 + w, r.right() - 44, cy + 7, t["muted"], 1, dash=[1, 3])
        tx(c, p, r.right() - 14, cy, str(n), c.serif(13), t["muted"], al="r")
    elif st == "Scope":
        if on:
            e.box(p, r.adjusted(4, 2, -4, -2), None, t["accent"], 1)
        tx(c, p, r.x() + 14, cy, ("> " if on else "  ") + text, c.mono(13, on), t["accent"] if on else ink, r.width() - 24)
    elif st == "Fiber":
        sx = r.x() + 20
        e.vline(p, sx, r.y(), r.bottom(), t["accent"], 2, .4)
        e.dot(p, sx, cy, 5 if not on else 7, t["accent"] if on else t["muted"], ring=t["bg"])
        tx(c, p, sx + 18, cy, text, c.f(13, on), ink, r.width() - 50)
    elif st == "Blueprint":
        e.hline(p, r.x() + 8, r.right() - 8, r.bottom() - .5, ink, 1, .3)
        if on:
            e.box(p, r.adjusted(8, 1, -8, -1), None, ink, 1.5)
        tx(c, p, r.x() + 14, cy, "H-%02d" % n, c.mono(12), t["muted"])
        tx(c, p, r.x() + 58, cy, text, c.mono(13, on), ink, r.width() - 68)
    elif st == "Studio":
        e.dot(p, r.x() + 18, cy, 4, t["accent"] if on else t["border"])
        if on:
            e.box(p, r.adjusted(4, 2, -4, -2), t["raised"], t["border"], 1, radius=3)
        tx(c, p, r.x() + 34, cy, text, c.f(13, True), ink if on else t["muted"], r.width() - 44)
    elif st == "Swiss":
        if on:
            e.box(p, QRectF(r.x() + 6, r.y() + 6, 5, r.height() - 12), t["accent"])
        tx(c, p, r.x() + 20, cy, "%02d" % n, c.nf(22, True), t["accent"] if on else t["muted"])
        tx(c, p, r.x() + 66, cy, text, c.f(14, on), ink, r.width() - 76)
    elif st == "Root":
        if on:
            e.box(p, r, t["text"])
        fg = t["bg"] if on else t["text"]
        tx(c, p, r.x() + 8, cy, "-rw-r--r--", c.mono(12), t["bg"] if on else t["muted"])
        tx(c, p, r.x() + 98, cy, text.lower().replace(" ", "-"), c.mono(13), fg, r.width() - 106)
    elif st == "Phosphor":
        if on:
            e.box(p, r, t["accent"])
        fg = t["bg"] if on else t["text"]
        tx(c, p, r.x() + 10, cy, "[%d] %s" % (n, text.upper()), c.mono(13, True), fg, r.width() - 20)
    else:
        if on:
            e.box(p, r, t["select"])
        tx(c, p, r.x() + 12, cy, text, c.f(13), ink, r.width() - 20)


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
            return CAP_H if it.get("cap") else TOC_H.get(k, 32)

        def paint_back(self, c, p, r):
            toc_back(c, p, r)

        def paint_item(self, c, p, r, it, sel, hov, row):
            toc_item(c, p, r, it, sel, hov, row)

    return Toc(win, "helpTopics")


class QuickCard(QtWidgets.QAbstractButton):
    """A big "start here" card: the look's own frame, a title, one line."""

    def __init__(self, win, title, body):
        super().__init__()
        self.win = win
        self.title, self.body = title, body
        self.setObjectName("helpCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(100)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                           QtWidgets.QSizePolicy.Fixed)
        self.setAccessibleName(title)
        self.setToolTip(body)
        self.setFocusPolicy(Qt.StrongFocus)

    def sizeHint(self):
        return QtCore.QSize(260, 96)

    def paintEvent(self, _ev):
        c = sk().ctx(self.win)
        e, t = c.eng, c.t
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QRectF(1, 8, self.width() - 2, self.height() - 10)
        hov = self.underMouse() or self.hasFocus()
        e.paint_card(p, r, c.st, t, selected=hov, dark=c.dark)
        st = "" if c.legacy else c.st
        x = r.x() + (16 if st not in ("Root", "Phosphor") else 12)
        tf = c.f(16, True) if st not in ("Atlas",) else c.serif(17, True)
        if st in ("Root", "Phosphor", "Scope", "Blueprint"):
            tf = c.mono(14, True)
        sk().tx(c, p, x + 4, r.y() + 28, self.title, tf, t["text"], r.width() - 40)
        bf = c.f(13) if st != "Atlas" else c.serif(14)
        if st in ("Root", "Phosphor", "Scope", "Blueprint"):
            bf = c.mono(12)
        lines = e.wrap(self.body, bf, r.width() - 40, 2)
        y = r.y() + 52
        for ln in lines:
            sk().tx(c, p, x + 4, y, ln, bf, t["muted"])
            y += 17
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
    fam = lambda role: c.eng.font_css(c.st, role)      # noqa: E731
    t = c.t
    esc = qa.QtInspector._esc
    ti = esc(title)
    if st == "Swiss":
        return (f"<div style='font-family:{fam('display')};font-size:44px;"
                f"font-weight:800;color:{t['text']}'><span style='color:"
                f"{t['accent']}'>{n:02d}</span>&nbsp;{ti}</div><hr>")
    if st == "Atlas":
        return (f"<div style='font-family:{fam('serif')};font-size:30px;"
                f"font-weight:700;color:{t['text']}'>{ti}</div>"
                f"<div style='font-family:{fam('serif')};font-size:13px;"
                f"font-style:italic;color:{t['muted']}'>"
                f"{esc(T('Plate'))} {n}</div><hr>")
    if st == "Root":
        return (f"<div style='font-family:{fam('mono')};font-size:13px;"
                f"font-weight:700;color:{t['text']}'>{esc(T('NAME'))}</div>"
                f"<div style='font-family:{fam('mono')};font-size:14px;"
                f"color:{t['text']}'>&nbsp;&nbsp;&nbsp;&nbsp;{ti} - "
                f"{esc(T('help page'))}</div><br>")
    if st == "Phosphor":
        return (f"<div style='font-family:{fam('mono')};font-size:16px;"
                f"font-weight:700;color:{t['accent']}'>&gt; {ti.upper()}</div>"
                f"<div style='font-family:{fam('mono')};color:{t['muted']}'>"
                f"{'-' * 40}</div><br>")
    if st == "Blueprint":
        return (f"<div style='font-family:{fam('mono')};font-size:12px;"
                f"color:{t['muted']}'>{esc(T('SHEET'))} H-{n:02d}</div>"
                f"<div style='font-family:{fam('mono')};font-size:22px;"
                f"font-weight:700;color:{t['text']}'>{ti.upper()}</div><hr>")
    if st == "Scope":
        return (f"<div style='font-family:{fam('mono')};font-size:20px;"
                f"font-weight:700;color:{t['accent']}'>{ti.upper()}</div><hr>")
    if st == "Studio":
        return (f"<div style='font-size:12px;font-weight:700;color:"
                f"{t['muted']}'>{esc(T('HELP'))} / {n:02d}</div>"
                f"<div style='font-size:24px;font-weight:700;color:"
                f"{t['text']}'>{ti}</div><hr>")
    if st == "Fiber":
        return (f"<div style='font-size:26px;font-weight:700;color:"
                f"{t['text']}'>{ti}</div><div style='color:{t['accent']}'>"
                f"&#9473;&#9473;&#9473;&#9473;</div><br>")
    return (f"<div style='font-size:26px;font-weight:700;color:{t['text']}'>"
            f"{ti}</div><br>")
