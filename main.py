import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from shiboken6 import delete as delete_qt_object, isValid as qt_object_is_valid

from src.gui import MainWindow

def main() -> int:
    app = QApplication(sys.argv)
    # Do not terminate the event loop in the middle of Cocoa's native
    # NSWindow close callback. MainWindow completes its deferred cleanup
    # once Qt has finished hiding the window, then calls app.quit().
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Project 1: Trajectory, entries and sector demand")
    app.setApplicationDisplayName("Project 1: Trajectory, entries and sector demand")
    app.setOrganizationName("PGTA")

    icon_path = Path(__file__).resolve().parent / "assets" / "app_icon.png"
    app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.setWindowIcon(QIcon(str(icon_path)))
    window.showMaximized()

    exit_code = app.exec()

    # Keep the stable fix: destroy Qt widgets before QApplication, not
    # during the native window-close event or Python's atexit cleanup.
    if qt_object_is_valid(window):
        delete_qt_object(window)
    window = None
    if qt_object_is_valid(app):
        delete_qt_object(app)
    app = None
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
