from PySide6.QtGui import QGuiApplication,QPainter,QImage,QColor,QLinearGradient,QPen,QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QRectF, Qt
app=QGuiApplication([])
logo=QSvgRenderer("assets/chrust.svg")
for mode,w,h in [("wizard",164,314),("header",150,57),("chrust",512,512)]:
    canvas=QImage(w,h,QImage.Format_ARGB32)
    canvas.fill(Qt.transparent)
    p=QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    if mode=="wizard":
        g=QLinearGradient(0,0,w,h)
        g.setColorAt(0,QColor("#151d42"))
        g.setColorAt(1,QColor("#25216c"))
        p.fillRect(canvas.rect(),g)
        for i in range(42):
            p.setPen(QPen(QColor.fromHsv(180+i*2,160,245,164),1))
            p.drawEllipse(QRectF(-148+i*2,187+i*2,380,202))
        p.setPen(QColor("white"))
        font=QFont("DejaVu Sans")
        font.setPixelSize(27)
        font.setBold(True)
        p.setFont(font)
        p.drawText(0,135,w,42,Qt.AlignCenter,"chrust")
        logo.render(p,QRectF(42,47,80,80))
    elif mode=="header":
        p.fillRect(canvas.rect(),Qt.white)
        logo.render(p,QRectF(90,7,43,43))
    else:
        logo.render(p)
    p.end()
    canvas.save("assets/"+mode+(".png" if mode=="chrust" else ".bmp"))
