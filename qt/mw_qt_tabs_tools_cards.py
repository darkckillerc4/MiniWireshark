"""Security cards and Sources rows, one composition per look (BACKLOG TL-02,
TL-05), plus CardFrame (a widget framed by the style engine's paint_card).
A helper module: it registers nothing."""
from __future__ import annotations

import math
import re
import sys

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QRectF

import mw_qt_app as qa
from mw_qt_app import T


def sk():
    return sys.modules.get("mw_qt_tabs_tools_skin") or __import__(
        "mw_qt_tabs_tools_skin")


STATUS = {"danger": "Check this", "warning": "Worth a look", "ok": "Fine",
          "info": "Good to know"}
RANK = {"danger": 0, "warning": 1, "info": 2, "ok": 3}
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
         "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX",
         "XX"]


def key_of(c):
    return "" if c.legacy else c.st


def sev_of(tags):
    for k, s in (("bad", "danger"), ("warn", "warning"), ("good", "ok")):
        if k in tags:
            return s
    return "info"


def sev_col(c, sev):
    t = c.t
    return {"danger": t["danger"], "warning": t["warn_dot"],
            "ok": t["good"], "info": t["info"]}[sev]


def word(sev):
    return T(STATUS[sev])


def split_title(title):
    """"Who is doing your DNS lookups (finding website addresses)?" ->
    a title of at most 50 characters and the gloss, which becomes the
    first line of the body."""
    title = title.strip()
    gloss = ""
    m = re.match(r"^(.+?)(?:\s+[—–-]\s+|\s*[—–]\s*|\s*:\s+)(.+)$", title) or \
        re.match(r"^(.*?)\s*\(([^()]*\s[^()]*|[^()]{8,})\)\s*(\?)?$", title)
    if m and m.group(1):
        title, gloss = m.group(1).strip(), m.group(2).strip()
        if m.lastindex == 3 and m.group(3) and not title.endswith("?"):
            title += "?"
    if len(title) > 50:
        title = title[:49].rstrip() + "…"
    return title, gloss


def clean(s):
    return qa.split_emoji(s)[1].strip()


NEXT = {    # the core's section title -> the next step
    "Device identity checks (ARP)": "Open Devices and check that you recognise the addresses named here.",
    "Who is handing out addresses (DHCP)?": "Check in your router's settings that it is the only one handing out addresses.",
    "Who is doing your DNS lookups (finding website addresses)?": "Check the DNS setting in your router and on this computer.",
    "Unencrypted web traffic": "Do not type passwords on a page whose address starts with http://.",
    "Other unencrypted protocols": "Use the encrypted version of that service, or turn it off.",
    "What I can and can't see": "Nothing to fix: it only tells you what this page cannot check.",
    "VPN": "If you did not set up a VPN yourself, check this computer's network settings.",
    "Devices on your Wi-Fi": "Open Devices and give a name to the ones you recognise.",
    "This computer: programs that accept connections": "Close the programs you do not use, or keep the firewall on.",
}


def plain_titles(secs):
    """Beginner titles that name the thing: the first calm check under "Nothing to report" keeps its own title
    (uns-C-R4-06), and a warning titled "Other ..." points at nothing (usr-beg-R4-06)."""
    out = []
    for title, lines in secs:
        key = title                                     # the core's own title: the next step and the device go by it
        heads = [i for i, (_x, ts) in enumerate(lines) if "fold_h" in ts]
        if title in ("Nothing to report", T("Nothing to report")) and heads:
            title = lines[heads[0]][0].strip()          # the card says one check (a Beginner's card has room for one)
            if title in ("Your gateway / router", T("Your gateway / router")):
                title = "Your router"
            lines = lines[heads[0] + 1:heads[1] if len(heads) > 1 else None]
        elif title in ("Other unencrypted protocols", T("Other unencrypted protocols")) and \
                sev_of({t for _x, ts in lines for t in ts}) in ("warning", "danger"):
            title = "A device sent data without encryption"
        out.append([title, lines, key])
    return out


def parse(parts, beginner, marked=False):
    """`marked`: the look shows a finding's state by colour alone for a Beginner (Root), so its title says it too.
    The core's page parts -> cards [dict] worst-first; the intro
    section is dropped (the page says it in its own words)."""
    secs, cur = [], None
    for text, tags in parts:
        if "h1" in tags:
            cur = [text.strip(), []]
            secs.append(cur)
        elif cur is not None:
            cur[1].append((text, tags))
    cards = []
    intro = {"What is this?", T("What is this?").strip()}     # the core writes its titles translated
    for title, lines, key in (plain_titles(secs) if beginner else [(t_, ln, t_) for t_, ln in secs]):
        if title in intro:
            continue
        tags = {t for _x, ts in lines for t in ts}
        sev = sev_of(tags)
        lead, body = "", []
        for text, ts in lines:
            tx = clean(text.strip("\n").lstrip()).replace("\n", " ")
            if not tx:
                continue
            if not lead and ("good" in ts or "warn" in ts or "bad" in ts):
                lead = tx
            else:
                body.append(tx)
        if not lead and body:
            lead = body.pop(0)
        ti, gloss = split_title(T(title))
        if gloss and not re.match(r"(?i)(the|l['\u2019]|la)\b", gloss):      # "The private option." alone said nothing (usr-adv-11)
            body.insert(0, gloss[:1].upper() + gloss[1:] + ".")
        if beginner:
            body = body[:1]
        nxt = next((v for k, v in NEXT.items() if key in (k, T(k))), None)       # the core writes its titles translated
        if sev in ("warning", "danger") and nxt:       # a finding to look at says what to do about it (M-266)
            body.append(T("What to do:") + " " + T(nxt))
        if beginner and marked:                              # colour alone said which card was which (uxp-C-R4-03)
            ti = qa.labelled(ti, word(sev).lower())       # plain words, no terminal brackets; fr "Titre : mot" (uxp-C-R5-03)
        cards.append(dict(kind="card", title=ti, raw=title, key=key, sev=sev, lead=lead,
                          body=body, a11y=qa.labelled(ti, f"{word(sev)}. {lead}"),
                          tip=" ".join([lead] + body)))
    cards.sort(key=lambda d: RANK[d["sev"]])
    for i, d in enumerate(cards, 1):
        d["n"], d["last"] = i, i == len(cards)
    return cards


# ---------------------------------------------------------------------------
#  measuring: one layout shared by every look
# ---------------------------------------------------------------------------
SPEC = {   # x: text left, rx: right inset, trx: extra right inset of the title
    "Sleek": dict(x=24, rx=24, trx=170, top=16, bot=18, tf=(16, True, None), bf=(14, False, None), gap=6, pad=10, maxw=960),
    "Signal / Voltage": dict(x=88, rx=20, trx=150, top=12, bot=14, tf=(16, True, None), bf=(14, False, None), gap=4, pad=0),
    "Atlas": dict(x=112, rx=24, trx=130, top=12, bot=14, tf=(17, True, "serif"), bf=(15, False, "serif"), gap=4, pad=0, maxw=940),
    "Scope": dict(x=22, rx=22, trx=170, top=14, bot=16, tf=(14, True, "mono"), bf=(13, False, "mono"), gap=5, pad=8),
    "Fiber": dict(x=54, rx=22, trx=160, top=14, bot=18, tf=(16, True, None), bf=(14, False, None), gap=6, pad=10, maxw=980),
    "Blueprint": dict(x=70, rx=18, trx=100, top=12, bot=14, tf=(13, True, "mono"), bf=(13, False, "mono"), gap=4, pad=6),
    "Studio": dict(x=54, rx=18, trx=150, top=14, bot=16, tf=(15, True, None), bf=(14, False, None), gap=5, pad=8),
    "Swiss": dict(x=120, rx=20, trx=140, top=14, bot=18, tf=(20, True, None), bf=(15, False, None), gap=5, pad=0),
    "Root": dict(x=32, rx=16, trx=0, top=4, bot=8, tf=(13, True, "mono"), bf=(13, False, "mono"), gap=0, pad=0),
    "Phosphor": dict(x=30, rx=16, trx=0, top=8, bot=12, tf=(13, True, "mono"), bf=(13, False, "mono"), gap=2, pad=0),
    "": dict(x=16, rx=16, trx=120, top=10, bot=12, tf=(14, True, None), bf=(13, False, None), gap=4, pad=2),
}


def fonts(c, sp):
    return (c.f(sp["tf"][0], sp["tf"][1], sp["tf"][2]),
            c.f(sp["bf"][0], sp["bf"][1], sp["bf"][2]))


def shown_title(c, it):
    st = key_of(c)
    tt = it["title"]
    tag = {"danger": T("WARN"), "warning": T("WARN"), "ok": " OK ", "info": "INFO"}[     # (lang-R5-03)
        it["sev"]]
    if c.beg and st in ("Root", "Phosphor"):        # Beginner: the title, not a log line or a finding code
        return tt.upper() if st == "Phosphor" else tt
    if st == "Root":
        return "== %s [%s] ==" % (tt, tag) if it["sev"] != "danger" else \
            "== %s [!!] ==" % tt
    if st == "Phosphor":
        return "> SEC-%02d %s" % (it["n"], tt.upper())
    return tt


ACT_H = 40


def measure(c, it, W):
    st = key_of(c)
    sp = SPEC[st]
    ck = (W, st, c.beg)
    if it.get("_k") == ck:
        return it["_m"]
    wtot = min(W, sp.get("maxw", 99999))
    tf, bf = fonts(c, sp)
    e = c.eng
    tw = wtot - sp["x"] - sp["rx"] - sp["trx"]
    bw = wtot - sp["x"] - sp["rx"]
    tl = e.wrap(shown_title(c, it), tf, tw, 2)
    ll = e.wrap(it["lead"], bf, bw, 6) if it["lead"] else []
    bl = []
    for b in it["body"][:2 if c.beg else 4]:
        bl.append(e.wrap(b, bf, bw, 6))          # whole: the card grows (dvz-A-R2-06)
    lh = QtGui.QFontMetricsF(bf).height() + 3
    th = QtGui.QFontMetricsF(tf).height() + 3
    h = sp["top"] + th * len(tl) + sp["gap"] + lh * len(ll) + \
        sum(lh * len(b) + 3 for b in bl) + sp["bot"] + sp["pad"] * 2
    if it.get("device"):
        h += ACT_H                          # room for "Show me which device" (M-250)
    m = dict(tl=tl, ll=ll, bl=bl, h=max(h, 62 if st in ("Signal / Voltage", "Swiss", "Atlas", "Blueprint", "Scope") else 48),
             tw=tw, bw=bw, wtot=wtot, lh=lh, th=th)
    it["_k"], it["_m"] = ck, m
    return m


def card_rect(c, r, sp):
    wtot = min(r.width(), sp.get("maxw", 99999))
    x = r.x() + (r.width() - wtot) / 2 if sp.get("maxw") else r.x()
    pad = sp["pad"]
    return QRectF(x, r.y() + pad, wtot, r.height() - 2 * pad)


def draw_text(c, p, cr, it, m, sp, tcol=None, bcol=None):
    t = c.t
    tf, bf = fonts(c, sp)
    x = cr.x() + sp["x"]
    y = cr.y() + sp["top"]
    for ln in m["tl"]:
        sk().tx(c, p, x, y + m["th"] / 2, ln, tf, tcol or t["text"])
        y += m["th"]
    y += sp["gap"]
    for ln in m["ll"]:
        sk().tx(c, p, x, y + m["lh"] / 2, ln, bf, t["text"])
        y += m["lh"]
    for b in m["bl"]:
        y += 3
        for ln in b:
            sk().tx(c, p, x, y + m["lh"] / 2, ln, bf, bcol or t["muted"])
            y += m["lh"]
    it["_end"] = (x, y)                     # where the words end: the card's button goes under them


def sev_mark(c, p, x, cy, sev, with_word=True, col=None):
    """Shape + word (never colour alone)."""
    r = QRectF(x, cy - 9, 18, 18)
    key = {"warning": "warning", "danger": "danger", "ok": "ok",
           "info": "info"}[sev]
    c.eng.paint_sev(p, r, key, c.st, c.t, word=False, dark=c.dark)
    if with_word:
        f = c.f(12, True)
        return 24 + sk().tx(c, p, x + 24, cy, word(sev), f, c.t["text"])
    return 20


def mark_w(c, sev):
    """The width sev_mark draws with its word."""
    return 24 + QtGui.QFontMetricsF(c.f(12, True)).horizontalAdvance(word(sev))


def sev_cells(c, p, rc, n, gap=4):
    """One cell per check, worst first, so the bar is the count: nothing to decode."""
    kinds = [k for k in ("danger", "warning", "info", "ok") for _ in range(n[k])]
    w = (rc.width() - gap * (len(kinds) - 1)) / max(1, len(kinds))
    for i, k in enumerate(kinds):
        sk().tint(p, QRectF(rc.x() + i * (w + gap), rc.y(), w, rc.height()), sev_col(c, k) if k != "ok" else c.t["good"], 1.0, 2)


def counted(n, label):
    """"2 worth a look": the Spanish verb agrees with the count (lang-R4-09)."""
    words = label.lower()
    return "%d %s" % (n, words if n == 1 else words.replace("merece un vistazo", "merecen un vistazo"))


SWISS_NOTE = ("#8c8c8c", "#8a8a8a")      # "good to know" on the Swiss share bar (light, dark): grey, 3:1 on the page and on black


def tally(n):
    """"7 fine  /  1 worth a look  /  0 check this": the three counts that matter, and the notes when there are some."""
    out = [counted(n["ok"], T("Fine")), counted(n["warning"], T("Worth a look")), counted(n["danger"], T("Check this"))]
    if n["info"]:
        out.append("%d %s" % (n["info"], T("Good to know").lower()))
    return "  /  ".join(out)


def big_mark(p, c, x, y, s_, sev, ink):
    """The severity as one large shape in the slot a finding number used to fill (M-085), the same shapes Alerts,
    Health and Timeline use (hal-A-R2-06: a square read as Stop): filled triangle = check this, outlined triangle =
    worth a look, circle with a tick = fine, circle with an i = good to know."""
    p.save()
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    col = QtGui.QColor(ink)
    cx, cy, q = x + s_ / 2, y + s_ / 2, s_ / 2
    p.setPen(QtGui.QPen(col, 2.2))
    p.setBrush(Qt.NoBrush)
    if sev in ("danger", "warning"):
        path = QtGui.QPainterPath(QtCore.QPointF(cx, cy - q))
        path.lineTo(cx + q, cy + q * .82)
        path.lineTo(cx - q, cy + q * .82)
        path.closeSubpath()
        if sev == "danger":
            p.fillPath(path, col)
        else:
            p.setPen(QtGui.QPen(col, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
            p.drawLine(QtCore.QPointF(cx, cy - q * .2), QtCore.QPointF(cx, cy + q * .25))
            p.drawPoint(QtCore.QPointF(cx, cy + q * .57))
    else:
        p.drawEllipse(QtCore.QPointF(cx, cy), q * .82, q * .82)
        if sev == "ok":
            p.drawPolyline([QtCore.QPointF(cx - q * .42, cy), QtCore.QPointF(cx - q * .1, cy + q * .34), QtCore.QPointF(cx + q * .46, cy - q * .34)])
        else:
            p.drawLine(QtCore.QPointF(cx, cy - q * .05), QtCore.QPointF(cx, cy + q * .42))
            p.drawPoint(QtCore.QPointF(cx, cy - q * .38))
    p.restore()


# ---- chrome per look ---------------------------------------------------------
def k_sleek(c, p, r, it, m, sp, sel):
    t = c.t
    cr = card_rect(c, r, sp)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    draw_text(c, p, cr, it, m, sp)
    col = sev_col(c, it["sev"])
    w = 24 + twid(c, word(it["sev"]), c.f(12, True)) + 16
    chip = QRectF(cr.right() - 20 - w, cr.y() + 14, w, 26)
    sk().tint(p, chip, col, .12, 13)
    c.eng.box(p, chip, None, col, 1, radius=13)
    sev_mark(c, p, chip.x() + 8, chip.center().y(), it["sev"])


def twid(c, s, f):
    return QtGui.QFontMetricsF(f).horizontalAdvance(s)


def k_signal(c, p, r, it, m, sp, sel):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    c.eng.hline(p, r.x(), r.right(), r.y() + 1, t["text"], 2 if it["n"] == 1 else 1,
                None if it["n"] == 1 else .4)
    col = sev_col(c, it["sev"])
    worry = it["sev"] in ("warning", "danger")
    lamp = QRectF(r.x() + 16, r.y() + 12, 44, 36)                 # a lamp tile: findings are not a sequence; lit only when there is something to look at
    if worry:
        c.eng.box(p, lamp, col)
        big_mark(p, c, lamp.x() + 10, lamp.y() + 6, 24, it["sev"], "#000000" if it["sev"] == "warning" else t["on_accent"])
    else:
        c.eng.box(p, lamp, None, t["border"], 1)
        big_mark(p, c, lamp.x() + 10, lamp.y() + 6, 24, it["sev"], t["muted"])
    draw_text(c, p, r, it, m, sp)
    ink = (t["warn"] if it["sev"] == "warning" else col) if worry else t["muted"]     # a word, not a tile that looks like a button (M-086)
    sk().tx(c, p, r.right() - 16, r.y() + 26, word(it["sev"]), c.f(13, True), ink, al="r")


def k_atlas(c, p, r, it, m, sp, sel):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    c.eng.vline(p, r.x() + 92, r.y(), r.bottom(), t["text"], 1)
    c.eng.vline(p, r.x() + 95, r.y(), r.bottom(), t["text"], 1)
    worry = it["sev"] in ("warning", "danger")
    ink = (t["warn"] if it["sev"] == "warning" else t["danger"]) if worry else t["text"]
    if worry:                                                             # the ochre outline round what needs a look (hal-A-R2-06)
        c.eng.box(p, QRectF(r.x() + 42, r.y() + 8, 40, 38), None, ink, 1)
    big_mark(p, c, r.x() + 48, r.y() + 12, 28, it["sev"], ink)      # an engraved mark in the margin, no second numbering (M-228)
    c.eng.hline(p, r.x() + 98, r.right() - 16, r.bottom() - .5, t["border"], 1, dash=[1, 3])
    draw_text(c, p, r, it, m, sp)
    f = c.serif(14)
    f.setItalic(True)
    sk().tx(c, p, r.right() - 20, r.y() + 24, word(it["sev"]).lower(), f,
            (t["warn"] if it["sev"] == "warning" else sev_col(c, it["sev"])) if it["sev"] != "ok" else t["muted"], al="r")   # warn_dot is a mark colour; words use the text-grade warn


def k_scope(c, p, r, it, m, sp, sel):
    t = c.t
    cr = card_rect(c, r, sp)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    draw_text(c, p, cr, it, m, sp)
    lit = {"ok": 1, "info": 2, "warning": 4, "danger": 5}[it["sev"]]
    col = sev_col(c, it["sev"])
    said = word(it["sev"]).upper()
    ww = math.ceil(twid(c, said, c.mono(12, True))) + 4
    x0 = cr.right() - max(150, ww + 16)      # the longest severity word of the language is whole
    for i in range(5):
        rc = QRectF(x0 + i * 22, cr.y() + 8, 18, 10)      # the badge ends above the first full-width line (long translations reach it)
        if i < lit:
            sk().tint(p, rc, col, 1.0)
        else:
            c.eng.box(p, rc, None, t["border"], 1)
    sk().tx(c, p, x0, cr.y() + 27, said, c.mono(12, True), col, max(130, ww))


def k_fiber(c, p, r, it, m, sp, sel):
    t = c.t
    cr = card_rect(c, r, sp)
    cr = cr.adjusted(20, 0, 0, 0)
    node = cr.y() + 26                                    # the rail runs from the first node to the last, no further
    c.eng.vline(p, cr.x() - 14, node if it["n"] == 1 else r.y(), node if it.get("last") else r.bottom(), t["accent"], 2, .4)
    col = sev_col(c, it["sev"])
    c.eng.dot(p, cr.x() - 14, cr.y() + 26, 7, col, ring=t["bg"])
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    cr2 = QRectF(cr.x() - 20, cr.y(), cr.width() + 20, cr.height())
    draw_text(c, p, cr2, it, m, dict(sp, x=sp["x"] - 14 - 20 + 20), None)
    w = 24 + twid(c, word(it["sev"]), c.f(12, True)) + 8
    sev_mark(c, p, cr.right() - 20 - w, cr.y() + 26, it["sev"])


def k_blueprint(c, p, r, it, m, sp, sel):
    t = c.t
    ink = t["text"]
    cr = r.adjusted(10, 5, -10, -5)
    if sel:
        c.eng.box(p, cr, t["select"])
    c.eng.box(p, cr, None, ink, 1)
    c.eng.vline(p, cr.x() + 56, cr.y(), cr.bottom(), ink, 1, .5)
    c.eng.dot(p, cr.x() + 28, cr.y() + 26, 14, t["surf"])
    c.eng.box(p, QRectF(cr.x() + 14, cr.y() + 12, 28, 28), None, ink, 1.2, radius=14)
    sk().tx(c, p, cr.x() + 28, cr.y() + 26, str(it["n"]), c.mono(13, True), ink, al="c")
    draw_text(c, p, cr, it, m, dict(sp, x=sp["x"] - 10))
    gw = max(94, twid(c, word(it["sev"]).upper(), c.mono(12, True)) + 16)
    tag = QRectF(cr.right() - 10 - gw, cr.y() + 10, gw, 22)
    c.eng.box(p, tag, None, ink, 1)
    sk().tx(c, p, tag.center().x(), tag.center().y(), word(it["sev"]).upper(),
            c.mono(12, True), ink, gw - 4, "c")


def k_studio(c, p, r, it, m, sp, sel):
    t = c.t
    cr = card_rect(c, r, sp)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    col = sev_col(c, it["sev"])
    c.eng.dot(p, cr.x() + 32, cr.y() + sp["top"] + m["th"] / 2, 8, col, ring=t["bg"])
    draw_text(c, p, cr, it, m, sp)
    pw = max(132, twid(c, word(it["sev"]).upper(), c.f(12, True)) + 16)
    pl = QRectF(cr.right() - 16 - pw, cr.y() + 12, pw, 24)
    c.eng.box(p, pl, t["raised"], t["border"], 1, radius=3)
    sk().tx(c, p, pl.center().x(), pl.center().y(), word(it["sev"]).upper(),
            c.f(12, True), col, pw - 8, "c")


def k_swiss(c, p, r, it, m, sp, sel):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    c.eng.hline(p, r.x() + 8, r.right() - 8, r.y() + 1, t["text"], 3 if it["n"] == 1 else 1,
                None if it["n"] == 1 else .4)
    big_mark(p, c, r.x() + 24, r.y() + 18, 40, it["sev"], t["text"] if it["sev"] in ("ok", "info") else sev_col(c, it["sev"]))
    draw_text(c, p, r, it, m, sp)
    ww = max(104, math.ceil(twid(c, word(it["sev"]), c.f(13, True))) + 4)
    sk().tx(c, p, r.right() - 12 - ww, r.y() + 25, word(it["sev"]), c.f(13, True), t["text"], ww)


def k_root(c, p, r, it, m, sp, sel):
    t = c.t
    if sel:
        c.eng.box(p, r, t["text"])
    col = t["bg"] if sel else (t["danger"] if it["sev"] == "danger" else
                               t["warn"] if it["sev"] == "warning" else t["text"])
    draw_text(c, p, r, it, m, sp, col, t["bg"] if sel else t["muted"])


def k_phosphor(c, p, r, it, m, sp, sel):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    c.eng.vline(p, r.x() + 14, r.y() + 20, r.bottom() - 4, t["muted"], 1, dash=[2, 3])
    draw_text(c, p, r, it, m, sp, t["accent"])
    sk().tx(c, p, r.right() - 14, r.y() + 14, T("Status:").upper() + " " + word(it["sev"]).upper(),
            c.mono(12, True),
            sev_col(c, it["sev"]) if it["sev"] in ("warning", "danger") else t["muted"], al="r")


def k_plain(c, p, r, it, m, sp, sel):
    t = c.t
    c.eng.box(p, r.adjusted(0, 3, 0, -3), t["surf"], t["border"], 1)
    draw_text(c, p, r.adjusted(0, 3, 0, 0), it, m, sp)
    sev_mark(c, p, r.right() - 14 - mark_w(c, it["sev"]), r.y() + 20, it["sev"])


CARD = {"Sleek": k_sleek, "Signal / Voltage": k_signal, "Atlas": k_atlas,
        "Scope": k_scope, "Fiber": k_fiber, "Blueprint": k_blueprint,
        "Studio": k_studio, "Swiss": k_swiss, "Root": k_root,
        "Phosphor": k_phosphor, "": k_plain}


# ---- the hero, one per look ----------------------------------------------------
HERO_H = {"Sleek": 150, "Signal / Voltage": 96, "Atlas": 58, "Scope": 132,
          "Fiber": 100, "Blueprint": 118, "Studio": 112, "Swiss": 72,
          "Root": 52, "Phosphor": 74, "": 76}
HERO_ONE = 40     # the summary as one line of counts, where the first finding would not fit under it
HERO_LOW = {"Sleek": 100, "Studio": 94, "Blueprint": 108}     # a short list: the summary closes up, so the first card under it is whole


def counts(items):
    n = {"danger": 0, "warning": 0, "info": 0, "ok": 0}
    for i in items:
        if i.get("kind") == "card":
            n[i["sev"]] += 1
    return n


def chips_of(n):
    """The counts a verdict shows: they add up to the number of checks (the notes are checks too)."""
    out = [(T("Fine"), n["ok"], "ok"), (T("Worth a look"), n["warning"], "warning"),
           (T("Check this"), n["danger"], "danger")]
    if n["info"]:
        out.append((T("Good to know"), n["info"], "info"))
    return out


def hero(c, p, r, it, sel, hov, row):
    st = key_of(c)
    t = c.t
    n = it["n"]                                # the page head over the summary says the verdict: not twice
    watch = n["danger"] + n["warning"]
    level = "danger" if n["danger"] else "warning" if n["warning"] else "ok"
    col = sev_col(c, level)
    word_ = T("Check this") if level == "danger" else T("Worth a look") \
        if level == "warning" else T("Fine")
    chips = chips_of(n)
    e = c.eng
    tx = sk().tx
    if r.height() <= HERO_ONE:          # one line of counts in every look (the page head over it says the verdict)
        if st in ("Root", "Phosphor"):
            tx(c, p, r.x() + 8, r.center().y(), tally(n), c.mono(13, True), t["text"], r.width() - 16)
            e.hline(p, r.x() + 8, r.right() - 8, r.bottom() - 2, t["muted"], 1, dash=[2, 3])
        else:
            e.box(p, r.adjusted(0, 3, 0, -3), t["raised"], t["border"], 1)
            sev_mark(c, p, r.x() + 14, r.center().y(), level)
            x = r.x() + 14 + mark_w(c, level) + 24
            tx(c, p, x, r.center().y(), tally(n), c.f(14, True), t["text"], r.right() - x - 16)
        return
    off = (r.width() - min(r.width(), SPEC[st].get("maxw", 99999))) / 2 if st in ("Sleek", "Fiber") else 0
    if off:             # one column, one left edge: the summary starts where the cards do (fed-A-R4-03, fed-B-R4-02)
        r = QRectF(r).adjusted(max(0, off - (30 if st == "Sleek" else 20)), 0, -off, 0)
    if st == "Sleek":
        low = r.height() < HERO_H["Sleek"]
        cx, cy, rad = (r.x() + 100, r.y() + 66, 50) if low else (r.x() + 100, r.y() + 112, 70)
        p.setBrush(Qt.NoBrush)
        rect = QRectF(cx - rad, cy - rad, rad * 2, rad * 2)
        kinds = ["danger"] * n["danger"] + ["warning"] * n["warning"] + ["info"] * n["info"] + ["ok"] * n["ok"]     # the chips' colours
        total = len(kinds)
        gap = 3.0 if total > 1 else 0.0
        step = 180.0 / max(1, total)
        for i, k in enumerate(kinds or [""]):
            cc = t["border"] if not k else t["good"] if k == "ok" else sev_col(c, k)
            p.setPen(QtGui.QPen(QtGui.QColor(cc), 9 if low else 12, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(rect, int(round((180 - i * step - gap / 2) * 16)), int(round(-(step - gap) * 16)))
        tx(c, p, cx, cy - (12 if low else 22), str(watch) if total else "\u2014", c.nf(26 if low else 34, True), t["text"], al="c")
        said = [T("to look at")] + ([T("of %d checks") % total] if total else [])      # says what it counts (uns-A-R3-05)
        for i, line in enumerate(said):
            tx(c, p, cx, cy + (8 if low else 4) + i * (16 if low else 18), line, c.f(12), t["muted"], al="c")
        x = r.x() + 210
        for lbl, k, sv in chips:
            w = twid(c, "%d  %s" % (k, lbl), c.f(13, True)) + 34
            ch = QRectF(x, r.y() + (36 if low else 60), w, 28)
            if k:
                sk().tint(p, ch, sev_col(c, sv), .12, 14)
                e.box(p, ch, None, sev_col(c, sv), 1, radius=14)
                e.paint_sev(p, QRectF(x + 8, ch.center().y() - 8, 16, 16), sv, c.st, t, word=False, dark=c.dark)
                tx(c, p, x + 28, ch.center().y(), "%d  %s" % (k, lbl), c.f(13, True), t["text"])
            else:
                e.box(p, ch, None, t["border"], 1, radius=14)
                tx(c, p, ch.center().x(), ch.center().y(), "%d  %s" % (k, lbl), c.f(13), t["muted"], al="c")
            x += w + 10
    elif st == "Signal / Voltage":
        e.box(p, r.adjusted(0, 4, 0, -4), t["surf"], t["border"], 1)
        e.box(p, QRectF(r.x(), r.y() + 4, 6, r.height() - 8), col)
        tx(c, p, r.x() + 24, r.center().y(), word_, c.f(36, True), t["text"])
        tx(c, p, r.right() - 20, r.center().y(), tally(n), c.mono(14), t["muted"], r.width() - 340, "r")
    elif st == "Atlas":
        e.hline(p, r.x(), r.right(), r.y() + 4, t["text"], 1.5)
        e.hline(p, r.x(), r.right(), r.y() + 8, t["text"], 1)
        tx(c, p, r.x() + 20, r.y() + 30, ", ".join(counted(k, a) for a, k, _s in chips if k), c.serif(18, True), t["text"], r.width() - 40)
        e.hline(p, r.x(), r.right(), r.bottom() - 6, t["text"], 1)
    elif st == "Scope":
        cw = (r.width() - 16 - 8 * len(chips)) / len(chips)
        for i, (lbl, k, sv) in enumerate(chips):
            g = QRectF(r.x() + 12 + i * (cw + 8), r.y() + 8, cw, r.height() - 16)
            e.paint_card(p, g, c.st, t, dark=c.dark)
            cc = sev_col(c, sv)
            tx(c, p, g.x() + 22, g.y() + 22, lbl.upper(), c.mono(12, True), t["muted"], g.width() - 44)
            total = max(1, sum(n.values()))
            tx(c, p, g.x() + 22, g.y() + 58, str(k), c.nf(36, True), cc if k else t["muted"])
            tx(c, p, g.x() + 30 + twid(c, str(k), c.nf(36, True)), g.y() + 66, T("of %d") % total, c.mono(12), t["muted"])
            for j in range(total):
                rc = QRectF(g.x() + 22 + j * ((g.width() - 44) / total), g.bottom() - 30, (g.width() - 44) / total - 3, 8)
                if j < k:
                    sk().tint(p, rc, cc, 1.0)
                else:
                    e.box(p, rc, None, t["border"], 1)
    elif st == "Fiber":
        tx(c, p, r.x() + 20, r.y() + 22, T("%d checks") % sum(n.values()), c.f(13, True), t["muted"])
        sev_cells(c, p, QRectF(r.x() + 20, r.y() + 40, min(560, r.width() - 40), 14), n)
        x = r.x() + 20                                   # each count behind a dot in its cells' colour: the key (usr-adv-12)
        for k, lbl in (("danger", "Check this"), ("warning", "Worth a look"), ("info", "Good to know"), ("ok", "Fine")):   # the cells' order
            if k != "info" or n[k]:
                words = counted(n[k], T(lbl))
                e.dot(p, x + 5, r.y() + 74, 5, t["good"] if k == "ok" else sev_col(c, k))
                tx(c, p, x + 16, r.y() + 74, words, c.f(14), t["text"])
                x += 40 + twid(c, words, c.f(14))
    elif st == "Blueprint":
        ink = t["text"]
        low = r.height() < HERO_H["Blueprint"]             # the schedule's cells close up
        tx(c, p, r.x() + 14, r.y() + (12 if low else 14), T("SAFETY SCHEDULE"), c.mono(13, True), ink)
        cw = (r.width() - 28) / len(chips)
        for i, (lbl, k, sv) in enumerate(chips):
            g = QRectF(r.x() + 14 + i * cw, r.y() + (26 if low else 32), cw, 66 if low else 70)
            e.box(p, g, None, ink, 1)
            e.hline(p, g.x(), g.right(), g.y() + 24, ink, 1)
            tx(c, p, g.center().x(), g.y() + 12, lbl.upper(), c.mono(12, True), ink, g.width() - 10, "c")
            tx(c, p, g.center().x(), g.y() + (45 if low else 48), str(k), c.nf(28, True), ink, al="c")
    elif st == "Studio":
        e.paint_card(p, r.adjusted(0, 4, 0, -4), c.st, t, dark=c.dark)
        x, y0 = r.x() + 30, r.y() + (14 if r.height() < HERO_H["Studio"] else 24)
        for lbl, k, sv in chips:
            cc = sev_col(c, sv) if k else t["muted"]                # a zero is not a state: no red "00" (dvz-B-R4-08)
            e.box(p, QRectF(x, y0, 110, 44), t["bg"], t["border"], 1, radius=3)
            tx(c, p, x + 100, y0 + 22, "%02d" % k, c.nf(28, True), cc, al="r")
            for j, ln in enumerate(e.wrap(lbl.upper(), c.f(12, True), 126, 2)):      # "MERECE UN VISTA" on two lines
                tx(c, p, x, y0 + 58 + 14 * j, ln, c.f(12, True), t["muted"], 126)
            e.dot(p, x + 10, y0 + 8, 3, cc if k else t["border"])
            x += 134
        # (the page head over it says the count: not twice, hal-B-06)
    elif st == "Swiss":
        e.hline(p, r.x() + 8, r.right() - 8, r.y() + 2, t["text"], 3)
        total, x, full = max(1, sum(n.values())), r.x() + 16, min(640, r.width() - 32)
        inks = (("ok", t["text"]), ("warning", t["warn_dot"]), ("danger", t["danger"]), ("info", SWISS_NOTE[bool(c.dark)]))
        for k, fill in inks:                     # near-black beside near-black said nothing apart (dvz-A-R5-03)
            w = full * n[k] / total
            if w:
                e.box(p, QRectF(x, r.y() + 18, max(2, w - 3), 12), fill)
            x += w
        x = r.x() + 16
        for (k, fill), said_ in zip(inks, tally(n).split("  /  ")):      # the key shows each segment's own mark
            e.box(p, QRectF(x, r.y() + 45, 10, 10), fill)
            x += 16 + tx(c, p, x + 16, r.y() + 50, said_, c.f(14), t["muted"]) + 18
    elif st == "Root":
        tx(c, p, r.x() + 8, r.y() + 16, "" if c.beg else "$ mw-security --summary", c.mono(13), t["muted"])
        tx(c, p, r.x() + 8, r.y() + 34, tally(n), c.mono(13, True), t["text"], r.width() - 16)
    elif st == "Phosphor":
        tx(c, p, r.x() + 10, r.y() + 18, ("" if c.beg else "> ") + T("SECURITY CHECK DONE"), c.mono(13, True), t["accent"])
        tx(c, p, r.x() + 10, r.y() + 44, tally(n).upper(), c.mono(13), t["text"], r.width() - 20)
    else:
        e.box(p, r.adjusted(0, 3, 0, -3), t["raised"], t["border"], 1)
        sev_mark(c, p, r.x() + 14, r.center().y(), level)
        x = r.x() + 14 + mark_w(c, level) + 24
        tx(c, p, x, r.center().y(), tally(n), c.f(14, True), t["text"], r.right() - x - 16)     # the page head says the verdict: not twice (usr-adv-11)
    # a separator under the hero
    if st in ("Root", "Phosphor"):
        e.hline(p, r.x() + 8, r.right() - 8, r.bottom() - 2, t["muted"], 1, dash=[2, 3])


# ---------------------------------------------------------------------------
#  Sources: a register per look
# ---------------------------------------------------------------------------
SRC_H = {"Sleek": 176, "Signal / Voltage": 56, "Atlas": 96, "Scope": 76,
         "Fiber": 104, "Blueprint": 96, "Studio": 80, "Swiss": 132,
         "Root": 46, "Phosphor": 150, "": 56}
ADD_H = {"Sleek": 100, "Signal / Voltage": 56, "Atlas": 96, "Scope": 76,
         "Fiber": 104, "Blueprint": 76, "Studio": 80, "Swiss": 84,
         "Root": 46, "Phosphor": 100, "": 56}
SRC_LOW = {"Phosphor": 70, "Swiss": 64}       # a record's height in a window under 760 px
def low_words(c, it, width):
    """The words of a two-line record that may need a third in a narrow window (fr, es), and their lines."""
    if c.st == "Swiss":
        when = it["updated"] if it["updated"] not in ("", "\u2014") else ""
        s = it["gives"] if it.get("kind") == "add" else "  /  ".join(x for x in (it["status"], it["gives"], it["evidence"], when) if x)
        return c.eng.wrap(s, c.f(13), max(120, width - 120), 3)
    if c.st == "Phosphor" and it.get("kind") == "add":
        return c.eng.wrap(it["gives"], c.mono(12), max(120, width - 44), 3)      # the box is 4 px in, its words 20 px
    if c.st == "Root":
        return c.eng.wrap(it["gives"], c.mono(12), max(120, width - 60), 3) if it.get("kind") == "add" else [""]
    return [""]


PLAIN_COLS = ((10, "name", .26), (.28, "gives", .24), (.54, "evidence", .14), (.69, "status", .13), (.83, "updated", .14))
SRC_HEAD_H = {"Signal / Voltage": 34, "Blueprint": 30, "": 28}      # the looks whose register has a header band


def said(it):
    return (T("MiniWireshark sees this itself, so it is shown as fact.") if it.get("observed") else
            T("A helper told us this. It is shown beside what this computer sees, never added to it."))


def lines_(c, p, x, y, text, f, col, w, n=2, lh=17):
    """A register cell's words, whole: they wrap onto a second line before anything is cut."""
    for i, ln in enumerate(c.eng.wrap(str(text), f, w, n)):
        sk().tx(c, p, x, y + i * lh, ln, f, col, w)
    return len(c.eng.wrap(str(text), f, w, n))


def src_status_col(c, it):
    t = c.t
    if it.get("demo"):              # example data is not "Available": the status bar's amber (dvz-A-11)
        return t["warn"]
    return t["good"] if it.get("live") else t["muted"]


def s_common(c, p, r, it, x, w, tf, bf, col_t=None, three=True):
    t = c.t
    y = r.y() + 12
    sk().tx(c, p, x, y + 8, it["name"], tf, col_t or t["text"], w)
    if three:
        sk().tx(c, p, x, y + 28, qa.labelled(T("What it tells us"), it["gives"]), bf, t["muted"], w)
        sk().tx(c, p, x, y + 46, "%s  ·  %s" % (it["evidence"], it["details"]) if it["details"] else it["evidence"], bf, t["muted"], w)


def src_chip(c, p, x, cy, it, right=True):
    f = c.f(12, True)
    col = src_status_col(c, it)
    w = 22 + twid(c, it["status"], f) + 10
    x0 = x - w if right else x
    rc = QRectF(x0, cy - 12, w, 24)
    sk().tint(p, rc, col, .14, 12)
    c.eng.box(p, rc, None, col, 1, radius=12)
    c.eng.dot(p, x0 + 12, cy, 4, col)
    sk().tx(c, p, x0 + 22, cy, it["status"], f, c.t["text"])
    return w


def r_sleek(c, p, r, it, sel, hov, row):
    """Calm editorial card: the source, then what it tells us laid out as four small facts and one sentence."""
    t = c.t
    cr = r.adjusted(0, 6, 0, -6)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    kc = c.kc("device" if it["observed"] else "dns")
    x, w = cr.x() + 28, cr.width() - 56
    c.eng.dot(p, x + 18, cr.y() + 38, 18, kc, a=.16)
    sk().icon(c, p, "plug" if not it["observed"] else "server", x + 18, cr.y() + 38, 18, kc)
    sk().tx(c, p, x + 52, cr.y() + 30, it["name"], c.f(18, True), t["text"], w - 230)
    sk().tx(c, p, x + 52, cr.y() + 54, it["gives"], c.f(14), t["muted"], w - 230)
    src_chip(c, p, cr.right() - 28, cr.y() + 38, it)
    c.eng.hline(p, x, x + w, cr.y() + 78, t["border"], 1, .7)
    cols = [(T("Evidence"), it["evidence"])]          # (the state is the chip above: never said twice)
    ws_ = [1.45]
    for lab_, val_, wt_ in ((T("Updated"), it["updated"], .6), (T("Details"), it["details"], 1.05)):
        if val_ not in ("", "—", None):
            cols.append((lab_, val_))
            ws_.append(wt_)
    xx = x
    for (lab, val), wt in zip(cols, ws_):
        cw = w * wt / 4.0
        sk().tx(c, p, xx, cr.y() + 98, lab, c.f(12), t["muted"], cw - 12)
        lines_(c, p, xx, cr.y() + 118, val, c.f(14, True), t["text"], cw - 12 if lab != T("Details") else x + w - xx)
        xx += cw
    if row == 0 or not it.get("observed"):
        sk().tx(c, p, x, cr.y() + 146, said(it), c.f(13), t["muted"], w)


def _tile(c):
    """A flap tile's fill and ink for this theme."""
    t = c.t
    return (t["surf"], t["text"]) if c.dark else (t["text"], t["bg"])


def _flap(c, p, rc):
    fill, _ink = _tile(c)
    c.eng.box(p, rc, fill, c.t["border"] if c.dark else None, 1, 2)


def _flap_text(c, p, rc, txt, f, col, x=12):
    """The words of a tile in their own case, on two lines when they need them."""
    w = rc.width() - x - 12
    lines = c.eng.wrap(txt, f, w, 2)
    for j, ln in enumerate(lines):
        sk().tx(c, p, rc.x() + x, rc.center().y() + (j - (len(lines) - 1) / 2) * 17, ln, f, col, w)


def r_signal(c, p, r, it, sel, hov, row):
    """Departure board: every fact is a split-flap tile on its own column. Capitals are for the column heads only."""
    t = c.t
    e = c.eng
    _fill, ink = _tile(c)
    W = r.width()
    xs = sig_cols(W)
    ws = (xs[1] - xs[0] - 6, xs[2] - xs[1] - 6, xs[3] - xs[2] - 6, xs[4] - xs[3] - 6, W - xs[4] - 14)
    cy = r.center().y()
    h = 46
    if sel:
        e.box(p, QRectF(r.x(), r.y() + 2, W, r.height() - 4), None, t["accent"], 2)
    cells = (it["name"], it["gives"], it["evidence"], it["status"], it["updated"] if it["updated"] else "\u2014")
    for i, (x, w, txt) in enumerate(zip(xs, ws, cells)):
        rc = QRectF(r.x() + x, cy - h / 2, w, h)
        _flap(c, p, rc)
        f = c.mono(13) if i == 4 else c.f(14, True) if i == 0 else c.f(13)
        if i == 3:
            e.dot(p, rc.x() + 14, cy, 5, src_status_col(c, it) if it.get("live") else t["muted"])
            _flap_text(c, p, rc, txt, f, ink, 26)
            continue
        _flap_text(c, p, rc, txt, f, ink)


def sig_cols(W):
    """The board's columns: Status is wide enough for "Demo data" in French."""
    return (14, W * .31, W * .555, W * .705, W * .875)


def head_signal(c, p, r, labels=None):
    t = c.t
    labs = (T("Source"), T("Gives"), T("Evidence"), T("Status"), T("Updated"))
    W = r.width()
    xs = sig_cols(W)
    c.eng.box(p, r, t["bg"])
    for x, lab in zip(xs, labs):
        sk().tx(c, p, r.x() + x + 12, r.center().y(), lab.upper(), c.mono(12, True), t["muted"], W * .2)
    c.eng.hline(p, r.x(), r.right(), r.bottom() - 1, t["text"], 2)


def r_atlas(c, p, r, it, sel, hov, row):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    c.eng.hline(p, r.x() + 16, r.right() - 16, r.bottom() - .5, t["border"], 1, dash=[1, 3])
    c.eng.dot(p, r.x() + 34, r.y() + 20, 8, src_status_col(c, it))
    f = c.serif(17, True)
    fi = c.serif(14)
    fi.setItalic(True)
    # the name has all the room its state word leaves
    sk().tx(c, p, r.x() + 64, r.y() + 20, it["name"], f, t["text"], r.width() - 64 - 36 - twid(c, it["status"].lower(), fi))
    lines_(c, p, r.x() + 64, r.y() + 44, "%s. %s." % (it["gives"], it["evidence"]), fi, t["muted"], r.width() - 240, 2, 19)
    sk().tx(c, p, r.right() - 20, r.y() + 20, it["status"].lower(), fi, t["text"], al="r")
    if it["updated"] not in ("", "—"):
        sk().tx(c, p, r.right() - 20, r.y() + 44, it["updated"], c.serif(13), t["muted"], al="r")


def r_scope(c, p, r, it, sel, hov, row):
    t = c.t
    cr = r.adjusted(0, 4, 0, -4)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    sk().tx(c, p, cr.x() + 22, cr.y() + 18, "IN %d" % (row + 1), c.mono(12, True), t["accent"])
    sw = twid(c, it["status"].upper(), c.mono(12, True)) + 40          # the words run up to the status, not to a fixed slot
    nw = cr.width() - 80 - max(sw, 120)
    sk().tx(c, p, cr.x() + 80, cr.y() + 18, it["name"], c.mono(14, True), t["text"], nw)
    sk().tx(c, p, cr.x() + 80, cr.y() + 42, it["gives"], c.mono(12), t["muted"], nw)
    sx = cr.right() - max(sw, 120) + 14
    c.eng.dot(p, sx, cr.y() + 20, 5, src_status_col(c, it))
    sk().tx(c, p, sx + 14, cr.y() + 20, it["status"].upper(), c.mono(12, True), t["text"], sw)


def _fiber_lines(c, it, width):
    w = width - 60 - 48 - max(150, twid(c, it["status"], c.f(12, True)) + 40)
    return w, c.eng.wrap(it["gives"], c.f(13), max(120, w), 2)


def fiber_h(c, it, width):
    """A node grows by the second line of what it gives (imp-B-04: fr cut "cache ARP,…")."""
    name = c.eng.wrap(it["name"], c.f(15, True), max(120, _fiber_lines(c, it, width)[0]), 2)
    return SRC_H["Fiber"] + (17 if len(_fiber_lines(c, it, width)[1]) > 1 and len(name) > 1 else 0)


def r_fiber(c, p, r, it, sel, hov, row):
    """A node: its card, a line out of it to a port; the page joins the ports to one hub."""
    t = c.t
    cr = QRectF(r.x() + 4, r.y() + 8, r.width() - 56, r.height() - 16)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    col = src_status_col(c, it)
    c.eng.hline(p, cr.right(), r.right() - 14, r.center().y(), t["accent"], 2, .6)
    c.eng.dot(p, r.right() - 14, r.center().y(), 7, col, ring=t["bg"])
    x = cr.x() + 24                       # one dot per node: the port on the line (M-194)
    w, gives = _fiber_lines(c, it, r.width())
    f = c.f(15, True)
    name = c.eng.wrap(it["name"], f, w, 2)
    y = cr.y() + (20 if len(name) > 1 else 24)
    for ln in name:
        sk().tx(c, p, x, y, ln, f, t["text"], w)
        y += 19
    for ln in gives:
        sk().tx(c, p, x, y + 4, ln, c.f(13), t["muted"], w)
        y += 17
    when = it["updated"] if it["updated"] not in ("", "\u2014") else ""
    sk().tx(c, p, x, y + 5, "  \u00b7  ".join(x_ for x_ in (it["evidence"], when) if x_), c.f(12), t["muted"], w)
    src_chip(c, p, cr.right() - 18, r.center().y(), it)


def _bp_xs(x0, w):
    return [x0, x0 + 56, x0 + w * .42, x0 + w * .70]


def head_blueprint(c, p, r, labels=None):
    t = c.t
    ink = t["text"]
    cr = r.adjusted(2, 0, -2, 0)
    c.eng.box(p, cr, None, ink, 1)
    c.eng.box(p, QRectF(cr.x(), cr.y(), cr.width(), cr.height()), t["raised"], ink, 1)
    xs = _bp_xs(cr.x(), cr.width())
    for x in xs[1:]:
        c.eng.vline(p, x, cr.y(), cr.bottom(), ink, 1, .5)
    for x, lab in zip(xs, (T("No."), T("Source"), T("Evidence"), T("Status"))):
        sk().tx(c, p, x + 10, cr.center().y(), lab.upper(), c.mono(12, True), ink, 200)


def blueprint_h(c, it, width):
    """A schedule row is as tall as its tallest cell, so four sources fit where two did (hal-B-R5-03)."""
    xs = _bp_xs(0, width - 4)
    w1, w2 = xs[2] - xs[1] - 20, xs[3] - xs[2] - 20
    n = lambda s, f, w: len(c.eng.wrap(str(s), f, w, 2)) if s else 0      # noqa: E731
    left = 16 * n(it["name"], c.mono(13, True), w1) + 15 * n(it["gives"], c.mono(12), w1)
    mid = 16 * n(it["evidence"], c.mono(13), w2) + 15 * n(it["details"], c.mono(12), w2)
    return max(56, 17 + max(left, mid) + 7 + 8)


def r_blueprint(c, p, r, it, sel, hov, row):
    t = c.t
    ink = t["text"]
    cr = r.adjusted(2, 0, -2, 0)
    c.eng.box(p, cr, t["select"] if sel else None, ink, 1)
    xs = _bp_xs(cr.x(), cr.width())
    for x in xs[1:]:
        c.eng.vline(p, x, cr.y(), cr.bottom(), ink, 1, .5)
    f = c.mono(13)
    sk().tx(c, p, xs[0] + 8, cr.y() + 17, "S-%02d" % (row + 1), c.mono(12, True), ink)
    w1, w2 = xs[2] - xs[1] - 20, xs[3] - xs[2] - 20
    n = lines_(c, p, xs[1] + 10, cr.y() + 17, it["name"], c.mono(13, True), ink, w1, 2, 16)
    lines_(c, p, xs[1] + 10, cr.y() + 20 + 18 * n + 4, it["gives"], c.mono(12), t["muted"], w1, 2, 15)
    n = lines_(c, p, xs[2] + 10, cr.y() + 17, it["evidence"], f, ink, w2, 2, 16)
    lines_(c, p, xs[2] + 10, cr.y() + 20 + 18 * n + 4, it["details"], c.mono(12), t["muted"], w2, 2, 15)
    lines_(c, p, xs[3] + 10, cr.y() + 17, it["status"], c.mono(12, True), ink, cr.right() - xs[3] - 20, 2, 16)
    if it["updated"] not in ("", "—"):
        sk().tx(c, p, xs[3] + 10, cr.y() + 44, it["updated"], c.mono(12), t["muted"], cr.right() - xs[3] - 20)


def r_studio(c, p, r, it, sel, hov, row):
    t = c.t
    cr = r.adjusted(0, 4, 0, -4)
    c.eng.paint_card(p, cr, c.st, t, selected=sel, dark=c.dark)
    c.eng.dot(p, cr.x() + 32, cr.center().y(), 6, src_status_col(c, it))
    sk().tx(c, p, cr.x() + 64, cr.y() + 20, it["name"], c.f(15, True), t["text"], cr.width() - 270)
    sk().tx(c, p, cr.x() + 64, cr.y() + 42, it["gives"], c.f(13), t["muted"], cr.width() - 270)
    pw = max(120, twid(c, it["status"].upper(), c.f(12, True)) + 16)
    pl = QRectF(cr.right() - 16 - pw, cr.center().y() - 14, pw, 28)
    c.eng.box(p, pl, t["raised"], t["border"], 1, radius=3)
    sk().tx(c, p, pl.center().x(), pl.center().y(), it["status"].upper(), c.f(12, True), src_status_col(c, it), pw - 8, "c")


def _swiss_lines(c, it, width):
    wide = width >= 620                            # the status has its own column; else it follows the words
    w = max(200, width - 100 - (210 if wide else 16))
    return (wide, w, c.eng.wrap(it["name"], c.f(19, True), w, 2),
            c.eng.wrap("%s  /  %s" % (it["gives"], it["evidence"]), c.f(14), w, 3))


def swiss_h(c, it, width):
    wide, _w, name, lines = _swiss_lines(c, it, width)
    return 30 + 23 * len(name) + 13 + 20 * len(lines) + (0 if wide else 24) + 6


def r_swiss(c, p, r, it, sel, hov, row):
    t = c.t
    if row:                                        # the list's own top rule heads the first record: one rule per edge (imp-A-R6-04)
        c.eng.hline(p, r.x() + 8, r.right() - 8, r.y() + 1, t["text"], 1, .4)
    x = r.x() + 100
    c.eng.dot(p, r.x() + 34, r.y() + (22 if it.get("_low") else 26), 9, src_status_col(c, it))
    if it.get("_low"):                               # a short window: the name, and under it what it gives and its state
        sk().tx(c, p, x, r.y() + 22, it["name"], c.f(17, True), t["text"], r.width() - 120)
        when = it["updated"] if it["updated"] not in ("", "\u2014") else ""
        for j, ln in enumerate(low_words(c, it, r.width())):
            sk().tx(c, p, x, r.y() + 46 + 17 * j, ln, c.f(13), t["muted"], r.width() - 120)
        return
    wide, w, name, lines = _swiss_lines(c, it, r.width())
    f = c.f(19, True)
    y = r.y() + 26
    for ln in name:
        sk().tx(c, p, x, y, ln, f, t["text"], w)
        y += 23
    y += 13
    for ln in lines:
        sk().tx(c, p, x, y, ln, c.f(14), t["muted"], w)
        y += 20
    when = it["updated"] if it["updated"] not in ("", "\u2014") else ""
    if wide:
        sk().tx(c, p, r.right() - 20, r.y() + 26, it["status"], c.f(14, True), t["text"], 190, "r")
        if when:
            sk().tx(c, p, r.right() - 20, r.y() + 58, when, c.nf(13), t["muted"], 190, "r")
    else:
        sk().tx(c, p, x, y + 2, "  \u00b7  ".join(x_ for x_ in (it["status"], when) if x_), c.f(14, True), t["text"], w)


def r_root(c, p, r, it, sel, hov, row):
    t = c.t
    cy1, cy2 = r.y() + 12, r.y() + 32
    fg = t["bg"] if sel else t["text"]
    if sel:
        c.eng.box(p, r, t["text"])
    f = c.mono(13)
    s = "%-2d %s  [%s]  %s" % (row + 1, "├─" if True else "", it["status"], it["name"])
    sk().tx(c, p, r.x() + 8, cy1, s, c.mono(13, True), fg, r.width() - 16)
    sk().tx(c, p, r.x() + 40, cy2, "%s · %s" % (it["gives"], it["evidence"]), f, t["bg"] if sel else t["muted"], r.width() - 60)


def r_phosphor(c, p, r, it, sel, hov, row):
    """A text-mode window per source: a ruled frame, its title in the top edge, one key and value per line."""
    t = c.t
    e = c.eng
    cr = r.adjusted(2, 8, -2, -6)
    e.box(p, cr, t["select"] if sel else None, t["accent"], 1)
    e.box(p, cr.adjusted(3, 3, -3, -3), None, t["border"], 1)
    title = " [%d] %s " % (row + 1, it["name"].upper())
    f = c.mono(13, True)
    tw = min(cr.width() - 220, sk().twid(title, f))
    e.box(p, QRectF(cr.x() + 14, cr.y() - 8, tw + 4, 16), t["bg"])
    sk().tx(c, p, cr.x() + 16, cr.y(), title, f, t["accent"], tw)
    st = " %s " % it["status"].upper()
    sw = sk().twid(st, c.mono(12, True))
    e.box(p, QRectF(cr.right() - sw - 18, cr.y() - 8, sw + 4, 16), t["bg"])
    sk().tx(c, p, cr.right() - sw - 16, cr.y(), st, c.mono(12, True), src_status_col(c, it))
    y = cr.y() + 28
    if it.get("_low"):                              # a short window: two lines a record (its state stands in the top edge)
        y = cr.y() + 19
        sk().tx(c, p, cr.x() + 20, y, qa.labelled(T("Gives").lower()), c.mono(12), t["muted"], 120)
        sk().tx(c, p, cr.x() + 150, y, it["gives"], c.mono(12), t["text"], cr.width() - 170)
        sk().tx(c, p, cr.x() + 20, y + 20, qa.labelled(T("Evidence").lower()), c.mono(12), t["muted"], 120)
        sk().tx(c, p, cr.x() + 150, y + 20, it["evidence"] + ("" if it["updated"] in ("", "—") else "  ·  %s %s" % (T("Updated").lower(), it["updated"])),
                c.mono(12), t["text"], cr.width() - 170)
        return
    for lab, val in ((T("Gives"), it["gives"]), (T("Evidence"), it["evidence"]),
                     (T("Status"), it["status"]), (T("Updated"), it["updated"])):
        if val in ("", "—"):
            continue                                        # a lone dash says nothing (imp-C-13)
        sk().tx(c, p, cr.x() + 20, y, qa.labelled(lab.lower()), c.mono(12), t["muted"], 120)
        sk().tx(c, p, cr.x() + 150, y, val, c.mono(12), t["text"], cr.width() - 170)
        y += 20


def _dash_box(c, p, rc, col, radius=0):
    p.save()
    p.setPen(c.eng.pen(col, 1.4, [4, 3]))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rc, radius, radius) if radius else p.drawRect(rc)
    p.restore()


def _dash_ring(c, p, x, y, rad, col):
    p.save()
    p.setPen(c.eng.pen(col, 1.4, [4, 3]))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QtCore.QPointF(x, y), rad, rad)
    p.restore()


def r_note(c, p, r, it):
    """The check under the sources, in a window too short for its own card: the list's last row, in the same scroll."""
    t = c.t
    f = c.f(13, True)
    sk().tx(c, p, r.x() + 16, r.y() + 16, T("Reported vs observed"), f, t["text"], r.width() - 32)
    for j, ln in enumerate(c.eng.wrap(it["text"], c.f(13), r.width() - 32, 9)):
        sk().tx(c, p, r.x() + 16, r.y() + 36 + j * 17, ln, c.f(13), t["muted"], r.width() - 32)


ADD_SUB = ("Signal / Voltage", "Atlas", "Swiss")      # one subhead over the rows that are not connected
ADD_SUB_H = 30


def add_row(c, p, r, it, sel, row):
    """A helper waiting to be connected: the same record as a source, drawn dashed and empty, in the look's own idiom."""
    t = c.t
    e = c.eng
    st = c.st if not c.legacy else ""
    n, why = it["name"], it["gives"]
    if it.get("first_add") and st in ADD_SUB:
        sk().tx(c, p, r.x() + 16, r.y() + ADD_SUB_H / 2 + 2, T("Not connected"), c.f(13, True), t["muted"])
        e.hline(p, r.x() + 8, r.right() - 8, r.y() + ADD_SUB_H - 1, t["text"], 1.5)
        r = r.adjusted(0, ADD_SUB_H, 0, 0)
    x, W = r.x(), r.width()
    mu = t["muted"]
    if st == "Sleek":
        cr = r.adjusted(0, 6, 0, -6)
        _dash_box(c, p, cr, t["border"], 14)
        cx, cy = cr.x() + 46, cr.center().y()
        _dash_ring(c, p, cx, cy, 18, mu)                    # where a source has its mark: the slot stands empty, not blank
        sk().tx(c, p, cx + 40, cy - 14, n, c.f(17, True), t["text"], W - 260)
        for j, ln in enumerate(e.wrap(why, c.f(14), W - 260, 2)):
            sk().tx(c, p, cx + 40, cy + 8 + j * 17, ln, c.f(14), mu, W - 260)
        src_chip(c, p, cr.right() - 28, cr.y() + 24, it)        # said in words, where a source says its state (fed-B-R6-01)
    elif st == "Signal / Voltage":
        cy = r.center().y()
        name = QRectF(x + 14, cy - 23, W * .31 - 20, 46)
        rest = QRectF(x + W * .31, cy - 23, W * .69 - 14, 46)       # the words span Gives to Updated: never cut
        for rc in (name, rest):
            _dash_box(c, p, rc, t["border"], 2)
        _flap_text(c, p, name, n, c.f(14, True), mu)
        _flap_text(c, p, rest, why, c.f(13), mu)
    elif st == "Atlas":
        e.hline(p, x + 16, x + W - 16, r.bottom() - .5, t["border"], 1, dash=[1, 3])
        sk().tx(c, p, x + 64, r.y() + 20, n, c.serif(17, True), t["text"], W - 300)      # the same name as an occupied row; no "vacant", no italic placeholder
        fi = c.serif(14)
        fi.setItalic(True)
        for i, ln in enumerate(e.wrap(why, fi, W - 300, 2)):
            sk().tx(c, p, x + 64, r.y() + 44 + i * 18, ln, fi, mu)

    elif st == "Scope":
        cr = r.adjusted(0, 4, 0, -4)
        _dash_box(c, p, cr, t["border"], 3)
        sk().tx(c, p, cr.x() + 22, cr.y() + 18, "IN %d" % (row + 1), c.mono(12, True), mu)
        sk().tx(c, p, cr.x() + 80, cr.y() + 18, n, c.mono(14, True), t["text"], cr.width() - 420)
        for j, ln in enumerate(e.wrap(why, c.mono(12), cr.width() - 320, 9)):
            sk().tx(c, p, cr.x() + 80, cr.y() + 40 + j * 16, ln, c.mono(12), mu, cr.width() - 320)
        e.dot(p, cr.right() - 224, cr.y() + 20, 5, t["muted"])
        sk().tx(c, p, cr.right() - 210, cr.y() + 20, it["status"].upper(), c.mono(12, True), mu, 196)
    elif st == "Fiber":
        cr = QRectF(x + 4, r.y() + 8, W - 56, r.height() - 16)
        _dash_box(c, p, cr, t["border"], 12)
        pw = twid(c, it["status"], c.f(12, True)) + 32
        sk().tx(c, p, cr.x() + 24, cr.y() + 28, n, c.f(16, True), t["text"], cr.width() - 60 - pw)
        for j, ln in enumerate(e.wrap(why, c.f(13), cr.width() - 60 - pw, 3)):
            sk().tx(c, p, cr.x() + 24, cr.y() + 52 + j * 17, ln, c.f(13), mu, cr.width() - 60 - pw)
        src_chip(c, p, cr.right() - 18, cr.center().y(), it)
    elif st == "Blueprint":
        cr = r.adjusted(2, 0, -2, 0)
        e.box(p, cr, None, mu, 1)
        sk().tx(c, p, cr.x() + 8, cr.y() + 19, "S-%02d" % (row + 1), c.mono(12, True), mu)
        _dash_box(c, p, QRectF(cr.x() + 58, cr.y() + 6, cr.width() - 68, cr.height() - 12), mu)
        sk().tx(c, p, cr.x() + 72, cr.y() + 19, n, c.mono(13, True), t["text"], cr.width() - 100)
        for j, ln in enumerate(e.wrap(T("Not connected").upper() + " \u00b7 " + why, c.mono(12), cr.width() - 100, 2)):
            sk().tx(c, p, cr.x() + 72, cr.y() + 37 + j * 15, ln, c.mono(12), mu, cr.width() - 100)
    elif st == "Studio":
        cr = r.adjusted(0, 4, 0, -4)
        _dash_box(c, p, cr, t["border"], 6)
        sk().tx(c, p, cr.x() + 64, cr.y() + 18, n, c.f(15, True), mu, cr.width() - 270)
        for j, ln in enumerate(e.wrap(why, c.f(13), cr.width() - 270, 2)):
            sk().tx(c, p, cr.x() + 64, cr.y() + 40 + j * 16, ln, c.f(13), mu, cr.width() - 270)
        sk().tx(c, p, cr.right() - 108, cr.center().y(), it["status"].upper(), c.f(12, True), mu, 176, "c")
    elif st == "Swiss" and it.get("_low"):
        e.hline(p, x + 8, x + W - 8, r.y() + 1, t["text"], 1, .4)
        sk().tx(c, p, x + 100, r.y() + 22, n, c.f(17, True), t["text"], W - 120)
        for j, ln in enumerate(low_words(c, it, W)):
            sk().tx(c, p, x + 100, r.y() + 46 + 17 * j, ln, c.f(13), mu, W - 120)

    elif st == "Swiss":
        e.hline(p, x + 8, x + W - 8, r.y() + 1, t["text"], 1, .4)
        sk().tx(c, p, x + 100, r.y() + 20, n, c.f(19, True), t["text"], W - 120)
        for i, ln in enumerate(e.wrap(why, c.f(14), W - 120, 2)):
            sk().tx(c, p, x + 100, r.y() + 47 + i * 20, ln, c.f(14), mu, W - 120)

    elif st == "Root":
        sk().tx(c, p, x + 8, r.y() + 12, "%-2d \u251c\u2500 [%s]  %s" % (row + 1, it["status"], n), c.mono(13, True), mu, W - 16)
        for j, ln in enumerate(low_words(c, it, W)):
            sk().tx(c, p, x + 40, r.y() + 32 + 15 * j, ln, c.mono(12), mu, W - 60)
    elif st == "Phosphor":
        cr = r.adjusted(2, 8, -2, -6)
        _dash_box(c, p, cr, t["accent"])
        title = " [%d] %s " % (row + 1, n.upper())
        f = c.mono(13, True)
        tw = min(cr.width() - 220, sk().twid(title, f))
        e.box(p, QRectF(cr.x() + 14, cr.y() - 8, tw + 4, 16), t["bg"])
        sk().tx(c, p, cr.x() + 16, cr.y(), title, f, mu, tw)
        y = cr.y() + (19 if it.get("_low") else 28)      # the same lines and key column as the boxes above (imp-C-R5-01)
        ws = low_words(c, it, W)
        for j, ln in enumerate(ws):
            sk().tx(c, p, cr.x() + 20, y + 16 * j, ln, c.mono(12), t["text"], cr.width() - 40)
        y += 16 * (len(ws) - 1)
        sk().tx(c, p, cr.x() + 20, y + 20, qa.labelled(T("Status").lower()), c.mono(12), t["muted"], 120)
        sk().tx(c, p, cr.x() + 150, y + 20, it["status"], c.mono(12), t["text"], cr.width() - 170)
    else:                                   # Classic's table: a row like the others, under the same columns (uns-C-R4-05)
        cols = {k: (x + (cx if cx > 1 else cx * W), W * cw) for cx, k, cw in PLAIN_COLS}
        for k, said, wide in (("name", n, 0), ("gives", why, cols["evidence"][1]), ("status", it["status"], 0)):
            xx, w = cols[k]
            lines = len(c.eng.wrap(str(said), c.f(13), w + wide - 8, 3))
            lines_(c, p, xx, r.center().y() - 8 * (lines - 1), said, c.f(13), mu, w + wide - 8, 3)


def r_plain(c, p, r, it, sel, hov, row):
    t = c.t
    if sel:
        c.eng.box(p, r, t["select"])
    elif row % 2:
        c.eng.box(p, r, t["raised"])
    cy = r.center().y()
    W = r.width()
    for x, k, w in PLAIN_COLS:
        xx = r.x() + (x if x > 1 else x * W)
        if k == "updated" and it[k] in ("", "—"):         # a lone dash says nothing; "never" beside "Available" read as broken
            it = dict(it, updated=T("when asked") if it.get("status") == T("Available") else T("never"))
        n = len(c.eng.wrap(str(it[k]), c.f(13), W * w - 8, 2))
        lines_(c, p, xx, cy - 8 * (n - 1), it[k], c.f(13), t["text"], W * w - 8)


def head_plain(c, p, r):
    """Legacy: every list has column heads; this one too (imp-C-R2-07)."""
    t = c.t
    c.eng.box(p, r, t["raised"])
    for (x, _k, w), lab in zip(PLAIN_COLS, (T("Source"), T("Gives"), T("Evidence"), T("Status"), T("Updated"))):
        sk().tx(c, p, r.x() + (x if x > 1 else x * r.width()), r.center().y(), lab, c.f(12, True), t["text"], r.width() * w - 8)
    c.eng.hline(p, r.x(), r.right(), r.bottom() - .5, t["border"], 1)


SRC_HEAD = {"Signal / Voltage": head_signal, "Blueprint": head_blueprint, "": head_plain}
SRC = {"Sleek": r_sleek, "Signal / Voltage": r_signal, "Atlas": r_atlas,
       "Scope": r_scope, "Fiber": r_fiber, "Blueprint": r_blueprint,
       "Studio": r_studio, "Swiss": r_swiss, "Root": r_root,
       "Phosphor": r_phosphor, "": r_plain}


# ---------------------------------------------------------------------------
#  CardFrame: any widget inside the look's own page frame
# ---------------------------------------------------------------------------
class CardFrame(QtWidgets.QWidget):
    def __init__(self, win, title, inner):
        super().__init__()
        self.win = win
        self.title = title
        self.inner = inner
        self.lay = QtWidgets.QVBoxLayout(self)
        self.lay.addWidget(inner)
        self.restyle()

    tight = False         # a short window: no blank band between the title and the first row
    legend = ""           # a short plate's name, set into its top rule (no line of its own)
    SW_HEAD = 30          # Swiss: a section title is 14 px bold over a 1 px rule, never a display heading

    def _title_arg(self, c):
        return None if (c.st == "Swiss" and self.title) else self.title

    def restyle(self):
        c = sk().ctx(self.win)
        r = QRectF(0, 12, 400, 288)
        img = QtGui.QImage(8, 8, QtGui.QImage.Format_ARGB32)
        q = QtGui.QPainter(img)
        cont = c.eng.paint_card(q, r, c.st, c.t, self._title_arg(c), dark=c.dark)
        q.end()
        l, t_, rr, b = cont.x() + 1, cont.y() + 1, 400 - cont.right() + 1, 300 - cont.bottom() + 1
        if self._title_arg(c) is None and self.title:
            t_ += self.SW_HEAD
        if self.tight:
            t_ = min(t_, 24)
        self.lay.setContentsMargins(int(l), int(t_), int(rr), int(b))
        self.update()

    def paintEvent(self, _ev):
        c = sk().ctx(self.win)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        cont = c.eng.paint_card(p, QRectF(0.5, 12, self.width() - 1, self.height() - 13), c.st, c.t,
                                self._title_arg(c), dark=c.dark)
        if self._title_arg(c) is None and self.title:
            sk().tx(c, p, cont.x(), cont.y() + 12, self.title, c.f(14, True), c.t["text"], cont.width())
        if self.legend:
            f = c.f(12, True)
            w = sk().twid(self.legend, f) + 12
            p.fillRect(QRectF(14, 4, w, 16), QtGui.QColor(c.t["bg"]))
            sk().tx(c, p, 20, 12, self.legend, f, c.t["text"], w)
        if c.st == "Phosphor" and self.title:   # the legend sits on the frame: clear a gap behind it, as the record legends have
            e = c.eng
            f = e.font(c.st, e.T12, role="mono")
            s = "> " + self.title
            w = QtGui.QFontMetricsF(f).horizontalAdvance(s)
            e.box(p, (6, 3, w + 8, 18), c.t["bg"])
            e.text(p, 10, 4, s, f, c.t["accent"])
        p.end()
