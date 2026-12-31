"""The Timeline's hero chart, one composition per look (BACKLOG TL-04).
A helper module (registers nothing); fetched as
sys.modules["mw_qt_tabs_tools_skin"] siblings at paint time."""
from __future__ import annotations

import sys

from PySide6 import QtGui
from PySide6.QtCore import Qt, QRectF, QPointF


def sk():
    return sys.modules.get("mw_qt_tabs_tools_skin") or __import__(
        "mw_qt_tabs_tools_skin")


class Data:
    """bins[i] = [info, warning, danger]; lanes[kind lane][i] = count."""

    def __init__(self, bins, lanes, t0, t1, width):
        self.bins, self.lanes = bins, lanes
        self.t0, self.t1, self.width = t0, t1, width
        self.sums = [sum(b) for b in bins]
        self.peak = max(self.sums) if self.sums else 0
        self.total = sum(self.sums)
        self.top = self.sums.index(self.peak) if self.peak else -1


def height_for(st, short=False):
    """The chart's height; a short window gives some of it to the events under it (M-174)."""
    h = {"Blueprint": 130, "Studio": 130, "Root": 132, "Phosphor": 140}.get(st, 124)
    return h - (16 if st == "Studio" else 24) if short else h     # Studio keeps 18 px a lane (imp-B-R2-06)


def clock(t):
    import mw_qt_app as qa
    return qa.mw.fmt_clock(t)


def round_ticks(t0, t1, most=8):
    """Clock times at round steps inside (t0, t1): Studio's chart and the lanes under it share them."""
    span = max(1.0, t1 - t0)
    step = next((s for s in (10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 21600) if span / s <= most), 86400)
    k = int(t0 // step) + 1
    out = []
    while k * step < t1:
        out.append(k * step)
        k += 1
    return out


def frame(c, p, r, d, left=34, right=10, top=22, bottom=20, grid=True,
          mono=False, caption=True, ticks=True, lbl=None, gap=6):
    """The shared axes: y ticks 0 / half / peak, one gridline at the
    middle, x labels with real clock times. Returns the plot QRectF."""
    t = c.t
    f = c.mono(12) if mono else c.nf(12)
    plot = QRectF(r.x() + left, r.y() + top, r.width() - left - right,
                  r.height() - top - bottom)
    peak = max(d.peak, 1)
    ymax = peak if peak % 2 == 0 or peak < 3 else peak + 1
    d.plot = (plot, ymax)                # where the alert marks go (alert_marks)
    for v in sorted({0, ymax // 2, ymax}):
        y = plot.bottom() - plot.height() * v / ymax
        if grid and v not in (0,):
            c.eng.hline(p, plot.x(), plot.right(), y, t["text"], 1, .12)
        sk().tx(c, p, plot.x() - gap, y, str(v), f, t["muted"], al="r")
    if ticks:
        for k in range(4):
            x = plot.x() + plot.width() * k / 3
            s = clock(d.t0 + (d.t1 - d.t0) * k / 3) if k < 3 else \
                sk().T("now")
            al = "l" if k == 0 else "r" if k == 3 else "c"
            xx = x if k < 3 else plot.right()
            sk().tx(c, p, xx, plot.bottom() + 13, s, f, t["muted"], al=al)
    return plot, ymax


def cap_text(d, T, beg=False, mark=""):
    secs = d.width
    per = "%d min" % round(secs / 60) if secs >= 60 else "%d s" % round(secs)
    if beg:                              # M-146: what is on the chart and what a bar is
        mins = round((d.t1 - d.t0) / 60)
        # what one slice is drawn as, in this look; what is counted (dvz-B-R6-02, dvz-A-R6-06)
        one, many = {"Fiber": ("Events in the last minute (each dot = %s, bigger = more)",
                               "Events in the last %d minutes (each dot = %s, bigger = more)"),
                     "Blueprint": ("Events in the last minute (each square = %s)",
                                   "Events in the last %d minutes (each square = %s)")}.get(
                         mark, ("Events in the last minute (each bar = %s)", "Events in the last %d minutes (each bar = %s)"))
        return T(one) % per if mins == 1 else T(many) % (mins, per)
    return T("Events per %s (peak %d)") % (per, d.peak)


def stack_rects(plot, ymax, bw, i, b, gap=1):
    """[(rect, level)] of one bar's severity stack, info at the bottom."""
    out, y = [], plot.bottom()
    for lvl, v in enumerate(b):
        if not v:
            continue
        h = plot.height() * v / ymax
        out.append((QRectF(plot.x() + i * bw + gap, y - h, max(1.0, bw - 2 * gap), h), lvl))
        y -= h
    return out


def lvl_col(c, lvl):
    t = c.t
    return (t["s1"], t["warn_dot"], t["danger"])[lvl]


def ring_peak(c, p, plot, ymax, bw, d, col=None):
    if d.top < 0:
        return
    x = plot.x() + d.top * bw + bw / 2
    y = plot.bottom() - plot.height() * d.peak / ymax
    p.setPen(c.eng.pen(col or c.t["text"], 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(x, y - 5), 4, 4)


def warn_mark(c, p, x, y, col):
    """The list's warning triangle, 9 px wide, centred on x with its foot on y."""
    tri = QtGui.QPolygonF([QPointF(x - 4.5, y), QPointF(x + 4.5, y), QPointF(x, y - 8)])
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(col))
    p.drawPolygon(tri)


def alert_marks(c, p, r, d, T, right):
    """A bar that holds an alert carries the triangle, and the chart says what it means: never colour alone (a11y-R2-04)."""
    hit = [(i, b) for i, b in enumerate(d.bins) if b[1] or b[2]]
    if not hit or getattr(d, "plot", None) is None:
        return
    plot, ymax = d.plot
    bw = plot.width() / len(d.bins)
    for i, b in hit:
        col = c.t["danger"] if b[2] else c.t["warn_dot"]
        y = dict(getattr(d, "marks", ())).get(i, plot.bottom() - plot.height() * d.sums[i] / ymax - 7)
        warn_mark(c, p, plot.x() + (i + .5) * bw, max(r.y() + 19, y), col)
    f = c.f(12)
    s = T("Includes an alert")
    sk().tx(c, p, right, r.y() + 10, s, f, c.t["muted"], al="r")
    warn_mark(c, p, right - sk().twid(s, f) - 10, r.y() + 14, c.t["danger"] if any(b[2] for _i, b in hit) else c.t["warn_dot"])


# ---- the ten ---------------------------------------------------------------
def ch_sleek(c, p, r, d, T):
    plot, ymax = frame(c, p, r, d, top=30 if r.height() > 110 else 24)      # the title stands clear of the top tick (M-028)
    bw = plot.width() / len(d.bins)
    for i, b in enumerate(d.bins):
        for rc, lvl in stack_rects(plot, ymax, bw, i, b, gap=1.5):
            sk().tint(p, rc, lvl_col(c, lvl), 1.0, min(3, rc.width() / 2))
    ring_peak(c, p, plot, ymax, bw, d)
    c.eng.hline(p, plot.x(), plot.right(), plot.bottom(), c.t["border"], 1)


def ch_signal(c, p, r, d, T):
    t = c.t
    plot, ymax = frame(c, p, r, d, mono=True, grid=True)
    bw = plot.width() / len(d.bins)
    for i, b in enumerate(d.bins):
        for rc, lvl in stack_rects(plot, ymax, bw, i, b, gap=.5):
            sk().tint(p, rc, lvl_col(c, lvl) if lvl else t["text"], 1.0)
    c.eng.hline(p, plot.x(), plot.right(), plot.bottom() + 1, t["text"], 3)
    ring_peak(c, p, plot, ymax, bw, d)


def ch_plain(c, p, r, d, T):
    """Legacy: blue bars on a thin grey baseline; an amber bar holds an alert, and the key says so."""
    t = c.t
    plot, ymax = frame(c, p, r, d)
    bw = plot.width() / len(d.bins)
    for i, b in enumerate(d.bins):
        if d.sums[i]:
            h = plot.height() * d.sums[i] / ymax
            col = t["danger"] if b[2] else t["warn_dot"] if b[1] else t["accent"]
            p.fillRect(QRectF(plot.x() + i * bw + .5, plot.bottom() - h, max(1.0, bw - 1), h), QtGui.QColor(col))
    c.eng.hline(p, plot.x(), plot.right(), plot.bottom(), t["border"], 1)
    f = c.f(12)
    x = r.right() - 10
    s = sk().T("Includes an alert")
    sk().tx(c, p, x, r.y() + 10, s, f, t["muted"], al="r")
    x -= sk().twid(s, f) + 16
    p.fillRect(QRectF(x, r.y() + 6, 8, 8), QtGui.QColor(t["warn_dot"]))


def ch_atlas(c, p, r, d, T):
    t = c.t
    plot, ymax = frame(c, p, r, d, grid=False, left=42, gap=10)
    bw = plot.width() / len(d.bins)
    for i, b in enumerate(d.bins):
        for rc, lvl in stack_rects(plot, ymax, bw, i, b, gap=1):
            col = lvl_col(c, lvl) if lvl else t["text"]
            c.eng.box(p, rc, t["surf"], col, 1)
            p.setPen(c.eng.pen(col, 1, a=.7))
            p.save()
            p.setClipRect(rc)
            y = rc.bottom() + rc.width()
            while y > rc.y() - rc.width():
                p.drawLine(QPointF(rc.x(), y), QPointF(rc.right(), y - rc.width()))
                y -= 4
            p.restore()
    c.eng.hline(p, plot.x(), plot.right(), plot.bottom() + 1.5, t["text"], 1.5)
    c.eng.hline(p, plot.x(), plot.right(), plot.bottom() + 4.5, t["text"], 1)
    c.eng.vline(p, plot.x() - 2, plot.y(), plot.bottom(), t["text"], 1)
    c.eng.vline(p, plot.x() - 5, plot.y(), plot.bottom(), t["text"], 1)


def step_path(plot, ymax, d):
    """Counts per slice as steps, zeros and all, out to "now": a fall to nothing is a fall, not a gentle slope."""
    bw = plot.width() / len(d.bins)
    y = lambda v: plot.bottom() - plot.height() * v / ymax      # noqa: E731
    path = QtGui.QPainterPath(QPointF(plot.x(), y(d.sums[0])))
    for i, v in enumerate(d.sums):
        path.lineTo(plot.x() + i * bw, y(v))
        path.lineTo(plot.x() + (i + 1) * bw, y(v))
    return path, bw, y


def step_alerts(c, p, plot, ymax, d):
    """The slices holding an alert, traced over in its colour."""
    path, bw, y = step_path(plot, ymax, d)
    for i, b in enumerate(d.bins):
        if b[2] or b[1]:
            p.setPen(c.eng.pen(c.t["danger"] if b[2] else c.t["warn_dot"], 3))
            p.drawLine(QPointF(plot.x() + i * bw, y(d.sums[i])), QPointF(plot.x() + (i + 1) * bw, y(d.sums[i])))


def ch_scope(c, p, r, d, T):
    t = c.t
    plot, ymax = frame(c, p, r, d, mono=True, grid=False)
    for i in range(11):
        c.eng.vline(p, plot.x() + plot.width() * i / 10, plot.y(),
                    plot.bottom(), t["border"], 1, .6, [1, 3])
    for i in range(5):
        c.eng.hline(p, plot.x(), plot.right(), plot.y() + plot.height() * i / 4,
                    t["border"], 1, .6, [1, 3])
    path, bw, _y = step_path(plot, ymax, d)
    p.setBrush(Qt.NoBrush)
    p.setPen(c.eng.pen(t["accent"], 5, a=.18))
    p.drawPath(path)
    p.setPen(c.eng.pen(t["accent"], 1.6))
    p.drawPath(path)
    step_alerts(c, p, plot, ymax, d)
    ring_peak(c, p, plot, ymax, bw, d, t["accent"])


def bead_r(plot, n, peak):
    """A bead's radius: its area grows with the count, 3 px for one event."""
    top = min(11.0, plot.height() / 2 - 6)
    return 3.0 + (top - 3.0) * ((n - 1) / max(1, peak - 1)) ** .5


def ch_fiber(c, p, r, d, T):
    """Events as beads on one horizontal fibre: where the bead sits is when, how big it is is how many (hal-B-R5-05)."""
    t = c.t
    plot = QRectF(r.x() + 22, r.y() + 24, r.width() - 44, r.height() - 44)
    mid = plot.center().y()
    d.plot = (plot, 1)
    bw = plot.width() / len(d.bins)
    peak = max(d.peak, 1)
    c.eng.hline(p, plot.x() - 10, plot.right() + 10, mid, t["accent"], 2, .5)
    f = c.nf(12)
    d.marks = []
    for i, n in enumerate(d.sums):
        if not n:
            continue
        b = d.bins[i]
        x = plot.x() + (i + .5) * bw
        rad = bead_r(plot, n, peak)
        col = t["danger"] if b[2] else t["warn_dot"] if b[1] else t["accent"]
        c.eng.dot(p, x, mid, rad, col, ring=t["bg"], a=1)
        if b[1] or b[2]:
            d.marks.append((i, mid - rad - 3))
    if d.top >= 0:                       # the busiest slot says its count; the others are read against it
        rad = bead_r(plot, d.peak, peak)
        sk().tx(c, p, plot.x() + (d.top + .5) * bw, mid + rad + 9, str(d.peak), f, t["text"], al="c")
    for k in range(4):
        x = plot.x() + plot.width() * k / 3
        s = clock(d.t0 + (d.t1 - d.t0) * k / 3) if k < 3 else sk().T("now")
        sk().tx(c, p, x if k < 3 else plot.right(), r.bottom() - 9, s, f, t["muted"], al="l" if k == 0 else "r" if k == 3 else "c")


def lanes_geom(c, r, d, left=96, top=24, bottom=20, n=5):
    plot = QRectF(r.x() + left, r.y() + top, r.width() - left - 10,
                  r.height() - top - bottom)
    return plot, plot.height() / n


SHADES = (.62, .8, 1.0)      # 1 event, 2 to 4, 5 or more; the faintest still 3:1 (dvz-B-R5-02)


def shade(n):
    return SHADES[0 if n < 2 else 1 if n < 5 else 2]


def shade_key(c, p, r, col, T):
    """"1 / 2-4 / 5+ events": what the three shades of a cell count."""
    f = c.f(12)
    s = T("events")
    x = r.right() - 10
    sk().tx(c, p, x, r.y() + 10, s, f, c.t["muted"], al="r")
    x -= sk().twid(s, f) + 8
    for word, a in (("5+", SHADES[2]), ("2-4", SHADES[1]), ("1", SHADES[0])):
        sk().tx(c, p, x, r.y() + 10, word, f, c.t["muted"], al="r")
        x -= sk().twid(word, f) + 14
        sk().tint(p, QRectF(x, r.y() + 5, 10, 10), col, a, 2)
        x -= 12


def ch_blueprint(c, p, r, d, T):
    """A Gantt schedule: one row per kind, a span where it happened."""
    t = c.t
    ink = t["text"]
    plot, lh = lanes_geom(c, r, d, n=len(sk().TL_LANES))
    d.plot = (plot, 1)
    f = c.mono(12)
    bw = plot.width() / len(d.bins)
    for k, ln in enumerate(sk().TL_LANES):
        y = plot.y() + k * lh
        c.eng.hline(p, r.x() + 8, plot.right(), y, ink, 1, .3)
        sk().tx(c, p, r.x() + 12, y + lh / 2, sk().T("Website") if ln == "dns" else sk().kind_word(ln), f, ink,
                80)
        for i, n in enumerate(d.lanes[k]):
            if n:
                rc = QRectF(plot.x() + i * bw, y + 4, bw, lh - 8)
                if ln == "alert":       # the thing to find: full strength, with the warning triangle
                    sk().tint(p, rc, t["danger"], 1.0)
                    warn_mark(c, p, rc.center().x(), rc.y() - 1, t["danger"])
                else:
                    sk().tint(p, rc, ink, shade(n))
    shade_key(c, p, r, ink, T)
    c.eng.hline(p, r.x() + 8, plot.right(), plot.bottom(), ink, 1.5)
    for k in range(4):
        x = plot.x() + plot.width() * k / 3
        c.eng.vline(p, x, plot.y(), plot.bottom() + 4, ink, 1, .4)
        s = clock(d.t0 + (d.t1 - d.t0) * k / 3) if k < 3 else sk().T("now")
        sk().tx(c, p, x if k < 3 else plot.right(), plot.bottom() + 13, s, f,
                t["muted"], al="l" if k == 0 else "r" if k == 3 else "c")


def studio_segments(plot, total):
    """(segments in the column's full height, events one segment stands for)."""
    most = max(3, int(plot.height() // 7))
    step = max(1, -(-total // most))
    return max(1, -(-total // step)), step


def ch_studio(c, p, r, d, T):
    """A mixing desk's level meters: one column of lamps per time slot, a lamp per event; a playhead at now (hal-B-R5-05)."""
    t = c.t
    plot = QRectF(r.x() + 44, r.y() + 26, r.width() - 54, r.height() - 46)
    if getattr(d, "edges", None):                      # the lanes of the list under it: one time scale, one left and right edge
        plot = QRectF(d.edges[0], plot.y(), d.edges[1] - d.edges[0], plot.height())
    bw = plot.width() / len(d.bins)
    segs, step = studio_segments(plot, max(d.peak, 1))
    sh = plot.height() / segs
    d.plot = (plot, segs * step)
    c.eng.box(p, QRectF(plot.x() - 4, plot.y() - 3, plot.width() + 8, plot.height() + 6), t["surf"], t["border"], 1, radius=3)
    for i, b in enumerate(d.bins):
        x = plot.x() + i * bw
        lamps = [lvl for lvl, v in enumerate(b) for _ in range(v)]          # info at the bottom, alerts on top
        for n in range(segs):
            rc = QRectF(x + 1, plot.bottom() - (n + 1) * sh + 1, max(2.0, bw - 2), max(2.0, sh - 2))
            here = lamps[n * step:(n + 1) * step]
            if here:
                sk().tint(p, rc, (t["s1"], t["warn_dot"], t["danger"])[max(here)], 1.0, 1)
            else:
                sk().tint(p, rc, t["text"], .07, 1)         # an unlit lamp
    nf = c.nf(12)
    sk().tx(c, p, plot.x() - 10, plot.y() + 5, str(segs * step), nf, t["muted"], al="r")
    sk().tx(c, p, plot.x() - 10, plot.bottom() - 5, "0", nf, t["muted"], al="r")
    last = plot.right() - sk().twid(sk().T("now"), nf) - 12
    for tick in round_ticks(d.t0, d.t1):
        x = plot.x() + plot.width() * (tick - d.t0) / (d.t1 - d.t0)
        s = clock(tick)
        half = sk().twid(s, nf) / 2
        c.eng.vline(p, x, plot.bottom() + 3, plot.bottom() + 6, t["muted"], 1)
        if plot.x() <= x - half and x + half < last:
            sk().tx(c, p, x, plot.bottom() + 13, s, nf, t["muted"], al="c")
    sk().tx(c, p, plot.right(), plot.bottom() + 13, sk().T("now"), nf, t["muted"], al="r")
    c.eng.vline(p, plot.right() + 3, plot.y() - 6, plot.bottom() + 3, t["danger"], 2)
    c.eng.box(p, QRectF(plot.right() - 3, plot.y() - 9, 12, 5), t["danger"])


def ch_swiss(c, p, r, d, T):
    t = c.t
    ink = t["text"]
    plot = QRectF(r.x() + 110, r.y() + 28, r.width() - 120, r.height() - 50)
    big = str(d.peak)
    sk().tx(c, p, r.x() + 8, plot.y() + 24, big, c.nf(54, True), ink)
    for k, ln in enumerate(c.eng.wrap(T("busiest moment"), c.f(12), 98, 2)):      # two lines, never "moment le plus…"
        sk().tx(c, p, r.x() + 8, plot.y() + 50 + 14 * k, ln, c.f(12), t["muted"], 98)
    bw = plot.width() / len(d.bins)
    ymax = max(d.peak, 1)
    d.plot = (plot, ymax)
    for i, b in enumerate(d.bins):
        for rc, lvl in stack_rects(plot, ymax, bw, i, b, gap=0):
            rc.setWidth(max(1.0, bw - 2))
            sk().tint(p, rc, (ink, t["warn_dot"], t["danger"])[lvl] if lvl
                      else ink, 1.0)
    c.eng.hline(p, plot.x(), plot.right(), plot.bottom() + 1, ink, 3)
    f = c.nf(12)
    for k in range(7):
        x = plot.x() + plot.width() * k / 6
        c.eng.vline(p, x, plot.bottom() + 1, plot.bottom() + 6, ink, 1)
        if k % 2 == 0:
            s = clock(d.t0 + (d.t1 - d.t0) * k / 6) if k < 6 else T("now")
            sk().tx(c, p, x, plot.bottom() + 15, s, f, t["muted"],
                    al="l" if k == 0 else "r" if k == 6 else "c")


def ch_root(c, p, r, d, T):
    """A full-width sparkline of block glyphs, one per 5 s bucket: 0 and the peak at the left, "now" at the right."""
    t = c.t
    f0 = c.mono(13)
    n = max(1, len(d.bins))
    x0 = r.x() + 48; span = max(40.0, r.width() - 48 - 64)
    px = max(13, min(26, int(span / n / .6)))
    f = c.mono(px)
    fm = QtGui.QFontMetricsF(f)
    cw = span / n
    ymax = max(d.peak, 1)
    glyphs = " \u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"
    lh = fm.height() * .92
    top = r.y() + 34
    sk().tx(c, p, r.x() + 8, r.y() + 6, ("" if c.beg else "$ last -n %d  # " % d.total) + cap_text(d, T, c.beg), f0, t["muted"])
    for rowi in (0, 1):                      # two rows: the upper one carries levels 9..16
        for j in range(n):
            sm = d.sums[j]
            lvl = int(round(16 * sm / ymax)) if sm else 0
            if sm and not lvl:
                lvl = 1
            sub = lvl - 8 * (1 - rowi)
            if sub <= 0:            # nothing happened: no mark (a zero drew half as tall as one event, dvz-C-R4-02)
                continue
            else:
                g = glyphs[min(8, sub)]
                col = t["danger"] if d.bins[j][2] else t["warn_dot"] if d.bins[j][1] else t["text"]
            sk().tx(c, p, x0 + j * cw, top + rowi * lh - (0 if rowi else 0), g, f, col)
    by = top + 2 * lh + 4
    c.eng.hline(p, x0, x0 + span, by - 6, t["muted"], 1, .45)
    sk().tx(c, p, r.x() + 40, top + lh + fm.height() / 2 - 7, "0", f0, t["muted"], al="r")
    sk().tx(c, p, r.x() + 40, top - fm.height() / 2 + 7, str(ymax), f0, t["muted"], al="r")
    sk().tx(c, p, x0, by, clock(d.t0), f0, t["muted"])
    sk().tx(c, p, x0 + span / 2, by, clock((d.t0 + d.t1) / 2), f0, t["muted"], al="c")
    sk().tx(c, p, x0 + span, by, T("now"), f0, t["muted"], al="r")
    sk().tx(c, p, r.right() - 8, r.y() + 6, "\u2587 " + T("Includes an alert"), f0, t["warn_dot"], al="r")


def ch_phosphor(c, p, r, d, T):
    t = c.t
    ac = t["accent"]
    plot, ymax = frame(c, p, r, d, mono=True, grid=False, ticks=True, top=34)      # the caption has its own line: the top tick is clear of it
    path, bw, _y = step_path(plot, ymax, d)
    p.setBrush(Qt.NoBrush)
    p.setPen(c.eng.pen(ac, 1.4))
    p.drawPath(path)
    step_alerts(c, p, plot, ymax, d)
    ring_peak(c, p, plot, ymax, bw, d, ac)


CHART = {"Sleek": ch_sleek, "Signal / Voltage": ch_signal, "Atlas": ch_atlas,
         "Scope": ch_scope, "Fiber": ch_fiber, "Blueprint": ch_blueprint,
         "Studio": ch_studio, "Swiss": ch_swiss, "Root": ch_root,
         "Phosphor": ch_phosphor, "": ch_plain}
