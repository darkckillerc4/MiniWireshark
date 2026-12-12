"""MiniWireshark V6 Modern on Qt: the style engine (see CONTRACT.md).

One palette source (themes/modern-pack.json, schema 2), one type scale, one spacing/radius/focus spec,
the number formatter wrappers, the shared painted primitives (card, severity mark, empty state,
elevation, motion) and one Dashboard composition per style that follows the viewport (layout(w, h)).
Views ask `palette()/tokens()` and `paint_dashboard(p, w, h, data)`; apply() only adds to the shell's look.
"""
import json
import math
import os
import time
from collections import Counter

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QRadialGradient, QPainter, QPainterPath,
                           QPen, QFontMetricsF)

# ---- the pack: palette, fonts, radius, motion. Embedded copy is only the fallback when the file is missing.
_PACK_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "themes", "modern-pack.json")
_FALLBACK = {  # bg surf raised text muted accent border s1 s2 s3 (dark, light): used only if the pack cannot be read
    "dark": dict(bg="#0D0E10", surf="#17181C", raised="#202126", text="#ECECEF", muted="#AAADB6", accent="#7EA8FF", border="#2A2C32",
                 s1="#7EA8FF", s2="#F2A65A", s3="#2AA6B8"),
    "light": dict(bg="#F4F5F8", surf="#FCFCFD", raised="#F0F1F4", text="#16181D", muted="#4B4F5C", accent="#2A5BD7", border="#E6E8EE",
                  s1="#2A5BD7", s2="#D96A1C", s3="#7C5CE0")}
STYLES = ["Sleek", "Signal", "Atlas", "Scope", "Fiber", "Blueprint", "Studio", "Swiss", "Root", "Phosphor"]


def _load_pack():
    try:
        with open(_PACK_FILE, "rb") as f:
            pk = json.loads(f.read().decode("utf-8"))
        if isinstance(pk.get("v2"), dict):
            return pk
    except (OSError, ValueError):
        pass
    fb = {k: {"dark": dict(v for v in _FALLBACK["dark"].items()), "light": dict(_FALLBACK["light"])} for k in STYLES}
    return {"v2": {"palette": fb, "fonts": {}, "radius": {}, "motion": {}}}


PACK = _load_pack()
_V2 = PACK["v2"]
_BASEKEYS = ("bg", "side", "surf", "raised", "text", "muted", "faint", "accent", "on_accent", "focus", "border", "edge", "s1", "s2", "s3",
             "good", "warn", "warn_dot", "danger", "info", "select", "link", "warn_bg", "danger_bg", "good_bg", "info_bg",
             "kind_device", "kind_lookup", "kind_secure", "kind_other", "kind_alert", "screen", "panel", "panel_edge", "rail", "panel_text")


def palette(style, dark):
    """The ONE token source: themes/modern-pack.json v2 (a fresh dict every call)."""
    k = style if style in _V2["palette"] else "Sleek"
    t = dict(_V2["palette"][k]["dark" if dark else "light"])
    fb = _FALLBACK["dark" if dark else "light"]
    for key in _BASEKEYS:
        t.setdefault(key, fb.get(key) or t.get("surf") or t.get("bg") or "#808080")
    return t


def kind_set(style, dark):
    t = palette(style, dark)
    return dict(device=t["kind_device"], lookup=t["kind_lookup"], secure=t["kind_secure"],
                other=t["kind_other"] or None, alert=t["kind_alert"] or None)


# ---- type scale, metrics, fonts
TYPE = dict(caption=12, body=14, label=14, heading=18, title=24, display=40)
_M = dict(control_h=32, page_margin=24, page_margin_narrow=16)
METRICS = {
    s: dict(_M, radius=_V2["radius"].get(s, 0), row_h=dict(Sleek=60, Signal=44, Atlas=36, Scope=34, Fiber=52, Blueprint=32, Studio=44, Swiss=52, Root=24, Phosphor=28).get(s, 40),
            gutter=dict(Swiss=24, Root=8, Phosphor=8, Blueprint=16).get(s, 16),
            ring=dict(w=2, offset=2, kind=dict(Root="square", Phosphor="dotted", Blueprint="dotted", Swiss="square", Signal="square").get(s, "solid")))
    for s in STYLES}
FLOOR = 12  # smallest painted text, px


def font_stack(style, role="sans"):
    fs = _V2.get("fonts", {}).get(style if style in STYLES else "Sleek") or {}
    if role == "body":
        role = fs.get("body", "sans")
    out = list(fs.get(role) or fs.get("sans") or ["Segoe UI", "sans-serif"])
    for g in ("monospace", "sans-serif", "serif"):  # generic names last, so Linux/macOS never fall to a random face
        pass
    want = "monospace" if role == "mono" else "serif" if role == "serif" else "sans-serif"
    if want not in out and not any(x in ("monospace", "sans-serif", "serif") for x in out):
        out.append(want)
    return out


def font_css(style, role="sans"):
    return ", ".join('"%s"' % f if f not in ("monospace", "sans-serif", "serif") else f for f in font_stack(style, role))


FONTS = {s: font_stack(s, "body") for s in STYLES}  # kept for callers that read the old name
_NO_BOLD = ("Phosphor",)   # Lucida Console has no bold: brightness carries emphasis there


def font(style, px, bold=False, families=None, role=None, track=None):
    f = QFont()
    f.setFamilies(families or font_stack(style, role or "body"))
    f.setPixelSize(int(max(px, FLOOR)))
    f.setBold(bool(bold) and style not in _NO_BOLD)
    fam = (families or font_stack(style, role or "body"))
    if any(x == "monospace" for x in fam) or role == "mono":
        f.setStyleHint(QFont.Monospace)
    elif "serif" in fam and "sans-serif" not in fam:
        f.setStyleHint(QFont.Serif)
    else:
        f.setStyleHint(QFont.SansSerif)
    if track is not None:
        f.setLetterSpacing(QFont.AbsoluteSpacing, track)
    return f


def num_font(style, px, bold=False, role=None):
    """Tabular + lining figures: every numeric column and readout."""
    f = font(style, px, bold, role=role)
    for tag in ("tnum", "lnum"):
        try:
            f.setFeature(QFont.Tag(tag), 1)
        except Exception:                            # noqa: BLE001
            pass
    return f


def head_font(style, px, bold=True):
    """Heading character per style (tracking, role)."""
    role = "display"
    track = {"Sleek": -0.5, "Fiber": 0.5, "Swiss": -1.0}.get(style)
    return font(style, px, bold, role=role, track=track)


# ---- helpers
def C(h, a=None):
    c = QColor(h)
    if a is not None:
        c.setAlphaF(a)
    return c


_TR = {}


def T_(s):
    """Interface words in the user's language (the core's catalog); memoised per locale."""
    if CORE is None or not s:
        return s
    key = (getattr(CORE, "CURRENT_LOCALE", "en"), s)
    v = _TR.get(key)
    if v is None:
        try:
            v = CORE.translate_text(s)
        except Exception:                            # noqa: BLE001
            v = s
        _TR[key] = v
    return v


def text(p, x, y, s, f, col, align="l", w=None, raw=False):
    """Draw s with its top at y. s is an English key and is translated unless raw=True (names, IPs, numbers)."""
    if not raw and s and any(c.isalpha() for c in s):
        s = T_(s)
    p.setFont(f); p.setPen(C(col) if isinstance(col, str) else col)
    fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
    if align == "r": x -= tw
    elif align == "c": x -= tw / 2
    p.drawText(QPointF(x, y + fm.ascent()), s)
    return tw


def tw_(s, f, raw=False):
    if not raw and s and any(c.isalpha() for c in s):
        s = T_(s)
    return QFontMetricsF(f).horizontalAdvance(s)


# ---- number formatting: one canonical SI formatter (CORE's when it ships it, else this one)
def _loc():
    return getattr(CORE, "CURRENT_LOCALE", "en") if CORE is not None else "en"


def _dec(s):
    return s.replace(".", ",") if _loc() in ("fr", "es") else s


def _unit(u):
    if _loc() == "fr":
        return u.replace("B", "o")
    return u


def _scaled(b, units, axis):
    b = float(b)
    for i, u in enumerate(units):
        if b < 1000 or i == len(units) - 1:
            if i == 0:
                return "%d" % round(b), _unit(u)
            v = ("%.0f" if b >= 99.5 else "%.1f" if b >= 9.95 else "%.2f") % b
            if axis and "." in v:
                v = v.rstrip("0").rstrip(".")
            return _dec(v), _unit(u)
        b /= 1000.0


def split_rate(b, axis=False):
    return _scaled(max(b, 0), ("B/s", "kB/s", "MB/s", "GB/s"), axis)


def fmt_rate(b, axis=False):
    f = getattr(CORE, "format_rate", None) if CORE is not None else None
    if f:
        try:
            return f(b, axis=axis)
        except Exception:                            # noqa: BLE001
            pass
    v, u = split_rate(b, axis)
    return "%s %s" % (v, u)


def fmt_size(b):
    f = getattr(CORE, "format_size", None) if CORE is not None else None
    if f:
        try:
            return f(b)
        except Exception:                            # noqa: BLE001
            pass
    v, u = _scaled(max(b, 0), ("B", "kB", "MB", "GB"), False)
    return "%s %s" % (v, u)


def fmt_axis(v):
    if v <= 0:
        return "0"
    f = getattr(CORE, "axis_number", None) if CORE is not None else None
    return fmt_rate(v, axis=True)


def fmt_duration(s):
    f = getattr(CORE, "format_duration", None) if CORE is not None else None
    if f:
        try:
            return f(s)
        except Exception:                            # noqa: BLE001
            pass
    s = int(round(s))
    if s < 60:
        return T_("%d s") % s
    return (T_("%d min") % (s // 60)) if s % 60 == 0 else (T_("%d min %02d s") % (s // 60, s % 60))


def fmt_count(n, one, many):
    return T_(one if n == 1 else many) % n if "%d" in (one if n == 1 else many) else "%d %s" % (n, T_(one if n == 1 else many))


rate = fmt_rate   # old names, kept as aliases (R3)
size = fmt_size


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


def dot(p, x, y, r, col, ring=None, a=None):
    """A filled dot, optionally with a 2 px surface ring so it never melts into the line under it."""
    if ring:
        p.setPen(Qt.NoPen); p.setBrush(C(ring)); p.drawEllipse(QPointF(x, y), r + 2, r + 2)
    p.setPen(Qt.NoPen); p.setBrush(C(col, a)); p.drawEllipse(QPointF(x, y), r, r); p.setBrush(Qt.NoBrush)


def nice(v):
    e = 10 ** math.floor(math.log10(max(v, 1)))
    return next(m * e for m in (1, 2, 2.5, 5, 10) if m * e >= v)


def fit(s, f, w, mode="right"):
    """Shorten to w. Elides on the RIGHT by default; mode="middle" only for paths and MACs."""
    fm = QFontMetricsF(f)
    if fm.horizontalAdvance(s) <= w:
        return s
    if mode == "middle":
        while len(s) > 4 and fm.horizontalAdvance(s) > w:
            k = len(s) // 2; s = s[:k - 1] + s[k + 1:]
        k = len(s) // 2
        return s[:k - 1] + "…" + s[k:]
    while len(s) > 1 and fm.horizontalAdvance(s + "…") > w:
        s = s[:-1]
    return s.rstrip() + "…"


def wrap(s, f, w, lines=2):
    """Word-wrap into at most `lines` lines; the last one is elided if the text still does not fit."""
    fm = QFontMetricsF(f); out = []; cur = ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if fm.horizontalAdvance(trial) <= w or not cur:
            cur = trial
        else:
            out.append(cur); cur = word
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]; out[-1] = fit(out[-1] + " …", f, w)
    return [fit(x, f, w) for x in out] or [""]


def trace(pts, D, sw, linear=False, step=False):
    """One series as a path. Steps while data is short; then a monotone curve, or straight segments for the drawn styles."""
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
    """The area between a trace and the baseline y=base (both ends drop straight down)."""
    fp = QPainterPath(path)
    fp.lineTo(fp.currentPosition().x(), base); fp.lineTo(path.elementAt(0).x, base); fp.closeSubpath()
    return fp


# ---- module state and motion
APP = CORE = None
STATE = {"style": "", "dark": False, "pal": ""}
MOTION = {s: dict(_V2.get("motion", {}).get(s, dict(ms=0, ease="Linear", signature=""))) for s in STYLES}
_ANIM = {"last": 0.0, "t0": 0.0, "lev": {}}


def reduced_motion():
    if os.environ.get("MW_REDUCED_MOTION") or os.environ.get("MW_REDUCE_MOTION"):
        return True
    return bool(STATE.get("reduce"))


def _clock():
    """Seconds since this Dashboard was opened (a gap of >1 s between paints = reopened)."""
    now = time.monotonic()
    if now - _ANIM["last"] > 1.0:
        _ANIM["t0"] = now
    _ANIM["last"] = now
    return now - _ANIM["t0"], now


def _live(p, ms=50):
    """Ask the widget under p to repaint (the canvas stops when hidden: paintEvent stops coming)."""
    if reduced_motion():
        return
    dev = p.device()
    if hasattr(dev, "update"):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(ms, dev.update)


# ---- Data: the live model in the shape the compositions draw
M_, PAD, GAP = 32, 24, 16
T12, T14, T18, T24 = 12, 14, 18, 24
SLOTS = 60
SMOOTH_FROM = 24
DASH = [4, 3]       # upload, in every style
B = 5


def _hum(d):
    return d


class Data:
    def __init__(self, d):
        self.raw = d
        down, up, pk = d["bytes_down"], d["bytes_up"], d["packets"]
        first = next((i for i, v in enumerate(down) if v or up[i]), len(down) - 1)
        first = min(first, len(down) - 20)
        self.down, self.up, self.pk = down[first:], up[first:], pk[first:]
        self.span = len(self.down)
        self.max = max(self.down + [1]); self.max_at = self.span - 1 - self.down[::-1].index(self.max)
        self.up_peak = max(self.up + [1])
        self.devices = d["devices"]; self.sites = d["sites"]; self.alerts = d["alerts"]; self.protocols = d["protocols"]
        self.warn = [a for a in self.alerts if a["sev"] in ("WARNING", "CRITICAL", "HIGH", "DANGER")]
        self.bin = B
        def bins(s, f):
            s = s[len(s) % B:][-SLOTS * B:]
            return [f(s[i:i + B]) for i in range(0, len(s), B)] or [0]
        mean = lambda c: sum(c) / len(c)
        self.dn_mean, self.dn_max = bins(self.down, mean), bins(self.down, max)
        self.up_mean, self.up_max = bins(self.up, mean), bins(self.up, max)
        self.pk_mean = bins(self.pk, mean)
        self.nb = len(self.dn_mean)
        self.step = self.nb < SMOOTH_FROM
        self.top = nice(max(self.dn_mean + [1]) * 1.1)
        # honest axis: spans the data plus 15%, never less than 20 s (4 bins), never more than 5 min
        self.slots = max(4, min(SLOTS, int(math.ceil(self.nb * 1.15))))
        self.win = max(1, -(-self.slots * B // 60))
        self.axis_s = self.slots * B
        self.now_down, self.now_up, self.now_pk = self.dn_mean[-1], self.up_mean[-1], round(self.pk_mean[-1])
        st = d.get("status") or {}
        self.level = st.get("level") or ("warn" if self.warn else "ok")
        self._head, self._det = st.get("headline"), st.get("detail")
        self.folio = d.get("folio") or ""
        self.count = st.get("count", len(self.warn))
        self.unnamed = [x for x in self.devices if x.get("unnamed")]

    def X(self, x, w, i):
        return x + w * (self.slots - self.nb + i) / max(self.slots - 1, 1)

    def sw(self, w):
        return w / max(self.slots - 1, 1)

    def span_label(self):
        return T_("last %d min") % self.win

    def ago(self, i):
        return T_("%s ago") % fmt_duration(self.span - 1 - i)

    def status(self):
        if self._head:
            return self._head
        if not self.warn:
            return T_("Your network looks fine")
        n = len(self.warn)
        return T_("1 thing to check") if n == 1 else T_("%d things to check") % n

    def detail(self):
        if self._det is not None:
            return self._det
        if not self.warn:
            n = len(self.devices)
            return T_("1 device seen, nothing unusual") if n == 1 else T_("%d devices seen, nothing unusual") % n
        extra = len(self.warn) - 2
        return "  ·  ".join(a["text"] for a in self.warn[:2]) + ((T_("  ·  %d more") % extra) if extra > 0 else "")

    def busy(self):
        return sorted(self.devices, key=lambda d: -(d["up"] + d["down"]))

    def active(self):
        return len([d for d in self.devices if d["state"] == "ACTIVE"])


def tone_of(D, t):
    return {"ok": t["good"], "notice": t["info"], "warn": t["warn"], "danger": t["danger"], "unknown": t["muted"]}.get(D.level, t["good"])


# ---- the chart: download above zero, upload below, one scale, an honest time axis
def legend(p, x, y, items, f, t, style):
    """Swatches at the plot's top-left: 18 px sample + label in the TEXT ink (never the series colour)."""
    cx = x
    for lab, col, dashed, val in items:
        if dashed:
            p.setPen(pen(col, 2, DASH)); p.drawLine(QPointF(cx, y + 7), QPointF(cx + 18, y + 7))
        else:
            hline(p, cx, cx + 18, y + 7, col, 3)
        s = T_(lab) + ("  " + val if val else "")
        cx += 24 + text(p, cx + 24, y, s, f, t["text"], raw=True) + 20
    return cx


def mirror(p, r, D, t, dark, st, line=2.0, step=False, linear=False, fill=.22, band=True, grid=True, labels=True,
           ink=None, up_col=None, dn_col=None, f=None, legend_on=True, under=False, ticks=3, area_hatch=False):
    """Download above zero, upload below, same scale, on the honest axis (fills in from the right).
    The plot rect is (x, y, w, h); legend, ticks and the peak label live in the 28 px above and the 22 px below."""
    x, y, w, h = r
    ink = ink or t["muted"]; dn_col = dn_col or t["s1"]; up_col = up_col or t["s2"]
    f = f or font(st, T12)
    top = D.top
    lower = max(28, min(h * .35, h * max(D.up_max + [1]) / (top + max(D.up_max + [1]))))
    mid = y + h - lower
    ppb = (mid - y) / top
    sw = D.sw(w)
    dn = [(D.X(x, w, i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_mean)]
    up = [(D.X(x, w, i), mid + max(1.0, min(v * ppb, lower - 2))) for i, v in enumerate(D.up_mean)]
    x_data = D.X(x, w, 0)
    if x_data - x > 3 * sw and labels:  # the unfilled left: say so instead of leaving it looking empty
        p.fillRect(QRectF(x, y, x_data - x, h), C(t["text"], .04))
        text(p, x + 6, y + 4, "no data before this", font(st, FLOOR), t["muted"])
    if grid:
        for k in (ticks == 3 and (.5, 1) or (1,)):
            hline(p, x, x + w, mid - (mid - y) * k, t["text"], 1, .08)
            if labels:
                text(p, x - 8, mid - (mid - y) * k - 8, fmt_axis(top * k), f, ink, "r", raw=True)
    path = trace(dn, D, sw, linear, step)
    if band and not D.step:
        hi = [(D.X(x, w, i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_max)]
        bp = trace(hi, D, sw, linear, step); bp.connectPath(path.toReversed()); bp.closeSubpath()
        p.fillPath(bp, C(dn_col, .10 if dark else .08))
    if fill:
        g = QLinearGradient(0, y, 0, mid); g.setColorAt(0, C(dn_col, fill)); g.setColorAt(1, C(dn_col, 0))
        p.fillPath(close_to(path, mid), QBrush(g))
    if under:  # the one legitimate bloom: a wide, faint under-stroke
        p.strokePath(path, pen(dn_col, line * 3, a=.14))
    p.strokePath(path, pen(dn_col, line))
    p.strokePath(trace(up, D, sw, linear, step), pen(up_col, max(1.5, line * .75), DASH))
    hline(p, x, x + w, mid, t["text"], 1, .35)
    if labels:
        text(p, x - 8, mid - 6, "0", f, ink, "r", raw=True)
    for (ex, ey), col in ((dn[-1], dn_col), (up[-1], up_col)):
        dot(p, ex, ey, 4, col, ring=t["surf"])
    if labels:
        base = y + h + 8
        text(p, x, base, T_("%s ago") % fmt_duration(D.axis_s), f, ink, raw=True)
        text(p, x + w / 2, base, T_("%s ago") % fmt_duration(D.axis_s / 2), f, ink, "c", raw=True)
        text(p, x + w, base, "now", f, ink, "r")
    lg_end = x
    if legend_on and labels:
        lg_end = legend(p, x, y - 32, (("Download", dn_col, False, fmt_rate(D.now_down)), ("Upload", up_col, True, fmt_rate(D.now_up))), f, t, st)
    if D.max > D.top * 0.0 and labels:  # peak: ring on the real bin, 1 px leader up to its label
        k = max(range(D.nb), key=lambda i: D.dn_max[i])
        bx, by = D.X(x, w, k), mid - min(D.dn_max[k], top) * ppb
        lab = T_("peak %s") % fmt_rate(D.dn_max[k])
        lw_ = tw_(lab, f, True)
        lx = min(max(bx, max(lg_end + 16, x) + lw_ / 2), x + w - lw_ / 2)
        if lx - lw_ / 2 >= lg_end + 8:
            text(p, lx, y - 32, lab, f, t["text"], "c", raw=True)
            if by - 6 > y - 14:
                vline(p, bx, y - 14, by - 6, t["text"], 1, .6)
            dot(p, bx, by, 4, dn_col, ring=t["surf"])
            if D.dn_max[k] > top:  # clipped: a small chevron cap says the bin goes on past the axis
                cap = QPainterPath(); cap.moveTo(bx - 4, by - 6); cap.lineTo(bx, by - 11); cap.lineTo(bx + 4, by - 6)
                p.setBrush(Qt.NoBrush); p.strokePath(cap, pen(t["text"], 1.5))
    return mid


def ranked(p, x, y, w, rows, t, st, col, gap=40, bar=6, f=None, fv=None, ticks=False, raw_names=True, unit=fmt_size):
    vmax = max([v for _n, v in rows] + [1])
    f = f or font(st, T14); fv = fv or num_font(st, T14)
    for i, (name, v) in enumerate(rows):
        yy = y + i * gap
        vw = QFontMetricsF(fv).horizontalAdvance(unit(v)) + 16
        text(p, x, yy, fit(name, f, w - vw), f, t["text"], raw=raw_names)
        text(p, x + w, yy, unit(v), fv, t["muted"], "r", raw=True)
        box(p, (x, yy + 22, w, bar), t["border"], radius=bar / 2)
        box(p, (x, yy + 22, max(bar, w * v / vmax), bar), col, radius=bar / 2)
    if ticks:
        for k, lab in ((0, "0"), (.5, "50%"), (1, "100%")):
            text(p, x + w * k, y + len(rows) * gap - 4, lab, font(st, FLOOR), t["muted"], "l" if k == 0 else "c" if k < 1 else "r", raw=True)


def status_mark(p, cx, cy, s, st, level, t, tone=None):
    """The page's status mark: one shape per style (never the shared dot), colour repeats the words."""
    col = tone or {"ok": t["good"], "notice": t["info"], "warn": t["warn"], "danger": t["danger"], "unknown": t["muted"]}.get(level, t["good"])
    p.save(); p.setPen(Qt.NoPen); p.setBrush(C(col)); r = s / 2
    if st == "Signal":
        p.drawRect(QRectF(cx - r, cy - r, s, s))
    elif st == "Atlas":      # compass point: diamond + four ticks
        pp = QPainterPath(); pp.moveTo(cx, cy - r); pp.lineTo(cx + r * .55, cy); pp.lineTo(cx, cy + r); pp.lineTo(cx - r * .55, cy); pp.closeSubpath(); p.drawPath(pp)
        p.setPen(pen(col, 1)); p.drawLine(QPointF(cx - r - 3, cy), QPointF(cx - r * .6, cy)); p.drawLine(QPointF(cx + r * .6, cy), QPointF(cx + r + 3, cy))
    elif st == "Blueprint":  # revision triangle
        pp = QPainterPath(); pp.moveTo(cx, cy - r); pp.lineTo(cx + r, cy + r * .8); pp.lineTo(cx - r, cy + r * .8); pp.closeSubpath()
        p.setBrush(Qt.NoBrush); p.setPen(pen(col, 1.5)); p.drawPath(pp)
    elif st == "Scope":      # trace cursor: bar with a notch
        p.drawRect(QRectF(cx - 1.5, cy - r, 3, s)); p.drawRect(QRectF(cx - r, cy - r, s, 3))
    elif st == "Studio":     # lit LED in a bezel
        p.setBrush(C(t["rail"])); p.drawEllipse(QPointF(cx, cy), r + 2, r + 2); p.setBrush(C(col)); p.drawEllipse(QPointF(cx, cy), r - 1, r - 1)
    elif st == "Fiber":      # glowing LED
        p.setBrush(C(col, .25)); p.drawEllipse(QPointF(cx, cy), r + 4, r + 4); p.setBrush(C(col)); p.drawEllipse(QPointF(cx, cy), r - 1, r - 1)
    elif st == "Swiss":
        p.drawRect(QRectF(cx - r, cy - r, s, s * .5)); 
    else:
        p.drawEllipse(QPointF(cx, cy), r - 1, r - 1)
    p.restore()


def head_block(p, x, y, w, D, t, st, size=26, detail_lines=2, tone=None, mono=False, mark=True):
    """The page's one headline: status sentence + reasons wrapped to 2 lines. Returns the bottom y."""
    f = head_font(st, size, True) if not mono else font(st, size, True, role="mono")
    f2 = font(st, 15 if size >= 24 else T14, role="mono" if mono else None)
    fm = QFontMetricsF(f); x0 = x
    if mark:
        status_mark(p, x + 8, y + fm.ascent() * .62, 14, st, D.level, t, tone); x += 28
    text(p, x, y, fit(D.status(), f, w - (x - x0)), f, t["text"], raw=True)
    yy = y + fm.height() + 4
    for ln in wrap(D.detail(), f2, w - (x - x0), detail_lines):
        text(p, x, yy, ln, f2, t["text"], raw=True); yy += QFontMetricsF(f2).height() + 2
    return yy


def stat(p, x, y, label, value, unit, st, t, vpx=32, w=None, num_col=None, sub=None):
    """One stat-tile grammar: label 12, value 32-40, unit 16 on the figure's baseline."""
    fl = font(st, T12); fv = num_font(st, vpx, True); fu = font(st, 16)
    text(p, x, y, label, fl, t["muted"])
    asc_v = QFontMetricsF(fv).ascent()
    y1 = y + 18
    wv = text(p, x, y1, value, fv, num_col or t["text"], raw=True)
    if unit:
        text(p, x + wv + 4, y1 + asc_v - QFontMetricsF(fu).ascent(), unit, fu, t["muted"], raw=True)
    if sub:
        text(p, x, y1 + QFontMetricsF(fv).height() + 2, sub, font(st, T12), t["muted"], raw=True)
    return y1 + QFontMetricsF(fv).height()


def rate_stat(p, x, y, label, b, st, t, vpx=32, sub=None, num_col=None):
    v, u = split_rate(b)
    return stat(p, x, y, label, v, u, st, t, vpx, num_col=num_col, sub=sub)


# ---- shared painted primitives (interface 1A)
def card_metrics(style):
    return dict(Sleek=dict(pad=24, radius=14, head_h=44), Signal=dict(pad=16, radius=0, head_h=36), Atlas=dict(pad=22, radius=0, head_h=44),
                Scope=dict(pad=18, radius=3, head_h=34), Fiber=dict(pad=20, radius=10, head_h=40), Blueprint=dict(pad=16, radius=0, head_h=34),
                Studio=dict(pad=18, radius=6, head_h=38), Swiss=dict(pad=0, radius=0, head_h=40), Root=dict(pad=12, radius=0, head_h=22),
                Phosphor=dict(pad=12, radius=0, head_h=24)).get(style, dict(pad=20, radius=8, head_h=40))


def _r(rect):
    return rect if isinstance(rect, QRectF) else QRectF(*rect)


def paint_elevation(p, rect, style, t, level, radius=0, dark=False):
    """Depth tokens. Flat on purpose in Swiss/Blueprint/Root and in Legacy (style "")."""
    if not style or style in ("Swiss", "Blueprint", "Root") or level <= 0:
        return
    r = _r(rect); p.save()
    if style == "Sleek":
        for off, a in ((1, .035), (3, .035), (7, .03)):
            p.setPen(Qt.NoPen); p.setBrush(C("#000000", a * (2.5 if dark else 1))); p.drawRoundedRect(r.adjusted(off * .5, off, -off * .5, off), radius, radius)
    elif style == "Studio":
        p.setPen(pen("#FFFFFF", 1, a=.12)); p.drawLine(r.topLeft() + QPointF(1, 1), r.topRight() + QPointF(-1, 1)); p.drawLine(r.topLeft() + QPointF(1, 1), r.bottomLeft() + QPointF(1, -1))
        p.setPen(pen("#000000", 1, a=.35)); p.drawLine(r.bottomLeft() + QPointF(1, -1), r.bottomRight() + QPointF(-1, -1)); p.drawLine(r.topRight() + QPointF(-1, 1), r.bottomRight() + QPointF(-1, -1))
    elif style == "Fiber":
        p.setBrush(Qt.NoBrush)
        p.setPen(pen(t["accent"], 6, a=.05)); p.drawRoundedRect(r.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
        p.setPen(pen(t["accent"], 1, a=.25)); p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius, radius)
    elif style in ("Scope", "Phosphor"):
        g = QRadialGradient(r.center(), max(r.width(), r.height()) * .7)
        g.setColorAt(0, C("#000000", 0)); g.setColorAt(1, C("#000000", .35 if dark else .12))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawRect(r)
    p.restore()


def paint_card(p, rect, style, t, title=None, tone=None, selected=False, dark=False):
    """Per-style page frame. Returns the content QRectF (inside the padding, under the title)."""
    r = _r(rect); m = card_metrics(style); dark = dark or STATE.get("dark", False)
    ink = t["text"]; ac = tone or t["accent"]
    fh = head_font(style, T14 if style not in ("Atlas",) else T18, True) if style not in ("Root", "Phosphor", "Scope") else font(style, T12, True, role="mono")
    hh = m["head_h"] if title else 0
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    if style == "Sleek":
        paint_elevation(p, r, style, t, 1, m["radius"], dark)
        box(p, r, t["surf"], t["border"], 1, radius=m["radius"])
        if selected: box(p, r.adjusted(1, 1, -1, -1), None, ac, 2, radius=m["radius"])
        if title: text(p, r.x() + m["pad"], r.y() + 16, title, fh, ink)
    elif style == "Signal":
        box(p, r, t["surf"]); hline(p, r.x(), r.right(), r.y() + 1, ink, 2)
        if title: text(p, r.x() + m["pad"], r.y() + 10, title, fh, ink)
    elif style == "Atlas":
        box(p, r, t["surf"], t["border"], 1)
        hline(p, r.x(), r.right(), r.y() + 1.5, ink, 1.5); hline(p, r.x(), r.right(), r.y() + 5, ink, 1)
        if title: text(p, r.x() + m["pad"], r.y() + 14, title, fh, ink)
        hline(p, r.x() + m["pad"], r.right() - m["pad"], r.y() + hh, t["border"], 1)
    elif style == "Scope":
        box(p, r, t["raised"], t["border"], 2, radius=m["radius"]); box(p, r.adjusted(5, 5, -5, -5), None, t["border"], 1)
        for cx, cy in ((r.x() + 5, r.y() + 5), (r.right() - 5, r.y() + 5), (r.x() + 5, r.bottom() - 5), (r.right() - 5, r.bottom() - 5)):
            hline(p, cx - 4, cx + 4, cy, ac, 1); vline(p, cx, cy - 4, cy + 4, ac, 1)
        if title: text(p, r.x() + m["pad"], r.y() + 12, title.upper() if CORE is None or True else title, fh, ac)
    elif style == "Fiber":
        box(p, r, t["surf"], t["border"], 1, radius=m["radius"]); paint_elevation(p, r, style, t, 1, m["radius"], dark)
        dot(p, r.x() + 14, r.y() + 20, 4, ac)
        if title: text(p, r.x() + 28, r.y() + 12, title, fh, ink)
    elif style == "Blueprint":
        box(p, r, None, ink, 1)
        if title:
            hline(p, r.x(), r.right(), r.y() + hh, ink, 1); text(p, r.x() + m["pad"], r.y() + 9, title, fh, ink)
            text(p, r.right() - m["pad"], r.y() + 9, "REF", font(style, FLOOR), t["muted"], "r", raw=True)
    elif style == "Studio":
        box(p, r, t["surf"], t["border"], 1.5, radius=m["radius"]); paint_elevation(p, r, style, t, 1, m["radius"], dark)
        for cx, cy in ((r.x() + 8, r.y() + 8), (r.right() - 8, r.y() + 8), (r.x() + 8, r.bottom() - 8), (r.right() - 8, r.bottom() - 8)):
            dot(p, cx, cy, 2.5, t["rail"]); hline(p, cx - 2, cx + 2, cy, t["border"], 1)
        if title: text(p, r.x() + m["pad"] + 6, r.y() + 12, title, fh, t["muted"])
    elif style == "Swiss":
        hline(p, r.x(), r.right(), r.y() + 1, ink, 2)
        if title: text(p, r.x(), r.y() + 10, title, head_font(style, 22, True), ink)
        hh = m["head_h"] + 8 if title else 0
    elif style == "Root":
        f = font(style, T12, role="mono"); ch = QFontMetricsF(f).horizontalAdvance("M")
        box(p, r, None, t["border"], 1)
        if title:
            s = " %s " % title; w = tw_(s, f)
            box(p, (r.x() + ch, r.y() - 8, w, 16), t["bg"]); text(p, r.x() + ch, r.y() - 8, s, font(style, T12, True, role="mono"), ac)
    elif style == "Phosphor":
        box(p, r, None, t["muted"], 1)
        p.setPen(pen(t["muted"], 1, [3, 3])); p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        if title: text(p, r.x() + 10, r.y() - 8, "> " + title, font(style, T12, role="mono"), ac)
    else:
        box(p, r, t["surf"], t["border"], 1, radius=m["radius"])
        if title: text(p, r.x() + m["pad"], r.y() + 12, title, fh, ink)
    p.restore()
    pad = m["pad"]
    return QRectF(r.x() + pad, r.y() + hh + (6 if title and style in ("Root", "Phosphor") else 0), r.width() - 2 * pad, r.height() - hh - pad - (6 if style in ("Root", "Phosphor") else 0))


_SEV = {"DANGER": "danger", "CRITICAL": "danger", "HIGH": "danger", "WARNING": "warning", "MEDIUM": "warning", "ATTENTION": "warning", "DEGRADED": "warning",
        "INFO": "info", "LOW": "info", "OK": "ok", "GOOD": "ok", "NOTICE": "info", "NOT CHECKED": "unknown", "UNKNOWN": "unknown", "PARTLY": "unknown"}
_SEVW = {"danger": "Danger", "warning": "Warning", "info": "Info", "ok": "OK", "unknown": "Not checked"}


def sev_key(sev):
    return _SEV.get(str(sev).upper(), str(sev).lower() if str(sev).lower() in _SEVW else "unknown")


def sev_word(sev):
    return T_(_SEVW[sev_key(sev)])


def paint_sev(p, rect, sev, style, t, word=True, dark=False):
    """One severity mark: shape + word + one tone. Never colour alone (CVD). Returns the width used."""
    r = _r(rect); k = sev_key(sev); s = min(r.height(), 16)
    col = {"danger": t["danger"], "warning": t["warn_dot"], "info": t["info"], "ok": t["good"], "unknown": t["muted"]}[k]
    cx, cy = r.x() + s / 2, r.center().y()
    p.save(); p.setRenderHint(QPainter.Antialiasing); q = s / 2 - 1
    tri = QPainterPath(); tri.moveTo(cx, cy - q); tri.lineTo(cx + q, cy + q * .85); tri.lineTo(cx - q, cy + q * .85); tri.closeSubpath()
    if k == "danger":
        p.setPen(Qt.NoPen); p.setBrush(C(col)); p.drawPath(tri); p.setPen(pen(t["bg"], 1.4)); p.drawLine(QPointF(cx, cy - q * .2), QPointF(cx, cy + q * .3)); p.drawPoint(QPointF(cx, cy + q * .6))
    elif k == "warning":
        p.setBrush(Qt.NoBrush); p.setPen(pen(col, 1.6)); p.drawPath(tri); p.drawLine(QPointF(cx, cy - q * .2), QPointF(cx, cy + q * .25)); p.drawPoint(QPointF(cx, cy + q * .6))
    elif k == "info":
        p.setBrush(Qt.NoBrush); p.setPen(pen(col, 1.6)); p.drawEllipse(QPointF(cx, cy), q, q)
        p.drawLine(QPointF(cx, cy - q * .05), QPointF(cx, cy + q * .5)); p.drawPoint(QPointF(cx, cy - q * .45))
    elif k == "ok":
        p.setBrush(Qt.NoBrush); p.setPen(pen(col, 2)); pp = QPainterPath(); pp.moveTo(cx - q * .7, cy); pp.lineTo(cx - q * .2, cy + q * .55); pp.lineTo(cx + q * .75, cy - q * .55); p.drawPath(pp)
    else:
        p.setBrush(Qt.NoBrush); p.setPen(pen(col, 1.4, [2, 2])); p.drawEllipse(QPointF(cx, cy), q, q)
    p.restore()
    w = s
    if word:
        f = font(style, T12, True); w += 6 + text(p, r.x() + s + 6, cy - QFontMetricsF(f).height() / 2, _SEVW[k], f, t["text"])
    return w


def paint_empty(p, rect, style, t, kind, title, body):
    """The painted idle/empty state (the shell adds the real buttons below it). Returns the y where buttons may start."""
    r = _r(rect); cx = r.center().x(); y0 = r.y() + max(24, r.height() * .22)
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    ft = head_font(style, T24 if style not in ("Root", "Phosphor", "Scope") else T18, True); fb = font(style, T14)
    if style in ("Root", "Phosphor", "Scope"):
        fm = font(style, T14, role="mono"); y = y0
        pre = {"Root": "$ watch --live", "Phosphor": "> WAITING_", "Scope": "NO DATA"}[style]
        if style == "Scope":
            box(p, (cx - 160, y0 - 12, 320, 64), None, t["border"], 1)
            for k in range(-160, 160, 12):
                p.setPen(pen(t["muted"], 1, a=.25)); p.drawLine(QPointF(cx + k, y0 + 52), QPointF(cx + k + 14, y0 - 12))
            text(p, cx, y0 + 6, pre, font(style, T24, True, role="mono"), t["accent"], "c", raw=True); y = y0 + 80
        else:
            text(p, cx - 120, y, pre, font(style, T18, True, role="mono"), t["accent"], raw=True)
            if int(time.monotonic() * 2) % 2 == 0 or reduced_motion():
                p.fillRect(QRectF(cx - 120 + tw_(pre, font(style, T18, True, role="mono"), True) + 4, y + 2, 10, 20), C(t["accent"]))
            y += 44
        text(p, cx, y, title, ft, t["text"], "c"); y += 40
    elif style == "Swiss":
        f0 = font(style, 140, True); text(p, cx - 60, y0 - 20, "0", f0, t["text"], "c", raw=True); box(p, (cx - 60, y0 + 150, 120, 8), t["accent"]); y = y0 + 180
        text(p, cx, y, title, ft, t["text"], "c"); y += 40
    elif style == "Atlas":
        hline(p, cx - 120, cx + 120, y0, t["text"], 1); hline(p, cx - 120, cx + 120, y0 + 4, t["text"], 1)
        text(p, cx, y0 + 18, "no soundings yet", font(style, T18, False, role="serif"), t["muted"], "c"); y = y0 + 60
        text(p, cx, y, title, ft, t["text"], "c"); y += 40
    elif style == "Blueprint":
        box(p, (cx - 200, y0 - 8, 400, 120), None, t["text"], 1)
        for k in range(1, 8): vline(p, cx - 200 + k * 50, y0 - 8, y0 + 112, t["text"], 1, .08)
        hline(p, cx - 200, cx + 200, y0 + 104, t["text"], 1, .5, [6, 4]); y = y0 + 136
        text(p, cx, y, title, ft, t["text"], "c"); y += 40
    else:
        hline(p, cx - 180, cx + 180, y0 + 60, t["muted"], 1.5, .6, [6, 5])
        vline(p, cx - 180, y0, y0 + 60, t["muted"], 1, .5); y = y0 + 88
        text(p, cx, y, title, ft, t["text"], "c"); y += 40
    for ln in wrap(T_(body), fb, min(r.width() - 48, 520), 3):
        text(p, cx, y, ln, fb, t["muted"], "c", raw=True); y += 22
    p.restore()
    return y + 12


# ---- shared pieces of the compositions
def _gm(w):
    return 16 if w < 1100 else 32


def _kind_word(d):
    return T_(d.get("cls") or "Device") if d.get("cls") not in (None, "", "Unknown") else T_("Device")


def dev_rows(p, x, y, w, D, st, t, n, rh, bar=True, num_role=None, mono=False, colour=None, index=False, names_f=None):
    """Busiest devices, one row each: name + plain kind label under it, a 'New' chip when unnamed, size at the right.
    Returns the bottom y."""
    devs = D.busy()[:n]; vmax = max([d["up"] + d["down"] for d in devs] + [1])
    f = names_f or font(st, T14, True); f2 = font(st, FLOOR); fv = num_font(st, T14, role=num_role)
    col = colour or t["s1"]
    for i, d in enumerate(devs):
        yy = y + i * rh; tot = d["up"] + d["down"]
        ix = x
        if index:
            text(p, x, yy + (rh - 18) / 2, "%02d" % (i + 1), fv, t["muted"], raw=True); ix = x + 30
        vw = tw_(fmt_size(tot), fv, True) + 12
        chip = d.get("unnamed")
        cw = (tw_("New", f2) + 14) if chip else 0
        text(p, ix, yy + 2, fit(d["name"], f, w - (ix - x) - vw - cw - 8), f, t["text"], raw=True)
        if chip:
            nx = ix + min(tw_(d["name"], f, True), w - (ix - x) - vw - cw - 8) + 8
            box(p, (nx, yy + 3, cw, 16), t["warn_bg"], t["warn_dot"], 1, radius=2 if st not in ("Sleek", "Fiber") else 8)
            text(p, nx + 7, yy + 4, "New", f2, t["text"])
        if rh >= 40:
            text(p, ix, yy + 21, fit(_kind_word(d) + ("" if d["state"] == "ACTIVE" else "  ·  " + T_("idle")), f2, w - (ix - x) - vw), f2, t["muted"], raw=True)
        text(p, x + w, yy + 2, fmt_size(tot), fv, t["text"], "r", raw=True)
        if bar and rh >= 46:
            by = yy + rh - 10
            hline(p, ix, x + w, by, t["border"], 2); hline(p, ix, ix + (x + w - ix) * tot / vmax, by, col, 2)
    return y + len(devs) * rh


def more_line(p, x, y, shown, D, st, t, align="l"):
    n = len(D.devices) - shown
    if n > 0:
        s = T_("%d more on the Devices page") % n
        text(p, x, y, s, font(st, T12), t["muted"], align, raw=True)


def _fade_foot(p, w, h, t, vh=None):
    """Footer breathing room is in the page height (56 px); this is the soft edge when the page scrolls."""
    return


# ---------------------------------------------------------------- Sleek: soft cards, one big chart, a quiet right column
def sleek(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; g = 16
    f_h = head_font(st, 34 if not narrow else 26, True)
    y = head_block(p, m, m, w - 2 * m, D, t, st, 34 if not narrow else 26, 2, tone=tone_of(D, t)) + 16
    # hero card + the "Right now" column
    cwid = w - 2 * m
    if narrow:
        ch, dh = 240, 8 + 44 + 3 * 40
        hero = (m, y, cwid, ch); side = None; dev = (m, y + ch + g, cwid, dh)
    else:
        r2 = 206
        ch = max(330, h - y - 56 - g - r2)
        cw = int((cwid - g) * .64); sw = cwid - g - cw
        hero = (m, y, cw, ch); side = (m + cw + g, y, sw, 190); dev = (m + cw + g, y + 190 + g, sw, ch - 190 - g)
    inner = paint_card(p, hero, st, t, None, dark=dark)
    pad = 24
    v, u = split_rate(D.now_down)
    stat(p, hero[0] + pad, hero[1] + 18, "Speed right now", v, u, st, t, 28)
    mirror(p, (hero[0] + pad + 56, hero[1] + (96 if not narrow else 84), hero[2] - 2 * pad - 56, hero[3] - (96 if not narrow else 84) - 38 - 14), D, t, dark, st, line=2, fill=.12)
    if side:
        paint_card(p, side, st, t, "Right now", dark=dark)
        rows = ((T_("Devices online"), str(D.active())), (T_("Upload"), fmt_rate(D.now_up)), (T_("Packets per second"), str(D.now_pk)))
        fn = num_font(st, 26, True)
        for i, (lab, val) in enumerate(rows):
            yy = side[1] + 52 + i * 44
            if i: hline(p, side[0] + 20, side[0] + side[2] - 20, yy - 8, t["border"], 1)
            text(p, side[0] + 20, yy + 4, lab, font(st, T14), t["muted"])
            text(p, side[0] + side[2] - 20, yy - 2, val, fn, t["text"], "r", raw=True)
    paint_card(p, dev, st, t, "Busiest devices", dark=dark)
    dev_rows(p, dev[0] + 24, dev[1] + 52, dev[2] - 48, D, st, t, 3 if narrow or dev[3] < 260 else min(5, int((dev[3] - 64) // 48)), 40 if narrow else 48)
    # protocols, in their own series colour
    py = (dev[1] + dev[3] + g) if narrow else (hero[1] + ch + g)
    ph = 206 if not narrow else 150
    pr = (m, py, cwid, ph)
    paint_card(p, pr, st, t, "What's using the network", dark=dark)
    rows = [(n_, b) for n_, b in D.protocols[:6]]
    colw = (cwid - 48 - 32) / 2 if not narrow else cwid - 48
    for k in range(2 if not narrow else 1):
        ranked(p, pr[0] + 24 + k * (colw + 32), pr[1] + 56, colw, rows[k * 3:k * 3 + 3] if not narrow else rows[:3], t, st, t["s3"], gap=44 if not narrow else 28, ticks=False)
    text(p, pr[0] + pr[2] - 24, pr[1] + 16, "Bars are relative to the busiest.", font(st, T12), t["muted"], "r")


def need_sleek(w):
    return (16 + 70 + 16 + 240 + 16 + 152 + 16 + 150 + 56) if w < 1100 else (32 + 100 + 16 + 330 + 16 + 206 + 56)


# ---------------------------------------------------------------- Signal: a departures board, lime rules, hard edges
def signal(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; acc = t["accent"]; ink = t["text"]
    n = len(D.warn) or D.count
    nf = head_font(st, 56 if not narrow else 44, True)
    yy = m
    num = "%02d" % (n if D.level != "ok" else 0)
    nw = text(p, m, yy, num, nf, t["warn_dot"] if D.level in ("warn", "danger") else t["good"] if D.level == "ok" else t["muted"], raw=True)
    fm = QFontMetricsF(nf)
    hx = m + nw + 16
    text(p, hx, yy + 4, fit(D.status(), head_font(st, 26 if not narrow else 20, True), w - m - hx), head_font(st, 26 if not narrow else 20, True), ink, raw=True)
    for i, ln in enumerate(wrap(D.detail(), font(st, T14), w - m - hx, 2)):
        text(p, hx, yy + 4 + 34 + i * 20, ln, font(st, T14), ink, raw=True)
    yy += fm.height() + 6
    hline(p, m, w - m, yy, acc, 2); yy += 18
    # the board (left) and the chart (right); stacked on narrow
    if narrow:
        bx, bw = m, w - 2 * m; cx_, cw = m, w - 2 * m
    else:
        bw = int((w - 2 * m) * .56); bx = m; cx_ = m + bw + 32; cw = w - m - cx_
    rowh = 44
    cols = (("Device", bx + 44), ("State", bx + int(bw * .52)), ("Received", bx + int(bw * .82)), ("Sent", bx + bw))
    for lab, x in cols:
        text(p, x, yy, lab, font(st, T12, True), t["muted"], "r" if lab in ("Received", "Sent") else "l")
    hline(p, bx, bx + bw, yy + 22, ink, 2)
    avail = h - yy - 56 - 40
    nrows = 8 if not narrow else 3
    nrows = max(3, min(nrows, int(avail // rowh))) if not narrow else 3
    fr = font(st, 16, True); fv = num_font(st, 16)
    for i, d in enumerate(D.busy()[:nrows]):
        ry = yy + 30 + i * rowh
        if i % 2 == 0: box(p, (bx, ry - 4, bw, rowh), t["surf"])
        text(p, bx + 8, ry + 6, "%02d" % (i + 1), fv, t["muted"], raw=True)
        text(p, bx + 44, ry + 2, fit(d["name"], fr, int(bw * .5) - 52), fr, ink, raw=True)
        text(p, bx + 44, ry + 21, _kind_word(d), font(st, FLOOR), t["muted"], raw=True)
        if d.get("unnamed"):
            text(p, bx + 44 + tw_(d["name"], fr, True) + 8, ry + 4, "New", font(st, FLOOR, True), t["warn_dot"])
        act = d["state"] == "ACTIVE"
        text(p, bx + int(bw * .52), ry + 6, "active" if act else "idle", fv, ink if act else t["muted"])
        text(p, bx + int(bw * .82), ry + 6, fmt_size(d["down"]), fv, ink, "r", raw=True)
        text(p, bx + bw, ry + 6, fmt_size(d["up"]), fv, ink, "r", raw=True)
    more_line(p, bx + 44, yy + 30 + nrows * rowh + 4, nrows, D, st, t)
    # traffic: navy line (the series), amber only ever means warning
    cy = yy if not narrow else yy + 30 + nrows * rowh + 40
    text(p, cx_, cy, "Traffic", font(st, T14, True), ink)
    text(p, cx_ + cw, cy, "↓ %s   ↑ %s" % (fmt_rate(D.now_down), fmt_rate(D.now_up)), num_font(st, 16, True), ink, "r", raw=True)
    hline(p, cx_, cx_ + cw, cy + 22, ink, 2)
    chh = max(200, min(h - cy - 68 - 56 - 130, 420)) if not narrow else 200
    mirror(p, (cx_ + 56, cy + 68, cw - 56, chh), D, t, dark, st, line=2, step=True, fill=0, band=False, dn_col=t["s1"], up_col=t["s2"])
    ky = cy + 68 + chh + 52
    if not narrow:
        for i, (lab, val) in enumerate((("Devices online", str(D.active())), ("Packets per second", str(D.now_pk)), ("Busiest second", fmt_rate(D.max)))):
            stat(p, cx_ + i * (cw / 3), ky, lab, val.split(" ")[0], " ".join(val.split(" ")[1:]), st, t, 28)


def need_signal(w):
    return (16 + 66 + 20 + 30 + 3 * 44 + 40 + 56 + 360) if w < 1100 else (32 + 100 + 20 + 30 + 8 * 44 + 40 + 56)


# ---------------------------------------------------------------- Atlas: engraved plates on parchment
def atlas(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; ink = t["text"]; serif = lambda px, b=False: font(st, px, b, role="serif")
    sans = lambda px, b=False: font(st, px, b, role="sans")
    fh = serif(28 if not narrow else 22, True)
    y = m
    status_mark(p, m + 8, y + 14, 14, st, D.level, t, tone_of(D, t))
    text(p, m + 28, y, fit(D.status(), fh, w - 2 * m - 28), fh, ink, raw=True)
    yy = y + QFontMetricsF(fh).height() + 4
    for ln in wrap(D.detail(), sans(15), w - 2 * m - 28, 2):
        text(p, m + 28, yy, ln, sans(15), ink, raw=True); yy += 20
    y = yy + 12
    g = 20
    if narrow:
        ph = 270; p1 = (m, y, w - 2 * m, ph)
    else:
        ph = max(420, h - y - 56 - g - 220)
        pw = int((w - 2 * m - g) * .64); p1 = (m, y, pw, ph)
    paint_card(p, p1, st, t, "Data received", dark=dark)
    px, pw_ = p1[0] + 22 + 56, p1[2] - 44 - 56
    text(p, p1[0] + p1[2] - 22, p1[1] + 14, "↓ %s   ↑ %s" % (fmt_rate(D.now_down), fmt_rate(D.now_up)), num_font(st, 14, True, role="sans"), ink, "r", raw=True)
    gy = p1[1] + 84; gh = p1[3] - 84 - 56
    mirror(p, (px, gy, pw_, gh), D, t, dark, st, line=1.75, fill=0, f=sans(T12))
    # engraving: hatch under the trace only where data exists
    k_ = D.top
    for k in range(1, 10):   # graticule ticks outside the neatline
        vline(p, px + pw_ * k / 10, gy - 4, gy, ink, 1, .5)
    mid_est = gy + gh - max(28, min(gh * .35, gh * max(D.up_max + [1]) / (D.top + max(D.up_max + [1]))))
    pts = [(D.X(px, pw_, i), mid_est - min(v, D.top) * (mid_est - gy) / D.top) for i, v in enumerate(D.dn_mean)]
    p.save(); p.setClipPath(close_to(trace(pts, D, D.sw(pw_), linear=False), mid_est)); p.setBrush(QBrush(C(t["s1"], .35), Qt.BDiagPattern)); p.setPen(Qt.NoPen)
    p.drawRect(QRectF(px, gy, pw_, mid_est - gy)); p.restore()
    # protocols plate
    if narrow:
        p3 = (m, p1[1] + ph + g, w - 2 * m, 24 + 44 + 3 * 34); p2 = (m, p3[1] + p3[3] + g, w - 2 * m, 170)
    else:
        p2 = (p1[0] + p1[2] + g, y, w - m - (p1[0] + p1[2] + g), ph); p3y = y + ph + g
        p3 = (m, p3y, w - 2 * m, max(200, h - p3y - 56))
    paint_card(p, p2, st, t, "Protocols", dark=dark)
    ranked(p, p2[0] + 22, p2[1] + 56, p2[2] - 44, D.protocols[:6 if not narrow else 3], t, st, t["s3"], gap=44 if not narrow else 30, f=serif(T14), ticks=False)
    # gazetteer: devices with dot leaders
    paint_card(p, p3, st, t, "Devices", dark=dark)
    f = serif(T14); fm = QFontMetricsF(f); ncol = 2 if not narrow else 1
    cwid = (p3[2] - 44 - 32 * (ncol - 1)) / ncol
    nrows = int((p3[3] - 64) // 34) if not narrow else 3
    devs = D.busy()[:ncol * nrows]
    for i, d in enumerate(devs):
        cx_ = p3[0] + 22 + (i // nrows) * (cwid + 32); yy = p3[1] + 54 + (i % nrows) * 34
        v = fmt_size(d["up"] + d["down"]); nm = fit(d["name"], f, cwid - fm.horizontalAdvance(v) - 30)
        a = text(p, cx_, yy, nm, f, ink, raw=True); b = fm.horizontalAdvance(v); dots = ""
        while fm.horizontalAdvance(dots + " .") < cwid - a - b - 14: dots += " ."
        text(p, cx_ + a + 4, yy, dots, f, t["muted"], raw=True); text(p, cx_ + cwid, yy, v, f, ink, "r", raw=True)
    more_line(p, p3[0] + 22, p3[1] + p3[3] - 24, len(devs), D, st, t)


def need_atlas(w):
    return (16 + 90 + 300 + 20 + 170 + 20 + 190 + 56) if w < 1100 else (32 + 100 + 420 + 20 + 220 + 56)


# ---------------------------------------------------------------- Scope: an instrument panel, three gauges and a trace strip
def _gauge(p, cx, cy, r, frac, label, value, unit, st, t, peak=None, col=None):
    col = col or t["s1"]
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    a0, span = 200, 220  # degrees, sweep clockwise (Qt angles are counter-clockwise: use negative sweep)
    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    p.setPen(QPen(C(t["border"]), 8, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, int((180 + 20) * 16), int(-span * 16))
    p.setPen(QPen(C(col), 8, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, int(a0 * 16), int(-span * max(0.01, min(frac, 1)) * 16))
    for k in range(0, 11):   # ticks
        ang = math.radians(a0 - span * k / 10); r1 = r + 8; r2 = r + (14 if k % 5 == 0 else 11)
        p.setPen(pen(t["muted"], 1)); p.drawLine(QPointF(cx + r1 * math.cos(ang), cy - r1 * math.sin(ang)), QPointF(cx + r2 * math.cos(ang), cy - r2 * math.sin(ang)))
    ang = math.radians(a0 - span * max(0, min(frac, 1)))
    p.setPen(pen(t["text"], 2)); p.drawLine(QPointF(cx, cy), QPointF(cx + (r - 6) * math.cos(ang), cy - (r - 6) * math.sin(ang)))
    dot(p, cx, cy, 4, t["text"])
    if peak is not None:
        ang = math.radians(a0 - span * max(0, min(peak, 1))); p.setPen(pen(t["warn_dot"], 3))
        p.drawLine(QPointF(cx + (r - 2) * math.cos(ang), cy - (r - 2) * math.sin(ang)), QPointF(cx + (r + 6) * math.cos(ang), cy - (r + 6) * math.sin(ang)))
    p.restore()
    fv = num_font(st, 24, True, role="mono")
    wv = tw_(value, fv, True); fu = font(st, T14, role="mono"); wu = tw_(unit, fu, True)
    text(p, cx - (wv + wu + 4) / 2, cy + 14, value, fv, t["text"], raw=True); text(p, cx - (wv + wu + 4) / 2 + wv + 4, cy + 14 + QFontMetricsF(fv).ascent() - QFontMetricsF(fu).ascent(), unit, fu, t["muted"], raw=True)
    text(p, cx, cy + 50, label.upper(), font(st, T12, True, role="mono"), t["accent"], "c", raw=True)


def scope(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; mono = lambda px, b=False: font(st, px, b, role="mono")
    y = m
    status_mark(p, m + 6, y + 12, 14, st, D.level, t, tone_of(D, t))
    text(p, m + 24, y, fit(D.status(), mono(22 if not narrow else 18, True), w - 2 * m - 24), mono(22 if not narrow else 18, True), t["text"], raw=True)
    yy = y + 34
    for ln in wrap(D.detail(), mono(T14), w - 2 * m - 24, 2):
        text(p, m + 24, yy, ln, mono(T14), t["muted"], raw=True); yy += 20
    y = yy + 10
    panel_h = (h - y - 56) if not narrow else 560
    panel_h = max(panel_h, 560 if not narrow else 470)
    pr = (m, y, w - 2 * m, panel_h)
    inner = paint_card(p, pr, st, t, "INSTRUMENTS", dark=dark)
    ix, iy, iw, ih = inner.x(), inner.y() + 2, inner.width(), inner.height()
    # readout strip
    strip = ("DEV %d" % D.active(), "ALRT %d" % len(D.warn), "PKT/s %d" % D.now_pk, "PEAK " + fmt_rate(D.max))
    sx = ix
    for s in strip:
        sw_ = text(p, sx, iy, s, num_font(st, T14, True, role="mono"), t["text"], raw=True); sx += sw_ + 14
        vline(p, sx - 7, iy, iy + 18, t["border"], 1)
    iy += 34
    # gauges
    gr = min(88, int(iw / 3 / 2.4)) if not narrow else 48
    gap = iw / 3
    vm = D.top
    for k, (lab, val, mx, pk) in enumerate((("Download", D.now_down, D.top, D.max), ("Upload", D.now_up, D.top, D.up_peak), ("Packets per second", D.now_pk, max(100, nice(max(D.pk_mean + [1]) * 1.2)), None))):
        v_, u_ = (split_rate(val) if k < 2 else (str(int(val)), "pkt/s"))
        _gauge(p, ix + gap * (k + .5), iy + gr + 24, gr, val / mx if mx else 0, T_(lab), v_, u_, st, t, peak=(min(pk / mx, 1) if pk else None), col=t["s1"] if k == 0 else t["s2"] if k == 1 else t["s3"])
    iy += 2 * gr + 90
    # trace strip: kept small, the graticule is the point
    th = max(110, ih - (iy - inner.y()) - 100) if not narrow else 100
    box(p, (ix, iy, iw, th), t["screen"], t["border"], 1)
    for i in range(1, 10): vline(p, ix + iw * i / 10, iy, iy + th, t["text"], 1, .30, [1, 4])
    for j in range(1, 4): hline(p, ix, ix + iw, iy + th * j / 4, t["text"], 1, .30, [1, 4])
    hline(p, ix, ix + iw, iy + th / 2, t["text"], 1, .45); vline(p, ix + iw / 2, iy, iy + th, t["text"], 1, .45)
    dn = [(D.X(ix, iw, i), iy + th * .5 - min(v, D.top) / D.top * th * .46) for i, v in enumerate(D.dn_mean)]
    x_data = D.X(ix, iw, 0)
    if x_data - ix > 3 * D.sw(iw):
        p.save(); p.setBrush(QBrush(C(t["muted"], .35), Qt.BDiagPattern)); p.setPen(Qt.NoPen); p.drawRect(QRectF(ix, iy, x_data - ix, th)); p.restore()
        text(p, ix + 8, iy + 6, "NO DATA", font(st, FLOOR, True, role="mono"), t["muted"], raw=True)
    tr = trace(dn, D, D.sw(iw), linear=True)
    for wd, a in ((8, .06), (4, .15), (1.6, 1)):
        p.strokePath(tr, pen(t["s1"], wd, a=a))
    el, now = _clock()
    if el < .8 and not reduced_motion():
        bx = ix + iw * (el / .8); vline(p, bx, iy, iy + th, t["accent"], 2, .8); _live(p, 33)
    text(p, ix + 8, iy + th + 6, "CH1  " + T_("Download") + "   " + T_("%s per division") % fmt_axis(D.top / 4) + "   " + T_("%d s per division") % (D.axis_s // 10), font(st, FLOOR, role="mono"), t["muted"], raw=True)
    # busiest devices in three columns
    ly = iy + th + 34
    cwid = iw / 3
    for i, d in enumerate(D.busy()[:3]):
        x0 = ix + i * cwid
        text(p, x0, ly, fit(d["name"], mono(T14, True), cwid - 90), mono(T14, True), t["text"], raw=True)
        text(p, x0 + cwid - 16, ly, fmt_size(d["up"] + d["down"]), num_font(st, T14, role="mono"), t["muted"], "r", raw=True)
        text(p, x0, ly + 20, _kind_word(d) + ("  ·  " + T_("New") if d.get("unnamed") else ""), font(st, FLOOR, role="mono"), t["muted"], raw=True)


def need_scope(w):
    return (16 + 80 + 520 + 56) if w < 1100 else (32 + 90 + 560 + 56)


# ---------------------------------------------------------------- Fiber: the network as a topology, links glow with traffic
def fiber(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100
    y = head_block(p, m, m, w - 2 * m, D, t, st, 30 if not narrow else 24, 2, tone=tone_of(D, t)) + 14
    # four-strand divider fan
    for k, c in enumerate((t["s1"], t["s2"], t["good"], t["warn_dot"])):
        hline(p, m, w - m, y + k * 3, c, 1, .55)
    y += 20
    g = 16
    th = 300 if narrow else max(360, h - y - 56 - g - 120)
    tw0 = w - 2 * m if narrow else int((w - 2 * m) * .62)
    box_ = (m, y, tw0, th)
    paint_card(p, box_, st, t, "Your network", dark=dark)
    el, now = _clock()
    devs = D.busy()[:8 if not narrow else 6]; n = len(devs) or 1
    rx, ry = box_[0] + 90, box_[1] + th / 2 + 12
    # router node
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    pr = (th - 100) / 2 if narrow else min((th - 100) / 2, (tw0 - 260) / 2)
    cx = box_[0] + tw0 * (.30 if not narrow else .22); cy = ry
    vmax = max([d["up"] + d["down"] for d in devs] + [1])
    pts = []
    for i, d in enumerate(devs):
        ang = math.radians(-78 + 156 * (i / max(n - 1, 1)))
        nx = box_[0] + tw0 - 70 - (tw0 * .22 * (1 - math.cos(ang))) ; ny = cy - 12 + math.sin(ang) * (th / 2 - 50) / math.sin(math.radians(78))
        nx = cx + (tw0 * .38) + math.cos(ang) * (tw0 * .12) if not narrow else cx + tw0 * .50 + math.cos(ang) * 20
        pts.append((nx, ny, d))
    for nx, ny, d in pts:
        fr = (d["up"] + d["down"]) / vmax
        path = QPainterPath(); path.moveTo(cx, cy); path.cubicTo(cx + (nx - cx) * .5, cy, cx + (nx - cx) * .5, ny, nx, ny)
        p.strokePath(path, pen(t["s1"], 8, a=.05 + .10 * fr)); p.strokePath(path, pen(t["s1"], 1 + 2.2 * fr, a=.35 + .55 * fr))
        if fr > .02 and not reduced_motion():
            ph = ((now * (.3 + fr)) + nx * .01) % 1.0; pt = path.pointAtPercent(ph)
            dot(p, pt.x(), pt.y(), 3, t["text"], a=.9)
    p.restore()
    box(p, (cx - 28, cy - 20, 56, 40), t["raised"], t["s1"], 1.5, radius=8)
    text(p, cx, cy - 8, "Router", font(st, T12, True), t["text"], "c")
    dot(p, cx + 20, cy - 14, 3, t["good"])
    nf = font(st, T12); nb = font(st, T14, True)
    for nx, ny, d in pts:
        act = d["state"] == "ACTIVE"; fr = (d["up"] + d["down"]) / vmax
        dot(p, nx, ny, 9, t["raised"], ring=t["s1"] if act else t["border"])
        dot(p, nx, ny, 4, t["s1"] if act else t["border"], a=.4 + .6 * fr)
        lw = (box_[0] + tw0 - nx - 22) if not narrow else (box_[0] + tw0 - nx - 18)
        text(p, nx + 16, ny - 18, fit(d["name"], nb, lw - (34 if d.get("unnamed") else 0)), nb, t["text"], raw=True)
        if d.get("unnamed"):
            cwn = tw_("New", nf) + 12; nxn = nx + 16 + min(tw_(d["name"], nb, True), lw - 34) + 6
            box(p, (nxn, ny - 17, cwn, 16), t["warn_bg"], t["warn_dot"], 1, radius=8); text(p, nxn + 6, ny - 16, "New", nf, t["text"])
        text(p, nx + 16, ny + 1, fit(_kind_word(d) + "  " + fmt_size(d["up"] + d["down"]), nf, lw), nf, t["muted"], raw=True)
    _live(p, 50)
    # side column: speed + line
    if narrow:
        sx, sy, sw_, sh = m, y + th + g, w - 2 * m, 220
    else:
        sx, sy, sw_, sh = m + tw0 + g, y, w - m - (m + tw0 + g), th
    paint_card(p, (sx, sy, sw_, sh), st, t, "Speed right now", dark=dark)
    v, u = split_rate(D.now_down)
    stat(p, sx + 20, sy + 44, "Download", v, u, st, t, 32); v2, u2 = split_rate(D.now_up)
    stat(p, sx + 20 + (sw_ - 40) / 2, sy + 44, "Upload", v2, u2, st, t, 32, num_col=t["s2"])
    mirror(p, (sx + 56, sy + 150, sw_ - 76, sh - 150 - 50), D, t, dark, st, line=2.5, fill=.30, under=True)
    # bottom row of KPIs
    by = (sy + sh + g) if narrow else (y + th + g)
    kw = (w - 2 * m - 2 * g) / 3
    for i, (lab, val, sub) in enumerate((("Devices online", str(D.active()), T_("%d seen") % len(D.devices)), ("Packets per second", str(D.now_pk), ""), ("Busiest second", fmt_rate(D.max), ""))):
        r = (m + i * (kw + g), by, kw, 120 if not narrow else 100)
        paint_card(p, r, st, t, None, dark=dark)
        a_, b_ = (val.split(" ", 1) + [""])[:2]
        stat(p, r[0] + 20, r[1] + 18, lab, a_, b_, st, t, 32)


def need_fiber(w):
    return (16 + 90 + 20 + 300 + 16 + 220 + 16 + 100 + 56) if w < 1100 else (32 + 120 + 20 + 360 + 16 + 190 + 56)


# ---------------------------------------------------------------- Blueprint: a drawing sheet with a title block and a schedule band
def blueprint(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; ink = t["text"]
    sx0, sy0, sw0, sh0 = m - 8, m - 8, w - 2 * m + 16, h - 2 * m + 16 - 40
    # grid tile
    for k in range(0, int(w), 20): vline(p, k, 0, h - 48, ink, .5, .06 if k % 100 else .14)
    for k in range(0, int(h - 48), 20): hline(p, 0, w, k, ink, .5, .06 if k % 100 else .14)
    box(p, (sx0, sy0, sw0, sh0), None, ink, 1.5); box(p, (sx0 + 6, sy0 + 6, sw0 - 12, sh0 - 12), None, ink, .8)
    zf = font(st, FLOOR, role="mono")   # zone letters and numbers
    for i in range(6):
        zx = sx0 + sw0 * (i + .5) / 6; text(p, zx, sy0 - 1, str(i + 1), zf, t["muted"], "c", raw=True)
    for i in range(4):
        zy = sy0 + sh0 * (i + .5) / 4; text(p, sx0 - 12, zy - 8, "ABCD"[i], zf, t["muted"], "c", raw=True)
    def label(x, y, s, f, col=ink, align="l", raw=True):
        s = s if raw is True and False else (T_(s) if any(c.isalpha() for c in s) else s)
        fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
        lx = x - tw if align == "r" else x - tw / 2 if align == "c" else x
        p.fillRect(QRectF(lx - 6, y - 3, tw + 12, fm.height() + 6), C(t["bg"]))
        text(p, x, y, s, f, col, align, raw=True)
    head = font(st, T14, True); body = font(st, T14); mono = font(st, T12, role="mono")
    ix = m + 12; iw = w - 2 * m - 24
    status_mark(p, ix + 8, m + 22, 14, st, D.level, t, tone_of(D, t))
    label(ix + 24, m + 12, D.status(), head_font(st, 24, True))
    yy = m + 50
    for ln in wrap(D.detail(), body, iw - 24, 2):
        label(ix + 24, yy, ln, body); yy += 22
    top = yy + 10
    # plot, title block, schedule band
    band_h = 40 + 3 * 28 + 16 if not narrow else 0
    if narrow:
        gx, gw = ix + 70, iw - 90; gy = top + 40
        gh = 220
        tb = None
    else:
        gw = int(iw * .60); gx = ix + 70; gy = top + 40
        gh = max(220, h - gy - m - 40 - band_h - 70)
    label(ix, top + 4, "Download, %s" % D.span_label() if False else T_("Download") + ", " + D.span_label(), head)
    mid = mirror(p, (gx, gy, gw - 70, gh), D, t, dark, st, line=1.4, linear=True, fill=0, band=False, grid=False, labels=False, ink=ink, dn_col=ink, legend_on=False)
    # hatch under the trace, the drawing's one texture
    pts = [(D.X(gx, gw - 70, i), mid - min(v, D.top) * (mid - gy) / D.top) for i, v in enumerate(D.dn_mean)]
    p.save(); p.setClipPath(close_to(trace(pts, D, D.sw(gw - 70), linear=True), mid))
    for k in range(-gh, gw + gh, 6):
        p.setPen(pen(t["s1"], .8, a=.6)); p.drawLine(QPointF(gx + k, mid), QPointF(gx + k + gh, mid - gh))
    p.restore()
    # drawn axis with three ink ticks 0 / mid / top (top at the 95th percentile of the peaks)
    vline(p, gx, gy, mid, ink, 1)
    for k, v in ((0, 0), (.5, D.top / 2), (1, D.top)):
        yk = mid - (mid - gy) * k; hline(p, gx - 6, gx, yk, ink, 1); label(gx - 10, yk - 8, fmt_axis(v), mono, t["muted"], "r")
    # ticks every 30 s
    n30 = int(D.axis_s // 30)
    for k in range(n30 + 1):
        xk = gx + (gw - 70) * (1 - k * 30 / max(D.axis_s, 1)); vline(p, xk, mid, mid + 6, ink, 1)
        if k % 2 == 0 and n30 <= 8 or k % 4 == 0: label(xk, mid + 8, "-%ds" % (k * 30) if k else "now", mono, t["muted"], "c")
    dy = mid + 40
    hline(p, gx, gx + gw - 70, dy, ink, .8); vline(p, gx, dy - 8, dy + 8, ink, .8); vline(p, gx + gw - 70, dy - 8, dy + 8, ink, .8)
    for ax, sg in ((gx, 1), (gx + gw - 70, -1)):
        a = QPainterPath(); a.moveTo(ax, dy); a.lineTo(ax + 10 * sg, dy - 4); a.lineTo(ax + 10 * sg, dy + 4); a.closeSubpath(); p.fillPath(a, C(ink))
    label(gx + (gw - 70) / 2, dy - 10, fmt_duration(D.axis_s), mono, ink, "c")
    # title block
    if narrow:
        tx, ty, tw_b, th_b = ix, dy + 24, iw, 100
    else:
        tx = gx + gw - 70 + 60; tw_b = ix + iw - tx; ty = gy; th_b = 190
    box(p, (tx, ty, tw_b, th_b), t["bg"], ink, 2)
    half = tw_b / 2; hline(p, tx, tx + tw_b, ty + th_b / 2, ink); vline(p, tx + half, ty, ty + th_b, ink)
    cells = (("Download now", fmt_rate(D.now_down), tx + 14, ty + 8), ("Upload now", fmt_rate(D.now_up), tx + half + 14, ty + 8),
             ("Devices", str(len(D.devices)), tx + 14, ty + th_b / 2 + 8), ("Busiest second", fmt_rate(D.max), tx + half + 14, ty + th_b / 2 + 8))
    for lab, val, x, y_ in cells:
        text(p, x, y_, lab, font(st, T12), t["muted"]); text(p, x, y_ + 18, val, num_font(st, 20 if not narrow else 16, True, role="mono"), ink, raw=True)
    if not narrow:
        py_ = ty + th_b + 24
        label(tx, py_, "Protocols", head)
        for i_, (nm, b_) in enumerate(D.protocols[:5]):
            yy_ = py_ + 28 + i_ * 26
            hline(p, tx, tx + tw_b, yy_ - 4, ink, .6)
            text(p, tx + 4, yy_, nm, body, ink, raw=True); text(p, tx + tw_b - 4, yy_, fmt_size(b_), num_font(st, T14, role="mono"), ink, "r", raw=True)
    # schedule: full-width band, three columns at wide
    by = (ty + th_b + 24) if narrow else (gy + gh + 86)
    label(ix, by, "Devices", head)
    by += 28
    ncol = 3 if not narrow else 1; cw_ = (iw - 16 * (ncol - 1)) / ncol
    per = 3 if not narrow else 3
    devs = D.busy()[:ncol * per]
    for c in range(ncol):
        cx_ = ix + c * (cw_ + 16)
        box(p, (cx_, by, cw_, 28 * per + 4), t["bg"], ink, 1)
        for r_ in range(per):
            d_i = c * per + r_
            if d_i >= len(devs): break
            d = devs[d_i]; yy = by + 4 + r_ * 28
            if r_: hline(p, cx_, cx_ + cw_, yy - 2, ink, .6)
            text(p, cx_ + 12, yy + 3, fit(d["name"], body, cw_ - 130), body, ink, raw=True)
            text(p, cx_ + cw_ - 16, yy + 3, fmt_size(d["up"] + d["down"]), num_font(st, T14, role="mono"), ink, "r", raw=True)
    more_line(p, ix, by + 28 * per + 10, len(devs), D, st, t)
    # revision tag
    text(p, sx0 + sw0 - 14, sy0 + sh0 - 20, D.folio or "", mono, t["muted"], "r", raw=True)


def need_blueprint(w):
    return (16 + 140 + 40 + 220 + 70 + 120 + 40 + 28 + 3 * 28 + 80) if w < 1100 else (32 + 150 + 40 + 220 + 86 + 30 + 3 * 28 + 100)


# ---------------------------------------------------------------- Studio: a mixing desk, VU needles and a LED ladder
def _vu(p, cx, cy, r, frac, peak, t, label, value, st, col):
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    a0, a1 = 150, 30
    p.setPen(pen(t["panel_edge"], 1)); rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    p.setPen(QPen(C(t["rail"]), 6, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, a1 * 16, (a0 - a1) * 16)
    p.setPen(QPen(C(col), 6, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, int((a0 - (a0 - a1) * max(.01, min(frac, 1))) * 16), int((a0 - a1) * max(.01, min(frac, 1)) * 16))
    for k in range(0, 11):
        ang = math.radians(a0 - (a0 - a1) * k / 10); r1, r2 = r + 6, r + (12 if k % 5 == 0 else 9)
        p.setPen(pen(t["panel_text"], 1, a=.6)); p.drawLine(QPointF(cx + r1 * math.cos(ang), cy - r1 * math.sin(ang)), QPointF(cx + r2 * math.cos(ang), cy - r2 * math.sin(ang)))
    ang = math.radians(a0 - (a0 - a1) * max(0, min(frac, 1)))
    p.setPen(pen(t["panel_text"], 2)); p.drawLine(QPointF(cx, cy), QPointF(cx + (r - 4) * math.cos(ang), cy - (r - 4) * math.sin(ang)))
    dot(p, cx, cy, 4, t["panel_text"])
    pa = math.radians(a0 - (a0 - a1) * max(0, min(peak, 1))); p.setPen(pen(t["warn_dot"], 3))
    p.drawLine(QPointF(cx + (r - 2) * math.cos(pa), cy - (r - 2) * math.sin(pa)), QPointF(cx + (r + 6) * math.cos(pa), cy - (r + 6) * math.sin(pa)))
    p.restore()
    text(p, cx, cy + 12, label, font(st, T12, True), t["panel_text"], "c")
    text(p, cx, cy + 30, value, num_font(st, 20, True), t["panel_text"], "c", raw=True)


def studio(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100
    y = head_block(p, m, m, w - 2 * m, D, t, st, 28 if not narrow else 22, 2, tone=tone_of(D, t)) + 12
    el, now = _clock()
    # smoothed levels: attack 60 ms, release 300 ms
    lev = _ANIM["lev"]; dt = min(.1, now - lev.get("_t", now)); lev["_t"] = now
    def ball(k, target):
        cur = lev.get(k, 0.0)
        tau = .06 if target > cur else .3
        cur = target if reduced_motion() else cur + (target - cur) * min(1, dt / tau)
        lev[k] = cur; return cur
    hi = nice(max(D.max, D.up_peak, 1000))
    pos = lambda b: max(0.0, min(1.0, math.log10(max(b, 100) / 100.0) / math.log10(max(hi / 100.0, 10))))
    ph = 300 if not narrow else 190
    bridge = (m, y, w - 2 * m, ph)
    box(p, bridge, t["panel"], t["panel_edge"], 1, radius=6)
    for cx, cy in ((bridge[0] + 10, bridge[1] + 10), (bridge[0] + bridge[2] - 10, bridge[1] + 10), (bridge[0] + 10, bridge[1] + ph - 10), (bridge[0] + bridge[2] - 10, bridge[1] + ph - 10)):
        dot(p, cx, cy, 3, t["rail"]); hline(p, cx - 2, cx + 2, cy, t["panel_edge"], 1)
    pin = bridge[0] + 28; piw = bridge[2] - 56
    ncol = 3 if not narrow else 2
    cwid = piw / ncol
    r_ = min(70, cwid / 2.8)
    f12 = font(st, T12)
    for k, (lab, v, pk) in enumerate((("Receive", D.now_down, D.max), ("Send", D.now_up, D.up_peak))):
        cx = pin + cwid * (k + .5); cy = bridge[1] + 24 + r_ * 1.15
        fr = ball(lab, pos(v)); pf = pos(pk)
        _vu(p, cx, cy, r_, fr, pf, t, T_(lab), fmt_rate(v), st, t["accent"])
    # log meter under each needle: labelled
    my = bridge[1] + 24 + r_ * 1.15 + 76
    if not narrow:
        for k, (lab, v, pk) in enumerate((("Receive", D.now_down, D.max), ("Send", D.now_up, D.up_peak))):
            mx = pin + cwid * k + 16; mw = cwid - 70; segs = 28; sw_ = mw / segs; fr = lev.get(lab, 0)
            for s in range(segs):
                box(p, (mx + s * sw_, my, sw_ - 3, 12), t["accent"] if (s + .5) / segs < fr else t["rail"], radius=1)
            dec = 100.0
            while dec <= hi:
                xx = mx + mw * pos(dec); vline(p, xx, my + 16, my + 21, t["panel_text"], 1, .6); text(p, xx, my + 22, fmt_axis(dec), f12, t["panel_text"], "c", raw=True); dec *= 10
        # LED ladder: packets per second
        lx = pin + cwid * 2 + 24; ly = bridge[1] + 28; lh = ph - 56
        mxp = max(100, nice(max(D.pk_mean + [1]) * 1.2)); lit = round(10 * ball("pk", min(1, D.now_pk / mxp)))
        text(p, lx, ly, "Packets per second", font(st, T12, True), t["panel_text"])
        for s in range(10):
            yy = ly + 24 + (9 - s) * ((lh - 60) / 10)
            box(p, (lx, yy, 60, (lh - 60) / 10 - 4), t["accent"] if s < lit else t["rail"], radius=1)
        text(p, lx + 74, ly + 24, str(D.now_pk), num_font(st, 32, True), t["panel_text"], raw=True)
        text(p, lx + 74, ly + 62, "log scale, each tick x10" if False else "pkt/s", font(st, T12), t["panel_text"], raw=True)
        text(p, pin, bridge[1] + ph - 26, "Log scale, each tick x10. Tick on the arc = busiest second.", f12, t["panel_text"])
    if el < 1.5 or abs(lev.get("Receive", 0) - pos(D.now_down)) > .01:
        _live(p, 33)
    # channels: linear bars, 24 px pitch, value right after the bar
    cy0 = y + ph + 20
    text(p, m, cy0, "Devices", head_font(st, T18, True), t["text"])
    text(p, m + 100, cy0 + 4, "linear scale, busiest = full", font(st, T12), t["muted"])
    devs = D.busy(); vmax = (devs[0]["up"] + devs[0]["down"] or 1) if devs else 1
    nrows = max(3, min(8, int((h - cy0 - 56 - 40) // 28))) if not narrow else 4
    nrows = min(nrows, max(3, len(D.devices)))
    nw_ = 220 if not narrow else 130; bx = m + nw_; bw = w - 2 * m - nw_ - 110
    for i, d in enumerate(devs[:nrows]):
        yy = cy0 + 34 + i * 28
        if i: hline(p, m, w - m, yy - 6, t["border"], 1)
        text(p, m, yy, fit(d["name"], font(st, T14), nw_ - 12), font(st, T14), t["text"], raw=True)
        fr = (d["up"] + d["down"]) / vmax; segs = 36; sw_ = bw / segs; lit = max(1 if fr > 0 else 0, round(segs * fr))
        for s in range(segs):
            box(p, (bx + s * sw_, yy + 4, sw_ - 3, 10), (t["accent"] if i == 0 else C(t["accent"], .55)) if s < lit else t["rail"], radius=1)
        text(p, bx + bw + 14, yy, fmt_size(d["up"] + d["down"]), num_font(st, T14), t["muted"], raw=True)
    more_line(p, m, cy0 + 34 + min(nrows, len(devs)) * 28 + 4, nrows, D, st, t)


def need_studio(w):
    return (16 + 100 + 190 + 20 + 34 + 4 * 28 + 80) if w < 1100 else (32 + 100 + 250 + 20 + 34 + 5 * 28 + 40 + 56)


# ---------------------------------------------------------------- Swiss: grid, one red rule, big figures, a ledger
def swiss(p, D, t, dark, st, w, h):
    m = 64 if w >= 1100 else 24; narrow = w < 1100; ink, red = t["text"], t["accent"]
    gut = 24 if not narrow else 16; ncol = 12 if not narrow else 4
    col = (w - 2 * m - (ncol - 1) * gut) / ncol; gx = lambda c: m + c * (col + gut)
    cspan = lambda c0, n: gx(c0 + n - 1) + col - gx(c0)
    hline(p, m, w - m, m, ink, 2)
    y = m + 16
    text(p, gx(0), y, D.folio or "01", font(st, T14, True), ink, raw=True)
    text(p, gx(0 if narrow else 3), y, "Received now", font(st, T14), ink)
    if not narrow: text(p, gx(8), y, "Status", font(st, T14), ink)
    y += 28
    hs = 72 if not narrow else 48
    fb = head_font(st, hs, True); v, u = split_rate(D.now_down)
    wv = text(p, gx(0 if narrow else 3), y, v, fb, ink, raw=True)
    fu = head_font(st, 28 if not narrow else 22, True)
    text(p, gx(0 if narrow else 3) + wv + 8, y + QFontMetricsF(fb).ascent() - QFontMetricsF(fu).ascent(), u, fu, ink, raw=True)
    if narrow:
        y2 = y + QFontMetricsF(fb).height() + 10
        f_s = head_font(st, 22, True); text(p, gx(0), y2, fit(D.status(), f_s, w - 2 * m), f_s, ink, raw=True); y2 += 32
        for ln in wrap(D.detail(), font(st, T14), w - 2 * m, 2):
            text(p, gx(0), y2, ln, font(st, T14), ink, raw=True); y2 += 20
        y = y2 + 8
    else:
        fs = head_font(st, 24, True); sw_ = cspan(8, 4)
        text(p, gx(8), y, fit(D.status(), fs, sw_), fs, ink, raw=True)
        yy = y + 36
        for s in ([a["text"] for a in D.warn[:2]] or [D.detail()]):
            for ln in wrap(s, font(st, T14), sw_, 2):
                text(p, gx(8), yy, ln, font(st, T14), ink, raw=True); yy += 20
        y = max(y + QFontMetricsF(fb).height() + 8, yy + 6)
    box(p, (m, y, w - 2 * m, 8), red); y += 28
    # small multiples: ONE shared scale, so the upload really is small
    series = (("Download", D.dn_mean, D.now_down, 3, False), ("Upload", D.up_mean, D.now_up, 1, True), ("Packets per second", D.pk_mean, D.now_pk, 1, False))
    sh_ = 96 if not narrow else 70
    vm = nice(max(D.dn_mean + [1]) * 1.1); vp = nice(max(D.pk_mean + [1]) * 1.1)
    span = 4 if not narrow else 2
    for i, (lab, vals, now, lw, dsh) in enumerate(series):
        if narrow and i == 2: break
        x0 = gx(i * span); x1 = x0 + cspan(i * span, span - (0 if narrow else 1)); sc = vp if i == 2 else vm
        text(p, x0, y, lab, font(st, T14, True), ink)
        text(p, x1, y, fmt_rate(now) if i < 2 else str(int(now)), num_font(st, T14), ink, "r", raw=True)
        pts = [(D.X(x0, x1 - x0, k), y + 28 + sh_ - min(vv, sc) / sc * sh_) for k, vv in enumerate(vals)]
        p.strokePath(trace(pts, D, D.sw(x1 - x0), linear=True), pen(ink, lw, DASH if dsh else None)); hline(p, x0, x1, y + 28 + sh_, ink, 2)
        text(p, x0, y + 34 + sh_, D.span_label(), font(st, T12), t["muted"])
        cap = (T_("x%.2f of download") % (now / max(D.now_down, 1))) if i == 1 else (T_("same scale as download") if False else T_("top %s") % (fmt_axis(sc) if i < 2 else str(int(sc))))
        text(p, x1, y + 34 + sh_, cap, font(st, T12), t["muted"], "r", raw=True)
    y += 28 + sh_ + 58
    # ledger: Devices / Protocols / Events in three columns
    lc = 3 if not narrow else 1; lspan = 4 if not narrow else 4
    for c in range(lc):
        x0 = gx(c * lspan); wd = cspan(c * lspan, lspan - (1 if not narrow else 0))
        title = (T_("Devices"), T_("Protocols"), T_("Events"))[c]
        hline(p, x0, x0 + wd, y, ink, 2); text(p, x0, y + 8, title, font(st, T14, True), ink, raw=True)
        n = max(3, min(6, int((h - y - 56 - 40) // 34))) if not narrow else 3
        if c == 0:
            dev_rows(p, x0, y + 40, wd, D, st, t, min(n, 5), 48, bar=False, colour=ink)
        elif c == 1:
            for i, (nm, b) in enumerate(D.protocols[:n]):
                yy = y + 40 + i * 34; hline(p, x0, x0 + wd, yy - 4, ink, 1, .35)
                text(p, x0, yy + 2, nm, font(st, T14, True), ink, raw=True); text(p, x0 + wd, yy + 2, fmt_size(b), num_font(st, T14), ink, "r", raw=True)
        else:
            for i, a in enumerate(D.alerts[:n]):
                yy = y + 40 + i * 34; hline(p, x0, x0 + wd, yy - 4, ink, 1, .35)
                text(p, x0, yy + 2, fit(a["text"], font(st, T14), wd), font(st, T14), ink, raw=True)
        if narrow and c == 0: break


def need_swiss(w):
    return (24 + 220 + 240 + 40 + 3 * 34 + 100) if w < 1100 else (64 + 200 + 130 + 58 + 40 + 6 * 34 + 56)


# ---------------------------------------------------------------- Root: tmux panes, monospace everything
def root(p, D, t, dark, st, w, h):
    narrow = w < 1100
    f = font(st, 14, role="mono"); fb = font(st, 14, True, role="mono"); fm = QFontMetricsF(f)
    ch = fm.horizontalAdvance("M"); lh = 20; ink = t["text"]; red = t["accent"]
    def pane(x, y, w_, h_, title):
        return paint_card(p, (x, y, w_, h_), st, t, title, tone=red, dark=dark)
    L = 16; R_ = w - 16; TOP = 28
    gap = 16
    if narrow:
        c1 = (L, TOP, R_ - L)
    cwid = R_ - L
    if narrow:
        tr_ = (L, TOP, cwid, 300); dv = (L, TOP + 300 + gap, cwid, 220); ev = (L, TOP + 520 + 2 * gap, cwid, 220); pr_ = (L, TOP + 740 + 3 * gap, cwid, 200)
    else:
        pw_ = 220; dw = 330
        fl = cwid - dw - pw_ - 2 * gap
        tr_ = (L, TOP, fl, 270); ev = (L, TOP + 270 + gap, fl, max(200, h - TOP - 270 - gap - 56))
        dv = (L + fl + gap, TOP, dw, h - TOP - 56); pr_ = (L + fl + gap + dw + gap, TOP, pw_, h - TOP - 56)
    # traffic: the status line, then the braille graph
    pane(*tr_, "traffic"); ev_i = pane(*ev, "events"); dv_i = pane(*dv, "devices"); pr_i = pane(*pr_, "protocols")
    x0, y0 = tr_[0] + 14, tr_[1] + 14
    cursor = "█" if (int(time.monotonic() * 2) % 2 == 0 and not reduced_motion()) else " "
    elt, now = _clock()
    line = "$ status  " + D.status() + (": " + D.warn[0]["text"] if D.warn else "")
    nshow = len(line) if reduced_motion() else min(len(line), int(elt / .025))
    text(p, x0, y0, fit(line[:nshow], fb, tr_[2] - 28) + (cursor if nshow >= len(line) else ""), fb, ink, raw=True)
    if nshow < len(line): _live(p, 33)
    cols_n = max(10, int((tr_[2] - 28 - 36) / ch)); rows_n = 8; n2 = cols_n * 2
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
    fbr = font(st, 14, families=["Cascadia Mono", "DejaVu Sans Mono", "Segoe UI Symbol", "Consolas", "monospace"])
    gy = y0 + 32
    gx0 = x0 + 5 * ch
    text(p, x0, gy, fmt_axis(D.top), f, t["muted"], raw=True); text(p, x0, gy + (rows_n - 1) * 17, "0", f, t["muted"], raw=True)
    for r in range(rows_n):
        text(p, gx0, gy + r * 17, "".join(chr(0x2800 + b) for b in grid[r]), fbr, ink, raw=True)
    yb = gy + rows_n * 17 + 6
    text(p, x0, yb, "rx %-10s tx %-10s max %s" % (fmt_rate(D.now_down), fmt_rate(D.now_up), fmt_rate(D.max)), f, ink, raw=True)
    text(p, x0, yb + lh, T_("Each column = 5 seconds"), f, t["muted"], raw=True)
    # devices: name, then [#####   ] size on one line
    vmax = max([d["up"] + d["down"] for d in D.busy()] + [1])
    nb = max(8, int((dv[2] - 28 - 14 * ch) / ch)); bw = max(8, int((dv[2] - 28) / ch) - 11)
    nrows = int((dv[3] - 40) // (2 * lh))
    for i, d in enumerate(D.busy()[:nrows]):
        y = dv[1] + 22 + i * 2 * lh
        text(p, dv[0] + 14, y, fit(d["name"], f, dv[2] - 28 - (7 * ch if d.get("unnamed") else 0)), f, ink, raw=True)
        if d.get("unnamed"): text(p, dv[0] + dv[2] - 14, y, "[new]", f, red, "r", raw=True)
        tot = d["up"] + d["down"]; n = max(1 if tot else 0, int(round(tot / vmax * bw)))
        text(p, dv[0] + 14, y + lh, "[" + "#" * n + " " * (bw - n) + "]", f, ink, raw=True)
        text(p, dv[0] + 14 + (bw + 2) * ch + 6, y + lh, fmt_size(tot), f, ink, raw=True)
    for i, a in enumerate(D.alerts[:int((ev[3] - 36) // lh)]):
        warn = a["sev"] != "INFO"
        text(p, ev[0] + 14, ev[1] + 22 + i * lh, "!! warn" if warn else "   info", fb if warn else f, t["danger"] if warn else t["muted"], raw=True)
        text(p, ev[0] + 14 + 9 * ch, ev[1] + 22 + i * lh, fit(a["text"], f, ev[2] - 28 - 9 * ch), f, ink, raw=True)
    for i, (n_, b) in enumerate(D.protocols[:int((pr_[3] - 36) // lh)]):
        text(p, pr_[0] + 14, pr_[1] + 22 + i * lh, n_, f, ink, raw=True); text(p, pr_[0] + pr_[2] - 14, pr_[1] + 22 + i * lh, fmt_size(b), f, ink, "r", raw=True)


def need_root(w):
    return (28 + 300 + 220 + 220 + 200 + 4 * 16 + 56) if w < 1100 else (28 + 270 + 16 + 200 + 56)


# ---------------------------------------------------------------- Phosphor: one beam, one rotating readout
def phosphor(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; ink, dim = t["text"], t["muted"]
    f = font(st, T14); fb = font(st, T14)
    elt, now = _clock()
    head = "> " + D.status().upper() + ("_" if (int(now * 2) % 2 == 0 or reduced_motion()) else " ")
    text(p, m, m, fit(head, font(st, 24 if not narrow else 18), w - 2 * m), font(st, 24 if not narrow else 18), ink, raw=True)
    yy = m + 38
    for ln in wrap(D.detail(), f, w - 2 * m, 2):
        text(p, m, yy, ln, f, dim, raw=True); yy += 20
    sx, sy = m + 56, yy + 36; sw = w - 2 * m - 56
    sh = max(200, min(h - sy - 56 - 240, 340)) if not narrow else 150
    box(p, (sx, sy, sw, sh), t["screen"], t["border"], 1)
    for k in range(1, 10): vline(p, sx + sw * k / 10, sy, sy + sh, t["muted"], 1, .5, [1, 5])
    for k in range(1, 4): hline(p, sx, sx + sw, sy + sh * k / 4, t["muted"], 1, .5, [1, 5])
    for k, v in ((0, 1.0), (1, .5), (2, 0.0)):
        text(p, sx - 8, sy + sh * (.0 if k == 0 else .5 if k == 1 else 1.0) - (0 if k == 0 else 8 if k == 1 else 14), fmt_axis(D.top * v) if v else "0", font(st, FLOOR), t["muted"], "r", raw=True)
    pts = [(D.X(sx, sw, i), sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.dn_mean)]
    tr = trace(pts, D, D.sw(sw), linear=True, step=True)
    p.strokePath(tr, pen(t["s1"], 6, a=.18)); p.strokePath(tr, pen(t["s1"], 2))
    ups = [(D.X(sx, sw, i), sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.up_mean)]
    p.strokePath(trace(ups, D, D.sw(sw), linear=True, step=True), pen(t["s2"], 1.5, DASH))
    for k, lab in ((0, "%s ago" % fmt_duration(D.axis_s)), (1, "%s ago" % fmt_duration(D.axis_s / 2)), (2, "now")):
        text(p, sx + sw * k / 2, sy + sh + 6, lab, font(st, FLOOR), dim, "l" if k == 0 else "c" if k == 1 else "r", raw=True)
    text(p, sx, sy - 24, T_("SOLID = RECEIVED · DASHED = SENT"), font(st, FLOOR), dim, raw=True)
    text(p, sx + sw, sy - 24, T_("FULL SCALE") + " " + fmt_rate(D.top), font(st, FLOOR), dim, "r", raw=True)
    # the rotating readout: one metric at a time, 5 s each, never moving text
    ry = sy + sh + 44
    mets = (("RECEIVING", fmt_rate(D.now_down)), ("SENDING", fmt_rate(D.now_up)), ("BUSIEST SECOND", fmt_rate(D.max)), ("PACKETS / S", str(D.now_pk)))
    idx = 0 if reduced_motion() else int(now / 5) % 4
    lab, val = mets[idx]
    text(p, m, ry, T_(lab), f, dim, raw=True)
    text(p, m, ry + 22, val, font(st, 44 if not narrow else 30), t["s1"], raw=True)
    for k in range(4):
        text(p, m + k * 18, ry + (80 if not narrow else 60), "●" if k == idx else "○", f, ink if k == idx else dim, raw=True)
    _live(p, 250)
    dx = m + (int((w - 2 * m) * .46) if not narrow else 0); dy = ry if not narrow else ry + 84
    dwid = w - m - dx
    n = max(3, min(7, int((h - dy - 56) // 28))) if not narrow else 3
    for i, d in enumerate(D.busy()[:n]):
        text(p, dx, dy + i * 28, fit(d["name"], f, dwid - 100), f, ink if i == 0 else dim, raw=True)
        text(p, dx + dwid, dy + i * 28, fmt_size(d["up"] + d["down"]), num_font(st, T14), ink if i == 0 else dim, "r", raw=True)


def need_phosphor(w):
    return (16 + 100 + 200 + 330 + 120 + 3 * 28 + 56) if w < 1100 else (32 + 100 + 200 + 240 + 56)


DRAW = dict(Sleek=sleek, Signal=signal, Atlas=atlas, Scope=scope, Fiber=fiber, Blueprint=blueprint,
            Studio=studio, Swiss=swiss, Root=root, Phosphor=phosphor)
NEED = dict(Sleek=need_sleek, Signal=need_signal, Atlas=need_atlas, Scope=need_scope, Fiber=need_fiber, Blueprint=need_blueprint,
            Studio=need_studio, Swiss=need_swiss, Root=need_root, Phosphor=need_phosphor)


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




def bind(app_module, core):
    global APP, CORE
    APP, CORE = app_module, core
    _TR.clear()


def style_key(style):
    """The core names "Signal / Voltage"; the engine keys on the first word."""
    k = (style or "").split(" ")[0]
    return k if k in STYLES else ""


def apply(window, style, palette_name):
    k = style_key(style)
    dark = CORE._hex_lum(window.theme.get("window_bg", "#ffffff")) < 0.4 if CORE else False
    cfg = getattr(window, "config", None)
    get = (lambda key, dflt=None: cfg.get(key, dflt)) if cfg is not None else (lambda key, dflt=None: dflt)
    adapted = bool(get("appearance.high_contrast", False)) or str(get("accessibility.colorblind", "Off")) != "Off"
    STATE.update(style=k, dark=dark, pal=palette_name, shell=dict(getattr(window, "shell_k", {}) or {}), adapted=adapted,
                 warn=window.theme.get("warn_fg", ""), good=window.theme.get("good_fg", ""),
                 reduce=bool(get("accessibility.reduce_motion", False)))
    _TR.clear()


def tokens():
    """The live look's palette (the pack), except that a high-contrast or colour-blind palette from the shell wins."""
    k = STATE["style"] or "Sleek"
    t = palette(k, STATE["dark"])
    sh = STATE.get("shell") or {}
    if STATE.get("adapted"):
        for mine, theirs in (("bg", "bg"), ("surf", "card"), ("text", "fg"), ("muted", "muted"), ("border", "border"), ("accent", "accent")):
            if sh.get(theirs):
                t[mine] = sh[theirs]
        t["warn"] = STATE.get("warn") or t["warn"]; t["good"] = STATE.get("good") or t["good"]; t["danger"] = sh.get("danger") or t["danger"]
    return t


def data_from_model(model, label, status=None, folio=None):
    """The live model, in the shape the compositions draw. status = win.overall_status(), folio = win.view_folio("dash")."""
    now = time.time(); out = {"secs": 300}
    for name in ("bytes_down", "bytes_up", "packets"):
        out[name] = [v for _b, v in model.metrics.series[name].series(1, 300, now)]
    out["protocols"] = [[p, b] for p, b in model.metrics.top_protocols(recent_minutes=5, n=7)]
    devs = sorted(model.registry.by_key.values(), key=lambda d: -(d.bytes_up + d.bytes_down))
    out["devices"] = [{"name": label(d), "ip": getattr(d, "ip", "") or "", "up": d.bytes_up, "down": d.bytes_down,
                       "state": str(getattr(d, "state", "")).split(".")[-1].upper(), "key": k,
                       "cls": getattr(d, "user_class", "") or getattr(d, "device_class", ""),
                       "unnamed": not (getattr(d, "alias", "") or getattr(d, "user_class", ""))}
                      for k, d in ((getattr(d, "key", None), d) for d in devs)]
    g = Counter()
    for w in model.websites.values():
        g[w.registrable] += w.requests
    out["sites"] = g.most_common(8)
    out["alerts"] = [{"sev": str(getattr(a.severity, "name", a.severity)).upper(), "text": str(getattr(a, "title", "") or getattr(a, "reason", ""))}
                     for a in list(model.alerts.alerts.values())[:40]]
    if status is not None:
        out["status"] = {k: getattr(status, k, None) for k in ("level", "headline", "detail", "count")}
    if folio:
        out["folio"] = folio
    return out


def paint_dashboard(p, w, h, d):
    """Draw this style's Dashboard into w x h. Geometry follows the viewport (layout per style); the canvas is
    page_height(w, vh) tall, so the page scrolls only when its minimum content really exceeds the viewport."""
    k = STATE["style"] or "Sleek"
    t = tokens(); dark = STATE["dark"]
    p.fillRect(QRectF(0, 0, w, h), C(t["bg"]))
    p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    if sum(d["bytes_down"]) + sum(d["bytes_up"]) == 0 and not d["devices"]:
        paint_empty(p, QRectF(0, 0, w, min(h, 560)), k, t, "idle", T_("Nothing seen yet"),
                    "Click Start watching to see your network live, or turn on Demo Mode.")
        return
    D = Data(d)
    p.save()
    try:
        DRAW[k](p, D, t, dark, k, w, max(h, NEED[k](w)))
    finally:  # a drawing bug must never leave the painter half-transformed
        p.restore()


def page_height(w, vh=None):
    """Height the Dashboard canvas needs at width w. Old call page_height(w): the old fixed value.
    New call page_height(w, vh): the viewport height, or the style's minimum content height when that is taller."""
    if vh is None:
        return int(800 * min(1.0, w / 1100.0))
    return int(max(NEED[STATE["style"] or "Sleek"](w), vh))


# ---- contrast report (SH's check_qt --contrast prints it)
def _lum(h):
    c = QColor(h); r = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        r.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return .2126 * r[0] + .7152 * r[1] + .0722 * r[2]


def contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


CHECKS = (("text", "bg", 7.0), ("text", "surf", 7.0), ("muted", "bg", 4.5), ("muted", "surf", 4.5), ("on_accent", "accent", 4.5), ("edge", "bg", 3.0),
          ("accent", "bg", 3.0), ("s1", "surf", 3.0), ("s2", "surf", 3.0), ("warn", "surf", 4.5), ("danger", "surf", 4.5), ("good", "surf", 4.5), ("link", "bg", 4.5))


def contrast_report():
    """Every token pair below its ratio: [(style, mode, fg, bg, ratio, need)]."""
    out = []
    for s in STYLES:
        for dark in (True, False):
            t = palette(s, dark)
            for fg, bg, need in CHECKS:
                r = contrast(t[fg], t[bg])
                if r < need:
                    out.append((s, "dark" if dark else "light", fg, bg, round(r, 2), need))
    return out
