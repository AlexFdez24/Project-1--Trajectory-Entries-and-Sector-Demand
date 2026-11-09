import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from src.gui import MainWindow


def main() -> None:
    # Set a user-facing name for the application and its windows.
    app = QApplication(sys.argv)
    app.setApplicationName("Project 1: Trajectory, entries and sector demand")
    app.setApplicationDisplayName("Project 1: Trajectory, entries and sector demand")
    app.setOrganizationName("PGTA")

    icon_path = Path(__file__).resolve().parent / "assets" / "app_icon.png"
    app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.setWindowIcon(QIcon(str(icon_path)))
    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()