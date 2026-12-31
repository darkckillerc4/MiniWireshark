"""MiniWireshark V6 Modern on Qt: the style engine (see CONTRACT.md).

One palette source (themes/modern-pack.json, schema 2), one type scale, one spacing/radius/focus spec,
the number formatter wrappers, the shared painted primitives (card, severity mark, empty state,
elevation, motion) and one Dashboard composition per style that follows the viewport (layout(w, h)).
Views ask `palette()/tokens()` and `paint_dashboard(p, w, h, data)`; apply() only adds to the shell's look.
"""
import json
import math
import os
import re
import time
from collections import Counter

from PySide6.QtCore import Qt, QPointF, QRectF, QObject, QEvent
from PySide6.QtGui import (QFontDatabase, QRegion, QCursor, QBrush, QColor, QFont, QLinearGradient, QRadialGradient, QPainter, QPainterPath,
                           QPen, QFontMetricsF, QImage)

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


def _classic():
    """classic_pack (Legacy on Qt), or None where it is not loaded."""
    try:
        return APP.load_addon("classic_pack") if APP is not None else None
    except Exception:  # noqa: BLE001
        return None


def palette(style, dark):
    """The ONE token source: themes/modern-pack.json v2 (a fresh dict every call).
    Style "" is Legacy: the Classic colours over a neutral base."""
    k = style if style in _V2["palette"] else "Sleek"
    t = dict(_V2["palette"][k]["dark" if dark else "light"])
    if k == "Swiss":      # a selection is calm grey in this idiom, never a pink that reads as an error (the pack's pink is fingerprinted: override here)
        t["select"] = "#2C2C2C" if dark else "#E6E6E6"
        t["accent"] = _reach_on(t["accent"], "#ffffff" if dark else "#000000", (t["select"], t["surf"], t["bg"]), 4.5)      # the red word on a selected row is text
    if k == "Root":      # red means a problem or the main action: a "good to know" mark is not one
        t["info"] = t["muted"]
    fb = _FALLBACK["dark" if dark else "light"]
    for key in _BASEKEYS:
        t.setdefault(key, fb.get(key) or t.get("surf") or t.get("bg") or "#808080")
    for key in ("kind_device", "kind_lookup", "kind_secure", "kind_alert"):      # a kind word is text: 4.5:1 on the row, selected or not
        if t.get(key):
            t[key] = _reach_on(t[key], t["text"], (t["select"], t["surf"], t["bg"]), 4.5)
    if not style:
        c = _classic()
        if c is not None:
            c.engine_tokens(t)
    return t


def _reach_on(col, toward, grounds, ratio):
    """col moved toward `toward` just far enough to hold `ratio` on every ground (unchanged when it already does)."""
    for step in range(0, 11):
        c = QColor(col); q = QColor(toward)
        k = step / 10
        c = QColor(*(int(c.red() * (1 - k) + q.red() * k), int(c.green() * (1 - k) + q.green() * k), int(c.blue() * (1 - k) + q.blue() * k))).name()
        if all(contrast(c, g) >= ratio for g in grounds):
            return c
    return toward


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
            ring=dict(w=2, offset=2, kind=dict(Root="square", Phosphor="dotted", Blueprint="dotted", Swiss="square", Signal="square", Scope="square").get(s, "solid")))
    for s in STYLES}
METRICS[""] = dict(_M, radius=0, row_h=28, gutter=16, ring=dict(w=2, offset=1, kind="solid"))   # Legacy = Classic: square
FLOOR = 12  # smallest painted text, px


def font_stack(style, role="sans"):
    if not style:                      # Legacy: the native UI face
        c = _classic()
        if c is not None:
            return c.font_stack("mono" if role == "mono" else "sans")
    fs = _V2.get("fonts", {}).get(style if style in STYLES else "Sleek") or {}
    if role == "body":
        role = fs.get("body", "sans")
    out = list(fs.get(role) or fs.get("sans") or ["Segoe UI", "sans-serif"])
    for g in ("monospace", "sans-serif", "serif"):  # generic names last, so Linux/macOS never fall to a random face
        pass
    want = "monospace" if role == "mono" else "serif" if role == "serif" else "sans-serif"
    if want not in out and not any(x in ("monospace", "sans-serif", "serif") for x in out):
        out.append(want)
    if role == "mono" and style in ("Root", "Phosphor") and "DejaVu Sans Mono" not in out:      # Linux without Cascadia or Consolas: Qt drops a bare "monospace" and the words fell to the sans (imp-C-R3-08)
        out.insert(next((i for i, x in enumerate(out) if x in _GENERIC), len(out)), "DejaVu Sans Mono")
    return out


_GENERIC = ("monospace", "sans-serif", "serif")
_HAVE = None


def font_css(style, role="sans"):
    return ", ".join('"%s"' % f if f not in _GENERIC else f for f in font_stack(style, role))


def rich_css(style, role="sans"):
    """The stack for rich text. It takes the first family and, when that is not installed, falls to the app's sans without
    trying the rest (a man page in Inter): so an installed face, else the generic name, leads. Style sheets keep font_css
    (the bars were laid out with it: a wider face pushed Root's view list to two rows)."""
    global _HAVE
    if _HAVE is None:
        _HAVE = set(QFontDatabase.families())
    stack = font_stack(style, role)
    lead = [f for f in stack if f in _HAVE] or [f for f in stack if f in _GENERIC]
    stack = lead + [f for f in stack if f not in lead]
    return ", ".join('"%s"' % f if f not in _GENERIC else f for f in stack)


FONTS = {s: font_stack(s, "body") for s in STYLES}  # kept for callers that read the old name
_MONO_LOOKS = ("Scope", "Phosphor", "Root")
_NO_BOLD = ("Phosphor",)   # Lucida Console has no bold: brightness carries emphasis there


def font(style, px, bold=False, families=None, role=None, track=None):
    f = QFont()
    f.setFamilies(families or font_stack(style, role or "body"))
    f.setPixelSize(int(max(px, FLOOR + (1 if style in _MONO_LOOKS else 0))))     # monospace faces on near-black read small: 13 px there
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
    for tag in (("tnum", "onum") if style == "Atlas" and role != "sans" else ("tnum", "lnum")):   # Atlas: old-style figures in the serif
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


def idle_tint(col, t):
    """A graphic (a bar, a trace, a meter) after Stop: the same colour three parts in five toward the page, so it reads as the last
    reading, not as a live instrument. Text is never tinted (it stays 4.5:1)."""
    if not STATE.get("idle"):
        return col
    a, b = QColor(col), QColor(t["bg"])
    return QColor(*(int(a.red() * .4 + b.red() * .6), int(a.green() * .4 + b.green() * .6), int(a.blue() * .4 + b.blue() * .6))).name()


_TR = {}


def L_(label, value=""):
    """"Label: value"; French keeps a no-break space before the colon."""
    colon = "\xa0:" if getattr(CORE, "CURRENT_LOCALE", "en") == "fr" else ":"
    return label + colon + (" " + value if value else "")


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


# Words that say "this very moment": when the figures are the last reading (after Stop) they say so instead.
_IDLE_WORDS = {"Speed right now": "Last reading", "Right now": "Last reading", "Devices online": "Devices seen",
               "Download now": "Download, last reading", "Upload now": "Upload, last reading",
               }


def _idle_key(s):
    return _IDLE_WORDS.get(s, s) if STATE.get("idle") else s


def _end_word(s):
    """A chart's right end: "now" while watching, the clock time of the last reading after Stop."""
    end = STATE.get("idle") and STATE.get("end")
    return end if end and s in ("now", T_("now")) else s


def _ago(secs):
    """An axis label left of a chart's right end: "5 min ago", or "-5 min" when that end is not now."""
    return "-" + fmt_duration(secs) if STATE.get("idle") else T_("%s ago") % fmt_duration(secs)


def text(p, x, y, s, f, col, align="l", w=None, raw=False):
    """Draw s with its top at y. s is an English key and is translated unless raw=True (names, IPs, numbers)."""
    s = _end_word(s)
    if not raw and s and any(c.isalpha() for c in s):
        s = T_(_idle_key(s))
    p.setFont(f); p.setPen(C(col) if isinstance(col, str) else col)
    fm = QFontMetricsF(f); tw = fm.horizontalAdvance(s)
    if align == "r": x -= tw
    elif align == "c": x -= tw / 2
    p.drawText(QPointF(x, y + fm.ascent()), s)
    if STATE.get("lines") is not None and s.strip():
        r_ = p.worldTransform().mapRect(QRectF(x, y, tw, fm.height()))
        STATE["lines"].append((r_.top(), r_.bottom()))
    if STATE.get("holes") is not None and p.opacity() > .99 and s.strip():   # the greyed last reading keeps its text at full strength
        lr = QRectF(x, y, tw, fm.height())
        if not p.hasClipping() or p.clipBoundingRect().intersects(lr):
            STATE["holes"].append(p.worldTransform().mapRect(lr).adjusted(-1, -1, 1, 1).toAlignedRect())
    return tw


def tw_(s, f, raw=False):
    s = _end_word(s)
    if not raw and s and any(c.isalpha() for c in s):
        s = T_(_idle_key(s))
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
    return fmt_rate(v, axis=True)


def fmt_duration(s):
    if 60 <= round(s) < 3600 and round(s) % 60 == 0:      # "2 min", never "2 min 00 s"
        return T_("%d min") % (round(s) // 60)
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
    p.setBrush(QBrush(C(fill, a)) if fill else Qt.NoBrush)      # a is the opacity of the fill too (it used to colour only the line: a 'quiet wash' drew as a solid slab)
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
    return next(m * e for m in (1, 2, 5, 10) if m * e >= v)


def nice_top(v):
    """The speed axis's top: the next round number with about 15% of air (60, 75 or 80, not 100 for a 60 peak)."""
    e = 10 ** math.floor(math.log10(max(v, 1)))
    return next(m * e for m in (1, 1.5, 2, 3, 4, 5, 6, 7.5, 8, 10) if m * e >= v)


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
    for word in [x for x in s.replace("\n", " ").split(" ") if x]:      # a no-break space holds "moi ?" together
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


def trace(pts, D, sw, linear=False, step=False, smooth=False):
    """One series as a path. Steps while data is short; then a monotone curve, or straight segments for the drawn styles."""
    if step or (D.step and not smooth):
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


def rec(r, small=False):
    """Dashboard fold: a block the first screen must not cut in half (x, y, w, h). A no-op unless fold_shift() is measuring."""
    if STATE.get("rec") is not None:
        r = r if isinstance(r, (tuple, list)) else (r.x(), r.y(), r.width(), r.height())
        if small or (r[3] >= 40 and r[2] >= 120):
            STATE["rec"].append((r[1], r[1] + r[3]))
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
    if reduced_motion() or STATE.get("idle"):       # a last reading does not move
        return
    dev = p.device()
    if hasattr(dev, "update"):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(ms, dev.update)


def pk_word(D):
    """Beginner's plain verdict for packet traffic, against the middle value of the last minute: over 1.5 times it is
    Busier, under half is Calmer, nothing is Quiet. The label says what it is compared with."""
    if D.now_pk == 0:
        return T_("Quiet")
    usual = sorted(D.pk_mean)[len(D.pk_mean) // 2] or 1
    w = T_("Busier") if D.now_pk > 1.5 * usual else T_("Calmer") if D.now_pk < .5 * usual else T_("As usual")
    return w.replace(" ", "\u00a0")      # one value: some looks split a figure from its unit at a space


USUAL_BAND = (.25, .75)      # pk_word's "as usual" (half to one and a half times usual) on a dial or ladder whose middle is usual


def pk_level(D):
    """Where this second stands against the usual one, for a dial or a ladder whose middle is "usual" (the same
    thresholds as pk_word: Calmer under a quarter, Busier over three quarters)."""
    usual = sorted(D.pk_mean)[len(D.pk_mean) // 2] or 1
    return 0.0 if D.now_pk == 0 else min(1.0, D.now_pk / (2.0 * usual))


def up_title():
    """The name of the upload chart under the download one (its top value is on its axis)."""
    return T_("Upload (drawn larger)") if STATE.get("beginner") else T_("Upload, own scale")


def up_cap(top):
    """The upload strip's caption: it is drawn on its own, smaller scale. Beginner says it in plain words."""
    if STATE.get("beginner"):
        return T_("Upload is drawn larger here: it reaches %s") % fmt_rate(top)
    return T_("Upload, its own scale: 0 to %s") % fmt_rate(top)


def pk_stat(D):
    """(label, value, unit): Beginner reads a plain word, Advanced the packets-per-second count."""
    if STATE.get("beginner"):
        return T_("Traffic vs usual"), pk_word(D), ""
    return T_("Packets per second"), str(int(D.now_pk)), T_("pkt/s")


def nice125(v):
    e = 10 ** math.floor(math.log10(max(v, 1e-9)))
    return next(m * e for m in (1, 2, 5, 10) if m * e >= v * .999)


# ---- Data: the live model in the shape the compositions draw
M_, PAD, GAP = 32, 24, 16
T12, T14, T18, T24 = 12, 14, 18, 24
SLOTS = 60
SMOOTH_FROM = 24
DASH = [4, 3]       # upload, in every style
B = 5


def _hum(d):
    return d


# what a beginner reads instead of a bare protocol name (the short name stays, in brackets, for when they search for it)
PLAIN_PROTO = {"TLS": "Secure web (TLS)", "QUIC": "Video and apps (QUIC)", "DNS": "Website lookup (DNS)", "DHCP": "Joining the network (DHCP)",
               "HTTP": "Unsecured web (HTTP)", "TCP": "Other connections (TCP)", "UDP": "Quick messages (UDP)", "ARP": "Finding devices (ARP)",
               "mDNS": "Local names (mDNS)", "LLMNR": "Local names (LLMNR)", "NBNS": "Local names (NetBIOS)", "SSDP": "Device discovery (SSDP)",
               "ICMP": "Ping and errors (ICMP)", "NTP": "Time check (NTP)"}


def protocol_rows(rows):
    """The protocol list as the current mode words it."""
    if not STATE.get("beginner"):
        return rows
    return [[T_(PLAIN_PROTO.get(n, n)), b] for n, b in rows]


def peak_words(v):
    """The chart's highest point. It is a 5-second average, and says so: the "busiest second" figure beside it is higher."""
    return (T_("fastest 5 s: %s") if STATE.get("beginner") else T_("5 s peak %s")) % fmt_rate(v)


class Data:
    def __init__(self, d):
        self.raw = d
        down, up, pk = d["bytes_down"], d["bytes_up"], d["packets"]
        first = next((i for i, v in enumerate(down) if v or up[i]), len(down) - 1)
        first = min(first, len(down) - 20)
        self.down, self.up, self.pk = down[first:], up[first:], pk[first:]
        self.span = len(self.down)
        real = max(self.down) if self.down else 0     # the busiest bin (0 when idle or sub-byte)
        self.max = max(real, 1)                      # the scale never divides by 0
        self.max_at = (self.span - 1 - self.down[::-1].index(real)) if self.down else 0
        self.up_peak = max(self.up + [1])
        self.devices = d["devices"]; self.sites = d["sites"]; self.alerts = d["alerts"]; self.protocols = protocol_rows(d["protocols"])
        self.warn = [a for a in self.alerts if a["sev"] in ("WARNING", "CRITICAL", "HIGH", "DANGER")]
        _st = d.get("status") or {}
        if _st.get("items") is not None:
            # one verdict: the shell's Status owns the list, the counts and the words (D-VERDICT)
            self.warn = [{"sev": "WARNING", "text": it[1], "kind": it[0]} for it in _st["items"]]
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
        self.top = max(10, nice_top(max(self.dn_mean + [1]) * 1.15))   # the plotted line fits with air; the bin-max envelope may touch the top
        # honest axis: spans the data plus 15%, never less than 20 s (4 bins), never more than 5 min
        self.slots = max(4, min(SLOTS, int(math.ceil(self.nb * 1.15))))
        if self.slots < SLOTS:      # ONE window value: whole 30 s ticks wide, from the first sample's slot to "now" (slots - 1 steps), so ruler, dimension line and trace agree
            self.slots = min(SLOTS, 6 * -(-(self.slots - 1) // 6) + 1)
        self.axis_s = (self.slots - 1) * B
        self.win = max(1, -(-self.axis_s // 60))
        self.now_down, self.now_up, self.now_pk = self.dn_mean[-1], self.up_mean[-1], round(self.pk_mean[-1])
        st = d.get("status") or {}
        self.level = st.get("level") or ("warn" if self.warn else "ok")
        self._head, self._det = st.get("headline"), st.get("detail")
        self.folio = d.get("folio") or ""
        self.live = d.get("live", True); self.age = d.get("age")
        self.stale = d.get("stale") or ""
        self.end = d.get("end") or time.strftime("%H:%M")
        if not self.live:       # after Stop: the figures are the last reading, and the page says so
            if not self._head:
                mins = max(1, int(round((self.age or 60) / 60.0)))
                self._head = T_("Last reading, %d min ago") % mins
                self._det = T_("Click Start watching to see your network live.")
                st = dict(st, level="unknown", count=0); self.level = "unknown"
            self.stale = self.stale or T_("Last reading")
            # "now" is the last second that carried anything, not the empty seconds since Stop
            k = next((i for i in range(self.nb - 1, -1, -1) if self.dn_mean[i] or self.up_mean[i]), self.nb - 1)
            self.now_down, self.now_up, self.now_pk = self.dn_mean[k], self.up_mean[k], round(self.pk_mean[k])
            self.devices = [dict(x, state="SEEN") for x in self.devices]     # nobody is "active" when nothing is watched
        self.count = st.get("count", len(self.warn))
        self.n_alert = len([a for a in self.warn if a.get("kind", "alert") == "alert"])
        self.alert_txt = str(self.n_alert) if (self.live or self.n_alert) else "\u2013"     # not watching and nothing kept: never "0" (that reads as all clear)
        # the one number the headline is about: read it from the headline itself, so a numeral never disagrees with its sentence
        _m = re.match(r"\s*(\d+)", self._head or "")
        self.head_n = int(_m.group(1)) if _m else (0 if self._head and self.level in ("ok", "unknown", "notice") else self.count)
        self.unnamed = [x for x in self.devices if x.get("unnamed")]
        self.new_n = len(self.unnamed)
        if len(self.unnamed) == len(self.devices) and len(self.devices) >= 3:      # every device "new": a tag on all of them says nothing (the Devices page lists them)
            self.devices = [dict(x, unnamed=False) for x in self.devices]
        if STATE.get("beginner") and self.unnamed:      # Beginner: said once in the head, never a chip on every row
            self.devices = [dict(x, unnamed=False) for x in self.devices]
            self.unnamed = []

    def X(self, x, w, i):
        return x + w * (self.slots - self.nb + i) / max(self.slots - 1, 1)

    def sw(self, w):
        return w / max(self.slots - 1, 1)

    def span_label(self):
        if self.axis_s < 60:      # the head and the axis under it name one range
            return T_("last %d s") % self.axis_s
        if self.axis_s % 60:      # "last 2 min" over an axis of 1 min 30 s: the head says the span the axis has (dvz-A-R3-01)
            return T_("last %s") % fmt_duration(self.axis_s)
        return T_("last minute") if self.win == 1 else T_("last %d min") % self.win

    def ago(self, i):
        return _ago(self.span - 1 - i)

    def status(self):
        if self._head:
            return self._head
        if not self.warn:
            return T_("Your network looks fine")
        n = len(self.warn)
        return T_("1 thing to check") if n == 1 else T_("%d things to check") % n

    def detail(self):
        d = self._detail()
        n = getattr(self, "new_n", 0)
        if STATE.get("beginner") and n:
            d = ((d.rstrip(". ") + ". ") if d else "") + ((T_("1 device is new to you") if n == 1 else T_("%d devices are new to you") % n) + ".")      # a sentence: it ends with a full stop
        return d

    def _detail(self):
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
        """Devices online now; after Stop, the devices seen (the label says 'Devices seen')."""
        return len(self.devices) if not self.live else len([d for d in self.devices if d["state"] == "ACTIVE"])

    def things_txt(self):
        """Beginner sub-line: the same things the headline counts, named once ("2 alerts + 1 health check")."""
        if not self.alert_txt.isdigit():
            return T_("No alerts kept")
        n = self.n_alert
        extra = max(self.count - n, 0)
        a = T_("1 alert") if n == 1 else T_("%s alerts") % n
        if not extra:
            return a
        c = T_("1 health check") if extra == 1 else T_("%d health checks") % extra
        return c if n == 0 else a + " + " + c

    def act_word(self):
        w = T_("active") if self.live else T_("seen")      # "7 actifs", "7 activos": French and Spanish count the adjective too
        return w + "s" if self.active() > 1 and getattr(CORE, "CURRENT_LOCALE", "en") in ("fr", "es") else w


def tone_of(D, t):
    return {"ok": t["good"], "notice": t["info"], "warn": t["warn"], "danger": t["danger"], "unknown": t["muted"]}.get(D.level, t["good"])



class _HoverWatch(QObject):
    """Repaints the canvas on pointer moves so the chart crosshair follows the mouse (no polling)."""
    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.MouseMove, QEvent.Leave, QEvent.Enter):
            obj.update()
        return False


def _cursor(p):
    dev = p.device()
    try:
        if not hasattr(dev, "mapFromGlobal"):
            return None
        if not hasattr(dev, "_mw_hover"):
            dev._mw_hover = _HoverWatch(dev); dev.setMouseTracking(True); dev.installEventFilter(dev._mw_hover)
        if not dev.underMouse():
            return None
        pt = QPointF(dev.mapFromGlobal(QCursor.pos()))
    except Exception:  # noqa: BLE001
        return None
    inv, ok = p.worldTransform().inverted()
    return inv.map(pt) if ok else pt


def hover_plot(p, D, t, st, rect, rows, delta=False):
    """Crosshair + tooltip for one chart in every style. rows = [(label, values per bin, formatter, colour, base_y, px_per_unit)].
    Shows nothing unless the pointer is over data."""
    q = _cursor(p)
    x, y, w, h = rect
    if q is None or not (x <= q.x() <= x + w and y <= q.y() <= y + h):
        return
    k = int(round((q.x() - x) / max(w, 1) * (D.slots - 1))) - (D.slots - D.nb)
    if not 0 <= k < D.nb:
        return
    px = D.X(x, w, k); ac = t["accent"]; mono = st in ("Scope", "Root", "Phosphor", "Blueprint")
    col = ac if st in ("Scope", "Root", "Phosphor", "Fiber") else t["text"]
    p.save()
    try:
        dash = [2, 3] if st in ("Atlas", "Blueprint", "Root", "Phosphor") else [4, 3] if st == "Scope" else None
        vline(p, px, y, y + h, col, 1.5 if st == "Swiss" else 1, .7, dash)
        if st == "Scope":
            hline(p, x, x + w, q.y(), col, 1, .5, dash)
        for _lab, vals, _fm, c, base, ppb in rows:
            if k < len(vals):
                dot(p, px, max(y, min(y + h, base - vals[k] * ppb)), 4, c, ring=t["surf"])
        age = (D.nb - 1 - k) * B
        lines = [_end_word(T_("now")) if age == 0 else _ago(age)]
        for lab, vals, fm, _c, _b, _p in rows:
            if k < len(vals):
                lines.append("%s  %s" % (T_(lab), fm(vals[k])))
        if delta and rows and k < len(rows[0][1]):
            dv = rows[0][1][k] - rows[0][1][-1]
            lines.append("\u0394 %s%s  \u0394t -%s" % ("+" if dv >= 0 else "-", rows[0][2](abs(dv)), fmt_duration(age)))
        f = font(st, FLOOR, role="mono" if mono else None); fh = QFontMetricsF(f).height()
        bw_ = max(tw_(s_, f, True) for s_ in lines) + 20; bh_ = fh * len(lines) + 14
        bx = px + 14 if px + 14 + bw_ <= x + w + 8 else px - 14 - bw_
        by = max(y + 4, min(q.y() - bh_ / 2, y + h - bh_ - 4))
        inv = st == "Swiss"
        rad = 8 if st in ("Sleek", "Fiber") else 0
        if st == "Sleek":
            paint_elevation(p, QRectF(bx, by, bw_, bh_), st, t, 2, rad)
        box(p, (bx, by, bw_, bh_), t["text"] if inv else t["raised"], ac if st in ("Scope", "Fiber", "Phosphor", "Root") else t["edge"], 1, radius=rad)
        for i, s_ in enumerate(lines):
            text(p, bx + 10, by + 7 + i * fh, s_, f, t["bg"] if inv else (t["muted"] if i == 0 else t["text"]), raw=True)
    finally:
        p.restore()


def _lower(h):
    """Height of the upload strip under the download plot's zero line."""
    return max(40, min(h * .3, 64))


# ---- the chart: download above zero, upload below, one scale, an honest time axis
def legend(p, x, y, items, f, t, style):
    """Swatches at the plot's top-left: 18 px sample + label in the TEXT ink (never the series colour)."""
    cx = x
    if STATE.get("idle"):      # the figures are not "now": say so in front of them, in grey
        cx += text(p, cx, y, L_(T_("Last reading")), f, t["muted"], raw=True) + 14
    for lab, col, dashed, val in items:
        if dashed:
            p.setPen(pen(col, 2, DASH)); p.drawLine(QPointF(cx, y + 7), QPointF(cx + 18, y + 7))
        else:
            hline(p, cx, cx + 18, y + 7, col, 3)
        s = T_(lab) + ("  " + val if val else "")
        cx += 24 + text(p, cx + 24, y, s, f, t["muted"] if STATE.get("idle") else t["text"], raw=True) + 20
    return cx


def axis_gutter(D, st, least=56):
    """The room left of a plot for its scale: the longest label whole ("200 kB/s"), never past the page's edge."""
    f = font(st, T12); up_top = nice(max(D.up_max + [1]) * 1.1)
    return max(least, int(max(tw_(fmt_axis(v), f, True) for v in (D.top, D.top * .5, up_top))) + 10)


def peak_at(D, x, y, w, mid, f):
    """Where the chart's peak label goes: (dot x, dot y, label centre x, label top, label width, words). It sits on its dot, never
    reaching higher than 9 px over the plot, where a section's head rule runs (imp-A-R5-02)."""
    k = max(range(D.nb), key=lambda i: D.dn_mean[i])
    bx, by = D.X(x, w, k), mid - min(D.dn_mean[k], D.top) * (mid - y) / D.top
    lab = peak_words(D.dn_mean[k]); lw = tw_(lab, f, True)
    lx = min(max(bx, x + lw / 2), x + w - lw / 2)
    ly = by - 24 if by - 24 >= y - 9 else max(by - 19, y - 9)      # never under the dot: there it erased the drop it names (hal-A-R4-04)
    return bx, by, lx, ly, lw, lab


def mirror(p, r, D, t, dark, st, line=2.0, step=False, linear=False, fill=.22, band=False, grid=True, labels=True,
           ink=None, up_col=None, dn_col=None, f=None, legend_on=True, under=False, ticks=3, area_hatch=False, up_label=True, smooth=False, up_strip=False, legend_vals=True):
    """Download above zero, upload below, same scale, on the honest axis (fills in from the right).
    The plot rect is (x, y, w, h); legend, ticks and the peak label live in the 28 px above and the 22 px below."""
    x, y, w, h = r
    ink = ink or t["muted"]; dn_col = dn_col or t["s1"]; up_col = up_col or t["s2"]
    f = f or font(st, T12)
    top = D.top
    lower = _lower(h)
    mid = y + h - lower
    ppb = (mid - y) / top
    up_top = nice(max(D.up_max + [1]) * 1.1)     # upload has its own scale: on the download axis it is a hairline
    upp = (lower - 8) / up_top
    sw = D.sw(w)
    dn = [(D.X(x, w, i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_mean)]
    if up_strip:      # upload is a second scale: its own strip under the zero line, growing UP from its own baseline (never read as a negative)
        ub = mid + lower - 4
        up = [(D.X(x, w, i), ub - min(v, up_top) * (lower - 22) / up_top) for i, v in enumerate(D.up_mean)]
    else:
        up = [(D.X(x, w, i), mid + 4 + min(v, up_top) * upp) for i, v in enumerate(D.up_mean)]
    x_data = D.X(x, w, 0) - (sw if step or (D.step and not smooth) else 0)      # a step is drawn from one bin before its point (trace)
    if x_data - x >= max(40, sw * .75) and labels:  # the unfilled left: say so instead of leaving it looking empty
        p.fillRect(QRectF(x, y, x_data - x, h), C(t["text"], .06))
        if h >= 44 and x_data - x >= tw_("no data before this", font(st, FLOOR)) + 14:      # and never wider than the blank it names
            fn_ = font(st, FLOOR); nw_ = tw_("no data before this", fn_) + 4; nh_ = QFontMetricsF(fn_).height()
            pk_ = None      # where the peak label will sit: the note keeps clear of it
            if D.max > D.top * 0.0 and labels:
                _bx, _by, lx0_, ly0_, lw0_, _l = peak_at(D, x, y, w, mid, f)
                pk_ = QRectF(lx0_ - lw0_ / 2 - 6, ly0_ - 4, lw0_ + 12, QFontMetricsF(f).height() + 8)
            for ny_ in (y + 4, mid - nh_ - 6, y + h / 2):
                if pk_ is None or not pk_.intersects(QRectF(x + 6, ny_, nw_, nh_)):
                    text(p, x + 6, ny_, "no data before this", fn_, t["muted"]); break
    if grid:
        for k in (ticks == 3 and (.5, 1) or (1,)):
            hline(p, x, x + w, mid - (mid - y) * k, t["text"], 1, .08)
            if labels and (k == 1 or (mid - y) * k >= 22):      # the half-way number only when a line of text fits between it and its neighbours
                text(p, x - 8, mid - (mid - y) * k - 8, fmt_axis(top * k), f, ink, "r", raw=True)
    path = trace(dn, D, sw, linear, step, smooth)
    if band and not D.step:
        hi = [(D.X(x, w, i), mid - min(v, top) * ppb) for i, v in enumerate(D.dn_max)]
        bp = trace(hi, D, sw, linear, step, smooth); bp.connectPath(path.toReversed()); bp.closeSubpath()
        p.fillPath(bp, C(dn_col, .10 if dark else .08))
    if fill:
        g = QLinearGradient(0, y, 0, mid); g.setColorAt(0, C(dn_col, fill)); g.setColorAt(1, C(dn_col, 0))
        p.fillPath(close_to(path, mid), QBrush(g))
    if under:  # the one legitimate bloom: a wide, faint under-stroke
        p.strokePath(path, pen(dn_col, line * 3, a=.14))
    el_, now_ = _clock()
    if st == "Blueprint" and el_ < .4 and not reduced_motion():   # line-draw: the trace is inked in over 400 ms
        ln = max(path.length(), 1.0); pn = pen(dn_col, line); u = ln / line
        pn.setDashPattern([u, u]); pn.setDashOffset(u * (1 - el_ / .4)); p.strokePath(path, pn); _live(p, 33)
    else:
        p.strokePath(path, pen(dn_col, line))
    p.strokePath(trace(up, D, sw, linear, step, smooth), pen(up_col, max(1.5, line * .75), DASH))
    hline(p, x, x + w, mid, t["text"], 1, .35)
    if up_strip:
        hline(p, x, x + w, mid + lower - 4, t["text"], 1, .35)
    if labels:      # (up_strip: the zero sits a little high, so it and the strip's top figure read as two scales: dvz-A-R6-01)
        text(p, x - 8, mid - (11 if up_strip else 6) if mid - y >= 24 else mid + 3, "0", f, ink, "r", raw=True)      # a very short plot: the zero goes under its line, clear of the top number
    ul_pos = None
    if up_strip:      # a second small chart: its own name and its own top value, so 500 B/s cannot pass for 40 kB/s
        st_y = mid + lower - 4 - (lower - 22)
        hline(p, x, x + w, st_y, t["text"], 1, .12, [2, 3])
        text(p, x + 4, mid + 2, up_title(), font(st, FLOOR), t["muted"], raw=True)
        if labels:
            text(p, x - 8, st_y - 7, fmt_axis(up_top), f, ink, "r", raw=True)
            text(p, x - 8, mid + lower - 4 - 8, "0", f, ink, "r", raw=True)      # every scale says where its own zero is
    elif up_label:    # the upload strip says its own scale (a different one from the download plot)
        fs_ = font(st, FLOOR); ul = up_cap(up_top); ulw = tw_(ul, fs_, True)
        gap_r = max(44, tw_(T_("now"), f) + 14)      # clear of the "now" label, whatever the language (fr: "maintenant")
        if labels and ulw + gap_r - 4 < w / 2 - 70:     # on the time axis, right of the middle tick: never over the trace
            ul_pos = (ul, fs_, x + w - gap_r - ulw)
        else:
            cy_ = mid + 5
            if D.max > D.top * 0.0 and labels:      # the peak label may sit here (a low peak labels below its dot): then the note drops to the foot of the strip
                _bx, _by, lx_, ly_, lw2_, _l = peak_at(D, x, y, w, mid, f)
                pr_ = QRectF(lx_ - lw2_ / 2 - 3, ly_ - 1, lw2_ + 6, QFontMetricsF(f).height() + 2)
                if pr_.intersects(QRectF(x + 4, cy_, ulw + 10, QFontMetricsF(fs_).height() + 2)):
                    cy_ = max(cy_, mid + lower - QFontMetricsF(fs_).height() - 4)
            p.fillRect(QRectF(x + 4, cy_, ulw + 10, QFontMetricsF(fs_).height() + 2), C(t["surf"], .8))
            text(p, x + 9, cy_ + 1, ul, fs_, t["muted"], raw=True)
    if not D.live:      # the last reading: no breathing head, no live end dots; a caption says what this is
        cap = D.stale or T_("Last reading")
        text(p, x + w - 6, y + 4, cap, font(st, FLOOR), t["muted"], "r", raw=True)
    elif st == "Sleek":   # the live head: a 10 px dot in a 14 px halo that breathes (1.2 s); a still ring when motion is reduced
        br = 0.5 if reduced_motion() else .5 + .5 * math.sin(now_ * 2 * math.pi / 1.2)
        dot(p, dn[-1][0], dn[-1][1], 6 + 2 * br, dn_col, a=.25); dot(p, dn[-1][0], dn[-1][1], 5, dn_col, ring=t["surf"]); _live(p, 50)
        dot(p, up[-1][0], up[-1][1], 4, up_col, ring=t["surf"])
    else:
        for (ex, ey), col in ((dn[-1], dn_col), (up[-1], up_col)):
            dot(p, ex, ey, 4, col, ring=t["surf"])
    if labels:
        base = y + h + 8
        text(p, x, base, _ago(D.axis_s), f, ink, raw=True)
        text(p, x + w / 2, base, _ago(D.axis_s / 2), f, ink, "c", raw=True)
        text(p, x + w, base, "now", f, ink, "r")
        if ul_pos: text(p, ul_pos[2], base, ul_pos[0], ul_pos[1], t["muted"], raw=True)
    if legend_on and labels:
        legend(p, x, y - 32, (("Download", dn_col, False, fmt_rate(D.now_down) if legend_vals else ""), ("Upload", up_col, True, fmt_rate(D.now_up) if legend_vals else "")), f, t, st)
    if D.max > D.top * 0.0 and labels:  # peak: a dot ON the plotted line at its highest point, 1 px leader up to its label
        bx, by, lx, ly, lw_, lab = peak_at(D, x, y, w, mid, f)
        p.fillRect(QRectF(lx - lw_ / 2 - 3, ly - 1, lw_ + 6, QFontMetricsF(f).height() + 2), C(t["surf"], .85))
        text(p, lx, ly, lab, f, t["text"], "c", raw=True)
        vline(p, bx, ly + QFontMetricsF(f).height() + 1 if ly < by else by + 5, by - 5 if ly < by else ly - 1, t["text"], 1, .6)
        dot(p, bx, by, 4, dn_col, ring=t["surf"])
    hover_plot(p, D, t, st, (x, y, w, h), [("Download", D.dn_mean, fmt_rate, dn_col, mid, ppb), ("Upload", D.up_mean, fmt_rate, up_col, mid + 4, -upp)])
    return mid


def ranked(p, x, y, w, rows, t, st, col, gap=40, bar=6, f=None, fv=None, ticks=False, raw_names=True, unit=fmt_size,
           top=None, cols=None):
    """top: the value a full bar stands for, when these rows are only one column of a longer list (every column shares it).
    cols: one colour per row (the key to a chart beside it)."""
    vmax = top or max([v for _n, v in rows] + [1])
    f = f or font(st, T14); fv = fv or num_font(st, T14)
    for i, (name, v) in enumerate(rows):
        yy = y + i * gap
        vw = QFontMetricsF(fv).horizontalAdvance(unit(v)) + 16
        text(p, x, yy, fit(name, f, w - vw), f, t["text"], raw=raw_names)
        text(p, x + w, yy, unit(v), fv, t["muted"], "r", raw=True)
        box(p, (x, yy + 22, w, bar), t["border"], radius=bar / 2)
        box(p, (x, yy + 22, max(bar, w * v / vmax), bar), cols[i] if cols else col, radius=bar / 2)
    if ticks:
        for k, lab in ((0, "0"), (.5, "50%"), (1, "100%")):
            text(p, x + w * k, y + len(rows) * gap - 4, lab, font(st, FLOOR), t["muted"], "l" if k == 0 else "c" if k < 1 else "r", raw=True)


def status_mark(p, cx, cy, s, st, level, t, tone=None):
    """The page's status mark: one shape per style (never the shared dot), colour repeats the words."""
    col = tone or {"ok": t["good"], "notice": t["info"], "warn": t["warn"], "danger": t["danger"], "unknown": t["muted"]}.get(level, t["good"])
    p.save(); p.setPen(Qt.NoPen); p.setBrush(C(col)); r = s / 2
    if st == "Signal":
        p.drawRect(QRectF(cx - r, cy - r, s, s))
    elif st == "Atlas":      # a survey diamond (four ticks around it read as a sparkle)
        pp = QPainterPath(); pp.moveTo(cx, cy - r); pp.lineTo(cx + r * .7, cy); pp.lineTo(cx, cy + r); pp.lineTo(cx - r * .7, cy); pp.closeSubpath(); p.drawPath(pp)
    elif st == "Blueprint":  # revision triangle
        pp = QPainterPath(); pp.moveTo(cx, cy - r); pp.lineTo(cx + r, cy + r * .8); pp.lineTo(cx - r, cy + r * .8); pp.closeSubpath()
        p.setBrush(Qt.NoBrush); p.setPen(pen(col, 1.5)); p.drawPath(pp)
    elif st == "Scope" and level in ("warn", "danger"):      # a warning triangle (the old trace cursor read as a letter T)
        pp = QPainterPath(); pp.moveTo(cx, cy - r); pp.lineTo(cx + r, cy + r * .8); pp.lineTo(cx - r, cy + r * .8); pp.closeSubpath(); p.drawPath(pp)
        p.setPen(pen(t["bg"], 1.6)); p.drawLine(QPointF(cx, cy - r * .35), QPointF(cx, cy + r * .2)); p.drawPoint(QPointF(cx, cy + r * .52))
    elif st == "Studio":     # lit LED in a bezel
        p.setBrush(C(t["rail"])); p.drawEllipse(QPointF(cx, cy), r + 2, r + 2); p.setBrush(C(col)); p.drawEllipse(QPointF(cx, cy), r - 1, r - 1)
    elif st == "Fiber":      # glowing LED
        p.setBrush(C(col, .25)); p.drawEllipse(QPointF(cx, cy), r + 4, r + 4); p.setBrush(C(col)); p.drawEllipse(QPointF(cx, cy), r - 1, r - 1)
    elif st == "Swiss":
        p.drawRect(QRectF(cx - r, cy - r, s, s * .5)); 
    else:
        p.drawEllipse(QPointF(cx, cy), r - 1, r - 1)
    p.restore()


def head_block(p, x, y, w, D, t, st, size=24, detail_lines=2, tone=None, mono=False, mark=True):
    """The page's one headline: status sentence + reasons wrapped to 2 lines. Returns the bottom y."""
    f = head_font(st, size, True) if not mono else font(st, size, True, role="mono")
    f2 = font(st, 14 if size >= 24 else T14, role="mono" if mono else None)
    fm = QFontMetricsF(f); x0 = x
    if mark:
        status_mark(p, x + 8, y + fm.ascent() * .62, 14, st, D.level, t, tone); x += 28
    text(p, x, y, fit(D.status(), f, w - (x - x0)), f, t["text"], raw=True)
    yy = y + fm.height() + 4
    for ln in wrap(D.detail(), f2, w - (x - x0), detail_lines):
        text(p, x, yy, ln, f2, t["text"], raw=True); yy += QFontMetricsF(f2).height() + 2
    return yy


def stat(p, x, y, label, value, unit, st, t, vpx=24, w=None, num_col=None, sub=None):
    """One stat-tile grammar: label 12, value 32-40, unit 16 on the figure's baseline."""
    fl = font(st, T12); fv = num_font(st, vpx, True); fu = font(st, 14)
    text(p, x, y, label, fl, t["muted"])
    asc_v = QFontMetricsF(fv).ascent()
    y1 = y + 18
    wv = text(p, x, y1, value, fv, num_col or t["text"], raw=True)
    if unit:
        text(p, x + wv + 4, y1 + asc_v - QFontMetricsF(fu).ascent(), unit, fu, t["muted"], raw=True)
    if sub:
        text(p, x, y1 + QFontMetricsF(fv).height() + 2, sub, font(st, T12), t["muted"], raw=True)
    return y1 + QFontMetricsF(fv).height()


def rate_stat(p, x, y, label, b, st, t, vpx=24, sub=None, num_col=None):
    v, u = split_rate(b)
    return stat(p, x, y, label, v, u, st, t, vpx, num_col=num_col, sub=sub)


# ---- shared painted primitives (interface 1A)
def card_metrics(style):
    return dict(Legacy=dict(pad=14, radius=0, head_h=30), Sleek=dict(pad=24, radius=14, head_h=44), Signal=dict(pad=16, radius=0, head_h=36), Atlas=dict(pad=22, radius=0, head_h=44),
                Scope=dict(pad=18, radius=3, head_h=34), Fiber=dict(pad=20, radius=10, head_h=40), Blueprint=dict(pad=16, radius=0, head_h=34),
                Studio=dict(pad=18, radius=6, head_h=38), Swiss=dict(pad=0, radius=0, head_h=40), Root=dict(pad=12, radius=0, head_h=22),
                Phosphor=dict(pad=12, radius=0, head_h=24)).get(style or "Legacy", dict(pad=20, radius=8, head_h=40))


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
        pass      # a neutral hairline is the whole card: cyan means selected or focused (paint_card)
    elif style in ("Scope", "Phosphor"):
        g = QRadialGradient(r.center(), max(r.width(), r.height()) * .7)
        g.setColorAt(0, C("#000000", 0)); g.setColorAt(1, C("#000000", .35 if dark else .12))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawRect(r)
    p.restore()


def paint_card(p, rect, style, t, title=None, tone=None, selected=False, dark=False):
    """Per-style page frame. Returns the content QRectF (inside the padding, under the title)."""
    r = _r(rect); m = card_metrics(style); dark = dark or STATE.get("dark", False)
    rec(r)
    ink = t["text"]; ac = tone or t["accent"]
    fh = head_font(style, T14 if style not in ("Atlas",) else T18, True) if style not in ("Root", "Phosphor", "Scope") else font(style, T12, True, role="mono")
    hh = m["head_h"] if title else 0
    if title and style not in ("Root", "Phosphor", "Swiss") and not title.startswith(" "):      # a long translated title must fit the frame: smaller type first, then an ellipsis
        room = r.width() - 2 * m["pad"] - 6
        fh = QFont(fh)
        while fh.pixelSize() > 13 and tw_(title, fh) > room:
            fh.setPixelSize(fh.pixelSize() - 1)
        if tw_(title, fh) > room:
            title = QFontMetricsF(fh).elidedText(title, Qt.ElideRight, int(room))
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
        if title: text(p, r.x() + m["pad"], r.y() + 12, title, fh, ac)
    elif style == "Fiber":
        box(p, r, t["surf"], t["border"], 1, radius=m["radius"]); paint_elevation(p, r, style, t, 1, m["radius"], dark)
        if title: text(p, r.x() + m["pad"], r.y() + 12, title, fh, ink)     # no corner dot: it meant nothing
    elif style == "Blueprint":
        box(p, r, None, ink, 1)
        if title:
            hline(p, r.x(), r.right(), r.y() + hh, ink, 1); text(p, r.x() + m["pad"], r.y() + 9, title, fh, ink)
    elif style == "Studio":
        box(p, r, t["surf"], t["border"], 1.5, radius=m["radius"]); paint_elevation(p, r, style, t, 1, m["radius"], dark)
        for cx, cy in ((r.x() + 8, r.y() + 8), (r.right() - 8, r.y() + 8), (r.x() + 8, r.bottom() - 8), (r.right() - 8, r.bottom() - 8)):
            dot(p, cx, cy, 2.5, t["rail"]); hline(p, cx - 2, cx + 2, cy, t["border"], 1)
        if title: text(p, r.x() + m["pad"] + 6, r.y() + 12, title, fh, t["muted"])
    elif style == "Swiss":
        hline(p, r.x(), r.right(), r.y() + 1, ink, 2)
        if title: text(p, r.x(), r.y() + 10, title, head_font(style, 24, True), ink)
        hh = m["head_h"] + 8 if title else 0
    elif style == "Root":
        f = font(style, T12, role="mono"); ch = QFontMetricsF(f).horizontalAdvance("M")
        box(p, r, None, t["border"], 1)
        if title:
            s = " %s " % title; w = tw_(s, f)
            box(p, (r.x() + ch, r.y() - 8, w, 16), t["bg"]); text(p, r.x() + ch, r.y() - 8, s, font(style, T12, True, role="mono"), t["muted"] if ac == t["accent"] else ac)     # a caption is grey: red is for danger
    elif style == "Phosphor":
        lf = font(style, T12, role="mono")
        pre = "" if STATE.get("beginner") else "> "      # Beginner: a plain title, not a prompt
        p.save()
        if title:      # the legend sits in a gap of the frame, never on its line
            outer = QPainterPath(); outer.addRect(QRectF(r.x() - 2, r.y() - 12, r.width() + 4, r.height() + 14))
            hole = QPainterPath(); hole.addRect(QRectF(r.x() + 5, r.y() - 12, tw_(pre + title, lf) + 10, 24))
            p.setClipPath(outer.subtracted(hole), Qt.IntersectClip)
        box(p, r, None, t["muted"], 1)
        p.setPen(pen(t["muted"], 1, [3, 3])); p.drawRect(r.adjusted(0.5, 0.5, -0.5, -0.5))
        p.restore()
        if title: text(p, r.x() + 10, r.y() - 8, pre + title, lf, ac)
    else:
        box(p, r, t["surf"], t["border"], 1, radius=m["radius"])
        if title: text(p, r.x() + m["pad"], r.y() + 12, title, fh, ink)
    p.restore()
    pad = m["pad"]
    return QRectF(r.x() + pad, r.y() + hh + (6 if title and style in ("Root", "Phosphor") else 0), r.width() - 2 * pad, r.height() - hh - pad - (6 if style in ("Root", "Phosphor") else 0))


_SEV = {"DANGER": "danger", "CRITICAL": "danger", "HIGH": "danger", "WARNING": "warning", "MEDIUM": "warning", "ATTENTION": "warning", "DEGRADED": "warning",
        "INFO": "info", "LOW": "info", "OK": "ok", "GOOD": "ok", "NOTICE": "info", "NOT CHECKED": "unknown", "UNKNOWN": "unknown", "PARTLY": "unknown"}
_SEVW = {"danger": "Check this", "warning": "Worth a look", "info": "Good to know", "ok": "Fine", "unknown": "Not checked"}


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


# the height of each style's idle/empty picture: EmptyState reserves exactly this, so the picture never sits under its words
_COUNTED_EMPTY = ("No devices yet", "No websites yet", "No connections yet", "No Internet hosts yet")


EMPTY_ART_H = {"Root": 30, "Phosphor": 64, "Scope": 66, "Swiss": 132, "Blueprint": 104, "": 0}


def empty_art_height(style):
    return EMPTY_ART_H.get(style, 64)


def _empty_art(p, cx, top, style, t, counts=True):
    """The picture alone, drawn inside top .. top + empty_art_height(style): each look's own dashboard with nothing in it, so it
    says something and cannot be taken for a missing font, a stray rule or a failed load. Legacy has none."""
    if not style:
        return
    if style == "Root":      # a prompt and its block cursor
        f = font(style, T18, True, role="mono")
        x = cx - (tw_("> ", f, True) + 11) / 2
        text(p, x, top + 3, "> ", f, t["muted"], raw=True)      # Root's red is a problem or the main action: a prompt is neither
        p.fillRect(QRectF(x + tw_("> ", f, True), top + 5, 11, 20), C(t["muted"]))
    elif style == "Phosphor":      # an unlit radar, as on its Map: two rings, the cross, one dim centre mark. Never a row of cells
        cy = top + 32      # (that is the loader's bar, and an idle page looked stuck loading)
        p.setBrush(Qt.NoBrush); p.setPen(pen(t["accent"], 1.2, a=.45))
        for r_ in (30, 16):
            p.drawEllipse(QPointF(cx, cy), r_, r_)
        hline(p, cx - 40, cx + 40, cy, t["accent"], 1, .3); vline(p, cx, cy - 32, cy + 32, t["accent"], 1, .3)
        dot(p, cx, cy, 3.5, t["accent"], a=.6)
    elif style == "Scope":      # a flat trace: nothing has arrived yet
        box(p, (cx - 160, top + 1, 320, 64), None, t["border"], 1)
        for k in range(1, 8):
            vline(p, cx - 160 + k * 40, top + 1, top + 65, t["muted"], 1, .25, [1, 4])
        hline(p, cx - 160, cx + 160, top + 33, t["accent"], 2)
    elif style == "Swiss":      # one large light nought over one black rule
        f = font(style, 112, role="display"); f.setWeight(QFont.Light)
        text(p, cx, top + 62 - QFontMetricsF(f).capHeight() / 2 - (QFontMetricsF(f).ascent() - QFontMetricsF(f).capHeight()),
             "0" if counts else "\u2013", f, t["text"], "c", raw=True)      # hal-A-R6-02: a nought only where the head counts something
        hline(p, cx - 160, cx + 160, top + 126, t["text"], 3)
    elif style == "Atlas":      # a blank map plate: double frame, faint graticule, the router's mark
        w_, h_ = 208, 62
        x0, y0 = cx - w_ / 2, top + 1
        box(p, (x0, y0, w_, h_), t["surf"], t["text"], 1.2)
        box(p, (x0 + 4, y0 + 4, w_ - 8, h_ - 8), None, t["muted"], 1)
        for k in range(1, 6):
            vline(p, x0 + 4 + k * 33.3, y0 + 4, y0 + h_ - 4, t["muted"], 1, .3)
        for k in (1, 2):
            hline(p, x0 + 4, x0 + w_ - 4, y0 + 4 + k * 18, t["muted"], 1, .3)
        p.setBrush(C(t["surf"])); p.setPen(pen(t["text"], 1.5)); p.drawEllipse(QPointF(cx, y0 + h_ / 2), 8, 8)
        dot(p, cx, y0 + h_ / 2, 3, t["text"])
    elif style == "Blueprint":      # the router box, drawn and dimensioned
        x0, y0, w_, h_ = cx - 80, top + 34, 160, 42
        box(p, (x0, y0, w_, h_), None, t["text"], 1.5)
        for x in (x0 + 16, x0 + w_ - 16):      # two aerials
            vline(p, x, top + 6, y0, t["text"], 1.5)
        for k in range(4):      # its ports
            box(p, (x0 + 40 + k * 22, y0 + 20, 14, 11), None, t["text"], 1)
        yd, xd = y0 + h_ + 18, x0 + w_ + 22      # the dimension lines: width below, height at the side
        for x in (x0, x0 + w_):
            vline(p, x, y0 + h_ + 4, yd + 5, t["muted"], 1)
        hline(p, x0, x0 + w_, yd, t["muted"], 1)
        for y in (y0, y0 + h_):
            hline(p, x0 + w_ + 4, xd + 5, y, t["muted"], 1)
        vline(p, xd, y0, y0 + h_, t["muted"], 1)
        for x, y in ((x0, yd), (x0 + w_, yd), (xd, y0), (xd, y0 + h_)):
            p.setPen(pen(t["muted"], 1.5)); p.drawLine(QPointF(x - 3, y + 3), QPointF(x + 3, y - 3))
    elif style == "Sleek":          # the Dashboard's dial at rest: scale ticks, the needle at zero
        cy, rad = top + 34, 31
        p.setBrush(Qt.NoBrush); p.setPen(pen(t["border"], 6))
        p.drawArc(QRectF(cx - rad, cy - rad, rad * 2, rad * 2), 225 * 16, -270 * 16)
        for k in range(11):
            a_ = math.radians(225 - 27 * k)
            r0 = rad - (11 if k % 5 == 0 else 8)
            p.setPen(pen(t["muted"], 1.5 if k % 5 == 0 else 1))
            p.drawLine(QPointF(cx + math.cos(a_) * r0, cy - math.sin(a_) * r0),
                       QPointF(cx + math.cos(a_) * (rad - 5), cy - math.sin(a_) * (rad - 5)))
        a_ = math.radians(225)
        p.setPen(pen(t["text"], 2.5)); p.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(a_) * (rad - 4), cy - math.sin(a_) * (rad - 4)))
        dot(p, cx, cy, 4, t["text"])
    elif style in ("Signal", "Signal / Voltage"):   # one departure-board row that spells the word, on solid flaps
        word = T_("WAITING").upper()[:12]
        lead = (12 - len(word)) // 2
        f = font(style, 26, True, role="mono")
        for k in range(12):
            x = cx - 198 + k * 33
            box(p, (x, top + 10, 30, 44), t["border"], radius=2)
            hline(p, x, x + 30, top + 32, t["bg"], 1)
            if lead <= k < lead + len(word) and word[k - lead] != " ":
                text(p, x + 15, top + 32 - QFontMetricsF(f).height() / 2, word[k - lead], f, t["text"], "c", raw=True)
    elif style == "Fiber":          # the hub, its fibres unlit
        hub = QPointF(cx, top + 32)
        for dx, dy in ((-170, -24), (-170, 24), (170, -24), (170, 24)):
            path = QPainterPath(hub); path.cubicTo(cx + dx * .4, top + 32, cx + dx * .6, top + 32 + dy, cx + dx, top + 32 + dy)
            p.setBrush(Qt.NoBrush); p.setPen(pen(t["muted"], 1.5, [2, 4])); p.drawPath(path)
            p.setPen(pen(t["muted"], 1.5)); p.drawEllipse(QPointF(cx + dx, top + 32 + dy), 4, 4)
        p.setBrush(C(t["surf"])); p.setPen(pen(t["muted"], 2)); p.drawEllipse(hub, 11, 11)
    elif style == "Studio":         # a level meter at rest: every segment unlit, one dim power lamp
        box(p, (cx - 176, top, 352, 63), t["surf"], t["border"], 1, radius=4)
        for row in range(2):      # no "L"/"R": nothing in a network is left or right (hal-B-R3-03)
            y = top + 10 + row * 18
            for k in range(28):      # filled, never outlines: hollow 9 x 18 boxes read as a font that failed
                box(p, (cx - 167 + k * 12, y, 9, 12), t["border"], radius=1)
        for k in range(8):
            x = cx - 167 + k * 48
            vline(p, x, top + 50, top + (58 if k % 7 == 0 else 55), t["muted"], 1)
        dot(p, cx, top + 54, 3.5, t["good"], a=.6)


def paint_empty(p, rect, style, t, kind, title, body, words=True):
    """The painted idle/empty state. words=False: only the picture, inside the top of rect (the shell's EmptyState has real
    labels and buttons for the rest). words=True (the Dashboard canvas): picture, headline and body; returns the y after them."""
    r = _r(rect); cx = r.center().x()
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    counts = title in [T_(x) for x in _COUNTED_EMPTY]
    if not words:
        _empty_art(p, cx, r.y(), style, t, counts)
        p.restore()
        return r.y() + empty_art_height(style)
    y0 = r.y() + max(24, r.height() * .22)
    _empty_art(p, cx, y0, style, t, counts)
    y = y0 + empty_art_height(style) + 24
    role = "sans" if style == "Scope" else None      # fed-B-R6-02: Scope's other empty pages are in sans, so is this one
    ft = font(style, T18, True, role=role) if style == "Scope" else head_font(style, T24 if style not in ("Root", "Phosphor") else T18, True)
    fb = font(style, T14, role=role)
    text(p, cx, y, title, ft, t["text"], "c"); y += 40
    for ln in wrap(T_(body), fb, min(r.width() - 48, max(520, tw_("n" * 72, fb, True))), 3):      # fed-C-R6-04: no word left alone
        text(p, cx, y, ln, fb, t["muted"], "c", raw=True); y += 22
    p.restore()
    return y + 12


# ---- shared pieces of the compositions
def _gm(w):
    return 16 if w < 1100 else 32


_PLAIN_KINDS = {"NAS": "file storage", "Smart-home/IoT": "smart gadget"}      # a Beginner is not told "NAS" or "IoT" (usr-beg-06)


def _kind_word(d):
    k = d.get("cls")
    if k in (None, "", "Unknown"):
        return T_("Device")
    if STATE.get("beginner") and k in _PLAIN_KINDS:
        k = T_(_PLAIN_KINDS[k])
        return k[:1].upper() + k[1:]
    return T_(k)


def _sub_word(d):
    """The kind under a device's name; nothing when it only says the name again ("This computer")."""
    k = _kind_word(d)
    return "" if k.lower() == str(d.get("name", "")).lower() else k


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
        sub = "  ·  ".join(filter(None, (_sub_word(d), "" if d["state"] == "ACTIVE" else T_("idle")))) if rh >= 40 else ""
        ty = yy + (10 if rh >= 40 and not sub else 2)      # no second line: the name and its figure sit in the middle (imp-A-R4-04)
        text(p, ix, ty, fit(d["name"], f, w - (ix - x) - vw - cw - 8), f, t["text"], raw=True)
        if chip:
            nx = ix + min(tw_(d["name"], f, True), w - (ix - x) - vw - cw - 8) + 8
            box(p, (nx, ty + 1, cw, 16), t["warn_bg"], t["warn_dot"], 1, radius=2 if st not in ("Sleek", "Fiber") else 8)
            text(p, nx + 7, ty + 2, "New", f2, t["text"])
        if sub:
            text(p, ix, yy + 21, fit(sub, f2, w - (ix - x) - vw), f2, t["muted"], raw=True)
        text(p, x + w, ty, fmt_size(tot), fv, t["text"], "r", raw=True)
        if bar and rh >= 46:
            by = yy + rh - 10
            hline(p, ix, x + w, by, t["border"], 2); hline(p, ix, ix + (x + w - ix) * tot / vmax, by, col, 2)
    return y + len(devs) * rh


def more_line(p, x, y, shown, D, st, t, align="l", rule=0):
    """rule: the list's width; the line then sits right-aligned under a hairline, so it does not read as one more row."""
    n = len(D.devices) - shown
    if n > 0:
        s = T_("%d more on the Devices page") % n
        if rule:
            hline(p, x, x + rule, y - 1, t["border"], 1)
            x, align = x + rule, "r"
        text(p, x, y, s, font(st, T12), t["muted"], align, raw=True)


def _fade_foot(p, w, h, t, vh=None):
    """Footer breathing room is in the page height (56 px); this is the soft edge when the page scrolls."""
    return


# ---------------------------------------------------------------- Sleek: soft cards, one big chart, a quiet right column
SLEEK_CH, SLEEK_R2 = 320, 190       # least heights of the chart row and the protocols row: the whole page fits a 1440 x 900 window


def sleek(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; g = 16
    y = head_block(p, m, m, w - 2 * m, D, t, st, 34 if not narrow else 26, 2, tone=tone_of(D, t)) + 16
    # hero card + the "Right now" column
    cwid = w - 2 * m
    if narrow:
        ch, dh = _narrow_fill(y, 232, 8 + 44 + 3 * 40, 124, 120, shrink=80)       # the chart and the device card share what is left above the fold
        hero = (m, y, cwid, ch); side = None; dev = (m, y + ch + g, cwid, dh)
    else:
        r2 = SLEEK_R2
        ch = max(SLEEK_CH, h - y - 14 - g - r2)
        cw = int((cwid - g) * .64); sw = cwid - g - cw
        sh_ = 164 if ch - 164 - g >= 150 else (ch - g) // 2       # "Right now" is as tall as its three figures: the rest of the column lists devices
        hero = (m, y, cw, ch); side = (m + cw + g, y, sw, sh_); dev = (m + cw + g, y + sh_ + g, sw, ch - sh_ - g)
    squat = narrow and hero[3] < 200      # a very low window: the legend alone heads the chart, so that devices are on the first screen
    paint_card(p, hero, st, t, "Speed right now" if narrow and not squat else None, dark=dark)
    pad = 24
    py0 = (48 if squat else 80) if narrow else 112      # under 1100 px the figure is the legend's: the plot gets its room (a 45 px plot read as a flat line)
    if not narrow:
        v, u = split_rate(D.now_down)
        stat(p, hero[0] + pad, hero[1] + 18, "Speed right now", v, u, st, t, 24)
    ag_ = axis_gutter(D, st)
    if squat:      # uxp-A-R6-02: every chart is titled: here the title and the legend share one line
        tx_ = hero[0] + pad + text(p, hero[0] + pad, hero[1] + py0 - 32, "Speed right now", font(st, T14, True), t["text"]) + 24
        legend(p, tx_, hero[1] + py0 - 32, (("Download", t["s1"], False, fmt_rate(D.now_down)), ("Upload", t["s2"], True, fmt_rate(D.now_up))), font(st, T12), t, st)
    mirror(p, (hero[0] + pad + ag_, hero[1] + py0, hero[2] - 2 * pad - ag_, hero[3] - py0 - 38 - (6 if narrow else 14)), D, t, dark, st, line=2, fill=.12, linear=True, up_strip=True, legend_on=not squat)
    if side:
        paint_card(p, side, st, t, "Right now", dark=dark)
        rows = ((T_("Devices online"), str(D.active())), (T_("Upload"), fmt_rate(D.now_up)), (pk_stat(D)[0], pk_stat(D)[1]))
        fn = num_font(st, 24, True)
        for i, (lab, val) in enumerate(rows):
            stp = max(34, min(44, (side[3] - 52 - 8) // 3))
            yy = side[1] + 50 + i * stp
            if i: hline(p, side[0] + 20, side[0] + side[2] - 20, yy - 6, t["border"], 1)
            text(p, side[0] + 20, yy + 4, lab, font(st, T14), t["muted"])
            text(p, side[0] + side[2] - 20, yy - 2, val, fn, t["text"], "r", raw=True)
    paint_card(p, dev, st, t, "Busiest devices", dark=dark)
    if narrow:
        _nn = max(2, min(3, int((dev[3] - 50) // 36)))
        if len(D.devices) > _nn:
            more_line(p, dev[0] + 24, dev[1] + dev[3] - 18, _nn, D, st, t, rule=dev[2] - 48)
    _fits = int((dev[3] - 56) // 40)
    _nd = max(2, _fits if len(D.devices) <= _fits else int((dev[3] - 64 - 22) // 40))
    dev_rows(p, dev[0] + 24, dev[1] + (42 if narrow else 46), dev[2] - 48, D, st, t, max(2, min(3, int((dev[3] - 50) // 36))) if narrow else _nd, 34 if narrow else 40)
    if not narrow:
        if len(D.devices) > _nd: more_line(p, dev[0] + 24, dev[1] + dev[3] - 21, _nd, D, st, t, rule=dev[2] - 48)
    # protocols, in their own series colour
    py = (dev[1] + dev[3] + g) if narrow else (hero[1] + ch + g)
    ph = SLEEK_R2 if not narrow else 150
    pr = (m, py, cwid, ph)
    paint_card(p, pr, st, t, "What's using the network", dark=dark)
    rows = [(n_, b) for n_, b in D.protocols[:6]]
    dn_w = 0 if narrow else 170          # the donut: the same protocols as shares of the whole
    colw = (cwid - 48 - 32 - dn_w) / 2 if not narrow else cwid - 48
    if not narrow:
        _donut(p, pr[0] + pr[2] - 24 - 140 + 70, pr[1] + 56 + (pr[3] - 56 - 24) / 2, min(62, (pr[3] - 80) / 2), D, t, st)
    top = max([b for _n, b in rows] + [1])     # one scale for both columns
    seg = _donut_cols(t)                       # wide: each bar wears its donut segment's colour, so the ring has a key
    for k in range(2 if not narrow else 1):
        part = rows[k * 3:k * 3 + 3] if not narrow else rows[:3]
        ranked(p, pr[0] + 24 + k * (colw + 32), pr[1] + 56, colw, part, t, st, t["s3"], gap=44 if not narrow else 28, ticks=False,
               top=top, cols=None if narrow else seg[k * 3:k * 3 + 3])
    text(p, pr[0] + pr[2] - 24, pr[1] + 16, "Bars are relative to the busiest.", font(st, T12), t["muted"], "r")


def _donut_cols(t):
    return (t["s1"], t["s2"], t["s3"], t["muted"], t["edge"], t["muted"], t["edge"])      # three series colours, then neutrals: never two protocols in one colour, never a status colour


def _donut(p, cx, cy, r, D, t, st):
    """Protocols as shares of the whole (ring segments, largest first); the centre says the total."""
    tot = max(sum(b for _n, b in D.protocols), 1); a0 = 90 * 16; cols = _donut_cols(t)
    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r); p.save()
    for i, (_n, b) in enumerate(D.protocols[:7]):
        span = -int(360 * 16 * b / tot)
        if not span: continue
        pn = QPen(C(cols[i % len(cols)]), r * .34, Qt.SolidLine, Qt.FlatCap); p.setPen(pn); p.setBrush(Qt.NoBrush)
        p.drawArc(rect.adjusted(r * .17, r * .17, -r * .17, -r * .17), a0, span + (16 if span < -32 else 0)); a0 += span
    text(p, cx, cy - 12, fmt_size(tot), num_font(st, T14, True), t["text"], "c", raw=True)
    text(p, cx, cy + 4, T_("total"), font(st, FLOOR), t["muted"], "c")
    p.restore()


def need_sleek(w):
    return (16 + 70 + 16 + sum(_narrow_fill(102, 232, 172, 124, 120)) + 16 + 16 + 150 + 56) if w < 1100 else (114 + SLEEK_CH + 16 + SLEEK_R2 + 14)


# ---------------------------------------------------------------- Signal: a departures board, lime rules, hard edges
SIGNAL_STRIP = 116     # the traffic chart above the board under 1100 px: 72 px of download over its upload strip, enough to read


def signal(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; acc = t["accent"]; ink = t["text"]
    n = D.head_n
    nf = head_font(st, 40 if not narrow else 40, True)
    yy = m
    num = "%d" % n if D.level != "unknown" else "\u2013"      # nothing counted yet: a dash, not a zero
    nw = text(p, m, yy, num, nf, t["warn_dot"] if D.level in ("warn", "danger") else t["good"] if D.level == "ok" else t["muted"], raw=True)
    fm = QFontMetricsF(nf)
    hx = m + nw + 16
    tf = head_font(st, 24 if not narrow else 18, True)
    ty = yy + max(0, fm.ascent() - QFontMetricsF(tf).ascent())     # the headline sits on the numeral's baseline
    head = D.status()
    if head.startswith(num + " "):      # the big numeral IS the count: said once ("3  things to check")
        head = head[len(num) + 1:]
    text(p, hx, ty, fit(head, tf, w - m - hx), tf, ink, raw=True)
    lines = wrap(D.detail(), font(st, T14), min(w - m - hx, tw_("n" * 70, font(st, T14), True)), 3)      # a line stays readable: about 70 characters
    for i, ln in enumerate(lines):
        text(p, hx, ty + 34 + i * 20, ln, font(st, T14), ink, raw=True)
    yy += max(fm.height() + 6, ty - yy + 34 + len(lines) * 20 + 10)     # the rule clears the last line of text
    hline(p, m, w - m, yy, acc, 2); yy += 18
    rowh = 44
    least = 2      # board rows in the first view; one, when a banner leaves no room for two
    if narrow:      # a short window: the traffic is a strip ABOVE the board, so it is in the first view
        cx_, cw = m, w - 2 * m
        kx = m + text(p, m, yy, "Traffic", font(st, T14, True), ink) + 24
        legend(p, kx, yy, (("Download", t["s1"], False, fmt_rate(D.now_down)), ("Upload", t["s2"], True, fmt_rate(D.now_up))), font(st, T12), t, st)
        text(p, cx_ + cw, yy, D.span_label(), font(st, T12), t["muted"], "r", raw=True)
        hline(p, cx_, cx_ + cw, yy + 22, ink, 2)
        sh, vh_ = SIGNAL_STRIP, STATE.get("vh") or 0
        if vh_ and yy + 70 + sh + 188 > vh_:      # three board rows do not end above the fold
            # two devices do (their type lines given up if need be: a long reason line took the second row), or one
            for n_, rh_ in ((2, 44), (2, 32), (1, 44)):
                room_ = vh_ - yy - 70 - (30 + n_ * rh_ + 26)
                if room_ >= 72:
                    sh, least, rowh = min(sh, int(room_)), n_, rh_
                    break
            else:                                   # not even one: the chart takes the room left there
                sh = max(sh, min(200, int(vh_ - yy - 70)))
        ag_ = axis_gutter(D, st)
        mirror(p, (cx_ + ag_, yy + 34, cw - ag_, sh), D, t, dark, st, line=2, step=True, fill=0, band=False, dn_col=t["s1"], up_col=t["s2"], up_strip=True, legend_on=False)
        rec((m, yy - 4, w - 2 * m, 34 + sh + 30), True)
        yy += 34 + sh + 36
    # the board (left) and the chart (right)
    if narrow:
        bx, bw = m, w - 2 * m
    else:
        bw = int((w - 2 * m) * .56); bx = m; cx_ = m + bw + 32; cw = w - m - cx_
    cols = (("Device", bx + 12), ("State", bx + int(bw * .52)), ("Download", bx + int(bw * .80)), ("Upload", bx + bw))
    quiet = any(d["state"] != "ACTIVE" for d in D.busy()[:8])      # "active" on every row says nothing: the column shows only what differs
    for lab, x in cols:
        if lab == "State" and not quiet:
            continue
        text(p, x, yy, lab, font(st, T12, True), t["muted"], "r" if lab in ("Download", "Upload") else "l")
    hline(p, bx, bx + bw, yy + 22, ink, 2)
    avail = h - yy - 56 - 40
    nrows = 8 if not narrow else 5
    vh_ = STATE.get("vh") or 0      # narrow: as many rows as end above the fold (a board that crosses it is pushed out whole)
    nrows = max(3, min(nrows, int(avail // rowh))) if not narrow else max(least, min(5, int((vh_ - yy - 30 - 26) // rowh))) if vh_ else 5
    if not narrow and vh_:      # a taller head must not push the last row across the fold
        fit_ = int((vh_ - yy - 30) // rowh)
        if fit_ < len(D.devices):           # "1 more on the Devices page" needs its own line above the fold too
            fit_ = int((vh_ - yy - 30 - 26) // rowh)
        nrows = max(3, min(nrows, fit_))
    fr = font(st, 14, True); fv = num_font(st, 14)
    grow, pitch = 0, 32      # hal-A-R6-01: a tall window's spare height goes to the chart, the board and the list, never a hole over the buttons
    if not narrow and vh_:
        base_ = chart_ = max(200, min(h - yy - 68 - 56 - 130, SIGNAL_PLOT))
        board_ = yy + 30 + nrows * 44 + 24
        end_ = lambda ch: max(board_, yy + 68 + ch + 104) + 32 + 30      # where the list under them starts its rows
        np_ = max(0, min(len(D.protocols), int((vh_ - 14 - end_(chart_)) // 32)))
        if np_ < 3 <= len(D.protocols) and board_ + 62 + 96 + 14 <= vh_ and vh_ - 14 - 96 - 62 - 104 - 68 - yy >= 220:
            chart_, np_ = int(vh_ - 14 - 96 - 62 - 104 - 68 - yy), 3      # a lower chart, and the list is there
        if np_ >= 3:
            spare = max(0, vh_ - 14 - end_(chart_) - np_ * 32)
            up_ = min(40, spare)
            chart_ += int(up_)
            pitch = 32 + int(min(28, (spare - up_) // np_))
            rowh = max(44, min(64, int((yy + 68 + chart_ + 104 - yy - 30 - 24) // max(nrows, 1))))
        else:      # no list fits: the board and the chart take the height
            rowh = max(44, min(64, int((vh_ - 8 - yy - 30 - 24) // max(nrows, 1))))
            chart_ = int(max(chart_, min(SIGNAL_PLOT + 40, vh_ - 8 - yy - 68 - 104)))
        grow = chart_ - base_
    for i, d in enumerate(D.busy()[:nrows]):
        ry = yy + 30 + i * rowh
        if i % 2 == 0: box(p, (bx, ry - 4, bw, rowh), t["surf"])
        sub = _sub_word(d) if rowh >= 44 else ""
        text(p, bx + 12, ry + (2 if sub else 6 if rowh >= 44 else 2), fit(d["name"], fr, int(bw * .5) - 20), fr, ink, raw=True)      # one line: on the figures' line
        if sub:
            text(p, bx + 12, ry + 21, _sub_word(d), font(st, FLOOR), t["muted"], raw=True)
        if d.get("unnamed"):
            text(p, bx + 12 + tw_(d["name"], fr, True) + 8, ry + (4 if sub or rowh < 44 else 8), "New", font(st, FLOOR, True), t["warn"])
        if d["state"] != "ACTIVE":
            text(p, bx + int(bw * .52), ry + 6, "idle" if D.live else "last seen", fv, t["muted"])
        text(p, bx + int(bw * .80), ry + 6, fmt_size(d["down"]), fv, ink, "r", raw=True)
        text(p, bx + bw, ry + 6, fmt_size(d["up"]), fv, ink, "r", raw=True)
    more_line(p, bx + 12, yy + 30 + nrows * rowh + 4, nrows, D, st, t, rule=bw - 12)
    if narrow:
        rec((bx, yy - 4, bw, 30 + nrows * rowh + 24), True)
        return
    # traffic: navy line (the series), amber only ever means warning
    cy = yy
    text(p, cx_, cy, "Traffic", font(st, T14, True), ink)
    text(p, cx_ + cw, cy, D.span_label(), font(st, T12), t["muted"], "r", raw=True)
    hline(p, cx_, cx_ + cw, cy + 22, ink, 2)
    chh = max(200, min(h - cy - 68 - 56 - 130, SIGNAL_PLOT))      # a time series stays wider than tall (sizes-R4-08)
    if vh_:      # a short window (1280x720): the time labels stand whole above the fold
        chh = max(120, min(chh + grow, int(vh_ - cy - 68 - 34)))
    ag_ = axis_gutter(D, st, 64)
    mirror(p, (cx_ + ag_, cy + 68, cw - ag_, chh), D, t, dark, st, line=2, step=True, fill=0, band=False, dn_col=t["s1"], up_col=t["s2"], up_strip=True)
    ky = cy + 68 + chh + 52
    if ky + 52 <= min(h, STATE.get("vh") or h) - 4:      # the three figures show whole or not at all (a short window drops them: the head and the chart say the same)
        for i, (lab, val) in enumerate((("Devices online", str(D.active())), pk_stat(D)[:2], ("Busiest second", fmt_rate(D.max)))):
            if i == 1 and tw_(T_(lab), font(st, T12), True) > cw / 3 - 8:
                lab = "Traffic"      # "Tráfico comparado con lo habitual" ran into the next figure: the value says the comparison
            stat(p, cx_ + i * (cw / 3), ky, lab, val.split(" ")[0], " ".join(val.split(" ")[1:]), st, t, 24)
    # a tall window: the room under the board and the chart shows what the traffic is made of
    py = max(yy + 30 + nrows * rowh + 24, ky + 52) + 32
    rows = D.protocols[:max(0, int((min(h, vh_ or h) - py - 44) // pitch))]      # never a negative slice: it drew the heading with no room (uns-A-R5-01)
    if len(rows) >= 3:
        text(p, m, py, "Kinds of traffic" if STATE.get("beginner") else "Protocols", font(st, T14, True), ink)
        hline(p, m, w - m, py + 22, ink, 2)
        total = max(sum(b for _n, b in D.protocols), 1); top = max(b for _n, b in D.protocols) or 1
        nw_ = min(260, int(max(tw_(n_, fr, True) for n_, _b in rows)) + 36); barw = w - 2 * m - nw_ - 190
        for i, (n_, b) in enumerate(rows):
            ry = py + 30 + i * pitch
            if i % 2 == 0: box(p, (m, ry - 4, w - 2 * m, pitch), t["surf"])
            ry += (pitch - 32) // 2
            text(p, m + 12, ry + 2, fit(n_, fr, nw_ - 24), fr, ink, raw=True)
            box(p, (m + nw_, ry + 7, max(2.0, barw * b / top), 10), t["s1"])
            text(p, w - m - 80, ry + 2, fmt_size(b), fv, ink, "r", raw=True)
            text(p, w - m - 12, ry + 2, "%d%%" % round(100 * b / total) if not b or 100 * b / total >= .5 else "<1%", fv, t["muted"], "r", raw=True)


SIGNAL_PLOT = 360


def need_signal(w):
    return (16 + 66 + 20 + 34 + SIGNAL_STRIP + 36 + 30 + 5 * 44 + 40) if w < 1100 else (32 + 100 + 20 + 30 + 8 * 44 + 40 + 56)


# ---------------------------------------------------------------- Atlas: engraved plates on parchment
_TEX = {}


def _parchment(p, w, h, t):
    """A subtle paper grain (a 256 px noise tile at alpha .03) and a 1.5% edge vignette; painted once per size."""
    if "img" not in _TEX:
        import random
        rnd = random.Random(7); im = QImage(256, 256, QImage.Format_ARGB32)
        for yy in range(256):
            for xx in range(256):
                v = rnd.randint(0, 255); im.setPixelColor(xx, yy, QColor(v, int(v * .93), int(v * .8), 8))
        _TEX["img"] = im
    p.fillRect(QRectF(0, 0, w, h), QBrush(_TEX["img"]))
    g = QRadialGradient(w / 2, h / 2, max(w, h) * .75); g.setColorAt(.7, C(t["text"], 0)); g.setColorAt(1, C(t["text"], .045))
    p.fillRect(QRectF(0, 0, w, h), QBrush(g))


def atlas(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; ink = t["text"]; serif = lambda px, b=False: font(st, px, b, role="serif")
    _parchment(p, w, h, t)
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
    vh = STATE.get("vh") or 0
    # the first screen ends on a card boundary: when the page scrolls, the first plate grows to the foot of the viewport
    # (never a half-cut card under the action buttons); the next plate starts below the fold
    fill = (min(max(vh - y - 14, 0), 560) if vh and narrow and vh < _atlas_base(w) - 60 else 0)
    dev_h = 24 + 44 + 3 * 34        # narrow: the Devices plate
    if narrow:
        ph = max(270, fill)
        for hd, least in ((dev_h, 210), (dev_h - 34, 210), (dev_h - 34, 160), (dev_h - 34, 140)):      # a short window: the traffic plate gives up height so that devices are on the first screen
            if vh and least <= vh - y - g - hd - 6 < ph:
                ph, dev_h = int(vh - y - g - hd - 6), hd
                break
        p1 = (m, y, w - 2 * m, ph)
    else:
        dh_ = _atlas_dev_h(w)
        tall_ = max(560, int((w - 2 * m - g) * .64 * .8))      # hal-A-R6-01: the spare height is the Traffic plate's, while it stays wider than tall
        ph = max(216 if dh_ == ATLAS_DEV_H else 196, min(h - y - g - dh_ - 14, tall_))     # both rows fit the first screen: no page scrollbar inside the parchment
        if vh and vh < _atlas_base(w):      # still too short (1280x720): the first row runs to the fold, the Devices plate starts under it
            ph = max(196, min(vh - y - 14, 560))
        dh_ = max(dh_, min(64 + 34 * ((len(D.devices) + 1) // 2), h - y - ph - g - 14))      # every device, when the window has the room
        pw = int((w - 2 * m - g) * .64); p1 = (m, y, pw, ph)
    paint_card(p, p1, st, t, "Traffic", dark=dark)
    px, pw_ = p1[0] + 22 + 56, p1[2] - 44 - 56
    said_ = "↓ %s   ↑ %s" % (fmt_rate(D.now_down), fmt_rate(D.now_up))
    if not D.live:
        said_ = T_("Last reading") + "   " + said_
    text(p, p1[0] + p1[2] - 22, p1[1] + 14, said_, num_font(st, 14, True, role="serif"), ink if D.live else t["muted"], "r", raw=True)
    squat = narrow and p1[3] < 210      # a very low plate: the head's two figures stand for the legend
    gy = p1[1] + (56 if squat else 84); gh = p1[3] - (56 + 36 if squat else 84 + 56)
    mid_est = mirror(p, (px, gy, pw_, gh), D, t, dark, st, line=1.75, fill=0, f=sans(T12), up_strip=True, legend_vals=False, legend_on=not squat)      # the figures are in the plate's head
    # engraving: hatch under the trace only where data exists
    _bx, _by, lx_, ly_, lw_, _l = peak_at(D, px, gy, pw_, mid_est, sans(T12))
    for k in range(1, 10):   # graticule ticks outside the neatline, none through the peak label (dvz-A-R5-04)
        x_ = px + pw_ * k / 10
        if not (D.max > 0 and abs(x_ - lx_) < lw_ / 2 + 6 and ly_ < gy + 1):
            vline(p, x_, gy - 4, gy, ink, 1, .5)
    pts = [(D.X(px, pw_, i), mid_est - min(v, D.top) * (mid_est - gy) / D.top) for i, v in enumerate(D.dn_mean)]
    p.save(); p.setClipPath(close_to(trace(pts, D, D.sw(pw_), linear=False), mid_est), Qt.IntersectClip); p.setBrush(QBrush(C(t["s1"], .35), Qt.BDiagPattern)); p.setPen(Qt.NoPen)
    p.drawRect(QRectF(px, gy, pw_, mid_est - gy)); p.restore()
    # protocols plate
    if narrow:
        p3 = (m, p1[1] + ph + g, w - 2 * m, dev_h); p2 = (m, p3[1] + p3[3] + g, w - 2 * m, 170)
    else:
        p2 = (p1[0] + p1[2] + g, y, w - m - (p1[0] + p1[2] + g), ph); p3y = y + ph + g
        p3 = (m, p3y, w - 2 * m, dh_)
    paint_card(p, p2, st, t, "Protocols", dark=dark)
    npr = 3 if narrow else max(3, min(5, int((p2[3] - 56 - 20) // 44) + 1))      # whole rows only: five at most, and the plate's foot is never crossed by one
    pgap = 30 if narrow else int(max(44, min(70, (p2[3] - 56 - 30) / npr)))      # the rows fill the plate down to its foot
    ranked(p, p2[0] + 22, p2[1] + 56, p2[2] - 44, D.protocols[:npr], t, st, t["s1"], gap=pgap, f=serif(T14), ticks=False)      # the bars are the plate's own teal: no second accent
    # gazetteer: devices with dot leaders
    paint_card(p, p3, st, t, "Devices", dark=dark)
    f = serif(T14); fm = QFontMetricsF(f); ncol = 2 if not narrow else 1
    cwid = (p3[2] - 44 - 32 * (ncol - 1)) / ncol
    nrows = int((p3[3] - 64) // 34) if not narrow else 3 if dev_h == 24 + 44 + 3 * 34 else 2
    if len(D.busy()) > ncol * nrows and not narrow:      # the "N more" line has a row of its own: whole lines, descenders included, inside the card
        nrows = max(1, int((p3[3] - 64 - 30) // 34))
    devs = D.busy()[:ncol * nrows]
    for i, d in enumerate(devs):
        cx_ = p3[0] + 22 + (i // nrows) * (cwid + 32); yy = p3[1] + 54 + (i % nrows) * 34
        v = fmt_size(d["up"] + d["down"]); nm = fit(d["name"], f, cwid - fm.horizontalAdvance(v) - 30)
        a = text(p, cx_, yy, nm, f, ink, raw=True); b = fm.horizontalAdvance(v); dots = ""
        while fm.horizontalAdvance(dots + " .") < cwid - a - b - 14: dots += " ."
        text(p, cx_ + a + 4, yy, dots, f, t["muted"], raw=True); text(p, cx_ + cwid, yy, v, num_font(st, T14, role="serif"), ink, "r", raw=True)
    # under a hairline and at the right, so it does not read as the last device's second line (imp-A-R4-05)
    more_line(p, p3[0] + 22, min(p3[1] + p3[3] - 22, p3[1] + 54 + min(nrows, len(devs)) * 34 + 2), len(devs), D, st, t, rule=p3[2] - 44)


ATLAS_DEV_H = 190      # the Devices plate: three rows in two columns, and the "more" line


def _atlas_dev_h(w):
    """A short wide window (1366x768, or 150 % scaling) gets a two-row Devices plate, so it stays on the first screen."""
    vh = STATE.get("vh") or 0
    return 156 if vh and w >= 1100 and vh < 112 + 216 + 20 + ATLAS_DEV_H + 14 else ATLAS_DEV_H


def _atlas_base(w):
    return (16 + 130 + 300 + 20 + 170 + 20 + 190 + 96) if w < 1100 else (112 + (216 if _atlas_dev_h(w) == ATLAS_DEV_H else 196) + 20 + _atlas_dev_h(w) + 14)


def need_atlas(w):
    base = _atlas_base(w)
    vh = STATE.get("vh") or 0
    if vh and w >= 1100 and vh < base:
        base += max(0, min(vh - 112 - 14, 560) - 196)
    if vh and w < 1100 and vh < base - 60:           # the first plate fills the screen (see atlas)
        base += max(0, min(vh - 130 - 14, 560) - (270 if w < 1100 else 420))
    return base


# ---------------------------------------------------------------- Scope: an instrument panel, three gauges and a trace strip
def _gauge(p, cx, cy, r, frac, label, value, unit, st, t, peak=None, col=None, top=None, peak_text=None, big=24, band=None):
    col = col or t["s1"]
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    a0, span = 200, 220  # degrees, sweep clockwise (Qt angles are counter-clockwise: use negative sweep)
    rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    p.setPen(QPen(C(t["border"]), 8, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, int((180 + 20) * 16), int(-span * 16))
    if not STATE.get("idle"):
        p.setPen(QPen(C(col), 8, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, int(a0 * 16), int(-span * max(0.01, min(frac, 1)) * 16))
    for k in range(0, 11):   # ticks
        ang = math.radians(a0 - span * k / 10); r1 = r + 8; r2 = r + (14 if k % 5 == 0 else 11)
        p.setPen(pen(t["muted"], 1)); p.drawLine(QPointF(cx + r1 * math.cos(ang), cy - r1 * math.sin(ang)), QPointF(cx + r2 * math.cos(ang), cy - r2 * math.sin(ang)))
    if band:      # the stretch of the dial its word "as usual" covers: the needle anywhere on it agrees with the word
        p.setPen(QPen(C(t["muted"]), 3, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(rect.adjusted(-6.5, -6.5, 6.5, 6.5), int((a0 - span * band[0]) * 16), int(-span * (band[1] - band[0]) * 16))
    ang = math.radians(a0 - span * max(0, min(frac, 1)))
    d0 = 0      # a needle near either end dips under the hub, through the figure: there it is a pointer at the rim
    if -(r - 6) * math.sin(ang) > 12:
        hw = (tw_(value, num_font(st, big, True, role="mono"), True) + tw_(unit, font(st, T14, role="mono"), True) + 4) / 2
        d0 = min(r - 18, (hw + 4) / max(abs(math.cos(ang)), .1))
    p.setPen(pen(t["text"], 2)); p.drawLine(QPointF(cx + d0 * math.cos(ang), cy - d0 * math.sin(ang)), QPointF(cx + (r - 6) * math.cos(ang), cy - (r - 6) * math.sin(ang)))
    dot(p, cx, cy, 4, t["text"])
    if peak is not None:
        ang = math.radians(a0 - span * max(0, min(peak, 1))); p.setPen(pen(t["text"], 2))   # the session peak is a neutral tick: warn colours are reserved for status
        p.drawLine(QPointF(cx + (r - 2) * math.cos(ang), cy - (r - 2) * math.sin(ang)), QPointF(cx + (r + 6) * math.cos(ang), cy - (r + 6) * math.sin(ang)))
    p.restore()
    if STATE.get("idle"): p.setOpacity(1)      # the dial is dimmed, its words are not
    if peak is not None and peak_text:      # the figure the tick stands for, at the tick
        ang = math.radians(a0 - span * max(0, min(peak, 1))); co, si = math.cos(ang), math.sin(ang)
        text(p, cx + (r + 18) * co, cy - (r + 18) * si - 8, peak_text, font(st, FLOOR, role="mono"), t["muted"], "l" if co > .3 else "r" if co < -.3 else "c", raw=True)
    if top:   # the dial's own full scale, in words: the three dials do not share one
        text(p, cx, cy + 46, (T_("dial goes to %s") if STATE.get("beginner") else T_("full scale %s")) % top, font(st, 12, role="mono"), t["muted"], "c", raw=True)
    fv = num_font(st, big, True, role="mono")
    wv = tw_(value, fv, True); fu = font(st, T14, role="mono"); wu = tw_(unit, fu, True)
    while wv + wu + 4 > 2 * (.94 * (r + 8) - 6) and big > 14:      # a word ("Plus actif") stays between the dial's end ticks
        big -= 2; fv = num_font(st, big, True, role="mono"); wv = tw_(value, fv, True)
    base_ = cy + 14 + QFontMetricsF(num_font(st, 24, True, role="mono")).ascent() + 4      # one baseline for the three figures, whatever their size
    text(p, cx - (wv + wu + 4) / 2, base_ - QFontMetricsF(fv).ascent(), value, fv, t["text"], raw=True); text(p, cx - (wv + wu + 4) / 2 + wv + 4, base_ - QFontMetricsF(fu).ascent(), unit, fu, t["muted"], raw=True)
    text(p, cx, cy + 70, label, font(st, T14, True, role="mono"), col if st == "Scope" else t["accent"], "c", raw=True)


def scope(p, D, t, dark, st, w, h):
    if STATE.get("beginner"):      # usr-beg-R5-02: a Beginner's dial (and its trace) reaches the busiest second: nothing is "off scale"
        D.top = max(D.top, nice_top(max(D.max, 1)))
    peak_word = T_("Busiest: %s") if STATE.get("beginner") else T_("peak %s")
    m = _gm(w); narrow = w < 1100; mono = lambda px, b=False: font(st, px, b, role="mono")
    y = m
    status_mark(p, m + 6, y + 12, 14, st, D.level, t, tone_of(D, t))
    text(p, m + 24, y, fit(D.status(), mono(22 if not narrow else 18, True), w - 2 * m - 24), mono(22 if not narrow else 18, True), t["text"], raw=True)
    yy = y + 34
    lns = wrap(D.detail(), mono(T14), w - 2 * m - 24, 3)      # every reason whole: the instruments give up the height, never the sentence
    for ln in lns:
        text(p, m + 24, yy, ln, mono(T14), t["muted"], raw=True); yy += 20
    y = yy + 10
    pmin = 500      # the least the instruments need; below the fold the panel is cut to end above the action buttons, never through them
    panel_h = (h - y - 14) if not narrow else 560      # the trace takes the free height, down to the buttons
    vh_ = STATE.get("vh") or 0
    wide_short = bool(vh_) and not narrow and y + pmin > vh_ - 6      # too short for the instruments AND the devices: the devices list goes (it is the Devices page), never a row under the fold
    if vh_ and not narrow and y + panel_h > vh_ - 6 and not wide_short: panel_h = vh_ - 6 - y
    panel_h = max(panel_h, (400 if wide_short else pmin) if not narrow else 470)
    if wide_short: panel_h = max(400, min(panel_h, vh_ - 6 - y))
    if narrow and vh_:      # narrow: the panel ends exactly above the action buttons, and what is inside shrinks to fit (never a caption behind them)
        panel_h = max(300 if len(lns) > 1 else 330, min(560, vh_ - 6 - y))
    pr = (m, y, w - 2 * m, panel_h)
    inner = paint_card(p, pr, st, t, T_("Your network now") if STATE.get("beginner") else "Instruments", dark=dark)
    ix, iy, iw, ih = inner.x(), inner.y() + 2, inner.width(), inner.height()
    # readout strip
    strip = (T_("Devices") + " %d" % D.active(), T_("Alerts") + " " + D.alert_txt)      # packets have a dial, the peak is at the download dial
    if STATE.get("beginner"):
        _na = D.active()
        strip = ((T_("1 device active") if _na == 1 else T_("%d devices active") % _na),
                 D.things_txt())      # the two speeds are the readouts right below
    sx = ix
    cramped = bool(vh_) and narrow and vh_ < 600 and inner.y() + ih - (iy + 34 + 68) - 30 < 134      # long reasons over a low window: the trace keeps its height
    for si, s in enumerate(() if cramped else strip):
        if si == len(strip) - 1:      # the last segment takes what is left, whole or elided (never cut by the panel edge)
            fn_, room = num_font(st, T14, True, role="mono"), max(40, ix + iw - sx - 16)
            if STATE.get("beginner") and tw_(s, fn_, True) > room and ": " in s:
                s = s.split(": ", 1)[1]      # the words say it already: drop the lead-in before eliding any figure
            s = fit(s, fn_, room)
        sw_ = text(p, sx, iy, s, num_font(st, T14, True, role="mono"), t["text"], raw=True); sx += sw_ + 24
        if si < len(strip) - 1: vline(p, sx - 12, iy, iy + 18, t["border"], 1)      # 12 px of air on each side
    iy += 0 if cramped else 34
    # gauges
    short = 0 < (STATE.get("vh") or 0) < 600      # a window under 800 px high: the dials become one line and the trace gets the height
    lead = 1.35      # Download leads: its column, dial and figure are this much larger than the other two
    gap = iw / (lead + 2)      # an Upload / Packets column
    gr = min(130 if (STATE.get("vh") or 0) >= 1000 else 92, int(gap * lead / 2.4)) if not narrow else 60      # a tall window: bigger dials
    cols_ = ((0, gap * lead), (gap * lead, gap), (gap * (lead + 1), gap))      # (offset, width)
    idle = bool(STATE.get("idle"))
    if idle:
        p.save(); p.setOpacity(.42)
    for k, (lab, val, mx, pk) in enumerate((("Download", D.now_down, D.top, D.max), ("Upload", D.now_up, nice(max(D.up_max + [1]) * 1.1), D.up_peak), (pk_stat(D)[0], D.now_pk, max(100, nice(max(D.pk_mean + [1]) * 1.2)), None))):
        v_, u_ = (split_rate(val) if k < 2 else pk_stat(D)[1:])
        off_, cw_ = cols_[k]
        if short:      # name, figure and a bar against its own full scale
            x0 = ix + off_; cl = t["s1"] if k == 0 else t["s2"] if k == 1 else t["text"]
            if idle: p.setOpacity(1)      # only the bar is old news: the figures stay readable (they were 1.5:1)
            if k == 2 and tw_(T_(lab), font(st, T12, True, role="mono"), True) + 10 + tw_("%s %s" % (v_, u_), num_font(st, T14, True, role="mono"), True) > cw_ - 12:
                lab = "Traffic"      # "Trafic comparé à d'habitude  Habituel" is wider than its column: the value says the comparison
            nw_ = text(p, x0, iy, T_(lab), font(st, T12, True, role="mono"), cl, raw=True)
            vw_ = text(p, x0 + nw_ + 10, iy - 2, "%s %s" % (v_, u_), num_font(st, T14, True, role="mono"), t["text"], raw=True)
            peak_ = peak_word % fmt_rate(D.max) + (", " + T_("off scale") if D.max > mx else "") if k == 0 and D.max else ""      # never pinned past the bar's end unmarked
            if peak_ and nw_ + 10 + vw_ + 8 + tw_(peak_, font(st, FLOOR, role="mono"), True) <= cw_ - 20:      # at the far end of the download bar, when it fits there
                text(p, x0 + cw_ - 20, iy, peak_, font(st, FLOOR, role="mono"), t["muted"], "r", raw=True)
                peak_ = ""
            if idle: p.setOpacity(.42)
            box(p, (x0, iy + 22, cw_ - 20, 6), t["border"])
            if k == 2 and STATE.get("beginner"):      # the stretch the word "as usual" covers, as the dials draw it (dvz-B-R5-03)
                box(p, (x0 + (cw_ - 20) * USUAL_BAND[0], iy + 19, (cw_ - 20) * (USUAL_BAND[1] - USUAL_BAND[0]), 12), t["muted"], a=.45)
            bw_ = (cw_ - 20) * max(0.01, min(val / mx if mx else 0, 1)) if not (k == 2 and STATE.get("beginner")) else 0
            box(p, (x0, iy + 22, bw_, 6), None if idle else cl, cl if idle else None)
            if k == 2 and STATE.get("beginner"):      # against the usual: the bar's middle, marked and named (dvz-B-R3-06)
                box(p, (x0, iy + 22, (cw_ - 20) * pk_level(D), 6), None if idle else cl, cl if idle else None)
                vline(p, x0 + (cw_ - 20) / 2, iy + 19, iy + 31, t["text"], 2)
                text(p, x0 + (cw_ - 20) / 2, iy + 32, T_("usual"), font(st, FLOOR, role="mono"), t["muted"], "c", raw=True)
            if idle: p.setOpacity(1)
            full = (fmt_rate(mx) if k < 2 else None if STATE.get("beginner") else T_("%d pkt/s") % mx)
            if full:
                cap_ = (T_("top %s") if STATE.get("beginner") else T_("full scale %s")) % full
                text(p, x0, iy + 32, fit(cap_, font(st, FLOOR, role="mono"), cw_ - 12), font(st, FLOOR, role="mono"), t["muted"], raw=True)
                if peak_:      # no room beside the figure (longer words): its own line, the scale keeps its unit
                    text(p, x0, iy + 47, fit(peak_, font(st, FLOOR, role="mono"), cw_ - 12), font(st, FLOOR, role="mono"), t["muted"], raw=True)
            continue
        if idle:      # the needle rests at zero, the mark holds where the last reading was
            pk = val
        frac_ = val / mx if mx else 0
        mark_ = min(pk / mx, 1) if pk else None
        said_ = (peak_word % fmt_rate(D.max) + (", " + T_("off scale") if D.max > mx else "")) if k == 0 and D.max else None
        if k == 2 and STATE.get("beginner"):      # against the usual, which is the middle of this dial
            frac_, mark_, said_ = pk_level(D), .5, T_("usual")
        _gauge(p, ix + off_ + cw_ / 2, iy + gr + 24, gr if k == 0 else gr / lead, 0 if idle else frac_, T_(lab), v_, u_, st, t, peak=mark_, col=t["s1"] if k == 0 else t["s2"] if k == 1 else t["text"],
               top=(fmt_rate(mx) if k < 2 else None if STATE.get("beginner") else T_("%d pkt/s") % mx), peak_text=said_, big=round(24 * lead) if k == 0 else 24,
               band=USUAL_BAND if k == 2 and STATE.get("beginner") else None)
    if idle:
        p.restore()
        for k in range(0 if short else 3):
            text(p, ix + cols_[k][0] + cols_[k][1] / 2, iy + gr + 24 + 92, T_("Last reading"), font(st, FLOOR, role="mono"), t["muted"], "c", raw=True)
    iy += 68 if short else gr + 24 + 96 + 12     # straight under the gauge captions: no dead band
    # trace strip: kept small, the graticule is the point
    rem = inner.y() + ih - iy
    show_dev = not wide_short
    named2 = False      # the short form: two names and the count of the rest, over a lower trace
    if narrow and vh_:
        show_dev = rem - 26 - 56 >= (140 if short else 96)          # the three busiest devices only when the trace keeps a decent height
        if not show_dev and len(D.devices) > 2 and rem - 30 - 46 >= 56:      # the first screen names who is using the network (round 11)
            show_dev = named2 = True
        th = max(56 if named2 else 70, rem - 30 - ((46 if named2 else 74 if len(D.devices) > 3 else 56) if show_dev else 0))
    else:
        th = max(100 if wide_short else 110, ih - (iy - inner.y()) - (118 if show_dev else 26)) if not narrow else 100
    over_ = (iy + th + 24) - (inner.y() + ih)      # the caption line under the chart must sit inside the frame (fr is longer)
    if over_ > 0:
        th = max(56 if named2 else 80, th - over_)
    box(p, (ix, iy, iw, th), t["screen"], t["border"], 1)
    for i in range(1, 10): vline(p, ix + iw * i / 10, iy, iy + th, t["text"], 1, .30, [1, 4])
    hline(p, ix, ix + iw, iy + th / 2, t["text"], 1, .45); vline(p, ix + iw / 2, iy, iy + th, t["text"], 1, .45)
    _e, now_s = _clock()
    DIVV = D.top / 4; STOP = DIVV * 4   # four divisions; the top of the plot IS the dial's full scale (one scale story: dial, axis and note agree)
    cen = iy + th * .5; sc_ = th * .46 / STOP
    UPTOP = nice(max(D.up_max + [1]) * 1.1); usc = th * .46 / UPTOP    # upload: its own scale, drawn below the centre line
    fa_ = font(st, FLOOR, role="mono")
    fh_ = QFontMetricsF(fa_).height()
    for k_ in (1, 2, 3, 4):      # download gridlines at round values
        hline(p, ix, ix + iw, cen - k_ * DIVV * sc_, t["text"], 1, .30, [1, 4])
    # the y axis: a short chart carries ONE scale number (the top of the download scale, inside the frame) and the zero; only a
    # tall one adds the half-way number. Numbers never leave the frame and never share a line with the next (round 20).
    top_y, mid_y = cen - 4 * DIVV * sc_, cen - 2 * DIVV * sc_
    def on_line(yl, said):      # every number centred on its own gridline, on a patch of the screen (dvz-B-R4-06)
        ty = max(iy + 1, yl - fh_ / 2)
        box(p, (ix + 4, ty, tw_(said, fa_, True) + 4, fh_), t["screen"])
        text(p, ix + 6, ty, said, fa_, t["muted"], raw=True)
    on_line(top_y, fmt_axis(4 * DIVV))
    if mid_y - fh_ / 2 > max(iy + 1, top_y - fh_ / 2) + fh_ + 1 and mid_y + fh_ / 2 < cen - fh_ / 2 - 1:
        on_line(mid_y, fmt_axis(2 * DIVV))
    hline(p, ix, ix + iw, cen + UPTOP / 2 * usc, t["text"], 1, .30, [1, 4]); hline(p, ix, ix + iw, cen + UPTOP * usc, t["text"], 1, .30, [1, 4])
    on_line(cen, "0")
    gx_ = max(46, max(tw_(fmt_axis(k_ * DIVV), fa_) for k_ in (2, 4)) + 14)      # the axis numbers have their own gutter at the left, as wide as the widest (75 kB/s ran under the trace at 46)
    dn = [(D.X(ix + gx_, iw - gx_, i), iy + th * .5 - min(v, STOP) / STOP * th * .46) for i, v in enumerate(D.dn_mean)]
    # no hatch and no 'No data' beside a live trace (round 21): the plot simply starts where the first sample is
    tr = trace(dn, D, D.sw(iw - gx_), linear=True)
    for wd, a in ((4, .12), (1.6, 1)):   # one live trace, one faint halo
        p.strokePath(tr, pen(t["s1"], wd, a=a))
    upl = [(D.X(ix + gx_, iw - gx_, i), cen + min(v, UPTOP) * usc) for i, v in enumerate(D.up_mean)]
    p.strokePath(trace(upl, D, D.sw(iw - gx_), linear=True), pen(t["s2"], 1.6, DASH))
    el, now = _clock()
    if el < .8 and not reduced_motion():
        bx = ix + gx_ + (iw - gx_) * (el / .8); vline(p, bx, iy, iy + th, t["accent"], 2, .8); _live(p, 33)      # over the plot, never the axis numbers
    ul_ = up_title() + "  " + fmt_axis(UPTOP)      # the lower half: its name and its own top value, on a plate over the traces
    p.fillRect(QRectF(ix + 3, cen + UPTOP * usc - fh_ - 2, tw_(ul_, fa_, True) + 6, fh_ + 2), C(t["screen"]))
    text(p, ix + 6, cen + UPTOP * usc - fh_ - 1, ul_, fa_, t["muted"], raw=True)
    hover_plot(p, D, t, st, (ix + gx_, iy, iw - gx_, th), [("Download", D.dn_mean, fmt_rate, t["s1"], iy + th * .5, th * .46 / STOP), ("Upload", D.up_mean, fmt_rate, t["s2"], iy + th * .5, -usc)], delta=True)
    fcap_ = font(st, FLOOR, role="mono")
    if not STATE.get("beginner"):
        text(p, ix + 8, iy + th + 6, T_("Download") + "   " + T_("%s per division") % fmt_axis(DIVV) + "   " + T_("%d s per division") % (D.axis_s // 10), fcap_, t["muted"], raw=True)
    # busiest devices in three columns
    ly = iy + th + 34
    cwid = iw / 3
    shown = D.busy()[:2 if named2 else 3] if show_dev else []
    if named2:      # the third column counts the rest
        more_line(p, ix + 2 * cwid, ly, 2, D, st, t)
    elif show_dev and len(D.devices) > len(shown):      # said what these names are (uns-B-R5-06)
        text(p, ix, ly, T_("Busiest devices (%d of %d)") % (len(shown), len(D.devices)), font(st, FLOOR, role="mono"), t["muted"], raw=True)
        ly += 18
    for i, d in enumerate(shown):
        x0 = ix + i * cwid
        text(p, x0, ly, fit(d["name"], mono(T14, True), cwid - 24), mono(T14, True), t["text"], raw=True)
        text(p, x0, ly + 20, "  ·  ".join(filter(None, (fmt_size(d["up"] + d["down"]), _sub_word(d), T_("New") if d.get("unnamed") else ""))),      # the figure under its own name
             font(st, FLOOR, role="mono"), t["muted"], raw=True)


def need_scope(w):
    return (16 + 80 + 520 + 56) if w < 1100 else (32 + 90 + 500 + 20)


# ---------------------------------------------------------------- Fiber: the network as a topology, links glow with traffic
def _glyph(p, kind, cx, cy, r, col):
    """A tiny line pictogram for a device kind (phone, TV, printer, storage, computer, router), drawn inside a node."""
    k = (kind or "").lower(); p.save(); p.setBrush(Qt.NoBrush); pn = pen(col, 1.4); p.setPen(pn)
    if any(x in k for x in ("phone", "tablet", "watch")):
        p.drawRoundedRect(QRectF(cx - r * .38, cy - r * .62, r * .76, r * 1.24), 2, 2)
    elif any(x in k for x in ("tv", "stream", "display", "speaker", "cast")):
        p.drawRect(QRectF(cx - r * .7, cy - r * .5, r * 1.4, r * .95)); p.drawLine(QPointF(cx - r * .3, cy + r * .7), QPointF(cx + r * .3, cy + r * .7))
    elif "print" in k:
        p.drawRect(QRectF(cx - r * .6, cy - r * .1, r * 1.2, r * .6)); p.drawRect(QRectF(cx - r * .35, cy - r * .6, r * .7, r * .5))
    elif any(x in k for x in ("nas", "storage", "server", "disk")):
        for j in (-1, 0, 1): p.drawRoundedRect(QRectF(cx - r * .6, cy + j * r * .5 - r * .2, r * 1.2, r * .36), 1, 1)
    elif any(x in k for x in ("router", "gateway", "modem")):
        p.drawArc(QRectF(cx - r * .7, cy - r * .5, r * 1.4, r * 1.4), 30 * 16, 120 * 16); p.drawArc(QRectF(cx - r * .38, cy - r * .12, r * .76, r * .76), 30 * 16, 120 * 16)
    elif any(x in k for x in ("computer", "laptop", "pc", "mac", "desktop")):
        p.drawRect(QRectF(cx - r * .6, cy - r * .5, r * 1.2, r * .8)); p.drawLine(QPointF(cx - r * .8, cy + r * .6), QPointF(cx + r * .8, cy + r * .6))
    else:
        p.drawEllipse(QPointF(cx, cy), r * .3, r * .3)
    p.restore()


def fiber(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100
    y = head_block(p, m, m, w - 2 * m, D, t, st, 30 if not narrow else 24, 2, tone=tone_of(D, t)) + 14
    hline(p, m, w - m, y + 4, t["border"], 1)      # one neutral divider: a colour here would read as a fifth series
    y += 20
    g = 16
    low = narrow and 0 < (STATE.get("vh") or 0) < 600      # a short window: the card is what the first screen has left
    th = _fiber_th(y, STATE.get("vh") or 0) if narrow else max(300, h - y - 28 - g - 56)        # fills the viewport; the figures' line ends above the bar, never under it
    tw0 = w - 2 * m if narrow else int((w - 2 * m) * .62)
    box_ = (m, y, tw0, th)
    paint_card(p, box_, st, t, "Your network", dark=dark)
    if narrow:      # the speeds are under the fold here: the two headline figures stand on the title's line, far from any device's own figure
        x_ = box_[0] + 20 + tw_(T_("Your network"), head_font(st, T14, True)) + 28
        line_ = "%s %s    %s %s" % (T_("Download"), fmt_rate(D.now_down), T_("Upload"), fmt_rate(D.now_up))
        text(p, x_, box_[1] + 14, fit(line_, font(st, T14), box_[0] + tw0 - 20 - x_), font(st, T14), t["muted"], raw=True)
    el, now = _clock()
    hub = next((d for d in D.devices if d.get("gateway")), None)      # the router is the hub of the drawing, never also a leaf
    devs = [d for d in D.busy() if d is not hub and not d.get("gateway")][:8]
    if not narrow or low:      # two nodes' labels (name + kind) need 40 px between them: show as many as fit
        devs = devs[:max(3, int((th - 100) // 40) + 1)]
    n = len(devs) or 1
    ry = box_[1] + th / 2 + 12
    # router node
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    cx = box_[0] + tw0 * (.30 if not narrow else .22); cy = ry
    vmax = max([d["up"] + d["down"] for d in devs] + [1])
    pts = []
    for i, d in enumerate(devs):
        fr_i = i / max(n - 1, 1); ang = math.radians(-78 + 156 * fr_i)
        ny = cy - 12 + (fr_i - .5) * (th - 100)            # even steps down the column: no two labels meet
        nx = cx + (tw0 * .38) + math.cos(ang) * (tw0 * .12) if not narrow else cx + tw0 * .50 + math.cos(ang) * 20
        kw_ = _kind_word(d)
        line2 = fmt_size(d["up"] + d["down"]) if not kw_ or kw_ == d["name"] else kw_ + "  " + fmt_size(d["up"] + d["down"])
        d = dict(d, line2=line2)
        need_ = max(tw_(d["name"], font(st, T14, True), True) + (34 if d.get("unnamed") else 0),
                    tw_(line2, font(st, T12), True))
        nx = max(cx + 90, min(nx, box_[0] + tw0 - 22 - 22 - need_ - 6))      # a name is shown whole: the node steps left when the label needs room
        pts.append((nx, ny, d))
    for nx, ny, d in pts:
        fr = (d["up"] + d["down"]) / vmax
        path = QPainterPath(); path.moveTo(cx, cy); path.cubicTo(cx + (nx - cx) * .5, cy, cx + (nx - cx) * .5, ny, nx, ny)
        if D.live:
            p.strokePath(path, pen(t["s1"], 16, a=.03 + .04 * fr)); p.strokePath(path, pen(t["s1"], 8, a=.05 + .10 * fr))   # three layers: haze, glow, core
            p.strokePath(path, pen(t["s1"], 1 + 2.2 * fr, a=.35 + .55 * fr)); p.strokePath(path, pen(t["text"], .8, a=.25 * fr))
        else:      # a dark fibre: its width still says how much it carried
            p.strokePath(path, pen(idle_tint(t["s1"], t), 1 + 2.2 * fr, a=.35 + .55 * fr))
        if D.live and fr > .02 and not reduced_motion():
            ph = ((now * (.3 + fr)) + nx * .01) % 1.0; pt = path.pointAtPercent(ph)
            dot(p, pt.x(), pt.y(), 3, t["text"], a=.9)
    p.restore()
    rw_ = max(56, tw_("Router", font(st, T12, True)) + 24)      # the box is as wide as the word in this language (fr: Routeur)
    box(p, (cx - rw_ / 2, cy - 20, rw_, 40), t["raised"], t["s1"], 1.5, radius=8)
    text(p, cx, cy - 8, "Router", font(st, T12, True), t["text"], "c")
    if hub is not None:
        text(p, cx, cy + 24, fmt_size(hub["up"] + hub["down"]), font(st, T12), t["muted"], "c", raw=True)
    if D.live:
        dot(p, cx + rw_ / 2 - 8, cy - 14, 3, t["good"])
    else:      # the lamp is off: a hollow grey ring
        p.setPen(pen(t["muted"], 1)); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(cx + rw_ / 2 - 8, cy - 14), 3, 3)
    nf = font(st, T12); nb = font(st, T14, True)
    for nx, ny, d in pts:
        act = d["state"] == "ACTIVE"; fr = (d["up"] + d["down"]) / vmax
        if act:
            gl = QRadialGradient(nx, ny, 22); gl.setColorAt(0, C(t["s1"], .35 * (.4 + fr))); gl.setColorAt(1, C(t["s1"], 0)); p.setPen(Qt.NoPen); p.setBrush(QBrush(gl)); p.drawEllipse(QPointF(nx, ny), 22, 22); p.setBrush(Qt.NoBrush)
        dot(p, nx, ny, 12, t["raised"], ring=t["s1"] if act else t["border"])
        _glyph(p, d.get("cls") or d["name"], nx, ny, 9, t["s1"] if act else t["muted"])
        lw = (box_[0] + tw0 - nx - 28) if not narrow else (box_[0] + tw0 - nx - 24)
        text(p, nx + 22, ny - 18, fit(d["name"], nb, lw - (34 if d.get("unnamed") else 0)), nb, t["text"], raw=True)
        if d.get("unnamed"):
            cwn = tw_("New", nf) + 12; nxn = nx + 22 + min(tw_(d["name"], nb, True), lw - 34) + 6
            box(p, (nxn, ny - 17, cwn, 16), t["warn_bg"], t["warn_dot"], 1, radius=8); text(p, nxn + 6, ny - 16, "New", nf, t["text"])
        text(p, nx + 22, ny + 1, fit(d["line2"], nf, lw), nf, t["muted"], raw=True)
    if D.live:
        _live(p, 50)
    more_line(p, box_[0] + 22, box_[1] + th - 26, len(devs) + (hub is not None), D, st, t)
    # side column: speed + line
    if narrow:
        sx, sy, sw_, sh = m, y + th + g, w - 2 * m, 270
    else:
        sx, sy, sw_, sh = m + tw0 + g, y, w - m - (m + tw0 + g), th
    paint_card(p, (sx, sy, sw_, sh), st, t, "Speed right now", dark=dark)
    v, u = split_rate(D.now_down)
    stat(p, sx + 20, sy + 44, "Download", v, u, st, t, 24); v2, u2 = split_rate(D.now_up)
    stat(p, sx + 20 + (sw_ - 40) / 2, sy + 44, "Upload", v2, u2, st, t, 24)      # dvz-B-R6-03: pink read as an alarm; the legend has the colour
    ax_ = max(56, int(tw_(fmt_axis(D.top), font(st, T12)) + 30))      # the axis number sits whole inside the card, off its edge
    mirror(p, (sx + ax_, sy + 150, sw_ - ax_ - 20, sh - 150 - 50), D, t, dark, st, line=2.5, fill=.30, under=True, up_strip=True)
    # three short figures on one slim line: three cards of one number each were four fifths blank (uns-B-R3-10)
    by = (sy + sh + g) if narrow else (y + th + g)
    kw = (w - 2 * m) / 3
    paint_card(p, (m, by, w - 2 * m, 56), st, t, None, dark=dark)
    for i, (lab, val) in enumerate((("Devices online", str(D.active())), (pk_stat(D)[0], pk_stat(D)[1]), ("Busiest second", fmt_rate(D.max)))):
        x0 = m + i * kw + 24
        lw_ = text(p, x0, by + 20, lab, font(st, T14), t["muted"])
        fv = num_font(st, T18, True)
        text(p, x0 + lw_ + 12, by + 17, fit(val, fv, kw - lw_ - 48), fv, t["text"], raw=True)


def _fiber_th(y, vh):
    """The network card's height on a narrow page: on a short window all the first screen has left (every device it
    can hold), else 300."""
    return max(200, int(vh - y - 8)) if 0 < vh < 600 else 300


def need_fiber(w):
    if w >= 1100:
        return 32 + 120 + 20 + 300 + 16 + 56 + 28
    return 16 + 90 + 20 + _fiber_th(110, STATE.get("vh") or 0) + 16 + 270 + 16 + 56 + 56


# ---------------------------------------------------------------- Blueprint: a drawing sheet with a title block and a schedule band
def blueprint(p, D, t, dark, st, w, h):
    """One axis for both modes, with every peak on it (a clamped Advanced axis once cut peaks that Beginner drew whole)."""
    _blueprint(p, D, t, dark, st, w, h)


def _blueprint(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; ink = t["text"]
    sx0, sy0, sw0, sh0 = m - 8, m - 8, w - 2 * m + 16, h - 2 * m + 16 - 40
    # grid tile
    for k in range(0, int(w), 20): vline(p, k, 0, h - 48, ink, .5, .06 if k % 100 else .14)
    for k in range(0, int(h - 48), 20): hline(p, 0, w, k, ink, .5, .06 if k % 100 else .14)
    box(p, (sx0, sy0, sw0, sh0), None, ink, 1.5); box(p, (sx0 + 6, sy0 + 6, sw0 - 12, sh0 - 12), None, ink, .8)
    zf = font(st, FLOOR, role="mono")   # zone letters and numbers
    for i in range(0 if STATE.get("beginner") else 6):      # the drawing's zone ruler (1-6, A-D) is for an engineer: Advanced only
        zx = sx0 + sw0 * (i + .5) / 6; p.fillRect(QRectF(zx - 8, sy0 - 2, 16, 15), C(t["bg"])); text(p, zx, sy0 - 1, str(i + 1), zf, t["muted"], "c", raw=True)
    for i in range(0 if STATE.get("beginner") else 4):
        zy = sy0 + sh0 * (i + .5) / 4; p.fillRect(QRectF(sx0 - 19, zy - 9, 14, 15), C(t["bg"])); text(p, sx0 - 12, zy - 8, "ABCD"[i], zf, t["muted"], "c", raw=True)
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
    short = narrow and 0 < (STATE.get("vh") or 0) < 600
    cells = (("Download now", fmt_rate(D.now_down)), ("Upload now", fmt_rate(D.now_up)), ("Devices", str(len(D.devices))), ("Busiest second", fmt_rate(D.max)))
    if short:
        # fed-B-R5-02: a short window answers first: the speeds and who is using the network, then the drawing
        box(p, (ix, top, iw, 48), t["bg"], ink, 2)
        for k_, (lab, val) in enumerate(cells):
            x = ix + iw * k_ / 4
            if k_: vline(p, x, top, top + 48, ink)
            text(p, x + 14, top + 5, lab, font(st, T12), t["muted"]); text(p, x + 14, top + 23, val, num_font(st, 14, True, role="mono"), ink, raw=True)
        rec((ix, top, iw, 48), True)
        by_ = top + 56
        label(ix, by_, "Devices", head)
        devs = D.busy()[:2]
        cw_ = (iw - 16) / 2
        for k_, d in enumerate(devs):
            x = ix + k_ * (cw_ + 16)
            box(p, (x, by_ + 26, cw_, 30), t["bg"], ink, 1)
            text(p, x + 12, by_ + 32, fit(d["name"], body, cw_ - 130), body, ink, raw=True)
            text(p, x + cw_ - 16, by_ + 32, fmt_size(d["up"] + d["down"]), num_font(st, T14, role="mono"), ink, "r", raw=True)
        # a two-line headline (fr) leaves no room for the chart: the "more" line moves up beside the heading
        snug = (STATE.get("vh") or 0) - 4 - (by_ + 86) < 144
        more_line(p, ix + iw if snug else ix, by_ + 2 if snug else by_ + 62, len(devs), D, st, t, align="r" if snug else "l")
        rec((ix, by_ - 4, iw, 62 if snug else 84), True)
        top = by_ + (64 if snug else 86)
    tight = False
    if narrow:
        gx, gw = ix + 70, iw - 90; gy = top + 40
        gh = 132 if short else 220
        room = (STATE.get("vh") or 0) - 4 - top
        if short and 144 <= room < 40 + gh - (_lower(gh) - 8) + 58:
            # dvz-B-R6-01: the chart takes the height that is left, never a sheet of empty paper over a chart under the fold:
            # a tighter head and no dimension line (the time ticks under the axis already say the window)
            tight = True; gy = top + 30; gh = int(min(132, room - 56 + 32))
    else:
        gw = int(iw * .60); gx = ix + 70; gy = top + 40
        vh_ = STATE.get("vh") or 0
        # the whole sheet (frame closed, schedule band in) is the first screen: the plot takes what is left of the viewport
        gh = max(160, min(760, vh_ - gy - 274)) if vh_ else max(280, h - gy - m - 40 - band_h - 70)
    label(ix, top + 4, T_("Download"), head)      # the window is said once, by the dimension line under the chart
    ph_ = gh - (_lower(gh) - 8)      # the plot and its upload strip; the time labels and the dimension line go under both
    mid = mirror(p, (gx, gy, gw - 70, ph_), D, t, dark, st, line=1.4, step=True, fill=0, band=False, grid=False, labels=False, ink=ink, dn_col=ink, legend_on=False, up_label=False, up_strip=True)
    base_ = gy + ph_
    up_top_ = nice(max(D.up_max + [1]) * 1.1)
    for v_, y_ in (("0", base_ - 12), (fmt_axis(up_top_), base_ - 4 - (_lower(ph_) - 22) - 6)):
        label(gx - 10, y_, v_, mono, t["muted"], "r")
    # hatch under the trace, the drawing's one texture
    pts = [(D.X(gx, gw - 70, i), mid - min(v, D.top) * (mid - gy) / D.top) for i, v in enumerate(D.dn_mean)]
    p.save(); p.setClipPath(close_to(trace(pts, D, D.sw(gw - 70), step=True), mid), Qt.IntersectClip)
    for k in range(-gh, gw + gh, 9):
        p.setPen(pen(t["s1"], .6, a=.32)); p.drawLine(QPointF(gx + k, mid), QPointF(gx + k + gh, mid - gh))
    p.restore()
    # drawn axis with three ink ticks 0 / mid / top
    vline(p, gx, gy, mid, ink, 1)
    for k, v in ((0, 0), (.5, D.top / 2), (1, D.top)):
        yk = mid - (mid - gy) * k; hline(p, gx - 6, gx, yk, ink, 1); label(gx - 10, yk - 8, fmt_axis(v), mono, t["muted"], "r")
    # ticks every 30 s
    n30 = int(D.axis_s // 30)
    ends_off = D.axis_s - n30 * 30 >= 12
    end_w = tw_("\u2212" + fmt_duration(D.axis_s), mono, True) / 2 if ends_off else 0
    for k in range(n30 + 1):
        xk = gx + (gw - 70) * (1 - k * 30 / max(D.axis_s, 1)); vline(p, xk, base_ - 4, base_ + 2, ink, 1)
        if k % (1 if (gw - 70) / max(n30, 1) >= 56 else 2 if n30 <= 8 else 4) == 0 and not (ends_off and k and xk - gx < end_w + tw_("\u2212%d s" % (k * 30), mono, True) / 2 + 8):      # never against the far end's label (sizes-R4-06)
            label(xk, base_ + 5, "\u2212%d s" % (k * 30) if k else "now", mono, t["muted"], "c")
    if ends_off:      # the window does not end on a 30 s tick: its far end is named too, so the ruler and the dimension line say the same
        vline(p, gx, base_ - 4, base_ + 2, ink, 1); label(gx, base_ + 5, "\u2212" + fmt_duration(D.axis_s), mono, t["muted"], "c")
    dy = base_ + (-2 if tight else 34)
    if not tight:
        hline(p, gx, gx + gw - 70, dy, ink, .8); vline(p, gx, dy - 8, dy + 8, ink, .8); vline(p, gx + gw - 70, dy - 8, dy + 8, ink, .8)
        for ax, sg in ((gx, 1), (gx + gw - 70, -1)):
            a = QPainterPath(); a.moveTo(ax, dy); a.lineTo(ax + 10 * sg, dy - 4); a.lineTo(ax + 10 * sg, dy + 4); a.closeSubpath(); p.fillPath(a, C(ink))
        label(gx + (gw - 70) / 2, dy - 10, fmt_duration(D.axis_s), mono, ink, "c")
    if short:
        rec((ix, top - 4, iw, dy + 36 - top), True)      # the plot whole or under the fold, never through a scale figure
        text(p, sx0 + sw0 - 6, sy0 + sh0 + 8, D.folio or "", mono, t["muted"], "r", raw=True)
        return
    # title block
    if narrow:
        tx, ty, tw_b, th_b = ix, dy + 42, iw, 100
    else:
        tx = gx + gw - 70 + 60; tw_b = ix + iw - tx; ty = gy; th_b = 96
    box(p, (tx, ty, tw_b, th_b), t["bg"], ink, 2)
    if narrow: rec((ix, top - 4, iw, dy + 36 - top), True); rec((tx, ty - 6, tw_b, th_b + 6), True)      # the plot, then the title block
    half = tw_b / 2; hline(p, tx, tx + tw_b, ty + th_b / 2, ink); vline(p, tx + half, ty, ty + th_b, ink)
    at_ = ((tx + 14, ty + 8), (tx + half + 14, ty + 8), (tx + 14, ty + th_b / 2 + 8), (tx + half + 14, ty + th_b / 2 + 8))
    for (lab, val), (x, y_) in zip(cells, at_):
        text(p, x, y_, lab, font(st, T12), t["muted"]); text(p, x, y_ + 18, val, num_font(st, 18 if not narrow else 14, True, role="mono"), ink, raw=True)
    if not narrow:
        py_ = ty + th_b + 16
        label(tx, py_, "Protocols", head)
        pmax = max([b for _n, b in D.protocols] + [1])
        for i_, (nm, b_) in enumerate(D.protocols[:max(3, min(5, int((gy + gh + 56 - 14 - py_ - 26) // 25)))]):      # as many as fit above the schedule band
            yy_ = py_ + 26 + i_ * 25
            hline(p, tx, tx + tw_b, yy_ - 4, ink, .6)
            text(p, tx + 4, yy_, nm, body, ink, raw=True); text(p, tx + tw_b - 4, yy_, fmt_size(b_), num_font(st, T14, role="mono"), ink, "r", raw=True)
            hline(p, tx + 4, tx + tw_b - 4, yy_ + 19, t["border"], 3); hline(p, tx + 4, tx + 4 + (tw_b - 8) * b_ / pmax, yy_ + 19, t["s1"], 3)      # share bar on a track: the whole is the biggest protocol
    # schedule: full-width band, three columns at wide
    by = (ty + th_b + 24) if narrow else (gy + gh + 56)
    label(ix, by, "Devices", head)
    rec((ix, by - 6, iw, 28 + 28 * 3 + 12), True)       # the schedule band: header + its rows move as one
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
    text(p, sx0 + sw0 - 6, sy0 + sh0 + 8, D.folio or "", mono, t["muted"], "r", raw=True)


def need_blueprint(w):
    return (16 + 140 + 40 + (132 if 0 < (STATE.get("vh") or 0) < 600 else 220) + 70 + 120 + 58 + 28 + 3 * 28 + 80) if w < 1100 else (32 + 150 + 40 + 160 + 56 + 10 + 3 * 28 + 36)


# ---------------------------------------------------------------- Studio: a mixing desk, VU needles and a LED ladder
def _vu(p, cx, cy, r, frac, peak, t, label, value, st, col):
    p.save(); p.setRenderHint(QPainter.Antialiasing)
    a0, a1 = 150, 30
    p.setPen(pen(t["panel_edge"], 1)); rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
    p.setPen(QPen(C(t["rail"]), 6, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, a1 * 16, (a0 - a1) * 16)
    p.setPen(QPen(C(t["panel_text"], .55), 6, Qt.SolidLine, Qt.FlatCap)); p.drawArc(rect, int((a0 - (a0 - a1) * max(.01, min(frac, 1))) * 16), int((a0 - a1) * max(.01, min(frac, 1)) * 16))
    for k in range(0, 11):
        ang = math.radians(a0 - (a0 - a1) * k / 10); r1, r2 = r + 6, r + (12 if k % 5 == 0 else 9)
        p.setPen(pen(t["panel_text"], 1, a=.6)); p.drawLine(QPointF(cx + r1 * math.cos(ang), cy - r1 * math.sin(ang)), QPointF(cx + r2 * math.cos(ang), cy - r2 * math.sin(ang)))
    ang = math.radians(a0 - (a0 - a1) * max(0, min(frac, 1)))
    nc_ = t["panel_text"] if STATE.get("idle") else col      # the live needle is the one orange thing on the bridge
    p.setPen(pen(nc_, 2)); p.drawLine(QPointF(cx, cy), QPointF(cx + (r - 4) * math.cos(ang), cy - (r - 4) * math.sin(ang)))
    dot(p, cx, cy, 4, nc_)
    pa = math.radians(a0 - (a0 - a1) * max(0, min(peak, 1))); p.setPen(pen(t["warn_dot"], 3))
    p.drawLine(QPointF(cx + (r - 2) * math.cos(pa), cy - (r - 2) * math.sin(pa)), QPointF(cx + (r + 6) * math.cos(pa), cy - (r + 6) * math.sin(pa)))
    p.restore()
    if STATE.get("idle"): p.setOpacity(1)      # the dial is dimmed, its words are not
    text(p, cx, cy + 12, label, font(st, T12, True), t["panel_text"], "c")
    text(p, cx, cy + 30, value, num_font(st, 18, True), t["panel_text"], "c", raw=True)


def _packets_module(p, D, t, st, lx, ly, cw, ph, ball):
    """Studio's third module: the packet ladder with its scale printed, and the figure."""
    mxp = max(100, nice(max(D.pk_mean + [1]) * 1.2))
    lit = round(10 * ball("pk", pk_level(D) if STATE.get("beginner") else min(1, D.now_pk / mxp)))
    idle = bool(STATE.get("idle"))
    f12 = font(st, T12); tx = t["panel_text"]; beg = bool(STATE.get("beginner"))
    lab, val, unit = pk_stat(D)
    text(p, lx, ly, lab, font(st, T12, True), tx)
    top_, lh = ly + 24, ph - 56 - 24; step = lh / 10
    if not beg:          # full scale, half and zero, each at its tick
        text(p, lx, top_ - 2, T_("top = %d pkt/s") % int(mxp), f12, tx, raw=True); top_ += 22; lh -= 14; step = lh / 10
    for s_ in range(10):
        box(p, (lx, top_ + (9 - s_) * step, 40, step - 4), t["rail"] if idle or s_ >= lit else t["panel_text"], t["panel_text"] if idle and s_ < lit else None, radius=1)
    if not beg:
        for frac, v in ((1, int(mxp)), (.5, int(mxp / 2)), (0, 0)):
            yy = top_ + (1 - frac) * (lh - 4)
            hline(p, lx + 42, lx + 48, yy, tx, 1, .7); text(p, lx + 52, yy - 8, str(v), f12, tx, raw=True)
    nx = lx + 92
    vy = 0 if beg else 16                      # under the "top = ..." line, which runs past this column in French and Spanish
    text(p, nx, ly + 24 + vy, val, num_font(st, 24, True), tx, raw=True)
    text(p, nx, ly + 56 + vy, unit, f12, tx, raw=True)
    if beg:      # the ladder's middle is the usual traffic, so the mark agrees with the word
        hline(p, lx - 4, lx + 48, top_ + 5 * step - 2, tx, 1)
        vline(p, lx + 45, top_ + 10 * step * (1 - USUAL_BAND[1]), top_ + 10 * step * (1 - USUAL_BAND[0]) - 4, tx, 3)
        text(p, lx + 52, top_ + 5 * step - 10, T_("usual"), f12, tx, raw=True)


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
    if STATE.get("beginner"):      # imp-B-R5-04: a Beginner reads a dial as linear, so it is one (the top holds the busiest second)
        pos = lambda b: max(0.0, min(1.0, b / float(hi)))
    ph, pitch = (260 if not narrow else 190), 28
    if not narrow and STATE.get("vh"):      # hal-A-R6-01: a tall window's room goes to the device rows, then to a taller desk with bigger needles
        nd_ = max(3, min(8, len(D.devices)))
        spare = max(0, min(h, STATE["vh"]) - (y + ph + 20 + 34 + nd_ * 28 + 30))
        pitch = 28 + min(36, int(spare // nd_))
        ph += int(max(0, min(260, spare - nd_ * (pitch - 28))))
    bridge = (m, y, w - 2 * m, ph)
    box(p, bridge, t["panel"], t["panel_edge"], 1, radius=6); rec(bridge)
    for cx, cy in ((bridge[0] + 10, bridge[1] + 10), (bridge[0] + bridge[2] - 10, bridge[1] + 10), (bridge[0] + 10, bridge[1] + ph - 10), (bridge[0] + bridge[2] - 10, bridge[1] + ph - 10)):
        dot(p, cx, cy, 3, t["rail"]); hline(p, cx - 2, cx + 2, cy, t["panel_edge"], 1)
    pin = bridge[0] + 28; piw = bridge[2] - 56
    tile = 150 if narrow else 0          # a narrow window keeps the packet figure as a number tile
    cwid = (piw - tile) / (2 if narrow else 3)
    r_ = min(70 + (ph - 260) / 2 if not narrow else 70, cwid / 2.8)
    f12 = font(st, T12)
    idle = bool(STATE.get("idle"))
    if idle:      # after Stop the instruments are a photograph: dimmed, and each dial says so
        p.save(); p.setOpacity(.42)
    for k, (lab, v, pk) in enumerate((("Download", D.now_down, D.max), ("Upload", D.now_up, D.up_peak))):
        cx = pin + cwid * (k + .5); cy = bridge[1] + 24 + r_ * 1.15
        fr = ball(lab, pos(v)); pf = pos(pk)
        if idle:      # needle at zero; the mark on the arc holds the last value
            fr, pf = 0.0, pos(v)
        _vu(p, cx, cy, r_, fr, pf, t, T_(lab), fmt_rate(v), st, t["accent"])
    beg = bool(STATE.get("beginner"))      # Beginner: the dial's top in plain words, no scale talk (usr-beg-R4-05)
    scale_words = T_("top of the dial: %s") if beg else T_("log scale, top %s")
    if not narrow:      # one picture per rate: the dial says its scale; no lamp ladder repeating the needle (uns-B-R3-03)
        for k in range(2):
            cx = pin + cwid * (k + .5); cy = bridge[1] + 24 + r_ * 1.15
            text(p, cx, cy + 52, fit(scale_words % fmt_rate(hi), f12, cwid - 8), f12, t["panel_text"], "c", raw=True)
        _packets_module(p, D, t, st, pin + cwid * 2 + 16, bridge[1] + 28, cwid - 16, ph, ball)
        text(p, pin, bridge[1] + ph - 26, "The mark on the arc is the busiest second." if beg else "Log scale, each tick x10. Tick on the arc = busiest second.", f12, t["panel_text"])
    else:          # the number stands for the module
        lab_, val_, unit_ = pk_stat(D); tx_ = pin + cwid * 2 + 8; ty_ = bridge[1] + 44
        vline(p, tx_ - 4, bridge[1] + 20, bridge[1] + ph - 20, t["panel_edge"], 1)
        for i_, ln in enumerate(wrap(lab_, font(st, T12, True), tile - 12, 2)):
            text(p, tx_ + 8, ty_ + i_ * 16, ln, font(st, T12, True), t["panel_text"], raw=True)
        text(p, tx_ + 8, ty_ + 40, val_, num_font(st, 24, True), t["panel_text"], raw=True)
        if unit_:
            text(p, tx_ + 8, ty_ + 74, unit_, font(st, T12), t["panel_text"], raw=True)
        for k in range(2):      # a narrow window has no room for the log meters: the dials still say their scale
            cx = pin + cwid * (k + .5); cy = bridge[1] + 24 + r_ * 1.15
            text(p, cx, cy + 52, fit(scale_words % fmt_rate(hi), f12, cwid - 8), f12, t["panel_text"], "c", raw=True)
            text(p, cx, cy + 68, fit(T_("mark = busiest second"), f12, cwid - 8), f12, t["panel_text"], "c", raw=True)
    if idle:
        p.restore()
        for k in range(2):
            text(p, pin + cwid * (k + .5), bridge[1] + 24 + r_ * 1.15 + 50, T_("Last reading"), font(st, T12, True), t["panel_text"], "c")
    if el < 1.5 or abs(lev.get("Receive", 0) - pos(D.now_down)) > .01:
        _live(p, 33)
    # channels: linear bars, 24 px pitch, value right after the bar
    cy0 = y + ph + 20
    rec((m, cy0 - 4, w - 2 * m, 34), True)
    dw_ = text(p, m, cy0, "Devices", head_font(st, T18, True), t["text"])
    text(p, m + max(100, dw_ + 16), cy0 + 4, "a full bar = the busiest" if beg else "linear scale, busiest = full", font(st, T12), t["muted"])
    devs = D.busy(); vmax = (devs[0]["up"] + devs[0]["down"] or 1) if devs else 1
    hv = min(h, STATE.get("vh") or h)      # the fold: rows are counted to what shows, not to the page's length
    nrows = max(3, min(8, int((hv - cy0 - 56 - 40) // 28))) if not narrow else 4
    if narrow and hv < h + 1 and cy0 + 34 + 4 * 28 + 22 > hv:      # the lead took two lines (fr): one row fewer, the "more" line whole (imp-B-R4-02)
        nrows = max(2, int((hv - cy0 - 34 - 22) // 28))
    nrows = min(nrows, max(3, len(D.devices)))
    if not narrow and len(D.devices) <= 8 and cy0 + 34 + 28 * len(D.devices) <= hv - 6:      # all of them fit: no "1 more" over blank desk (fed-A-R3-01)
        nrows = max(nrows, len(D.devices))
    rt = 28 if narrow and cy0 + 34 + nrows * 28 + 19 > hv else 34      # no room for one row fewer: the rows move up under the heading, the "more" line stays whole
    longest = max((tw_(d["name"], font(st, T14), raw=True) for d in devs[:nrows]), default=0) + 14
    nw_ = 220 if not narrow else max(130, min(220, longest)); bx = m + nw_; bw = w - 2 * m - nw_ - 110      # the names whole, the bar takes the rest (lang-R2-07)
    for i, d in enumerate(devs[:nrows]):
        yy = cy0 + rt + i * pitch; rec((m, yy - 2, w - 2 * m, 26), True)      # a row starts at its own text: the fold's cut line never slices the row above
        if i: hline(p, m, w - m, yy + 9 - pitch / 2 - 1, t["border"], 1)
        text(p, m, yy, fit(d["name"], font(st, T14), nw_ - 12), font(st, T14), t["text"], raw=True)
        fr = (d["up"] + d["down"]) / vmax; segs = 36; sw_ = bw / segs; lit = segs * fr
        if idle: p.save(); p.setOpacity(.4)        # after Stop the lit segments are a photograph too
        for s in range(segs):
            box(p, (bx + s * sw_, yy + 4, sw_ - 3, 10), t["rail"], radius=1)
            if s < lit:      # the last cell is filled as far as the value goes: a sliver is not a whole cell
                box(p, (bx + s * sw_, yy + 4, max(2.0, (sw_ - 3) * min(1.0, lit - s)), 10), t["accent"] if i == 0 else C(t["text"], .45), radius=1)
        if idle: p.restore()
        text(p, bx + bw + 14, yy, fmt_size(d["up"] + d["down"]), num_font(st, T14), t["muted"], raw=True)
    more_line(p, m, cy0 + rt + min(nrows, len(devs)) * pitch + 4, nrows, D, st, t)


def need_studio(w):
    return (16 + 100 + 190 + 20 + 34 + 4 * 28 + 80) if w < 1100 else (32 + 100 + 210 + 20 + 34 + 5 * 28 + 40 + 56)


# ---------------------------------------------------------------- Swiss: grid, one red rule, big figures, a ledger
def swiss(p, D, t, dark, st, w, h):
    m = 64 if w >= 1100 else 24; narrow = w < 1100; ink = t["text"]
    gut = 24 if not narrow else 16; ncol = 12 if not narrow else 4
    col = (w - 2 * m - (ncol - 1) * gut) / ncol; gx = lambda c: m + c * (col + gut)
    cspan = lambda c0, n: gx(c0 + n - 1) + col - gx(c0)
    tm = 28 if not narrow else m      # a short band above the heavy rule (it was a 64 px void)
    hline(p, m, w - m, tm, ink, 2)
    y = tm + 16          # the heavy rule only: column ticks measured nothing, so they went
    hs = 72 if not narrow else 40
    fb = head_font(st, hs, True); v, u = (fmt_rate(D.now_down).rsplit(" ", 1) + [""])[:2]      # dvz-A-R6-07: the figure the plot's head writes
    fu = head_font(st, 24, True)
    nx = gx(0 if narrow else 8)          # title, then the verdict, then the number: the verdict is read first
    if narrow:
        f_s = head_font(st, 24, True)
        text(p, gx(0), y, "Status", font(st, T14), ink); y += 24
        text(p, gx(0), y, fit(D.status(), f_s, w - 2 * m), f_s, ink, raw=True); y += 32
        for ln in wrap(D.detail(), font(st, T14), w - 2 * m, 2):
            text(p, gx(0), y, ln, font(st, T14), ink, raw=True); y += 20
        y += 8
    else:
        text(p, gx(3), y, "Status", font(st, T14), ink)
        ft_ = head_font(st, 30, True)      # the page's title, in the first columns, level with the verdict
        text(p, gx(0), y + 28, fit(T_("Dashboard"), ft_, cspan(0, 3)), ft_, ink, raw=True)
    once = narrow and 0 < (STATE.get("vh") or 0) < 640      # a short window says the download on its chart's head only, and lists more devices (fed-A-R4-02)
    wv = 0
    if not once:
        text(p, nx, y, "Download now", font(st, T14), ink)
        y += 28
        wv = text(p, nx, y, v, fb, ink, raw=True)
        text(p, nx + wv + 8, y + QFontMetricsF(fb).ascent() - QFontMetricsF(fu).ascent(), u, fu, ink, raw=True)
    if once:
        y -= 8
    elif narrow:
        y += QFontMetricsF(fb).height() + 8
    else:
        fs = head_font(st, 24, True); sw_ = cspan(3, 5) - gut
        text(p, gx(3), y, fit(D.status(), fs, sw_), fs, ink, raw=True)
        yy = y + 36
        said_ = [a["text"] for a in D.warn[:4]] or [D.detail()]
        for s in said_ + ([T_("%d more") % (len(D.warn) - 4)] if len(D.warn) > 4 else []):
            for ln in wrap(s, font(st, T14), sw_, 2):
                text(p, gx(3), yy, ln, font(st, T14), ink, raw=True); yy += 20
        y = max(y + QFontMetricsF(fb).height() + 8, yy + 6)
    hline(p, m, w - m, y + 3, t["border"], 1); box(p, (nx, y + 1, wv, 3), ink); y += 28     # a grey hair rule across, a black rule under the big figure: red stays for the action
    # small multiples: ONE shared scale, so the upload really is small
    series = (("Download", D.dn_mean, D.now_down, 2, False), ("Upload", D.up_mean, D.now_up, 2, False), (pk_stat(D)[0], D.pk_mean, D.now_pk, 2, False))     # rates: one stroke (2 px, solid); the scale caption says what differs
    sh_ = max(96, min(max(360, int(cspan(0, 4) * .95)), int(h - y - 28 - 58 - 380))) if not narrow else (34 if once else 40)      # a tall window's room goes to the plots (sizes-17)
    vm = nice_top(max(D.dn_mean + [1]) * 1.1); vp = math.ceil(nice_top(max(D.pk_mean + [1]) * 1.1))     # each plot fills its own printed top
    pad_ = 58 if not narrow or STATE.get("beginner") else 44      # a caption on its own line stays clear of the next rule (dvz-A-R2-07, uxp-A-R3-01)
    rec((m, y - 8, w - 2 * m, 28 + sh_ + pad_), True)       # the small multiples move as one
    span = 4 if not narrow else 2
    for i, (lab, vals, now, lw, dsh) in enumerate(series):
        if narrow and i == 2: break
        x0 = gx(i * span); x1 = x0 + cspan(i * span, span - (0 if narrow else 0)); sc = vp if i == 2 else (nice_top(max(vals + [1]) * 1.1) if i == 1 else vm)
        text(p, x0, y, lab, font(st, T14, True), ink)
        text(p, x1, y, fmt_rate(now) if i < 2 else pk_stat(D)[1], num_font(st, T14), ink, "r", raw=True)
        pts = [(D.X(x0, x1 - x0, k), y + 28 + sh_ - min(vv, sc) / sc * sh_) for k, vv in enumerate(vals)]
        p.strokePath(trace(pts, D, D.sw(x1 - x0), linear=True), pen(ink, lw, DASH if dsh else None)); hline(p, x0, x1, y + 28 + sh_, ink, 2)
        if i == 2 and STATE.get("beginner") and D.pk_mean:      # "as usual" against what: the usual value, drawn and named (dvz-A-R5-01)
            yu = y + 28 + sh_ - min(sorted(D.pk_mean)[len(D.pk_mean) // 2], sc) / sc * sh_
            hline(p, x0, x1, yu, ink, 1, .7, [4, 3])
            fu_ = font(st, T12); kx_ = x0 + tw_(lab, font(st, T14, True)) + 16      # dvz-A-R6-02: its key, by the head: on the plot it cut the line
            if kx_ + 24 + tw_("usual", fu_) + tw_(pk_stat(D)[1], num_font(st, T14), True) + 8 <= x1:
                hline(p, kx_, kx_ + 18, y + 9, ink, 1, .7, [4, 3])
                text(p, kx_ + 24, y + 1, "usual", fu_, ink)
        hover_plot(p, D, t, st, (x0, y + 28, x1 - x0, sh_), [(lab, vals, (fmt_rate if i < 2 else (lambda v: str(int(v)))), ink, y + 28 + sh_, sh_ / sc)])
        f12 = font(st, T12); sl_ = D.span_label()
        text(p, x0, y + 34 + sh_, sl_, f12, t["muted"])
        if i == 2:      # packets: the scale carries its unit; a Beginner has no packet scale at all
            cap = "" if STATE.get("beginner") else T_("top %d pkt/s") % int(sc)
        else:
            cap = up_cap(sc) if i == 1 else T_("top %s") % fmt_axis(sc)
            if tw_(cap, font(st, T12), True) > x1 - x0:      # longer than its column (fr at 1024): the short form
                cap = T_("top %s") % fmt_axis(sc)
        if cap:
            if tw_(sl_, f12) + tw_(cap, f12, True) + 14 > x1 - x0:      # too long for the line it shares: its own line, left aligned
                text(p, x0, y + 52 + sh_, cap, f12, t["muted"], raw=True)
            else:
                text(p, x1, y + 34 + sh_, cap, f12, t["muted"], "r", raw=True)
    y += 28 + sh_ + pad_
    # ledger: Devices / Protocols / Events in three columns
    lc = 3 if not narrow else 1; lspan = 4 if not narrow else 4
    for c in range(lc):
        x0 = gx(c * lspan); wd = cspan(c * lspan, lspan)
        if narrow:
            wd = w - 2 * m          # one column, as wide as the headline and the page rule above it: one right edge
        title = (T_("Devices"), T_("Protocols"), T_("Events"))[c]
        hline(p, x0, x0 + wd, y, ink, 2); text(p, x0, y + 8, title, font(st, T14, True), ink, raw=True)
        n = max(2 if narrow else 3, min(5, int((min(h, STATE.get("vh") or h) - y - 56 - 40 - 20) // 48)))      # one 48 px row pitch in every column: the fold cuts between rows; 20 px for "N more"
        if c == 0:
            RP = 44 if narrow else 48
            ry = y + (30 if narrow else 40)
            vfit = min(h, STATE.get("vh") or h) - 4 - ry        # the rows that fit, and the "N more" line that names the rest must fit too: else drop a row
            nd = min(len(D.devices), max(1, int(vfit // RP)))      # every device that fits: rows are never withheld beside empty page
            if len(D.devices) > nd:
                nd = min(nd, max(1, int((vfit - 18) // RP)))
            rec((m, y - 4, w - 2 * m, ry - y + 4 + (RP - 4 if nd else 0)), True)      # the heading never stays without its first row
            for i in range(nd):
                rec((m, ry + i * RP - 4, w - 2 * m, RP), True)
            rec((m, ry + nd * RP - 4, w - 2 * m, 18), True) if len(D.devices) > nd else None
            for i in range(nd):      # the same hair rules as the two tables beside it
                hline(p, x0, x0 + wd, ry + i * RP - 4, ink, 1, .35)
            dev_rows(p, x0, ry, wd, D, st, t, nd, RP, bar=False, colour=ink)
            more_line(p, x0, ry + nd * RP - 4, nd, D, st, t)      # the rest is named, never silently cut
        elif c == 1:
            for i, (nm, b) in enumerate(D.protocols[:n]):
                yy = y + 40 + i * 48; hline(p, x0, x0 + wd, yy - 4, ink, 1, .35)
                text(p, x0, yy + 2, nm, font(st, T14, True), ink, raw=True); text(p, x0 + wd, yy + 2, fmt_size(b), num_font(st, T14), ink, "r", raw=True)
        else:
            for i, a in enumerate(D.alerts[:n]):
                yy = y + 40 + i * 48; hline(p, x0, x0 + wd, yy - 4, ink, 1, .35)
                tm = time.strftime("%H:%M", time.localtime(a["when"])) if a.get("when") else ""
                tx_ = x0 + (tw_(tm, num_font(st, T14), True) + 10 if tm else 0)
                if tm:
                    text(p, x0, yy + 2, tm, num_font(st, T14), t["muted"], raw=True)
                text(p, tx_, yy + 2, fit(a["text"], font(st, T14), wd - (tx_ - x0)), font(st, T14), ink, raw=True)
        if narrow and c == 0: break


def need_swiss(w):
    return (24 + 220 + 234 + 40 + 3 * 34 + 100 + 40) if w < 1100 else (28 + 200 + 130 + 58 + 40 + 4 * 48 + 56)


# ---------------------------------------------------------------- Root: tmux panes, monospace everything
def _braille(vals, top, cols_n, rows_n):
    """vals: 2 per column (None = no data yet); returns rows of braille glyphs, bottom-up fill."""
    grid = [[0] * cols_n for _ in range(rows_n)]
    for i, v in enumerate(vals[:cols_n * 2]):
        if v is None:
            continue
        cx, dx = divmod(i, 2)
        for k in range(max(1 if v else 0, int(round(min(v, top) / max(top, 1) * rows_n * 4)))):
            r = rows_n - 1 - k // 4; dy = k % 4
            grid[r][cx] |= ((0x40, 0x04, 0x02, 0x01) if dx == 0 else (0x80, 0x20, 0x10, 0x08))[dy]
    return ["".join(chr(0x2800 + b) for b in row) for row in grid]


def _samples(series, D, n2):
    out = []
    for i in range(n2):
        b = int(i * D.slots / n2) - (D.slots - D.nb)
        out.append(series[b] if 0 <= b < len(series) else None)
    return out


def _meter(frac, n):
    k = max(0, min(n, int(round(frac * n))))
    return "[" + "|" * k + " " * (n - k) + "]"


def _root_cols(h_dn, h_up):
    return max(11, len(h_dn) + 2), max(10, len(h_up) + 2)


def _root_name_need(D, beg):
    """Characters the longest name of the devices box takes, its "new" mark included."""
    return max([10] + [len(d["name"]) + ((len(T_("new") if beg else "[new]") + 1) if d.get("unnamed") else 0) for d in D.busy()]) + 1


def root(p, D, t, dark, st, w, h):
    narrow = w < 1100
    f = font(st, 14, role="mono"); fb = font(st, 14, True, role="mono"); fm = QFontMetricsF(f)
    ch = fm.horizontalAdvance("M"); lh = 20; ink = t["text"]; red = t["accent"]; dim = t["muted"]; tx = t["s2"]
    L = 16; R_ = w - 16; TOP = 28; gap = 16; cwid = R_ - L
    cursor = "█" if (int(time.monotonic() * 2) % 2 == 0 and not reduced_motion()) else " "
    elt, now = _clock()
    # ---- the htop strip: three live meters and the counts, always one screen
    tot_pk = max(max(D.pk_mean + [1]), 1)
    beg = bool(STATE.get("beginner"))       # Beginner: plain words, no terminal labels, no scale or window figures
    line = D.status()
    hf = font(st, 18, True, role="mono")      # the verdict is the page's one large line; its mark says the state
    mark_, mcol = ("!!", t["warn"]) if D.level in ("warn", "danger") else ("ok", t["good"]) if D.level == "ok" else ("--", dim)
    mx_ = L + QFontMetricsF(hf).horizontalAdvance(mark_ + " ")
    short = narrow and 0 < (STATE.get("vh") or 0) < 340      # the minimum window: the head closes up so the graph is on the first screen
    if short:
        TOP = 22
    items = []       # every item the headline counts, named (never one of three): inline when it all fits, else on lines of its own below
    if D.warn and D.head_n <= 1 and tw_(L_(line, D.warn[0]["text"]), hf, True) <= R_ - mx_ - 24:
        line = L_(line, D.warn[0]["text"])
    elif D.warn or (D.level in ("warn", "danger") and D.detail()):
        items = wrap(D.detail(), f, cwid - 24 - 3 * ch, 2)      # whole: a finding cut with "…" hides what it is (sizes-R5-07)
    nshow = len(line) if reduced_motion() else min(len(line), int(elt / min(.025, .5 / max(len(line), 1))))   # typed in half a second at most
    text(p, L, TOP - 4, mark_, hf, mcol, raw=True)
    text(p, mx_, TOP - 4, fit(line[:nshow], hf, R_ - mx_ - 24) + (cursor if nshow >= len(line) and not D.warn else ""), hf, ink, raw=True)      # no blinking caret on a headline that names a problem
    if nshow < len(line): _live(p, 33)
    for i_, ln_ in enumerate(items):
        text(p, L + 3 * ch, TOP + 24 + i_ * 20 - 2, ln_, f, ink, raw=True)
        if i_ == 0 and not beg: text(p, L, TOP + 22, "->", f, dim, raw=True)
    TOP += 20 * len(items) + (4 if items else 0)
    mw_ = max(8, min(26, int((cwid / (1 if narrow else 3) - 26 * ch) / ch)))
    sy = TOP + (26 if short else 36)
    w_dn, w_up, w_pk = (T_("Download").lower(), T_("Upload").lower(), T_("Packets").lower() if beg else T_("pkts"))
    up_top = nice(max(D.up_mean + [1]) * 1.1)     # upload's own scale, the one the graph below states; every meter prints what a full bar is
    mets = ((w_dn, D.now_down / max(D.top, 1), fmt_rate(D.now_down) + "  /" + fmt_rate(D.top), ink),
            (w_up, D.now_up / max(up_top, 1), fmt_rate(D.now_up) + "  /" + fmt_rate(up_top), tx),
            (w_pk, D.now_pk / tot_pk, (T_("%d packets/s") % D.now_pk + "  /" + T_("%d packets/s") % tot_pk) if not STATE.get("beginner") else pk_word(D), ink))
    lw_ = max(6, max(len(m[0]) for m in mets) + 1)     # the label column fits the longest word (fr: réception)
    mw_ = max(8, mw_ - (lw_ - 6))
    room_ = cwid / (1 if narrow else 3)      # name, [bar], value and scale stay inside their own third: the bar takes what is left
    said_ = 0 if D.live else len(T_("last:")) + 1
    mw_ = max(6, min(mw_, int(room_ / ch) - lw_ - 5 - said_ - max(len(m[2]) for m in mets)))
    if beg:      # Beginner: one plain sentence, no meters, no scale
        text(p, L, sy, fit(L_(T_("Speed right now"), " " + T_("Download") + " " + fmt_rate(D.now_down) + "   " + T_("Upload") + " " + fmt_rate(D.now_up)), fb, cwid), fb, ink, raw=True)
        mets = ()
    for i, (nm, fr, val, col) in enumerate(mets):
        x = L + (0 if narrow else i * cwid / 3); y = sy + (i * lh if narrow else 0)
        text(p, x, y, nm, fb, dim, raw=True)
        if not D.live:      # an empty meter and the past tense: nothing flows now
            fr, val = 0, T_("last:") + " " + val
        text(p, x + lw_ * ch, y, _meter(fr, mw_), f, idle_tint(col, t), raw=True)      # the scale is the meter's own: nothing to be warned of near its end
        text(p, x + (lw_ + 1 + mw_ + 2) * ch, y, val, f, ink, raw=True)
    sy2 = sy + (lh if beg else 3 * lh if narrow else lh)
    act = D.active()
    cnt_line = ("%d %s, %d %s   %s" % (len(D.devices), T_("devices"), act, D.act_word(), D.things_txt())) if beg else \
        ("%d %s, %d %s   %s %s   %s %s" % (len(D.devices), T_("devices"), act, D.act_word(), T_("alerts"), D.alert_txt,
                                          T_("window"), fmt_duration(D.axis_s)))      # the scale: on the meter and the axis, not a third time
    if short and (STATE.get("vh") or 0) - 6 - (sy2 + 28) < _ROOT_COMPACT:
        sy2 -= 20      # the minimum window under a two-line head: the count line gives way, or the graph leaves the screen
    else:
        text(p, L, sy2, cnt_line + ("" if D.live else "   [" + D.stale + "]"), f, dim, raw=True)
    hline(p, L, R_, sy2 + (21 if short else 24), t["border"], 1, dash=[2, 3])
    PY = sy2 + (28 if short else 36)
    foot = 56 if narrow else 22      # wide: the panels run down to the buttons, no empty band above them
    avail = h - PY - foot
    if narrow:
        fl = cwid; hb = 200
        ha = _root_ha(PY)
        dh = 240
        vh_ = STATE.get("vh") or 0
        if vh_ and PY + ha + gap + 112 > vh_ - 6:      # fed-C-R5-01: the first screen names who is using the network
            for n_ in (3, 2):      # a shorter graph over the devices box, cut to the top three (or two) and its "more" line
                if vh_ - 6 - PY - gap - (72 + 20 * n_) >= _ROOT_COMPACT:
                    dh = 72 + 20 * n_; ha = vh_ - 6 - PY - gap - dh
                    break
        tr_ = (L, PY, cwid, ha); dv = (L, PY + ha + gap, cwid, dh); ev = (L, PY + ha + dh + 2 * gap, cwid, 200); pr_ = (L, PY + ha + dh + 200 + 3 * gap, cwid, 220)
    else:
        fl = int((cwid - gap) * .56)
        h_dn_, h_up_ = T_("Download").upper(), T_("Upload").upper()      # the devices box takes width from the graph before it cuts a name
        need_dv = int(sum(_root_cols(h_dn_, h_up_)) + _root_name_need(D, beg) + 7 + 7) + 1
        fl = int(max((cwid - gap) * .4, min(fl, cwid - gap - (need_dv * ch + 28)))); hb = int(max(170, min(320, (avail - STATE.get("xs", 0)) * .38)))
        ha = max(210, avail - hb - gap)
        tr_ = (L, PY, fl, ha); dv = (L + fl + gap, PY, cwid - fl - gap, ha)
        ev = (L, PY + ha + gap, fl, hb); pr_ = (L + fl + gap, PY + ha + gap, cwid - fl - gap, hb)
    def pane(r, title):
        paint_card(p, r, st, t, title, dark=dark)
    if beg:
        pane(tr_, T_("Speed")); pane(dv, T_("Busiest devices")); pane(ev, T_("What happened")); pane(pr_, T_("Kinds of traffic"))
    else:
        pane(tr_, T_("traffic") + "  " + w_dn + " / " + w_up if _root_tx_shown(tr_[3], w, lh) else T_("traffic") + "  " + w_dn); pane(dv, T_("devices")); pane(ev, T_("events")); pane(pr_, T_("protocols"))
    # ---- traffic: rx graph (text ink), tx graph (green) under it, one shared scale
    x0, y0 = tr_[0] + 14, tr_[1] + 16
    lbw0 = max(6, len(w_dn) + 1) if beg else 6
    cols_n = max(10, int((tr_[2] - 28 - lbw0 * ch) / ch)); n2 = cols_n * 2
    compact = narrow and tr_[3] < 220
    # dvz-C-R6-01: every series the title names is drawn: a short panel gives the upload two of its rows, with its own scale
    tx_rows = (2 if tr_[3] >= 16 + 2 * 17 + 8 + 2 * 17 + 2 + lh else 0) if compact else 3
    rows_n = max(2, min(4 if tx_rows else (4 if tr_[3] >= 106 else 3), int((tr_[3] - 16 - 2 - lh - (tx_rows * 17 + 8 if tx_rows else 0)) // 17))) if compact \
        else max(4, min(24, int((tr_[3] - 16 - 2 * 14 - tx_rows * 17 - 3 * lh - 14) // 17)))
    fbr = font(st, 14, families=["Cascadia Mono", "DejaVu Sans Mono", "Segoe UI Symbol", "Consolas", "monospace"])
    lbw = max(6, len(w_dn) + 1) if beg else 6
    gx0 = x0 + lbw * ch; gy = y0
    dtop = min(D.top, nice(max(D.dn_mean + [1]) * 1.1))      # the graph fills its own panel: scaled to what it shows, and said so
    text(p, x0, gy, fmt_axis(dtop), f, dim, raw=True); text(p, x0, gy + (rows_n - 1) * 17, w_dn, f, dim, raw=True)
    for r_, s_ in enumerate(_braille(_samples(D.dn_mean, D, n2), dtop, cols_n, rows_n)):
        text(p, gx0, gy + r_ * 17, s_, fbr, idle_tint(ink, t), raw=True)
    txtop = nice(max(D.up_mean + [1]) * 1.1)
    if not tx_rows:
        yb = gy + rows_n * 17 + lh
    else:
        ty = gy + rows_n * 17 + 8
        hline(p, x0, tr_[0] + tr_[2] - 14, ty - 4, t["border"], 1, dash=[1, 3])
        text(p, x0, ty + (tx_rows - 1) * 17, w_up, f, dim, raw=True)
        text(p, x0, ty, fmt_axis(txtop), f, dim, raw=True)      # upload is on its own scale: said on its own rows
        for r_, s_ in enumerate(_braille(_samples(D.up_mean, D, n2), txtop, cols_n, tx_rows)):
            text(p, gx0, ty + r_ * 17, s_, fbr, idle_tint(tx, t), raw=True)
        yb = ty + tx_rows * 17 + 2 + lh
    text(p, gx0, yb - lh, "-" + fmt_duration(D.axis_s), f, dim, raw=True); text(p, gx0 + cols_n * ch, yb - lh, T_("now"), f, dim, "r", raw=True)
    if compact:      # the graph says what a column is, between the two ends of its own axis
        every = T_("1 bar = 5 s" if beg else "1 column = 5 s")
        if tw_(every, f, True) + tw_("-" + fmt_duration(D.axis_s), f, True) + tw_(T_("now"), f, True) + 4 * ch < cols_n * ch:
            text(p, gx0 + cols_n * ch / 2, yb - lh, every, f, dim, "c", raw=True)
    busiest = L_(T_("Busiest second"), fmt_rate(D.max))      # the busiest single second (the graph shows 5 s means); the speeds now are in the head
    if not compact or yb + lh <= tr_[1] + tr_[3] - 4:
        text(p, x0, yb, fit(busiest, f, tr_[2] - 28), f, ink, raw=True)
    if not compact:
        text(p, x0, yb + lh, T_("Each bar = 5 seconds" if beg else "Each column = 5 seconds"), f, dim, raw=True)
    # ---- devices: an iftop table: name, rx, tx, share
    vsum = max(sum(d["up"] + d["down"] for d in D.busy()), 1)
    h_dn, h_up = T_("Download").upper(), T_("Upload").upper()
    cw_dn, cw_up = _root_cols(h_dn, h_up)
    inner = int((dv[2] - 28) / ch); need_n = _root_name_need(D, beg)
    bw = max(7, min(11, inner - need_n - cw_dn - cw_up - 7))      # the share bar shortens (to five cells) before a name is cut
    nw_ = max(10, inner - cw_dn - cw_up - bw - 7)      # a figure column holds its head (fr: TÉLÉCHARGEMENT); the figure ends inside the panel
    text(p, dv[0] + 14, dv[1] + 16, "%-*s%*s%*s  %s" % (nw_, T_("NAME"), cw_dn, h_dn, cw_up, h_up, T_("SHARE")), f, dim, raw=True)
    nrows = int((dv[3] - 58) // lh)
    busy = D.busy()
    for i, d in enumerate(busy[:nrows]):
        y = dv[1] + 16 + (i + 1) * lh + 4
        new = "!" if d.get("unnamed") else ""
        text(p, dv[0] + 14, y, fit(d["name"], f, (nw_ - (6 if new else 1)) * ch), f, ink, raw=True)
        if new: text(p, dv[0] + 14 + (nw_ - 6) * ch, y, T_("new") if beg else "[new]", f, t["warn"], raw=True)
        text(p, dv[0] + 14 + (nw_ + cw_dn) * ch, y, fmt_size(d["down"]), f, ink, "r", raw=True)
        text(p, dv[0] + 14 + (nw_ + cw_dn + cw_up) * ch, y, fmt_size(d["up"]), f, tx, "r", raw=True)
        tot = d["up"] + d["down"]; pc = 100 * tot / vsum; n = int(round(tot / vsum * (bw - 2)))
        text(p, dv[0] + 14 + (nw_ + cw_dn + cw_up) * ch + 2 * ch, y, "[" + "#" * n + " " * (bw - 2 - n) + "]", f, idle_tint(ink, t), raw=True)
        text(p, dv[0] + 14 + (nw_ + cw_dn + cw_up + 2 + bw + 5) * ch, y, "%d%%" % round(pc) if not tot or pc >= .5 else "<1%", f, dim, "r", raw=True)
    rest = len(busy) - nrows
    yy = dv[1] + dv[3] - lh - 8
    if rest > 0:      # (with every row shown, the head's line already has the count)
        text(p, dv[0] + 14, yy, T_("%d more on the Devices page") % rest, f, dim, raw=True)
    # ---- events: a journal, loud only when it is news
    nev = int((ev[3] - 40) // lh)
    if not D.alerts:
        text(p, ev[0] + 14, ev[1] + 20, "-- " + T_("No events") + " --", f, dim, raw=True)
    for i, a in enumerate(D.alerts[:nev]):
        warn = a["sev"] != "INFO"; bad = a["sev"] == "DANGER"
        y = ev[1] + 20 + i * lh
        text(p, ev[0] + 14, y, "%02d" % (i + 1), f, dim, raw=True)
        if bad:      # danger: an inverse red block with its word; a warning stays amber
            box(p, (ev[0] + 14 + 4 * ch - 2, y - 1, 2 * ch + 4, lh - 2), red)
        text(p, ev[0] + 14 + 4 * ch, y, "!!" if bad else "!" if warn else "·", fb if warn else f, t["on_accent"] if bad else t["warn"] if warn else dim, raw=True)
        text(p, ev[0] + 14 + 7 * ch, y, fit(a["text"], f, ev[2] - 28 - 7 * ch), f, ink, raw=True)
    if len(D.alerts) > nev > 0:
        text(p, ev[0] + 14, ev[1] + ev[3] - lh - 4, "-- %s --" % (T_("%d more") % (len(D.alerts) - nev)), f, dim, raw=True)
    # ---- protocols: name, bar, size, share
    ptot = max(sum(b for _n, b in D.protocols), 1)
    pin = int((pr_[2] - 28) / ch)
    nc = max([7] + [len(n_) for n_, _b in D.protocols]); nc = min(nc, max(7, pin - 10 - 16))     # the name column holds a beginner's long names whole
    pb = max(6, pin - (nc + 1) - 11 - 5)
    for i, (n_, b) in enumerate(D.protocols[:int((pr_[3] - 40) // lh)]):
        y = pr_[1] + 20 + i * lh; k = int(round(b / ptot * (pb - 2)))      # the bar is the share printed beside it
        text(p, pr_[0] + 14, y, fit(n_, f, nc * ch), f, ink, raw=True)
        text(p, pr_[0] + 14 + (nc + 1) * ch, y, "[" + "#" * k + " " * (pb - 2 - k) + "]", f, idle_tint(ink, t), raw=True)
        text(p, pr_[0] + pr_[2] - 14 - 5 * ch, y, fmt_size(b), f, ink, "r", raw=True)
        text(p, pr_[0] + pr_[2] - 14, y, "%d%%" % round(100 * b / ptot) if not b or 100 * b / ptot >= .5 else "<1%", f, dim, "r", raw=True)


def _root_tx_shown(ha, w, lh):
    """The narrow short traffic panel has no room for the upload graph below this height."""
    return not (w < 1100 and ha < 220) or ha >= 16 + 2 * 17 + 8 + 2 * 17 + 2 + lh


def _root_ha(PY):
    """Narrow Root: the traffic pane ends exactly at the fold (never a pane cut in half, never a gap under it)."""
    vh = STATE.get("vh") or 0
    if vh and _ROOT_COMPACT <= vh - 6 - PY < 220:      # sizes-R4-02: a short window keeps a smaller graph, never a hole
        return int(vh - 6 - PY)
    return int(max(220, min(380, vh - 6 - PY))) if vh else 300


_ROOT_COMPACT = 89      # three rows of graph and its axis (from 106 four rows, from 126 the busiest second under them)


def need_root(w):
    return (28 + 36 + 3 * 20 + 36 + 40 + _root_ha(150) + 240 + 200 + 220 + 4 * 16 + 56) if w < 1100 else (28 + 36 + 20 + 36 + 40 + 210 + 16 + 170 + 22)


# ---------------------------------------------------------------- Phosphor: one beam, one rotating readout
def _narrow_fill(y0, a0, b_max, b_min, a_grow, gap=16, foot=6, shrink=36):
    """Narrow (under 1100 px) pages stack their cards, and the first screen must end on a whole card: the first card (a0 tall,
    growing by up to a_grow) and the second (up to b_max, at least b_min) take exactly what is left above the fold, so no
    dead band opens under them. Returns (first, second); with no viewport known, the natural sizes."""
    vh = STATE.get("vh") or 0
    if not vh:
        return a0, b_max
    free = vh - foot - y0 - gap - a0 - b_min
    if free <= 0:
        if free >= -shrink:          # a little short: the first card gives up the difference so the second is still whole
            return a0 + free, b_min
        return a0, b_max
    grow = min(a_grow, free // 2)
    a = a0 + grow
    return a, int(min(b_max, vh - foot - y0 - a - gap))


def _blocks(frac, n, full="█", empty="░"):
    k = max(0, min(n, int(round(frac * n))))
    return full * k + empty * (n - k)


def phosphor(p, D, t, dark, st, w, h):
    m = _gm(w); narrow = w < 1100; ink, dim = t["text"], t["muted"]
    f = font(st, T14); fm = font(st, T14, role="mono"); fs = font(st, FLOOR)
    elt, now = _clock()
    beg = bool(STATE.get("beginner"))      # Beginner: a sentence, no prompt, no cursor, no capitals
    head = D.status() if beg else "> " + D.status().upper() + ("_" if (int(now * 2) % 2 == 0 or reduced_motion()) else " ")
    hf = font(st, 24 if not narrow else 18)
    text(p, m, m - 4, fit(head, hf, w - 2 * m), hf, ink, raw=True)
    yy = m + 34
    for ln in wrap(D.detail(), f, w - 2 * m, 2):     # the reasons are the point of the screen: wrap, never elide
        text(p, m, yy, ln, f, dim, raw=True); yy += 20
    gy = yy + 18; gap = 16; foot = 56 if narrow else 26      # wide: the panels run down to the end of the page, no void above the buttons
    avail = h - gy - foot
    if narrow:
        sch, dvh = _narrow_fill(gy, 190, 232, 130, 110)       # the scope and the device list share what is left of the first screen
        sc = (m, gy, w - 2 * m, sch); dv = (m, gy + sch + gap, w - 2 * m, dvh)
        ro = (m, dv[1] + dvh + gap, w - 2 * m, 262); sp = (m, ro[1] + 262 + gap, w - 2 * m, 190)
    else:
        hb = int(max(130, min(max(190, 46 + 22 * min(8, len(D.devices))), avail - STATE.get("xs", 0) - 190 - gap))); ha = max(190, avail - hb - gap)      # the devices panel shows all 7 rows; the scope takes the rest (and any growth)
        lw = int((w - 2 * m - gap) * .64)
        sc = (m, gy, lw, ha); ro = (m + lw + gap, gy, w - 2 * m - lw - gap, ha)
        dv = (m, gy + ha + gap, lw, hb); sp = (m + lw + gap, gy + ha + gap, w - 2 * m - lw - gap, hb)
    for r_, ttl in (((sc, T_("Speed")), (ro, T_("Right now")), (dv, T_("Busiest devices")), (sp, T_("Kinds of traffic"))) if beg else
                    ((sc, T_("scope")), (ro, T_("readout")), (dv, T_("devices")), (sp, T_("protocols")))):
        paint_card(p, r_, st, t, ttl, dark=dark)
    # ---- scope: the beam, one scale, a persistence glow under the trace (static, never flickering)
    sx, sy, sw, sh = sc[0] + 84, sc[1] + 34, sc[2] - 84 - 16, sc[3] - 34 - 58
    box(p, (sx, sy, sw, sh), t["screen"], t["border"], 1)
    for k in range(1, 10): vline(p, sx + sw * k / 10, sy, sy + sh, dim, 1, .5, [1, 5])
    for k in range(1, 4): hline(p, sx, sx + sw, sy + sh * k / 4, dim, 1, .5, [1, 5])
    for v, yv in ((1.0, sy), (.5, sy + sh / 2 - 8), (0.0, sy + sh - 22)):
        text(p, sx - 8, yv, fmt_axis(D.top * v) if v else "0", fs, dim, "r", raw=True)
    pts = [(D.X(sx, sw, i), sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.dn_mean)]
    tr = trace(pts, D, D.sw(sw), linear=True, step=True)
    g1 = idle_tint(t["s1"], t); g2 = idle_tint(t["s2"], t)
    p.save(); p.setClipRect(QRectF(sx, sy, sw, sh), Qt.IntersectClip)      # the beam stays inside the screen: never out over the axis numbers
    p.strokePath(tr, pen(g1, 9, a=.10)); p.strokePath(tr, pen(g1, 5, a=.20)); p.strokePath(tr, pen(g1, 2))
    ups = [(D.X(sx, sw, i), sy + sh - min(v, D.top) / D.top * sh) for i, v in enumerate(D.up_mean)]
    p.strokePath(trace(ups, D, D.sw(sw), linear=True, step=True), pen(g2, 1.5, DASH))
    p.restore()
    hover_plot(p, D, t, st, (sx, sy, sw, sh), [("Download", D.dn_mean, fmt_rate, t["s1"], sy + sh, sh / D.top), ("Upload", D.up_mean, fmt_rate, t["s2"], sy + sh, sh / D.top)])
    for k, lab in ((0, _ago(D.axis_s)), (1, _ago(D.axis_s / 2)), (2, T_("now"))):
        text(p, sx + sw * k / 2, sy + sh + 4, lab, fs, dim, "l" if k == 0 else "c" if k == 1 else "r", raw=True)
    if STATE.get("beginner"):
        text(p, sc[0] + 16, sc[1] + sc[3] - 26, T_("Solid line: download. Dashed line: upload."), fs, dim, raw=True)
    else:
        key_ = T_("SOLID = DOWNLOAD · DASHED = UPLOAD"); step_ = T_("one step = 5 s")      # dvz-C-R6-06: what a step is
        if tw_(key_ + "   ·   " + step_.upper(), fs, True) <= sc[2] - 48 - tw_(T_("FULL SCALE") + " " + fmt_rate(D.top), fs, True):
            text(p, sc[0] + 16, sc[1] + sc[3] - 26, key_ + "   ·   " + step_.upper(), fs, dim, raw=True)
        else:      # a narrow scope: two lines
            text(p, sc[0] + 16, sc[1] + sc[3] - 40, key_, fs, dim, raw=True)
            text(p, sc[0] + 16, sc[1] + sc[3] - 24, step_.upper(), fs, dim, raw=True)
        text(p, sc[0] + sc[2] - 16, sc[1] + sc[3] - 26, T_("FULL SCALE") + " " + fmt_rate(D.top), fs, dim, "r", raw=True)
    # ---- readout: all four meters at once; the one being read out (moves every 5 s) is bright, the rest dim. Speeds share ONE full scale (the
    # scope's, so equal bars mean equal speeds); packets per second are another unit and say their own.
    mets = ((T_("Download").upper() if D.live else T_("LAST DOWNLOAD"), D.now_down, fmt_rate(D.now_down), max(D.top, 1)), (T_("Upload").upper() if D.live else T_("LAST UPLOAD"), D.now_up, fmt_rate(D.now_up), max(D.top, 1)),
            (T_("BUSIEST SECOND"), D.max, fmt_rate(D.max), max(D.top, 1)), (T_("Packets per second") if beg else T_("PACKETS / S"), D.now_pk, str(D.now_pk), max(max(D.pk_mean + [1]), 1)))
    if beg: mets = (mets[0], mets[1], (T_("Fastest moment"),) + mets[2][1:], mets[3])
    idx = 0 if reduced_motion() or not D.live else int(now / 5) % 4
    STATE["ph_groups"] = []
    bw_ = QFontMetricsF(fm).horizontalAdvance("█") or 8
    full = (fmt_rate(mets[0][3]), T_("%d packets/s") % mets[3][3])
    note = (T_("A full bar means %s, or %s") if beg else T_("full bar = %s or %s")) % tuple(full)     # said once, at the panel's foot
    lh_ = QFontMetricsF(fm).height(); bh_ = QFontMetricsF(font(st, 24)).height()
    cap_h = bh_ + lh_ + 20 + 32      # a group and at most 32 px of air after it: a tall panel does not scatter the readings (fed-C-R4-02)
    rh = min(cap_h, (ro[3] - 28 - 22) / len(mets))
    drop = rh < lh_ + bh_ + 4          # no room for four groups with a gap: the busiest second (a figure with no meter) goes
    if drop:
        mets, idx_ = mets[:2] + mets[3:], {0: 0, 1: 1, 2: 1, 3: 2}
        idx = idx_[idx]; rh = min(cap_h, (ro[3] - 28 - 22) / len(mets))
    under = rh >= 24 + bh_ + lh_ + 10      # tall enough: each bar runs the panel's width under its value, 10 px clear of the next group
    big = rh >= 17 + bh_ + 10      # else a smaller figure, so that the gap between groups stays larger than the gap inside one
    for i, (lab, v, val, mx) in enumerate(mets):
        y = ro[1] + 24 + i * rh
        if beg and lab.isupper(): lab = lab.capitalize()
        up_ = lab == mets[1][0]
        col = idle_tint(t["s2"] if up_ else t["s1"], t)
        text(p, ro[0] + 14, y, lab, fm, ink if i == idx or beg else dim, raw=True)
        text(p, ro[0] + 14, y + 16 if not under else y + 20, val, font(st, 24 if big or under else 18), t["s2"] if up_ else t["s1"], raw=True)
        cells = max(8, int((ro[2] - 28) / bw_)) if under else max(8, int((ro[2] - 28) / bw_ * .5))
        frac = v / mx      # a bar's length is its value: a trace of traffic is a 2 px tick, never a floor of 6 %
        if len(mets) == 4 and i == 2:      # the busiest single second is a figure: against the averaged columns' scale its bar was always full
            continue
        yb = y + 20 + bh_ - 2 if under else y + 21
        bar_ = _blocks(frac, cells)
        if under: text(p, ro[0] + 14, yb, bar_, fm, col, raw=True)
        else: text(p, ro[0] + ro[2] - 14, yb, bar_, fm, col, "r", raw=True)
        if v > 0 and frac * cells < 1:
            bx_ = ro[0] + 14 if under else ro[0] + ro[2] - 14 - QFontMetricsF(fm).horizontalAdvance(bar_)
            p.fillRect(QRectF(bx_, yb + 2, 2, lh_ - 4), C(col))
        if v > mx * 1.001:      # a clipped bar says so beside its own label
            text(p, ro[0] + ro[2] - 14, y + 2, T_("off scale"), fs, dim, "r", raw=True)
        STATE.setdefault("ph_groups", []).append((y, yb + lh_ if under else y + 16 + QFontMetricsF(font(st, 24 if big else 18)).height()))
    text(p, ro[0] + 14, min(ro[1] + ro[3] - 22, ro[1] + 24 + len(mets) * rh + 4), fit(note, fs, ro[2] - 28), fs, dim, raw=True)      # right under the last bar
    if narrow:      # the readout is under the fold here: its figures in one line on the scope
        line_ = T_("Download %s, upload %s, %d packets/s") % (fmt_rate(D.now_down), fmt_rate(D.now_up), D.now_pk)
        text(p, sc[0] + sc[2] - 16, sc[1] + 10, fit(line_, fs, sc[2] * .7), fs, ink, "r", raw=True)
    _live(p, 250)
    # ---- devices: name, size, a block bar
    vmax = max([d["up"] + d["down"] for d in D.busy()] + [1]); chw = QFontMetricsF(fm).horizontalAdvance("M")
    nrows = int((dv[3] - 42) // 22); bw = max(6, min(24, int((dv[2] - 28) / chw) // 3))
    if len(D.devices) > nrows:      # the last row says what is left out
        nrows -= 1
        more_line(p, dv[0] + 14, dv[1] + 32 + nrows * 22, nrows, D, st, t)
    text(p, dv[0] + dv[2] - 14 - (bw + 1) * chw, dv[1] + 10, T_("total"), fs, dim, "r", raw=True)      # what the figures are: sent and received
    for i, d in enumerate(D.busy()[:nrows]):
        y = dv[1] + 30 + i * 22; tot = d["up"] + d["down"]
        if not beg: text(p, dv[0] + 14, y, "%02d" % (i + 1), fm, dim, raw=True)
        text(p, dv[0] + 14 + (0 if beg else 3) * chw, y, fit(d["name"], fm, dv[2] - 28 - (bw + 14) * chw - (0 if beg else 3) * chw), fm, ink if i == 0 or beg else dim, raw=True)
        text(p, dv[0] + dv[2] - 14 - (bw + 1) * chw, y, fmt_size(tot), num_font(st, T14), ink, "r", raw=True)
        text(p, dv[0] + dv[2] - 14, y, _blocks(tot / vmax, bw), fm, idle_tint(t["s1"], t) if i == 0 else dim, "r", raw=True)
    # ---- protocols: a spectrum of vertical bars, the biggest first
    prs = D.protocols[:7 if w >= 1300 else 6]; pv = max([b for _n, b in prs] + [1])
    wide_ = max([tw_(s_, fs, True) for nm, b in prs for s_ in (nm, fmt_size(b))] + [0])
    if wide_ <= (sp[2] - 28) / 4:      # short names: as many columns as stay 8 px apart
        prs = prs[:max(4, int((sp[2] - 28) // (wide_ + 8)))]
    n = max(len(prs), 1)
    pw_ = (sp[2] - 28) / n; ph = sp[3] - 34 - 40
    listed = any(tw_(nm, fs, True) > pw_ - 2 for nm, _b in prs)     # names too long to stand under their columns (a beginner's): one row each
    if listed:
        lh_ = QFontMetricsF(fs).height() + 3; vw_ = max([tw_(fmt_size(b), fs, True) for _n, b in prs] + [0])
        for i, (nm, b) in enumerate(prs[:max(0, int((sp[3] - 36) // lh_))]):
            y = sp[1] + 28 + i * lh_; nw_ = min(max(tw_(n_, fs, True) for n_, _b in prs) + 8, sp[2] - 28 - vw_ - 40)
            col = ink if i == 0 else dim; bx = sp[0] + 14 + nw_; bwide = sp[2] - 28 - nw_ - vw_ - 10
            text(p, sp[0] + 14, y, fit(nm, fs, nw_ - 8), fs, col, raw=True)
            box(p, (bx, y + 3, max(2 if b else 0, bwide * b / pv), lh_ - 8), C(idle_tint(t["s1"], t), .85 if i == 0 else .45), idle_tint(t["s1"], t), 1)
            text(p, sp[0] + sp[2] - 14, y, fmt_size(b), fs, col, "r", raw=True)
    base_ = sp[1] + 46 + ph - 16
    if not listed:
        hline(p, sp[0] + 14, sp[0] + sp[2] - 14, base_, dim, 1)      # zero
    for i, (nm, b) in enumerate([] if listed else prs):      # one fill; every figure on one line above its column
        bx = sp[0] + 14 + i * pw_; bh = max(2 if b else 0, (ph - 16) * b / pv)
        box(p, (bx + pw_ * .2, base_ - bh, pw_ * .6, bh), C(idle_tint(t["s1"], t), .65), idle_tint(t["s1"], t), 1)
        text(p, bx + pw_ / 2, base_ + 4, fit(nm, fs, pw_ - 2), fs, ink, "c", raw=True)
        text(p, bx + pw_ / 2, sp[1] + 24, fmt_size(b), fs, ink, "c", raw=True)
    # ---- the screen itself: fixed scanlines, no flicker, no rolling band
    if not dark or True:
        p.save(); p.setPen(pen("#000000", 1, a=.10))
        for yv in range(0, int(h), 3): p.drawLine(QPointF(0, yv), QPointF(w, yv))
        p.restore()


def need_phosphor(w):
    if w < 1100:
        a, b = _narrow_fill(130, 190, 232, 130, 110)
        return 16 + 60 + a + b + 262 + 190 + 4 * 16 + 56 + 60
    return 32 + 90 + 190 + 16 + 130 + 26


DRAW = dict(Sleek=sleek, Signal=signal, Atlas=atlas, Scope=scope, Fiber=fiber, Blueprint=blueprint,
            Studio=studio, Swiss=swiss, Root=root, Phosphor=phosphor)
NEED = dict(Sleek=need_sleek, Signal=need_signal, Atlas=need_atlas, Scope=need_scope, Fiber=need_fiber, Blueprint=need_blueprint,
            Studio=need_studio, Swiss=need_swiss, Root=need_root, Phosphor=need_phosphor)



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
                 reduce=bool(get("accessibility.reduce_motion", False)), beginner=bool(getattr(window, "beginner_mode", False)))
    _TR.clear()


def tokens():
    """The live look's palette (the pack), except that a high-contrast or colour-blind palette from the shell wins."""
    k = STATE["style"]
    t = palette(k, STATE["dark"])
    sh = STATE.get("shell") or {}
    if STATE.get("adapted"):
        for mine, theirs in (("bg", "bg"), ("surf", "card"), ("text", "fg"), ("muted", "muted"), ("border", "border"), ("accent", "accent")):
            if sh.get(theirs):
                t[mine] = sh[theirs]
        t["warn"] = STATE.get("warn") or t["warn"]; t["good"] = STATE.get("good") or t["good"]; t["danger"] = sh.get("danger") or t["danger"]
    return t


_BUILTIN_NAMES = ("This computer", "Your router / gateway", "Your router", "Living Room TV")   # the built-in names: translated for fr/es


def event_words(s):
    """An alert or event sentence in the user's language: the event patterns (a name or an address inside stays as it is), then the catalog."""
    if CORE is None or not s:
        return s
    try:
        out = CORE.translate_event(s)
        return out if out != s else CORE.translate_text(s)
    except Exception:                            # noqa: BLE001
        return s


def _has_history():
    """Something is remembered from before (a device the user told the app about). Without it nothing can be "new to you"."""
    try:
        return bool(CORE.KnownDevicesStore(CORE.PATHS.known_devices).data)
    except Exception:                            # noqa: BLE001
        return False


def data_from_model(model, label, status=None, folio=None, live=True, age=None, stale=""):
    """The live model, in the shape the compositions draw. status = win.overall_status(), folio = win.view_folio("dash")."""
    now = time.time(); out = {"secs": 300}
    if not live and age is not None:      # nothing was measured since the last reading: the series end there, never a zero line up to now
        now -= age
    out["live"] = bool(live); out["age"] = age; out["stale"] = stale      # win.is_live() / seconds since the last reading (None = unknown)
    out["end"] = time.strftime("%H:%M", time.localtime(now))
    for name in ("bytes_down", "bytes_up", "packets"):   # the last whole second: the one in progress reads low
        out[name] = [v for _b, v in model.metrics.series[name].series(1, 300, now - 1)]
    out["protocols"] = [[p, b] for p, b in model.metrics.top_protocols(recent_minutes=5, n=7)]
    devs = sorted(model.registry.by_key.values(), key=lambda d: -(d.bytes_up + d.bytes_down))
    past = not getattr(model, "demo", False) and _has_history()
    mine = set(getattr(model, "my_ips", ()) or ())
    gate_ip = getattr(model, "gateway_ip", None)

    def new_to_you(d):
        """Never this computer or the router, and never on a first run."""
        ip = getattr(d, "ip", "") or ""
        if not past or getattr(d, "device_class", "") in ("This computer", "Router") or (ip and (ip in mine or ip == gate_ip)):
            return False
        return not (getattr(d, "alias", "") or getattr(d, "user_class", ""))
    out["devices"] = [{"name": T_(label(d)) if label(d) in _BUILTIN_NAMES else label(d), "ip": getattr(d, "ip", "") or "", "up": d.bytes_up, "down": d.bytes_down,
                       "state": str(getattr(d, "state", "")).split(".")[-1].upper(), "key": k,
                       "gateway": bool(getattr(d, "ip", "")) and getattr(d, "ip", "") == getattr(model, "gateway_ip", None),
                       "cls": getattr(d, "user_class", "") or getattr(d, "device_class", ""),
                       "unnamed": new_to_you(d)}
                      for k, d in ((getattr(d, "key", None), d) for d in devs)]
    g = Counter()
    for w in model.websites.values():
        g[w.registrable] += w.requests
    out["sites"] = g.most_common(8)
    out["alerts"] = [{"sev": str(getattr(a.severity, "name", a.severity)).upper(), "text": event_words(str(getattr(a, "title", "") or getattr(a, "reason", ""))),
                      "when": float(getattr(a, "last_seen", 0) or getattr(a, "when", 0) or 0)}
                     for a in list(model.alerts.alerts.values())[:40]]
    if status is not None:
        out["status"] = {k: getattr(status, k, None) for k in ("level", "headline", "detail", "count")}
        out["status"]["items"] = [(i[0], i[2]) for i in (getattr(status, "items", None) or [])]
    if folio:
        out["folio"] = folio
    return out


EDGE_AIR = 8


def edge_pull(k, w):
    """How far a look's own page margin is pulled off the canvas, so the Dashboard starts on the other pages' left edge
    (imp-A-02). Not where a frame is part of the look: Blueprint's sheet, Scope's and Studio's panels."""
    if k in ("Blueprint", "Scope", "Studio"):
        return 0
    if k == "Root":
        return 15
    wide, narrow = (64, 24) if k == "Swiss" else (32, 16)
    return wide - 1 if w + 2 * (wide - 1) - EDGE_AIR >= 1100 else narrow - 1


def _draw(p, D, t, dark, k, w, h):
    g = edge_pull(k, w)      # one pixel stays, for a card's own left and right stroke
    p.save()
    try:
        p.translate(-g, 0)
        DRAW[k](p, D, t, dark, k, w + 2 * g - (EDGE_AIR if g else 0), h)      # a little air before the scroll bar
    finally:
        p.restore()


_FOLD = {}
IDLE_VEIL = .40     # the last reading is greyed by this much of the background; small text must still read at 4.5:1 through it


def fold_shift(d, w, vh):
    """First screen on a block boundary: the y of the first block the fold would cut and how far to push it (and all below it)
    down so it starts under the fold, and whether the first screen is clean (False: the cut block starts too high to move,
    the style should shorten its own first block, see STATE["vh"])."""
    k = STATE["style"]
    if not k or not vh:
        return 0, 0, True
    key = (k, STATE["dark"], int(w), int(vh), STATE.get("beginner"), STATE.get("lang"), len(d.get("devices", ())), len(d.get("protocols", ())),
           d.get("status", {}).get("headline"), bool(d.get("live")), len(d.get("sites", ())))
    if key in _FOLD:
        return _FOLD[key]
    STATE["vh"] = vh
    h0 = max(vh, NEED[k](w))
    out = (0, 0, True)
    if h0 > vh:
        from PySide6.QtGui import QPicture
        pic = QPicture(); q = QPainter(pic)
        STATE["rec"] = []
        was = STATE.get("idle")
        try:
            D = Data(d)
            STATE["idle"] = not D.live          # measured with the words that will be painted ("Last reading", not "right now")
            _draw(q, D, tokens(), STATE["dark"], k, w, h0)
        except Exception:   # noqa: BLE001
            STATE["rec"] = []
        finally:
            STATE["idle"] = was
            q.end(); blocks = STATE["rec"]; STATE["rec"] = None
        fold = vh - 4
        if os.environ.get("MW_FOLD_DEBUG"):
            print("FOLD", k, w, vh, h0, sorted(set(blocks)), flush=True)
        cut = [a for a, b in blocks if a < fold < b - 1]
        if cut and min(cut) == min(a for a, _b in blocks) and min(cut) < 200:
            out = (0, 0, False)      # sizes-R5-02 (ruled): the first block of data starts under the headline, cut, never a hole
        elif cut:
            top = min(cut)
            out = (int(top - 6), int(vh - top + 6 + (10 if w >= 1100 and k in FLEX_ROW1 else 0)), True) if top >= vh * .4 else (0, 0, False)      # a growing first row leaves 10 px more: never a sliver of the second row at the foot
    if len(_FOLD) > 200:
        _FOLD.clear()
    _FOLD[key] = out
    return out


def _gap(p, k, w, y0, y1, t):
    """What the pushed-down gap shows: the page's own continuous marks (the drawing sheet's frame and grid), nothing else."""
    if k == "Blueprint":
        ink = t["text"]; m = _gm(w); sx0 = m - 8; sw0 = w - 2 * m + 16
        for x in range(0, int(w), 20): vline(p, x, y0, y1, ink, .5, .06 if x % 100 else .14)
        for y in range(int(y0 // 20 * 20), int(y1), 20):
            if y >= y0: hline(p, 0, w, y, ink, .5, .06 if y % 100 else .14)
        for x, wd in ((sx0, 1.5), (sx0 + 6, .8), (sx0 + sw0 - 6, .8), (sx0 + sw0, 1.5)): vline(p, x, y0, y1, ink, wd)


FLEX_ROW1 = ("Sleek", "Fiber", "Root", "Phosphor")


def whole_line_fold(d, w, vh):
    """A very short first screen (880x560) ends between two lines of text, never through one: the height to show, at most vh."""
    from PySide6.QtGui import QPicture
    pic = QPicture(); q = QPainter(pic)
    was = STATE.get("vh")
    STATE["lines"] = []
    try:
        STATE["vh"] = vh
        paint_dashboard(q, w, page_height(w, vh, d), d)
    except Exception:   # noqa: BLE001
        STATE["lines"] = []
    finally:
        q.end(); lines = STATE.pop("lines"); STATE["vh"] = was
    y = int(vh)
    while True:
        cut = [a for a, b in lines if a < y - 1 and b > y + 1]
        if not cut:
            return y if y >= vh * .55 else int(vh)
        y = int(min(cut)) - 2


def nothing_seen(d):
    """Before the first capture: the Dashboard has no figure to draw."""
    return sum(d["bytes_down"]) + sum(d["bytes_up"]) == 0 and not d["devices"]


def paint_nothing_seen(p, w, avail, k, t, live=False):
    """The first-start page. Returns where its words end: the two buttons go right under them."""
    return paint_empty(p, QRectF(0, 0, w, min(avail, 560)), k, t, "idle", T_("Nothing seen yet" if live else "Not watching yet"),
                       "Click Start watching to see your network live, or turn on Demo Mode.")


def nothing_seen_height(w, avail):
    """The height the first-start page needs when `avail` is free above the buttons."""
    from PySide6.QtGui import QPicture
    pic = QPicture(); q = QPainter(pic)
    try:
        return int(paint_nothing_seen(q, w, avail, STATE["style"] or STYLES[0], tokens())) + 4
    finally:
        q.end()


def paint_dashboard(p, w, h, d):
    """Draw this style's Dashboard into w x h. Geometry follows the viewport (layout per style); the canvas is
    page_height(w, vh) tall, so the page scrolls only when its minimum content really exceeds the viewport."""
    k = STATE["style"]
    if not k and _classic() is not None:          # Legacy: Classic's own Dashboard
        _classic().paint_dashboard(p, w, h, d)
        return
    k = k or STYLES[0]      # only when classic_pack is missing
    t = tokens(); dark = STATE["dark"]
    p.fillRect(QRectF(0, 0, w, h), C(t["bg"]))
    p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
    if nothing_seen(d):
        paint_nothing_seen(p, w, STATE.get("vh") or h, k, t, bool(d.get("live")))
        return
    D = Data(d)
    STATE["idle"] = not D.live; STATE["end"] = D.end
    STATE["holes"] = [] if not D.live else None
    vh = STATE.get("vh") or 0
    cut, shift, _ok = fold_shift(d, w, vh)
    h0 = max(vh, NEED[k](w)) if vh else max(h, NEED[k](w))
    p.save()
    try:
        if shift and w >= 1100 and k in FLEX_ROW1:
            # this style's first row grows with the page height: it takes the gap itself (taller cards, no empty band), the second row still starts under the fold
            STATE["xs"] = shift
            try: _draw(p, D, t, dark, k, w, h0 + shift)
            finally: STATE["xs"] = 0
        elif shift:
            # the page is drawn twice: everything above the cut as it is, everything from the cut down pushed under the fold
            p.save(); p.setClipRect(QRectF(0, 0, w, cut)); _draw(p, D, t, dark, k, w, h0); p.restore()
            p.save(); p.setClipRect(QRectF(0, cut + shift, w, h0 + shift - cut)); p.translate(0, shift); _draw(p, D, t, dark, k, w, h0); p.restore()
            _gap(p, k, w, cut, cut + shift, t)
        else:
            _draw(p, D, t, dark, k, w, max(h, NEED[k](w)))
        if not D.live:      # greyed: the last reading is never shown as live (the headline stays at full strength)
            top = 118 if w >= 1100 else 100
            reg = QRegion(0, top, int(w), int(max(h, NEED[k](w)) + shift - top))
            for hole in STATE["holes"]:      # only the figures and strokes are greyed: every word stays readable (4.5:1)
                reg = reg.subtracted(QRegion(hole))
            p.setClipRegion(reg)
            p.fillRect(QRectF(0, top, w, max(h, NEED[k](w)) + shift - top), C(t["bg"], IDLE_VEIL))
            p.setClipping(False)
    finally:  # a drawing bug must never leave the painter half-transformed
        STATE["idle"] = False; STATE["holes"] = None
        p.restore()


def page_height(w, vh=None, data=None):
    """Height the Dashboard canvas needs at width w. Old call page_height(w): the old fixed value.
    New call page_height(w, vh): the viewport height, or the style's minimum content height when that is taller.
    With data: plus the push that keeps the first screen on a block boundary (fold_shift)."""
    if vh is None:
        return int(800 * min(1.0, w / 1100.0))
    STATE["vh"] = vh
    if not STATE["style"] and _classic() is not None:
        return int(max(_classic().need_dashboard(w), vh))
    k = STATE["style"] or STYLES[0]
    h = int(max(NEED[k](w), vh))
    if data:
        h += fold_shift(data, w, vh)[1]
    return h


# ---- contrast report (SH's check_qt --contrast prints it)
def _lum(h):
    c = QColor(h); r = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        r.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return .2126 * r[0] + .7152 * r[1] + .0722 * r[2]


def contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


CHECKS = (("text", "bg", 7.0), ("text", "surf", 7.0), ("text", "raised", 7.0), ("muted", "bg", 4.5), ("muted", "surf", 4.5), ("muted", "raised", 4.5),
          ("on_accent", "accent", 4.5), ("edge", "bg", 3.0), ("edge", "surf", 3.0), ("accent", "bg", 3.0), ("accent", "surf", 3.0),
          ("s1", "bg", 3.0), ("s1", "surf", 3.0), ("s2", "bg", 3.0), ("s2", "surf", 3.0), ("s3", "surf", 3.0), ("warn", "bg", 4.5), ("warn", "surf", 4.5),
          ("warn_dot", "surf", 3.0), ("danger", "bg", 4.5), ("danger", "surf", 4.5), ("good", "bg", 4.5), ("good", "surf", 4.5), ("info", "surf", 4.5),
          ("link", "bg", 4.5), ("link", "surf", 4.5), ("focus", "bg", 3.0), ("select", "surf", 1.0))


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
