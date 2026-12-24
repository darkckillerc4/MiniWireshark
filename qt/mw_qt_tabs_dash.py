"""MiniWireshark V6 Modern on Qt: the Dashboard (themes thread; see CONTRACT.md).
The page is drawn by the style engine (mw_qt_style): one composition per style, from the live model."""
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T, load_style_engine


class DashCanvas(QtWidgets.QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.data = None
        self.setFocusPolicy(Qt.NoFocus)          # the page is a picture: the real buttons under it take the Tab key
        self.setAccessibleName(T("Dashboard: your network at a glance"))
        self.setMinimumSize(320, 200)

    def paintEvent(self, _ev):
        eng = load_style_engine()
        p = QtGui.QPainter(self)
        if eng is None or self.data is None:
            p.end(); return
        try:
            eng.paint_dashboard(p, self.width(), self.height(), self.data)
        except Exception:                            # noqa: BLE001
            import mw_qt_app
            mw_qt_app.mw.LOG.exception("Qt Dashboard paint")
        p.end()


class _Fade(QtWidgets.QWidget):
    """A soft fade over the bottom of the scrolled page while more lies below,
    so a card running under the action buttons reads as 'continues', not as a
    row cut in half."""
    H = 36

    def __init__(self, scroll):
        super().__init__(scroll.viewport())
        self.scroll = scroll
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        scroll.verticalScrollBar().valueChanged.connect(self.place)
        scroll.verticalScrollBar().rangeChanged.connect(self.place)
        scroll.viewport().installEventFilter(self)

    def eventFilter(self, _o, ev):
        if ev.type() == QtCore.QEvent.Resize:
            self.place()
        return False

    def place(self, *_a):
        vp = self.scroll.viewport(); sb = self.scroll.verticalScrollBar()
        more = sb.maximum() - sb.value() > 4 and not (sb.value() == 0 and getattr(self.scroll.parent(), "clean", False))
        self.setGeometry(0, vp.height() - self.H, vp.width(), self.H)
        self.setVisible(more); self.raise_()

    def paintEvent(self, _ev):
        base = self.palette().color(QtGui.QPalette.Window)
        eng = load_style_engine()
        try:
            base = QtGui.QColor(eng.tokens()["bg"])
        except Exception:                            # noqa: BLE001
            pass
        g = QtGui.QLinearGradient(0, 0, 0, self.height())
        c0 = QtGui.QColor(base); c0.setAlpha(0); c1 = QtGui.QColor(base); c1.setAlpha(235)
        g.setColorAt(0, c0); g.setColorAt(1, c1)
        p = QtGui.QPainter(self); p.fillRect(self.rect(), g); p.end()


@register_tab
class DashboardView(QtTab):
    name = "dash"
    page_head = False  # the page's own status sentence is the headline

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.canvas = DashCanvas(self)
        self.page = QtWidgets.QWidget(); self.page.setFocusPolicy(Qt.NoFocus)
        pl = QtWidgets.QVBoxLayout(self.page); pl.setContentsMargins(0, 0, 0, 0); pl.setSpacing(0)
        pl.addWidget(self.canvas)
        strip = QtWidgets.QWidget(); sl = QtWidgets.QHBoxLayout(strip)
        m = getattr(qa, "PAGE_MARGIN", 24)
        sl.setContentsMargins(m, 6, m, 10); sl.setSpacing(8)
        self.b1 = QtWidgets.QPushButton(); self.b2 = QtWidgets.QPushButton()
        sl.addStretch(0); sl.addWidget(self.b1); sl.addWidget(self.b2); sl.addStretch(1)
        self._fn = (lambda: None, lambda: None)
        self.b1.clicked.connect(lambda: self._fn[0]()); self.b2.clicked.connect(lambda: self._fn[1]())
        self.strip = strip
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.page)
        self.scroll.viewport().installEventFilter(self)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.fade = _Fade(self.scroll)
        lay.addWidget(self.scroll, 1)
        lay.addWidget(strip)                     # real buttons under the picture, always in view
        lay.addStretch(0)                        # takes the rest on the first-start page, where the buttons sit under the words
        self._mode = None
        self._buttons()

    def _buttons(self):
        idle = self.ctl.data_mode not in ("live", "demo") and not self.model.registry.by_key
        st = self.win.overall_status()            # the one verdict: the action follows it
        issue = (not idle) and st.level in ("warn", "danger") and st.target in ("alerts", "health")
        key = (idle, issue, st.target if issue else "")
        if key == self._mode:
            return
        self._mode = key
        if idle:
            self.b1.setText(T("Start watching")); self._fn = (self.win.start_capture, self.win.toggle_demo)
            self.b2.setText(T("Try Demo Mode"))
        elif issue:
            self.b1.setText(T("See the advice") if st.target == "health" else T("See what needs attention"))
            self._fn = (lambda tg=st.target: self.win.goto(tg), lambda: self.win.goto("devices"))
            self.b2.setText(T("See every device"))
        else:
            self.b1.setText(T("See every device")); self._fn = (lambda: self.win.goto("devices"), lambda: self.win.goto("alerts"))
            self.b2.setText(T("See alerts"))
        self.b1.setObjectName("primary")
        self.b1.setProperty("advice", issue)     # Swiss: red is Start's and the alerts'; advice is a black block
        for b in (self.b1, self.b2):
            b.style().unpolish(b); b.style().polish(b)

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Resize:
            self._fit()
        return False

    def _fit(self):
        eng = load_style_engine()
        if eng is None:
            return
        w = self.scroll.viewport().width(); vh = self.scroll.viewport().height()
        if self._fit_first_start(eng, w):
            return
        avail = self.height() - self.strip.sizeHint().height() - self.layout().spacing()
        short = 0 < avail < 360 and self.canvas.data is not None and self.win.style_name()
        if short:      # lay the page out for the room there is, then end the screen between two lines
            frame = 2 * self.scroll.frameWidth()      # not height minus viewport: that reads stale in the middle of a resize
            vh = avail - frame
        need = max(200, eng.page_height(w, vh, self.canvas.data))
        # the page fills the viewport exactly when it fits (no scroll, no fade over the last row); taller content gets air under
        # its last card, and the first screen ends on a whole card (the style engine pushes the card the fold would cut below it)
        h = need if need <= vh else need + 20
        self.clean = need <= vh or (eng.fold_shift(self.canvas.data, w, vh)[2] if self.canvas.data else False)
        top = 16777215
        if short and need > vh:
            top = eng.whole_line_fold(self.canvas.data, w, vh) + frame
            eng.STATE["vh"] = vh
            self.clean = True
        if self.scroll.maximumHeight() != top:
            self.scroll.setMaximumHeight(top)
        self.fade.place()
        # the buttons start where the cards start: one left edge (the engine's own margin for each look)
        st = self.win.style_name()
        m = 24 if not st else 16 if st == "Root" else eng._gm(w)
        if st == "Swiss":                         # the grid's first column (the page margin is 64 there)
            m = 64 if w >= 1100 else 24
        if self.strip.layout().contentsMargins().left() != m:
            self.strip.layout().setContentsMargins(m, 6, m, 10)
        if self.canvas.height() != h:
            self.canvas.setFixedHeight(h)

    def _fit_first_start(self, eng, w):
        """Nothing seen yet (Modern): the picture ends with its words and the
        buttons are centred right under them, not in the far corner."""
        d = self.canvas.data
        empty = bool(d) and bool(self.win.style_name()) and eng.nothing_seen(d)
        sl = self.strip.layout()
        sl.setStretch(0, 1 if empty else 0)
        if not empty:
            self.scroll.setMaximumHeight(16777215)
            return False
        avail = max(200, self.height() - self.strip.sizeHint().height())
        eng.STATE["vh"] = avail
        h = min(avail, eng.nothing_seen_height(w, avail))
        self.clean = True
        self.fade.hide()
        self.scroll.setMaximumHeight(h)
        if self.canvas.height() != h:
            self.canvas.setFixedHeight(h)
        return True

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def refresh(self):
        eng = load_style_engine()
        if eng is None:
            return
        st = self.win.overall_status()
        self.canvas.data = eng.data_from_model(self.model, self.win.device_label, status=st, folio=self.win.view_folio("dash"),
                                              live=self.win.is_live(), age=self.win.last_reading_age(), stale=self.win.stale_text())
        self._fit()
        self._buttons()
        top = ", ".join("%s %s" % (d["name"], eng.fmt_size(d["up"] + d["down"])) for d in self.canvas.data.get("devices", [])[:3])
        self.canvas.setAccessibleDescription(st.headline + ". " + st.detail + (" " + top if top else ""))
        self.canvas.update()

    def reset(self):
        self.canvas.data = None
        self.canvas.update()

    def on_style(self):
        look = self.win.style_name()
        eng = load_style_engine()
        face = "QPushButton { font-family: %s; }" % eng.rich_css(look, "mono") if eng and look in ("Root", "Phosphor") else ""
        for b in (self.b1, self.b2):
            b.setStyleSheet(face)             # "See every device" was the one sans word on a terminal page (imp-C-02)
        self._fit()
        self.canvas.update()

    def controls(self):
        return [("dash.primary", self.b1), ("dash.secondary", self.b2)]

    def first_focus(self):
        return self.b1
