import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from src.gui import MainWindow


def main() -> None:
    app = QApplication(sys.argv)

    icon_path = Path(__file__).resolve().parent / "assets" / "app_icon.png"
    app.setWindowIcon(QIcon(str(icon_path)))

    window = MainWindow()
    window.setWindowIcon(QIcon(str(icon_path)))
    window.showMaximized()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()