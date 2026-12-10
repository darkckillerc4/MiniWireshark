"""MiniWireshark V6 Modern on Qt: the Dashboard (themes thread; see CONTRACT.md).
The page is drawn by the style engine (mw_qt_style): one composition per style, from the live model."""
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from mw_qt_app import QtTab, register_tab, T, load_style_engine


class DashCanvas(QtWidgets.QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.data = None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(T("Dashboard: your network at a glance"))
        self.setToolTip(T("Press Enter to see every device"))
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
        if self.hasFocus():  # a visible focus ring for keyboard users
            p.setPen(QtGui.QPen(QtGui.QColor(self.view.win.tok("accent")), 2))
            p.drawRect(self.rect().adjusted(1, 1, -2, -2))
        p.end()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.view.win.goto("devices")
        else:
            super().keyPressEvent(ev)


@register_tab
class DashboardView(QtTab):
    name = "dash"
    page_head = False  # the page's own status sentence is the headline

    def build(self):
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.canvas = DashCanvas(self)
        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.canvas)
        self.scroll.viewport().installEventFilter(self)
        lay.addWidget(self.scroll, 1)

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Resize:
            eng = load_style_engine()
            w = self.scroll.viewport().width()
            self.canvas.resize(w, eng.page_height(w) if eng else 400)
        return False

    def refresh(self):
        eng = load_style_engine()
        if eng is None:
            return
        self.canvas.data = eng.data_from_model(self.model, self.win.device_label)
        self.canvas.update()

    def reset(self):
        self.canvas.data = None
        self.canvas.update()

    def on_style(self):
        self.canvas.update()

    def controls(self):
        return [("dash.page", self.canvas)]

    def first_focus(self):
        return self.canvas
