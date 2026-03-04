from PyQt6.QtGui import QPixmap, QPainter, QColor, QPen, QIcon, QBrush, QPainterPath
from PyQt6.QtCore import Qt, QRectF, QSize

def _base_pixmap(bg: QColor) -> QPixmap:
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(bg)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(0, 0, 32, 32)
    return pm, p

def _finish(p: QPainter) -> None:
    p.end()

def _icon_screenshot() -> QIcon:
    pm, p = _base_pixmap(QColor(255, 179, 193))
    pen = QPen(QColor(255, 255, 255))
    pen.setWidth(3)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(10, 10, 22, 22)
    p.drawLine(22, 10, 10, 22)
    p.setBrush(QColor(255, 255, 255))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(7, 9, 6, 6)
    p.drawEllipse(19, 17, 6, 6)
    _finish(p)
    return QIcon(pm)

def _icon_voice() -> QIcon:
    pm, p = _base_pixmap(QColor(168, 230, 207))
    p.setBrush(QColor(255, 255, 255))
    p.setPen(Qt.PenStyle.NoPen)
    rect = QRectF(10, 7, 12, 16)
    path = QPainterPath()
    path.addRoundedRect(rect, 6, 6)
    p.drawPath(path)
    pen = QPen(QColor(200, 200, 200))
    pen.setWidth(2)
    p.setPen(pen)
    for i in range(1, 4):
        p.drawLine(12, 9 + i*3, 20, 9 + i*3)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255))
    p.drawRect(14, 23, 4, 3)
    p.drawRect(13, 25, 6, 2)
    _finish(p)
    return QIcon(pm)

def _icon_model_simple() -> QIcon:
    pm, p = _base_pixmap(QColor(255, 211, 182))
    p.setBrush(QColor(255, 255, 255))
    p.setPen(Qt.PenStyle.NoPen)
    path = QPainterPath()
    path.moveTo(16, 6)
    path.lineTo(12, 16)
    path.lineTo(18, 16)
    path.lineTo(14, 26)
    path.lineTo(20, 16)
    path.lineTo(14, 16)
    path.closeSubpath()
    p.drawPath(path)
    _finish(p)
    return QIcon(pm)

def _icon_model_complex() -> QIcon:
    pm, p = _base_pixmap(QColor(189, 224, 254))
    p.setBrush(QColor(255, 255, 255))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(8, 10, 8, 10)
    p.drawEllipse(16, 10, 8, 10)
    pen = QPen(QColor(220, 220, 220))
    pen.setWidth(2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawArc(8, 10, 16, 10, 30*16, 120*16)
    p.drawArc(8, 12, 16, 10, 210*16, 120*16)
    _finish(p)
    return QIcon(pm)

def _icon_zoom() -> QIcon:
    pm, p = _base_pixmap(QColor(181, 206, 255))
    p.setBrush(QColor(255, 255, 255))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(8, 8, 14, 14)
    pen = QPen(QColor(255, 255, 255))
    pen.setWidth(3)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(18, 18, 24, 24)
    _finish(p)
    return QIcon(pm)

def get_icon(name: str, is_complex: bool | None = None) -> QIcon:
    if name == "screenshot":
        return _icon_screenshot()
    if name == "voice":
        return _icon_voice()
    if name == "model":
        return _icon_model_complex() if is_complex else _icon_model_simple()
    if name == "zoom":
        return _icon_zoom()
    return QIcon()
