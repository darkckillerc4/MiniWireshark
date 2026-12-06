# Contact sheet of preview PNGs. usage: qt_sheet.py indir out.png suffix(dark|light) [grey] [cols] [width]
import os, sys
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor, QFont
from PySide6.QtCore import Qt, QRect
app = QGuiApplication(sys.argv[:1])
d, out, suf = sys.argv[1:4]; grey = "grey" in sys.argv[4:]
cols = int(sys.argv[5]) if len(sys.argv) > 5 else 2; tw = int(sys.argv[6]) if len(sys.argv) > 6 else 960
names = ["sleek", "signal", "atlas", "scope", "fiber", "blueprint", "studio", "swiss", "root", "phosphor"]
key = sys.argv[7].split(",") if len(sys.argv) > 7 else None  # blind: shuffled order, no labels
order = key or names
th = tw * 800 // 1280; rows = (len(order) + cols - 1) // cols
sheet = QImage(cols * (tw + 16) + 16, rows * (th + 40) + 16, QImage.Format_RGB32); sheet.fill(QColor("#808080"))
p = QPainter(sheet); p.setRenderHint(QPainter.SmoothPixmapTransform)
f = QFont("Segoe UI"); f.setPixelSize(20); f.setBold(True); p.setFont(f)
for i, n in enumerate(order):
    im = QImage(os.path.join(d, "%s-%s.png" % (n, suf)))
    if grey: im = im.convertToFormat(QImage.Format_Grayscale8)
    x, y = 16 + (i % cols) * (tw + 16), 16 + (i // cols) * (th + 40)
    p.drawImage(QRect(x, y + 28, tw, th), im)
    p.setPen(Qt.black); p.drawText(x, y + 20, ("%d" % (i + 1)) if key else n.capitalize())
p.end(); sheet.save(out); print("ok", out)
