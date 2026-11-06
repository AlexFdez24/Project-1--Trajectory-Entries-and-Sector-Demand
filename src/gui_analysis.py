"""Optional investigation dialogs and COS change marker for the PySide6 GUI."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem,
    QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from src.services.analysis_features import (
    ConfigurationChange, ExitAssessment, Hotspot, flight_inspector_display_sector,
    position_at,
)


class ConfigurationTimeline(QWidget):
    """Clickable true-time COS events, aligned to the simulation slider width."""
    change_clicked = Signal(int)
    _EDGE_PAD = 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.by_minute: dict[int, list[ConfigurationChange]] = {}
        self.setMinimumHeight(44)
        self.setMouseTracking(True)
        self.setToolTip("Configuration changes. Click a marker to jump to its exact minute.")

    def set_changes(self, changes: list[ConfigurationChange]) -> None:
        grouped = defaultdict(list)
        for change in changes:
            grouped[change.minute].append(change)
        self.by_minute = dict(grouped)
        self.update()

    def _x(self, minute: int) -> float:
        span = max(1, self.width() - 2 * self._EDGE_PAD)
        return self._EDGE_PAD + minute * span / 1440

    def _nearest(self, x: float) -> int | None:
        if not self.by_minute:
            return None
        minute = min(self.by_minute, key=lambda m: abs(self._x(m) - x))
        return minute if abs(self._x(minute) - x) <= 9 else None

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        y = 15
        p.setPen(QPen(QColor("#b8c3d3"), 2))
        p.drawLine(self._EDGE_PAD, y, self.width() - self._EDGE_PAD, y)
        p.setFont(QFont("Arial", 9))
        for hour in (0, 6, 12, 18, 24):
            x = round(self._x(hour * 60))
            p.setPen(QPen(QColor("#8d99aa"), 1))
            p.drawLine(x, y - 4, x, y + 4)
            p.setPen(QColor("#6a7685"))
            
            text = f"{hour:02d}:00"
            if hour == 0:
                p.drawText(x, 35, text)
            elif hour == 24:
                text_width = p.fontMetrics().horizontalAdvance(text)
                p.drawText(x - text_width, 35, text)
            else:
                text_width = p.fontMetrics().horizontalAdvance(text)
                p.drawText(x - text_width // 2, 35, text)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#e36236")))
        for minute in self.by_minute:
            p.drawEllipse(int(self._x(minute)) - 4, y - 5, 9, 9)
        p.end()

    def mouseMoveEvent(self, event) -> None:
        minute = self._nearest(event.position().x())
        if minute is None:
            self.setToolTip("Configuration changes. Click a marker to jump to its exact minute.")
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            details = "\n".join(change.summary for change in self.by_minute[minute])
            self.setToolTip(f"{minute // 60:02d}:{minute % 60:02d}\n{details}")
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            minute = self._nearest(event.position().x())
            if minute is not None:
                self.change_clicked.emit(minute)
                event.accept()
                return
        super().mousePressEvent(event)


class HotspotForegroundDelegate(QStyledItemDelegate):
    """Preserve each cell's foreground colour while a row is selected."""

    def paint(self, painter, option, index) -> None:
        styled_option = QStyleOptionViewItem(option)
        self.initStyleOption(styled_option, index)

        foreground = index.data(Qt.ItemDataRole.ForegroundRole)
        if foreground is not None:
            # Qt uses HighlightedText for selected cells. Explicitly provide
            # the cell's own foreground brush for that state as well.
            styled_option.palette.setBrush(
                styled_option.palette.ColorRole.Text, foreground
            )
            styled_option.palette.setBrush(
                styled_option.palette.ColorRole.HighlightedText, foreground
            )

        super().paint(painter, styled_option, index)


class HotspotExplorerDialog(QDialog):
    """Self-contained light theme with readable selected rows on macOS Dark Mode.

    The main GUI uses dark text. A native macOS child dialog can otherwise
    inherit the system dark surface while its table selection uses white text
    on a pale highlight. Explicit palette and QSS keep every state legible.
    """

    hotspot_selected = Signal(str, object)

    STYLE = """
        QDialog#hotspotExplorerDialog {
            background-color: #f4f7fb;
            color: #17283c;
        }
        QDialog#hotspotExplorerDialog QLabel {
            background: transparent;
            color: #243b53;
            font-size: 13px;
        }
        QDialog#hotspotExplorerDialog QLabel#hotspotTitle {
            color: #14253d;
            font-size: 23px;
            font-weight: 700;
        }
        QDialog#hotspotExplorerDialog QLabel#hotspotSubtitle {
            color: #50647b;
            font-size: 13px;
        }
        QTableWidget#hotspotTable {
            background-color: #ffffff;
            alternate-background-color: #f5f8fc;
            color: #17283c;
            gridline-color: #e1e8f1;
            border: 1px solid #d6e1ed;
            border-radius: 8px;
            selection-background-color: #dbeafe;
            font-size: 13px;
        }
        QTableWidget#hotspotTable::item {
            padding: 7px 6px;
        }
        QTableWidget#hotspotTable::item:selected {
            background-color: #dbeafe;
        }
        QTableWidget#hotspotTable QHeaderView::section {
            background-color: #e9f0f9;
            color: #223b57;
            border: none;
            border-right: 1px solid #d7e2ed;
            border-bottom: 1px solid #d7e2ed;
            padding: 9px 8px;
            font-size: 13px;
            font-weight: 700;
        }
        QPushButton#hotspotJump, QPushButton#hotspotClose {
            min-height: 27px;
            padding: 8px 17px;
            font-size: 13px;
            font-weight: 700;
            border-radius: 7px;
        }
        QPushButton#hotspotJump {
            background-color: #2563eb;
            color: #ffffff;
            border: 1px solid #2563eb;
        }
        QPushButton#hotspotJump:hover {
            background-color: #1d4ed8;
        }
        QPushButton#hotspotJump:disabled {
            background-color: #dce6f2;
            color: #6e7f92;
            border-color: #dce6f2;
        }
        QPushButton#hotspotClose {
            background-color: #ffffff;
            color: #1e4a7e;
            border: 1px solid #bfcfe1;
        }
        QPushButton#hotspotClose:hover {
            background-color: #eaf2fc;
        }
    """

    def __init__(self, hotspots: list[Hotspot], parent=None):
        super().__init__(parent)
        self.hotspots = hotspots
        self.setObjectName("hotspotExplorerDialog")
        self.setStyleSheet(self.STYLE)
        self.setWindowTitle("Traffic Hotspot Explorer")
        self.resize(960, 640)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        title = QLabel("Traffic Hotspot Explorer")
        title.setObjectName("hotspotTitle")
        layout.addWidget(title)

        subtitle = QLabel(
            "Only sectors active at the window start and visible at the "
            "selected FL are considered. Entry counts include all flight levels."
        )
        subtitle.setObjectName("hotspotSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        self.table = QTableWidget(len(hotspots), 6)
        self.table.setObjectName("hotspotTable")
        self.table.setItemDelegate(HotspotForegroundDelegate(self.table))
        self.table.setHorizontalHeaderLabels(
            ["Sector", "Start", "End", "Entries", "Capacity", "Usage"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        # Keep row selection, but suppress the focused/current-cell indicator so
        # the clicked cell is not visually distinguished from the rest of the row.
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.horizontalHeader().setMinimumHeight(45)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)

        # Force readable selected-row text even when macOS is in Dark Mode.
        # QSS handles regular drawing; these roles also cover native selection.
        from PySide6.QtGui import QPalette
        palette = self.table.palette()
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            palette.setColor(group, QPalette.ColorRole.Base, QColor("#ffffff"))
            palette.setColor(group, QPalette.ColorRole.AlternateBase, QColor("#f5f8fc"))
            palette.setColor(group, QPalette.ColorRole.Text, QColor("#17283c"))
            palette.setColor(group, QPalette.ColorRole.Highlight, QColor("#dbeafe"))
            palette.setColor(group, QPalette.ColorRole.HighlightedText, QColor("#17283c"))
        self.table.setPalette(palette)

        for row, hotspot in enumerate(hotspots):
            values = (
                hotspot.sector,
                hotspot.start.strftime("%d/%m %H:%M"),
                hotspot.end.strftime("%d/%m %H:%M"),
                str(hotspot.entries),
                f"{hotspot.capacity:.1f}".rstrip("0").rstrip("."),
                f"{hotspot.utilisation * 100:.0f}%",
            )
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if col == 5 and hotspot.utilisation > 1:
                    item.setForeground(QBrush(QColor("#b42318")))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                # Keep the original font so selection can add/remove bold
                # without changing the cell's colour or existing emphasis.
                item.setData(Qt.ItemDataRole.UserRole, item.font())
                # Preserve each cell's foreground explicitly across selection.
                item.setData(Qt.ItemDataRole.UserRole + 1, item.foreground())
                self.table.setItem(row, col, item)

        self.table.itemSelectionChanged.connect(self._update_selected_row_font)
        self.table.cellDoubleClicked.connect(lambda row, _: self.jump_to(row))
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        jump = QPushButton("Go to selected window")
        jump.setObjectName("hotspotJump")
        jump.clicked.connect(lambda: self.jump_to(self.table.currentRow()))
        close = QPushButton("Close")
        close.setObjectName("hotspotClose")
        close.clicked.connect(self.close)
        actions.addWidget(jump)
        actions.addWidget(close)
        layout.addLayout(actions)
        if hotspots:
            self.table.selectRow(0)
        else:
            jump.setEnabled(False)

    def _update_selected_row_font(self) -> None:
        selected_row = self.table.currentRow()
        for row in range(self.table.rowCount()):
            for column in range(self.table.columnCount()):
                item = self.table.item(row, column)
                if item is None:
                    continue
                original_font = item.data(Qt.ItemDataRole.UserRole)
                if original_font is None:
                    continue
                font = QFont(original_font)
                # Selected cells are bold; unselected cells return to their
                # original weight, including the already-bold red percentages.
                font.setBold(row == selected_row or original_font.bold())
                item.setFont(font)
                original_foreground = item.data(Qt.ItemDataRole.UserRole + 1)
                if original_foreground is not None:
                    item.setForeground(original_foreground)

    def jump_to(self, row: int) -> None:
        if row < 0 or row >= len(self.hotspots):
            return
        hotspot = self.hotspots[row]
        self.hotspot_selected.emit(hotspot.sector, hotspot.start)
        self.accept()


class FlightInspectorDialog(QDialog):
    """Readable flight details and map in both light and dark macOS themes.

    Deliberately styled as a self-contained light surface: the main window's
    stylesheet specifies dark text, while a native macOS QDialog can otherwise
    retain a dark native background in Dark Mode.
    """

    STYLE = """
        QDialog#flightInspectorDialog {
            background-color: #f4f7fb;
            color: #17283c;
        }
        QDialog#flightInspectorDialog QLabel {
            background: transparent;
            color: #17283c;
            font-size: 13px;
        }
        QLabel#inspectorEyebrow {
            color: #65758b;
            font-size: 11px;
            font-weight: 700;
        }
        QLabel#inspectorTitle {
            color: #14253d;
            font-size: 23px;
            font-weight: 700;
        }
        QLabel#inspectorSubtitle {
            color: #51637a;
            font-size: 13px;
        }
        QFrame#inspectorStat {
            background-color: #ffffff;
            border: 1px solid #dce5f0;
            border-radius: 10px;
        }
        QLabel#inspectorStatLabel {
            color: #61748a;
            font-size: 11px;
            font-weight: 700;
        }
        QLabel#inspectorStatValue {
            color: #162d49;
            font-size: 18px;
            font-weight: 400;
        }
        QFrame#inspectorMeta {
            background: #e7eef8;
            border: 1px solid #d3e0f0;
            border-radius: 8px;
        }
        QLabel#inspectorMetaText {
            color: #243c59;
            font-size: 12px;
            font-weight: 600;
        }
        QFrame#inspectorReason {
            background-color: #fff8ec;
            border: 1px solid #f2d9ae;
            border-radius: 8px;
        }
        QLabel#inspectorReasonLabel {
            color: #7c4515;
            font-weight: 700;
            font-size: 12px;
        }
        QLabel#inspectorReasonDetail {
            color: #563c28;
            font-size: 12px;
        }
        QFrame#inspectorMapCard {
            background-color: #ffffff;
            border: 1px solid #dce5f0;
            border-radius: 10px;
        }
        QLabel#inspectorMapTitle {
            color: #243c59;
            font-size: 14px;
            font-weight: 700;
        }
        QLabel#inspectorLegendText {
            color: #43566c;
            font-size: 12px;
            font-weight: 600;
        }
        QGraphicsView#inspectorMap {
            background: #e6edf4;
            border: 1px solid #dce5f0;
            border-radius: 6px;
        }
        QPushButton#inspectorFit, QPushButton#inspectorClose {
            min-height: 24px;
            padding: 8px 18px;
            font-size: 13px;
            font-weight: 700;
            border-radius: 7px;
        }
        QPushButton#inspectorFit {
            color: #1e4a7e;
            background: #ffffff;
            border: 1px solid #bfcfe1;
        }
        QPushButton#inspectorFit:hover {
            background: #eef5ff;
        }
        QPushButton#inspectorClose {
            color: white;
            background: #2563eb;
            border: 1px solid #2563eb;
        }
        QPushButton#inspectorClose:hover {
            background: #1d4ed8;
        }
    """

    @staticmethod
    def _label(text: str, object_name: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(object_name)
        return label

    @classmethod
    def _stat(cls, title: str, value: str) -> QFrame:
        card = QFrame()
        card.setObjectName("inspectorStat")
        body = QVBoxLayout(card)
        body.setContentsMargins(15, 11, 15, 11)
        body.setSpacing(4)
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_label = cls._label(title.upper(), "inspectorStatLabel")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value_label = cls._label(value, "inspectorStatValue")
        value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(title_label)
        body.addWidget(value_label)
        return card

    @classmethod
    def _flight_sector_stat(cls, flight_id: str, sector_name: str) -> QFrame:
        """Two inline label/value pairs in a single card."""
        card = QFrame()
        card.setObjectName("inspectorStat")
        body = QVBoxLayout(card)
        body.setContentsMargins(12, 10, 12, 10)
        body.setSpacing(3)
        body.setAlignment(Qt.AlignmentFlag.AlignCenter)

        for title, value in (("FLIGHT", flight_id), ("SECTOR", sector_name)):
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(9)
            line.setAlignment(Qt.AlignmentFlag.AlignCenter)
            line.addWidget(cls._label(title, "inspectorStatLabel"))
            line.addWidget(cls._label(value, "inspectorStatValue"))
            body.addLayout(line)

        return card

    @classmethod
    def _legend(cls, colour: str, label: str, shape: str = "circle") -> QWidget:
        item = QWidget()
        row = QHBoxLayout(item)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        marker = QFrame()
        marker.setFixedSize(11, 11)
        marker.setStyleSheet(
            f"background-color: {colour}; border: 1px solid #ffffff; "
            f"border-radius: {5 if shape == 'circle' else 1}px;"
        )
        row.addWidget(marker)
        row.addWidget(cls._label(label, "inspectorLegendText"))
        return item

    def __init__(
        self, entry, trajectory, sector, map_factory,
        exit_assessment: ExitAssessment, parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("flightInspectorDialog")
        # Use the SO6 call sign as the readable flight ID. Keep the numeric
        # flight_identifier unchanged for all trajectory and entry lookups.
        flight_id = str(entry.call_sign or "").strip()
        if not flight_id or flight_id in {"-", "?", "N/A"}:
            flight_id = next(
                (str(segment.call_sign).strip()
                 for segment in trajectory.segments
                 if str(segment.call_sign).strip() not in {"", "-", "?", "N/A"}),
                str(entry.flight_identifier),
            )
        self.setWindowTitle(f"Flight Inspector · {flight_id}")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(self.STYLE)
        self.resize(1080, 790)
        self.setMinimumSize(840, 620)

        main = QVBoxLayout(self)
        main.setContentsMargins(20, 18, 20, 16)
        main.setSpacing(12)

        main.addWidget(self._label("FLIGHT INSPECTOR", "inspectorEyebrow"))

        duration = max(0, round(entry.duration_seconds))
        minutes, seconds = divmod(duration, 60)
        hours, minutes = divmod(minutes, 60)
        duration_label = (f"{hours}h {minutes:02d}m {seconds:02d}s" if hours
                          else f"{minutes}m {seconds:02d}s")

        # SO6 positions remain necessary to render the proper sector projection,
        # although flight levels are no longer displayed as a separate card.
        in_pos = position_at(trajectory, entry.entry_time)
        out_pos = position_at(trajectory, entry.exit_time)

        summary = QHBoxLayout()
        summary.setSpacing(10)
        summary.addWidget(self._flight_sector_stat(flight_id, entry.sector_name), 1)
        for title, value in (
            ("Entry time", entry.entry_time.strftime("%H:%M:%S")),
            ("Exit time", entry.exit_time.strftime("%H:%M:%S")),
            ("Duration", duration_label),
        ):
            summary.addWidget(self._stat(title, value), 1)
        main.addLayout(summary)

        reason = QFrame()
        reason.setObjectName("inspectorReason")
        reason_body = QVBoxLayout(reason)
        reason_body.setContentsMargins(14, 9, 14, 9)
        reason_body.setSpacing(0)
        reason_body.addWidget(self._label(
            f"END REASON  ·  {exit_assessment.label}", "inspectorReasonLabel"
        ))
        main.addWidget(reason)

        map_card = QFrame()
        map_card.setObjectName("inspectorMapCard")
        map_body = QVBoxLayout(map_card)
        map_body.setContentsMargins(12, 12, 12, 12)
        map_body.setSpacing(10)
        heading = QHBoxLayout()
        heading.setSpacing(15)
        heading.addWidget(self._label("Flight path", "inspectorMapTitle"))
        heading.addStretch()
        if exit_assessment.kind in {"sector_closed", "configuration_change"}:
            end_colour, end_label, end_shape = "#d97706", "Deactivated", "square"
        elif exit_assessment.kind in {"boundary_exit", "vertical_exit"}:
            end_colour, end_label, end_shape = "#e36236", "Exit", "circle"
        else:
            end_colour, end_label, end_shape = "#64748b", "End (unverified)", "square"
        for colour, label, shape in (
            ("#155eef", "Trajectory", "circle"),
            ("#059669", "Entry", "circle"),
            (end_colour, end_label, end_shape),
            ("#7c3aed", "Sector", "circle"),
        ):
            heading.addWidget(self._legend(colour, label, shape))
        map_body.addLayout(heading)

        self.map = map_factory()
        self.map.setObjectName("inspectorMap")
        self.map.inspector_mode = True
        self.map.setMinimumHeight(270)
        self.map.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        map_body.addWidget(self.map, 1)
        main.addWidget(map_card, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        fit = QPushButton("Fit route")
        fit.setObjectName("inspectorFit")
        fit.clicked.connect(self.map.fit_to_sectors)
        close = QPushButton("Close")
        close.setObjectName("inspectorClose")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        actions.addWidget(fit)
        actions.addWidget(close)
        main.addLayout(actions)

        display_sector = flight_inspector_display_sector(sector, in_pos, out_pos)
        fit_level = round(in_pos.flight_level) if in_pos else (round(out_pos.flight_level) if out_pos else 350)
        self.map.set_sectors([display_sector] if display_sector is not None else [], fit_level)
        self.map.highlight_sector(entry.sector_name)
        self.map.display_flight_path(trajectory, entry, exit_assessment)
        QTimer.singleShot(0, self.map.fit_to_sectors)