"""Classic on Qt: the Legacy look for the V6 Qt shell (Classic-on-Qt
thread; one writer). The shell draws its plain look (base_qss), then calls
apply(window, palette_name) when the style is "" (Legacy); this only adds.

Rule: same words, same regions, same colours as the Tk Classic window,
better rendering. Square corners, no gradients, no shadows, no motion.
Every colour comes from the core's THEMES entry or from a Tk Classic
literal mapped through the same PALETTES table, so Dark, high contrast and
the colourblind modes apply exactly as in Tk.

Also here, for the shell and the views to import (no edits to their
files): FocusOverlay (keyboard focus ring), ElidedLabel, ItemsLabel,
ClassicLineChart (anti-aliased chart, readout, keyboard), nice_max and
time_ticks. Spec: v6-plan/qt-classic/CLASSIC-QT-SPEC.md.
"""
import math
from PySide6.QtCore import QRectF
import os
import sys

from PySide6 import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
mw = None                      # the core, set by bind() or apply()

# ---- metrics (px at 100 %; multiplied by the UI scale and text size) ----
CLASSIC_QT = {
    "radius": 0,
    "space": (2, 4, 8, 12, 16, 24),
    "gutter": 12, "panel_pad": 16, "card_pad": (16, 10), "card_gap": 8,
    "tab_gap": 2, "group_gap": 5, "banner_inset": 24,
    "h_header": 42, "h_control": 28, "h_primary": 32, "h_tab": 26,
    "tab_pad": 12, "h_row": 24, "h_table_header": 26, "h_status": 24,
    "scrollbar": 12, "hit_min": 24, "help_measure": 720,
    "type": {  # px, weight (captions 11: Unslop crit, small text grows)
        "wordmark": (20, 700), "tagline": (13, 400), "body": (13, 400),
        "th": (13, 600), "page_title": (19, 700), "card_value": (16, 400),
        "primary": (15, 700), "caption": (12, 600), "status": (12, 400),
        "chart_title": (13, 700), "axis": (12, 400), "legend": (12, 400),
    },
    "caption_tracking": 0.4,
    "focus_width": 2, "focus_gap": 2,
    "chart": {"line": 2.0, "line_hc": 3.0,
              # QPen dash lengths are in pen widths: 5/4 px and 4/3 px
              "dash": (2.5, 2.0), "dash_hc": (4 / 3, 1.0), "ticks": 5, "gutter": 44,
              "dot": 8, "swatch": 20},
    "header_bg": "#2b3a55", "header_fg": "#ffffff",
    "motion_ms": 0,
}

FONT_STACK = {
    "win": ["Segoe UI Variable Text", "Segoe UI"],
    "mac": [],                       # QFontDatabase.systemFont(GeneralFont)
    "linux": ["Noto Sans", "DejaVu Sans"],   # after the system font
}


def _hex(c):
    return QtGui.QColor(c)


def _mix(a, b, f):
    a, b = _hex(a), _hex(b)
    return QtGui.QColor(round(a.red() + (b.red() - a.red()) * f),
                        round(a.green() + (b.green() - a.green()) * f),
                        round(a.blue() + (b.blue() - a.blue()) * f)).name()


def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    q = _hex(c)
    return 0.2126 * ch(q.red()) + 0.7152 * ch(q.green()) + \
        0.0722 * ch(q.blue())


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def is_dark(t):
    return _lum(t["window_bg"]) < 0.2


def classic_qt_tokens(t, palette=None, name=""):
    """THEMES entry (+ its PALETTES hex map) -> Classic-on-Qt colours.
    Every colour comes from the theme or from Tk Classic's own literal
    colours mapped through the same palette, so Dark, HC and the
    colourblind modes apply exactly as in Tk; only state steps are
    derived here."""
    pal = palette or {}

    def tk(hexcol):              # a Tk Classic literal, as this palette
        return pal.get(hexcol, hexcol)
    dark = is_dark(t)
    hc = " HC" in f" {name}" or bool(t.get("hc")) or (contrast(t["text_fg"], t["window_bg"]) >= 15
                               and t.get("focus", "").lower() in
                               ("#0a246a", "#ffd400"))
    k = dict(t)
    k["heading_fg"] = tk("#2b3a56")      # page, card and row titles
    k["caption_fg"] = tk("#666666")
    k["value_fg"] = tk("#222222")
    k["status_bg"] = tk("#e3e6eb")
    k["status_link"] = tk("#1a3a6b")
    k["header_bg"] = tk(CLASSIC_QT["header_bg"])    # Tk's navy band
    k["hdr_sel_bg"], k["hdr_sel_fg"] = "#ffffff", None      # None: the band's colour
    if dark and not t.get("hc") and " HC" not in f" {name}":
        # Classic dark: the band is the dark side panel, a step lighter: no trace of
        # the brand navy, never the light-mode navy over a charcoal body
        # (round 13: the same blue family as Light, only deeper: Dark opened on a near-black strip)
        k["header_bg"] = _mix(t["side_bg"], "#385587", .72)
        k["hdr_btn"] = _mix(k["header_bg"], "#ffffff", .10)
        k["hdr_edge"] = _mix(k["header_bg"], "#ffffff", .26)
        k["hdr_hover"] = _mix(k["header_bg"], "#ffffff", .18)
        # the chosen mode: a lifted pill with a white underline, never a white slab
        k["hdr_sel_bg"], k["hdr_sel_fg"] = _mix(k["header_bg"], "#ffffff", .21), "#ffffff"
    elif not hc and " HC" not in f" {name}":
        # Classic light: a mid blue band, so the Light theme does not open on a near-black strip
        k["header_bg"] = "#385587"
        k["hdr_btn"], k["hdr_edge"], k["hdr_hover"] = ("#4a6598", "#7a92bd", "#5774a6")
    else:
        k["hdr_btn"], k["hdr_edge"], k["hdr_hover"] = (
            "#3a4a68", "#56688a", "#46577a")
    # links as text need 4.5:1 (accent is 3.8:1 light, 2.9:1 dark)
    k["link_fg"] = t["accent"] if hc else ("#8ab4f8" if dark else "#1f66c7")
    k["dark"], k["hc"] = dark, hc
    if k["accent"].lower() == "#2b7de9":      # the chosen row and switch: white ink at 4.5:1, the Start button's blue (a11y-R4-01, uns-C-R5-03)
        k["accent"] = "#1f66c7"
    for _key in ("caption_fg",):         # captions (the nav's group names, page folios) read at 4.5:1 on the window, in every palette
        _n = 0
        while contrast(k[_key], k["window_bg"]) < 4.6 and _n < 12:
            k[_key] = _mix(k[_key], t["text_fg"], .2); _n += 1
    if dark and not hc:     # Tk's link navy maps to a grey in Dark: keep
        k["status_link"] = k["link_fg"]     # the status links link-blue
    k.setdefault("field_border", "#727a8c" if dark else "#858b97")
    if hc:
        k["field_border"] = t["text_fg"]
    base = t["side_bg"] if not dark else t["card_bg"]
    if dark:
        k["btn_bg"] = base
        k["btn_hover"] = _mix(base, "#ffffff", 0.08)
        k["btn_pressed"] = _mix(base, "#ffffff", 0.14)
        k["disabled_fg"] = "#8a919e"
    else:
        k["btn_bg"] = "#e6e8ec"
        k["btn_hover"] = "#dadbdf"
        k["btn_pressed"] = "#cecfd2"
        k["disabled_fg"] = "#6f6f6f"
    if hc:          # disabled must still read at 4.5:1 in high contrast
        k["disabled_fg"] = "#b0b6c0" if dark else "#444444"
    k["placeholder_fg"] = t["muted_fg"]     # 6:1 light, 7:1 dark
    # Tk's TabStrip: shown tab = tab_bg (the panel) under a 3 px accent
    # bar; the others side_bg with a side_bg bar; all labels text_fg bold
    k["tab_off_bg"] = t.get("side_bg", k["btn_bg"])
    k["panel_bg"] = t.get("tab_bg", t["text_bg"])
    k["primary"] = "#1f66c7"
    k["primary_hover"] = _mix("#1f66c7", "#000000", 0.05)
    k["primary_pressed"] = _mix("#1f66c7", "#000000", 0.10)
    k["axis_text"] = t["muted_fg"]
    # status text on the panel reads at 4.5:1 (dark red was about 3.5:1)
    for key in ("danger_fg", "warn_fg", "good_fg"):
        col = k.get(key)
        if not col:
            continue
        for _ in range(12):
            if contrast(col, k["panel_bg"]) >= 4.5:
                break
            col = _mix(col, "#ffffff" if dark else "#000000", .12)
        k[key] = col
    return k


def classic_qt_assets(k, folder):
    """Tiny per-theme SVGs the stylesheet points at (QSS can only draw an
    arrow from a file). Returns {name: path}."""
    import os
    os.makedirs(folder, exist_ok=True)
    out = {}
    for name, col in (("chevron", k["muted_fg"]),
                      ("chevron_off", k["disabled_fg"])):
        path = os.path.join(folder, f"{name}-{col.lstrip('#')}.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" width="10" '
                    'height="6" viewBox="0 0 10 6"><path d="M1 1l4 4 4-4" '
                    f'fill="none" stroke="{col}" stroke-width="1.5" '
                    'stroke-linecap="round" stroke-linejoin="round"/></svg>')
        out[name] = path.replace("\\", "/")
    # a check box: square, the tick drawn (state is never colour alone)
    for name, fill, edge, tick in (
            ("check_on", k["accent"], k["accent"], "#ffffff"),
            ("check_off", k["text_bg"], k["field_border"], None),
            ("check_on_off", k["btn_bg"], k["border"], k["disabled_fg"])):
        key = "-".join(c.lstrip("#") for c in (fill, edge, tick or "0"))
        path = os.path.join(folder, f"{name}-{key}.svg")
        mark = ('<path d="M3.5 7.2l2.4 2.4 4.6-5" fill="none" '
                f'stroke="{tick}" stroke-width="2" stroke-linecap="square"/>'
                if tick else "")
        with open(path, "w", encoding="utf-8") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" width="14" '
                    'height="14" viewBox="0 0 14 14"><rect x=".5" y=".5" '
                    f'width="13" height="13" fill="{fill}" stroke="{edge}"/>'
                    f'{mark}</svg>')
        out[name] = path.replace("\\", "/")
    # a radio: round, a 1 px ring in the field border (it stays visible
    # in Dark), the dot drawn when chosen
    for name, fill, edge, dot in (
            ("radio_on", k["text_bg"], k["text_fg"], k["accent"]),
            ("radio_off", k["text_bg"], k["field_border"], None),
            ("radio_on_off", k["btn_bg"], k["border"], k["disabled_fg"])):
        key = "-".join(c.lstrip("#") for c in (fill, edge, dot or "0"))
        path = os.path.join(folder, f"{name}-{key}.svg")
        mark = (f'<circle cx="7" cy="7" r="3.5" fill="{dot}"/>'
                if dot else "")
        with open(path, "w", encoding="utf-8") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" width="14" '
                    'height="14" viewBox="0 0 14 14"><circle cx="7" cy="7" '
                    f'r="6.2" fill="{fill}" stroke="{edge}" '
                    f'stroke-width="1.2"/>{mark}</svg>')
        out[name] = path.replace("\\", "/")
    return out



def classic_shell_qss(k, assets=None):
    """The Classic look over the shell's object names (CONTRACT.md)."""
    m, a = CLASSIC_QT, assets or {}
    ty = m["type"]
    font = ("font-family:'Segoe UI Variable Text','Segoe UI',"
            "'Noto Sans','DejaVu Sans',sans-serif;")
    return f"""
    QWidget {{ {font} font-size:{ty['body'][0]}px; }}
    QMainWindow#mw, QWidget#central, QWidget#body {{
        background:{k['window_bg']}; }}
    /* Tk's panel: the shown tab's colour, inside a 1 px border */
    QWidget#main {{ background:{k['panel_bg']}; border:1px solid
        {k['border']}; }}
    QStackedWidget#views, QStackedWidget#views > QWidget,
    QFrame#pageHead {{ background:{k['panel_bg']}; border:0; }}
    QLabel#pageIcon {{ max-width:0; max-height:0; margin:0; padding:0; }}
    QToolTip {{ background:{k['tooltip_bg']}; color:{k['tooltip_fg']};
        border:1px solid {k['border']}; border-radius:0; padding:4px 6px; }}

    /* header: the navy band, white wordmark, quiet tagline */
    QFrame#header, QFrame#headerStrip {{ background:{k['header_bg']};
        border:0; }}
    QFrame#header QLabel {{ background:transparent; color:#c9d2e3; }}
    QFrame#header QLabel#headerTitle {{ color:{m['header_fg']};
        font-size:{ty['wordmark'][0]}px; font-weight:700; }}
    QLabel#headerSubtitle {{ font-size:{ty['tagline'][0]}px; }}
    QLabel#keyHint {{ color:#c9d2e3; border:1px solid {k['hdr_edge']};
        border-radius:0; }}
    QFrame#header QPushButton, QFrame#header QToolButton {{
        background:{k['hdr_btn']}; color:#ffffff;
        border:1px solid {k['hdr_edge']}; border-radius:0; }}
    QFrame#header QPushButton:hover, QFrame#header QToolButton:hover {{
        background:{k['hdr_hover']}; }}
    QFrame#header QToolButton#segment:checked,
    QFrame#header QPushButton:checked {{ background:{k['hdr_sel_bg']};
        color:{k['hdr_sel_fg'] or k['header_bg']}; border-color:{k['hdr_sel_bg']};
        font-weight:400; }}
    QFrame#header QToolButton#segment:checked {{
        {'border-bottom:2px solid #ffffff;' if k['hdr_sel_fg'] else ''} }}
    QFrame#header QLineEdit {{ background:{k['text_bg']};
        color:{k['text_fg']}; border:1px solid {k['hdr_edge']}; }}

    /* the Messages chevron sat 4 px under the text: lifted onto its middle */
    QToolButton#statusButton::menu-indicator {{ subcontrol-origin:padding;
        subcontrol-position:right center; right:6px; top:1px; }}
    QFrame#statusBar QToolButton#statusButton {{ padding-right:20px; }}      /* the chevron's own room: with no count it lay on the last "s" */

    /* the state line: Tk's own colours per mode */
    QFrame#stateLine {{ background:{k['mode_quiet_bg']}; border:0;
        border-radius:0; }}
    QFrame#stateLine[mode="offline"] {{ background:{k['warn_bg']}; }}
    QFrame#stateLine[mode="live"] {{ background:{k['mode_active_bg']}; }}
    QFrame#stateLine[mode="demo"] {{ background:{k['warn_fg'] if k['dark'] else k['warn_bg']}; }}
    QFrame#stateLine[mode="demo"] QLabel {{ color:{'#1b1b1b' if k['dark'] else k['warn_fg']}; }}
    QFrame#stateLine QPushButton#stateButton {{ background:transparent; border:0;
        text-decoration:underline; padding:0 6px; color:{k['mode_quiet_fg']}; }}
    QFrame#stateLine[mode="demo"] QPushButton#stateButton {{
        color:{'#1b1b1b' if k['dark'] else k['warn_fg']}; }}
    QFrame#stateLine[mode="offline"] QPushButton#stateButton {{ color:{k['warn_fg']}; }}
    QFrame#stateLine QLabel {{ background:transparent;
        color:{k['mode_quiet_fg']}; }}
    QFrame#stateLine[mode="offline"] QLabel {{ color:{k['warn_fg']}; }}
    QFrame#stateLine[mode="live"] QLabel {{ color:{k['mode_active_fg']}; }}
    QLabel#stateLead {{ font-weight:700; }}

    /* controls: square, flat, 1 px field border; state = colour step */
    QPushButton, QToolButton {{ background:{k['btn_bg']};
        color:{k['text_fg']}; border:1px solid {k['field_border']};
        border-radius:0; padding:4px 12px; min-height:18px; }}
    QPushButton:hover, QToolButton:hover {{ background:{k['btn_hover']}; }}
    QPushButton:pressed, QToolButton:pressed {{
        background:{k['btn_pressed']}; }}
    QPushButton:checked, QToolButton:checked {{ background:{k['tab_bg']};
        color:{k['text_fg']}; border-color:{k['field_border']}; }}
    QPushButton:disabled, QToolButton:disabled {{
        color:{k['disabled_fg']}; background:{k['btn_bg']};
        border:1px solid {k['border']}; }}
    /* a field's own icon (search) is not a button to draw */
    QLineEdit QToolButton, QLineEdit QToolButton:hover,
    QFrame#header QLineEdit QToolButton,
    QFrame#header QLineEdit QToolButton:hover {{ background:transparent;
        border:0; padding:0; min-height:0; }}
    /* buttons: the focus ring (FocusOverlay, keyboard only) shows focus;
       the border stays as it is, so the focus a view gets when it opens
       never makes a button look selected */
    QPushButton:focus, QToolButton:focus {{
        border-color:{k['field_border']}; }}
    QPushButton:focus, QToolButton:focus, QLineEdit:focus,
    QComboBox:focus, QCheckBox:focus {{ border-width:1px; }}
    QPushButton#primary {{ background:{k['primary']}; color:#ffffff;
        border:1px solid {k['primary']}; font-size:{ty['primary'][0]}px;
        font-weight:700; padding:5px 16px; }}
    QPushButton#primary:hover {{ background:{k['primary_hover']}; }}
    QPushButton#primary:pressed {{ background:{k['primary_pressed']}; }}
    QPushButton#primary:focus {{ border:1px solid {k['primary']}; }}
    QPushButton#primary:disabled {{ background:{k['btn_bg']};
        color:{k['disabled_fg']}; border:1px solid {k['border']};
        font-size:{ty['body'][0]}px; font-weight:400; }}
    QLineEdit, QComboBox {{ background:{k['text_bg']};
        color:{k['text_fg']}; border:1px solid {k['field_border']};
        border-radius:0; padding:3px 6px; min-height:20px; }}
    QLineEdit, QPlainTextEdit {{ placeholder-text-color:{k['placeholder_fg']}; }}
    QComboBox::drop-down {{ border:0; border-left:1px solid
        {k['field_border']}; width:20px; background:{k['btn_bg']}; }}
    QComboBox::down-arrow {{ image:url({a.get('chevron', '')});
        width:10px; height:6px; }}
    QComboBox::down-arrow:disabled {{ image:url({a.get('chevron_off', '')}); }}
    QComboBox QAbstractItemView {{ background:{k['text_bg']};
        border:1px solid {k['field_border']}; }}
    QCheckBox::indicator {{ width:14px; height:14px; border:0;
        image:url({a.get('check_off', '')}); }}
    QCheckBox::indicator:checked {{ image:url({a.get('check_on', '')}); }}
    QCheckBox::indicator:checked:disabled {{
        image:url({a.get('check_on_off', '')}); }}
    QRadioButton {{ spacing:6px; padding-right:12px; }}
    QRadioButton::indicator {{ width:14px; height:14px; border:0;
        image:url({a.get('radio_off', '')}); }}
    QRadioButton::indicator:checked {{ image:url({a.get('radio_on', '')}); }}
    QRadioButton::indicator:checked:disabled {{
        image:url({a.get('radio_on_off', '')}); }}
    QSpinBox, QDoubleSpinBox {{ background:{k['text_bg']};
        color:{k['text_fg']}; border:1px solid {k['field_border']};
        border-radius:0; padding:3px 6px; min-height:20px; }}
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button,
    QDoubleSpinBox::down-button {{ width:16px; background:{k['btn_bg']};
        border-left:1px solid {k['field_border']}; }}
    QGroupBox {{ border:1px solid {k['border']}; border-radius:0;
        margin-top:10px; padding:8px 6px 4px 6px; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:8px; padding:0 4px; }}
    QMenu {{ background:{k['text_bg']}; border:1px solid
        {k['field_border']}; border-radius:0; }}
    QFrame#captureBar {{ background:{k['window_bg']}; }}

    /* the view names: Classic tabs (square, 2 px accent top rule) */
    QFrame#nav {{ background:{k['window_bg']}; border:0; }}
    QFrame#nav QLabel#navCaption {{ color:{k['caption_fg']};
        background:transparent; font-size:{ty['caption'][0]}px;
        font-weight:700; padding:0 6px; }}
    QFrame#nav QPushButton#navItem {{ background:{k['tab_off_bg']};
        color:{k['text_fg']}; border:1px solid {k['border']};
        border-top:3px solid {k['tab_off_bg']}; border-radius:0;
        padding:2px 8px 3px 8px; font-weight:700; }}
    QFrame#nav QPushButton#navItem:hover {{ background:{k['btn_hover']};
        border-top-color:{k['btn_hover']}; }}
    QFrame#nav QPushButton#navItem:checked {{ background:{k['panel_bg']};
        color:{k['text_fg']}; border:1px solid {k['border']};
        border-top:3px solid {k['accent']}; }}
    QFrame#nav QWidget#navGroupBox {{ background:transparent;
        border:0; border-right:1px solid {k['border']}; }}
    QFrame#nav QWidget#navGroupBox[lastGroup="true"] {{ border-right:0; }}
    QFrame#nav[navKind="wrap"] QLabel#navCaption {{ font-size:11px;
        font-weight:400; }}
    QFrame#nav[navKind="side"] {{ border:0; border-right:1px solid {k['field_border']}; }}
    QFrame#nav[navKind="side"] QLabel#navCaption {{
        padding:10px 6px 2px 6px; }}
    QFrame#nav[navKind="side"] QPushButton#navItem {{ text-align:left;
        border:0; border-left:3px solid transparent;
        background:transparent; font-weight:400; }}
    QFrame#nav[navKind="side"] QPushButton#navItem:checked {{
        background:{k['tab_bg']}; border-left:3px solid {k['accent']};
        border-top:0; }}
    QToolButton#navGroup {{ background:transparent; border:0;
        color:{k['caption_fg']}; font-weight:600; }}
    QToolButton#navGroup:checked {{ color:{k['text_fg']};
        border-bottom:2px solid {k['accent']}; background:transparent; }}

    /* the page: Tk's heading colour, quiet intro, links that read */
    QLabel#pageTitle, QLabel#pageName, QLabel#inspectorTitle {{
        color:{k['heading_fg']}; font-weight:700; }}
    QLabel#pageTitle {{ font-size:{ty['page_title'][0]}px; }}
    QLabel#pageFolio {{ color:{k['caption_fg']}; }}
    QLabel#muted, QLabel#intro, QLabel#statusFooter, QLabel#statusJob,
    QLabel#folio, QLabel#levelChip {{ color:{k['muted_fg']}; }}
    QLabel#levelChip, QLabel#keyHint {{ border-radius:0; }}
    /* the empty state: a title one step up, its sentence quiet (not two equal lines) */
    QWidget#emptyState QLabel#emptyTitle {{ color:{k['heading_fg']}; font-size:{ty['body'][0] + 2}px; font-weight:700; }}
    QWidget#emptyState QLabel#emptyBody {{ color:{k['muted_fg']}; }}
    QFrame#inspector {{ background:{k['card_bg']}; border:1px solid
        {k['border']}; border-radius:0; }}
    QTextBrowser#inspectorText {{ background:{k['card_bg']}; }}

    /* tables: flat, 24 px rows, header in the button grey */
    QTableView, QTreeView, QListView, QTextBrowser {{
        background:{k['text_bg']}; color:{k['text_fg']};
        alternate-background-color:{k['card_bg']};
        border:1px solid {k['border']}; border-radius:0;
        gridline-color:{k['border']};
        selection-background-color:{k['accent']};
        selection-color:#ffffff; }}
    QTreeView::item, QListView::item {{ min-height:{m['h_row']}px; }}
    QTreeView::item:selected, QListView::item:selected,
    QTableView::item:selected {{ background:{k['accent']};
        color:#ffffff; }}
    QHeaderView::section {{ background:{k['btn_bg']}; color:{k['text_fg']};
        border:0; border-right:1px solid {k['border']};
        border-bottom:1px solid {k['border']}; padding:4px 6px;
        font-weight:600; }}

    /* status line: Tk's grey band, messages and coverage as links */
    QFrame#statusBar {{ background:{k['status_bg']}; border-top:1px solid
        {k['border']}; }}
    QFrame#statusBar QLabel {{ background:transparent; }}
    QLabel#statusText {{ color:{k['value_fg']};
        font-size:{ty['status'][0]}px; }}
    QFrame#statusBar QPushButton, QFrame#statusBar QToolButton {{
        background:transparent; border:0; color:{k['status_link']};
        min-height:{m['hit_min'] - 6}px; padding:2px 8px; }}
    QFrame#statusBar QPushButton:hover, QFrame#statusBar QToolButton:hover {{
        background:{k['btn_hover']}; }}

    QScrollBar:vertical {{ background:{k['window_bg']};
        width:{m['scrollbar']}px; margin:0; }}
    QScrollBar:horizontal {{ background:{k['window_bg']};
        height:{m['scrollbar']}px; margin:0; }}
    QScrollBar::handle, QScrollBar::handle:vertical,
    QScrollBar::handle:horizontal {{ background:{_mix(k['window_bg'],
        k['text_fg'], .3)}; border-radius:0; min-height:24px;
        min-width:24px; margin:0 3px; }}
    QScrollBar::handle:horizontal {{ margin:3px 0; }}
    QScrollBar::handle:hover {{ background:{_mix(k['window_bg'],
        k['text_fg'], .5)}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background:none; }}
    QSplitter::handle {{ background:{k['window_bg']}; }}
    /* one height in the header, one for Start and Stop, and no target under 24 px */
    QFrame#header QPushButton#headerButton, QFrame#header QToolButton {{
        min-height:28px; max-height:28px; padding-top:0; padding-bottom:0; }}
    QPushButton#primary, QPushButton#stop {{ min-height:30px; max-height:30px;
        padding-top:0; padding-bottom:0; }}
    QFrame#nav QPushButton#navItem {{ min-height:22px; }}
    QFrame#statusBar QPushButton#stateButton, QFrame#stateLine QPushButton#stateButton {{
        min-height:24px; max-height:24px; padding-top:0; padding-bottom:0; }}
    QFrame#captureBar QToolButton {{ min-height:22px; }}
    QCheckBox {{ min-height:24px; }}
    """


def bind(app_module, core):
    """The style-engine hook's signature, for a shell that loads this
    file like mw_qt_style.py."""
    global mw
    mw = core


class _Captions(QtCore.QObject):
    """What QSS cannot say about Tk's tab strip, kept on every rebuild and
    view change of the nav: no icons on the tabs (Tk's have none) and a 1 px
    divider after every group but the last."""

    def __init__(self, nav):
        super().__init__(nav)
        self.nav = nav
        nav.installEventFilter(self)
        self.sync()

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.LayoutRequest,
                         QtCore.QEvent.ChildAdded):
            QtCore.QTimer.singleShot(0, self.sync)
        return False

    def view_changed(self, *_a):
        self.sync()

    def sync(self):
        if not ON[0]:
            return
        try:
            boxes = self.nav.findChildren(QtWidgets.QWidget, "navGroupBox")
        except RuntimeError:            # the nav is gone
            return
        for i, box in enumerate(boxes):
            box.setAttribute(Qt.WA_StyledBackground, True)
            last = i == len(boxes) - 1
            if box.property("lastGroup") != last:
                box.setProperty("lastGroup", last)
                box.style().unpolish(box)
                box.style().polish(box)
        for b in self.nav.findChildren(QtWidgets.QPushButton, "navItem"):
            if not b.icon().isNull():
                b.setIcon(QtGui.QIcon())


ON = [False]
_STATE = {}


def apply(win, palette_name, core=None):
    """Add the Classic look to the window the shell has just drawn
    plainly. Safe to call on every look change."""
    global mw
    mw = core or mw or __import__("sys").modules.get("miniwireshark")
    t = mw.THEMES[palette_name]
    k = classic_qt_tokens(t, mw.PALETTES.get(palette_name), palette_name)
    folder = os.path.join(mw.PATHS.cache, "qt-classic")
    assets = classic_qt_assets(k, folder)
    win.setStyleSheet(win.styleSheet() + classic_shell_qss(k, assets))
    win.classic_k = k
    _STATE["k"] = k
    mark = getattr(win, "mark", None)
    if mark is not None:            # Tk Classic has the wordmark only
        mark.setVisible(False)
    _seat_state_band(win, True)
    ON[0] = True
    app = QtWidgets.QApplication.instance()
    for eff in (Qt.UI_AnimateMenu, Qt.UI_AnimateCombo, Qt.UI_AnimateTooltip,
                Qt.UI_FadeMenu, Qt.UI_FadeTooltip, Qt.UI_AnimateToolBox):
        app.setEffectEnabled(eff, False)       # Classic has no motion
    ring = _STATE.get("focus")
    if ring is None:
        ring = _STATE["focus"] = FocusOverlay(app, k)
    ring.k = k
    ring.enabled = True
    nav = getattr(win, "nav", None)
    if nav is not None and _STATE.get("nav") is not nav:
        _STATE["nav"] = nav
        _STATE["captions"] = _Captions(nav)
    elif nav is not None:
        _STATE["captions"].sync()
    pal = app.palette()
    pal.setColor(QtGui.QPalette.Link, QtGui.QColor(k["link_fg"]))
    pal.setColor(QtGui.QPalette.PlaceholderText,
                 QtGui.QColor(k["placeholder_fg"]))
    app.setPalette(pal)
    _seat_panel(win, True)
    QtCore.QTimer.singleShot(0, lambda: _reseat_field_icons(win))
    return k


def _seat_panel(win, on):
    """Tk's tabs stand on the panel: no gap between the tab strip and the
    bordered view (the shell's body has a 6 px top margin for the
    Modern looks; it comes back on remove)."""
    lay = getattr(win, "body_layout", None)
    if lay is None:
        return
    m = lay.contentsMargins()
    if on and "body_margins" not in _STATE:
        _STATE["body_margins"] = (m.left(), m.top(), m.right(), m.bottom())
    if on:
        cfg = getattr(win, "config", None)
        side = cfg is not None and cfg.get("appearance.ux", "Old") != "Old"
        top = _STATE["body_margins"][1] if side else 0
        lay.setContentsMargins(m.left(), top, m.right(), m.bottom())
    elif "body_margins" in _STATE:
        lay.setContentsMargins(*_STATE.pop("body_margins"))


def _reseat_field_icons(win):
    """Qt places a field's icon (the search glass) only when the field is
    resized, so after a restyle it keeps the size the previous sheet gave
    it and sits low. A same-size resize event places it again."""
    try:
        fields = win.findChildren(QtWidgets.QLineEdit)
    except RuntimeError:            # the window is gone
        return
    for f in fields:
        if f.actions():
            QtWidgets.QApplication.sendEvent(
                f, QtGui.QResizeEvent(f.size(), f.size()))


def _seat_state_band(win, on):
    """The state line's coloured band (Demo / Not live) fills the status bar from its left edge to its top rule, with the same
    air each side of its words (Tk's band is flush); the shell's own margins come back when Classic is left."""
    sb, sl = getattr(win, "status", None), getattr(win, "state_line", None)
    if sb is not None and sb.layout() is not None:
        sb.layout().setContentsMargins(0 if on else 10, 0, 10, 0)
    if sl is not None and sl.layout() is not None:
        sl.layout().setContentsMargins(12 if on else 8, 0, 8 if on else 2, 0)


def remove(win=None):
    """Leaving Legacy: the focus ring and caption case step aside (the
    shell redraws its own look)."""
    ON[0] = False
    if win is not None:
        _seat_panel(win, False)
        _seat_state_band(win, False)
    ring = _STATE.get("focus")
    if ring is not None:
        ring.enabled = False
        ring.hide()



class FocusOverlay(QtWidgets.QWidget):
    """Keyboard focus ring: one transparent overlay per window (it never
    takes clicks) that draws a 2 px `focus` ring with a 2 px window_bg gap
    around the focused control, clipped to the part of it that is visible
    (so it never floats over the header when a page scrolls). Shown only
    when the last input was the keyboard (like a browser's :focus-visible):
    not for the focus a window gets when it opens, nor after a click;
    follows moves, resizes and scrolling by re-checking the rectangle while
    it is shown."""

    def __init__(self, app, k, scale=1.0):
        super().__init__(None)
        self.k, self.s = k, scale
        self.target = None
        self.hide()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.timer = QtCore.QTimer(self, interval=60, timeout=self._track)
        self.last = QtCore.QRect()
        self.enabled = True
        self.keyboard = False           # last input: a key (True) or mouse
        app.focusChanged.connect(self._moved)
        app.installEventFilter(self)

    def eventFilter(self, _obj, ev):
        t = ev.type()
        if t == QtCore.QEvent.KeyPress:
            self.keyboard = True
        elif t == QtCore.QEvent.MouseButtonPress and self.keyboard:
            self.keyboard = False
            if self.target is not None:
                self._moved(None, None)
        return False

    def _moved(self, _old, new):
        mouse = QtGui.QGuiApplication.mouseButtons() != Qt.NoButton
        if not self.enabled or new is None or mouse or not self.keyboard \
                or new.window() is None or \
                new.window() is new:
            self.target = None
            self.timer.stop()
            self.hide()
            return
        win = new.window()
        if self.parent() is not win:
            self.setParent(win)
        self.target = new
        self.setGeometry(win.rect())
        self.raise_()
        self.show()
        self.timer.start()
        self._track(force=True)

    def _ring_rect(self):
        t = self.target
        if t is None or not t.isVisible():
            return QtCore.QRect()
        vis = t.visibleRegion().boundingRect()
        if vis.isEmpty():
            return QtCore.QRect()
        return QtCore.QRect(t.mapTo(self.parent(), vis.topLeft()), vis.size())

    def _track(self, force=False):
        r = self._ring_rect()
        if force or r != self.last:
            self.last = r
            if self.parent() is not None:
                self.setGeometry(self.parent().rect())
                self.raise_()
            self.update()

    def paintEvent(self, _e):
        r = self.last
        if r.isEmpty():
            return
        w = max(1, round(CLASSIC_QT["focus_width"] * self.s))
        g = max(1, round(CLASSIC_QT["focus_gap"] * self.s))
        p = QtGui.QPainter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.NoBrush)
        outer = r.adjusted(-(w + g), -(w + g), w + g, w + g)
        gap = r.adjusted(-g, -g, g, g)
        path = QtGui.QPainterPath()
        path.addRect(QtCore.QRectF(gap))
        ring = QtGui.QPainterPath()
        ring.addRect(QtCore.QRectF(outer))
        p.fillPath(ring.subtracted(path), _hex(self.k["focus"]))
        gp = QtGui.QPainterPath()
        gp.addRect(QtCore.QRectF(gap))
        inner = QtGui.QPainterPath()
        inner.addRect(QtCore.QRectF(r))
        p.fillPath(gp.subtracted(inner), _hex(self.k["window_bg"]))
        p.end()


class ElidedLabel(QtWidgets.QLabel):
    """One line that ends in "…" when it doesn't fit; the full text stays
    the label's text (screen readers) and its tooltip."""

    def __init__(self, text="", name=None, parent=None):
        super().__init__(text, parent)
        if name:
            self.setObjectName(name)
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                           QtWidgets.QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def setText(self, text):
        super().setText(text)
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.updateGeometry()

    def full_width(self):
        return self.fontMetrics().horizontalAdvance(self.text()) + 2

    def sizeHint(self):
        return QtCore.QSize(self.full_width(), super().sizeHint().height())

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setPen(self.palette().color(QtGui.QPalette.WindowText))
        p.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter,
                   self.fontMetrics().elidedText(self.text(), Qt.ElideRight,
                                                 self.width()))


class ItemsLabel(QtWidgets.QLabel):
    """Items joined with " · " on as few lines as fit; lines break only
    between items, and a line never starts or ends with the dot
    ("Danger 0 · Warning 0" / "Info 61")."""

    def __init__(self, items, name=None, parent=None):
        super().__init__(parent)
        self.items = [s.replace(" ", "\u00a0") for s in items]
        if name:
            self.setObjectName(name)
        self.setAccessibleName(" · ".join(items))
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored,
                           QtWidgets.QSizePolicy.Preferred)
        self._lay(10 ** 6)

    def _lay(self, width):
        fm, lines, cur = self.fontMetrics(), [], ""
        for it in self.items:
            nxt = f"{cur} · {it}" if cur else it
            if cur and fm.horizontalAdvance(nxt) > width:
                lines.append(cur)
                cur = it
            else:
                cur = nxt
        lines.append(cur)
        text = "\n".join(lines)
        if text != super().text():
            super().setText(text)

    def resizeEvent(self, e):
        self._lay(max(1, self.contentsRect().width()))
        super().resizeEvent(e)

    def minimumSizeHint(self):
        return QtCore.QSize(10, super().minimumSizeHint().height())


def nice_max(v, floor, integer=False):
    """(max, intervals): the smallest max >= 1.05 x the peak whose step is
    1, 2, 2.5 or 5 x 10^n, with 3 to 5 intervals: 55 -> 60 (3 x 20),
    125 -> 150 (3 x 50). integer (counts): whole steps only, no 2.5 (a
    peak of 9 gives 0 / 4 / 8 / 12, never 7.5 packets)."""
    v = max(v * 1.05, floor)
    best = None
    for n in (3, 4, 5):
        raw = v / n
        e = 10 ** math.floor(math.log10(raw))
        for s in ((1, 2, 5, 10) if integer else (1, 2, 2.5, 5, 10)):
            if integer and s * e < 1:
                continue
            if s * e >= raw - 1e-9:
                cand = (s * e * n, n)
                if best is None or cand[0] < best[0] - 1e-9:
                    best = cand
                break
    return best


def time_ticks(span):
    """Elapsed-time ticks for a span in seconds: (seconds, label) at a
    round step (5 s … 1 day, so a day-long capture still has at most 5
    or 6 labels), ending with the span itself when it sits at least 0.6 of
    a step past the last tick (the chart drops it if it has no room)."""
    for step in (5, 10, 15, 20, 30, 60, 120, 300, 600, 900, 1800, 3600,
                 7200, 10800, 21600, 43200, 86400):
        if span / step <= 5:
            break

    def lab(t):
        t = int(round(t))
        return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" \
            if span >= 3600 else f"{t // 60}:{t % 60:02d}"
    out = [(t, lab(t)) for t in range(0, int(span) + 1, step)]
    if span - out[-1][0] >= 0.6 * step:
        out.append((span, lab(span)))
    return out, lab


def rel_ticks(span, tr):
    """The same ticks read back from the right edge: "-30 s", "-15 s", "now" (nothing else says the right edge is now).
    One unit along the axis: seconds while the step is under a minute, then minutes (dvz-C-R6-03: "-2 min, -1:30, -1 min")."""
    step = next((s_ for s_ in (5, 10, 15, 20, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400)
                 if span / s_ <= 5), 86400)

    def lab(a):
        a = int(round(a))
        if a <= 0:
            return tr("now")
        if step < 60:
            return f"-{a} s"
        if step < 3600:      # (the hover's readout stands anywhere: its odd seconds are said)
            return f"-{a // 60} min" + (f" {a % 60} s" if a % 60 else "")
        return f"-{a // 3600} h" + (f" {a % 3600 // 60} min" if a % 3600 >= 60 else "")
    return [(span - a, lab(a)) for a in range(int(span) // step * step, -1, -step)], lab


class ClassicLineChart(QtWidgets.QWidget):
    """Anti-aliased line chart for Classic.

    Straight segments, no smoothing, no fill. Per pixel column only the
    min and max survive, in time order, so spikes stay; a None (no data)
    anywhere in a column breaks the line there. Upload is dashed with one
    path per unbroken run, so the dash never restarts. Aliased hairline
    grid on 1-2-5 steps; elapsed-time x axis at true positions; legend on
    the title row; the hover/keyboard readout is painted inside the plot
    (instant, square, no shadow) with a pen sample per series.

    series: [(label, values, colour, dashed)], one value per sample over
    `span` seconds. fmt(v, unit) formats a value; clock(i) -> wall-clock
    text of sample i (shown after the elapsed time); tr translates."""

    def __init__(self, k, title, series, fmt, floor=1.0, scale=1.0,
                 span=None, clock=None, tr=None, parent=None,
                 integer=False):
        super().__init__(parent)
        self.k, self.title, self.series = k, title, series
        self.fmt, self.floor, self.s = fmt, floor, scale
        self.integer = integer          # counts: whole axis steps
        self.span = span
        self.clock = clock or (lambda i: "")
        self.tr = tr or (lambda s: s)
        self.hover = None
        self.plot = QtCore.QRect()
        self._cache = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(title)
        self.setMinimumHeight(round(170 * scale))

    def set_series(self, series, span=None):
        self.series, self.span, self._cache = series, span, None
        self.update()

    # ---- helpers -----------------------------------------------------
    def _n(self):
        return max((len(vs) for _l, vs, _c, _d in self.series), default=0)

    def _font(self, key):
        px, wt = CLASSIC_QT["type"][key]
        f = QtGui.QFont(self.font())
        f.setPixelSize(round(px * self.s))
        f.setWeight(QtGui.QFont.Weight(wt))
        if hasattr(QtGui.QFont, "Tag"):      # tabular figures (Qt 6.7+)
            f.setFeature(QtGui.QFont.Tag("tnum"), 1)
        return f

    def _pen(self, color, dashed):
        c = CLASSIC_QT["chart"]
        w = (c["line_hc"] if self.k.get("hc") else c["line"]) * self.s
        pen = QtGui.QPen(_hex(color), w)
        pen.setJoinStyle(Qt.RoundJoin)
        if dashed:
            pen.setCapStyle(Qt.FlatCap)
            pen.setDashPattern(list(c["dash_hc"] if self.k.get("hc")
                                    else c["dash"]))
        else:
            pen.setCapStyle(Qt.RoundCap)
        return pen

    def _x(self, i, n):
        return self.plot.left() + self.plot.width() * i / max(1, n - 1)

    def _span(self):
        return self.span if self.span else max(1, self._n() - 1)

    def _runs(self, vs, ymax):
        """Unbroken runs of screen points (min/max per pixel column, in
        time order); lone points are runs of one."""
        n, plot = len(vs), self.plot
        runs, cur, col, bucket = [], [], None, []

        def flush():
            nonlocal cur
            if not bucket:
                return
            if any(v is None for _i, v in bucket):
                got = [(i, v) for i, v in bucket if v is not None]
                if cur:
                    runs.append(cur)
                cur = []
                if got:      # values after the gap start the next run
                    cur = [QtCore.QPointF(col, plot.bottom() -
                                          plot.height() * got[-1][1] / ymax)]
                return
            lo = min(bucket, key=lambda iv: iv[1])
            hi = max(bucket, key=lambda iv: iv[1])
            for _i, v in sorted({lo, hi}):
                cur.append(QtCore.QPointF(
                    col, plot.bottom() - plot.height() * v / ymax))
        for i, v in enumerate(vs):
            c = int(self._x(i, n))
            if c != col:
                flush()
                col, bucket = c, []
            bucket.append((i, v))
        flush()
        if cur:
            runs.append(cur)
        return runs

    def _geometry(self):
        """Plot rect, y max and the series runs, cached until resize or
        new data (hover only repaints the readout)."""
        key = (self.size().width(), self.size().height(), self._n())
        if self._cache and self._cache[0] == key:
            return self._cache[1:]
        fm = QtGui.QFontMetrics(self._font("chart_title"))
        afm = QtGui.QFontMetrics(self._font("axis"))
        s = self.s
        top = round(4 * s)
        gut = round(CLASSIC_QT["chart"]["gutter"] * s)
        self.plot = QtCore.QRect(
            gut, top + fm.height() + afm.height() + round(10 * s),
            self.width() - gut - round(8 * s),
            self.height() - top - fm.height() - round(10 * s) -
            2 * afm.height() - round(6 * s))
        vals = [v for _l, vs, _c, _d in self.series for v in vs
                if v is not None]
        ymax, nint = nice_max(max(vals), self.floor, self.integer) if vals else (0, 0)
        runs = [self._runs(vs, ymax) for _l, vs, _c, _d in self.series] \
            if vals else []
        self._cache = (key, ymax, nint, runs)
        return ymax, nint, runs

    # ---- painting ----------------------------------------------------
    def paintEvent(self, _e):
        k, s = self.k, self.s
        ymax, nint, runs = self._geometry()
        plot = self.plot
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), _hex(k["tab_bg"]))
        p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
        p.setFont(self._font("chart_title"))
        p.setPen(_hex(k["heading_fg"]))
        fm = p.fontMetrics()
        top = round(4 * s)
        p.drawText(0, top + fm.ascent(), self.title)
        p.setFont(self._font("legend"))
        lfm = p.fontMetrics()
        x = self.width()
        sw = round(CLASSIC_QT["chart"]["swatch"] * s)
        for label, _v, color, dashed in reversed(self.series):
            x -= lfm.horizontalAdvance(label)
            p.setPen(_hex(k["text_fg"]))
            p.drawText(x, top + fm.ascent(), label)
            x -= round(6 * s) + sw
            self._swatch(p, x, top + fm.ascent() - lfm.ascent() // 2 + 1,
                         sw, color, dashed)
            x -= round(12 * s)
        gut = plot.left()
        p.setFont(self._font("axis"))
        afm = p.fontMetrics()
        if not runs:
            p.setPen(QtGui.QPen(_hex(k["axis"]), 1))
            p.drawLine(QtCore.QPointF(plot.left(), plot.bottom() + 0.5),
                       QtCore.QPointF(plot.right(), plot.bottom() + 0.5))
            p.setPen(_hex(k["muted_fg"]))
            p.drawText(plot, Qt.AlignCenter | Qt.TextWordWrap, self.tr(
                "No traffic recorded yet — start watching to see the "
                "chart."))
            p.end()
            return
        marks = range(nint + 1)
        if plot.height() < 120 and nint > 2:      # a low plot keeps three ticks (two when the steps do not halve), never six on top of each other
            marks = (0, nint // 2, nint) if nint % 2 == 0 else (0, nint)
        for i in marks:
            y = plot.bottom() - round(plot.height() * i / nint)
            p.setPen(QtGui.QPen(_hex(k["axis"] if i == 0 else k["grid"]), 1))
            p.drawLine(QtCore.QPointF(plot.left(), y + 0.5),
                       QtCore.QPointF(plot.right(), y + 0.5))
            p.setPen(_hex(k["axis_text"]))
            p.drawText(QtCore.QRect(0, y - afm.height() // 2,
                                    gut - round(6 * s), afm.height()),
                       Qt.AlignRight | Qt.AlignVCenter,
                       axis_label(ymax * i / nint, ymax) if self.fmt is _rate_fmt
                       else self.fmt(ymax * i / nint, False))
        full = self.fmt(ymax, True)
        unit = full.split(" ", 1)[1] if " " in full else ""
        self.unit = unit         # said once, in the title
        span = self._span()
        ticks, _lab = rel_ticks(span, self.tr)
        right = -1e9
        for n_, (t, lab) in enumerate(ticks):
            x = plot.left() + plot.width() * t / span
            w = afm.horizontalAdvance(lab) + 4
            xr = x if t <= 0 else (x - w if t >= span else x - w / 2)
            if xr < right + round(8 * s):      # no room: never overlap
                continue
            right = xr + w
            p.drawText(QtCore.QRectF(xr, plot.bottom() + round(4 * s), w,
                                     afm.height()),
                       Qt.AlignHCenter, lab)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setClipRect(plot.adjusted(-3, -3, 3, 3))
        r = CLASSIC_QT["chart"]["dot"] * s / 2
        for (_label, _vs, color, dashed), sruns in zip(self.series, runs):
            path = QtGui.QPainterPath()
            lone = []
            for run in sruns:
                if len(run) == 1:
                    lone.append(run[0])
                    continue
                path.moveTo(run[0])
                for pt in run[1:]:
                    path.lineTo(pt)
            p.setPen(self._pen(color, dashed))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(_hex(color))
            for pt in lone:
                p.drawEllipse(pt, r, r)
        p.setClipping(False)
        if self.hover is not None:
            self._paint_readout(p, ymax, afm)
        p.end()

    def _swatch(self, p, x, y, w, color, dashed):
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setPen(self._pen(color, dashed))
        p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + w, y))
        p.setRenderHint(QtGui.QPainter.Antialiasing, False)

    def _paint_readout(self, p, ymax, afm):
        k, s, plot, i = self.k, self.s, self.plot, self.hover
        n = self._n()
        x = round(self._x(i, n))
        p.setRenderHint(QtGui.QPainter.Antialiasing, False)
        p.setPen(QtGui.QPen(_hex(k["axis"]), 1))
        p.drawLine(QtCore.QPointF(x + 0.5, plot.top()),
                   QtCore.QPointF(x + 0.5, plot.bottom()))
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        _t, lab = rel_ticks(self._span(), self.tr)
        when = lab(self._span() * (1 - i / max(1, n - 1)))
        if self.clock(i):
            when += f" ({self.clock(i)})"
        parts, top_y = [], plot.bottom()
        for label, vs, color, dashed in self.series:
            v = vs[i] if i < len(vs) else None
            parts.append((f"{label} " + (self.tr("No data") if v is None
                                          else self.fmt(v, True)),
                          color, dashed))
            if v is None:
                continue
            y = plot.bottom() - plot.height() * v / ymax
            top_y = min(top_y, y)
            p.setPen(QtGui.QPen(_hex(k["tab_bg"]), 2 * s))
            p.setBrush(_hex(color))
            p.drawEllipse(QtCore.QPointF(x + 0.5, y), 4 * s, 4 * s)
        pad, sw, gap = round(6 * s), round(14 * s), round(5 * s)
        w = pad * 2 + afm.horizontalAdvance(when) + sum(
            round(12 * s) + sw + gap + afm.horizontalAdvance(t)
            for t, _c, _d in parts)
        h = afm.height() + 2 * pad
        bx = x + round(10 * s)
        if bx + w > plot.right():
            bx = x - round(10 * s) - w      # flip near the right edge
        bx = max(plot.left(), bx)
        by = plot.top()
        if top_y < plot.top() + h + round(8 * s):
            by = plot.bottom() - h          # don't cover the point
        box = QtCore.QRect(bx, by, w, h)
        p.setRenderHint(QtGui.QPainter.Antialiasing, False)
        p.setPen(QtGui.QPen(_hex(k["border"]), 1))
        p.setBrush(_hex(k["tooltip_bg"]))
        p.drawRect(box.adjusted(0, 0, -1, -1))
        p.setPen(_hex(k["tooltip_fg"]))
        tx = bx + pad
        base = by + pad + afm.ascent()
        p.drawText(tx, base, when)
        tx += afm.horizontalAdvance(when)
        for t, color, dashed in parts:
            tx += round(12 * s)
            self._swatch(p, tx, by + h / 2, sw, color, dashed)
            tx += sw + gap
            p.setPen(_hex(k["tooltip_fg"]))
            p.drawText(tx, base, t)
            tx += afm.horizontalAdvance(t)

    # ---- interaction -------------------------------------------------
    def _set_hover(self, i):
        n = self._n()
        self.hover = None if n == 0 or i is None else min(n - 1, max(0, i))
        self.update()

    def mouseMoveEvent(self, e):
        n = self._n()
        if n == 0 or self.plot.width() <= 0:
            return self._set_hover(None)
        f = (e.position().x() - self.plot.left()) / self.plot.width()
        self._set_hover(round(f * (n - 1)))

    def leaveEvent(self, _e):
        if not self.hasFocus():
            self._set_hover(None)

    def resizeEvent(self, e):
        self._cache = None
        super().resizeEvent(e)

    def keyPressEvent(self, e):
        n = self._n()
        if e.key() in (Qt.Key_Left, Qt.Key_Right) and n:
            step = -1 if e.key() == Qt.Key_Left else 1
            self._set_hover((n - 1 if self.hover is None else self.hover)
                            + (0 if self.hover is None else step))
        elif e.key() == Qt.Key_Escape and self.hover is not None:
            self._set_hover(None)
        else:
            super().keyPressEvent(e)


# ---- the Classic Dashboard, painted for the style engine -------------
# The engine's paint_dashboard / page_height call these when the look is
# Legacy (style ""), instead of falling back to Sleek's rounded, shadowed,
# filled page. Same regions as Tk: status headline, speed chart (Download
# solid, Upload dashed 5/4, no fill), "Right now", "Busiest devices",
# "What's using the network". Square, flat, native font, no motion.
_DASH = {}


def classic_tokens():
    """The live Classic colours (set by apply), or None before the first
    apply (the engine then keeps its own fallback)."""
    return _STATE.get("k")


def _tr(s):
    return mw.translate_text(s) if mw is not None else s


def axis_label(v, top):
    """A tick of a rate axis, in the unit of the axis's top: 750 under "1 kB/s" is 0.75, never "750" below "1"."""
    _v, k = mw._si_scale(top, 5)
    return f"{v / 1000.0 ** k:g}".replace(".", mw._decimal_mark())


def _rate_fmt(v, full):
    """Axis labels and readouts through the core formatter (SI, locale)."""
    t = mw.format_rate(v, axis=not full)
    return t if full else t.split(" ", 1)[0]   # the unit rides the top label


def _font(px, bold=False, tnum=False, scale=1.0):
    f = QtGui.QFont(QtWidgets.QApplication.font())
    f.setPixelSize(max(10, round(px * scale)))
    f.setWeight(QtGui.QFont.Weight(700 if bold else 400))
    f.setHintingPreference(QtGui.QFont.PreferFullHinting)
    if tnum and hasattr(QtGui.QFont, "Tag"):
        f.setFeature(QtGui.QFont.Tag("tnum"), 1)
    return f


NARROW_PAIR_H = 126      # a narrow window: the three busiest devices and the protocols, side by side


def _pct(part, whole):
    """A share that is not nothing is never printed "0%"."""
    v = 100 * part / whole
    return f"{round(v)}%" if not part or v >= .5 else "<1%"


def need_dashboard(w):
    """Minimum content height at width w."""
    if w < 1000:        # one column: chart, figures, the busiest devices, protocols
        return 24 + 56 + 136 + 12 + 52 + 12 + NARROW_PAIR_H + 16
    return 24 + 76 + 190 + 12 + NARROW_PAIR_H + 16      # a low wide window: three protocol rows (WIDE_FULL_H and up: five)


WIDE_FULL_H = 24 + 76 + 250 + 12 + 200 + 24      # a wide page under this height takes the compact protocols panel


def _box(p, r, k, fill=None):
    p.setPen(QtGui.QPen(_hex(k["border"]), 1))
    p.setBrush(_hex(fill or k["panel_bg"]))
    p.drawRect(QtCore.QRectF(*r).adjusted(0.5, 0.5, -0.5, -0.5))


def _two_lines(text, fm, wide):
    """Whole words on at most two lines; only a third line's worth is elided."""
    words, out = [x for x in str(text).split(" ") if x], []      # a no-break space holds "moi ?" together
    while words and len(out) < 2:
        n = 1
        while n < len(words) and fm.horizontalAdvance(" ".join(words[:n + 1])) <= wide:
            n += 1
        out.append(" ".join(words[:n])); words = words[n:]
    if words:
        out[-1] = out[-1] + " " + " ".join(words)
    return [fm.elidedText(x, Qt.ElideRight, wide) for x in out]


def _plain_protocols(rows):
    """Beginner reads what each protocol is for (the style engine's words)."""
    eng = sys.modules.get("mw_qt_style")
    return eng.protocol_rows(rows) if eng else rows


def _more(p, k, x, y, n):
    """A list that stops short says how many it leaves out."""
    p.setFont(_font(12))
    p.setPen(_hex(k["muted_fg"]))
    p.drawText(QtCore.QPointF(x, y), _tr("%d more on the Devices page") % n)


def _bars(p, k, x, y, w, rows, gap, tint, top=None, share=False, bar=3):
    """Name left, size right, a 4 px bar under it relative to `top` (the
    largest of the whole list when the rows are one column of it)."""
    top = top or max((b for _n, b in rows), default=1) or 1
    f, fv = _font(13), _font(13, tnum=True)
    for i, (name, b) in enumerate(rows):
        yy = y + i * gap
        p.setFont(f)
        p.setPen(_hex(k["text_fg"]))
        fm = QtGui.QFontMetrics(f)
        val = mw.format_size(b) + ("   " + _pct(b, top) if share else "")
        vw = QtGui.QFontMetrics(fv).horizontalAdvance(val)
        p.drawText(QtCore.QPointF(x, yy + fm.ascent()),
                   fm.elidedText(name, Qt.ElideRight, int(w - vw - 12)))
        p.setFont(fv)
        p.setPen(_hex(k["muted_fg"]))
        p.drawText(QtCore.QPointF(x + w - vw, yy + fm.ascent()), val)
        by = yy + fm.height() + bar
        p.fillRect(QtCore.QRectF(x, by, w, 4), _hex(k["grid"]))
        p.fillRect(QtCore.QRectF(x, by, max(1.0, w * b / top), 4),
                   _hex(tint))


def _now(series):
    """The reading shown as 'now': the mean of the last three seconds, so
    one quiet second never contradicts a chart that has been busy."""
    tail = list(series)[-3:]
    return sum(tail) / len(tail) if tail else 0


def _live():
    """False after Stop: the figures are the last reading, drawn muted."""
    win = getattr(sys.modules.get("mw_qt_app"), "_WINDOW", None)
    try:
        return bool(win[0].is_live()) if win else True
    except Exception:                                # noqa: BLE001
        return True


def _busiest(p, k, x, y, w, h, devices, pitch=36, title=None):
    """The box that says who is using the network: as many whole rows as fit, and how many are left out. With a `pitch`
    under 36 (a narrow window) the left-out count stands at the caption's right, so three rows fit."""
    _box(p, (x, y, w, h), k)
    _caption(p, k, x + 16, y + 10, title or _tr("Busiest devices (download + upload)"))
    low = pitch < 36
    n = max(1, int((h - (34 if low else 40)) // pitch))
    if len(devices) > n and not low:
        n = max(1, int((h - 58) // pitch))
    busiest = sorted(devices, key=lambda x_: -(x_["up"] + x_["down"]))
    rows = [(x_["name"], x_["up"] + x_["down"]) for x_ in busiest[:n]]
    total = sum(x_["up"] + x_["down"] for x_ in devices) or 1      # one scale with the Devices page: share of the whole
    if not rows:
        _empty(p, k, x + 16, y + 34, _tr("No devices yet"))
    _bars(p, k, x + 16, y + 34, w - 32, rows, pitch, k["chart_down"], top=total, share=True, bar=1 if low else 3)
    if len(devices) > len(rows):
        if low:
            note = _tr("%d more on the Devices page") % (len(devices) - len(rows))
            _more(p, k, x + w - 16 - QtGui.QFontMetrics(_font(12)).horizontalAdvance(note), y + 24, len(devices) - len(rows))
        else:
            _more(p, k, x + 16, y + h - 10, len(devices) - len(rows))


def _empty(p, k, x, y, text):
    """An empty panel says why it is empty."""
    f = _font(13)
    p.setFont(f)
    p.setPen(_hex(k["muted_fg"]))
    p.drawText(QtCore.QPointF(x, y + QtGui.QFontMetrics(f).ascent()), text)


def paint_dashboard(p, w, h, d):
    """Draw the Classic Dashboard into w x h from the engine's data dict
    (bytes_down/up/packets per second, devices, protocols, status)."""
    k = classic_tokens()
    if k is None:
        return
    live = _live()
    p.save()
    p.fillRect(QtCore.QRectF(0, 0, w, h), _hex(k["tab_bg"]))
    p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
    m = 24
    st = d.get("status") or {}
    level = st.get("level") or "ok"
    head = st.get("headline") or _tr("Nothing urgent")
    detail = st.get("detail") or ""
    lv = str(level).lower()
    tone = k.get("good_fg", "#0b6b3a") if lv in ("ok", "info", "good") \
        else k.get("warn_fg", "#8a5a00") if lv in ("warn", "warning") \
        else k.get("danger_fg", "#b3261e")
    # status dot is paired with the words (never colour alone)
    ft = _font(19, True)
    fm = QtGui.QFontMetrics(ft)
    fb = _font(13)
    bfm = QtGui.QFontMetrics(fb)
    lines = _two_lines(detail, bfm, int(w - 2 * m - 18))      # the sentence that says what is wrong is never cut mid-word
    extra = max(0, len(lines) - 1) * bfm.lineSpacing()
    if lv in ("unknown", "idle", "none"):      # nothing is being watched: the dashed ring of every other page, never the alarm colour (uxp-C-R4-04)
        p.setBrush(Qt.NoBrush)
        p.setPen(QtGui.QPen(_hex(k["muted_fg"]), 1.5, Qt.DashLine))
        p.drawEllipse(QtCore.QRectF(m, m + fm.ascent() - 11, 11, 11))
    else:
        p.setBrush(_hex(tone))
        p.setPen(Qt.NoPen)
        p.drawRect(QtCore.QRectF(m, m + fm.ascent() - 10, 10, 10))
    p.setFont(ft)
    p.setPen(_hex(k["heading_fg"]))
    p.drawText(QtCore.QPointF(m + 18, m + fm.ascent()),
               fm.elidedText(head, Qt.ElideRight, int(w - 2 * m - 18)))
    p.setFont(fb)
    p.setPen(_hex(k["muted_fg"]))
    for i, line in enumerate(lines):
        p.drawText(QtCore.QPointF(m + 18, m + fm.height() + 4 + bfm.ascent() + i * bfm.lineSpacing()), line)
    wide = w >= 1000
    y = m + (76 if wide else 56) + extra
    low = wide and h < WIDE_FULL_H + extra      # 1366x768, 1280x800: the whole page, not a panel cut through a row
    # the chart gives up height before the page scrolls: the protocols panel keeps its rows and its bottom edge on the screen
    if low:
        ch = max(190, int(h - y - 12 - NARROW_PAIR_H - 16))
    elif wide:
        ch = max(250, min(322, int(h - y - 12 - 200 - 24)))      # (322: the device box keeps three rows under "Right now")
        need_dev = 140 + 60 + 36 * len(d.get("devices") or [])      # who is using it is not cut while the protocols have spare height (fed-C-R4-01)
        ch = max(ch, min(need_dev, int(h - y - 12 - 260 - 24)))
        if h >= 1000:      # 2560x1440: the protocols box keeps its five rows, the chart and the device list take the rest
            ch = int(min(760, h - y - 12 - 340 - 24))
    else:
        ch = max(136, min(190 - extra, int(h - y - 12 - 52 - 12 - NARROW_PAIR_H - 16)))
    cw = int((w - 2 * m - 12) * 0.64) if wide else int(w - 2 * m)      # one right edge with the boxes under it
    # ---- chart panel
    down, up = list(d["bytes_down"]), list(d["bytes_up"])
    pkts = list(d.get("packets") or [0])
    if not live:      # the last reading ends at the last second that carried anything, not in the empty seconds since Stop
        end = next((i + 1 for i in range(len(down) - 1, -1, -1) if down[i] or up[i]), len(down))
        down, up, pkts = down[:end], up[:end], pkts[:end]
    first = next((i for i, v in enumerate(down) if v or up[i]),
                 max(0, len(down) - 20))
    first = max(0, min(first, len(down) - 20))
    down, up = down[first:], up[first:]
    span = len(down)
    _box(p, (m, y, cw, ch), k)
    # nothing was ever read: no axis, no zeros under "Last reading"
    never = not live and not d.get("devices") and not any(d["bytes_down"]) and not any(d["bytes_up"])
    chart = _DASH.get("chart")
    series = [(_tr("Download") + "  " + (mw.format_rate(_now(down))
                                         if down else ""), down,
               k["chart_down"], False),
              (_tr("Upload") + "  " + (mw.format_rate(_now(up))
                                       if up else ""), up,
               k["chart_up"], True)]
    if never:
        series, span = [(label, [], colour, dashed) for label, (_old, _v, colour, dashed) in zip(
            (_tr("Download"), _tr("Upload")), series)], 20
    name = "%s · %s" % (_tr("Download"), _tr("Upload")) if never else _tr("Speed right now" if live else "Last reading")
    if chart is None:
        chart = _DASH["chart"] = ClassicLineChart(
            k, _tr("Speed right now" if live else "Last reading"), series, _rate_fmt, floor=1000.0,
            span=span, tr=_tr)
        chart.setAttribute(Qt.WA_DontShowOnScreen, True)
    chart.setMinimumHeight(0)
    chart.k = k
    chart.title = name + (f"  ({chart.unit})" if getattr(chart, "unit", "") and not never else "")
    chart.resize(cw - 14, ch - 8)
    chart.set_series(series, span)
    dpr = p.device().devicePixelRatioF() if hasattr(
        p.device(), "devicePixelRatioF") else 1.0
    pm = QtGui.QPixmap(round((cw - 14) * dpr), round((ch - 8) * dpr))
    pm.setDevicePixelRatio(dpr)
    unit_was = getattr(chart, "unit", None)
    chart.render(pm)
    if getattr(chart, "unit", None) != unit_was:      # first paint, or the scale moved to another unit: the title names it
        chart.title = name + (f"  ({chart.unit})" if chart.unit and not never else "")
        pm.fill(Qt.transparent)
        chart.render(pm)
    p.drawPixmap(QtCore.QPoint(m + 6, y + 4), pm)
    # ---- right column
    if wide:
        rx, rw = m + cw + 12, w - 2 * m - cw - 12
        _box(p, (rx, y, rw, 128), k)
        _caption(p, k, rx + 16, y + 10, _tr("Devices") if never else _tr("Right now" if live else "Last reading"))
        devices = d.get("devices") or []
        online = sum(1 for x in devices if str(x.get("state")) != "GONE"
                     and str(x.get("state")) != "OFFLINE") or len(devices)
        rows = ((_tr("Devices online" if live else "Devices seen"), str(online)),
                (_tr("Download"), mw.format_rate(_now(down))),
                (_tr("Upload"), mw.format_rate(_now(up))),
                (_tr("Packets per second"),
                 str(round(_now(pkts)))))
        if never:
            rows = tuple((lab, "—") for lab, _v in rows)
        fl, fv = _font(13), _font(16, True, True)
        for i, (lab, val) in enumerate(rows):
            yy = y + 32 + i * 23
            p.setFont(fl)
            p.setPen(_hex(k["muted_fg"]))
            p.drawText(QtCore.QPointF(rx + 16, yy + 14), lab)
            p.setFont(fv)
            p.setPen(_hex(k["value_fg"] if live else k["muted_fg"]))
            p.drawText(QtCore.QRectF(rx, yy, rw - 16, 20),
                       Qt.AlignRight | Qt.AlignVCenter, val)
        by = y + 128 + 12
        # more devices than stand beside the chart: the list runs down the right side and the protocols keep to
        # the chart's width, rather than "2 more" beside 50 px of spare rows (fed-C-R4-01)
        tall = h < 1000 and (ch - 140 - 40) // 36 < len(devices)      # (1366x768 too: two names of seven is no answer, fed-C-R6-05)
        under = max(NARROW_PAIR_H, int(h - y - ch - 12 - 16)) if low else max(200, int(h - y - ch - 12 - 24))
        dev_h = y + ch + 12 + under - by if tall else ch - 140
        _busiest(p, k, rx, by, rw, dev_h, devices, pitch=36 if dev_h >= 150 else 30)
    else:                       # narrow: the figures in a strip, then who is using the network
        y += ch + 12
        _box(p, (m, y, w - 2 * m, 52), k)
        devices = d.get("devices") or []
        rows = ((_tr("Devices online" if live else "Devices seen"), str(len(devices))),
                (_tr("Download"), mw.format_rate(_now(down))),
                (_tr("Upload"), mw.format_rate(_now(up))),
                (_tr("Packets per second"),
                 str(round(_now(pkts)))))
        if never:
            rows = tuple((lab, "—") for lab, _v in rows)
        cwid = (w - 2 * m - 32) / 4
        for i, (lab, val) in enumerate(rows):
            x0 = m + 16 + i * cwid
            p.setFont(_font(12))
            p.setPen(_hex(k["muted_fg"]))
            p.drawText(QtCore.QPointF(x0, y + 18), lab)
            p.setFont(_font(16, True, True))
            p.setPen(_hex(k["value_fg"] if live else k["muted_fg"]))
            p.drawText(QtCore.QPointF(x0, y + 40), val)
        ch = 52
    # ---- protocols
    py = y + ch + 12
    tight = low or not wide
    ph = max(NARROW_PAIR_H if tight else 200, int(h - py - (16 if tight else 24)))    # the box takes the rest of the page: no half-empty Dashboard
    bx_, bw_ = m, cw if wide and tall else w - 2 * m
    if not wide:      # who is using the network stands beside what is using it
        half = int((bw_ - 12) / 2)
        _busiest(p, k, m, py, half, ph, d.get("devices") or [], pitch=30, title=_tr("Busiest devices"))
        bx_, bw_ = m + half + 12, bw_ - half - 12
    _box(p, (bx_, py, bw_, ph), k)
    _caption(p, k, bx_ + 16, py + 10, _tr("What's using the network"))
    f12 = _font(12)
    p.setFont(f12)
    p.setPen(_hex(k["muted_fg"]))
    note = _tr("Bars are relative to the busiest.")
    if not d.get("protocols"):
        _empty(p, k, bx_ + 16, py + 36, _tr("Nothing seen yet"))
    elif wide:
        p.drawText(QtCore.QPointF(bx_ + bw_ - 16 - QtGui.QFontMetrics(f12)
                                  .horizontalAdvance(note), py + 24), note)
    cols = 2 if wide else 1
    gap_ = 30 if tight else (50 if ph >= 214 else 44)
    per = max(3, min(5, int((ph - 34 if tight else ph - 44) // gap_)))
    every = _plain_protocols(d.get("protocols") or [])
    prot = [(n_, b) for n_, b in every[:per * cols]]
    colw = (bw_ - 32 - 32 * (cols - 1)) / cols
    for c in range(cols):
        _bars(p, k, bx_ + 16 + c * (colw + 32), py + (34 if tight else 36), colw,
              prot[c * per:(c + 1) * per], gap_,
              k["accent"], top=max((b for _n, b in prot), default=1) or 1, bar=1 if tight else 3)
    if len(every) > len(prot):
        note = _tr("Other protocols: %d") % (len(every) - len(prot))
        p.setFont(f12)
        p.setPen(_hex(k["muted_fg"]))
        under = py + 36 + per * gap_ + 8
        if wide and under + 6 <= py + ph:
            p.drawText(QtCore.QPointF(m + 16, under), note)
        else:           # a low panel: the note stands after the title, never across the bottom edge
            f13 = _font(13, True)
            tx_ = bx_ + 16 + QtGui.QFontMetrics(f13).horizontalAdvance(_tr("What's using the network")) + 18
            p.drawText(QtCore.QPointF(tx_, py + 24), note)
    p.restore()


def _caption(p, k, x, y, text):
    f = _font(13, True)
    p.setFont(f)
    p.setPen(_hex(k["heading_fg"]))
    p.drawText(QtCore.QPointF(x, y + QtGui.QFontMetrics(f).ascent()), text)


# ---- engine hooks: tokens and row painters for the style "" ----------
def engine_tokens(t):
    """Overlay the live Classic colours on the engine's token dict `t`
    (keys of mw_qt_style._BASEKEYS) so every engine painter draws in
    Classic's colours in Legacy. Returns t."""
    k = classic_tokens()
    if k is None:
        return t
    good, warn = k.get("good_fg", "#0b6b3a"), k.get("warn_fg", "#8a5a00")
    bad = k.get("danger_fg", "#b3261e")
    t.update(bg=k["tab_bg"], side=k["side_bg"], surf=k["tab_bg"],
             raised=k["side_bg"], text=k["text_fg"], muted=k["muted_fg"],
             faint=k["muted_fg"], accent=k["accent"], on_accent="#ffffff",
             focus=k["focus"], border=k["border"], edge=k["border"],
             good=good, warn=warn, warn_dot=warn, danger=bad,
             info=k["accent"], select=k["accent"], link=k["link_fg"],
             s1=k["chart_down"], s2=k["chart_up"], s3=k["accent"],
             rail=k["border"], panel=k["tab_bg"], panel_edge=k["border"],
             panel_text=k["text_fg"], screen=k["tab_bg"])
    return t


def _hline(p, k, x0, x1, y, col=None):
    p.setPen(QtGui.QPen(_hex(col or k["grid"]), 1))
    p.drawLine(QtCore.QPointF(x0, round(y) + 0.5),
               QtCore.QPointF(x1, round(y) + 0.5))


def row(p, r, d, i, vmax, sel, t, dark, st):
    """A flat Classic device row (engine ROWS[""] signature): name over a
    muted line, size at the right, a 4 px square bar. No radius, no fill
    except the selection."""
    k = classic_tokens()
    if k is None:
        return
    p.save()
    if sel:
        p.fillRect(r, _hex(k["select_bg"] if "select_bg" in k else
                           _mix(k["tab_bg"], k["accent"], 0.18)))
    x, w = r.x() + 12, r.width() - 24
    f, fs = _font(13, True), _font(12)
    fm, sm = QtGui.QFontMetrics(f), QtGui.QFontMetrics(fs)
    big = d.get("big") or mw.format_size(d.get("v", d["up"] + d["down"]))
    fv = _font(13, tnum=True)
    vw = QtGui.QFontMetrics(fv).horizontalAdvance(big) + 8
    mid = r.y() + (r.height() - fm.height() - sm.height() - 6) / 2
    p.setFont(f)
    p.setPen(_hex(k["text_fg"]))
    p.drawText(QtCore.QPointF(x, mid + fm.ascent()),
               fm.elidedText(d["name"], Qt.ElideRight, int(w - vw - 8)))
    sub = "  ·  ".join(s for s in (d.get("cls") or "", d.get("ip") or "") if s)
    exc = "" if d.get("active", True) else \
        str(d.get("status", "")).lstrip("●◌○◉• ")
    if exc:
        sub = exc + ("  ·  " + sub if sub else "")
    p.setFont(fs)
    p.setPen(_hex(k["warn_fg"] if exc else k["muted_fg"]))
    p.drawText(QtCore.QPointF(x, mid + fm.height() + 2 + sm.ascent()),
               sm.elidedText(sub, Qt.ElideRight, int(w - vw - 8)))
    p.setFont(fv)
    p.setPen(_hex(k["text_fg"]))
    p.drawText(QtCore.QRectF(x, r.y(), w, r.height() - 8),
               Qt.AlignRight | Qt.AlignVCenter, big)
    tot = d.get("v", d["up"] + d["down"])
    by = r.bottom() - 7
    p.fillRect(QtCore.QRectF(x, by, w, 3), _hex(k["grid"]))
    if tot:
        p.fillRect(QtCore.QRectF(x, by, max(2.0, w * tot / max(vmax, 1)), 3),
                   _hex(k["chart_down"]))
    _hline(p, k, r.x(), r.right(), r.bottom() - 0.5)
    p.restore()


_SEV_MARK = {"Check this": "‼", "Worth a look": "⚠", "Good to know": "ℹ",
             "Attention": "‼", "Degraded": "⚠", "Fine": "✓", "OK": "✓", "Not checked": "?", "Partly": "◐"}


def alert_row(p, r, a, i, sel, t, dark, st, ink):
    """A flat Classic alert row (engine ARows[""] signature): the severity
    as a mark AND a word (never colour alone), the reason, who and when."""
    k = classic_tokens()
    if k is None:
        return
    word = a.get("sev_word") or {"CRITICAL": "Check this", "DANGER": "Check this",
                                 "HIGH": "Check this", "WARNING": "Worth a look",
                                 "INFO": "Good to know"}.get(str(a["sev"]).upper(),
                                                     str(a["sev"]).title())
    col = k.get("danger_fg", "#b3261e") if word in ("Check this", "Attention") \
        else k["warn_fg"] if word in ("Worth a look", "Degraded") \
        else k["muted_fg"]
    p.save()
    if sel:
        p.fillRect(r, _hex(_mix(k["tab_bg"], k["accent"], 0.18)))
    x, w = r.x() + 12, r.width() - 24
    fb, f, fs = _font(13, True), _font(13), _font(12)
    # the word column holds the longest of the words in this language
    bm = QtGui.QFontMetrics(fb)
    sw = max(96, 14 + max(bm.horizontalAdvance(_SEV_MARK[q] + " " + _tr(q))
                          for q in ("Check this", "Worth a look", "Good to know")))
    mid = r.y() + (r.height() - 36) / 2
    p.setFont(fb)
    p.setPen(_hex(col))
    p.drawText(QtCore.QRectF(x, r.y(), sw, r.height()), Qt.AlignVCenter,
               _SEV_MARK.get(word, "") + " " + _tr(word))
    fm = QtGui.QFontMetrics(f)
    p.setFont(f)
    p.setPen(_hex(ink))
    p.drawText(QtCore.QPointF(x + sw, mid + fm.ascent()),
               fm.elidedText(a["reason"], Qt.ElideRight, int(w - sw)))
    meta = "  ·  ".join(s for s in (a.get("who"), a.get("when")) if s)
    sm = QtGui.QFontMetrics(fs)
    p.setFont(fs)
    p.setPen(_hex(k["muted_fg"]))
    p.drawText(QtCore.QPointF(x + sw, mid + fm.height() + 3 + sm.ascent()),
               sm.elidedText(meta, Qt.ElideRight, int(w - sw)))
    _hline(p, k, r.x(), r.right(), r.bottom() - 0.5)
    p.restore()


def list_head(p, w, h, title, detail, warn=False):
    """A list page's headline in Classic (engine paint_list_head): a square
    status mark, the title in the page-title type, the detail under it."""
    k = classic_tokens()
    if k is None:
        return
    p.save()
    p.fillRect(QtCore.QRectF(0, 0, w, h), _hex(k["tab_bg"]))
    p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
    ft, fd = _font(19, True), _font(13)
    fm, dm = QtGui.QFontMetrics(ft), QtGui.QFontMetrics(fd)
    tone = k.get("warn_fg", "#8a5a00") if warn else k.get("good_fg", "#0b6b3a")
    p.fillRect(QtCore.QRectF(12, 12 + fm.ascent() - 10, 10, 10), _hex(tone))
    p.setFont(ft)
    p.setPen(_hex(k["heading_fg"]))
    p.drawText(QtCore.QPointF(30, 12 + fm.ascent()),
               fm.elidedText(title, Qt.ElideRight, int(w - 42)))
    p.setFont(fd)
    p.setPen(_hex(k["muted_fg"]))
    p.drawText(QtCore.QPointF(30, 12 + fm.height() + 4 + dm.ascent()),
               dm.elidedText(detail, Qt.ElideRight, int(w - 42)))
    p.restore()


def list_cols(p, w, h, words=None):
    """Classic rows name their own columns: only the flat background."""
    k = classic_tokens()
    if k is not None:
        p.fillRect(QtCore.QRectF(0, 0, w, h), _hex(k["tab_bg"]))


# ---- Devices / Websites / Connections / Internet hosts as Classic tables
_FR = {"device": (.24, .10, .22, .15, .145, .145),
       "website": (.26, .17, .31, .16, .10),      # the count column holds its head, "Nombre de contacts"
       "flow": (.085, .26, .235, .19, .10, .13),
       "remote": (.27, .15, .18, .29, .11)}      # an IP address needs little: the spare goes to the names (dvz-C-R3-05)


def _cols(kind, w, lead=12):
    x, out = lead, []
    inner = w - 2 * lead
    for f in _FR[kind]:
        out.append((x, inner * f))
        x += inner * f
    return out


def _one_way():
    """True when every website listed was learned the same way: a column that never differs is not drawn."""
    try:
        v = sys.modules["mw_qt_app"]._WINDOW[0].tabs["websites"]
        role = sys.modules["mw_qt_tabs_devices"].ROW
        said = [v.items.index(r, 0).data(role) for r in range(v.items.rowCount())]
        return len(said) > 1 and len({d.get("cls") for d in said if d}) == 1
    except Exception:                                # noqa: BLE001
        return False


def _table_cols(L1, kind, w):
    """(column, (x, width)) pairs. A Beginner's Devices table has no Address
    column (M-107): its share goes to the name and the kind."""
    pairs = list(zip(L1.COLS[kind], _cols(kind, w)))
    if kind == "device" and L1.BEG:
        spare = next(cw for c, (_x, cw) in pairs if c[0] == "addr") / 2
        out, x = [], pairs[0][1][0]
        for c, (_x, cw) in pairs:
            if c[0] == "addr":
                continue
            cw += spare if c[0] in ("name", "kind") else 0
            out.append((c, (x, cw)))
            x += cw
        return out
    if kind == "website" and (L1.BEG or _one_way()):      # "How we know" says the same thing on every row: "Used by" takes it (usr-beg-R3-06, brutal-R4-02)
        spare = next(cw for c, (_x, cw) in pairs if c[0] == "how")
        out, x = [], pairs[0][1][0]
        for c, (_x, cw) in pairs:
            if c[0] == "how":
                continue
            cw += spare if c[0] == "who" else 0
            out.append((c, (x, cw)))
            x += cw
        return out
    return pairs


def _names_fit(s, fm, wide):
    """A list of names that does not fit keeps whole names and counts the rest: "This computer, Alex-iPhone +2"."""
    names = [n for n in s.split(", ") if n]
    for k in range(len(names) - 1, 0, -1):
        t = "%s +%d" % (", ".join(names[:k]), len(names) - k)
        if fm.horizontalAdvance(t) <= wide:
            return t
    return s


def _table_row(L1, kind):

    def paint(p, r, d, i, vmax, sel, t, dark, st):
        k = classic_tokens()
        if k is None:
            return
        p.save()
        if sel:
            p.fillRect(r, _hex(_mix(k["tab_bg"], k["accent"], 0.18)))
        f, fn = _font(13), _font(13, tnum=True)
        fm = QtGui.QFontMetrics(f)
        fmn = QtGui.QFontMetricsF(fn)      # the right-aligned cells are drawn in the tabular font: measure them in it
        base = r.y() + (r.height() - fm.height()) / 2 + fm.ascent()
        for n, ((cid, _lab, al), (cx, cw)) in enumerate(_table_cols(L1, kind, r.width())):
            s, raw = L1.val(d, kind, cid)
            s = s if raw or not s else _tr(s)
            news = cid in ("state", "status") and d.get("active", True) is False
            news = news or (cid == "kind" and _tr("not encrypted") in str(d.get("cls", "")))      # the warning by colour as well as by its word
            p.setFont(fn if al == "r" else f)
            p.setPen(_hex(k["warn_fg"] if news else
                          k["text_fg"] if cid in ("name", "down", "up", "data",
                                                  "times") or al == "r"
                          else _mix(k["muted_fg"], k["text_fg"], .4) if sel else k["muted_fg"]))     # 4.5:1 on the tint (a11y-R6-01)
            pad = 8
            if al == "r":      # one right edge for every numeral in the column, measured in the face it is drawn in
                s = fmn.elidedText(s, Qt.ElideRight, cw - pad)
                tw = fmn.horizontalAdvance(s)
                x = r.x() + cx + cw - pad - tw
            else:
                if cid == "kind" and fm.horizontalAdvance(s) > cw - pad:
                    s = L1.clue_fit(s, f, cw - pad)     # the warning "not encrypted" survives the cut, never the words before it
                if cid == "who" and fm.horizontalAdvance(s) > cw - pad:
                    s = _names_fit(s, fm, cw - pad)
                s = fm.elidedText(s, Qt.ElideRight, int(cw - pad))
                x = r.x() + cx
            p.drawText(QtCore.QPointF(x, base), s)
        _hline(p, k, r.x(), r.right(), r.bottom() - 0.5)
        p.restore()
    return paint


def _table_head(L1, kind):

    def paint(p, w, h, ctx):
        k = classic_tokens()
        if k is None:
            return
        p.save()
        p.fillRect(QtCore.QRectF(0, 0, p.device().width(), h), _hex(k["side_bg"]))
        f = _font(13, True)
        fm = QtGui.QFontMetrics(f)
        p.setFont(f)
        p.setPen(_hex(k["text_fg"]))
        for (cid, lab, al), (cx, cw) in _table_cols(L1, kind, w):
            s = _tr((ctx.get("words") or {}).get(cid, lab))
            s = fm.elidedText(s, Qt.ElideRight, int(cw - 8))
            x = cx + (cw - 8 - fm.horizontalAdvance(s) if al == "r" else 0)
            p.drawText(QtCore.QPointF(x, (h - fm.height()) / 2 + fm.ascent()), s)
        _hline(p, k, 0, w, h - 1, k["border"])
        p.restore()
    return paint


def register_lists(L1):
    """Register the Classic table forms for the four list views. L1 is
    mw_qt_tabs_lists_paint; call it from its register()."""
    for kind in L1.KINDS:
        L1.reg("", kind, L1.Spec("rows", 28, _table_row(L1, kind),
                                 head=(26, _table_head(L1, kind))))


def font_stack(role="sans"):
    """The native UI face for the engine's font_stack("") (spec: native UI
    font; Windows Segoe UI Variable Text then Segoe UI, macOS the system
    font, Linux the system font then Noto Sans then DejaVu Sans)."""
    if role == "mono":
        return ["Consolas", "Menlo", "DejaVu Sans Mono", "monospace"]
    sysf = QtWidgets.QApplication.font().family()
    return [f for f in (sysf, *FONT_STACK["win"], *FONT_STACK["linux"])
            if f] + ["sans-serif"]


def alerts_skin(M):
    """The Classic Alerts composition: M is mw_qt_tabs_net_alerts_skins.
    Register with M.SKINS[""] = classic_pack.alerts_skin(M). Flat rows with
    a hairline, severity as mark plus word, serious alerts keep their text
    and buttons; square, no fill, no radius."""
    class Classic(M.Base):
        m, gap, head_h, top, bottom = 0, 0, 28, 0, 8

        @staticmethod
        def text_x(ink):
            """Where the titles start: after the mark and the widest severity
            word of this language (a fixed 110 printed "Avertissement" over
            the title)."""
            f = ink.e.font(ink.style, 12, True)
            wide = max(ink.e.tw_(ink.e.sev_word(k), f, True)
                       for k in ("DANGER", "WARNING", "INFO"))
            return int(12 + 16 + 6 + wide + 14)

        def rh(self, e, cw, board):
            if M.serious(e):
                return 30 + 8 + 20 * self.wrapn(board, e, 13, cw - 64) + 38
            return 34

        def head_paint(self, ink, r, e, st):
            t = ink.t
            ink.tx(12, r.y() + 6, e["title"], 13, t["text"], True)
            ink.tx(r.right() - 12, r.y() + 7, _tr("When"), 12, t["muted"], align="r")
            ink.hl(0, 4000, r.bottom() - 1.5, t["border"], 1)

        def row_paint(self, ink, r, e, st):
            t = ink.t
            s = M.serious(e)
            y, W = r.y(), st.W
            quiet = _mix(t["muted"], t["text"], .4) if st.sel else t["muted"]     # 4.5:1 on the tint too (a11y-R6-01)
            if st.sel:
                ink.p.fillRect(QRectF(0, y, W, r.height()), ink.e.C(t["select"], 0.18))   # a tint: the severity mark stays visible on it
                ink.p.fillRect(QRectF(0, y, 3, r.height()), ink.e.C(t["select"]))    # and a 3 px bar at the left edge says which row
            ink.hl(0, W, r.bottom() - 0.5, t["border"], 1, 0.6)
            if e.get("group"):
                ink.chev(20, y + 17, e.get("open"), quiet)
            else:
                ink.sev(12, y + 17, e["sev"], True)
            x = self.text_x(ink) if not e.get("group") else 34
            ink.tx(x, y + 8, e["title"], 13, t["text"], s or e.get("group"),
                   w=W - x - 110)
            ink.tx(W - 12, y + 9, e["ago"], 12, quiet, align="r",
                   num=True)
            if s:
                h = ink.para(x, y + 32, e["meaning"], 13, t["text"], W - x - 24, 2)
                M.buttons(ink, x, y + 36 + h, e, W - x)
            elif M.meta(e) and r.height() > 40:
                ink.tx(x, y + 24, M.meta(e), 12, quiet, w=W - x - 24)
    return Classic
