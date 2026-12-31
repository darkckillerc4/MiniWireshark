"""MiniWireshark V6 Modern on Qt: Websites, Connections and Internet hosts (themes thread; see CONTRACT.md).

Each is a RowsView (mw_qt_tabs_devices): filters and words are the core's own
tab methods (_match, values), run with this view's controls in place of Tk
variables; the style engine paints the rows in the style's list form, with
the view's own column words. Details open in the Inspector.
"""
import sys
import time
import types

from PySide6 import QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import register_tab, T

base = sys.modules["mw_qt_tabs_devices"]  # loaded first (the shell loads views in name order)


def var(get):
    return types.SimpleNamespace(get=get)


class NetView(base.RowsView):
    def count_label(self, rows):
        """'3 websites' in the user's language: the headline's own whole phrase (a bare plural noun has no translation)."""
        return self.headline(rows)[0]

    def dev_combo(self, fl, label="Device:"):
        self.dev = self.combo(fl, label, ["All devices"], "Show one device")
        self._choices = ["All devices"]

    def _dev_key(self, sh):
        """The core's device choices ("Name  [ip]"), refilled when devices come or go."""
        mw = qa.mw
        ch = mw.BaseTab.device_choices(sh)
        if ch != self._choices:
            cur = self.dev.currentData() or "All devices"
            self.dev.blockSignals(True)
            self.dev.clear()
            for c in ch:
                self.dev.addItem(T(c) if c == "All devices" else c, c)
            self.dev.setCurrentIndex(max(0, self.dev.findData(cur)))
            self.dev.blockSignals(False)
            self._choices = ch
        return mw.BaseTab.device_key_from_choice(sh, self.dev.currentData())

    def val(self, c):
        return c.currentData() or c.itemData(0)

    def controls_of(self, prefix, pairs):
        return [(f"{prefix}.{n}", w) for n, w in pairs] + [(f"{prefix}.list", self.list)]


@register_tab
class WebsitesView(NetView):
    name, kind, list_name = "websites", "website", "Websites your devices looked up or connected to"
    SORTS = ("Most contacted", "Most traffic", "Recently seen", "First seen", "Name A to Z")
    noun = ("website", "websites")
    empty_title = "No websites yet"
    VIA = {"Any source": "Any way", "DNS": "A name lookup", "TLS SNI": "A secure connection",
           "QUIC first packet": "A fast connection (QUIC)", "HTTP Host": "A plain web page"}

    def toolbar(self, fl):
        self.q = self.search(fl, "Search: site name", "Search websites")
        self.dev_combo(fl, "Who used it:")
        self.src = self.combo(fl, "Found by:", ["Any source", "DNS", "TLS SNI", "QUIC first packet", "HTTP Host"], "Found by",
                              shown=self.VIA, adv=True)
        self.ev = self.combo(fl, "Did it connect:", ["Any evidence", "Connected", "Looked up only", "Possibly"], "Did it connect",
                             shown={"Any evidence": "Any"}, adv=True)
        self.enc = self.combo(fl, "Security:", ["Any", "Encrypted", "Not encrypted"], "Security", adv=True)
        self.cat = self.combo(fl, "Category:", ["Any category", "Advertising", "Analytics", "Tracking", "Social", "CDN",
                                                "Content", "Uncategorised"], "Category", adv=True)
        self.sort = self.combo(fl, "Sort:", list(self.SORTS), "Sort websites", adv=True)
        self.more = self.classic_menu(fl, ["Local services"])
        fl.keep_together(self.sort, self.more)               # M-094: never a lone button on a line
        self.q.setMinimumWidth(170)
        for c in (self.dev, self.src, self.ev, self.enc, self.cat, self.sort):     # M-094: one row, not two
            self._snug(c)
            c.currentIndexChanged.connect(lambda _i, c=c: self._snug(c))

    @staticmethod
    def _snug(c):
        """As wide as the choice it shows (the popup still shows every name whole)."""
        c.setMinimumContentsLength(min(len(c.currentText()) + 2, 40))
        c.view().setMinimumWidth(c.view().sizeHintForColumn(0) + 24)

    def _shim(self):
        sh = types.SimpleNamespace(app=self.win, model=self.model, q_var=var(self.q.text),
                                   src_var=var(lambda: self.val(self.src)), ev_var=var(lambda: self.val(self.ev)),
                                   enc_var=var(lambda: self.val(self.enc)), cat_var=var(lambda: self.val(self.cat)),
                                   sort_var=var(lambda: self.val(self.sort)))
        sh._assoc = lambda w, k=None: qa.mw.WebsitesTab._assoc(sh, w, k)
        return sh

    def rows(self):
        mw = qa.mw; tab = mw.WebsitesTab; sh = self._shim()
        dk = self._dev_key(sh)
        recs = [w for w in list(self.model.websites.values()) if tab._match(sh, w, dk)]
        groups = {}
        if self.win.config.get("websites.group_subdomains", True):
            for w in recs:
                groups.setdefault(w.registrable or w.domain, []).append(w)
        else:
            groups = {w.domain: [w] for w in recs}
        s = self.val(self.sort)
        out = []
        for reg, ms in groups.items():
            top = max(ms, key=lambda w: w.requests)
            devs = set().union(*(w.devices for w in ms))
            best = ""
            for w in ms:
                best = mw.better_assoc(tab._assoc(sh, w, dk), best)
            cats = sorted({w.category for w in ms if w.category})
            who = ", ".join(mw.translate_cell(self.win.short_device_name(k)) for k in sorted(devs)[:3]) or "—"
            if len(devs) > 3:
                who += f" +{len(devs) - 3}"
            sys.modules["mw_qt_tabs_lists_paint"].WHO.add(who)
            req, b = sum(w.requests for w in ms), sum(w.bytes for w in ms)
            clear = any(w.cleartext for w in ms)
            beg = self.win.beginner_mode
            name = reg + ("  · " + T("%d addresses" if beg else "%d names") % len(ms) if len(ms) > 1 else "")
            how = mw.assoc_label(best)
            if beg and mw.ASSOC_SHORT.get(best) == "Connected":       # M-254: say what happened, not the evidence grade
                how = "%s %s" % (how.split(" ")[0], T("Connection opened"))
            out.append(dict(key=top.domain, name=name, cls=" · ".join(T(x) for x in [how] + cats if x),
                            ip=who, status=T("Not encrypted") if clear else "", active=not clear, up=0, down=b,
                            req=req, first=min(w.first_seen for w in ms), last=max(w.last_seen for w in ms),
                            v=b if s == "Most traffic" else req,
                            big=mw._human_bytes(b) if s == "Most traffic" else self.times(req),
                            pair=(mw._human_bytes(b) if b else "—", self.times(req)), ranked=s in self.SORTS[:2]))
        out.sort(key={"Most traffic": lambda d: -d["down"], "Recently seen": lambda d: -d["last"],
                      "First seen": lambda d: d["first"], "Name A to Z": lambda d: d["name"].lower()}.get(s, lambda d: -d["req"]))
        prev = ""
        for d in out:                       # a letter divider where an A-to-Z list changes letter (Atlas gazetteer)
            c = d["name"][:1].upper()
            d["_letter"] = c if s == "Name A to Z" and c != prev else ""
            prev = c
        return out[:3000]

    def times(self, n):
        if self.win.beginner_mode:
            return T("1 time") if n == 1 else T("%d times") % n     # short: it sits in a column or after "contacted"
        return T("1 visit") if n == 1 else T("%d visits") % n

    def list_title(self):
        return "Websites"

    def words(self):
        # a Beginner reads contacts, not "Visits": they are not pages somebody opened (usr-beg-R6-02)
        return {"times": "Times contacted"} if self.win.beginner_mode else {}

    def totals_text(self, rows):
        if self.win.style_name() in ("", "Phosphor", "Blueprint", "Scope"):   # said once already (uns-C-R3-01, uns-B-R3-04, uns-B-R5-10); Root has no foot here
            return ""
        return T("These sites were contacted %d times in all." if self.win.beginner_mode else "Together these sites had %d visits.") % sum(d.get("req", 0) for d in rows)

    def filtering(self):
        return bool(self.q.text().strip()) or any(c.currentIndex() for c in (self.dev, self.src, self.ev, self.enc, self.cat))

    def headline(self, rows):
        n = len(rows); bad = sum(not d["active"] for d in rows)
        title = T("1 website") if n == 1 else T("%d websites") % n
        if bad:
            return title, (T("1 is not encrypted") if bad == 1 else T("%d are not encrypted") % bad), True
        return title, T("Secure sites show only their name, never the page."), False

    def empty_text(self):
        if self.q.text().strip():
            return T("No websites match the search.")
        if any(c.currentIndex() for c in (self.dev, self.src, self.ev, self.enc, self.cat)):
            return T("No websites match these filters.")
        return T("Names appear when a device looks one up or connects.")

    def menu(self, m, k):
        cb = QtWidgets.QApplication.clipboard()
        m.addAction(T("Filter packets to this site"), lambda: self.win.goto("packets", f"site:{k}"))
        m.addAction(T("Copy domain"), lambda: cb.setText(k))

    def controls(self):
        return self.controls_of("websites", [("search", self.q), ("device", self.dev), ("source", self.src),
                                             ("evidence", self.ev), ("security", self.enc), ("category", self.cat),
                                             ("sort", self.sort), ("more", self.more)])


@register_tab
class ConnectionsView(NetView):
    name, kind, list_name = "connections", "flow", "Connections: one conversation each"
    advanced = True
    SORTS = ("Newest first", "Most traffic", "Longest")
    noun = ("connection", "connections")
    empty_title = "No connections yet"

    def toolbar(self, fl):
        self.q = self.search(fl, "Search: address, site, device…", "Search connections")
        self.dev_combo(fl)
        self.st = self.combo(fl, "Status:", ["All", "Open", "Finished", "Reset", "Not encrypted"], "Status")
        self.sort = self.combo(fl, "Sort:", list(self.SORTS), "Sort connections")
        fl.keep_together(self.st.parentWidget(), self.sort.parentWidget())     # usr-adv-16: never "Sort" alone on a line
        self.dns = base.bars().Toggle(T("Show name lookups"), T("lookups"))  # round 7: router lookups were half the rows
        self.dns.setToolTip(T("Website-name lookups sent to your router. Normal, and hidden unless you ask."))
        self.dns.toggled.connect(self.rebuild)
        fl.addWidget(self.dns)
        self.more = self.classic_menu(fl, ["Group by…", "Technical columns", "Mail only"])
        fl.keep_together(self.dns, self.more)

    def rows(self):
        mw = qa.mw; tab = mw.ConnectionsTab
        sh = types.SimpleNamespace(app=self.win, model=self.model, status_var=var(lambda: self.val(self.st)))
        dk = self._dev_key(sh); q = self.q.text().strip().lower()
        flows = [f for f in self.model.flows.all_flows() if tab._match(sh, f, dk, q)]
        look = [f for f in flows if f.remote_port == 53 and not f.remote_public]
        style = self.win.style_name()          # the short form still says what turning it on does (uxp-B-R3-02)
        self.dns.short = T("lookups") if style in ("Root", "Phosphor") else T("Show lookups")
        self.dns.setText(T("Show name lookups") + f" ({len(look)})")
        box = self.sort.parentWidget()         # Swiss groups by device, so the sort works inside one (uxp-A-R3-03)
        if getattr(box, "field_label", None) is not None:
            said = T("Sort within device:") if style == "Swiss" else T("Sort:")
            box.field_label.setText(said.lower() if style == "Atlas" else said)        # one case in one row (fed-A-R4-04)
        if not self.dns.isChecked():
            flows = [f for f in flows if not (f.remote_port == 53 and not f.remote_public)]
        s = self.sort.currentIndex()
        live, read = self.win.is_live(), getattr(self.win.ctl, "last_reading", 0.0) or 0.0

        def open_for(f):          # an open connection runs to now (to the last reading once stopped), not to its last packet
            end = f.last_seen if f.closed else max(f.last_seen, time.time() if live else read)
            return max(0.0, end - f.first_seen)
        flows.sort(key=[lambda f: -f.first_seen, lambda f: -(f.bytes_in + f.bytes_out), lambda f: -open_for(f)][s])
        out = []
        for f in flows[:3000]:
            v = tab.values(sh, f)
            news = T("Reset") if f.rst else ""  # news only: a lookup to the router is plain text and normal
            said, guess, _x = str(v[2]).partition(" (likely)")          # the guess word translated on its own
            cls = T(said) + (" " + T("(likely)") if guess else "") + (" · " + T("not encrypted") if f.encrypted == "no" and f.remote_public else "")
            name = mw.translate_cell(str(v[1])).replace("  (likely)", "  " + T("(likely)"))
            out.append(dict(key=f.fid, name=name, cls=cls, ip=mw.translate_cell(str(v[0])), status=news or str(v[6]),
                            active=not news, up=f.bytes_out, down=f.bytes_in, open=not f.closed,
                            dur=mw.human_duration(max(open_for(f), .5)),        # under a second reads "<1 s", never "0 s"
                            secs=open_for(f),
                            ranked=s in (1, 2)))
        return out

    def tip(self, d):
        return "%s\n%s\n%s · %s" % (d["name"], d["ip"], d["status"], d["dur"])

    def list_title(self):
        return "Connections"

    def filtering(self):
        return bool(self.q.text().strip()) or bool(self.st.currentIndex() or self.dev.currentIndex())

    def headline(self, rows):
        n = len(rows); bad = sum(not d["active"] for d in rows); live = sum(map(sys.modules["mw_qt_tabs_lists_paint"].is_open, rows))
        title = T("1 connection") if n == 1 else T("%d connections") % n
        if not self.win.is_live() and n:         # stopped: these are the last reading, not a live count
            title = T("1 connection at the last reading") if n == 1 else T("%d connections at the last reading") % n
        size = qa.mw._human_bytes
        now = T("%d open right now") % live if self.win.is_live() else self.win.stale_text()    # empty before the first capture
        detail = " · ".join(x for x in (now, T("Download %s, upload %s") % (
            size(sum(d["down"] for d in rows)), size(sum(d["up"] for d in rows)))) if x)
        if bad:
            detail += ", " + (T("1 was reset") if bad == 1 else T("%d were reset") % bad)
        return title, detail, bool(bad)

    def empty_text(self):
        if self.q.text().strip():
            return T("No connections match the search.")
        if self.st.currentIndex() or self.dev.currentIndex():
            return T("No connections match these filters.")
        if self.win.beginner_mode and self.win.config.get("connections.hide_short_beginner", True):
            return T("No connections in this view. Short ones are hidden in Beginner.")
        return T("They appear when your devices start talking.")

    def menu(self, m, k):
        f = self.model.flows.get(k)
        if f is None:
            return False
        cb = QtWidgets.QApplication.clipboard()
        m.addAction(T("Show its packets"), lambda: self.win.goto("packets", f"stream:{k}"))
        m.addAction(T("Copy remote address"), lambda: cb.setText(f"{f.remote_ip}:{f.remote_port}"))
        if f.domain:
            m.addAction(T("Website") + " — " + f.domain, lambda: self.win.goto("websites", f.domain))
        if f.remote_public:
            m.addAction(T("Internet host") + " — " + f.remote_ip, lambda: self.win.goto("remote", f.remote_ip))

    def controls(self):
        return self.controls_of("connections", [("search", self.q), ("device", self.dev), ("status", self.st),
                                                ("sort", self.sort), ("lookups", self.dns), ("more", self.more)])


@register_tab
class RemoteView(NetView):
    name, kind, list_name = "remote", "remote", "Internet hosts your devices talked to"
    advanced = True
    noun = ("Internet host", "Internet hosts")
    empty_title = "No Internet hosts yet"

    def toolbar(self, fl):
        self.geo = base.bars().Toggle(T("Online country lookup"), T("country lookup"))
        self.geo.setChecked(bool(self.win.config.get("privacy.geoip_enabled", False)))
        self.geo.setEnabled(False)  # it sends addresses out: changed only where its full warning is shown
        self.geo.setToolTip(T(base.CLASSIC))
        fl.addWidget(self.geo)
        self.geo_state = QtWidgets.QLabel(T("On") if self.geo.isChecked() else T("Off"))     # the switch's state in a word
        fl.addWidget(self.geo_state)
        self.q = self.search(fl, "Search: IP, name, country, provider…", "Search Internet hosts")

    def build(self):
        super().build()
        # what the switch sends, said on the page, beside the way to change it
        box = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(box); h.setContentsMargins(0, 2, 16, 6); h.setSpacing(12)      # the note has its own 16: one left edge (brutal-R6-01)
        self.geo_note = qa.note(T("When on, this sends the public addresses in this list to a lookup service. Change it in the classic window."))
        self.geo_note.setWordWrap(True)
        self.classic_btn = QtWidgets.QPushButton(T("Open the classic window")); self.classic_btn.setFlat(True)
        self.classic_btn.setStyleSheet("QPushButton{border:none;background:transparent;text-decoration:underline;padding:4px 2px;}")
        self.classic_btn.setToolTip(T("Closes this window and opens the classic one."))
        self.classic_btn.clicked.connect(self.win.open_classic)
        self._fit_note()
        h.addWidget(self.geo_note, 1); h.addWidget(self.classic_btn, 0, Qt.AlignTop); h.addStretch(0)     # the link follows its sentence
        self.layout().insertWidget(1, box)

    def _fit_note(self):
        n = self.geo_note; n.ensurePolished()
        w = n.fontMetrics().horizontalAdvance(n.text()) + 24
        n.setMaximumWidth(w); n.setMinimumWidth(min(w, max(420, self.width() - 280)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "geo_note"):
            self._fit_note()

    def on_style(self):
        super().on_style()
        if hasattr(self, "geo_note"):
            self._fit_note()

    def rows(self):
        mw = qa.mw; tab = mw.RemoteTab
        sh = types.SimpleNamespace(app=self.win, model=self.model, q_var=var(self.q.text))
        self._any_prov = False
        recs = sorted((r for r in list(self.model.remote_hosts.values()) if tab._match(sh, r)),
                      key=lambda r: -r.bytes_total)
        out = []
        for r in recs[:5000]:
            v = tab.values(sh, r)
            prov = " · ".join(x for x in (str(v[2]), str(v[1])) if x and x != "—")
            self._any_prov = self._any_prov or bool(prov)
            sys.modules["mw_qt_tabs_lists_paint"].WHO.add(str(v[6]))
            out.append(dict(key=r.ip, name=qa.mw.translate_cell(str(v[3])), cls=prov, ip=r.ip, status="",
                            active=True, up=r.bytes_out, down=r.bytes_in, who=str(v[6]), ranked=True))
        return out

    def tip(self, d):
        return "%s\n%s\n%s\n%s" % (d["name"], d["ip"], d["cls"], qa.labelled(T("Contacted by"), d["who"]))

    def list_title(self):
        return "Internet hosts"

    def words(self):
        # no empty Provider column while nothing is known (country lookup off)
        return {} if self._any_prov else {"kind": ""}

    def headline(self, rows):
        n = len(rows)
        return (T("1 Internet host") if n == 1 else T("%d Internet hosts") % n,
                T("Public addresses your devices talked to. Never devices on your network."), False)

    def empty_text(self):
        if self.q.text().strip():
            return T("No Internet hosts match the search.")
        return T("They appear when a device talks to a public address.")

    def menu(self, m, k):
        r = self.model.remote_hosts.get(k)
        if r is None:
            return False
        cb = QtWidgets.QApplication.clipboard()
        m.addAction(T("Show its packets"), lambda: self.win.goto("packets", k))
        m.addAction(T("Show its connections"), lambda: self.win.goto("connections", k))
        m.addAction(T("Copy IP"), lambda: cb.setText(k))
        if r.domain:
            m.addAction(T("Website") + " — " + r.domain, lambda: self.win.goto("websites", r.domain))

    def controls(self):
        return self.controls_of("remote", [("geoip", self.geo),
                                           ("search", self.q), ("classic", self.classic_btn)])
