"""MiniWireshark V6 Modern on Qt: how Devices, Websites, Connections and Internet hosts are COMPOSED, per style.

Private helper of mw_qt_tabs_devices.py (fetched lazily through sys.modules, never imported at load time).
Every (style, kind) has a Spec: a layout mode ("rows" or "tiles"), a cell size, a painter
(p, r, d, i, vmax, sel, t, dark, st), and an optional header / footer painter.  Colours come only from the
palette the view hands in (t); no hex literals here.  Part 1: shared parts, Sleek, Signal, Atlas, Scope, Fiber.
Part 2 (mw_qt_tabs_lists_paint2.py): Blueprint, Studio, Swiss, Root, Phosphor.
"""
import math
import re
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QPainterPath

import mw_qt_app as qa

KINDS = ("device", "website", "flow", "remote")


def rank_no(d, i, fmt="%02d", blank=""):
    """A number only where order means something: the list is sorted by traffic or count. Else `blank`."""
    return blank if d.get("ranked") is False else fmt % (i + 1)



class Spec:
    """mode "rows": one item per line, height h. mode "tiles": cells at least w wide (they stretch to fill the line), h high.
    head / foot: (height, painter(p, w, h, ctx)) or None."""
    def __init__(self, mode, h, paint, w=0, head=None, foot=None):
        self.mode, self.h, self.w, self.paint, self.head, self.foot = mode, h, w, paint, head, foot


SPECS = {}          # (style, kind) -> Spec
ROW_PAINTERS = {}   # (style, kind) -> painter, for the rows modes (the registry other views may extend)
CELL_PAINTERS = {}  # (style, kind) -> painter, for the tiles modes


def E():
    return qa.load_style_engine()


def reg(style, kind, spec):
    SPECS[(style, kind)] = spec
    (CELL_PAINTERS if spec.mode == "tiles" else ROW_PAINTERS)[(style, kind)] = spec.paint


def spec_for(style, kind):
    return SPECS.get((style, kind)) or SPECS.get((style, "device")) or SPECS.get(("Sleek", kind))


# ---- the words of a row: the same rules for every style -------------------------------------------------
# column id -> English label (translated when painted); the same ids in every style
COLS = dict(
    device=[("name", "Device", "l"), ("status", "Status", "l"), ("kind", "Kind", "l"), ("addr", "Address", "l"),
            ("down", "Download", "r"), ("up", "Upload", "r")],
    website=[("name", "Website", "l"), ("how", "How we know", "l"), ("who", "Used by", "l"),
             ("times", "Visits", "r"), ("data", "Data", "r")],
    flow=[("state", "State", "l"), ("name", "Connected to", "l"), ("kind", "Purpose", "l"), ("who", "Device", "l"),
          ("dur", "Open for", "r"), ("data", "Data", "r")],
    remote=[("name", "Internet host", "l"), ("addr", "IP address", "l"), ("kind", "Provider", "l"),
            ("who", "Used by", "l"), ("data", "Data", "r")])


BEG = False          # Beginner: the Root / Phosphor lists drop their shell dialect (set by the Devices view before it paints)


def total(d):
    return d.get("v", d["up"] + d["down"])


def part_of(v, mx):
    """A meter's true fraction, no floor (the meters draw a tick for a trace)."""
    return min(1.0, v / mx) if v > 0 and mx > 0 else 0


def share(d, vmax):
    """A bar's length: linear, the busiest device is a full bar. No floor in the value: each painter keeps a tick of a few px."""
    v = total(d)
    if v <= 0 or vmax <= 0:
        return 0
    return min(1.0, v / vmax)


def pct(v, whole):
    """A share as written everywhere: never "0%" for something that is not nothing."""
    part = v / whole if whole else 0
    return "<1%" if 0 < part < .005 else "%d%%" % round(100 * part)


def news(d):
    """State only when it is news; an online device says nothing."""
    return "" if d["active"] else d["status"].lstrip("●◌○◉◐◑• ")


def on(d):
    """Active AND read now: after Stop nothing is 'active', it was last seen so."""
    return bool(d["active"]) and not d.get("idle")


def state_word(d, kind):
    e = E()
    if d.get("idle") and d["active"] and kind in ("device", "flow") and (kind == "device" or d.get("open")):
        return e.T_("Last seen")
    if kind == "flow":
        return d["status"] if not d["active"] else (open_word() if d.get("open") else e.T_("Finished"))
    if kind == "device":
        return news(d) or e.T_("Active")
    return news(d) or e.T_("Secure")


def is_open(d):
    """The one meaning of "open" for the head, the foot and the rows: not closed, not reset, and read now."""
    return bool(d.get("open")) and bool(d["active"]) and not d.get("idle")


def done_word(d):
    """"Finished" for a connection that ended in the ordinary way; a reset one already says Reset."""
    return E().T_("Finished") if d["active"] and not d.get("open") else ""


def unencrypted(d):
    return E().T_("not encrypted") in d.get("cls", "")


def sel_ink(t):
    """The palette of a selected row: the tint under it takes contrast from the quiet ink, so it moves towards the
    body ink (WCAG 4.5:1 on the row just picked, a11y-R6-01)."""
    def toward(key, k):
        a, b = E().C(t[key]), E().C(t["text"])
        return "#%02x%02x%02x" % tuple(round(x + (y - x) * k) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))
    return dict(t, muted=toward("muted", .4), warn=toward("warn", .25))


def purpose_put(p, x, y, d, f, t, w, al="l", done=True, lead="", warn=True):
    """A connection's purpose with what the row must not lose: the warning in its own colour, "Finished" for an ended
    one (never by line style alone), both whole: where one line does not hold them, two."""
    s = sub_of(d, "flow")
    col = t["warn"] if warn and unencrypted(d) else t["muted"]
    parts = [(lead, t["muted"])] if lead else []
    if done and done_word(d):
        parts.append((done_word(d), t["muted"]))
    if s:
        parts.append((s, col))
    if not parts:
        return
    sep = " \u00b7 "
    whole = sep.join(a for a, _c in parts)
    if tw(whole, f) <= w:
        xx = x - tw(whole, f) if al == "r" else x
        for n, (a, c) in enumerate(parts):
            a = a + (sep if n < len(parts) - 1 else "")
            put(p, xx, y, a, f, c)
            xx += tw(a, f)
    elif len(parts) == 1:
        put(p, x, y, parts[0][0], f, parts[0][1], al, w)
    else:
        top = sep.join(a for a, _c in parts[:-1])
        put(p, x, y - 8, top, f, parts[0][1], al, w)
        put(p, x, y + 8, parts[-1][0], f, parts[-1][1], al, w)


def open_word(n=1):
    """A connection's state "Open" (Ouverte, Abierta; a total: Ouvertes, Abiertas), not the verb a button says."""
    key = "Open (state)" if n == 1 else "Open (total)"
    w = E().T_(key)
    return "Open" if w == key else w


def sub_of(d, kind):
    """The second line of a row; never repeats the title (LI-13)."""
    e = E()
    s = {"website": d["cls"], "flow": d["cls"], "remote": d["cls"], "device": d["cls"]}[kind]
    s = e.T_(s) if s else ""
    return "" if s.strip().lower() == d["name"].strip().lower() else s


def visits(n):
    """A site's count: a Beginner reads how often it was contacted, not "visits" (M-254)."""
    e = E()
    if BEG:
        return e.T_("contacted once") if n == 1 else e.T_("contacted %d times") % n
    return e.T_("1 visit") if n == 1 else e.T_("%d visits") % n


def visited(d):
    """'20 visits by Alex-iPhone, Living Room TV' (Websites)."""
    e = E()
    times = d["pair"][1] if d.get("pair") else ""
    who = d.get("ip", "")
    if not who or who == "—":
        return e.T_("contacted %s") % times if BEG and times else times
    return e.T_("contacted %s by %s" if BEG else "%s by %s") % (times, who)


def val(d, kind, cid):
    """(text, raw): a column's text; raw=True means a name, an address or a number (never translated)."""
    e = E()
    if cid == "name":
        return d["name"], True
    if cid == "state":
        return state_word(d, kind), False
    if cid == "status":
        return state_word(d, kind), False
    if cid == "kind":
        return sub_of(d, kind) if kind != "device" else (e.T_(d["cls"]) if d["cls"] else ""), True
    if cid == "addr":
        return d["ip"], True
    if cid == "who":
        return (d["ip"] if kind in ("website", "flow") else d.get("who", "")), True
    if cid == "how":
        return e.T_(d["cls"]) if d["cls"] else "", True
    if cid == "times":
        return d["pair"][1] if d.get("pair") else "", True
    if cid == "dur":
        return d.get("dur", ""), True
    if cid == "down":
        return e.fmt_size(d["down"]), True
    if cid == "up":
        return e.fmt_size(d["up"]), True
    if cid == "data":
        return (d["pair"][0] if d.get("pair") else e.fmt_size(d["up"] + d["down"])), True
    return "", True


def cy(r, px):
    """Top y that centres one line of px-high text in rect r."""
    return r.y() + r.height() / 2 - px * 0.62


def ini(d):
    for c in d["name"]:
        if c.isalnum():
            return c.upper()
    return "?"


WHO = set()          # the "used by" lists now in the views ("A, B, C +1"), filled by rows(): names are dropped whole, never cut


def who_fit(s, f, w):
    """A line that ends in a list of devices and does not fit: whole names and "+N", else "N devices"."""
    if tw(s, f) <= w:
        return s
    for who in sorted((q for q in WHO if s.endswith(q)), key=len, reverse=True)[:1]:
        lead = s[:len(s) - len(who)]
        names = who.split(", ")
        last, plus, more = names[-1].rpartition(" +")
        if plus and more.isdigit():
            names[-1] = last
        total = len(names) + (int(more) if plus and more.isdigit() else 0)
        for k in range(len(names) - 1, 0, -1):
            t = "%s%s +%d" % (lead, ", ".join(names[:k]), total - k)
            if tw(t, f) <= w:
                return t
        if total > 1:
            return lead + E().T_("%d devices") % total
    return s


def host_fit(s, f, w):
    """"site  · 2 names" gives up the count before the site; "www.host.example +1" the "www.", and keeps its "+1"."""
    if tw(s, f) <= w:
        return s
    s = short_name(s, f, w) if "  \u00b7 " in s else s
    nm, plus, n = s.rpartition(" +")
    if plus and n.isdigit() and nm and tw(s, f) > w:
        nm = nm[4:] if nm.startswith("www.") else nm
        tail = " +" + n
        s = E().fit(nm, f, max(w - tw(tail, f), 8)) + tail
    return s


def asked(core):
    """"Printer?": the short form of a guess, with each language's own question marks (uxp-C-R6-02)."""
    w = E().T_("%s?")
    return (w if "%s" in w else "%s?") % core


def clue_fit(s, f, w):
    """A guess or a warning that does not fit keeps its meaning: "Likely Streaming device" -> "Streaming device?",
    "Checking the time · not encrypted" -> "not encrypted"."""
    if tw(s, f) <= w:
        return s
    e = E()
    bare = e.T_("not encrypted")
    if s.endswith(" \u00b7 " + bare):          # the protocol before the warning is lost: "FTP \u00b7 not encrypted"
        said = s[:-len(bare) - 3]
        short = re.search(r"\(([A-Z]{2,6})\)$", said)
        short = short.group(1) if short else "NTP" if said.endswith(e.T_("Checking the time")) else ""
        short = short + " \u00b7 " + bare if short else bare
        return short if tw(short, f) <= w else bare
    if " \u2014 " in s:                                  # "203.0.113.29 — time server": the address whole
        return s.split(" \u2014 ")[0]
    parts = s.split(" \u00b7 ")
    likely = e.T_("(likely)")
    for n, part in enumerate(parts):
        if part.endswith(likely):
            part = parts[n] = asked(part[:-len(likely)].rstrip())
        for guess in ("Likely %s", "Possibly %s"):
            lead, _m, trail = e.T_(guess).partition("%s")
            if part.startswith(lead) and part.endswith(trail) and len(part) > len(lead) + len(trail):
                inner = part[len(lead):len(part) - len(trail)]
                core = inner[:1].upper() + inner[1:]          # alone it starts the line; after "Likely" it keeps its own case
                if tw(asked(core), f) > w:                     # "NAS (network storage)?" -> "Possibly NAS", "NAS?"; "IoT?"
                    core = core.split(" (")[0].split(" / ")[-1]
                    said = e.T_(guess) % inner.split(" (")[0].split(" / ")[-1]                  # the guess in words while they fit (fed-A-R3-04, uxp-C-R3-02)
                    if len(parts) == 1 and tw(said, f) <= w:
                        parts[n] = said
                        continue
                parts[n] = asked(core)
    s = " \u00b7 ".join(parts)
    return s.split(" / ")[0] if " / " in s and tw(s, f) > w else s


def put(p, x, y, s, f, col, al="l", w=None, raw=True):
    """Draw one line, elided on the right to w; raw data by default."""
    e = E()
    if w is not None:
        w = max(w, 8)
        s = e.fit(clue_fit(host_fit(who_fit(s, f, w), f, w), f, w), f, w)
    return e.text(p, x, y, s, f, col, al, raw=raw)


def tw(s, f):
    return QFontMetricsF(f).horizontalAdvance(s)


def short_name(s, f, w):
    """"Your router / gateway": where both do not fit, the first name whole, never a cut word."""
    if " / " in s and tw(s, f) > w:
        return s.split(" / ")[0]
    return s.split("  \u00b7 ")[0] if "  \u00b7 " in s and tw(s, f) > w else s      # "site.example  · 2 addresses": the site whole


def widths(fr, w):
    """Left edges and widths of columns from fractions that sum to 1."""
    xs, x = [], 0.0
    for f in fr:
        xs.append((x, w * f)); x += w * f
    return xs


def table_cells(p, r, d, i, kind, fr, x0, w, y, f, col, lead=0, gap=12, mute=(), colour=None, skip=(), fonts=None):
    """The shared table row: each column of COLS[kind] at its width; muted ones in t[muted] (col dict)."""
    cs = [c for c in COLS[kind]]
    for (cid, _lab, al), (cx, cw) in zip(cs, widths(fr, w - lead)):
        if cid in skip:
            continue
        s, raw = val(d, kind, cid)
        c = (colour or {}).get(cid) or (col["muted"] if cid in mute else col["text"])
        ff = (fonts or {}).get(cid, f)
        put(p, x0 + lead + (cx if al == "l" else cx + cw - gap), y, s, ff, c, al, cw - gap, raw=False if cid in ("state", "status", "kind", "how") else True)


def head_table(p, w, h, ctx, fr, x0, y, f, col, lead=0, gap=12, tracking=False, upper=False):
    e = E(); kind = ctx["kind"]
    for (cid, lab, al), (cx, cw) in zip(COLS[kind], widths(fr, w - 2 * x0 - lead)):
        lab = ctx["words"].get(cid, lab)
        s = e.T_(lab)
        if upper:
            s = s.upper()
        e.text(p, x0 + lead + (cx if al == "l" else cx + cw - gap), y, e.fit(s, f, cw - gap), f, col, al, raw=True)


def arrow(p, x0, x1, y, col, w=1.4, head=5, a=None):
    e = E()
    e.hline(p, x0, x1, y, col, w, a)
    path = QPainterPath(); path.moveTo(x1, y); path.lineTo(x1 - head, y - head * .6); path.lineTo(x1 - head, y + head * .6); path.closeSubpath()
    p.setPen(Qt.NoPen); p.setBrush(e.C(col, a)); p.drawPath(path); p.setBrush(Qt.NoBrush)


def sel_ring(p, rect, t, radius=0):
    E().box(p, rect, None, t["accent"], 2, radius=radius)


def chip(p, x, y, s, f, fg, bg, line=None, radius=9, hpad=8, h=18, right=False):
    e = E(); wd = tw(s, f) + 2 * hpad
    x = x - wd if right else x
    e.box(p, QRectF(x, y, wd, h), bg, line, 1, radius=radius)
    e.text(p, x + hpad, y + h / 2 - f.pixelSize() * .62, s, f, fg, raw=True)
    return wd


def segs(p, x, y, w, h, n, lit, on, off, gap=2, radius=0):
    e = E(); sw = (w - gap * (n - 1)) / n
    for s in range(n):
        e.box(p, QRectF(x + s * (sw + gap), y, sw, h), off, radius=radius)
        part = min(1.0, lit - s)
        if part > 0:
            e.box(p, QRectF(x + s * (sw + gap), y, max(1.0, sw * part), h), on, radius=radius if part == 1 else 0)


def vsegs(p, x, y, w, h, n, lit, on, off, gap=3, radius=0):
    """A vertical block meter; segments light from the bottom."""
    e = E(); sh = (h - gap * (n - 1)) / n
    for s in range(n):
        top = y + h - (s + 1) * sh - s * gap
        e.box(p, QRectF(x, top, w, sh), off, radius=radius)
        part = min(1.0, lit - s)
        if part > 0:
            ph = max(1.0, sh * part)
            e.box(p, QRectF(x, top + sh - ph, w, ph), on, radius=radius if part == 1 else 0)


# ---- Sleek: calm cards --------------------------------------------------------------------------------
def _card(p, x, y, w, h, sel, t, dark, radius=12):
    e = E()
    e.box(p, QRectF(x, y, w, h), t["surf"], t["accent"] if sel else t["border"], 2 if sel else 1, radius=radius)


def _avatar(p, cx, cy_, rad, d, t, dot=True):
    e = E()
    p.setPen(Qt.NoPen); p.setBrush(e.C(t["accent"], .14)); p.drawEllipse(QPointF(cx, cy_), rad, rad); p.setBrush(Qt.NoBrush)
    kind_glyph(p, cx, cy_, kind_of(d), rad * 1.15, t["accent"])
    if dot:
        e.dot(p, cx + rad * .72, cy_ + rad * .72, 5, (t["good"] if on(d) else t["muted"]) if d["active"] else t["warn"], ring=t["surf"])


def sleek_device(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); x, y, w, h = r.x() + 6, r.y() + 4, r.width() - 12, r.height() - 8
    _card(p, x, y, w, h, sel, t, dark)
    _avatar(p, x + 34, y + h / 2, 18, d, t, dot=not (d["active"] and on(d)))
    fn, f = e.font(st, 15, True), e.font(st, 13)
    ex = news(d)
    nw = w * .34
    top = y + h / 2 - 28          # the two lines sit on the row's middle, with the bar and the figure, however tall the row
    sub = " · ".join(s for s in (sub_of(d, "device"), d["ip"]) if s)
    up = top + 11 if sub else y + h / 2 - 10          # no second line: the name sits on the icon's middle (hal-A-R3-03)
    a = put(p, x + 66, up, d["name"], fn, t["text"], w=nw)
    if ex:
        chip(p, x + 66 + a + 10, up - 1, e.T_(ex), e.font(st, 12), t["warn"], t["warn_bg"], radius=9)
    put(p, x + 66, top + 33, sub, f, t["muted"], w=nw)
    bx, bw = x + w * .44, w * .38
    e.box(p, QRectF(bx, y + h / 2 - 3, bw, 6), t["border"], radius=3)
    e.box(p, QRectF(bx, y + h / 2 - 3, max(6, bw * share(d, vmax)), 6), t["s1"], radius=3)
    put(p, x + w - 20, cy(QRectF(x, y, w, h), 14), e.fmt_size(total(d)), e.num_font(st, 14, True), t["text"], "r")


def scale_head(lane):
    """A caption over the bar column of a device list: 0 at its start, the busiest device's data at its end; the value column is named."""
    def paint(p, w, h, ctx):
        e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 12)
        bx, bw, rx = lane(w)
        label, total = e.T_("Full bar = %s") % e.fmt_size(max(ctx["vmax"], 1)), e.T_("Data used")
        e.text(p, bx, h - 20, "0", f, t["muted"], raw=True)
        end = min(bx + bw, rx - tw(total, f) - 12)        # the column's own word keeps its room
        e.text(p, end, h - 20, e.fit(label, f, end - bx - 16), f, t["muted"], "r", raw=True)
        e.text(p, rx, h - 20, total, f, t["muted"], "r", raw=True)
    return paint


def sleek_website(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); x, y, w, h = r.x() + 6, r.y() + 6, r.width() - 12, r.height() - 12
    _card(p, x, y, w, h, sel, t, dark)
    fn, f = e.font(st, 15, True), e.font(st, 13)          # no letter tile: four sites can share a letter (uns-A-09)
    size_w = tw(e.fmt_size(d["down"]), e.num_font(st, 13)) if d["active"] else tw(e.T_("Not encrypted"), e.font(st, 12)) + 20
    name, line = d["name"], visited(d)
    nm, _s, tail = name.partition("  \u00b7 ")
    if tail and tw(name, fn) > w - 16 - size_w - 28:         # "site.example" whole; its "2 addresses" opens line two
        name, line = nm, tail + " \u00b7 " + line
    low = h < 88                                             # a short card: one line of who used it, no spare room
    n_ = 1 if low else 2
    said = e.wrap(who_fit(line, f, n_ * (w - 32) - 60 * (n_ - 1)), f, w - 32, n_)          # who used it, on two lines
    top = y + max(5 if low else 16, (h - (22 + 18 * len(said) + (6 if low else 16))) / 2)
    put(p, x + 16, top, name, fn, t["text"], w=w - 16 - size_w - 28)
    for k, part in enumerate(said):
        put(p, x + 16, top + 22 + 18 * k, part, f, t["muted"], w=w - 32)
    by = top + 22 + 18 * len(said) + (2 if low else 10)
    e.box(p, QRectF(x + 16, by, w - 32, 4), t["border"], radius=2)
    e.box(p, QRectF(x + 16, by, max(4, (w - 32) * share(d, vmax)), 4), t["s1"], radius=2)
    if not d["active"]:
        chip(p, x + w - 16, top - 4, e.T_("Not encrypted"), e.font(st, 12), t["warn"], t["warn_bg"], right=True)
    else:
        put(p, x + w - 16, top, e.fmt_size(d["down"]), e.num_font(st, 13), t["muted"], "r")


def sleek_website_head(p, w, h, ctx):
    """The bar is the visits, not the data in the corner: say so, with what a full one stands for."""
    e = E(); t = ctx["t"]; st = ctx["st"]
    e.text(p, 0, h / 2 - 8, e.T_("Full bar = busiest site (%s).") % visits(ctx["vmax"]), e.font(st, 12), t["muted"], raw=True)


def sleek_flow(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); x, y, w, h = r.x() + 6, r.y(), r.width() - 12, r.height()
    if sel:
        e.box(p, QRectF(x, y + 2, w, h - 4), e.C(t["accent"], .10), t["accent"], 1.5, radius=10)
    e.hline(p, x + 16, x + w - 16, y + h - .5, t["border"], 1)
    col = t["danger"] if not d["active"] else (t["good"] if d.get("open") and not d.get("idle") else t["muted"])
    if not (d["active"] and d.get("open")):               # a dot only when something is not simply open: the state is in the words
        e.dot(p, x + 22, y + h / 2, 5, col)
    fn, f = e.font(st, 14, True), e.font(st, 13)
    put(p, x + 42, y + 8, d["name"], fn, t["text"], w=w * .4)
    purpose_put(p, x + 42, y + 28, d, f, t, w * .5, done=False, lead=d["ip"])
    if not d["active"]:
        chip(p, x + w * .5, y + h / 2 - 9, e.T_(d["status"]), e.font(st, 12), t["danger"], t["danger_bg"])
    elif done_word(d):
        chip(p, x + w * .56, y + h / 2 - 9, done_word(d), e.font(st, 12), t["muted"], None, t["border"])
    put(p, x + w * .76, cy(r, 13), d.get("dur", ""), f, t["muted"], "r")
    put(p, x + w - 16, cy(r, 14), e.fmt_size(total(d)), e.num_font(st, 14, True), t["text"], "r")


def sleek_flow_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; f = e.font(ctx["st"], 12); wd = w - 12
    for s, x, al in (("Connected to", 48, "l"), ("Open for", 6 + wd * .76, "r"), ("Data", 6 + wd - 16, "r")):
        e.text(p, x, h - 20, e.T_(s), f, t["muted"], al, raw=True)


def atlas_flow_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; f = e.font(ctx["st"], 12, families=["Segoe UI Variable Text", "Segoe UI"])
    x0, x1 = 24 + w * .20, w - 24 - w * .49
    mid = e.T_("Thicker line = more data")          # the arcs' key, where it clears its neighbours
    mid = mid if tw(mid, f) <= x1 - x0 else e.T_("Data")
    e.text(p, (x0 + x1) / 2, h - 20, mid, f, t["muted"], "c", raw=True)
    for s, x, al in (("Device", x0 - 12, "r"), ("Connected to", x1 + 12, "l"), ("Purpose", w - 24, "r")):
        e.text(p, x, h - 20, e.T_(s), f, t["muted"], al, raw=True)


def sleek_remote(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); x, y, w, h = r.x() + 6, r.y() + 6, r.width() - 12, r.height() - 12
    _card(p, x, y, w, h, sel, t, dark)
    fig, nf = e.fmt_size(total(d)), e.num_font(st, 15, True)
    fn = e.font(st, 15, True)
    put(p, x + 16, y + 14, d["name"], fn, t["text"], w=w - 32)          # the host whole
    put(p, x + w - 16, y + 38, fig, nf, t["text"], "r")          # the figure in one place on every card (dvz-A-R5-05)
    sub = " · ".join(s for s in (d["ip"], sub_of(d, "remote")) if s and s != d["name"])
    put(p, x + 16, y + 38, sub, e.font(st, 12), t["muted"], w=w - 44 - tw(fig, nf))
    e.box(p, QRectF(x + 16, y + h - 16, w - 32, 3), t["border"], radius=1.5)
    e.box(p, QRectF(x + 16, y + h - 16, max(1, (w - 32) * part_of(total(d), vmax)), 3), t["s1"], radius=1.5)


def sleek_remote_head(p, w, h, ctx):
    e = E(); t = ctx["t"]                     # one scale key on every page of bars (dvz-A-R4-03)
    e.text(p, 0, h / 2 - 8, e.T_("Full bar = busiest host (%s).") % e.fmt_size(max(ctx["vmax"], 1)), e.font(ctx["st"], 12), t["muted"], raw=True)


# ---- Signal: departure board --------------------------------------------------------------------------
SIG_FR = dict(device=(.04, .23, .10, .25, .14, .14, .10), website=(.04, .30, .17, .22, .12, .15),
              flow=(.04, .09, .26, .25, .17, .09, .10), remote=(.04, .27, .17, .17, .22, .13))


def _sig_cols(kind):  # (index, ...) the leading 4% column is the index numeral
    return COLS[kind]


def signal_cols(kind, hide=()):
    """The board's columns and their shares of the width: a hidden column's share goes to "Used by"."""
    fr = list(SIG_FR[kind][1:]); cols = list(COLS[kind])
    ids = [c[0] for c in cols]
    if kind == "device" and BEG:            # M-107: a Beginner's board has no Address column
        hide = tuple(hide) + ("addr",)
    for h in hide:
        if h in ids:
            i = ids.index(h); spare = fr.pop(i); cols.pop(i); ids.pop(i)
            fr[ids.index("kind" if h in ("state", "status", "addr") else "who")] += spare
    return cols, fr


def fit_address(cols, fr, total_w, longest, f):
    """An address is whole or it names nothing: it takes its room from Kind, which has words to spare (sizes-R5-04)."""
    ids = [c[0] for c in cols]
    if longest and "addr" in ids and "kind" in ids:
        short = tw(longest, f) + 14 - fr[ids.index("addr")] * total_w
        if short > 0:
            fr[ids.index("addr")] += short / total_w; fr[ids.index("kind")] -= short / total_w
    return fr


def signal_lead(kind, d):
    """The "#" column's room: only where the rows are numbered (hosts are not; nor connections listed by time)."""
    return 44 if kind != "remote" and rank_no(d, 0) else 0


def signal_row(kind):
    def paint(p, r, d, i, vmax, sel, t, dark, st):
        e = E(); f = e.font(st, 15, True, role="mono"); fm = e.font(st, 13, role="mono")
        w = r.width(); x0 = 16; y = cy(r, 15)
        if sel:
            e.box(p, r, t["raised"]); e.box(p, QRectF(r.x(), r.y(), 5, r.height()), t["accent"])
        elif i % 2:
            e.box(p, r, t["surf"])
        e.hline(p, r.x(), r.right(), r.bottom() - .5, t["border"], 1)
        age = time.time() - d.get("_flash", 0)
        if age < .4:
            e.box(p, r, e.C(t["accent"], .35 * (1 - age / .4)))
        lead = signal_lead(kind, d)
        if lead:
            put(p, r.x() + x0, y, rank_no(d, i), f, t["accent"] if sel else t["muted"])
        cols, fr = signal_cols(kind, d.get("_hide", ()))
        fr = fit_address(cols, fr, w - 2 * x0 - lead, d.get("_longip", ""), fm)
        for n, ((cid, _l, al), (cx, cw)) in enumerate(zip(cols, widths(fr, w - 2 * x0 - lead))):
            s, raw = val(d, kind, cid)
            xx = r.x() + x0 + lead + (cx if al == "l" else cx + cw - 12)
            if cid in ("state", "status"):
                bad = (not d["active"]) or (kind == "flow" and d["status"] and not d["active"])
                code = s
                col = t["warn"] if bad else (t["good"] if (kind != "flow" or d.get("open")) and not d.get("idle") else t["muted"])
                if kind == "flow" and d.get("open") and not bad:         # the usual state of a connection: no box
                    col = t["muted"]
                else:
                    e.box(p, QRectF(xx, r.y() + r.height() / 2 - 11, tw(code, fm) + 14, 22), None, col, 1.5)
                put(p, xx + 7, cy(r, 13), code, fm, col, w=cw)
            elif cid == "times":                        # one flap plate per number, its digits together, one hinge across
                num = s.split()[0] if s and s != "once" else "1"
                fn = e.font(st, 14, True, role="mono"); bw = tw(num, fn) + 12
                plate = QRectF(xx - bw, r.y() + r.height() / 2 - 11, bw, 22)
                e.box(p, plate, t["text"])
                put(p, plate.center().x(), cy(r, 14), num, fn, t["bg"], "c")
            elif cid == "name":
                put(p, xx, y, short_name(s, f, cw - 12), f, t["text"], w=cw - 12)
            elif cid in ("how", "kind"):
                up_ = s.upper() if cid == "how" and not BEG else s      # M-089: a kind of device is a sentence, not a code
                if tw(up_, fm) > cw - 12:       # caps are wider: keep the words whole instead of eliding them
                    up_ = s
                lines = e.wrap(up_, fm, cw - 12) if kind == "flow" else [up_]      # a long purpose takes two lines
                for k_, line in enumerate(lines):
                    put(p, xx, y + (16 * k_ - 8 if len(lines) > 1 else 0), line, fm,
                        t["warn"] if kind == "flow" and unencrypted(d) else t["muted"], w=cw - 12, raw=True)
            else:
                put(p, xx, y, s, fm, t["text"] if cid in ("down", "up", "data", "addr", "dur") else t["muted"], al, cw - 12)
    return paint


def signal_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; kind = ctx["kind"]
    e.box(p, QRectF(0, 4, w, h - 8), t["text"])
    f = e.font(st, 12, True, role="mono")
    rows = ctx["rows"]; lead = signal_lead(kind, rows[0] if rows else {})
    cols, fr = signal_cols(kind, rows[0].get("_hide", ()) if rows else ())
    fr = fit_address(cols, fr, w - 32 - lead, rows[0].get("_longip", "") if rows else "", e.font(st, 13, role="mono"))
    for (cid, lab, al), (cx, cw) in zip(cols, widths(fr, w - 32 - lead)):
        lab = e.T_(ctx["words"].get(cid, lab))
        x = 16 + lead + (cx if al == "l" else cx + cw - 12)
        e.text(p, x, h / 2 - 8, e.fit(lab, f, cw - 12), f, t["bg"], al, raw=True)
    if lead:
        e.text(p, 16, h / 2 - 8, "#", f, t["bg"], raw=True)


# ---- Atlas: stations, gazetteer, routes, plate ---------------------------------------------------------
def _ruler(p, x0, x1, y, vmax, t, st, labels=True, clear=0):
    """clear: x up to which a title sits on the label row; a tick label that would touch it is left out."""
    e = E(); f = e.font(st, 12, families=["Segoe UI Variable Text", "Segoe UI"])
    e.hline(p, x0, x1, y, t["text"], 1)
    top = max(vmax, 1) / atlas_at(max(vmax, 1), vmax)
    free = x1 + 10                              # labels are placed from the far end: each must end 10 px before the next begins
    for k in range(4, -1, -1):
        xx = x0 + (x1 - x0) * k / 4
        e.vline(p, xx, y - 4 if k else y - 6, y, t["text"], 1)
        if labels and k:
            txt = e.fmt_size(top * k / 4)
            wd = QFontMetricsF(f).horizontalAdvance(txt)
            left = xx - wd if k == 4 else xx - wd / 2
            if left > clear + 10 and left + wd <= free - 10:
                free = left
                e.text(p, xx, y - 20, txt, f, t["muted"], "r" if k == 4 else "c", raw=True)


def atlas_at(v, vmax):
    """Where v sits on the Atlas ruler, 0..1: the ruler ends at a round number at or above the busiest device."""
    return v / E().nice(max(vmax, 1))


ATLAS_VAL = 96          # Atlas devices: the width of the value column


def atlas_device(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); fn = e.font(st, 15); fs = e.font(st, 12, families=["Segoe UI Variable Text", "Segoe UI"])
    w = r.width(); x = r.x() + 28
    if sel:
        e.box(p, r.adjusted(14, 2, -6, -2), e.C(t["accent"], .10), t["accent"], 1)
    lx = r.x() + 20                           # the route line runs through every row
    e.vline(p, lx, r.y() if i else r.y() + r.height() / 2, r.bottom(), t["text"], 2)
    cyy = r.y() + r.height() / 2
    e.box(p, QRectF(lx - 6, cyy - 6, 12, 12), t["bg"], t["text"], 2, radius=6)
    if on(d):
        e.dot(p, lx, cyy, 2.5, t["text"])
    nm = put(p, x + 16, cyy - 10, d["name"], fn, t["text"], w=w * .30)
    s = sub_of(d, "device")
    end = x + 16 + nm
    if s:
        end += 10 + put(p, x + 16 + nm + 10, cyy - 7, s, e.font(st, 12, families=["Sitka Text", "Georgia"]), t["muted"], w=w * .2)
    ex = news(d)
    if ex:
        put(p, x + 16 + w * .52 - 10, cyy - 7, ex, fs, t["warn"], "r", w=w * .12, raw=False)
    ax = r.x() + w * .58 + 140                # the Address column: fixed 140 px, right-aligned, tabular
    put(p, ax - 12, cyy - 8, d["ip"], e.num_font(st, 14), t["text"], "r", 140)
    ipw = tw(d["ip"], e.num_font(st, 14))
    if ax - 12 - ipw - 10 > end + 14:           # a dotted leader carries the eye from the name to its address
        e.hline(p, end + 8, ax - 12 - ipw - 8, cyy + 5, t["text"], 1.2, .5, [1, 4])
    mx0, mx1 = ax + 12, r.right() - 24 - ATLAS_VAL         # the ruler: a tick-and-diamond on the map scale, no bars
    e.hline(p, ax + 4, mx0, cyy, t["muted"], 1, .6, [1, 3])     # the address leads on to the scale
    e.hline(p, mx0, mx1, cyy, t["muted"], 1, .6, [1, 3])
    px = mx0 + (mx1 - mx0) * atlas_at(total(d), vmax)         # linear, on the same domain as the ticks above
    e.hline(p, mx0, px, cyy, t["accent"], 2)                    # a leader from the scale's zero to the diamond
    p.setPen(Qt.NoPen); p.setBrush(e.C(t["accent"])); p.save(); p.translate(px, cyy); p.rotate(45)
    p.drawRect(QRectF(-4.5, -4.5, 9, 9)); p.restore(); p.setBrush(Qt.NoBrush)
    put(p, r.right() - 24, cyy - 8, e.fmt_size(total(d)), e.num_font(st, 12), t["muted"], "r", ATLAS_VAL - 12)   # M-232: one column
    e.hline(p, r.x() + 28, r.right() - 10, r.bottom() - .5, t["text"], 1, .12)


def atlas_head_device(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 12, families=["Segoe UI Variable Text", "Segoe UI"])
    ax = w * .58 + 140
    if not BEG:
        e.text(p, ax - 12, h - 20, e.T_("Address"), f, t["muted"], "r", raw=True)
    e.text(p, 48, h - 20, e.T_("Device"), f, t["muted"], raw=True)
    ttl = e.T_("Data moved")
    _ruler(p, ax + 12, w - 24 - ATLAS_VAL, h - 6, ctx["vmax"], t, st, labels=True)
    e.text(p, w - 24, 2, ttl, f, t["muted"], "r", raw=True)


def atlas_website(p, r, d, i, vmax, sel, t, dark, st):
    """A gazetteer: dot leaders to the count, a letter divider when the name list is alphabetical."""
    e = E(); fn = e.font(st, 15); fs = e.font(st, 12, families=["Sitka Text", "Georgia"])
    w = r.width(); x = r.x() + 20
    if sel:
        e.box(p, r.adjusted(10, 2, -6, -2), e.C(t["accent"], .10), t["accent"], 1)
    cy2 = r.y() + r.height() / 2
    if d.get("_letter"):                       # the letter stands in the margin, a hairline opens its group
        put(p, x - 2, cy2 - 15, d["_letter"], e.font(st, 22, True, families=["Sitka Text", "Georgia"]), t["accent"])
        e.hline(p, x, r.right() - 14, r.y() + 1, t["text"], 1, .4)
    elif d.get("ranked"):
        put(p, x - 2, cy2 - 9, "%d" % (i + 1), e.num_font(st, 14), t["accent"])
    nm = put(p, x + 28, cy2 - 15, d["name"], fn, t["text"], w=w * .4)
    right = d["pair"][1] if d.get("pair") else ""
    rw = tw(right, e.num_font(st, 14)) + 2
    sx = x + 28 + nm + 8
    ex = r.right() - 28 - rw - 8
    if ex > sx + 10:
        e.hline(p, sx, ex, cy2 - 4, t["text"], 1.2, .55, [1, 4])
    put(p, r.right() - 28, cy2 - 13, right, e.num_font(st, 14), t["text"], "r")
    put(p, x + 28, cy2 + 5, (e.T_("Used by") + " " + d["ip"]) if d["ip"] != "—" else "", fs, t["muted"], w=w * .6)


def atlas_flow(p, r, d, i, vmax, sel, t, dark, st):
    """A route: device on the left, an arc to the host on the right, the amount at the crest."""
    e = E(); fn = e.font(st, 14); f = e.font(st, 12, families=["Sitka Text", "Georgia"])
    w = r.width(); cyy = r.y() + r.height() - 16
    if sel:
        e.box(p, r.adjusted(8, 2, -6, -2), e.C(t["accent"], .10), t["accent"], 1)
    x0, x1 = r.x() + 24 + w * .20, r.right() - 24 - w * .49
    put(p, x0 - 12, cyy - 9, d["ip"], fn, t["text"], "r", w * .19)
    put(p, x1 + 12, cyy - 9, d["name"], fn, t["text"], w=w * .27)
    path = QPainterPath(); path.moveTo(x0, cyy); path.quadTo((x0 + x1) / 2, cyy - 30, x1, cyy)
    wt = 1 + 6 * math.sqrt(total(d) / max(vmax, total(d), 1))         # M-097: heavier = more data, seen as such (uns-A-R6-07)
    p.setPen(e.pen(t["text"], wt, None if d.get("open") else [1, 3], .85)); p.drawPath(path)
    for xx in (x0, x1):
        p.setBrush(e.C(t["bg"])); p.setPen(e.pen(t["text"], 1.6)); p.drawEllipse(QPointF(xx, cyy), 4, 4)
    p.setBrush(Qt.NoBrush)
    put(p, (x0 + x1) / 2, r.y() + 6, e.fmt_size(total(d)) + ("  ·  " + d["dur"] if d.get("dur") else ""), e.num_font(st, 12), t["muted"], "c")
    if not d["active"]:
        put(p, r.right() - 24, cyy - 8, e.T_(d["status"]), f, t["warn"], "r", w * .19)
    else:
        purpose_put(p, r.right() - 24, cyy - 8, d, f, t, w * .19, "r")


def atlas_remote(p, r, d, i, vmax, sel, t, dark, st):
    """A plate cell on a coarse grid, with its map reference."""
    e = E(); x, y, w, h = r.x() + 6, r.y() + 6, r.width() - 12, r.height() - 12
    e.box(p, QRectF(x, y, w, h), t["raised"] if sel else None, t["accent"] if sel else t["text"], 2 if sel else 1)
    e.box(p, QRectF(x + 3, y + 3, w - 6, h - 6), None, t["text"], 1, a=.35)
    f = e.font(st, 12, families=["Sitka Text", "Georgia"])
    ref = rank_no(d, i, "%d")
    put(p, x + 12, y + 10, ref, e.font(st, 20, True, families=["Sitka Text", "Georgia"]), t["accent"])
    put(p, x + w - 12, y + 12, e.fmt_size(total(d)), e.num_font(st, 13), t["text"], "r")
    put(p, x + 12, y + 44, d["name"], e.font(st, 15, True), t["text"], w=w - 24)
    put(p, x + 12, y + 66, " · ".join(s for s in (d["ip"], sub_of(d, "remote")) if s), f, t["muted"], w=w - 24)
    e.hline(p, x + 12, x + w - 12, y + 38, t["text"], 1, .3, [1, 3])


# ---- Scope: instrument readouts ------------------------------------------------------------------------
def _arc(p, cx, cy_, rad, frac, t, st, width=7):
    """A linear ring, full = the busiest; marks at each quarter. Too little traffic for an arc is a dot, never a false length."""
    e = E(); rect = QRectF(cx - rad, cy_ - rad, 2 * rad, 2 * rad)
    p.setPen(e.pen(t["text"], width, a=.18)); p.drawArc(rect, 225 * 16, -270 * 16)
    if frac >= .02:
        pn = e.pen(t["s1"], width); pn.setCapStyle(Qt.FlatCap); p.setPen(pn)
        p.drawArc(rect, 225 * 16, int(-270 * 16 * min(1.0, frac)))
    elif frac > 0:
        a = math.radians(225)
        e.dot(p, cx + math.cos(a) * rad, cy_ - math.sin(a) * rad, width / 2 + 1, t["s1"])
    for k in range(0, 5):
        a = math.radians(225 - 67.5 * k); c, s = math.cos(a), -math.sin(a)
        p.setPen(e.pen(t["text"], 1.5, a=.6))
        p.drawLine(QPointF(cx + c * (rad + 6), cy_ + s * (rad + 6)), QPointF(cx + c * (rad + 11), cy_ + s * (rad + 11)))


def scope_device(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); x, y, w, h = r.x() + 4, r.y() + 4, r.width() - 8, r.height() - 8
    e.box(p, QRectF(x, y, w, h), t["surf"], t["accent"] if sel else t["border"], 2 if sel else 1)
    f = e.font(st, 13, role="mono")
    if h < 150:                                   # a short page: a small dial at the left, the words beside it
        need = tw(d["ip"], f) + 2                 # the address is never cut: the dial gives it the room (hal-B-R4-02)
        rad = max(16, min(34, (h - 30) / 2, (w - 44 - need) / 2))
        _arc(p, x + 16 + rad, y + h / 2, rad, share(d, vmax), t, st, width=5)
        tx = x + 2 * rad + 36; tw_ = x + w - 8 - tx
        fnm = e.font(st, 13, True, role="mono")
        nm = d["name"]
        if " / " in nm and tw(nm, fnm) > tw_:
            nm = nm.split(" / ")[0]                # the first name whole, never a cut word (lang-R4-11)
        lines = e.wrap(nm, fnm, tw_, 2) if h >= 92 else [nm]
        top = y + h / 2 - (len(lines) * 17 + 34) / 2
        for k, s_ in enumerate(lines):
            put(p, tx, top + 17 * k, s_, fnm, t["text"], w=tw_)
        top += 17 * len(lines)
        put(p, tx, top, e.fmt_size(total(d)), e.num_font(st, 15, True, role="mono"), t["text"], w=tw_)
        put(p, tx, top + 18, d["ip"], f, t["muted"], w=tw_)
        if not (d["active"] and on(d)):
            e.box(p, QRectF(x + 8, y + 8, 7, 7), t["muted"] if d["active"] else t["warn"])
        return
    rad = min(w * .30, (h - 76) / 2 + 6)
    gx, gy = x + w / 2, y + 22 + rad + 8
    _arc(p, gx, gy, rad, share(d, vmax), t, st)
    put(p, gx, gy - 11, e.fmt_size(total(d)), e.num_font(st, 17, True, role="mono"), t["text"], "c")
    fnm = e.font(st, 13, True, role="mono")
    nm = d["name"]
    if " / " in nm and QFontMetricsF(fnm).horizontalAdvance(nm) > w - 16:
        nm = nm.split(" / ")[0]                  # "Su router / puerta de enlace": the first name fits whole, never a cut word
    put(p, x + w / 2, y + h - 40, nm, fnm, t["text"], "c", w - 16)
    put(p, x + w / 2, y + h - 22, d["ip"], f, t["muted"], "c", w - 16)
    if not (d["active"] and on(d)):
        e.box(p, QRectF(x + 8, y + 8, 7, 7), t["muted"] if d["active"] else t["warn"])


def scope_foot(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 12, role="mono")
    rows = ctx["rows"]; kind = ctx["kind"]
    parts = []                                          # the page head has the counts: only the scale is new here (uns-B-R2-02)
    if bool(rows) and rows[0].get("idle") and kind in ("device", "flow"):
        parts.append(ctx.get("stale") or e.T_("Last seen"))      # nothing is online "now": say how old the reading is
    if kind == "flow":                                  # what a full bar stands for: the busiest connection
        parts.append(e.T_("full bar = %s, square-root scale") % e.fmt_size(max(ctx["vmax"], 1)))
    if not parts:
        return                                          # nothing to add: no empty box
    e.box(p, QRectF(0, 4, w, h - 8), t["surf"], t["border"], 1)
    e.text(p, 16, h / 2 - 8, "   |   ".join(parts), f, t["text"], raw=True)


def scope_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 12, role="mono")
    e.hline(p, 0, w, h - .5, t["text"], 1, .3)
    kind = ctx["kind"]; hm = ctx["words"].get("title") or ""
    if kind == "website" and BEG:                       # Beginner: names and visits only; the share bar below is the one chart
        pass
    elif kind == "website":                               # the log axis the traces are drawn on: a label at each decade
        top = scope_top(ctx["vmax"]); x0, x1 = 16 + w * .26, w - 130
        for k in range(5):
            xx = x0 + (x1 - x0) * k / 4
            e.vline(p, xx, h - 8, h, t["muted"], 1)
            e.text(p, xx, h / 2 - 8, "%d" % (top * k // 4), f, t["muted"], "c" if k else "l", raw=True)
    if kind == "device":
        s_ = e.T_(hm).upper() + "   " + e.T_("full ring = busiest device, %s") % e.fmt_size(max(ctx["vmax"], 1))
    elif kind == "flow":                                  # each column named: the site's end and this network's (brutal-R5-04)
        s_ = e.T_("Connected to").upper()
        e.text(p, 16 + w * .25 - 8 + 8, h / 2 - 8, e.T_("Device").upper(), f, t["muted"], raw=True)
    else:
        s_ = e.T_(hm).upper() + ("  \u00b7  " + (e.T_("times contacted") if BEG else e.T_("visits")) if kind == "website" else "")
        if kind == "website" and QFontMetricsF(f).horizontalAdvance(s_) >= w * .26 - 14:
            s_ = e.T_(hm).upper()
    e.text(p, 16, h / 2 - 8, s_, f, t["muted"], raw=True)
    if kind == "flow":                                   # the key to the two-sided bars, over their centre line
        cx = w * .48
        rv, sn = e.T_("Download"), e.T_("Upload")
        if (cx - 22 - tw(rv, f) < 16 + w * .25 + tw(e.T_("Device").upper(), f) + 10
                or cx + 22 + tw(sn, f) > w * .63 - 4 - tw(e.T_("Data"), f) - 10):
            rv, sn = "\u2193", "\u2191"                   # no room for the words (French at 880): arrows by their colours
        e.box(p, QRectF(cx - 18, h / 2 - 4, 12, 8), t["s1"])
        e.text(p, cx - 22, h / 2 - 8, rv, f, t["muted"], "r", raw=True)
        e.box(p, QRectF(cx + 6, h / 2 - 4, 12, 8), t["s2"])
        e.text(p, cx + 22, h / 2 - 8, sn, f, t["muted"], raw=True)
        e.text(p, w * .63 - 4, h / 2 - 8, e.T_("Data"), f, t["muted"], "r", raw=True)
        e.text(p, w * .64 + 8, h / 2 - 8, e.T_("Purpose"), f, t["muted"], raw=True)
        e.text(p, w - 16, h / 2 - 8, e.T_("Open for"), f, t["muted"], "r", raw=True)


def scope_top(v):
    """The end of the websites' linear axis: the busiest site rounded up to four equal steps."""
    return max(4, -(-int(v) // 4) * 4)


def scope_sel(p, r, t):
    e = E()
    e.box(p, r, e.C(t["accent"], .24))
    e.box(p, QRectF(r.x(), r.y(), 3, r.height()), t["accent"])


def scope_website(p, r, d, i, vmax, sel, t, dark, st):
    """A contacts chart on a linear scale: one trace per site; quarters are the grid (M-059: a log scale with two ticks
    made 62 and 30 visits look alike)."""
    e = E(); f = e.font(st, 13, role="mono"); w = r.width(); cyy = r.y() + r.height() / 2
    if sel:
        scope_sel(p, r, t)
    x0, x1 = r.x() + 16 + w * .26, r.right() - 130           # 130: the value ("60 visits") keeps clear of the marker
    top = scope_top(vmax)
    for k in range(5 if not BEG else 0):                # a Beginner keeps the traces, without the numbered grid
        e.vline(p, x0 + (x1 - x0) * k / 4, r.y(), r.bottom(), t["text"], 1, .12, [1, 3])
    put(p, r.x() + 16, cy(r, 13), d["name"], f, t["text"], w=w * .26 - 14)
    v = max(total(d), 1)
    ex = x0 + (x1 - x0) * min(1, v / top)
    e.hline(p, x0, ex, cyy, t["s1"], 2)
    e.box(p, QRectF(ex - 3, cyy - 3, 6, 6), t["s1"])
    put(p, r.right() - 16, cy(r, 13), d["pair"][1] if d.get("pair") else "", e.num_font(st, 13, role="mono"), t["text"], "r")


def scope_flow(p, r, d, i, vmax, sel, t, dark, st):
    """Back-to-back spectrum: received grows left from the centre line, sent grows right; then the amount, what the connection
    is for (amber when it is not encrypted) and how long it has been open."""
    e = E(); f = e.font(st, 13, role="mono"); w = r.width(); cyy = r.y() + r.height() / 2
    if sel:
        scope_sel(p, r, t)
    if i % 2 == 0:
        e.box(p, r, e.C(t["text"], .04))
    put(p, r.x() + 16, cy(r, 13), d["name"], f, t["text"], w=w * .23)
    cx = r.x() + w * .48; half = w * .06            # the bars end before the next column begins
    e.vline(p, cx, r.y() + 3, r.bottom() - 3, t["text"], 1, .4)
    wd = lambda b: max(2, half * min(1, b / vmax) ** .5) if b and vmax else 0      # square root, as the key says: one huge link would flatten the rest
    e.box(p, QRectF(cx - wd(d["down"]), cyy - 4, wd(d["down"]), 8), t["s1"])
    e.box(p, QRectF(cx, cyy - 4, wd(d["up"]), 8), t["s2"])
    put(p, r.x() + w * .25 + 8, cy(r, 13), d["ip"], f, t["muted"], w=cx - half - 8 - (r.x() + w * .25 + 8))
    put(p, r.x() + w * .63 - 4, cy(r, 13), e.fmt_size(total(d)), f, t["text"], "r")
    dur = d.get("dur", "") or ""
    px = r.x() + w * .64 + 8; pw = r.right() - 16 - 88 - px
    if not d["active"]:
        put(p, px, cy(r, 13), d["status"], f, t["warn"], w=pw, raw=False)
    else:
        done = done_word(d)
        sw = tw(done, f) + 14 if done else 0      # its own word before the duration: the rows are otherwise identical
        if done:
            put(p, r.right() - 16 - 64, cy(r, 13), done, f, t["text"], "r")
        purpose_put(p, px, cy(r, 13), d, f, t, pw + 24 - sw, done=False)
    put(p, r.right() - 16, cy(r, 13), dur, f, t["muted"], "r")


def scope_remote(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); x, y, w, h = r.x() + 4, r.y() + 4, r.width() - 8, r.height() - 8
    e.box(p, QRectF(x, y, w, h), t["surf"], t["accent"] if sel else t["border"], 2 if sel else 1)
    f = e.font(st, 13, role="mono")
    put(p, x + 10, y + 6, d["ip"], e.font(st, 14, True, role="mono"), t["text"], w=w - 20)
    put(p, x + 10, y + 28, d["name"] if d["name"] != d["ip"] else sub_of(d, "remote"), f, t["muted"], w=w - 20)
    fig, nf = e.fmt_size(total(d)), e.num_font(st, 12, role="mono")
    segs(p, x + 10, y + h - 20, w - 28 - tw(fig, nf), 8, 12, 12 * part_of(total(d), vmax), t["s1"], e.C(t["text"], .15), gap=2)
    put(p, x + w - 10, y + h - 24, fig, nf, t["text"], "r")


# ---- Fiber: lanes and rails ----------------------------------------------------------------------------
def _glow_path(p, x0, x1, y, frac, t, st, a=1.0):
    e = E(); wd = 1.5 + 7 * min(1, frac ** .5)
    from PySide6.QtGui import QLinearGradient, QBrush
    g = QLinearGradient(x0, 0, x1, 0)
    g.setColorAt(0, e.C(t["s1"], .95 * a)); g.setColorAt(1, e.C(t["s3"], a))      # the value end is crisp: length is read there (dvz-B-R5-01)
    pn = e.pen(t["s1"], wd); pn.setBrush(QBrush(g)); pn.setCapStyle(Qt.RoundCap)
    p.setPen(e.pen(t["s1"], wd + 5, a=.10)); p.drawLine(QPointF(x0, y), QPointF(x1, y))
    p.setPen(pn); p.drawLine(QPointF(x0, y), QPointF(x1, y))


def kind_of(d):
    """A device's picture group from its plain-English class."""
    c = (d.get("cls0") or d.get("cls") or "").lower()      # the class itself, not a Beginner's words for it
    for g, words in (("router", ("router", "gateway", "modem")), ("phone", ("phone", "ipad", "tablet", "android")),
                     ("tv", ("tv", "stream", "console", "speaker")), ("printer", ("printer", "scanner")),
                     ("camera", ("camera", "doorbell")), ("computer", ("computer", "pc", "laptop", "mac", "windows", "nas", "server"))):
        if any(w in c for w in words):
            return g
    return "iot"


def kind_glyph(p, x, y, g, s, col, lw=1.6):
    """A small pictogram of a device group, centred on x, y, about s px (the lists' twin of the map's)."""
    e = E(); r = s / 2
    p.setBrush(Qt.NoBrush); p.setPen(e.pen(col, lw))
    if g == "phone":
        p.drawRoundedRect(QRectF(x - r * .45, y - r * .85, r * .9, r * 1.7), 2, 2)
    elif g in ("computer", "tv"):
        p.drawRect(QRectF(x - r * .9, y - r * .65, r * 1.8, r * 1.15)); p.drawLine(QPointF(x - r * .5, y + r * .85), QPointF(x + r * .5, y + r * .85))
    elif g == "printer":
        p.drawRect(QRectF(x - r * .9, y - r * .2, r * 1.8, r * .85)); p.drawRect(QRectF(x - r * .5, y - r * .85, r, r * .65))
    elif g == "camera":
        p.drawEllipse(QPointF(x, y), r * .8, r * .8); p.drawEllipse(QPointF(x, y), r * .3, r * .3)
    elif g == "router":
        p.drawRect(QRectF(x - r * .95, y - r * .05, r * 1.9, r * .75))
        p.drawLine(QPointF(x - r * .6, y - r * .05), QPointF(x - r * .8, y - r * .9)); p.drawLine(QPointF(x + r * .6, y - r * .05), QPointF(x + r * .8, y - r * .9))
    else:
        p.drawEllipse(QPointF(x, y), r * .6, r * .6); p.drawEllipse(QPointF(x, y), r * .15, r * .15)


def fiber_device(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); w = r.width(); cyy = r.y() + r.height() / 2
    if sel:
        e.box(p, r.adjusted(6, 2, -6, -2), e.C(t["accent"], .08), t["accent"], 1, radius=8)
    x = r.x() + 20
    e.box(p, QRectF(x, cyy - 14, 34, 28), t["raised"], t["border"], 1.5, radius=6)
    kind_glyph(p, x + 17, cyy, kind_of(d), 20, t["accent"] if on(d) else t["muted"])
    if not (d["active"] and on(d)):                   # the state that differs (uns-B-R3-02)
        e.dot(p, x + 40, cyy - 12, 3.5, t["border"] if d["active"] else t["warn"])
    fn, f = e.font(st, 14, True), e.font(st, 12)
    bits = [b for b in (d["ip"], news(d) or sub_of(d, "device")) if b]
    if len(bits) == 2 and tw(" · ".join(bits), f) > w * .36 - 92:       # a third line, the guess in its words (hal-B-R5-04)
        put(p, x + 52, cyy - 24, d["name"], fn, t["text"], w=w * .36 - 92)
        put(p, x + 52, cyy - 4, bits[0], f, t["muted"], w=w * .36 - 92)
        put(p, x + 52, cyy + 13, bits[1], f, t["muted"], w=w * .36 - 92)
    else:
        put(p, x + 52, cyy - 18, d["name"], fn, t["text"], w=w * .36 - 92)
        put(p, x + 52, cyy + 2, " · ".join(bits), f, t["muted"], w=w * .36 - 92)
    lx0, lx1 = r.x() + w * .36, r.right() - 110
    e.box(p, QRectF(lx0 - 8, cyy - 15, lx1 - lx0 + 16, 30), t["raised"], t["border"], 1, radius=15)     # the lane
    _glow_path(p, lx0 + 6, lx0 + 6 + (lx1 - lx0 - 12) * share(d, vmax), cyy, share(d, vmax), t, st)
    put(p, r.right() - 24, cyy - 9, e.fmt_size(total(d)), e.num_font(st, 14, True), t["text"], "r")


def fiber_website(p, r, d, i, vmax, sel, t, dark, st):
    """A lane per site, running out to the right edge: the Internet."""
    e = E(); w = r.width(); fn, f = e.font(st, 14, True), e.font(st, 12)
    if sel:
        e.box(p, r.adjusted(6, 2, -6, -2), e.C(t["accent"], .08), t["accent"], 1, radius=8)
    x = r.x() + 20; ly = r.bottom() - 13
    put(p, x, r.y() + 6, d["name"], fn, t["text"], w=w * .4)
    put(p, r.right() - 20, r.y() + 8, d["pair"][1] if d.get("pair") else "", f, t["muted"], "r", w * .2)
    e.hline(p, x, r.right() - 20, ly, t["border"], 1)
    _glow_path(p, x, x + max(12, (r.right() - 20 - x) * share(d, vmax)), ly, share(d, vmax), t, st)
    e.dot(p, x, ly, 3.5, t["s3"])


def website_head(left, right):
    """The heads of a site list with no columns to speak of (Atlas, Fiber): a bare "26 times" names what it counts (uxp-B-R6-01).
    left / right: the rows' own margins."""
    def paint(p, w, h, ctx):
        e = E(); t = ctx["t"]; f = e.font(ctx["st"], 12)
        e.text(p, left, h - 20, e.T_("Website"), f, t["muted"], raw=True)
        e.text(p, w - right, h - 20, e.T_("Times contacted" if BEG else "Visits"), f, t["muted"], "r", raw=True)
    return paint


def fiber_flow(p, r, d, i, vmax, sel, t, dark, st):
    """Two nodes and the link between them: device, link with the amount, host."""
    e = E(); w = r.width(); f = e.font(st, 13); cyy = r.y() + r.height() / 2
    if sel:
        e.box(p, r.adjusted(6, 2, -6, -2), e.C(t["accent"], .08), t["accent"], 1, radius=8)
    pw = max(170, w * .18)                      # the purpose, whole
    a0, a1 = r.x() + 20, r.x() + w * .21
    b0, b1 = r.x() + w * .46, r.right() - pw - 30
    for x0, x1, s in ((a0, a1, d["ip"]), (b0, b1, d["name"])):
        e.box(p, QRectF(x0, cyy - 13, x1 - x0, 26), t["raised"], t["border"], 1.2, radius=13)
        put(p, x0 + 12, cy(r, 13), s, f, t["text"], w=x1 - x0 - 24)
    col = t["s3"] if d["active"] else t["danger"]
    lw = 1.5 + 3 * min(1, share(d, vmax) ** .5)
    e.hline(p, a1, b0, cyy, col, lw, .9 if d.get("open") else .4, None if d.get("open") else [3, 3])
    put(p, (a1 + b0) / 2, cyy - 17, e.fmt_size(total(d)), e.num_font(st, 12), t["muted"], "c")
    put(p, (a1 + b0) / 2, cyy + 4, d.get("dur", ""), e.font(st, 12), t["muted"], "c")
    if not d["active"]:
        put(p, r.right() - 20, cy(r, 13), e.T_(d["status"]), e.font(st, 12), t["warn"], "r", pw)
    else:
        purpose_put(p, r.right() - 20, cy(r, 13), d, e.font(st, 12), t, pw, "r")


def fiber_flow_head(p, w, h, ctx):
    """What stands where on a link: nothing else says that the second figure is how long it has been open (fed-B-R2-07)."""
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 12, True); pw = max(170, w * .18)
    a1, b0 = w * .21, w * .46
    put(p, 32, h - 20, e.T_("Device"), f, t["muted"])
    put(p, (a1 + b0) / 2, h - 20, e.T_("Data") + " \u00b7 " + e.T_("Open for"), f, t["muted"], "c", b0 - a1)
    put(p, b0 + 12, h - 20, e.T_("Website"), f, t["muted"])
    put(p, w - 20, h - 20, e.T_("Purpose"), f, t["muted"], "r", pw)


def fiber_remote(p, r, d, i, vmax, sel, t, dark, st):
    """A vertical path: a spine down the left, a node and a branch to each host."""
    e = E(); w = r.width(); cyy = r.y() + r.height() / 2; sx = r.x() + 26
    e.vline(p, sx, r.y() if i else cyy, r.bottom(), t["s3"], 2, .6)
    if sel:
        e.box(p, r.adjusted(40, 3, -6, -3), e.C(t["accent"], .08), t["accent"], 1, radius=8)
    e.dot(p, sx, cyy, 5, t["s1"], ring=t["bg"])
    e.hline(p, sx, sx + 22, cyy, t["s3"], 1.5, .6)
    fn, f = e.font(st, 14, True), e.font(st, 12)
    put(p, sx + 34, cyy - 18, d["name"], fn, t["text"], w=w * .42)
    put(p, sx + 34, cyy + 2, " · ".join(s for s in (d["ip"], sub_of(d, "remote"), d.get("who", "")) if s and s not in (d["name"], "\u2014")), f, t["muted"], w=w * .42)
    put(p, r.right() - 24, cyy - 9, e.fmt_size(total(d)), e.num_font(st, 14, True), t["text"], "r")
    bx = sx + 34 + w * .44; bw = r.right() - 130 - bx           # M-123: the amount drawn across what was empty
    if bw > 60:
        e.box(p, QRectF(bx, cyy - 3, bw, 6), t["border"], radius=3)
        e.box(p, QRectF(bx, cyy - 3, max(4, bw * part_of(total(d), vmax)), 6), t["s1"], radius=3)


def register():
    reg("Sleek", "device", Spec("rows", 64, sleek_device, head=(26, scale_head(lambda w: (6 + (w - 12) * .44, (w - 12) * .38, w - 26)))))
    reg("Sleek", "website", Spec("tiles", 114, sleek_website, w=330, head=(26, sleek_website_head)))
    reg("Sleek", "flow", Spec("rows", 56, sleek_flow, head=(26, sleek_flow_head)))
    reg("Sleek", "remote", Spec("tiles", 88, sleek_remote, w=300, head=(26, sleek_remote_head)))
    for k, h in (("device", 36), ("website", 36), ("flow", 36), ("remote", 36)):
        reg("Signal", k, Spec("rows", h, signal_row(k), head=(32, signal_head)))
    reg("Atlas", "device", Spec("rows", 44, atlas_device, head=(46, atlas_head_device)))
    reg("Atlas", "website", Spec("rows", 50, atlas_website, head=(26, website_head(48, 28))))
    reg("Atlas", "flow", Spec("rows", 54, atlas_flow, head=(26, atlas_flow_head)))
    reg("Atlas", "remote", Spec("tiles", 100, atlas_remote, w=285))
    reg("Scope", "device", Spec("tiles", 190, scope_device, w=210, head=(26, scope_head), foot=(32, scope_foot)))
    reg("Scope", "website", Spec("rows", 30, scope_website, head=(26, scope_head), foot=(32, scope_foot)))
    reg("Scope", "flow", Spec("rows", 32, scope_flow, head=(26, scope_head), foot=(32, scope_foot)))
    reg("Scope", "remote", Spec("tiles", 92, scope_remote, w=250, head=(26, scope_head), foot=(32, scope_foot)))
    reg("Fiber", "device", Spec("rows", 68, fiber_device, head=(26, scale_head(lambda w: (w * .36 + 6, w - 110 - w * .36 - 12, w - 24)))))
    reg("Fiber", "website", Spec("rows", 44, fiber_website, head=(26, website_head(20, 20))))
    reg("Fiber", "flow", Spec("rows", 52, fiber_flow, head=(26, fiber_flow_head)))
    reg("Fiber", "remote", Spec("rows", 60, fiber_remote))
    p2 = sys.modules.get("mw_qt_tabs_lists_paint2")
    if p2 is not None:
        p2.register(sys.modules[__name__])
