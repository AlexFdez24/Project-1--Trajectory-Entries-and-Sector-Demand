from collections import defaultdict
from datetime import datetime

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from src.services.analysis_features import ConfigurationChange, ExitAssessment, Hotspot, position_at


class ConfigurationTimeline(QWidget):
    """Clickable true-time COS events, separate from the stepped simulation slider."""
    change_clicked = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.by_minute: dict[int, list[ConfigurationChange]] = {}
        self.setMinimumHeight(44)
        self.setMouseTracking(True)
        self.setToolTip("COS configuration transitions. Click a marker to jump to its exact minute.")

    def set_changes(self, changes: list[ConfigurationChange]) -> None:
        grouped = defaultdict(list)
        for change in changes:
            grouped[change.minute].append(change)
        self.by_minute = dict(grouped)
        self.update()

    def _x(self, minute: int) -> float:
        return 13 + minute * max(1, self.width() - 26) / 1440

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
        p.drawLine(13, y, self.width() - 13, y)
        p.setFont(QFont("Arial", 9))
        for hour in (0, 6, 12, 18, 24):
            x = round(self._x(hour * 60))
            p.setPen(QPen(QColor("#8d99aa"), 1))
            p.drawLine(x, y - 4, x, y + 4)
            p.setPen(QColor("#6a7685"))
            shift = -1 if hour == 0 else -22 if hour == 24 else -12
            p.drawText(x + shift, 35, f"{hour:02d}:00")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#e36236")))
        for minute in self.by_minute:
            p.drawEllipse(int(self._x(minute)) - 4, y - 5, 9, 9)
        p.end()

    def mouseMoveEvent(self, event) -> None:
        minute = self._nearest(event.position().x())
        if minute is None:
            self.setToolTip("COS configuration transitions. Click a marker to jump to its exact minute.")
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
        QFrame#hotspotSummaryCard {
            background-color: #e7eef8;
            border: 1px solid #d2dfef;
            border-radius: 8px;
        }
        QDialog#hotspotExplorerDialog QLabel#hotspotSummary {
            color: #193d65;
            font-size: 13px;
            font-weight: 700;
        }
        QCheckBox#hotspotOnlyOverloaded {
            color: #223b57;
            font-size: 13px;
            font-weight: 600;
            spacing: 9px;
        }
        QTableWidget#hotspotTable {
            background-color: #ffffff;
            alternate-background-color: #f5f8fc;
            color: #17283c;
            gridline-color: #e1e8f1;
            border: 1px solid #d6e1ed;
            border-radius: 8px;
            selection-background-color: #dbeafe;
            selection-color: #132b4a;
            font-size: 13px;
        }
        QTableWidget#hotspotTable::item {
            padding: 7px 6px;
        }
        QTableWidget#hotspotTable::item:selected {
            background-color: #dbeafe;
            color: #132b4a;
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
            "Windows ranked by demand / scaled capacity. Only sectors active at the "
            "window start and visible at the selected FL are considered; "
            "entry counts include all flight levels."
        )
        subtitle.setObjectName("hotspotSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        overloaded = sum(item.utilisation > 1 for item in hotspots)
        summary_card = QFrame()
        summary_card.setObjectName("hotspotSummaryCard")
        summary_layout = QHBoxLayout(summary_card)
        summary_layout.setContentsMargins(14, 10, 14, 10)
        self.summary = QLabel(
            f"{len(hotspots)} highest-demand windows · {overloaded} above capacity "
            "(in the displayed results)"
        )
        self.summary.setObjectName("hotspotSummary")
        self.summary.setWordWrap(True)
        summary_layout.addWidget(self.summary)
        layout.addWidget(summary_card)

        self.only_overloaded = QCheckBox("Show overloaded windows only (>100%)")
        self.only_overloaded.setObjectName("hotspotOnlyOverloaded")
        self.only_overloaded.toggled.connect(self.filter_rows)
        layout.addWidget(self.only_overloaded)

        self.table = QTableWidget(len(hotspots), 6)
        self.table.setObjectName("hotspotTable")
        self.table.setHorizontalHeaderLabels(
            ["Sector", "Start", "End", "Entries", "Capacity", "Usage"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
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
            palette.setColor(group, QPalette.ColorRole.HighlightedText, QColor("#132b4a"))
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
                self.table.setItem(row, col, item)
        self.table.cellDoubleClicked.connect(lambda row, _: self.jump_to(row))
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        help_text = QLabel("Double-click a row to inspect it in Overview.")
        help_text.setObjectName("hotspotSubtitle")
        actions.addWidget(help_text)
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
            self.summary.setText("No matching windows with entries and valid capacity")
            jump.setEnabled(False)

    def filter_rows(self, only_overloaded: bool) -> None:
        for row, hotspot in enumerate(self.hotspots):
            self.table.setRowHidden(row, only_overloaded and hotspot.utilisation <= 1)
        if self.table.currentRow() >= 0 and self.table.isRowHidden(self.table.currentRow()):
            self.table.clearSelection()

    def jump_to(self, row: int) -> None:
        if row < 0 or row >= len(self.hotspots) or self.table.isRowHidden(row):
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
            font-weight: 700;
        }
        QLabel#inspectorStatDetail {
            color: #65758b;
            font-size: 11px;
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
        QLabel#inspectorNote {
            color: #53667d;
            font-size: 12px;
        }
        QLabel#inspectorHelp {
            color: #61748a;
            font-size: 12px;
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
    def _stat(cls, title: str, value: str, detail: str) -> QFrame:
        card = QFrame()
        card.setObjectName("inspectorStat")
        body = QVBoxLayout(card)
        body.setContentsMargins(15, 11, 15, 11)
        body.setSpacing(4)
        body.addWidget(cls._label(title.upper(), "inspectorStatLabel"))
        body.addWidget(cls._label(value, "inspectorStatValue"))
        body.addWidget(cls._label(detail, "inspectorStatDetail"))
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
        self.setWindowTitle(f"Flight Inspector · {entry.flight_identifier}")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(self.STYLE)
        self.resize(1080, 790)
        self.setMinimumSize(840, 620)

        main = QVBoxLayout(self)
        main.setContentsMargins(20, 18, 20, 16)
        main.setSpacing(12)

        main.addWidget(self._label("FLIGHT INSPECTOR", "inspectorEyebrow"))
        main.addWidget(self._label(
            f"Flight {entry.flight_identifier}", "inspectorTitle"
        ))
        main.addWidget(self._label(
            f"Sector {entry.sector_name}  ·  {entry.entry_time:%d/%m/%Y}  ·  "
            "SO6 trajectory excerpt", "inspectorSubtitle"
        ))

        duration = max(0, round(entry.duration_seconds))
        minutes, seconds = divmod(duration, 60)
        hours, minutes = divmod(minutes, 60)
        duration_label = (f"{hours}h {minutes:02d}m {seconds:02d}s" if hours
                          else f"{minutes}m {seconds:02d}s")

        summary = QHBoxLayout()
        summary.setSpacing(10)
        for title, value, detail in (
            ("Entry time", entry.entry_time.strftime("%H:%M:%S"), "Detector timestamp"),
            ("End of stay", entry.exit_time.strftime("%H:%M:%S"), "Detector timestamp"),
            ("Duration", duration_label, f"{entry.duration_seconds:.0f} seconds"),
            ("SO6 legs", str(len(trajectory.segments)), "Whole flight"),
        ):
            summary.addWidget(self._stat(title, value, detail), 1)
        main.addLayout(summary)

        in_pos = position_at(trajectory, entry.entry_time)
        out_pos = position_at(trajectory, entry.exit_time)
        in_label = f"FL{in_pos.flight_level:.0f}" if in_pos else "Not available"
        out_label = f"FL{out_pos.flight_level:.0f}" if out_pos else "Not available"
        meta = QFrame()
        meta.setObjectName("inspectorMeta")
        meta_row = QHBoxLayout(meta)
        meta_row.setContentsMargins(14, 7, 14, 7)
        meta_row.setSpacing(22)
        meta_row.addWidget(self._label(f"Entry level: {in_label}", "inspectorMetaText"))
        meta_row.addWidget(self._label(f"Exit level: {out_label}", "inspectorMetaText"))
        meta_row.addStretch()
        main.addWidget(meta)

        reason = QFrame()
        reason.setObjectName("inspectorReason")
        reason_body = QVBoxLayout(reason)
        reason_body.setContentsMargins(14, 9, 14, 9)
        reason_body.setSpacing(3)
        reason_body.addWidget(self._label(
            f"END REASON  ·  {exit_assessment.label}", "inspectorReasonLabel"
        ))
        reason_text = self._label(exit_assessment.description, "inspectorReasonDetail")
        reason_text.setWordWrap(True)
        reason_body.addWidget(reason_text)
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
            end_colour, end_label, end_shape = "#e36236", "Volume exit", "circle"
        else:
            end_colour, end_label, end_shape = "#64748b", "End (unverified)", "square"
        for colour, label, shape in (
            ("#155eef", "Route", "circle"),
            ("#059669", "Entry", "circle"),
            (end_colour, end_label, end_shape),
            ("#7c3aed", "Sector boundary", "circle"),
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

        note = self._label(
            "Markers show SO6-interpolated positions at the detector's timestamps; "
            "they are not recalculated crossings. A square indicates a sector "
            "deactivation or an unverified end of stay. The outline uses entry FL "
            "(vertical boundaries are not visible). Missing SO6 positions are not drawn.",
            "inspectorNote",
        )
        note.setWordWrap(True)
        main.addWidget(note)

        actions = QHBoxLayout()
        actions.addWidget(self._label("Drag to pan  ·  Scroll to zoom", "inspectorHelp"))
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

        fl = round(in_pos.flight_level) if in_pos else 350
        self.map.set_sectors([sector] if sector is not None else [], fl)
        self.map.highlight_sector(entry.sector_name)
        self.map.display_flight_path(trajectory, entry, exit_assessment)
        QTimer.singleShot(0, self.map.fit_to_sectors)
