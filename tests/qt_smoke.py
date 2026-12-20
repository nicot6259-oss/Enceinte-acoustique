from PySide6.QtWidgets import QApplication

from enceinte_acoustique.app import FemThread, MainWindow
from enceinte_acoustique.bem import DriverModel
from enceinte_acoustique.bem_gui import BEMDialog, BEMThread
from enceinte_acoustique.geometry import BoxGeometry, HollowBoxGeometry
from enceinte_acoustique.materials import get_material
from enceinte_acoustique.structure_gui import StructureDialog, StructureThread
from enceinte_acoustique.visualization import ModeVisualizationDialog


def main() -> None:
    application = QApplication([])
    window = MainWindow()
    assert window.tabs.count() == 3
    assert window.length_spin.value() == 400.0
    assert window.current_geometry().length == 0.4
    window.tabs.setCurrentIndex(1)
    assert window.current_geometry().height == 0.5
    window.close()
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
    geometry = BoxGeometry(0.4, 0.3, 0.5)
    bem_dialog = BEMDialog(geometry, 0.1, 343.0, 100.0)
    bem_dialog.show()
    assert bem_dialog.axis_combo.currentData() == "z"
    assert bem_dialog.side_combo.currentData() == "max"
    assert bem_dialog.center_u.value() == 200.0
    assert bem_dialog.radius.value() == 75.0
    assert bem_dialog.directivity_radius.value() == 1000.0
    bem_dialog.close()
    driver = DriverModel("z", "max", (0.2, 0.15), 0.075, 50.0, 0.5, 0.01)
    bem_thread = BEMThread(geometry, 0.1, driver, 100.0, 343.0, 1.0)
    bem_results = []
    bem_thread.succeeded.connect(bem_results.append)
    bem_thread.run()
    assert len(bem_results) == 1
    structure_dialog = StructureDialog(0.1, 50.0)
    structure_dialog.show()
    assert structure_dialog.material_combo.currentData().key == "mdf"
    assert structure_dialog.length.value() == 400.0
    assert structure_dialog.thickness.value() == 15.0
    structure_dialog.close()
    structure_thread = StructureThread(
        HollowBoxGeometry(0.4, 0.3, 0.5, 0.015),
        0.1,
        get_material("mdf"),
        50.0,
        100.0,
    )
    structure_results = []
    structure_thread.succeeded.connect(structure_results.append)
    structure_thread.run()
    assert structure_results[0].max_displacement > 0.0
    print("Visualisation Qt, worker BEM et test structure MDF : OK")


if __name__ == "__main__":
    main()
