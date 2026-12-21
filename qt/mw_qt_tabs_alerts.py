"""MiniWireshark V6 Modern on Qt: the Alerts view (themes thread; see CONTRACT.md).

An inbox with meaning and a next step: alerts grouped by how serious they are, each with what it means in
plain English and a real action, and a detail card for the chosen one. Words and filters are the core's
AlertsTab (values, _visible, related_name); the headline is the window's one verdict (win.overall_status).
Each style composes the board its own way (mw_qt_tabs_net_alerts_skins).
"""
import sys
import time
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T, load_style_engine

CLASSIC = "Opens in the classic window for now."


def bars():
    import sys
    m = sys.modules.get("mw_qt_tabs_bar")
    if m is None:
        import mw_qt_tabs_bar as m
    return m


def nb():
    return sys.modules["mw_qt_tabs_net_a0board"]


def txt():
    return sys.modules["mw_qt_tabs_net_text"]


class DetailCard(QtWidgets.QFrame):
    """The chosen alert: what it means, how sure, what to do, and the real buttons. The frame is the style's card."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("alertDetail")
        self.setMinimumWidth(280); self.setMaximumWidth(380)
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(2, 2, 2, 2)
        sc = QtWidgets.QScrollArea(); sc.setFrameShape(QtWidgets.QFrame.NoFrame); sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sc.viewport().setAutoFillBackground(False)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget#alertDetailInner { background: transparent; }")
        inner = QtWidgets.QWidget(); inner.setAutoFillBackground(False); inner.setObjectName("alertDetailInner")
        sc.setWidget(inner); outer.addWidget(sc, 100); self.scroll = sc
        lay = QtWidgets.QVBoxLayout(inner); lay.setSpacing(6)
        self.lay = lay
        self.sev = QtWidgets.QLabel(); self.sev.setObjectName("muted")
        self.title = QtWidgets.QLabel(); self.title.setWordWrap(True)
        f = self.title.font(); f.setPixelSize(18); f.setBold(True); self.title.setFont(f)
        self.sure = QtWidgets.QLabel(); self.sure.setObjectName("muted"); self.sure.setWordWrap(True)
        self.h1 = self._h(T("What it means")); self.means = self._body()
        self.h2 = self._h(T("What to do")); self.steps = self._body()
        self.h3 = self._h(T("What was seen")); self.seen = self._body(); self.seen.setObjectName("muted")
        self.primary = QtWidgets.QPushButton(); self.primary.setObjectName("alertAct")      # the card's own look, never the loud solid CTA
        self.ackb = QtWidgets.QPushButton(T("I know about this"))
        self.copy = QtWidgets.QPushButton(T("Copy report"))
        self.more = QtWidgets.QPushButton(T("Details"))
        self.note = self._body(); self.note.setObjectName("muted"); self.note.setText(T(txt().DISCLAIMER))
        for w in (self.sev, self.title, self.sure, self.h1, self.means, self.h2, self.steps, self.h3, self.seen):
            lay.addWidget(w)
        # the real buttons live outside the scrolling text, right under it (never cut off, in any language); the
        # text takes only the height it needs, so no void opens between "What to do" and the actions
        foot = QtWidgets.QVBoxLayout(); foot.setSpacing(6); foot.setContentsMargins(14, 4, 14, 12)
        foot.addWidget(self.primary); foot.addWidget(self.ackb)
        row2 = QtWidgets.QHBoxLayout(); row2.setSpacing(8); self.row2 = row2
        row2.addWidget(self.copy); row2.addWidget(self.more); row2.addStretch(1); foot.addLayout(row2)
        outer.addLayout(foot); self.foot = foot
        under = QtWidgets.QVBoxLayout(); under.setContentsMargins(14, 0, 14, 10); under.addWidget(self.note); self.under = under
        outer.addLayout(under); outer.addStretch(1)
        for b in (self.primary, self.ackb, self.copy, self.more):
            b.setMinimumHeight(30)
        self.primary.clicked.connect(lambda: view._primary(self.key))
        self.ackb.clicked.connect(lambda: view._ack_keys([self.key]))
        self.copy.clicked.connect(lambda: view._copy(self.key))
        self.more.clicked.connect(lambda: view._open_key(self.key))
        self.key = None
        self._styled = None
        self.set_margins()

    def fit_text(self):
        """The scrolling text is as tall as its words (and no taller)."""
        h = self.lay.totalHeightForWidth(max(200, self.scroll.viewport().width()))
        if h > 0:
            self.scroll.setMaximumHeight(h + 2)
            # a short window: the standing disclaimer (also the count's tooltip) steps aside before the alert's own words are cut
            nw = max(200, self.width() - 32)
            used = h + 6 + self.foot.sizeHint().height() + self.note.heightForWidth(nw) + 10 + 3 * max(0, self.layout().spacing())
            self.note.setVisible(self.height() >= used)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_text()

    def _h(self, s):
        l = QtWidgets.QLabel(s); f = l.font(); f.setBold(True); f.setPixelSize(14); l.setFont(f)
        return l

    def _body(self):
        l = QtWidgets.QLabel(); l.setWordWrap(True); l.setTextFormat(Qt.PlainText)
        return l

    def set_margins(self):
        eng = load_style_engine(); st = (eng.STATE.get("style") or "") if eng else ""
        pad = eng.card_metrics(st)["pad"] if eng else 16
        pad = max(pad, 14)
        self.lay.setContentsMargins(pad, pad + 6, pad, 4)

    HEADS = {}

    def restyle(self, eng, st, t):
        """The inspector in the voice of the style: headings, action buttons, rules (not one card for all twelve)."""
        key = (st, t.get("accent"), t.get("bg"))
        if key == self._styled:
            return
        self._styled = key
        g = lambda k, fb="#888888": t.get(k) or fb          # noqa: E731
        text, mut, acc = g("text"), g("muted"), g("accent")
        have = set(QtGui.QFontDatabase.families())

        def fam(role):                      # a style sheet takes one family: the first of the look's stack that is installed
            stack = eng.font_stack(st, role)
            for f in stack:
                if f in have:
                    return '"%s"' % f
            return next((f for f in stack if f in ("monospace", "serif", "sans-serif")), "sans-serif")
        mono, serif = fam("mono"), fam("serif")
        for w, base in ((self.h1, "What it means"), (self.h2, "What to do"), (self.h3, "What was seen")):
            b = T(base)
            w.setText({"Root": "-- %s --" % b.lower(), "Phosphor": "== %s ==" % b.upper(), "Blueprint": b.upper(),
                       "Swiss": b, "Atlas": b}.get(st, b))
        look = {
            "Root": "QLabel{font-family:%s;} QPushButton{background:transparent;border:none;font-family:%s;color:%s;padding:2px 4px;}"
                    "QPushButton:disabled{color:%s;}" % (mono, mono, g("link"), mut),
            "Phosphor": "QLabel{font-family:%s;} QPushButton{background:transparent;border:none;font-family:%s;color:%s;padding:2px 4px;}"
                        "QPushButton:disabled{color:%s;}" % (mono, mono, acc, mut),
            "Swiss": "QPushButton{background:transparent;border:none;text-decoration:underline;font-weight:bold;padding:3px 0;margin-right:10px;}"
                     "QPushButton:disabled{color:%s;}" % mut,
            "Atlas": "QLabel{font-family:%s;} QPushButton{background:transparent;border:none;font-family:%s;font-style:italic;"
                     "text-decoration:underline;padding:3px 4px;} QPushButton:disabled{color:%s;}" % (serif, serif, mut),
            "Blueprint": "QLabel{font-family:%s;} QPushButton{background:transparent;border:1px solid %s;border-radius:0;font-family:%s;padding:4px 10px;}"
                         "QPushButton:disabled{color:%s;border-color:%s;}" % (mono, text, mono, mut, mut),
            "Scope": "QPushButton{background:transparent;border:1px solid %s;border-radius:2px;color:%s;padding:4px 12px;}"
                     "QPushButton:disabled{color:%s;border-color:%s;}" % (acc, acc, mut, mut),
            "Studio": "QPushButton{background:%s;border:1px solid #000;border-bottom:2px solid #000;border-radius:3px;padding:4px 12px;}"
                      "QPushButton:disabled{color:%s;}" % (g("raised"), mut),
            "Fiber": "QPushButton{background:transparent;border:1px solid %s;border-radius:14px;color:%s;padding:4px 14px;}"
                     "QPushButton:disabled{color:%s;border-color:%s;}" % (acc, acc, mut, mut),
            "Signal / Voltage": "QPushButton{background:transparent;border:2px solid %s;border-radius:0;font-weight:bold;padding:3px 10px;}"
                                "QPushButton:disabled{color:%s;border-color:%s;}" % (text, mut, mut),
        }.get(st, "QPushButton{background:transparent;border:1px solid %s;border-radius:8px;color:%s;padding:4px 12px;}"
                  "QPushButton:disabled{color:%s;border-color:%s;}" % (acc, acc, mut, mut))
        look += ("QPushButton#alertAct{background:%s;color:%s;border:1px solid %s;font-weight:bold;font-style:normal;"
                 "text-decoration:none;font-size:13px;padding:4px 12px;margin:0;}" % (acc, g("bg"), acc))
        self.setStyleSheet(look)
        self.sev.setContentsMargins(0, 0, 0, 12 if st == "Blueprint" else 0)        # the title block's rule runs below the words

    def classic(self):
        """Classic after a Modern look: drop that look's style sheet and its "== HEADING ==" marks."""
        if self._styled is None:
            return
        self._styled = None
        self.setStyleSheet("")
        self.sev.setContentsMargins(0, 0, 0, 0)
        for w, base in ((self.h1, "What it means"), (self.h2, "What to do"), (self.h3, "What was seen")):
            w.setText(T(base))

    def paintEvent(self, _ev):
        eng = load_style_engine()
        if eng is None:
            return
        st = eng.STATE.get("style") or ""; dark = bool(eng.STATE.get("dark"))
        t = eng.palette(st, dark)
        if st:
            self.restyle(eng, st, t)
        else:
            self.classic()
        p = QtGui.QPainter(self)
        try:
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            w, h = self.width(), self.height()
            C = QtGui.QColor
            if st == "Root":                                   # monospace sections between `--` rules
                p.setPen(QtGui.QPen(C(t["edge"]), 1, Qt.DashLine)); p.drawLine(0, 1, w, 1); p.drawLine(0, h - 2, w, h - 2)
            elif st == "Phosphor":
                p.setPen(QtGui.QPen(C(t["accent"]), 1)); p.setBrush(Qt.NoBrush); p.drawRect(QtCore.QRectF(1.5, 1.5, w - 3, h - 3))
            elif st == "Swiss":                                # a ruled column: heavy rule on top, hairline on the left
                p.fillRect(QtCore.QRectF(0, 0, w, 3), C(t["text"])); p.fillRect(QtCore.QRectF(0, 3, 1, h), C(t["line"]))
            elif st == "Atlas":                                # a caption block between double rules
                p.setPen(QtGui.QPen(C(t["text"]), 1)); p.drawLine(0, 1, w, 1); p.drawLine(0, 4, w, 4); p.drawLine(0, h - 2, w, h - 2)
            elif st == "Blueprint":                            # a title block: boxed, with the header cell ruled off
                p.setPen(QtGui.QPen(C(t["text"]), 1)); p.setBrush(Qt.NoBrush); p.drawRect(QtCore.QRectF(.5, .5, w - 1, h - 1))
                y_ = self.sev.mapTo(self, QtCore.QPoint(0, self.sev.height())).y() - 4
                p.drawLine(0, y_, w, y_)
            elif st == "Scope":                                # a panel with corner ticks and an accent label bar
                p.fillRect(QtCore.QRectF(0, 0, w, h), C(t["panel"])); p.setPen(QtGui.QPen(C(t["accent"]), 1))
                for (x, y, dx, dy) in ((1, 1, 1, 1), (w - 2, 1, -1, 1), (1, h - 2, 1, -1), (w - 2, h - 2, -1, -1)):
                    p.drawLine(x, y, x + dx * 10, y); p.drawLine(x, y, x, y + dy * 10)
            else:
                eng.paint_card(p, QtCore.QRectF(1, 1, w - 2, h - 2), st, t, None, None, False, dark)
        finally:
            p.end()

    def show_entry(self, e, steps, meaning, seen, act, ackd):
        self.key = e["key"]
        self.sev.setText(T({"DANGER": "Danger", "WARNING": "Warning", "INFO": "Info"}[e["sev"]]) + "  ·  " + e["ago"])
        self.title.setText(e["title"])
        self.sure.setText(T("How sure: %s") % T(e["conf"]) if e["conf"] else "")
        self.means.setText(meaning)
        self.steps.setText("\n".join("%d.  %s" % (i + 1, s) for i, s in enumerate(steps)))
        self.seen.setText(T(seen) if seen else ""); self.h3.setVisible(bool(seen)); self.seen.setVisible(bool(seen))
        self.primary.setText(act); self.ackb.setEnabled(not ackd)
        self.ackb.setText(T("I know about this") if not ackd else T("Already handled"))
        self.primary.setToolTip(act); self.ackb.setToolTip(self.ackb.text())
        self.fit_text()
        QtCore.QTimer.singleShot(0, self.fit_text)


def parts_text(st):
    """'2 alerts + 1 health check = 3 things to check': what each part of the one count is."""
    if not st.count:
        return ""
    bits = []
    if st.n_alert:
        bits.append(T("1 alert") if st.n_alert == 1 else T("%d alerts") % st.n_alert)
    if st.n_health:
        bits.append(T("1 health check") if st.n_health == 1 else T("%d health checks") % st.n_health)
    if len(bits) == 1:                              # one kind only: "1 thing to check (1 health check)", no equals sign in prose
        return st.headline + " (" + bits[0] + ")"
    return " + ".join(bits) + " = " + st.headline


@register_tab
class AlertsView(QtTab):
    name = "alerts"
    page_head = True

    SEVS = (("All", "All"), ("DANGER", "Danger"), ("WARNING", "Warning"), ("INFO", "Info"))

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = self.bar = bars().StyleBar(self)
        fl = bar
        self.ack = bars().Toggle(T("Show handled"), T("Show handled")); self.ack.setChecked(False)
        self.ack.toggled.connect(self.rebuild); fl.addWidget(self.ack)
        self.sev = QtWidgets.QComboBox()
        for _v, lab in self.SEVS:
            self.sev.addItem(T(lab))
        self.sev.setAccessibleName(T("Severity")); self.sev.currentIndexChanged.connect(self.rebuild)
        fl.addWidget(self.sev)
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText(T("Search alerts"))
        self.q.setAccessibleName(T("Search alerts")); self.q.setClearButtonEnabled(True); self.q.setMinimumWidth(160)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150, timeout=self.rebuild)
        self.q.textChanged.connect(lambda _s: self._soon.start())
        fl.addWidget(self.q)
        self.inv = QtWidgets.QPushButton(T("Investigate…")); self.inv.setEnabled(False); self.inv.setToolTip(T(CLASSIC))
        self.inv.hide()                              # not wired yet: it lives in the More menu, not as a dead button in the bar
        self.review = QtWidgets.QPushButton(T("Review")); self.review.setToolTip(T("The newest serious alert first"))
        self.review.clicked.connect(self._review); fl.addWidget(self.review)
        self.ackb = QtWidgets.QPushButton(T("Acknowledge")); self.ackb.clicked.connect(self._acknowledge); fl.addWidget(self.ackb)
        self.details = QtWidgets.QPushButton(T("Details")); self.details.clicked.connect(self._open); fl.addWidget(self.details)
        self.more = QtWidgets.QPushButton(T("More")); self.more.setMenu(self._more_menu()); fl.addWidget(self.more)
        self.count = QtWidgets.QLabel(""); self.count.setObjectName("muted"); fl.addWidget(self.count)
        self.count.setToolTip(T(txt().DISCLAIMER)); self.count.setAccessibleDescription(T(txt().DISCLAIMER))
        self.bar.mark(self.ackb, essential=True); self.bar.mark(self.ack, essential=True)
        lay.addWidget(bar)
        body = QtWidgets.QWidget(); bl = QtWidgets.QHBoxLayout(body); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(0)
        self.list = nb().Board(self.win, "alerts", T("Alerts"))
        self.list.changed.connect(self._user_sel); self.list.opened.connect(self._open_key)
        self.list.toggled.connect(self._toggle_group); self.list.acted.connect(self._acted)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda pos: self._more_menu().exec(self.list.viewport().mapToGlobal(pos)))
        bl.addWidget(self.list, 1)
        self.card = DetailCard(self); bl.addWidget(self.card, 0)
        self.card.setContentsMargins(0, 0, 0, 0)
        self.drawer_open = False                     # narrow windows: the inspector is a drawer, opened by choosing an alert
        self.card.close_btn = QtWidgets.QPushButton(T("Close")); self.card.close_btn.setMinimumHeight(30)
        self.card.close_btn.clicked.connect(self._close_drawer); self.card.close_btn.hide()
        self.card.row2.insertWidget(2, self.card.close_btn)
        lay.addWidget(body, 1)
        self.empty = self.win.empty_state(self, "nodata", "All clear", "Anything unusual on your network shows up here.")
        lay.addWidget(self.empty, 1); self.empty.hide()
        self.body = body
        self._sig = None; self._open_groups = set(); self._auto = set(); self._rows = {}

    # ---- data ----------------------------------------------------------
    def _more_menu(self):
        m = QtWidgets.QMenu(self)
        m.addAction(T("Details"), self._open)
        m.addAction(T("Acknowledge"), self._acknowledge)
        a_ = m.addAction(T("Investigate…")); a_.setEnabled(False); a_.setToolTip(T(CLASSIC))
        m.addAction(T("Go to related"), self._related)
        m.addAction(T("Copy report"), lambda: self._copy(None))
        for lab in ("Mark expected", "Mute this type", "Mute for this device", "Snooze"):
            a = m.addAction(T(lab)); a.setEnabled(False); a.setToolTip(T(CLASSIC))
        m.setToolTipsVisible(True)
        return m

    def _shim(self):
        mw = qa.mw
        sh = types.SimpleNamespace(
            model=self.model, app=types.SimpleNamespace(SEVERITY_ICON=mw.MiniWireshark.SEVERITY_ICON),
            show_ack_var=types.SimpleNamespace(get=self.ack.isChecked),
            sev_var=types.SimpleNamespace(get=lambda: self.SEVS[max(0, self.sev.currentIndex())][0]),
            q_var=types.SimpleNamespace(get=self.q.text))
        sh.related_name = lambda dev: mw.AlertsTab.related_name(sh, dev)
        return sh

    def rows(self):
        tab = qa.mw.AlertsTab; sh = self._shim(); out = []
        rank = {"DANGER": 0, "WARNING": 1}
        alerts = sorted(self.model.alerts.alerts.values(), key=lambda a: (
            rank.get(a.severity, 2) if not a.acknowledged else 3, -(a.last_seen or a.when or 0)))
        for a in alerts:
            if not tab._visible(sh, a):
                continue
            v = tab.values(sh, a)
            out.append(self._row(a, v))
        return out

    def _row(self, a, v):
        who = str(v[3] or "").strip()
        who = "" if who in ("—", "-", "–") else who
        title = str(v[2] or a.reason)
        low = title.lower()
        if who and (who.lower() in low or "(" in title):
            who = ""                      # never the same name twice
        meaning, _steps, _tgt = txt().MEANING.get(a.kind, txt().GENERIC)
        meaning = T(meaning) if a.kind in txt().MEANING else T(a.interpretation or meaning)
        ts = a.last_seen or a.when or 0
        when = str(v[1])
        return dict(kind="row", key=a.id, akind=a.kind, sev=a.severity if a.severity in ("DANGER", "WARNING") else "INFO",
                    title=title, who=who, when=when, ago=when, ts=ts, conf=str(v[4] or ""), count=int(a.count or 1),
                    status=T(str(v[6])), ack=bool(a.acknowledged), meaning=meaning,
                    tgt=txt().MEANING.get(a.kind, txt().GENERIC)[2], tip="%s\n%s, %s" % (title, who, when))

    @staticmethod
    def _group_title(akind, n, is_open):
        """Closed: how many are folded in. Open: a plain label, because the list below is the count (never "6" above six rows)."""
        if akind == "new_device":
            return T("Devices that joined your network") if is_open else T("%d devices joined your network") % n
        return T("Similar notices") if is_open else T("%d similar notices") % n

    def _entries(self, rows):
        """Sections: needs attention, new notices (the repeats folded), already handled."""
        sec = {"att": [], "info": [], "done": []}
        for r in rows:
            (sec["done"] if r["ack"] else sec["att"] if r["sev"] != "INFO" else sec["info"]).append(r)
        out = []; n = 0

        def add(title, items, fold=False):
            nonlocal n
            if not items:
                return
            out.append(dict(kind="head", key="h:" + title, title=title % len(items) if "%d" in title else title))
            if fold:
                byk = {}
                for r in items:
                    byk.setdefault(r["akind"], []).append(r)
                done = set()
                for r in items:
                    grp = byk[r["akind"]]
                    if len(grp) >= 3:
                        gk = "grp:" + r["akind"]
                        if gk in done:
                            continue
                        done.add(gk)
                        if gk not in self._auto:             # a folded group opens once, so the page is not a blank with one line
                            self._auto.add(gk)
                            if len(grp) <= 12:
                                self._open_groups.add(gk)
                        n += 1
                        newest = max(grp, key=lambda x: x["ts"])
                        out.append(dict(kind="group", key=gk, sev="INFO", i=n, n=n, akind=r["akind"], count=len(grp), group=True,
                                        open=gk in self._open_groups, ack=False, ts=newest["ts"], when=newest["when"], ago=newest["when"],
                                        who="", meaning="", conf="", status="", act_label="", tgt="none",
                                        title=self._group_title(r["akind"], len(grp), gk in self._open_groups),
                                        tip=T("Click to show or hide them")))
                        if gk in self._open_groups:
                            for m in grp:
                                n += 1; out.append(dict(m, i=n, n=n))
                        continue
                    n += 1; out.append(dict(r, i=n, n=n))
            else:
                for r in items:
                    n += 1; out.append(dict(r, i=n, n=n))
        add(T("Needs attention (%d)"), sec["att"])
        add(T("Notices (%d)"), sec["info"], True)
        add(T("Already handled (%d)"), sec["done"])
        k_ = 0                                           # margin numerals count notices only: a group header takes none
        for e in out:
            if e["kind"] in ("head", "group"):
                e["num"] = 0
            else:
                k_ += 1; e["num"] = k_
        for e in out:
            if e["kind"] == "row":
                e["act_label"] = {"device": T("See the device"), "website": T("See the website"), "none": T("Show details")}[e["tgt"]]
        return out

    def refresh(self):
        self.rebuild()

    def on_events(self, kind, _events):
        if kind == "alerts":
            self.rebuild()

    def _head(self, rows, serious, new):
        st = self.win.overall_status()
        parts = parts_text(st)
        others = max(0, len(new) - len(serious))
        if parts:                                   # "2 alerts + 1 health check = 3 things to check"
            detail = parts + (". " + (T("%d other notices.") % others) if others else "")
        elif serious:
            detail = st.headline
        elif new:
            kinds = {r["akind"] for r in rows if not r["ack"]}
            what = T("new devices joined") if kinds == {"new_device"} else T("worth a look when you have a minute")
            detail = T("Nothing urgent. %d notices: %s.") % (len(new), what)
        else:
            detail = st.headline if st.level != "ok" else T("Nothing urgent.")
        title = qa.split_emoji(self.win.tab_label("alerts"))[1] if hasattr(qa, "split_emoji") else T("Alerts")
        self.win.set_head("alerts", title, detail, st.level if serious or st.level in ("warn", "danger") else (
            "notice" if new and st.level == "ok" else st.level))

    def rebuild(self):
        rows = self.rows()
        allx = list(self.model.alerts.alerts.values())
        new = [a for a in allx if not a.acknowledged]
        serious = [a for a in new if a.severity in ("DANGER", "WARNING")]
        self._head(rows, serious, new)
        st = self.win.overall_status()
        beg = bool(self.win.beginner_mode)
        self.bar.set_beginner(beg)
        self.ackb.setText(T("Mark as seen") if beg else T("Acknowledge"))
        self.ackb.setToolTip(T("Mark the chosen alerts as seen"))
        eng_ = load_style_engine()
        classic = eng_ is not None and not (eng_.STATE.get("style") or "")
        self.count.setText("" if classic else T("%d listed") % len(rows))      # Classic: the section titles already count them
        self.review.setEnabled(bool(serious))
        sig = (tuple((d["key"], d["when"], d["count"], d["ack"]) for d in rows), frozenset(self._open_groups), beg,
               qa.mw.CURRENT_LOCALE if hasattr(qa.mw, "CURRENT_LOCALE") else "")
        if sig == self._sig:
            return
        self._sig = sig
        self._rows = {d["key"]: d for d in rows}
        ents = self._entries(rows)
        ts = [d["ts"] for d in rows if d["ts"]]
        ctx = dict(beg=beg, nrows=len([d for d in rows if not d.get('group')]), t0=min(ts + [time.time() - 3600]), t1=max(ts + [time.time()]),
                   serious=st.count, n_alert=st.n_alert, n_health=st.n_health, parts=parts_text(st),
                   headline=st.headline if st.count else T("Nothing needs attention"))
        self.list.set_entries(ents, ctx)
        cur_e = next((e for e in ents if e["key"] == self.list.cur), None)
        if self.list.cur is None or (not getattr(self, "_picked", False) and cur_e
                                     and any(e["kind"] == "row" and not e["ack"] and e["sev"] != "INFO" for e in ents)):
            first = next((e for e in ents if e["kind"] == "row" and not e["ack"] and e["sev"] != "INFO"), None) or \
                next((e for e in ents if e["kind"] == "row"), None)
            if first:
                self.list.cur = first["key"]; self.list.sel = {first["key"]}
        self._sel_changed()
        has = bool(rows)
        self.body.setVisible(has); self.empty.setVisible(not has)
        if not has:
            if self.q.text().strip() or self.sev.currentIndex():
                self.empty.kind = "filtered"
                self.empty.set("No alerts match.", "Clear the search or pick All severities.", (T("Clear filters"), self._clear))
            else:
                self.empty.kind = "nodata" if self.ctl.data_mode in ("live", "demo") else "idle"
                self.empty.set("All clear" if self.ctl.data_mode in ("live", "demo") else "Not watching yet",
                               "Anything unusual on your network shows up here." if self.ctl.data_mode in ("live", "demo")
                               else "Start watching and unusual things on your network will show up here.", None)

    def _clear(self):
        self.q.clear(); self.sev.setCurrentIndex(0)

    # ---- selection and actions ----------------------------------------
    def _selected_keys(self):
        al = self.model.alerts.alerts
        ks = [k for k in self.list.sel if k in al]
        for k in list(self.list.sel):
            if k.startswith("grp:"):
                ks += [m["key"] for m in self._rows.values() if m["akind"] == k[4:] and not m["ack"] and m["sev"] == "INFO"]
        return ks

    def _selected(self):
        al = self.model.alerts.alerts
        return [al[k] for k in self._selected_keys() if k in al]

    def narrow(self):
        w = self.window().width() if self.window() is not None else 1440
        return w < 1100

    def _user_sel(self, *_a):
        self._picked = True                  # the reader chose: never move the selection under them
        if self.narrow():
            self.drawer_open = True
        self._sel_changed()

    def _close_drawer(self):
        self.drawer_open = False; self._sel_changed(); self.list.setFocus()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._sig is not None and hasattr(self, "card"):
            self._sel_changed()

    def _sel_changed(self, *_a):
        on = bool(self._selected_keys())
        self.ackb.setEnabled(on); self.details.setEnabled(on)
        self.ackb.setToolTip(T("Mark the chosen alerts as seen") if on else T("Choose an alert first"))
        self.details.setToolTip("" if on else T("Choose an alert first"))
        k = self.list.cur
        a = self.model.alerts.alerts.get(k)
        d = self._rows.get(k)
        narrow = self.narrow()
        self.card.close_btn.setVisible(narrow)
        if a is None or d is None or (narrow and not self.drawer_open):
            self.card.setVisible(False); return
        self.card.setVisible(True)
        info = txt().MEANING.get(a.kind, txt().GENERIC)
        steps = [T(s) for s in info[1]]
        seen = (a.observed or "").strip()
        self.card.show_entry(d, steps, d["meaning"], seen, d["act_label"] if "act_label" in d else T("Show details"), a.acknowledged)
        e = next((c[1] for c in self.list.cells if c[1].get("key") == k), None)
        if e:
            self.card.primary.setText(e["act_label"])

    def _toggle_group(self, key):
        self._open_groups ^= {key}
        self._sig = None; self.rebuild()

    def _acted(self, key, act):
        if act == "ack":
            self._ack_keys([key])
        else:
            self._primary(key)

    def _primary(self, key):
        a = self.model.alerts.alerts.get(key)
        if a is None:
            return
        tgt = txt().MEANING.get(a.kind, txt().GENERIC)[2]
        refs = a.refs or {}
        if tgt == "device" and (refs.get("device") in self.model.registry.by_key or a.device_key in self.model.registry.by_key):
            self.win.show_device(refs.get("device") if refs.get("device") in self.model.registry.by_key else a.device_key)
        elif tgt == "website" and refs.get("website"):
            self.win.goto("websites", refs["website"])
        else:
            self.win.inspect("alert", key)

    def _ack_keys(self, keys):
        al = self.model.alerts.alerts
        for k in keys:
            if k in al:
                al[k].acknowledged = True
        self._sig = None
        self.win.overall_status(force=True)
        self.rebuild()

    def _copy(self, key):
        al = self.model.alerts.alerts
        a = al.get(key) if key else (self._selected() or [None])[0]
        if a is None:
            return
        info = txt().MEANING.get(a.kind, txt().GENERIC)
        body = "\n".join([a.reason, "", T("What it means") + ": " + (T(info[0]) if a.kind in txt().MEANING else T(a.interpretation)),
                          T("What was seen") + ": " + (a.observed or ""), T("How sure: %s") % T(a.confidence or "")])
        QtWidgets.QApplication.clipboard().setText(body)
        self.win.statusBar().showMessage(T("Report copied"), 3000) if hasattr(self.win, "statusBar") else None

    def _open_key(self, key=None):
        key = key or self.list.cur
        if key and key in self.model.alerts.alerts:
            self.win.inspect("alert", key)

    def _open(self):
        self._open_key(self.list.cur)

    def _acknowledge(self):
        self._ack_keys(self._selected_keys())

    def _review(self):
        for c in self.list.rows():
            d = c[1]
            if d["kind"] == "row" and not d["ack"] and d["sev"] in ("DANGER", "WARNING"):
                self.list._select(d)
                self.win.inspect("alert", d["key"])
                return

    def _related(self):
        sel = self._selected()
        if not sel:
            return
        a = sel[0]; refs = a.refs or {}
        if refs.get("device") in self.model.registry.by_key:
            self.win.show_device(refs["device"])
        elif refs.get("website"):
            self.win.goto("websites", refs["website"])
        elif a.device_key in self.model.registry.by_key:
            self.win.show_device(a.device_key)

    def reset(self):
        self._sig = None; self._open_groups = set(); self._auto = set()
        self.list.set_entries([])

    def on_style(self):
        self._sig = None
        self.list.skins = {}; self.card.set_margins(); self.card.update()
        eng = load_style_engine()
        if eng is not None and not (eng.STATE.get("style") or ""):
            self.card.classic()
        self.rebuild()
        self.list.relayout()

    def controls(self):
        return [("alerts.ack", self.ack), ("alerts.severity", self.sev), ("alerts.search", self.q),
                ("alerts.review", self.review), ("alerts.acknowledge", self.ackb),
                ("alerts.details", self.details), ("alerts.more", self.more), ("alerts.list", self.list)]

    def first_focus(self):
        return self.list
