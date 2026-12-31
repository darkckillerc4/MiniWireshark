"""Map: ten plates (helper; registers nothing). `place(style, nodes, W, H, centre)` may move the nodes (each style has its own
arrangement) and returns the router position; `paint(ink, canvas, W, H)` draws. Nodes: key x y label letter hollow alert kind w info."""
import math
import sys

from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import QFontMetricsF, QPainterPath

from mw_qt_app import T, labelled


def B():
    return sys.modules["mw_qt_tabs_net_a0board"]


GROUPS = {"phone": "phone", "tablet": "phone", "computer": "computer", "this-pc": "computer", "tv": "tv", "console": "tv",
          "speaker": "tv", "printer": "printer", "camera": "camera", "router": "router", "access-point": "router", "vm": "computer",
          "nas": "storage", "server": "storage", "iot": "iot"}                                          # anything else is "other", never smart-home


def glyph(ink, x, y, kind, s, col, fill=None, lw=1.6):
    """A small device-kind pictogram, centred on x, y, about s px."""
    p = ink.p; g = GROUPS.get(kind, "other"); r = s / 2
    p.setBrush(ink.e.C(fill) if fill else Qt.NoBrush); p.setPen(ink.e.pen(col, lw))
    if g == "phone":
        p.drawRoundedRect(QRectF(x - r * .45, y - r * .8, r * .9, r * 1.6), 2, 2)
    elif g == "computer":
        p.drawRect(QRectF(x - r * .85, y - r * .6, r * 1.7, r * 1.05)); p.drawLine(QPointF(x - r * .5, y + r * .8), QPointF(x + r * .5, y + r * .8))
    elif g == "tv":
        p.drawRect(QRectF(x - r * .9, y - r * .6, r * 1.8, r * 1.1)); p.drawLine(QPointF(x - r * .4, y + r * .8), QPointF(x + r * .4, y + r * .8))
        p.drawLine(QPointF(x - r * .3, y - r * .9), QPointF(x, y - r * .6))
    elif g == "printer":
        p.drawRect(QRectF(x - r * .85, y - r * .2, r * 1.7, r * .8)); p.drawRect(QRectF(x - r * .5, y - r * .8, r, r * .6))
    elif g == "camera":
        p.drawEllipse(QPointF(x, y), r * .75, r * .75); p.drawEllipse(QPointF(x, y), r * .28, r * .28)
    elif g == "storage":                                                 # two stacked drives
        p.drawRect(QRectF(x - r * .75, y - r * .75, r * 1.5, r * .65)); p.drawRect(QRectF(x - r * .75, y + r * .1, r * 1.5, r * .65))
    elif g == "router":
        p.drawRect(QRectF(x - r * .9, y - r * .1, r * 1.8, r * .7)); p.drawLine(QPointF(x - r * .6, y - r * .1), QPointF(x - r * .8, y - r * .9)); p.drawLine(QPointF(x + r * .6, y - r * .1), QPointF(x + r * .8, y - r * .9))
    else:
        p.drawEllipse(QPointF(x, y), r * .6, r * .6)
    p.setBrush(Qt.NoBrush)


def conf(ink, x, y, letter, col):
    """How sure the device is real: nothing (high), half dot (medium), hollow (low), "?" (unconfirmed)."""
    p = ink.p; r = 3.2
    if letter == "H":
        return 0
    p.setPen(ink.e.pen(col, 1.3)); p.setBrush(Qt.NoBrush)
    if letter == "M":
        p.drawEllipse(QPointF(x, y), r, r); p.setBrush(ink.e.C(col)); p.setPen(Qt.NoPen); p.drawPie(QRectF(x - r, y - r, 2 * r, 2 * r), 90 * 16, 180 * 16)
    elif letter == "L":
        p.drawEllipse(QPointF(x, y), r, r)
    else:
        ink.tx(x - 3, y - 8, "?", 12, col, True)
    p.setBrush(Qt.NoBrush)
    return 10


def warn_mark(ink, x, y, col):
    """A small warning triangle with its "!", centred on x, y."""
    pa = QPainterPath(QPointF(x, y - 5.5)); pa.lineTo(x + 5.5, y + 4.5); pa.lineTo(x - 5.5, y + 4.5); pa.closeSubpath()
    ink.p.setPen(ink.e.pen(col, 1.3)); ink.p.setBrush(Qt.NoBrush); ink.p.drawPath(pa); ink.p.drawLine(QPointF(x, y - 2), QPointF(x, y + 1)); ink.p.drawPoint(QPointF(x, y + 3))


def edge_w(n):
    return 1 + min(2.5, math.log2(1 + n.get("w", 0) / 5000.0) / 3)


def lab(ink, n, x, y, align="c", px=12, role=None, text=None, w=170, bold=False, caps=False):
    """A node's label on a bg plate (a line never runs through a word)."""
    t = ink.t
    s = text if text is not None else n["label"]
    if caps:
        s = s.upper()
    f = ink.f(px, bold, role)
    s = ink.e.fit(s, f, w)
    tw = QFontMetricsF(f).horizontalAdvance(s); h = QFontMetricsF(f).height()
    x0 = x - tw / 2 if align == "c" else x if align == "l" else x - tw
    ink.rect(QRectF(x0 - 3, y - 1, tw + 6 + (10 if n["letter"] not in ("H",) else 0), h + 2), t["bg"], None, 1, 2, .85)
    col = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["text"]
    ink.e.text(ink.p, x0, y, s, f, col, "l", raw=True)
    c = conf(ink, x0 + tw + 8, y + h / 2, n["letter"], col)
    if n["alert"]:
        ink.p.setPen(ink.e.pen(t["danger"], 1.5)); ink.p.setBrush(Qt.NoBrush); ink.p.drawRect(QRectF(x0 - 4, y - 2, tw + 8 + c, h + 4))
    return tw


def ptx(ink, x, y, s, px, col, bold=False, role=None, align="l", pad=3):
    """Text on an opaque plate in the page colour: lines and rings drawn earlier never run through its letters."""
    f = ink.f(px, bold, role); fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
    x0 = x - tw / 2 if align == "c" else x - tw if align == "r" else x
    ink.rect(QRectF(x0 - pad, y - 1, tw + 2 * pad, fm.height() + 2), ink.t["bg"], None, 1, 2)
    return ink.tx(x, y, s, px, col, bold, role, align=align)


def sel_ring(ink, x, y, r, sel):
    if sel:
        ink.p.setBrush(Qt.NoBrush); ink.p.setPen(ink.e.pen(ink.t["select"], 3)); ink.p.drawEllipse(QPointF(x, y), r + 5, r + 5)
        ink.p.setPen(ink.e.pen(ink.t["accent"], 1.5)); ink.p.drawEllipse(QPointF(x, y), r + 5, r + 5)


def ring_place(nodes, W, H, cx=None, cy=None, k=.42):
    cx = W / 2 if cx is None else cx; cy = H / 2 if cy is None else cy
    n = len(nodes)
    if not n:
        return (cx, cy)
    R = k * min(W, H)
    rings = 1 if n <= 14 else 2 if n <= 34 else 3
    per = [max(1, round(n * (i + 1) / sum(range(1, rings + 1)))) for i in range(rings)]
    i = 0
    for ri in range(rings):
        cnt = per[ri] if ri < rings - 1 else n - i
        rr = R * (0.62 + 0.38 * ri / max(1, rings - 1)) if rings > 1 else R * .86
        for j in range(cnt):
            if i >= n:
                break
            a = -math.pi / 2 + 2 * math.pi * (j + .5 * (ri % 2)) / max(1, cnt)
            nodes[i]["x"], nodes[i]["y"] = cx + rr * math.cos(a), cy + rr * math.sin(a); i += 1
    return (cx, cy)


def kcol(ink, kind):
    if not LIVE[0]:
        return ink.t["muted"]                              # after Stop a device's colour would read as "online now"
    return ink.e.kind_set(ink.style, ink.dark)["device"]      # one colour: the glyph tells the kind, and purple means "lookup" elsewhere (dvz-B-R6-04)


def zoom(W, H):
    """How much a map's marks and words grow on a canvas far larger than the 1440x900 one."""
    return max(1.0, min(1.5, W / 1050.0, H / 640.0))


class M:
    low = 0        # a drawing with its own least height (over or under LOW) says so
    beg = False
    pad = 24
    grows, k_ = False, 1.0       # grows: the whole drawing is enlarged with a large canvas (place() and paint() do it)

    def place(self, nodes, W, H):
        return ring_place(nodes, W, H)

    def bg(self, ink, W, H, r):
        pass

    def edges(self, ink, nodes, r, sel):
        pass

    def node(self, ink, n, r, sel):
        pass

    def fg(self, ink, W, H, r):
        pass

    def router(self, ink, r):
        pass


def edge_line(ink, r, n, col, a=.35, dash=None, wmul=1):
    ink.p.setPen(ink.e.pen(col, edge_w(n) * wmul, dash or ([4, 3] if n["hollow"] else None), a)); ink.p.drawLine(QPointF(*r), QPointF(n["x"], n["y"]))


# ------------------------------------------------------------------ Sleek: floating orbits, curved edges
class Sleek(M):
    PW = 270                                                # the ranked list at the right

    def _pw(self, W):
        return self.PW if W >= 980 else 0

    def place(self, nodes, W, H):
        """Busiest first, nearest the router and largest; an ellipse that uses the canvas; the ranked list sits at the right."""
        pw = self._pw(W); cx, cy = (W - pw) / 2, H / 2 - 6
        nodes.sort(key=lambda n: (-n["w"], n["label"]))
        top = max([n["w"] for n in nodes] + [1]); cnt = max(1, len(nodes))
        self.rx, self.ry = .44 * (W - pw) - 40, .42 * H - 20
        word = QRectF(cx - 56, cy + 36, 112, 20); taken = [word, QRectF(cx - 46, cy - 46, 92, 92)]   # the router and its word
        for i, n in enumerate(nodes):
            sh = n["w"] / top; n["share"] = sh
            a = -math.pi / 2 + 2 * math.pi * i / cnt + (0.3 if cnt > 2 else 0)         # one fixed slot each: links never cross
            rank = (.62 + .38 * (i / max(1, cnt - 1))) if cnt > 1 else .7             # rank decides the distance
            k = 14 + 30 * sh ** .55 + 10
            lw = 7.0 * (len(n["label"]) + 9)                                          # the word under the mark, with its figure

            def at(f, size=1.0, turn=0.0, flip=False, k=k, a=a, lw=lw):
                k *= size
                x, y = cx + self.rx * f * math.cos(a + turn), cy + self.ry * f * math.sin(a + turn)
                above = (y < cy and abs(x - cx) < lw / 2 + 20) != flip
                ly = y - k - 22 if above else y + k + 6
                return x, y, [QRectF(x - k, y - k, 2 * k, 2 * k), QRectF(x - lw / 2, ly - 2, lw, 18)]

            def free(pos, size=1.0, k=k):
                x, y, boxes = pos
                return (math.hypot(x - cx, y - cy) >= k * size + 44 and max(b.bottom() for b in boxes) < H - 36 and min(b.top() for b in boxes) > 2
                        and not any(b.intersects(o) for b in boxes for o in taken))
            # M-110: a mark never covers the router, another mark or a word; it moves along its own ray, then puts its
            # word on the other side, then turns inside its own slot, and only then draws smaller
            found = next(((at(rank + d, z, u, fl), z) for z in (1.0, .8, .65, .5) for u in (0, .12, -.12, .24, -.24, .36, -.36)
                          for d in (0, .08, -.08, .16, -.16, .24, -.24, .32, -.32, .4) for fl in (False, True)
                          if free(at(rank + d, z, u, fl), z)), (at(rank), 1.0))
            (n["x"], n["y"], boxes), n["size"] = found
            n["label_y"] = boxes[1].top() + 2
            taken += boxes
        return (cx, cy)

    def edges(self, ink, nodes, r, sel):
        t = ink.t; p = ink.p
        for n in nodes:
            wd = 1 + 6 * n.get("share", 0) ** .6                  # the line's weight is the device's share of the busiest
            p.setBrush(Qt.NoBrush); p.setPen(ink.e.pen(t["text"], wd, [4, 4] if n["hollow"] else None, .18 + .4 * n.get("share", 0)))
            p.drawLine(QPointF(*r), QPointF(n["x"], n["y"]))

    def node(self, ink, n, r, sel):
        t = ink.t; c = kcol(ink, n["kind"]); x, y = n["x"], n["y"]
        k = (14 + 30 * n.get("share", 0) ** .55) * n.get("size", 1)          # radius: a bigger mark is a busier device
        ink.dot(x, y, k + 10, c, None, .10)
        ink.rect(QRectF(x - k, y - k, 2 * k, 2 * k), t["surf"], t["danger"] if n["alert"] else c, 2 if not n["hollow"] else 1.2, k)
        glyph(ink, x, y, n["kind"], k * .8, c if not n["hollow"] else t["muted"])
        sel_ring(ink, x, y, k, sel)
        lab(ink, n, x, n.get("label_y", y + k + 6), text="%s  %s" % (n["label"], ink.e.fmt_size(n["w"])) if n["w"] else None)

    def fg(self, ink, W, H, r):
        t = ink.t; pw = self._pw(W)
        ink.tx(24, H - 32, T("Busiest devices are larger and joined by a thicker line."), 12, t["muted"])
        if not pw:
            return
        x0, y0, w = W - pw + 10, 24, pw - 34
        ink.rect(QRectF(x0, y0, w, min(H - 60, 60 + 46 * len(self.nodes))), t["surf"], t["border"], 1, 12)
        ink.tx(x0 + 16, y0 + 14, T("Busiest first"), 13, t["muted"], True)
        top = max([n["w"] for n in self.nodes] + [1])
        for i, n in enumerate(self.nodes[:int((H - 140) // 46)]):
            y = y0 + 44 + i * 46; c = kcol(ink, n["kind"])
            ink.tx(x0 + 16, y, n["label"], 13, t["text"], False, w=w - 100)
            ink.tx(x0 + w - 16, y, ink.e.fmt_size(n["w"]), 13, t["muted"], False, align="r", w=84)
            ink.rect(QRectF(x0 + 16, y + 22, w - 32, 6), t["border"], None, 1, 3, .7)
            ink.rect(QRectF(x0 + 16, y + 22, max(3, (w - 32) * n["w"] / top), 6), c, None, 1, 3)

    def router(self, ink, r):
        t = ink.t
        ink.dot(r[0], r[1], 44, t["accent"], None, .12); ink.dot(r[0], r[1], 30, t["accent"])
        glyph(ink, r[0], r[1], "router", 32, t["on_accent"], None, 2)
        ptx(ink, r[0], r[1] + 38, T("Router"), 13, t["text"], True, align="c")


# ------------------------------------------------------------------ Signal: a schematic transit map
class Signal(M):
    low = 360      # a figure and its bar beside every line: closer lines overprint
    def place(self, nodes, W, H):
        rx, ry = 90, H / 2
        groups = {}
        for n in nodes:
            groups.setdefault(GROUPS.get(n["kind"], "other"), []).append(n)
        cap = max(2, int((W - 560) // 150)); lanes = []
        if len(nodes) <= 10:                               # a small network: a line each, so every figure is one device's
            lanes = [(GROUPS.get(n["kind"], "other"), [n]) for n in sorted(nodes, key=lambda n: -n["w"])]
        else:
            for g, ns in groups.items():
                for i in range(0, len(ns), cap):
                    lanes.append((g, ns[i:i + cap]))
        self.lanes = lanes; nl = max(1, len(lanes)); step = min(120, (H - 138) / max(1, nl - 1))      # names from y 38, the key under H - 68
        ry = H / 2 - 9
        self.W = W; sx = min(260, (W - 560) / max(1, max([len(l[1]) for l in lanes] + [1])))
        for li, (g, ns) in enumerate(lanes):
            y = ry + (li - (nl - 1) / 2) * step
            for j, n in enumerate(ns):
                n["x"], n["y"] = 290 + j * sx, y
        if len(nodes) <= 10:                               # each line ends beside its own row of the figures
            for n in nodes:
                n["x"] = max(330, W - 420)
        self.ry = ry
        return (rx, ry)

    def edges(self, ink, nodes, r, sel):
        t = ink.t; p = ink.p
        top = max([sum(n["w"] for n in ns) for _g, ns in self.lanes] + [1])
        for li, (g, ns) in enumerate(self.lanes):
            if not ns:
                continue
            y = ns[0]["y"]; col = t["accent"]                      # one colour, the key's bar; thickness is the data
            wide = 5 + 7 * math.sqrt(sum(n["w"] for n in ns) / top)
            pa = QPainterPath(QPointF(*r)); pa.lineTo(150, r[1]); d = abs(y - r[1]); pa.lineTo(min(150 + d, ns[0]["x"] - 24), y) if d else None; pa.lineTo(ns[-1]["x"], y)
            p.setBrush(Qt.NoBrush); p.setPen(ink.e.pen(col, wide)); p.drawPath(pa)
            p.setPen(ink.e.pen(t["bg"], wide / 3)); p.drawPath(pa)

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]
        ink.rect(QRectF(x - 11, y - 11, 22, 22), t["bg"], t["danger"] if n["alert"] else t["text"], 4, 11)
        if n["hollow"]:
            ink.dot(x, y, 3, t["muted"])
        sel_ring(ink, x, y, 11, sel)
        if len(self.nodes) <= 10:
            lab(ink, n, x + 19, y - 9, "l", 13, None, None, 150)
        else:
            lab(ink, n, x, y + 17, "c", 13, None, None, 140)
        top = max([m["w"] for m in self.nodes] + [1]); self._top = top

    def fg(self, ink, W, H, r):
        """The traffic column: each line's total, with a bar to the busiest line."""
        t = ink.t; x0 = W - 250; w = 210
        top_row = min([ns[0]["y"] for _g, ns in self.lanes if ns] or [0])     # the head stands over its column (dvz-A-R4-02)
        head = max(14, top_row - 56)
        ink.tx(x0, head, T("Data moved"), 12, t["muted"], True)
        ink.tx(x0, H - 62, T("Thicker line = more data"), 12, t["muted"], w=w)
        ink.hl(x0, x0 + w, head + 20, t["text"], 2)          # the rule goes with its head (dvz-A-R5-02)
        top = max([sum(n["w"] for n in ns) for _g, ns in self.lanes] + [1])
        for li, (g, ns) in enumerate(self.lanes):
            if not ns:
                continue
            y = ns[0]["y"]; v = sum(n["w"] for n in ns)
            ink.tx(x0 + w, y - 22, ink.e.fmt_size(v), 15, t["text"], True, align="r", num=True)
            ink.rect(QRectF(x0, y + 2, w, 8), t["border"], None, 1, 0, .8)
            ink.rect(QRectF(x0, y + 2, max(3, w * v / top), 8), t["accent"], None, 1, 0)
            ink.tx(x0, y - 22, ", ".join(n["label"] for n in ns)[:26], 12, t["muted"], False, w=w - 70)

    def router(self, ink, r):
        t = ink.t
        ink.rect(QRectF(r[0] - 30, r[1] - 30, 60, 60), t["text"], None, 1, 30); ink.rect(QRectF(r[0] - 20, r[1] - 20, 40, 40), t["bg"], None, 1, 20)
        ptx(ink, r[0], r[1] + 36, T("Router"), 13, t["text"], True, align="c")


# ------------------------------------------------------------------ Atlas: a plate with graticule, contours, compass, scale bar
class Atlas(M):
    low = 270      # fits a 880x560 window: a topology is read whole (sizes-R6-05)
    def place(self, nodes, W, H):
        return ring_place(nodes, W, H - 40, W / 2, (H - 40) / 2)      # the caption's row at the foot stays free

    def bg(self, ink, W, H, r):
        t = ink.t; p = ink.p
        for x in range(80, int(W) - 16, 80):              # the graticule stops at the neatline, as on a printed plate
            ink.vl(x, 16, H - 16, t["border"], 1, .6)
        for y in range(80, int(H) - 16, 80):
            ink.hl(16, W - 16, y, t["border"], 1, .6)
        p.save(); p.setClipRect(QRectF(16, 16, W - 32, H - 32))
        far = {round(math.hypot(n["x"] - r[0], n["y"] - r[1])) for n in self.nodes}
        if len(far) == 1:                                 # one hop, one ring, through the devices: distance says nothing else
            p.setBrush(Qt.NoBrush); p.setPen(ink.e.pen(t["muted"], 1, [2, 5], .7)); p.drawEllipse(QPointF(*r), *far, *far)
        p.restore()
        ink.rect(QRectF(10, 10, W - 20, H - 20), None, t["text"], 2); ink.rect(QRectF(16, 16, W - 32, H - 32), None, t["text"], .8)

    def edges(self, ink, nodes, r, sel):
        for n in nodes:
            edge_line(ink, r, n, ink.t["text"], .55, [8, 3] if not n["hollow"] else [2, 4])

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]; c = t["danger"] if n["alert"] else t["text"]
        pa = QPainterPath(QPointF(x, y - 8)); pa.lineTo(x + 7, y); pa.lineTo(x, y + 8); pa.lineTo(x - 7, y); pa.closeSubpath()
        ink.p.setPen(ink.e.pen(c, 1.6)); ink.p.setBrush(ink.e.C(t["surf"]) if not n["hollow"] else Qt.NoBrush); ink.p.drawPath(pa); ink.p.setBrush(Qt.NoBrush)
        sel_ring(ink, x, y, 8, sel)
        side, ax = ("l", x + 12) if x >= r[0] else ("r", x - 12)
        lab(ink, n, ax, y - 8, side, 13, "serif")
        if n["w"]:
            ptx(ink, ax, y + 9, ink.e.fmt_size(n["w"]), 12, t["muted"], False, "serif", align=side)

    def router(self, ink, r):
        t = ink.t
        ink.p.setPen(ink.e.pen(t["accent"], 2)); ink.p.setBrush(ink.e.C(t["surf"])); ink.p.drawEllipse(QPointF(*r), 14, 14); ink.p.setBrush(Qt.NoBrush)
        ink.dot(r[0], r[1], 4, t["accent"])
        ptx(ink, r[0], r[1] + 20, T("Router"), 15, t["text"], True, "serif", align="c")

    def fg(self, ink, W, H, r):
        said = [T("Every device is one hop from your router."), T("Thicker line = more data")]
        if 28 + ink.tw("  ".join(said), 13, False, "serif") > W - 260:        # the key's button has the right corner
            for i, s in enumerate(said):
                ink.tx(28, H - 52 + 17 * i, s, 13, ink.t["muted"], False, "serif", w=max(200, W - 270))
        else:
            ink.tx(28, H - 36, "  ".join(said), 13, ink.t["muted"], False, "serif")


# ------------------------------------------------------------------ Scope: radar with sweep and range rings
LOW = 320              # the least height a drawing is laid out in: below it marks, names and the key collide
LIVE = [True]          # False after Stop: no sweep, nothing moves


class Scope(M):
    def bg(self, ink, W, H, r):
        t = ink.t; p = ink.p; R = .45 * min(W, H)
        ink.rect(QRectF(8, 8, W - 16, H - 16), t["raised"], t["border"], 2, 3)
        for i, k in enumerate((.25, .5, .75, 1.0)):
            p.setBrush(Qt.NoBrush); p.setPen(ink.e.pen(t["border"], 1.3)); p.drawEllipse(QPointF(*r), R * k, R * k)
        ink.hl(r[0] - R, r[0] + R, r[1], t["border"], 1); ink.vl(r[0], r[1] - R, r[1] + R, t["border"], 1)
        if not LIVE[0]:
            return                                                  # idle: rings only, no live sweep
        start, span = self.free_sector(ink, r, R)
        a = int(start * 16); step = int(span * 16 / 12); p.setPen(Qt.NoPen)
        for k in range(12):                                         # the sweep wedge, fading behind the beam
            c = ink.e.C(t["accent"], .20 * (1 - k / 12.0)); p.setBrush(c); p.drawPie(QRectF(r[0] - R, r[1] - R, 2 * R, 2 * R), a + k * step, step)
        p.setBrush(Qt.NoBrush)

    def free_sector(self, ink, r, R):
        """(start, span) in Qt degrees of the widest sector with no dot and no name in it, 24 degrees at most."""
        boxes = []
        for n in getattr(self, "nodes", None) or []:
            x, y = n["x"], n["y"]
            boxes.append(QRectF(x - 11, y - 11, 22, 22))
            f = ink.f(12, False, "mono"); w = min(170, QFontMetricsF(f).horizontalAdvance(n["label"])) + 14
            h = QFontMetricsF(f).height() * 2 + 4
            boxes.append(QRectF(x + 8 if x >= r[0] else x - 12 - (w - 14) - 4, y - 10, w + 4, h))
        word_ = T("Router") if self.beg else T("Router").upper()
        boxes.append(QRectF(r[0] + 11, r[1] + 7, ink.tw(word_, 12, True, "mono") + 6, ink.lh(12, "mono") + 2))
        busy = []
        for q in boxes:
            if math.hypot(max(q.left() - r[0], 0, r[0] - q.right()), max(q.top() - r[1], 0, r[1] - q.bottom())) > R:
                continue
            mid = math.degrees(math.atan2(r[1] - q.center().y(), q.center().x() - r[0]))
            off = [(math.degrees(math.atan2(r[1] - c.y(), c.x() - r[0])) - mid + 180) % 360 - 180
                   for c in (q.topLeft(), q.topRight(), q.bottomLeft(), q.bottomRight())]
            lo, hi = (mid + min(off)) % 360, max(off) - min(off)
            busy += [(lo, lo + hi), (lo - 360, lo + hi - 360)]
        if not busy:
            return -50.0, 24.0
        busy.sort()
        best, end = (0.0, -50.0), busy[0][1]
        for lo, hi in busy[1:]:
            if lo - end > best[0]:
                best = (lo - end, end)
            end = max(end, hi)
        gap, at = best
        span = max(3.0, min(24.0, gap - 4))
        return at + (gap - span) / 2, span

    def fg(self, ink, W, H, r):
        ink.tx(20, H - 30, T("Thicker line = more data"), 12, ink.t["muted"], False, "mono")

    def edges(self, ink, nodes, r, sel):
        for n in nodes:
            edge_line(ink, r, n, ink.t["accent"], .7, [3, 3] if n["hollow"] else None, 1.5)     # 3:1 and 1.5 px at least (dvz-B-R3-01)

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]; c = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["accent"]
        ink.dot(x, y, 9, c, None, .15); ink.dot(x, y, 4.5, c)
        sel_ring(ink, x, y, 9, sel)
        side, ax = ("l", x + 12) if x >= r[0] else ("r", x - 12)
        lab(ink, n, ax, y - 8, side, 12, "mono")
        if n["w"]:                                                  # the figure the line's weight stands for
            ptx(ink, ax, y + 11, ink.e.fmt_size(n["w"]), 12, t["muted"], False, "mono", align=side)

    def router(self, ink, r):
        t = ink.t; ink.dot(r[0], r[1], 7, t["accent"]); ink.p.setPen(ink.e.pen(t["accent"], 1.5)); ink.p.drawEllipse(QPointF(*r), 11, 11)
        word_ = T("Router") if self.beg else T("Router").upper()
        ink.rect(QRectF(r[0] + 11, r[1] + 7, ink.tw(word_, 12, True, "mono") + 6, ink.lh(12, "mono") + 2), t["bg"])      # a link never runs through the word
        ink.tx(r[0] + 14, r[1] + 8, word_, 12, t["accent"], True, "mono")


# ------------------------------------------------------------------ Fiber: layered lanes, left to right, glowing cables
class Fiber(M):
    k = 1.0

    def place(self, nodes, W, H):
        n = len(nodes); cols = 1 if n <= 8 else 2 if n <= 18 else 3; k = self.k = zoom(W, H)
        per = max(1, math.ceil(n / cols)); step = min(64 * k * k, (H - 60) / per)
        run, lane = min(620 * k, W * .46), 250 * k     # router to the first column of nodes, and one column with its names
        left = max(20, (W - (run + lane * cols)) / 2)
        for i, nd in enumerate(nodes):
            c, rr = divmod(i, per)
            nd["x"] = left + 40 * k + run + c * lane; nd["y"] = H / 2 + (rr - (per - 1) / 2) * step
        return (left + 40 * k, H / 2)

    def edges(self, ink, nodes, r, sel):
        t = ink.t; p = ink.p; k = self.k
        for n in nodes:
            pa = QPainterPath(QPointF(r[0] + max(40 * k, ink.tw(T("Router"), round(13 * k), True) / 2 + 10), r[1])); mx = (r[0] + n["x"]) / 2 + 20
            pa.cubicTo(QPointF(mx, r[1]), QPointF(mx, n["y"]), QPointF(n["x"] - 34 * k, n["y"]))
            p.setBrush(Qt.NoBrush)
            p.setPen(ink.e.pen(t["accent"], edge_w(n) * 4 * k, None, .10)); p.drawPath(pa)
            p.setPen(ink.e.pen(t["accent"], edge_w(n) * k, [5, 4] if n["hollow"] else None, .8)); p.drawPath(pa)

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]; c = t["danger"] if n["alert"] else kcol(ink, n["kind"]); k = self.k
        ink.rect(QRectF(x - 34 * k, y - 16 * k, 68 * k, 32 * k), t["surf"], c, 1.5, 8)
        glyph(ink, x, y, n["kind"], 18 * k, c, None, 1.6 * k)
        sel_ring(ink, x, y, 20 * k, sel)
        lab(ink, n, x + 34 * k + 8, y - 15 * k, "l", round(12 * k), None, None, 190 * k)
        if n["w"]:
            ptx(ink, x + 34 * k + 8, y + (4 if n["alert"] else 2) * k,      # clear of the alerted box's edge (dvz-B-R6-07)
                 ink.e.fmt_size(n["w"]), round(12 * k), t["muted"])

    def fg(self, ink, W, H, r):                                     # the key: what a cable's width means (dvz-B-R3-02)
        ink.tx(20, H - 30, T("Thicker line = more data"), 12, ink.t["muted"])

    def router(self, ink, r):
        t = ink.t; k = self.k
        half = max(40 * k, ink.tw(T("Router"), round(13 * k), True) / 2 + 10)     # the box holds the whole word
        ink.rect(QRectF(r[0] - half, r[1] - 26 * k, 2 * half, 52 * k), t["surf"], t["accent"], 2, 10)
        ptx(ink, r[0], r[1] - 8 * k, T("Router"), round(13 * k), t["text"], True, align="c")


# ------------------------------------------------------------------ Blueprint: a floor plan sheet with balloons and dimensions
class Blueprint(M):
    low = 360      # balloons and their names stand around the router: less puts a name on it
    def place(self, nodes, W, H):
        k = .46
        if len(nodes) <= 14:              # balloon above, name below: the whole ring inside the room's frame (brutal-R2-17)
            cy = H / 2 - 31
            k = min(k, (cy - 48) / (.86 * max(1, min(W - 308, H - 60))))
            return ring_place(nodes, W - 308, H - 60, 26 + (W - 308) / 2, cy, k)
        return ring_place(nodes, W - 308, H - 60, 26 + (W - 308) / 2, H / 2 - 10, k)

    def bg(self, ink, W, H, r):
        t = ink.t
        for x in range(0, int(W), 24):
            ink.vl(x, 0, H, t["text"], .5, .07)
        for y in range(0, int(H), 24):
            ink.hl(0, W, y, t["text"], .5, .07)
        ink.rect(QRectF(10, 10, W - 20, H - 20), None, t["text"], 2)
        ink.rect(QRectF(26, 26, W - 308, H - 92), None, t["text"], 1.2, 0)                         # the room outline, ending before the key
        ink.rect(QRectF(30, 30, W - 316, H - 100), None, t["text"], .7)
        for i, z in enumerate("ABCD"):
            ink.tx(34 + i * (W - 318) / 4 + (W - 318) / 8, 14, z, 12, t["muted"], True, "mono", align="c")

    def edges(self, ink, nodes, r, sel):
        t = ink.t
        for n in nodes:
            ink.p.setPen(ink.e.pen(t["text"], edge_w(n), [6, 3] if not n["hollow"] else [2, 3], .75)); ink.p.drawLine(QPointF(*r), QPointF(n["x"], n["y"]))
        figures = []                 # all of them or none (dvz-B-R4-07): two of seven reads as five missing
        for n in nodes:
            if n.get("w"):
                # the figure sits where no other device's name or balloon is: try along the line from the middle outwards
                def clear(mx, my, n=n):
                    b = QRectF(mx - 22, my - 16, 60, 16)
                    if b.intersects(QRectF(r[0] - 24, r[1] - 24, 48, 48)):      # 8 px clear of the router box
                        return False
                    for o in nodes:
                        if o["x"] - 80 < b.right() and o["x"] + 80 > b.left() and o["y"] - 18 < b.bottom() and o["y"] + 40 > b.top():
                            return False
                    return True
                pos = None
                for f in (.6, .55, .66, .5, .72, .45, .78, .38, .84, .3, .88):
                    mx, my = r[0] + (n["x"] - r[0]) * f, r[1] + (n["y"] - r[1]) * f
                    if clear(mx, my):
                        pos = (mx, my); break
                figures.append((pos, n["w"]))
        if all(pos for pos, _w in figures):                  # else the Data column beside the plan lists them all
            for pos, moved in figures:       # every figure after every line: no later line runs through a figure
                ptx(ink, pos[0] - 20, pos[1] - 14, ink.e.fmt_size(moved), 12, t["muted"], False, "mono")

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]; c = t["danger"] if n["alert"] else t["text"]
        ink.rect(QRectF(x - 15, y - 15, 30, 30), t["bg"], c, 1.6, 15)
        ink.tx(x, y - 9, "%d" % n["i"], 14, c, True, "mono", align="c", num=True)
        sel_ring(ink, x, y, 15, sel)
        lab(ink, n, x, y + 20, "c", 12, None, None, 150)

    def router(self, ink, r):
        t = ink.t
        ink.rect(QRectF(r[0] - 16, r[1] - 16, 32, 32), t["bg"], t["accent"], 2.5); ink.tx(r[0], r[1] - 8, "R", 14, t["accent"], True, "mono", align="c")

    def fg(self, ink, W, H, r):
        t = ink.t; x0 = W - 276; y0 = 26
        ink.rect(QRectF(x0, y0, 250, H - 92), None, t["text"], 1.2)
        ink.tx(x0 + 242, y0 + 6, T("Data"), 12, t["muted"], True, align="r")
        ink.tx(x0 + 8, y0 + 6, T("Devices").upper(), 12, t["text"], True)
        for k, n in enumerate(self.nodes[:int((H - 130) // 20)]):
            c = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["text"]
            ink.tx(x0 + 8, y0 + 30 + k * 20, "%d" % n["i"], 12, c, True, "mono", num=True)
            if n["alert"]:
                warn_mark(ink, x0 + 27, y0 + 38 + k * 20, t["danger"])
            ink.tx(x0 + 38, y0 + 30 + k * 20, n["label"], 12, c, False, w=142)      # 6 px each side of the warning mark
            ink.tx(x0 + 242, y0 + 30 + k * 20, ink.e.fmt_size(n["w"]) if n["w"] else "-", 12, c, False, "mono", align="r", w=64, num=True)
        ink.rect(QRectF(W - 276, H - 62, 250, 36), None, t["text"], 1.2)
        ink.tx(W - 268, H - 58, T("Map of your network"), 12, t["text"], True, w=236); ink.tx(W - 268, H - 42, T("Scale: not to scale"), 12, t["muted"], False, w=236)
        kx = 30 + ink.tw("?  " + T("How to read this map"), 12, True) + 42      # beside the "?" button: what the weights say (dvz-B-R6-05)
        ink.tx(kx, H - 32, T("Thicker line = more data"), 12, t["muted"], False, w=max(60, W - 290 - kx))


# ------------------------------------------------------------------ Studio: a patch bay
class Studio(M):
    """A patch bay: the router is a rack unit, every device a big channel tile; the group is centred in the canvas."""
    TW, TH, SP, k = 132, 108, 148, 1.0

    def place(self, nodes, W, H):
        n = len(nodes); self.W = W; k = self.k = zoom(W, H)
        per0 = max(1, min(max(n, 1), int((W - 80) // 148))); low = 148; room = W - 80
        if n > per0 and n <= int((W - 24) // 128):                # nearly fits: narrower tiles, so no cable runs behind a tile
            per0, low, room = n, 128, W - 24
        sp = max(low, min(230 * k, room / max(1, per0)))          # tiles grow to the width they are given
        self.SP = sp; self.TW = sp - (16 if low == 148 else 8); self.TH = int(min(sp * k, 160 * k))        # no taller than its four rows need
        self.top_w = max([x["w"] for x in nodes] + [1])
        per = per0
        if n > per:
            per = max(1, math.ceil(n / math.ceil(n / per)))   # even rows (4+3), never one long row and a stub
        self.per = per; rows = math.ceil(n / per) if n else 1
        # every row must fit above the legend: the tiles give up height, not the last row
        self.TH = int(max(100, min(self.TH, (H - 70 - 70 - 70) / rows - 16)))
        off = 150 * k if H >= 520 else 118       # a short canvas: the cables run a little shorter, the legend keeps its own row
        total = 70 + off - 80 + rows * (self.TH + 16)
        top = max(40 if H >= 520 else 24, (H - total) / 2 - 10); self.top = top
        for i, nd in enumerate(nodes):
            r_, c = divmod(i, per); cnt = min(per, n - r_ * per)
            nd["x"] = W / 2 + (c - (cnt - 1) / 2) * self.SP; nd["y"] = top + off + r_ * (self.TH + 16)
        self.need_h = int(top + off + (rows - 1) * (self.TH + 16) - 18 + self.TH + 72)      # the last tiles, then the scale's line
        return (W / 2, top + 30 * k)

    def cable(self, r, i, n, node):
        """From the port itself (imp-B-R5-01): straight down out of the rack, then slack to the device's tile."""
        jx = self.jack(r, i, n); edge = r[1] + 34 * self.k; sag = 24 + (i % 3) * 10
        pa = QPainterPath(QPointF(jx, r[1] + 24 * self.k)); pa.lineTo(jx, edge)
        pa.cubicTo(QPointF(jx, edge + sag), QPointF(node["x"], node["y"] - 24 - sag * .4), QPointF(node["x"], node["y"] - 18))
        return pa

    def edges(self, ink, nodes, r, sel):
        pass                                  # the cables lie over the rack: router() draws them

    @staticmethod
    def jack(r, i, n):
        return r[0] + (i - (n - 1) / 2) * min(22, 560 / max(1, n))

    def node(self, ink, n, r, sel):
        """Four stacked rows that never share a line: port + icon, the name, the level bar, the amount."""
        t = ink.t; x, y = n["x"], n["y"]; c = t["danger"] if n["alert"] else t["border"]; k = self.k
        top = y - 18; TH = self.TH
        ink.rect(QRectF(x - self.TW / 2, top, self.TW, TH), t["surf"], c, 1.5, 4)
        ink.dot(x, top + 11, 6, t["bg"], t["rail"]); ink.dot(x, top + 11, 2.6, t["muted"])
        glyph(ink, x, top + 11 + 20 * k, n["kind"], 16 * k, t["muted"], None, 1.4 * k)
        sel_ring(ink, x, top + 11, 7, sel)
        sizes = [round(q * k) for q in (13, 12, 11)]
        px = next((q for q in sizes if ink.tw(n["label"], q) + 22 <= self.TW - 8), sizes[-1])       # the whole name: shrink, never cut
        lab(ink, n, x, top + int(11 + 34 * k) + (sizes[0] - px) // 2, "c", px, None, None, self.TW - 8)
        bw = self.TW - 28; by = top + TH - int(29 * k)
        ink.rect(QRectF(x - bw / 2, by, bw, 5 * k), t["bg"], t["rail"], 1, 2)
        ink.rect(QRectF(x - bw / 2, by, max(3, bw * n["w"] / self.top_w), 5 * k), t["accent"], None, 1, 2)
        ink.tx(x, by + 9 * k, ink.e.fmt_size(n["w"]) if n["w"] else "-", round(12 * k), t["muted"], False, align="c", num=True)

    def fg(self, ink, W, H, r):        # the meter's scale, under the rack, so the lower part of the page says something
        t = ink.t; x = 28
        y = min(H - 34, max([n["y"] - 18 + self.TH for n in self.nodes] or [H]) + 30)
        ink.hl(x, W - 60, y - 10, t["rail"], 1)
        ink.rect(QRectF(x, y + 4, 40, 5), t["accent"], None, 1, 2)
        ink.tx(x + 52, y, T("Bar = data moved. The busiest device is full."), round(12 * self.k), t["muted"], w=W - 160)

    def router(self, ink, r):
        t = ink.t; k = self.k; w = min(self.W - 60, self.per * self.SP + 60, 900 * k)
        ink.rect(QRectF(r[0] - w / 2, r[1] - 34 * k, w, 68 * k), t["surf"], t["border"], 2, 4)
        for sx in (-w / 2 + 10, w / 2 - 10):
            ink.dot(r[0] + sx, r[1], 3, t["rail"])
        ink.tx(r[0] - w / 2 + 28, r[1] - 9 * k, T("Router"), round(14 * k), t["muted"], True)
        p = ink.p; many = len(self.nodes)
        for i, n in enumerate(self.nodes):                    # one jack per device, its cable plugged into it
            kc = t["danger"] if n["alert"] else t["muted"]    # colour means an alert, which the head says (imp-B-R5-02)
            ink.dot(self.jack(r, i, many), r[1] + 24 * k, 4.5 * k, t["bg"], t["rail"])
            p.setBrush(Qt.NoBrush); p.setPen(ink.e.pen(kc, 3, [5, 4] if n["hollow"] else None, .85 if n["alert"] else .55))
            p.drawPath(self.cable(r, i, many, n))
            ink.dot(self.jack(r, i, many), r[1] + 24 * k, 2.6 * k, kc)      # the plug


def warn_tri(ink, x, y, col):
    """A warning triangle with its "!", 14 px wide, centred on x, y: a mark by shape, read without colour."""
    path = QPainterPath(QPointF(x, y - 7))
    path.lineTo(x + 7.5, y + 6); path.lineTo(x - 7.5, y + 6); path.closeSubpath()
    ink.p.fillPath(path, ink.e.C(col))
    ink.rect(QRectF(x - 1, y - 3, 2, 5), ink.t["bg"])
    ink.rect(QRectF(x - 1, y + 3, 2, 2), ink.t["bg"])


# ------------------------------------------------------------------ Swiss: a trunk with stops
class Swiss(M):
    """A schematic: the router block at the top, one black trunk down from it, the devices hanging left and right in turn, each a
    ruled row with a tick to the trunk. It shows who hangs on the router (not cables). A long list makes a taller page."""
    TOP = 108
    grows = True

    def place(self, nodes, W, H):
        cx = W / 2
        self.W = W
        self.rw = rw = max(150, min(520, (W - 2 * 36) / 2 - 28))       # a row's width: narrower at 1024, names wrap
        self.top_w = max([x["w"] for x in nodes] + [1])
        y = self.TOP
        for i in range(0, len(nodes), 2):
            pair = nodes[i:i + 2]
            rh = 56
            for j, nd in enumerate(pair):
                nd["lines"] = self.name_lines(nd, rw)
                rh = max(rh, 40 + 20 * len(nd["lines"]))
            for j, nd in enumerate(pair):
                x = cx - 28 - rw if j == 0 else cx + 28
                nd["hit"] = QRectF(x, y, rw, rh)
                nd["x"], nd["y"] = x + rw / 2, y + rh / 2
            y += rh + 12
        self.need_h = int(y + 56)
        self.off = off = max(0, (H - self.need_h) * .4)          # a short list sits in the middle of a tall page
        for nd in nodes:
            nd["hit"].translate(0, off); nd["y"] += off
        return (cx, 48 + off)

    def name_lines(self, nd, rw):
        eng = B().eng()
        room = rw - 86 - (64 if nd["hollow"] else 0) - (22 if nd["alert"] else 0)      # the size (and the alert's triangle) sit at the right of the first line
        return eng.wrap(nd["label"], eng.font("Swiss", 16, True), room, 3)

    def bg(self, ink, W, H, r):
        t = ink.t
        if self.nodes:
            last = max(n["y"] for n in self.nodes)
            ink.rect(QRectF(r[0] - 1.5, r[1] + 26, 3, last - r[1] - 26 + 1.5), t["text"])    # the trunk ends at the last device
        if any(n["alert"] for n in self.nodes):
            warn_tri(ink, 43, H - 29, t["danger"])                       # the mark as the rows draw it (a11y-R4-02)
            ink.tx(58, H - 37, T("Red tick and bar: an open alert"), 13, t["text"], w=W - 130)

    def node(self, ink, n, r, sel):
        t = ink.t; q = n["hit"]; left = q.center().x() < r[0]
        col = t["danger"] if n["alert"] else t["text"]
        if sel:
            ink.rect(q, t["select"], None, 1, 0, .35)
        ink.hl(q.x(), q.right(), q.y() + .5, t["text"], 1)
        mid = q.center().y()
        ink.rect(QRectF(q.right() if left else r[0], mid - 1.5, 28, 3), col)
        for i, line in enumerate(n["lines"]):
            ink.tx(q.x(), q.y() + 8 + 20 * i, line, 16, t["muted"] if n["hollow"] else t["text"], True)
        size = ink.e.fmt_size(n["w"]) if n["w"] else "-"
        ink.tx(q.right(), q.y() + 8, size, 16, t["muted"] if n["hollow"] else t["text"], True, align="r", num=True)
        left_of = q.right() - ink.tw(size, 16, True, num=True) - 8
        if n["alert"]:                                              # not by hue alone (a11y-R4-02)
            warn_tri(ink, left_of - 7.5, q.y() + 18, t["danger"])
            left_of -= 23
        if n["hollow"]:                                             # only the exception is printed
            ink.tx(min(q.right() - 80, left_of), q.y() + 10, T("Offline"), 12, t["muted"], align="r")
        by = q.bottom() - 16
        ink.rect(QRectF(q.x(), by, q.width(), 6), t["text"], None, 1, 0, .15)      # a recessive track (dvz-A-R3-04)
        if n["w"]:
            ink.rect(QRectF(q.x(), by, max(3, q.width() * n["w"] / self.top_w), 6), col)
        if n["letter"] != "H":
            conf(ink, q.x() + ink.tw(n["lines"][-1], 16, True) + 10, q.y() + 18 + 20 * (len(n["lines"]) - 1), n["letter"], t["muted"])

    def router(self, ink, r):
        t = ink.t
        ink.rect(QRectF(r[0] - 80, r[1] - 26, 160, 52), t["text"])
        ink.tx(r[0], r[1] - 14, T("Router"), 22, t["bg"], True, align="c")


# ------------------------------------------------------------------ Root: tree
class Root(M):
    LH = 22
    grows = True

    def place(self, nodes, W, H):
        order = sorted(nodes, key=lambda n: (GROUPS.get(n["kind"], "other"), n["label"].lower()))
        self.lines = [(0, "router", None)]; g = None
        for n in order:
            k = GROUPS.get(n["kind"], "other")
            if k != g:
                g = k; self.lines.append((1, k, None))
            self.lines.append((2, "", n))
        for i, (_k, _s, n) in enumerate(self.lines):
            if n:
                n["x"], n["y"] = 60, 64 + i * self.LH + 11
        self.W = W; self.H = H
        self.need_h = 64 + len(self.lines) * self.LH + 8 + 40           # its rows; the key's button stands beside the sum under them
        return (30, 40)

    def group_word(self, k):
        return {"computer": T("Computers"), "phone": T("Phones"), "tv": T("TVs and speakers"), "printer": T("Printers"),
                "camera": T("Cameras"), "iot": T("Smart-home devices"),
                "storage": T("Storage and servers"), "other": T("Other devices")}.get(k, k)

    def type_word(self, k):
        """The type column's word, translated in both modes (a French table has no English column)."""
        said = {"iot": T("Smart-home"), "tv": T("TV"), "computer": T("Computer"), "phone": T("Phone"), "printer": T("Printer"),
                "camera": T("Camera"), "nas": "NAS", "storage": "NAS", "server": T("Server"), "other": T("Other")}
        if self.beg:                 # plain device kinds everywhere (usr-beg-06)
            said.update(nas=T("file storage").capitalize(), storage=T("file storage").capitalize(), iot=T("smart gadget").capitalize())
        return said.get(k, k)

    def type_cell(self, n):
        g_ = n["kind"] if n["kind"] in ("nas", "server") else GROUPS.get(n["kind"], "other")
        return self.type_word(g_) if self.beg else self.type_word(g_).lower()

    def body(self, n):
        """(the row's words, its offline and alert flags as they are written)."""
        name = ("%s %s" % ({"H": "\u25cf", "M": "\u25d0", "L": "\u25cb"}.get(n["letter"], "?"), n["label"]) if self.beg else "[%s] %s" % (n["letter"], n["label"]))
        return name + (("  " + T("Needs a look") if self.beg else "  !! " + T("open alert")) if n["alert"] else "") + (
            ("  " if self.beg else "  (") + T("offline") + ("" if self.beg else ")") if n["hollow"] else "")

    def cols(self, ink=None):
        """x of the TYPE, STATE, MOVED columns and the share bar: the data sits right of the tree, like `ls -l`.
        They start right of the longest flagged row, so what "!!" means is never cut (hal-C-R3-02)."""
        if ink is None:                          # as last drawn
            return self.drawn
        W = getattr(self, "W", 1000)
        x0 = max(430, min(W * .42, 620))
        lead = 56 + 8 if self.beg else 24 + ink.tw("    |-- ", 14, False, "mono")
        need = max([lead + ink.tw(self.body(l[2]), 14, True, "mono") + 16 for l in self.lines if l[2] and l[2]["alert"]] + [0])
        # the Type column is as wide as its longest word; the room comes from the gap on its left (uxp-C-R5-02)
        kinds = max([ink.tw(self.type_cell(l[2]), 14, False, "mono") + 14 for l in self.lines if l[2]] + [150])
        x0 = max(min(x0, W - 312 - kinds), min(need, W - 312 - kinds))
        self.drawn = x0, x0 + kinds, x0 + kinds + 112, x0 + kinds + 192, max(110, min(W - x0 - kinds - 262, 420))
        return self.drawn

    def router(self, ink, r):
        t = ink.t
        ink.tx(24, 34, T("Devices on your network") if self.beg else "$ tree --net lan", 14, t["muted"], True, "mono")
        c = self.cols(ink)
        cw = (lambda w: w.capitalize()) if self.beg else (lambda w: w)
        ink.tx(c[0], 34, cw(T("type")), 14, t["muted"], False, "mono"); ink.tx(c[1], 34, cw(T("state")), 14, t["muted"], False, "mono")
        ink.tx(c[3] - 20, 34, cw(T("moved")), 14, t["muted"], False, "mono", align="r"); ink.tx(c[3], 34, cw(T("share")), 14, t["muted"], False, "mono")
        ink.hl(c[0], c[3] + c[4], 54, t["edge"], 1, None, [2, 3])
        tot = sum(l[2]["w"] for l in self.lines if l[2]) or 1
        self.tot = tot
        n_all = sum(1 for l in self.lines if l[2])
        yb = 64 + len(self.lines) * self.LH + 8
        ink.tx(24, yb, T("%d devices, %s moved") % (n_all, ink.e.fmt_size(tot)), 14, t["muted"], False, "mono")
        # below the tree the page uses its full width: the legend in three columns, then what the "!!" marks are about;
        # each block is drawn only when it fits whole (the "?" popover holds the legend anyway), never as a cut line
        H = getattr(self, "H", 99999) - 6
        cur = yb + 40
        if cur + 68 <= H:                          # two lines: how sure, and the marks
            ink.tx(24, cur, T("What the marks mean") if self.beg else "$ cat legend", 14, t["muted"], True, "mono")
            bm = ("\u25cf", "\u25d0", "\u25cb", "?") if self.beg else ("[H]", "[M]", "[L]", "[?]")
            said = (labelled(T("Needs a look")) + " " + T("has an open alert"), labelled(T("Offline")) + " " + T("not seen lately")) if self.beg else (
                "!! " + T("an open alert"), "(%s) %s" % (T("offline"), T("not seen lately")))       # the marks as the rows draw them
            conf_ = "   ".join("%s %s" % (m_, T(w_)) for m_, w_ in zip(bm, ("sure it is a real device", "probably real", "not sure", "not confirmed")))
            ink.tx(24, cur + 26, conf_, 14, t["muted"], False, "mono", w=c[3] + c[4] - 24)
            ink.tx(24, cur + 48, said[0], 14, t["danger"], True, "mono")
            ink.tx(24 + ink.tw(said[0], 14, True, "mono") + 28, cur + 48, said[1], 14, t["muted"], False, "mono")
            cur += 70
        for i, (ind, s, n) in enumerate(self.lines):
            y = 64 + i * self.LH
            if ind == 0:
                ink.tx(24, y, T("Router") if self.beg else ". " + T("router"), 14, t["text"], True, "mono")
            elif ind == 1:
                last_grp = not any(l[0] == 1 for l in self.lines[i + 1:])
                ink.tx(24 if not self.beg else 40, y, self.group_word(s) if self.beg else ("`-- " if last_grp else "|-- ") + self.group_word(s).lower() + "/", 14, t["muted"], self.beg, "mono")

    def node(self, ink, n, r, sel):
        t = ink.t; y = n["y"] - 11; x = 24 if not self.beg else 56
        idx = next(i for i, l in enumerate(self.lines) if l[2] is n)
        last = idx + 1 >= len(self.lines) or self.lines[idx + 1][0] != 2
        grp_last = not any(l[0] == 1 for l in self.lines[idx + 1:])
        pre = "" if self.beg else ("    " if grp_last else "|   ") + ("`-- " if last else "|-- ")
        col = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["text"]
        body = self.body(n)
        w0 = ink.tw(pre, 14, False, "mono")
        if sel:
            ink.rect(QRectF(x - 4, y - 1, w0 + ink.tw(body, 14, False, "mono") + 12, 22), t["text"]); col = t["bg"]
        ink.tx(x, y, pre, 14, t["muted"] if not sel else t["bg"], False, "mono")
        c = self.cols(ink)
        room = max(120, c[0] - x - w0 - 16)
        if n["alert"] and ink.tw(body, 14, True, "mono") > room:          # the mark stays, the two words give way
            body = body.replace("  !! " + T("open alert"), "  !!")
        ink.tx(x + w0, y, body, 14, col, bool(n["alert"]), "mono", w=room)
        dim = t["muted"] if not n["alert"] else t["danger"]
        ink.tx(c[0], y, self.type_cell(n), 14, dim, False, "mono", w=c[1] - c[0] - 8)
        ink.tx(c[1], y, ((T("Offline") if self.beg else T("offline")) if n["hollow"] else ((T("Online") if self.beg else T("online")) if LIVE[0] else T("last seen"))), 14, t["muted"] if n["hollow"] or not LIVE[0] else t["text"], False, "mono", w=c[2] - c[1] - 8)
        ink.tx(c[3] - 20, y, ink.e.fmt_size(n["w"]) if n["w"] else "-", 14, col if not sel else t["text"], False, "mono", align="r", w=80, num=True)
        tot = getattr(self, "tot", 1) or 1
        frac = (n["w"] or 0) / tot
        ink.rect(QRectF(c[3], y + 6, c[4], 8), None, t["edge"], 1, 0, .6)
        if frac > 0:
            ink.rect(QRectF(c[3], y + 6, max(2, c[4] * min(1.0, frac)), 8), t["muted"])


# ------------------------------------------------------------------ Phosphor: a vector CRT radar
class Phosphor(M):
    low = 285      # a bare ring and its words: it fits a 150 % screen (uxp-C-R5-07)
    RINGS = 12                       # up to here every device sits on one ring; then two rings, in turn

    def radius(self, W, H):
        return min(.46 * min(W, H), min(W, H) / 2 - 30)

    def place(self, nodes, W, H):
        cx, cy, R = W / 2, H / 2, self.radius(W, H)
        self.top_w = max([x["w"] for x in nodes] + [1])
        two = len(nodes) > self.RINGS
        for i, n in enumerate(nodes):
            a = -math.pi / 2 + 2 * math.pi * i / max(1, len(nodes))
            rr = R * (.66 if two and i % 2 else 1.0)
            n["x"], n["y"] = cx + rr * math.cos(a), cy + rr * math.sin(a)
        return (cx, cy)

    def bg(self, ink, W, H, r):
        t = ink.t; p = ink.p; R = self.radius(W, H)          # texture only: no bearings, nothing here is measured
        for k in (.33, .66, 1.0):
            p.setBrush(Qt.NoBrush); p.setPen(ink.e.pen(t["muted"], 1, [2, 4])); p.drawEllipse(QPointF(*r), R * k, R * k)
        for i in range(36):
            a = math.radians(i * 10); L = 8 if i % 3 else 14
            p.setPen(ink.e.pen(t["muted"], 1)); p.drawLine(QPointF(r[0] + (R - L) * math.cos(a), r[1] + (R - L) * math.sin(a)), QPointF(r[0] + R * math.cos(a), r[1] + R * math.sin(a)))
        for y in range(0, int(H), 4):                              # the scan lines
            ink.hl(0, W, y, t["bg"], 1, .25)
        ink.p.setPen(ink.e.pen(t["accent"], 1)); ink.p.setBrush(Qt.NoBrush)
        for cxx, cyy, dx, dy in ((14, 14, 1, 1), (W - 14, 14, -1, 1), (14, H - 14, 1, -1), (W - 14, H - 14, -1, -1)):
            ink.p.drawLine(QPointF(cxx, cyy), QPointF(cxx + dx * 24, cyy)); ink.p.drawLine(QPointF(cxx, cyy), QPointF(cxx, cyy + dy * 24))

    def edges(self, ink, nodes, r, sel):
        for n in nodes:                                       # the line's weight is the device's share of the busiest
            wd = 1 + 4 * (n["w"] / self.top_w) ** .5
            ink.p.setPen(ink.e.pen(ink.t["accent"], wd, [4, 4] if n["hollow"] else None, .55))
            ink.p.drawLine(QPointF(*r), QPointF(n["x"], n["y"]))

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]; c = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["accent"]
        ink.p.setPen(ink.e.pen(c, 1.6)); ink.p.setBrush(Qt.NoBrush); ink.p.drawLine(QPointF(x - 6, y), QPointF(x + 6, y)); ink.p.drawLine(QPointF(x, y - 6), QPointF(x, y + 6))
        sel_ring(ink, x, y, 7, sel)
        nm = n["label"]                                       # the name as it is: data is never re-cased
        lab(ink, n, x + 10, y - 8, "l", 13, "mono", nm) if x >= r[0] - 1 else lab(ink, n, x - 10, y - 8, "r", 13, "mono", nm)

    def router(self, ink, r):
        t = ink.t; ink.p.setPen(ink.e.pen(t["accent"], 2)); ink.p.drawRect(QRectF(r[0] - 8, r[1] - 8, 16, 16))
        word_ = T("Router") if self.beg else T("Router").upper()
        w, h = ink.tw(word_, 12, True, "mono") + 6, ink.lh(12, "mono") + 2
        spots = [(r[0] + 11, r[1] + 7), (r[0] - 11 - w, r[1] + 7), (r[0] + 11, r[1] - 7 - h), (r[0] - 11 - w, r[1] - 7 - h), (r[0] - w / 2, r[1] + 12)]
        at = next((q for q in (QRectF(x, y, w, h) for x, y in spots)      # no device's cross stands on the word
                   if not any(q.intersects(QRectF(n["x"] - 8, n["y"] - 8, 16, 16)) for n in self.nodes)), QRectF(*spots[0], w, h))
        ink.rect(at, t["bg"])      # a link never runs through the word
        ink.tx(at.x() + 3, at.y() + 1, word_, 12, t["accent"], True, "mono")

    def fg(self, ink, W, H, r):                               # the key: what a line and a box mean
        t = ink.t
        lines = [T("Thicker line = more data"), T("Red box = open alert")]
        if len(self.nodes) > self.RINGS:
            lines.append(T("Inner or outer ring means nothing"))
        for i, s_ in enumerate(lines):
            ink.tx(30, H - 26 - 18 * (len(lines) - i), s_, 12, t["muted"], False, "mono", w=max(150, W / 2 - 160))


# ------------------------------------------------------------------ Classic (Legacy): flat, square, no fill, straight lines
class Classic(M):
    """Legacy: square marks, straight links whose width is the data, and a two-line key."""

    def place(self, nodes, W, H):
        cx, low = W / 2, H < 460
        cy = H / 2 - (30 if low else 10)                          # a low page: the lowest name stays above the key's button
        ry = max(60, (.33 if low else .38) * H); rx = max(ry, min(.36 * W, 1.7 * ry))      # the ring uses the page's width, not a narrow disc
        two = len(nodes) > 14
        for i, n in enumerate(nodes):
            a = -math.pi / 2 + 2 * math.pi * i / max(1, len(nodes))
            f = .62 if two and i % 2 else 1.0
            n["x"], n["y"] = cx + rx * f * math.cos(a), cy + ry * f * math.sin(a)
        return (cx, cy)

    def edges(self, ink, nodes, r, sel):
        p = ink.p; col = "#707a8c" if ink.dark else "#9aa3b2"
        top = max([n["w"] for n in nodes] + [1])
        for n in nodes:
            p.setBrush(Qt.NoBrush)
            p.setPen(ink.e.pen(col, 1.5 + 5 * math.sqrt(n["w"] / top), [3, 3] if n["hollow"] else None))
            p.drawLine(QPointF(*r), QPointF(n["x"], n["y"]))

    def node(self, ink, n, r, sel):
        t = ink.t; x, y = n["x"], n["y"]
        c = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["text"]
        ink.rect(QRectF(x - 24, y - 24, 48, 48), t["surf"], c, 2 if n["alert"] else 1, 0)
        glyph(ink, x, y, n["kind"], 32, c, None, 1.6)
        if sel:
            ink.rect(QRectF(x - 28, y - 28, 56, 56), None, t["select"], 2, 0)
        lab(ink, n, x, y + 30, px=13)

    def router(self, ink, r):
        t = ink.t
        ink.rect(QRectF(r[0] - 28, r[1] - 28, 56, 56), t["surf"], t["text"], 2, 0)
        glyph(ink, r[0], r[1], "router", 36, t["text"], None, 1.8)
        ptx(ink, r[0], r[1] + 34, T("Router"), 13, t["text"], True, align="c")

    def fg(self, ink, W, H, r):                               # the key: what a line and a box mean
        t = ink.t
        ink.p.setPen(ink.e.pen("#707a8c" if ink.dark else "#9aa3b2", 5)); ink.p.drawLine(QPointF(16, H - 38), QPointF(34, H - 38))
        ink.tx(44, H - 46, T("Thicker line = more data"), 12, t["text"])
        ink.rect(QRectF(19, H - 24, 12, 12), None, t["danger"], 2, 0)
        ink.tx(44, H - 26, T("Red box = open alert"), 12, t["text"])


MAPS = {"": Classic, "Sleek": Sleek, "Signal": Signal, "Atlas": Atlas, "Scope": Scope, "Fiber": Fiber, "Blueprint": Blueprint,
        "Studio": Studio, "Swiss": Swiss, "Root": Root, "Phosphor": Phosphor}
_CACHE = {}


def get(style):
    m = _CACHE.get(style)
    if m is None:
        m = _CACHE[style] = MAPS.get(style, Sleek)()
    return m


def place(style, nodes, W, H):
    m = get(style); m.nodes = nodes
    for i, n in enumerate(nodes):
        n["i"] = i + 1
    k = m.k_ = zoom(W, H) if m.grows else 1.0
    r = m.place(nodes, W / k, H / k)
    if k > 1:
        for n in nodes:
            _scale(n, k)
        if getattr(m, "need_h", 0):
            m.need_h = int(m.need_h * k)
    return (r[0] * k, r[1] * k)


def _scale(n, k):
    n["x"] *= k; n["y"] *= k
    q = n.get("hit")
    if q is not None:
        n["hit"] = QRectF(q.x() * k, q.y() * k, q.width() * k, q.height() * k)


def paint(ink, style, nodes, r, sel, W, H, legend=False, beg=False):
    if not LIVE[0]:                                        # after Stop nothing may look live: links and lamps go grey
        ink.t = dict(ink.t, accent=ink.t["muted"])
    t = ink.t; m = get(style); m.nodes = nodes; m.beg = beg
    ink.rect(QRectF(0, 0, W, H), t["bg"])
    k = m.k_ if m.grows else 1.0
    screen = [(n, n["x"], n["y"], n.get("hit")) for n in nodes]
    ink.p.save()
    if k > 1:                                              # drawn in the layout's own units; the canvas keeps screen ones
        ink.p.scale(k, k)
        for n in nodes:
            _scale(n, 1.0 / k)
    lw, lh, lr = W / k, H / k, (r[0] / k, r[1] / k)
    m.bg(ink, lw, lh, lr)
    m.edges(ink, nodes, lr, sel)
    m.router(ink, lr)
    for n in sorted(nodes, key=lambda n: n["key"] == sel):
        m.node(ink, n, lr, n["key"] == sel)
    m.fg(ink, lw, lh, lr)
    ink.p.restore()
    for n, x, y, hit in screen:
        n["x"], n["y"] = x, y
        if hit is not None:
            n["hit"] = hit
    # the legend is one small "?" on the map (a popover), never a paragraph under it
    lab_ = "?  " + T("How to read this map")
    qw = ink.tw(lab_, 12, True) + 26
    qx = 30 if style == "Blueprint" else W - qw - 14                             # Blueprint: the title block has the right corner
    if style == "Sleek":                                                         # the key stands beside the caption it completes
        qx = 24 + ink.tw(T("Busiest devices are larger and joined by a thicker line."), 12) + 16
    q = QRectF(min(qx, W - qw - 14), H - 40, qw, 28)
    ink.rect(q, t["bg"], t["edge"], 1.5, 0 if style in ("", "Root", "Phosphor", "Swiss", "Signal", "Blueprint", "Atlas") else 14); ink.tx(q.center().x(), q.y() + 6, lab_, 12, t["text"], True, align="c")
    ink.hot.append((q, "legend", "legend"))
    if legend:
        items = [(T("A name with no mark: a device we are sure about"), None), (T("Half dot: probably real"), "M"), (T("Hollow dot: not sure"), "L"), (T("Question mark: not confirmed"), "?"),
                 (T("Dashed line: guessed link, not a cable"), None), (T("Red frame: an open alert"), None), (T("Grey name: offline"), None)]
        if style == "Root":          # the tree draws its own marks: none of dots, dashed lines or frames
            bm = ("\u25cf", "\u25d0", "\u25cb", "?") if beg else ("[H]", "[M]", "[L]", "[?]")
            items = [("%s  %s" % (mk, T(said)), None) for mk, said in zip(bm, ("sure it is a real device", "probably real", "not sure", "not confirmed"))]
            items += [(labelled(T("Needs a look")) + " " + T("has an open alert"), None), (labelled(T("Offline")) + " " + T("not seen lately"), None)] if beg else [
                ("!!  " + T("an open alert"), None), ("(%s)  %s" % (T("offline"), T("not seen lately")), None)]
        if style == "Swiss":         # its own alert mark, not a frame it does not draw
            items[5] = (T("an open alert"), "tri")
        w = min(W - 40, max([330] + [ink.tw(s, 12) + 44 for s, _k in items])); h = 22 * len(items) + 16; x0, y0 = (30 if style == "Blueprint" else min(W - w - 20, q.x()) if style == "Sleek" else W - w - 20), H - 50 - h
        ink.rect(QRectF(x0, y0, w, h), t["surf"], t["edge"], 1.5, 6 if style not in ("", "Root", "Phosphor", "Swiss", "Signal", "Blueprint", "Atlas") else 0)
        for i, (s, k) in enumerate(items):
            y = y0 + 10 + i * 22
            if k == "tri":
                warn_tri(ink, x0 + 14, y + 8, t["danger"])
            elif k:
                conf(ink, x0 + 14, y + 8, k, t["text"])
            ink.tx(x0 + 28, y, s, 12, t["text"], w=w - 36)
