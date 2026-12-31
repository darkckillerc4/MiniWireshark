"""MiniWireshark V6 Modern on Qt (PySide6): the controller and the shell.

A repo add-on (V6 plan: large features are downloaded, not packed into the
one file). miniwireshark.py stays the core: the model, capture, analysis,
the alerts and every rule. This file owns, for the Qt window:

  Controller  the packet pipeline without Tk: the same RawRing, the same
              AnalysisWorker (which only needs a small app interface), the
              same NetworkModel, demo generator and file reader; a 700 ms
              tick hands the model's new events to the views
  Window      header, state line, capture bar, navigation (each style's own
              form: MODERN_NAV), the view stack, the Inspector, the status
              bar, every key of the Tk window
  QtInspector the Tk Inspector's own claim builders (_show_device, ...),
              written into a QTextBrowser instead of a Tk Text

Views register with register_tab(); the style engine (mw_qt_style.py, the
themes thread's) is optional: without it the shell draws itself from the
palette tokens. See qt/CONTRACT.md.

Every Qt callback that reads the model holds the GUI gate (the analysis
worker takes it per slice), as every Tk callback does in the Tk window.
"""
from __future__ import annotations

import collections
import contextlib
import functools
import importlib.util
import os
import re
import sys
import time

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

mw = None                  # the core module (miniwireshark), set by run()
TAB_CLASSES = {}           # view name -> QtTab subclass
QT_DIR = os.path.dirname(os.path.abspath(__file__))


def register_tab(cls):
    """Decorator: a view of the Qt window (see QtTab)."""
    TAB_CLASSES[cls.name] = cls
    return cls


def T(s):
    """The interface text in the current language (the core's catalog)."""
    return mw.translate_text(s) if mw is not None else s


def labelled(label, value=None):
    """"Label: value" as the language writes it: French keeps a no-break space before the colon (lang-R2-11)."""
    s = label + ("\xa0:" if getattr(mw, "CURRENT_LOCALE", "en") == "fr" else ":")
    return s if value is None else "%s %s" % (s, value)


# ---------------------------------------------------------------------------
#  the GUI gate: Qt callbacks that read the model hold it
# ---------------------------------------------------------------------------
@contextlib.contextmanager
def gate():
    g = mw.GUI_GATE
    g.enter_tk()
    try:
        yield
    finally:
        g.leave_tk()


def gated(fn):
    @functools.wraps(fn)
    def wrapper(*a, **k):
        with gate():
            return fn(*a, **k)
    return wrapper


# ---------------------------------------------------------------------------
#  Controller: the pipeline and the session, no widgets
# ---------------------------------------------------------------------------
class Controller(QtCore.QObject):
    """What the Tk MiniWireshark class does for data, without Tk. The
    analysis worker talks to it through the attributes it already uses
    (model, ring, gen, count, all_rows, pending_rows, deep, sync_deep,
    on_rows_analysed, _analysis_errors)."""

    tick = QtCore.Signal()                 # the model was flushed
    events = QtCore.Signal(str, list)      # feed / timeline / alerts / banner
    rows = QtCore.Signal(list)             # analysed packets, in order
    model_replaced = QtCore.Signal()
    state_changed = QtCore.Signal()        # data mode, capture, kill switch

    MAX_ROWS = 5000
    TICK_MS = 700
    UPKEEP_MS = 5000
    DRAIN_ROWS = 400

    def __init__(self, config, identity=None, parent=None):
        super().__init__(parent)
        self.config = config
        gw, ips, macs = (identity or ("", set(), set()))[:3]
        self.real_identity = (gw, set(ips), set(macs))
        self.gate = mw.GUI_GATE
        self.ring = mw.RawRing()
        self.gen = 0
        self.count = 0
        self._analysis_errors = 0
        self.deep = mw.DeepEngine()
        self.max_rows = self.MAX_ROWS
        self.all_rows = collections.deque(maxlen=self.max_rows)
        self.pending_rows = collections.deque()
        self.worker = None
        self.demo = None
        self.reader = None
        self.data_mode = "idle"            # idle / live / demo / offline
        self.data_label = ""
        self.last_reading = 0.0            # when figures were last live
        self.full_power_override = False
        self.model = self._new_model(identity=self.real_identity)
        self.procmap = mw.ProcessMap()          # filled while watching live
        self.wifi = mw.types.SimpleNamespace(last=None, hidden=False)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.row_timer = QtCore.QTimer(self)
        self.row_timer.timeout.connect(self._drain_rows)
        self.upkeep = QtCore.QTimer(self)      # the core's lifecycle: connections close, devices go quiet
        self.upkeep.timeout.connect(self._upkeep)

    # ---- the worker's interface --------------------------------------
    def effective_perf_mode(self):
        return self.config.get("performance.mode", "Automatic"), ""

    def sync_deep(self):
        cfg = self.config
        self.deep.configure(
            self.effective_perf_mode()[0],
            cores=mw._int(cfg.get("performance.full_power_cores", 2), 2),
            ram_mb=mw._int(cfg.get("performance.ram_cap_mb", 1536), 1536),
            policy=cfg.get("performance.shedding", "Smart"),
            my_ips=self.model.my_ips,
            prefer_process=cfg.get("performance.deep_runner",
                                   "Automatic") != "Thread")
        if self.deep.active():
            self.deep._ensure_backend()

    def on_rows_analysed(self, rows):
        if len(self.pending_rows) > self.max_rows * 2:
            for _ in range(len(self.pending_rows) - self.max_rows):
                self.pending_rows.popleft()

    # ---- the session ---------------------------------------------------
    def _new_model(self, offline=False, identity=None):
        gw, ips, macs = identity or self.real_identity
        m = mw.NetworkModel(self.config, gw, ips, macs)
        m.use_packet_clock = offline
        m.obs_sink = False
        return m

    def start(self):
        self.timer.start(self.TICK_MS)
        self.row_timer.start(80)
        self.upkeep.start(self.UPKEEP_MS)

    def _upkeep(self):
        """The model's periodic work, one named step per callback (as the Tk window's). A stopped reading is left as it was."""
        if self.data_mode not in ("live", "demo", "offline"):
            return
        model = self.model
        steps = model.tick_steps()

        def step():
            if model is not self.model:
                return
            with gate():
                done = next(steps, None) is None
            if not done:
                QtCore.QTimer.singleShot(1, self, step)
        step()

    def ensure_worker(self):
        if self.worker is None or not self.worker.is_alive():
            self.worker = mw.AnalysisWorker(self, self.gate)
            self.worker.start()

    def replace_model(self, model):
        with gate():
            self.gen += 1
            self.ring.clear()
            self.ring.reset_counters()
            self.deep.reset()
            self.pending_rows.clear()
            self.all_rows.clear()
            self.model = model
            self.count = 0
            if self.worker is not None:
                self.worker.reset()
        self.model_replaced.emit()

    def lossless_sink(self):
        ring, gen = self.ring, self.gen

        def sink(raw, ts, lt, cancelled=lambda: False):
            return ring.put_wait(raw, ts, lt, gen, cancelled)
        return sink

    def start_demo(self):
        self.stop_all()
        self.ensure_worker()
        ident = ("192.168.50.1", {"192.168.50.10"}, {"02:00:5e:10:00:10"})
        m = self._new_model(identity=ident)
        m.set_identity(local_nets=[mw.ipaddress.ip_network(
            "192.168.50.0/24")])
        m.demo = True
        m.capture_started = time.time() - 60
        m.registry.labels = None
        self.replace_model(m)
        self.data_mode, self.data_label = "demo", "simulated"
        self.demo = mw.DemoGenerator(self.lossless_sink())
        self.demo.start()
        self.last_reading = time.time()
        mw.LOG.info("demo mode started (Qt)")
        self.state_changed.emit()

    def stop_demo(self):
        """The demo's figures are invented: they go with it, so nothing made
        up stays under "Last reading" (the Tk _leave_nonlive)."""
        if self.demo is not None:
            self.demo.stop()
            self.demo = None
        self.data_mode, self.data_label = "idle", ""
        self.last_reading = 0.0
        self.replace_model(self._new_model(identity=self.real_identity))
        self.state_changed.emit()

    def stop_live(self):
        """A real reading stops: its figures stay, as the last reading."""
        self.last_reading = time.time()
        self.data_mode = "idle"
        self.state_changed.emit()

    def stop_all(self):
        if self.data_mode in ("live", "demo"):
            self.last_reading = time.time()
        if self.demo is not None:
            self.demo.stop()
            self.demo = None
        self.data_mode = "idle"

    def shutdown(self):
        self.timer.stop()
        self.upkeep.stop()
        self.row_timer.stop()
        self.stop_all()
        if self.worker is not None:
            self.worker.stop_flag = True

    # ---- the 700 ms tick: the model's news to the views -------------------
    def _tick(self):
        if self.data_mode in ("live", "demo"):
            self.last_reading = time.time()     # win.is_live / age read it
        with gate():
            m = self.model
            out = []
            for kind, attr in (("feed", "ev_feed"),
                               ("timeline", "ev_timeline"),
                               ("alerts", "ev_alerts"),
                               ("banner", "ev_banner")):
                ev = getattr(m, attr, None)
                if ev:
                    setattr(m, attr, [])
                    out.append((kind, ev))
        for kind, ev in out:
            self.events.emit(kind, ev)
        self.tick.emit()

    def _drain_rows(self):
        pr = self.pending_rows
        batch = []
        while pr and len(batch) < self.DRAIN_ROWS:
            batch.append(pr.popleft())
        if batch:
            self.rows.emit(batch)

    # ---- what the window says about the session --------------------------
    def capturing(self):
        return self.data_mode == "live"


_ICON_CACHE = {}


SHELL_ICONS = {         # drawn here: the pack has no such icon
    "settings": "<path d='M4 6h9M19 6h1M4 12h3M13 12h7M4 18h11M21 18h-1'/>"
                "<circle cx='16' cy='6' r='2.5'/><circle cx='10' cy='12' "
                "r='2.5'/><circle cx='18' cy='18' r='2.5'/>",
    "close": "<path d='M6 6l12 12M18 6L6 18'/>",
}


def pack_icon(name, color, size=16):
    """A line icon from the Modern pack's set (24 x 24 strokes), drawn in
    the style's colour; None when the pack has no such icon."""
    body = (mw.MODERN_ICONS or {}).get(name) or SHELL_ICONS.get(name)
    if not body:
        return None
    key = (name, color, size)
    icon = _ICON_CACHE.get(key)
    if icon is None:
        from PySide6 import QtSvg
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' "
               f"fill='none' stroke='{color}' stroke-width='2' "
               "stroke-linecap='round' stroke-linejoin='round'>"
               f"{body}</svg>").encode()
        r = QtSvg.QSvgRenderer(QtCore.QByteArray(svg))
        pm = QtGui.QPixmap(size * 2, size * 2)
        pm.fill(Qt.transparent)
        p = QtGui.QPainter(pm)
        r.render(p)
        p.end()
        pm.setDevicePixelRatio(2.0)
        icon = _ICON_CACHE[key] = QtGui.QIcon(pm)
    return icon


def fin_mark(colour, size):
    """The product's mark: a fin cutting a wave line (drawn, so it is
    the same on every OS and sharp at any scale)."""
    dpr = 2
    pm = QtGui.QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    s = size / 24.0
    fin = QtGui.QPainterPath(QtCore.QPointF(5 * s, 16 * s))
    fin.cubicTo(9 * s, 13 * s, 12 * s, 7 * s, 13 * s, 2.5 * s)
    fin.cubicTo(15.5 * s, 7 * s, 17 * s, 12 * s, 19 * s, 16 * s)
    fin.closeSubpath()
    p.fillPath(fin, QtGui.QColor(colour))
    pen = QtGui.QPen(QtGui.QColor(colour), 1.8 * s)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    wave = QtGui.QPainterPath(QtCore.QPointF(1.5 * s, 19.5 * s))
    for i in range(3):
        x = 1.5 + i * 7
        wave.cubicTo((x + 1.75) * s, 17.5 * s, (x + 5.25) * s, 21.5 * s,
                     (x + 7) * s, 19.5 * s)
    p.drawPath(wave)
    p.end()
    return pm


def split_emoji(text):
    """("📊", "Dashboard") for "📊  Dashboard"; ("", text) when the label
    does not start with a symbol."""
    parts = text.split(" ", 1)
    if len(parts) == 2 and parts[0] and not any(c.isalnum()
                                                for c in parts[0]):
        return parts[0], parts[1].strip()
    return "", text


def emoji_icon_name(emoji):
    em = emoji.replace("\ufe0f", "")
    return (mw.MODERN_EMOJI or {}).get(em) or (mw.MODERN_EMOJI or {}).get(
        emoji)


class FlowLayout(QtWidgets.QLayout):
    """Items left to right, wrapping to the next line when the width runs
    out (toolbars at 1024 px and in French or Spanish: nothing is cut)."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def addStretch(self, _n=0):
        pass                                  # a flow has no stretch

    def addSpacing(self, n):
        self.addItem(QtWidgets.QSpacerItem(n, 1))

    def addWidget(self, w, _stretch=0, *_a):
        super().addWidget(w)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QtCore.QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QtCore.QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return size + QtCore.QSize(m.left() + m.right(),
                                   m.top() + m.bottom())

    def line_width(self):
        """The width of every shown item on one line."""
        ws = [(it.widget().sizeHint() if it.widget() is not None else
               it.sizeHint()).width() for it in self._items
              if not (it.widget() is not None and it.widget().isHidden())]
        m = self.contentsMargins()
        return sum(ws) + max(0, len(ws) - 1) * self.spacing() + \
            m.left() + m.right()

    def _do(self, rect, test):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        rows, row, x = [], [], r.x()
        for it in self._items:
            if it.widget() is not None and it.widget().isHidden():
                continue
            w = it.sizeHint().width()
            if row and x + w > r.right() + 1:
                rows.append(row)
                row, x = [], r.x()
            row.append((it, x))
            x += w + self._sp
        if row:
            rows.append(row)
        y = r.y()
        for row in rows:
            line = max(it.sizeHint().height() for it, _x in row)
            if not test:
                for it, x in row:           # a row's items share its middle
                    h = it.sizeHint()
                    it.setGeometry(QtCore.QRect(
                        x, y + (line - h.height()) // 2, h.width(),
                        h.height()))
            y += line + self._sp
        return max(0, y - self._sp - rect.y()) + m.bottom()


class ElidedLabel(QtWidgets.QLabel):
    """A label that gives up width before anything else does and ends
    with … when it must (the header's subtitle)."""

    def __init__(self, text=""):
        super().__init__(text)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                           QtWidgets.QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        fm = self.fontMetrics()
        text = self.text()
        if fm.horizontalAdvance(text) > self.width():
            text = ""            # whole or not at all: a cut motto says less
        p.setPen(self.palette().color(QtGui.QPalette.WindowText))
        p.drawText(self.rect(), int(Qt.AlignVCenter | Qt.AlignLeft), text)
        p.end()


class HeadDetail(ElidedLabel):
    """The page head's verdict sentence. It is never dropped: it takes a
    second line when one is too short, and ends with … (the whole sentence in
    the tooltip) only past two."""

    LINES = 2

    def setText(self, text):
        super().setText(text)
        self._fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() in (QtCore.QEvent.FontChange,
                         QtCore.QEvent.StyleChange):
            self._fit()

    def lines(self):
        """The lines as painted: whole words, at most LINES."""
        fm, wide = self.fontMetrics(), max(1, self.width())
        out, words = [], [w for w in self.text().split(" ") if w]      # (a no-break space holds)
        while words and len(out) < self.LINES:
            n = 1
            while n < len(words) and \
                    fm.horizontalAdvance(" ".join(words[:n + 1])) < wide:   # (the advance is rounded: a line "at" the width elides)
                n += 1
            out.append(" ".join(words[:n]))
            words = words[n:]
        if out and words:
            out[-1] = fm.elidedText(out[-1] + " " + " ".join(words),
                                    Qt.ElideRight, wide)
        return [x if fm.horizontalAdvance(x) < wide or x.endswith("\u2026") else fm.elidedText(x, Qt.ElideRight, wide) for x in out]

    def _fit(self):
        if not self.width():
            return
        lines = self.lines()
        high = len(lines) * self.fontMetrics().lineSpacing() \
            if len(lines) > 1 else 0
        if self.minimumHeight() != high:
            self.setMinimumHeight(high)
        cut = any(x.endswith("\u2026") for x in lines)
        self.setToolTip(self.text() if cut else "")
        self.update()

    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        fm = self.fontMetrics()
        lines = self.lines()
        p.setPen(self.palette().color(QtGui.QPalette.WindowText))
        y = (self.height() - len(lines) * fm.lineSpacing()) // 2
        for line in lines:
            p.drawText(QtCore.QRect(0, y, self.width(), fm.lineSpacing()),
                       int(Qt.AlignVCenter | Qt.AlignLeft), line)
            y += fm.lineSpacing()
        p.end()


class WordElidedLabel(QtWidgets.QLabel):
    """The status bar's sentence: when it does not fit it ends at a whole word with an ellipsis (never mid-word),
    and the full sentence is the tooltip."""

    def __init__(self, text=""):
        super().__init__(text)
        self.setMinimumWidth(0)
        self.alt = ""        # the same sentence, shorter but whole (the count without its parts), tried before cutting words

    def setText(self, text):
        self.alt = ""
        super().setText(text)

    def elided(self):
        text = self.text(); fm = self.fontMetrics(); w = self.width()
        if fm.horizontalAdvance(text) <= w:
            return text
        if self.alt and fm.horizontalAdvance(self.alt) <= w:
            return self.alt
        words = text.split(" ")
        while len(words) > 1:
            words.pop()
            cand = " ".join(words).rstrip(" :,;+-") + "\u2026"
            if fm.horizontalAdvance(cand) <= w:
                return cand
        return fm.elidedText(text, Qt.ElideRight, w)

    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        shown = self.elided()
        self.setToolTip(self.text() if shown != self.text() else "")
        p.setPen(self.palette().color(QtGui.QPalette.WindowText))
        p.drawText(self.rect(), int(self.alignment() | Qt.AlignVCenter) if self.alignment() else int(Qt.AlignVCenter | Qt.AlignLeft), shown)
        p.end()


# ---------------------------------------------------------------------------
#  shell services for the views (interface 1B): one metric set, one status,
#  one empty state, the helpers every view uses
# ---------------------------------------------------------------------------
CONTROL_H = 32             # every input, button, segment and header button
PRIMARY_H = 36             # Start watching, and only it
PAGE_MARGIN = 24           # the content's outer margin; 16 below 1100 px
PAGE_MARGIN_NARROW = 16

# per style: the one corner radius for ALL controls, and the focus ring
# (width, offset, kind). The style engine's METRICS (when it has them)
# override these values; the shell stays self-sufficient.
SHELL_METRICS = {
    "": dict(radius=4, ring=dict(w=2, offset=1, kind="solid")),
    "Sleek": dict(radius=10, ring=dict(w=2, offset=2, kind="solid")),
    "Signal / Voltage": dict(radius=0, ring=dict(w=3, offset=2,
                                                 kind="solid")),
    "Atlas": dict(radius=0, ring=dict(w=2, offset=2, kind="solid")),
    "Scope": dict(radius=0, ring=dict(w=2, offset=1, kind="solid")),
    "Fiber": dict(radius=6, ring=dict(w=2, offset=2, kind="solid")),
    "Blueprint": dict(radius=0, ring=dict(w=1, offset=2, kind="dotted")),
    "Studio": dict(radius=4, ring=dict(w=3, offset=2, kind="solid")),
    "Swiss": dict(radius=0, ring=dict(w=3, offset=0, kind="square")),
    "Root": dict(radius=0, ring=dict(w=1, offset=1, kind="dotted")),
    "Phosphor": dict(radius=0, ring=dict(w=1, offset=1, kind="dotted")),
}


def metrics(look):
    """Radius and focus ring for a style: the style engine's METRICS when
    it provides them, else the shell's own table."""
    base = dict(SHELL_METRICS.get(look, SHELL_METRICS[""]))
    eng = load_style_engine()
    m = getattr(eng, "METRICS", None) if eng is not None else None
    if isinstance(m, dict) and isinstance(m.get(look), dict):
        for k in ("radius", "ring", "control_h", "page_margin",
                  "page_margin_narrow"):
            if k in m[look]:
                base[k] = m[look][k]
    base.setdefault("control_h", CONTROL_H)
    return base


def reduced_motion():
    """True when the person asked for no motion (Settings -> Appearance)
    or the style engine says so; every animation here checks it."""
    eng = load_style_engine()
    fn = getattr(eng, "reduced_motion", None) if eng is not None else None
    if callable(fn):
        with contextlib.suppress(Exception):
            return bool(fn())
    win = _WINDOW[0] if _WINDOW else None
    return bool(win is not None and win.config.get(
        "appearance.reduce_motion", False))


_WINDOW = []             # the one Window, for the module-level helpers

Status = collections.namedtuple(
    "Status", "level headline detail count items target n_alert n_health "
              "parts live",
    defaults=(0, 0, "", True))

LEVEL_WORD = {"ok": "Fine", "notice": "Good to know", "warn": "Worth a look",
              "danger": "Check this", "unknown": "Not checked"}


def field(label, widget):
    """A label and its control as ONE flow item, so a FlowLayout never
    leaves the label alone at the end of a line."""
    box = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    lbl = QtWidgets.QLabel(label)
    with contextlib.suppress(Exception):
        lbl.setBuddy(widget)
    lay.addWidget(lbl)
    lay.addWidget(widget)
    box.field_label = lbl
    return box


def fit_combo(combo, longest=None):
    """Size a combo to its longest (translated) item so no name is cut and
    none has dead room: AdjustToContents plus a contents-length floor."""
    items = [combo.itemText(i) for i in range(combo.count())]
    if longest:
        items.append(longest)
    n = max((len(s) for s in items), default=8)
    combo.setSizeAdjustPolicy(
        QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(min(n + 1, 40))
    return combo


def note(text, max_w=640):
    """Explanatory text: wrapped to about 75 characters, 12 px at least,
    muted (object name "muted")."""
    lbl = QtWidgets.QLabel(text)
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    lbl.setMaximumWidth(max_w)
    lbl.setSizePolicy(QtWidgets.QSizePolicy.Preferred,
                      QtWidgets.QSizePolicy.Minimum)
    return lbl


def count_text(shown, total, noun_one, noun_many):
    """"Showing 7 of 14" when a filter hides some, else "14 devices" /
    "1 device"; the nouns are whole translated words."""
    if shown != total:
        return T("Showing %d of %d") % (shown, total)
    return "%d %s" % (total, T(noun_one) if total == 1 else T(noun_many))


def NOT_YET_text():
    return T("Not in this window yet. Switch to Legacy to use it.")


def __getattr__(name):            # qa.NOT_YET: translated when asked for
    if name == "NOT_YET":
        return NOT_YET_text()
    raise AttributeError(name)


def page_margin(width):
    """The content margin for a window width (24, 16 below 1100 px)."""
    return PAGE_MARGIN if width >= 1100 else PAGE_MARGIN_NARROW


def later_button(layout, label):
    """The one stub for a control that still opens only in the classic
    window: visible, disabled (never hidden), the reason in the tooltip."""
    b = QtWidgets.QPushButton(label)
    b.setEnabled(False)
    b.setToolTip(NOT_YET_text())
    b.setAccessibleDescription(NOT_YET_text())
    layout.addWidget(b)
    return b


class StatusMark(QtWidgets.QWidget):
    """A severity mark that is never colour alone: filled triangle (danger),
    hollow triangle (warning), circle-i (info), tick (ok), dashed hollow
    circle (not checked). The style engine's paint_sev draws it when it
    has one."""

    def __init__(self, size=16, parent=None):
        super().__init__(parent)
        self.level = "unknown"
        self.size_ = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_level(self, level):
        if level != self.level:
            self.level = level
            self.update()

    def paintEvent(self, _ev):
        win = _WINDOW[0] if _WINDOW else None
        if win is None:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        s = self.size_
        r = QtCore.QRectF(1.5, 1.5, s - 3, s - 3)
        col = QtGui.QColor(win.level_colour(self.level))
        pen = QtGui.QPen(col, 1.6)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        lv = self.level
        if lv in ("warn", "danger"):
            tri = QtGui.QPolygonF([QtCore.QPointF(s / 2, 1.5),
                                   QtCore.QPointF(s - 1.5, s - 2),
                                   QtCore.QPointF(1.5, s - 2)])
            p.setBrush(col if lv == "danger" else Qt.NoBrush)
            p.drawPolygon(tri)
            p.setPen(QtGui.QPen(QtGui.QColor(win.tok("window_bg")
                                             if lv == "danger" else col),
                                1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QtCore.QPointF(s / 2, s * .42),
                       QtCore.QPointF(s / 2, s * .65))
            p.drawPoint(QtCore.QPointF(s / 2, s * .8))
        elif lv == "ok":
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
            p.setPen(QtGui.QPen(col, 1.8, Qt.SolidLine, Qt.RoundCap,
                                Qt.RoundJoin))
            p.drawPolyline(QtGui.QPolygonF([
                QtCore.QPointF(s * .3, s * .52), QtCore.QPointF(s * .45,
                                                               s * .67),
                QtCore.QPointF(s * .72, s * .36)]))
        elif lv == "notice":
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
            p.drawLine(QtCore.QPointF(s / 2, s * .46),
                       QtCore.QPointF(s / 2, s * .72))
            p.drawPoint(QtCore.QPointF(s / 2, s * .3))
        else:
            pen.setStyle(Qt.DashLine)
            pen.setWidthF(1.3)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
        p.end()


class EmptyState(QtWidgets.QWidget):
    """The one empty / idle / filtered state of every view: centred at about
    40% height, a 16 px headline, a 13 px body with ONE plain next step and
    the primary button for it. Painted per style by the style engine's
    paint_empty when it has one (the art; the words and the button are real
    widgets, so a screen reader and the Tab key reach them)."""

    KINDS = ("idle", "nodata", "filtered", "pending")

    def __init__(self, win, parent, kind, title, body, action=None):
        super().__init__(parent)
        self.win = win
        self.kind = kind
        self.setObjectName("emptyState")
        self.setAttribute(Qt.WA_StyledBackground, False)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(24, 24, 24, 24)
        lay.setSpacing(8)
        lay.addStretch(4)
        self.art = QtWidgets.QLabel()
        self.art.setObjectName("emptyArt")
        self.art.setAlignment(Qt.AlignCenter)
        self.art.setFixedHeight(0)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("emptyTitle")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setWordWrap(True)
        self.body = QtWidgets.QLabel()
        self.body.setObjectName("emptyBody")
        self.body.setAlignment(Qt.AlignCenter)
        self.body.setWordWrap(True)
        self.button = QtWidgets.QPushButton()
        self.button.setObjectName("primary")
        self.button.clicked.connect(self._act)
        lay.addWidget(self.art)
        lay.addWidget(self.title, 0, Qt.AlignHCenter)
        lay.addWidget(self.body, 0, Qt.AlignHCenter)
        lay.addSpacing(6)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        row.addWidget(self.button)
        self.demo2 = QtWidgets.QPushButton()      # beside Start watching, before anything is watched
        self.demo2.clicked.connect(win.toggle_demo)
        self.demo2.hide()
        row.addWidget(self.demo2)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(6)
        self._fn = self._last = None
        self.set(title, body, action)

    def _default_action(self):
        w = self.win
        if self.kind == "idle":
            return (T("Start watching"), w.start_capture)
        return None

    def set(self, title=None, body=None, action=None):
        if title is not None:
            self.title.setText(T(title))
        if body is not None:
            self.body.setText(T(body))
        self._last = action
        self._buttons(action)
        self.setAccessibleName(self.title.text())
        self.setAccessibleDescription(self.body.text())
        self._size_art()
        self.update()

    def _buttons(self, action):
        """Before anything is watched every empty view offers the same two: Start watching and the demo."""
        idle = self.win.data_mode == "idle" and self.kind != "filtered"
        if idle:
            action = (T("Start watching"), self.win.start_capture)
        elif action is None:
            action = self._default_action()
        if action:
            label, fn = action
            self.button.setText(T(label) if isinstance(label, str)
                                else label)
            self._fn = fn
        self.button.setVisible(bool(action))
        self.demo2.setText(T("Try Demo Mode"))
        self.demo2.setVisible(idle)

    def _act(self):
        if self._fn:
            self._fn()

    def first_focus(self):
        return self.button if self.button.isVisible() else None

    @staticmethod
    def _widow(label, width):
        """At this width the label's last line holds only a word or two."""
        lay = QtGui.QTextLayout(label.text(), label.font())
        lay.beginLayout()
        last, n = "", 0
        while True:
            line = lay.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            last, n = label.text()[line.textStart():line.textStart() + line.textLength()], n + 1
        lay.endLayout()
        return n > 1 and len(last.split()) <= 2

    def _size_art(self):
        """Room for the style's picture above the words; none when the
        view is too short for both."""
        # about 64 characters in the monospace looks: at 480 their sentences left one or two words on a second line
        wide = max(120, min(self.width() - 48, 600 if self.win.style_name() in ("Root", "Phosphor") else 480))
        for w in (self.title, self.body):      # a wrapped label centred by its own size hint is narrow, and its lines were cut
            w.setMinimumSize(0, 0); w.setMaximumSize(16777215, 16777215)      # heightForWidth never answers under the minimum: an old height stuck
            w.ensurePolished()
            width = wide
            while width > wide * 2 // 3 and self._widow(w, width):      # balanced: never a word or two on a line of their own
                width -= 16
            if self._widow(w, width):
                width = wide
            w.setFixedSize(width, max(0, w.heightForWidth(width)))
        eng = load_style_engine()
        high = getattr(eng, "empty_art_height", None) if eng else None
        if high is None:
            return
        h = high(self.win.style_name())
        room = self.layout().contentsMargins().top() * 2 + 24 + sum(
            w.height() + 8 for w in (self.title, self.body))
        if not self.button.isHidden():
            room += self.button.sizeHint().height() + 8
        h = h if self.height() >= room + h else 0
        if self.art.maximumHeight() != h:
            self.art.setFixedHeight(h)
            self.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._size_art()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._buttons(self._last)
        self._size_art()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QtCore.QEvent.StyleChange and hasattr(self, "button"):
            self._size_art()

    def paintEvent(self, _ev):
        eng = load_style_engine()
        fn = getattr(eng, "paint_empty", None) if eng is not None else None
        if fn is None:
            return
        win = self.win
        if not self.art.height():
            return
        p = QtGui.QPainter(self)
        try:
            tk = eng.tokens() if hasattr(eng, "tokens") else win.theme
            fn(p, QtCore.QRectF(self.art.geometry().x(), self.art.y(),
                                self.art.width(), self.art.height()),
               win.style_name(), tk, self.kind,
               self.title.text(), self.body.text(), words=False)
        except Exception:                            # noqa: BLE001
            mw.LOG.exception("Qt empty state")
        finally:
            p.end()


class CrtLayer(QtWidgets.QWidget):
    """Phosphor only: a still CRT layer over the window: faint scanlines
    (1 px every 3 px) and a corner vignette. Never flickers or rolls
    (photosensitivity); off under reduced motion or when
    appearance.crt_layer is false. Mouse events pass through."""

    def __init__(self, win):
        super().__init__(win.centralWidget())
        self.win = win
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self._cache = None
        self.hide()

    def wanted(self):
        w = self.win
        return w.style_name() == "Phosphor" and not reduced_motion() and \
            bool(w.config.get("appearance.crt_layer", True))

    def sync(self):
        on = self.wanted()
        self.setVisible(on)
        if on:
            self.setGeometry(self.parentWidget().rect())
            self.raise_()
            self._cache = None
            self.update()
        self._glow(on)

    def _glow(self, on):
        """The glow pass: a soft phosphor halo round the headings."""
        w = self.win
        for lab in (w.page_name, w.hdr_title):
            if on:
                ef = QtWidgets.QGraphicsDropShadowEffect(lab)
                ef.setBlurRadius(6)
                ef.setOffset(0, 0)
                c = QtGui.QColor(w.shell_k["accent"])
                c.setAlphaF(.55)
                ef.setColor(c)
                lab.setGraphicsEffect(ef)
            elif lab.graphicsEffect() is not None:
                lab.setGraphicsEffect(None)

    def _fringe(self, p):
        """0.4 px RGB offset on the headings: the text drawn twice, a red
        and a blue copy at alpha .15."""
        w = self.win
        for lab in (w.page_name, w.hdr_title):
            if not lab.isVisible():
                continue
            pos = lab.mapTo(self.parentWidget(), QtCore.QPoint(0, 0))
            p.setFont(lab.font())
            for dx, col in ((-0.4, QtGui.QColor(255, 40, 40, 38)),
                            (0.4, QtGui.QColor(60, 90, 255, 38))):
                p.setPen(col)
                p.drawText(QtCore.QRectF(pos.x() + dx, pos.y(),
                                         lab.width(), lab.height()),
                           int(Qt.AlignLeft | Qt.AlignVCenter), lab.text())

    def paintEvent(self, _ev):
        if not self.wanted():
            return
        w, h = self.width(), self.height()
        dpr = self.devicePixelRatioF()
        if self._cache is None or self._cache.size() != self.size() * dpr:
            pm = QtGui.QPixmap(self.size() * dpr)
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QtGui.QPainter(pm)
            line = QtGui.QColor(0, 0, 0, 22)
            for y in range(0, h, 3):
                q.fillRect(0, y, w, 1, line)
            g = QtGui.QRadialGradient(w / 2, h / 2, max(w, h) * .72)
            g.setColorAt(0.0, QtGui.QColor(0, 0, 0, 0))
            g.setColorAt(0.65, QtGui.QColor(0, 0, 0, 0))
            g.setColorAt(1.0, QtGui.QColor(0, 0, 0, 90))
            q.fillRect(0, 0, w, h, g)
            q.end()
            self._cache = pm
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, self._cache)
        p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        self._fringe(p)
        p.end()


class BusyLine(QtWidgets.QWidget):
    """The 2 px indeterminate accent line under the toolbar."""

    def __init__(self, win):
        super().__init__(win.central_widget())
        self.win = win
        self.setFixedHeight(2)
        self.phase = 0.0
        self.active = False
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._step)
        self.hide()

    def run(self, on):
        self.active = on
        if on:
            self.show()
            self.raise_()
            if reduced_motion():
                self.timer.stop()
            else:
                self.timer.start()
        else:
            self.timer.stop()
            self.hide()
        self.update()

    def _step(self):
        self.phase = (self.phase + 0.02) % 1.0
        self.update()

    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        col = QtGui.QColor(self.win.tok("accent"))
        w = self.width()
        if reduced_motion():
            p.fillRect(0, 0, w, 2, col)
        else:
            seg = max(80, w // 5)
            x = int(-seg + self.phase * (w + seg))
            p.fillRect(0, 0, w, 2, QtGui.QColor(col.red(), col.green(),
                                                col.blue(), 50))
            p.fillRect(x, 0, seg, 2, col)
        p.end()


# ---------------------------------------------------------------------------
#  the view contract
# ---------------------------------------------------------------------------
class QtTab(QtWidgets.QWidget):
    """One view. Subclasses set `name` (a TAB_ORDER name) and build their
    widgets in build(). The window calls:
      refresh()           every tick while shown (the gate is held)
      on_events(k, ev)    the model's new feed / timeline / alerts events,
                          shown or not (keep them; draw when shown)
      on_rows(rows)       analysed packets
      reset()             a new model (Clear, demo, a file)
      controls()          [(id, widget)] the control manifest (parity tests)
    """
    name = ""
    advanced = False          # hidden in Beginner, as in the Tk window
    page_head = True          # False: the view draws its own headline

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.ctl = win.ctl
        self.setObjectName(f"view_{self.name}")
        self.build()

    @property
    def model(self):
        return self.ctl.model

    def build(self):
        pass

    def refresh(self):
        pass

    def on_events(self, kind, events):
        pass

    def on_rows(self, rows):
        pass

    def reset(self):
        pass

    def controls(self):
        return []

    def is_shown(self):
        return self.win.current_name() == self.name

    # helpers -------------------------------------------------------------
    def intro(self, text):
        """The view's one-line purpose, without the emoji and without the
        "Name — " opening the page head already says."""
        body = split_emoji(T(text))[1]
        head, dash, rest = body.partition(" — ")
        if dash and len(head.split()) <= 3 and rest:
            body = rest[:1].upper() + rest[1:]
        lbl = QtWidgets.QLabel(body)
        lbl.setWordWrap(True)
        lbl.setObjectName("intro")
        return lbl


class PendingTab(QtTab):
    """A view another part of the work still has to move to Qt: it says so
    plainly, and where to see it today (the window is never empty)."""

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.empty = self.win.empty_state(
            self, "pending", "Not in the new window yet",
            "You can use this view in the Legacy window for now.",
            action=(T("Open the classic window"), self.win.open_classic))
        self.classic_btn = self.empty.button
        lay.addWidget(self.empty)

    def first_focus(self):
        return self.classic_btn

    def controls(self):
        return [(f"{self.name}.classic", self.classic_btn)]


# ---------------------------------------------------------------------------
#  navigation: each style's own form (MODERN_NAV in the core)
# ---------------------------------------------------------------------------
class PageVeil(QtWidgets.QWidget):
    """A sheet of the ground colour over a freshly shown page, thinning to
    nothing. Its clock starts when it is first painted, with the page under
    it: a fade never runs while the page is still being built."""

    def __init__(self, page, ground, alpha, ms):
        super().__init__(page)
        self.ground = QtGui.QColor(ground)
        self.ground.setAlphaF(alpha)
        self.alpha = alpha
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.ms = ms
        self.clock = QtCore.QElapsedTimer()      # not the animation driver: a flood of packets starved it at 0 ms
        self.tick = QtCore.QTimer(self)
        self.tick.setInterval(15)
        self.tick.timeout.connect(self._step)
        self.setGeometry(page.rect())
        page.installEventFilter(self)
        self.show()
        self.raise_()

    def eventFilter(self, obj, ev):
        if obj is self.parentWidget() and ev.type() == QtCore.QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def _step(self):
        done = self.clock.elapsed() / self.ms
        if done >= 1:
            self.end()
            return
        self.ground.setAlphaF(self.alpha * (1 - done))
        self.update()

    def paintEvent(self, ev):
        QtGui.QPainter(self).fillRect(self.rect(), self.ground)
        if not self.clock.isValid():
            self.clock.start()
            self.tick.start()

    def end(self):
        self.tick.stop()
        self.hide()
        self.setParent(None)
        self.deleteLater()


class RailScroll(QtWidgets.QScrollArea):
    """The rail's view names under its fixed Start / Stop blocks: as wide as
    the names, and scrolling only when the window is too short for them all
    (at 1440x900 scaled to 150 % they were painted over each other)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("navScroll")
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        self.names = QtWidgets.QWidget()
        self.names.setObjectName("navNames")
        self.setWidget(self.names)
        self.viewport().setAutoFillBackground(False)
        self.names.setAutoFillBackground(False)
        self.names.installEventFilter(self)

    def sizeHint(self):
        s = self.names.sizeHint()
        w = s.width()
        if self.names.minimumSizeHint().height() > self.height() > 0:
            w += self.verticalScrollBar().sizeHint().width()
        return QtCore.QSize(w, s.height())

    def minimumSizeHint(self):
        return QtCore.QSize(self.sizeHint().width(), 60)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.updateGeometry()

    def eventFilter(self, obj, ev):
        if obj is self.names and ev.type() == QtCore.QEvent.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(obj, ev)


class NavBar(QtWidgets.QFrame):
    """The views as one row (top / line / tmux) or a column (side). One
    Tab stop: the shown view; Left / Right (Up / Down in the column),
    Home / End move along and show each view. No new key."""

    picked = QtCore.Signal(str)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.kind, self.mark = "side", ""
        self.setObjectName("nav")
        self.buttons = {}          # name -> QToolButton
        self.captions = []
        self.order = []
        self.badges = {}
        self.back = QtWidgets.QToolButton(text="◀")
        self.fwd = QtWidgets.QToolButton(text="▶")
        for b, tip in ((self.back, "Back (Alt+Left)"),
                       (self.fwd, "Forward (Alt+Right)")):
            b.setObjectName("navArrow")
            b.setToolTip(T(tip))
            b.setFocusPolicy(Qt.NoFocus)
        self.back.clicked.connect(lambda: win.go_back())
        self.fwd.clicked.connect(lambda: win.go_forward())
        self._lay = None

    # ---- building ------------------------------------------------------
    def set_form(self, kind, mark, names, captions=True, rows=1,
                 joined=False, icons=True, tight=False, bare=False):
        """kind: top / line / tmux (one row), side (a column); rows=2 is
        the narrow form of a bar (design §4): the four groups, then the
        shown group's views, every name whole: on one row (joined) when
        that fits, else the views on a second row."""
        self.kind, self.mark, self.rows = kind, mark, rows
        self.icons, self.tight = icons, tight
        self.bare = bare          # no group dividers either: a terminal look's ten Beginner names on one row
        self.setProperty("navTight", tight)
        self.setProperty("mwStyle", self.win.style_name())
        self.joined = joined and rows == 2 and kind != "side"
        self.with_captions = captions
        self.setProperty("navKind", kind)
        self.setProperty("navMark", mark)
        self.setProperty("navRows", rows)
        for w in list(self.buttons.values()) + self.captions + \
                list(getattr(self, "group_buttons", [])) + \
                list(getattr(self, "group_boxes", [])):
            # hidden first (hal-C-R5-01, uxp-C-R6-06): a child added to a
            # shown bar has a queued show, and once it has no parent that
            # show opens it as a window of its own at the top left, over the
            # header, for one frame
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.back.hide()
        self.back.setParent(None)          # kept: re-added below
        if hasattr(self.win, "rail_run"):
            self.win.rail_run.hide()
            self.win.rail_run.setParent(None)   # kept for the Swiss rail
        self.fwd.hide()
        self.fwd.setParent(None)
        old = self.layout()
        if old is not None:
            QtWidgets.QWidget().setLayout(old)      # drop it (now empty)
        self.buttons.clear()
        self.captions = []
        self.group_buttons = []
        self.group_boxes = []
        self.order = list(names)
        side = kind == "side"
        # a short window (1024 x 690, the smallest): the rail's rows are
        # tighter so the Start / Stop blocks, the four groups and every view
        # name fit one above the other without touching
        short_rail = side and self.win.height() <= 800       # 800 itself: Swiss was 13 px short of Help
        self.setProperty("navShort", short_rail)
        self.setProperty("navDense", side and self.win.height() < 680)     # 1366x768 at 125 %: every name still fits
        self.rail_scroll = None
        if kind == "wrap":
            self._wrap_form(captions)
            return
        arrows = QtWidgets.QHBoxLayout()
        arrows.setSpacing(0)
        arrows.addWidget(self.back)
        arrows.addWidget(self.fwd)
        if side:
            lay = QtWidgets.QVBoxLayout(self)
            lay.setContentsMargins(8, 2 if short_rail else 6, 8, 2 if short_rail else 6)      # short: "Help" whole at 1024x690
            lay.setSpacing(0)
            arrows.addStretch(1)
            if getattr(self.win, "_run_in_rail", False):
                lay.addWidget(self.win.rail_run)
                self.win.rail_run.show()
                self.win.rail_run.setProperty("short", short_rail)
                self.win._repolish(self.win.rail_run)
                self.win.rail_run.setFixedHeight(
                    (34 * 2 + 6 + 6) if short_rail else (40 * 2 + 8 + 12))
                self.win.rail_run.layout().setSpacing(6 if short_rail else 8)
                self.win.rail_run.layout().setContentsMargins(
                    8, 0, 0, 6 if short_rail else 12)      # on the names' x
            self.rail_scroll = RailScroll()
            row = QtWidgets.QVBoxLayout(self.rail_scroll.names)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
        elif rows == 2 and self.joined:
            lay = QtWidgets.QHBoxLayout(self)
            lay.setContentsMargins(4, 2, 4, 2)
            lay.setSpacing(2)
            top = row = lay
        elif rows == 2:
            lay = QtWidgets.QVBoxLayout(self)
            lay.setContentsMargins(4, 2, 4, 2)
            lay.setSpacing(2)
            top = QtWidgets.QHBoxLayout()
            top.setSpacing(2)
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(2)
            lay.addLayout(top)
            lay.addLayout(row)
        else:
            lay = QtWidgets.QHBoxLayout(self)
            lay.setContentsMargins(4, 2, 4, 2)
            lay.setSpacing(2)
            row = lay
        (top if rows == 2 and not side else lay).addLayout(arrows)
        if side:
            lay.addWidget(self.rail_scroll, 1)
        self._swiss_rail = side and self.win.style_name() == "Swiss"
        self.back.setVisible(not self._swiss_rail)
        self.fwd.setVisible(not self._swiss_rail)
        if rows == 2 and not side:
            groups = []
            for name in self.order:
                gi = mw.tab_group_of(name)
                if gi not in groups:
                    groups.append(gi)
            for gi in groups:
                g = QtWidgets.QToolButton()
                g.setObjectName("navGroup")
                g.setCheckable(True)
                g.setAutoRaise(True)
                g.setFocusPolicy(Qt.NoFocus)       # Ctrl+1..4 reach them
                g.setText(self.caption_text(gi))
                key = self.win.shortcut_text(f"group{gi + 1}")
                if key:
                    g.setToolTip(key)
                g.setProperty("group", gi)
                g.clicked.connect(lambda _c=False, i=gi:
                                  self.win.select_group(i))
                self.group_buttons.append(g)
                top.addWidget(g)
            if self.joined:                 # groups | the group's views
                sep = QtWidgets.QFrame()
                sep.setObjectName("navSep")
                sep.setFixedSize(1, 18)
                self.captions.append(sep)
                top.addSpacing(6)
                top.addWidget(sep)
                top.addSpacing(6)
            else:
                top.addStretch(1)
        last = None
        per = {}
        for name in self.order:
            per[mw.tab_group_of(name)] = per.get(mw.tab_group_of(name), 0) + 1
        for name in self.order:
            gi = mw.tab_group_of(name)
            if rows == 2 and not side:
                pass                              # the first row names it
            elif gi != last and kind != "tmux" and not bare:
                if side:
                    if captions and self.win.height() < 600:      # the minimum window: a gap for each caption, so every name is whole (sizes-R4-09)
                        if last is not None:
                            row.addSpacing(6)
                    elif captions:
                        row.addWidget(self._caption(gi))
                else:       # a flat row: a divider, then a quiet caption that
                    if last is not None:          # nobody takes for a tab
                        row.addSpacing(8 if tight else 20)
                        row.addWidget(self._group_sep())
                        row.addSpacing(8)
                    if captions and per[gi] > 1:  # one view: the divider says it
                        cap = self._caption(gi)
                        self._quiet_caption(cap, gi)
                        row.addWidget(cap, 0, Qt.AlignVCenter)
                        row.addSpacing(4)
                last = gi
            b = QtWidgets.QPushButton()
            b.setObjectName("navItem")
            b.setCheckable(True)
            b.setFlat(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding if side else
                            QtWidgets.QSizePolicy.Fixed,
                            QtWidgets.QSizePolicy.Fixed)
            b.setProperty("group", gi)
            b.clicked.connect(lambda _c=False, n=name: self.picked.emit(n))
            b.installEventFilter(self)
            if tight:
                b.setStyleSheet(self._compact_css())
            elif side and self.win.height() < 600 and not self.win.style_name():      # Legacy's rail: every name whole at 880x560
                b.setStyleSheet("min-height:20px; max-height:20px; padding-top:0; padding-bottom:0;")
            self.buttons[name] = b
            row.addWidget(b)
        row.addStretch(1)
        if side:            # the rows' heights follow the navShort property
            for w in (list(self.buttons.values()) + self.captions +
                      (list(self.win.rail_run.findChildren(
                          QtWidgets.QPushButton))
                       if hasattr(self.win, "rail_run") else [])):
                self.win._repolish(w)
        self.sync()
        self._fit_arrows()
        if self.isVisible():            # shown and placed now: a new child is otherwise shown a turn later, an empty bar (sizes-24)
            for w in self.findChildren(QtWidgets.QWidget):
                if not w.testAttribute(Qt.WA_WState_ExplicitShowHide):
                    w.show()
            if self.layout() is not None:
                self.layout().activate()

    def reveal(self, name):
        """Rail that scrolls: the shown view's name is on screen."""
        b = self.buttons.get(name)
        if self.rail_scroll is not None and b is not None:
            self.rail_scroll.ensureWidgetVisible(b, 0, 4)

    def _fit_arrows(self):
        """Swiss rail: the back / forward pair shows only when the column
        has the room for it (a squeezed column drew it over Stop);
        Alt+Left / Alt+Right always remain."""
        if not getattr(self, "_swiss_rail", False) or self.layout() is None:
            return
        for b in (self.back, self.fwd):
            b.setVisible(True)
        lay = self.layout()
        lay.activate()
        sc = self.rail_scroll
        cut = sc is not None and sc.names.minimumSizeHint().height() > sc.height()
        if lay.minimumSize().height() > self.height() or cut:
            for b in (self.back, self.fwd):
                b.setVisible(False)
        self.reveal(self.win.current_name())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if getattr(self, "_swiss_rail", False):
            QtCore.QTimer.singleShot(0, self._fit_arrows)

    def _compact_css(self):
        """The tightest one row: 8 px each side of a name, never less."""
        return "padding:0 8px; letter-spacing:0;"

    def _caption(self, gi):
        cap = QtWidgets.QLabel(self.caption_text(gi))
        cap.setObjectName("navCaption")
        key = self.win.shortcut_text(f"group{gi + 1}")
        if key:
            cap.setToolTip(key)
        self.captions.append(cap)
        return cap

    def _quiet_caption(self, cap, gi):
        """A group's name in a flat row: 11 px, regular, muted, sentence
        case, on the tabs' baseline, no hover and no focus."""
        k = self.win.shell_k
        cap.setText(T(mw.TAB_GROUPS[gi][0]))
        ink = reach(k["muted"], k["fg"], k["nav_bg"], 4.5)
        cap.setStyleSheet(
            f"color:{ink}; font-size:11px; font-weight:400; padding:2px 0 0 0;"
            " background:transparent; border:0; letter-spacing:0;")

    def _wrap_form(self, captions):
        """Classic's tab strip (Legacy with UX Old): every view name in its
        four groups, each group with its caption, whole groups wrapping
        onto the next row; never the groups-then-views form."""
        lay = FlowLayout(self, spacing=2)
        lay.setContentsMargins(4, 2, 4, 2)
        arrows = QtWidgets.QWidget()
        al = QtWidgets.QHBoxLayout(arrows)
        al.setContentsMargins(0, 0, 6, 0)
        al.setSpacing(0)
        al.addWidget(self.back)
        al.addWidget(self.fwd)
        lay.addWidget(arrows)
        self.back.show()
        self.fwd.show()
        self.group_boxes = []
        box, last = None, None
        for name in self.order:
            gi = mw.tab_group_of(name)
            if gi != last:
                box = QtWidgets.QWidget()
                box.setObjectName("navGroupBox")
                bl = QtWidgets.QHBoxLayout(box)
                bl.setContentsMargins(0, 0, 10, 0)
                bl.setSpacing(2)
                if captions:
                    cap = QtWidgets.QLabel(self.caption_text(gi))
                    cap.setObjectName("navCaption")
                    key = self.win.shortcut_text(f"group{gi + 1}")
                    if key:
                        cap.setToolTip(key)
                    self.captions.append(cap)
                    bl.addWidget(cap)
                lay.addWidget(box)
                self.group_boxes.append(box)
                last = gi
            b = QtWidgets.QPushButton()
            b.setObjectName("navItem")
            b.setCheckable(True)
            b.setFlat(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setSizePolicy(QtWidgets.QSizePolicy.Fixed,
                            QtWidgets.QSizePolicy.Fixed)
            b.setProperty("group", gi)
            b.clicked.connect(lambda _c=False, n=name: self.picked.emit(n))
            b.installEventFilter(self)
            self.buttons[name] = b
            box.layout().addWidget(b)
        self.sync()

    # ---- each style's own item shape (the places stay the same) ----------
    def paintEvent(self, ev):
        super().paintEvent(ev)
        look = self.win.style_name()
        if self.kind != "top" or look not in ("Sleek", "Scope", "Fiber",
                                              "Blueprint"):
            return
        items = [b for b in self.buttons.values() if b.isVisible()]
        if not items:
            return
        k = self.win.shell_k
        mix, C = mw._hex_mix, QtGui.QColor
        rows = {}                  # one run per row and group
        for b in sorted(items, key=lambda b: (b.y(), b.x())):
            rows.setdefault((b.y(), b.property("group")), []).append(b)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, look in ("Sleek", "Fiber"))
        if look == "Sleek":        # pill segments on one soft track per group
            p.setPen(Qt.NoPen)
            p.setBrush(C(mix(k["nav_bg"], k["fg"], .07)))
            for run in rows.values():
                r = run[0].geometry().united(run[-1].geometry())
                p.drawRoundedRect(QtCore.QRectF(r).adjusted(-3, 0, 3, 0),
                                  r.height() / 2, r.height() / 2)
        elif look == "Blueprint":  # ruled cells, like a title block
            line = QtGui.QPen(C(mix(k["nav_bg"], k["fg"], .55)), 1)
            for run in rows.values():
                r = run[0].geometry().united(run[-1].geometry())
                for b in run:
                    if b.isChecked():
                        p.fillRect(b.geometry(),
                                   C(mix(k["nav_bg"], k["fg"], .13)))
                        p.fillRect(b.x(), b.geometry().bottom() - 4, b.width(),
                                   2, C(k["fg"]))
                p.setPen(line)
                p.setBrush(Qt.NoBrush)
                p.drawRect(r.adjusted(-1, 0, 0, -1))
                for b in run[1:]:
                    p.drawLine(b.x() - 1, r.top(), b.x() - 1, r.bottom())
        elif look == "Scope":      # square channel keys; brackets on the shown
            for b in items:
                r = b.geometry().adjusted(0, 0, -1, -1)
                if not b.isChecked():
                    p.setPen(QtGui.QPen(C(mix(k["nav_bg"], k["fg"], .28)), 1))
                    p.drawRect(r)
                    continue
                p.setPen(QtGui.QPen(C(k["accent"]), 2))
                r = b.geometry().adjusted(1, 1, -1, -1)
                for x, dx in ((r.left(), 7), (r.right(), -7)):
                    for y, dy in ((r.top(), 7), (r.bottom(), -7)):
                        p.drawLine(x, y, x + dx, y)
                        p.drawLine(x, y, x, y + dy)
        else:                      # Fiber: one hairline, a node at the shown
            ys = {}
            for b in items:
                ys.setdefault(b.y(), []).append(b)
            for row in ys.values():
                y = min(self.height() - 4.0, row[0].geometry().bottom() + 1.0)
                p.setPen(QtGui.QPen(C(mix(k["nav_bg"], k["accent"], .55)), 1))
                p.drawLine(QtCore.QPointF(min(b.x() for b in row), y),
                           QtCore.QPointF(max(b.geometry().right()
                                              for b in row), y))
                for b in row:
                    if b.isChecked():
                        p.setPen(Qt.NoPen)
                        p.setBrush(C(k["accent"]))
                        p.drawEllipse(QtCore.QPointF(
                            b.geometry().center().x(), y), 3.5, 3.5)
        p.end()

    def _lamp(self, on):
        """Signal: a square lamp in front of each tab, lit when selected."""
        k = self.win.shell_k
        pm = QtGui.QPixmap(10, 10)
        pm.fill(QtGui.QColor(k["accent"] if on else k["nav_bg"]))
        p = QtGui.QPainter(pm)
        p.setPen(QtGui.QPen(QtGui.QColor(k["fg"] if on else k["muted"]), 2))
        p.drawRect(1, 1, 8, 8)
        p.end()
        ic = QtGui.QIcon()
        for mode in (QtGui.QIcon.Normal, QtGui.QIcon.Active):
            for state in (QtGui.QIcon.Off, QtGui.QIcon.On):
                ic.addPixmap(pm, mode, state)
        return ic

    def _group_sep(self):
        if self.win.style_name() == "Phosphor":     # the terminal's own bar
            bar = QtWidgets.QLabel("|")
            bar.setObjectName("navBar")
            bar.setStyleSheet(
                f"color:{self.win.shell_k['muted']}; background:"
                f"transparent; padding:0 2px;")
            self.captions.append(bar)
            return bar
        sep = QtWidgets.QFrame()
        sep.setObjectName("navSep")
        sep.setFixedSize(1, 16)
        self.captions.append(sep)
        return sep

    def caption_text(self, gi):
        cap = T(mw.TAB_GROUPS[gi][0])
        look = self.win.style_name()
        if getattr(self.win, "beginner_mode", False) and look in ("Phosphor", "Root", "Atlas", "Scope"):
            return cap              # Beginner: plain sentence case, no numerals, capitals or slashes
        if look == "Phosphor":
            return cap.upper()
        if look == "Root":
            return cap.lower() + "/"
        if look == "Studio":
            return cap              # sentence case: no tracked capitals
        if look == "Scope":
            return cap.lower()
        return cap

    def item_icon(self, name, on):
        """The pack's line icon for the view (not in the terminal styles,
        which are text only, nor in Swiss, which is type only)."""
        look = self.win.style_name()
        if look == "Signal / Voltage":      # lamps are its form, not icons:
            return self._lamp(on)           # they stay when the row is tight
        if not getattr(self, "icons", True):
            return None
        if look in ("", "Root", "Phosphor", "Swiss", "Scope"):   # words
            return None
        em, _t = split_emoji(self.win.tab_label(name))
        icon_name = emoji_icon_name(em) if em else None
        if not icon_name:
            return None
        k = self.win.shell_k
        return pack_icon(icon_name, k["sel_fg"] if on and self.mark in (
            "pill", "block") else k["nav_fg"])

    def item_text(self, name, on, index):
        text = self.win.tab_label(name)
        look = self.win.style_name()
        em, rest = split_emoji(text)
        if em and (look in ("Root", "Phosphor") or emoji_icon_name(em)):
            text = rest            # the icon is drawn, or none is wanted
        n = self.badges.get(name)
        if look == "Scope":            # a probe bracket: [CH2 happening]
            beg_ = getattr(self.win, "beginner_mode", False)
            text = (text if beg_ else text.lower()) + (f" {n}" if n else "")
            num = self.order.index(name) + 1 if name in self.order else 0     # numbered as shown: Beginner never skips a number
            if getattr(self.win, "beginner_mode", False):      # a beginner reads words, not channel numbers
                return text if getattr(self, "tight", False) else f" {text} "      # (accent and underline mark the view; a tight row drops the spaces)
            return f"CH{num} {text}" if on else text
        if look in ("Root", "Phosphor"):
            beg = getattr(self.win, "beginner_mode", False)
            text = text if beg else text.lower()      # Beginner: sentence case as the label is written      # Beginner: words only, no numbers, brackets or key letters
            pad = "" if getattr(self, "bare", False) else " "
            if look == "Root" and self.kind == "tmux" and not beg:
                num = self.order.index(name) + 1 if name in self.order else index + 1
                text = f"{num}:{text}" + ("*" if on else "")
            elif look == "Root":
                text = (f"> {text}*" if on else f"  {text}") if not beg else f"{pad}{text}{pad}"
            elif look == "Phosphor":
                text = (f"> {text}" if on else f"  {text}") if not beg else f"{pad}{text}{pad}"
        if n:      # Root and Phosphor have no badge box: the count stands close to its own name, never between two
            beg_ = getattr(self.win, "beginner_mode", False)
            if look in ("Root", "Phosphor"):
                text = text.rstrip(" ")
                text += f" {n}" if beg_ else {"Root": f" ({n})", "Phosphor": f" [{n}]"}[look]
                if beg_ and not getattr(self, "bare", False):
                    text += " "
            else:
                text += f"  {n}"
        return text

    def badge_name(self, name, n):
        """The accessible name: the view, and what its badge counts."""
        label = self.win.tab_label(name)
        if not n:
            return label
        k = int(n)
        if name == "alerts":
            part = T("1 alert") if k == 1 else T("%d alerts") % k
        else:
            part = T("1 health check") if k == 1 else \
                T("%d health checks") % k
        return labelled(split_emoji(label)[1] or label, part)

    def sync(self):
        cur = self.win.current_name()
        beg = bool(getattr(self.win, "beginner_mode", False))
        if self.property("navBeg") != beg:
            self.setProperty("navBeg", beg)
            self.win._repolish(self)
        for i, name in enumerate(self.order):
            b = self.buttons.get(name)
            if b is None:
                continue
            on = name == cur
            b.setChecked(on)
            b.setText(self.item_text(name, on, i))
            n = self.badges.get(name)
            b.setAccessibleName(self.badge_name(name, n))
            icon = self.item_icon(name, on)
            b.setIcon(icon if icon is not None else QtGui.QIcon())
            if icon is not None and self.win.style_name() == "Signal / Voltage":
                b.setIconSize(QtCore.QSize(10, 10))
            b.setFocusPolicy(Qt.TabFocus if on else Qt.NoFocus)
        gcur = mw.tab_group_of(cur) if cur else -1
        if getattr(self, "rows", 1) == 2 and self.kind != "side":
            for name, b in self.buttons.items():
                b.setVisible(b.property("group") == gcur)
            for g in self.group_buttons:
                g.setChecked(g.property("group") == gcur)
        self.update()                      # the painted shapes follow
        self.back.setEnabled(self.win.can_back())
        self.fwd.setEnabled(self.win.can_forward())

    def selected_button(self):
        return self.buttons.get(self.win.current_name())

    def move(self, how):
        if not self.order:
            return
        cur = self.win.current_name()
        i = self.order.index(cur) if cur in self.order else 0
        j = {"first": 0, "last": len(self.order) - 1}.get(
            how, (i + (how if isinstance(how, int) else 0)) % len(self.order))
        self.picked.emit(self.order[j])
        b = self.buttons.get(self.order[j])
        if b is not None:
            b.setFocus(Qt.TabFocusReason)

    def flow_width(self):
        """The wrap form's width if every item stood in ONE row."""
        lay = self.layout()
        if lay is None:
            return 0
        total = 0
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if w is not None:
                w.ensurePolished()
                for c in w.findChildren(QtWidgets.QWidget):
                    c.ensurePolished()
                total += w.sizeHint().width() + lay.spacing()
        m = lay.contentsMargins()
        return total + m.left() + m.right()

    def need_width(self):
        """The row's full width with every name whole (measured after the
        style sheet's fonts and padding apply)."""
        lay = self.layout()
        if lay is None:
            return 0
        if getattr(self, "joined", False):
            return self._joined_width(lay)
        total, n = 0, 0
        for i in range(lay.count()):
            it = lay.itemAt(i)
            w = it.widget()
            if w is not None:
                w.ensurePolished()
                total += w.sizeHint().width()
            elif it.layout() is not None:
                for j in range(it.layout().count()):
                    ww = it.layout().itemAt(j).widget()
                    if ww is not None:
                        ww.ensurePolished()
                        total += ww.sizeHint().width()
            else:
                total += it.sizeHint().width()
            n += 1
        m = lay.contentsMargins()
        return total + max(0, n - 1) * lay.spacing() + m.left() + m.right()

    def _joined_width(self, lay):
        """The joined row: everything but the views, plus the widest
        group's views (the row must hold any group's)."""
        fixed, per = 0, {}
        for i in range(lay.count()):
            it = lay.itemAt(i)
            w = it.widget()
            if w is not None:
                w.ensurePolished()
                wd = w.sizeHint().width() + lay.spacing()
                if w.objectName() == "navItem":
                    g = w.property("group")
                    per[g] = per.get(g, 0) + wd
                    continue
                fixed += wd
            elif it.layout() is not None:
                fixed += it.layout().sizeHint().width() + lay.spacing()
            else:
                fixed += it.sizeHint().width()
        m = lay.contentsMargins()
        return fixed + max(per.values() or [0]) + m.left() + m.right()

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.KeyPress and \
                ev.modifiers() in (Qt.NoModifier, Qt.KeypadModifier):
            k = ev.key()
            side = self.kind == "side"
            prev = Qt.Key_Up if side else Qt.Key_Left
            nxt = Qt.Key_Down if side else Qt.Key_Right
            if k == prev:
                self.move(-1)
                return True
            if k == nxt:
                self.move(1)
                return True
            if k == Qt.Key_Home:
                self.move("first")
                return True
            if k == Qt.Key_End:
                self.move("last")
                return True
        return super().eventFilter(obj, ev)


# ---------------------------------------------------------------------------
#  the Inspector: the Tk Inspector's claim builders, written into Qt
# ---------------------------------------------------------------------------
class QtInspector(QtWidgets.QFrame):
    """Shows the selected device / website / remote host / connection /
    alert as claims with their evidence level and proof chips. The text is
    built by the core's own Inspector methods (borrowed below), so the
    words, levels and proofs are the Tk window's, word for word."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.app = win              # the borrowed methods read self.app
        self.setObjectName("inspector")
        self.current = None
        self._kv = True
        self._chip = 0
        self._links = {}
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.cap = QtWidgets.QLabel()
        self.cap.setObjectName("inspectorCap")
        lay.addWidget(self.cap)
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(12, 8, 8, 4)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("inspectorTitle")
        self.title.setWordWrap(True)
        close = QtWidgets.QToolButton(text="✕")
        close.setObjectName("inspectorClose")
        close.setToolTip(T("Hide the inspector (F2 shows it again)"))
        close.clicked.connect(lambda: win.toggle_inspector(False))
        head.addWidget(self.title, 1)
        head.addWidget(close, 0, Qt.AlignTop)
        lay.addLayout(head)
        self.legend = QtWidgets.QWidget()
        self.legend.setObjectName("inspectorLegend")
        flow = FlowLayout(self.legend, spacing=4)
        flow.setContentsMargins(10, 6, 10, 8)
        for lv in (mw.LV_OBSERVED, mw.LV_REPORTED, mw.LV_CORRELATED,
                   mw.LV_INFERRED, mw.LV_UNKNOWN):
            chip = QtWidgets.QLabel(f"{mw.LEVEL_GLYPH[lv]} "
                                    f"{T(mw.LEVEL_WORD[lv]).lower()}")
            chip.setObjectName("levelChip")
            chip.setToolTip(T(mw.LEVEL_HELP[lv]))
            flow.addWidget(chip)
        lay.addWidget(self.legend)
        self.view = QtWidgets.QTextBrowser()
        self.view.setObjectName("inspectorText")
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._anchor)
        lay.addWidget(self.view, 1)
        self._html = []
        self._empty()

    # ---- the writer the borrowed methods use -----------------------------
    def _begin(self, title):
        self.title.setText(T(title))
        self._html = []
        self._links = {}
        self._chip = 0

    def _end(self):
        self.legend.setVisible(True)
        self.view.setHtml("<div style='white-space:pre-wrap'>" +
                          "".join(self._html) + "</div>")

    @staticmethod
    def _esc(s):
        return (s.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;"))

    def _w(self, text, *tags):
        text = self._esc(mw.translate_lines(text))
        css = []
        if "h" in tags:
            css.append("font-weight:600")
        if "muted" in tags or "kvl" in tags:
            css.append("color:%s" % self.win.tok("muted_fg"))
        if "explain" in tags:
            css.append("font-style:italic")
        for t, c in (("good", "good_fg"), ("warn", "warn_fg"),
                     ("bad", "danger_fg")):
            if t in tags:
                css.append("color:%s" % self.win.tok(c))
        text = text.replace("\t", "&nbsp;&nbsp;&nbsp;&nbsp;")
        self._html.append(f"<span style='{';'.join(css)}'>{text}</span>"
                          if css else text)

    def _clickable(self, text, fn, base="link"):
        self._chip += 1
        key = f"mw:{self._chip}"
        self._links[key] = fn
        cls = "chip" if base == "chip" else "link"
        self._html.append(f"<a class='{cls}' href='{key}'>"
                          f"{self._esc(T(text))}</a>")

    def _spark(self, f):
        """The connection's last 60 s: a small text sparkline here (the
        style engine may draw it richer)."""
        end = f.last_seen
        bins = [0] * 60
        for k, d in enumerate(reversed(self.win.ctl.all_rows)):
            ts = d.get("time", 0)
            if ts < end - 60 or k > 20000:
                break
            if d.get("flow_id") == f.fid and ts <= end:
                bins[min(59, int(ts - (end - 60)))] += d.get("length", 0)
        peak = max(bins) or 1
        bars = "▁▂▃▄▅▆▇█"
        line = "".join(bars[min(7, int(v * 8 / (peak + 1)))] for v in bins)
        self._w(T("Last 60 s") + "\n", "muted")
        self._w(line + "\n")

    def _anchor(self, url):
        fn = self._links.get(url.toString())
        if fn is not None:
            with gate():
                fn()

    def _empty(self):
        """Nothing picked: what to do, and the three keys; the legend of
        evidence marks stays hidden until there is something to read."""
        self._begin("Details")
        self.legend.setVisible(False)
        muted = self.win.tok("muted_fg")
        keys = "".join(
            f"<tr><td style='padding:2px 10px 2px 0'><b>{self._esc(k)}</b>"
            f"</td><td style='color:{muted}'>{self._esc(T(t))}</td></tr>"
            for k, t in (("F2", "show or hide this panel"),
                         ("F6", "move between the areas"),
                         ("Ctrl+K", "search everything")))
        self.view.setHtml(
            "<div style='margin-top:18px'>"
            f"<p style='font-size:15px'><b>{self._esc(T('Select any row to see what it means'))}</b></p>"
            f"<p style='color:{muted}'>{self._esc(T('Click a device, website, connection or alert: MiniWireshark shows what it knows about it, and how it knows.'))}</p>"
            f"<table>{keys}</table></div>")

    # ---- entry points (the same as the Tk Inspector's) -------------------
    def show(self, kind, key):
        self.current = (kind, key)
        fn = {"device": self._show_device, "website": self._show_website,
              "remote": self._show_remote, "flow": self._show_flow,
              "alert": self._show_alert}.get(kind)
        try:
            with gate():
                ok = fn is not None and fn(key)
            if not ok:
                self._empty()
        except Exception:                            # noqa: BLE001
            mw.LOG.exception("Qt inspector %s", kind)
            self._empty()

    def refresh(self):
        if self.current:
            self.show(*self.current)


APP_BORROWED = ("short_device_name", "short_device_name_ip", "device_label", "upnp_mapping_text",
                "listening_rows", "fold_closed", "set_fold", "disp_addr",
                "reconciliation_text")


def _borrow_app():
    """Plain-logic methods of the core's Tk app (they read only the
    model, the config and each other) become Window methods, so a page
    says exactly what the Tk window says."""
    for name in APP_BORROWED:
        fn = getattr(mw.MiniWireshark, name, None)
        if fn is not None and not hasattr(Window, name):
            setattr(Window, name, fn)


class TextShim:
    """Just enough of a Tk Text for the core's page writers (insert with
    tags, delete, config): the pieces are then drawn as HTML."""

    def __init__(self):
        self.parts = []

    def insert(self, _index, text, tags=()):
        if isinstance(tags, str):
            tags = (tags,)
        self.parts.append((str(text), tuple(tags or ())))

    def delete(self, *_a):
        self.parts = []

    def config(self, **_k):
        pass

    configure = config

    def index(self, _i):
        return "1.0"

    def window_names(self):
        return []

    def window_create(self, *_a, **_k):
        pass

    def yview(self, *_a):
        return (0.0, 1.0)

    def html(self, styles):
        """styles: tag -> CSS."""
        out = []
        for text, tags in self.parts:
            css = ";".join(styles[t] for t in tags if t in styles)
            esc = QtInspector._esc(text)
            out.append(f"<span style='{css}'>{esc}</span>" if css else esc)
        return "<div style='white-space:pre-wrap'>" + "".join(out) + \
            "</div>"


def _borrow_inspector():
    """The core Inspector's builders become QtInspector methods (they only
    call the writer above, self.app and the model)."""
    for name in ("_claim", "_chips", "_show_device",
                 "_show_website", "_show_remote", "_show_flow",
                 "_show_alert"):
        fn = getattr(mw.Inspector, name, None)
        if fn is not None:
            setattr(QtInspector, name, fn)



class _HealthProxy:
    """The core app's health_summary() run against the Qt window (the same
    trick the Health view uses), so the shell asks the SAME function."""

    def __init__(self, win):
        self._win = win
        self.health_culprit = None
        self.wifi = None
        self.iface_scores = {}
        self.current_iface_label = ""

    def __getattr__(self, n):
        if n != "_win" and hasattr(self._win, n):
            return getattr(self._win, n)
        if n.startswith("__"):
            raise AttributeError(n)
        v = getattr(mw.MiniWireshark, n, None)
        return v.__get__(self) if callable(v) else v


# ---------------------------------------------------------------------------
#  the window
# ---------------------------------------------------------------------------
class Window(QtWidgets.QMainWindow):
    status_changed = QtCore.Signal()      # overall_status() changed

    def __init__(self, ctl):
        super().__init__()
        _WINDOW[:] = [self]
        self._status = None
        self._status_at = 0.0
        self._heads = {}                  # view -> (title, detail, level)
        self.ctl = ctl
        self.config = ctl.config
        self.setWindowTitle("MiniWireshark")
        self.setObjectName("mw")
        # an explicit floor: the header's layout minimum must not push the
        # window wider than the person made it (the chrome collapses to fit
        # the width it is given, _place_chrome), down to 880 px
        self.setMinimumSize(880, 560)
        self.beginner_mode = bool(self.config.get(
            "appearance.beginner_mode", False))
        # design §6 and the panel: the Inspector opens when you pick
        # something (or F2 / its status-bar button), not as a fixed glossary
        self.inspector_visible = False
        self.shell_k = {}
        self._history, self._hpos = [], -1
        self.tabs = {}
        self.theme = {}
        self._t0 = time.time()
        self._cursor_on = True
        self._cursor_timer = QtCore.QTimer(self)
        self._cursor_timer.timeout.connect(self._blink)
        self._cursor_timer.start(472)        # 1.06 Hz, Phosphor's cursor
        self._build()
        _step(.65)
        self.apply_style()
        _step(.8)
        ctl.events.connect(self._on_events)
        ctl.rows.connect(self._on_rows)
        ctl.tick.connect(self._on_tick)
        ctl.model_replaced.connect(self._on_model_replaced)
        ctl.state_changed.connect(self.sync_state)
        self._keys()
        self.toggle_inspector(False)
        first = self.config.get("appearance.last_tab", "") or "dash"
        if isinstance(self.tabs.get(first), PendingTab) or \
                first not in self.tabs:
            first = "feed"           # open on a view that is here
        self.goto(first)
        _step(.9)

    # ---- the core's app interface (the borrowed Inspector code calls it) --
    @property
    def model(self):
        return self.ctl.model

    @property
    def all_rows(self):
        return self.ctl.all_rows

    def explain_on(self):
        return bool(self.config.get("appearance.explain_inline", False))

    def inspect(self, kind, key):
        if not self.inspector_visible:
            self.toggle_inspector(True)
        self.inspector.show(kind, key)

    def show_device(self, key):
        self.inspect("device", key)

    def jump_to_packet(self, no):
        self.goto("packets", f"no:{no}")

    def investigate(self, *_a):
        pass

    # what the borrowed page builders read from the app
    sniffer = None
    arp_cache = {}
    connectors = None

    @property
    def data_mode(self):
        return self.ctl.data_mode

    @property
    def procmap(self):
        return self.ctl.procmap

    @property
    def wifi(self):
        return self.ctl.wifi

    def shortcut_text(self, name):
        seq = (self.config.get("shortcuts", {}) or {}).get(name) or \
            mw.DEFAULT_SHORTCUTS.get(name, "")
        return mw._pretty_seq(seq) if seq else ""

    # ---- building --------------------------------------------------------
    def _build(self):
        central = QtWidgets.QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.root_layout = root
        root.addWidget(self._build_header())
        self.header_strip = QtWidgets.QFrame()
        self.header_strip.setObjectName("headerStrip")
        self.header_strip.setFixedHeight(1)
        root.addWidget(self.header_strip)
        root.addWidget(self._build_capture_bar())   # with the state pill
        self.nav = NavBar(self)
        self.nav.picked.connect(self.goto)
        # the body: [side nav] [views | Inspector]
        self.body = QtWidgets.QWidget()
        self.body.setObjectName("body")
        body = QtWidgets.QHBoxLayout(self.body)
        body.setContentsMargins(PAGE_MARGIN, 8, PAGE_MARGIN, 8)
        body.setSpacing(8)
        self.body_layout = body
        self.stack = QtWidgets.QStackedWidget()
        self.stack.setObjectName("views")
        main = QtWidgets.QWidget()
        main.setObjectName("main")
        ml = QtWidgets.QVBoxLayout(main)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        ml.addWidget(self._build_page_head())
        ml.addWidget(self._build_banner())
        ml.addWidget(self.stack, 1)
        self.split = QtWidgets.QSplitter(Qt.Horizontal)
        self.split.setObjectName("split")
        self.split.addWidget(main)
        self.inspector = QtInspector(self)
        self.split.addWidget(self.inspector)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.split.setCollapsible(0, False)
        self.inspector.setMinimumWidth(260)
        body.addWidget(self.split, 1)
        root.addWidget(self.nav)           # placed by _place_nav
        root.addWidget(self.body, 1)
        root.addWidget(self._build_status())
        self.busy_line = BusyLine(self)
        self.focus_ring = FocusRing(self)
        self.crt = CrtLayer(self)
        for name in mw.TAB_ORDER:
            cls = TAB_CLASSES.get(name, None)
            if cls is None:
                cls = type(f"Pending_{name}", (PendingTab,), {"name": name})
            try:
                tab = cls(self)
            except Exception:                        # noqa: BLE001
                mw.LOG.exception("Qt view %s", name)
                tab = type(f"Pending_{name}", (PendingTab,),
                           {"name": name})(self)
            self.tabs[name] = tab
            self.stack.addWidget(tab)

    def _build_banner(self):
        """First run, Beginner: you are looking at example data."""
        f = QtWidgets.QFrame()
        f.setObjectName("firstRun")
        lay = QtWidgets.QHBoxLayout(f)
        lay.setContentsMargins(12, 6, 6, 6)
        lay.setSpacing(10)
        self.banner_text = QtWidgets.QLabel()
        self.banner_text.setObjectName("bannerText")
        self.banner_text.setWordWrap(True)
        # no second Start button here: the one in the header is the
        # only Start (the sentence names it)
        self.banner_x = QtWidgets.QToolButton(text="×")
        self.banner_x.setFixedSize(24, 24)
        self.banner_x.setObjectName("inspectorClose")
        self.banner_x.setToolTip(T("Hide this"))
        self.banner_x.setAccessibleName(T("Hide this"))
        self.banner_x.clicked.connect(self._dismiss_banner)
        lay.addWidget(self.banner_text, 1)
        lay.addWidget(self.banner_x)
        f.hide()
        self.banner = f
        # the holder lets each look set the note's shape and place (hugging the text, left / centre / right)
        wrap = QtWidgets.QWidget()
        wrap.setObjectName("bannerWrap")
        self._banner_lay = QtWidgets.QHBoxLayout(wrap)
        self._banner_lay.setContentsMargins(0, 0, 0, 0)
        self._banner_lay.setSpacing(0)
        self._banner_lay.addWidget(f)
        wrap.hide()
        self.banner_wrap = wrap
        return wrap

    def _place_banner(self):
        """The note is as wide as the page's content, its edges on the page margin, in every look."""
        lay = self._banner_lay
        if lay.indexOf(self.banner) < 0:
            lay.addWidget(self.banner)
        lay.setContentsMargins(0, 0, 0, 10 if self.style_name() == "Blueprint" else 0)     # clear of the drawing ruler
        self.banner.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)

    def _dismiss_banner(self):
        self.config.set("ui.first_run_banner", True)
        self._sync_banner()

    def banner_words(self):
        """The example-data note in the style's own voice (one sentence,
        naming the one Start button in the header, in the words that
        button carries)."""
        start = split_emoji(T(mw.tr("btn_start")))[1].strip()
        base = T("You're looking at example data. Press %s to see your "
                 "own network.") % start
        return base          # Beginner only: a plain sentence in every look; the look keeps its type and colour, not note codes

    def _banner_wanted(self):
        return bool(self.beginner_mode and self.modern_on() and
                    self.ctl.data_mode == "demo" and
                    self.current_name() == "dash" and   # said once, here;
                    not self.config.get("ui.first_run_banner", False))

    def _sync_banner(self):
        self.banner_text.setText(self.banner_words())
        show = self._banner_wanted()
        was = self.banner_wrap.isVisibleTo(self)
        self._place_banner()
        self.banner.setVisible(show)
        self.banner_wrap.setVisible(show)
        if was != show and hasattr(self, "state_lead"):
            self.sync_state()       # the footer pill is short while the banner says it all

    def _build_page_head(self):
        """The view's name and its folio, set in the style's own way (a
        plate number, a channel, a sheet, a slate): the style's signature
        on every view, not only in the status bar."""
        f = QtWidgets.QFrame()
        f.setObjectName("pageHead")
        lay = QtWidgets.QHBoxLayout(f)
        lay.setContentsMargins(0, 12, 0, 8)
        lay.setSpacing(10)
        self.page_folio = QtWidgets.QLabel()
        self.page_folio.setObjectName("pageFolio")
        self.page_name = QtWidgets.QLabel()
        self.page_name.setObjectName("pageName")
        self.page_icon = QtWidgets.QLabel()
        self.page_icon.setObjectName("pageIcon")
        self.page_mark = StatusMark(16)
        self.page_detail = HeadDetail()
        self.page_detail.setObjectName("pageDetail")
        lay.addWidget(self.page_icon)
        lay.addWidget(self.page_folio)
        lay.addWidget(self.page_name)
        lay.addSpacing(4)
        lay.addWidget(self.page_mark)
        lay.addWidget(self.page_detail, 1)
        self.page_head = f
        return f

    def _build_header(self):
        h = QtWidgets.QFrame()
        h.setObjectName("header")
        lay = QtWidgets.QHBoxLayout(h)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(8)
        self.mark = QtWidgets.QLabel()
        self.mark.setObjectName("headerMark")
        self.hdr_title = QtWidgets.QLabel()
        self.hdr_title.setObjectName("headerTitle")
        self.hdr_subtitle = ElidedLabel()
        self.hdr_subtitle.setObjectName("headerSubtitle")
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("search")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(100)
        self.search.setMaximumWidth(260)
        self.search.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                                  QtWidgets.QSizePolicy.Fixed)
        self.search.setToolTip(T(
            "Search devices, names, MACs, IPs, vendors, websites, Internet "
            "hosts, countries, providers, alerts, timeline, settings and "
            "help — or Ctrl+K for anything. Tokens: device: site: ip: "
            "port: alert:"))
        self.search.returnPressed.connect(self.run_search)
        self._search_icon = self.search.addAction(
            QtGui.QIcon(), QtWidgets.QLineEdit.LeadingPosition)
        self.search_key = QtWidgets.QLabel()
        self.search_key.setObjectName("keyHint")
        self.search_lbl = QtWidgets.QLabel(T("Search"))   # Legacy: Tk's
        self.search_lbl.setBuddy(self.search)
        self.view_group = QtWidgets.QButtonGroup(self)
        seg = QtWidgets.QFrame()
        seg.setObjectName("segmented")
        seg.setFixedHeight(CONTROL_H)
        self.segmented = seg
        sl = QtWidgets.QHBoxLayout(seg)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.btn_beginner = QtWidgets.QToolButton(text=T("Beginner"))
        self.btn_advanced = QtWidgets.QToolButton(text=T("Advanced"))
        for b in (self.btn_beginner, self.btn_advanced):
            b.setCheckable(True)
            b.setObjectName("segment")
            b.setToolTip(T(
                "Beginner shows the essentials. Advanced adds the "
                "Connections, Internet hosts, Packets and Sources tabs, "
                "technical columns and filter expressions. Same data either "
                "way."))
            self.view_group.addButton(b)
            sl.addWidget(b)
        (self.btn_beginner if self.beginner_mode else
         self.btn_advanced).setChecked(True)
        self.view_group.buttonClicked.connect(self._on_view_mode)
        self.btn_help = QtWidgets.QPushButton(mw.tr("btn_help"))
        self.btn_help.setObjectName("headerButton")
        self.btn_help.clicked.connect(self.open_help)
        self.btn_explain = QtWidgets.QToolButton(text=T("What's this?"))
        self.btn_explain.setCheckable(True)
        self.btn_explain.setObjectName("headerButton")
        self.btn_explain.setChecked(self.explain_on())
        self.btn_explain.setToolTip(T(
            "Explain this page (F1): write out what marks, states and "
            "alerts mean, right where they are"))
        self.btn_explain.toggled.connect(self.set_explain)
        self.btn_settings = QtWidgets.QPushButton()
        self.btn_settings.setObjectName("headerButton")
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_overflow = QtWidgets.QToolButton(text=T("Menu"))
        self.btn_overflow.setObjectName("headerButton")
        self.btn_overflow.setToolTip(T("More: Help, What's this?, Settings"))
        self.btn_overflow.setAccessibleName(T("More"))
        self.btn_overflow.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.overflow_menu = QtWidgets.QMenu(self)
        self.btn_overflow.setMenu(self.overflow_menu)
        self.btn_overflow.hide()
        self.hw = {"mark": self.mark, "title": self.hdr_title,
                   "sub": self.hdr_subtitle, "search_lbl": self.search_lbl,
                   "search": self.search, "key": self.search_key,
                   "seg": seg, "help": self.btn_help,
                   "explain": self.btn_explain,
                   "settings": self.btn_settings, "ov": self.btn_overflow}
        self.header = h
        self._arrange_header(False)
        return h

    # ---- per-style chrome (SH-05, SH-09, SH-13, SH-14) ----------------------
    def _arrange_header(self, one):
        """The header's parts in the style's own order: a centred search
        (Sleek), a masthead (Atlas), the mode first (Scope), a text row
        (Swiss, terminals). The capture bar joins the row when `one`."""
        look = self.style_name()
        wide, merged = HEADER_ORDER.get(look, HEADER_ORDER[""])
        hl = self.header.layout()
        for i in reversed(range(hl.count())):
            hl.takeAt(i)
        bar = getattr(self, "capture_bar", None)
        toks = (merged if one else wide).split()
        self._hdr_tokens = set(toks)
        for tok in toks:
            if tok == "*":
                hl.addStretch(1)
            elif tok == "sub":
                hl.addWidget(self.hdr_subtitle, 100)      # its own width first (capped in _fit_header), the rest is the gap
            elif tok == "bar":
                if bar is not None and one:
                    bar.setParent(self.header)
                    hl.addWidget(bar, 1)
            else:
                hl.addWidget(self.hw[tok])
        for tok, w in (("sub", self.hdr_subtitle), ("key", self.search_key)):
            if tok not in self._hdr_tokens:
                w.hide()
        self.header.setProperty("rowForm", "one" if one else "two")
        if bar is not None and not one and self.root_layout.indexOf(bar) < 0:
            self.root_layout.insertWidget(
                self.root_layout.indexOf(self.header_strip) + 1, bar)
        self._header_form = (look, one)

    def _arrange_capture(self):
        """Capture cluster order: Studio / Sleek / Signal lead with the
        transport (Start, Stop); the others with the network card."""
        look = self.style_name()
        lead_run = bool(look)      # every Modern look: Start / Stop first, at one x in both modes
        order = ([self.run_group, self.card_group, self.filter_group]
                 if lead_run else
                 [self.card_group, self.filter_group, self.run_group])
        lay = self.cap_flow
        if [it.widget() for it in lay._items] == order:
            return
        lay._items.clear()
        for g in order:
            lay.addWidget(g)
        lay.invalidate()

    def _seat_run(self, rail):
        """Swiss: Start and Stop are full-width blocks at the top of the
        rail; everywhere else they sit in the capture bar."""
        if rail == getattr(self, "_run_in_rail", False):
            return
        self._run_in_rail = rail
        for b in (self.start_btn, self.stop_btn):
            b.setParent(None)
        if rail:
            if not hasattr(self, "rail_run"):
                self.rail_run = QtWidgets.QWidget()
                self.rail_run.setObjectName("railRun")
                rl = QtWidgets.QVBoxLayout(self.rail_run)
                rl.setContentsMargins(0, 0, 0, 12)
                rl.setSpacing(8)
                self.rail_run.setFixedHeight(40 * 2 + 8 + 12)
            rl = self.rail_run.layout()
            rl.addWidget(self.start_btn)
            rl.addWidget(self.stop_btn)
            self.run_group.hide()
        else:
            gl = self.run_group.layout()
            gl.addWidget(self.start_btn)
            gl.addWidget(self.stop_btn)
            self.run_group.show()
            if hasattr(self, "rail_run"):
                self.rail_run.hide()
                self.rail_run.setParent(None)
        for b in (self.start_btn, self.stop_btn):
            b.show()

    def _terminal_labels(self):
        """Root / Phosphor, Advanced: the buttons are bracketed words, the
        mode is `[beginner] advanced`. Beginner: plain words (the terminal
        character stays in the type and the layout, not in shell syntax),
        the mode by its filled pill."""
        term = self.style_name() in ("Root", "Phosphor") and \
            not self.beginner_mode
        for b, text in ((self.start_btn, T(mw.tr("btn_start"))),
                        (self.stop_btn, T(mw.tr("btn_stop"))),
                        (self.more_btn, T("More views") + (" \u25be" if self.style_name() in ("Root", "Phosphor") else ""))):     # they hide the menu arrow
            b.setText(f"[ {text} ]" if term else text)
        for b in (self.btn_beginner, self.btn_advanced):
            name = T("Beginner") if b is self.btn_beginner else T("Advanced")
            name = name.lower() if term else name
            b.setText(f"[{name}]" if term and b.isChecked() else name)
            # room for the widest form (bold, bracketed), so the switch is
            # the same size, and so in the same place, in both modes
            b.ensurePolished()
            f = b.font()
            f.setBold(True)
            word = name if name[:1].isupper() else name.capitalize()
            fm = QtGui.QFontMetrics(f)
            b.setFixedWidth(max(fm.horizontalAdvance(f"[{word}]"),
                                fm.horizontalAdvance(f"[{word.lower()}]")) + 34)
        if self.style_name() == "Root":
            self.hdr_title.setText(
                "root@miniwireshark:~#" if term else
                split_emoji(str(mw.tr("app_title")))[1])

    def _build_state_line(self):
        """The data state, at the left of the status bar: lead words and
        its one action always show; the explanation is the tooltip and the
        accessible description (never hidden from a screen reader)."""
        f = QtWidgets.QFrame()
        f.setObjectName("stateLine")
        lay = QtWidgets.QHBoxLayout(f)
        lay.setContentsMargins(8, 0, 2, 0)
        lay.setSpacing(6)
        self.state_dot = QtWidgets.QLabel()
        self.state_dot.setObjectName("stateDot")
        self.state_dot.setFixedSize(8, 8)
        self.state_lead = QtWidgets.QLabel()
        self.state_lead.setObjectName("stateLead")
        self.state_text = QtWidgets.QLabel()
        self.state_text.setObjectName("stateText")
        self.state_text.hide()              # its words are the tooltip
        self.state_btn = QtWidgets.QPushButton()
        self.state_btn.setObjectName("stateButton")
        self.state_btn.setFlat(True)
        self.state_btn.setCursor(Qt.PointingHandCursor)
        self.state_btn.clicked.connect(self._state_action)
        lay.addWidget(self.state_dot)
        lay.addWidget(self.state_lead)
        lay.addWidget(self.state_btn)
        self.state_line = f
        return f

    def _sep(self):
        sep = QtWidgets.QFrame()
        sep.setObjectName("clusterSep")
        sep.setFixedSize(1, 20)
        return sep

    def _build_capture_bar(self):
        bar = QtWidgets.QFrame()
        bar.setObjectName("captureBar")
        outer = QtWidgets.QHBoxLayout(bar)
        outer.setContentsMargins(16, 6, 16, 6)
        outer.setSpacing(24)
        self._build_state_line()          # lives in the status bar (SH-08)
        left = QtWidgets.QWidget()
        lay = FlowLayout(left, spacing=8)     # wraps whole groups at 1024
        outer.addWidget(left, 1)
        self._cap_groups, self.cap_flow, self.cap_left = [], lay, left

        def group(*widgets):
            g = QtWidgets.QWidget()
            gl = QtWidgets.QHBoxLayout(g)
            gl.setContentsMargins(0, 0, 0, 0)
            gl.setSpacing(6)
            for w in widgets:
                gl.addWidget(w)
            lay.addWidget(g)
            self._cap_groups.append(g)
            return g
        card_lbl = QtWidgets.QLabel(T("Network card:"))
        self.iface_box = QtWidgets.QComboBox()
        self.iface_box.setObjectName("ifaceBox")
        self.iface_box.setMinimumWidth(160)
        # the real value, never the field's own label echoed back: the
        # card is picked when watching starts (a live list needs the
        # capture engine)
        self.iface_box.addItem(T("Chosen automatically"))
        self.iface_box.setToolTip(T(
            "The network card is picked when you start watching."))

        self.adapters_btn = QtWidgets.QToolButton(text="↻")
        self.adapters_btn.setToolTip(T("Refresh network cards"))
        self.adapters_btn.setAccessibleName(T("Refresh network cards"))
        self.adapters_btn.setFixedWidth(CONTROL_H)
        self.adapters_btn.setStyleSheet("padding:0;")
        self.adapters_btn.setMinimumHeight(24)
        self.card_group = group(card_lbl, self.iface_box, self.adapters_btn)
        self.card_lbl = card_lbl
        filt_lbl = QtWidgets.QLabel(T("Capture filter:"))
        self.cap_filter = QtWidgets.QLineEdit()
        self.cap_filter.setObjectName("capFilter")
        self.cap_filter.setFixedWidth(120)
        self.cap_filter.setToolTip(T(
            "Optional (advanced): only CAPTURE packets matching a BPF "
            "filter, e.g. “host 192.168.1.20”. Leave empty to see "
            "everything. For viewing, use the display filters on the "
            "Packets tab instead."))
        self.filter_group = group(filt_lbl, self.cap_filter)
        self.filt_lbl = filt_lbl
        self.iface_box.setAccessibleName(T("Network card"))
        self.cap_filter.setAccessibleName(T("Capture filter"))
        self.start_btn = QtWidgets.QPushButton(T(mw.tr("btn_start")))
        self.start_btn.setObjectName("primary")
        self.stop_btn = QtWidgets.QPushButton(T(mw.tr("btn_stop")))
        self.stop_btn.setObjectName("stop")
        self.start_btn.clicked.connect(self.start_capture)
        self.stop_btn.clicked.connect(self.stop_capture)
        self.run_group = group(self.start_btn, self.stop_btn)
        self.live_note = T("Watching live opens the classic window for now.")
        self.start_btn.setToolTip(self.live_note)   # said where it is asked
        self.export_btn = QtWidgets.QPushButton(
            T("Export ▾").replace("▾", "").strip())   # Qt draws the arrow
        self.session_btn = QtWidgets.QPushButton(T("Demo"))
        self.more_btn = QtWidgets.QPushButton(T("More views"))
        self.more_btn.setToolTip(T("The Advanced views, Export, Demo Mode, "
                                   "network card and capture filter"))
        self.export_menu = QtWidgets.QMenu(self)
        self.session_menu = QtWidgets.QMenu(self)
        self.more_menu = QtWidgets.QMenu(self)
        self._fill_session_menu()
        self.export_btn.setMenu(self.export_menu)
        self.session_btn.setMenu(self.session_menu)
        self.more_btn.setMenu(self.more_menu)
        self.session_box = QtWidgets.QWidget()
        sb = QtWidgets.QHBoxLayout(self.session_box)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.setSpacing(8)
        self.cap_sep = self._sep()
        sb.addWidget(self.cap_sep)
        sb.addWidget(self.export_btn)
        sb.addWidget(self.session_btn)
        sb.addWidget(self.more_btn)
        outer.addWidget(self.session_box, 0, Qt.AlignVCenter)
        self.capture_bar = bar
        return bar

    def _fill_session_menu(self):
        demo = self.ctl.data_mode == "demo"
        m = self.session_menu
        m.clear()
        a = m.addAction(T("Exit demo") if demo else T("Demo Mode"))
        a.triggered.connect(self.toggle_demo)
        # Beginner: everything developer-ish lives under ONE "More" menu
        mm = self.more_menu
        mm.clear()
        a = mm.addAction(T("Exit demo") if demo else T("Demo Mode"))
        a.triggered.connect(self.toggle_demo)
        for act in self.export_menu.actions():
            mm.addAction(act)
        has_export = bool(self.export_menu.actions())
        self.export_btn.setEnabled(has_export)       # D-DISABLED: visible,
        self.export_btn.setToolTip("" if has_export else NOT_YET_text())
        mm.addSeparator()
        for n in [n for n in mw.TAB_ORDER if n in ADVANCED_TABS and
                  n in getattr(self, "tabs", {})]:
            a = mm.addAction(T("%s (Advanced)") %
                             split_emoji(self.tab_label(n))[1])
            a.triggered.connect(lambda _c=False, name=n: self.goto(name))
        mm.addSeparator()
        a = mm.addAction(T("Network card and capture filter (Advanced)"))
        a.triggered.connect(lambda: self.set_beginner(False))

    def _build_status(self):
        s = QtWidgets.QFrame()
        s.setObjectName("statusBar")
        s.setFixedHeight(28)
        lay = QtWidgets.QHBoxLayout(s)
        lay.setContentsMargins(10, 0, 10, 0)
        lay.setSpacing(10)
        self.folio = QtWidgets.QLabel()
        self.folio.setObjectName("folio")
        self.msg_btn = QtWidgets.QToolButton(text=T("Messages"))
        self.msg_btn.setObjectName("statusButton")
        self.msg_btn.setToolTip(T("The last 50 messages"))
        self.messages, self.unread = [], 0
        self.msg_menu = QtWidgets.QMenu(self)
        self.msg_btn.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.msg_btn.setMenu(self.msg_menu)
        self.msg_menu.aboutToShow.connect(self._show_messages)
        self.status_text = WordElidedLabel()
        self.status_text.setObjectName("statusText")
        self.status_text.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                                       QtWidgets.QSizePolicy.Preferred)
        self.job_text = QtWidgets.QLabel()
        self.job_text.setObjectName("statusJob")
        self.job_text.hide()
        self.footer = QtWidgets.QLabel()
        self.footer.setObjectName("statusFooter")
        lay.addWidget(self.state_line)           # left: the state line
        lay.addWidget(self.folio)
        lay.addWidget(self.msg_btn)
        lay.addWidget(self.status_text, 1)       # centre: the last message
        self.insp_btn = QtWidgets.QToolButton()
        self.insp_btn.setObjectName("statusButton")
        self.insp_btn.setCheckable(True)
        self.insp_btn.setText(T("Details") + "  ›")
        self.insp_btn.setToolTip(T("Show or hide the Details panel: what "
                                   "MiniWireshark knows about the thing you "
                                   "picked, and how it knows (F2)"))
        self.insp_btn.setAccessibleName(T("Details"))
        self.insp_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.insp_btn.toggled.connect(self.toggle_inspector)
        self.key_hint = QtWidgets.QLabel()       # the list views' keys, in sight (usr-adv-22)
        self.key_hint.setObjectName("muted")
        lay.addWidget(self.job_text)
        lay.addWidget(self.key_hint)
        lay.addWidget(self.footer)
        lay.addWidget(self.insp_btn)             # right: Details
        self.status = s
        return s

    # ---- keys (the Tk window's, no new one but Ctrl+,) -------------------
    def _keys(self):
        def sc(seq, fn):
            a = QtGui.QShortcut(QtGui.QKeySequence(seq), self)
            a.setContext(Qt.WindowShortcut)
            a.activated.connect(fn)
            return a
        for i in range(len(mw.TAB_GROUPS)):
            sc(f"Ctrl+{i + 1}", lambda gi=i: self.select_group(gi))
        sc("Ctrl+Tab", lambda: self.cycle(1))
        sc("Ctrl+Shift+Tab", lambda: self.cycle(-1))
        sc("Ctrl+K", self.focus_search)
        sc("Ctrl+,", self.open_settings)
        sc("F1", lambda: self.btn_explain.toggle())
        sc("F2", lambda: self.toggle_inspector(not self.inspector_visible))
        sc("F6", lambda: self.cycle_region(1))
        sc("Shift+F6", lambda: self.cycle_region(-1))
        sc("Alt+Left", self.go_back)
        sc("Alt+Right", self.go_forward)

    def regions(self):
        """F6 regions, in order: the search box, the views list, the view,
        the Inspector, the status bar."""
        tab = self.tabs.get(self.current_name())
        out = [("search", self.search),
               ("tabs", self.nav.selected_button())]
        first = getattr(tab, "first_focus", lambda: None)() if tab else None
        out.append(("table", first or tab))
        if self.inspector_visible:
            out.append(("inspector", self.inspector.view))
        out.append(("status", self.msg_btn))
        return [(n, w) for n, w in out if w is not None]

    def region_of(self, w):
        for name, top in (("search", self.header), ("tabs", self.nav),
                          ("inspector", self.inspector),
                          ("status", self.status), ("table", self.stack)):
            p = w
            while p is not None:
                if p is top:
                    return name
                p = p.parentWidget()
        return ""

    def cycle_region(self, step):
        regs = self.regions()
        cur = self.region_of(QtWidgets.QApplication.focusWidget())
        names = [n for n, _w in regs]
        i = names.index(cur) if cur in names else -1
        self.focus_ring.keyboard = True        # F6 is the keyboard
        regs[(i + step) % len(regs)][1].setFocus(Qt.TabFocusReason)

    # ---- navigation ------------------------------------------------------
    def tab_label(self, name):
        cls = TAB_LABEL_KEYS.get(name)
        return T(mw.tr(cls)) if cls else name

    def visible_names(self):
        return [n for n in mw.TAB_ORDER
                if not (self.beginner_mode and n in ADVANCED_TABS)]

    def current_name(self):
        w = self.stack.currentWidget()
        return getattr(w, "name", "")

    def goto(self, name, arg=None, record=True):
        tab = self.tabs.get(name)
        if tab is None:
            return
        if name not in self.visible_names():
            self.set_beginner(False)
        prev = self.current_name()
        self.stack.setCurrentWidget(tab)
        for lv in tab.findChildren(QtWidgets.QListView):      # Legacy: lists end on a whole row
            if lv.property("rowSnap") is None:
                lv.setProperty("rowSnap", True); RowSnap(lv, self)
        for tv in tab.findChildren(QtWidgets.QTextEdit):      # text panels end between paragraphs
            if tv.property("textSnap") is None and tv.isReadOnly():
                tv.setProperty("textSnap", True); TextSnap(tv)
        if record and name != prev:
            del self._history[self._hpos + 1:]
            self._history.append(name)
            self._hpos = len(self._history) - 1
        if arg is not None and hasattr(tab, "set_arg"):
            tab.set_arg(arg)
        self.config.set("appearance.last_tab", name)
        built = time.monotonic()
        with gate():
            with contextlib.suppress(Exception):
                tab.refresh()
        built = time.monotonic() - built
        self.nav.sync()
        self.nav.reveal(name)
        self._sync_folio()
        self._sync_banner()        # the example-data note lives on the Dash
        if prev and prev != name and built < .1:      # a slow page is a hard cut: a veil would only sit on it
            self._fade_in(tab)      # last: a fade started before the page is built shows nothing while it builds

    def _blink(self):
        if self.style_name() == "Phosphor" and not reduced_motion() \
                and self.isVisible():
            self._cursor_on = not self._cursor_on
            self._sync_folio()

    def _motion_ok(self):
        """Transitions run only in Modern, never for Swiss (hard cuts), never
        when the person asked for no motion."""
        return bool(self.style_name()) and self.style_name() != "Swiss" \
            and self.isVisible() and not reduced_motion()

    FADE_FROM = 0.6

    def _fade_in(self, w, ms=120):
        """The new page fades in under a veil of the window's ground. Only
        the new page is ever drawn: an opacity effect on the page itself
        was blended over what the old page had left on the screen."""
        if not self._motion_ok():
            return
        self._veil(w, ms, "_fade_anim")

    def _veil(self, w, ms, slot):
        old = getattr(self, slot, None)
        with contextlib.suppress(RuntimeError, AttributeError):
            old.end()
        setattr(self, slot, PageVeil(w, self.shell_k["bg"], 1.0 - self.FADE_FROM, ms))

    def _cross_fade(self, before, ms=120):
        """A style change: the new look fades in the same way, so the
        switch is not a flash (and never two looks at once)."""
        if before and self._motion_ok():
            self._veil(self.centralWidget(), ms, "_xfade_anim")

    def transitions_running(self):
        """True while a page fade or a style cross-fade is on screen (a
        grab then shows a mix of two frames)."""
        for name in ("_fade_anim", "_xfade_anim"):
            a = getattr(self, name, None)
            try:
                if a is not None and a.isVisible():      # until it is gone
                    return True
            except RuntimeError:            # deleted when it stopped
                setattr(self, name, None)
        return False

    def can_back(self):
        return self._hpos > 0

    def can_forward(self):
        return 0 <= self._hpos < len(self._history) - 1

    def go_back(self):
        if self.can_back():
            self._hpos -= 1
            self.goto(self._history[self._hpos], record=False)

    def go_forward(self):
        if self.can_forward():
            self._hpos += 1
            self.goto(self._history[self._hpos], record=False)

    def select_group(self, gi):
        names = [n for n in mw.TAB_GROUPS[gi][1] if n in
                 self.visible_names()]
        if not names:
            return
        cur = self.current_name()
        if cur in names:            # again: the next view of the group
            names = names[names.index(cur) + 1:] + names[:names.index(cur)
                                                         + 1]
        self.goto(names[0])

    def cycle(self, step):
        order = self.visible_names()
        cur = self.current_name()
        i = order.index(cur) if cur in order else -1
        self.goto(order[(i + step) % len(order)])

    def _place_nav(self):
        """The style's own form (MODERN_NAV); a bar that does not fit in
        one row becomes the column at the left (no name is ever cut)."""
        kind, mark = nav_form(self.style_name())
        if not self.modern_on():          # Classic: UX Old is Tk's strip
            kind = "wrap" if self.config.get("appearance.ux", "Old") == \
                "Old" else "side"
            mark = ""
        names = self.visible_names()
        self.nav.set_form(kind, mark, names)
        self._repolish(self.nav)
        if kind == "tmux" and self.beginner_mode:      # its own row: the 34 px
            self.nav.layout().setContentsMargins(4, 0, 4, 0)     # keys fill it
        extra = self._column_extra()          # the bar lives in the column
        room = self.width() - (2 * (page_margin(self.width()) + extra)
                               if extra else 8)
        if extra and not self.style_name():
            room += extra
        if kind not in ("side", "wrap"):
            # one measuring rule for every bar: as built; without icons;
            # without captions (the dividers stay); 8 px each side; only
            # then the two rows (design §4: the groups, then the shown
            # group's views, on one row when that fits)
            flat = [dict(icons=False, captions=False, tight=True, bare=True)] \
                if self.beginner_mode and self.style_name() in ("Root", "Phosphor") else []
            for form in (dict(icons=False), dict(icons=False, captions=False),
                         dict(icons=False, captions=False, tight=True), *flat,
                         dict(rows=2, joined=True), dict(rows=2)):
                if self.nav.need_width() <= room:
                    break
                self.nav.set_form(kind, mark, names, **form)
                self._repolish(self.nav)
        self.status.layout().removeWidget(self.nav)
        self.root_layout.removeWidget(self.nav)
        self.body_layout.removeWidget(self.nav)
        line = False
        if kind == "side":
            self.body_layout.insertWidget(0, self.nav)
        elif kind == "tmux" and self.width() >= 1200 and \
                not self.beginner_mode and \
                self.nav.need_width() <= self.width() - 2 * (      # the status bar keeps the page column's edges (M-182)
                    page_margin(self.width()) + extra if extra else 10) - sum(
                    (it.widget().sizeHint().width() + 8)
                    for it in (self.status.layout().itemAt(i) for i in range(
                        self.status.layout().count()))
                    if it.widget() is not None and it.widget() is not
                    self.nav and it.widget() is not self.status_text):
            # ONE bottom line: the window list, then the status words
            # (when the list fits beside them: longer words in another
            # language take the line above the status bar instead)
            self.status.layout().insertWidget(0, self.nav, 1)
            line = True
        elif kind == "tmux":            # above the status bar
            self.root_layout.insertWidget(
                self.root_layout.indexOf(self.status), self.nav)
        else:
            self.root_layout.insertWidget(
                self.root_layout.indexOf(self.body), self.nav)
        self.nav_kind_now = kind
        self.status_text.setVisible(not line)
        self.nav.setProperty("inStatus", line)
        self.nav.setSizePolicy(
            QtWidgets.QSizePolicy.Preferred if kind == "side" or line else
            QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.nav.setProperty("navKind", kind)
        self._repolish(self.nav)
        self._chrome_column()

    INSPECTOR_W = 320            # docked width (design decision §6)

    def _size_inspector(self):
        total = sum(self.split.sizes()) or self.split.width()
        if total > 0 and self.inspector_visible:
            w = self.INSPECTOR_W if self.width() >= 1280 else 280
            self.split.setSizes([max(200, total - w), w])

    _chrome_level = -1       # -1: header, then the control row under it
    SEARCH_MIN = 150         # the search field in the one row

    def _place_chrome(self):
        """Modern. Beginner: ONE row (brand, Start/Stop, Search, What's
        this?, the mode, Settings, More). Advanced: the header row and the
        capture row under it, in three clusters (capture | session | view).
        When the row does not fit, in this order: "Help / About" says
        "Help", then Help and Settings go into "Menu", then "What's this?" (both named there); the product name,
        Start/Stop, Search, the mode control and the state line are never
        dropped. Legacy keeps its own two rows."""
        if not hasattr(self, "capture_bar"):
            return
        one = self._merged_row()
        self._chrome_level = 0
        for one in ((True, False) if one else (False,)):
            for level in range(3 if one else 5):      # "What's this?" takes a second row before it folds
                self._chrome_level = level
                self._fit_header()
                self._fit_controls()
                if self._row_min(one) <= self.width():
                    break
            else:      # even the tightest row does not fit (wide mono type, a
                continue      # long language): the controls take their own row, and
            break             # the header row is measured again: name and doors back
        self._seat_capture_bar(one)
        self._chrome_column()

    def _merged_row(self):
        """Beginner puts the capture controls in the brand row where the
        style is a terminal command line or Swiss; elsewhere the header
        keeps Advanced's two rows, so Start and Stop stay where they were."""
        if not (self.modern_on() and self.beginner_mode):
            return False
        return self.style_name() in ("Root", "Phosphor", "Swiss")

    def _row_min(self, one):
        """What the header row really needs (its layout's own minimum, with
        the capture bar inside it when `one`), never less than the sum of
        the shown parts."""
        self._seat_capture_bar(one)
        hl = self.header.layout()
        hl.invalidate()
        hl.activate()
        return max(hl.minimumSize().width(), self._one_row_need(one))

    def _search_need(self):
        """What the header keeps for Search: its whole hint from 1280 up (see _fit_placeholder), else SEARCH_MIN."""
        if self.width() < 1280:
            return self.SEARCH_MIN
        self.search.ensurePolished()
        return self.search.fontMetrics().horizontalAdvance(T("Search devices, sites, alerts")) + 52

    def _bar_gap(self, one):
        """Between the capture controls and Export; the one row under 1600 px has no air to spare."""
        return 8 if one and self.width() < 1600 else 24

    def _one_row_need(self, one=True):
        """The width of the header (and, in the one row, the controls),
        every shown name whole."""
        self.iface_box.setMinimumWidth(140)
        for g in self._cap_groups:
            g.layout().invalidate()
        self.cap_flow.invalidate()
        hl = self.header.layout()
        ws = []
        for i in range(hl.count()):
            w = hl.itemAt(i).widget()
            if w is None or w is self.capture_bar or w.isHidden() or \
                    w is self.hdr_subtitle:
                continue
            w.ensurePolished()
            ws.append(self._search_need() if w is self.search else
                      w.sizeHint().width())
        if one:
            self.session_box.ensurePolished()
            ws.append(self.session_box.sizeHint().width())
            ws.append(self.cap_flow.line_width() + self._bar_gap(one))
        m = hl.contentsMargins()
        return sum(ws) + (len(ws) - 1) * hl.spacing() + m.left() + m.right()

    def _seat_capture_bar(self, one):
        """Put the capture controls in the header's row (one) or in their
        own row under it."""
        hl = self.header.layout()
        bar = self.capture_bar
        inside = hl.indexOf(bar) >= 0
        self._arrange_capture()
        self.cap_left.setMinimumWidth(self.cap_flow.line_width() if one
                                      else 0)
        # one width per width class: it never breathes as the row changes
        self.search.setFixedWidth(self.SEARCH_MIN if self.width() < 1280 else
                                  220 if self.width() < 1600 else 260)
        self.iface_box.setMinimumWidth(140 if one else 120 if self.width() < 1000 else 160)
        # in the row the bar never holds the window wide: a narrower
        # window puts it back under the header instead (resizeEvent)
        # (its own parts keep their width, the Search field gives way: its
        # floor is SEARCH_MIN, and _place_chrome counted exactly that)
        if one:
            self.session_box.ensurePolished()
            bar.setMinimumWidth(self.cap_flow.line_width() + self._bar_gap(one) +
                                self.session_box.sizeHint().width() + 8)
        else:
            bar.setMinimumWidth(0)
        outer = bar.layout()
        outer.setAlignment(self.session_box, Qt.AlignVCenter)
        small = not one and self.width() < 1000      # 880x560: the air between the groups gives way before the filter wraps
        outer.setSpacing(8 if small else self._bar_gap(one))
        if small:      # where a wide mono face still wraps (Root, Phosphor), Export and Demo stand on the second row's line
            outer.setAlignment(self.session_box, Qt.AlignBottom)
        if not one:
            outer.setContentsMargins(*((8, 6, 8, 6) if small else (16, 6, 16, 6)))
        row_margins = (4, 0, 4, 0) if one else (8, 6, 8, 6) if small else (16, 6, 16, 6)
        self.header.layout().setContentsMargins(
            *(((8, 8, 8 if self.width() < 1000 else 16, 8) if self.width() < 1600 else (12, 8, 16, 8)) if one else (16, 8, 16, 8)))      # one right edge in both rows: the mode switch never moves when pressed
        if one == inside and getattr(self, "_header_form", None) == \
                (self.style_name(), one):
            self._show_tagline(one)
            return
        self.root_layout.removeWidget(bar)
        self._arrange_header(one)
        self._show_tagline(one)
        bar.layout().setContentsMargins(*row_margins)
        bar.setProperty("inHeader", one)
        self._repolish(bar)
        for c in bar.findChildren(QtWidgets.QWidget):   # `[inHeader] Child`
            self._repolish(c)                             # rules follow it

    def _fit_controls(self):
        """Beginner keeps the essentials in view (Start/Stop, Search,
        Explain, the mode, Settings, the state line) and puts the rest
        under "More"; Advanced shows them inline. A narrow window shortens the
        field labels (the full words stay the accessible names)."""
        if not hasattr(self, "card_lbl"):
            return
        beg = self.beginner_mode            # Legacy too: a beginner is asked for no network card or capture filter
        for w in (self.card_group, self.filter_group, self.export_btn,
                  self.session_btn):
            w.setVisible(not beg)
        self.more_btn.setVisible(beg)
        sp = self.btn_help.sizePolicy()      # Beginner keeps Help's room: the search box does not move
        sp.setRetainSizeWhenHidden(beg and self._chrome_level < 2 and not self._merged_row())      # the one row has no room to spare
        self.btn_help.setSizePolicy(sp)
        self.btn_help.setVisible(not beg and self._chrome_level < 2)
        self.cap_sep.setVisible(not beg)
        if self.width() < 1366:      # the key hint of a wider window never squeezes the demo line after a resize (sizes-R4-10)
            self.key_hint.setVisible(False)
        wide = self.width() >= 1280 and self._chrome_level < 1
        # a narrow row keeps a noun on each box ("Chosen automatically" and
        # "e.g. port 443" alone say nothing about what they set)
        for lbl, full, short in ((self.card_lbl, "Network card:", "Card:"),
                                 (self.filt_lbl, "Capture filter:",
                                  "Filter:")):
            lbl.setText(T(full if wide else short))
            lbl.setVisible(True)
        # Legacy at 1024 in French: the long "Start" word needs the room, or it drops to a row of its own and costs the page one
        # and in the smallest windows of every look (880x560 is 1366x768 at 150 %): the filter must not take a row of its own
        tight = self.width() < 1000 or not self.style_name() and self.width() < 1100 and mw.CURRENT_LOCALE != "en"
        self.cap_filter.setFixedWidth(240 if wide else (72 if self.width() < 1000 else 96) if tight else 120)      # a filter expression needs room to be read
        self._fit_capture_hints()
        QtCore.QTimer.singleShot(0, self._fit_capture_hints)      # again in the look's own face
        most = 120 if self.width() < 1000 else 150
        if tight:      # never a cut choice: room for the one shown ("Automatiqu" at 880, sizes-R5-06)
            self.iface_box.ensurePolished()
            said = T("Automatic") if self.iface_box.currentIndex() == 0 else self.iface_box.currentText()
            most = max(most, self.iface_box.fontMetrics().horizontalAdvance(said) + 48)
        self.iface_box.setMaximumWidth(most if tight else 16777215)
        self.cap_flow._sp = 3 if self.width() < 1000 else 8      # the smallest window: the air gives way before the filter wraps
        lead = getattr(self, "_lead", "")
        self.state_lead.setText(lead)

    def _fit_capture_hints(self):
        """The capture filter's example whole or the bare example, never a cut one ("p. ex. port 4…" at 1024)."""
        f = self.cap_filter
        f.ensurePolished()
        opt = QtWidgets.QStyleOptionFrame()
        f.initStyleOption(opt)
        inside = f.style().subElementRect(QtWidgets.QStyle.SE_LineEditContents, opt, f).width()
        inside -= f.textMargins().left() + f.textMargins().right() + 6      # the cursor's own margin
        full = T("e.g. port 443")
        said = full if f.fontMetrics().horizontalAdvance(full) <= inside else "port 443"
        f.setPlaceholderText(said)
        short_by = f.fontMetrics().horizontalAdvance(said) - inside      # the narrowest window: the box grows to its example, never "port 4…" (sizes-R4-11)
        if short_by > 0:
            f.setFixedWidth(f.width() + int(short_by) + 2)
        box = self.iface_box                      # the default card's words whole too (Classic at 1024 in French)
        box.ensurePolished()
        full = T("Chosen automatically")
        room = min(box.maximumWidth(), max(box.width(), box.minimumWidth())) - 44      # the frame and the chevron
        box.setItemText(0, full if box.fontMetrics().horizontalAdvance(full) <= room else T("Automatic"))

    def _show_tagline(self, one):
        """Asked again once the row's parts are arranged: after Beginner's
        one row, the old list of parts had left the tagline hidden."""
        self.hdr_subtitle.setVisible(self.width() >= 1100 and not one and
                                     "sub" in getattr(self, "_hdr_tokens", {"sub"}))

    def _fit_header(self):
        """Narrow window: the key hints leave the header buttons (they stay
        in the tooltips), so nothing is cut."""
        one = self._merged_row()                        # the one row
        wide = self.width() >= 1180 and bool(self.style_name())  # Tk: none
        self.search_key.setVisible(False)       # Ctrl+K stays in the tooltip
        self._show_tagline(one)
        self.hdr_title.setVisible(True)      # ruled (sizes-R5-01, uns-C-R5-02): the product name is never hidden
        sk = self.shortcut_text("settings") or "Ctrl+,"
        legacy = not self.style_name()      # Tk's own words there
        help_t = T(str(mw.tr("btn_help")))
        if not legacy:
            help_t = split_emoji(help_t)[1]
        self.btn_explain.setText(T("What's this?"))   # one help door with its words, in Legacy too
        self.btn_explain.setAccessibleName(T("Explain inline on / off"))
        self.search_lbl.setVisible(False)       # the field's own hint says Search: never twice
        self.hdr_subtitle.setMaximumWidth(self.hdr_subtitle.fontMetrics().horizontalAdvance(self.hdr_subtitle.text()) + 6)
        if getattr(self, "nav", None) is not None:
            self.nav.back.setText("◂" if legacy else "◀")
            self.nav.fwd.setText("▸" if legacy else "▶")
        set_t = split_emoji(T(mw.tr("btn_settings")))[1]
        k = getattr(self, "shell_k", None)
        icons = False
        ov = self._chrome_level >= 2 and bool(self.style_name())
        self.btn_overflow.setVisible(ov)
        # "What's this?" folds before anything that names the app or runs it does
        keep_help = self._chrome_level < 3
        self.btn_explain.setVisible(not ov or keep_help)
        self.btn_settings.setVisible(not ov)
        self.overflow_menu.clear()
        self.overflow_menu.addAction(help_t,
                                     self.open_help)
        if not keep_help:
            ex = self.overflow_menu.addAction(T("What's this?"))
            ex.setCheckable(True)
            ex.setChecked(self.explain_on())
            ex.toggled.connect(self.btn_explain.setChecked)
        self.overflow_menu.addAction(set_t, self.open_settings)
        short_help = T("Help") if self._chrome_level == 1 and not legacy else help_t      # hal-A-R4-03: two doors stay, one word shorter
        for b, text, icon in ((self.btn_help, short_help, "help"),
                              (self.btn_settings, set_t, "settings")):
            ic = pack_icon(icon, k["fg"], 18) if icons else None
            b.setText("" if ic is not None else text)
            b.setIcon(ic if ic is not None else QtGui.QIcon())
            b.setAccessibleName(text)
        self.btn_help.setToolTip(help_t if self.btn_help.text() == "" else
                                 "")
        self.btn_settings.setToolTip(f"{T(mw.tr('btn_settings'))} ({sk})")
        self.search.setToolTip(self.search.toolTip().split("\n")[0] +
                               ("" if wide else "\n(Ctrl+K)"))
        QtCore.QTimer.singleShot(0, self._fit_placeholder)

    def focus_view(self):
        """Start: no control holds the focus, so nothing draws a ring or a
        field edge before the user acts (a ring is for the keyboard: Tab
        or F6 moves to the view's first control, see first_focus)."""
        w = QtWidgets.QApplication.focusWidget()
        if w is not None and self.isAncestorOf(w):
            w.clearFocus()

    def eventFilter(self, obj, ev):
        if obj is getattr(self, "search", None) and ev.type() == QtCore.QEvent.Resize:
            QtCore.QTimer.singleShot(0, self._fit_placeholder)
        return super().eventFilter(obj, ev)

    def _fit_placeholder(self):
        """The whole hint or the short one, never a cut one."""
        full = T("Search devices, sites, alerts")
        need = self.search.fontMetrics().horizontalAdvance(full) + 52
        wide = self.width() >= 1280      # a window with room gives every look and mode the same, whole hint
        self.search.setMaximumWidth(max(260, need) if wide else 260)
        self.search.setMinimumWidth(need if wide else 100)
        if self.search.width() < need and wide:
            QtCore.QTimer.singleShot(0, self._fit_placeholder)      # the layout has not moved yet
            return
        if not getattr(self, "_hint_watch", False):      # a field resized later asks again: never a cut hint left over
            self._hint_watch = True
            self.search.installEventFilter(self)
        room = self.search.width() - 48           # icon, clear button
        self.search.setPlaceholderText(
            full if self.search.fontMetrics().horizontalAdvance(full) <= room
            else T("Search"))

    def tab_chain(self):
        """The widgets Tab walks, in the order they are seen: the header and
        the Start / Stop row (by row, then left to right), the view tabs, the
        page, the status bar. (The parts are moved between rows and columns
        after they are built, so Qt's own chain went status bar, page, tabs.)"""
        chain, w = [], self.nextInFocusChain()
        while w is not None and w is not self:
            if w.focusPolicy() & Qt.TabFocus and w.isEnabled() and \
                    w.isVisibleTo(self) and w.focusProxy() is None and \
                    self.isAncestorOf(w):
                chain.append(w)
            w = w.nextInFocusChain()
        rail = getattr(self, "rail_run", None)
        status = self.state_line.parentWidget()

        def key(w_):
            if rail is not None and rail.isAncestorOf(w_) or \
                    self.header.isAncestorOf(w_) or \
                    self.capture_bar.isAncestorOf(w_):
                at = w_.mapTo(self, QtCore.QPoint(0, w_.height() // 2))
                return (0, at.y() // 40, at.x())
            if self.nav.isAncestorOf(w_):
                return (1, 0, 0)
            if status is not None and status.isAncestorOf(w_):
                return (3, 0, 0)
            return (2, 0, 0)          # the page keeps its own order
        return sorted(chain, key=key)

    def focusNextPrevChild(self, forward):
        now = QtWidgets.QApplication.focusWidget()
        chain = self.tab_chain()
        if now not in chain:
            return super().focusNextPrevChild(forward)
        nxt = chain[(chain.index(now) + (1 if forward else -1)) % len(chain)]
        nxt.setFocus(Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
        return True

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place_chrome()
        self._place_busy()
        self.crt.sync()
        self._apply_margins()
        if hasattr(self, "banner_wrap") and self.banner_wrap.isVisible():
            self._place_banner()
        QtCore.QTimer.singleShot(0, self._size_inspector)
        QtCore.QTimer.singleShot(0, self._fit_footer)
        QtCore.QTimer.singleShot(0, self._settle_layouts)     # the page's nested layouts, before the next paint (sizes-24)
        want = mw.MODERN_NAV.get(self.style_name(), ("side", ""))[0]
        if want != "side" and getattr(self, "_placed_w", 0) != self.width():
            self._placed_w = self.width()
            if self.isVisible() and not getattr(self, "_placing_nav", False):     # in this event, painting off:
                self._placing_nav = True                                         # no frame with an empty tab row
                self.setUpdatesEnabled(False)
                try:
                    self._place_nav()
                finally:
                    self.setUpdatesEnabled(True)
                    self._placing_nav = False
            QtCore.QTimer.singleShot(0, self._place_nav)     # again once the layout has settled
        elif want == "side" and self.modern_on() and \
                getattr(self, "_placed_short", None) != (self.height() <= 800, self.height() < 680, self.height() < 600):
            self._placed_short = (self.height() <= 800, self.height() < 680, self.height() < 600)   # the rail's rows
            QtCore.QTimer.singleShot(0, self._place_nav)

    def lay_out_now(self):
        """The header, the tabs and every row placed at this size now, not on a later turn of the event loop: a first
        frame painted before that showed the tabs' words piled at the top left, over the header."""
        self.ensurePolished()
        for w in self.findChildren(QtWidgets.QWidget):
            w.ensurePolished()
        self._place_chrome()
        self._apply_margins()
        self._place_nav()
        for _ in range(4):      # outermost first: each pass gives the next level its size
            for w in (self, *self.findChildren(QtWidgets.QWidget)):
                lay = w.layout()
                if lay is not None:
                    lay.activate()
        self._settle_layouts()

    def _settle_layouts(self):
        for _ in range(3):              # each pass lays out one more level
            QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.LayoutRequest)

    def _apply_margins(self):
        """The body's side margins and gutter for this width and look; also
        run after a look change (a stale 80 px column from the last look
        left a darker strip beside Legacy's map)."""
        pm = page_margin(self.width())      # one grid: 24 px, 16 below 1100
        look = self.style_name()
        extra = self._column_extra()
        m = self.body_layout.contentsMargins()
        if (m.left(), m.right()) != (pm + extra, pm + extra):
            self.body_layout.setContentsMargins(pm + extra, m.top(),
                                                pm + extra, m.bottom())
        gut = 24 if look == "Swiss" else 8          # Swiss: 24 px gutters
        if self.body_layout.spacing() != gut:
            self.body_layout.setSpacing(gut)
        self._chrome_column()

    COLUMN_W = 1600              # one column for every Modern look without a rail

    def _column_extra(self):
        """The margin, past the page's own, that centres a column of
        COLUMN_W in a wide window (none beside Swiss's rail)."""
        if self.style_name() == "Swiss":
            return 0
        pm = page_margin(self.width())
        return max(0, (self.width() - 2 * pm - self.COLUMN_W) // 2)

    def _chrome_column(self):
        """In a wide window the header, the capture row, the view names and
        the status bar keep the page's left and right edge (their grounds
        stay full width): Start, the title and the list share one line."""
        if not hasattr(self, "capture_bar") or \
                getattr(self, "nav", None) is None:
            return
        extra = self._column_extra()
        edge = page_margin(self.width()) + extra if extra else 0
        hl = self.header.layout()
        side = 16
        if self.capture_bar.property("inHeader") is True:      # the one row was measured with 8 px at its ends: 16 only where they
            m = hl.contentsMargins()                           # fit, or "More views" runs under the search field (fr, Phosphor)
            if max(hl.minimumSize().width() - m.left() - m.right(), self._one_row_need(True) - m.left() - m.right()) + 32 > self.width():
                side = 8
        parts = [(hl, side, 0), (self.status.layout(), 10, 0),
                 (self.nav.layout(), 4, 4)]
        if self.capture_bar.property("inHeader") is not True:
            parts.append((self.capture_bar.layout(), 16, 0))
        for lay, usual, inset in parts:       # inset: the item's own padding
            if lay is None or (lay is self.nav.layout() and
                               getattr(self, "nav_kind_now", "") == "side"):
                continue
            x = edge - inset if edge else usual
            x2 = x      # the view names keep the column too (Legacy's wrap onto a second row inside it)
            m = lay.contentsMargins()
            if (m.left(), m.right()) != (x, x2):
                lay.setContentsMargins(x, m.top(), x2, m.bottom())

    # ---- the view mode, explain, Inspector -------------------------------
    def _on_view_mode(self, btn):
        self.set_beginner(btn is self.btn_beginner)
        self._terminal_labels()

    def set_beginner(self, on):
        self.beginner_mode = bool(on)
        self.config.set("appearance.beginner_mode", self.beginner_mode)
        (self.btn_beginner if on else self.btn_advanced).setChecked(True)
        self._terminal_labels()
        eng = load_style_engine()
        if eng is not None:           # the engine words its pages for the mode at once, not at the next style change
            eng.STATE["beginner"] = self.beginner_mode
            dv = self.tabs.get("dash")
            if dv is not None and hasattr(dv, "on_style") and not isinstance(dv, PendingTab):
                dv.on_style()
        if self.current_name() not in self.visible_names():
            self.goto("dash")
        self._place_chrome()        # Beginner: the essentials + "More"
        self._sync_banner()
        self._place_nav()
        self._sync_msgs()
        QtCore.QTimer.singleShot(0, self._unfocus_search)

    def set_explain(self, on):
        self.config.set("appearance.explain_inline", bool(on))
        self.inspector.refresh()

    def say(self, text):
        """One line in the status bar and in the Messages list (the last
        50); unread ones show a dot and a count on the button."""
        self.status_text.setText(text)
        if not text:
            return
        self.messages.append((time.strftime("%H:%M:%S"), text,
                              self.ctl.data_mode == "demo"))
        del self.messages[:-50]
        self.unread += 1
        self._sync_msgs()

    def _status_words(self):
        """The bottom bar's two buttons in the style's voice: the tmux
        status line (Root), the function-key bar (Phosphor), words."""
        look = self.style_name()
        n = self.unread
        if look in ("Root", "Phosphor") and self.beginner_mode:      # no function keys for a beginner: the plain words
            return T("Messages") + (f"  {n}" if n else ""), T("Details")
        if look == "Root":
            return f"{T('msgs')}:{n}", "F2:" + T("Details").lower()
        if look == "Phosphor":
            return "F3 " + T("MSG") + (f" {n}" if n else ""), \
                "F2 " + T("Details").upper()
        return T("Messages") + (f"  {n}" if n else ""), \
            T("Details") + ("  ‹" if self.inspector_visible else "  ›")     # closed: points at the pane's side

    def _sync_msgs(self):
        n = self.unread
        self.msg_btn.setText(self._status_words()[0])
        self.insp_btn.setText(self._status_words()[1])
        self.msg_btn.setProperty("unread", bool(n))
        k = getattr(self, "shell_k", None)
        if n and k:
            dpr = self.devicePixelRatioF()        # crisp at 125 % to 200 %
            pm = QtGui.QPixmap(round(10 * dpr), round(10 * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            pt = QtGui.QPainter(pm)
            pt.setRenderHint(QtGui.QPainter.Antialiasing)
            pt.setBrush(QtGui.QColor(k["warn"]))
            pt.setPen(Qt.NoPen)
            pt.drawEllipse(1, 1, 8, 8)
            pt.end()
            self.msg_btn.setIcon(QtGui.QIcon(pm))
        else:
            self.msg_btn.setIcon(QtGui.QIcon())
        self.msg_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.msg_btn.setAccessibleName(
            T("Messages") + (f", {n} " + T("new") if n else ""))
        if not n:
            tip = T("No new messages. Click to read the earlier ones.")
        elif getattr(self, "ctl", None) is not None and not self.is_live():
            tip = T("%d notice(s) from before you stopped. Click to read them.") % n
        else:
            tip = T("%d new message(s). Click to read them.") % n
        self.msg_btn.setToolTip(tip)
        self._repolish(self.msg_btn)

    def _show_messages(self):
        self.msg_menu.clear()
        if not self.messages:
            self.msg_menu.addAction(T("No messages yet")).setEnabled(False)
        for ts, text, _demo in reversed(self.messages):
            self.msg_menu.addAction(f"{ts}  {text}").setEnabled(False)
        self.unread = 0
        self._sync_msgs()

    def toggle_inspector(self, show):
        self.inspector_visible = bool(show)
        self.inspector.setVisible(self.inspector_visible)
        if hasattr(self, "insp_btn"):
            self.insp_btn.blockSignals(True)
            self.insp_btn.setChecked(self.inspector_visible)
            self.insp_btn.setText(self._status_words()[1])
            self.insp_btn.blockSignals(False)
        if self.inspector_visible:
            QtCore.QTimer.singleShot(0, self._size_inspector)

    def focus_search(self):
        self.search.setFocus(Qt.ShortcutFocusReason)
        self.search.selectAll()

    @gated
    def run_search(self):
        q = self.search.text().strip()
        if not q:
            return
        m = self.model
        ql = q.lower()
        for dev in m.registry.visible_devices():
            if ql in (dev.display_name() or "").lower() or \
                    ql in (dev.ip or "") or ql in (dev.mac or "").lower():
                self.goto("devices")
                self.inspect("device", dev.key)
                return
        for dom in m.websites:
            if ql in dom:
                self.goto("websites")
                self.inspect("website", dom)
                return
        self.say(T("Nothing found for") + f" “{q}”")

    def open_help(self):
        self.goto("help")

    def open_settings(self):
        self.say(T(
            "Settings open in the Legacy window for now (Settings → "
            "Appearance → Mode: Legacy)."))

    # ---- capture ---------------------------------------------------------
    def start_capture(self):
        self.open_classic()

    def open_classic(self):
        """Start the classic window for this session (MW_NO_QT) and close
        this one: the way to a view or a dialog not moved yet."""
        env = QtCore.QProcessEnvironment.systemEnvironment()
        env.insert("MW_NO_QT", "1")
        proc = QtCore.QProcess()
        proc.setProcessEnvironment(env)
        proc.setProgram(sys.executable)
        proc.setArguments([os.path.abspath(mw.__file__)])
        ok, _pid = proc.startDetached()
        if ok:
            self.close()
        else:
            self.say(T("The classic window could not be started."))

    def stop_capture(self):
        if self.ctl.data_mode == "demo":
            self.ctl.stop_demo()
        elif self.ctl.data_mode == "live":
            self.ctl.stop_live()

    def toggle_demo(self):
        if self.ctl.data_mode == "demo":
            self.ctl.stop_demo()
            self.say(T("Demo Mode ended — all demo data was discarded."))
        else:
            self.ctl.start_demo()
            self.status_text.setText("")    # the state line says it
            first = "dash" if not isinstance(self.tabs.get("dash"),
                                             PendingTab) else "feed"
            self.goto(first)

    # ---- the state line, the folio --------------------------------------
    def sync_state(self):
        mode = self.ctl.data_mode
        data = mw.DATA_MODE_TEXT.get(mode)
        if mw.LEDGER.killed:
            lead, rest, btn = (T("Kill switch on"), T(
                "Nothing leaves this computer. MiniWireshark sends no "
                "discovery probes, health checks, name lookups, downloads "
                "or update checks. Watching continues."),
                T("Turn the kill switch off"))
        elif mode == "demo":
            # the whole sentence in both modes: a beginner is the one most
            # likely to take the sample devices for their own
            lead, rest, btn = (T("Demo data, not live traffic"), T(
                "Everything shown is simulated sample data."),
                T("Exit demo"))
        elif data:
            text = mw.calm_caps(T(data)) if hasattr(mw, "calm_caps") \
                else T(data)
            lead, _s, rest = text.partition(". ")
            lead = split_emoji(lead)[1].rstrip(".")
            btn = ""
        elif mode == "idle":
            lead, rest, btn = (T("Not watching"), T(
                "Click “Start watching” to watch your network, or try Demo "
                "Mode from the Demo menu."), "")
        else:
            lead, rest, btn = T("Watching"), "", ""
        self._lead = lead
        self.state_lead.setText(lead)
        self.state_text.setText(rest)
        tip = f"{lead}. {rest}".strip()
        self.state_line.setToolTip(tip)
        self.state_line.setAccessibleName(lead)
        self.state_line.setAccessibleDescription(rest)
        self.state_btn.setText(btn)
        self.state_btn.setVisible(bool(btn))
        self.state_line.setProperty("mode", "kill" if mw.LEDGER.killed
                                    else mode)
        self._repolish(self.state_line)
        self.state_dot.setProperty("mode", "kill" if mw.LEDGER.killed
                                   else mode)
        self._repolish(self.state_dot)
        if mode in ("live", "demo") and getattr(self, "_cap_mode",
                                                None) != mode:
            self._cap_t0 = time.time()      # a new run: a new count
        if mode in ("live", "demo"):
            self._cap_mode = mode
        elif hasattr(self, "_cap_mode"):
            del self._cap_mode
        demo = mode == "demo"
        self.start_btn.setEnabled(mode != "live")
        self.stop_btn.setEnabled(demo or mode == "live")
        self.stop_btn.setToolTip(T(
            "Stop the demo") if demo else T("Stop watching") if mode == "live"
            else T("Nothing to stop: not watching."))
        self._place_chrome()
        self._fill_session_menu()
        self._sync_banner()
        if hasattr(self, "folio"):
            self._sync_folio()

    def _state_action(self):
        if mw.LEDGER.killed:
            mw.LEDGER.killed = False
            self.config.set("privacy.kill_switch", False)
        elif self.ctl.data_mode == "demo":
            self.toggle_demo()
        self.sync_state()

    @staticmethod
    def _roman(n):
        out = ""
        for v, r in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
            while n >= v:
                out, n = out + r, n - v
        return out

    def _sync_folio(self):
        """The page head (the view's name, its folio and the one status mark)
        and the status bar's clock line for the terminal and instrument
        styles."""
        name = self.current_name()
        look = self.style_name()
        em, label = split_emoji(self.tab_label(name))
        vis = self.visible_names()
        n = list(mw.TAB_ORDER).index(name) + 1 \
            if name in mw.TAB_ORDER else 0       # stable in Beginner too
        now = time.strftime("%H:%M")
        head = self._heads.get(name)
        title = head[0] if head else label
        folio = self.view_folio(name)
        title = {"Fiber": title.lower(), "Blueprint": title.upper(),
                 "Phosphor": title if self.beginner_mode else title.lower() + "_"}.get(look, title)      # one case: the tab's
        st = self.overall_status()
        level = head[2] if head else st.level
        detail = head[1] if head else st.headline
        slug = label.lower().replace(" ", "-")
        up_s = int(time.time() - getattr(self, "_cap_t0", time.time()))
        detail_h = head[1] if head else self.overall_status().headline
        self.page_folio.setTextFormat(Qt.PlainText)
        if look == "Blueprint":       # title block: the sheet number only (no decorative scale / revision)
            folio = f"{T('Sheet')} {self._roman(n)}/{self._roman(len(vis))}" if not self.beginner_mode else ""
        elif look == "Fiber":         # no decorative "link up" dot: a title needs no status lamp
            folio = ""
        elif look == "Studio":        # the slate: only a real capture's time
            folio = (T("Watching for") + " {:02d}:{:02d}:{:02d}".format(
                up_s // 3600, up_s // 60 % 60, up_s % 60)) \
                if self.ctl.data_mode == "live" else ""
        if look == "Root" and not self.beginner_mode:   # prompt, command, comment, cursor
            title = "./" + slug
            detail_h = "# " + (detail or detail_h) + "\u00a0▮"      # the cursor never takes a line alone (lang-R2-09)
            detail = detail_h
        if look == "Phosphor" and not self.beginner_mode:      # Beginner: a plain title, no prompt cursor
            title = title.rstrip("_") + ("_" if getattr(
                self, "_cursor_on", True) or reduced_motion() else " ")
        self.page_folio.setText(folio)
        self.page_folio.setVisible(bool(folio))
        self.page_name.setText(title)
        self.page_mark.set_level(level)
        self.page_mark.setToolTip(T(LEVEL_WORD.get(level, "")))
        self.page_mark.setAccessibleName(T(LEVEL_WORD.get(level, "")))
        keys = name in ("packets", "connections", "alerts") and not self.beginner_mode and self.width() >= 1366
        self.key_hint.setText(T("Keys: ↑↓ move, F2 details, Ctrl+K search") if keys else "")
        self.key_hint.setVisible(keys)
        self.page_mark.setVisible(name != "help")      # its own "?" stands there: two circle icons on one title (imp-A-25)
        self.page_detail.setText(detail)
        self.page_detail.setVisible(bool(detail))
        tab = self.tabs.get(name)
        self.page_head.setVisible(bool(title) and getattr(
            tab, "page_head", True) is not False)   # a view with its own
                                                    # headline hides it
        icon = None
        if look in ("Sleek", "Atlas") and em:
            icon_name = emoji_icon_name(em)
            if icon_name:
                icon = pack_icon(icon_name, self.shell_k.get("accent",
                                                             "#2b6cb0"), 20)
        self.page_icon.setVisible(icon is not None)
        if icon is not None:
            self.page_icon.setPixmap(icon.pixmap(20, 20))
        self.folio.setText({
            "Root": (f"{label.lower()}  {now}" if self.beginner_mode
                     else f"[mw] {label.lower()}  {now}"),
            "Phosphor": f"{label.upper()} ▮  {now}",
            "Scope": now,      # the channel number stands on the page badge and the tab, not a third time
            "Studio": (T("Watching for") + " {:02d}:{:02d}:{:02d}".format(
                up_s // 3600, up_s // 60 % 60, up_s % 60)
                if self.ctl.data_mode == "live" else ""),
            "Blueprint": "",      # a page number reads as a list that pages: the tabs are the pages (usr-beg-R3-08)
            "": T({"live": "Watching",      # Tk's state; idle: "Not watching" beside it is the one word
                   "demo": "Demo data",
                   "offline": "Reading a file, not live",
                   "session": "Saved session, not live"}.get(
                       self.ctl.data_mode, "")),
        }.get(look, ""))
        # one statement of the state: the bar's words never repeat what
        # the state line (lead or text) next to them already says
        ft = self.folio.text().strip().lower()
        said = (self.state_lead.text() + " " + self.state_text.text()
                ).lower()
        if ft and not look and (ft in said or self.ctl.data_mode == "demo"):      # the state chip says it (fr/es words differ)
            self.folio.setText("")
        self._fit_footer()      # shows or hides it, once: shown first and hidden after, the message kept the narrow width

    def _fit_footer(self):
        """The footer's count stays whole: the sheet / clock segment (Blueprint 'Sheet VII/XIV . REV', Root '[mw] ...') gives
        way first when the bar is narrow."""
        st = getattr(self, "status_text", None)
        if st is None or not self.folio.text():
            self.folio.setVisible(False)
            return
        need = st.fontMetrics().horizontalAdvance(st.alt or st.text()) + 8
        # the room the message would have beside the segment, counted from the other parts' own widths: st.width() is stale
        # right after the segment was shown or hidden, and a hidden name then kept its room (lang-R4-04, fed-C-R4-03)
        lay = self.status.layout()
        others = [w for w in (self.state_line, self.msg_btn, self.job_text, self.key_hint, self.footer, self.insp_btn) if not w.isHidden()]
        m = lay.contentsMargins()
        room_with = (self.status.width() - m.left() - m.right() - sum(w.sizeHint().width() for w in others)
                     - self.folio.sizeHint().width() - lay.spacing() * (len(others) + 1))
        want = need <= room_with
        if want and self.style_name() == "Blueprint" and self.width() < 1100:
            want = False        # the drawing sheet's number and revision are dead weight on a narrow bar: the count keeps the room
        if want == self.folio.isHidden():
            self.folio.setVisible(want)
            lay.invalidate(); lay.activate()      # the message takes the room now, not a turn later

    # ---- one status for the whole window (SH-01) --------------------------
    def central_widget(self):
        return self.centralWidget()

    def level_colour(self, level):
        t = self.theme
        note = t.get("muted_fg" if self.style_name() == "Root" else "text_fg" if self.style_name() == "Swiss" else "accent")      # Root's and Swiss's accent is red: a note is no problem
        return {"ok": t.get("good_fg"), "notice": note,
                "warn": t.get("warn_fg"), "danger": t.get("danger_fg"),
                "unknown": t.get("muted_fg")}.get(level) or \
            t.get("text_fg", "#222222")

    def _health_rows(self):
        """The core's health checks as [(key, status, text)], or []."""
        try:
            hs = getattr(self, "_health_proxy", None)
            if hs is None:
                hs = self._health_proxy = _HealthProxy(self)
            res = hs.health_summary()
        except Exception:                            # noqa: BLE001
            mw.LOG.exception("Qt overall status (health)")
            return []
        labels = dict(mw.HealthTab.CHECKS)
        return [(k, st, txt) for k, (st, txt) in res.items()
                if k in labels and k != "overall"]

    def overall_status(self, force=False):
        """THE verdict (interface 1B): the Dashboard headline, the nav
        badges, every page head and the window title read it. Worst of the
        open warning/danger alerts and the failing health checks; a check
        that has not run never counts as healthy. Cached for one tick."""
        now = time.monotonic()
        if not force and self._status is not None and \
                now - self._status_at < 0.7:
            return self._status
        with gate():
            st = self._compute_status()
        self._status_at = now
        if self._status is None or st != self._status:
            self._status = st
            self.setWindowTitle(
                "MiniWireshark" if st.level in ("ok", "unknown", "notice")
                else f"{st.headline} - MiniWireshark")
            self.status_changed.emit()
            QtCore.QTimer.singleShot(0, self._follow_status)
        return self._status

    def _follow_status(self):
        """The shown view redraws its words the moment the verdict changes
        (not up to a tick later), so no view quotes an old count."""
        tab = self.tabs.get(self.current_name())
        if tab is None:
            return
        with gate():
            try:
                tab.refresh()
            except Exception:                        # noqa: BLE001
                mw.LOG.exception("Qt view %s refresh", tab.name)
        self._badges()

    # ---- live or last reading ----------------------------------------------
    def is_live(self):
        """True while figures are being read now (watching or demo data);
        False after Stop / when idle: views and painters grey the figures
        and label them with stale_text()."""
        return self.ctl.data_mode in ("live", "demo")

    def last_reading_age(self):
        """Seconds since the figures on screen were live, or None when they
        are live now or nothing was ever read."""
        if self.is_live():
            return None
        t = getattr(self.ctl, "last_reading", 0.0)
        return max(0.0, time.time() - t) if t else None

    def stale_text(self):
        """'Last reading, 3 min ago' for figures that are not live; '' when
        they are live or there are none."""
        age = self.last_reading_age()
        if age is None:
            return ""
        if age < 60:
            return T("Last reading, a moment ago")
        mins = int(age // 60)
        if mins < 60:
            return T("Last reading, %d min ago") % mins
        return T("Last reading, %d h ago") % (mins // 60)

    def _compute_status(self):
        m = self.model
        alerts, seen = [], set()
        for a in sorted(m.alerts.alerts.values(),
                        key=lambda a: (a.severity != "DANGER", -a.when)):
            if a.severity not in ("WARNING", "DANGER") or a.acknowledged:
                continue
            key = (a.kind, a.device_key)       # repeats of one finding: one
            if key in seen:
                continue
            seen.add(key)
            alerts.append(a)
        rows = self._health_rows()
        bad = [r for r in rows if r[1] in ("Needs attention", "Degraded")]
        unchecked = [r for r in rows if r[1] == "Unknown"]
        good = [r for r in rows if r[1] in ("Healthy", "Info")]
        labels = dict(mw.HealthTab.CHECKS)
        said = {" ".join(str(a.reason).lower().split()) for a in alerts}
        bad = [r for r in bad       # a failing check an alert already names
               if " ".join(T(labels[r[0]]).lower().split()) not in said]
        items = [("alert", a.id, T(a.reason), "alerts") for a in alerts] + \
            [("health", r[0], T("Your Wi-Fi signal is weak" if r[0] == "wifi" else labels[r[0]]), "health") for r in bad]
        n_alert, n_bad = len(alerts), len(bad)
        count = len(items)
        parts = ""
        if count:       # what the one number is made of
            pa = (T("1 alert") if n_alert == 1 else T("%d alerts") % n_alert
                  ) if n_alert else ""
            ph = (T("1 health check") if n_bad == 1 else
                  T("%d health checks") % n_bad) if n_bad else ""
            parts = " + ".join(x for x in (pa, ph) if x)
        live = self.is_live()
        stale = "" if live else self.stale_text()
        have_data = bool(m.registry.visible_devices()) or bool(good) or \
            self.ctl.data_mode in ("live", "demo")
        if any(a.severity == "DANGER" for a in alerts):
            level = "danger"
        elif count:
            level = "warn"
        elif not have_data or self.ctl.data_mode == "idle":
            level = "unknown"
        elif not good and unchecked:
            level = "notice"
        else:
            level = "ok"
        if n_alert and not n_bad:
            head = (T("1 alert needs attention") if n_alert == 1 else
                    T("%d alerts need attention") % n_alert)
            target = "alerts"
        elif count:                       # the one number is the whole count
            head = (T("1 thing to check") if count == 1 else
                    T("%d things to check") % count)
            target = "alerts" if n_alert else "health"
        elif level == "unknown" and not live and have_data and (
                m.registry.visible_devices() or good):
            head, target = T("Not watching"), "dash"   # figures are old
        elif level == "unknown":
            head, target = T("Nothing checked yet"), "dash"
        elif level == "notice":
            head, target = T("Nothing wrong so far"), "health"
        else:
            head, target = T("Your network looks fine"), "dash"
        if count:
            names = [i[2] for i in items[:3]]
            detail = " · ".join(names) + (" ..." if count > 3 else "")
            if stale:
                detail += ". " + stale
        elif level == "unknown" and head == T("Not watching"):
            detail = (stale + ". " if stale else "") + T(
                "Start watching or try Demo Mode for live figures.")
        elif level == "unknown":
            detail = T("Start watching or try Demo Mode to see your "
                       "network.")
        elif level == "notice":
            detail = T("The health checks have not run yet.")
        else:
            detail = T("No open alerts, no failing checks.")
        return Status(level, head, detail, count, items, target,
                      n_alert, n_bad, parts, live)

    # ---- the page head and the folio (SH-15) ------------------------------
    def set_head(self, view, title, detail="", level="ok"):
        """A view's headline in the style's own page head. A view with
        page_head=True calls this instead of drawing its own Head."""
        self._heads[view] = (title, detail, level)
        if view == self.current_name():
            self._sync_folio()

    def view_folio(self, name):
        """The folio text for a view: its index in TAB_ORDER (stable
        between Beginner and Advanced), in the style's own words."""
        order = list(mw.TAB_ORDER)
        n = order.index(name) + 1 if name in order else 0
        total = len(order)
        look = self.style_name()
        label = split_emoji(self.tab_label(name))[1] if name else ""
        slug = label.lower().replace(" ", "-")
        return {
            # numerals only where they are the costume (Atlas plate, Blueprint
            # sheet, Scope channel): Swiss's "X" read as a mark and Signal's
            # "XIII" counted nothing the navigation shows
            "Atlas": "" if self.beginner_mode else T("Plate") + f" {self._roman(n)}",
            "Scope": "" if self.beginner_mode else f"CH{n}",      # one form, as the navigation writes it
            "Fiber": T("port") + f" {self._roman(n)}",
            "Blueprint": "" if self.beginner_mode else T("Sheet") + f" {self._roman(n)}/"
                         f"{self._roman(total)}",
            "Studio": self._roman(n),
            "Root": "" if self.beginner_mode else f"root@mw:~/{slug}#",
            "Phosphor": "" if self.beginner_mode else ">",
        }.get(look, "")

    def set_busy(self, text=None):
        """A 2 px indeterminate line under the toolbar and the words in the
        status bar; None clears both."""
        if not hasattr(self, "busy_line"):
            return
        self.busy_line.run(bool(text))
        self.job_text.setText(T(text) if text else "")
        self.job_text.setVisible(bool(text))
        self._place_busy()

    def _place_busy(self):
        y = self.header.geometry().bottom() + 1
        if not self.capture_bar.isHidden() and \
                self.capture_bar.parentWidget() is self.centralWidget():
            y = self.capture_bar.geometry().bottom() + 1
        self.busy_line.setGeometry(0, y, self.centralWidget().width(), 2)

    def empty_state(self, parent, kind, title, body, action=None):
        return EmptyState(self, parent, kind, title, body, action)

    # ---- model news ------------------------------------------------------
    def _on_events(self, kind, events):
        for tab in self.tabs.values():
            try:
                tab.on_events(kind, events)
            except Exception:                        # noqa: BLE001
                mw.LOG.exception("Qt view %s events", tab.name)
        if kind == "alerts":
            self._badges()

    def _on_rows(self, rows):
        for tab in self.tabs.values():
            try:
                tab.on_rows(rows)
            except Exception:                        # noqa: BLE001
                mw.LOG.exception("Qt view %s rows", tab.name)

    def _on_tick(self):
        tab = self.tabs.get(self.current_name())
        with gate():
            if tab is not None:
                try:
                    tab.refresh()
                except Exception:                    # noqa: BLE001
                    mw.LOG.exception("Qt view %s refresh", tab.name)
            self._idle_line()
        self._badges()
        if self.style_name() == "Studio" or int(time.time()) % 20 == 0:
            self._sync_folio()          # Studio's timecode runs

    def _idle_line(self):
        """The status bar's words for a window that is not watching: what to
        click before anything was ever read (nothing is "getting ready"); after a Stop, that the last reading
        is still on screen. They go the moment watching starts."""
        picking = T("Click Start watching to see your network live. To use "
                    "another card, pick it above.")
        plain = T("Click Start watching to see your network live.")
        # a Beginner's window has no card picker to pick from
        ready = picking if self.card_group.isVisibleTo(self) else plain
        stopped = T("Stopped. Your last reading is still on screen. "
                    "Press Start watching to continue.")
        cur = self.status_text.text()
        if self.ctl.data_mode in ("live", "demo"):
            if cur in (picking, plain, stopped):
                self.status_text.setText("")
            return
        want = stopped if self.last_reading_age() is not None else ready
        if cur in ("", picking, plain, stopped) and cur != want:
            self.status_text.setText(want)
        if self.status_text.text() == picking:      # lang-R6-01: too long for a mono bar at 1024: the second half, whole
            self.status_text.alt = T("Another card: pick it above.")

    @gated
    def _badges(self):
        st = self.overall_status()
        n = st.count                       # THE count: same as the headline
        # each tab's badge is its own part of that count (labelled so in its
        # accessible name; the Alerts head says what the rest is)
        b = {}
        if st.n_alert:
            b["alerts"] = str(st.n_alert)
        if st.n_health:
            b["health"] = str(st.n_health)
        said = getattr(self, "_said_head", "")
        line = labelled(st.headline, st.parts) if st.parts and st.n_alert \
            and st.n_health else st.headline   # "3 things: 2 + 1"
        if n > getattr(self, "_alerts_seen", 0):
            self.say(line)
            self._said_head = line
            self.status_text.alt = st.headline
        elif said and line != said and \
                self.status_text.text() == said:
            # the status bar never keeps a verdict that is no longer true
            self.status_text.setText(line if n else "")
            self._said_head = line if n else ""
            self.status_text.alt = st.headline if n else ""
        self._alerts_seen = n
        self._fit_footer()
        if b != self.nav.badges:
            self.nav.badges = b
            self.nav.sync()
        self._sync_head_status()

    def _sync_head_status(self):
        """The page head's status words follow the one verdict."""
        name = self.current_name()
        if name not in self._heads:
            st = self._status
            if st is not None:
                self.page_mark.set_level(st.level)
                self.page_detail.setText(st.headline)
                self.page_detail.setVisible(True)

    def _on_model_replaced(self):
        if self.ctl.data_mode != "demo" and any(m[2] for m in self.messages):
            self.messages = [m for m in self.messages if not m[2]]   # about data that is gone
            self.unread = min(self.unread, len(self.messages))
            self._sync_msgs()
        self._status = None
        for tab in self.tabs.values():
            with contextlib.suppress(Exception):
                tab.reset()
        self.inspector.current = None
        self.inspector._empty()
        self.sync_state()

    # ---- looks -----------------------------------------------------------
    def modern_on(self):
        return bool(mw.MODERN_STATE.get("on")) and not bool(
            self.config.get("appearance.high_contrast", False))

    SWISS_W = 1600      # ruled (imp-A-R5-04): ONE measure for every Swiss page, min(page width, 1600)

    def style_name(self):
        return mw.MODERN_STATE.get("style", "Sleek") if self.modern_on() \
            else ""

    def tok(self, key):
        return self.theme.get(key) or self.theme.get("text_fg", "#222222")

    @staticmethod
    def _repolish(w):
        st = w.style()
        st.unpolish(w)
        st.polish(w)

    def apply_style(self):
        """The palette, the header texts, the navigation's form; then the
        style engine (mw_qt_style.apply), when it is installed, draws the
        style's own look over the shell's plain one."""
        before = bool(self._motion_ok() and self.theme)      # not the first look
        self.setUpdatesEnabled(False)
        try:
            self._apply_style()
        finally:
            self.setUpdatesEnabled(True)
        self._cross_fade(before)
        QtCore.QTimer.singleShot(0, self._unfocus_search)

    def _app_face(self, look):
        """Root and Phosphor are mono everywhere (imp-C-R3-08): a view's own sheet that sets a size alone takes the family
        from the application's font, so that is the mono one too; every other look keeps the system's."""
        app = QtWidgets.QApplication.instance()
        if not hasattr(self, "_sys_font"):
            self._sys_font = app.font()
        f = QtGui.QFont(self._sys_font)
        if look in ("Root", "Phosphor"):
            f.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono", "monospace"])
        if app.font().families() != f.families():
            app.setFont(f)

    def _unfocus_search(self):
        """A restyle or a mode change must not leave a caret in Search (Qt
        hands the focus to the first field when the focused one hides)."""
        w = QtWidgets.QApplication.focusWidget()
        if w is self.search and not self.search.text() and \
                not getattr(self, "_search_wanted", False):
            self.focus_view()

    def _apply_style(self):
        name = mw.resolve_theme(self.config.get("appearance.theme",
                                                "System"))
        hc = bool(self.config.get("appearance.high_contrast", False))
        mw.set_colorblind_mode(self.config.get("accessibility.colorblind",
                                               "Off"))
        pal = mw.palette_name(name, hc)
        self.theme = dict(mw.THEMES[pal])
        look = self.style_name()
        title = split_emoji(str(mw.tr("app_title")))[1]
        self.hdr_title.setText(
            "root@miniwireshark:~#" if look == "Root"
            else title.upper() if look in ("Phosphor", "Blueprint")
            else title.lower() if look == "Fiber" else title)
        sub = T(mw.tr("app_subtitle"))
        self.hdr_subtitle.setText(sub.lower() if look == "Root" else
                                  "// " + sub if look == "Phosphor" else sub)
        self._fit_placeholder()
        k = shell_tokens(self.theme, look)
        self._search_icon.setIcon(pack_icon("search", k["muted"], 16)
                                  or QtGui.QIcon())   # no pack: no icon
        self.banner_x.setIcon(pack_icon("close", k["fg"], 16))     # a drawn mark: the "×" glyph was 8 px
        self.banner_x.setIconSize(QtCore.QSize(16, 16))
        self.banner_x.setText("")
        self.session_btn.setText(T("Demo") + (" \u25be" if look in ("Root", "Phosphor") else ""))     # they hide the menu arrow
        terminal = look in ("Root", "Phosphor")
        self.mark.setVisible(not terminal and look != "Swiss")
        if not terminal:
            self.mark.setPixmap(fin_mark(k["accent"], 22))
        self.search_key.setText(self.shortcut_text("palette") or "Ctrl+K")
        self.setProperty("mwStyle", look or "Legacy")
        self.shell_k = shell_tokens(self.theme, look)
        apply_palette(QtWidgets.QApplication.instance(), self.shell_k)
        self._app_face(look)
        self.setStyleSheet(base_qss(self.theme, look))
        classic = load_addon("classic_pack")        # the Classic thread's
        if classic is not None:
            try:
                if look:
                    classic.remove(self)
                else:
                    classic.apply(self, pal, mw)
            except Exception:                        # noqa: BLE001
                mw.LOG.exception("Qt Classic pack")
        self._apply_margins()
        style_mod = load_style_engine()
        if style_mod is not None:
            try:
                style_mod.apply(self, look, pal)
            except Exception:                        # noqa: BLE001
                mw.LOG.exception("Qt style engine")
        self.crt.sync()
        self._seat_run(look == "Swiss")
        self._terminal_labels()
        self._place_chrome()           # measured in the style's fonts
        for tab in self.tabs.values():
            apply_table_spec(tab, look) if look else None
        self._place_nav()
        self.sync_state()
        self._sync_msgs()
        self._sync_folio()
        for tab in self.tabs.values():     # Swiss: one column for every page, so the right edge stays put (imp-A-R4-03)
            tab.setMaximumWidth(self.SWISS_W if look == "Swiss" else 16777215)
        for tab in self.tabs.values():          # colours drawn into rows
            fn = getattr(tab, "on_style", None)
            if fn is not None:
                try:
                    fn()
                except Exception:                    # noqa: BLE001
                    mw.LOG.exception("Qt view %s restyle", tab.name)


TAB_LABEL_KEYS = {}
ADVANCED_TABS = set()


class RowSnap(QtCore.QObject):
    """Legacy lists end on a whole row. A list's viewport is whatever height the window leaves, so its last row was cut through
    the middle (four rounds running). The viewport gives the remainder (less than one row) to a blank strip under the rows."""

    def __init__(self, view, win):
        super().__init__(view)
        self.v, self.win = view, win
        view.installEventFilter(self)
        # at once: a scroll moves the cut row, and the strip must follow before the next paint (connected here, not when the
        # mode is first set: a list may already scroll by row by then, and would never be connected)
        view.verticalScrollBar().valueChanged.connect(self.now)
        self._cut, self._queued = None, False
        try:
            view.model().rowsInserted.connect(self.added)
            for sig in (view.model().layoutChanged, view.model().rowsRemoved, view.model().modelReset):
                sig.connect(self.now)       # at once (the edges come from the row heights, not the view's lazy layout) ...
                sig.connect(self.soon)      # ... and once more when the view has caught up
        except Exception:      # noqa: BLE001
            pass
        self.soon()

    def eventFilter(self, o, ev):
        if ev.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show):
            self.soon()
        return False

    def soon(self, *_a):
        if not self._queued:
            self._queued = True
            QtCore.QTimer.singleShot(0, self._later)

    def _later(self):
        self._queued = False
        self.fit()

    def now(self, *_a):
        if not getattr(self, "_busy", False):
            self.fit()

    def added(self, _parent, first, _last):
        if self._cut is None or first <= self._cut:     # rows under the cut one move nothing on screen (a list is filled a row
            self.now()                                  # at a time: 500 rows were 500 measures)
            self.soon()

    def fit(self, tries=0):
        """The rows are of different heights (a digest line, a card) and the list may be scrolled: so the blank strip under
        the rows is what lies between the last whole row now shown and the bottom of the list, in every look (a list that
        ends on half a card reads as broken). The list scrolls a row at a time so its top stays on a row edge too."""
        v = self.v
        if getattr(self, "_busy", False):
            return
        self._busy = True
        again = False
        try:
            m = v.model()
            if m is None or not v.isVisible():
                return
            head = v.head_h() if hasattr(v, "head_h") else 0
            old = v.property("snapBottom") or 0
            if v.verticalScrollMode() != v.ScrollMode.ScrollPerItem:
                v.setVerticalScrollMode(v.ScrollMode.ScrollPerItem)
            extra = 0
            n = m.rowCount()
            if n > 1:
                # the full viewport, worked out without dropping the strip first (that laid the whole list out twice a call)
                vp_h = v.viewport().height() + (v.viewportMargins().bottom() if old else 0)
                # row edges worked out from the row heights and the scroll value (a row at a time), not from visualRect: a
                # scroll signal reaches this slot before the view has moved its rows, and a stale rect put the strip on the wrong row
                # only the rows on screen are measured: with 500 rows, measuring all of them on every inserted row froze the window
                first = max(0, min(n - 1, v.verticalScrollBar().value()))
                y = 0
                ends = []
                self._cut = None
                items = getattr(getattr(v, "pm", None), "items", None)
                for r in range(first, n):
                    if y >= vp_h:
                        break
                    hr = max(0, v.sizeHintForRow(r))
                    if y + hr > vp_h:                # this row is cut: the strip starts where it does
                        self._cut = r
                        if y > 0:
                            extra = vp_h - y
                            # the list must not end on a heading whose item is the cut row: end on the item above the heading
                            while ends and items and r - 1 < len(items) and isinstance(items[ends[-1][0]], dict) \
                                    and (items[ends[-1][0]].get("cap") or items[ends[-1][0]].get("noselect")) \
                                    and not items[ends[-1][0]].get("key"):
                                ends.pop()
                                extra = vp_h - (ends[-1][1] if ends else 0)
                                if not ends:
                                    extra = 0
                        break
                    y += hr
                    ends.append((r, y))
                else:
                    extra = 0                            # every row fits
            if extra > getattr(v, "snap_blank", extra):  # tall cards: a blank box reads as a list that failed to load; let
                extra = 0                                # the next card run under the edge (uns-A-R4-02)
            v.setViewportMargins(0, head, 0, extra)
            if old != extra:
                v.setProperty("snapBottom", extra)
                again = True
        except RuntimeError:      # the view is gone
            return
        finally:
            self._busy = False
        if again and tries < 4:      # the new margin moved the rows (or the scroll value): measure again now, not a tick later
            self.fit(tries + 1)
        elif again:
            self.soon()


class TextSnap(QtCore.QObject):
    """A text panel (a detail pane, an article) that holds more than it shows ends between two paragraphs at the top of its
    text, not through a line or between a label and its value: the remainder (the part of the next paragraph that did not
    fit) becomes a blank strip under the last whole paragraph. Scrolled text is left as the user put it."""

    def __init__(self, view):
        super().__init__(view)
        self.v = view
        view.installEventFilter(self)
        view.document().contentsChanged.connect(self.soon)
        self.soon()

    def eventFilter(self, o, ev):
        if ev.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show):
            self.soon()
        return False

    def soon(self, *_a):
        QtCore.QTimer.singleShot(0, self.fit)

    def fit(self):
        v = self.v
        try:
            if not v.isVisible():
                return
            old = v.property("snapBottom") or 0
            if v.verticalScrollBar().value() > 0:
                if old:                          # the strip was cut for another size: scrolled text gets the whole pane
                    v.setViewportMargins(0, 0, 0, 0); v.setProperty("snapBottom", 0)
                return
            if old:
                v.setViewportMargins(0, 0, 0, 0)
            lay = v.document().documentLayout()
            h = v.viewport().height()
            extra, blk = 0, v.document().begin()
            last_bottom = 0
            while blk.isValid():
                br = lay.blockBoundingRect(blk)
                if br.bottom() > h + 0.5:
                    extra = h - last_bottom if last_bottom > 0 else 0
                    break
                last_bottom = br.bottom()
                blk = blk.next()
            v.setViewportMargins(0, 0, 0, max(0, int(extra)))
            if old != extra:
                v.setProperty("snapBottom", extra)
        except RuntimeError:
            pass


def _scan_core_tabs():
    """Each view's label key and Beginner rule, from the core's Tk tab
    classes (one source of truth for the names in every language)."""
    for obj in vars(mw).values():
        if isinstance(obj, type) and issubclass(obj, mw.BaseTab) and \
                getattr(obj, "name", "") in mw.TAB_ORDER:
            TAB_LABEL_KEYS[obj.name] = getattr(obj, "label_key", "")
            if getattr(obj, "advanced", False):
                ADVANCED_TABS.add(obj.name)


def reach(colour, toward, bg, ratio):
    """colour, moved toward `toward` just far enough to reach the WCAG
    contrast `ratio` against bg (muted text 4.5:1, disabled 3:1)."""
    c = colour
    for step in range(1, 11):
        if mw.wcag_contrast(c, bg) >= ratio:
            return c
        c = mw._hex_mix(colour, toward, step / 10)
    return c


KIND_SETS = {   # (style, dark) -> (device, lookup, secure); "other" is none
    ("Swiss", False): ("#111111", "#8A8A8A", "#111111"),
    ("Swiss", True): ("#F2F2F2", "#9A9A9A", "#F2F2F2"),
    ("Atlas", False): ("#2E6FA8", "#8A559C", "#0D6B5F"),
    ("Root", False): ("#268BD2", "#6C71C4", "#2AA198"),
    ("Studio", False): ("#5C5C60", "#7C7C80", "#3F3F43"),
    ("Studio", True): ("#B8B8BC", "#8C8C90", "#D8D8DC"),
    ("Phosphor", True): ("#39FF14", "#2FBF12", "#8CFF73"),
    ("Phosphor", False): ("#0F7A0F", "#3F9A3F", "#0A5A0A"),
}


def kind_colours(dark, theme=None, adapted=False):
    """What a row is (not how bad it is): the CURRENT look's own
    categorical set (the style engine's kind_set when it has one), so red
    and amber only ever mean warning and danger. `alert` is None: a
    neutral ring, never amber. With a colour-blind or high-contrast
    palette (`adapted`) the kinds take that palette's own chart colours."""
    if adapted and theme:
        return {"device": theme.get("chart_e"), "dns": theme.get("chart_a"),
                "lookup": theme.get("chart_a"),
                "secure": theme.get("good_fg") or theme.get("chart_b"),
                "other": None, "alert": None}
    win = _WINDOW[0] if _WINDOW else None
    look = win.style_name() if win is not None else ""
    eng = load_style_engine()
    fn = getattr(eng, "kind_set", None) if eng is not None else None
    if callable(fn) and look:
        with contextlib.suppress(Exception):
            ks = fn(look, dark)
            return {"device": ks["device"], "dns": ks["lookup"],
                    "lookup": ks["lookup"], "secure": ks["secure"],
                    "other": ks.get("other"), "alert": None}
    trio = KIND_SETS.get((look, bool(dark)))
    if trio is None:
        trio = ("#7cb8ff", "#c4a0ff", "#5fd3c4") if dark else \
            ("#1d5fbf", "#7048e8", "#0b7a75")
    return {"device": trio[0], "dns": trio[1], "lookup": trio[1],
            "secure": trio[2], "other": None, "alert": None}


def shell_tokens(t, look):
    """The few colours the shell needs, from a THEMES entry (Modern
    palettes have nav_* tokens; Legacy ones have the classic set)."""
    g = t.get
    mix = mw._hex_mix
    bg = g("window_bg", "#ffffff")
    fg = g("text_fg", "#222222")
    dark = mw._hex_lum(bg) < 0.4
    accent = g("accent", "#2b6cb0")
    if not look and accent.lower() == "#2b7de9":      # Classic Light's fills: white on it was 4.0:1 and some took black (a11y-R4-01, uns-C-R5-03)
        accent = mw.ACCENT_BUTTON_BG
    card = g("card_bg", bg)
    field = g("text_bg", card)
    border = g("border", mix(bg, fg, 0.2))
    sel = mw.nav_color(t, "nav_sel") if look else accent
    sel_fg = mw.nav_color(t, "nav_sel_fg") if look else "#ffffff"
    if not look and mw.wcag_contrast(sel, sel_fg) < 4.5:      # Classic Light's chosen row: white on the accent was 4.0:1
        sel = mix(sel, "#000000", .12)
    acc_fg = max(("#000000", "#ffffff"),
                 key=lambda c: mw.wcag_contrast(accent, c))
    return {
        "bg": bg, "fg": fg, "dark": dark,
        "muted": reach(g("muted_fg", "#666666"), fg, bg, 4.5),
        "border": border, "card": card, "field": field, "accent": accent,
        "accent_fg": acc_fg, "focus": reach(g("focus", accent), fg, bg, 3.0),
        "sel": sel, "sel_fg": sel_fg,
        "button": mix(card, fg, 0.06), "button_hover": mix(card, fg, 0.12),
        "stripe": mix(card, fg, 0.06 if dark else 0.035), "nav_bg": g("nav_bg", bg),
        "nav_fg": reach(g("nav_fg", fg), fg, g("nav_bg", bg), 7.0),
        "status": g("side_bg", card),
        "quiet": g("mode_quiet_bg", card),
        "disabled": reach(mix(fg, bg, 0.55), fg, bg, 3.0),
        "tip_bg": g("tooltip_bg", card), "tip_fg": g("tooltip_fg", fg),
        "danger": g("danger_fg", "#a01a08"),
        "mark": accent if mw.wcag_contrast(accent, bg) >= 3 else fg,
        "caption": reach(mix(g("muted_fg", "#666666"), fg, 0.4), fg, bg, 7.0),
        # SH-17: the control boundary (3:1), hover and pressed surfaces
        "edge": reach(border, fg, field, 3.0),
        "hover": mix(card, fg, 0.05), "pressed": mix(card, fg, 0.11),
        "focus_ok": reach(g("focus", accent), fg, bg, 3.0),
        "warn": g("warn_fg", "#8a5a00"), "good": g("good_fg", "#1b7743"),
    }


def apply_palette(app, k):
    """The Qt palette from the tokens: what Fusion draws native parts
    (scroll bars, combo arrows, check marks) with."""
    pal = QtGui.QPalette()
    C = QtGui.QColor
    R = QtGui.QPalette
    for role, key in ((R.Window, "bg"), (R.WindowText, "fg"),
                      (R.Base, "field"), (R.AlternateBase, "stripe"),
                      (R.Text, "fg"), (R.Button, "button"),
                      (R.ButtonText, "fg"), (R.Highlight, "sel"),
                      (R.HighlightedText, "sel_fg"), (R.ToolTipBase, "tip_bg"),
                      (R.ToolTipText, "tip_fg"), (R.Link, "accent"),
                      (R.PlaceholderText, "muted"), (R.Mid, "border"),
                      (R.Dark, "border"), (R.Light, "card")):
        pal.setColor(role, C(k[key]))
    for role in (R.WindowText, R.Text, R.ButtonText):
        pal.setColor(R.Disabled, role, C(k["disabled"]))
    app.setPalette(pal)


QT_NAV_MARK = {        # Qt draws these three their own way (the Tk bar
    "Studio": "onair",  # shares "under"): a lit key, a probe bracket,
    "Scope": "bracket",  # an engraved italic
    "Atlas": "engraved"}


def nav_form(look):
    kind, mark = mw.MODERN_NAV.get(look, ("side", ""))
    return kind, QT_NAV_MARK.get(look, mark)


NAV_ITEM_QSS = {       # each style's voice for every view name
    "Scope": "font-family:'Cascadia Mono','Consolas','DejaVu Sans Mono',"
             "monospace; font-size:10.5pt;",
    "Atlas": "font-family:'Iowan Old Style','Palatino Linotype','Georgia',"
             "serif; font-size:11pt; font-style:normal;",
    "Studio": "font-weight:500; font-size:10pt; letter-spacing:0;",
}


NAV_MARK_QSS = {
    # the selected view, marked the style's own way (MODERN_NAV's mark):
    # ONE mark per level, never a fill as loud as Start, never a weight
    # change (the label keeps its width)
    "pill": "background:{sel}; color:{fg}; border-radius:15px;"
            "border:0;",
    "block": "background:transparent; color:{fg}; border-radius:0;"
             "border:0; border-bottom:3px solid {mark};",
    "under": "background:transparent; color:{fg}; border-radius:0;"
             "border:0; border-bottom:3px solid {mark};",
    "box": "background:transparent; color:{fg}; border-radius:0;"
           "border:1px solid {fg};",
    "onair": "background:transparent; color:{fg}; border-radius:0;"
             "border:0; border-bottom:2px solid {mark};",
    "bracket": "background:transparent; color:{accent}; border-radius:0;"
               "border:0;",
    "engraved": "background:transparent; color:{accent}; border-radius:0;"
                "border:0; border-bottom:2px solid {accent};",
    "reverse": "background:{fg}; color:{bg}; border-radius:0; border:0;",
    "": "background:{sel}; color:{sel_fg};",
}

PAGE_HEAD_QSS = {
    # (folio, name): each style's page head
    "": ("", "font-size:15pt; font-weight:700;"),
    "Sleek": ("", "font-size:17pt; font-weight:600;"),
    "Signal / Voltage": ("background:{fg}; color:{bg}; font-weight:800;"
                         "font-size:12pt; padding:3px 8px;",
                         "font-size:15pt; font-weight:800;"),
    "Atlas": ("color:{muted}; font-size:10pt; letter-spacing:3px;"
              "text-transform:uppercase; font-family:Georgia,serif;",
              "font-size:19pt; font-family:Georgia,'DejaVu Serif',serif;"
              "font-style:italic;"),
    "Scope": ("color:{accent}; border:1px solid {accent}; padding:1px 6px;"
              "font-family:'Cascadia Mono',monospace; font-size:10pt;",
              "font-size:13pt; font-weight:700;"),
    "Fiber": ("color:{accent}; font-family:'Cascadia Mono',monospace;"
              "font-size:10pt;", "font-size:26px; font-weight:600;"
              "color:{fg};"),
    "Blueprint": ("border:1px solid {fg}; padding:2px 8px; font-size:9pt;"
                  "letter-spacing:2px; font-family:'Cascadia Mono',"
                  "monospace;", "font-size:22px; font-weight:600;"
                  "letter-spacing:4px;"),
    "Studio": ("background:{accent}; color:{accent_fg}; font-size:11pt;"
               "font-weight:800; padding:3px 9px;",
               "font-size:14pt; font-weight:700;"),
    "Swiss": ("font-size:16pt; font-weight:800; color:{accent};",
              "font-size:22pt; font-weight:800;"),
    "Root": ("color:{muted};", "font-size:13pt; font-weight:700;"
             "color:{accent};"),
    "Phosphor": ("color:{accent}; font-size:15pt;",
                 "font-size:15pt; letter-spacing:2px;"),
}


# The Beginner / Advanced switch ends every header: the row is filled from the
# left, so the control just pressed stays where it was, whatever appears or
# leaves before it
HEADER_ORDER = {        # (two rows, one merged row) per style
    "": ("mark title sub * search_lbl search key ov help explain settings seg",
         "mark title bar * search_lbl search key ov help explain settings seg"),
    "Sleek": ("mark title sub * search key * ov help explain settings seg",
              "mark title bar search key ov help explain settings seg"),
    "Signal / Voltage": ("mark title sub * search key ov help explain settings seg",
                         "mark title bar search key ov help explain settings seg"),
    "Atlas": ("search key * mark title sub * ov help explain settings seg",
              "mark title bar search key ov help explain settings seg"),
    "Scope": ("mark title sub * search key ov help explain settings seg",
              "mark title bar search key ov help explain settings seg"),
    "Fiber": ("mark title sub * search key ov help explain settings seg",
              "mark title bar * search key ov help explain settings seg"),
    "Blueprint": ("mark title sub * search key ov help explain settings seg",
                  "mark title bar search key ov help explain settings seg"),
    "Studio": ("mark title sub * * search key ov help explain settings seg",
               "mark title bar search key ov help explain settings seg"),
    "Swiss": ("mark title sub * search key ov help explain settings seg",
              "mark title bar search key ov help explain settings seg"),
    "Root": ("title sub * search key ov help explain settings seg",
             "title bar search key ov help explain settings seg"),
    "Phosphor": ("title sub * search key ov help explain settings seg",
                 "title bar search key ov help explain settings seg"),
}


def base_qss(t, look):
    """The shell drawn plainly from the palette tokens (what the style
    engine starts from), with the shell's share of each style's form:
    the selection mark, the page head, the corners, the type voice.
    Selectors use object names (see CONTRACT.md)."""
    k = shell_tokens(t, look)
    if look == "Root":      # the chosen view is not a problem: its rule is not red
        k["mark"] = k["fg"]
    mono = look in ("Root", "Phosphor")
    font = "font-family:'Cascadia Mono','Consolas','DejaVu Sans Mono'," \
        "monospace;" if mono else ""
    eng = load_style_engine()
    fc = getattr(eng, "font_css", None) if eng is not None else None
    if callable(fc) and look:           # the style engine's own families
        with contextlib.suppress(Exception):
            font = "font-family:%s;" % fc(look, "mono" if mono else "sans")
    radius = "0px" if look in ("Root", "Phosphor", "Blueprint", "Swiss",
                               "Studio", "Signal / Voltage") else "5px"
    mark = nav_form(look)[1] if look else ""
    if look in ("Root", "Phosphor"):
        mark = "reverse"          # D-ROOT: the chosen window is reverse video
    legacy_arrows = "" if look else (   # Tk's ◂ ▸: plain in every state
        "QToolButton#navArrow, QToolButton#navArrow:disabled, "
        "QToolButton#navArrow:hover { background:transparent; border:0; font-size:15px; padding:2px 8px; min-height:20px; }"   # 24 px with the padding, whatever the font
        "QToolButton#navArrow:disabled { color:%s; }" % mw._hex_mix(k["bg"], k["fg"], .55))
    sel_css = NAV_MARK_QSS.get(mark, NAV_MARK_QSS[""]).format(**k)
    folio_css, name_css = PAGE_HEAD_QSS.get(look, PAGE_HEAD_QSS[""])
    folio_css, name_css = folio_css.format(**k), name_css.format(**k)
    swiss = look == "Swiss"
    legacy_focus = "" if look else (
        f"QPushButton[mwKbd=\"true\"]:focus, "
        f"QToolButton[mwKbd=\"true\"]:focus, "
        f"QLineEdit[mwKbd=\"true\"]:focus, "
        f"QComboBox[mwKbd=\"true\"]:focus, "
        f"QCheckBox[mwKbd=\"true\"]:focus {{ border:2px solid "
        f"{k['focus']}; }}")
    legacy_primary_focus = "" if look else (
        f"QPushButton#primary:focus {{ border:2px solid "
        f"{k['accent_fg']}; }}")
    legacy_nav_focus = "" if look else (
        f"QPushButton#navItem:focus {{ border:2px solid {k['focus']}; }}")
    side_item = (f"text-align:left; padding:6px 10px; border:0;"
                 f"border-left:3px solid transparent; color:{k['fg']};")
    side_sel = (f"background:transparent; color:{k['fg']};"
                f"font-weight:800; border-left:3px solid {k['accent']};")
    return f"""
    QWidget {{ color:{k['fg']}; {font} }}
    QMainWindow#mw, QWidget#central, QWidget#body, QStackedWidget#views,
    QWidget#main, QStackedWidget#views > QWidget {{ background:{k['bg']}; }}
    QToolTip {{ background:{k['tip_bg']}; color:{k['tip_fg']};
                border:1px solid {k['border']}; padding:5px; }}
    QFrame#header {{ background:{k['bg']}; border-bottom:1px solid
                     {k['border']}; }}
    QLabel#headerTitle {{ font-size:16pt; font-weight:700; }}
    QLabel#headerSubtitle, QLabel#muted, QLabel#intro,
    QLabel#statusFooter, QLabel#statusJob {{ color:{k['muted']}; }}
    QLabel#keyHint {{ color:{k['muted']}; border:1px solid {k['border']};
                      border-radius:{radius}; padding:1px 5px;
                      font-size:9pt; }}
    QFrame#stateLine {{ background:{k['quiet']}; border:1px solid
                        {k['border']}; border-radius:{radius}; }}
    QLabel#stateLead {{ font-weight:700; }}
    QFrame#captureBar {{ background:{k['bg']}; }}
    QFrame#captureBar[inHeader="true"] {{ background:transparent; }}
    QPushButton, QToolButton {{ background:{k['button']}; border:1px solid
        {k['border']}; border-radius:{radius}; padding:4px 11px;
        min-height:20px; }}
    QPushButton:hover, QToolButton:hover {{ background:{k['button_hover']}; }}
    QPushButton:checked, QToolButton:checked {{ background:{k['sel']};
        color:{k['sel_fg']}; border-color:{k['sel']}; }}
    QToolButton#segment {{ padding:4px 14px; }}
    QToolButton#segment:checked {{ background:{k['accent']};
        color:{k['accent_fg']}; border-color:{k['accent']};
        font-weight:600; }}
    QPushButton:disabled, QToolButton:disabled {{ color:{k['disabled']};
        background:{k['bg']}; border:1px solid {k['disabled']}; }}
    {legacy_focus}
    QPushButton::menu-indicator {{ subcontrol-position:right center;
        right:4px; }}
    QPushButton#primary {{ background:{k['accent']}; color:{k['accent_fg']};
        border:1px solid {k['accent']}; font-weight:700; padding:5px 16px; }}
    {legacy_primary_focus}
    QPushButton#primary:disabled {{ background:{k['button']};
        color:{k['muted']}; border:1px solid {k['disabled']};
        font-weight:600; }}
    QLineEdit, QComboBox {{ background:{k['field']}; border:1px solid
        {k['border']}; border-radius:{radius}; padding:3px 6px;
        min-height:20px; selection-background-color:{k['sel']};
        selection-color:{k['sel_fg']}; }}
    QComboBox::drop-down {{ border:0; width:18px; }}
    QComboBox QAbstractItemView {{ background:{k['card']};
        border:1px solid {k['border']}; selection-background-color:
        {k['sel']}; selection-color:{k['sel_fg']}; }}
    QCheckBox::indicator {{ width:14px; height:14px; border:1px solid
        {k['muted']}; background:{k['field']}; border-radius:2px; }}
    QCheckBox::indicator:checked {{ background:{k['accent']};
        border-color:{k['accent']}; }}
    QMenu {{ background:{k['card']}; border:1px solid {k['border']}; }}
    QMenu::item {{ padding:5px 18px; }}
    QMenu::item:selected {{ background:{k['sel']}; color:{k['sel_fg']}; }}
    QFrame#nav {{ background:{k['bg'] if swiss else k['nav_bg']};
        {('border-right:1px solid ' + k['fg'] + ';') if swiss else ''} }}
    QLabel#navCaption {{ color:{k['caption']}; font-size:9pt;
        padding:6px 6px 1px 6px; {'font-weight:700;' if swiss else ''} }}
    QPushButton#navItem {{ background:transparent; color:{k['nav_fg']};
        padding:5px 8px; border:0; border-radius:{radius}; font-size:10pt;
        {side_item if swiss else ''} {NAV_ITEM_QSS.get(look, '')} }}
    QPushButton#navItem:hover {{ background:{k['button_hover']}; }}
    QPushButton#navItem:checked {{ {side_sel if swiss else sel_css} }}
    QFrame#nav[navBeg="true"][mwStyle="Scope"] QPushButton#navItem:checked
        {{ border-bottom:2px solid {k['accent']}; }}
    {legacy_nav_focus}
    QToolButton#navGroup {{ background:transparent; color:{k['caption']};
        border:0; padding:4px 12px; font-weight:600; font-size:10.5pt;
        {("color:" + k['fg'] + "; font-weight:800;") if look == "Studio" else ""} }}
    QToolButton#navGroup:checked {{ color:{k['fg']}; border-bottom:2px solid
        {k['mark']}; }}
    QToolButton#navArrow {{ padding:2px 7px; }}
    {legacy_arrows}
    QFrame#navSep {{ background:{k['border']}; }}
    QFrame#pageHead {{ background:transparent; }}
    QLabel#pageFolio {{ {folio_css} }}
    QLabel#pageName {{ {name_css} }}
    QFrame#inspector {{ background:{k['card']}; border:1px solid
        {k['border']}; border-radius:{radius}; }}
    QLabel#inspectorTitle {{ font-size:12pt; font-weight:700; }}
    QLabel#levelChip {{ color:{k['muted']}; border:1px solid {k['border']};
        border-radius:{radius}; padding:1px 6px; font-size:9pt; }}
    QTextBrowser#inspectorText {{ background:{k['card']}; border:0;
        padding:0 8px; }}
    QFrame#statusBar {{ background:{k['status']}; border-top:1px solid
                        {k['border']}; }}
    QLabel#folio {{ color:{k['muted']}; }}
    QLabel#pageTitle {{ font-size:14pt; font-weight:700; }}
    QTableView, QTreeView, QListView, QTextBrowser {{ background:{k['card']};
        alternate-background-color:{k['stripe']}; border:1px solid
        {k['border']}; border-radius:{radius}; gridline-color:{k['border']};
        selection-background-color:{k['sel']};
        selection-color:{k['sel_fg']}; }}
    QTreeView::item, QListView::item {{ min-height:24px; padding:0 4px; }}
    QTableView::item {{ padding:0 8px; }}
    QTreeView::item:selected, QListView::item:selected {{
        background:{k['sel']}; color:{k['sel_fg']}; }}
    QTextBrowser#securityText {{ background:{k['bg']}; border:0; }}
    QHeaderView::section {{ background:{k['card']}; color:{k['muted']};
        border:0; border-bottom:1px solid {k['border']};
        padding:5px 6px; font-weight:600; }}
    QSplitter::handle {{ background:{k['bg']}; }}
    {table_qss(look, k)}
    QScrollBar:vertical {{ background:transparent; width:10px; margin:0; }}
    QScrollBar:horizontal {{ background:transparent; height:10px;
        margin:0; }}
    QScrollBar::handle {{ background:{k['border']}; border-radius:4px;
        min-height:24px; min-width:24px; }}
    QScrollBar::handle:hover {{ background:{k['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background:none; }}
    {modern_qss(k, look) if look else ""}
    {chrome_qss(k, look) if look else ""}
    {forms_qss(k, look) if look else ""}
    """


def table_qss(look, k):
    """Each style's table voice: the grid, the header rule, the stripe and
    the selection (the shell's share of a style's signature)."""
    serif = "'Iowan Old Style','Palatino Linotype','Georgia',serif"
    mono = "'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace"
    inverse = (f"QTreeView::item:selected, QTableView::item:selected {{"
               f" background:{k['accent']}; color:{k['bg']}; }}")
    return {
        "Swiss": f"""
    QTableView, QTreeView {{ alternate-background-color:{k['card']};
        border:0; border-top:2px solid {k['fg']}; }}
    QHeaderView::section {{ color:{k['fg']}; font-weight:800;
        border-bottom:2px solid {k['fg']}; }}""",
        "Atlas": f"""
    QHeaderView::section {{ font-family:{serif}; font-style:italic;
        font-weight:400; color:{k['fg']}; border-bottom:3px double
        {k['accent']}; }}
    QTableView, QTreeView {{ alternate-background-color:{k['card']};
        gridline-color:{k['stripe']}; }}""",
        "Blueprint": f"""
    QHeaderView::section {{ font-family:{mono}; font-size:9pt;
        color:{k['accent']}; background:{k['bg']}; border:0;
        border-right:1px solid {k['border']}; border-bottom:2px solid
        {k['accent']}; }}
    QTableView, QTreeView {{ border:1px solid {k['accent']};
        alternate-background-color:{k['card']}; }}""",
        "Scope": f"""
    QHeaderView::section {{ font-family:{mono}; color:{k['accent']};
        background:{k['bg']}; border-bottom:1px dotted {k['accent']}; }}
    QTableView, QTreeView {{ gridline-color:{k['stripe']};
        alternate-background-color:{k['card']}; }}""",
        "Studio": f"""
    QHeaderView::section {{ background:{k['fg']}; color:{k['bg']};
        font-weight:800; border:0; border-right:1px solid {k['bg']}; }}""",
        "Root": f"""
    QHeaderView::section {{ color:{k['muted']}; background:{k['bg']};
        border-bottom:1px solid {k['border']}; font-weight:400; }}
    QTableView, QTreeView {{ alternate-background-color:{k['card']};
        border:0; }}
    QTreeView::item:selected, QTableView::item:selected {{
        background:#a9afb8; color:#0c0d10; }}""",
        "Phosphor": f"""
    QHeaderView::section {{ color:{k['bg']}; background:{k['accent']};
        font-weight:700; border:0; }}
    {inverse}""",
    }.get(look, "")


# ---------------------------------------------------------------------------
#  the Modern controls (SH-03/04/05/06/17/18/23/24/30): one spec per style
# ---------------------------------------------------------------------------
_IMG_DIR = [None]
_IMG_CACHE = {}


def _glyph(kind, colour, size=16):
    """A small PNG for the QSS (a check tick, a radio dot, a sort arrow),
    written once into a temp folder; -> a url() path."""
    key = (kind, colour, size)
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    import tempfile
    if _IMG_DIR[0] is None:
        _IMG_DIR[0] = tempfile.mkdtemp(prefix="mwqt-img-")
    pm = QtGui.QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    c = QtGui.QColor(colour)
    s = size * 2
    if kind == "tick":
        pen = QtGui.QPen(c, s * .13, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawPolyline(QtGui.QPolygonF([
            QtCore.QPointF(s * .25, s * .52), QtCore.QPointF(s * .43, s * .70),
            QtCore.QPointF(s * .76, s * .32)]))
    elif kind == "dot":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QtCore.QRectF(s * .28, s * .28, s * .44, s * .44))
    elif kind in ("up", "down"):
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        y0, y1 = (s * .62, s * .34) if kind == "up" else (s * .34, s * .62)
        p.drawPolygon(QtGui.QPolygonF([
            QtCore.QPointF(s * .28, y0), QtCore.QPointF(s * .72, y0),
            QtCore.QPointF(s * .5, y1)]))
    p.end()
    path = os.path.join(_IMG_DIR[0], f"{kind}-{colour.lstrip('#')}.png")
    pm.save(path, "PNG")
    _IMG_CACHE[key] = path.replace("\\", "/")
    return _IMG_CACHE[key]


# the table skin of each style: header height, row height, zebra, header
# look, the selection tint share (the accent over the table), the rule
TABLE_SPEC = {
    "Sleek": dict(head=28, row=40, zebra=0.0, sel=0.16),
    "Signal / Voltage": dict(head=28, row=40, zebra=0.05, sel=0.14),
    "Atlas": dict(head=28, row=28, zebra=0.05, sel=0.14),
    "Scope": dict(head=28, row=28, zebra=0.05, sel=0.18),
    "Fiber": dict(head=28, row=32, zebra=0.04, sel=0.20),
    "Blueprint": dict(head=28, row=28, zebra=0.04, sel=0.14),
    "Studio": dict(head=28, row=32, zebra=0.04, sel=0.22),
    "Swiss": dict(head=28, row=32, zebra=0.0, sel=0.12),
    "Root": dict(head=28, row=28, zebra=0.0, sel=0.0),
    "Phosphor": dict(head=28, row=28, zebra=0.0, sel=0.20),
}

SCROLL = {   # style -> (thickness, radius, track?, thumb colour key)
    "Swiss": (6, 0), "Root": (10, 0), "Atlas": (8, 0), "Scope": (10, 0),
}

SERIF = "'Iowan Old Style','Palatino Linotype','Georgia','DejaVu Serif'," \
    "serif"
MONO = "'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace"


def modern_qss(k, look):
    """The Modern controls and tables from the tokens and METRICS: one
    height (32 px), one corner radius per style, real hover / pressed /
    disabled / checked states, the style's table skin and scrollbar. The
    focus ring is painted by the FocusRing overlay (it can offset, dot and
    never clip), so no `:focus` rule here changes a widget's size."""
    mt = metrics(look)
    r = int(mt["radius"])
    pill = look == "Sleek"
    rb = CONTROL_H // 2 if pill else r   # buttons: Sleek is a pill
    ri = 10 if pill else r               # inputs
    mix = mw._hex_mix
    fg, bg, card, accent = k["fg"], k["bg"], k["card"], k["accent"]
    edge = k["edge"]
    hover, pressed = k["hover"], k["pressed"]
    spec = TABLE_SPEC.get(look, TABLE_SPEC["Sleek"])
    tick = _glyph("tick", k["accent_fg"])
    dot = _glyph("dot", k["accent_fg"])
    tint = mix(bg if k["dark"] else card, accent, max(spec["sel"], .12))
    if look == "Swiss":
        tint = mix(card, fg, .14)           # the black-and-white sheet selects in grey, never a pink error row
    zebra = mix(card, fg, spec["zebra"]) if spec["zebra"] else card
    sel_row = (f"background:{tint}; color:{fg};" if spec["sel"]
               else f"background:{fg}; color:{bg};")
    thick, srad = SCROLL.get(look, (10, 5))
    thumb = {"Phosphor": mix(bg, accent, .55)}.get(look, k["border"])
    thumb_hover = k['muted'] if look != "Phosphor" else accent
    head_css = {
        "Sleek": f"color:{k['muted']}; font-size:12px; font-weight:600;"
                 f"border-bottom:1px solid {k['border']};",
        "Signal / Voltage": f"background:{fg}; color:{bg}; font-weight:800;"
                            f"text-transform:uppercase; font-size:12px;"
                            f"border:0;",
        "Atlas": f"font-family:{SERIF}; font-style:italic; font-weight:400;"
                 f"color:{fg}; background:{card};"
                 f"border-bottom:3px double {accent};",
        "Scope": f"font-family:{MONO}; color:{k['muted']}; background:{bg};"
                 f"border-bottom:1px dotted {k['muted']}; font-size:12px;",
        "Fiber": f"color:{k['muted']}; border-bottom:1px solid "
                 f"{mix(bg, accent, .5)};",
        "Blueprint": f"font-family:{MONO}; font-size:12px; color:{accent};"
                     f"background:{mix(bg, accent, .12)};"
                     f"border-bottom:2px solid {accent};"
                     f"border-right:1px solid {k['border']};",
        "Studio": f"background:{mix(bg, fg, .1) if k['dark'] else '#2a2825'};"
                  f"color:{'#f2f2f2'}; font-weight:700; border:0;"
                  f"border-bottom:2px solid {accent};",
        "Swiss": f"color:{fg}; font-weight:700; font-size:12px; border:0;"
                 f"border-bottom:2px solid {fg}; background:{bg};",
        "Root": f"color:{k['muted']}; background:{bg}; font-weight:400;"
                f"border-bottom:1px dashed {k['border']};",
        "Phosphor": f"color:{accent}; background:{bg}; font-weight:700;"
                    f"border-bottom:1px solid {accent};",
    }.get(look, "")
    table_border = {
        "Swiss": f"border:0; border-top:2px solid {fg};",
        "Blueprint": f"border:1.5px solid {accent};",
        "Root": "border:0;", "Phosphor": f"border:1px solid {mix(bg, accent, .4)};",
    }.get(look, f"border:1px solid {k['border']};")
    grid = {"Sleek": "transparent", "Swiss": k["border"], "Root": bg,
            "Phosphor": mix(bg, accent, .25),
            "Blueprint": mix(bg, accent, .35)}.get(look, k["border"])
    return f"""
    /* ---- controls: one height, one radius, real states --------------- */
    QPushButton, QToolButton, QComboBox, QLineEdit, QSpinBox {{
        min-height:{CONTROL_H - 2}px; max-height:{CONTROL_H - 2}px;
        padding:0 12px; }}
    QPushButton, QToolButton {{ background:{k['button']}; border:1px solid
        {k['border']}; border-radius:{rb}px; color:{fg}; }}
    QLineEdit, QComboBox, QSpinBox {{ background:{k['field']};
        border:1px solid {edge}; border-radius:{ri}px; padding:0 10px; }}
    QPushButton:hover, QToolButton:hover {{ background:{hover}; }}
    QPushButton:pressed, QToolButton:pressed {{ background:{pressed};
        padding-top:1px; }}
    QPushButton:checked, QToolButton:checked {{ background:{pressed};
        color:{fg}; border-color:{edge}; }}
    QPushButton:disabled, QToolButton:disabled, QComboBox:disabled,
    QLineEdit:disabled {{ color:{k['disabled']}; background:{mix(bg, fg, .04)};
        border:1px solid {mix(bg, fg, .14)}; }}
    QPushButton:focus, QToolButton:focus, QCheckBox:focus, QRadioButton:focus
        {{ border-color:{k['border']}; }}
    QPushButton#primary {{ background:{accent}; color:{k['accent_fg']};
        border:1px solid {accent}; font-weight:700; padding:0 20px;
        min-height:{PRIMARY_H - 2}px; max-height:{PRIMARY_H - 2}px; }}
    QPushButton#primary:hover {{ background:{mix(accent, fg, .12)}; }}
    QPushButton#primary:pressed {{ background:{mix(accent, bg, .0)};
        padding-top:1px; }}
    QPushButton#primary:disabled {{ background:transparent;
        color:{k['disabled']}; border:1px solid {k['border']}; }}
    QPushButton#stop {{ background:transparent; border:1px solid {edge}; }}
    QPushButton#stop:hover {{ background:{hover}; }}
    QPushButton#stop:disabled {{ border:1px solid transparent; }}
    QToolButton::menu-indicator, QPushButton::menu-indicator {{
        subcontrol-position:right center; right:6px; }}
    QComboBox::drop-down {{ border:0; width:22px; }}
    QMenu {{ background:{card}; border:1px solid {edge};
        padding:4px; border-radius:{min(ri, 8)}px; }}
    QMenu::item {{ padding:6px 18px; min-height:20px; }}
    QMenu::item:selected {{ background:{tint}; color:{fg}; }}
    /* the segmented control: ONE frame, the chosen part raised */
    QFrame#segmented {{ background:{k['field']}; border:1px solid {edge};
        border-radius:{rb}px; }}
    QToolButton#segment {{ background:transparent; border:1px solid transparent;
        border-radius:{max(rb - 2, 0)}px; color:{k['muted']};
        padding:0 14px; min-height:{CONTROL_H - 4}px;
        max-height:{CONTROL_H - 4}px; margin:1px; }}
    QToolButton#segment:hover {{ background:{hover}; color:{fg}; }}
    QToolButton#segment:checked {{ background:{mix(card, fg, .12)};
        color:{fg}; border:1px solid {edge}; font-weight:600; }}
    /* ---- check boxes and radios: empty when off, accent when on -------- */
    QCheckBox, QRadioButton {{ spacing:8px; padding:2px 6px;
        min-height:{CONTROL_H - 8}px; border:1px solid transparent; }}
    QCheckBox::indicator {{ width:16px; height:16px; border:2px solid {edge};
        background:{k['field']}; border-radius:{min(r, 3)}px; }}
    QCheckBox::indicator:hover {{ border-color:{fg}; }}
    QCheckBox::indicator:checked {{ background:{accent};
        border-color:{accent}; image:url({tick}); }}
    QRadioButton::indicator {{ width:16px; height:16px; border:2px solid
        {edge}; background:{k['field']}; border-radius:10px; }}
    QRadioButton::indicator:checked {{ background:{accent};
        border-color:{accent}; image:url({dot}); }}
    QCheckBox:disabled, QRadioButton:disabled {{ color:{k['disabled']}; }}
    QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{
        border-color:{k['disabled']}; background:transparent; }}
    /* ---- type roles: muted and notes are never below 12 px ------------- */
    QLabel#muted, QLabel#intro, QLabel#headerSubtitle,
    QLabel#statusFooter, QLabel#statusJob,
    QLabel#statusText, QLabel#stateText, QLabel#stateLead,
    QLabel#pageDetail {{ font-size:12px; }}
    QLabel#folio {{ font-size:13px; }}
    QLabel#navCaption {{ font-size:12px; }}
    QLabel#levelChip {{ font-size:12px; }}
    QLabel#keyHint {{ font-size:12px; }}
    QLabel#emptyTitle {{ font-size:16px; font-weight:600; }}
    QLabel#emptyBody {{ font-size:13px; color:{mix(fg, bg, .3)}; }}
    QLineEdit QToolButton {{ min-height:0; max-height:none; padding:0;
        border:0; background:transparent; min-width:0; }}
    /* ---- chrome: state line, bottom bar, nav arrows, separators -------- */
    QFrame#clusterSep {{ background:{k['border']}; }}
    QFrame#stateLine {{ background:transparent; border:0;
        border-radius:{CONTROL_H // 2 - 4}px; min-height:24px; }}
    QFrame#stateLine[mode="demo"], QFrame#stateLine[mode="kill"],
    QFrame#stateLine[mode="offline"], QFrame#stateLine[mode="session"] {{
        background:{mix(bg, k['warn'], .16)};
        border:1px solid {mix(bg, k['warn'], .55)}; }}
    QLabel#stateDot {{ border-radius:4px; background:{k['muted']}; }}
    QLabel#stateDot[mode="live"] {{ background:{k['good']}; }}
    QLabel#stateDot[mode="demo"], QLabel#stateDot[mode="kill"],
    QLabel#stateDot[mode="offline"], QLabel#stateDot[mode="session"] {{
        background:{k['warn']}; }}
    QLabel#stateLead {{ font-weight:600; font-size:12px; }}
    QPushButton#stateButton {{ background:transparent; border:0;
        color:{fg}; text-decoration:underline; font-size:12px;
        font-weight:600; min-height:22px; max-height:22px; padding:0 8px; }}
    QPushButton#stateButton:hover {{ background:{hover}; }}
    QFrame#statusBar {{ background:{k['status']}; border-top:1px solid
        {k['border']}; }}
    QFrame#firstRun {{ background:{mix(bg, k['warn'], .12)};
        border:1px solid {mix(bg, k['warn'], .5)}; border-radius:{min(r, 8)}px;
        margin:0 0 6px 0; }}
    QLabel#bannerText {{ background:transparent; font-size:13px; }}
    QPushButton#bannerAction {{ background:transparent; color:{fg};
        border:1px solid {fg}; font-weight:700; }}
    QToolButton#statusButton::menu-indicator {{ image:none; width:0; }}
    QToolButton#statusButton[unread="true"] {{ font-weight:700; }}
    QToolButton#statusButton {{ min-height:22px; max-height:22px;
        padding:0 10px; font-size:12px; border-radius:{min(rb, 12)}px; }}
    QToolButton#statusButton:checked {{ background:{pressed};
        border:1px solid {edge}; }}
    QPushButton#navItem {{ padding:0 9px; min-height:{CONTROL_H - 4}px;
        max-height:{CONTROL_H - 4}px; font-size:13px;
        {'border-radius:15px;' if pill else ''} }}
    QToolButton#navGroup {{ min-height:24px; max-height:24px; padding:0 12px;
        font-size:12px; }}
    QToolButton#navArrow {{ background:transparent; border:0;
        min-width:28px; max-width:28px; min-height:28px; max-height:28px;
        padding:0; color:{fg}; margin:0 2px; border-radius:{min(rb, 14)}px; }}
    QToolButton#navArrow:hover {{ background:{hover}; }}
    QToolButton#navArrow:disabled {{ color:{mix(bg, fg, .4)};
        background:transparent; border:0; }}
    QToolButton#inspectorClose {{ min-width:24px; max-width:24px;
        min-height:24px; max-height:24px; padding:0; border:0;
        background:transparent; }}
    QToolButton#inspectorClose:hover {{ background:{hover}; }}
    QFrame#inspector {{ background:{k['status']}; border:0;
        border-left:1px solid {edge}; border-radius:0px; }}
    QTextBrowser#inspectorText {{ background:{k['status']}; }}
    QFrame#header {{ background:{bg}; border-bottom:0; }}
    QPushButton#headerButton, QToolButton#headerButton {{ padding:0 12px; }}
    QLineEdit#search {{ padding:0 10px 0 4px; }}
    QLabel#pageDetail {{ color:{k['muted']}; }}
    QLabel#pageName {{ font-size:20px; }}
    /* ---- tables: the style's own skin ---------------------------------- */
    QTableView, QTreeView, QListView {{ background:{card};
        alternate-background-color:{zebra}; {table_border}
        gridline-color:{grid}; border-radius:0px; outline:0;
        selection-background-color:{tint}; selection-color:{fg}; }}
    QPlainTextEdit#packetHex {{ background:{card}; {table_border} border-radius:0px; }}
    QPlainTextEdit#packetHex[mwKbd="true"]:focus {{ border:1px solid {k['focus'] if 'focus' in k else accent}; }}
    QTableView::item, QTreeView::item, QListView::item {{ padding:0 8px; }}
    QTableView::item:selected, QTreeView::item:selected,
    QListView::item:selected {{ {sel_row} }}
    QTableView::item:hover, QTreeView::item:hover {{
        background:{mix(card, fg, .05)}; }}
    QHeaderView::section {{ {head_css} padding:0 8px;
        min-height:{spec['head']}px; max-height:{spec['head']}px; }}
    QHeaderView::up-arrow {{ image:url({_glyph('up', fg)}); width:8px;
        height:8px; subcontrol-position:right center; right:4px; }}
    QHeaderView::down-arrow {{ image:url({_glyph('down', fg)}); width:8px;
        height:8px; subcontrol-position:right center; right:4px; }}
    /* ---- scrollbars: overlay, quiet, the style's own ------------------- */
    QScrollBar:vertical {{ background:transparent; width:{thick}px;
        margin:0; }}
    QScrollBar:horizontal {{ background:transparent; height:{thick}px;
        margin:0; }}
    QScrollBar::handle {{ background:{thumb}; border-radius:{srad}px;
        min-height:28px; min-width:28px; }}
    QScrollBar::handle:hover, QScrollBar::handle:pressed {{
        background:{thumb_hover}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background:none; }}
    """


def chrome_qss(k, look):
    """The header and the capture row, each style's own: a band, a
    masthead, a title block, a transport, a text row, a command line."""
    mix = mw._hex_mix
    bg, fg, card, acc = k["bg"], k["fg"], k["card"], k["accent"]
    mono = "font-family:'Cascadia Mono','Consolas','DejaVu Sans Mono'," \
        "monospace;"
    H = "QFrame#header "
    HB = "QFrame#header QPushButton#headerButton, " \
        "QFrame#header QToolButton#headerButton"
    cap = 'QFrame#captureBar'
    cap_in = 'QFrame#captureBar[inHeader="true"]'
    quiet_in = f"{cap_in} {{ background:transparent; border:0; }}"
    strip = "QFrame#headerStrip"
    forms = {
        "Sleek": f"""
        {H} {{ background:{bg}; border:0; }}
        {strip} {{ background:{bg}; }}
        QLabel#headerTitle {{ font-size:18px; font-weight:600; }}
        {cap} {{ background:{mix(bg, fg, .035)}; border:0; }}
        {quiet_in}
        QLineEdit#search {{ border-radius:16px; min-width:300px;
            background:{mix(bg, fg, .04)}; border:1px solid {k['border']}; }}
        {HB} {{ background:transparent; border:1px solid transparent;
            color:{k['muted']}; }}
        {H} QToolButton#segment:checked {{ background:{mix(bg, fg, .16)}; color:{fg};
            border:1px solid {mix(bg, fg, .16)}; }}
        """,
        "Signal / Voltage": f"""
        {H} {{ background:{fg}; border:0; border-bottom:4px solid {acc}; }}
        {strip} {{ background:{acc}; }}
        {H} QLabel {{ color:{bg}; }}
        QLabel#headerTitle {{ font-size:17px; font-weight:800;
            color:{bg}; }}
        {HB} {{ background:transparent; color:{bg}; border:1px solid {bg};
            border-radius:0; font-weight:700; }}
        {H} QFrame#segmented {{ background:transparent;
            border:2px solid {bg}; border-radius:0; }}
        {H} QToolButton#segment {{ background:transparent; color:{bg};
            border:0; border-radius:0; }}
        {H} QToolButton#segment:checked {{ background:{bg}; color:{fg};
            border:0; font-weight:800; }}
        {H} QLineEdit#search {{ background:{bg}; color:{fg};
            border:1px solid {bg}; border-radius:0; }}
        QWidget#toolbar QLabel#muted {{ color:{mix(k['muted'], fg, .2)}; }}
        {H} QPushButton:disabled, {H} QToolButton:disabled,
        {H} QPushButton#stop:disabled {{
            background:transparent; color:{mix(fg, bg, .45)};
            border:2px solid {mix(fg, bg, .55)}; }}
        {cap} {{ background:{mix(bg, fg, .08)}; border:0;
            border-bottom:2px solid {fg}; }}
        {cap} QPushButton#stop {{ background:transparent; color:{fg};
            border:2px solid {fg}; font-weight:700;
            min-height:{CONTROL_H - 4}px; max-height:{CONTROL_H - 4}px; }}
        {cap} QPushButton#stop:hover {{ background:{mix(bg, fg, .15)}; }}
        {cap_in} QPushButton#stop {{
            background:transparent; color:{bg}; border:2px solid {bg};
            font-weight:700; min-height:{CONTROL_H - 4}px;
            max-height:{CONTROL_H - 4}px; }}
        {cap_in} QPushButton#stop:hover {{
            background:{mix(fg, bg, .15)}; }}
        {cap} QPushButton#stop:disabled {{ background:transparent;
            color:{mix(fg, bg, .4)}; border:2px solid {mix(fg, bg, .6)}; }}
        {quiet_in}
        """,
        "Atlas": f"""
        {H} {{ background:{card}; border:0; border-bottom:3px double {acc}; }}
        {strip} {{ background:{card}; }}
        QLabel#headerTitle {{ font-family:{SERIF}; font-size:26px;
            font-style:italic; font-weight:400; }}
        {HB} {{ background:transparent; border:1px solid transparent;
            border-radius:0; font-family:{SERIF}; font-style:italic;
            font-size:14px; }}
        QLineEdit#search {{ background:transparent;
            border:1px solid transparent;
            border-bottom:1px solid {k['border']}; border-radius:0;
            font-family:{SERIF}; font-style:italic; min-width:180px; }}
        {cap} {{ background:{bg}; border:0;
            border-bottom:1px solid {k['border']}; }}
        {quiet_in}
        """,
        "Scope": f"""
        {H} {{ background:{bg}; border:0; border-bottom:1px dotted {acc}; }}
        {strip} {{ background:{bg}; }}
        QLabel#headerTitle {{ {mono} font-size:14px;
            color:{acc}; font-weight:700; }}
        {HB} {{ background:transparent; border:1px solid {k['border']};
            border-radius:0; {mono} font-size:12px; color:{acc}; }}
        {cap} {{ background:{bg}; border:0; border-bottom:1px solid {acc}; }}
        {quiet_in}
        QPushButton, QToolButton {{ {mono} font-size:12px; }}
        QPushButton#helpAction {{ background:transparent; border:1px solid {mix(bg, acc, .5)}; border-radius:0; padding:0 10px; }}
        QPushButton#helpAction:hover {{ border-color:{acc}; color:{acc}; }}
        {H} QLineEdit#search, {cap} QLineEdit#capFilter, {cap} QComboBox {{
            border:1px solid {k['border']}; min-height:{CONTROL_H - 2}px; max-height:{CONTROL_H - 2}px; }}
        {H} QLineEdit#search:hover, {cap} QLineEdit#capFilter:hover,
        {cap} QComboBox:hover {{ border-color:{acc}; }}
        """,
        "Fiber": f"""
        {H} {{ background:{mix(bg, acc, .15)}; border:0;
            border-bottom:1px solid {mix(bg, acc, .45)}; }}
        {strip} {{ background:{mix(bg, acc, .15)}; }}
        QFrame#statusBar {{ background:{mix(bg, acc, .18)}; }}
        QFrame#statusBar QLabel#muted {{ color:{mix(k['muted'], fg, .25)}; }}
        QLabel#headerTitle {{ {mono} font-size:15px; color:{acc};
            font-weight:500; }}
        {cap} {{ background:{mix(bg, acc, .10)}; border:0;
            border-top:1px solid {mix(bg, acc, .45)};
            border-bottom:1px solid {mix(bg, acc, .3)}; }}
        QFrame#nav {{ background:{mix(bg, acc, .16)}; border:0;
            border-top:1px solid {mix(bg, acc, .25)};
            border-bottom:1px solid {mix(bg, acc, .5)}; }}
        QFrame#body {{ background:{mix(bg, acc, .07)}; }}
        {quiet_in}
        {HB} {{ background:transparent; border:1px solid {mix(bg, acc, .4)};
            border-radius:6px; color:{acc}; }}
        """,
        "Blueprint": f"""
        {H} {{ background:{bg}; border:0; border-bottom:2px solid {acc}; }}
        {strip} {{ background:{bg}; }}
        QLabel#headerTitle {{ {mono} font-size:12px; letter-spacing:3px;
            color:{acc}; border:1.5px solid {acc}; padding:3px 10px; }}
        {HB} {{ background:transparent; border:1px solid {acc};
            border-radius:0; {mono} font-size:12px; color:{acc}; }}
        {cap} {{ background:{mix(bg, acc, .08)}; border:0;
            border-bottom:1px dashed {acc}; }}
        {quiet_in}
        """,
        "Studio": f"""
        {H} {{ background:{mix(bg, fg, .08) if k['dark'] else '#2a2825'};
            border:0; }}
        {strip} {{ background:#55514a; }}
        {H} QLabel {{ color:#f2f2f2; }}
        QLabel#headerTitle {{ font-size:15px; font-weight:800;
            color:#f2f2f2; }}
        {HB} {{ background:#3a3733; color:#f2f2f2; border:1px solid #55514a;
            border-radius:4px; font-weight:700; }}
        {H} QFrame#segmented {{ background:#1f1d1b; border:1px solid #55514a; }}
        {H} QToolButton#segment {{ color:#d8d2c8; background:transparent;
            border:0; }}
        {H} QToolButton#segment:checked {{ color:#fff; background:#3a3733;
            border-bottom:3px solid #b9b3a8; }}
        {cap} {{ background:{mix(bg, fg, .13)}; border:0;
            border-bottom:1px solid {k['border']}; }}
        {quiet_in}
        QPushButton#primary {{ font-weight:800; }}
        """,
        "Swiss": f"""
        {H} {{ background:{bg}; border:0; border-bottom:3px solid {fg}; }}
        {strip} {{ background:{bg}; }}
        QLabel#headerTitle {{ font-size:24px; font-weight:800;
            letter-spacing:-1px; }}
        {HB} {{ background:transparent; border:1px solid transparent;
            border-radius:0; text-decoration:underline; font-weight:500;
            padding:0 6px; }}
        {H} QToolButton#segment {{ background:transparent; border:0;
            border-radius:0; font-weight:500; }}
        {H} QToolButton#segment:checked {{ background:transparent;
            font-weight:800; border-bottom:2px solid {acc}; }}
        {cap} {{ background:{bg}; border:0;
            border-bottom:1px solid {k['border']}; }}
        {quiet_in}
        QFrame#nav QPushButton#navItem {{ min-height:30px; max-height:30px;
            padding:0 12px 0 5px; font-size:13px; }}
        QFrame#nav QLabel#navCaption {{ padding:16px 6px 5px 5px;
            font-size:12px; font-weight:800; }}
        QFrame#nav[navShort="true"] QPushButton#navItem {{ min-height:26px;
            max-height:26px; }}
        QFrame#nav[navShort="true"] QLabel#navCaption {{
            padding:8px 6px 2px 5px; }}
        QFrame#nav[navDense="true"] QPushButton#navItem {{ min-height:22px;
            max-height:22px; font-size:12px; }}
        QFrame#nav[navDense="true"] QLabel#navCaption {{
            padding:4px 6px 0 5px; font-size:11px; }}
        QScrollArea#navScroll, QWidget#navNames {{ background:transparent;
            border:0; }}
        QWidget#railRun[short="true"] QPushButton {{ min-height:34px;
            max-height:34px; }}
        QWidget#railRun QPushButton {{ min-height:40px; max-height:40px;
            border-radius:0; font-weight:700; text-align:center; }}
        QFrame#railRun QPushButton#stop, QWidget#railRun QPushButton#stop {{
            background:transparent; border:1px solid {fg}; }}
        """,
        "Root": f"""
        QFrame#nav[inStatus="true"] {{ background:transparent; }}
        QFrame#statusBar QPushButton#navItem {{ min-height:22px;
            max-height:22px; padding:0 6px; }}
        QFrame#statusBar QToolButton#navArrow {{ min-height:22px;
            max-height:22px; }}
        {H} {{ background:{bg}; border:0; border-bottom:1px dashed
            {k['border']}; }}
        {strip} {{ background:{bg}; }}
        QLabel#headerTitle {{ font-size:15px; font-weight:700; color:{acc}; }}
        QWidget, {H} QWidget, {cap} QWidget, QFrame#statusBar QWidget, QLabel#pageDetail {{ {mono} }}
        {H} QLabel#headerSubtitle {{ font-size:12px; }}
        {cap} {{ background:{bg}; border:0; }}
        {quiet_in}
        QPushButton, QToolButton {{ background:transparent; border:1px solid transparent;
            border-radius:0; padding:0 6px; }}
        QPushButton:hover, QToolButton:hover {{ background:{fg}; color:{bg}; }}
        QPushButton#primary {{ background:{fg}; color:{bg};
            border:1px solid {fg}; font-weight:700; }}
        QPushButton#primary:hover {{ background:{mix(fg, bg, .16)};
            color:{bg}; }}
        QPushButton#primary:disabled {{ background:transparent;
            color:{k['disabled']}; border:1px dashed {mix(bg, fg, .35)}; }}
        QPushButton#stop {{ background:transparent; color:{fg};
            border:1px solid {fg}; }}
        QPushButton#stop:hover {{ background:{fg}; color:{bg}; }}
        QPushButton#helpAction {{ border:1px solid {mix(bg, fg, .5)}; padding:0 10px; }}
        QPushButton#stop:disabled {{ background:transparent;
            color:{k['disabled']}; border:1px dashed {mix(bg, fg, .35)}; }}
        QToolButton#segment:checked {{ background:{mix(fg, bg, .24)}; border:0;
            color:{bg}; font-weight:700; }}
        QFrame#nav QPushButton#navItem:checked,
        QFrame#nav[navBeg="true"][navKind="tmux"] QPushButton#navItem:checked {{
            background:{mix(fg, bg, .24)}; color:{bg}; }}
        QToolButton#segment:!checked {{ border:1px solid {mix(bg, fg, .5)}; color:{mix(bg, fg, .8)}; }}
        QLineEdit#search, QLineEdit#capFilter {{ background:transparent;
            border:1px solid transparent; border-bottom:1px solid {fg};
            border-radius:0;
            padding:0 4px; }}
        QPushButton::menu-indicator {{ image:none; width:0; }}
        QFrame#segmented {{ border:0; background:transparent; }}
        """,
        "Phosphor": f"""
        {H} {{ background:{bg}; border:0; border-bottom:1px solid
            {mix(bg, acc, .5)}; }}
        {strip} {{ background:{bg}; }}
        QWidget, {H} QWidget, {cap} QWidget, QFrame#statusBar QWidget, QLabel#pageDetail {{ {mono} }}
        QLabel#headerTitle {{ font-size:15px; letter-spacing:3px;
            color:{acc}; }}
        {cap} {{ background:{bg}; border:0; }}
        {quiet_in}
        QPushButton, QToolButton {{ background:transparent; border:1px solid transparent;
            border-radius:0; padding:0 6px; color:{acc}; }}
        QPushButton:hover, QToolButton:hover {{ background:{acc};
            color:{bg}; }}
        QPushButton#primary {{ background:{acc}; color:{bg};
            border:1px solid {acc}; font-weight:700; }}
        QPushButton#primary:hover {{ background:{mix(acc, bg, .15)}; }}
        QPushButton#helpAction {{ border:1px solid {mix(bg, acc, .5)}; padding:0 10px; }}
        QToolButton#segment:checked {{ background:{mix(bg, acc, .32)}; color:{acc};
            border:1px solid {acc}; font-weight:700; }}
        QToolButton#segment:!checked {{ border:1px solid {mix(bg, acc, .5)}; color:{acc}; }}
        QLineEdit#search, QLineEdit#capFilter {{ background:transparent;
            border:1px solid transparent;
            border-bottom:1px solid {mix(bg, acc, .6)};
            border-radius:0; padding:0 4px; color:{acc}; }}
        QPushButton::menu-indicator {{ image:none; width:0; }}
        QFrame#segmented {{ border:0; background:transparent; }}
        """,
    }
    return forms.get(look, "") + \
        _nav_shape_qss(look) + \
        (ROOT_BEGINNER_NAV.format(k=k) if look == "Root" else "") + \
        (TERMINAL_VOICE % _mono_family() if look in ("Root", "Phosphor") else "") + \
        """QFrame#nav[navKind="top"] QPushButton#navItem,
        QFrame#nav[navKind="line"] QPushButton#navItem {
            min-height:32px; max-height:32px; }""" + \
        "QToolButton#headerButton::menu-indicator { image:none; width:0; }" \
        "QPushButton#stateButton { min-height:24px; max-height:24px; padding-top:0; padding-bottom:0; }"


# Root, Beginner: the window list is a row of its own above the status line
# (tmux keeps it at the bottom), big enough to press
ROOT_BEGINNER_NAV = """
    QFrame#nav[navBeg="true"][navKind="tmux"] QPushButton#navItem {{
        min-height:34px; max-height:34px; font-size:14px; padding:0 12px; }}
    QFrame#nav[navBeg="true"][navKind="tmux"] QPushButton#navItem:hover {{
        background:{k[pressed]}; }}
    QFrame#nav[navBeg="true"][navKind="tmux"] QPushButton#navItem:checked {{
        color:{k[bg]}; }}
"""


# Root, Phosphor: the tagline and the view list speak mono too (imp-C-02). The installed face by name, since a sheet's
# first family gets no fallback; a size down, so the list stays on one row
TERMINAL_VOICE = """
    QFrame#header QLabel#headerSubtitle, QFrame#nav QPushButton#navItem,
    QFrame#statusBar QPushButton#navItem, QFrame#nav QToolButton#navGroup,
    QFrame#statusBar QToolButton#navGroup { font-family:'%s'; font-size:11px; }
"""


def _nav_shape_qss(look):
    """The item's own box, where NavBar.paintEvent (or Signal's lamp) draws
    the shape: no second mark from the shared rules."""
    bare = "border:0; background:transparent; border-radius:0;"
    item = 'QFrame#nav[navKind="top"] QPushButton#navItem'
    if look == "Sleek":
        return f"{item} {{ border-radius:16px; }}"
    if look in ("Scope", "Fiber", "Blueprint", "Signal / Voltage"):
        return (f"{item} {{ {bare} }} {item}:checked {{ {bare} }}"
                f'QFrame#nav[navBeg="true"][navKind="top"] '
                f"QPushButton#navItem:checked {{ {bare} }}")
    return ""


# ---------------------------------------------------------------------------
#  native controls, each style's own form (check boxes, radios, fields,
#  combo boxes, spin boxes, scroll bars, menus, tips, group frames, the
#  example-data note): no style shows a stock Qt control
# ---------------------------------------------------------------------------
_CTL_CACHE = {}


def _mono_family():
    fams = QtGui.QFontDatabase.families()
    for f in ("Cascadia Mono", "Consolas", "DejaVu Sans Mono",
              "Liberation Mono", "Noto Sans Mono"):
        if f in fams:
            return f
    return QtGui.QFontDatabase.systemFont(
        QtGui.QFontDatabase.FixedFont).family()


def _ctl_png(look, kind, state, k):
    """One control image (an indicator or an arrow) in the style's form,
    drawn at 3x and scaled down so it is crisp at 1x; -> a url() path.
    kind: check, radio, arrow-down, arrow-up. state: off, off_h, on, on_h,
    dis_off, dis_on (indicators); '' for arrows."""
    key = (look, kind, state, k["fg"], k["bg"], k["accent"], k["edge"])
    if key in _CTL_CACHE:
        return _CTL_CACHE[key]
    import tempfile
    if _IMG_DIR[0] is None:
        _IMG_DIR[0] = tempfile.mkdtemp(prefix="mwqt-img-")
    S = 3
    mix = mw._hex_mix
    fg, bg, accent, afg = k["fg"], k["field"], k["accent"], k["accent_fg"]
    edge, muted, dis = k["edge"], k["muted"], k["disabled"]
    on = state.endswith("on")
    hov = state.endswith("_h")
    off_dis = state.startswith("dis")
    arrow = kind.startswith("arrow")
    if arrow:
        w, h = 14, 14
    elif look in ("Root", "Phosphor"):
        w, h = 28, 18
    elif look == "Studio" and kind == "check":
        w, h = 34, 18
    elif look == "Scope" and kind == "check":
        w, h = 22, 18
    else:
        w, h = 18, 18
    pm = QtGui.QPixmap(w * S, h * S)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setRenderHint(QtGui.QPainter.TextAntialiasing)
    p.scale(S, S)
    C = QtGui.QColor

    def pen(col, wd=1.0, cap=Qt.FlatCap):
        return QtGui.QPen(C(col), wd, Qt.SolidLine, cap, Qt.MiterJoin)

    line = dis if off_dis else (fg if hov else edge)
    ink = dis if off_dis else accent
    box = QtCore.QRectF(1.5, 1.5, w - 3, h - 3)
    sq = QtCore.QRectF((w - 16) / 2, 1, 16, 16)

    def tick(col, wd=2.0, rect=None, cap=Qt.RoundCap):
        r = rect or sq
        p.setPen(QtGui.QPen(C(col), wd, Qt.SolidLine, cap, Qt.RoundJoin))
        p.drawPolyline(QtGui.QPolygonF([
            QtCore.QPointF(r.left() + r.width() * .24, r.top() + r.height() * .54),
            QtCore.QPointF(r.left() + r.width() * .42, r.top() + r.height() * .72),
            QtCore.QPointF(r.left() + r.width() * .78, r.top() + r.height() * .30)]))

    if arrow:                                 # ---- arrows ----------------
        up = kind == "arrow-up"
        col = muted if not off_dis else dis
        col = fg if hov else col
        if look in ("Root", "Phosphor", "Scope"):
            f = QtGui.QFont(_mono_family())
            f.setPixelSize(13)
            f.setBold(True)
            p.setFont(f)
            p.setPen(C(accent if look != "Root" else fg))
            glyph = {"Root": "^v", "Phosphor": "▲▼",
                     "Scope": "▴▾"}[look]
            ch = glyph[0 if up else 1]
            p.drawText(QtCore.QRectF(0, 0, w, h), Qt.AlignCenter, ch)
        elif look in ("Signal / Voltage", "Swiss", "Blueprint"):
            p.setPen(Qt.NoPen)
            p.setBrush(C(fg if look != "Blueprint" else accent))
            cx, cy = w / 2, h / 2
            tri = [(cx - 4, cy + 2.5), (cx + 4, cy + 2.5), (cx, cy - 2.5)] \
                if up else [(cx - 4, cy - 2.5), (cx + 4, cy - 2.5),
                            (cx, cy + 2.5)]
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*t) for t in tri]))
        elif look == "Studio":                # the up/down stepper
            p.setPen(Qt.NoPen)
            p.setBrush(C(col))
            cx = w / 2
            p.drawPolygon(QtGui.QPolygonF([
                QtCore.QPointF(cx - 3.5, 6), QtCore.QPointF(cx + 3.5, 6),
                QtCore.QPointF(cx, 2.5)]))
            p.drawPolygon(QtGui.QPolygonF([
                QtCore.QPointF(cx - 3.5, 8), QtCore.QPointF(cx + 3.5, 8),
                QtCore.QPointF(cx, 11.5)]))
        else:                                 # Sleek, Fiber, Atlas: chevron
            p.setPen(QtGui.QPen(C(accent if look == "Fiber" else col),
                                1.6 if look != "Atlas" else 1.1,
                                Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            cx, cy = w / 2, h / 2
            pts = [(cx - 3.5, cy + 1.5), (cx, cy - 2), (cx + 3.5, cy + 1.5)] \
                if up else [(cx - 3.5, cy - 1.5), (cx, cy + 2),
                            (cx + 3.5, cy - 1.5)]
            p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*t) for t in pts]))
    elif look in ("Root", "Phosphor"):        # ---- [x] and (*) -----------
        f = QtGui.QFont(_mono_family())
        f.setPixelSize(15)
        f.setBold(on)
        p.setFont(f)
        if look == "Root":
            col = dis if off_dis else (accent if hov else fg)
            txt = {"check": ("[x]" if on else "[ ]"),
                   "radio": ("(*)" if on else "( )")}[kind]
        else:
            col = dis if off_dis else (
                accent if (on or hov) else mix(bg, accent, .55))
            txt = {"check": ("[■]" if on else "[ ]"),
                   "radio": ("(●)" if on else "( )")}[kind]
        p.setPen(C(col))
        p.drawText(QtCore.QRectF(0, 0, w, h), Qt.AlignCenter, txt)
    elif look == "Studio":                    # ---- switch and LED --------
        if kind == "check":                   # a hardware toggle
            tr = QtCore.QRectF(1.5, 3, w - 3, h - 6)
            p.setPen(pen(mix(bg, "#000000", .4) if not off_dis else dis))
            p.setBrush(C(accent if on and not off_dis else
                         mix(bg, fg, .12)))
            p.drawRoundedRect(tr, tr.height() / 2, tr.height() / 2)
            kx = w - 1.5 - 7.5 - 1 if on else 1.5 + 1
            p.setPen(pen(mix(bg, "#000000", .5)))
            p.setBrush(C("#f2f2f2" if not off_dis else mix(bg, fg, .3)))
            p.drawEllipse(QtCore.QRectF(kx, 4, 7.5, 7.5 + 2))
        else:                                 # an LED in a bezel
            p.setPen(pen(mix(bg, "#000000", .5), 2.0))
            p.setBrush(C(mix(bg, fg, .08)))
            p.drawEllipse(box.adjusted(.5, .5, -.5, -.5))
            if on:
                grad = QtGui.QRadialGradient(w / 2, h / 2, 6)
                grad.setColorAt(0, C(mix(accent, "#ffffff", .5)))
                grad.setColorAt(1, C(accent))
                p.setPen(Qt.NoPen)
                p.setBrush(grad)
                p.drawEllipse(QtCore.QRectF(4, 4, 10, 10))
    elif look == "Swiss":
        if kind == "check":
            p.setPen(pen(fg if not off_dis else dis, 2.0))
            p.setBrush(C(fg) if on and not off_dis else C(bg))
            p.drawRect(sq.adjusted(1, 1, -1, -1))
            if on:
                tick(bg, 2.2, sq, Qt.SquareCap)
        else:
            p.setPen(pen(fg if not off_dis else dis, 2.0))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(sq.adjusted(1, 1, -1, -1))
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(C(accent if not off_dis else dis))
                p.drawEllipse(QtCore.QRectF(5, 5, 8, 8))
    elif look == "Signal / Voltage":          # a board: heavy, filled
        if kind == "check":
            p.setPen(pen(fg if not off_dis else dis, 3.0))
            p.setBrush(C(accent) if on and not off_dis else C(bg))
            p.drawRect(sq.adjusted(1.5, 1.5, -1.5, -1.5))
            if on:
                tick(fg, 2.6, sq, Qt.SquareCap)
        else:
            p.setPen(pen(fg if not off_dis else dis, 3.0))
            p.setBrush(C(accent) if on and not off_dis else C(bg))
            p.drawEllipse(sq.adjusted(1.5, 1.5, -1.5, -1.5))
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(C(fg))
                p.drawEllipse(QtCore.QRectF(6.5, 6.5, 5, 5))
    elif look == "Atlas":                     # engraved: a double rule
        c = fg if not off_dis else dis
        if kind == "check":
            p.setPen(pen(c, 1.0))
            p.setBrush(C(bg))
            p.drawRect(sq.adjusted(.5, .5, -.5, -.5))
            p.setBrush(Qt.NoBrush)
            p.setPen(pen(mix(bg, c, .55), 0.8))
            p.drawRect(sq.adjusted(3, 3, -3, -3))
            if on:
                p.setPen(QtGui.QPen(C(accent if not off_dis else dis), 1.5,
                                    Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline(QtGui.QPolygonF([
                    QtCore.QPointF(3.5, 9.5), QtCore.QPointF(7, 14),
                    QtCore.QPointF(15.5, 1.5)]))
        else:
            p.setPen(pen(c, 1.0))
            p.setBrush(C(bg))
            p.drawEllipse(sq.adjusted(.5, .5, -.5, -.5))
            p.setBrush(Qt.NoBrush)
            p.setPen(pen(mix(bg, c, .55), 0.8))
            p.drawEllipse(sq.adjusted(3, 3, -3, -3))
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(C(accent if not off_dis else dis))
                p.drawEllipse(QtCore.QRectF(6, 6, 6, 6))
    elif look == "Blueprint":                 # drafting: thin lines, a cross
        c = accent if not off_dis else dis
        if kind == "check":
            p.setPen(pen(c, 1.0))
            p.setBrush(Qt.NoBrush)
            r = sq.adjusted(2, 2, -2, -2)
            p.drawRect(r)
            p.setPen(pen(c, 0.8))
            for x, y, dx, dy in ((r.left(), r.top(), -2, 0),
                                 (r.right(), r.bottom(), 2, 0)):
                p.drawLine(QtCore.QPointF(x + dx, y), QtCore.QPointF(x, y))
            if on:
                p.setPen(pen(c, 1.4, Qt.SquareCap))
                p.drawLine(r.topLeft(), r.bottomRight())
                p.drawLine(r.topRight(), r.bottomLeft())
        else:
            p.setPen(pen(c, 1.0))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(sq.adjusted(2.5, 2.5, -2.5, -2.5))
            p.setPen(pen(c, 0.8))
            p.drawLine(QtCore.QPointF(1, 9), QtCore.QPointF(17, 9))
            p.drawLine(QtCore.QPointF(9, 1), QtCore.QPointF(9, 17))
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(C(c))
                p.drawEllipse(QtCore.QRectF(6.5, 6.5, 5, 5))
    elif look == "Scope":                     # corner brackets, a lit core
        c = accent if (not off_dis and (on or hov)) else (
            dis if off_dis else muted)
        r = QtCore.QRectF(2, 2.5, w - 4, h - 5)
        if kind == "check":
            p.setPen(pen(c, 1.6))
            a = 4.5
            for cx_, cy_, sx, sy in ((r.left(), r.top(), 1, 1),
                                     (r.right(), r.top(), -1, 1),
                                     (r.left(), r.bottom(), 1, -1),
                                     (r.right(), r.bottom(), -1, -1)):
                p.drawPolyline(QtGui.QPolygonF([
                    QtCore.QPointF(cx_ + sx * a, cy_),
                    QtCore.QPointF(cx_, cy_),
                    QtCore.QPointF(cx_, cy_ + sy * a)]))
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(C(c))
                p.drawRect(QtCore.QRectF(w / 2 - 4, h / 2 - 4, 8, 8))
        else:
            cx, cy, d = w / 2 + 0, h / 2, 7
            dia = QtGui.QPolygonF([
                QtCore.QPointF(cx, cy - d), QtCore.QPointF(cx + d, cy),
                QtCore.QPointF(cx, cy + d), QtCore.QPointF(cx - d, cy)])
            p.setPen(pen(c, 1.5))
            p.setBrush(C(c) if on else Qt.NoBrush)
            p.drawPolygon(dia)
    elif look == "Fiber":                     # a lit node on a trace
        c = accent if not off_dis else dis
        r = QtCore.QRectF(2, 2, 14, 14)
        if kind == "check":
            p.setPen(pen(c if (on or hov) else mix(bg, c, .55), 1.4))
            p.setBrush(C(mix(bg, c, .22)) if on else Qt.NoBrush)
            p.drawRoundedRect(r, 5, 5)
            if on:
                tick(c, 1.8, r)
        else:
            p.setPen(pen(c if (on or hov) else mix(bg, c, .55), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r)
            if on:
                halo = QtGui.QRadialGradient(9, 9, 6)
                halo.setColorAt(0, C(c))
                halo.setColorAt(1, C(mix(bg, c, .15)))
                p.setPen(Qt.NoPen)
                p.setBrush(halo)
                p.drawEllipse(QtCore.QRectF(5, 5, 8, 8))
    else:                                     # Sleek: soft rounded
        c = line
        if kind == "check":
            p.setPen(pen(accent if on and not off_dis else c, 1.5))
            p.setBrush(C(accent) if on and not off_dis else C(bg))
            p.drawRoundedRect(sq.adjusted(1, 1, -1, -1), 4.5, 4.5)
            if on:
                tick(afg if not off_dis else bg, 2.0, sq)
        else:
            p.setPen(pen(accent if on and not off_dis else c, 1.5))
            p.setBrush(C(bg))
            p.drawEllipse(sq.adjusted(1, 1, -1, -1))
            if on:
                p.setPen(Qt.NoPen)
                p.setBrush(C(ink))
                p.drawEllipse(QtCore.QRectF(5, 5, 8, 8))
    p.end()
    img = pm.toImage().scaled(w, h, Qt.IgnoreAspectRatio,
                              Qt.SmoothTransformation)
    name = "ctl-{}-{}-{}-{}.png".format(
        re.sub(r"\W", "", look), kind, state or "x",
        abs(hash((fg, bg, accent, edge))) % 10 ** 8)
    path = os.path.join(_IMG_DIR[0], name)
    img.save(path, "PNG")
    _CTL_CACHE[key] = (path.replace("\\", "/"), w, h)
    return _CTL_CACHE[key]



def _demo_look(look, k, bg, fg, accent, mix):
    """The demo banner and the status bar's demo pill, in each look's own
    colour and form (never one shared amber). Words: banner_words()."""
    card = k["card"]
    afg = k["accent_fg"]
    D = 'QFrame#stateLine[mode="demo"]'
    forms = {
        "Sleek": (f"background:{mix(bg, fg, .05)}; border:1px solid "
                  f"{k['border']}; border-radius:10px;",
                  f"background:{mix(bg, accent, .12)}; border:1px solid "
                  f"{mix(bg, accent, .4)}; border-radius:12px;"),
        "Signal / Voltage": (
            f"background:{k['field']}; border:0; border-left:8px solid "
            f"{accent}; border-bottom:2px solid {fg}; border-radius:0;",
            f"background:{accent}; border:2px solid {fg}; border-radius:0;"),
        "Atlas": (f"background:{card}; border:0; border-left:3px double "
                  f"{accent}; border-radius:0;",
                  f"background:transparent; border:0; border-bottom:1px "
                  f"double {accent}; border-radius:0;"),
        "Blueprint": (f"background:transparent; border:1px dashed {accent};"
                      f"border-radius:0;",
                      f"background:transparent; border:1px dashed {accent};"
                      f"border-radius:0;"),
        "Swiss": (f"background:transparent; border:0; border-top:2px solid "      # a notice, not a warning: black, red is for danger (hal-A-R4-06)
                  f"{fg}; border-bottom:1px solid {fg}; "
                  f"border-radius:0;",
                  f"background:transparent; border:0; border-left:4px solid"
                  f" {accent}; border-radius:0;"),
        "Scope": (f"background:transparent; border:0; border-left:1px solid "
                  f"{accent}; border-right:1px solid {accent}; "
                  f"border-radius:0;",
                  f"background:transparent; border:1px solid {accent}; "
                  f"border-radius:0;"),
        "Fiber": (f"background:{mix(bg, accent, .08)}; border:1px solid "
                  f"{mix(bg, accent, .45)}; border-radius:12px;",
                  f"background:{mix(bg, accent, .12)}; border:1px solid "
                  f"{mix(bg, accent, .5)}; border-radius:12px;"),
        "Studio": (f"background:{mix(bg, fg, .06)}; border:1px solid "
                   f"{k['border']}; border-bottom:2px solid {accent}; "
                   f"border-radius:4px;",
                   f"background:{mix(bg, fg, .08)}; border:1px solid "
                   f"{k['border']}; border-radius:3px;"),
        "Root": ("background:transparent; border:0; border-radius:0;",
                 "background:transparent; border:0; border-radius:0;"),
        "Phosphor": ("background:transparent; border:0; border-radius:0;",
                     "background:transparent; border:0; border-radius:0;"),
    }
    banner, pill = forms.get(look, (None, None))
    if banner is None:
        return ""
    # Signal's chip is a solid block of accent: the way out of the demo takes
    # the lead words' own ink (the page's ink vanished on the lime)
    signal_exit = ""
    if look == "Signal / Voltage":
        signal_exit = (f"{D} QPushButton#stateButton {{ color:{afg}; }}\n"
                       f"    {D} QPushButton#stateButton:hover {{ color:{afg};"
                       f" background:{mix(accent, fg, .08)}; }}\n"
                       # the state dot too: amber on the lime was 1.2:1
                       f"    {D} QLabel#stateDot {{ background:{afg}; }}")
    return f"""
    QFrame#firstRun {{ {banner} }}
    {D} {{ {pill} }}
    {D} QLabel#stateLead {{ color:{afg if look == "Signal / Voltage" else
                                   accent if look in ("Phosphor",
                                                      "Scope", "Fiber")
                                   else fg}; }}
    {signal_exit}"""


def forms_qss(k, look):
    """What a stock Qt control would draw, drawn in the style's own form:
    check boxes and radios (Root `[x]` / `(*)`, Swiss a hairline box,
    Blueprint drafting boxes, Studio switches and LEDs, Scope brackets,
    Signal board blocks, Atlas engraved, Fiber lit nodes, Sleek soft), the
    fields, combo and spin boxes, scroll bars, menus, tips, group frames
    and the example-data note. Appended last, so it wins over the shared
    controls. Focus: a field's edge changes only for keyboard focus
    ([mwKbd]); everything else is the one FocusRing overlay."""
    mix = mw._hex_mix
    fg, bg, card, accent = k["fg"], k["bg"], k["card"], k["accent"]
    afg, edge, muted, field = k["accent_fg"], k["edge"], k["muted"], \
        k["field"]
    mt = metrics(look)
    r = int(mt["radius"])
    mono = "'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace"
    focus = k["focus"]
    ind = {}
    for kind in ("check", "radio"):
        for st in ("off", "off_h", "on", "on_h", "dis_off", "dis_on"):
            ind[kind, st] = _ctl_png(look, kind, st, k)
    w_c, h_c = ind["check", "off"][1:]
    w_r, h_r = ind["radio", "off"][1:]
    ad, ad_h = _ctl_png(look, "arrow-down", "", k), None
    au = _ctl_png(look, "arrow-up", "", k)
    ad_dis = _ctl_png(look, "arrow-down", "dis_off", k)
    ad_h = _ctl_png(look, "arrow-down", "off_h", k)
    au_h = _ctl_png(look, "arrow-up", "off_h", k)

    def im(kind, st):
        return f"url({ind[kind, st][0]})"

    out = [f"""
    /* ---- check boxes and radios: the style's own indicator ------------ */
    QCheckBox::indicator {{ width:{w_c}px; height:{h_c}px; border:0;
        background:transparent; image:{im('check', 'off')}; }}
    QCheckBox::indicator:hover {{ image:{im('check', 'off_h')};
        border:0; }}
    QCheckBox::indicator:checked {{ image:{im('check', 'on')}; border:0;
        background:transparent; }}
    QCheckBox::indicator:checked:hover {{ image:{im('check', 'on_h')}; }}
    QCheckBox::indicator:disabled {{ image:{im('check', 'dis_off')};
        border:0; background:transparent; }}
    QCheckBox::indicator:checked:disabled {{
        image:{im('check', 'dis_on')}; }}
    QRadioButton::indicator {{ width:{w_r}px; height:{h_r}px; border:0;
        background:transparent; image:{im('radio', 'off')}; }}
    QRadioButton::indicator:hover {{ image:{im('radio', 'off_h')}; }}
    QRadioButton::indicator:checked {{ image:{im('radio', 'on')};
        border:0; background:transparent; }}
    QRadioButton::indicator:checked:hover {{ image:{im('radio', 'on_h')}; }}
    QRadioButton::indicator:disabled {{ image:{im('radio', 'dis_off')};
        border:0; background:transparent; }}
    QRadioButton::indicator:checked:disabled {{
        image:{im('radio', 'dis_on')}; }}
    /* ---- combo and spin boxes: the arrow is the style's ---------------- */
    QComboBox::drop-down {{ border:0; width:24px; background:transparent;
        subcontrol-origin:padding; subcontrol-position:center right; }}
    QComboBox::down-arrow {{ image:url({ad[0]}); width:{ad[1]}px;
        height:{ad[2]}px; }}
    QComboBox::down-arrow:on, QComboBox::down-arrow:hover {{
        image:url({ad_h[0]}); }}
    QComboBox::down-arrow:disabled {{ image:url({ad_dis[0]}); }}
    QComboBox QAbstractItemView {{ outline:0; padding:2px;
        background:{card}; selection-background-color:{accent};
        selection-color:{afg}; }}
    QAbstractSpinBox {{ padding-right:22px; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
        width:20px; border:0; background:transparent;
        subcontrol-origin:border; }}
    QAbstractSpinBox::up-button {{ subcontrol-position:top right; }}
    QAbstractSpinBox::down-button {{ subcontrol-position:bottom right; }}
    QAbstractSpinBox::up-arrow {{ image:url({au[0]}); width:{au[1]}px;
        height:{au[2]}px; }}
    QAbstractSpinBox::down-arrow {{ image:url({ad[0]}); width:{ad[1]}px;
        height:{ad[2]}px; }}
    QAbstractSpinBox::up-arrow:hover {{ image:url({au_h[0]}); }}
    QAbstractSpinBox::down-arrow:hover {{ image:url({ad_h[0]}); }}
    QLineEdit[mwKbd="true"]:focus, QComboBox[mwKbd="true"]:focus,
    QAbstractSpinBox[mwKbd="true"]:focus, QPlainTextEdit[mwKbd="true"]:focus,
    QTextEdit[mwKbd="true"]:focus {{ border-color:{focus}; }}
    QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{
        border-color:{edge}; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-color:{fg if look not in ('Root',) else accent}; }}
    QLineEdit[mwKbd="true"]:focus, QComboBox[mwKbd="true"]:focus,
    QAbstractSpinBox[mwKbd="true"]:focus {{ border-color:{focus}; }}
    QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{
        color:{k['disabled']}; background:transparent; }}
    QPlainTextEdit, QTextEdit {{ background:{field};
        border:1px solid {edge}; border-radius:{min(r, 6)}px;
        selection-background-color:{mix(bg, accent, .3)};
        selection-color:{fg}; }}
    QLabel#bannerText {{ font-size:13px; }}
"""]
    # ---- the fields' own form, per style ---------------------------------
    fields = {
        "Sleek": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:{field};
        border:1px solid {edge}; border-radius:10px; }}
    QComboBox QAbstractItemView {{ background:{card}; border:1px solid
        {edge}; border-radius:10px; padding:4px; outline:0;
        selection-background-color:{mix(card, accent, .16)};
        selection-color:{fg}; }}
    QComboBox QAbstractItemView::item {{ min-height:28px; padding:0 10px;
        border-radius:6px; }}
    QMenu {{ border-radius:10px; padding:6px; }}
    QMenu::item {{ border-radius:6px; }}
    QPushButton:disabled, QToolButton:disabled {{
        background:{mix(bg, fg, .035)}; border:1px solid {k['border']};
        color:{k['disabled']}; }}
    QPushButton, QToolButton, QComboBox, QLineEdit, QAbstractSpinBox,
    QCheckBox, QRadioButton {{ font-size:13px; }}
    QScrollBar:vertical {{ width:8px; }} QScrollBar:horizontal {{
        height:8px; }}
    QScrollBar::handle {{ background:{mix(bg, fg, .22)};
        border-radius:4px; }}
    QScrollBar::handle:hover {{ background:{mix(bg, accent, .6)}; }}
    QGroupBox {{ border:1px solid {k['border']}; border-radius:10px;
        margin-top:12px; padding:10px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 4px;
        color:{muted}; }}
    QFrame#firstRun {{ border-radius:10px; }}
    QToolTip {{ border-radius:6px; padding:6px 8px; }}""",
        "Signal / Voltage": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:{field};
        border:2px solid {fg}; border-radius:0; padding:0 8px; }}
    QComboBox::drop-down {{ border-left:2px solid {fg}; width:26px; }}
    QComboBox QAbstractItemView {{ background:{field}; border:2px solid {fg};
        border-radius:0; padding:0; outline:0;
        selection-background-color:{accent}; selection-color:{fg}; }}
    QComboBox QAbstractItemView::item {{ min-height:30px; padding:0 10px; }}
    QPushButton:disabled, QToolButton:disabled {{
        background:{mix(bg, fg, .05)}; border:2px solid {mix(bg, fg, .3)};
        color:{k['disabled']}; }}
    QPushButton, QToolButton, QComboBox, QLineEdit, QAbstractSpinBox,
    QCheckBox, QRadioButton {{ font-size:13px; }}
    QMenu {{ background:{field}; border:3px solid {fg}; border-radius:0;
        padding:0; }}
    QMenu::item {{ padding:7px 16px; font-weight:700; }}
    QMenu::item:selected {{ background:{accent}; color:{fg}; }}
    QScrollBar:vertical {{ width:6px; background:transparent; }}
    QScrollBar:horizontal {{ height:6px; background:transparent; }}
    QScrollBar::handle {{ background:{mix(bg, fg, .45)}; border-radius:0;
        min-height:36px; min-width:36px; }}
    QScrollBar::handle:hover {{ background:{accent}; }}
    QGroupBox {{ border:3px solid {fg}; border-radius:0; margin-top:14px;
        padding:10px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:10px; padding:0 6px;
        background:{accent}; color:{fg}; font-weight:800; }}
    QFrame#firstRun {{ background:{accent}; border:3px solid {fg};
        border-radius:0; }}
    QLabel#bannerText {{ color:{fg}; font-weight:800; }}
    QToolTip {{ background:{fg}; color:{bg}; border:0; padding:6px 8px; }}""",
        "Atlas": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:transparent;
        border:0; border-bottom:1px solid {fg}; border-radius:0;
        font-family:{SERIF}; font-style:italic; padding:0 6px; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-bottom:1px solid {accent}; }}
    QComboBox QAbstractItemView {{ background:{card};
        border:1px solid {fg}; selection-background-color:{mix(card, accent, .2)};
        selection-color:{fg}; font-family:{SERIF}; }}
    QMenu {{ background:{card}; border:1px solid {fg}; border-radius:0;
        padding:3px; font-family:{SERIF}; font-style:italic; }}
    QMenu::item {{ padding:6px 18px; }}
    QMenu::item:selected {{ background:{mix(card, accent, .18)};
        color:{fg}; border-bottom:1px solid {accent}; }}
    QScrollBar:vertical {{ width:6px; background:transparent; margin:0; }}
    QScrollBar:horizontal {{ height:6px; background:transparent;
        margin:0; }}
    QScrollBar::handle {{ background:{mix(card, fg, .22)};
        border:0; border-radius:0; min-height:36px; min-width:36px; }}
    QScrollBar::handle:hover {{ background:{mix(card, accent, .7)}; }}
    QGroupBox {{ border:0; border-top:3px double {accent};
        border-radius:0; margin-top:14px; padding:10px 0 0 0; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:0; padding:0 8px 0 0;
        font-family:{SERIF}; font-style:italic; font-size:14px; }}
    QFrame#firstRun {{ background:{card}; border:0;
        border-left:3px double {accent}; border-radius:0; }}
    QLabel#bannerText {{ font-family:{SERIF}; font-style:italic;
        font-size:15px; }}
    QToolTip {{ background:{card}; color:{fg}; border:1px solid {fg};
        font-family:{SERIF}; font-style:italic; }}""",
        "Scope": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:{mix(bg, fg, .04)};
        border:0; border-left:1px solid {accent};
        border-right:1px solid {accent}; border-radius:0;
        font-family:{mono}; }}
    QMenu {{ background:{bg}; border:1px solid {accent}; border-radius:0;
        padding:2px; font-family:{mono}; }}
    QMenu::item {{ padding:6px 16px; border-left:2px solid transparent; }}
    QMenu::item:selected {{ background:{mix(bg, accent, .15)};
        color:{accent}; border-left:2px solid {accent}; }}
    QScrollBar:vertical {{ width:8px; background:transparent; }}
    QScrollBar:horizontal {{ height:8px; background:transparent; }}
    QScrollBar::handle {{ background:{mix(bg, accent, .5)}; border-radius:0;
        margin:0 3px; min-height:28px; }}
    QScrollBar::handle:hover {{ background:{accent}; }}
    QGroupBox {{ border:0; border-left:1px solid {accent};
        border-right:1px solid {accent}; border-radius:0; margin-top:14px;
        padding:10px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:10px; padding:0 6px;
        font-family:{mono}; color:{accent}; }}
    QFrame#firstRun {{ background:transparent; border:0;
        border-left:1px solid {accent}; border-right:1px solid {accent};
        border-radius:0; }}
    QLabel#bannerText {{ font-family:{mono}; font-size:13px; }}
    QToolTip {{ background:{bg}; color:{accent}; border:1px solid {accent};
        font-family:{mono}; }}""",
        "Fiber": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:{mix(bg, accent, .06)};
        border:0; border-left:3px solid {mix(bg, accent, .6)};
        border-bottom:1px solid {mix(bg, accent, .35)}; border-radius:0; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-color:{accent}; }}
    QMenu {{ background:{card}; border:1px solid {mix(bg, accent, .45)};
        border-radius:10px; padding:6px; }}
    QMenu::item {{ border-radius:6px; }}
    QMenu::item:selected {{ background:{mix(card, accent, .22)};
        color:{fg}; }}
    QScrollBar:vertical {{ width:6px; }} QScrollBar:horizontal {{
        height:6px; }}
    QScrollBar::handle {{ background:{mix(bg, fg, .28)};
        border-radius:3px; }}
    QScrollBar::handle:hover {{ background:{accent}; }}
    QGroupBox {{ border:1px solid {mix(bg, accent, .35)}; border-radius:12px;
        margin-top:14px; padding:10px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:14px; padding:0 6px;
        color:{accent}; }}
    QFrame#firstRun {{ background:{mix(bg, accent, .08)};
        border:1px solid {mix(bg, accent, .45)}; border-radius:12px; }}
    QToolTip {{ background:{card}; color:{fg};
        border:1px solid {mix(bg, accent, .5)}; border-radius:8px; }}""",
        "Blueprint": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{
        background:{mix(bg, accent, .05)}; border:1px solid {accent};
        border-radius:0; font-family:{mono}; font-size:12px; }}
    QComboBox::drop-down {{ border-left:1px dashed {accent}; width:24px; }}
    QMenu {{ background:{bg}; border:1px solid {accent}; border-radius:0;
        padding:2px; font-family:{mono}; }}
    QMenu::item {{ padding:6px 16px; border-left:2px solid transparent; }}
    QMenu::item:selected {{ background:{mix(bg, accent, .15)};
        color:{accent}; border-left:2px solid {accent}; }}
    QScrollBar:vertical {{ width:6px; background:transparent; margin:0; }}
    QScrollBar:horizontal {{ height:6px; background:transparent;
        margin:0; }}
    QScrollBar::handle {{ background:{mix(bg, accent, .4)};
        border:0; border-radius:0; min-height:36px; min-width:36px; }}
    QScrollBar::handle:hover {{ background:{accent}; }}
    QGroupBox {{ border:1px solid {accent}; border-radius:0; margin-top:14px;
        padding:12px 10px 8px 10px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:0; padding:2px 8px;
        background:{accent}; color:{afg}; font-family:{mono};
        font-size:12px; }}
    QFrame#firstRun {{ background:{mix(bg, accent, .06)};
        border:1px dashed {accent}; border-radius:0; }}
    QLabel#bannerText {{ font-family:{mono}; font-size:13px;
        color:{accent}; }}
    QToolTip {{ background:{bg}; color:{accent}; border:1px solid {accent};
        font-family:{mono}; }}""",
        "Studio": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{
        background:{mix(bg, '#000000', .25) if k['dark'] else mix(bg, fg, .06)};
        border:1px solid {mix(bg, '#000000', .5)};
        border-bottom:1px solid {mix(bg, fg, .22)}; border-radius:3px; }}
    QMenu {{ background:{mix(bg, fg, .08)}; border:1px solid
        {mix(bg, '#000000', .5)}; border-radius:3px; padding:2px; }}
    QMenu::item {{ padding:6px 16px; border-radius:2px; }}
    QMenu::item:selected {{ background:{accent}; color:{afg}; }}
    QScrollBar:vertical {{ width:14px; background:{mix(bg, '#000000', .3)};
        border-radius:3px; margin:2px; }}
    QScrollBar:horizontal {{ height:14px; background:{mix(bg, '#000000', .3)};
        border-radius:3px; margin:2px; }}
    QScrollBar::handle {{ background:{mix(bg, fg, .25)};
        border:1px solid {mix(bg, '#000000', .55)}; border-radius:3px;
        min-height:40px; min-width:40px; }}
    QScrollBar::handle:hover {{ background:{mix(bg, fg, .38)}; }}
    QGroupBox {{ background:{mix(bg, fg, .04)};
        border:1px solid {mix(bg, '#000000', .5)}; border-radius:3px;
        margin-top:14px; padding:10px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:8px; padding:0 6px;
        font-weight:700; color:{fg}; }}
    QFrame#firstRun {{ background:{mix(bg, accent, .12)};
        border:1px solid {mix(bg, accent, .5)}; border-radius:3px; }}
    QToolTip {{ background:{mix(bg, fg, .12)}; color:{fg};
        border:1px solid {mix(bg, '#000000', .5)}; border-radius:2px; }}""",
        "Swiss": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:transparent;
        border:0; border-bottom:2px solid {fg}; border-radius:0;
        padding:0 4px; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-bottom:2px solid {accent}; }}
    QMenu {{ background:{bg}; border:2px solid {fg}; border-radius:0;
        padding:0; }}
    QMenu::item {{ padding:7px 16px; }}
    QMenu::item:selected {{ background:{fg}; color:{bg}; }}
    QScrollBar:vertical {{ width:6px; background:transparent; }}
    QScrollBar:horizontal {{ height:6px; background:transparent; }}
    QScrollBar::handle {{ background:{mix(bg, fg, .22)}; border-radius:0; }}
    QScrollBar::handle:hover {{ background:{fg}; }}
    QGroupBox {{ border:0; border-top:2px solid {fg}; border-radius:0;
        margin-top:14px; padding:10px 0 0 0; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:0; padding:0 8px 0 0;
        font-weight:800; }}
    QFrame#firstRun {{ background:transparent; border:0;
        border-top:2px solid {fg}; border-bottom:1px solid {fg};
        border-radius:0; }}
    QLabel#bannerText {{ font-weight:700; font-size:14px; }}
    QPushButton#primary[advice="true"] {{ background:{fg}; color:{bg};
        border-color:{fg}; }}
    QToolTip {{ background:{fg}; color:{bg}; border:0; border-radius:0; }}""",
        "Root": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:transparent;
        border:0; border-bottom:1px dashed {muted}; border-radius:0;
        font-family:{mono}; padding:0 4px; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-bottom:1px solid {accent}; }}
    QComboBox QAbstractItemView {{ background:{bg};
        border:1px solid {muted}; font-family:{mono};
        selection-background-color:{fg}; selection-color:{bg}; }}
    QMenu {{ background:{bg}; border:1px solid {muted}; border-radius:0;
        padding:0; font-family:{mono}; }}
    QMenu::item {{ padding:3px 14px; min-height:18px; }}
    QMenu::item:selected {{ background:{fg}; color:{bg}; }}
    QScrollBar:vertical {{ width:6px; background:{bg}; }}
    QScrollBar:horizontal {{ height:6px; background:{bg}; }}
    QScrollBar::handle {{ background:{mix(bg, fg, .35)}; border-radius:0;
        margin:1px; }}
    QScrollBar::handle:hover {{ background:{fg}; }}
    QGroupBox {{ border:1px dashed {muted}; border-radius:0;
        margin-top:12px; padding:10px; font-family:{mono}; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:8px; padding:0 4px;
        color:{accent}; }}
    QFrame#firstRun {{ background:transparent; border:0; border-radius:0; }}
    QLabel#bannerText {{ font-family:{mono}; font-size:13px;
        color:{muted}; }}
    QToolTip {{ background:{bg}; color:{fg}; border:1px solid {muted};
        border-radius:0; font-family:{mono}; }}""",
        "Phosphor": f"""
    QLineEdit, QComboBox, QAbstractSpinBox {{ background:{bg};
        border:1px solid {mix(bg, accent, .45)}; border-radius:0;
        font-family:{mono}; color:{accent}; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-color:{accent}; }}
    QComboBox QAbstractItemView {{ background:{bg};
        border:1px solid {accent}; font-family:{mono};
        selection-background-color:{accent}; selection-color:{bg}; }}
    QMenu {{ background:{bg}; border:1px solid {accent}; border-radius:0;
        padding:0; font-family:{mono}; }}
    QMenu::item {{ padding:3px 14px; min-height:18px; }}
    QMenu::item:selected {{ background:{accent}; color:{bg}; }}
    QScrollBar:vertical {{ width:10px; background:{bg};
        border-left:1px solid {mix(bg, accent, .35)}; }}
    QScrollBar:horizontal {{ height:10px; background:{bg};
        border-top:1px solid {mix(bg, accent, .35)}; }}
    QScrollBar::handle {{ background:{mix(bg, accent, .55)};
        border-radius:0; margin:1px; }}
    QScrollBar::handle:hover {{ background:{accent}; }}
    QPushButton:disabled, QToolButton:disabled {{ background:transparent;
        border:1px dashed {mix(bg, accent, .35)};
        color:{mix(bg, accent, .5)}; }}
    QGroupBox {{ border:1px solid {mix(bg, accent, .5)}; border-radius:0;
        margin-top:12px; padding:10px; font-family:{mono}; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:8px; padding:0 4px;
        color:{accent}; }}
    QFrame#firstRun {{ background:transparent; border:0; border-radius:0; }}
    QLabel#bannerText {{ font-family:{mono}; font-size:13px;
        color:{accent}; }}
    QToolTip {{ background:{bg}; color:{accent}; border:1px solid {accent};
        border-radius:0; font-family:{mono}; }}""",
    }
    out.append(fields.get(look, fields["Sleek"]))
    # hint text: without its own colour Qt paints it as the ink at half strength (2.6:1 in Atlas)
    hint = muted
    for i in range(1, 11):
        if mw.wcag_contrast(hint, field) >= 4.5:
            break
        hint = mix(muted, fg, i / 10)
    out.append(f"QLineEdit, QPlainTextEdit {{ placeholder-text-color:{hint}; }}")
    out.append(_demo_look(look, k, bg, fg, accent, mix))
    # a field's box is CONTROL_H high whatever borders its form draws
    bw = {"Signal / Voltage": 4, "Atlas": 1, "Scope": 0, "Root": 1,
          "Fiber": 1}.get(
        look, 2)
    hh = CONTROL_H - bw
    out.append(f"QLineEdit, QComboBox, QAbstractSpinBox {{ min-height:{hh}px;"
               f" max-height:{hh}px; }}")
    if look == "Root":
        out.append(f"QLineEdit#capFilter, QLineEdit#search {{ min-height:{CONTROL_H - 2}px;"
                   f" max-height:{CONTROL_H - 2}px; }}")
    if look in ("Signal / Voltage", "Atlas"):    # the header search keeps
        out.append(f"QLineEdit#search {{ min-height:{CONTROL_H - 2}px;"
                   f" max-height:{CONTROL_H - 2}px; }}")   # its own edge
    out.append("QToolButton#inspectorClose { border:0; background:"
               "transparent; }")
    return "\n".join(out)


_NUMERIC = re.compile(r"^[\s+\-−]?\d[\d\s.,:]*\s?[%A-Za-zµ/]*$")


class TableDelegate(QtWidgets.QStyledItemDelegate):
    """Plain tables, the shell's way: numbers are right-aligned in tabular
    figures (digits keep their width), and the selected row carries a
    3 px accent bar at its left edge, its text unchanged."""

    def __init__(self, accent, parent=None):
        super().__init__(parent)
        self.accent = QtGui.QColor(accent)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        text = option.text or ""
        if text and len(text) < 24 and _NUMERIC.match(text):
            option.displayAlignment = Qt.AlignRight | Qt.AlignVCenter
            f = QtGui.QFont(option.font)
            f.setFeature(QtGui.QFont.Tag("tnum"), 1)
            option.font = f

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if index.column() == 0 and (option.state &
                                    QtWidgets.QStyle.State_Selected):
            painter.fillRect(option.rect.left(), option.rect.top(), 3,
                             option.rect.height(), self.accent)


def apply_table_spec(root, look):
    """The parts of a table skin QSS cannot set: header and row heights,
    the last column stretching. Only plain Qt tables (the painted lists
    size themselves)."""
    spec = TABLE_SPEC.get(look)
    if not spec:
        return
    acc = getattr(getattr(root, "win", None), "shell_k", None)
    for tv in root.findChildren(QtWidgets.QTableView):
        if type(tv.itemDelegate()) is QtWidgets.QStyledItemDelegate:
            tv.setItemDelegate(TableDelegate(
                (acc or {}).get("accent", "#2b6cb0"), tv))
        hh = tv.horizontalHeader()
        hh.setFixedHeight(spec["head"])
        hh.setStretchLastSection(True)
        vh = tv.verticalHeader()
        if vh.isHidden() or True:
            vh.setDefaultSectionSize(spec["row"])
    for tr in root.findChildren(QtWidgets.QTreeView):
        tr.header().setFixedHeight(spec["head"])
        tr.setUniformRowHeights(True)


def _lum_of(c):
    def ch(v):
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * ch(c.redF()) + .7152 * ch(c.greenF()) + .0722 * ch(c.blueF())


def ring_on_fill(w, col, k):
    """The focus ring of a chosen segment is drawn ON its fill: 3:1 against that fill, or the darkest / lightest ink that is
    (Root's green on its grey was 1.1:1, Sleek's blue on a white pill 1.8:1)."""
    img = w.grab().toImage()
    fill = img.pixelColor(int(6 * img.devicePixelRatio()), img.height() // 2)

    def ratio(c):
        a, b = sorted((_lum_of(c), _lum_of(fill)))
        return (b + .05) / (a + .05)
    if ratio(col) >= 3:
        return col
    return max((QtGui.QColor(c) for c in (k["bg"], k["fg"], "#000000", "#ffffff")), key=ratio)


class FocusRing(QtWidgets.QWidget):
    """The one keyboard focus ring: a transparent overlay that follows the
    focused widget and paints the style's ring around it (solid, dotted or
    square; offset outside a control, inset inside a table, segment or text
    pane so a neighbour never clips it). One mechanism for every control,
    in every style, in the focus colour (3:1 against the page)."""

    INSET = (QtWidgets.QAbstractScrollArea,)

    KEYS = (Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_F6, Qt.Key_Left, Qt.Key_Right,
            Qt.Key_Up, Qt.Key_Down, Qt.Key_Space, Qt.Key_Return,
            Qt.Key_Enter, Qt.Key_Home, Qt.Key_End)

    def __init__(self, win):
        super().__init__(win.centralWidget())
        self.win = win
        self.target = None
        self.keyboard = False     # the last input was a key (focus-visible)
        self._reason = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.hide()
        app = QtWidgets.QApplication.instance()
        app.focusChanged.connect(self._moved)
        app.installEventFilter(self)

    def visible_reason(self):
        """Like a browser's :focus-visible: the ring is for focus that
        arrived by the keyboard (Tab, Shift+Tab, F6, the arrow keys). Not
        for the focus a view or window gets when it opens, and not after a
        mouse click."""
        if QtGui.QGuiApplication.mouseButtons() != Qt.NoButton:
            return False
        if self._reason in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            return True
        return self.keyboard

    def _moved(self, _old, new):
        if self.target is not None:
            with contextlib.suppress(RuntimeError):
                self.target.removeEventFilter(self)
        self.target = None
        shown = new is not None and self.visible_reason()
        if new is not None:      # fields draw their own edge by this flag
            with contextlib.suppress(RuntimeError):
                if bool(new.property("mwKbd")) != shown:
                    new.setProperty("mwKbd", shown)
                    new.style().unpolish(new)
                    new.style().polish(new)
        if shown and self.win.isAncestorOf(new) and self.win.style_name():    # the search field too: its caret alone is no mark
            self.target = new
            new.installEventFilter(self)
        self.place()

    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.target and t in (
                QtCore.QEvent.Move, QtCore.QEvent.Resize,
                QtCore.QEvent.Show, QtCore.QEvent.Hide,
                QtCore.QEvent.EnabledChange):
            QtCore.QTimer.singleShot(0, self.place)
        elif t == QtCore.QEvent.FocusIn:
            self._reason = ev.reason()
        elif t in (QtCore.QEvent.KeyPress, QtCore.QEvent.ShortcutOverride):
            if ev.key() in self.KEYS:
                self.keyboard = True
        elif t in (QtCore.QEvent.MouseButtonPress,
                   QtCore.QEvent.TouchBegin):
            self.keyboard = False
            if self.target is not None:
                self._moved(None, None)
        return False

    def ring_rect(self):
        w = self.target
        if w is None or not w.isVisible():
            return None
        top = self.parentWidget()
        tl = w.mapTo(top, QtCore.QPoint(0, 0))
        r = QtCore.QRect(tl, w.size())
        mt = metrics(self.win.style_name())
        ring = mt["ring"]
        if isinstance(w, self.INSET) or w.objectName() == "segment":
            r = r.adjusted(2, 2, -2, -2)
        else:
            o = ring["offset"] + ring["w"] // 2 + 1
            r = r.adjusted(-o, -o, o, o)
        return r

    def place(self):
        r = self.ring_rect()
        if r is None:
            self.hide()
            return
        pad = 4
        self.setGeometry(r.adjusted(-pad, -pad, pad, pad))
        self.raise_()
        self.show()
        self.update()

    def paintEvent(self, _ev):
        w = self.target
        r = self.ring_rect()
        if w is None or r is None:
            return
        win = self.win
        look = win.style_name()
        mt = metrics(look)
        ring = mt["ring"]
        k = win.shell_k
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, ring["kind"] == "solid")
        local = r.translated(-self.geometry().topLeft())
        col = QtGui.QColor(k["focus"])
        primary = w.objectName() == "primary"
        inverted = look == "Signal / Voltage" and win.header.isAncestorOf(w)
        seg = inverted and w.objectName() == "segment"
        if inverted:      # Signal's header is the page inverted: the page's focus colour is near 1.4:1 on it
            col = win.btn_settings.palette().color(QtGui.QPalette.ButtonText)
        elif primary:                     # contrasts with the fill AND the page
            col = QtGui.QColor(k["fg"])
        if w.objectName() == "segment" and w.isChecked() and not inverted:
            col = ring_on_fill(w, col, k)
        pen = QtGui.QPen(col, ring["w"])
        pen.setJoinStyle(Qt.MiterJoin)
        if ring["kind"] == "dotted":
            pen.setStyle(Qt.DotLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        half = ring["w"] / 2.0
        rr = QtCore.QRectF(local).adjusted(half, half, -half, -half)
        if seg:           # inside the segment, in its own words' colour: outside it lay on the control's frame (a11y-08)
            d = ring["w"]
            rr = rr.adjusted(d, d, -d, -d)
            if w.isChecked():
                p.setPen(pen := QtGui.QPen(ring_on_fill(w, QtGui.QColor(k["fg"]), k), ring["w"])); pen.setJoinStyle(Qt.MiterJoin); p.setPen(pen)
        rad = metrics(look)["radius"] + ring["offset"] if \
            ring["kind"] == "solid" else 0
        if w.objectName() in ("primary",) or isinstance(
                w, (QtWidgets.QPushButton, QtWidgets.QToolButton)) and \
                look == "Sleek":
            rad = min(rr.height() / 2, 999)
        if rad:
            p.drawRoundedRect(rr, rad, rad)
        else:
            p.drawRect(rr)
        if primary:                       # the second ring, inside the fill
            inner = QtCore.QRectF(local).adjusted(
                ring["offset"] + ring["w"] + 2, ring["offset"] + ring["w"] + 2,
                -(ring["offset"] + ring["w"] + 2),
                -(ring["offset"] + ring["w"] + 2))
            p.setPen(QtGui.QPen(QtGui.QColor(k["accent_fg"]), 1.5))
            p.drawRect(inner) if not rad else p.drawRoundedRect(
                inner, rad / 2, rad / 2)
        p.end()


TABLE_GRID = {        # style -> the packet table's grid (None: no grid)
    "Blueprint": Qt.DashLine, "Scope": Qt.DotLine, "Atlas": Qt.SolidLine}


_ADDONS = {}


def load_addon(name):
    """<name>.py beside this file, loaded once (bind(app, core) first when
    it has one), or None when it is not there or fails to load."""
    if name in _ADDONS:
        return _ADDONS[name]
    _ADDONS[name] = None
    path = os.path.join(QT_DIR, name + ".py")
    if os.path.isfile(path):
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            if hasattr(mod, "bind"):
                mod.bind(sys.modules[__name__], mw)
            _ADDONS[name] = mod
        except Exception:                            # noqa: BLE001
            mw.LOG.exception("Qt add-on %s failed to load", name)
    return _ADDONS[name]


def load_style_engine():
    """mw_qt_style.py beside this file (the themes thread's), or None."""
    return load_addon("mw_qt_style")


_PROGRESS = [None]     # run(progress=...): the loading screen's bar, told how far the build is (0..1)


def _step(frac):
    if _PROGRESS[0] is not None:
        with contextlib.suppress(Exception):
            _PROGRESS[0](frac)


def load_views():
    """Every mw_qt_tabs_*.py beside this file registers its views."""
    names = [fn for fn in sorted(os.listdir(QT_DIR)) if fn.startswith("mw_qt_tabs_") and fn.endswith(".py")]
    for i, fn in enumerate(names):
        _step(.1 + .4 * i / len(names))
        name = fn[:-3]
        try:
            spec = importlib.util.spec_from_file_location(
                name, os.path.join(QT_DIR, fn))
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
        except Exception:                            # noqa: BLE001
            mw.LOG.exception("Qt views %s failed to load", fn)


# ---------------------------------------------------------------------------
#  entry point
# ---------------------------------------------------------------------------
def run(core, config, identity=None, action=None, argv=None,
        on_shown=None, start_geometry=None, progress=None):
    """Start the Qt window. -> exit code. Raises before the window shows
    when Qt can't start (the caller then opens the Tk window).
    start_geometry=(x, y, w, h): the loader's rectangle; the window opens
    centred on it, fades in over 140 ms after its first paint, then
    on_shown() runs. A missing start_geometry is fine. progress(frac) is
    called between the stages of the build; 1.0 only when the window is
    about to show."""
    _PROGRESS[0] = progress
    global mw
    mw = core
    sys.modules.setdefault("mw_qt_app", sys.modules[__name__])
    _scan_core_tabs()
    _borrow_inspector()
    _borrow_app()
    mode = config.get("appearance.mode", "Legacy")
    style = config.get("appearance.modern_style", "Sleek")
    if not mw.MODERN_LINES:      # Legacy needs the icons too (search, nav)
        # the style palettes ship beside this add-on (the same checked
        # file the Tk window downloads); the fingerprint is still checked
        try:
            mw.load_modern_pack(os.path.join(os.path.dirname(QT_DIR),
                                             "themes", "modern-pack.json"))
        except Exception:                            # noqa: BLE001
            if mode == "Modern":
                raise                   # Modern needs it: the Tk window
            mw.LOG.exception("Modern pack (icons) not loaded")
    mw.set_modern(mode, style)
    app = QtWidgets.QApplication.instance() or \
        QtWidgets.QApplication(argv or sys.argv[:1])
    app.setApplicationName("MiniWireshark")
    app.setStyle("Fusion")          # draws from the palette on every OS
    load_views()
    _step(.5)
    ctl = Controller(config, identity)
    win = Window(ctl)               # style, state line, folio: set in here
    size = _initial_size(app)
    win.resize(*size)
    if start_geometry:              # open centred on the loader
        try:
            dpr = app.primaryScreen().devicePixelRatio()   # Tk says pixels,
            x, y, w, h = [round(int(v) / dpr) for v in start_geometry]   # Qt not
            scr = app.primaryScreen().availableGeometry()
            nx = max(scr.left(), min(x + (w - size[0]) // 2,
                                     scr.right() - size[0]))
            ny = max(scr.top(), min(y + (h - size[1]) // 2,
                                    scr.bottom() - size[1]))
            win.move(nx, ny)
        except (TypeError, ValueError):
            pass
    ctl.start()
    if action == "demo" or os.environ.get("MW_QT_DEMO"):
        QtCore.QTimer.singleShot(0, win.toggle_demo)
    fade = bool(start_geometry) and not reduced_motion() and \
        not os.environ.get("MW_QT_DEMO") and bool(win.style_name())   # no fade in Legacy
    if fade:
        win.setWindowOpacity(0.0)
    win.lay_out_now()     # placed before it is shown: the first frame is clean (hal-C-R5-01)
    _step(1.0)
    _PROGRESS[0] = None
    win.show()
    win.lay_out_now()
    QtCore.QTimer.singleShot(0, win.focus_view)   # the same start focus
                                                  # in every look

    def shown():
        if fade:                    # first frame painted: fade in 140 ms
            anim = QtCore.QPropertyAnimation(win, b"windowOpacity", win)
            anim.setDuration(140)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.start(QtCore.QAbstractAnimation.DeleteWhenStopped)
        if on_shown is not None:
            on_shown()
    QtCore.QTimer.singleShot(0, shown)
    code = app.exec()
    ctl.shutdown()
    with contextlib.suppress(Exception):
        config.save()
    return code


def _initial_size(app):
    scr = app.primaryScreen().availableGeometry()
    return min(1440, scr.width()), min(900, scr.height())
