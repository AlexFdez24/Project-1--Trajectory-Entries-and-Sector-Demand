from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# ===================================================================================================
# Class: SectorMapSwitcher
# Description: Holds the 2D map (SectorMapView) and the 3D view (SectorMap3DView) in a stack and
#              offers the 2D | 3D toggle. It exposes the same interface as the 2D map, so the main
#              window keeps calling set_sectors, set_sector_statuses, highlight_sector, ... and both
#              views stay in sync. Any other attribute is looked up on the 2D map.
#
#              The 3D view is created the first time it is opened: OpenGL (pyqtgraph + PyOpenGL)
#              is only needed then, and if it is missing the 2D map keeps working. The 2D map is
#              always kept up to date (the main window reads map_rect, sector_statuses, ... from
#              it and the Entries page uses it for the sector footprint).
#
#              viewport() returns the switcher itself, so overlays such as the sector information
#              card float over whichever view is shown.
# ===================================================================================================
class SectorMapSwitcher(QWidget):
    sector_clicked = Signal(str)
    view_changed = Signal()

    def __init__(self, map_2d: QWidget, parent=None) -> None:
        super().__init__(parent)
        self.map_2d = map_2d
        self.map_3d = None
        self._last_sectors: tuple | None = None
        self._last_statuses: dict[str, str] = {}
        self._last_selected: str | None = None
        self._last_trajectories: list | None = None
        self._last_entries: tuple | None = None
        self._overlays_visible = True
        self._playback_interval_ms = 0
        # Optional callable returning the other active sectors (any level) for the 3D view,
        # used when set_sectors is called without context_sectors.
        self.context_provider = None

        self.stack = QStackedWidget()
        self.stack.addWidget(map_2d)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        map_2d.sector_clicked.connect(self.sector_clicked.emit)
        map_2d.view_changed.connect(self.view_changed.emit)

        self.mode_switch = QWidget()
        switch_layout = QHBoxLayout(self.mode_switch)
        switch_layout.setContentsMargins(0, 0, 0, 0)
        switch_layout.setSpacing(0)
        self.button_2d = QPushButton("2D")
        self.button_3d = QPushButton("3D")
        group = QButtonGroup(self.mode_switch)
        group.setExclusive(True)
        for name, button in (("viewMode2d", self.button_2d), ("viewMode3d", self.button_3d)):
            button.setObjectName(name)
            button.setCheckable(True)
            button.setFixedHeight(30)
            group.addButton(button)
            switch_layout.addWidget(button)
        self.button_2d.setChecked(True)
        self.button_2d.setToolTip("Flat map at the selected flight level")
        self.button_3d.setToolTip("3D view of the sector volumes and the traffic")
        self.button_2d.clicked.connect(self.show_2d)
        self.button_3d.clicked.connect(self.show_3d)
        self.mode_switch.setStyleSheet(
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
            """
        )

    def __getattr__(self, name: str):
        # Only reached for attributes this class does not define.
        if name.startswith("_") or name in ("map_2d", "map_3d", "stack"):
            raise AttributeError(name)
        return getattr(self.map_2d, name)

    # ------------------------------------------------------------------
    # Mode
    # ------------------------------------------------------------------
    def is_3d(self) -> bool:
        return self.map_3d is not None and self.stack.currentWidget() is self.map_3d

    def current_view(self) -> QWidget:
        return self.stack.currentWidget()

    def viewport(self) -> QWidget:
        """Area shared by both views (used as parent of floating overlays)."""
        return self

    def show_2d(self) -> None:
        self.stack.setCurrentWidget(self.map_2d)
        self.button_2d.setChecked(True)
        self.view_changed.emit()

    def show_3d(self) -> None:
        if self.map_3d is None and not self._create_3d():
            self.button_2d.setChecked(True)
            return
        self.stack.setCurrentWidget(self.map_3d)
        self.button_3d.setChecked(True)
        self.view_changed.emit()

    def _create_3d(self) -> bool:
        error_message = None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            from src.gui_3d import SectorMap3DView

            view = SectorMap3DView()
        except Exception as error:  # missing pyqtgraph / PyOpenGL or no OpenGL driver
            error_message = str(error)
        finally:
            QApplication.restoreOverrideCursor()
        if error_message is not None:
            QMessageBox.warning(
                self,
                "3D view",
                "The 3D view could not be started:\n\n"
                f"{error_message}\n\n"
                "It needs the packages in requirements.txt (pyqtgraph, PyOpenGL) and OpenGL 2.1+.",
            )
            return False
        self.map_3d = view
        view.sector_clicked.connect(self.sector_clicked.emit)
        self.stack.addWidget(view)
        # Replay the current state into the new view.
        if self._last_trajectories is not None:
            view.set_trajectories(self._last_trajectories)
        if self._last_sectors is not None:
            view.set_sectors(*self._last_sectors)
        view.set_sector_overlays_visible(self._overlays_visible)
        view.set_playback(self._playback_interval_ms)
        view.set_sector_statuses(self._last_statuses)
        view.highlight_sector(self._last_selected)
        if self._last_entries is not None:
            view.show_entries(*self._last_entries)
        return True

    # ------------------------------------------------------------------
    # Interface shared by both views
    # ------------------------------------------------------------------
    def set_sectors(self, sectors, flight_level: int, reference_sectors=None, context_sectors=None) -> None:
        """reference_sectors: only used by the 2D map to frame an empty interval.
        context_sectors: other active sectors (any level), only drawn by the 3D view."""
        sectors = list(sectors)
        if context_sectors is None and self.context_provider is not None:
            try:
                context_sectors = self.context_provider()
            except Exception:
                context_sectors = None
        self._last_sectors = (sectors, flight_level, list(context_sectors or []))
        self._last_statuses = {}
        self._last_selected = None
        self._overlays_visible = True
        self.map_2d.set_sectors(sectors, flight_level, reference_sectors)
        if self.map_3d is not None:
            self.map_3d.set_sectors(*self._last_sectors)
            self.map_3d.set_sector_overlays_visible(True)

    def set_sector_statuses(self, statuses: dict[str, str]) -> None:
        self._last_statuses = dict(statuses)
        self.map_2d.set_sector_statuses(statuses)
        if self.map_3d is not None:
            self.map_3d.set_sector_statuses(statuses)

    def highlight_sector(self, sector_name: str | None) -> None:
        self._last_selected = sector_name
        self.map_2d.highlight_sector(sector_name)
        if self.map_3d is not None:
            self.map_3d.highlight_sector(sector_name)

    def set_sector_overlays_visible(self, visible: bool) -> None:
        self._overlays_visible = visible
        self.map_2d.set_sector_overlays_visible(visible)
        if self.map_3d is not None:
            self.map_3d.set_sector_overlays_visible(visible)

    def set_trajectories(self, trajectories) -> None:
        self._last_trajectories = trajectories
        if self.map_3d is not None:
            self.map_3d.set_trajectories(trajectories)

    def show_entries(self, sector_name, entries, start: datetime, end: datetime) -> None:
        self._last_entries = (sector_name, list(entries), start, end)
        if self.map_3d is not None:
            self.map_3d.show_entries(*self._last_entries)

    def set_playback(self, interval_ms: int) -> None:
        """Playback period in ms (0 = stopped): the 3D view animates the aircraft meanwhile."""
        self._playback_interval_ms = interval_ms
        if self.map_3d is not None:
            self.map_3d.set_playback(interval_ms)

    def fit_to_sectors(self) -> None:
        self.current_view().fit_to_sectors()

    def zoom_in(self) -> None:
        self.current_view().zoom_in()

    def zoom_out(self) -> None:
        self.current_view().zoom_out()
