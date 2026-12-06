# Qt Modern Dashboard preview: style engine (tokens) + chart painter + 10 per-style compositions.
# Draws real demo data dumped from the Tk app (dump_demo.py). Nothing is invented: when a value is
# missing the style says so. Prototype for the QtStyle/QtCharts section of miniwireshark.py.
# usage: python qt_dash_preview.py demo.json outdir [style ...]
import json, math, os, sys
if sys.platform != "win32":  # Windows platform draws QImages without opening a window and has the system fonts
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QFontMetricsF)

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


# ---- data
class Data:
    def __init__(self, d):
        self.raw = d
        down, up, pk = d["bytes_down"], d["bytes_up"], d["packets"]
        first = next((i for i, v in enumerate(down) if v or up[i]), len(down) - 1)
        first = min(first, len(down) - 20)  # fit the axis to data that exists, at least 20 s
        self.down, self.up, self.pk = down[first:], up[first:], pk[first:]
        self.span = len(self.down)
        live = lambda s: next((v for v in reversed(s[-5:]) if v), 0)
        self.now_down, self.now_up, self.now_pk = live(self.down), live(self.up), live(self.pk)
        self.max = max(self.down + self.up + [1])
        nz = sorted(v for v in self.down + self.up if v)
        # shortcut: scale to the 97th percentile so one burst doesn't flatten 5 minutes; capped spikes get a ▲ mark
        self.peak = max(1, min(self.max, int(nz[int(len(nz) * .97)] * 1.15))) if nz else 1
        self.devices = d["devices"]; self.sites = d["sites"]; self.alerts = d["alerts"]; self.protocols = d["protocols"]
        self.total = sum(x["down"] + x["up"] for x in self.devices)

    def span_label(self):
        s = self.span
        return ("last %d s" % s) if s < 120 else ("last %d min" % round(s / 60))


def series_pts(vals, r, vmax, invert=False):
    x0, y0, w, h = r
    n = max(len(vals) - 1, 1)
    out = []
    for i, v in enumerate(vals):
        f = min(v, vmax) / vmax if vmax else 0
        out.append((x0 + w * i / n, (y0 + f * h) if invert else (y0 + h - f * h)))
    return out

def clip_marks(p, pts, vals, vmax, col, up=True):
    """A small triangle over each sample that ran past the top of the scale: capped, never hidden."""
    p.setPen(Qt.NoPen); p.setBrush(C(col))
    for (x, y), v in zip(pts, vals):
        if v > vmax:
            d = -1 if up else 1
            tri = QPainterPath(); tri.moveTo(x, y + d * 9); tri.lineTo(x - 4, y + d * 3); tri.lineTo(x + 4, y + d * 3); tri.closeSubpath()
            p.drawPath(tri)
    p.setBrush(Qt.NoBrush)

def fill_under(p, path, pts, base_y, col, a_top, a_bot, top, bot):
    if not pts: return
    fp = QPainterPath(path); fp.lineTo(pts[-1][0], base_y); fp.lineTo(pts[0][0], base_y); fp.closeSubpath()
    g = QLinearGradient(0, top, 0, bot); g.setColorAt(0, C(col, a_top)); g.setColorAt(1, C(col, a_bot))
    p.fillPath(fp, QBrush(g))

def mirror_chart(p, r, D, t, dark, line=2.0, fill=(.28, 0), glow_r=8, glow_a=.35, step=False, grid="h", st="Sleek"):
    """Download above zero, upload below, one scale. Upload dashed; end labels; end dot."""
    x, y, w, h = r
    mid = y + h * 0.62
    vmax = D.peak
    if grid == "h":
        for k in (0.33, 0.66, 1.0):
            hline(p, x, x + w, mid - (mid - y) * k, t["text"], 1, .06)
    hline(p, x, x + w, mid, t["muted"], 1, .5)
    dn = series_pts(D.down, (x, y, w, mid - y), vmax)
    upv = series_pts(D.up, (x, mid, w, y + h - mid), vmax, invert=True)
    pd, pu = mono_path(dn, step), mono_path(upv, step)
    if fill:
        fill_under(p, pd, dn, mid, t["s1"], fill[0] if dark else fill[0] * .6, fill[1], y, mid)
        fill_under(p, pu, upv, mid, t["s2"], fill[0] * .6, fill[1], y + h, mid)
    if dark and glow_r:
        glow(p, pd, t["s1"], glow_r, glow_a)
    p.strokePath(pd, pen(t["s1"], line))
    p.strokePath(pu, pen(t["s2"], line * .8, [5, 3]))
    clip_marks(p, dn, D.down, vmax, t["text"])
    if D.max > vmax:
        text(p, x + w / 2, y + h + 6, "▲ capped above %s (top %s)" % (rate(vmax), rate(D.max)), font(st, 11), t["muted"], "c")
    for pts, col, lab in ((dn, t["s1"], "↓ " + rate(D.now_down)), (upv, t["s2"], "↑ " + rate(D.now_up))):
        ex, ey = pts[-1]
        p.setPen(Qt.NoPen); p.setBrush(C(col)); p.drawEllipse(QPointF(ex, ey), 3.5, 3.5); p.setBrush(Qt.NoBrush)
    text(p, x, y + h + 6, D.span_label(), font(st, 11), t["muted"])
    text(p, x + w, y + h + 6, "now", font(st, 11), t["muted"], "r")
    return dn, upv

def ranked_bars(p, r, items, t, st, col=None, rows=6, bar_h=6, gap=30, fmt=size, mono=False):
    x, y, w, h = r
    vmax = max([v for _n, v in items] + [1])
    for i, (name, v) in enumerate(items[:rows]):
        yy = y + i * gap
        text(p, x, yy, name, font(st, 13), t["text"])
        text(p, x + w, yy, fmt(v), font(st, 12), t["muted"], "r")
        box(p, (x, yy + 18, w, bar_h), t["border"])
        box(p, (x, yy + 18, max(2, w * v / vmax), bar_h), col or t["s1"])

def dev_items(D):
    return [(d["name"], d["up"] + d["down"]) for d in D.devices]


# ---- the ten compositions. Each owns its whole layout, not just colours.
def sleek(p, D, t, dark, st="Sleek"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    text(p, 40, 30, "Your network", font(st, 26, True), t["text"])
    text(p, 40, 66, "%d devices online · %d alerts · Demo data" % (len(D.devices), len(D.alerts)), font(st, 13), t["muted"])
    def card(r):
        if not dark:
            box(p, (r[0], r[1] + 2, r[2], r[3]), "#00000010", radius=12)
        box(p, r, t["surf"], t["border"] if dark else None, radius=12)
    card((40, 104, 800, 400))
    text(p, 64, 124, "Download right now", font(st, 12), t["muted"])
    text(p, 64, 142, rate(D.now_down), font(st, 48, True), t["text"])
    text(p, 64, 206, "Upload " + rate(D.now_up), font(st, 13), t["muted"])
    mirror_chart(p, (64, 240, 752, 230), D, t, dark)
    for i, (lab, val, sub) in enumerate((("Devices", str(len(D.devices)), "all active"),
                                         ("Packets / s", str(D.now_pk), "last second"),
                                         ("Alerts", str(len(D.alerts)), "all informational"))):
        r = (864, 104 + i * 136, 376, 120); card(r)
        text(p, r[0] + 22, r[1] + 20, lab, font(st, 12), t["muted"])
        text(p, r[0] + 22, r[1] + 40, val, font(st, 32, True), t["text"])
        text(p, r[0] + 22, r[1] + 84, sub, font(st, 12), t["muted"])
        if lab.startswith("Packets"):
            pts = series_pts(D.pk[-60:], (r[0] + 170, r[1] + 30, 186, 60), max(D.pk[-60:] + [1]))
            p.strokePath(mono_path(pts), pen(t["s3"], 1.5))
    card((40, 528, 580, 236)); text(p, 64, 546, "Busiest devices", font(st, 14, True), t["text"])
    ranked_bars(p, (64, 580, 532, 180), dev_items(D), t, st, rows=5, gap=34)
    card((640, 528, 600, 236)); text(p, 664, 546, "What's using the network", font(st, 14, True), t["text"])
    ranked_bars(p, (664, 580, 552, 180), D.protocols, t, st, col=t["s3"], rows=5, gap=34)

def signal(p, D, t, dark, st="Signal"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    acc = t["accent"]
    box(p, (0, 0, W, 64), t["accent"] if not dark else "#000000")
    text(p, 32, 14, "DEPARTURES", font(st, 30, True), "#000000" if not dark else acc)
    # flap clock: one glyph per cell
    clock = "%02d:%02d" % (D.span // 60, D.span % 60)
    fx = W - 32 - len(clock) * 34
    for i, ch in enumerate(clock):
        r = (fx + i * 34, 10, 30, 44)
        box(p, r, "#1A1D21", None, radius=2); hline(p, r[0], r[0] + 30, 32, "#000000", 2)
        text(p, r[0] + 15, 14, ch, font(st, 30, True), "#F2EFE6", "c")
    cols = [("PLATFORM", 32), ("DEVICE", 150), ("ADDRESS", 430), ("RECEIVED", 640), ("SENT", 800), ("STATUS", 960)]
    y = 88
    for lab, x in cols:
        text(p, x, y, lab, font(st, 13, True), t["muted"])
    hline(p, 24, W - 24, y + 24, t["text"], 2)
    for i, d in enumerate(D.devices[:8]):
        yy = y + 36 + i * 46
        box(p, (24, yy - 4, W - 48, 40), t["surf"] if i % 2 == 0 else t["bg"])
        vals = ["%02d" % (i + 1), d["name"].upper()[:20], d["ip"], size(d["down"]), size(d["up"]), "ON TIME" if d["state"] == "ACTIVE" else d["state"]]
        for (lab, x), v in zip(cols, vals):
            f = font(st, 22 if lab in ("PLATFORM", "DEVICE") else 18, lab == "DEVICE")
            text(p, x, yy + (0 if lab in ("PLATFORM", "DEVICE") else 4), v, f, acc if (lab == "PLATFORM" and dark) else t["text"])
        hline(p, 24, W - 24, yy + 36, t["border"], 1)
    # step strip: traffic as a board line
    sy = 520
    text(p, 32, sy, "TRAFFIC · %s" % D.span_label().upper(), font(st, 13, True), t["muted"])
    mirror_chart(p, (32, sy + 26, W - 64, 150), D, t, dark, line=2, fill=None, glow_r=0, step=True, grid=None, st=st)
    text(p, W - 32, sy, "↓ %s   ↑ %s" % (rate(D.now_down), rate(D.now_up)), font(st, 15, True), t["text"], "r")
    # ticker band
    box(p, (0, H - 44, W, 44), "#000000" if dark else t["text"])
    tick = "   ◆   ".join(["PACKETS/S %d" % D.now_pk] + ["%s %s" % (n.upper(), size(b)) for n, b in D.protocols[:5]] + [a["text"].upper() for a in D.alerts[:2]])
    text(p, 24, H - 34, tick, font(st, 17, True), acc if dark else t["bg"])

def atlas(p, D, t, dark, st="Atlas"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    # neatline: 1px + gap + 1px, graticule ticks outside it
    nx, ny, nw, nh = 48, 40, W - 96, 450
    box(p, (nx, ny, nw, nh), t["surf"], t["text"], 1)
    box(p, (nx + 4, ny + 4, nw - 8, nh - 8), None, t["text"], 1)
    for k in range(1, 12):
        vline(p, nx + nw * k / 12, ny - 6, ny, t["text"]); vline(p, nx + nw * k / 12, ny + nh, ny + nh + 6, t["text"])
    for k in range(1, 6):
        hline(p, nx - 6, nx, ny + nh * k / 6, t["text"]); hline(p, nx + nw, nx + nw + 6, ny + nh * k / 6, t["text"])
    text(p, nx + 24, ny + 18, "Home network", font(st, 26, True), t["text"])
    text(p, nx + 24, ny + 54, "Surveyed from demo traffic · position by address, size by data", font(st, 13), t["muted"])
    # topology plate: router at centre, devices on rings by last address byte (a real value)
    cx, cy = nx + nw * 0.42, ny + nh * 0.58
    for rr in (60, 120, 180):
        p.setPen(pen(t["muted"], 0.8, [2, 4])); p.drawEllipse(QPointF(cx, cy), rr * 1.6, rr * 0.9)
    vmax = max(x["up"] + x["down"] for x in D.devices) or 1
    addr = lambda d: int(d["ip"].rsplit(".", 1)[1]) if d["ip"].rsplit(".", 1)[-1].isdigit() else 0
    others = sorted((d for d in D.devices if addr(d) != 1), key=addr)
    for d in D.devices:
        last = addr(d)
        k = others.index(d) if last != 1 else 0
        ang = -math.pi / 2 + k * 2 * math.pi / max(len(others), 1)  # angle = address order
        rr = 0 if last == 1 else (60, 120, 180)[min(2, int(3 * (1 - math.sqrt((d["up"] + d["down"]) / vmax))))]  # busier = nearer
        px, py = cx + math.cos(ang) * rr * 1.6, cy + math.sin(ang) * rr * 0.9
        if last != 1:
            p.setPen(pen(t["text"], .8)); p.drawLine(QPointF(cx, cy), QPointF(px, py))
        s = 5 + 13 * math.sqrt((d["up"] + d["down"]) / vmax)
        box(p, (px - s / 2, py - s / 2, s, s), t["s1"] if last != 1 else t["accent"], t["text"])
        text(p, px + s / 2 + 6, py - 8, d["name"], font(st, 12, False), t["text"])
    # legend cartouche and scale bar
    lx, ly = nx + nw - 270, ny + 30
    box(p, (lx, ly, 240, 150), t["raised"], t["text"])
    text(p, lx + 14, ly + 10, "LEGEND", font(st, 12, True), t["text"])
    box(p, (lx + 14, ly + 40, 10, 10), t["accent"], t["text"]); text(p, lx + 34, ly + 36, "Gateway", font(st, 12), t["text"])
    box(p, (lx + 14, ly + 64, 10, 10), t["s1"], t["text"]); text(p, lx + 34, ly + 60, "Device (size = data)", font(st, 12), t["text"])
    hline(p, lx + 14, lx + 40, ly + 92, t["s1"], 1.75); text(p, lx + 48, ly + 84, "Received", font(st, 12), t["text"])
    hline(p, lx + 14, lx + 40, ly + 116, t["s2"], 1.75, dash=[4, 3]); text(p, lx + 48, ly + 108, "Sent", font(st, 12), t["text"])
    # elevation profile of traffic, hypsometric bands
    py0, ph = 540, 180
    text(p, nx, py0 - 28, "Profile · data received over time", font(st, 15, True), t["text"])
    for k in range(5):
        p.fillRect(QRectF(nx, py0 + ph * k / 5, nw, ph / 5), C(t["s1"], .04 + .06 * (4 - k) / 4))
    p.fillRect(QRectF(nx, py0, nw, ph), C(t["bg"], .55))
    pts = series_pts(D.down, (nx, py0, nw, ph), D.peak)
    path = mono_path(pts)
    fill_under(p, path, pts, py0 + ph, t["s1"], .30, .04, py0, py0 + ph)
    p.strokePath(path, pen(t["s1"], 1.75)); clip_marks(p, pts, D.down, D.peak, t["text"])
    p.strokePath(mono_path(series_pts(D.up, (nx, py0, nw, ph), D.peak)), pen(t["s2"], 1.5, [4, 3]))
    box(p, (nx, py0, nw, ph), None, t["text"])
    # scale bar instead of x ticks
    sb = nw / D.span * min(60, D.span)
    for k in range(4):
        box(p, (nx + k * sb / 4, py0 + ph + 16, sb / 4, 6), t["text"] if k % 2 == 0 else t["surf"], t["text"])
    text(p, nx, py0 + ph + 28, "0", font(st, 11), t["muted"])
    text(p, nx + sb, py0 + ph + 28, "%d s" % min(60, D.span), font(st, 11), t["muted"], "c")
    text(p, nx + nw, py0 - 26, "Peak %s · now %s" % (rate(D.max), rate(D.now_down)), font(st, 13, True), t["text"], "r")

def scope(p, D, t, dark, st="Scope"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    # bezel + full-width screen
    box(p, (24, 24, W - 48, 520), t["raised"], t["border"], 2, radius=6)
    sx, sy, sw, sh = 48, 48, W - 96, 472
    box(p, (sx, sy, sw, sh), "#000000" if dark else "#FFFFFF", t["border"])
    for i in range(1, 10):
        vline(p, sx + sw * i / 10, sy, sy + sh, t["text"], 1, .14, [1, 4])
    for j in range(1, 8):
        hline(p, sx, sx + sw, sy + sh * j / 8, t["text"], 1, .14, [1, 4])
    vline(p, sx + sw / 2, sy, sy + sh, t["text"], 1, .28); hline(p, sx, sx + sw, sy + sh / 2, t["text"], 1, .28)
    for k in range(50):
        vline(p, sx + sw * k / 50, sy + sh / 2 - 4, sy + sh / 2 + 4, t["text"], 1, .28)
    raw = max(D.peak, 1) / 4; e = 10 ** math.floor(math.log10(raw))
    div = next(m * e for m in (1, 2, 5, 10) if m * e >= raw)  # 1-2-5 volts/div style
    top = div * 4  # 4 div above centre
    ch1 = series_pts(D.down, (sx, sy, sw, sh / 2), top)
    ch2 = series_pts(D.up, (sx, sy + sh / 2, sw, sh / 2), top, invert=True)
    p1 = QPainterPath(); p1.moveTo(*ch1[0]); [p1.lineTo(*q) for q in ch1[1:]]
    p2 = QPainterPath(); p2.moveTo(*ch2[0]); [p2.lineTo(*q) for q in ch2[1:]]
    if dark: glow(p, p1, t["s1"], 6, .45)
    clip_marks(p, ch1, D.down, top, t["text"])
    p.strokePath(p1, pen(t["s1"], 1.5)); p.strokePath(p2, pen(t["s2"], 1.5, [4, 3]))
    text(p, sx + 8, sy + 8, "CH1 ▶", font(st, 13, True), t["s1"]); text(p, sx + 8, sy + sh / 2 + 8, "CH2 ▷", font(st, 13, True), t["s2"])
    text(p, sx + sw - 8, sy + 8, "RUN  %s/div" % size(div).replace(" ", " ") + "/s", font(st, 13), t["text"], "r")
    text(p, sx + sw - 8, sy + sh - 22, "%s  ·  %d s/div" % (D.span_label(), max(1, D.span // 10)), font(st, 13), t["text"], "r")
    # readouts row
    rd = [("CH1 RX", rate(D.now_down), t["s1"]), ("CH2 TX", rate(D.now_up), t["s2"]), ("PEAK", rate(D.max), t["text"]),
          ("PKT/s", str(D.now_pk), t["text"])]
    for i, (lab, val, col) in enumerate(rd):
        x = 24 + i * 200
        box(p, (x, 564, 188, 76), t["surf"], t["border"], radius=4)
        text(p, x + 12, 574, lab, font(st, 12), t["muted"]); text(p, x + 12, 596, val, font(st, 24, True), t["text"])
        box(p, (x, 564, 4, 76), col)
    # packets/s on its own small screen
    bx = 24 + 4 * 200
    box(p, (bx, 564, W - 24 - bx, 216), "#000000" if dark else "#FFFFFF", t["border"], radius=4)
    text(p, bx + 12, 572, "PACKETS / s", font(st, 12), t["muted"])
    pts = series_pts(D.pk, (bx + 12, 600, W - 48 - bx, 160), max(D.pk + [1]))
    pp = QPainterPath(); pp.moveTo(*pts[0]); [pp.lineTo(*q) for q in pts[1:]]
    p.strokePath(pp, pen(t["s3"], 1.2))
    # measurement table
    text(p, 24, 660, "MEASURE   DEVICE                   RX          TX", font(st, 13, True), t["muted"])
    for i, d in enumerate(D.devices[:5]):
        text(p, 24, 684 + i * 20, "M%-8d  %-22s %10s  %10s" % (i + 1, d["name"][:22], size(d["down"]), size(d["up"])), font(st, 13), t["text"])

def fiber(p, D, t, dark, st="Fiber"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    text(p, 40, 28, "Patch panel", font(st, 24, True), t["text"])
    text(p, 40, 62, "One port per device · strand weight = data moved", font(st, 13), t["muted"])
    # rack panel
    px, py, pw, ph = 40, 100, W - 80, 150
    box(p, (px, py, pw, ph), t["raised"], t["border"], 1.5, radius=6)
    for sxp in (px + 14, px + pw - 22):
        p.setPen(pen(t["muted"], 1)); p.setBrush(C(t["bg"])); p.drawEllipse(QPointF(sxp + 4, py + 20), 5, 5); p.drawEllipse(QPointF(sxp + 4, py + ph - 20), 5, 5)
    n = 12; slot = (pw - 80) / n
    vmax = max(x["up"] + x["down"] for x in D.devices) or 1
    port_x = []
    for i in range(n):
        x = px + 40 + i * slot + slot / 2
        port_x.append(x)
        box(p, (x - 22, py + 40, 44, 36), t["bg"], t["border"], 1.5, radius=4)
        box(p, (x - 12, py + 50, 24, 16), "#000000" if dark else "#D5D9DF", None, radius=2)
        lit = i < len(D.devices)
        p.setPen(Qt.NoPen); p.setBrush(C(t["s3"] if lit else t["border"])); p.drawEllipse(QPointF(x - 16, py + 34), 3, 3); p.setBrush(Qt.NoBrush)
        if dark and lit:
            p.setBrush(C(t["s3"], .25)); p.drawEllipse(QPointF(x - 16, py + 34), 7, 7); p.setBrush(Qt.NoBrush)
        text(p, x, py + 84, "%02d" % (i + 1), font(st, 13, True, ["Bahnschrift", "Segoe UI"]), t["text"], "c")
        if lit:
            text(p, x, py + 106, D.devices[i]["name"][:12], font(st, 11), t["muted"], "c")
    # strands from lit ports down to the router bus
    bus_y = 360
    box(p, (px, bus_y, pw, 34), t["surf"], t["border"], radius=4)
    text(p, px + 14, bus_y + 8, "ROUTER · 192.168.50.1", font(st, 13, True, ["Cascadia Mono", "Consolas"]), t["text"])
    for i, d in enumerate(D.devices[:n]):
        x = port_x[i]; wgt = 1.5 + 6 * (d["up"] + d["down"]) / vmax
        path = QPainterPath(); path.moveTo(x, py + ph); path.cubicTo(x, py + ph + 60, x + (640 - x) * .2, bus_y - 50, x + (640 - x) * .25, bus_y)
        col = (t["s1"], t["s2"], t["s3"])[i % 3]
        p.strokePath(path, pen(t["surf"] if not dark else "#000000", wgt + 2))
        p.strokePath(path, pen(col, wgt, [6, 3] if i % 3 == 1 else None))
    # traffic strands
    text(p, 40, 424, "Strands · %s" % D.span_label(), font(st, 15, True), t["text"])
    text(p, 40, 452, "01 DL", font(st, 12, True, ["Bahnschrift"]), t["s1"]); text(p, 40, 610, "02 UL", font(st, 12, True, ["Bahnschrift"]), t["s2"])
    cx, cw = 100, W - 140
    for lane, (vals, col, dash, y0) in enumerate(((D.down, t["s1"], None, 450), (D.up, t["s2"], [6, 3], 600))):
        hline(p, cx, cx + cw, y0 + 130, t["border"], 6)
        vm = min(max(vals + [1]), D.peak); pts = series_pts(vals, (cx, y0, cw, 130), vm)
        path = mono_path(pts)
        fill_under(p, path, pts, y0 + 130, col, .12, .12, y0, y0 + 130)
        p.strokePath(path, pen(col, 2.5, dash))
        p.strokePath(path, pen("#FFFFFF", .8, dash, a=.5 if dark else .7))  # lighter core
        clip_marks(p, pts, vals, vm, t["text"])
        text(p, cx + cw, y0 - 4, ("↓ " if lane == 0 else "↑ ") + rate(vals[-1] if vals[-1] else (D.now_down, D.now_up)[lane]), font(st, 13, True), t["text"], "r")

def blueprint(p, D, t, dark, st="Blueprint"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink = t["text"]
    for k in range(0, W, 10):
        vline(p, k, 0, H, ink, .5, .05 if k % 50 else .12)
    for k in range(0, H, 10):
        hline(p, 0, W, k, ink, .5, .05 if k % 50 else .12)
    # sheet border with zone letters and numbers
    bx, by, bw, bh = 24, 24, W - 48, H - 48
    box(p, (bx, by, bw, bh), None, ink, 2); box(p, (bx + 16, by + 16, bw - 32, bh - 32), None, ink, 1)
    for i in range(8):
        text(p, bx + 16 + (bw - 32) * (i + .5) / 8, by + 1, str(i + 1), font(st, 11), ink, "c")
        vline(p, bx + 16 + (bw - 32) * i / 8, by, by + 16, ink)
    for j, L in enumerate("ABCD"):
        text(p, bx + 8, by + 16 + (bh - 32) * (j + .5) / 4 - 6, L, font(st, 11), ink, "c")
    # drawing: elevation of traffic with 45° hatch fill
    gx, gy, gw, gh = 90, 90, 760, 330
    text(p, gx, gy - 36, "ELEVATION A — DATA RECEIVED", font(st, 15, True), ink)
    pts = series_pts(D.down, (gx, gy, gw, gh), D.peak)
    path = mono_path(pts)
    fp = QPainterPath(path); fp.lineTo(pts[-1][0], gy + gh); fp.lineTo(pts[0][0], gy + gh); fp.closeSubpath()
    p.save(); p.setClipPath(fp)
    for k in range(-gh, gw + gh, 8):
        p.setPen(pen(t["s1"], .8, a=.7)); p.drawLine(QPointF(gx + k, gy + gh), QPointF(gx + k + gh, gy))
    p.restore()
    p.strokePath(path, pen(ink, 1.25)); clip_marks(p, pts, D.down, D.peak, ink)
    p.strokePath(mono_path(series_pts(D.up, (gx, gy, gw, gh), D.peak)), pen(t["s2"], 1.25, [6, 3]))
    hline(p, gx, gx + gw, gy + gh, ink, 1.25)
    # dimension line for span, callout with leader at the peak
    dy = gy + gh + 26
    hline(p, gx, gx + gw, dy, ink, .8); vline(p, gx, dy - 8, dy + 8, ink, .8); vline(p, gx + gw, dy - 8, dy + 8, ink, .8)
    for ax, sgn in ((gx, 1), (gx + gw, -1)):
        a = QPainterPath(); a.moveTo(ax, dy); a.lineTo(ax + 10 * sgn, dy - 4); a.lineTo(ax + 10 * sgn, dy + 4); a.closeSubpath(); p.fillPath(a, C(ink))
    box(p, (gx + gw / 2 - 60, dy - 9, 120, 18), t["bg"]); text(p, gx + gw / 2, dy - 9, D.span_label().upper(), font(st, 12), ink, "c")
    ip = max(range(len(D.down)), key=lambda i: D.down[i]); kx, ky = pts[ip]
    p.setPen(pen(ink, .8)); p.drawLine(QPointF(kx, ky), QPointF(kx + 40, ky - 40)); p.drawLine(QPointF(kx + 40, ky - 40), QPointF(kx + 170, ky - 40))
    p.setBrush(C(ink)); p.drawEllipse(QPointF(kx, ky), 2.5, 2.5); p.setBrush(Qt.NoBrush)
    text(p, kx + 44, ky - 60, "PEAK " + rate(D.max), font(st, 13, True), ink)
    # schedule (parts list) of devices
    sx0, sy0 = 900, 90
    text(p, sx0, sy0 - 36, "SCHEDULE OF DEVICES", font(st, 15, True), ink)
    box(p, (sx0, sy0, 330, 26 + 26 * 7), None, ink, 1)
    for k, (lab, x) in enumerate((("NO.", sx0 + 8), ("ITEM", sx0 + 48), ("DATA", sx0 + 250))):
        text(p, x, sy0 + 6, lab, font(st, 11, True), ink)
    for i, d in enumerate(D.devices[:7]):
        yy = sy0 + 26 + i * 26
        hline(p, sx0, sx0 + 330, yy, ink, .6)
        text(p, sx0 + 8, yy + 6, "%02d" % (i + 1), font(st, 12), ink)
        text(p, sx0 + 48, yy + 6, d["name"][:22], font(st, 12), ink)
        text(p, sx0 + 322, yy + 6, size(d["up"] + d["down"]), font(st, 12), ink, "r")
    vline(p, sx0 + 40, sy0, sy0 + 26 + 26 * 7, ink, .6); vline(p, sx0 + 240, sy0, sy0 + 26 + 26 * 7, ink, .6)
    # notes
    text(p, 90, 500, "NOTES", font(st, 15, True), ink)
    notes = ["1. RATES IN BYTES PER SECOND, SAMPLED EACH SECOND.", "2. UPLOAD SHOWN DASHED (6-3).",
             "3. %d ALERTS ON RECORD, ALL INFORMATIONAL." % len(D.alerts), "4. PACKETS/S AT TIME OF DRAWING: %d." % D.now_pk]
    for i, s in enumerate(notes):
        text(p, 90, 530 + i * 24, s, font(st, 13), ink)
    # title block, bottom right
    tx, ty, tw, th = W - 24 - 16 - 460, H - 24 - 16 - 150, 460, 150
    box(p, (tx, ty, tw, th), t["bg"], ink, 2)
    hline(p, tx, tx + tw, ty + 60, ink); hline(p, tx, tx + tw, ty + 105, ink); vline(p, tx + 230, ty + 60, ty + th, ink)
    text(p, tx + 12, ty + 8, "HOME NETWORK — DASHBOARD", font(st, 20, True), ink)
    text(p, tx + 12, ty + 36, "MINIWIRESHARK · DEMO SURVEY", font(st, 12), ink)
    for (lab, val, x, y) in (("DOWN NOW", rate(D.now_down), tx + 12, ty + 64), ("UP NOW", rate(D.now_up), tx + 242, ty + 64),
                             ("SCALE", "1 : 1 s", tx + 12, ty + 109), ("SHEET", "1 OF 12", tx + 242, ty + 109)):
        text(p, x, y, lab, font(st, 10), t["muted"]); text(p, x, y + 14, val, font(st, 16, True), ink)

def studio(p, D, t, dark, st="Studio"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    # meter bridge: two VU meters
    box(p, (24, 20, W - 48, 250), t["surf"], t["border"], radius=8); hline(p, 32, W - 32, 21, "#FFFFFF", 1, .08)
    for k, (lab, v, col) in enumerate((("RECEIVE", D.now_down, t["s1"]), ("SEND", D.now_up, t["s2"]))):
        mx = 64 + k * 420; r = (mx, 40, 380, 210)
        box(p, r, "#E9E2CF" if dark else "#FFFFFF", t["border"], radius=6)
        cx, cy, R = mx + 190, 40 + 230, 190
        for i in range(21):
            a = math.radians(140 - i * 5)
            x1, y1 = cx + math.cos(a) * R * .86, cy - math.sin(a) * R * .86
            x2, y2 = cx + math.cos(a) * R * (.93 if i % 5 else .97), cy - math.sin(a) * R * (.93 if i % 5 else .97)
            p.setPen(pen("#1A1A1A", 1.5 if i % 5 == 0 else 1)); p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        p.setPen(pen("#1A1A1A", 1)); p.drawArc(QRectF(cx - R * .86, cy - R * .86, R * 1.72, R * 1.72), 40 * 16, 100 * 16)
        p.setPen(pen(t["accent"], 3)); p.drawArc(QRectF(cx - R * .9, cy - R * .9, R * 1.8, R * 1.8), 40 * 16, 20 * 16)
        f = math.log10(max(v, 1)) / math.log10(max(D.max, 10))
        a = math.radians(140 - 100 * min(1, f))
        p.setPen(pen("#1A1A1A", 2)); p.drawLine(QPointF(cx, cy - 8), QPointF(cx + math.cos(a) * R * .95, cy - math.sin(a) * R * .95))
        text(p, mx + 16, 52, lab, font(st, 13, True), "#1A1A1A"); text(p, mx + 364, 52, rate(v), font(st, 15, True), "#1A1A1A", "r")
        text(p, mx + 190, 206, "VU · log", font(st, 11), "#5E5C57", "c")
    # packets/s readout like a counter on the bridge
    box(p, (920, 40, 316, 210), "#000000" if dark else t["text"], radius=6)
    text(p, 940, 56, "PACKETS / S", font(st, 13, True), t["muted"] if dark else "#CFCCC4")
    text(p, 1216, 92, str(D.now_pk), font(st, 72, True), t["accent"], "r")
    text(p, 940, 214, D.span_label(), font(st, 12), t["muted"] if dark else "#CFCCC4")
    # channel strips, one per device
    n = min(len(D.devices), 8); sw = (W - 48) / 8
    vmax = max(x["up"] + x["down"] for x in D.devices) or 1
    for i in range(8):
        x = 24 + i * sw
        box(p, (x + 4, 290, sw - 8, H - 310), t["surf"], t["border"], radius=8)
        hline(p, x + 12, x + sw - 12, 291, "#FFFFFF", 1, .08)
        if i >= n:
            text(p, x + sw / 2, 300, "CH %d" % (i + 1), font(st, 12, True), t["muted"], "c")
            text(p, x + sw / 2, H - 60, "unused", font(st, 11), t["muted"], "c")
            continue
        d = D.devices[i]
        text(p, x + sw / 2, 300, "CH %d" % (i + 1), font(st, 12, True), t["muted"], "c")
        # segmented LED ladder for data share (height carries meaning, not red/green)
        lvl = (d["up"] + d["down"]) / vmax
        segs = 24; top, bot = 330, H - 110
        for s in range(segs):
            yy = bot - (s + 1) * (bot - top) / segs
            on = s < round(lvl * segs)
            box(p, (x + 22, yy + 1, 24, (bot - top) / segs - 3), t["accent"] if on else t["raised"], radius=1)
        # fader track and cap at the device's share
        fx = x + sw - 46; vline(p, fx, top, bot, "#000000" if dark else t["muted"], 4)
        cy = bot - lvl * (bot - top)
        box(p, (fx - 14, cy - 10, 28, 20), t["raised"], t["text"], radius=2); hline(p, fx - 12, fx + 12, cy, t["text"], 2)
        # scribble strip
        box(p, (x + 12, H - 92, sw - 24, 52), "#E9E2CF" if dark else "#FFFFFF", radius=2)
        text(p, x + sw / 2, H - 86, d["name"][:14], font(st, 12, True), "#1A1A1A", "c")
        text(p, x + sw / 2, H - 66, size(d["up"] + d["down"]), font(st, 11), "#5E5C57", "c")

def swiss(p, D, t, dark, st="Swiss"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    ink, red = t["text"], t["accent"]
    col = (W - 80) / 12
    gx = lambda c: 40 + c * col
    hline(p, 40, W - 40, 40, ink, 2)
    text(p, gx(0), 52, "Network", font(st, 16, True), ink); text(p, gx(3), 52, "Received now", font(st, 16), ink)
    text(p, gx(9), 52, "Demo data", font(st, 16), t["muted"])
    v = rate(D.now_down).split(" ")
    w1 = text(p, gx(3) - 8, 72, v[0], font(st, 200, True), ink)
    text(p, gx(3) + w1 + 10, 120, v[1], font(st, 40, True), red)
    box(p, (40, 330, W - 80, 10), red)
    # small multiples: one per device, same scale (shared y)
    text(p, gx(0), 360, "01", font(st, 40, True), red)
    text(p, gx(0), 410, "Per device", font(st, 16, True), ink)
    text(p, gx(0), 432, "same scale, %s" % D.span_label(), font(st, 13), t["muted"])
    vmax = max(x["up"] + x["down"] for x in D.devices) or 1
    for i, d in enumerate(D.devices[:6]):
        c0 = 3 + (i % 3) * 3; r0 = 360 + (i // 3) * 200
        hline(p, gx(c0), gx(c0) + col * 3 - 16, r0, ink, 2)
        text(p, gx(c0), r0 + 10, d["name"], font(st, 15, True), ink)
        text(p, gx(c0), r0 + 32, size(d["up"] + d["down"]), font(st, 13), t["muted"])
        hh = 100 * (d["up"] + d["down"]) / vmax
        box(p, (gx(c0), r0 + 170 - hh, col * 3 - 16, hh), ink if i else red)
        hline(p, gx(c0), gx(c0) + col * 3 - 16, r0 + 170, ink, 2)
    text(p, gx(0), 560, "02", font(st, 40, True), red)
    text(p, gx(0), 610, "Upload now", font(st, 16, True), ink)
    text(p, gx(0), 632, rate(D.now_up), font(st, 22, True), ink)
    text(p, gx(0), 668, "Packets / s", font(st, 16, True), ink)
    text(p, gx(0), 690, str(D.now_pk), font(st, 22, True), ink)

def root(p, D, t, dark, st="Root"):
    p.fillRect(0, 0, W, H, C(t["bg"]))
    f = font(st, 14); fb = font(st, 14, True)
    ch = QFontMetricsF(f).horizontalAdvance("M"); lh = 20
    green = t["accent"]
    # panes split by box-drawing rules
    def pane(x, y, w, h, title):
        box(p, (x, y, w, h), None, t["border"], 1)
        box(p, (x + 10, y - 9, QFontMetricsF(fb).horizontalAdvance(" %s " % title), 18), t["bg"])
        text(p, x + 10, y - 9, " %s " % title, fb, green)
    pane(16, 24, 790, 380, "traffic · braille")
    pane(822, 24, W - 838, 380, "devices")
    pane(16, 424, W - 32, 320, "log")
    # braille graph: 2x4 dots per cell, real samples
    cols_n = int(756 / ch); rows_n = 14
    n2 = cols_n * 2; src = D.down  # fit the samples to the pane width (max-pool, no invented points)
    vals = [max(src[int(i * len(src) / n2): max(int((i + 1) * len(src) / n2), int(i * len(src) / n2) + 1)]) for i in range(n2)] if len(src) >= n2 else [src[int(i * len(src) / n2)] for i in range(n2)]
    vmax = max(vals + [1])
    grid = [[0] * cols_n for _ in range(rows_n)]
    for i, v in enumerate(vals):
        cx = i // 2; dx = i % 2
        if cx >= cols_n: break
        hgt = int(round(v / vmax * rows_n * 4))
        for k in range(hgt):
            r = rows_n - 1 - k // 4; dy = 3 - k % 4
            bit = (0x40, 0x04, 0x02, 0x01)[3 - dy] if dx == 0 else (0x80, 0x20, 0x10, 0x08)[3 - dy]
            grid[r][cx] |= bit
    for r in range(rows_n):
        s = "".join(chr(0x2800 + b) for b in grid[r])
        text(p, 32, 48 + r * 17, s, font(st, 14, families=["Cascadia Mono", "Segoe UI Symbol", "Consolas"]), t["s1"])
    text(p, 32, 48 + rows_n * 17 + 30, "rx %s  tx %s  peak %s  %s" % (rate(D.now_down), rate(D.now_up), rate(D.max), D.span_label()), f, t["text"])
    # htop-like bars
    vmax = max(x["up"] + x["down"] for x in D.devices) or 1
    nb = 18
    for i, d in enumerate(D.devices[:8]):
        y = 44 + i * 2 * lh
        n = int(round((d["up"] + d["down"]) / vmax * nb))
        text(p, 838, y, "%-16s" % d["name"][:16], f, t["text"])
        text(p, 838, y + lh, "[", f, t["muted"])
        text(p, 838 + ch, y + lh, "|" * n, fb, t["s1"])
        text(p, 838 + ch * (1 + n), y + lh, " " * (nb - n) + "] " + size(d["up"] + d["down"]), f, t["muted"])
    # log: real alert lines
    for i, a in enumerate(D.alerts[:6]):
        text(p, 32, 444 + i * lh, "%-5s %s" % (a["sev"].lower()[:4], a["text"]), f, t["text"] if a["sev"] != "INFO" else t["muted"])
    for i, (n_, b) in enumerate(D.protocols[:5]):
        text(p, 700, 444 + i * lh, "%-6s %10s" % (n_, size(b)), f, t["text"])
    for i, (n_, k) in enumerate(D.sites[:5]):
        text(p, 980, 444 + i * lh, "%-14s %4d req" % (n_, k), f, t["text"])
    text(p, 32, 444 + 7 * lh, "pkt/s %d" % D.now_pk, f, t["text"])
    text(p, 32 + ch * 12, 444 + 7 * lh, "█", f, green)
    # tmux status line
    box(p, (0, H - 30, W, 30), green)
    text(p, 8, H - 26, "[mw] 0:dashboard* 1:devices 2:alerts 3:map", fb, t["bg"])
    text(p, W - 8, H - 26, "demo · %d dev" % len(D.devices), fb, t["bg"], "r")

def phosphor(p, D, t, dark, st="Phosphor"):
    p.fillRect(0, 0, W, H, C("#000000" if dark else "#D8DDD3"))
    box(p, (16, 16, W - 32, H - 32), t["bg"], None, radius=28)
    ink, dim = t["text"], t["muted"]
    if not dark:  # green-bar paper bands
        for k in range(0, H, 48):
            p.fillRect(QRectF(16, 16 + k, W - 32, 24), C(t["raised"]))
    f = font(st, 16); fb = font(st, 16, True)
    text(p, 56, 44, "MINIWIRESHARK MONITOR  ·  DEMO", fb, ink)
    text(p, W - 56, 44, "T+%04d S" % D.span, f, dim, "r")
    # full-width vector trace
    sx, sy, sw, sh = 56, 90, W - 112, 380
    for k in range(1, 10):
        vline(p, sx + sw * k / 10, sy, sy + sh, dim, 1, .4, [1, 6])
    for k in range(1, 5):
        hline(p, sx, sx + sw, sy + sh * k / 5, dim, 1, .4, [1, 6])
    pts = series_pts(D.down, (sx, sy, sw, sh), D.peak)
    path = mono_path(pts)
    if dark: glow(p, path, t["s1"], 10, .55)
    p.strokePath(path, pen(ink if dark else t["s1"], 1.5)); clip_marks(p, pts, D.down, D.peak, ink)
    p.strokePath(mono_path(series_pts(D.up, (sx, sy, sw, sh), D.peak)), pen(dim if dark else t["s2"], 1.5, [5, 4]))
    text(p, sx, sy + sh + 10, "RX ━━  TX ╍╍  " + D.span_label().upper(), f, dim)
    # uppercase readout
    y = 520
    lines = ["RX NOW    %12s" % rate(D.now_down).upper(), "TX NOW    %12s" % rate(D.now_up).upper(),
             "PEAK      %12s" % rate(D.max).upper(), "PKT/S     %12d" % D.now_pk]
    for i, s in enumerate(lines):
        text(p, 56, y + i * 30, s, fb, ink)
    for i, d in enumerate(D.devices[:7]):
        text(p, 560, y + i * 30 - 30 * (i > 6), "%-22s %10s" % (d["name"].upper()[:22], size(d["up"] + d["down"])), f, ink if i == 0 else dim)
    text(p, 56, y + 5 * 30, "READY.", fb, ink)
    box(p, (56 + QFontMetricsF(fb).horizontalAdvance("READY. "), y + 5 * 30 + 2, 12, 18), ink)
    if dark:  # scanlines
        for k in range(16, H - 16, 3):
            hline(p, 16, W - 16, k, "#000000", 1, .18)
    # curved glass: corner vignette inside a thick tube bezel, so it reads as a CRT, not a scope screen
    from PySide6.QtGui import QRadialGradient
    g = QRadialGradient(W / 2, H / 2, W * .62); g.setColorAt(.6, C("#000000", 0)); g.setColorAt(1, C("#000000", .55 if dark else .18))
    glass = QPainterPath(); glass.addRoundedRect(QRectF(16, 16, W - 32, H - 32), 28, 28)
    p.fillPath(glass, QBrush(g))
    p.setPen(pen("#1C1C1A" if dark else "#9AA394", 14)); p.drawRoundedRect(QRectF(9, 9, W - 18, H - 18), 34, 34)

DRAW = dict(Sleek=sleek, Signal=signal, Atlas=atlas, Scope=scope, Fiber=fiber, Blueprint=blueprint, Studio=studio,
            Swiss=swiss, Root=root, Phosphor=phosphor)

def render(style, dark, D):
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.black)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    DRAW[style](p, D, TOK[style][0 if dark else 1], dark)
    p.end()
    return img

if __name__ == "__main__":
    app = QGuiApplication(sys.argv[:1])
    D = Data(json.load(open(sys.argv[1], encoding="utf-8")))
    out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    for s in (sys.argv[3:] or STYLES):
        for dark in (True, False):
            render(s, dark, D).save(os.path.join(out, "%s-%s.png" % (s.lower(), "dark" if dark else "light")))
    print("ok", out)
