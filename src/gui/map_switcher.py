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


class _StableMapStack(QStackedWidget):
    """Do not resize Overview's splitter when the OpenGL view is added.

    QStackedWidget normally combines the size hints of *all* its pages. The
    3D widget (in particular its footer) has a different minimum-size hint,
    which can briefly squeeze the sector table during first initialization.
    Keep the established 2D map geometry as the layout reference instead.
    """

    def sizeHint(self):
        map_2d = self.widget(0) if self.count() else None
        return map_2d.sizeHint() if map_2d is not None else super().sizeHint()

    def minimumSizeHint(self):
        map_2d = self.widget(0) if self.count() else None
        return map_2d.minimumSizeHint() if map_2d is not None else super().minimumSizeHint()


# ===================================================================================================
# Class: SectorMapSwitcher
# Description: Holds the 2D map (SectorMapView) and the 3D view (SectorMap3DView) in a stack and
#              offers the 2D | 3D toggle. It exposes the same interface as the 2D map, so the main
#              window keeps calling set_sectors, set_sector_statuses, highlight_sector, ... and both
#              views stay in sync. Any other attribute is looked up on the 2D map.
#
#              After data is loaded and Overview is shown, the 3D view is prepared while
#              the 2D map remains active. This avoids creating the OpenGL widget in the
#              middle of the first 2D -> 3D click. The 2D view also works when 3D isn't available.
#              The 2D map is always kept up to date (the main window reads map_rect, sector_statuses, ... from
#              it and the Entries page uses it for the sector footprint).
#
#              viewport() returns the switcher itself, so overlays such as the sector information
#              card float over whichever view is shown.
# ===================================================================================================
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
        # Optional callable returning the other active sectors (any level) for the 3D view,
        # used when set_sectors is called without context_sectors.
        self.context_provider = None

        # Pre-create the 3D widget shortly after Overview becomes visible.
        # Never change the active page while preparing it.
        self._prewarm_attempted = False
        self._shutting_down = False
        self._prewarm_timer = QTimer(self)
        self._prewarm_timer.setSingleShot(True)
        self._prewarm_timer.setInterval(600)
        self._prewarm_timer.timeout.connect(self._prewarm_3d)

        self.stack = _StableMapStack()
        self.stack.addWidget(map_2d)

        # Qt 6.4+ may destroy and recreate the native main window when its
        # first QOpenGLWidget is attached *after* the window is already visible.
        # This looks like the entire app closes and reopens just after Load.
        # Add an unused OpenGL page now, while MainWindow is being constructed,
        # so Qt chooses an OpenGL-capable window surface before its first show.
        # The real 3D view is still prepared only after data is loaded; this
        # placeholder is never selected, painted, or populated with flight data.
        # Missing Qt OpenGL support must not prevent normal 2D use.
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
        # Persistent notice over both map modes. The map stays usable behind it.
        self.empty_message_label = QLabel(self)
        self.empty_message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_message_label.setStyleSheet(styles.EMPTY_FL_LABEL_QSS)
        self.empty_message_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.empty_message_label.hide()
        # Show attribution above the stacked widgets, not inside the graphics
        # viewport: on macOS Qt can otherwise place the GL/graphics surface on
        # top of the viewport's child label. The link is always visible in 2D.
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
        # The menu gets populated when the 3D view is constructed.
        # Preserve its header space even when hidden in 2D: no horizontal jump.
        self.options_button = QPushButton("Options")
        self.options_button.setObjectName("viewOptions3d")
        self.options_button.setFixedHeight(30)
        options_policy = self.options_button.sizePolicy()
        options_policy.setRetainSizeWhenHidden(True)
        self.options_button.setSizePolicy(options_policy)
        self.options_menu = QMenu(self.options_button)
        # Force a light popup even when macOS/Windows uses a dark appearance.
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
        # Only reached for attributes this class does not define.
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
        """Show the same contextual notice in both 2D and 3D."""
        # SectorMapView also has its own notice for standalone Flight Inspector.
        # The switcher uses this shared overlay to avoid duplicate notices.
        self.map_2d.empty_level_label.hide()
        if message:
            self.empty_message_label.setText(message)
            self.empty_message_label.show()
            self.center_empty_message()
            self.empty_message_label.raise_()
        else:
            self.empty_message_label.hide()

    def shutdown(self) -> None:
        """Stop asynchronous work while the window and GL context are still alive.

        IMPORTANT: The macOS close event is a native Cocoa callback. Removing
        child widgets here can invalidate Qt's active-window bookkeeping *before*
        Qt goes on to hide its QMainWindow. Widget removal is therefore done
        in dispose_after_close(), on the next event-loop turn.
        """
        if self._shutting_down:
            return
        self._shutting_down = True
        self._prewarm_timer.stop()
        self.options_menu.close()
        self.map_2d.shutdown()
        if self.map_3d is not None:
            self.map_3d.shutdown()  # releases scene resources with a current GL context

    def dispose_after_close(self) -> None:
        """Remove OpenGL widgets after QMainWindow has finished its native close.

        This must run from the event loop, not from closeEvent(). Keeping their
        original parent until this point avoids reparenting while Cocoa is
        changing the active window.
        """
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
        # Do nothing on the Files page or before the first sector data arrives.
        # A single delayed attempt keeps loading and the initial 2D paint smooth.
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
        # No popups or cursor change: missing OpenGL must not interrupt 2D use.
        if self._create_3d(report_error=False):
            # Adding a hidden OpenGL page can change the QStackedWidget's
            # geometry *after* Overview's initial 2D Fit has completed.
            # Refit once the layout has settled so the map cannot end up
            # looking at an empty sea tile on its first opening.
            QTimer.singleShot(40, self._restore_2d_fit_after_prewarm)

    def _restore_2d_fit_after_prewarm(self) -> None:
        if self._shutting_down:
            return
        # Do not change the 3D camera if the user has already switched views.
        # The default 2D state should retain the initial Fit behaviour.
        if (
            self.isVisible()
            and self.stack.currentWidget() is self.map_2d
            and self._last_sectors is not None
        ):
            self.map_2d.fit_to_sectors()

    # ------------------------------------------------------------------
    # Mode
    # ------------------------------------------------------------------
    def is_3d(self) -> bool:
        return self.map_3d is not None and self.stack.currentWidget() is self.map_3d

    def current_view(self) -> QWidget:
        return self.stack.currentWidget()

    def is_section_expanded(self) -> bool:
        """True only while the expanded vertical section covers the 3D canvas."""
        return bool(
            self.is_3d()
            and self.map_3d.section_view.expand_button.isChecked()
        )

    def viewport(self) -> QWidget:
        """Area shared by both views (used as parent of floating overlays)."""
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
        except Exception as error:  # missing pyqtgraph / PyOpenGL or no OpenGL driver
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
        # Opening/closing/resizing the section changes the height of the GL
        # canvas without resizing this outer widget. Notify MainWindow so an
        # already-open card becomes compact and scrollable immediately.
        view.canvas.viewport_resized.connect(self.view_changed.emit)
        # The sector card lives above the view-switcher's stack. An expanded
        # vertical profile must cover it, but closing the profile restores it.
        view.section_view.expand_toggled.connect(self.section_expanded_changed.emit)
        view.section_view.close_requested.connect(
            lambda: self.section_expanded_changed.emit(False)
        )
        view.section_view.window_toggled.connect(
            lambda _detached: self.section_expanded_changed.emit(False)
        )
        self.stack.addWidget(view)
        # Keep the actual 3D controls in the menu, so all existing signals,
        # tooltips and checked states continue to work without proxy actions.
        panel_action = QWidgetAction(self.options_menu)
        panel_action.setDefaultWidget(view.options_panel)
        self.options_menu.addAction(panel_action)
        # Camera and section actions need the map immediately after clicking.
        for button in (
            view.section_button, view.top_view_button,
            view.tilted_view_button, view.side_view_button,
        ):
            button.clicked.connect(self.options_menu.close)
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
    def set_sectors(
        self, sectors, flight_level: int, reference_sectors=None,
        context_sectors=None, no_sectors_on_day: bool = False
    ) -> None:
        """Set active sectors and optionally indicate that the selected date has no COS sectors.

        reference_sectors: only used by the 2D map to frame an empty interval.
        context_sectors: other active sectors (any level), only drawn by the 3D view.
        no_sectors_on_day: show the date-level empty-state message on the 2D map.
        """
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
        self.map_2d.empty_level_label.hide()  # shared notice is managed above both views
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

    def set_card_reserved_space(self, pixels: int) -> None:
        """Reserve the same floating-card area in the currently visible map."""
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
