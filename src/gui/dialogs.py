"""Light-themed application dialogs, independent of the macOS appearance."""

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QStyleFactory

from . import styles


def apply_light_palette(dialog) -> None:
    """Give custom Qt dialogs readable light colours in both system themes.

    Does not overwrite the QSS of existing custom dialogs (Inspector, Hotspots,
    export help), which already define their own visual design.
    """
    palette = QPalette(dialog.palette())
    roles = {
        QPalette.ColorRole.Window: "#f4f7fb",
        QPalette.ColorRole.WindowText: "#17283c",
        QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.AlternateBase: "#f3f7fc",
        QPalette.ColorRole.Text: "#17283c",
        QPalette.ColorRole.Button: "#ffffff",
        QPalette.ColorRole.ButtonText: "#17283c",
        QPalette.ColorRole.Highlight: "#dbeafe",
        QPalette.ColorRole.HighlightedText: "#17283c",
        QPalette.ColorRole.ToolTipBase: "#ffffff",
        QPalette.ColorRole.ToolTipText: "#17283c",
        QPalette.ColorRole.PlaceholderText: "#64748b",
    }
    for group in (
        QPalette.ColorGroup.Active,
        QPalette.ColorGroup.Inactive,
        QPalette.ColorGroup.Disabled,
    ):
        for role, colour in roles.items():
            palette.setColor(group, role, QColor(colour))
    dialog.setPalette(palette)
    dialog.setAutoFillBackground(True)


def _apply_standard_dialog_theme(dialog, stylesheet: str) -> None:
    """Use a Qt-rendered surface instead of native dark macOS controls."""
    fusion = QStyleFactory.create("Fusion")
    if fusion is not None:
        dialog.setStyle(fusion)
    apply_light_palette(dialog)
    dialog.setStyleSheet(stylesheet)


def show_message(parent, title: str, message: str, icon: QMessageBox.Icon) -> int:
    """Replace QMessageBox static methods, which use native dark dialogs on macOS."""
    box = QMessageBox(parent)
    box.setOption(QMessageBox.Option.DontUseNativeDialog, True)
    box.setWindowTitle(title)
    box.setIcon(icon)
    box.setText(message)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    _apply_standard_dialog_theme(box, styles.MESSAGE_DIALOG_QSS)
    return box.exec()


def show_warning(parent, title: str, message: str) -> int:
    return show_message(parent, title, message, QMessageBox.Icon.Warning)


def show_error(parent, title: str, message: str) -> int:
    return show_message(parent, title, message, QMessageBox.Icon.Critical)


def show_information(parent, title: str, message: str) -> int:
    return show_message(parent, title, message, QMessageBox.Icon.Information)


def open_file(parent, title: str, directory: str, name_filter: str) -> tuple[str, str]:
    """Open a light Qt file picker; keep the QFileDialog static API return shape."""
    dialog = QFileDialog(parent)
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
    dialog.setWindowTitle(title)
    dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
    if directory:
        dialog.setDirectory(directory)
    dialog.setNameFilter(name_filter)
    _apply_standard_dialog_theme(dialog, styles.FILE_DIALOG_QSS)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.selectedFiles()[0], dialog.selectedNameFilter()
    return "", ""


def save_file(parent, title: str, suggested: str, name_filter: str) -> tuple[str, str]:
    """Save through a light Qt dialog with the same suggested .csv filename."""
    dialog = QFileDialog(parent)
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)
    dialog.setWindowTitle(title)
    dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
    dialog.setFileMode(QFileDialog.FileMode.AnyFile)
    dialog.setNameFilter(name_filter)
    if suggested:
        dialog.selectFile(suggested)
    if "*.csv" in name_filter:
        dialog.setDefaultSuffix("csv")
    _apply_standard_dialog_theme(dialog, styles.FILE_DIALOG_QSS)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.selectedFiles()[0], dialog.selectedNameFilter()
    return "", ""
