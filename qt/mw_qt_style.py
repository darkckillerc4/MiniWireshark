"""MiniWireshark V6 Modern on Qt: the style engine (themes thread; see CONTRACT.md).

Tokens per style (from the six-skill design panel: V6-plan/qt/decision.md), a chart painter
(5 s bins on a fixed 5 min axis, steps until 2 min exist, true mirror, no glow) and one page
composition per style. Views ask `tokens()` and `paint_dashboard(p, w, h, data)`.
apply() only adds to the shell's plain look.
"""
import math
import time
from collections import Counter

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QFontMetricsF)

W, H = 1280, 800

# ---- tokens: dataviz pass (series) + impeccable pass (chrome). bg, surf, raised, text, muted, accent, border, s1, s2, s3
def _t(*v):
    k = ("bg", "surf", "raised", "text", "muted", "accent", "border", "s1", "s2", "s3")
    return dict(zip(k, v))
TOK = {
 "Sleek":     (_t("#0B0C0E", "#141518", "#1C1E22", "#EDEEF0", "#8E939C", "#3D8EF0", "#26282D", "#3D8EF0", "#E8702A", "#14A88C"),
               _t("#F4F5F7", "#FFFFFF", "#FFFFFF", "#16181D", "#5E6470", "#2370CD", "#E2E4E9", "#2370CD", "#E0661F", "#00A383")),
 "Signal":    (_t("#08090A", "#111316", "#1A1D21", "#F2EFE6", "#9A968C", "#F5C400", "#2A2D32", "#C08E00", "#3B8EEA", "#D2559A"),
               _t("#E8E5DC", "#F7F5EF", "#FFFFFF", "#141414", "#5F5B52", "#1B3E8F", "#CFCABD", "#B07D00", "#2563C9", "#C2417F")),
 "Atlas":     (_t("#0C1214", "#131B1F", "#1A2429", "#E9E3D2", "#98A3A2", "#D9A54A", "#2C3A40", "#4A92D6", "#D9733D", "#3FA67A"),
               _t("#ECE5D4", "#F7F2E6", "#FBF8F0", "#2A2620", "#6A6255", "#9C3B26", "#CBBFA6", "#2E6FA8", "#C25A26", "#2F8A5E")),
 "Scope":     (_t("#040605", "#0A0F0D", "#111916", "#DCE6E1", "#7F938A", "#B89800", "#1E2A25", "#B89800", "#14A8C6", "#E0507A"),
               _t("#E4E9E7", "#F6F8F7", "#FFFFFF", "#111816", "#56625D", "#0D86A8", "#C9D2CE", "#8F6E00", "#0D86A8", "#D0346A")),
 "Fiber":     (_t("#0C0E11", "#15181C", "#1E2228", "#E5E8ED", "#8D94A0", "#3B8EEA", "#2B3038", "#3B8EEA", "#E8702A", "#14A88C"),
               _t("#ECEEF1", "#FAFBFC", "#FFFFFF", "#14181E", "#5C6571", "#1F6FD1", "#D5D9DF", "#1F6FD1", "#D9621A", "#00A383")),
 "Blueprint": (_t("#0A2343", "#0E2C52", "#133664", "#EAF2FB", "#A3BEDB", "#FFFFFF", "#4D77A8", "#3AA6CE", "#E2705E", "#EAF2FB"),
               _t("#E9EFF6", "#FAFCFE", "#FFFFFF", "#0E2F57", "#4C6787", "#1D5BA8", "#9DB6D3", "#1D5BA8", "#D2452F", "#128A78")),
 "Studio":    (_t("#101011", "#1B1B1D", "#262629", "#ECECEC", "#9A9A9F", "#E8702A", "#343438", "#E8702A", "#3D8EF0", "#D2559A"),
               _t("#E6E4DF", "#F6F5F2", "#FFFFFF", "#1A1A1A", "#5E5C57", "#D8621E", "#CFCCC4", "#D8621E", "#2068C8", "#C2417F")),
 "Swiss":     (_t("#111111", "#111111", "#1C1C1C", "#F2F2F2", "#9A9A9A", "#E5322D", "#F2F2F2", "#E5322D", "#3D8EF0", "#F2F2F2"),
               _t("#FFFFFF", "#FFFFFF", "#F3F3F3", "#111111", "#616161", "#D7261E", "#111111", "#D7261E", "#2370CD", "#111111")),
 "Root":      (_t("#0C0C0C", "#0C0C0C", "#1A1A1A", "#CCCCCC", "#8A8A8A", "#16C60C", "#3A3A3A", "#3B78FF", "#B39000", "#B4009E"),
               _t("#FDF6E3", "#FDF6E3", "#EEE8D5", "#073642", "#586E75", "#5F6E00", "#D9D2BF", "#268BD2", "#CB4B16", "#A8287A")),
 "Phosphor":  (_t("#010401", "#041004", "#072007", "#4CE374", "#2E9E4C", "#4CE374", "#0F4A1F", "#22B04A", "#1F7A3A", "#4CE374"),
               _t("#F2F6EE", "#FFFFFF", "#E3F1DC", "#0F3D1C", "#4A6B52", "#1E8A3A", "#B9D3B0", "#1E8A3A", "#2A4FB0", "#0F3D1C")),
}
FONTS = {  # family list, Windows-shipped first
 "Sleek": ["Segoe UI Variable Display", "Segoe UI"], "Signal": ["Bahnschrift SemiCondensed", "Bahnschrift", "Segoe UI"],
 "Atlas": ["Sitka Text", "Georgia"], "Scope": ["Cascadia Mono", "Consolas"], "Fiber": ["Segoe UI Variable Text", "Segoe UI"],
 "Blueprint": ["Bahnschrift Light", "Bahnschrift", "Segoe UI"], "Studio": ["Bahnschrift", "Segoe UI"],
 "Swiss": ["Arial", "Segoe UI"], "Root": ["Cascadia Mono", "Consolas"], "Phosphor": ["Lucida Console", "Consolas"],
}
STYLES = list(TOK)


# ---- helpers
def C(h, a=None):
    c = QColor(h)
    if a is not None:
        c.setAlphaF(a)
    return c

def font(style, px, bold=False, families=None):
    f = QFont()
    f.setFamilies(families or FONTS[style])
    f.setPixelSize(int(px))
    f.setBold(bold)
    try:
        f.setFeature(QFont.Tag("tnum"), 1)  # tabular numerals on live numbers
    except Exception:
        pass
    return f

def text(p, x, y, s, f, col, align="l", w=None):
    p.setFont(f); p.setPen(C(col) if isinstance(col, str) else col)
    fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
    if align == "r": x -= tw
    elif align == "c": x -= tw / 2
    p.drawText(QPointF(x, y + fm.ascent()), s)
    return tw

def rate(b):
    for u in ("B/s", "KB/s", "MB/s", "GB/s"):
        if b < 1000 or u == "GB/s":
            return ("%d %s" % (b, u)) if u == "B/s" else ("%.1f %s" % (b, u))
        b /= 1000.0

def size(b):
    for u in ("B", "KB", "MB", "GB"):
        if b < 1000 or u == "GB":
            return ("%d %s" % (b, u)) if u == "B" else ("%.1f %s" % (b, u))
        b /= 1000.0

def mono_path(pts, step=False):
    """Fritsch-Carlson monotone cubic: no overshoot, so no invented peaks or negative rates."""
    path = QPainterPath()
    if not pts:
        return path
    path.moveTo(*pts[0])
    if step:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            path.lineTo(x1, y0); path.lineTo(x1, y1)
        return path
    n = len(pts)
    if n < 3:
        for q in pts[1:]: path.lineTo(*q)
        return path
    xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
    d = [(ys[i + 1] - ys[i]) / ((xs[i + 1] - xs[i]) or 1) for i in range(n - 1)]
    m = [d[0]] + [0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        s = a * a + b * b
        if s > 9:
            t = 3 / math.sqrt(s); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        path.cubicTo(xs[i] + h / 3, ys[i] + m[i] * h / 3, xs[i + 1] - h / 3, ys[i + 1] - m[i + 1] * h / 3, xs[i + 1], ys[i + 1])
    return path

def pen(col, w=1.0, dash=None, a=None):
    pn = QPen(C(col, a) if isinstance(col, str) else col, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if dash:
        pn.setDashPattern(dash)
    return pn

def hline(p, x0, x1, y, col, w=1, a=None, dash=None):
    p.setPen(pen(col, w, dash, a)); p.drawLine(QPointF(x0, y), QPointF(x1, y))

def vline(p, x, y0, y1, col, w=1, a=None, dash=None):
    p.setPen(pen(col, w, dash, a)); p.drawLine(QPointF(x, y0), QPointF(x, y1))

def box(p, r, fill=None, line=None, w=1, radius=0, a=None):
    p.setPen(pen(line, w, a=a) if line else Qt.NoPen)
    p.setBrush(QBrush(C(fill)) if fill else Qt.NoBrush)
    r = QRectF(*r) if not isinstance(r, QRectF) else r
    if radius: p.drawRoundedRect(r, radius, radius)
    else: p.drawRect(r)
    p.setBrush(Qt.NoBrush)


# ---- system (round 3, eight-reviewer panel: V6-plan/qt/crit3-*.md). The status sentence is the headline,
# with a coloured dot and the reasons in full text colour. One fixed 5 min axis that fills in from the right,
# drawn as steps until 2 min of data exist (a curve through a few points invents values). No glow anywhere.
# Status, the numbers, the chart and the top devices sit above the fold at 1440x900. Style = form, not props.
M, PAD, GAP = 32, 24, 16
T12, T14, T18, T24 = 12, 14, 18, 24
SLOTS = 60         # at most 5 min of 5 s bins
SMOOTH_FROM = 24   # fewer bins than this draw as steps
DASH = [4, 3]      # upload, in every style


class Data:
    def __init__(self, d):
        self.raw = d
        down, up, pk = d["bytes_down"], d["bytes_up"], d["packets"]
        first = next((i for i, v in enumerate(down) if v or up[i]), len(down) - 1)
        first = min(first, len(down) - 20)  # fit the axis to data that exists
        self.down, self.up, self.pk = down[first:], up[first:], pk[first:]
        self.span = len(self.down)
        live = lambda s: next((v for v in reversed(s[-5:]) if v), 0)
        self.now_down, self.now_up, self.now_pk = live(self.down), live(self.up), live(self.pk)
        self.max = max(self.down + [1]); self.max_at = self.span - 1 - self.down[::-1].index(self.max)
        self.up_peak = max(self.up + [1])
        self.devices = d["devices"]; self.sites = d["sites"]; self.alerts = d["alerts"]; self.protocols = d["protocols"]
        self.warn = [a for a in self.alerts if a["sev"] in ("WARNING", "CRITICAL", "HIGH")]
        B = 5
        self.bin = B
        def bins(s, f):  # aligned to now and only whole bins, so the last point is never a half-empty cliff
            s = s[len(s) % B:][-SLOTS * B:]
            return [f(s[i:i + B]) for i in range(0, len(s), B)] or [0]
        mean = lambda c: sum(c) / len(c)
        self.dn_mean, self.dn_max = bins(self.down, mean), bins(self.down, max)
        self.up_mean, self.up_max = bins(self.up, mean), bins(self.up, max)
        self.pk_mean = bins(self.pk, mean)
        self.nb = len(self.dn_mean)
        self.step = self.nb < SMOOTH_FROM
        self.top = nice(max(self.dn_mean + [1]) * 1.1)  # scale to the 5 s means; bursts show in the band + one label
        self.win = min(5, max(1, -(-self.nb * B // 60)))  # whole minutes that hold the data, up to 5: never an empty box
        self.slots = self.win * 60 // B
        # the big numbers are the chart's last point (last whole 5 s), so number and line always agree
        self.now_down, self.now_up, self.now_pk = self.dn_mean[-1], self.up_mean[-1], round(self.pk_mean[-1])

    def X(self, x, w, i):
        """Bin i on the axis; now is the right edge."""
        return x + w * (self.slots - self.nb + i) / max(self.slots - 1, 1)

    def sw(self, w):
        return w / max(self.slots - 1, 1)

    def span_label(self):
        return "last %d min" % self.win

    def ago(self, i):
        s = self.span - 1 - i
        return ("%d s ago" % s) if s < 60 else ("%d min %02d s ago" % (s // 60, s % 60))

    def status(self):
        if not self.warn:
            return "Your network looks fine"
        return "%d thing%s to check" % (len(self.warn), "" if len(self.warn) == 1 else "s")

    def detail(self):
        if not self.warn:
            return "%d devices seen, nothing unusual" % len(self.devices)
        return "  ·  ".join(a["text"] for a in self.warn[:2]) + ("  ·  %d more" % (len(self.warn) - 2) if len(self.warn) > 2 else "")

    def busy(self):
        return sorted(self.devices, key=lambda d: -(d["up"] + d["down"]))


def nice(v):
    e = 10 ** math.floor(math.log10(max(v, 1)))
    return next(m * e for m in (1, 2, 2.5, 5, 10) if m * e >= v)


def fit(s, f, w):
    """Shorten in the middle only when it really does not fit (names are never chopped at the end)."""
    fm = QFontMetricsF(f)
    if fm.horizontalAdvance(s) <= w: return s
    while len(s) > 4 and fm.horizontalAdvance(s) > w:
        k = len(s) // 2; s = s[:k - 1] + s[k + 1:]
    k = len(s) // 2
    return s[:k - 1] + "…" + s[k:]


def trace(pts, D, sw, linear=False, step=False):
    """One series as a path. Steps (each bin a flat run of width sw ending at its point) while data is short;
    then a monotone curve, or straight segments for the drawn styles."""
    if step or D.step:
        path = QPainterPath(); path.moveTo(pts[0][0] - sw, pts[0][1]); path.lineTo(*pts[0])
        for (x0, _y0), (x1, y1) in zip(pts, pts[1:]):
            path.lineTo(x0, y1); path.lineTo(x1, y1)
        return path
    if linear:
        path = QPainterPath(); path.moveTo(*pts[0])
        for q in pts[1:]: path.lineTo(*q)
        return path
    return mono_path(pts)


def close_to(path, base):
    """The area between a trace and the baseline y=base (never a wedge: both ends drop straight down)."""
    fp = QPainterPath(path)
    fp.lineTo(fp.currentPosition().x(), base); fp.lineTo(path.elementAt(0).x, base); fp.closeSubpath()
    return fp


def mirror(p, r, D, t, dark, st, line=2.0, step=False, linear=False, fill=.22, band=True, grid=True, labels=True,
           ink=None, up_col=None, dn_col=None, f=None):
    """Download above zero, upload below, same scale, on the fixed 5 min axis.
    5 s means as the line, the 5 s max as a faint band."""
    x, y, w, h = r
    ink = ink or t["muted"]; dn_col = dn_col or t["s1"]; up_col = up_col or t["s2"]
    f = f or font(st, T12)
    top = D.top
    lower = max(28, min(h * .35, h * max(D.up_max + [1]) / (top + max(D.up_max + [1]))))
    mid = y + h - lower
    ppb = (mid - y) / top  # pixels per byte/s, shared by both halves
    sw = D.sw(w)
    dn = [(D.X(x, w, i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_mean)]
    up = [(D.X(x, w, i), mid + min(v * ppb, lower - 2)) for i, v in enumerate(D.up_mean)]
    if grid:
        for k in (.5, 1):
            hline(p, x, x + w, mid - (mid - y) * k, t["text"], 1, .07)
            if labels:
                text(p, x - 8, mid - (mid - y) * k - 8, rate(top * k), f, ink, "r")
    path = trace(dn, D, sw, linear, step)
    if band and not D.step:  # while short, a max band over steps reads as a block
        hi = [(D.X(x, w, i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_max)]
        bp = trace(hi, D, sw, linear, step); bp.connectPath(path.toReversed()); bp.closeSubpath()
        p.fillPath(bp, C(dn_col, .10 if dark else .08))
    if fill:
        g = QLinearGradient(0, y, 0, mid); g.setColorAt(0, C(dn_col, fill)); g.setColorAt(1, C(dn_col, 0))
        p.fillPath(close_to(path, mid), QBrush(g))
    p.strokePath(path, pen(dn_col, line))
    p.strokePath(trace(up, D, sw, linear, step), pen(up_col, max(1.25, line * .75), DASH))
    hline(p, x, x + w, mid, t["text"], 1, .35)
    for (ex, ey), col in ((dn[-1], dn_col), (up[-1], up_col)):
        p.setPen(Qt.NoPen); p.setBrush(C(col)); p.drawEllipse(QPointF(ex, ey), 3, 3); p.setBrush(Qt.NoBrush)
    if labels:
        text(p, x, y + h + 8, "%d min ago" % D.win, f, ink)
        text(p, x + w, y + h + 8, "now", f, ink, "r")
        text(p, x + w / 2, y + h + 8, "solid: download    dashed: upload", f, ink, "c")
        if D.max > top:  # the clipped burst gets one direct label at its bin
            bx = min(max(D.X(x, w, min(D.nb - 1, max(0, (D.max_at - D.span % D.bin) // D.bin))), x + 60), x + w - 60)
            text(p, bx, y - 18, "peak %s" % rate(D.max), f, ink, "c")
    return mid


def ranked(p, x, y, w, rows, t, st, col, gap=40, bar=6, f=None, fv=None):
    vmax = max([v for _n, v in rows] + [1])
    f = f or font(st, T14); fv = fv or font(st, T14)
    for i, (name, v) in enumerate(rows):
        yy = y + i * gap
        vw = QFontMetricsF(fv).horizontalAdvance(size(v)) + 16
        text(p, x, yy, fit(name, f, w - vw), f, t["text"])
        text(p, x + w, yy, size(v), fv, t["muted"], "r")
        box(p, (x, yy + 22, w, bar), t["border"], radius=bar / 2)
        box(p, (x, yy + 22, max(bar, w * v / vmax), bar), col, radius=bar / 2)


def status_line(p, x, y, D, t, st, f=None, f2=None, dot=True):
    """The page's one headline: is the network OK, and if not, what. Dot colour repeats the words."""
    f = f or font(st, 26, True); f2 = f2 or font(st, 15)
    fm = QFontMetricsF(f)
    if dot:
        p.setPen(Qt.NoPen); p.setBrush(C(t["warn"] if D.warn else t["good"]))
        p.drawEllipse(QPointF(x + 6, y + fm.ascent() * .62), 6, 6); p.setBrush(Qt.NoBrush)
        x += 22
    text(p, x, y, D.status(), f, t["text"])
    text(p, x, y + fm.height() + 6, fit(D.detail(), f2, W - x - M), f2, t["text"])


def more(p, x, y, shown, D, st, t):
    if len(D.devices) > shown:
        text(p, x, y, "%d more on the Devices page" % (len(D.devices) - shown), font(st, T14), t["muted"])


# ---- the ten styles: one identity, done properly; everything else plain and quiet
def sleek(p, D, t, dark, st="Sleek"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    status_line(p, M, M, D, t, st)
    def card(r):
        if not dark:
            box(p, (r[0], r[1] + 2, r[2], r[3]), "#0000000D", radius=12)
        box(p, r, t["surf"], t["border"] if dark else None, radius=12)
    cw = int(W * 0.6375)
    card((M, 112, cw, 360))
    text(p, M + PAD, 136, "Download right now", font(st, T14), t["muted"])
    text(p, M + PAD, 156, rate(D.now_down), font(st, 40, True), t["text"])
    text(p, M + PAD, 208, "Upload " + rate(D.now_up), font(st, T14), t["text"])
    mirror(p, (M + PAD + 64, 248, cw - 2 * PAD - 64, 176), D, t, dark, st)
    for i, (lab, val, sub) in enumerate((("Devices online", str(len([d for d in D.devices if d["state"] == "ACTIVE"])), "%d seen" % len(D.devices)),
                                         ("Packets per second", str(D.now_pk), "right now"))):
        r = (M + cw + GAP, 112 + i * (172 + GAP), W - 2 * M - cw - GAP, 172); card(r)
        text(p, r[0] + PAD, r[1] + PAD, lab, font(st, T14), t["muted"])
        text(p, r[0] + PAD, r[1] + PAD + 24, val, font(st, 40, True), t["text"])
        text(p, r[0] + PAD, r[1] + PAD + 80, sub, font(st, T14), t["muted"])
    lw = int(W * 0.4688)
    card((M, 488, lw, 208)); text(p, M + PAD, 488 + PAD, "Busiest devices", font(st, T18, True), t["text"])
    ranked(p, M + PAD, 488 + PAD + 40, lw - 2 * PAD, [(d["name"], d["up"] + d["down"]) for d in D.busy()[:3]], t, st, t["s1"])
    rx = M + lw + GAP; rw = W - 2 * M - lw - GAP
    card((rx, 488, rw, 208)); text(p, rx + PAD, 488 + PAD, "What's using the network", font(st, T18, True), t["text"])
    ranked(p, rx + PAD, 488 + PAD + 40, rw - 2 * PAD, D.protocols[:3], t, st, t["muted"])

def signal(p, D, t, dark, st="Signal"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    acc = t["accent"] if dark else t["s1"]
    status_line(p, M, M, D, t, st)
    # the board: Bahnschrift condensed rows with an amber index column; five rows, the rest one click away
    cols = [("Device", M + 56), ("State", M + int(W * 0.4375)), ("Received", M + int(W * 0.6719)), ("Sent", W - M)]
    y = 112
    for lab, x in cols:
        text(p, x, y, lab, font(st, T14), t["muted"], "r" if lab in ("Received", "Sent") else "l")
    hline(p, M, W - M, y + 28, t["text"], 2)
    fr = font(st, T18, True); fv = font(st, T18)
    for i, d in enumerate(D.busy()[:5]):
        yy = y + 40 + i * 44
        if i % 2 == 0: box(p, (M, yy - 8, W - 2 * M, 44), t["surf"])
        text(p, M + 8, yy, "%02d" % (i + 1), fr, acc)
        text(p, M + 56, yy, fit(d["name"], fr, int(W * 0.3750)), fr, t["text"])
        text(p, M + int(W * 0.4375), yy, "active" if d["state"] == "ACTIVE" else "idle", fv, t["text"] if d["state"] == "ACTIVE" else t["muted"])
        text(p, M + int(W * 0.6719), yy, size(d["down"]), fv, t["text"], "r")
        text(p, W - M, yy, size(d["up"]), fv, t["text"], "r")
    more(p, M + 56, y + 40 + 5 * 44, 5, D, st, t)
    sy = 420
    hline(p, M, W - M, sy - 8, t["text"], 2)
    text(p, M, sy, "Traffic, %s" % D.span_label(), font(st, T14), t["muted"])
    text(p, W - M, sy, "↓ %s   ↑ %s" % (rate(D.now_down), rate(D.now_up)), font(st, T18, True), t["text"], "r")
    mirror(p, (M + 72, sy + 40, W - 2 * M - 72, 160), D, t, dark, st, line=2, step=True, fill=0, band=False)

def atlas(p, D, t, dark, st="Atlas"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    serif = lambda px, b=False: font(st, px, b, ["Sitka Heading", "Sitka Text", "Georgia"])
    sans = lambda px, b=False: font(st, px, b, ["Segoe UI Variable Text", "Segoe UI"])
    status_line(p, M, M, D, t, st, serif(28, True), sans(15))
    # the plate: a neatline (1 px, 3 px gap, 1 px) with graticule ticks outside it, and a true scale bar
    nx, ny, nw, nh = M + 8, 120, int(W * 0.6250), 480
    box(p, (nx, ny, nw, nh), t["surf"], t["text"], 1); box(p, (nx + 4, ny + 4, nw - 8, nh - 8), None, t["text"], 1)
    for k in range(1, 10):
        vline(p, nx + nw * k / 10, ny - 6, ny, t["text"]); vline(p, nx + nw * k / 10, ny + nh, ny + nh + 6, t["text"])
    text(p, nx + PAD, ny + PAD, "Data received", serif(T18, True), t["text"])
    text(p, nx + PAD, ny + PAD + 26, "profile, %s" % D.span_label(), sans(T12), t["muted"])
    text(p, nx + nw - PAD, ny + PAD + 2, "↓ " + rate(D.now_down) + "   ↑ " + rate(D.now_up), sans(T14, True), t["text"], "r")
    pw = nw - 2 * PAD - 64
    mirror(p, (nx + PAD + 64, ny + 96, pw, nh - 96 - 72), D, t, dark, st, line=1.75, fill=.18, f=sans(T12))
    # scale bar = one minute on this axis (so it is true)
    mn = pw / D.win
    sx, sy = nx + PAD + 64, ny + nh - 32
    for k in range(4):
        box(p, (sx + k * mn / 4, sy, mn / 4, 6), t["text"] if k % 2 == 0 else t["surf"], t["text"])
    text(p, sx - 4, sy - 4, "0", sans(T12), t["muted"], "r"); text(p, sx + mn + 6, sy - 4, "1 min", sans(T12), t["muted"])
    # gazetteer: the atlas index, with dot leaders, instead of a fake map
    gx, gw = nx + nw + 40, W - M - (nx + nw + 40)
    text(p, gx, ny, "Index of devices", serif(T18, True), t["text"])
    hline(p, gx, gx + gw, ny + 32, t["text"], 1)
    f = serif(T14); fm = QFontMetricsF(f)
    for i, d in enumerate(D.busy()[:10]):
        yy = ny + 48 + i * 34
        v = size(d["up"] + d["down"])
        nm = fit(d["name"], f, gw - fm.horizontalAdvance(v) - 24)
        a = text(p, gx, yy, nm, f, t["text"]); b = fm.horizontalAdvance(v)
        dots = ""
        while fm.horizontalAdvance(dots + " .") < gw - a - b - 12: dots += " ."
        text(p, gx + a + 4, yy, dots, f, t["muted"])
        text(p, gx + gw, yy, v, f, t["text"], "r")
    text(p, gx, ny + 48 + len(D.devices[:10]) * 34 + 8, "Sorted by data moved.", sans(T12), t["muted"])
    more(p, gx, ny + 48 + len(D.devices[:10]) * 34 + 32, 10, D, st, t)

def scope(p, D, t, dark, st="Scope"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    mono = lambda px, b=False: font(st, px, b)
    status_line(p, M, M, D, t, st, mono(22, True), mono(T14))
    # one dotted 10x8 graticule, 30 s per division; download above centre, upload below (same scale)
    sx, sy, sw, sh = M, 112, W - 2 * M, 360
    box(p, (sx - 8, sy - 8, sw + 16, sh + 16), t["raised"], t["border"], 1, radius=6)
    box(p, (sx, sy, sw, sh), "#000000" if dark else "#FFFFFF")
    for i in range(1, 10): vline(p, sx + sw * i / 10, sy, sy + sh, t["text"], 1, .16, [1, 4])
    for j in range(1, 8): hline(p, sx, sx + sw, sy + sh * j / 8, t["text"], 1, .16, [1, 4])
    top = D.top; mid = sy + sh * .72; k = (mid - sy - 8) / top; bw = D.sw(sw)
    dn = [(D.X(sx, sw, i), mid - min(v, top) * k) for i, v in enumerate(D.dn_mean)]
    up = [(D.X(sx, sw, i), mid + min(v, top) * k) for i, v in enumerate(D.up_mean)]
    hline(p, sx, sx + sw, mid, t["text"], 1, .35)
    p.strokePath(trace(dn, D, bw, linear=True), pen(t["s1"], 1.5)); p.strokePath(trace(up, D, bw, linear=True), pen(t["s2"], 1.5, DASH))
    text(p, sx + 12, sy + 12, "1  download", mono(T12), t["s1"]); text(p, sx + 12, mid + 10, "2  upload, dashed", mono(T12), t["s2"])
    text(p, sx + sw - 12, sy + 12, "%s per division" % rate(top * sh / 8 / (mid - sy - 8)), mono(T12), t["muted"], "r")
    text(p, sx + sw - 12, sy + sh - 24, "%s, %d s per division" % (D.span_label(), D.win * 6), mono(T12), t["muted"], "r")
    # readouts: one row, neutral, numbers lead
    rd = [("Download", rate(D.now_down)), ("Upload", rate(D.now_up)), ("Busiest second", rate(D.max)), ("Packets per second", str(D.now_pk))]
    cw = (W - 2 * M - 3 * GAP) / 4
    for i, (lab, val) in enumerate(rd):
        x = M + i * (cw + GAP)
        box(p, (x, 496, cw, 80), t["surf"], t["border"], radius=4)
        text(p, x + 16, 506, lab, mono(T12), t["muted"]); text(p, x + 16, 530, val, mono(T24, True), t["text"])
    # busiest devices as a plain mono list
    for i, d in enumerate(D.busy()[:3]):
        x = M + i * (cw + GAP)
        text(p, x, 600, fit(d["name"], mono(T14), cw - 96), mono(T14), t["text"]); text(p, x + cw, 600, size(d["up"] + d["down"]), mono(T14), t["muted"], "r")
    text(p, M + 3 * (cw + GAP), 600, "%d devices" % len(D.devices), mono(T14), t["muted"])

def fiber(p, D, t, dark, st="Fiber"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    status_line(p, M, M, D, t, st)
    # a patch panel: one port per device, its link light, and a 4 px bar under it for its share of the data
    devs = D.busy()[:10]; n = len(devs) or 1
    px, py, pw, ph = M, 112, W - 2 * M, 96
    box(p, (px, py, pw, ph), t["raised"], t["border"], 1.5, radius=6)
    slot = (pw - 2 * PAD) / n; vmax = (devs[0]["up"] + devs[0]["down"] or 1) if devs else 1
    f = font(st, T12)
    for i, d in enumerate(devs):
        x = px + PAD + i * slot + slot / 2
        box(p, (x - 18, py + 14, 36, 24), t["bg"], t["border"], 1.5, radius=4)
        box(p, (x - 9, py + 21, 18, 10), t["border"], None, radius=2)
        on = d["state"] == "ACTIVE"
        p.setPen(Qt.NoPen); p.setBrush(C(t["s3"] if on else t["border"])); p.drawEllipse(QPointF(x + 24, py + 18), 3, 3); p.setBrush(Qt.NoBrush)
        text(p, x, py + 46, fit(d["name"], f, slot - 12), f, t["text"], "c")
        bw = slot - 32
        box(p, (x - bw / 2, py + 72, bw, 4), t["border"], radius=2)
        box(p, (x - bw / 2, py + 72, max(4, bw * (d["up"] + d["down"]) / vmax), 4), t["s1"], radius=2)
    more(p, px, py + ph + 8, n, D, st, t)
    cy = 248
    text(p, M, cy, "All devices together, %s" % D.span_label(), font(st, T14), t["muted"])
    text(p, W - M, cy - 4, "↓ %s   ↑ %s" % (rate(D.now_down), rate(D.now_up)), font(st, T18, True), t["text"], "r")
    mirror(p, (M + 72, cy + 40, W - 2 * M - 72, 300), D, t, dark, st, line=2.5, fill=.12)

def blueprint(p, D, t, dark, st="Blueprint"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink = t["text"]; FB = 712  # the sheet ends above the fold
    for k in range(0, W, 16): vline(p, k, 0, FB + 8, ink, .5, .06 if k % 80 else .12)
    for k in range(0, FB + 8, 16): hline(p, 0, W, k, ink, .5, .06 if k % 80 else .12)
    def label(x, y, s, f, col=ink, align="l"):  # knock the grid out behind text so it never strikes through
        fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
        lx = x - tw if align == "r" else x - tw / 2 if align == "c" else x
        p.fillRect(QRectF(lx - 6, y - 3, tw + 12, fm.height() + 6), C(t["bg"]))
        text(p, x, y, s, f, col, align)
    head = font(st, T14, True); body = font(st, T14)
    box(p, (M - 8, M - 8, W - 2 * M + 16, FB - M + 8), None, ink, 1.5)
    hd = font(st, 24, True)
    label(M + 16, M + 8, D.status(), hd)
    label(M + 16, M + 44, fit(D.detail(), body, W * .6), body)
    gx, gy, gw, gh = M + 96, 160, int(W * 0.5938), 272
    label(gx - 88, gy - 36, "Elevation: data received, %s" % D.span_label(), head)
    p.fillRect(QRectF(gx - 88, gy - 12, gw + 104, gh + 64), C(t["bg"]))
    mid = mirror(p, (gx, gy, gw, gh), D, t, dark, st, line=1.25, linear=True, fill=0, band=False, grid=False, labels=False, ink=ink, dn_col=ink)
    # hatch under the trace (6 px pitch), the drawing's one texture
    pts = [(D.X(gx, gw, i), mid - min(v, D.top) * (mid - gy) / D.top) for i, v in enumerate(D.dn_mean)]
    p.save(); p.setClipPath(close_to(trace(pts, D, D.sw(gw), linear=True), mid))
    for k in range(-gh, gw + gh, 6):
        p.setPen(pen(t["s1"], .8, a=.6)); p.drawLine(QPointF(gx + k, mid), QPointF(gx + k + gh, mid - gh))
    p.restore()
    label(gx - 8, gy - 8, rate(D.top), font(st, T12), t["muted"], "r")
    # dimension line under the drawing: the real window
    dy = gy + gh + 28
    hline(p, gx, gx + gw, dy, ink, .8); vline(p, gx, dy - 8, dy + 8, ink, .8); vline(p, gx + gw, dy - 8, dy + 8, ink, .8)
    for ax, sg in ((gx, 1), (gx + gw, -1)):
        a = QPainterPath(); a.moveTo(ax, dy); a.lineTo(ax + 10 * sg, dy - 4); a.lineTo(ax + 10 * sg, dy + 4); a.closeSubpath(); p.fillPath(a, C(ink))
    label(gx + gw / 2, dy - 9, "%d min" % D.win, font(st, T12), ink, "c")
    # schedule of devices, then the title block under it (never over the drawing)
    sx0, sy0, sw0 = gx + gw + 48, gy - 36, W - M - 16 - (gx + gw + 48)
    label(sx0, sy0, "Schedule of devices", head)
    sy0 += 28
    rows = D.busy()[:7]
    box(p, (sx0, sy0, sw0, 32 + 28 * len(rows)), t["bg"], ink, 1)
    text(p, sx0 + 12, sy0 + 8, "Device", font(st, T12, True), ink); text(p, sx0 + sw0 - 12, sy0 + 8, "Data", font(st, T12, True), ink, "r")
    for i, d in enumerate(rows):
        yy = sy0 + 32 + i * 28; hline(p, sx0, sx0 + sw0, yy, ink, .6)
        text(p, sx0 + 12, yy + 6, fit(d["name"], body, sw0 - 100), body, ink); text(p, sx0 + sw0 - 12, yy + 6, size(d["up"] + d["down"]), body, ink, "r")
    tx, ty, tw_, th_ = sx0, sy0 + 32 + 28 * len(rows) + 24, sw0, 112
    half = tw_ / 2
    box(p, (tx, ty, tw_, th_), t["bg"], ink, 2); hline(p, tx, tx + tw_, ty + 56, ink); vline(p, tx + half, ty, ty + th_, ink)
    for lab, val, x, y in (("Download now", rate(D.now_down), tx + 12, ty + 8), ("Upload now", rate(D.now_up), tx + half + 12, ty + 8),
                           ("Devices", str(len(D.devices)), tx + 12, ty + 64), ("Busiest second", rate(D.max), tx + half + 12, ty + 64)):
        text(p, x, y, lab, font(st, T12), t["muted"]); text(p, x, y + 20, val, font(st, T18, True), ink)

def studio(p, D, t, dark, st="Studio"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    status_line(p, M, M, D, t, st)
    # a meter bridge: big readouts over log-scale LED meters with labelled ticks and a peak-hold mark
    bridge = "#EFE9D8" if dark else t["surf"]; fi = "#1A1A1A"; fmu = "#55524A"
    box(p, (M, 112, W - 2 * M, 176), bridge, t["border"], radius=8)
    cw = (W - 2 * M - 2 * PAD - 2 * 40) / 3
    lo = 100.0
    for k, (lab, v, peak) in enumerate((("Receive", D.now_down, D.max), ("Send", D.now_up, D.up_peak))):
        mx, my = M + PAD + k * (cw + 40), 112 + PAD
        hi = nice(max(D.max, D.up_peak, 1000))
        pos = lambda b: max(0.0, min(1.0, math.log10(max(b, lo) / lo) / math.log10(hi / lo)))
        text(p, mx, my, lab, font(st, T14, True), fi); text(p, mx + cw, my - 4, rate(v), font(st, 32, True), fi, "r")
        segs = 32; sw_ = cw / segs
        for s in range(segs):
            box(p, (mx + s * sw_, my + 56, sw_ - 3, 16), t["accent"] if (s + .5) / segs < pos(v) else "#D6CFBC", radius=1)
        vline(p, mx + cw * pos(peak), my + 50, my + 78, fi, 2)
        dec = lo
        while dec <= hi:
            x = mx + cw * pos(dec)
            vline(p, x, my + 80, my + 86, fmu, 1)
            text(p, x, my + 90, size(dec).replace(".0", ""), font(st, T12), fmu, "c")
            dec *= 10
        text(p, mx, my + 112, "bar = now, line = busiest second", font(st, T12), fmu)
    bx = M + PAD + 2 * (cw + 40)
    text(p, bx, 112 + PAD, "Packets per second", font(st, T14, True), fi)
    text(p, bx, 112 + PAD + 24, str(D.now_pk), font(st, 40, True), fi)
    text(p, bx, 112 + PAD + 80, "right now", font(st, T14), fmu)
    # channels: one horizontal segmented bar per device, the top five
    text(p, M, 312, "Channels", font(st, T18, True), t["text"])
    devs = D.busy(); vmax = (devs[0]["up"] + devs[0]["down"] or 1) if devs else 1
    f = font(st, T14); segs = 40; sx = M + 240; sw = W - 2 * M - 240 - 120
    for i, d in enumerate(devs[:5]):
        y = 352 + i * 40
        text(p, M, y, fit(d["name"], f, 220), f, t["text"])
        lit = round(segs * (d["up"] + d["down"]) / vmax)
        for s in range(segs):
            box(p, (sx + s * sw / segs, y + 6, sw / segs - 3, 8), t["text"] if s < lit else t["raised"], radius=1, a=None)
        text(p, W - M, y, size(d["up"] + d["down"]), f, t["muted"], "r")
    more(p, M, 352 + 5 * 40 + 4, 5, D, st, t)

def swiss(p, D, t, dark, st="Swiss"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink, red = t["text"], t["accent"]
    col = (W - 2 * M - 11 * 24) / 12; gx = lambda c: M + c * (col + 24)
    hline(p, M, W - M, M, ink, 2)
    text(p, gx(0), M + 12, "Network", font(st, T14, True), ink)
    text(p, gx(3), M + 12, "Received now", font(st, T14), ink)
    text(p, gx(8), M + 12, "Status", font(st, T14), ink)
    v, u = rate(D.now_down).split(" ")
    fb = font(st, 96, True, ["Arial", "Segoe UI"]); w1 = text(p, gx(3) - 6, M + 32, v, fb, ink)
    asc = QFontMetricsF(fb).ascent(); fu = font(st, 28, True, ["Arial"])
    text(p, gx(3) + w1 + 4, M + 32 + asc - QFontMetricsF(fu).ascent(), u, fu, ink)
    fs = font(st, T24, True); f14 = font(st, T14); sw_ = gx(12) - 24 - gx(8)
    text(p, gx(8), M + 36, D.status(), fs, ink)
    lines = [a["text"] for a in D.warn[:3]] or [D.detail()]
    for i, s in enumerate(lines):
        text(p, gx(8), M + 74 + i * 22, fit(s, f14, sw_), f14, ink)
    box(p, (M, 196, W - 2 * M, 8), red)  # red appears once
    # small multiples: the three real series on one row, 3 px / 1 px, the same 5 min axis
    series = (("Download", D.dn_mean, rate(D.now_down), 3), ("Upload", D.up_mean, rate(D.now_up), 1), ("Packets per second", D.pk_mean, str(D.now_pk), 1))
    for i, (lab, vals, now, lw) in enumerate(series):
        x0, x1 = gx(i * 4), gx(i * 4 + 3) + col
        text(p, x0, 228, lab, font(st, T14, True), ink); text(p, x1, 228, now, font(st, T14), ink, "r")
        vm = nice(max(vals + [1]) * 1.1)
        pts = [(D.X(x0, x1 - x0, k), 356 - min(vv, vm) / vm * 96) for k, vv in enumerate(vals)]
        p.strokePath(trace(pts, D, D.sw(x1 - x0), linear=True), pen(ink, lw, DASH if lab == "Upload" else None)); hline(p, x0, x1, 356, ink, 2)
        text(p, x0, 364, D.span_label(), font(st, T12), t["muted"]); text(p, x1, 364, "top %s" % (rate(vm) if lab != "Packets per second" else int(vm)), font(st, T12), t["muted"], "r")
    # devices: a typographic list, rule above each row, no props
    text(p, gx(0), 424, "Devices", font(st, T14, True), ink)
    for i, d in enumerate(D.busy()[:8]):
        c = 3 + (i % 2) * 5; r = 424 + (i // 2) * 56
        hline(p, gx(c), gx(c + 3) + col, r, ink, 1)
        text(p, gx(c), r + 10, fit(d["name"], font(st, T18, True), gx(c + 3) + col - gx(c) - 96), font(st, T18, True), ink)
        text(p, gx(c + 3) + col, r + 12, size(d["up"] + d["down"]), font(st, T14), ink, "r")
    more(p, gx(3), 424 + 4 * 56 + 4, 8, D, st, t)

def root(p, D, t, dark, st="Root"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    f = font(st, 13); fb = font(st, 13, True); fm = QFontMetricsF(f)
    ch = fm.horizontalAdvance("M"); lh = 20; green = t["accent"]
    def pane(x, y, w, h, title):
        box(p, (x, y, w, h), None, t["border"], 1)
        tw = fm.horizontalAdvance(" %s " % title)
        box(p, (x + 12, y - 9, tw, 18), t["bg"]); text(p, x + 12, y - 9, " %s " % title, fb, green)
    L, R_, TOP, MID, BOT = 16, W - 16, 24, 412, 676
    PW = int(W * 0.6094)
    pane(L, TOP, PW, MID - TOP - 16, "traffic")
    pane(L + PW + 16, TOP, R_ - L - PW - 16, MID - TOP - 16, "devices")
    pane(L, MID, PW, BOT - MID, "events")
    pane(L + PW + 16, MID, R_ - L - PW - 16, BOT - MID, "protocols")
    # the status, as the shell would print it
    text(p, L + 16, TOP + 18, "$ status", f, t["muted"])
    text(p, L + 16 + 9 * ch, TOP + 18, D.status() + ("" if not D.warn else ": " + D.warn[0]["text"]), fb, t["text"])
    # braille graph on the 5 min axis, 2 columns x 4 dots per cell; empty until data exists
    cols_n = int((PW - 32) / ch); rows_n = 12; n2 = cols_n * 2
    vals = []
    for i in range(n2):
        b = int(i * D.slots / n2) - (D.slots - D.nb)
        vals.append(D.dn_mean[b] if b >= 0 else None)
    grid = [[0] * cols_n for _ in range(rows_n)]
    for i, v in enumerate(vals):
        if v is None: continue
        cx, dx = divmod(i, 2)
        for k in range(max(1, int(round(min(v, D.top) / D.top * rows_n * 4)))):
            r = rows_n - 1 - k // 4; dy = k % 4
            grid[r][cx] |= ((0x40, 0x04, 0x02, 0x01) if dx == 0 else (0x80, 0x20, 0x10, 0x08))[dy]
    fbr = font(st, 13, families=["Cascadia Mono", "Segoe UI Symbol", "Consolas"])
    gy = TOP + 52
    for r in range(rows_n):
        text(p, L + 16, gy + r * 17, "".join(chr(0x2800 + b) for b in grid[r]), fbr, t["s1"])
    yb = gy + rows_n * 17 + 12
    text(p, L + 16, yb, "rx %-12s tx %-12s max %s" % (rate(D.now_down), rate(D.now_up), rate(D.max)), f, t["text"])
    text(p, L + 16, yb + lh, "data received, 5 s a column, %s, top %s" % (D.span_label(), rate(D.top)), f, t["text"])
    # devices: one line each, htop bar
    x0 = L + PW + 32; nb = 14; busy = D.busy(); vmax2 = (busy[0]["up"] + busy[0]["down"] or 1) if busy else 1
    for i, d in enumerate(busy[:8]):
        y = TOP + 20 + i * 2 * lh
        n = int(round((d["up"] + d["down"]) / vmax2 * nb))
        text(p, x0, y, fit(d["name"], f, R_ - x0 - 16), f, t["text"])
        text(p, x0, y + lh, "[", f, t["muted"]); text(p, x0 + ch, y + lh, "|" * n, f, t["s1"])
        text(p, x0 + ch * (1 + nb), y + lh, "]", f, t["muted"]); text(p, R_ - 16, y + lh, size(d["up"] + d["down"]), f, t["text"], "r")
    for i, a in enumerate(D.alerts[-11:]):
        warn = a["sev"] != "INFO"
        text(p, L + 16, MID + 20 + i * lh, "warn" if warn else "info", fb if warn else f, t["text"] if warn else t["muted"])
        text(p, L + 16 + 6 * ch, MID + 20 + i * lh, fit(a["text"], f, PW - 32 - 6 * ch), f, t["text"])
    for i, (n_, b) in enumerate(D.protocols[:11]):
        text(p, x0, MID + 20 + i * lh, "%-6s" % n_, f, t["text"]); text(p, R_ - 16, MID + 20 + i * lh, size(b), f, t["text"], "r")
    by = BOT + 12
    box(p, (0, by, W, 28), green); p.fillRect(QRectF(0, by, W, 28), C(t["bg"], .6))
    text(p, 12, by + 4, "[mw] 0:dashboard*  1:devices  2:alerts  3:map", fb, t["text"])
    text(p, W - 12, by + 4, "%d devices" % len(D.devices), fb, t["text"], "r")

def phosphor(p, D, t, dark, st="Phosphor"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink, dim = t["text"], t["muted"]
    f = font(st, T14); fb = font(st, T14, True)
    status_line(p, M, M, D, t, st, font(st, T24, True), f, dot=False)
    # one beam: a full-width trace on a dotted graticule, a pen line on paper in light
    sx, sy, sw, sh = M, 120, W - 2 * M, 260
    for k in range(1, 10): vline(p, sx + sw * k / 10, sy, sy + sh, dim, 1, .35, [1, 6])
    for k in range(1, 4): hline(p, sx, sx + sw, sy + sh * k / 4, dim, 1, .35, [1, 6])
    bw = D.sw(sw)
    pts = [(D.X(sx, sw, i), sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.dn_mean)]
    p.strokePath(trace(pts, D, bw), pen(ink if dark else t["s1"], 1.5))
    ups = [(D.X(sx, sw, i), sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.up_mean)]
    p.strokePath(trace(ups, D, bw), pen(dim if dark else t["s2"], 1.25, DASH))
    text(p, sx, sy + sh + 8, "RECEIVED, SOLID   SENT, DASHED   " + D.span_label().upper(), font(st, T12), dim)
    text(p, sx + sw, sy - 22, "FULL SCALE " + rate(D.top).upper(), font(st, T12), dim, "r")
    # readout: label column, values lead, right-aligned; devices beside it
    y = 432
    for i, (lab, val) in enumerate((("RECEIVING", rate(D.now_down)), ("SENDING", rate(D.now_up)), ("BUSIEST SECOND", rate(D.max)), ("PACKETS / S", str(D.now_pk)))):
        text(p, M, y + i * 30, lab, f, dim); text(p, M + int(W * 0.3125), y + i * 30, val.upper(), fb, ink, "r")
    for i, d in enumerate(D.busy()[:7]):
        text(p, int(W * 0.4375), y + i * 30, fit(d["name"], f, W - M - int(W * 0.4375) - 120), f, ink if i == 0 else dim)
        text(p, W - M, y + i * 30, size(d["up"] + d["down"]), f, ink if i == 0 else dim, "r")


# ---- Devices: one row form per style (the list is a real, selectable list; this only paints a row)
ROW_MAX = 1320
ROW_H = dict(Sleek=68, Signal=44, Atlas=34, Scope=34, Fiber=56, Blueprint=30, Studio=48, Swiss=60, Root=42, Phosphor=30)


def _row_bg(p, r, t, i, sel, radius=0, stripe=False):
    if sel:
        box(p, r, C(t["accent"], .16), t["accent"], 1, radius=radius)
    elif stripe and i % 2 == 0:
        box(p, r, t["surf"], radius=radius)


def paint_device_row(p, r, d, i, vmax, sel):
    """d: the core's row words (name, cls, ip, status, last, ...) plus up/down/active. r: QRectF."""
    k = STATE["style"] or "Sleek"; t = tokens(); dark = STATE["dark"]
    r = QRectF(r.x(), r.y(), min(r.width(), ROW_MAX), r.height())  # a row the eye can follow
    p.save(); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    try:
        ROWS[k](p, r, d, i, max(vmax, 1), sel, t, dark, k)
    finally:
        p.restore()


def _tot(d):
    return d.get("v", d["up"] + d["down"])  # v: the view's own measure (Websites: times contacted)

def _big(d):
    return d.get("big") or size(_tot(d))

def _pair(d):
    return d.get("pair") or (size(d["down"]), size(d["up"]))

def _share(d, vmax):
    """Bar length: linear share of the biggest row (round 7: a root scale read as a lie); each form draws a minimum stub."""
    return _tot(d) / vmax if _tot(d) else 0

def _exc(d):
    """State only when it is news (offline, saved, heard about); an online device says nothing."""
    return "" if d["active"] else d["status"].lstrip("●◌○◉• ")


def _sleek_row(p, r, d, i, vmax, sel, t, dark, st):
    x, y, w, h = r.x() + 8, r.y() + 4, r.width() - 16, r.height() - 8
    box(p, (x, y, w, h), t["surf"], t["accent"] if sel else (t["border"] if dark else None), 1.5 if sel else 1, radius=10)
    fn, f = font(st, 15, True), font(st, 13)
    text(p, x + 20, y + 12, fit(d["name"], fn, w * .38), fn, t["text"])
    text(p, x + 20, y + 34, fit("%s  ·  %s" % (d["cls"], d["ip"]), f, w * .38), f, t["muted"])
    if _exc(d):
        text(p, x + w * .45, y + h / 2 - 9, _exc(d), f, t["warn"])
    bx, bw = x + w * .62, w * .26
    box(p, (bx, y + h / 2 - 3, bw, 6), t["border"], radius=3); box(p, (bx, y + h / 2 - 3, max(6, bw * _share(d, vmax)), 6), t["s1"], radius=3)
    text(p, x + w - 20, y + h / 2 - 9, _big(d), f, t["text"], "r")

def _signal_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel, stripe=True)
    x, y, w = r.x() + 16, r.y() + 10, r.width() - 32
    fr, fv = font(st, T18, True), font(st, T18)
    if d.get("ranked"):
        text(p, x, y, "%02d" % (i + 1), fr, t["accent"] if dark else t["s1"])
    text(p, x + 48, y, fit(d["name"], fr, w * .34), fr, t["text"])
    text(p, x + w * .42, y, fit(_exc(d) or d["cls"], fv, w * .13), fv, t["warn"] if _exc(d) else t["muted"])
    text(p, x + w * .56, y, fit(d["ip"], fv, w * .14), fv, t["muted"])
    a, b = _pair(d)
    text(p, x + w * .84, y, a, fv, t["text"], "r")
    text(p, x + w, y, b, fv, t["text"], "r")

def _atlas_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel)
    f = font(st, T14, families=["Sitka Text", "Georgia"]); fs = font(st, T12, families=["Segoe UI Variable Text", "Segoe UI"])
    fm = QFontMetricsF(f)
    x, y, w = r.x() + 16, r.y() + 8, r.width() - 32
    v = _big(d); right = "%s     %s" % (d["ip"], v)
    a = text(p, x, y, fit(d["name"], f, w * .45), f, t["text"])
    text(p, x + a + 8, y + 2, d["cls"].lower(), fs, t["muted"])
    a += 8 + QFontMetricsF(fs).horizontalAdvance(d["cls"].lower())
    b = fm.horizontalAdvance(right); dots = ""
    while fm.horizontalAdvance(dots + " .") < w - a - b - 16: dots += " ."
    text(p, x + a + 4, y, dots, f, t["muted"]); text(p, x + w, y, right, f, t["text"], "r")

def _scope_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel)
    f = font(st, 13); x, y, w = r.x() + 16, r.y() + 9, r.width() - 32
    text(p, x, y, fit(d["name"], f, w * .34), f, t["text"])
    text(p, x + w * .38, y, fit(d["ip"], f, w * .14), f, t["muted"])
    lx, lw = x + w * .55, w * .25  # level: dotted track, solid level
    hline(p, lx, lx + lw, y + 8, t["text"], 1, .25, [1, 3]); hline(p, lx, lx + max(3, lw * _share(d, vmax)), y + 8, t["s1"], 3)
    text(p, x + w, y, _big(d), f, t["text"], "r")
    hline(p, r.x(), r.right(), r.bottom() - .5, t["text"], 1, .08, [1, 4])

def _fiber_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel, radius=6)
    x, y, w, h = r.x() + 16, r.y(), r.width() - 32, r.height()
    box(p, (x, y + 14, 36, 24), t["raised"], t["border"], 1.5, radius=4); box(p, (x + 9, y + 21, 18, 10), t["border"], radius=2)
    p.setPen(Qt.NoPen); p.setBrush(C(t["s3"] if d["active"] else t["border"])); p.drawEllipse(QPointF(x + 42, y + 18), 3, 3); p.setBrush(Qt.NoBrush)
    fn, f = font(st, 14, True), font(st, 12)
    text(p, x + 56, y + 10, fit(d["name"], fn, w * .32), fn, t["text"])
    text(p, x + 56, y + 30, fit(_exc(d) or d["cls"], f, w * .3), f, t["warn"] if _exc(d) else t["muted"])
    text(p, x + w * .42, y + 19, fit(d["ip"], f, w * .14), f, t["text"])
    bx, bw = x + w * .6, w * .28
    box(p, (bx, y + h / 2 - 2, bw, 4), t["border"], radius=2); box(p, (bx, y + h / 2 - 2, max(4, bw * _share(d, vmax)), 4), t["s1"], radius=2)
    text(p, x + w, y + 19, _big(d), f, t["text"], "r")

def _blueprint_row(p, r, d, i, vmax, sel, t, dark, st):
    ink = t["text"]; _row_bg(p, r, t, i, sel)
    x, y, w = r.x() + 8, r.y(), r.width() - 16
    f = font(st, T14)
    cols = (0, .34, .56, .76, 1)
    hline(p, x, x + w, y + r.height() - .5, ink, .6)
    for c in cols: vline(p, x + w * c, y, y + r.height(), ink, .6)
    for c, s, al in ((0, d["name"], "l"), (.34, d["cls"], "l"), (.56, d["ip"], "l"), (1, _big(d), "r")):
        xx = x + w * c + (10 if al == "l" else -10)
        text(p, xx, y + 6, fit(s, f, w * .2 if c else w * .32), f, ink, al)

def _studio_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel)
    f = font(st, T14); x, y, w = r.x() + 16, r.y() + 7, r.width() - 32
    text(p, x, y, fit(d["name"], f, 200), f, t["text"])
    text(p, x, y + 19, fit(_exc(d) or "%s, %s" % (d["cls"], d["ip"]), font(st, T12), 200), font(st, T12), t["warn"] if _exc(d) else t["muted"])
    segs = 60; sx = x + 220; sw = w - 220 - 110; lit = max(1, round(segs * _share(d, vmax))) if _tot(d) else 0
    for s in range(segs):
        box(p, (sx + s * sw / segs, y + 6, sw / segs - 3, 8), t["text"] if s < lit else t["raised"], radius=1)
    text(p, x + w, y, _big(d), f, t["muted"], "r")

def _swiss_row(p, r, d, i, vmax, sel, t, dark, st):
    ink = t["text"]; _row_bg(p, r, t, i, sel)
    x, y, w = r.x() + 16, r.y(), r.width() - 32
    hline(p, x, x + w, y + 1, ink, 1)
    fb, f = font(st, T18, True), font(st, T14)
    text(p, x, y + 10, fit(d["name"], fb, w * .5), fb, ink)
    text(p, x, y + 34, fit("%s, %s" % (d["cls"], d["ip"]), f, w * .5), f, t["muted"])
    if _exc(d):
        text(p, x + w * .6, y + 12, _exc(d), f, ink)
    text(p, x + w, y + 12, _big(d), f, ink, "r")

def _root_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel)
    f = font(st, 13); fm = QFontMetricsF(f); ch = fm.horizontalAdvance("M")
    x, y, w = r.x() + 12, r.y() + 2, r.width() - 24
    text(p, x, y, fit(d["name"], f, w * .5), f, t["text"]); text(p, x + w, y, fit(d["ip"], f, w * .45), f, t["muted"], "r")
    nb = 30; n = max(1, int(round(_share(d, vmax) * nb))) if _tot(d) else 0
    text(p, x, y + 19, "[", f, t["muted"]); text(p, x + ch, y + 19, "|" * n, f, t["s1"]); text(p, x + ch * (1 + nb), y + 19, "]", f, t["muted"])
    text(p, x + ch * (3 + nb), y + 19, _big(d), f, t["text"])
    if _exc(d):
        text(p, x + w, y + 19, _exc(d).lower(), f, t["muted"], "r")

def _phosphor_row(p, r, d, i, vmax, sel, t, dark, st):
    _row_bg(p, r, t, i, sel)
    f = font(st, T14); x, y, w = r.x() + 16, r.y() + 7, r.width() - 32
    col = t["text"] if d["active"] else t["muted"]
    text(p, x, y, fit(d["name"].upper(), f, w * .4), f, col)
    text(p, x + w * .45, y, fit(d["ip"].upper(), f, w * .19), f, col)
    text(p, x + w * .66, y, fit((_exc(d) or d["cls"]).upper(), f, w * .2), f, col)
    text(p, x + w, y, _big(d).upper(), f, col, "r")


ROWS = dict(Sleek=_sleek_row, Signal=_signal_row, Atlas=_atlas_row, Scope=_scope_row, Fiber=_fiber_row,
            Blueprint=_blueprint_row, Studio=_studio_row, Swiss=_swiss_row, Root=_root_row, Phosphor=_phosphor_row)


COLS = dict(Signal=((.42, "Kind", "l"), (.56, "Address", "l"), (.84, "Received", "r"), (1, "Sent", "r")),
            Blueprint=((0, "Device", "l"), (.34, "Kind", "l"), (.56, "Address", "l"), (1, "Data", "r")),
            Root=())  # Root's sizes sit after each bar, already labelled by the bar


def paint_list_cols(p, w, h, words=None):
    """A muted column line above the rows, so every number says what it is."""
    k = STATE["style"] or "Sleek"; t = tokens(); f = font(k, T12)
    p.save(); p.setRenderHint(QPainter.TextAntialiasing)
    try:
        p.fillRect(QRectF(0, 0, w, h), C(t["bg"])); w = min(w, ROW_MAX)
        x0, ww = (16, w - 32) if k == "Signal" else (8 + 10, w - 16 - 20) if k == "Blueprint" else (16, w - 32)
        for c, lab, al in COLS.get(k, ((1, "Data moved", "r"),)):
            lab = (words or {}).get(lab, lab)
            text(p, x0 + ww * c - (8 if k == "Blueprint" and al == "r" else 0), 4, T_(lab), f, t["muted"], al)
    finally:
        p.restore()


def paint_list_head(p, w, h, title, detail, warn=False):
    """A list page's headline in the style's own voice (the Dashboard's status line, smaller)."""
    k = STATE["style"] or "Sleek"; t = tokens()
    p.save(); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    try:
        p.fillRect(QRectF(0, 0, w, h), C(t["bg"]))
        if k == "Root":
            f = font(k, 13); fb = font(k, 13, True)
            text(p, 16, 14, "$ " + title.lower(), fb, t["accent"]); text(p, 16, 36, "# " + detail, f, t["muted"])
        elif k == "Swiss":
            hline(p, 16, w - 16, 12, t["text"], 2)
            ft, fd = font(k, T24, True), font(k, T14)
            tw = text(p, 16, 24, title, ft, t["text"])
            if QFontMetricsF(fd).horizontalAdvance(detail) < w - tw - 64:
                text(p, w - 16, 30, detail, fd, t["text"], "r")
            else:  # a long detail goes under the title, never over it
                text(p, 16, 58, fit(detail, fd, w - 32), fd, t["text"])
        elif k == "Blueprint":
            box(p, (8, 8, w - 16, h - 12), None, t["text"], 1.5)
            text(p, 24, 18, title, font(k, T18 + 2, True), t["text"]); text(p, 24, 46, detail, font(k, T14), t["text"])
        elif k == "Phosphor":
            text(p, 16, 14, title, font(k, T24, True), t["text"]); text(p, 16, 48, detail, font(k, T14), t["muted"])
        else:
            fam = ["Sitka Heading", "Sitka Text", "Georgia"] if k == "Atlas" else None
            f = font(k, 24, True, fam); x = 16
            p.setPen(Qt.NoPen); p.setBrush(C(t["warn"] if warn else t["good"]))
            p.drawEllipse(QPointF(x + 6, 14 + QFontMetricsF(f).ascent() * .62), 6, 6); p.setBrush(Qt.NoBrush)
            text(p, x + 22, 14, title, f, t["text"]); text(p, x + 22, 50, detail, font(k, 15, families=fam), t["text"])
    finally:
        p.restore()


# ---- Alerts: one row form per style. Severity is always a word or a mark, never colour alone.
ALERT_H = dict(Sleek=72, Signal=44, Atlas=48, Scope=34, Fiber=56, Blueprint=32, Studio=48, Swiss=72, Root=24, Phosphor=30)
SEV_WORD = {"DANGER": "Danger", "CRITICAL": "Danger", "HIGH": "Danger", "WARNING": "Warning", "INFO": "Info",
            # Health's statuses, short enough for every form's severity slot
            "Needs attention": "Attention", "Degraded": "Degraded", "Healthy": "OK", "Partly checked": "Partly",
            "Unknown": "Not checked"}
DANGERS, WARNS = ("Danger", "Attention"), ("Warning", "Degraded")
SEV_MARK = {"Danger": "‼", "Warning": "⚠", "Info": "ℹ", "Attention": "‼", "Degraded": "⚠", "OK": "✓",
            "Not checked": "?", "Partly": "◐"}
QUIET = ("Info", "OK", "Not checked", "Partly")  # Health reuses the alert forms: only problems are loud


def _sev(a):
    return SEV_WORD.get(a["sev"], a["sev"].title())


def _sev_col(t, a):
    s = _sev(a)
    return t["danger"] if s in DANGERS else t["warn"] if s in WARNS else t["muted"]


def paint_alert_row(p, r, a, i, sel):
    """a: the core's alert words (sev, when, reason, who, conf, count, status, ack)."""
    k = STATE["style"] or "Sleek"; t = tokens(); dark = STATE["dark"]
    r = QRectF(r.x(), r.y(), min(r.width(), ROW_MAX), r.height())
    p.save(); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    try:
        ink = t["muted"] if a["ack"] or _sev(a) in QUIET else t["text"]  # only what needs attention is loud
        ARows[k](p, r, a, i, sel, t, dark, k, ink)
    finally:
        p.restore()


def _meta(a):
    return "  ·  ".join(x for x in (a["who"], a["when"], "%d times" % a["count"] if a["count"] > 1 else "") if x)


def _a_sleek(p, r, a, i, sel, t, dark, st, ink):
    x, y, w, h = r.x() + 8, r.y() + 4, r.width() - 16, r.height() - 8
    box(p, (x, y, w, h), t["surf"], t["accent"] if sel else (t["border"] if dark else None), 1.5 if sel else 1, radius=10)
    box(p, (x, y + 10, 4, h - 20), _sev_col(t, a), radius=2)
    fb, f = font(st, 15, True), font(st, 13)
    text(p, x + 20, y + 12, _sev(a), font(st, 12, True), _sev_col(t, a))
    text(p, x + 96, y + 10, fit(a["reason"], fb, w * .62), fb, ink)
    text(p, x + 96, y + 34, fit(_meta(a), f, w * .62), f, t["muted"])
    if a["ack"]:  # "New" on every row says nothing; only "seen" is news
        text(p, x + w - 20, y + 12, a["status"], f, t["muted"] if a["ack"] else ink, "r")

def _a_signal(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel, stripe=True)
    x, y, w = r.x() + 16, r.y() + 10, r.width() - 32
    fr, fv = font(st, T18, True), font(st, T18)
    text(p, x, y, a["when"], fv, t["accent"] if dark else t["s1"])
    text(p, x + 96, y, fit(a["reason"], fr, w * .5), fr, ink)
    text(p, x + w * .62, y, fit(a["who"], fv, w * .2), fv, t["muted"])
    text(p, x + w, y, ("%s %s" % (SEV_MARK.get(_sev(a), ""), _sev(a))).upper() if not a["ack"] else "SEEN", fv, _sev_col(t, a) if not a["ack"] else t["muted"], "r")

def _a_atlas(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel)
    fs = font(st, T18, families=["Sitka Text", "Georgia"]); f = font(st, T12, families=["Segoe UI Variable Text", "Segoe UI"])
    x, y, w = r.x() + 16, r.y() + 6, r.width() - 32
    text(p, x, y + 2, SEV_MARK.get(_sev(a), "·"), fs, _sev_col(t, a))
    text(p, x + 28, y, fit(a["reason"], fs, w - 140), fs, ink)
    text(p, x + 28, y + 24, ("%s. " % _sev(a)) + _meta(a), f, t["muted"])
    text(p, x + w, y + 4, a["when"], font(st, T14, families=["Sitka Text", "Georgia"]), t["muted"], "r")

def _a_scope(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel)
    f = font(st, 13); x, y, w = r.x() + 16, r.y() + 9, r.width() - 32
    tag = {"Danger": "DANGER", "Warning": "WARN", "Info": "info", "Attention": "ATTN", "Degraded": "WARN",
           "OK": "ok"}.get(_sev(a), _sev(a).lower())
    text(p, x, y, tag, f, _sev_col(t, a) if not a["ack"] else t["muted"])
    text(p, x + 72, y, a["when"], f, t["muted"])
    text(p, x + 158, y, fit(a["reason"], f, w * .55), f, ink)
    text(p, x + w, y, fit(a["who"] + ("  x%d" % a["count"] if a["count"] > 1 else ""), f, w * .25), f, t["muted"], "r")
    hline(p, r.x(), r.right(), r.bottom() - .5, t["text"], 1, .08, [1, 4])

def _a_fiber(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel, radius=6)
    x, y, w = r.x() + 16, r.y(), r.width() - 32
    on = not a["ack"]
    p.setPen(pen(t["border"], 1.5)); p.setBrush(C(_sev_col(t, a) if on else t["raised"])); p.drawEllipse(QPointF(x + 8, y + 20), 6, 6); p.setBrush(Qt.NoBrush)
    fn, f = font(st, 14, True), font(st, 12)
    text(p, x + 28, y + 10, fit(a["reason"], fn, w * .66), fn, ink)
    text(p, x + 28, y + 30, "%s  ·  %s" % (_sev(a), _meta(a)), f, t["muted"])
    if a["ack"]:  # "New" on every row says nothing; only "seen" is news
        text(p, x + w, y + 19, a["status"], f, t["muted"], "r")

def _a_blueprint(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel); line = t["text"]
    x, y, w = r.x() + 8, r.y(), r.width() - 16; f = font(st, T14)
    cols = (0, .1, .2, .74, 1)
    hline(p, x, x + w, y + r.height() - .5, line, .6)
    for c in cols: vline(p, x + w * c, y, y + r.height(), line, .6)
    text(p, x + 10, y + 7, _sev(a), f, ink); text(p, x + w * .1 + 10, y + 7, a["when"], f, ink)
    text(p, x + w * .2 + 10, y + 7, fit(a["reason"], f, w * .52), f, ink); text(p, x + w * .74 + 10, y + 7, fit(a["who"], f, w * .24), f, ink)

def _a_studio(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel)
    x, y, w = r.x() + 16, r.y() + 7, r.width() - 32
    lit = not a["ack"] and _sev(a) not in QUIET  # a clip light lights for news only, until seen
    box(p, (x, y + 4, 22, 12), _sev_col(t, a) if lit else t["raised"], t["border"], radius=2)
    f = font(st, T14); fs = font(st, T12)
    text(p, x + 36, y, fit(a["reason"], f, w * .7), f, ink)
    text(p, x + 36, y + 19, "%s  ·  %s" % (_sev(a), _meta(a)), fs, t["muted"])
    text(p, x + w, y, a["when"], f, t["muted"], "r")

def _a_swiss(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel)
    x, y, w = r.x() + 16, r.y(), r.width() - 32
    hline(p, x, x + w, y + 1, t["text"], 2 if _sev(a) in DANGERS else 1)
    text(p, x, y + 12, _sev(a), font(st, T14, True), t["text"])
    text(p, x + 120, y + 10, fit(a["reason"], font(st, T18, True), w - 240), font(st, T18, True), ink)
    text(p, x + 120, y + 36, fit(_meta(a), font(st, T14), w - 240), font(st, T14), t["muted"])
    if a["ack"]:  # "New" on every row says nothing; only "seen" is news
        text(p, x + w, y + 12, a["status"], font(st, T14), t["muted"], "r")

def _a_root(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel)
    f = font(st, 13); x, y = r.x() + 12, r.y() + 3; ch = QFontMetricsF(f).horizontalAdvance("M")
    lv = {"Danger": "crit", "Warning": "warn", "Attention": "attn", "Degraded": "warn", "OK": "ok",
          "Not checked": "----"}.get(_sev(a), "info")
    text(p, x, y, a["when"], f, t["muted"])
    text(p, x + 10 * ch, y, lv, font(st, 13, True) if lv != "info" else f, ink if lv != "info" else t["muted"])
    text(p, x + 16 * ch, y, fit("%s (%s)%s" % (a["reason"], a["who"], " x%d" % a["count"] if a["count"] > 1 else ""), f, r.width() - 20 * ch), f, ink)

def _a_phosphor(p, r, a, i, sel, t, dark, st, ink):
    _row_bg(p, r, t, i, sel)
    f = font(st, T14); x, y, w = r.x() + 16, r.y() + 7, r.width() - 32
    text(p, x, y, _sev(a).upper(), font(st, T14, True) if not a["ack"] else f, ink)
    text(p, x + 120, y, a["when"], f, t["muted"])
    text(p, x + 220, y, fit(a["reason"], f, w - 220 - 200), f, ink)
    text(p, x + w, y, fit(a["who"].upper(), f, 190), f, t["muted"], "r")


ARows = dict(Sleek=_a_sleek, Signal=_a_signal, Atlas=_a_atlas, Scope=_a_scope, Fiber=_a_fiber, Blueprint=_a_blueprint,
             Studio=_a_studio, Swiss=_a_swiss, Root=_a_root, Phosphor=_a_phosphor)


# ---- the map: one node form per style; the router in the middle; lines dashed (logical, inferred) --------
def _node(p, k, x, y, n, t, sel):
    """n: label, letter (H/M/L/?), hollow (offline), alert. Returns the label's left x."""
    col = t["muted"] if n["hollow"] else t["text"]  # round 8: normal nodes in neutral ink; colour is for news
    fill = None if n["hollow"] else col
    ring = t["accent"] if sel else None
    if k in ("Root", "Phosphor"):
        return x - 4  # text-only: the name is the node
    if k in ("Signal", "Swiss"):
        box(p, (x - 7, y - 7, 14, 14), t["text"] if k == "Swiss" and not n["hollow"] else fill, col, 1.5)
    elif k == "Fiber":
        box(p, (x - 9, y - 6, 18, 12), t["raised"], t["muted"], 1.5, radius=3)
        p.setPen(Qt.NoPen); p.setBrush(C(t["s3"] if not n["hollow"] else t["border"]))
        p.drawEllipse(QPointF(x + 12, y - 6), 2.5, 2.5); p.setBrush(Qt.NoBrush)
    elif k == "Scope":
        p.setPen(pen(col, 1.5)); p.drawLine(QPointF(x - 8, y), QPointF(x + 8, y)); p.drawLine(QPointF(x, y - 8), QPointF(x, y + 8))
    elif k == "Studio":  # a fader cap
        box(p, (x - 8, y - 5, 16, 10), fill or t["raised"], col, 1.5, radius=2); hline(p, x - 5, x + 5, y, t["bg"], 1.5)
    else:  # Sleek, Atlas (ring), Blueprint (hollow, thin)
        p.setPen(pen(col, 1 if k == "Blueprint" else 2))
        p.setBrush(Qt.NoBrush if k in ("Atlas", "Blueprint") or n["hollow"] else C(col))
        p.drawEllipse(QPointF(x, y), 8, 8); p.setBrush(Qt.NoBrush)
        if k in ("Atlas", "Blueprint") and not n["hollow"]:  # hollow means offline, nothing else
            p.setPen(Qt.NoPen); p.setBrush(C(col)); p.drawEllipse(QPointF(x, y), 3.5, 3.5); p.setBrush(Qt.NoBrush)
    if n["alert"]:
        p.setPen(pen(t["danger"] if "danger" in t else t["s2"], 2)); p.drawEllipse(QPointF(x, y), 14, 14)
    if ring:
        p.setPen(pen(ring, 1.5, [2, 2])); p.drawEllipse(QPointF(x, y), 17, 17)
    return x + (22 if n["alert"] else 14)


def paint_map(p, w, h, nodes, centre, radius, sel_key):
    """nodes: [{key, x, y, label, letter, hollow, alert}] in widget pixels; centre: the router."""
    k = STATE["style"] or "Sleek"; t = tokens(); dark = STATE["dark"]
    p.save(); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    try:
        p.fillRect(QRectF(0, 0, w, h), C(t["bg"]))
        cx, cy = centre
        mono = k in ("Root", "Phosphor", "Scope")
        f = font(k, T12 if not mono else 12, families=["Sitka Text", "Georgia"] if k == "Atlas" else None)
        if k == "Blueprint":  # a drawing: grid and a dimensioned ring
            for gx in range(0, int(w), 24): vline(p, gx, 0, h, t["text"], .5, .08)
            for gy in range(0, int(h), 24): hline(p, 0, w, gy, t["text"], .5, .08)
        for n in nodes:  # logical links: dashed, we know they use the router, not the path
            p.setPen(pen(t["border"] if not dark else t["muted"], 1, [5, 4], .7))
            p.drawLine(QPointF(cx, cy), QPointF(n["x"], n["y"]))
        for n in nodes:
            lx = _node(p, k, n["x"], n["y"], n, t, n["key"] == sel_key)
            lab = n["label"]
            if k == "Root":
                lab = "[%s] %s" % (n["letter"], lab.lower())
            elif k == "Phosphor":
                lab = "+ " + lab.upper() + " " + n["letter"]
            else:
                lab = lab + "  " + n["letter"]  # how sure it is real, in every style (the legend says so)
            if n["alert"]:
                lab += "  · " + T_("open alert")
            col = t["danger"] if n["alert"] else t["muted"] if n["hollow"] else t["text"]
            left = n["x"] < cx - 4  # names point away from the router, so they never cross its spokes
            lx = (2 * n["x"] - lx) if left else lx
            text(p, lx, n["y"] - QFontMetricsF(f).height() / 2, fit(lab, f, 260), f, col, "r" if left else "l")
        rb = font(k, T14, True)
        router = {"Root": "$ router", "Phosphor": "ROUTER", "Swiss": "Router"}.get(k, T_("Router"))
        if k not in ("Root", "Phosphor"):
            p.setPen(pen(t["accent"], 2)); p.setBrush(C(t["surf"]))
            if k in ("Signal", "Swiss", "Blueprint"): p.drawRect(QRectF(cx - 16, cy - 16, 32, 32))
            else: p.drawEllipse(QPointF(cx, cy), 16, 16)
            p.setBrush(Qt.NoBrush)
        text(p, cx, cy + (20 if k not in ("Root", "Phosphor") else -8), router, rb, t["accent"] if mono else t["text"], "c")
    finally:
        p.restore()


DRAW = dict(Sleek=sleek, Signal=signal, Atlas=atlas, Scope=scope, Fiber=fiber, Blueprint=blueprint,
            Studio=studio, Swiss=swiss, Root=root, Phosphor=phosphor)

APP = CORE = None
STATE = {"style": "", "dark": False, "pal": ""}


def T_(s):
    """Interface words in the user's language (the core's catalog)."""
    return CORE.translate_text(s) if CORE is not None else s


def bind(app_module, core):
    global APP, CORE
    APP, CORE = app_module, core


def style_key(style):
    """The core names "Signal / Voltage"; the engine keys on the first word."""
    k = (style or "").split(" ")[0]
    return k if k in TOK else ""


def apply(window, style, palette_name):
    k = style_key(style)
    dark = CORE._hex_lum(window.theme.get("window_bg", "#ffffff")) < 0.4 if CORE else False
    STATE.update(style=k, dark=dark, pal=palette_name, shell=dict(getattr(window, "shell_k", {}) or {}),
                 warn=window.theme.get("warn_fg", ""), good=window.theme.get("good_fg", ""))


def tokens():
    """Chrome colours from the shell's palette (so a page and its surround are one surface);
    series colours from the panel's validated sets (TOK)."""
    k = STATE["style"] or "Sleek"
    t = dict(TOK[k][0 if STATE["dark"] else 1])
    sh = STATE.get("shell") or {}
    for mine, theirs in (("bg", "bg"), ("surf", "card"), ("text", "fg"), ("muted", "muted"),
                         ("border", "border"), ("accent", "accent")):
        if sh.get(theirs):
            t[mine] = sh[theirs]
    t["warn"] = STATE.get("warn") or ("#E0A030" if STATE["dark"] else "#A86400")
    t["danger"] = sh.get("danger") or ("#FF6B5E" if STATE["dark"] else "#A01A08")
    t["good"] = STATE.get("good") or ("#3FB950" if STATE["dark"] else "#1A7F37")
    if sh.get("card") and CORE:
        t["raised"] = CORE._hex_mix(sh["card"], sh.get("fg", "#000000"), .05)
    return t


def data_from_model(model, label):
    """The live model, in the shape the compositions draw (same as dump_demo.py)."""
    now = time.time(); out = {"secs": 300}
    for name in ("bytes_down", "bytes_up", "packets"):
        out[name] = [v for _b, v in model.metrics.series[name].series(1, 300, now)]
    out["protocols"] = [[p, b] for p, b in model.metrics.top_protocols(recent_minutes=5, n=7)]
    devs = sorted(model.registry.by_key.values(), key=lambda d: -(d.bytes_up + d.bytes_down))
    out["devices"] = [{"name": label(d), "ip": getattr(d, "ip", "") or "", "up": d.bytes_up, "down": d.bytes_down,
                       "state": str(getattr(d, "state", "")).split(".")[-1].upper(), "key": k}
                      for k, d in ((getattr(d, "key", None), d) for d in devs)]
    g = Counter()
    for w in model.websites.values():
        g[w.registrable] += w.requests
    out["sites"] = g.most_common(8)
    out["alerts"] = [{"sev": str(getattr(a.severity, "name", a.severity)).upper(), "text": str(getattr(a, "title", "") or getattr(a, "reason", ""))}
                     for a in list(model.alerts.alerts.values())[:40]]
    return out


def paint_dashboard(p, w, h, d):
    """Draw this style's Dashboard into w x h. The compositions are laid out on a 1280 x 800 page,
    widths flow with the view; the page is 800 tall and the view scrolls."""
    k = STATE["style"] or "Sleek"
    t = tokens()
    p.fillRect(QRectF(0, 0, w, h), C(t["bg"]))
    if sum(d["bytes_down"]) + sum(d["bytes_up"]) == 0 and not d["devices"]:
        text(p, 32, 32, "Nothing seen yet", font(k, 24, True), t["text"])
        text(p, 32, 68, "Start watching, or turn on Demo, and this page fills in.", font(k, 14), t["muted"])
        return
    global W, H
    s = min(1.0, w / 1100.0)  # real type sizes from 1100 px up; below that the page scales down
    W, H = int(w / s), 800
    p.save(); p.scale(s, s)
    p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    try:
        DRAW[k](p, Data(d), t, STATE["dark"])
    finally:  # a drawing bug must never leave the painter half-transformed
        p.restore()


def page_height(w):
    """Height the Dashboard canvas needs at width w (the view scrolls)."""
    return int(800 * min(1.0, w / 1100.0))
