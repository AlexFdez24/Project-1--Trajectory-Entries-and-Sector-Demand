from src.gui import styles
from shiboken6 import delete as delete_qt_object
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from .osm_basemap import OSM_ATTRIBUTION, OSM_ATTRIBUTION_STYLE
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

# ==============================================================================================
# Class: _StableMapStack
# Description: Do not resize Overview's splitter when the OpenGL view is added.
# ==============================================================================================
class _StableMapStack(QStackedWidget):

    def sizeHint(self):
        map_2d = self.widget(0) if self.count() else None
        return map_2d.sizeHint() if map_2d is not None else super().sizeHint()

    def minimumSizeHint(self):
        map_2d = self.widget(0) if self.count() else None
        return map_2d.minimumSizeHint() if map_2d is not None else super().minimumSizeHint()

# ===================================================================================================
# Class: SectorMapSwitcher
# Description: Holds the 2D map (SectorMapView) and the 3D view (SectorMap3DView) in a stack and
#              offers the 2D | 3D toggle.
#
#              After data is loaded and Overview is shown, the 3D view is prepared while
#              the 2D map remains active. This avoids creating the OpenGL widget in the
#              middle of the first 2D -> 3D click. The 2D view also works when 3D isn't available.
#
# Attributes:
#   map_2d                  : Data used by the class.
#   map_3d                  : Data used by the class.
#   _last_sectors           : Data used by the class.
#   _last_statuses          : Data used by the class.
#   _last_selected          : Data used by the class.
#   _last_trajectories      : Data used by the class.
#   _last_entries           : Data used by the class.
#   _overlays_visible       : Data used by the class.
#   _playback_interval_ms   : Data used by the class.
#   _card_reserved_px       : Data used by the class.
#   context_provider        : Data used by the class.
#   _prewarm_attempted      : Data used by the class.
#   _shutting_down          : Data used by the class.
#   _prewarm_timer          : Data used by the class.
#   stack                   : Data used by the class.
#   _gl_surface_anchor      : Data used by the class.
#   empty_message_label     : Data used by the class.
#   osm_attribution_2d      : Data used by the class.
#   mode_switch             : Data used by the class.
#   button_2d               : Data used by the class.
#   button_3d               : Data used by the class.
#   options_button          : Data used by the class.
#   options_menu            : Data used by the class.
# ==============================================================================================
class SectorMapSwitcher(QWidget):
    sector_clicked = Signal(str)
    view_changed = Signal()
    section_expanded_changed = Signal(bool)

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
        self._card_reserved_px = 0
        self.context_provider = None

        self._prewarm_attempted = False
        self._shutting_down = False
        self._prewarm_timer = QTimer(self)
        self._prewarm_timer.setSingleShot(True)
        self._prewarm_timer.setInterval(600)
        self._prewarm_timer.timeout.connect(self._prewarm_3d)

        self.stack = _StableMapStack()
        self.stack.addWidget(map_2d)

        self._gl_surface_anchor = None
        try:
            from PySide6.QtOpenGLWidgets import QOpenGLWidget
        except ImportError:
            pass
        else:
            self._gl_surface_anchor = QOpenGLWidget()
            self._gl_surface_anchor.setObjectName("glSurfaceAnchor")
            self.stack.addWidget(self._gl_surface_anchor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.empty_message_label = QLabel(self)
        self.empty_message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_message_label.setStyleSheet(styles.EMPTY_FL_LABEL_QSS)
        self.empty_message_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.empty_message_label.hide()
        if hasattr(map_2d, "osm_attribution"):
            map_2d.osm_attribution.hide()
        self.osm_attribution_2d = QLabel(OSM_ATTRIBUTION, self)
        self.osm_attribution_2d.setTextFormat(Qt.TextFormat.RichText)
        self.osm_attribution_2d.setOpenExternalLinks(True)
        self.osm_attribution_2d.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.osm_attribution_2d.setStyleSheet(OSM_ATTRIBUTION_STYLE)
        self.osm_attribution_2d.adjustSize()
        self.position_osm_attribution()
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
        self.button_2d.clicked.connect(self.show_2d)
        self.button_3d.clicked.connect(self.show_3d)
        self.options_button = QPushButton("Options")
        self.options_button.setObjectName("viewOptions3d")
        self.options_button.setFixedHeight(30)
        options_policy = self.options_button.sizePolicy()
        options_policy.setRetainSizeWhenHidden(True)
        self.options_button.setSizePolicy(options_policy)
        self.options_menu = QMenu(self.options_button)
        self.options_menu.setObjectName("viewOptionsMenu")
        self.options_menu.setStyleSheet(
            styles.OPTIONS_MENU_QSS
        )
        self.options_button.setMenu(self.options_menu)
        switch_layout.addSpacing(6)
        switch_layout.addWidget(self.options_button)
        self.options_button.hide()
        self.mode_switch.setStyleSheet(
            styles.VIEW_MODE_SWITCH_QSS
        )

    def __getattr__(self, name: str):
        if name.startswith("_") or name in ("map_2d", "map_3d", "stack"):
            raise AttributeError(name)
        return getattr(self.map_2d, name)

    def position_osm_attribution(self) -> None:
        label = self.osm_attribution_2d
        label.adjustSize()
        right = min(self._card_reserved_px, max(0, self.width() - label.width() - 16))
        label.move(max(8, self.width() - label.width() - 8 - right),
                   max(8, self.height() - label.height() - 8))
        label.raise_()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._schedule_prewarm()
        self.center_empty_message()
        self.position_osm_attribution()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.center_empty_message()
        self.position_osm_attribution()

    def center_empty_message(self) -> None:
        label = self.empty_message_label
        if label.isHidden():
            return
        label.adjustSize()
        label.move(
            max(0, (self.width() - label.width()) // 2),
            max(0, (self.height() - label.height()) // 2),
        )

    def set_empty_message(self, message: str | None) -> None:
        self.map_2d.empty_level_label.hide()
        if message:
            self.empty_message_label.setText(message)
            self.empty_message_label.show()
            self.center_empty_message()
            self.empty_message_label.raise_()
        else:
            self.empty_message_label.hide()

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self._prewarm_timer.stop()
        self.options_menu.close()
        self.map_2d.shutdown()
        if self.map_3d is not None:
            self.map_3d.shutdown()

    def dispose_after_close(self) -> None:
        if not self._shutting_down:
            self.shutdown()
        if self.map_3d is not None:
            view = self.map_3d
            self.stack.setCurrentWidget(self.map_2d)
            self.options_menu.clear()
            self.stack.removeWidget(view)
            self.map_3d = None
            delete_qt_object(view)
        if self._gl_surface_anchor is not None:
            anchor = self._gl_surface_anchor
            self.stack.removeWidget(anchor)
            self._gl_surface_anchor = None
            delete_qt_object(anchor)

    def _schedule_prewarm(self) -> None:
        if self._shutting_down:
            return
        if (
            self.isVisible()
            and self._last_sectors is not None
            and self.map_3d is None
            and not self._prewarm_attempted
        ):
            self._prewarm_timer.start()

    def _prewarm_3d(self) -> None:
        if self._shutting_down or not self.isVisible() or self.map_3d is not None or self._prewarm_attempted:
            return
        self._prewarm_attempted = True
        if self._create_3d(report_error=False):
            QTimer.singleShot(40, self._restore_2d_fit_after_prewarm)

    def _restore_2d_fit_after_prewarm(self) -> None:
        if self._shutting_down:
            return
        if (
            self.isVisible()
            and self.stack.currentWidget() is self.map_2d
            and self._last_sectors is not None
        ):
            self.map_2d.fit_to_sectors()

    def is_3d(self) -> bool:
        return self.map_3d is not None and self.stack.currentWidget() is self.map_3d

    def current_view(self) -> QWidget:
        return self.stack.currentWidget()

    def is_section_expanded(self) -> bool:
        return bool(
            self.is_3d()
            and self.map_3d.section_view.expand_button.isChecked()
        )

    def viewport(self) -> QWidget:
        return self

    def show_2d(self) -> None:
        self.options_menu.close()
        self.options_button.hide()
        self.stack.setCurrentWidget(self.map_2d)
        self.button_2d.setChecked(True)
        self.section_expanded_changed.emit(False)
        if self.map_3d is not None:
            self.map_3d.set_card_reserved_space(0)
        self.map_2d.set_card_reserved_space(self._card_reserved_px)
        self.osm_attribution_2d.show()
        self.position_osm_attribution()
        self.view_changed.emit()

    def show_3d(self) -> None:
        self._prewarm_timer.stop()
        if self.map_3d is None and not self._create_3d():
            self.button_2d.setChecked(True)
            return
        self.stack.setCurrentWidget(self.map_3d)
        self.button_3d.setChecked(True)
        self.section_expanded_changed.emit(self.is_section_expanded())
        self.options_button.show()
        self.map_2d.set_card_reserved_space(0)
        self.map_3d.set_card_reserved_space(self._card_reserved_px)
        self.osm_attribution_2d.hide()
        self.view_changed.emit()

    def _create_3d(self, *, report_error: bool = True) -> bool:
        error_message = None
        if report_error:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            from .gui_3d import SectorMap3DView

            view = SectorMap3DView()
        except Exception as error:
            error_message = str(error)
        finally:
            if report_error:
                QApplication.restoreOverrideCursor()
        if error_message is not None:
            if report_error:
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
        view.canvas.viewport_resized.connect(self.view_changed.emit)
        view.section_view.expand_toggled.connect(self.section_expanded_changed.emit)
        view.section_view.close_requested.connect(
            lambda: self.section_expanded_changed.emit(False)
        )
        view.section_view.window_toggled.connect(
            lambda _detached: self.section_expanded_changed.emit(False)
        )
        self.stack.addWidget(view)
        panel_action = QWidgetAction(self.options_menu)
        panel_action.setDefaultWidget(view.options_panel)
        self.options_menu.addAction(panel_action)
        for button in (
            view.section_button, view.top_view_button,
            view.tilted_view_button, view.side_view_button,
        ):
            button.clicked.connect(self.options_menu.close)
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

    def set_sectors(
        self, sectors, flight_level: int, reference_sectors=None,
        context_sectors=None, no_sectors_on_day: bool = False
    ) -> None:
        sectors = list(sectors)
        if context_sectors is None and self.context_provider is not None:
            try:
                context_sectors = self.context_provider()
            except Exception:
                context_sectors = None
        self._last_sectors = (sectors, flight_level, list(context_sectors or []))
        self._schedule_prewarm()
        self._last_statuses = {}
        self._last_selected = None
        self._overlays_visible = True
        self.map_2d.set_sectors(
            sectors, flight_level, reference_sectors,
            no_sectors_on_day=no_sectors_on_day,
        )
        self.map_2d.empty_level_label.hide()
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
        self._playback_interval_ms = interval_ms
        if self.map_3d is not None:
            self.map_3d.set_playback(interval_ms)

    def set_card_reserved_space(self, pixels: int) -> None:
        self._card_reserved_px = max(0, int(pixels))
        self.position_osm_attribution()
        if self.is_3d():
            self.map_2d.set_card_reserved_space(0)
            self.map_3d.set_card_reserved_space(self._card_reserved_px)
        else:
            if self.map_3d is not None:
                self.map_3d.set_card_reserved_space(0)
            self.map_2d.set_card_reserved_space(self._card_reserved_px)

    def fit_to_sectors(self) -> None:
        self.current_view().fit_to_sectors()

    def zoom_in(self) -> None:
        self.current_view().zoom_in()

    def zoom_out(self) -> None:
        self.current_view().zoom_out()