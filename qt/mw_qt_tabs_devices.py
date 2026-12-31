"""MiniWireshark V6 Modern on Qt: the Devices view (themes thread; see CONTRACT.md).

The rows are the core's own words (DevicesTab.values) and visibility rules
(DevicesTab._visible); the style engine paints each row in its style's form.
The full detail of a device is one Enter away, in the Inspector.
"""
import collections
import sys
import time
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T, load_style_engine

KEY, ROW, RANK, VMAX = Qt.UserRole + 1, Qt.UserRole + 2, Qt.UserRole + 3, Qt.UserRole + 4


CLASSIC = "Opens in the classic window for now."
KINDS = ("device", "website", "flow", "remote")


def bars():
    m = sys.modules.get("mw_qt_tabs_bar")
    if m is None:
        import mw_qt_tabs_bar as m
    return m


def paint_mod():
    """The private helper that composes each style's list (fetched lazily, never at import)."""
    m = sys.modules.get("mw_qt_tabs_lists_paint")
    if m is not None and not getattr(m, "_registered", False):
        m._registered = True
        m.register()
        cp = qa.load_addon("classic_pack")      # Legacy on Qt: Classic's table forms
        if cp is not None:
            cp.register_lists(m)
    return m


def look():
    eng = load_style_engine()
    k = (eng.STATE["style"] if eng else "")
    return eng, k, bool(eng.STATE.get("dark")) if eng else False


def spec_of(kind):
    m = paint_mod(); eng, k, _d = look()
    return (m.spec_for(k, kind if kind in KINDS else "device") if m else None)


# the registries other views may read: (style, kind) -> painter(p, r, d, i, vmax, sel, t, dark, st)
def _registries():
    m = paint_mod()
    return (m.ROW_PAINTERS, m.CELL_PAINTERS) if m else ({}, {})


# looks whose sheet hides Qt's menu arrow, and Atlas, whose flat text button has it painted over the last letter
TYPED_ARROW = ("Swiss", "Atlas", "Root", "Phosphor")


def menu_arrow(b, word):
    """One arrow on a button that opens a menu: typed where Qt's own is hidden or lands on the word, else Qt's alone."""
    typed = look()[1] in TYPED_ARROW
    text = word + (" \u25be" if typed else "")
    if b.text() != text or bool(b.styleSheet()) != typed:
        b.setText(text)
        b.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0; }" if typed else "")


class SearchBox(QtWidgets.QLineEdit):
    """A search field wide enough for its own hint, whatever padding the style gives it (usr-adv-14)."""
    def sizeHint(self):
        s = super().sizeHint()
        o = QtWidgets.QStyleOptionFrame(); self.initStyleOption(o)
        room = QtCore.QSize(self.fontMetrics().horizontalAdvance(self.placeholderText()) + 12, s.height())
        need = self.style().sizeFromContents(QtWidgets.QStyle.CT_LineEdit, o, room, self)
        return QtCore.QSize(max(220, need.width()), s.height())


class CellList(QtWidgets.QListView):
    """The list: its owner refits the grid when the width changes."""
    def __init__(self, owner):
        super().__init__()
        self.owner = owner

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.owner.fit_grid()


def share_title(kind):
    """The band under the Websites list plots visits, every other one bytes: its title says which."""
    return "How the visits are shared" if kind == "website" else "How the data is shared"


def ctx_beg(owner):
    return bool(getattr(owner.win, "beginner_mode", False))


def share_parts(kind, rows, eng):
    """The band's (label, value) pairs, biggest first, and the note under each. Connections are summed by host and device, and a
    host used by two devices names the device, so no two parts read the same (usr-adv-R3-04). Websites: always visits, whatever
    the sort (bytes under "Most traffic")."""
    m = paint_mod()
    hosts = collections.Counter(n for n, _ip in {(d["name"], d.get("ip", "")) for d in rows}) if kind == "flow" else {}
    tot, subs = {}, {}
    for d in rows:
        name = d["name"]
        if hosts.get(name, 0) > 1:
            name = "%s \u00b7 %s" % (name, d.get("ip", ""))
        tot[name] = tot.get(name, 0) + max(0, d.get("req", 0) if kind == "website" else m.total(d))
        ip = d.get("ip", "")
        if kind == "website" and ip and ip != "\u2014":
            me = eng.T_("This computer")
            subs[name] = eng.T_("Used by") + " " + ip.replace(me, me[:1].lower() + me[1:])     # mid-sentence (uns-C-R3-06)
        else:
            subs[name] = " \u00b7 ".join(x for x in (eng.T_(d["cls"]) if d.get("cls") else "",
                                                     ip if kind != "website" and not name.endswith(" \u00b7 " + ip) else "") if x)
    return sorted(tot.items(), key=lambda x: -x[1]), subs


def share_rows(tot, keep=6):
    """(name, value) pairs, biggest first, as the band draws them: at most `keep`, the rest summed in "Other (n)"."""
    if len(tot) <= keep:
        return tot
    rest = tot[keep - 1:]
    return tot[:keep - 1] + [(T("Other (%d)") % len(rest), sum(v for _n, v in rest))]


class ShareBand(QtWidgets.QWidget):
    """Under a short list: how the data is shared between its rows, so the page below a few rows is content, not a blank.
    Each style draws its own form (see FORMS) from the same shares; it adapts to the height it is given, paints only inside
    itself, and shows less (never over its neighbours) when the page is short."""
    H = 150

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.setMinimumHeight(0)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.setAccessibleName(T(share_title(getattr(owner, "kind", ""))))

    def minimumSizeHint(self):
        return QtCore.QSize(0, 0)

    def paintEvent(self, _ev):
        o = self.owner; eng, k, dark = look()
        rows = [d for d in (o.rows_now or [])]
        if eng is None or not rows or self.height() < 64 or (k == "Sleek" and o.kind == "website") or (k in ("Blueprint", "Root") and o.kind == "device"):
            return                               # Sleek's website cards already compare the sites: no second chart (uns-A-R3-03);
                                                 # Blueprint's device list has a share column of its own (dvz-B-R3-09)
        if k == "Phosphor" and o.kind == "device":     # so does Phosphor's where the table has room for it (uns-C-R6-03)
            m = sys.modules["mw_qt_tabs_lists_paint2"]; ch = m.QFontMetricsF_adv(eng.font(k, 15, role="mono"))
            if m.phos_cols(o.list.viewport().width() - 40, ch).get("bar"):
                return
        t = eng.palette(k, dark)
        tot, subs = share_parts(o.kind, rows, eng)
        whole = sum(v for _n, v in tot)
        if k == "Root" or k == "Phosphor":            # the table right above has these columns (uns-C-R2-04, fed-C-R3-03,
            subs = dict.fromkeys(subs, "")                           # uns-C-R3-04, uns-C-R5-07)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing); p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        p.setClipRect(self.rect())
        if not o.win.is_live() and look()[1] not in ("", "Swiss"):   # stopped: dimmed, never "now"
            p.setOpacity(.55)
        sys.modules["mw_qt_tabs_lists_paint"].BEG = bool(getattr(o.win, "beginner_mode", False))
        try:
            W, Hh = self.width(), self.height()
            ctx = dict(kind=o.kind, p=p, e=eng, k=k, t=t, W=W, H=Hh, cell=getattr(o, "cell", QtCore.QSize(0, 44)).height(), x0=8, w=W - 16, tot=share_rows(tot), all=tot, n_all=len(tot), whole=whole, top=max([v for _n, v in tot] + [1]), subs=subs,
                       f=eng.font(k, 13), fb=eng.font(k, 13, True), fm=eng.font(k, 12, role="mono"),
                       val=lambda v: (eng.fmt_size(v) if o.kind != "website" else sys.modules["mw_qt_tabs_lists_paint"].visits(v)),
                       cols=[t["accent"], t["text"], t["muted"], eng.C(t["muted"], .6), eng.C(t["muted"], .4), eng.C(t["muted"], .3)])
            if not o.win.is_live():                  # stopped: nothing is lit, every bar is the quiet grey of the last reading
                ctx["cols"] = [eng.C(t["muted"], a) for a in (.9, .75, .6, .5, .4, .3)]
            title = eng.T_("How often each site was contacted" if o.kind == "website" and ctx_beg(o) else share_title(o.kind))
            if k == "Sleek":                        # accent and text are one ink here: a ramp, one step per part (dvz-A-R4-01)
                ctx["cols"] = [eng.C(t["text"], a) for a in (1, .72, .56, .43, .32, .23)]
            if whole <= 0:
                eng.text(p, 8, 8, title, ctx["fb"], t["text"], raw=True)
                eng.text(p, 8, 32, eng.T_("No data has moved yet."), ctx["f"], t["muted"], raw=True)
                return
            FORMS.get(k, form_sleek)(ctx, title)
        finally:
            p.end()


def _fold(c, room):
    """The parts the form can NAME: at most `room`, the tail summed in "Other (n)", so the bar and its key close at 100%.
    False when not even two can be named: then nothing is drawn, never a bar with unnamed parts."""
    room = min(6, room)
    if room < min(2, len(c["all"])):
        return False
    rows = share_rows(c["all"], room)
    if room < min(6, len(c["all"])) and len(rows) < len(c["all"]) and rows[-1][1] * 2 > c["whole"]:
        return False             # "Other" over half says nothing: five parts are named first, or there is no chart (brutal-R3-03)
    c["tot"] = rows
    return True


def pct(v, whole):
    return paint_mod().pct(v, whole)


def _head(c, title, y=8, upper=False, mono=False, left=8):
    e, p, t = c["e"], c["p"], c["t"]
    f = c["fm"] if mono else c["fb"]
    e.text(p, left, y, title.upper() if upper else title, f, t["text"] if not mono else t["muted"], raw=True)
    e.text(p, c["x0"] + c["w"], y, c["val"](c["whole"]), c["fm"] if mono else c["f"], t["muted"], "r", raw=True)


def _segments(c, y, h, radius=0, gap=2, fill=None, outline=False, x0=None, w=None):
    e, p = c["e"], c["p"]; x = c["x0"] if x0 is None else x0; w = c["w"] if w is None else w
    for i, (n, v) in enumerate(c["tot"]):
        ww = w * v / c["whole"]
        if ww < 1:
            continue
        col = c["cols"][i]
        if outline:
            e.box(p, QtCore.QRectF(x, y, max(2, ww - gap), h), e.C(col, .25), col, 1, radius=radius)
        else:
            e.box(p, QtCore.QRectF(x, y, max(2, ww - gap), h), col, radius=radius)
        x += ww


def _value_room(c):
    """What the value and share at a row's right end take ("contacted 24 times   22%"), and at least 130."""
    fm = QtGui.QFontMetricsF(c["f"])
    return max([130] + [fm.horizontalAdvance("%s   %s" % (c["val"](v), pct(v, c["whole"]))) + 16 for _n, v in c["tot"]])


def form_sleek(c, title):
    """A card: a rounded pill split by share, one chip per row under it."""
    e, p, t = c["e"], c["p"], c["t"]
    fm = QtGui.QFontMetricsF(c["f"])

    def chip_step(n, v):                 # a long name must not run under the next dot
        return max(190, 16 + fm.horizontalAdvance("%s  %s" % (e.fit(n, c["f"], 150), pct(v, c["whole"]))) + 24)
    if c["H"] >= 170:
        room = int((c["H"] - 84 - 7) // 28)
    else:
        room = 0
        for k_ in range(min(4, len(c["all"])), 1, -1) if c["H"] >= 112 else ():
            if 20 + sum(chip_step(*nv) for nv in share_rows(c["all"], k_)) - 24 <= c["W"] - 10:
                room = k_
                break
    if not _fold(c, room):
        return
    tall = c["H"] - 8
    if c["H"] >= 170:                  # the card closes on its rows, never an empty box under them (uns-A-R3-04)
        tall = min(tall, 84 + _row_cap(c, 28, 40) * len(c["tot"]) + 16)
    e.box(p, QtCore.QRectF(0, 4, c["W"], tall), t["raised"] if "raised" in t else t["surf"], t["border"], 1, radius=12)
    _head(c, title, 16, left=20); c["x0"] = 20; c["w"] = c["W"] - 40
    _segments(c, 46, 18, radius=9, gap=3)
    if c["H"] >= 170:          # a tall card is a ranked legend: dot, name, value and share; the bar above draws them once (uns-A-R5-04)
        longest = max([QtGui.QFontMetricsF(c["fb"]).horizontalAdvance(n) for n, _v in c["tot"]] + [0])
        y = 84; bx = 20 + min(longest + 56, c["w"] * .5)
        n_ = max(1, len(c["tot"]))
        pitch = max(28, min(_row_cap(c, 28, 40), (c["H"] - 84 - 12) / n_))
        for i, (n, v) in enumerate(c["tot"]):
            if y + pitch > c["H"] - 8 + 1:
                break
            my = y + pitch / 2
            e.box(p, QtCore.QRectF(20, my - 5, 10, 10), c["cols"][i], radius=5)
            e.text(p, 38, my - 9, e.fit(n, c["fb"], bx - 52), c["fb"], t["text"], raw=True)
            e.text(p, min(c["x0"] + c["w"], bx + _value_room(c)), my - 9, "%s   %s" % (c["val"](v), pct(v, c["whole"])), c["f"], t["muted"], "r", raw=True)
            y += pitch
    elif c["H"] >= 112:
        x = 20
        for i, (n, v) in enumerate(c["tot"]):
            s = "%s  %s" % (e.fit(n, c["f"], 150), pct(v, c["whole"]))
            step = chip_step(n, v)
            e.box(p, QtCore.QRectF(x, 84, 10, 10), c["cols"][i], radius=5)
            e.text(p, x + 16, 79, s, c["f"], t["muted"], raw=True)
            x += step


def form_signal(c, title):
    """Typographic: the biggest share as a large numeral, hairline segments, a key that wraps under them."""
    e, p, t = c["e"], c["p"], c["t"]
    fm = QtGui.QFontMetricsF(c["f"])

    def key(rows):                       # each entry: its swatch, then its words; a narrow page wraps, never clips one
        out, x, y = [], 8, 78
        for i, (n, v) in enumerate(rows):
            s = "%s  %s" % (e.fit(n, c["f"], min(360, c["W"] - 90)), pct(v, c["whole"]))     # a key entry is read whole (dvz-A-R3-06)
            wd = 18 + fm.horizontalAdvance(s)
            if x > 8 and x + wd > c["W"] - 8:
                x, y = 8, y + 22
            out.append((x, y, i, s))
            x += wd + 32
        return out
    room = 0
    for k_ in range(min(6, len(c["all"])), 1, -1) if c["H"] >= 112 else ():
        if key(share_rows(c["all"], k_))[-1][1] + 20 <= c["H"]:
            room = k_
            break
    if not _fold(c, room):
        return
    n0, v0 = c["tot"][0]
    big = e.num_font(c["k"], 40, True)
    e.text(p, 8, 4, pct(v0, c["whole"]), big, t["accent"], raw=True)
    tx = max(100, 8 + QtGui.QFontMetricsF(big).horizontalAdvance(pct(v0, c["whole"])) + 12)     # the words start clear of the numeral
    e.text(p, tx, 12, e.fit(n0, c["fb"], c["W"] - tx - 260), c["fb"], t["text"], raw=True)
    e.text(p, tx, 34, title, c["f"], t["muted"], raw=True)
    e.text(p, c["x0"] + c["w"], 12, c["val"](c["whole"]), c["f"], t["muted"], "r", raw=True)
    _segments(c, 60, 8, gap=2)
    for x, y, i, s in key(c["tot"]):
        e.box(p, QtCore.QRectF(x, y + 4, 10, 10), c["cols"][i])
        e.text(p, x + 18, y, s, c["f"], t["muted"], raw=True)


def form_atlas(c, title):
    """A survey plate: a ruled scale 0-100 with hatched, outlined plots between ticks."""
    e, p, t = c["e"], c["p"], c["t"]
    y = 38
    keyed = c["H"] >= y + 80                   # room for the key under the scale: number each plot there, else name it inside
    if keyed:
        fm = QtGui.QFontMetricsF(c["f"])
        for k_ in range(min(6, len(c["all"])), 0, -1):
            kx, ky = 0, y + 60
            for i, (n, v) in enumerate(share_rows(c["all"], k_)):
                wd = fm.horizontalAdvance("%d  %s %s" % (i + 1, n, pct(v, c["whole"])))
                if kx + wd > c["w"] and kx > 0:
                    kx, ky = 0, ky + 18
                kx += wd + 24
            if ky + 16 <= c["H"]:
                break
        if not _fold(c, k_):
            return
    else:
        return
    _head(c, title.upper(), 8, mono=False)
    e.hline(p, c["x0"], c["x0"] + c["w"], y + 34, t["text"], 1)
    for i in range(0, 101, 10):
        x = c["x0"] + c["w"] * i / 100
        e.vline(p, x, y + (28 if i % 50 else 24), y + 34, t["text"], 1)
        if i % 25 == 0 and c["H"] >= 90:
            e.text(p, x, y + 38, "%d%%" % i, c["f"], t["muted"], "c" if 0 < i < 100 else ("l" if i == 0 else "r"), raw=True)
    x = c["x0"]; key = []
    for i, (n, v) in enumerate(c["tot"]):
        ww = c["w"] * v / c["whole"]
        if ww < 1:
            continue
        r = QtCore.QRectF(x, y, max(2, ww - 3), 22)
        e.box(p, r, None, t["text"], 1)
        p.save(); p.setClipRect(r); p.setPen(QtGui.QPen(QtGui.QColor(t["muted"]), 1))
        for hx in range(int(r.left()) - 24, int(r.right()), 6 + 3 * i):
            p.drawLine(hx, int(r.bottom()), hx + 22, int(r.top()))
        p.restore()
        said = "%s %s" % (n, pct(v, c["whole"]))
        fm = QtGui.QFontMetricsF(c["f"])
        num = "\u2013" if i == len(c["tot"]) - 1 and len(c["all"]) > len(c["tot"]) else "%d" % (i + 1)   # "Other" is no
        if keyed:                                                        # tile: a number would name one (fed-A-R6-03)
            key.append("%s  %s" % (num, said))
        mark = num if keyed else said
        mw_ = max(16, fm.horizontalAdvance(mark) + 8)
        if ww > mw_:
            e.box(p, QtCore.QRectF(x + 3, y + 3, mw_, 16), t["bg"] if "bg" in t else t["surf"])
            e.text(p, x + 3 + mw_ / 2, y + 3, mark, c["f"], t["text"], "c", raw=True)
        x += ww
    fm = QtGui.QFontMetricsF(c["f"]); kx, ky = c["x0"], y + 60
    for said in key:                           # the key: every number on the bar names its device
        wd = fm.horizontalAdvance(said)
        if kx + wd > c["x0"] + c["w"] and kx > c["x0"]:
            kx, ky = c["x0"], ky + 18
        if ky + 16 > c["H"]:
            break
        e.text(p, kx, ky, said, c["f"], t["text"], raw=True)
        kx += wd + 24


def form_scope(c, title):
    """A graticule: one 100% bar on a 0-100 scale, each row a labelled segment (scale ticks every quarter)."""
    e, p, t = c["e"], c["p"], c["t"]
    fm_ = QtGui.QFontMetricsF(c["fm"])
    host_fit = sys.modules["mw_qt_tabs_lists_paint"].host_fit
    w = c["w"]
    bh = 34 if c["H"] >= 110 else 22
    ay = 34 + bh + 4

    def narrow(nm, v):
        return not (w * v / c["whole"] > 60 and fm_.horizontalAdvance("%s  %s" % (pct(v, c["whole"]), nm)) <= w * v / c["whole"] - 14)

    def key(rows):                       # a key only for the segments too narrow to name themselves
        out, kx, ky = [], 8, ay + 32
        for i, (nm, v) in enumerate(rows):
            if not narrow(nm, v):
                continue
            room_ = w - 100          # the key wraps: a name is cut only when one entry is wider than the card (usr-adv-R5-01)
            s = "%d  %s  %s" % (i + 1, pct(v, c["whole"]), e.fit(host_fit(nm, c["fm"], room_), c["fm"], room_))
            sw_ = fm_.horizontalAdvance(s) + 38
            if kx > 8 and kx + sw_ > 8 + w:
                kx, ky = 8, ky + 20
            out.append((kx, ky, i, s))
            kx += sw_
        return out
    for room in range(min(6, len(c["all"])), 1, -1):
        rows = share_rows(c["all"], room)
        k_ = key(rows)
        if not any(narrow(*nv) for nv in rows) or (c["H"] >= 130 and k_[-1][1] + 16 <= c["H"]):
            break
    else:
        room = 0
    if not _fold(c, room):
        return
    e.text(p, 8, 6, title.upper(), c["fm"], t["muted"], raw=True)
    e.text(p, c["x0"] + c["w"], 6, c["val"](c["whole"]), c["fm"], t["text"], "r", raw=True)
    x0 = 8
    y = 34
    shade = (.7, .5, .36, .24, .15, .08)
    e.box(p, QtCore.QRectF(x0, y, w, bh), t["surf"], t["border"], 1)
    x = x0
    for i, (nm, v) in enumerate(c["tot"]):
        ww = w * v / c["whole"]
        if ww < 1:
            continue
        e.box(p, QtCore.QRectF(x + 1, y + 1, max(1, ww - 2), bh - 2), e.C(t["accent"], shade[i] * .8), t["accent"], 1)
        lab = "%s  %s" % (pct(v, c["whole"]), nm)
        if not narrow(nm, v):
            e.text(p, x + 8, y + bh / 2 - 8, lab, c["fm"], t["text"], raw=True)
        elif ww > fm_.horizontalAdvance(str(i + 1)) + 8:     # its number, as the key below lists it
            e.text(p, x + ww / 2, y + bh / 2 - 8, str(i + 1), c["fm"], t["text"], "c", raw=True)
        x += ww
    for i in range(5):                                   # the scale: 0 to 100 per cent of all the visits
        tx = x0 + w * i / 4
        e.vline(p, tx, ay, ay + 5, t["muted"], 1)
        e.text(p, min(max(tx, x0 + 14), x0 + w - 14), ay + 7, "%d%%" % (i * 25), c["fm"], t["muted"], "c", raw=True)
    for kx, ky, i, s in key(c["tot"]):
        e.box(p, QtCore.QRectF(kx, ky + 4, 10, 10), e.C(t["accent"], shade[i] * .8), t["accent"], 1)
        e.text(p, kx + 16, ky, s, c["fm"], t["muted"], raw=True)


def form_fiber(c, title):
    """A light path: a glowing rounded line whose joints are the shares, and under it a key that flows like text: every
    entry whole, never held to the width of its own slice (usr-adv-R4-02)."""
    e, p, t = c["e"], c["p"], c["t"]
    fm = QtGui.QFontMetricsF(c["f"])

    def key(rows):
        out, kx, ky = [], 0, 68
        for i, (nm, v) in enumerate(rows):
            s = pct(v, c["whole"]) + "  " + e.fit(nm, c["f"], c["w"] - 60)
            sw_ = fm.horizontalAdvance(s) + 36
            if kx and kx + sw_ > c["w"]:
                kx, ky = 0, ky + 20
            out.append((c["x0"] + kx, ky, i, s))
            kx += sw_
        return out
    room = 0
    for k_ in range(min(6, len(c["all"])), 1, -1) if c["H"] >= 100 else ():
        if key(share_rows(c["all"], k_))[-1][1] + 18 <= c["H"]:
            room = k_
            break
    if not _fold(c, room):
        return
    _head(c, title, 8)
    y = 52; x = c["x0"]
    for i, (nm, v) in enumerate(c["tot"]):
        ww = c["w"] * v / c["whole"]
        if ww < 1:
            continue
        col = c["cols"][i]
        e.box(p, QtCore.QRectF(x, y - 7, ww - 6, 14), e.C(col, .18), radius=7)
        e.box(p, QtCore.QRectF(x, y - 2, ww - 6, 4), col, radius=2)
        e.box(p, QtCore.QRectF(x + ww - 12, y - 5, 10, 10), col, radius=5)
        x += ww
    for kx, ky, i, s_ in key(c["tot"]):
        e.box(p, QtCore.QRectF(kx, ky + 4, 9, 9), c["cols"][i], radius=4.5)
        e.text(p, kx + 15, ky, s_, c["f"], t["muted"], raw=True)


def _row_cap(c, per_min, per_max):
    """A share row is no taller than a row of the list above it (44 where it has a note under the name): spare height stays
    empty, never spread between the rows (hal-C-R3-04, fed-C-R3-02)."""
    note = 46 if any(c["subs"].values()) else 0
    return max(per_min, min(per_max, max(c["cell"], note)))


def _pitch(c, top, per_min, per_max, foot=8):
    """How many rows fit under `top` and how tall each is: a short list's band grows its rows to fill the page."""
    n = len(c["tot"]); room = c["H"] - top - foot
    per_max = _row_cap(c, per_min, per_max)
    fit = max(1, min(n, int(room // per_min)))
    return fit, max(per_min, min(per_max, room / fit))


def form_blueprint(c, title):
    """Dimension lines: one per row, witness lines and arrowheads, its share written in a gap of the line, the row's note under it."""
    e, p, t = c["e"], c["p"], c["t"]; ink = t["text"]
    if not _fold(c, int((c["H"] - 34 - 8) // 40)):
        return
    _head(c, title, 6)
    fit, pitch = _pitch(c, 34, 40, 68)
    fb_, f_ = QtGui.QFontMetricsF(c["fb"]), QtGui.QFontMetricsF(c["f"])          # as wide as its captions (usr-adv-R3-05)
    want = max([max(fb_.horizontalAdvance("9  " + nm) + 24, f_.horizontalAdvance(c["subs"].get(nm, "")) + 4) for nm, _v in c["tot"]])
    lw = min(want, max(230, c["w"] * .34)); lw = max(lw, min(230, c["w"] * .26)); x0 = 8 + lw + 14; x1 = 8 + c["w"] - 90
    for i, (nm, v) in enumerate(c["tot"][:fit]):
        y = 34 + pitch * i + pitch * .42
        beg_ = sys.modules["mw_qt_tabs_lists_paint"].BEG          # Beginner: the name alone, no drawing-sheet letter
        plain = beg_ or nm.startswith(e.T_("Other (%d)").split("%")[0])
        e.text(p, 8, y - 9, e.fit(nm, c["fb"], lw - 20) if plain else "%d  %s" % (i + 1, e.fit(nm, c["fb"], lw - 20)), c["fb"], ink, raw=True)
        sub = c["subs"].get(nm, "")
        if sub and pitch >= 46:
            e.text(p, 8, y + 9, e.fit(sub, c["f"], lw), c["f"], t["muted"], raw=True)
        xe = x0 + max(40, (x1 - x0) * v / c["whole"])
        e.vline(p, x0, y - 12, y + 12, ink, 1); e.vline(p, xe, y - 12, y + 12, ink, 1)
        e.hline(p, x0, xe, y, ink, 1)
        for sx, dx in ((x0, 1), (xe, -1)):                              # arrowheads
            e.hline(p, sx, sx + dx * 8, y, ink, 1)
            p.setPen(Qt.NoPen); p.setBrush(QtGui.QColor(ink))
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(sx, y), QtCore.QPointF(sx + dx * 9, y - 3.5), QtCore.QPointF(sx + dx * 9, y + 3.5)])); p.setBrush(Qt.NoBrush)
        mid = (x0 + xe) / 2
        if xe - x0 < 76:                                   # too short to write in: the figure goes past the end tick
            mid = xe + 30
        e.box(p, QtCore.QRectF(mid - 24, y - 10, 48, 20), t["bg"] if "bg" in t else t["surf"], None)
        e.text(p, mid, y - 8, pct(v, c["whole"]), c["f"], ink, "c", raw=True)
        e.text(p, c["x0"] + c["w"], y - 8, c["val"](v), c["fm"], t["muted"], "r", raw=True)


def form_studio(c, title):
    """A meter bridge: one LED channel strip per row, lit to its percentage of the whole; names and the value in the strip."""
    e, p, t = c["e"], c["p"], c["t"]
    if not _fold(c, int((c["H"] - 36 - 8) // 34)):
        return
    _head(c, title, 6)
    fit, pitch = _pitch(c, 36, 34, 58)
    lw = min(340, c["w"] * .3); x0 = 8 + lw + 10; x1 = 8 + c["w"] - 110
    cell = 14; gap = 3; n = max(8, int((x1 - x0) // (cell + gap)))
    for i, (nm, v) in enumerate(c["tot"][:fit]):
        y = 36 + pitch * i
        e.box(p, QtCore.QRectF(4, y + 2, c["W"] - 8, pitch - 6), t["raised"] if "raised" in t else t["surf"], t["border"], 1, radius=3)
        cy = y + 2 + (pitch - 6) / 2                # the middle of the strip: name, bar and value all hang from it
        two = pitch >= 44
        sub = c["subs"].get(nm, "")
        e.text(p, 16, cy - (17 if two and sub else 8), e.fit(nm, c["fb"], lw - 20), c["fb"], t["text"], raw=True)
        if sub and QtGui.QFontMetricsF(c["f"]).horizontalAdvance(sub) > lw - 20 and " \u00b7 " in sub:
            sub = sub.split(" \u00b7 ")[0]          # the kind alone, whole, rather than kind and address cut mid-word
        if sub and two:
            e.text(p, 16, cy + 1, e.fit(sub, c["f"], lw - 20), c["f"], t["muted"], raw=True)
        lit = n * v / c["whole"]                     # lit to its share of the WHOLE, like the % beside it (full strip = 100%)
        paint_mod().segs(p, x0, cy - 13, n * (cell + gap) - gap, 26, n, lit, c["cols"][0], e.C(t["muted"], .22), gap, 2)
        if two:                                      # a tall strip stacks value over share; a short one keeps both on the bar's line
            e.text(p, c["x0"] + c["w"] - 10, cy - 17, c["val"](v), c["fb"], t["text"], "r", raw=True)
            e.text(p, c["x0"] + c["w"] - 10, cy + 1, pct(v, c["whole"]), c["f"], t["muted"], "r", raw=True)
        else:
            e.text(p, c["x0"] + c["w"] - 10, cy - 8, "%s  %s" % (c["val"](v), pct(v, c["whole"])), c["fb"], t["text"], "r", raw=True)


def form_swiss(c, title):
    """Type only: a heavy rule, then the shares as large figures in a grid, names beneath."""
    e, p, t = c["e"], c["p"], c["t"]
    if not _fold(c, (6 if c["w"] >= 900 else 4) if c["H"] >= 100 else 0):     # five named where there is width:
        return                                                          # "Other" is never the big one (uns-A-R6-08)
    e.hline(p, 8, 8 + c["w"], 6, t["text"], 4)
    e.text(p, 8, 14, title, c["fb"], t["text"], raw=True)
    e.text(p, c["x0"] + c["w"], 14, c["val"](c["whole"]), c["f"], t["muted"], "r", raw=True)
    # one 100 % bar in ink steps, then a column per part that carries its own step: the figure is read off the length
    inks = [e.C(t["text"], a) for a in (1, .72, .52, .36, .24, .12)]
    x = 8
    for i, (nm, v) in enumerate(c["tot"]):
        ww = c["w"] * v / c["whole"]
        e.box(p, QtCore.QRectF(x, 36, max(0, ww - 2), 16), inks[i])
        x += ww
    cw = c["w"] / max(4, len(c["tot"]))
    for i, (nm, v) in enumerate(c["tot"]):
        x = 8 + cw * i
        e.box(p, QtCore.QRectF(x, 66, 12, 12), inks[i])
        e.text(p, x + 18, 62, pct(v, c["whole"]), e.num_font(c["k"], 16, True), t["text"], raw=True)   # red is for alerts only
        if c["H"] >= 100:
            e.text(p, x + 18, 84, e.fit(nm, c["f"], cw - 34), c["f"], t["muted"], raw=True)


def form_root(c, title):
    """A shell table: `% [meter] name` lines, a dim `used by` line under each, as many as fit."""
    e, p, t = c["e"], c["p"], c["t"]
    beg = sys.modules["mw_qt_tabs_lists_paint"].BEG              # Beginner: sentences, no shell comment marks
    if not _fold(c, int((c["H"] - 26 - 8) // 20)):
        return
    e.text(p, 8, 4, title if beg else "# " + title.lower(), c["fm"], t["muted"], raw=True)
    fm = c["fm"]; fit, pitch = _pitch(c, 26, 20, 70)
    for i, (nm, v) in enumerate(c["tot"][:fit]):
        y = 26 + pitch * i
        k = int(round(24 * v / c["whole"]))
        if beg:                                  # Beginner: a drawn bar, not "[====....]" characters
            cw = QtGui.QFontMetricsF(fm).horizontalAdvance("M"); bh = QtGui.QFontMetricsF(fm).height()
            e.text(p, 8, y, pct(v, c["whole"]), fm, t["text"] if i == 0 else t["muted"], raw=True)
            bx, bw = 8 + cw * 5, cw * 24
            e.box(p, QtCore.QRectF(bx, y + 3, bw, bh - 6), e.C(t["muted"], .25))
            if k:
                e.box(p, QtCore.QRectF(bx, y + 3, bw * k / 24, bh - 6), t["muted"])
            e.text(p, bx + bw + cw * 2, y, e.fit(nm, fm, max(60, c["w"] - 330)), fm, t["text"] if i == 0 else t["muted"], raw=True)
        else:
            s = "%s [%s%s] %s" % (pct(v, c["whole"]).rjust(4), "=" * k, "." * (24 - k), e.fit(nm, fm, max(60, c["w"] - 330)))
            e.text(p, 8, y, s, fm, t["text"] if i == 0 else t["muted"], raw=True)
        e.text(p, c["x0"] + c["w"], y, c["val"](v), fm, t["muted"], "r", raw=True)
        sub = c["subs"].get(nm, "")
        if sub and pitch >= 38:
            e.text(p, 8 + QtGui.QFontMetricsF(fm).horizontalAdvance("M") * 5, y + 18, ("" if beg else "`- ") + e.fit(sub, fm, c["w"] - 150), fm, e.C(t["muted"], .8), raw=True)


def form_phosphor(c, title):
    """A terminal bar chart: each row a two-line block bar drawn in character cells, lettered, with its share and a note."""
    e, p, t = c["e"], c["p"], c["t"]; fm = c["fm"]
    beg = sys.modules["mw_qt_tabs_lists_paint"].BEG
    if not _fold(c, int((c["H"] - 32 - 8) // 30)):
        return
    e.text(p, 8, 6, title.upper() if beg else "> " + title.upper(), fm, t["accent"], raw=True)
    cw = max(1, QtGui.QFontMetricsF(fm).horizontalAdvance("M"))
    fit, pitch = _pitch(c, 32, 30, 84)
    bx = 8 + cw * 4; bw = max(cw * 10, min(c["w"] * .5, cw * 56)); ncell = int(bw // (cw + 1))
    for i, (nm, v) in enumerate(c["tot"][:fit]):
        y = 32 + pitch * i
        e.text(p, 8, y + 2, ("%s" if beg else "%s>") % "ABCDEF"[i], fm, t["text"], raw=True)
        lit = max(1, int(round(ncell * v / c["whole"]))) if v else 0
        bh = max(12, min(22, pitch * .45))
        for k in range(ncell):
            col = t["text"] if k < lit else e.C(t["muted"], .25)
            e.box(p, QtCore.QRectF(bx + k * (cw + 1), y, cw - 1, bh), col)
        tx = bx + ncell * (cw + 1) + cw
        e.text(p, tx, y + 2, "%s  %s" % (pct(v, c["whole"]).rjust(4), e.fit(nm, fm, c["W"] - tx - 130)), fm, t["text"], raw=True)
        if c["kind"] != "website":                     # the directory above already counts the visits
            e.text(p, c["x0"] + c["w"], y + 2, c["val"](v), fm, t["muted"], "r", raw=True)
        sub = c["subs"].get(nm, "")
        if sub and pitch >= 46:
            e.text(p, tx, y + 20, e.fit(sub, fm, c["W"] - tx - 20), fm, t["muted"], raw=True)


def form_classic(c, title):
    """Legacy (Classic on Qt): the 5.x page's plain rows: name, a thin square
    bar in the one accent, value and share. No pills, no card, no second colour."""
    e, p, t = c["e"], c["p"], c["t"]
    if c["kind"] == "device":           # M-074: the Dashboard's bar is relative to the busiest; this one is a share of the total
        title = e.T_("How the data is shared (download + upload)")
    if not _fold(c, int((c["H"] - 32) // 24)):
        return
    _head(c, title, 6)
    longest = max([QtGui.QFontMetricsF(c["f"]).horizontalAdvance(n) for n, _v in c["tot"]] + [0])
    y = 32; bx = 8 + min(longest + 20, c["w"] * .35); bw = max(40, c["w"] - (bx - 8) - _value_room(c))
    for n, v in c["tot"]:
        e.text(p, 8, y, e.fit(n, c["f"], bx - 16), c["f"], t["text"], raw=True)
        e.box(p, QtCore.QRectF(bx, y + 5, bw, 8), t["border"])
        e.box(p, QtCore.QRectF(bx, y + 5, max(2, bw * v / c["whole"]), 8), c["cols"][0])
        e.text(p, c["x0"] + c["w"], y, "%s   %s" % (c["val"](v), pct(v, c["whole"])), c["f"], t["muted"], "r", raw=True)
        y += 24


FORMS = dict(Sleek=form_sleek, Signal=form_signal, Atlas=form_atlas, Scope=form_scope, Fiber=form_fiber, Blueprint=form_blueprint,
             Studio=form_studio, Swiss=form_swiss, Root=form_root, Phosphor=form_phosphor)
FORMS[""] = form_classic           # Legacy: the style key is empty


class CellDelegate(QtWidgets.QStyledItemDelegate):
    """One item painted by the style's composition for this view's kind (rows or tiles)."""
    def __init__(self, owner):
        super().__init__(owner.list)
        self.owner = owner
        self._tk = None

    def sizeHint(self, _opt, _idx):
        return self.owner.cell

    def paint(self, p, opt, idx):
        o = self.owner; spec = spec_of(o.kind); eng, k, dark = look()
        sys.modules["mw_qt_tabs_lists_paint"].BEG = bool(getattr(o.win, "beginner_mode", False))
        if spec is None or eng is None:
            return super().paint(p, opt, idx)
        if self._tk != (k, dark):
            self._tk = (k, dark); self._t = eng.palette(k, dark)
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        r = QtCore.QRectF(opt.rect)
        p.save(); p.setClipRect(r)
        p.setRenderHint(QtGui.QPainter.Antialiasing); p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        try:
            t_ = paint_mod().sel_ink(self._t) if sel else self._t
            spec.paint(p, r, idx.data(ROW), idx.data(RANK), max(idx.data(VMAX) or 1, 1), sel, t_, dark, k)
        except Exception:                            # noqa: BLE001
            qa.mw.LOG.exception("list paint %s %s", k, o.kind)
        finally:
            p.restore()
        if opt.state & QtWidgets.QStyle.State_HasFocus:
            p.save(); p.setPen(QtGui.QPen(QtGui.QColor(self._t["focus"]), 2, Qt.DotLine))
            p.drawRect(opt.rect.adjusted(2, 2, -3, -3)); p.restore()


class Band(QtWidgets.QWidget):
    """The header above or the footer below a list, painted by the style's composition."""
    def __init__(self, owner, which):
        super().__init__()
        self.owner, self.which = owner, which
        self.setFixedHeight(0)

    def paintEvent(self, _ev):
        o = self.owner; spec = spec_of(o.kind); eng, k, dark = look()
        part = getattr(spec, self.which, None) if spec else None
        if not part or eng is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing); p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        try:
            w, bar = self.width(), o.list.verticalScrollBar()
            if self.which == "head" and bar.isVisible():
                w -= bar.width()                    # the rows end at the scroll bar: so do the column heads (usr-adv-14)
            part[1](p, w, self.height(), o.ctx(eng.palette(k, dark), k))
        except Exception:                            # noqa: BLE001
            qa.mw.LOG.exception("list band %s", k)
        finally:
            p.end()

    def fit(self):
        spec = spec_of(self.owner.kind)
        part = getattr(spec, self.which, None) if spec else None
        self.setFixedHeight(part[0] if part else 0)
        self.setVisible(bool(part) and self.owner.has_rows)
        self.update()


class SheetFrame(QtWidgets.QWidget):
    """Blueprint's drawing border over the whole page: a double rule with zone letters and numbers, so the title block
    sits in the corner of a SHEET and the space between is paper, not a leftover."""
    def __init__(self, owner):
        super().__init__(owner)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.hide()

    def paintEvent(self, _ev):
        eng, k, dark = look()
        if eng is None or k != "Blueprint":
            return
        t = eng.palette(k, dark); W, H = self.width(), self.height()
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        try:
            ink = t["text"]
            eng.box(p, QtCore.QRectF(3, 3, W - 6, H - 6), None, ink, 1.6)
            eng.box(p, QtCore.QRectF(19, 19, W - 38, H - 38), None, ink, .6)
            beg = bool(getattr(self.window(), "beginner_mode", False))        # the zone ruler is for an engineer: Advanced only
            nz = max(3, min(8, W // 180))
            for i in range(1, 0 if beg else nz):                                   # zone ticks between the two rules
                x = 19 + (W - 38) * i / nz
                eng.vline(p, x, 3, 19, ink, .8); eng.vline(p, x, H - 19, H - 3, ink, .8)
            for i in range(0 if beg else nz):
                x = 19 + (W - 38) * (i + .5) / nz
                eng.text(p, x, 3, str(i + 1), eng.font(k, 12, role="mono"), t["muted"], "c", raw=True)
            nr = max(2, min(5, H // 160))
            for i in range(1, 0 if beg else nr):
                y = 19 + (H - 38) * i / nr
                eng.hline(p, 3, 19, y, ink, .8); eng.hline(p, W - 19, W - 3, y, ink, .8)
        finally:
            p.end()


def offer_start(empty, win, idle):
    """Before anything is watched the empty page offers Start watching first and the demo beside it, as the Dashboard does."""
    demo = getattr(empty, "demo2", None)
    if demo is None:
        if not idle:
            return
        lay, btn = empty.layout(), empty.button
        at = lay.indexOf(btn); lay.removeWidget(btn)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(8); row.addStretch(1); row.addWidget(btn)
        demo = empty.demo2 = QtWidgets.QPushButton()
        demo.clicked.connect(win.toggle_demo)
        row.addWidget(demo); row.addStretch(1); lay.insertLayout(at, row)
    demo.setText(T("Try Demo Mode")); demo.setVisible(idle)
    if idle:
        empty.set(action=(T("Start watching"), win.start_capture))


class RowsView(QtTab):
    """A list page: toolbar, rows composed in the style's own form (rows, tiles, strips), Inspector on Enter.
    A view gives toolbar(fl), rows(), headline(rows), empty_text(), menu(m, key) and kind/list_name."""
    page_head = True      # the shell's per-style page head shows the headline (win.set_head)
    kind, list_name = "device", "Devices on your network"
    noun = ("device", "devices")
    empty_title = "No devices yet"

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = self.bar = bars().StyleBar(self)
        fl = bar
        self.adv = []                       # controls that Beginner does not show
        self.cell = QtCore.QSize(200, 40)
        self._vmax = 1
        self.has_rows = False
        self.rows_now = []
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150, timeout=self.rebuild)
        self.toolbar(fl)
        self.count = QtWidgets.QLabel(""); self.count.setObjectName("muted")     # the page head says the count: not twice
        self.count.hide()
        lay.addWidget(bar)
        self.cols = Band(self, "head")
        lay.addWidget(self.cols)
        self.items = QtGui.QStandardItemModel(self)
        self.list = CellList(self)
        self.list.setObjectName(self.name + "List")
        self.list.setModel(self.items)
        self.list.setItemDelegate(CellDelegate(self))
        self.list.setUniformItemSizes(True)
        self.list.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.list.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.list.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.list.setAccessibleName(T(self.list_name))
        self.list.doubleClicked.connect(lambda _i: self._open())
        self.list.activated.connect(lambda _i: self._open())
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.list, 1)
        self.list.verticalScrollBar().rangeChanged.connect(lambda *_a: self.cols.update())
        self.foot = Band(self, "foot")
        lay.addWidget(self.foot)
        self.totals = qa.note("", max_w=900); self.totals.setContentsMargins(16, 8, 16, 8)
        lay.addWidget(self.totals)
        lay.addStretch(0)                   # takes the height a capped rack leaves (sizes-17)
        self.frame = SheetFrame(self)
        self.empty = self.win.empty_state(self, "nodata", T(self.empty_title), "")
        self.empty.hide()
        lay.addWidget(self.empty, 1)
        self._sig = None
        self._lk = None
        self.list.selectionModel().selectionChanged.connect(lambda *_a: self._sel_changed())

    # ---- toolbar helpers (labels stay with their control: qa.field) ---------------------------------------
    def search(self, fl, hint, name):
        q = SearchBox(); q.setPlaceholderText(T(hint))
        q.setAccessibleName(T(name)); q.setClearButtonEnabled(True); q.setMinimumWidth(220)
        q.textChanged.connect(lambda _s: self._soon.start())
        fl.addWidget(q)
        return q

    def combo(self, fl, label, values, name, shown=None, adv=False):
        """A labelled choice; the core's own words are the values (its filters compare them)."""
        c = QtWidgets.QComboBox(); c.addItems([sys.modules["mw_qt_tabs_lists_paint"].open_word() if v == "Open" else T((shown or {}).get(v, v)) for v in values]); c.setAccessibleName(T(name))
        for i, v in enumerate(values):
            c.setItemData(i, v)
        qa.fit_combo(c)
        c.currentIndexChanged.connect(self.rebuild)
        box = qa.field(T(label), c)
        fl.addWidget(box)
        if adv:
            self.adv.append(box)
        return c

    def classic_menu(self, fl, labels):
        """The work that is still in the classic window: one "More" menu whose entries go there, never dead buttons."""
        b = QtWidgets.QPushButton(T("More")); b.setAccessibleName(T("More"))
        b.setToolTip(T(CLASSIC))
        m = QtWidgets.QMenu(b)
        for label in labels:
            m.addAction(T("%s: open the classic window") % T(label).rstrip("\u2026."), self.win.open_classic)
        b.setMenu(m); fl.addWidget(b); self.adv.append(b)
        self.more_menu_btn = b
        menu_arrow(b, T("More"))
        return b

    def tip(self, d):
        return "%s\n%s\n%s" % (d["name"], d["cls"], d["ip"])

    def sig(self, d):
        return (d["key"], d["name"], d["cls"], d["ip"], d["status"], d["up"] + d["down"], d.get("v"), d.get("_letter"), d.get("dur"))

    def refresh(self):
        self.bar.set_beginner(bool(getattr(self.win, "beginner_mode", False)))
        self.rebuild()

    # ---- the layout of the style ---------------------------------------------------------------------------
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if getattr(self, "frame", None):
            self.frame.setGeometry(self.rect()); self.frame.raise_()
        if ev.oldSize().width() != ev.size().width() or (ev.oldSize().height() < 440) != (ev.size().height() < 440) or ev.oldSize().height() != ev.size().height():
            self._sheet(look()[1])
        if ev.oldSize().height() != ev.size().height() and getattr(self, "has_rows", False):
            self._anchor(self.rows_now)          # now, not at the next tick: an old minimum painted the foot over the rows (sizes-R6-04)
        if look()[1] == "Blueprint" and getattr(self, "foot", None):     # a very short page: the list before the title block
            self.foot.setVisible(self.has_rows and self.height() >= 420 and not self.tight())

    def tight(self):
        """Blueprint's Devices in a window under 760 px: the drawing's chrome gives its room to the list (brutal-R6-02)."""
        return self.kind == "device" and look()[1] == "Blueprint" and 0 < self.window().height() < 760

    def _sheet(self, k):
        """Blueprint draws its page as a bordered sheet: inset the content, show the frame."""
        on = k == "Blueprint" and not 0 < self.height() < 440 and not self.tight()     # a short page: the rows take the frame's room
        self.layout().setContentsMargins(*((26, 24, 26, 24) if on else (0, 0, 0, 0)))
        self.frame.setVisible(on); self.frame.raise_(); self.frame.setGeometry(self.rect()); self.frame.update()

    def _fill_rows(self, spec, rows):
        """Tall cells in a list that scrolls: they grow until whole rows fill it, so the page never ends in a blank that
        reads as the end of the list (brutal-R2-04: 1 of 4 rows over 145 px of nothing). Never more than half again."""
        full = self.list.viewport().height() + self.list.viewportMargins().bottom()
        shown = int((full - 4) // spec.h)
        if rows <= shown or shown < 1:
            return spec.h
        return int(min(spec.h * 1.5, (full - 4) // shown))

    def fit_grid(self):
        spec = spec_of(self.kind)
        if spec is None:
            return
        vw = max(self.list.viewport().width(), 200) - 4          # a little slack: IconMode wraps a cell that fills the row exactly
        if spec.mode == "tiles":
            n0 = len(self.rows_now or [])
            low0 = {("Scope", "device"): 84, ("Studio", "device"): 110}.get((look()[1], self.kind), spec.h)
            bar = -(-n0 // max(1, int(vw // spec.w))) * low0 > self.list.viewport().height() + self.list.viewportMargins().bottom() - 4
            # Qt keeps a scrollbar's width free while one may come: where none can, it is off, and the grid sits evenly (imp-B-R6-02)
            self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if bar else Qt.ScrollBarAlwaysOff)
            if bar:
                vw -= 16                                 # room for it: a tile that would wrap because of it never does
            cols = max(1, int(vw // spec.w)); cw = int(vw // cols)
            th = spec.h
            n_ = len(self.rows_now or [])
            st_ = look()[1]
            if n_ and self.kind == "device" and st_ in ("Studio", "Scope"):
                # the rack fills the page: its strips (Studio) or dials (Scope, two rows up to eight) share width and height
                if st_ == "Studio":
                    cols = max(cols, int(vw // 112))     # a narrow window narrows the strips before it wraps one out of sight
                cols = min(cols, n_ if st_ == "Studio" else -(-n_ // 2) if n_ <= 8 else cols)
                cw = int(vw // cols)
                rows_ = -(-n_ // cols)
                low, high = (268, 520) if st_ == "Studio" else (164, 320)
                # the full height, without the strip the row snap may have taken: else the two chase each other for ever
                full = self.list.viewport().height() + self.list.viewportMargins().bottom()
                if st_ == "Studio":
                    low = min(low, max(110, int(full - 4)))     # a very short page: a shorter strip, never a cut one
                    self.cols.setVisible(self.height() >= 420)  # its line about the meters, only where there are meters
                if st_ == "Scope" and rows_ * low > full - 4:
                    low = 84            # a short page: the dials lie down beside their words, so every device still shows
                th = int(max(low, min(high, (full - 4) / min(rows_, max(1, int((full - 4) // low))))))     # rows that cannot all show share the height: no blank under them
                # room for every row at its tallest: the frame closes on them, no empty rack under them (sizes-17). Judged by
                # the page's height, not the list's, which this very cap decides
                room = self.height() - self.list.y() - (self.foot.height() if self.foot.isVisibleTo(self) else 0)
                if room > rows_ * high + 48:
                    th = high
                    self.list.setMaximumHeight(rows_ * high + self.list.viewportMargins().bottom() + 8)
                else:
                    self.list.setMaximumHeight(16777215)
            elif n_ and not (st_ == "Sleek" and self.kind == "website"):     # its cards are as tall as their words
                th = self._fill_rows(spec, -(-n_ // cols))                        # (hal-A-R3-04, uns-A-R3-06)
            elif st_ == "Sleek" and self.kind == "website" and n_:
                self.cols.setVisible(self.height() >= 420)      # a very short page: a whole card before the line over them
                full = self.list.viewport().height() + self.list.viewportMargins().bottom()
                k_ = int((full - 4) // spec.h)
                if -(-n_ // cols) > k_ >= 1 and full - k_ * spec.h >= 60:      # no blank under a list that scrolls: one more row of
                    t_ = int((full - 4) // (k_ + 1))                            # slightly lower cards, else these share the room
                    th = t_ if t_ >= 110 else int((full - 4) // k_)
                if self.window().height() < 640:       # sizes-R5-09: short cards, so two rows of sites show
                    th = int(max(72, min(spec.h, (full - 4) // 2)))
            size = QtCore.QSize(cw, th)
            self.list.setViewMode(QtWidgets.QListView.IconMode)
            self.list.setFlow(QtWidgets.QListView.LeftToRight)
            self.list.setWrapping(True)
            self.list.setResizeMode(QtWidgets.QListView.Adjust)
            self.list.setMovement(QtWidgets.QListView.Static)
            self.list.setSpacing(0)
            self.list.setGridSize(size)
        else:
            self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            rh = spec.h
            n = len(self.rows_now or [])
            if n and self.kind == "device" and look()[1] in ("Atlas", "Root", "Phosphor", "Sleek", "Fiber"):
                # a few devices: each row takes its share of the page (up to 2x) instead of leaving the page empty
                rh = int(max(spec.h, min(spec.h * 2, (max(self.height() - 230, 240) - 28) / n)))
                if rh == spec.h and spec.h >= 60:
                    rh = self._fill_rows(spec, n)          # it scrolls: whole rows only, as in the other looks
            elif n and spec.h >= 60:
                rh = self._fill_rows(spec, n)
            if self.window().height() < 640:       # sizes-R4-07: at the smallest window the data keeps four rows
                four = (self.list.viewport().height() + self.list.viewportMargins().bottom() - 4) // 4
                rh = min(rh, max(40, four), {("Blueprint", "device"): 43, ("Studio", "website"): 46}.get((look()[1], self.kind), 52))
            if look()[1] == "Studio" and self.kind == "website":
                self.cols.setVisible(self.window().height() >= 640)      # its line about the meters: a row instead
            size = QtCore.QSize(vw, rh)
            self.list.setViewMode(QtWidgets.QListView.ListMode)
            self.list.setFlow(QtWidgets.QListView.TopToBottom)
            self.list.setWrapping(False)
            self.list.setGridSize(QtCore.QSize())
            self.list.setSpacing(0)
        if size != self.cell:
            self.cell = size
            self.items.layoutChanged.emit()
            self.list.doItemsLayout()
        if not self.rows_now:
            self.cols.hide()      # no key to marks that are not there: "Full meter = 1 visit" over no websites (hal-B-R5-01)
        self.list.viewport().update()

    def ctx(self, t, k):
        load_style_engine()
        sys.modules["mw_qt_tabs_lists_paint"].BEG = bool(getattr(self.win, "beginner_mode", False))
        return dict(kind=self.kind, words=dict(self.words() or {}, title=self.list_title()), vmax=self._vmax, rows=self.rows_now,
                    t=t, st=k, title=T(self.list_title()), note=self.note_text(), folio=self.win.view_folio(self.name),
                    noun=self.noun[1], stale=self.win.stale_text(), live=self.win.is_live())

    def list_title(self):
        return "Devices"

    def note_text(self):
        return ""

    def _sel_changed(self):
        pass

    def rebuild(self):
        eng, k, dark = look()
        if (k, dark) != self._lk:
            self._lk = (k, dark); self._sig = None
            self._sheet(k)
            if getattr(self, "more_menu_btn", None):
                menu_arrow(self.more_menu_btn, T("More"))
        rows = self.rows()
        live = self.win.is_live()
        for d in rows:                     # figures from a stopped session are a last reading, never "active now"
            d["idle"] = (not live) and self.kind in ("device", "flow")
        self.rows_now = rows
        whole = sum(d.get("up", 0) + d.get("down", 0) for d in rows)
        longip = max((str(d.get("ip", "")) for d in rows), key=len, default="") if self.kind == "device" else ""
        md = max([d.get("down", 0) for d in rows] + [1]); mu = max([d.get("up", 0) for d in rows] + [1])
        grow = 0                                    # characters Root's name column lacks for a name and its state word
        if self.kind == "device":
            news = sys.modules["mw_qt_tabs_lists_paint"].news
            grow = max([len(d["name"]) + len(news(d)) + 2 - 24 for d in rows if news(d)] + [0])
        for d in rows:
            d["_grow"] = grow
            d["_sum"] = whole; d["_md"] = md; d["_mu"] = mu
            d["_longip"] = longip
            if k in ("Signal", "Blueprint") and self.kind == "website" and len(rows) > 1 and len({x.get("cls") for x in rows}) == 1:
                d["_hide"] = ("how",)                # a column that says the same on every row goes; "Used by" takes its room
        if k == "Signal" and self.kind == "device" and all(d["active"] and not d["idle"] for d in rows):
            for d in rows:
                d["_hide"] = ("status",)             # M-089: "Active" on every row says nothing
        self.has_rows = bool(rows)
        self._vmax = max([d.get("v", d["up"] + d["down"]) for d in rows] + [1])
        if (k == "Sleek" and self.kind in ("device", "website", "remote")) != bool(self.list.styleSheet()):     # imp-A-24: cards are
            self.list.setStyleSheet("" if self.list.styleSheet() else "QListView { border: none; background: transparent; }")  # not framed twice
        sig = (k, dark, live, self.list.viewport().width(), tuple(self.sig(d) for d in rows))
        title, detail, warn = self.headline(rows)
        self.win.set_head(self.name, title, detail, "unknown" if not live else ("warn" if warn else "ok"))
        self.count.setText(self.count_label(rows))
        if k == "Swiss" and self.kind == "flow":
            order = {}
            for d in rows:
                order.setdefault(d["ip"], len(order))
            rows.sort(key=lambda d: order[d["ip"]])              # stable: the chosen sort holds inside a device
            for i, d in enumerate(rows):
                d["_first"] = not i or rows[i - 1]["ip"] != d["ip"]
                d["_last"] = i == len(rows) - 1 or rows[i + 1]["ip"] != d["ip"]
        if self.kind == "flow" and rows:
            quiet = all(d.get("open") and d["active"] and not d.get("idle") for d in rows)
            for d in rows:
                if k == "Signal" and quiet:
                    d["_hide"] = ("state",)
        if self.kind == "flow" and self.width() < 1100 and k in ("", "Signal", "Blueprint", "Phosphor", "Swiss", "Scope"):
            usual = T("Secure web connection")       # their purpose column is narrow: the short form, never a cut one
            for d in rows:
                if d["cls"].startswith(usual):
                    d["cls"] = T("Secure web") + d["cls"][len(usual):]
        if sig == self._sig:
            return
        self._sig = sig
        self.cols.fit(); self.foot.fit(); self.fit_grid()
        keep = {i.data(KEY) for i in self.list.selectionModel().selectedIndexes()} if self.list.selectionModel() else set()
        known = getattr(self, "_known", None)
        self._known = {d["key"] for d in rows}
        if known and k == "Signal" and not eng.reduced_motion():      # new departures flash for 400 ms
            now = time.time()
            for d in rows:
                if d["key"] not in known:
                    d["_flash"] = now
            if any("_flash" in d for d in rows):
                self._tick = getattr(self, "_tick", None) or QtCore.QTimer(self, interval=40, timeout=self._flash_tick)
                self._tick.start()
        self.items.clear()
        for i, d in enumerate(rows):
            it = QtGui.QStandardItem(d["name"])
            it.setData(d["key"], KEY); it.setData(d, ROW); it.setData(i, RANK); it.setData(self._vmax, VMAX)
            it.setToolTip(self.tip(d))
            it.setAccessibleDescription(", ".join(x for x in (d["cls"], d["ip"], d["status"]) if x))
            self.items.appendRow(it)
            if d["key"] in keep:
                self.list.selectionModel().select(self.items.index(i, 0), QtCore.QItemSelectionModel.Select)
        has = bool(rows)
        self._anchor(rows)
        self.list.setVisible(has); self.cols.setVisible(has and self.cols.height() > 0)
        self.foot.setVisible(has and self.foot.height() > 0 and (look()[1] != "Blueprint" or self.height() >= 420 and not self.tight()))
        self.empty.setVisible(not has)
        self.totals.setVisible(has and bool(self.totals.text()))
        stale = has and self.ctl.data_mode == "idle"       # figures from the last session are greyed and say how old they are
        dim = stale and look()[1] not in ("", "Swiss")     # their grey text would fall under 4.5:1: the words "last reading" do it
        eff = self.list.graphicsEffect()
        if dim and eff is None:
            eff = QtWidgets.QGraphicsOpacityEffect(self.list); eff.setOpacity(.55); self.list.setGraphicsEffect(eff)
        elif not dim and eff is not None:
            self.list.setGraphicsEffect(None)
        if has:
            self.totals.setText(self.totals_text(rows) if len(rows) * self.cell.height() < self.height() * .5 else "")
            if stale:
                last = max([getattr(d, "last_seen", 0) or 0 for d in self.model.registry.by_key.values()] + [0])
                mins = int((time.time() - last) // 60) if last else 0
                self.totals.setText((T("Last reading, %d min ago") % mins if mins else T("Last reading, less than a minute ago"))
                                    + ". " + T("Nothing is being watched now."))
            self.totals.setVisible(bool(self.totals.text()))
        else:
            self.empty.kind = "filtered" if self.filtering() else "nodata"
            self.empty.set(T("Nothing matches") if self.filtering() else T(self.empty_title), self.empty_text(),
                           None)
            offer_start(self.empty, self.win, self.ctl.data_mode == "idle" and not self.filtering())
        self._sel_changed()

    def _anchor(self, rows):
        """A short list sits at the top and its summary follows it at once, instead of floating at the foot of an empty page."""
        spec = spec_of(self.kind)
        if spec is None or not rows:
            self.list.setMaximumHeight(16777215); self.list.setMinimumHeight(0); return
        per = max(1, int((max(self.list.viewport().width(), 200) - 20) // spec.w)) if spec.mode == "tiles" else 1
        need = -(-len(rows) // per) * self.cell.height() + (4 if not look()[1] and spec.head else 28)      # Legacy: the head strip is its own widget, the frame hugs the last row
        room = max(self.height() - 180, 240)
        short = need < room * .8
        if self.kind in ("website", "device", "remote") and look()[1] == "Studio" or self.kind == "device" and look()[1] == "Scope":
            short = False                  # these strips and dials carry the shares themselves and fill the page: no second list under them
        if short and getattr(spec, "foot", None) and room - need < 150:
            short = False                  # the band would be a sliver (a blank strip above the foot): the list fills the page
        if not (self.kind == "device" and look()[1] in ("Studio", "Scope")):     # the rack sets its own (fit_grid)
            self.list.setMaximumHeight(int(need) if short else 16777215)
        self.list.setMinimumHeight(int(need) if short else 0)     # a list's own size hint is ~190 px: never let it cut a short list
        lay = self.layout()
        lay.setStretchFactor(self.list, 0 if short else 1)
        if short and not getattr(self, "_gap", None):
            self._gap = ShareBand(self)
        if short:                          # a footer band (Blueprint's title block) is pinned to the foot of the page, not left floating
            lay.removeWidget(self._gap)
            if getattr(spec, "foot", None):
                lay.insertWidget(lay.indexOf(self.foot), self._gap, 1)
            else:
                lay.addWidget(self._gap, 1)
        if getattr(self, "_gap", None):
            self._gap.setVisible(short); self._gap.update()
        lay.invalidate(); lay.activate()   # the new list height and the band settle now, never a frame late

    def _flash_tick(self):
        self.list.viewport().update()
        if not any(time.time() - d.get("_flash", 0) < .45 for d in self.rows_now):
            self._tick.stop()

    def count_label(self, rows):
        return qa.count_text(len(rows), len(rows), *self.noun)

    def totals_text(self, rows):
        return ""

    def draws_total(self):
        """Root and Phosphor print a total line of their own under the list, and Legacy's band heads with it."""
        return self.win.style_name() in ("Root", "Phosphor", "")

    def filtering(self):
        return bool(getattr(self, "q", None) and self.q.text().strip())

    def words(self):
        return {}

    def _key(self):
        idx = self.list.currentIndex()
        return idx.data(KEY) if idx.isValid() else None

    def _open(self):
        k = self._key()
        if k is not None:
            self.win.inspect(self.kind, k)

    def _menu(self, pos):
        k = self._key()
        if k is None:
            return
        m = QtWidgets.QMenu(self)
        m.addAction(T("Details"), self._open)
        if self.menu(m, k) is not False:
            m.exec(self.list.viewport().mapToGlobal(pos))

    def reset(self):
        self._sig = None
        self.items.clear()

    def on_style(self):
        self._sig = None
        self.list.doItemsLayout()
        self.rebuild()

    def set_arg(self, arg):
        if arg:
            self.q.setText(str(arg))

    def first_focus(self):
        return self.list


@register_tab
class DevicesView(RowsView):
    name = "devices"

    SORTS = ("Busiest first", "Name", "Last seen")

    noun = ("device", "devices")

    def toolbar(self, fl):
        cfg = self.win.config
        self.off = bars().Toggle(T("Show devices that left"), T("devices that left")); self.off.setChecked(bool(cfg.get("devices.show_inactive", False)))
        self.exp = bars().Toggle(T("Show old devices"), T("old devices")); self.exp.setChecked(bool(cfg.get("devices.show_expired", False)))
        for c in (self.off, self.exp):
            c.toggled.connect(self._vis_changed)
        self.q = self.search(fl, self._hint(), "Filter devices")
        fl.addWidget(self.off); fl.addWidget(self.exp); self.adv.append(self.exp)
        self.sort = QtWidgets.QComboBox(); self.sort.addItems([T(s) for s in self.SORTS])
        self.sort.setAccessibleName(T("Sort devices")); self.sort.currentIndexChanged.connect(self.rebuild)
        qa.fit_combo(self.sort)
        box = qa.field(T("Sort by"), self.sort); fl.addWidget(box); self.adv.append(box)
        self.details = QtWidgets.QPushButton(T("Details"))
        self.details.clicked.connect(self._open)
        fl.addWidget(self.details)
        self.merge = self.classic_menu(fl, ["Merge devices…"])
        fl.keep_together(self.details, self.merge)          # never "More" alone on a line

    def _hint(self):
        if self.window().height() < 640 or self.tight():     # the short box beside the switches: a hint that fits it (sizes-R5-04)
            return "Search"
        return "Name or maker…" if ctx_beg(self) else "Filter: name, IP, MAC, maker…"

    def resizeEvent(self, ev):
        self._short_bar()
        super().resizeEvent(ev)

    def fit_grid(self):
        self._short_bar()
        super().fit_grid()

    def _short_bar(self):
        short = self.window().height() < 640             # sizes-R4-07: the filters on one row, so four devices show
        if self.q.placeholderText() != T(self._hint()):
            self.q.setPlaceholderText(T(self._hint()))
        self.details.setVisible(not short)               # (Enter, a double click and the row's menu open the details)
        short = short or self.tight()                    # Blueprint under 760 px: Details and More stay on the filter row
        wide = getattr(self, "_q_min", None)             # the look's least width gives way too, or the box is cut at its cell's end
        if short and self.q.minimumWidth() > 150:
            self._q_min = self.q.minimumWidth(); self.q.setMinimumWidth(150)
        elif not short and wide is not None:
            self._q_min = None
            self.q.setMinimumWidth(max(wide, self.q.minimumWidth()))
        self.q.setMaximumWidth(150 if short else 16777215)
        if self.q.parentWidget() is not None and self.q.parentWidget().findChildren(QtWidgets.QLineEdit) == [self.q] and \
                not self.q.parentWidget().findChildren(QtWidgets.QComboBox):     # the look's own box round the search
            box = self.q.parentWidget()
            box.setMaximumWidth(max(176, box.layout().minimumSize().width() if box.layout() is not None else 0) if short else 16777215)

    def refresh(self):
        self.q.setPlaceholderText(T(self._hint()))
        super().refresh()

    def _sel_changed(self):
        ok = self._key() is not None and bool(self.list.selectionModel().selectedIndexes())
        self.details.setEnabled(ok)
        self.details.setToolTip(T("Open the details of the selected device.") if ok else T("Select a row first"))

    def list_title(self):
        return "Devices"

    def totals_text(self, rows):
        top = max(rows, key=lambda d: d["up"] + d["down"]) if rows else None
        if not top:
            return ""
        said = (T("The busiest is %s.") % top["name"] if self.draws_total() else          # uns-C-R3-01: the total once
                T("Together these devices moved %s. The busiest is %s.") % (qa.mw._human_bytes(sum(d["up"] + d["down"] for d in rows)), top["name"]))
        if self.win.style_name() == "Phosphor" and not self.win.beginner_mode:
            return said                              # its own foot says "Press Enter for details." (uns-C-R4-04)
        return (said + " " + (T("Click one for its details.") if self.win.beginner_mode               # one instruction, in the reader's words (uns-C-R5-04)
                         else T("Select one and press Enter for details.")))

    # the core's DevicesTab, read with this view in place of its Tk widgets
    def _shim(self):
        return types.SimpleNamespace(
            app=self.win, model=self.model,
            filter_var=types.SimpleNamespace(get=self.q.text),
            show_inactive_var=types.SimpleNamespace(get=self.off.isChecked),
            show_expired_var=types.SimpleNamespace(get=self.exp.isChecked))

    def rows(self):
        mw = qa.mw; tab = mw.DevicesTab; sh = self._shim()
        out = []
        beg = ctx_beg(self)          # M-107: no IP or MAC in a Beginner's list; Details (the Inspector) has both
        for key, dev in list(self.model.registry.by_key.items()):
            if not tab._visible(sh, dev):
                continue
            v = tab.values(sh, dev)
            cls = str(v[2])
            if beg:                  # a Beginner is not told "NAS" or "IoT" (usr-beg-06)
                cls = T(cls)
                for jargon, plain in (("NAS", "file storage"), ("Smart-home/IoT", "smart gadget")):
                    for said in (T(jargon), T(jargon)[:1].lower() + T(jargon)[1:]):     # "Possibly smart-home/IoT" too
                        cls = cls.replace(said, T(plain))
            word = mw.translate_text(cls)
            if word[:2].islower() or word[1:2] == " " and word[:1].islower():     # one casing in the column; "iPhone" keeps its own
                cls = word[0].upper() + word[1:]
            out.append(dict(key=key, name=mw.translate_text(str(v[1])), cls=cls, cls0=str(v[2]),
                            ip="" if beg else str(v[3]), mac="" if beg else str(v[4]), status=mw.translate_text(str(v[8])),
                            last=str(v[10]), up=dev.bytes_up, down=dev.bytes_down, seen=dev.last_seen or 0,
                            active=dev.state == mw.STATE_ACTIVE))
        s = self.sort.currentIndex()
        for d in out:
            d["ranked"] = s == 0  # a rank number only means something when sorted by data
        out.sort(key=[lambda d: -(d["up"] + d["down"]), lambda d: d["name"].lower(), lambda d: -d["seen"]][s])
        return out

    def headline(self, rows):
        n_on = sum(d["active"] for d in rows)
        if not self.win.is_live():       # after Stop nothing is "online now": the figures are the last reading
            return (T("%d devices") % len(rows) if len(rows) != 1 else T("1 device"),
                    self.win.stale_text() or T("Not watching"), False)
        said = T("%d online right now") % n_on + ("" if not self.q.text().strip() else T(", filtered"))
        if self.tight():                     # the title block is gone: its figure stands here (brutal-R6-02)
            said += " \u00b7 %s %s" % (T("Data moved"), qa.mw._human_bytes(sum(d["up"] + d["down"] for d in rows)))
        return (T("%d devices") % len(rows) if len(rows) != 1 else T("1 device"), said, False)

    def empty_text(self):
        return (T("No devices match the filter.") if self.q.text().strip() else
                T("They appear as soon as they send something on your network."))

    def tip(self, d):
        return "\n".join(x for x in (d["name"], "  ".join(a for a in (d["ip"], d["mac"]) if a), d["status"]) if x)

    def menu(self, m, k):
        dev = self.model.registry.by_key.get(k)
        if dev is None:
            return False
        ident = dev.ip or dev.mac
        cb = QtWidgets.QApplication.clipboard()
        m.addAction(T("Filter packets to this device"), lambda: self.win.goto("packets", f'device:"{ident}"'))
        a = m.addAction(T("Copy IP"), lambda: cb.setText(dev.ip)); a.setEnabled(bool(dev.ip))
        a = m.addAction(T("Copy MAC"), lambda: cb.setText(dev.mac)); a.setEnabled(bool(dev.mac))

    def _vis_changed(self):
        cfg = self.win.config
        cfg.set("devices.show_inactive", self.off.isChecked())
        cfg.set("devices.show_expired", self.exp.isChecked())
        cfg.save()
        self.rebuild()

    def controls(self):
        return [("devices.offline", self.off), ("devices.expired", self.exp), ("devices.filter", self.q),
                ("devices.sort", self.sort), ("devices.details", self.details), ("devices.merge", self.merge),
                ("devices.list", self.list)]
