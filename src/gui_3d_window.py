from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QPushButton

from src.gui import MainWindow
from src.map_switcher import SectorMapSwitcher

# ===================================================================================================
# Module: gui_3d_window
# Description: Main window with the 3D view, built on top of the project's MainWindow WITHOUT
#              modifying src/gui.py. MainWindow is created exactly as in main.py; afterwards its
#              2D map is placed inside a SectorMapSwitcher (2D | 3D toggle) and the few events the
#              3D view needs are forwarded by overriding methods and calling the original ones:
#
#                - load_data              -> trajectories for the traffic layer
#                - update_selected_sector -> time window and entries of the selected sector
#                - toggle/stop_playback   -> smooth aircraft animation while playing
#
#              Everything else (tables, card, colours, exports, analysis dialogs, ...) is the
#              original code, which keeps calling self.sector_map; the switcher offers the same
#              interface as the 2D map and forwards every call to it.
#
#              Run it with:  python main_3d.py      (python main.py is unchanged and 2D only)
# ===================================================================================================


class MainWindow3D(MainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._install_map_switcher()

    # ------------------------------------------------------------------
    # Installation of the 2D | 3D switcher in place of the 2D map
    # ------------------------------------------------------------------
    def _install_map_switcher(self) -> None:
        map_2d = self.sector_map
        map_layout = map_2d.parentWidget().layout()
        index = map_layout.indexOf(map_2d)
        stretch = map_layout.stretch(index)
        map_layout.removeWidget(map_2d)

        switcher = SectorMapSwitcher(map_2d)
        switcher.context_provider = self._active_sectors_any_level
        map_layout.insertWidget(index, switcher, stretch)

        # Clicks and view changes now come from the switcher (2D or 3D view), once.
        map_2d.sector_clicked.disconnect(self.show_sector_card_from_map)
        map_2d.view_changed.disconnect(self.schedule_sector_card_position)
        switcher.sector_clicked.connect(self.show_sector_card_from_map)
        switcher.view_changed.connect(self.schedule_sector_card_position)

        # The information card floats over whichever view is shown.
        map_2d.viewport().removeEventFilter(self)
        self.sector_card.setParent(switcher)
        switcher.installEventFilter(self)

        # Zoom / Fit act on the view currently shown, and the toggle goes after the FL tag.
        header = self._map_header_layout(map_layout)
        if header is not None:
            for button in self._header_buttons(header):
                action = {"−": switcher.zoom_out, "+": switcher.zoom_in, "Fit": switcher.fit_to_sectors}.get(button.text())
                if action is not None:
                    button.clicked.disconnect()
                    button.clicked.connect(action)
            position = header.indexOf(self.map_level_label)
            header.insertSpacing(position + 1, 12)
            header.insertWidget(position + 2, switcher.mode_switch)

        self.sector_map = switcher

    @staticmethod
    def _map_header_layout(map_layout) -> QHBoxLayout | None:
        for i in range(map_layout.count()):
            layout = map_layout.itemAt(i).layout()
            if isinstance(layout, QHBoxLayout):
                return layout
        return None

    @staticmethod
    def _header_buttons(header: QHBoxLayout) -> list[QPushButton]:
        buttons = []
        for i in range(header.count()):
            widget = header.itemAt(i).widget()
            if isinstance(widget, QPushButton):
                buttons.append(widget)
        return buttons

    def _active_sectors_any_level(self) -> list:
        """Other active sectors at the selected time (any level), drawn in grey by the 3D view."""
        if self.airspace is None:
            return []
        centre = self.centre_input.currentText()
        acc_name = None if centre == "All centres" else centre
        return self.airspace.active_sectors(self.selected_datetime(), acc_name)

    def _has_switcher(self) -> bool:
        return isinstance(getattr(self, "sector_map", None), SectorMapSwitcher)

    # ------------------------------------------------------------------
    # Events forwarded to the 3D view (the original methods run first)
    # ------------------------------------------------------------------
    def load_data(self) -> None:
        super().load_data()
        if self._has_switcher() and self.trajectories:
            self.sector_map.set_trajectories(self.trajectories)

    def update_selected_sector(self) -> None:
        super().update_selected_sector()
        if not self._has_switcher():
            return
        start, end = self.window_bounds()
        sector = self.current_sector_name if self.sector_table.selectedItems() else None
        entries = (
            self.entry_index.for_sector(sector, start, end)
            if sector and self.entry_index is not None else []
        )
        self.sector_map.show_entries(sector, entries, start, end)

    def toggle_playback(self) -> None:
        super().toggle_playback()
        self._sync_playback()

    def stop_playback(self) -> None:
        super().stop_playback()
        self._sync_playback()

    def _sync_playback(self) -> None:
        if self._has_switcher():
            playing = self.playback_timer.isActive()
            self.sector_map.set_playback(self.playback_timer.interval() if playing else 0)
