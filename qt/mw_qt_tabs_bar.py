"""MiniWireshark V6 Modern on Qt: the toolbar above a list, one composition per style (themes thread).

Every list view adds its controls to a StyleBar (filter, toggles, choices, buttons, a count) and the bar
composes them in the voice of the style, not only in its colours:

  Sleek      soft pill field, switch toggles, quiet words
  Signal     a filled board-header strip, chip toggles
  Atlas      an index line: serif, hairline field, ruled above and below
  Scope      instrument channels: bracketed cells with small captions, segmented toggles
  Fiber      a trace line with nodes: dot-and-line toggles
  Blueprint  a title-block field row: bordered cells, caption over each field
  Studio     a hardware strip: raised panel, lamp (LED) buttons
  Swiss      a text-only rule line: underline fields, square boxes, no frames
  Root       a command line: `$ grep -i [....]  [x] --left  --sort=busiest`
  Phosphor   a terminal menu line: `FIND> ____  [X] LEFT`
  Legacy     untouched (the classic flow of controls)

Beginner keeps the essentials (the filter and the count; a view may mark more with `essential`).
No control takes the focus by itself when a view opens (the ring means "the keyboard is here").
"""
import re

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import T, load_style_engine

CAPTION_STACK = ("Blueprint", "Studio")        # the label sits over its control
CAPTION_INLINE = ("Sleek", "Signal", "Atlas", "Swiss", "Fiber")
SHORT_TOGGLES = ("Signal", "Atlas", "Scope", "Fiber", "Blueprint", "Studio", "Swiss", "Root", "Phosphor")


# the Root command line's switch names: one short word each, without the live count (glued French phrases read as a
# string-building fault: uns-C-R2-01), translated as the captions beside them are (lang-R3-04). Keyed by the toggle's English short form.
FLAGS = {"lookups": "lookups", "devices that left": "left", "old devices": "old", "Show seen": "seen", "Pause": "pause",
         "country lookup": "country", "offline devices": "offline", "Show background messages": "all",
         "Follow new packets": "follow"}


def flag_name(short):
    for en, flag in FLAGS.items():
        if short in (en, T(en)):
            return T("--" + flag).lstrip("-")
    return re.sub(r"\s+", "-", short.strip().lower())


def look():
    eng = load_style_engine()
    k = eng.STATE["style"] if eng else ""
    return eng, k, bool(eng.STATE.get("dark")) if eng else False


def tokens():
    eng, k, dark = look()
    return (eng.palette(k, dark) if eng else {}), k, eng


def col(t, key, fallback="#888888"):
    return QtGui.QColor(t.get(key) or fallback)


def alpha(c, a):
    c = QtGui.QColor(c); c.setAlphaF(a); return c


def _font(eng, k, px, bold=False, role=None, italic=False):
    f = eng.font(k, px, bold, role=role) if eng else QtGui.QFont()
    f.setItalic(italic)
    return f


# ---- the toggle ------------------------------------------------------------------------------------------------
class Toggle(QtWidgets.QCheckBox):
    """A checkbox that draws itself in the style's form. `short` is the one-word form the terse styles use."""

    def __init__(self, text, short=None, parent=None):
        super().__init__(text, parent)
        self.short = short or text
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(24)            # a target is never under 24 px (the Legacy box is 16)

    def _words(self, k):
        full = self.text()
        m = re.search(r"\s*(\(\d+\))\s*$", full)           # a count the view appends ("Show lookups (3)")
        tail = (" " + m.group(1)) if m else ""
        w = (self.short if k in SHORT_TOGGLES else re.sub(r"\s*\(\d+\)\s*$", "", full)) + tail
        beg = bool(getattr(self.window(), "beginner_mode", False))
        if k == "Root":
            if beg:
                return w[:1].upper() + w[1:]
            return "--" + flag_name(self.short) + ("  # " + m.group(1)[1:-1] if m else "")
        if k == "Phosphor":
            return w[:1].upper() + w[1:] if beg else w.upper()
        return w[:1].upper() + w[1:]          # a chip never starts in lowercase

    def _spec(self):
        t, k, eng = tokens()
        mono = k in ("Root", "Phosphor", "Blueprint")
        px = 13 if k in ("Root", "Phosphor") else 12 if k in ("Signal", "Scope", "Studio", "Blueprint") else 13
        f = _font(eng, k, px, bold=k in ("Signal", "Studio"), role="mono" if mono else ("serif" if k == "Atlas" else None),
                  italic=k == "Atlas")
        return t, k, f, self._words(k)

    def _lead(self, k):
        return {"Sleek": 34, "Signal": 0, "Atlas": 20, "Scope": 0, "Fiber": 30, "Blueprint": 20, "Studio": 0, "Swiss": 22,
                "Root": 30, "Phosphor": 30}.get(k, 22)

    def sizeHint(self):
        t, k, f, words = self._spec()
        if not k:
            return super().sizeHint()
        fm = QtGui.QFontMetrics(f)
        pad = {"Signal": 39, "Scope": 28, "Studio": 36}.get(k, 4)
        if k in ("Root", "Phosphor"):
            return QtCore.QSize(fm.horizontalAdvance("[x] " + words) + 8, 28)
        return QtCore.QSize(self._lead(k) + fm.horizontalAdvance(words) + pad, 32 if k == "Scope" else 30)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _ev):
        t, k, f, words = self._spec()
        if not k:
            return super().paintEvent(_ev)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing); p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        on, dis, foc = self.isChecked(), not self.isEnabled(), self.hasFocus()
        r = QtCore.QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if dis:
            p.setOpacity(.5)              # a switch that cannot be pressed does not look like the live ones (uxp-A-R3-02)
        text = col(t, "muted" if dis else "text"); acc = col(t, "accent"); line = col(t, "edge"); onacc = col(t, "on_accent")
        p.setFont(f)
        cy = r.center().y()

        def label(x, c=None, flags=Qt.AlignVCenter | Qt.AlignLeft):
            p.setPen(c or text)
            p.drawText(QtCore.QRectF(x, r.top(), r.right() - x, r.height()), flags, words)

        def ring(rect, rad=0):
            if foc:
                p.setBrush(Qt.NoBrush); p.setPen(QtGui.QPen(col(t, "focus"), 2))
                p.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), rad, rad)

        if k == "Sleek":                                  # a switch
            tr = QtCore.QRectF(r.left() + 2, cy - 8, 28, 16)
            if on and not dis:
                p.setPen(Qt.NoPen); p.setBrush(acc); p.drawRoundedRect(tr, 8, 8); p.setBrush(onacc)
            else:      # off: an outline and a grey knob, both at 3:1 (a pale filled track was 1.8:1)
                p.setPen(QtGui.QPen(line, 1.5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(tr, 8, 8)
                p.setBrush(col(t, "muted"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QtCore.QPointF(tr.right() - 8 if on else tr.left() + 8, cy), 6, 6)
            label(r.left() + 38); ring(tr, 8)
        elif k == "Signal":                               # a chip: filled when on, square, with a box that says "switch"
            p.setPen(QtGui.QPen(acc if on else line, 2)); p.setBrush(acc if on else Qt.NoBrush)
            chip = r.adjusted(1, 3, -1, -3)
            p.drawRect(chip)
            box_ = QtCore.QRectF(r.left() + 10, cy - 5, 10, 10)       # off it was a fainter button, nothing said it toggles (uxp-A-R4-01)
            p.setPen(QtGui.QPen(onacc if on else text, 1.5)); p.setBrush(onacc if on else Qt.NoBrush)
            p.drawRect(box_)
            label(r.left() + 27, onacc if on else text, Qt.AlignVCenter | Qt.AlignLeft); ring(chip)
        elif k == "Atlas":                                # a hairline box with a pen tick
            b = QtCore.QRectF(r.left() + 2, cy - 6, 12, 12)
            p.setBrush(Qt.NoBrush); p.setPen(QtGui.QPen(text, 1)); p.drawRect(b)
            if on:
                p.setPen(QtGui.QPen(acc, 1.6)); p.drawLine(QtCore.QPointF(b.left() + 2, cy), QtCore.QPointF(b.left() + 5, cy + 3.5))
                p.drawLine(QtCore.QPointF(b.left() + 5, cy + 3.5), QtCore.QPointF(b.right() + 2, cy - 7))
            label(r.left() + 22); ring(b)
        elif k == "Scope":                                # a segment with a lit bar
            seg = r                                       # the same plain 1 px box, 32 high, as the buttons beside it
            p.setPen(QtGui.QPen(acc if on else line, 1)); p.setBrush(alpha(acc, .16) if on else Qt.NoBrush)
            p.drawRoundedRect(seg, 2, 2)
            p.setPen(Qt.NoPen); p.setBrush(acc if on else alpha(line, .6))
            p.drawRect(QtCore.QRectF(seg.left() + 5, seg.top() + 5, 3, seg.height() - 10))
            label(seg.left() + 14, acc if on else text); ring(seg, 2)
        elif k == "Fiber":                                # a node on a trace
            p.setPen(QtGui.QPen(acc if on else line, 1.4))
            p.drawLine(QtCore.QPointF(r.left() + 12, cy), QtCore.QPointF(r.left() + 24, cy))
            p.setBrush(acc if on else QtGui.QColor(t.get("bg"))); p.drawEllipse(QtCore.QPointF(r.left() + 7, cy), 4.5, 4.5)
            label(r.left() + 29, text); ring(QtCore.QRectF(r.left() + 1, cy - 7, 14, 14), 7)
        elif k == "Blueprint":                            # a drawn box with a cross
            b = QtCore.QRectF(r.left() + 2, cy - 6, 12, 12)
            p.setBrush(Qt.NoBrush); p.setPen(QtGui.QPen(text, 1)); p.drawRect(b)
            if on:
                p.setPen(QtGui.QPen(acc, 1.4)); p.drawLine(b.topLeft(), b.bottomRight()); p.drawLine(b.topRight(), b.bottomLeft())
            label(r.left() + 22); ring(b)
        elif k == "Studio":                               # a lamp button
            btn = r.adjusted(1, 3, -1, -3)
            p.setPen(QtGui.QPen(line, 1)); p.setBrush(col(t, "raised"))
            p.drawRoundedRect(btn, 3, 3)
            p.setPen(Qt.NoPen); p.setBrush(acc if on else QtGui.QColor(t.get("bg")))
            p.drawEllipse(QtCore.QPointF(btn.left() + 11, cy), 4, 4)
            if on:
                p.setBrush(alpha(acc, .25)); p.drawEllipse(QtCore.QPointF(btn.left() + 11, cy), 7, 7)
            label(btn.left() + 22); ring(btn, 3)
        elif k == "Swiss":                                # a square with a black tick (filled red it read as a stop button)
            b = QtCore.QRectF(r.left() + 2, cy - 6, 12, 12)
            p.setPen(QtGui.QPen(text, 1.5)); p.setBrush(Qt.NoBrush); p.drawRect(b)
            if on:
                p.setPen(QtGui.QPen(text, 2.2)); p.drawLine(QtCore.QPointF(b.left() + 2, cy), QtCore.QPointF(b.left() + 5, cy + 3))
                p.drawLine(QtCore.QPointF(b.left() + 5, cy + 3), QtCore.QPointF(b.right() - 1.5, cy - 3.5))
            label(r.left() + 22, text); ring(b)
        elif getattr(self.window(), "beginner_mode", False):   # Root, Phosphor, Beginner: a plain box, not "[ ]"
            b = QtCore.QRectF(r.left() + 2, cy - 6, 12, 12)
            p.setPen(QtGui.QPen(acc if on else col(t, "muted"), 1.5)); p.setBrush(acc if on else Qt.NoBrush); p.drawRect(b)
            label(r.left() + 22, text if on else col(t, "muted")); ring(b)
        else:                                             # Root, Phosphor: text glyphs
            mark = "[x] " if k == "Root" else "[X] "
            glyph = (mark if on else "[ ] ")
            if k == "Root":
                acc = text                      # red is a problem or the main action, not a ticked box (hal-C-16)
            p.setPen(acc if on else col(t, "muted"))
            p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft, glyph)
            adv = QtGui.QFontMetrics(f).horizontalAdvance(glyph)
            flag, mark_, note = words.partition("  # ")          # the live count is a comment, not part of the flag
            p.setPen((acc if k == "Phosphor" else text) if on else col(t, "muted"))
            p.drawText(r.adjusted(adv, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, flag)
            if mark_:
                p.setPen(col(t, "muted"))
                p.drawText(r.adjusted(adv + QtGui.QFontMetrics(f).horizontalAdvance(flag), 0, 0, 0),
                           Qt.AlignVCenter | Qt.AlignLeft, mark_ + note)
            if foc:
                p.setPen(QtGui.QPen(col(t, "focus"), 1, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawRect(r.adjusted(0, 3, 0, -3))
        p.end()


# ---- cells and the bar ---------------------------------------------------------------------------------------------
class Cell(QtWidgets.QWidget):
    """One control with its caption and its frame, in the style's way."""

    def __init__(self, bar, widget, caption, k, frame):
        super().__init__(bar)
        self.bar = bar
        self.k, self.frame, self.widget = k, frame, widget
        self.setObjectName("sbcell")
        stack = bool(caption) and k in CAPTION_STACK
        lay = QtWidgets.QVBoxLayout(self) if stack else QtWidgets.QHBoxLayout(self)
        pad = {"Blueprint": (8, 3, 8, 4), "Scope": (7, 7, 7, 7), "Studio": (4, 2, 4, 4)}.get(k, (0, 0, 0, 0))
        if k == "Scope" and not frame:
            pad = (0, 0, 0, 0)          # only a field stands inside brackets
        if k == "Blueprint" and not frame:
            pad = (0, 0, 0, 0)          # a button is its own box: on the page's left edge when alone (imp-B-R4-04), one gap to its neighbours
        lay.setContentsMargins(*pad); lay.setSpacing(1 if stack else 10 if k == "Scope" else 6)
        self.cap = None
        if stack or (caption and k == "Scope" and not hasattr(widget, "field_label")):
            self.cap = QtWidgets.QLabel(caption.upper() if k == "Blueprint" else caption)
            self.cap.setObjectName("sbcap"); lay.addWidget(self.cap)
            self.cap.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)      # a higher cell keeps its caption at the top
        lay.addWidget(widget)

    def release(self):
        self.layout().removeWidget(self.widget)
        self.widget.setParent(self.bar)          # not the holder of a kept-together pair: that one is deleted
        self.widget.hide()
        self.hide()
        self.setParent(None)

    def paintEvent(self, _ev):
        if not self.frame:
            return
        t, k, eng = tokens()
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if k == "Blueprint":
            p.setPen(QtGui.QPen(col(t, "text"), 1)); p.setBrush(Qt.NoBrush); p.drawRect(r)
        elif k == "Scope":                                # four corner brackets, 6 px outside the field itself
            w = self.widget
            if not isinstance(w, (QtWidgets.QLineEdit, QtWidgets.QComboBox)):
                w = w.findChild(QtWidgets.QComboBox) or w.findChild(QtWidgets.QLineEdit) or w
            r = QtCore.QRectF(QtCore.QRect(w.mapTo(self, QtCore.QPoint(0, 0)), w.size())).adjusted(-6.5, -6.5, 6.5, 6.5)
            p.setPen(QtGui.QPen(alpha(col(t, "accent"), .8), 1)); n = 5
            for (x, y, dx, dy) in ((r.left(), r.top(), 1, 1), (r.right(), r.top(), -1, 1),
                                   (r.left(), r.bottom(), 1, -1), (r.right(), r.bottom(), -1, -1)):
                p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + dx * n, y)); p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x, y + dy * n))
        elif k == "Studio":                               # a recessed well
            p.setPen(QtGui.QPen(alpha(QtGui.QColor("#000000"), .55), 1)); p.setBrush(alpha(QtGui.QColor("#000000"), .22))
            p.drawRoundedRect(r, 3, 3)
        p.end()


class StyleBar(QtWidgets.QWidget):
    """What the list views give `toolbar(fl)`: addWidget(widget) collects, the bar composes."""

    def __init__(self, view=None):
        super().__init__()
        self.setObjectName("toolbar")
        self.view = view
        self.items = []                         # dict(w, role, adv, cap, ess)
        self.cells, self.deco = [], []
        self.pairs = []                         # (first, second): controls that wrap to the next line together
        self._sp0 = 10
        self._lk = None
        self._beg = False
        self.flow = qa.FlowLayout(self, spacing=8)
        self.setAttribute(Qt.WA_StyledBackground, False)

    # -- the FlowLayout-like surface the views already use
    def addWidget(self, w, *_a, role=None, adv=False, essential=False):
        if role is None:
            role = ("filter" if isinstance(w, QtWidgets.QLineEdit) else
                    "toggle" if isinstance(w, QtWidgets.QCheckBox) else
                    "count" if isinstance(w, QtWidgets.QLabel) else
                    "seg" if isinstance(w, QtWidgets.QRadioButton) else
                    "choice" if isinstance(w, QtWidgets.QComboBox) or hasattr(w, "field_label") else "action")
            if role == "choice" and hasattr(w, "field_label") and w.findChild(QtWidgets.QLineEdit) and not w.findChild(QtWidgets.QComboBox):
                role = "filter"
        cap = ""
        if hasattr(w, "field_label"):
            cap = w.field_label.text()
            w.field_label._orig = cap
        self.items.append(dict(w=w, role=role, adv=adv, cap=cap, ess=essential))
        w.setParent(self)
        self._lk = None
        return w

    def addStretch(self, _n=0):
        pass

    def keep_together(self, a, b):
        """`a` and `b` (neighbours in the bar) stand on one line: the pair wraps as one item."""
        self.pairs.append((a, b)); self._lk = None

    def mark(self, widget, adv=None, essential=None):
        for it in self.items:
            if it["w"] is widget or it["w"].isAncestorOf(widget):
                if adv is not None and it["adv"] != adv:
                    it["adv"] = adv; self._lk = None
                if essential is not None and it["ess"] != essential:
                    it["ess"] = essential; self._lk = None

    def set_beginner(self, beg):
        if beg != self._beg:
            self._beg = beg; self._lk = None
        self.sync()

    # -- composition
    def sync(self):
        t, k, eng = tokens()
        key = (k, t.get("accent"), t.get("bg"), self._beg, len(self.items), tuple(it["w"].isEnabled() for it in self.items),
               self._short())
        if key == self._lk:
            return
        self._lk = key
        self.compose(t, k, eng)

    def _short(self):
        return 0 < self.window().height() < 640

    def _fold(self, items):
        """A window under 640 px high: search and Sort stay, the other choices go into one "Filters" menu, so the controls
        do not outweigh the list (sizes-R6-02)."""
        choices = [it for it in items if it["role"] == "choice" and not it["cap"].startswith(T("Sort:").rstrip(": "))
                   and not (self._beg and it["adv"])]
        if not self._short() or len(choices) < 4:
            return []
        return choices

    def _fold_menu(self, menu, folded):
        menu.clear()
        for it in folded:
            w = it["w"]
            box = w if isinstance(w, QtWidgets.QComboBox) else w.findChild(QtWidgets.QComboBox)
            if box is None:
                continue
            sub = menu.addMenu("%s: %s" % (it["cap"].rstrip(":\uff1a "), box.currentText()))
            for i in range(box.count()):
                a = sub.addAction(box.itemText(i))
                a.setCheckable(True); a.setChecked(i == box.currentIndex())
                a.triggered.connect(lambda _c=False, box=box, i=i: box.setCurrentIndex(i))

    def showEvent(self, ev):
        super().showEvent(ev)
        self.sync()
        QtCore.QTimer.singleShot(0, self._chain_tab)
        QtCore.QTimer.singleShot(0, self._no_autofocus)

    def _no_autofocus(self):
        """A view opens with nothing focused: the ring means "the keyboard is here", not "a page just opened"."""
        v = self
        while v is not None and not isinstance(v, qa.QtTab):
            v = v.parentWidget()
        fw = QtWidgets.QApplication.focusWidget()
        if fw is not None and (v or self).isAncestorOf(fw) and QtWidgets.QApplication.mouseButtons() == Qt.NoButton:
            fw.clearFocus()

    def paintEvent(self, _ev):
        t, k, eng = tokens()
        if (k, t.get("accent"), t.get("bg"), self._beg, len(self.items), tuple(it["w"].isEnabled() for it in self.items)) != self._lk:
            QtCore.QTimer.singleShot(0, self.sync)
        if not k:
            return
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()); w, h = r.width(), r.height()
        line, acc, txt = col(t, "line"), col(t, "accent"), col(t, "text")
        if k == "Signal":                                 # board header: filled strip, heavy left block, rule
            p.fillRect(r, alpha(acc, .16)); p.fillRect(QtCore.QRectF(0, 0, 6, h), acc)
            p.fillRect(QtCore.QRectF(0, h - 2, w, 2), txt)
        elif k == "Atlas":                                # a thin rule over a thick one, above and below
            p.setPen(QtGui.QPen(txt, 1)); p.drawLine(0, 1, int(w), 1); p.drawLine(0, h - 4, int(w), h - 4)
            p.setPen(QtGui.QPen(txt, 2.2)); p.drawLine(0, int(h - 1), int(w), int(h - 1))
        elif k == "Fiber":                                # a plain trace: nothing on it is live, so it has no node
            p.setPen(QtGui.QPen(alpha(acc, .55), 1)); p.drawLine(self.flow.contentsMargins().left(), int(h - 2), int(w), int(h - 2))
        elif k == "Studio":                               # a raised hardware strip with screws
            g = QtGui.QLinearGradient(0, 0, 0, h)
            top_, low_ = QtGui.QColor(t.get("raised")), QtGui.QColor(t.get("panel"))
            if (top_.lightness() > 127) != (low_.lightness() > 127):      # Light: the meter panel stays black, this strip
                low_ = top_.darker(103)   # carries dark words: the muted count stays 4.5:1 at the foot of a second row
            g.setColorAt(0, top_); g.setColorAt(1, low_)
            p.setPen(QtGui.QPen(alpha(QtGui.QColor("#000000"), .6), 1)); p.setBrush(g)
            p.drawRoundedRect(r.adjusted(.5, .5, -.5, -1.5), 4, 4)        # no screws: a dot at each end read as a state lamp
        elif k == "Swiss":                                # text only, one heavy rule and one hairline
            p.fillRect(QtCore.QRectF(0, 0, w, 3), txt); p.fillRect(QtCore.QRectF(0, h - 1, w, 1), line)
        elif k == "Phosphor":
            p.setPen(QtGui.QPen(alpha(acc, .45), 1, Qt.DashLine)); p.drawLine(0, int(h - 2), int(w), int(h - 2))
        elif k == "Blueprint":
            pass                                           # the cells draw the frame
        elif k == "Scope":
            p.setPen(QtGui.QPen(alpha(line, .9), 1)); p.drawLine(0, int(h - 1), int(w), int(h - 1))
        elif k == "Sleek":
            p.setPen(QtGui.QPen(alpha(line, .7), 1)); p.drawLine(0, int(h - 1), int(w), int(h - 1))
        p.end()

    def compose(self, t, k, eng):
        for c in self.cells:
            c.release()
        for it in self.items:
            if it["role"] == "seg":
                it["w"].setParent(self)
        for d in self.deco:
            d.hide(); d.deleteLater()
        self.cells, self.deco = [], []
        while self.flow.count():
            self.flow.takeAt(0)
        for c in self.findChildren(Cell, options=Qt.FindDirectChildrenOnly):
            c.deleteLater()
        self.setStyleSheet((bar_qss(t, k, eng) + segmented_qss(t, k)) if k else "")
        m = {"Sleek": (0, 8, 0, 8), "Signal": (16, 8, 12, 8), "Atlas": (2, 8, 2, 10), "Scope": (0, 6, 0, 8),
             "Fiber": (0, 6, 0, 10), "Blueprint": (0, 6, 0, 6), "Studio": (16, 6, 16, 7), "Swiss": (0, 10, 0, 8),
             "Root": (0, 4, 0, 4), "Phosphor": (0, 4, 0, 6)}.get(k, (0, 0, 0, 0))
        self.flow.setContentsMargins(*m)
        sp = {"Blueprint": 8, "Studio": 10, "Root": 14, "Phosphor": 14, "Swiss": 22, "Atlas": 16}.get(k, 10)
        self.flow._sp = self._sp0 = sp
        order = {"filter": 0, "seg": 1, "toggle": 2, "choice": 3, "action": 4, "count": 5}
        if k in ("Swiss", "Atlas"):
            order = {"filter": 0, "choice": 1, "toggle": 2, "action": 3, "count": 4, "seg": 1}
        items = sorted(self.items, key=lambda it: order.get(it["role"], 9))     # a button keeps its place when it greys out (usr-adv-R2-07)
        frame = k in ("Blueprint", "Scope", "Studio")
        lead = self._lead_text(k) if any(i["role"] == "filter" for i in items) else ""
        if k == "Atlas" and self.lead is None and any(i["role"] == "filter" and i["cap"] for i in items):
            lead = ""                 # the field says "Show only": no second label in front of it
        if lead:
            lbl = QtWidgets.QLabel(lead); lbl.setObjectName("sblead"); self.deco.append(lbl)
            lbl.setParent(self); self.flow.addWidget(lbl); lbl.show()
        seg_cell, said_show = None, False
        holders = {}                              # pair index -> the widget that holds both cells
        folded = self._fold(items)
        for it in items:
            w, role = it["w"], it["role"]
            if it in folded:
                w.hide()
                if it is folded[0]:
                    typed = k in ("Swiss", "Atlas", "Root", "Phosphor")          # one arrow, drawn as on "More" (menu_arrow)
                    more = QtWidgets.QPushButton(T("Filters") + (" \u25be" if typed else ""), self)
                    if typed:
                        more.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0; }")
                    more.setAccessibleName(T("Filters"))
                    menu = QtWidgets.QMenu(more)
                    menu.aboutToShow.connect(lambda m=menu, f=folded: self._fold_menu(m, f))
                    more.setMenu(menu)
                    more._menu = menu
                    self.deco.append(more); self.flow.addWidget(more); more.show()
                continue
            hidden = self._beg and role not in ("filter", "count") and not it["ess"]
            if it["adv"] and self._beg:
                hidden = True
            if role == "choice" and hasattr(w, "field_label"):
                lab = w.field_label
                orig = getattr(lab, "_orig", lab.text())
                stack = k in CAPTION_STACK
                lab.setVisible(not stack)
                lab.setText(self._cap_text(orig, k))
            if role == "filter" and hasattr(w, "field_label"):     # Atlas writes it small (fed-A-R4-04); every other look as written:
                lab = w.field_label                                 # the small letters stayed after Atlas ("search:", uxp-B-R5-01)
                lab._orig = getattr(lab, "_orig", lab.text())
                lab.setText(self._cap_text(lab._orig, k) if k == "Atlas" else lab._orig)
                lab.setVisible(k != "Blueprint")
            cap = it["cap"].rstrip(":： ") if role == "choice" else ""
            if role == "choice" and not cap and k == "Blueprint":
                cap = w.accessibleName()                          # every field of the title block has its caption
            if role == "toggle" and k in CAPTION_STACK and frame:
                cap = ""
            if role == "filter" and k == "Scope":
                cap = "" if it["cap"] else T("Filter")            # one label, left of the field
            if role == "filter" and k in CAPTION_STACK:      # one label a cell: the field's own word is the caption (imp-B-R5-05)
                cap = "" if k == "Studio" else (it["cap"].rstrip(":\uff1a ") or T("Filter"))
            if role == "toggle" and k == "Blueprint":
                pause = getattr(w, "short", "") in ("Pause", T("Pause"))       # "SHOW: Pause" says nothing (uxp-B-R3-01)
                cap = " " if said_show or pause else T("Show")          # one caption over the switches, not "SHOW" twice (uxp-B-08)
                said_show = said_show or not pause
            if role in ("action", "count") and k in CAPTION_STACK:
                cap = ""
            use_frame = frame and role not in ("action", "count")
            if k == "Scope":
                use_frame = role in ("filter", "choice")       # never a toggle or a button
            if hasattr(w, "field_label") and w.layout() is not None:
                w.layout().setSpacing(10 if k == "Scope" else 6)
            elif role == "filter" and k == "Scope" and w.layout() is not None:
                w.layout().setSpacing(10)
            if role == "seg":
                if seg_cell is None:
                    seg_cell = QtWidgets.QWidget(self); seg_cell.setObjectName("sbseg")
                    sl = QtWidgets.QHBoxLayout(seg_cell); sl.setContentsMargins(0, 0, 0, 0); sl.setSpacing(0 if k else 16)      # Legacy: plain radios need air between them
                    self.deco.append(seg_cell)
                    self.flow.addWidget(seg_cell)
                seg_cell.layout().addWidget(w); w.setVisible(not hidden)
                seg_cell.setVisible(True)
                continue
            if role == "count":
                w.setVisible(not hidden)
                self.flow.addWidget(w)
                continue
            cell = Cell(self, w, cap, k, use_frame)
            self.cells.append(cell)
            n = next((i for i, pair in enumerate(self.pairs) if any(x is w or w.isAncestorOf(x) for x in pair)), None)
            if n is None:
                self.flow.addWidget(cell)
            else:
                if n not in holders:
                    holders[n] = box = QtWidgets.QWidget(self); box.setObjectName("sbpair")
                    bl = QtWidgets.QHBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.setSpacing(sp)
                    self.deco.append(box); self.flow.addWidget(box); box.setVisible(not hidden)
                holders[n].layout().addWidget(cell, 0, Qt.AlignBottom if k in CAPTION_STACK else Qt.AlignVCenter)     # level with the field, not its caption
                if not hidden:
                    holders[n].setVisible(True)
            cell.setVisible(not hidden)
            w.setVisible(not hidden)
            if role == "toggle" and k == "Root" and not w.toolTip():       # the words behind the flag
                w.setToolTip(w.text())
        self._chain_tab()
        self.updateGeometry()
        self.update()
        QtCore.QTimer.singleShot(0, self._relayout)        # the new fonts and frames are polished by now: measure again

    def stops(self):
        """The bar's Tab stops in the order they are laid out (the items are placed by role, not in the order made)."""
        out = []
        for i in range(self.flow.count()):
            w = self.flow.itemAt(i).widget()
            if w is None:
                continue
            out += [x for x in [w] + w.findChildren(QtWidgets.QWidget)
                    if x.focusPolicy() & Qt.TabFocus and x.focusProxy() is None and not x.isHidden()
                    and x.window() is w.window()]       # not a choice's drop-down list, a window of its own
        return out

    def _chain_tab(self):
        stops = self.stops()
        for a, b in zip(stops, stops[1:]):
            if a.window() is b.window():      # a view not yet in the window is chained when it is shown
                QtWidgets.QWidget.setTabOrder(a, b)

    def _relayout(self):
        for it in self.items:
            it["w"].updateGeometry()
        for c in self.cells:
            c.updateGeometry()
        v = self
        while v is not None and not isinstance(v, qa.QtTab):
            v = v.parentWidget()
        for name in ("_fit_hint", "_fit_filters"):      # widths a view measured itself, before this look was on its boxes
            if hasattr(v, name):
                getattr(v, name)()
        self._one_height()
        self.flow.invalidate(); self._fit_rows(); self.updateGeometry(); self.update()
        self._chain_tab()       # again once every item is shown and in its cell
        pw = self.parentWidget()
        if pw is not None and pw.layout() is not None:
            pw.layout().invalidate()

    def _one_height(self):
        """Blueprint's title block: every box of the row is as high as the highest, a captioned field, a choice and a button alike."""
        if look()[1] != "Blueprint":
            return
        for c in self.cells:
            c.setMinimumHeight(0); c.layout().invalidate()
        h = max((c.sizeHint().height() for c in self.cells if not c.widget.isHidden()), default=0)
        for c in self.cells:                     # a button the view shows later stands as high too
            c.setMinimumHeight(h)
            if not c.frame and isinstance(c.widget, QtWidgets.QAbstractButton):
                c.widget.setSizePolicy(c.widget.sizePolicy().horizontalPolicy(), QtWidgets.QSizePolicy.Expanding)

    def rows(self):
        """How many lines the controls take at this width (FlowLayout's own wrap rule)."""
        m = self.flow.contentsMargins()
        left, right = m.left(), self.width() - m.right()
        n, x = 0, left
        for i in range(self.flow.count()):
            it = self.flow.itemAt(i)
            if it.widget() is not None and it.widget().isHidden():
                continue
            w = it.sizeHint().width()
            if not n or (x > left and x + w > right):
                n, x = n + 1, left
            x += w + self.flow._sp
        return n

    def _fit_rows(self):
        """Never three rows of filters over a list (uns-A-05, uxp-A-11, fed-A-24): where the captions beside their
        choices would need a third, they stand above them, and every filter stays in sight (M-094)."""
        if self.width() < 100:
            return

        def stale(w):
            """Its cell, and the pair that holds the cell, measure themselves again."""
            while w is not None and w is not self:
                if w.layout() is not None:
                    w.layout().invalidate(); w.layout().activate()
                w.updateGeometry()
                w = w.parentWidget()

        def stack(on):
            for it in self.items:
                w = it["w"]
                roles = ("choice", "filter") if look()[1] == "Scope" else ("choice",)      # (Scope: the search's label too)
                if it["role"] not in roles or not hasattr(w, "field_label") or not isinstance(w.layout(), QtWidgets.QBoxLayout):
                    continue
                lay = w.layout()
                way = QtWidgets.QBoxLayout.TopToBottom if on else QtWidgets.QBoxLayout.LeftToRight
                if lay.direction() == way:
                    continue
                lay.setDirection(way)
                lay.setSpacing(1 if on else 10 if look()[1] == "Scope" else 6)
                if look()[1] == "Phosphor" and not self._beg:       # a "=" with its value on the next line points at nothing (hal-C-R3-05)
                    text = w.field_label.text().rstrip("=")
                    w.field_label.setText(text if on else text + "=")
                stale(w)
            if look()[1] == "Scope":         # the captions its cells carry too: one label position to a row (fed-B-R6-03)
                for cell in self.cells:
                    if cell.cap is not None:
                        cell.layout().setDirection(QtWidgets.QBoxLayout.TopToBottom if on else QtWidgets.QBoxLayout.LeftToRight)
                        cell.layout().setSpacing(1 if on else 10)
                        stale(cell)
            self.flow.invalidate()

        def tight(on):
            """The last step: one gap for all, and each choice as wide as what it shows (its list opens as wide as ever)."""
            self.flow._sp = 8 if on else self._sp0
            for it in self.items:
                if it["role"] != "choice":
                    continue
                for box in [it["w"]] + it["w"].findChildren(QtWidgets.QComboBox):
                    if not isinstance(box, QtWidgets.QComboBox):
                        continue
                    if on:
                        if not hasattr(box, "_width0"):
                            box._width0 = None
                            box.currentTextChanged.connect(lambda *_: QtCore.QTimer.singleShot(0, self._fit_rows))
                        if box._width0 is None or (box.minimumWidth(), box.maximumWidth()) != (box._width1,) * 2:
                            box._width0 = (box.minimumWidth(), box.maximumWidth())
                        box._width1 = box.fontMetrics().horizontalAdvance(box.currentText()) + 52
                        box.setFixedWidth(box._width1)
                    elif getattr(box, "_width0", None):
                        # only while the box still has the width set here: its view may have measured it again for another look
                        if (box.minimumWidth(), box.maximumWidth()) == (box._width1,) * 2:
                            box.setMinimumWidth(box._width0[0]); box.setMaximumWidth(box._width0[1])
                        box._width0 = None
                stale(it["w"])
            self.flow.invalidate()

        tight(False)
        stack(False)
        stacked = self.rows() > 2
        if stacked:
            stack(True)
        if self.rows() > 2:
            tight(True)
        elif self.rows() == 2:          # one button alone on row 2 (sizes-R3-06): closer gaps may bring it back up
            tight(True)
            if self.rows() != 1 and look()[1] == "Scope":     # Scope's brackets are wide: captions over their choices make one line
                stack(True)                                   # where Sort and More stood alone on a second (fed-B-R5-04)
                if self.rows() != 1 and not stacked:          # never undo what kept a third row away
                    stack(False)
            if self.rows() != 1:
                tight(False)
                if self.rows() > 2:
                    tight(True)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            QtCore.QTimer.singleShot(0, self._fit_rows)
        QtCore.QTimer.singleShot(0, self.sync)          # (a short window folds its choices: see _fold)

    _tried = None

    def event(self, ev):
        """A box measured again after the rows were fitted (its view does that for a new look or language) can push a
        third row: fit once more for each new set of widths."""
        if ev.type() == QtCore.QEvent.LayoutRequest and self.width() >= 100 and self.rows() > 2:
            now = (self.width(), tuple(self.flow.itemAt(i).sizeHint().width() for i in range(self.flow.count())))
            if now != self._tried:
                self._tried = now
                QtCore.QTimer.singleShot(0, self._fit_rows)
        return super().event(ev)

    lead = None
    one_label = False

    def _lead_text(self, k):
        if self.lead and self.lead.get(k) == "":          # a page whose field label already says it
            return ""
        if self.one_label and getattr(self.window(), "beginner_mode", False):      # no second "Find:" beside "Show only"
            return ""
        if getattr(self.window(), "beginner_mode", False) and k in ("Root", "Phosphor"):
            if any(i["role"] == "filter" and i["cap"] for i in self.items):
                return ""                                 # the field's own label says it: "Search: Search:" (lang-R2-04)
            return qa.labelled(T("Find"))                       # Beginner: no shell commands
        if self.lead and k in self.lead:
            return self.lead[k]
        if k in ("Phosphor", "Atlas", "Signal"):
            hints = [i["w"].findChild(QtWidgets.QLineEdit) or i["w"] for i in self.items if i["role"] == "filter"]
            said = tuple(T(x) for x in ("Find", "Filter", "Search"))
            if k == "Phosphor" and any(i["role"] == "filter" and i["cap"] for i in self.items):
                return ""                                 # "FIND> Search:" (lang-R2-04)
            own = [str(getattr(h, "placeholderText", str)()) for h in hints]
            said_here = any(x.startswith(said) or ":" in x[:14] for x in own)      # "Filtrar: ..." says it too (fed-A-R5-03)
            if k == "Atlas" and said_here:
                return ""                                 # "Find — Find" (uxp-A-R3-04)
            if k == "Signal" and any(i["role"] == "filter" and (i["cap"] or str(getattr(h, "placeholderText", str)()).startswith(said))
                                     for i, h in zip([i for i in self.items if i["role"] == "filter"], hints)):
                return ""                                 # "Filter  Filter:" (uxp-A-R4-02)
        return {"Root": "$ grep -i", "Phosphor": T("FIND") + ">", "Atlas": T("Find") + " —",      # a plain word, not the book's "Index"
               
                "Signal": T("Filter")}.get(k, "")

    def _cap_text(self, orig, k):
        s = orig.rstrip(":： ").strip()
        if self._beg and k in ("Root", "Phosphor"):       # no "--device" or "device=" for a Beginner (uxp-C-R2-04)
            return orig
        if k == "Root":
            return "--" + re.sub(r"\s+", "-", s.lower())
        if k == "Phosphor":
            return s.lower() + "="
        if k == "Atlas":
            return qa.labelled(s.lower())                 # French: a space before the colon (lang-R2-11)
        if k == "Swiss":
            return s
        return orig


def bar_qss(t, k, eng):
    """The look of the fields, choices and buttons inside the bar (one rule set per style)."""
    g = lambda key, fb="#888888": t.get(key) or fb          # noqa: E731
    text, mut, line, acc, bg, edge = g("text"), g("muted"), g("line"), g("accent"), g("bg"), g("edge")
    surf, raised = g("surf"), g("raised")

    def fam(role):
        return eng.font_css(k, role) if eng else "sans-serif"
    mono, serif = fam("mono"), fam("serif")
    base = "QLabel{background:transparent;}"
    # a button that is off is paler than every enabled one: in the muted ink alone it read as one more button (usr-beg-R6-04)
    a_, b_ = QtGui.QColor(mut), QtGui.QColor(bg)
    off = QtGui.QColor(*(int(a_.getRgb()[i] * .68 + b_.getRgb()[i] * .32) for i in range(3))).name()
    dis = "QPushButton:disabled{color:%s;border-color:%s;background:transparent;text-decoration:none;}" % (off, line)
    # The page's main button keeps its fill AND its ink: the rules below name every QPushButton, which took the app's
    # accent ground from #primary and left the ink that was made for it (uns-A-R4-01: white on paper, black on black).
    fill, ink = (text, bg) if k == "Root" else (acc, g("on_accent", bg))
    main = ("QPushButton#primary{background:%s;color:%s;border:1px solid %s;text-decoration:none;font-weight:bold;padding:4px 14px;}"
            "QPushButton#primary:focus{border:2px solid %s;}"
            "QPushButton#primary:disabled{background:transparent;color:%s;border:1px solid %s;}" % (fill, ink, fill, text, mut, line))
    dis += main
    if k == "Sleek":
        return base + (
            "QLineEdit{background:%s;border:1px solid %s;border-radius:16px;padding:4px 14px;min-height:22px;}"
            "QComboBox{border:1px solid %s;border-radius:8px;padding:3px 8px;}"
            "QPushButton{border:1px solid %s;border-radius:8px;padding:4px 12px;background:transparent;}"
            "QLabel#sbcap,QLabel{color:%s;}" % (surf, edge, line, line, mut)) + dis     # the field's box at 3:1: a blank pill was invisible
    if k == "Signal":
        return base + (
            "QLineEdit{background:%s;border:2px solid %s;border-radius:0;padding:3px 8px;min-height:22px;}"
            "QComboBox{border:2px solid %s;border-radius:0;padding:2px 6px;background:%s;}"
            "QPushButton{border:2px solid %s;border-radius:0;padding:3px 10px;font-weight:bold;background:%s;}"
            "QLabel#sblead{font-weight:bold;color:%s;}" % (surf, text, text, surf, text, surf, text)) + dis
    if k == "Atlas":
        return base + (
            "QLineEdit{background:transparent;border:none;border-bottom:1px solid %s;border-radius:0;padding:2px 2px;"
            "font-family:%s;font-style:italic;min-height:22px;}"
            "QComboBox{background:transparent;border:none;border-bottom:1px dotted %s;border-radius:0;font-family:%s;font-style:italic;}"
            "QPushButton{background:transparent;border:none;font-family:%s;font-style:italic;text-decoration:underline;padding:2px 4px;}"
            "QLabel{font-family:%s;font-style:italic;color:%s;}QLabel#sblead{font-variant:small-caps;color:%s;}"
            % (text, serif, mut, serif, serif, serif, mut, text)) + dis
    if k == "Scope":                                      # every control 32 px, one centre line
        return base + (
            "QLineEdit{background:%s;border:1px solid %s;border-radius:2px;padding:3px 8px;min-height:24px;max-height:24px;}"
            "QComboBox{background:%s;border:1px solid %s;border-radius:2px;padding:3px 6px;min-height:24px;max-height:24px;}"
            "QPushButton{background:transparent;border:1px solid %s;border-radius:2px;padding:3px 10px;color:%s;min-height:24px;max-height:24px;}"
            "QLabel#sbcap{color:%s;font-size:12px;}" % (bg, edge, bg, edge, edge, acc, mut)) + dis
    if k == "Fiber":
        return base + (
            "QLineEdit{background:transparent;border:1px solid %s;border-radius:14px;padding:4px 14px;min-height:22px;}"
            "QComboBox{background:transparent;border:1px solid %s;border-radius:12px;padding:2px 10px;}"
            "QPushButton{background:transparent;border:1px solid %s;border-radius:14px;padding:4px 14px;color:%s;}"
            "QLabel{color:%s;}" % (acc, line, acc, acc, mut)) + dis
    if k == "Blueprint":
        return base + (
            "QLineEdit{background:transparent;border:none;border-radius:0;padding:1px 2px;font-family:%s;min-height:22px;}"
            "QComboBox{background:transparent;border:none;border-radius:0;padding:0 2px;font-family:%s;}"
            "QPushButton{background:transparent;border:1px solid %s;border-radius:0;padding:5px 10px;font-family:%s;}"
            "QLabel#sbcap{font-family:%s;font-size:12px;color:%s;}" % (mono, mono, text, mono, mono, acc)) + dis
    if k == "Studio":
        return base + (
            "QLineEdit{background:%s;border:1px solid #000000;border-radius:3px;padding:3px 8px;min-height:22px;}"
            "QComboBox{background:%s;border:1px solid #000000;border-radius:3px;padding:2px 6px;}"
            "QPushButton{background:%s;border:1px solid %s;border-bottom:2px solid %s;border-radius:3px;padding:4px 12px;}"
            "QLabel#sbcap{font-size:12px;color:%s;}" % (bg, bg, raised, edge, edge, mut)) + dis
    if k == "Swiss":
        return base + (
            "QLineEdit{background:transparent;border:none;border-bottom:2px solid %s;border-radius:0;padding:2px 0;min-height:22px;}"
            "QComboBox{background:transparent;border:none;border-radius:0;font-weight:bold;padding:2px 0;}"
            "QPushButton{background:transparent;border:none;text-decoration:underline;font-weight:bold;padding:2px 2px;}"
            "QLabel{color:%s;}" % (text, mut)) + dis
    if k == "Root":
        return base + (
            "QLineEdit{background:transparent;border:none;border-bottom:1px dashed %s;border-radius:0;padding:1px 2px;"
            "font-family:%s;min-height:22px;min-width:180px;}"
            "QComboBox{background:transparent;border:none;border-radius:0;font-family:%s;padding:0 2px;color:%s;}"
            "QPushButton{background:transparent;border:1px solid %s;border-radius:0;font-family:%s;color:%s;padding:2px 8px;}"
            "QLabel{font-family:%s;color:%s;}QLabel#sblead{color:%s;}" % (mut, mono, mono, g("link"), mut, mono, g("link"), mono, mut, text)) + dis + (
            "QPushButton:disabled{border:1px dashed %s;}" % mut)
    if k == "Phosphor":
        return base + (
            "QLineEdit{background:transparent;border:none;border-bottom:1px solid %s;border-radius:0;padding:1px 2px;"
            "font-family:%s;min-height:22px;}"
            "QComboBox{background:transparent;border:none;border-radius:0;font-family:%s;color:%s;}"
            "QPushButton{background:transparent;border:1px solid %s;border-radius:0;font-family:%s;color:%s;padding:2px 8px;}"
            "QLabel{font-family:%s;color:%s;}QLabel#sblead{color:%s;}" % (acc, mono, mono, acc, acc, mono, acc, mono, mut, acc)) + dis + (
            "QPushButton:disabled{border:1px dashed %s;}" % mut)      # a greyed button reads as off, not as one more button
    return ""


def segmented_qss(t, k):
    """Radio buttons as one segmented control (Topology | Connections) in the style's form."""
    g = lambda key, fb="#888888": t.get(key) or fb          # noqa: E731
    acc, line, text, onacc, mut = g("accent"), g("edge"), g("text"), g("on_accent"), g("muted")
    rad = {"Sleek": 8, "Fiber": 14, "Studio": 3, "Scope": 2}.get(k, 0)
    pad = "padding:4px 12px;"
    if k == "Root":      # red is a problem or the main action: the chosen half is white and underlined (hal-C-16)
        return ("QRadioButton{background:transparent;border:none;border-bottom:2px solid transparent;%s}QRadioButton::indicator{width:0;height:0;}"
                "QRadioButton:checked{color:%s;border-bottom:2px solid %s;}QRadioButton:!checked{color:%s;}" % (pad, text, text, mut))
    if k == "Phosphor":
        return ("QRadioButton{background:transparent;border:none;%s}QRadioButton::indicator{width:0;height:0;}"
                "QRadioButton:checked{color:%s;}QRadioButton:!checked{color:%s;}" % (pad, acc, mut))
    if k == "Swiss":
        return ("QRadioButton{background:transparent;border:none;border-bottom:3px solid transparent;%s}"
                "QRadioButton::indicator{width:0;height:0;}QRadioButton:checked{border-bottom:3px solid %s;font-weight:bold;}"
                "QRadioButton:disabled{color:%s;}" % (pad, text, mut))
    if k == "Atlas":
        return ("QRadioButton{background:transparent;border:none;border-bottom:2px solid transparent;font-style:italic;%s}"
                "QRadioButton::indicator{width:0;height:0;}QRadioButton:checked{border-bottom:2px solid %s;font-style:normal;font-weight:bold;}"
                "QRadioButton:disabled{color:%s;}" % (pad, acc, mut))
    return ("QRadioButton{background:transparent;border:1px solid %s;border-radius:%dpx;%s}QRadioButton::indicator{width:0;height:0;}"
            "QRadioButton:checked{background:%s;color:%s;border-color:%s;}QRadioButton:disabled{color:%s;}"
            % (line, rad, pad, acc, onacc, acc, mut)) + (
            "QRadioButton#segFirst,QRadioButton#segLast{border-radius:0;}"      # one pill track, not two boxes butted together
            "QRadioButton#segFirst{border-right:none;border-top-left-radius:14px;border-bottom-left-radius:14px;}"
            "QRadioButton#segLast{border-left:none;border-top-right-radius:14px;border-bottom-right-radius:14px;}" if k == "Sleek" else "")


def make_toggle(text, short=None):
    return Toggle(text, short)
