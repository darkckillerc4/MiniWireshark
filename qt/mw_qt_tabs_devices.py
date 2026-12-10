"""MiniWireshark V6 Modern on Qt: the Devices view (themes thread; see CONTRACT.md).

The rows are the core's own words (DevicesTab.values) and visibility rules
(DevicesTab._visible); the style engine paints each row in its style's form.
The full detail of a device is one Enter away, in the Inspector.
"""
import types

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

import mw_qt_app as qa
from mw_qt_app import QtTab, register_tab, T, load_style_engine

KEY, ROW, RANK, VMAX = Qt.UserRole + 1, Qt.UserRole + 2, Qt.UserRole + 3, Qt.UserRole + 4


class Head(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.title, self.detail, self.warn = "", "", False
        self.setFixedHeight(84)

    def paintEvent(self, _ev):
        eng = load_style_engine()
        if eng is None:
            return
        p = QtGui.QPainter(self)
        try:
            eng.paint_list_head(p, self.width(), self.height(), self.title, self.detail, self.warn)
        finally:
            p.end()


class Cols(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(22)

    def paintEvent(self, _ev):
        eng = load_style_engine()
        if eng is None:
            return
        p = QtGui.QPainter(self)
        try:
            eng.paint_list_cols(p, self.width(), self.height())
        finally:
            p.end()


class RowDelegate(QtWidgets.QStyledItemDelegate):
    """Rows painted by the style engine: paint = its painter's name, heights = its row-height table."""
    def __init__(self, parent, paint="paint_device_row", heights="ROW_H"):
        super().__init__(parent)
        self.fn, self.heights = paint, heights

    def sizeHint(self, _opt, _idx):
        eng = load_style_engine()
        k = (eng.STATE["style"] if eng else "") or "Sleek"
        return QtCore.QSize(200, getattr(eng, self.heights).get(k, 40) if eng else 40)

    def paint(self, p, opt, idx):
        eng = load_style_engine()
        if eng is None:
            return super().paint(p, opt, idx)
        sel = bool(opt.state & QtWidgets.QStyle.State_Selected)
        if self.fn == "paint_device_row":
            eng.paint_device_row(p, QtCore.QRectF(opt.rect), idx.data(ROW), idx.data(RANK), idx.data(VMAX), sel)
        else:
            getattr(eng, self.fn)(p, QtCore.QRectF(opt.rect), idx.data(ROW), idx.data(RANK), sel)
        if opt.state & QtWidgets.QStyle.State_HasFocus:
            p.save(); p.setPen(QtGui.QPen(opt.palette.highlight().color(), 1, Qt.DotLine))
            p.drawRect(opt.rect.adjusted(1, 1, -2, -2)); p.restore()


@register_tab
class DevicesView(QtTab):
    name = "devices"
    page_head = False  # the list's own headline (count, online) replaces it

    SORTS = ("Busiest first", "Name", "Last seen")

    def build(self):
        cfg = self.win.config
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.head = Head()
        lay.addWidget(self.head)
        bar = QtWidgets.QWidget(); bar.setObjectName("toolbar")
        fl = qa.FlowLayout(bar)
        self.off = QtWidgets.QCheckBox(T("Show offline")); self.off.setChecked(bool(cfg.get("devices.show_inactive", False)))
        self.exp = QtWidgets.QCheckBox(T("Show expired")); self.exp.setChecked(bool(cfg.get("devices.show_expired", False)))
        for c in (self.off, self.exp):
            c.toggled.connect(self._vis_changed); fl.addWidget(c)
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText(T("Filter: name, IP, MAC, maker…"))
        self.q.setAccessibleName(T("Filter devices")); self.q.setClearButtonEnabled(True); self.q.setMinimumWidth(220)
        self._soon = QtCore.QTimer(self, singleShot=True, interval=150, timeout=self.rebuild)
        self.q.textChanged.connect(lambda _s: self._soon.start())
        fl.addWidget(self.q)
        self.sort = QtWidgets.QComboBox(); self.sort.addItems([T(s) for s in self.SORTS])
        self.sort.setAccessibleName(T("Sort devices")); self.sort.currentIndexChanged.connect(self.rebuild)
        fl.addWidget(self.sort)
        self.details = QtWidgets.QPushButton(T("Details"))
        self.details.setToolTip(T("Double-click a device for details, or right-click for actions."))
        self.details.clicked.connect(self._open)
        fl.addWidget(self.details)
        self.merge = QtWidgets.QPushButton(T("Merge devices…"))
        self.merge.setToolTip(T("Merging opens in the classic window for now."))
        self.merge.setEnabled(False)
        fl.addWidget(self.merge)
        self.count = QtWidgets.QLabel(""); self.count.setObjectName("muted")
        fl.addWidget(self.count)
        lay.addWidget(bar)
        self.cols = Cols()
        lay.addWidget(self.cols)
        self.items = QtGui.QStandardItemModel(self)
        self.list = QtWidgets.QListView()
        self.list.setObjectName("devicesList")
        self.list.setModel(self.items)
        self.list.setItemDelegate(RowDelegate(self.list))
        self.list.setUniformItemSizes(True)
        self.list.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.list.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.list.setAccessibleName(T("Devices on your network"))
        self.list.doubleClicked.connect(lambda _i: self._open())
        self.list.activated.connect(lambda _i: self._open())
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.list, 1)
        self.empty = QtWidgets.QLabel(""); self.empty.setObjectName("muted"); self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignCenter); self.empty.hide()
        lay.addWidget(self.empty, 1)
        self._sig = None

    # the core's DevicesTab, read with this view in place of its Tk widgets
    def _shim(self):
        return types.SimpleNamespace(
            app=self.win, model=self.model,
            filter_var=types.SimpleNamespace(get=self.q.text),
            show_inactive_var=types.SimpleNamespace(get=self.off.isChecked),
            show_expired_var=types.SimpleNamespace(get=self.exp.isChecked))

    def rows(self):
        mw = qa.mw; tab = mw.DevicesTab; sh = self._shim()
        out = []
        for key, dev in list(self.model.registry.by_key.items()):
            if not tab._visible(sh, dev):
                continue
            v = tab.values(sh, dev)
            out.append(dict(key=key, name=str(v[1]), cls=str(v[2]), ip=str(v[3]), mac=str(v[4]), status=str(v[8]),
                            last=str(v[10]), up=dev.bytes_up, down=dev.bytes_down, seen=dev.last_seen or 0,
                            active=dev.state == mw.STATE_ACTIVE))
        s = self.sort.currentIndex()
        for d in out:
            d["ranked"] = s == 0  # a rank number only means something when sorted by data
        out.sort(key=[lambda d: -(d["up"] + d["down"]), lambda d: d["name"].lower(), lambda d: -d["seen"]][s])
        return out

    def refresh(self):
        self.rebuild()

    def rebuild(self):
        rows = self.rows()
        sig = tuple((d["key"], d["name"], d["status"], d["up"] + d["down"]) for d in rows)
        n_on = sum(d["active"] for d in rows)
        self.head.title = T("%d devices") % len(rows) if len(rows) != 1 else T("1 device")
        self.head.detail = T("%d online right now") % n_on + ("" if not self.q.text().strip() else T(", filtered"))
        self.head.warn = False
        self.head.update()
        self.count.setText(T("%d shown") % len(rows))
        if sig == self._sig:
            return
        self._sig = sig
        keep = {i.data(KEY) for i in self.list.selectionModel().selectedIndexes()} if self.list.selectionModel() else set()
        vmax = max([d["up"] + d["down"] for d in rows] + [1])
        self.items.clear()
        for i, d in enumerate(rows):
            it = QtGui.QStandardItem(d["name"])
            it.setData(d["key"], KEY); it.setData(d, ROW); it.setData(i, RANK); it.setData(vmax, VMAX)
            it.setToolTip("%s\n%s  %s\n%s" % (d["name"], d["ip"], d["mac"], d["status"]))
            it.setAccessibleDescription("%s, %s, %s" % (d["cls"], d["ip"], d["status"]))
            self.items.appendRow(it)
            if d["key"] in keep:
                self.list.selectionModel().select(self.items.index(i, 0), QtCore.QItemSelectionModel.Select)
        has = bool(rows)
        self.list.setVisible(has); self.cols.setVisible(has); self.empty.setVisible(not has)
        if not has:
            self.empty.setText(T("No devices match the filter.") if self.q.text().strip() else
                               T("No devices yet. They appear as soon as they send something on your network."))

    def _key(self):
        idx = self.list.currentIndex()
        return idx.data(KEY) if idx.isValid() else None

    def _open(self):
        k = self._key()
        if k is not None:
            self.win.show_device(k)

    def _menu(self, pos):
        k = self._key()
        dev = self.model.registry.by_key.get(k)
        if dev is None:
            return
        m = QtWidgets.QMenu(self)
        ident = dev.ip or dev.mac
        cb = QtWidgets.QApplication.clipboard()
        m.addAction(T("Details"), self._open)
        m.addAction(T("Filter packets to this device"), lambda: self.win.goto("packets", f'device:"{ident}"'))
        a = m.addAction(T("Copy IP"), lambda: cb.setText(dev.ip)); a.setEnabled(bool(dev.ip))
        a = m.addAction(T("Copy MAC"), lambda: cb.setText(dev.mac)); a.setEnabled(bool(dev.mac))
        m.exec(self.list.viewport().mapToGlobal(pos))

    def _vis_changed(self):
        cfg = self.win.config
        cfg.set("devices.show_inactive", self.off.isChecked())
        cfg.set("devices.show_expired", self.exp.isChecked())
        cfg.save()
        self.rebuild()

    def reset(self):
        self._sig = None
        self.items.clear()

    def on_style(self):
        self._sig = None
        self.list.doItemsLayout()
        self.head.update(); self.cols.update()
        self.rebuild()

    def set_arg(self, arg):
        if arg:
            self.q.setText(str(arg))

    def controls(self):
        return [("devices.offline", self.off), ("devices.expired", self.exp), ("devices.filter", self.q),
                ("devices.sort", self.sort), ("devices.details", self.details), ("devices.merge", self.merge),
                ("devices.list", self.list)]

    def first_focus(self):
        return self.list
