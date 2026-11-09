"""Centralized Qt styles and visual palettes for PGTA P1.

Change QSS here rather than inside widgets. The 2D/3D/section
renderers still perform their drawing and layout locally.
"""

from dataclasses import dataclass


# Section-profile drawing palette
SECTION_COLOR = "#ea580c"
AXIS_COLOR = "#64748b"
GRID_COLOR = "#e2e8f0"
BACKGROUND = "#ffffff"


EMPTY_FL_LABEL_QSS = (
    "QLabel {"
            " background-color: rgba(255, 255, 255, 220);"
            " color: #334155;"
            " border: 1px solid rgba(100, 116, 139, 150);"
            " border-radius: 6px;"
            " padding: 7px 12px;"
            " font-size: 11px;"
            " font-weight: 600;"
            "}"
)

def utilization_bar_qss(color: str) -> str:
    return (
        "QProgressBar { background: #e9edf2; border: none; border-radius: 4px; }"
            f"QProgressBar::chunk {{ background: {color}; border-radius: 4px; }}"
    )

# Standard dialogs must use a light surface even when macOS is in Dark Mode.
# This is applied locally so the application's existing styles remain unchanged.
MESSAGE_DIALOG_QSS = """
    QMessageBox {
        background-color: #f4f7fb;
        color: #17283c;
    }
    QMessageBox QLabel {
        background-color: transparent;
        color: #17283c;
        font-size: 13px;
    }
    QMessageBox QPushButton {
        background-color: #ffffff;
        color: #17283c;
        border: 1px solid #cbd5e1;
        border-radius: 6px;
        padding: 7px 18px;
        min-width: 72px;
        min-height: 22px;
        font-size: 13px;
    }
    QMessageBox QPushButton:hover {
        background-color: #eaf2fc;
        border-color: #94b8e8;
    }
    QMessageBox QPushButton:pressed {
        background-color: #dbeafe;
    }
"""

FILE_DIALOG_QSS = """
    QFileDialog {
        background-color: #f4f7fb;
        color: #17283c;
    }
    QFileDialog QLabel, QFileDialog QCheckBox {
        color: #17283c;
        background-color: transparent;
    }
    QFileDialog QLineEdit, QFileDialog QComboBox,
    QFileDialog QTreeView, QFileDialog QListView {
        background-color: #ffffff;
        color: #17283c;
        border: 1px solid #cbd5e1;
        selection-background-color: #dbeafe;
        selection-color: #17283c;
    }
    QFileDialog QHeaderView::section {
        background-color: #e9f0f9;
        color: #17283c;
        border: 1px solid #d6e1ed;
        padding: 4px;
    }
    QFileDialog QPushButton, QFileDialog QToolButton {
        background-color: #ffffff;
        color: #17283c;
        border: 1px solid #cbd5e1;
        border-radius: 5px;
        padding: 5px 10px;
    }
    QFileDialog QPushButton:hover, QFileDialog QToolButton:hover {
        background-color: #eaf2fc;
    }
"""

ENTRY_HELP_DIALOG_QSS = (
    """
            QDialog#entryActionHelpDialog {
                background: #f4f7fb;
            }
            QLabel#actionHelpIcon {
                color: #174ea6;
                background: #e5efff;
                border: 1px solid #c9dcf8;
                border-radius: 13px;
                font-size: 16px;
                font-weight: 700;
            }
            QLabel#actionHelpTitle {
                color: #17283c;
                font-size: 18px;
                font-weight: 700;
            }
            QLabel#actionHelpBody {
                color: #243b53;
                font-size: 13px;
            }
            QPushButton#actionHelpClose {
                color: #ffffff;
                background: #2563eb;
                border: none;
                border-radius: 7px;
                padding: 8px 20px;
                font-weight: 600;
                min-width: 75px;
            }
            QPushButton#actionHelpClose:hover {
                background: #1d4ed8;
            }
        """
)

MAIN_WINDOW_QSS = (
    """
            QMainWindow {
                background: #f4f5f7;
            }
            QWidget {
                color: #111111;
                font-size: 13px;
            }
            QLabel#title {
                font-size: 28px;
                font-weight: 700;
            }
            QLabel#subtitle,
            QLabel#description,
            QLabel#hint,
            QLabel#status,
            QLabel#fileDescription {
                color: #5e6670;
            }
            QLabel#pageTitle {
                font-size: 21px;
                font-weight: 700;
            }
            QLabel#sectionTitle,
            QLabel#selectedSector {
                font-size: 16px;
                font-weight: 700;
            }
            QFrame#sectorCard {
                background-color: #ffffff;
                border: 1px solid #dfe5ec;
                border-radius: 13px;
            }
            QLabel#sectorCardEyebrow {
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1px;
                color: #718096;
            }
            QLabel#sectorCardName {
                font-size: 17px;
                font-weight: 700;
                color: #172435;
            }
            QLabel#sectorCardLevel {
                font-size: 11px;
                font-weight: 700;
                color: #174ea6;
                background: #e7f0fb;
                border-radius: 6px;
                padding: 5px 9px;
            }
            QLabel#sectorCardCaption {
                font-size: 11px;
                color: #718096;
            }
            QLabel#sectorCardChartTitle {
                font-size: 12px;
                font-weight: 700;
                color: #263648;
                padding-top: 0px;
                padding-bottom: 0px;
            }
            QLabel#sectorCardPeak {
                font-size: 11px;
                font-weight: 600;
                color: #2563eb;
                padding-top: 3px;
            }
            QLabel#sectorCardMetric {
                font-size: 21px;
                font-weight: 700;
                color: #172435;
            }
            QLabel#sectorCardUtilTitle,
            QLabel#sectorCardUtilValue {
                font-size: 12px;
                font-weight: 600;
                color: #263648;
            }
            QFrame#sectorCardRule {
                background: #e8edf3;
                border: none;
            }
            QPushButton#sectorCardClose {
                background: transparent;
                border: none;
                color: #677586;
                border-radius: 5px;
                font-size: 22px;
                padding: 0px;
            }
            QPushButton#sectorCardClose:hover {
                color: #172435;
                background: #f1f5f9;
            }
            QPushButton#sectorCardDetails {
                background: transparent;
                border: none;
                color: #174ea6;
                border-radius: 5px;
                font-size: 11px;
                font-weight: 700;
                padding: 4px 3px;
                text-align: left;
            }
            QPushButton#sectorCardDetails:hover {
                background: #edf4ff;
            }
            QLabel#fileType {
                font-weight: 700;
                min-width: 65px;
            }
            QLabel#fileProgress {
                color: #4d5966;
                font-weight: 600;
            }
            QLabel#requiredTag,
            QLabel#optionalTag {
                border-radius: 9px;
                padding: 3px 8px;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#requiredTag {
                color: #205493;
                background: #e8f0fb;
            }
            QLabel#optionalTag {
                color: #5f6368;
                background: #eceff1;
            }
            QLabel#acceptedTag {
                color: #18794e;
                background: #dff3e7;
            }
            QLabel#loadProgressLabel {
                color: #5e6670;
                font-size: 12px;
                font-weight: 600;
            }
            QProgressBar#loadProgressBar {
                color: #111111;
                background: #e9edf2;
                border: 1px solid #d3d9e0;
                border-radius: 8px;
                text-align: center;
                font-size: 11px;
                font-weight: 700;
            }
            QProgressBar#loadProgressBar::chunk {
                background: #2563eb;
                border-radius: 7px;
            }
            QProgressBar#entryProgressBar {
                color: #174c80;
                background: #edf4fc;
                border: 1px solid #d3dce7;
                border-radius: 8px;
                text-align: center;
                font-size: 11px;
                font-weight: 700;
            }
            QProgressBar#entryProgressBar::chunk {
                background: #93c5fd;
                border-radius: 7px;
            }
            QLabel#timeLabel {
                font-size: 15px;
                font-weight: 700;
                min-width: 48px;
            }
            QLabel#configurationChangesLabel {
                color: #243b53;
                font-size: 13px;
                font-weight: 600;
            }
            QFrame#exportGroup {
                background: #ffffff;
                border: 1px solid #dbe4ef;
                border-radius: 10px;
            }
            QLabel#exportParameters {
                color: #405a77;
                background: #eaf2fc;
                border: 1px solid #d9e5f5;
                border-radius: 7px;
                padding: 11px 12px;
                font-size: 12px;
            }
            QLabel#exportGroupTitle {
                color: #17283c;
                font-size: 16px;
                font-weight: 700;
            }
            QLabel#exportGroupDescription,
            QLabel#exportActionDescription {
                color: #60748c;
                font-size: 12px;
            }
            QLabel#exportActionTitle {
                color: #17283c;
                font-size: 13px;
                font-weight: 700;
            }
            QFrame#topNav,
            QFrame#panel,
            QFrame#controls,
            QFrame#mapPanel {
                background: white;
                border: 1px solid #d9dde2;
                border-radius: 7px;
            }
            QPushButton#navButton {
                color: #111111;
                background: transparent;
                border: none;
                border-radius: 5px;
                padding: 9px 18px;
                font-weight: 600;
            }
            QPushButton#navButton:checked {
                background: #e8eef8;
                color: #174ea6;
            }
            QPushButton {
                color: #111111;
                background: #f8f9fa;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 7px 12px;
            }
            QPushButton:hover {
                background: #eef0f2;
            }
            QPushButton#primaryButton {
                color: white;
                background: #2563eb;
                border: none;
                padding: 10px 22px;
                font-weight: 600;
            }
            QPushButton#primaryButton:hover {
                background: #1d4ed8;
            }
            QPushButton#playButton {
                color: white;
                background: #2563eb;
                border: none;
                padding: 7px 15px;
                font-weight: 600;
            }
            QPushButton#playButton:hover {
                background: #1d4ed8;
            }
            QPushButton#playButton:disabled {
                background: #aeb8ca;
                color: #ffffff;
            }
            QPushButton#entryInfoButton {
                color: #174ea6;
                background: #eaf2ff;
                border: 1px solid #b8d0ee;
                border-radius: 14px;
                padding: 0;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton#entryInfoButton:hover {
                background: #d8e9ff;
                border-color: #8db5e8;
            }
            QPushButton#browseButton {
                min-width: 80px;
            }
            QPushButton#mapButton {
                padding: 5px 10px;
                min-width: 45px;
            }
            QPushButton#zoomButton {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 0;
                font-size: 18px;
                font-weight: 600;
            }
            QPushButton#zoomButton:hover {
                background: #eef2f5;
            }
            QLabel#mapLevelTag {
                color: #174ea6;
                background: #e7f0fb;
                border-radius: 8px;
                padding: 4px 9px;
                font-weight: 700;
            }
            QLabel#activeLegend {
                color: #8db7d6;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#selectedLegend {
                /* Blue represents sectors using less than 80% of capacity. */
                color: #2563eb;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#warningLegend {
                color: #e67e00;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#overloadedLegend {
                color: #b91c1c;
                font-size: 11px;
                font-weight: 600;
            }
            QGraphicsView#sectorMapView {
                background: #b8c8b0;
                border: 1px solid #d4dae1;
                border-radius: 6px;
            }
            QLineEdit,
            QComboBox,
            QDateEdit,
            QSpinBox {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 7px;
            }
            QComboBox {
                padding-right: 30px;
            }
            QComboBox QAbstractItemView {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                selection-background-color: #e8eef8;
                selection-color: #111111;
                outline: 0;
                padding: 4px;
            }
            QComboBox QAbstractItemView::item {
                min-height: 28px;
                padding: 4px 8px;
            }
            QLineEdit:read-only {
                background: #fafafa;
            }
            QSplitter::handle {
                background: #eef1f5;
            }
            QSplitter::handle:hover {
                background: #cbd5e1;
            }
            QTableWidget {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                gridline-color: #edf0f2;
                selection-background-color: #e8eef8;
            }
            QTableWidget::item {
                background: white;
            }
            QTableWidget::item:selected {
                background: #e8eef8;
            }
            QHeaderView::section {
                color: #111111;
                background: #f1f3f5;
                border: none;
                border-bottom: 1px solid #d9dde2;
                padding: 7px;
                font-weight: 600;
            }
            QLabel#mapPlaceholder {
                color: #6b7280;
                background: #eef1f3;
                border: 1px dashed #c1c7cd;
                border-radius: 6px;
                font-size: 15px;
            }
            QSlider::groove:horizontal {
                height: 5px;
                background: #d7dce1;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 15px;
                margin: -5px 0;
                background: #4b5563;
                border-radius: 7px;
            }
            """
)

THREED_OPTIONS_PANEL_QSS = (
    """
            QWidget#viewOptionsPanel {
                background-color: #ffffff;
                color: #1f2937;
            }
            QWidget#viewOptionsPanel QLabel,
            QWidget#viewOptionsPanel QCheckBox {
                color: #1f2937;
                background-color: transparent;
            }
            QWidget#viewOptionsPanel QLabel#hint {
                color: #64748b;
            }
            QWidget#viewOptionsPanel QSpinBox {
                color: #1f2937;
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 4px 6px;
            }
            QWidget#viewOptionsPanel QPushButton#mapButton {
                color: #1f2937;
                background-color: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 5px 10px;
            }
            QWidget#viewOptionsPanel QPushButton#mapButton:hover {
                background-color: #eff6ff;
            }
            QWidget#viewOptionsPanel QPushButton#mapButton:pressed {
                background-color: #dbeafe;
            }
            """
)

OPTIONS_GROUP_TITLE_QSS = (
    "font-weight: 600; color: #334155;"
)

SECTION_BUTTON_CHECKED_QSS = (
    f"QPushButton#mapButton:checked {{ background: #ffedd5; color: #9a3412;"
            f" border: 1px solid {SECTION_COLOR}; }}"
)

SECTION_FOOTER_HINT_QSS = (
    f"color: {SECTION_COLOR}; font-weight: 700;"
)

# 3D sector rendering palette
@dataclass(frozen=True)
class _Style:
    fill: str
    fill_alpha: float
    edge: str
    edge_alpha: float
    edge_width: float
    text: str


# Same palette as the 2D map: blue = active, orange = 80-100 % capacity, red = overloaded.
STATUS_STYLES = {
    None: _Style("#8db7d6", 0.22, "#365b78", 0.80, 1.1, "#17324a"),
    "warning": _Style("#f59e0b", 0.26, "#b45309", 0.85, 1.2, "#9a4a00"),
    "overloaded": _Style("#dc2626", 0.28, "#991b1b", 0.90, 1.2, "#991b1b"),
}
SELECTED_STYLES = {
    None: _Style("#6fa9d2", 0.34, "#2563eb", 1.0, 2.6, "#063f78"),
    "warning": _Style("#f59e0b", 0.36, "#ea8a00", 1.0, 2.6, "#9a4a00"),
    "overloaded": _Style("#dc2626", 0.38, "#b91c1c", 1.0, 2.6, "#991b1b"),
}
CONTEXT_STYLE = _Style("#94a3b8", 0.06, "#64748b", 0.32, 1.0, "#475569")
# While a sector is selected the other coloured sectors fade, keeping their status colour.
UNSELECTED_FADE = 0.55

LEVEL_PLANE_COLOR = "#0284c7"
FOOTPRINT_COLOR = "#1e3a5f"
GRATICULE_COLOR = "#64748b"
TRAFFIC_COLOR = "#1f2937"
TRAIL_COLOR = "#475569"
FLIGHT_PATH_COLOR = "#475569"
FLIGHT_INSIDE_COLOR = "#7c3aed"
ENTRY_COLOR = "#16a34a"
EXIT_COLOR = "#dc2626"

BACKGROUND_COLOR = "#e9eef3"
GROUND_COLOR = "#dfe5da"
def hotspot_marker_qss(colour: str, shape: str) -> str:
    return (
        f"background-color: {colour}; border: 1px solid #ffffff; "
            f"border-radius: {5 if shape == 'circle' else 1}px;"
    )

HOTSPOT_DIALOG_QSS = """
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

FLIGHT_INSPECTOR_DIALOG_QSS = """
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

OPTIONS_MENU_QSS = (
    """
            QMenu#viewOptionsMenu {
                background-color: #ffffff;
                color: #1f2937;
                border: 1px solid #cbd5e1;
                padding: 0px;
            }
            """
)

VIEW_MODE_SWITCH_QSS = (
    """
            QPushButton#viewMode2d, QPushButton#viewMode3d {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                padding: 4px 14px;
                font-weight: 600;
            }
            QPushButton#viewMode2d {
                border-top-left-radius: 5px;
                border-bottom-left-radius: 5px;
                border-top-right-radius: 0;
                border-bottom-right-radius: 0;
            }
            QPushButton#viewMode3d {
                border-left: none;
                border-top-right-radius: 5px;
                border-bottom-right-radius: 5px;
                border-top-left-radius: 0;
                border-bottom-left-radius: 0;
            }
            QPushButton#viewMode2d:checked, QPushButton#viewMode3d:checked {
                color: #174ea6;
                background: #e8eef8;
            }
            QPushButton#viewOptions3d {
                color: #174ea6;
                background: white;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 4px 9px;
                font-weight: 600;
            }
            QPushButton#viewOptions3d:pressed {
                background: #e8eef8;
            }
            """
)

SECTION_PANEL_QSS = (
    "QFrame#sectionPanel { background: white; }"
)

SECTION_TITLE_QSS = (
    f"font-weight: 700; color: {SECTION_COLOR};"
)

SECTION_WINDOW_QSS = (
    "background: white;"
)

