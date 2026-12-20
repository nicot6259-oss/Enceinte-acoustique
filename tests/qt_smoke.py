from PySide6.QtWidgets import QApplication

from enceinte_acoustique.app import FemThread
from enceinte_acoustique.geometry import BoxGeometry
from enceinte_acoustique.visualization import ModeVisualizationDialog


def main() -> None:
    application = QApplication([])
    thread = FemThread(
        BoxGeometry(0.4, 0.3, 0.5),
        0.1,
        "shapes",
        3,
        100.0,
        0.01,
        343.0,
        (0.2, 0.15, 0.25),
        None,
    )
    results = []
    thread.succeeded.connect(results.append)
    thread.run()
    _, mesh, modes = results[0]
    dialog = ModeVisualizationDialog(mesh, modes)
    dialog.show()
    dialog.slice_widget.repaint()
    dialog.axis_combo.setCurrentIndex(1)
    dialog.slider.setValue(750)
    application.processEvents()
    assert "y =" in dialog.position_label.text()
    dialog.close()
    print("Visualisation Qt des coupes : OK")


if __name__ == "__main__":
    main()
