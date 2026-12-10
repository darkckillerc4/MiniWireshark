"""MiniWireshark V6 Modern on Qt: the style engine (themes thread; see CONTRACT.md).

Tokens per style (from the six-skill design panel: V6-plan/qt/decision.md), a chart painter
(monotone cubic, 5 s bins, true mirror, glow on the hero trace only, dark only) and one page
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

def glow(p, path, col, radius, alpha):
    """Halo = the path redrawn wider at low alpha (no QGraphicsEffect, never on text)."""
    for k in range(4, 0, -1):
        pen = QPen(C(col, alpha / 4), radius * k / 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.strokePath(path, pen)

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


# ---- system (round 2, from the six-skill panel): type 12/14/18/24 + one hero; 8 px grid; margins 32,
# padding 24, gaps 16; one accent used <= 3 times; <= 2 metaphor props, each showing real data; no fake values;
# one chart, 5 s bins (mean line + faint max band), true mirror, one peak label; names never cut.
M, PAD, GAP = 32, 24, 16
T12, T14, T18, T24 = 12, 14, 18, 24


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
        self.devices = d["devices"]; self.sites = d["sites"]; self.alerts = d["alerts"]; self.protocols = d["protocols"]
        self.warn = [a for a in self.alerts if a["sev"] in ("WARNING", "CRITICAL", "HIGH")]
        B = 5
        self.bin = B
        def bins(s, f):  # aligned to now and only whole bins, so the last point is never a half-empty cliff
            s = s[len(s) % B:]
            return [f(s[i:i + B]) for i in range(0, len(s), B)] or [0]
        mean = lambda c: sum(c) / len(c)
        self.dn_mean, self.dn_max = bins(self.down, mean), bins(self.down, max)
        self.up_mean, self.up_max = bins(self.up, mean), bins(self.up, max)
        self.pk_mean = bins(self.pk, mean)
        self.top = nice(max(self.dn_mean + [1]) * 1.1)  # scale to the 5 s means; bursts show in the band + one label

    def span_label(self):
        s = self.span
        return ("last %d s" % s) if s < 120 else ("last %d min" % round(s / 60))

    def ago(self, i):
        s = self.span - 1 - i
        return ("%d s ago" % s) if s < 60 else ("%d min %02d s ago" % (s // 60, s % 60))

    def status(self):
        if not self.warn:
            return "Everything looks normal"
        return "%d thing%s to check" % (len(self.warn), "" if len(self.warn) == 1 else "s")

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


def mirror(p, r, D, t, dark, st, line=2.0, step=False, linear=False, glow_r=0, glow_a=.0, fill=.22,
           band=True, grid=True, labels=True, ink=None, up_col=None, dn_col=None, f=None):
    """Download above zero, upload below, same scale. 5 s means as the line, the 5 s max as a faint band."""
    x, y, w, h = r
    ink = ink or t["muted"]; dn_col = dn_col or t["s1"]; up_col = up_col or t["s2"]
    f = f or font(st, T12)
    top = D.top
    up_peak = max(D.up_max + [1])
    lower = max(28, min(h * .35, h * up_peak / (top + up_peak)))
    mid = y + h - lower
    ppb = (mid - y) / top  # pixels per byte/s, shared by both halves
    n = max(len(D.dn_mean) - 1, 1)
    X = lambda i: x + w * i / n
    dn = [(X(i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_mean)]
    up = [(X(i), mid + min(v * ppb, lower - 2)) for i, v in enumerate(D.up_mean)]
    if grid:
        for k in (.5, 1):
            hline(p, x, x + w, mid - (mid - y) * k, t["text"], 1, .07)
            if labels:
                text(p, x - 8, mid - (mid - y) * k - 8, rate(top * k), f, ink, "r")
    if band:
        hi = [(X(i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_max)]
        bp = QPainterPath(); bp.moveTo(*hi[0])
        for q in hi[1:]: bp.lineTo(*q)
        for q in reversed(dn): bp.lineTo(*q)
        bp.closeSubpath(); p.fillPath(bp, C(dn_col, .10 if dark else .08))
    path = QPainterPath(); path.moveTo(*dn[0])
    if linear or step:
        for (x0, y0), (x1, y1) in zip(dn, dn[1:]):
            if step: path.lineTo(x1, y0)
            path.lineTo(x1, y1)
    else:
        path = mono_path(dn)
    if fill:
        fp = QPainterPath(path); fp.lineTo(dn[-1][0], mid); fp.lineTo(dn[0][0], mid); fp.closeSubpath()
        g = QLinearGradient(0, y, 0, mid); g.setColorAt(0, C(dn_col, fill)); g.setColorAt(1, C(dn_col, 0))
        p.fillPath(fp, QBrush(g))
    if dark and glow_r:
        glow(p, path, dn_col, glow_r, glow_a)
    p.strokePath(path, pen(dn_col, line))
    upath = mono_path(up) if not (linear or step) else None
    if upath is None:
        upath = QPainterPath(); upath.moveTo(*up[0])
        for (x0, y0), (x1, y1) in zip(up, up[1:]):
            if step: upath.lineTo(x1, y0)
            upath.lineTo(x1, y1)
    p.strokePath(upath, pen(up_col, max(1.25, line * .75), [5, 3]))
    hline(p, x, x + w, mid, t["text"], 1, .35)
    for (ex, ey), col in ((dn[-1], dn_col), (up[-1], up_col)):
        p.setPen(Qt.NoPen); p.setBrush(C(col)); p.drawEllipse(QPointF(ex, ey), 3, 3); p.setBrush(Qt.NoBrush)
    if labels:
        text(p, x, y + h + 8, D.span_label(), f, ink)
        text(p, x + w, y + h + 8, "now", f, ink, "r")
        text(p, x + w - 8, mid + 4, "upload, dashed", f, ink, "r")
        if D.max > top:  # one honest note instead of a row of triangles
            text(p, x + w / 2, y + h + 8, "busiest second %s, %s" % (rate(D.max), D.ago(D.max_at)), f, ink, "c")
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


def status_line(p, x, y, D, t, st, f=None, f2=None, warn_col=None):
    f = f or font(st, T24, True); f2 = f2 or font(st, T14)
    text(p, x, y, D.status(), f, t["text"])
    sub = (D.warn[0]["text"] + ("" if len(D.warn) == 1 else "  ·  " + D.warn[1]["text"])) if D.warn else "%d devices, nothing unusual" % len(D.devices)
    text(p, x, y + 36, sub, f2, t["muted"])


# ---- the ten styles: one identity detail each, done properly; everything else is plain and quiet
def sleek(p, D, t, dark, st="Sleek"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    status_line(p, M, M, D, t, st)
    def card(r):
        if not dark:
            box(p, (r[0], r[1] + 2, r[2], r[3]), "#0000000D", radius=12)
        box(p, r, t["surf"], t["border"] if dark else None, radius=12)
    card((M, 112, int(W * 0.6375), 424))
    text(p, M + PAD, 136, "Download right now", font(st, T14), t["muted"])
    text(p, M + PAD, 158, rate(D.now_down), font(st, 48, True), t["text"])
    text(p, M + PAD, 222, "Upload " + rate(D.now_up), font(st, T14), t["muted"])
    mirror(p, (M + PAD + 64, 264, int(W * 0.6375) - 2 * PAD - 64, 232), D, t, dark, st, glow_r=4, glow_a=.25)
    for i, (lab, val, sub) in enumerate((("Devices online", str(len([d for d in D.devices if d["state"] == "ACTIVE"])), "%d seen" % len(D.devices)),
                                         ("Packets per second", str(D.now_pk), "right now"))):
        r = (M + int(W * 0.6375) + GAP, 112 + i * (204 + GAP), W - 2 * M - int(W * 0.6375) - GAP, 204); card(r)
        text(p, r[0] + PAD, r[1] + PAD, lab, font(st, T14), t["muted"])
        text(p, r[0] + PAD, r[1] + PAD + 28, val, font(st, 40, True), t["text"])
        text(p, r[0] + PAD, r[1] + PAD + 84, sub, font(st, T14), t["muted"])
    card((M, 552, int(W * 0.4688), 216)); text(p, M + PAD, 552 + PAD, "Busiest devices", font(st, T18, True), t["text"])
    ranked(p, M + PAD, 552 + PAD + 40, int(W * 0.4688) - 2 * PAD, [(d["name"], d["up"] + d["down"]) for d in D.busy()[:3]], t, st, t["s1"])
    card((M + int(W * 0.4688) + GAP, 552, W - 2 * M - int(W * 0.4688) - GAP, 216)); text(p, M + int(W * 0.4688) + GAP + PAD, 552 + PAD, "What's using the network", font(st, T18, True), t["text"])
    ranked(p, M + int(W * 0.4688) + GAP + PAD, 552 + PAD + 40, W - 2 * M - int(W * 0.4688) - GAP - 2 * PAD, D.protocols[:3], t, st, t["muted"])

def signal(p, D, t, dark, st="Signal"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    acc = t["accent"] if dark else t["s1"]
    status_line(p, M, M, D, t, st, font(st, T24, True))
    # the board: identity = Bahnschrift condensed rows with an amber index column; real state only
    cols = [("", M), ("Device", M + 56), ("State", M + int(W * 0.4375)), ("Received", M + int(W * 0.6719)), ("Sent", W - M)]
    y = 120
    for lab, x in cols[1:]:
        text(p, x, y, lab, font(st, T14), t["muted"], "r" if lab in ("Received", "Sent") else "l")
    hline(p, M, W - M, y + 28, t["text"], 2)
    fr = font(st, T18, True); fv = font(st, T18)
    for i, d in enumerate(D.busy()):
        yy = y + 40 + i * 44
        if i % 2 == 0: box(p, (M, yy - 8, W - 2 * M, 44), t["surf"])
        text(p, M + 8, yy, "%02d" % (i + 1), fr, acc)
        text(p, M + 56, yy, fit(d["name"], fr, int(W * 0.3750)), fr, t["text"])
        text(p, M + int(W * 0.4375), yy, "active" if d["state"] == "ACTIVE" else "idle", fv, t["text"] if d["state"] == "ACTIVE" else t["muted"])
        text(p, M + int(W * 0.6719), yy, size(d["down"]), fv, t["text"], "r")
        text(p, W - M, yy, size(d["up"]), fv, t["text"], "r")
    sy = y + 40 + 8 * 44 + 24
    text(p, M, sy, "Traffic, %s" % D.span_label(), font(st, T14), t["muted"])
    text(p, W - M, sy, "↓ %s   ↑ %s" % (rate(D.now_down), rate(D.now_up)), font(st, T18, True), t["text"], "r")
    mirror(p, (M + 72, sy + 32, W - 2 * M - 72, 112), D, t, dark, st, line=2, step=True, fill=0, band=False, labels=True)

def atlas(p, D, t, dark, st="Atlas"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    serif = lambda px, b=False: font(st, px, b, ["Sitka Heading", "Sitka Text", "Georgia"])
    sans = lambda px, b=False: font(st, px, b, ["Segoe UI Variable Text", "Segoe UI"])
    text(p, M, M, "Your network", serif(T24 + 4, True), t["text"])
    text(p, M, M + 40, D.status() + (": " + D.warn[0]["text"] if D.warn else ""), sans(T14), t["muted"])
    # the plate: identity = a neatline (1 px, 3 px gap, 1 px) with graticule ticks outside it, and a true scale bar
    nx, ny, nw, nh = M + 8, 120, int(W * 0.6250), 440
    box(p, (nx, ny, nw, nh), t["surf"], t["text"], 1); box(p, (nx + 4, ny + 4, nw - 8, nh - 8), None, t["text"], 1)
    for k in range(1, 10):
        vline(p, nx + nw * k / 10, ny - 6, ny, t["text"]); vline(p, nx + nw * k / 10, ny + nh, ny + nh + 6, t["text"])
    text(p, nx + PAD, ny + PAD, "Data received", serif(T18, True), t["text"])
    text(p, nx + PAD, ny + PAD + 26, "profile, %s" % D.span_label(), sans(T12), t["muted"])
    mirror(p, (nx + PAD + 64, ny + 96, nw - 2 * PAD - 64, nh - 96 - 64), D, t, dark, st, line=1.75, fill=.18, labels=False,
           f=sans(T12))
    # scale bar = one minute, measured on this axis (so it is true)
    pw = nw - 2 * PAD - 64; mn = pw * 60 / D.span
    sx, sy = nx + PAD + 64, ny + nh - 40
    for k in range(4):
        box(p, (sx + k * mn / 4, sy, mn / 4, 6), t["text"] if k % 2 == 0 else t["surf"], t["text"])
    text(p, sx, sy + 12, "0", sans(T12), t["muted"]); text(p, sx + mn, sy + 12, "1 min", sans(T12), t["muted"], "c")
    text(p, nx + nw - PAD, sy + 4, "↓ " + rate(D.now_down) + "   ↑ " + rate(D.now_up), sans(T14, True), t["text"], "r")
    # gazetteer: the atlas index, with dot leaders, instead of a fake map
    gx, gw = nx + nw + 40, W - M - (nx + nw + 40)
    text(p, gx, ny, "Index of devices", serif(T18, True), t["text"])
    hline(p, gx, gx + gw, ny + 32, t["text"], 1)
    f = serif(T14); fm = QFontMetricsF(f)
    for i, d in enumerate(D.busy()):
        yy = ny + 48 + i * 34
        v = size(d["up"] + d["down"])
        nm = fit(d["name"], f, gw - fm.horizontalAdvance(v) - 24)
        a = text(p, gx, yy, nm, f, t["text"]); b = fm.horizontalAdvance(v)
        dots = ""
        while fm.horizontalAdvance(dots + " .") < gw - a - b - 12: dots += " ."
        text(p, gx + a + 4, yy, dots, f, t["muted"])
        text(p, gx + gw, yy, v, f, t["text"], "r")
    text(p, gx, ny + 48 + 8 * 34 + 16, "Sorted by data moved.", sans(T12), t["muted"])

def scope(p, D, t, dark, st="Scope"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    mono = lambda px, b=False: font(st, px, b)
    status_line(p, M, M, D, t, st, mono(T18 + 2, True), mono(T14))
    # identity = one dotted 10x8 graticule; download above centre, upload below (same screen, same scale)
    sx, sy, sw, sh = M, 112, W - 2 * M, 440
    box(p, (sx - 8, sy - 8, sw + 16, sh + 16), t["raised"], t["border"], 1, radius=6)
    box(p, (sx, sy, sw, sh), "#000000" if dark else "#FFFFFF")
    for i in range(1, 10): vline(p, sx + sw * i / 10, sy, sy + sh, t["text"], 1, .16, [1, 4])
    for j in range(1, 8): hline(p, sx, sx + sw, sy + sh * j / 8, t["text"], 1, .16, [1, 4])
    top = D.top
    n = max(len(D.dn_mean) - 1, 1); mid = sy + sh * .72
    X = lambda i: sx + sw * i / n
    dn = [(X(i), mid - min(v, top) / top * (mid - sy - 8)) for i, v in enumerate(D.dn_mean)]
    up = [(X(i), mid + min(v, top) / top * (mid - sy - 8)) for i, v in enumerate(D.up_mean)]
    p1 = QPainterPath(); p1.moveTo(*dn[0]); [p1.lineTo(*q) for q in dn[1:]]
    p2 = QPainterPath(); p2.moveTo(*up[0]); [p2.lineTo(*q) for q in up[1:]]
    hline(p, sx, sx + sw, mid, t["text"], 1, .35)
    if dark: glow(p, p1, t["s1"], 6, .45)
    p.strokePath(p1, pen(t["s1"], 1.5)); p.strokePath(p2, pen(t["s2"], 1.5, [4, 3]))
    text(p, sx + 12, sy + 12, "1  download", mono(T12), t["s1"]); text(p, sx + 12, mid + 10, "2  upload", mono(T12), t["s2"])
    text(p, sx + sw - 12, sy + 12, "%s per division" % rate(top / 4 * (8 * .72) / 8 * 8 / 5.76 / 1), mono(T12), t["muted"], "r") if False else \
        text(p, sx + sw - 12, sy + 12, "%s per division" % rate(top * sh / 8 / (mid - sy - 8)), mono(T12), t["muted"], "r")
    text(p, sx + sw - 12, sy + sh - 24, "%s, %d s per division" % (D.span_label(), round(D.span / 10)), mono(T12), t["muted"], "r")
    # readouts: one row, neutral, numbers lead
    rd = [("Download", rate(D.now_down)), ("Upload", rate(D.now_up)), ("Busiest second", rate(D.max)), ("Packets per second", str(D.now_pk))]
    cw = (W - 2 * M - 3 * GAP) / 4
    for i, (lab, val) in enumerate(rd):
        x = M + i * (cw + GAP)
        box(p, (x, 584, cw, 88), t["surf"], t["border"], radius=4)
        text(p, x + 16, 596, lab, mono(T12), t["muted"]); text(p, x + 16, 620, val, mono(T24, True), t["text"])
    # busiest devices as a plain mono list
    for i, d in enumerate(D.busy()[:3]):
        x = M + i * (cw + GAP)
        text(p, x, 700, fit(d["name"], mono(T14), cw - 96), mono(T14), t["text"]); text(p, x + cw, 700, size(d["up"] + d["down"]), mono(T14), t["muted"], "r")
    text(p, M + 3 * (cw + GAP), 700, "%d devices" % len(D.devices), mono(T14), t["muted"])

def fiber(p, D, t, dark, st="Fiber"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    status_line(p, M, M, D, t, st)
    # identity = one port per device with its link light; strand weight = data moved; nothing else
    devs = D.busy(); n = len(devs)
    px, py, pw, ph = M, 112, W - 2 * M, 168
    box(p, (px, py, pw, ph), t["raised"], t["border"], 1.5, radius=6)
    slot = (pw - 2 * PAD) / n; vmax = devs[0]["up"] + devs[0]["down"] or 1
    num = font(st, T14, True, ["Bahnschrift", "Segoe UI"]); f = font(st, T12)
    ports = []
    for i, d in enumerate(devs):
        x = px + PAD + i * slot + slot / 2; ports.append(x)
        box(p, (x - 22, py + 28, 44, 34), t["bg"], t["border"], 1.5, radius=4)
        box(p, (x - 11, py + 38, 22, 14), t["border"], None, radius=2)
        on = d["state"] == "ACTIVE"
        p.setPen(Qt.NoPen); p.setBrush(C(t["s3"] if on else t["border"])); p.drawEllipse(QPointF(x + 16, py + 22), 3, 3); p.setBrush(Qt.NoBrush)
        text(p, x, py + 72, "%02d" % (i + 1), num, t["text"], "c")
        # full name on up to two lines, never chopped
        words = d["name"].replace("/", "/ ").split(); l1 = ""; l2 = ""
        for wd in words:
            if not l2 and QFontMetricsF(f).horizontalAdvance((l1 + " " + wd).strip()) <= slot - 12: l1 = (l1 + " " + wd).strip()
            else: l2 = (l2 + " " + wd).strip()
        text(p, x, py + 98, l1, f, t["muted"], "c"); text(p, x, py + 116, fit(l2, f, slot - 12), f, t["muted"], "c")
    # strands drop from each port into the chart's top edge, weight = share of data (one hue)
    cy = 400
    for x, d in zip(ports, devs):
        wgt = 1.5 + 7 * math.sqrt((d["up"] + d["down"]) / vmax)
        path = QPainterPath(); path.moveTo(x, py + ph); path.cubicTo(x, py + ph + 56, W / 2 + (x - W / 2) * .25, cy - 72, W / 2 + (x - W / 2) * .2, cy - 24)
        p.strokePath(path, pen(t["bg"], wgt + 3)); p.strokePath(path, pen(t["s1"], wgt, a=.85))
    text(p, W / 2, cy - 20, "all devices", font(st, T12), t["muted"], "c")
    mirror(p, (M + 72, cy + 16, W - 2 * M - 72, 300), D, t, dark, st, line=2.5, fill=.12, glow_r=0)

def blueprint(p, D, t, dark, st="Blueprint"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink = t["text"]
    for k in range(0, W, 16): vline(p, k, 0, H, ink, .5, .06 if k % 80 else .12)
    for k in range(0, H, 16): hline(p, 0, W, k, ink, .5, .06 if k % 80 else .12)
    def label(x, y, s, f, col=ink, align="l"):  # knock the grid out behind text so it never strikes through
        fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
        lx = x - tw if align == "r" else x - tw / 2 if align == "c" else x
        p.fillRect(QRectF(lx - 6, y - 3, tw + 12, fm.height() + 6), C(t["bg"]))
        text(p, x, y, s, f, col, align)
    head = font(st, T14, True); body = font(st, T14)
    box(p, (M - 8, M - 8, W - 2 * M + 16, H - 2 * M + 16), None, ink, 1.5)
    label(M + 16, M + 8, "Elevation: data received", head)
    gx, gy, gw, gh = M + 96, M + 64, int(W * 0.5938), 360
    p.fillRect(QRectF(gx - 88, gy - 16, gw + 104, gh + 72), C(t["bg"]))
    mid = mirror(p, (gx, gy, gw, gh), D, t, dark, st, line=1.25, linear=True, fill=0, band=False, grid=False, labels=False, ink=ink, dn_col=ink)
    # hatch under the trace (6 px pitch), the drawing's one texture
    n = max(len(D.dn_mean) - 1, 1)
    pts = [(gx + gw * i / n, mid - min(v, D.top) * (mid - gy) / D.top) for i, v in enumerate(D.dn_mean)]
    fp = QPainterPath(); fp.moveTo(pts[0][0], mid)
    for q in pts: fp.lineTo(*q)
    fp.lineTo(pts[-1][0], mid); fp.closeSubpath()
    p.save(); p.setClipPath(fp)
    for k in range(-gh, gw + gh, 6):
        p.setPen(pen(t["s1"], .8, a=.6)); p.drawLine(QPointF(gx + k, mid), QPointF(gx + k + gh, mid - gh))
    p.restore()
    label(gx - 8, gy - 8, rate(D.top), font(st, T12), t["muted"], "r")
    # dimension line under the drawing: the real window
    dy = gy + gh + 28
    hline(p, gx, gx + gw, dy, ink, .8); vline(p, gx, dy - 8, dy + 8, ink, .8); vline(p, gx + gw, dy - 8, dy + 8, ink, .8)
    for ax, sg in ((gx, 1), (gx + gw, -1)):
        a = QPainterPath(); a.moveTo(ax, dy); a.lineTo(ax + 10 * sg, dy - 4); a.lineTo(ax + 10 * sg, dy + 4); a.closeSubpath(); p.fillPath(a, C(ink))
    label(gx + gw / 2, dy - 9, D.span_label(), font(st, T12), ink, "c")
    # schedule of devices
    sx0, sy0, sw0 = gx + gw + 48, M + 64, W - M - 16 - (gx + gw + 48)
    label(sx0, M + 8, "Schedule of devices", head)
    box(p, (sx0, sy0, sw0, 32 + 28 * 8), t["bg"], ink, 1)
    text(p, sx0 + 12, sy0 + 8, "Device", font(st, T12, True), ink); text(p, sx0 + sw0 - 12, sy0 + 8, "Data", font(st, T12, True), ink, "r")
    for i, d in enumerate(D.busy()):
        yy = sy0 + 32 + i * 28; hline(p, sx0, sx0 + sw0, yy, ink, .6)
        text(p, sx0 + 12, yy + 6, fit(d["name"], body, sw0 - 100), body, ink); text(p, sx0 + sw0 - 12, yy + 6, size(d["up"] + d["down"]), body, ink, "r")
    # notes = the real things to check
    label(M + 16, 520, "Notes", head)
    notes = [a["text"] for a in D.warn] or ["Nothing unusual."]
    for i, s in enumerate(notes[:3]):
        label(M + 16, 552 + i * 28, "%d.  %s" % (i + 1, s), body)
    # title block: real values only
    tw_, th_ = 440, 136; tx, ty = W - M - tw_, H - M - th_
    box(p, (tx, ty, tw_, th_), t["bg"], ink, 2); hline(p, tx, tx + tw_, ty + 56, ink); vline(p, tx + tw_ / 2, ty + 56, ty + th_, ink)
    hline(p, tx, tx + tw_, ty + 96, ink)
    text(p, tx + 16, ty + 12, "Home network: dashboard", font(st, T18 + 2, True), ink)
    for lab, val, x, y in (("Download now", rate(D.now_down), tx + 16, ty + 62), ("Upload now", rate(D.now_up), tx + tw_ / 2 + 16, ty + 62),
                           ("Devices", str(len(D.devices)), tx + 16, ty + 102), ("Window", D.span_label(), tx + tw_ / 2 + 16, ty + 102)):
        text(p, x, y, lab, font(st, T12), t["muted"]); text(p, x + 200 - 16, y, val, font(st, T14, True), ink, "r")

def studio(p, D, t, dark, st="Studio"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    status_line(p, M, M, D, t, st)
    # identity = a meter bridge with two VU meters; needles clipped to the face
    box(p, (M, 112, W - 2 * M, 248), t["surf"], t["border"], radius=8)
    face = "#EFE9D8" if dark else "#FFFFFF"; fi = "#1A1A1A"
    for k, (lab, v) in enumerate((("Receive", D.now_down), ("Send", D.now_up))):
        mx, my, mw, mh = M + PAD + k * (min(360, int(W * .28)) + GAP), 112 + PAD, min(360, int(W * .28)), 200
        box(p, (mx, my, mw, mh), face, t["border"], radius=6)
        p.save(); p.setClipRect(QRectF(mx + 2, my + 2, mw - 4, mh - 4))
        cx, cy, R = mx + mw / 2, my + mh + 40, 200
        for i in range(21):
            a = math.radians(130 - i * 4)
            r1, r2 = R * .80, R * (.86 if i % 5 else .9)
            p.setPen(pen(fi, 1.5 if i % 5 == 0 else 1)); p.drawLine(QPointF(cx + math.cos(a) * r1, cy - math.sin(a) * r1), QPointF(cx + math.cos(a) * r2, cy - math.sin(a) * r2))
        p.setPen(pen(t["accent"], 3)); p.drawArc(QRectF(cx - R * .92, cy - R * .92, R * 1.84, R * 1.84), 50 * 16, 16 * 16)
        fl = math.log10(max(v, 1)) / math.log10(max(D.max, 10))
        a = math.radians(130 - 80 * min(1, fl))
        p.setPen(pen(fi, 2)); p.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(a) * R * .9, cy - math.sin(a) * R * .9))
        p.restore()
        text(p, mx + 16, my + 14, lab, font(st, T14, True), fi); text(p, mx + mw - 16, my + 12, rate(v), font(st, T18, True), fi, "r")
    bx = M + PAD + 2 * (min(360, int(W * .28)) + GAP)
    text(p, bx, 112 + PAD + 14, "Packets per second", font(st, T14), t["muted"])
    text(p, bx, 112 + PAD + 40, str(D.now_pk), font(st, 48, True), t["text"])
    text(p, bx, 112 + PAD + 108, "right now", font(st, T14), t["muted"])
    text(p, bx, 112 + PAD + 150, "Meters on a log scale, full scale = busiest second", font(st, T12), t["muted"])
    # channels: one horizontal segmented LED bar per device, sorted, height carries no colour meaning
    text(p, M, 384, "Channels", font(st, T18, True), t["text"])
    devs = D.busy(); vmax = devs[0]["up"] + devs[0]["down"] or 1
    f = font(st, T14); segs = 40; sx = M + 240; sw = W - 2 * M - 240 - 120
    for i, d in enumerate(devs):
        y = 424 + i * 40
        text(p, M, y, fit(d["name"], f, 220), f, t["text"])
        lit = round(segs * (d["up"] + d["down"]) / vmax)
        for s in range(segs):
            box(p, (sx + s * sw / segs, y + 3, sw / segs - 3, 14), t["accent"] if s < lit else t["raised"], radius=1)
        text(p, W - M, y, size(d["up"] + d["down"]), f, t["muted"], "r")

def swiss(p, D, t, dark, st="Swiss"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink, red = t["text"], t["accent"]
    col = (W - 2 * M - 11 * 24) / 12; gx = lambda c: M + c * (col + 24)
    hline(p, M, W - M, M, ink, 2)
    text(p, gx(0), M + 12, "Network", font(st, T14, True), ink)
    text(p, gx(3), M + 12, "Received now", font(st, T14), ink)
    text(p, gx(9), M + 12, D.status(), font(st, T14, True), ink)
    v, u = rate(D.now_down).split(" ")
    fb = font(st, 160, True, ["Arial", "Segoe UI"]); w1 = text(p, gx(3) - 10, M + 32, v, fb, ink)
    asc = QFontMetricsF(fb).ascent(); fu = font(st, 40, True, ["Arial"])
    text(p, gx(3) + w1 + 4, M + 32 + asc - QFontMetricsF(fu).ascent(), u, fu, ink)
    box(p, (M, 260, W - 2 * M, 8), red)  # red appears once
    # small multiples: the three real series on one row, 3 px / 1 px
    series = (("Download", D.dn_mean, rate(D.now_down), 3), ("Upload", D.up_mean, rate(D.now_up), 1), ("Packets per second", D.pk_mean, str(D.now_pk), 1))
    for i, (lab, vals, now, lw) in enumerate(series):
        x0, x1 = gx(i * 4), gx(i * 4 + 3) + col
        text(p, x0, 292, lab, font(st, T14, True), ink); text(p, x1, 292, now, font(st, T14), ink, "r")
        vm = nice(max(vals + [1]) * 1.1)
        pts = [(x0 + (x1 - x0) * k / max(len(vals) - 1, 1), 440 - min(vv, vm) / vm * 112) for k, vv in enumerate(vals)]
        pp = QPainterPath(); pp.moveTo(*pts[0]); [pp.lineTo(*q) for q in pts[1:]]
        p.strokePath(pp, pen(ink, lw, [5, 3] if lab == "Upload" else None)); hline(p, x0, x1, 440, ink, 2)
        text(p, x0, 452, D.span_label(), font(st, T12), t["muted"])
    # devices: a typographic list, rule above each row, no props
    text(p, gx(0), 512, "Devices", font(st, T14, True), ink)
    for i, d in enumerate(D.busy()):
        c = 3 + (i % 2) * 5; r = 512 + (i // 2) * 56
        hline(p, gx(c), gx(c + 3) + col, r, ink, 1)
        text(p, gx(c), r + 10, d["name"], font(st, T18, True), ink)
        text(p, gx(c + 3) + col, r + 12, size(d["up"] + d["down"]), font(st, T14), ink, "r")

def root(p, D, t, dark, st="Root"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    f = font(st, 13); fb = font(st, 13, True); fm = QFontMetricsF(f)
    ch = fm.horizontalAdvance("M"); lh = 20; green = t["accent"]
    def pane(x, y, w, h, title):
        box(p, (x, y, w, h), None, t["border"], 1)
        tw = fm.horizontalAdvance(" %s " % title)
        box(p, (x + 12, y - 9, tw, 18), t["bg"]); text(p, x + 12, y - 9, " %s " % title, fb, green)
    L, R_, TOP, MID, BOT = 16, W - 16, 24, 452, H - 44
    PW = int(W * 0.6094)
    pane(L, TOP, PW, MID - TOP - 16, "traffic, 5 s per column")
    pane(L + PW + 16, TOP, R_ - L - PW - 16, MID - TOP - 16, "devices")
    pane(L, MID, PW, BOT - MID, "events")
    pane(L + PW + 16, MID, R_ - L - PW - 16, BOT - MID, "protocols")
    # braille graph: binned so it fills the pane, 2 columns x 4 dots per cell
    cols_n = int((PW - 32) / ch); rows_n = 15
    src = D.dn_mean; n2 = cols_n * 2
    vals = [src[min(len(src) - 1, int(i * len(src) / n2))] for i in range(n2)]
    vmax = D.top
    grid = [[0] * cols_n for _ in range(rows_n)]
    for i, v in enumerate(vals):
        cx, dx = divmod(i, 2)
        for k in range(int(round(min(v, vmax) / vmax * rows_n * 4))):
            r = rows_n - 1 - k // 4; dy = k % 4
            grid[r][cx] |= ((0x40, 0x04, 0x02, 0x01) if dx == 0 else (0x80, 0x20, 0x10, 0x08))[dy]
    fbr = font(st, 13, families=["Cascadia Mono", "Segoe UI Symbol", "Consolas"])
    for r in range(rows_n):
        text(p, L + 16, TOP + 20 + r * 17, "".join(chr(0x2800 + b) for b in grid[r]), fbr, t["s1"])
    text(p, L + 16, TOP + 20 + rows_n * 17 + 16, "rx %-12s tx %-12s max %s" % (rate(D.now_down), rate(D.now_up), rate(D.max)), f, t["text"])
    text(p, L + 16, TOP + 20 + rows_n * 17 + 36, "%s, scale 0-%s" % (D.span_label(), rate(vmax)), f, t["muted"])
    # devices: one line each, htop bar
    x0 = L + PW + 32; nb = 14; vmax2 = D.busy()[0]["up"] + D.busy()[0]["down"] or 1
    for i, d in enumerate(D.busy()):
        y = TOP + 20 + i * 2 * lh
        n = int(round((d["up"] + d["down"]) / vmax2 * nb))
        text(p, x0, y, fit(d["name"], f, R_ - x0 - 16), f, t["text"])
        text(p, x0, y + lh, "[", f, t["muted"]); text(p, x0 + ch, y + lh, "|" * n, f, t["s1"])
        text(p, x0 + ch * (1 + nb), y + lh, "]", f, t["muted"]); text(p, R_ - 16, y + lh, size(d["up"] + d["down"]), f, t["muted"], "r")
    for i, a in enumerate(D.alerts[-8:]):
        warn = a["sev"] != "INFO"
        text(p, L + 16, MID + 20 + i * lh, ("warn  " if warn else "info  ") + a["text"], f, t["text"] if warn else t["muted"])
    for i, (n_, b) in enumerate(D.protocols[:6]):
        text(p, x0, MID + 20 + i * lh, "%-6s" % n_, f, t["text"]); text(p, R_ - 16, MID + 20 + i * lh, size(b), f, t["muted"], "r")
    box(p, (0, H - 28, W, 28), green); p.fillRect(QRectF(0, H - 28, W, 28), C(t["bg"], .6))
    text(p, 12, H - 24, "[mw] 0:dashboard*  1:devices  2:alerts  3:map", fb, t["text"])
    text(p, W - 12, H - 24, "%d devices" % len(D.devices), fb, t["text"], "r")

def phosphor(p, D, t, dark, st="Phosphor"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink, dim = t["text"], t["muted"]
    f = font(st, T14); fb = font(st, T14, True); big = font(st, T24, True)
    text(p, M, M, D.status().upper(), big, ink)
    text(p, M, M + 36, (D.warn[0]["text"] if D.warn else "%d devices" % len(D.devices)), f, dim)
    # identity = one beam: a full-width trace with phosphor glow (dark) or a pen line on paper (light)
    sx, sy, sw, sh = M, 112, W - 2 * M, 360
    for k in range(1, 10): vline(p, sx + sw * k / 10, sy, sy + sh, dim, 1, .35, [1, 6])
    for k in range(1, 4): hline(p, sx, sx + sw, sy + sh * k / 4, dim, 1, .35, [1, 6])
    n = max(len(D.dn_mean) - 1, 1)
    pts = [(sx + sw * i / n, sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.dn_mean)]
    path = mono_path(pts)
    if dark: glow(p, path, t["s1"], 6, .35)
    p.strokePath(path, pen(ink if dark else t["s1"], 1.5))
    ups = [(sx + sw * i / n, sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.up_mean)]
    p.strokePath(mono_path(ups), pen(dim if dark else t["s2"], 1.25, [5, 4]))
    text(p, sx, sy + sh + 8, "RECEIVED, SOLID   SENT, DASHED   " + D.span_label().upper(), font(st, T12), dim)
    text(p, sx + sw, sy - 22, "FULL SCALE " + rate(D.top).upper(), font(st, T12), dim, "r")
    # readout: label column 60 % ink, values lead, right-aligned
    y = 528
    for i, (lab, val) in enumerate((("RECEIVING", rate(D.now_down)), ("SENDING", rate(D.now_up)), ("BUSIEST SECOND", rate(D.max)), ("PACKETS / S", str(D.now_pk)))):
        text(p, M, y + i * 30, lab, f, dim); text(p, M + int(W * 0.3125), y + i * 30, val.upper(), fb, ink, "r")
    for i, d in enumerate(D.busy()[:7]):
        text(p, int(W * 0.4375), y + i * 30 - 8 * (i > 6), d["name"], f, ink if i == 0 else dim)
        text(p, W - M, y + i * 30, size(d["up"] + d["down"]), f, ink if i == 0 else dim, "r")


DRAW = dict(Sleek=sleek, Signal=signal, Atlas=atlas, Scope=scope, Fiber=fiber, Blueprint=blueprint,
            Studio=studio, Swiss=swiss, Root=root, Phosphor=phosphor)

APP = CORE = None
STATE = {"style": "", "dark": False, "pal": ""}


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
    STATE.update(style=k, dark=dark, pal=palette_name, shell=dict(getattr(window, "shell_k", {}) or {}))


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
