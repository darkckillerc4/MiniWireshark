"""MiniWireshark V6 Modern on Qt: list compositions, part 2 (Blueprint, Studio, Swiss, Root, Phosphor).
Private helper of mw_qt_tabs_devices.py; see mw_qt_tabs_lists_paint.py for the Spec / registry."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QPainterPath

L = sys.modules["mw_qt_tabs_lists_paint"]
E, put, cy, val, news, share, total, sub_of, visited, widths, COLS = (
    L.E, L.put, L.cy, L.val, L.news, L.share, L.total, L.sub_of, L.visited, L.widths, L.COLS)
Spec = L.Spec


# ---- Blueprint: schedule, line list, callouts -----------------------------------------------------------
BP_FR = dict(device=(.25, .10, .27, .18, .10, .10), website=(.27, .20, .22, .15, .16),
             flow=(.10, .30, .22, .14, .12, .12), remote=(.30, .16, .20, .22, .12))
NO_W = 46


BP_FLOW = (.20, .04, .26, .26, .12, .12)      # device, arrow, to, purpose (the longest words), time, data


def bp_cols(kind, hide):
    """The schedule's columns and their widths without the hidden ones: "Used by" takes the room."""
    cols = list(COLS[kind]); fr = list(BP_FR[kind])
    for n in range(len(cols) - 1, -1, -1):
        if cols[n][0] in hide:
            to = next((i for i, c in enumerate(cols) if c[0] == "who"), 0)
            fr[to] += fr[n]; del cols[n], fr[n]
    return cols, fr


def blueprint_row(kind):
    def paint(p, r, d, i, vmax, sel, t, dark, st):
        e = E(); ink = t["text"]; f = e.font(st, 13); x0, w = r.x() + 8, r.width() - 16
        if sel:
            e.box(p, r, e.C(t["accent"], .14))
        e.hline(p, x0, x0 + w, r.bottom() - .5, ink, .6)
        e.vline(p, x0, r.y(), r.bottom(), ink, .6)
        e.vline(p, x0 + w, r.y(), r.bottom(), ink, .6)
        e.vline(p, x0 + NO_W, r.y(), r.bottom(), ink, .6)
        tag = dict(device="", website="S-", flow="L-", remote="H-")[kind]
        put(p, x0 + NO_W / 2, cy(r, 13), L.rank_no(d, i, "%d" if L.BEG else tag + "%02d"), e.num_font(st, 12), t["muted"], "c")
        cols, fr = bp_cols(kind, d.get("_hide", ()))
        for n, ((cid, _l, al), (cx, cw)) in enumerate(zip(cols, widths(fr, w - NO_W))):
            cx += x0 + NO_W
            if n:
                e.vline(p, cx, r.y(), r.bottom(), ink, .6)
            s, raw = val(d, kind, cid)
            if cid == "times":
                tw_ = QFontMetricsF(f).horizontalAdvance(s) + 4         # the words keep their whole width; the tally takes what is left
                hw = min(cw * .5, cw - 16 - tw_ - 10) * share(d, vmax)
                hw = max(5, hw) if total(d) else 0
                if hw >= 5:          # one bar in proportion: tally strokes read as units they were not (dvz-B-R3-08)
                    e.box(p, QRectF(cx + 8, r.y() + 10, hw, r.height() - 20), e.C(ink, .3), ink, 1)
                put(p, cx + cw - 8, cy(r, 13), s, f, ink, "r", cw - 16)
                continue
            pad = 8
            put(p, cx + (pad if al == "l" else cw - pad), cy(r, 13), s, f, t["muted"] if cid in ("kind", "how", "who") else ink,
                al, cw - 2 * pad, raw=cid not in ("state", "status", "kind", "how"))
    return paint


def blueprint_flow(p, r, d, i, vmax, sel, t, dark, st):
    """A line list: from, an arrow cell, to, purpose, time, data."""
    e = E(); ink = t["text"]; f = e.font(st, 13); x0, w = r.x() + 8, r.width() - 16
    if sel:
        e.box(p, r, e.C(t["accent"], .14))
    e.hline(p, x0, x0 + w, r.bottom() - .5, ink, .6)
    fr = BP_FLOW
    put(p, x0 + 23, cy(r, 13), ("%d" if L.BEG else "C-%03d") % (i + 1), e.num_font(st, 12), t["muted"], "c")
    e.vline(p, x0, r.y(), r.bottom(), ink, .6); e.vline(p, x0 + w, r.y(), r.bottom(), ink, .6); e.vline(p, x0 + NO_W, r.y(), r.bottom(), ink, .6)
    cells = [(d["ip"], "l", ink), (None, "c", ink), (d["name"], "l", ink), (sub_of(d, "flow"), "l", t["muted"]),
             (d.get("dur", ""), "r", ink), (e.fmt_size(total(d)), "r", ink)]
    for n, ((cx, cw), (s, al, col)) in enumerate(zip(widths(fr, w - NO_W), cells)):
        cx += x0 + NO_W
        if n:
            e.vline(p, cx, r.y(), r.bottom(), ink, .6)
        if s is None:
            L.arrow(p, cx + 8, cx + cw - 8, r.y() + r.height() / 2, ink if d["active"] else t["danger"], 1, 5)
            continue
        if n == 3:
            L.purpose_put(p, cx + 8, cy(r, 13), d, f if not L.done_word(d) else e.font(st, 12), t, cw - 16)
            continue
        put(p, cx + (8 if al == "l" else cw - 8), cy(r, 13), s, f, col, al, cw - 16)


def blueprint_remote(p, r, d, i, vmax, sel, t, dark, st):
    """A detail callout: a numbered circle, a leader, a title box."""
    e = E(); ink = t["text"]; x, y, w, h = r.x() + 8, r.y() + 8, r.width() - 16, r.height() - 16
    if sel:
        e.box(p, QRectF(x - 4, y - 4, w + 8, h + 8), e.C(t["accent"], .12))
    cx, cyy = x + 24, y + 24
    p.setPen(e.pen(ink, 1)); p.setBrush(e.C(t["bg"])); p.drawEllipse(QPointF(cx, cyy), 16, 16); p.setBrush(Qt.NoBrush)
    put(p, cx, cyy - 8, "%d" % (i + 1), e.num_font(st, 13), ink, "c")
    e.hline(p, cx + 16, x + 58, cyy, ink, .8)
    e.box(p, QRectF(x + 58, y, w - 58, h), None, ink, .8)
    e.hline(p, x + 58, x + w, y + 26, ink, .6)
    put(p, x + 66, y + 5, d["name"], e.font(st, 13, True), ink, w=w - 74)
    put(p, x + 66, y + 32, d["ip"], e.num_font(st, 12), t["muted"], w=w - 74)
    put(p, x + 66, y + 50, sub_of(d, "remote"), e.font(st, 12), t["muted"], w=w - 74)
    put(p, x + w - 8, y + h - 20, e.fmt_size(total(d)), e.num_font(st, 12), ink, "r")


def blueprint_device(p, r, d, i, vmax, sel, t, dark, st):
    """Blueprint Devices: an equipment schedule, not a grid. A drawing tag, the name over its kind and address, the device's share
    as a dimension line with arrowheads and witness lines, then the two figures; rows are separated by a dashed rule, never boxed."""
    e = E(); ink = t["text"]; fb = e.font(st, 13, True); fs = e.font(st, 12)
    x0, w = r.x() + 8, r.width() - 16
    if sel:
        e.box(p, r, e.C(t["accent"], .14))
    e.hline(p, x0, x0 + w, r.bottom() - .5, ink, .6, .55, [2, 3])
    x = x0
    if not L.BEG:                                          # the tag only in Advanced: Beginner has no drawing numbers
        e.box(p, QRectF(x0, r.y() + (r.height() - 22) / 2, 44, 22), None, ink, .8)
        put(p, x0 + 22, cy(r, 12), L.rank_no(d, i, "%d" if L.BEG else "D-%02d"), e.num_font(st, 12), t["muted"], "c")
        x += 56
    nw = max(120, w * .40 - (x - x0) - 8)
    put(p, x, r.y() + 6, d["name"], fb, ink, w=nw)
    # "Idle" closes this line: in the share column it sat on the dimension line, in the ink that means danger (uns-B-R5-01)
    put(p, x, r.y() + 24, " \u00b7 ".join(s_ for s_ in (val(d, "device", "kind")[0] if val(d, "device", "kind")[0] != d["name"] else "", d["ip"], news(d)) if s_), fs, t["muted"], w=nw, raw=True)
    dx0, dx1 = x0 + w * .40, x0 + w * .64
    y = r.center().y(); part = L.part_of(total(d), d.get("_sum", 0))
    e.hline(p, dx0, dx1, y, ink, 1, .3, [2, 3])
    e.vline(p, dx0, y - 9, y + 9, ink, 1)
    if total(d) > 0:
        e.box(p, QRectF(dx0, y - 3, max(1.0, (dx1 - dx0) * part), 6), ink)
    if d.get("_sum"):
        pc = L.pct(total(d), d["_sum"])
        put(p, dx1 + 10, cy(r, 13), pc, e.num_font(st, 12), ink, w=48)
    put(p, x0 + w * .84, cy(r, 13), e.fmt_size(d["down"]), e.num_font(st, 13), ink, "r", w * .12)
    put(p, x0 + w - 8, cy(r, 13), e.fmt_size(d["up"]), e.num_font(st, 13), t["muted"], "r", w * .12)


def blueprint_device_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; ink = t["text"]; f = e.font(st, 12, True)
    x0 = 8; ww = w - 16
    off = 0 if L.BEG else 56
    e.text(p, x0 + off, h / 2 - 8, e.T_("Device"), f, ink, raw=True)
    e.text(p, x0 + ww * .40, h / 2 - 8, e.T_("Share of all traffic"), f, ink, raw=True)
    e.text(p, x0 + ww * .84, h / 2 - 8, e.T_("Download"), f, ink, "r", raw=True)
    e.text(p, x0 + ww - 8, h / 2 - 8, e.T_("Upload"), f, ink, "r", raw=True)
    e.hline(p, x0, x0 + ww, h - 6, ink, 2)
    e.hline(p, x0, x0 + ww, h - 2, ink, .6)


def blueprint_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; ink = t["text"]; f = e.font(st, 12, True); kind = ctx["kind"]
    x0 = 8; e.box(p, QRectF(x0, 2, w - 16, h - 4), t["raised"], ink, .6)
    e.text(p, x0 + NO_W / 2, h / 2 - 8, "#" if L.BEG else e.T_("No."), f, ink, "c", raw=True)
    rows = ctx["rows"]
    cols, fr = bp_cols(kind, rows[0].get("_hide", ()) if rows else ())
    if kind == "flow":
        fr = BP_FLOW
        cols = [("who", "Device", "l"), ("x", "", "c"), ("name", "Connected to", "l"), ("kind", "Purpose", "l"), ("dur", "Open for", "r"), ("data", "Data", "r")]
    for (cid, lab, al), (cx, cw) in zip(cols, widths(fr, w - 16 - NO_W)):
        cx += x0 + NO_W
        e.vline(p, cx, 2, h - 2, ink, .6)
        if lab:
            if cid == "times" and L.BEG:         # the cells say "26 times": the head uses that word (uxp-B-R5-04)
                lab = "Times contacted"
            e.text(p, cx + (8 if al == "l" else cw - 8), h / 2 - 8, e.fit(e.T_(ctx["words"].get(cid, lab)), f, cw - 16), f, ink, al, raw=True)
    e.vline(p, x0 + NO_W, 2, h - 2, ink, .6)


def blueprint_foot(p, w, h, ctx):
    """The title block: the drawing's own corner box, with the one figure the page's head has not said (uns-B-R5-03):
    the sheet and the count of items stand there already."""
    e = E(); t = ctx["t"]; st = ctx["st"]; ink = t["text"]; f = e.font(st, 12); fb = e.font(st, 13, True)
    bw = min(w - 16, 180)
    x0 = w - 8 - bw
    e.box(p, QRectF(x0, 8, bw, h - 12), None, ink, 1)
    visits = ctx["kind"] == "website"
    lab = e.T_("Times contacted" if L.BEG else "Visits") if visits else e.T_("Data moved")
    tot = sum(total(d) for d in ctx["rows"])
    e.text(p, x0 + 8, 12, lab, f, t["muted"], raw=True)
    put(p, x0 + 8, 30, "%d" % tot if visits else e.fmt_size(tot), fb, ink, w=bw - 14)


# ---- Studio: channel strips, patch bay -------------------------------------------------------------------
def _plate(p, x, y, w, h, sel, t, st):
    e = E()
    e.box(p, QRectF(x, y, w, h), t["raised"], t["accent"] if sel else t["border"], 2 if sel else 1, radius=3)
    e.hline(p, x + 1, x + w - 1, y + 1.5, t["text"], 1, .18)


def studio_device(p, r, d, i, vmax, sel, t, dark, st):
    """A mixer channel strip: name, address, kind and share on top; a Download and an Upload meter, each with its number under it.
    Both meters share one scale, full for the largest figure on the page (dvz-B-R4-02); a small one keeps a lit segment."""
    e = E(); x, y, w, h = r.x() + 6, r.y() + 6, r.width() - 12, r.height() - 12
    _plate(p, x, y, w, h, sel, t, st)
    f = e.font(st, 13, True)
    name = d["name"]
    if max(QFontMetricsF(f).horizontalAdvance(s_) for s_ in name.split() or [""]) > w - 16:
        name = name.replace("-", "- ")
    ln = e.wrap(name, f, w - 16, 3)
    if any(QFontMetricsF(f).horizontalAdvance(s_) > w - 16 for s_ in ln):         # one long word ("DESKTOP-GUEST7Q"): a size down, never a cut name
        f = e.font(st, 11, True); ln = e.wrap(name, f, w - 10, 3)
    cyy = y + 10                                                  # fixed slots: every strip's address, kind and share line up
    for s in ln:
        put(p, x + w / 2, cyy, s, f, t["text"], "c", w - 10)
        cyy += 17
    if h < 250:                  # the smallest window: no room for meters, so the strip says its figures (880x560)
        whole = d.get("_sum", 0)
        yy = max(cyy + 2, y + 44)
        if whole:
            put(p, x + w / 2, yy, L.pct(total(d), whole), e.num_font(st, 15, True), t["text"], "c", w - 12); yy += 22
        for key, mark in (("down", "\u2193 "), ("up", "\u2191 ")):
            if yy + 16 <= y + h:
                put(p, x + w / 2, yy, mark + e.fmt_size(d[key]), e.num_font(st, 12, True), t["text"], "c", w - 6); yy += 17
        return
    put(p, x + w / 2, y + 63, d["ip"], e.num_font(st, 12), t["muted"], "c", w - 12)
    cyy = y + 83
    fk = e.font(st, 12)
    kind, kw = sub_of(d, "device"), w - 16
    if any(QFontMetricsF(fk).horizontalAdvance(s_) > kw for s_ in kind.split()):      # "(almacenamiento": a size down, never a cut word
        fk, kw = e.font(st, 10), w - 8
    for s in e.wrap(kind, fk, kw, 3):
        put(p, x + w / 2, cyy, s, fk, t["muted"], "c", w - 6)
        cyy += 16
    whole = d.get("_sum", 0)
    if whole:
        put(p, x + w / 2, y + 134, L.pct(total(d), whole), e.num_font(st, 15, True), t["text"], "c", w - 12)
    top = y + 154                                               # the meters start on one line across the rack
    my, mh = top + 18, max(30, h - 154 - 18 - 48)
    n = max(8, int(mh // 5))
    on_ = t["muted"] if d.get("idle") else t["text"]        # stopped: the last reading, not lit
    half = w / 2
    fw = e.font(st, 11)          # a plate too narrow for both words: arrows, and the line over the rack says which is which
    centred = sum(L.tw(e.T_(s_), fw) for s_ in ("Download", "Upload")) + 8 <= w and max(
        L.tw(e.T_(s_), fw) for s_ in ("Download", "Upload")) <= half - 2
    mx = max(1, d.get("_md", vmax), d.get("_mu", vmax))
    for k, (key, word) in enumerate((("down", e.T_("Download")), ("up", e.T_("Upload")))):
        cx = x + half * k + half / 2
        lit = n * L.part_of(d[key], mx)
        if d[key]:
            lit = max(1, lit)
        put(p, cx, top, word if centred else "\u2193\u2191"[k], fw, t["muted"], "c")
        L.vsegs(p, cx - 11, my, 22, mh, n, lit, on_, t["surf"], 2, 1)
        put(p, cx, my + mh + 4, e.fmt_size(d[key]), e.num_font(st, 12, True), t["text"], "c", half - 2)
    if not d["active"] or d.get("idle"):                        # a word only when it is news: not Active
        word = e.T_("Last seen") if d["active"] else e.T_("Quiet")
        put(p, x + w / 2, y + h - 22, word, e.font(st, 12), t["muted"], "c", w - 8)


def studio_device_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]
    s = "\u2193 %s  \u2191 %s  \u00b7  %s" % (e.T_("Download"), e.T_("Upload"), e.T_("One scale for both meters. % = share of all traffic."))
    e.text(p, 0, h / 2 - 8, s, e.font(st, 12), t["muted"], raw=True)


def studio_website(p, r, d, i, vmax, sel, t, dark, st):
    """A channel strip per site, the only place the sites are listed: name and who used it on the left, an LED meter to the busiest
    site, the visits and the share on the right. (The share band under the list is off for Studio websites: no name or share twice.)"""
    e = E(); x, y, w, h = r.x() + 5, r.y() + 5, r.width() - 10, r.height() - 10
    _plate(p, x, y, w, h, sel, t, st)
    nm, _s, tail = d["name"].partition(" \u00b7 ")
    lw = min(360, w * .34)
    if h < 60:                                     # the smallest window: one short strip, site over who used it
        who = d.get("ip", "")
        put(p, x + 16, y + (h - 32) / 2, nm, e.font(st, 13, True), t["text"], "l", lw - 16, raw=True)
        put(p, x + 16, y + (h - 32) / 2 + 17, (e.T_("Used by") + " " + who) if who and who != "\u2014" else "", e.font(st, 11), t["muted"], "l", lw - 16, raw=True)
        nf = e.num_font(st, 13, True)
        x0, x1 = x + lw + 16, x + w - 130
        n = max(8, int((x1 - x0) // 17))
        L.segs(p, x0, y + h / 2 - 7, x1 - x0, 14, n, n * L.part_of(total(d), vmax), t["accent"], e.C(t["muted"], .22), 3, 2)
        said = e.T_("Not encrypted") if not d["active"] else L.visits(d.get("req", 0)) if d.get("req") is not None else d.get("big", "")
        put(p, x + w - 12, y + h / 2 - 9, said, nf, t["warn"] if not d["active"] else t["text"], "r", 112, raw=True)
        return
    put(p, x + 16, y + 16, nm, e.font(st, 16, True), t["text"], "l", lw - 16, raw=True)
    who = d.get("ip", "")
    sub = (e.T_("Used by") + " " + who) if who and who != "\u2014" else ""
    put(p, x + 16, y + 40, tail, e.font(st, 12), t["muted"], "l", lw - 16, raw=True)
    put(p, x + 16, y + 58 if tail else y + 40, sub, e.font(st, 12), t["muted"], "l", lw - 16, raw=True)
    nf = e.num_font(st, 15, True)
    cw = max(112, L.tw(L.visits(88888), nf) + 2, L.tw(e.T_("Not encrypted"), e.font(st, 12)) + 2)    # a count is never cut
    x0, x1 = x + lw + 16, x + w - 18 - cw
    n = max(8, int((x1 - x0) // 17)); lit = n * L.part_of(total(d), vmax)
    L.segs(p, x0, y + h / 2 - 12, x1 - x0, 24, n, lit, t["accent"], e.C(t["muted"], .22), 3, 2)
    put(p, x + w - 16, y + h / 2 - 20, L.visits(d.get("req", 0)) if d.get("req") is not None else d.get("big", ""), nf, t["text"], "r", cw)
    if not d["active"]:
        put(p, x + w - 16, y + h / 2 + 2, e.T_("Not encrypted"), e.font(st, 12), t["warn"], "r", cw, raw=True)


def studio_website_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]                  # M-060: what a full meter stands for, as on Devices
    e.text(p, 0, h / 2 - 8, e.T_("Full meter = busiest site (%s).") % L.visits(ctx["vmax"]), e.font(st, 12), t["muted"], raw=True)


def studio_cols(x, w):
    """Device | jack ~ jack | Website over its purpose | Data | Open for."""
    return dict(dev=x, dev_w=w * .19, a=x + w * .22, b=x + w * .31, site=x + w * .31 + 20, site_w=w * .46 - 20, data=x + w * .88, dur=x + w)


def studio_flow_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 12, True); g = studio_cols(12, w - 16 - 26)
    e.hline(p, 12, w - 12, h - .5, t["border"], 1)
    put(p, g["dev"], h - 22, e.T_("Device"), f, t["muted"], w=g["dev_w"])
    put(p, g["site"], h - 34, e.T_("Website"), f, t["muted"], w=g["site_w"])
    put(p, g["site"], h - 18, e.T_("Purpose"), e.font(st, 11), t["muted"], w=g["site_w"])
    put(p, g["data"], h - 22, e.T_("Data"), f, t["muted"], "r", 100)
    put(p, g["dur"], h - 22, e.T_("Open for"), f, t["muted"], "r", w * .11)


def studio_flow(p, r, d, i, vmax, sel, t, dark, st):
    """A patch cable: a jack at each end and a thin faint cable (its weight says nothing); the bytes have their own column."""
    e = E(); g = studio_cols(r.x() + 12, r.width() - 26); cyy = r.y() + r.height() / 2; f = e.font(st, 13)
    if sel:
        e.box(p, r.adjusted(4, 2, -4, -2), e.C(t["accent"], .10), t["accent"], 1)
    put(p, g["dev"], cyy - 8, d["ip"], f, t["text"], w=g["dev_w"])
    a, b = g["a"], g["b"]
    path = QPainterPath(); path.moveTo(a, cyy); path.cubicTo(a + 30, cyy + 12, b - 30, cyy + 12, b, cyy)
    p.save(); p.setBrush(Qt.NoBrush)
    p.setPen(e.pen(t["text"] if d["active"] else t["danger"], 1.5, None if d.get("open") else [4, 3], .45)); p.drawPath(path); p.restore()
    for xx in (a, b):
        e.box(p, QRectF(xx - 7, cyy - 7, 14, 14), t["surf"], t["text"], 1.5, radius=7)
        e.box(p, QRectF(xx - 2.5, cyy - 2.5, 5, 5), t["text"], radius=3)
    use = sub_of(d, "flow") or L.done_word(d)
    put(p, g["site"], cyy - (17 if use else 8), d["name"], f, t["text"], w=g["site_w"])
    if use:
        L.purpose_put(p, g["site"], cyy + 2, d, e.font(st, 11), t, g["site_w"])
    put(p, g["data"], cyy - 8, e.fmt_size(total(d)), e.num_font(st, 12), t["text"], "r", 100)
    put(p, g["dur"], cyy - 8, d.get("dur", ""), e.font(st, 12), t["muted"], "r", r.width() * .11)
    e.hline(p, r.x() + 12, r.right() - 12, r.bottom() - .5, t["border"], 1)


def studio_remote(p, r, d, i, vmax, sel, t, dark, st):
    """A patch-bay jack with its label strip."""
    e = E(); x, y, w, h = r.x() + 5, r.y() + 5, r.width() - 10, r.height() - 10
    _plate(p, x, y, w, h, sel, t, st)
    cx, cyy = x + 26, y + h / 2 - 8
    e.box(p, QRectF(cx - 12, cyy - 12, 24, 24), t["surf"], t["text"], 1.5, radius=12)
    e.box(p, QRectF(cx - 6, cyy - 6, 12, 12), t["text"] if total(d) else t["border"], radius=6)
    put(p, x + 50, y + 10, d["name"], e.font(st, 13, True), t["text"], w=w - 58)
    fig, nf = e.fmt_size(total(d)), e.num_font(st, 13, True)
    put(p, x + w - 10, y + 29, fig, nf, t["text"], "r")
    put(p, x + 50, y + 30, d["ip"], e.num_font(st, 12), t["muted"], w=w - 68 - L.tw(fig, nf))
    e.box(p, QRectF(x + 10, y + h - 20, w - 20, 10), t["surf"])
    L.segs(p, x + 10, y + h - 20, w - 20, 10, 16, 16 * L.part_of(total(d), vmax), t["text"], e.C(t["muted"], .22), 2, 1)


def studio_remote_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]
    e.text(p, 0, h / 2 - 8, e.T_("Full meter = busiest host (%s).") % e.fmt_size(ctx["vmax"]), e.font(st, 12), t["muted"], raw=True)


# ---- Swiss: grid, poster, ledger ------------------------------------------------------------------------
def swiss_device(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); ink = t["text"]; x, w = r.x() + 8, r.width() - 16
    if sel:
        e.box(p, r, e.C(t["accent"], .12))
    e.hline(p, x, x + w, r.bottom() - .5, ink, 1)
    col = w / 12
    sub = "  \u00b7  ".join(s for s in (d["ip"], sub_of(d, "device"), news(d)) if s)
    put(p, x, r.y() + (9 if sub else 17), d["name"], e.font(st, 17, True), ink, w=col * 5 - 12)
    put(p, x, r.y() + 32, sub, e.font(st, 13), t["muted"], w=col * 5 - 12)
    put(p, x + w - 4, r.y() + 18, e.fmt_size(total(d)), e.num_font(st, 17, True), ink, "r")
    bx, bw = x + col * 5, col * 5.4                    # a bar to the busiest device; the figure at the right is its value
    e.box(p, QRectF(bx, r.y() + 23, bw, 11), e.C(t["muted"], .18))
    if total(d):
        e.box(p, QRectF(bx, r.y() + 23, max(2, bw * L.part_of(total(d), vmax)), 11), ink if not d.get("idle") else t["muted"])


def swiss_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; ink = t["text"]; f = e.font(st, 12, True); x = 8; ww = w - 16; col = ww / 12
    kind = ctx["kind"]
    e.hline(p, 0, w, h - 1, ink, 2)   # one rule, edge to edge of its sheet (imp-A-R3-03)
    heads = dict(device=((0, "name", "l"), (5, "down", "l"), (12, "total", "r")),
                 website=((1.2, "name", "l"), (12, "times", "r")),
                 flow=((0, "who", "l"), (3, "name", "l"), (8.8, "dur", "r"), (8.95, "kind", "l"), (12, "data", "r")),
                 remote=((0.7, "name", "l"), (5.8, "down", "l"), (12, "total", "r")))[kind]
    for c, cid, al in heads:
        lab = ctx["words"].get(cid, dict((a, b) for a, b, _ in COLS[kind]).get(cid, ""))
        if cid == "down":
            lab = ctx["words"].get("data", "Data moved")
        elif cid == "total":
            lab = "Total"
        e.text(p, x + col * c, h - 22, e.T_(lab), f, ink, al, raw=True)


def swiss_website(p, r, d, i, vmax, sel, t, dark, st):
    """A poster list: the site in 32 px, the count as a quiet numeral, no bars."""
    e = E(); ink = t["text"]; x, w = r.x() + 8, r.width() - 16; col = w / 12
    if sel:
        e.box(p, r, e.C(t["accent"], .12))
    e.hline(p, x, x + w, r.bottom() - .5, ink, 1)
    put(p, x, r.y() + 11, L.rank_no(d, i), e.num_font(st, 14), t["muted"])
    put(p, x + col * 1.2, r.y() + 8, d["name"], e.font(st, 20, True), ink, w=col * 7)
    who = d.get("ip", "")                                 # the count stands once, in its column
    put(p, x + col * 1.2, r.y() + 34, e.T_("Used by") + " " + who if who and who != "\u2014" else "", e.font(st, 13), t["muted"], w=col * 8)
    put(p, x + w - 4, r.y() + 10, d["pair"][1] if d.get("pair") else "", e.num_font(st, 18, True), ink, "r")
    if not d["active"]:
        put(p, x + w - 4, r.y() + 34, e.T_("Not encrypted"), e.font(st, 13), ink, "r", raw=True)


def swiss_flow(p, r, d, i, vmax, sel, t, dark, st):
    e = E(); ink = t["text"]; x, w = r.x() + 8, r.width() - 16; col = w / 12; f = e.font(st, 14)
    if sel:
        e.box(p, r, e.C(t["accent"], .12))
    head = d.get("_first") or r.y() <= 1                  # the name again at the top of a scrolled page
    e.hline(p, x if d.get("_last") else x + col * 3, x + w, r.bottom() - .5, ink, 2 if d.get("_last") else .5)
    if head:
        put(p, x, cy(r, 17), d["ip"], e.font(st, 17, True), ink, w=col * 3 - 12)
    nx = x + col * 3
    if not (d.get("open") and d["active"]) or d.get("idle"):
        word = L.state_word(d, "flow")
        put(p, x + col * 7.0, cy(r, 13), word, e.font(st, 13, True), ink, w=col * 1.15, raw=False)
    put(p, nx, cy(r, 14), d["name"], f, ink, w=col * 3.9)
    put(p, x + col * 8.8, cy(r, 14), d.get("dur", ""), e.num_font(st, 14), ink, "r")
    plain = e.T_("not encrypted") in d.get("cls", "")
    amount, fa = e.fmt_size(total(d)), e.num_font(st, 14, True)
    px, fp = x + col * 8.95, e.font(st, 13, plain)
    lines = e.wrap(sub_of(d, "flow"), fp, x + w - 4 - L.tw(amount, fa) - 8 - px)      # up to this row's own figure; a longer purpose takes two lines
    for n, line in enumerate(lines):
        put(p, px, cy(r, 13) + (17 * n - 8 if len(lines) > 1 else 0), line, fp, t["warn"] if plain else t["muted"])
    put(p, x + w - 4, cy(r, 14), amount, fa, ink, "r")


def swiss_remote(p, r, d, i, vmax, sel, t, dark, st):
    """A ranked list: number, host, a hairline bar to the busiest host, the amount."""
    e = E(); ink = t["text"]; x, w = r.x() + 8, r.width() - 16; col = w / 12
    if sel:
        e.box(p, r, e.C(t["accent"], .12))
    e.hline(p, x, x + w, r.bottom() - .5, ink, 1)
    put(p, x, r.y() + 9, L.rank_no(d, i), e.num_font(st, 14), t["muted"])
    put(p, x + col * .7, r.y() + 6, d["name"], e.font(st, 17, True), ink, w=col * 5 - 12)
    put(p, x + col * .7, r.y() + 29, " · ".join(s for s in (d["ip"], sub_of(d, "remote")) if s and s != d["name"]), e.font(st, 13), t["muted"], w=col * 5 - 12)
    bx, bw = x + col * 5.8, col * 4.6
    e.hline(p, bx, bx + bw, r.y() + r.height() / 2, ink, 1, .25)
    e.box(p, QRectF(bx, r.y() + r.height() / 2 - 2, max(2, bw * L.part_of(total(d), vmax)), 4), ink)
    put(p, x + w - 4, r.y() + 15, e.fmt_size(total(d)), e.num_font(st, 17, True), ink, "r")


# ---- Root: ps / netstat / tcpdump / ls -l ------------------------------------------------------------------
def _term_row(p, r, t, sel, f, e):
    if sel:
        e.box(p, r, t["text"])
    return t["bg"] if sel else t["text"], t["bg"] if sel else t["muted"]


def root_cols(w, ch, grow=0):
    """Character columns of Root's Devices (ps): the speed meter takes what the width allows; the legend uses the same."""
    cw = w / ch
    kw = 30 if cw >= 150 else 22 if cw >= 126 else 0      # the kind, where the page has room for it (its longest word whole)
    # the share's figure sits right after its bar, under one head; Download and Upload follow, each 10 wide and set to the
    # right (dvz-C-R5-01, imp-C-R5-03, uxp-C-R5-04)
    if not kw and cw >= 108:      # no room for both: the bar repeats the share figure, the kind says something new
        return dict(kind=28, ip=55, bar=73, nbar=0, pc=73, rx=84, tx=96)      # PART and TÉLÉCHARGEMENT never touch (hal-C-R6-01)
    grow = int(max(0, min(grow, cw - 52 - kw - 44 - 6)))     # a name with its state word takes room from the share bar
    bar = 52 + kw + grow
    n = int(max(6, min(40, cw - bar - 44)))
    pc = bar + n + 2
    return dict(kind=28 + grow if kw else 0, ip=28 + kw + (6 if not kw else 0) + grow, bar=bar, nbar=n, pc=pc, rx=pc + 7, tx=pc + 19)


def root_flow_cols(w, ch):
    """Root's Connections in characters: the host, the state (only news), the purpose where 16 characters fit, the data at the right."""
    cw = int(w / ch)
    nto = max(18, min(34, cw - 34 - 14 - 24 - 9))
    state = 34 + nto + 1
    pur = state + 14
    npur = cw - pur - 9
    return dict(nto=nto, state=state, pur=pur, npur=npur if npur >= 16 else 0)


def phos_flow_cols(w, ch):
    """The same for Phosphor's call log: duration, to, status, device, purpose, data."""
    cw = int(w / ch)
    nto = max(18, min(32, int(cw * .25)))
    state = 12 + nto + 1
    dev = state + 12
    ndev = max(14, min(22, cw - dev - 9))
    pur = dev + ndev + 1
    npur = cw - pur - 9
    return dict(nto=nto, state=state, dev=dev, ndev=ndev, pur=pur, npur=npur if npur >= 16 else 0)


def root_row(kind):
    def paint(p, r, d, i, vmax, sel, t, dark, st):
        e = E(); f = e.font(st, 13, role="mono"); ch = QFontMetricsF_adv(f)
        ink, mute = _term_row(p, r, t, sel, f, e)
        x = r.x() + 12; y = cy(r, 13); w = r.width() - 24
        def c(n):                      # n characters from the left
            return x + ch * n
        if kind == "device":           # ps: STAT NAME IP [bar] SIZE
            g = root_cols(w, ch, d.get("_grow", 0))
            put(p, c(0), y, "\u25cf" if L.on(d) else "\u25cb", f, ink)
            ex = news(d)
            room = ch * ((g["kind"] or g["ip"]) - 4) - (L.tw(ex, f) + ch * 2 if ex else 0)
            a = put(p, c(3), y, d["name"], f, ink, w=room)
            if ex:
                put(p, c(3) + a + ch * 2, y, ex, f, ink if sel else mute, raw=False)      # idle is no warning; no stray column
            if g["kind"]:
                put(p, c(g["kind"]), y, val(d, "device", "kind")[0], f, mute, w=ch * ((g["bar"] if L.BEG else g["ip"]) - g["kind"] - 1))
            put(p, c(g["ip"]), y, d["ip"], f, mute, w=ch * 16)
            n = g["nbar"]; part = total(d) / max(1, d.get("_sum", 1)); lit = round(part * n) if part >= .01 else 0
            if not n:
                pass
            elif L.BEG:                                  # plain: blocks on a track, so the whole is seen (dvz-C-R6-04)
                bar = QRectF(c(g["bar"]), r.center().y() - 6, ch * n, 12)
                e.box(p, bar, e.C(mute, .22))
                if lit:
                    bar.setWidth(ch * lit); e.box(p, bar, mute if not sel else ink)
            else:
                put(p, c(g["bar"]), y, "[" + "|" * lit + " " * (n - lit) + "]", f, mute if not sel else ink)
            put(p, c(g["rx"] + 10), y, e.fmt_size(d["down"]), f, ink, "r", ch * 10)
            put(p, c(g["tx"] + 10), y, e.fmt_size(d["up"]), f, ink, "r", ch * 10)
            put(p, c(g["pc"] + 5), y, L.pct(total(d), d["_sum"]) if d.get("_sum") else "", f, mute, "r", ch * 5)
        elif kind == "website":        # netstat: Proto Local Foreign State
            put(p, c(0), y, d["name"], f, ink, w=ch * 34)
            put(p, c(46), y, (d["pair"][1] if d.get("pair") else ""), f, ink, "r", ch * 12)       # figures end together (usr-adv-R5-02)
            put(p, c(50), y, d["ip"], f, mute if d["active"] else t["danger"], w=max(ch * 20, w - ch * 62))
            put(p, x + w, y, d["pair"][0] if d.get("pair") else "", f, ink, "r")
        elif kind == "flow":           # tcpdump: dur  dev > host  state  purpose  data
            g = root_flow_cols(w, ch)
            put(p, c(10), y, d.get("dur", ""), f, mute, "r", ch * 10)
            put(p, c(12), y, d["ip"], f, ink, w=ch * 19)
            put(p, c(32), y, ">", f, mute)
            put(p, c(34), y, d["name"], f, ink, w=ch * g["nto"])
            seen = bool(d.get("idle") and d["active"])          # after Stop: last seen, not open
            state = "[%s]" % e.T_("Last seen").lower() if seen else "[%s]" % (L.open_word() if d.get("open") else e.T_("Finished")).lower() if d["active"] else "[!! %s]" % d["status"]
            put(p, c(g["state"]), y, state, f, mute if d["active"] else (ink if sel else t["danger"]), w=ch * 13, raw=True)
            if g["npur"]:
                put(p, c(g["pur"]), y, L.sub_of(d, "flow"), f, t["bg"] if sel else (t["warn"] if L.unencrypted(d) else mute), w=ch * g["npur"])
            put(p, x + w, y, e.fmt_size(total(d)), f, ink, "r")
        else:                          # ls -l: size  used-by (the owner)  host  address  provider
            put(p, c(9), y, e.fmt_size(total(d)), f, ink, "r", ch * 9)
            put(p, c(11), y, d.get("who", ""), f, mute, w=ch * 28)
            put(p, c(40), y, d["name"], f, ink, w=ch * 34)
            put(p, c(75), y, d["ip"], f, mute, w=ch * 17)
            put(p, x + w, y, sub_of(d, "remote"), f, mute, "r", w - ch * 94)
    return paint


def QFontMetricsF_adv(f):
    from PySide6.QtGui import QFontMetricsF
    return QFontMetricsF(f).horizontalAdvance("M")


def root_head(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 13, role="mono"); ch = QFontMetricsF_adv(f); kind = ctx["kind"]
    x = 12
    W = lambda k: e.T_(k).upper()                  # noqa: E731  (S, IP, RX, TX, PROTO, MODE stay command-style)
    g = root_cols(w - 24, ch, max([d.get("_grow", 0) for d in ctx["rows"]] + [0]))
    fg = root_flow_cols(w - 24, ch)
    share_at = g["bar"] if g["nbar"] else g["pc"]
    lab = dict(device=((0, "ON"), (3, W("Name"))) + (((g["kind"], W("Kind")),) if g["kind"] else ()) + ((g["ip"], "IP"), (share_at, W("Share"))) if not L.BEG else
               ((3, e.T_("Name")),) + (((g["kind"], e.T_("Kind")),) if g["kind"] else ()) + ((share_at, e.T_("Share")),),
               website=((0, W("Website")), (46, W("Times contacted" if L.BEG else "Visits"), "r"), (50, W("Used by"))),
               flow=((10, W("Duration"), "r"), (12, W("Device")), (34, W("To")), (fg["state"], W("State"))) + (((fg["pur"], W("Purpose")),) if fg["npur"] else ()),
               remote=((9, W("Size"), "r"), (11, W("Used by")), (40, W("Name")), (75, "IP")))[kind]
    e.box(p, QRectF(0, 2, w, h - 4), t["raised"])
    for n, s, *al in lab:
        e.text(p, x + ch * n, h / 2 - 8, s, f, t["muted"], *al, raw=True)
    if kind == "device":
        for n, key in ((g["rx"], "Download"), (g["tx"], "Upload")):
            e.text(p, x + ch * (n + 10), h / 2 - 8, e.T_(key) if L.BEG else W(key), f, t["muted"], "r", raw=True)
    if kind in ("flow", "website"):
        e.text(p, w - 12, h / 2 - 8, W("Data"), f, t["muted"], "r", raw=True)



def root_foot(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 13, role="mono"); rows = ctx["rows"]; kind = ctx["kind"]
    if kind == "website":                        # the head counts the sites, the line under the list the contacts (uns-C-05)
        return e.hline(p, 0, w, 1, t["border"], 1)
    tot = e.fmt_size(sum(total(d) for d in rows)) if kind != "website" else L.visits(sum(d.get("req", 0) for d in rows))
    on = sum(1 for d in rows if (L.is_open if kind == "flow" else L.on)(d))
    e.hline(p, 0, w, 1, t["border"], 1)
    now = "%d %s, " % (on, e.T_("online")) if kind == "device" else e.T_("%d open right now") % on + ", " if kind == "flow" else ""
    noun = mid_noun(e, ctx["noun"])
    s = "top - %d %s, %s%s" % (len(rows), noun, now, tot)      # what is counted, never "ok": it judged nothing
    if rows and rows[0].get("idle"):
        s = "top - %d %s, %s, %s" % (len(rows), noun, tot, ctx.get("stale") or e.T_("Last seen"))
    if L.BEG:                                    # plain words, no prompt, no cursor
        s = "%d %s, %s" % (len(rows), noun, (e.T_("%s used") % tot) if kind != "website" else tot)
        if rows and rows[0].get("idle") and ctx.get("stale"):
            s += ", " + ctx["stale"]
        e.text(p, 12, 8, s, f, t["muted"], raw=True)
        return
    e.text(p, 12, 8, s, f, t["muted"], raw=True)
    e.text(p, 12, 28, ":", f, t["text"], raw=True)
    cur = QFontMetricsF_adv(f)
    e.box(p, QRectF(12 + cur, 28, cur * .6, 16), t["text"])


# ---- Phosphor: BBS directory ---------------------------------------------------------------------------------
def phos_cols(w, ch):
    """x offsets (px from the row's left) of the Device columns: the same for the rows and their legend, from the characters that fit."""
    n = w / ch
    g = dict(ip=ch * 30, rx=0, tx=0, kind=0)
    if n >= 100:                                     # name, kind, address, [bar] %, down, up
        wide = n >= 122
        g["kind"] = ch * (34 if wide else 28)
        g["ip"] = ch * (60 if wide else 54)         # the kind whole: "Dispositivo de streaming?"
        g["bar"] = g["ip"] + ch * 18; g["nbar"] = 14 if wide else 10 if n >= 116 else 6
        g["pct"] = g["bar"] + (ch + 1) * g["nbar"] + ch * 5
        g["rx"] = g["pct"] + ch * 11; g["tx"] = g["rx"] + ch * 11
    else:
        if n >= 80:
            g["kind"] = ch * 28; g["ip"] = ch * max(48, min(54, n - 37))
        g["rx"] = w - ch * 11; g["tx"] = w
    return g


def phos_row(kind):
    def paint(p, r, d, i, vmax, sel, t, dark, st):
        e = E(); f = e.font(st, 15, role="mono"); ch = QFontMetricsF_adv(f)
        x = r.x() + 20; y = cy(r, 15); w = r.width() - 40
        if sel:
            e.box(p, QRectF(r.x() + 8, r.y() + 1, r.width() - 16, r.height() - 2), t["text"])
        ink = t["bg"] if sel else (t["text"] if d["active"] else t["muted"])
        mute = t["bg"] if sel else t["muted"]
        num = L.rank_no(d, i, blank="\u00b7\u00b7")
        if kind == "device":           # menu entry with dot leader, then address, share bar, in, out
            g = phos_cols(w, ch)
            nx = ch * 2 if L.BEG else ch * 6          # Beginner: no [01] ids, the name starts at the marker
            put(p, x, y, (">" if sel else " ") + ("" if L.BEG else "[%s]" % num), f, ink)
            put(p, x + nx, y, "\u25cf" if L.on(d) else "\u25cb", f, ink)
            nx += ch * 2
            end = g["kind"] or g["ip"]
            a = put(p, x + nx, y, L.short_name(d["name"], f, end - ch - nx), f, ink, w=end - ch - nx)
            if g["kind"]:
                end_ = (g.get("bar") or g["rx"] - ch * 10) if L.BEG else g["ip"]       # no address column for a Beginner
                if (news(d) or d.get("idle")) and not g.get("bar"):
                    end_ = min(end_, w * .5)             # the state word stands there
                put(p, x + g["kind"], y, val(d, "device", "kind")[0], f, mute, w=end_ - g["kind"] - ch)
            put(p, x + g["ip"], y, d["ip"], f, ink, "l", ch * 16)
            lx0 = x + nx + a + ch; lx1 = x + end - ch
            if lx1 > lx0:
                e.hline(p, lx0, lx1, y + 12, ink, 1, .5, [1, 3])
            if g.get("bar"):
                n = g["nbar"]; lit = n * L.part_of(total(d), d.get("_sum", 0))     # the % beside it: a share of the total
                for k in range(n):
                    cell = QRectF(x + g["bar"] + k * (ch + 1), y + 3, ch - 1, 15)
                    e.box(p, cell, mute if sel else e.C(t["muted"], .22))
                    if lit > k:
                        e.box(p, QRectF(cell.x(), cell.y(), max(1.0, (ch - 1) * min(1.0, lit - k)), 15), t["bg"] if sel else t["text"])
                if d.get("_sum"):
                    put(p, x + g["pct"], y, L.pct(total(d), d["_sum"]), f, ink, "r")
            put(p, x + g["rx"], y, e.fmt_size(d["down"]), f, ink, "r", ch * 9)
            put(p, x + g["tx"], y, e.fmt_size(d["up"]), f, ink, "r", ch * 9)
            ex = news(d) or (e.T_("Last seen") if d.get("idle") else "")
            if ex and not g.get("bar"):
                put(p, x + w * .5, y, ex, f, ink, w=w * .12, raw=False)
        elif kind == "website":        # dial-up directory
            data = d["pair"][0] if d.get("pair") else ""
            def room(at):                   # up to the data figure, two characters clear: "+1" never joins "78.9 kB"
                return w * (.84 - at) - L.tw(data, f) - ch * 2
            if L.BEG:                  # plain: the site, who used it, how often
                put(p, x, y, (">" if sel else " "), f, ink)
                put(p, x + ch * 2, y, d["name"], f, ink, w=w * .45)
                put(p, x + w * .5, y, d.get("ip", "") if d.get("ip") != "\u2014" else "", f, ink, w=room(.5))
                put(p, x + w * .84, y, d["pair"][0] if d.get("pair") else "", f, ink, "r", w * .1)
                put(p, x + w, y, d["pair"][1] if d.get("pair") else "", f, ink, "r")
            else:
                put(p, x, y, (">" if sel else " ") + num, f, ink)
                nx = 4 if L.BEG else 9
                if not L.BEG:
                    put(p, x + ch * 4, y, "ATDT", f, mute, raw=True)                # the dialling prefix, dim: texture, not data
                put(p, x + ch * nx, y, d["name"], f, ink, w=w * .5 - ch * (nx + 1), raw=True)
                put(p, x + w * .52, y, d.get("ip", "") if d.get("ip") != "\u2014" else "", f, ink, w=room(.52))      # used by
                put(p, x + w * .84, y, d["pair"][0] if d.get("pair") else "", f, ink, "r", w * .1)
                put(p, x + w, y, d["pair"][1] if d.get("pair") else "", f, ink, "r")     # "122 visits": never read as open connections
        elif kind == "flow":           # call log: duration, to, status, device, purpose, data
            g = phos_flow_cols(w, ch)
            put(p, x + ch * 10, y, d.get("dur", ""), f, mute, "r", ch * 10)        # figures end together (usr-adv-R5-02)
            put(p, x + ch * 12, y, d["name"], f, ink, w=ch * g["nto"])
            seen = bool(d.get("idle") and d["active"])
            put(p, x + ch * g["state"], y, e.T_("Last seen").upper() if seen else (L.open_word() if d.get("open") else e.T_("Finished")).upper() if d["active"] else d["status"].upper(), f, mute if seen else ink if d["active"] else (ink if sel else t["warn"]), w=ch * 11)
            put(p, x + ch * g["dev"], y, d["ip"], f, mute, w=ch * g["ndev"])
            if g["npur"]:
                what, how = L.sub_of(d, "flow"), t["bg"] if sel else (t["warn"] if L.unencrypted(d) else mute)
                if QFontMetricsF(f).horizontalAdvance(what) <= ch * g["npur"]:
                    put(p, x + ch * g["pur"], y, what, f, how, w=ch * g["npur"])
                else:                  # a long purpose: two small lines inside the row, never cut
                    small = e.font(st, 11, role="mono")
                    lines = e.wrap(what, small, ch * g["npur"])
                    for n, line in enumerate(lines):
                        put(p, x + ch * g["pur"], r.y() + (1 + 13 * n if len(lines) > 1 else 7), line, small, how)
            put(p, x + w, y, e.fmt_size(total(d)), f, ink, "r")
        else:                          # BBS node list; who talked to the host, as the other looks say (uns-C-R5-01)
            put(p, x, y, "NODE %s" % num, f, mute)
            put(p, x + ch * 9, y, d["ip"], f, ink, w=w * .22)
            put(p, x + w * .33, y, d["name"], f, ink, w=w * .28)
            put(p, x + w * .63, y, d.get("who", ""), f, ink, w=w * .37 - L.tw(e.fmt_size(total(d)), f) - ch * 2)
            put(p, x + w, y, e.fmt_size(total(d)), f, ink, "r")
    return paint


def phos_head(p, w, h, ctx):
    """The column legend of the directory (the page head already names the list and counts it)."""
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 13, role="mono"); ch = QFontMetricsF_adv(e.font(st, 15, role="mono"))    # the rows' 15 px grid
    e.hline(p, 8, w - 8, h - 6, t["text"], 1, .7, [3, 3])
    x = 20; wd = w - 40; y = h / 2 - 8
    U = lambda s: e.T_(s).upper()                       # noqa: E731
    g = phos_cols(wd, ch)
    fg = phos_flow_cols(wd, ch)
    cols = dict(device=(((x, "No."),) if not L.BEG else ()) + ((x + (ch * 4 if L.BEG else ch * 8), "Name"),) + (((x + g["kind"], "Kind"),) if g["kind"] else ()) + (((x + g["ip"], "Address"),) if not L.BEG else ()) + (((x + g["bar"], "Share"),) if g.get("bar") else ())
                + ((x + g["rx"], "Download", "r"), (x + g["tx"], "Upload", "r")),
                website=(((x + ch * 2, "Website"), (x + wd * .5, "Used by"), (x + wd * .84, "Data", "r"), (x + wd, "Times contacted", "r")) if L.BEG else ((x, "No."), (x + ch * 4, "Website"), (x + wd * .52, "Used by"), (x + wd * .84, "Data", "r"), (x + wd, "Visits", "r"))),
                flow=((x + ch * 10, "Duration", "r"), (x + ch * 12, "To"), (x + ch * fg["state"], "Status"), (x + ch * fg["dev"], "Device")) + (((x + ch * fg["pur"], "Purpose"),) if fg["npur"] else ()) + ((x + wd, "Data", "r"),),
                remote=((x, "No."), (x + ch * 9, "Address"), (x + wd * .33, "Name"), (x + wd * .63, "Used by"), (x + wd, "Data", "r")))[ctx["kind"]]
    for c in cols:
        e.text(p, c[0], y, U(c[1]), f, t["muted"], c[2] if len(c) > 2 else "l", raw=True)


def mid_noun(e, noun):
    """"9 equipos de Internet": the catalog's title-cased noun, in mid-sentence; English "Internet hosts" keeps its I."""
    s = e.T_(noun)
    return s if s.startswith("Internet") or len(s) < 2 else s[0].lower() + s[1:]


def phos_foot(p, w, h, ctx):
    e = E(); t = ctx["t"]; st = ctx["st"]; f = e.font(st, 13, role="mono")
    e.hline(p, 8, w - 8, 4, t["text"], 1, .7, [3, 3])
    rows = ctx["rows"]; kind = ctx["kind"]
    tot = sum(total(d) for d in rows)
    visits = L.visits(sum(d.get("req", 0) for d in rows))
    noun = mid_noun(e, ctx["noun"])
    sig = "\u03a3 %d %s, %s" % (len(rows), noun, e.fmt_size(tot) if kind != "website" else visits)
    if L.BEG:
        sig = "%d %s, %s" % (len(rows), noun, (e.T_("%s used") % e.fmt_size(tot)) if kind != "website" else visits)
        if kind == "website" and len(rows) > 1:          # one sentence, so "contacted" agrees with the sites
            sig = e.T_("%d websites, contacted %d times") % (len(rows), sum(d.get("req", 0) for d in rows))
    if rows and rows[0].get("idle") and ctx.get("stale"):
        sig += ", " + ctx["stale"]
    e.text(p, 20, 12, sig, f, t["text"], raw=True)
    if not L.BEG:                                # a keyboard hint is for Advanced
        e.text(p, w - 20, 12, e.T_("Press Enter for details."), f, t["muted"], "r", raw=True)


def register(L1):
    reg = L1.reg
    for k in L1.KINDS:
        pass
    reg("Blueprint", "device", Spec("rows", 46, blueprint_device, head=(32, blueprint_device_head), foot=(62, blueprint_foot)))
    reg("Blueprint", "website", Spec("rows", 30, blueprint_row("website"), head=(30, blueprint_head), foot=(62, blueprint_foot)))
    reg("Blueprint", "flow", Spec("rows", 30, blueprint_flow, head=(30, blueprint_head), foot=(62, blueprint_foot)))
    reg("Blueprint", "remote", Spec("tiles", 96, blueprint_remote, w=278, foot=(62, blueprint_foot)))
    reg("Studio", "device", Spec("tiles", 300, studio_device, w=138, head=(26, studio_device_head)))
    reg("Studio", "website", Spec("rows", 92, studio_website, head=(26, studio_website_head)))
    reg("Studio", "flow", Spec("rows", 50, studio_flow, head=(40, studio_flow_head)))
    reg("Studio", "remote", Spec("tiles", 96, studio_remote, w=320, head=(26, studio_remote_head)))
    reg("Swiss", "device", Spec("rows", 58, swiss_device, head=(36, swiss_head)))
    reg("Swiss", "website", Spec("rows", 62, swiss_website, head=(36, swiss_head)))
    reg("Swiss", "flow", Spec("rows", 40, swiss_flow, head=(36, swiss_head)))
    reg("Swiss", "remote", Spec("rows", 52, swiss_remote, head=(36, swiss_head)))
    for k in L1.KINDS:
        reg("Root", k, Spec("rows", 22, root_row(k), head=(24, root_head), foot=(52, root_foot)))
        reg("Phosphor", k, Spec("rows", 36 if k == "flow" else 26, phos_row(k), head=(30, phos_head), foot=(30, phos_foot)))
