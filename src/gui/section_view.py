from __future__ import annotations

from src.gui import styles
from .styles import SECTION_COLOR, AXIS_COLOR, GRID_COLOR, BACKGROUND

from dataclasses import dataclass, field
from math import ceil, floor, log10

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QProxyStyle,
    QStyle,
    QStyleFactory,
    QSplitter,
    QSplitterHandle,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

# ==============================================================================================
# Module: section_view
# Description: Vertical section (cross-section) of the 3D view. Along a line A->B drawn on the
#              ground it shows, as in an engineering cross-section drawing:
#                - x axis: distance from A in nautical miles, y axis: flight level,
#                - the cut of every sector crossed by the line (same colours as the 3D view),
#                - the selected flight level,
#                - the aircraft and trails inside a corridor around the line,
#                - the trajectories of the flights entering the selected sector (entry / exit).
#              The 3D view computes the data (src.services.scene_3d.SectionLine) and this widget
#              only draws it.
# ===============================================================================================


# ==============================================================================================
# Class: SectionSector
# Description: One rectangle of a sector cut: from d0 to d1 (NM) and from bottom to top (FL).
#
# Attributes:
#   name                    : Data used by the class.
#   d0                      : Data used by the class.
#   d1                      : Data used by the class.
#   bottom                  : Data used by the class.
#   top                     : Data used by the class.
#   fill                    : Data used by the class.
#   fill_alpha              : Data used by the class.
#   edge                    : Data used by the class.
#   text                    : Data used by the class.
#   primary                 : Data used by the class.
#   selected                : Data used by the class.
#   level_text              : Data used by the class.
# ==============================================================================================
@dataclass
class SectionSector:
    name: str
    d0: float
    d1: float
    bottom: float
    top: float
    fill: str
    fill_alpha: float
    edge: str
    text: str
    primary: bool
    selected: bool
    level_text: str = ""

# ==============================================================================================
# Class: SectionData
# Description: Defines the section data and groups its related data and behaviour.
#
# Attributes:
#   length                  : Data used by the class.
#   corridor                : Data used by the class.
#   flight_level            : Data used by the class.
#   level_color             : Data used by the class.
#   sectors                 : Data used by the class.
#   aircraft                : Data used by the class.
#   aircraft_highlighted    : Data used by the class.
#   aircraft_color          : Data used by the class.
#   highlight_color         : Data used by the class.
#   trails                  : Data used by the class.
#   trail_color             : Data used by the class.
#   paths                   : Data used by the class.
#   path_color              : Data used by the class.
#   inside_paths            : Data used by the class.
#   markers                 : Data used by the class.
#   time_text               : Data used by the class.
# ==============================================================================================
@dataclass
class SectionData:
    length: float = 0.0
    corridor: float = 10.0
    flight_level: float | None = None
    level_color: str = "#0284c7"
    sectors: list[SectionSector] = field(default_factory=list)
    aircraft: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))  # (d, FL)
    aircraft_highlighted: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=bool))
    aircraft_color: str = "#1f2937"
    highlight_color: str = "#7c3aed"
    trails: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))  # pairs (d, FL)
    trail_color: str = "#475569"
    paths: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))  # pairs, outside sector
    path_color: str = "#475569"
    inside_paths: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))  # pairs, inside
    markers: list[tuple[float, float, str]] = field(default_factory=list)  # (d, FL, colour)
    time_text: str = ""

# ==============================================================================================
# Class: ElidedLabel
# Description: Label whose text never makes its layout (and so the main window) wider: when it
#              does not fit it is cut with "…" and the full text is shown as a tooltip.
#              Plain QLabels ask for their whole text width, which on small screens pushed the
#              window wider than the screen every time the status text grew.
# ==============================================================================================
class ElidedLabel(QLabel):

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)
        self.update()

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setFont(self.font())
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, int(self.alignment()), text)
        painter.end()

# ==============================================================================================
# Function: _nice_step
# Description: 1, 2 or 5 times a power of ten, giving about target_ticks ticks over span.
#
# Inputs:
#   span                  : Input value [float].
#   target_ticks          : Input value [int].
#
# Outputs:
#   return                : float.
# ==============================================================================================
def _nice_step(span: float, target_ticks: int) -> float:
    if span <= 0:
        return 1.0
    raw = span / max(1, target_ticks)
    power = 10 ** floor(log10(raw))
    for factor in (1, 2, 5, 10):
        if factor * power >= raw:
            return factor * power
    return 10 * power

# ===============================================================================================
# Class: _ProfileCanvas
# Description: QPainter drawing of the section. Clicking a coloured sector emits sector_clicked;
#              hovering shows the sector name and its flight level range.
# ===============================================================================================
class _ProfileCanvas(QWidget):
    sector_clicked = Signal(str)

    MARGIN_LEFT = 54
    MARGIN_RIGHT = 14
    MARGIN_TOP = 10
    MARGIN_BOTTOM = 30

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.data = SectionData()
        self.setMouseTracking(True)
        self.setMinimumHeight(90)
        self.font = QFont("Arial", 8)
        self.bold_font = QFont("Arial", 8)
        self.bold_font.setBold(True)

    def set_data(self, data: SectionData) -> None:
        self.data = data
        self.update()

    def level_range(self) -> tuple[float, float]:
        tops = [sector.top for sector in self.data.sectors]
        if len(self.data.aircraft):
            tops.append(float(self.data.aircraft[:, 1].max()))
        if self.data.flight_level is not None:
            tops.append(self.data.flight_level + 30)
        top = max(tops) if tops else 450.0
        return 0.0, max(100.0, ceil((top + 10) / 50.0) * 50.0)

    def plot_rect(self) -> QRectF:
        return QRectF(
            self.MARGIN_LEFT,
            self.MARGIN_TOP,
            max(10, self.width() - self.MARGIN_LEFT - self.MARGIN_RIGHT),
            max(10, self.height() - self.MARGIN_TOP - self.MARGIN_BOTTOM),
        )

    def to_screen(self, distance, level) -> tuple[np.ndarray, np.ndarray]:
        rect = self.plot_rect()
        low, high = self.level_range()
        length = max(self.data.length, 1e-6)
        x = rect.left() + np.asarray(distance) / length * rect.width()
        y = rect.bottom() - (np.asarray(level) - low) / (high - low) * rect.height()
        return x, y

    def sector_rect(self, sector: SectionSector) -> QRectF:
        x0, y0 = self.to_screen(sector.d0, sector.top)
        x1, y1 = self.to_screen(sector.d1, sector.bottom)
        return QRectF(QPointF(float(x0), float(y0)), QPointF(float(x1), float(y1)))

    def drawing_order(self) -> list[SectionSector]:
        return sorted(self.data.sectors, key=lambda s: (s.primary, s.selected))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(BACKGROUND))
        if self.data.length <= 0:
            painter.end()
            return
        rect = self.plot_rect()
        self.paint_grid(painter, rect)
        painter.save()
        painter.setClipRect(rect.adjusted(-1, -1, 1, 1))
        self.paint_sectors(painter)
        self.paint_level(painter, rect)
        self.paint_traffic(painter)
        painter.restore()
        self.paint_ends(painter, rect)
        painter.end()

    def paint_grid(self, painter: QPainter, rect: QRectF) -> None:
        painter.setFont(self.font)
        metrics = QFontMetricsF(self.font)
        low, high = self.level_range()
        level_step = _nice_step(high - low, max(3, int(rect.height() / 24)))
        level_step = max(level_step, 10.0)
        level = ceil(low / level_step) * level_step
        while level <= high + 1e-6:
            if level <= low + 1e-6:
                level += level_step
                continue
            _, y = self.to_screen(0, level)
            painter.setPen(QPen(QColor(GRID_COLOR), 1))
            painter.drawLine(QPointF(rect.left(), float(y)), QPointF(rect.right(), float(y)))
            painter.setPen(QColor(AXIS_COLOR))
            label = f"FL{int(level):03d}"
            painter.drawText(
                QRectF(0, float(y) - 8, self.MARGIN_LEFT - 6, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            level += level_step
        distance_step = _nice_step(self.data.length, max(2, int(rect.width() / 90)))
        distance = distance_step
        while distance <= self.data.length - 0.4 * distance_step:
            x, _ = self.to_screen(distance, 0)
            painter.setPen(QPen(QColor(GRID_COLOR), 1))
            painter.drawLine(QPointF(float(x), rect.top()), QPointF(float(x), rect.bottom()))
            painter.setPen(QColor(AXIS_COLOR))
            text = f"{distance:.0f}" if distance_step >= 1 else f"{distance:.1f}"
            width = metrics.horizontalAdvance(text)
            painter.drawText(QPointF(float(x) - width / 2, rect.bottom() + 13), text)
            distance += distance_step
        painter.setPen(QColor(AXIS_COLOR))
        unit = "NM from A"
        painter.drawText(
            QPointF(rect.right() - metrics.horizontalAdvance(unit), rect.bottom() + 26), unit
        )
        painter.setPen(QPen(QColor(AXIS_COLOR), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

    def paint_sectors(self, painter: QPainter) -> None:
        metrics = QFontMetricsF(self.bold_font)
        largest: dict[str, SectionSector] = {}
        for sector in self.data.sectors:
            if not sector.primary:
                continue
            area = (sector.d1 - sector.d0) * (sector.top - sector.bottom)
            best = largest.get(sector.name)
            if best is None or area > (best.d1 - best.d0) * (best.top - best.bottom):
                largest[sector.name] = sector
        for sector in self.drawing_order():
            box = self.sector_rect(sector)
            fill = QColor(sector.fill)
            fill.setAlphaF(min(1.0, sector.fill_alpha * 1.6))
            pen = QPen(QColor(sector.edge), 2.2 if sector.selected else 1.0)
            if not sector.primary:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QBrush(fill))
            painter.drawRect(box)
        painter.setFont(self.bold_font)
        for sector in largest.values():
            box = self.sector_rect(sector)
            width = metrics.horizontalAdvance(sector.name) + 6
            if box.width() < width or box.height() < metrics.height() + 2:
                continue
            painter.setPen(QColor(sector.text))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, sector.name)

    def paint_level(self, painter: QPainter, rect: QRectF) -> None:
        if self.data.flight_level is None:
            return
        _, y = self.to_screen(0, self.data.flight_level)
        pen = QPen(QColor(self.data.level_color), 1.4, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawLine(QPointF(rect.left(), float(y)), QPointF(rect.right(), float(y)))
        painter.setFont(self.bold_font)
        text = f"FL{int(self.data.flight_level):03d}"
        metrics = QFontMetricsF(self.bold_font)
        box = QRectF(rect.left() + 4, float(y) - metrics.height() - 2, metrics.horizontalAdvance(text) + 8, metrics.height())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 220))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(QColor(self.data.level_color))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def draw_pairs(self, painter: QPainter, pairs: np.ndarray, pen: QPen) -> None:
        if len(pairs) < 2:
            return
        x, y = self.to_screen(pairs[:, 0], pairs[:, 1])
        painter.setPen(pen)
        for i in range(0, len(x) - 1, 2):
            painter.drawLine(QPointF(float(x[i]), float(y[i])), QPointF(float(x[i + 1]), float(y[i + 1])))

    def paint_traffic(self, painter: QPainter) -> None:
        data = self.data
        trail = QColor(data.trail_color)
        trail.setAlphaF(0.55)
        self.draw_pairs(painter, data.trails, QPen(trail, 1.1))
        path = QColor(data.path_color)
        path.setAlphaF(0.7)
        self.draw_pairs(painter, data.paths, QPen(path, 1.3))
        self.draw_pairs(painter, data.inside_paths, QPen(QColor(data.highlight_color), 2.4))
        for distance, level, color in data.markers:
            x, y = self.to_screen(distance, level)
            painter.setPen(QPen(QColor("white"), 1))
            painter.setBrush(QColor(color))
            painter.drawEllipse(QPointF(float(x), float(y)), 4.5, 4.5)
        if len(data.aircraft):
            x, y = self.to_screen(data.aircraft[:, 0], data.aircraft[:, 1])
            highlighted = data.aircraft_highlighted
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(data.aircraft_color))
            for i in np.nonzero(~highlighted)[0]:
                painter.drawEllipse(QPointF(float(x[i]), float(y[i])), 2.6, 2.6)
            painter.setPen(QPen(QColor("white"), 1))
            painter.setBrush(QColor(data.highlight_color))
            for i in np.nonzero(highlighted)[0]:
                painter.drawEllipse(QPointF(float(x[i]), float(y[i])), 4.2, 4.2)

    def paint_ends(self, painter: QPainter, rect: QRectF) -> None:
        painter.setFont(self.bold_font)
        for text, x in (("A", rect.left()), ("B", rect.right())):
            box = QRectF(x - 9, rect.bottom() + 2, 18, 15)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(SECTION_COLOR))
            painter.drawRoundedRect(box, 3, 3)
            painter.setPen(QColor("white"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def sectors_at(self, position: QPointF) -> list[SectionSector]:
        return [
            sector for sector in reversed(self.drawing_order())
            if self.sector_rect(sector).contains(position)
        ]

    def mouseMoveEvent(self, event) -> None:
        position = event.position()
        rect = self.plot_rect()
        if not rect.contains(position) or self.data.length <= 0:
            QToolTip.hideText()
            self.unsetCursor()
            return
        low, high = self.level_range()
        distance = (position.x() - rect.left()) / rect.width() * self.data.length
        level = low + (rect.bottom() - position.y()) / rect.height() * (high - low)
        lines = [f"{distance:.0f} NM from A · FL{max(0, level):03.0f}"]
        hits = self.sectors_at(position)
        seen = set()
        for sector in hits:
            if sector.name in seen:
                continue
            seen.add(sector.name)
            suffix = "" if sector.primary else " (not at the selected FL)"
            lines.append(f"<b>{sector.name}</b> {sector.level_text}{suffix}")
        QToolTip.showText(event.globalPosition().toPoint(), "<br>".join(lines), self)
        if any(sector.primary for sector in hits):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            for sector in self.sectors_at(event.position()):
                if sector.primary:
                    self.sector_clicked.emit(sector.name)
                    break
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        QToolTip.hideText()
        super().leaveEvent(event)

# ==============================================================================================
# Class: _SectionArrowStyle
# Description: Draw compact spin-box arrows consistently on Windows and macOS.
# ==============================================================================================
class _SectionArrowStyle(QProxyStyle):

    def drawPrimitive(self, element, option, painter, widget=None):
        up_elements = {
            QStyle.PrimitiveElement.PE_IndicatorSpinUp,
            QStyle.PrimitiveElement.PE_IndicatorArrowUp,
        }
        down_elements = {
            QStyle.PrimitiveElement.PE_IndicatorSpinDown,
            QStyle.PrimitiveElement.PE_IndicatorArrowDown,
        }
        if element not in up_elements and element not in down_elements:
            return super().drawPrimitive(element, option, painter, widget)

        rect = option.rect
        cx, cy = rect.center().x(), rect.center().y()
        half_w, half_h = 3, 2
        if element in up_elements:
            points = QPolygonF([
                QPointF(cx - half_w, cy + half_h),
                QPointF(cx + half_w, cy + half_h),
                QPointF(cx, cy - half_h),
            ])
        else:
            points = QPolygonF([
                QPointF(cx - half_w, cy - half_h),
                QPointF(cx + half_w, cy - half_h),
                QPointF(cx, cy + half_h),
            ])

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#374151"))
        painter.drawPolygon(points)
        painter.restore()

# ==============================================================================================
# Class: _NoCaretLineEditStyle
# Description: Hide the insertion caret without making the numeric editor read-only.
# ==============================================================================================
class _NoCaretLineEditStyle(QProxyStyle):

    def pixelMetric(self, metric, option=None, widget=None):
        if metric == QStyle.PixelMetric.PM_TextCursorWidth:
            return 0
        return super().pixelMetric(metric, option, widget)

# ==============================================================================================
# Class: _NoCaretLineEdit
# Description: Editable line edit that suppresses the caret without painting over text.
# ==============================================================================================
class _NoCaretLineEdit(QLineEdit):
    
    def paintEvent(self, event) -> None:
        was_read_only = self.isReadOnly()
        if not was_read_only:
            self.setReadOnly(True)
        try:
            super().paintEvent(event)
        finally:
            if not was_read_only:
                self.setReadOnly(False)

# ==============================================================================================
# Class: SectionSpinBox
# Description: Section numeric control with hidden caret and clean stepping.
# ==============================================================================================
class SectionSpinBox(QSpinBox):
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineEdit(_NoCaretLineEdit(self))
        base_style = QStyleFactory.create("Fusion")
        if base_style is not None:
            self.setStyle(_SectionArrowStyle(base_style))

        self.setStyleSheet(
            """
            QSpinBox {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 4px 6px;
            }
            """
        )
        editor = self.lineEdit()
        if editor is not None:
            editor.setStyle(_NoCaretLineEditStyle(editor.style()))
        self.valueChanged.connect(self._clear_selection_later)

    def stepBy(self, steps: int) -> None:
        super().stepBy(steps)
        self._clear_selection()
        QTimer.singleShot(0, self._clear_selection)

    def _clear_selection_later(self, _value: int) -> None:
        QTimer.singleShot(0, self._clear_selection)

    def _clear_selection(self) -> None:
        editor = self.lineEdit()
        if editor is not None and editor.hasSelectedText():
            editor.deselect()

# ==============================================================================================
# Class: SectionProfileView
# Description: Panel shown under the 3D scene: title, corridor width, close button and the
#              profile drawing.
# ==============================================================================================
class SectionProfileView(QFrame):
    sector_clicked = Signal(str)
    close_requested = Signal()
    corridor_changed = Signal(int)
    expand_toggled = Signal(bool)
    window_toggled = Signal(bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("sectionPanel")
        self.setStyleSheet(
            styles.SECTION_PANEL_QSS
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 4)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(8)
        self.title = QLabel("Vertical section")
        self.title.setStyleSheet(styles.SECTION_TITLE_QSS)
        header.addWidget(self.title)
        self.summary = ElidedLabel("")
        self.summary.setObjectName("hint")
        self.summary.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.summary, 1)
        header.addWidget(QLabel("Corridor width ±"))
        self.corridor_input = SectionSpinBox(self)
        self.corridor_input.setRange(1, 60)
        self.corridor_input.setValue(10)
        self.corridor_input.setSuffix(" NM")
        
        self.corridor_input.valueChanged.connect(self.corridor_changed.emit)
        header.addWidget(self.corridor_input)
        self.expand_button = QPushButton("Expand")
        self.expand_button.setObjectName("mapButton")
        self.expand_button.setCheckable(True)
        self.expand_button.toggled.connect(self.expand_toggled.emit)
        header.addWidget(self.expand_button)
        self.window_button = QPushButton("Window")
        self.window_button.setObjectName("mapButton")
        self.window_button.setCheckable(True)
        self.window_button.toggled.connect(self.window_toggled.emit)
        header.addWidget(self.window_button)
        close_button = QPushButton("✕")
        close_button.setObjectName("mapButton")
        close_button.setFixedWidth(32)
        close_button.clicked.connect(self.close_requested.emit)
        header.addWidget(close_button)
        layout.addLayout(header)
        self.canvas = _ProfileCanvas(self)
        self.canvas.sector_clicked.connect(self.sector_clicked.emit)
        layout.addWidget(self.canvas, 1)

    def corridor(self) -> float:
        return float(self.corridor_input.value())

    def set_button_checked(self, button: QPushButton, checked: bool) -> None:
        button.blockSignals(True)
        button.setChecked(checked)
        button.blockSignals(False)

    def set_data(self, data: SectionData) -> None:
        crossed = len({sector.name for sector in data.sectors if sector.primary})
        parts = [f"A → B {data.length:.0f} NM", f"{crossed} sectors at the selected FL crossed"]
        parts.append(f"{len(data.aircraft)} aircraft in the corridor")
        if data.time_text:
            parts.append(data.time_text)
        self.summary.setText("  ·  ".join(parts))
        self.canvas.set_data(data)

# ==============================================================================================
# Class: SectionWindow
# Description: Separate top-level window holding the section panel ("Window" button). Closing it
#              emits closed so the panel goes back under the 3D scene.
# ==============================================================================================
class SectionWindow(QWidget):
    closed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Vertical section")
        self.setStyleSheet(styles.SECTION_WINDOW_QSS)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.resize(1100, 520)

    def closeEvent(self, event) -> None:
        self.closed.emit()
        super().closeEvent(event)

# ==============================================================================================
# Class: _GripHandle
# Description: Defines the grip handle and groups its related data and behaviour.
#
# Attributes:
#   hovered                 : Data used by the class.
# ==============================================================================================
class _GripHandle(QSplitterHandle):

    def __init__(self, orientation, parent) -> None:
        super().__init__(orientation, parent)
        self.setCursor(Qt.CursorShape.SplitVCursor)
        self.setToolTip("Drag to resize the 3D scene and the section")
        self.hovered = False

    def enterEvent(self, event) -> None:
        self.hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#fed7aa" if self.hovered else "#f1f5f9"))
        painter.setPen(QPen(QColor(SECTION_COLOR), 2))
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(SECTION_COLOR if self.hovered else AXIS_COLOR))
        center_x = self.width() / 2
        center_y = (self.height() - 1) / 2
        for offset in (-12, -6, 0, 6, 12):
            painter.drawEllipse(QPointF(center_x + offset, center_y), 1.6, 1.6)
        painter.end()

# ==============================================================================================
# Class: GripSplitter
# Description: Defines the grip splitter and groups its related data and behaviour.
# ==============================================================================================
class GripSplitter(QSplitter):
    
    def __init__(self, parent=None) -> None:
        super().__init__(Qt.Orientation.Vertical, parent)
        self.setHandleWidth(12)

    def createHandle(self) -> QSplitterHandle:
        return _GripHandle(self.orientation(), self)