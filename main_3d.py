import sys

from PySide6.QtWidgets import QApplication

from src.gui_3d_window import MainWindow3D

# Same application as main.py, with the 2D | 3D map toggle (see src/gui_3d_window.py).
# Requires the extra packages in requirements-3d.txt.


def main() -> None:
    app = QApplication(sys.argv)
    window = MainWindow3D()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
