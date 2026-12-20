from __future__ import annotations

import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .bem import surface_from_mesh
from .geometry import HollowBoxGeometry
from .materials import Material, list_materials
from .mesh import generate_mesh_data
from .structure import pressure_load, solve_structural_harmonic
from .units import mm_to_meters, meters_to_mm


class StructureThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        geometry: HollowBoxGeometry,
        mesh_size: float,
        material: Material,
        frequency: float,
        pressure: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.geometry = geometry
        self.mesh_size = mesh_size
        self.material = material
        self.frequency = frequency
        self.pressure = pressure

    def run(self) -> None:
        try:
            mesh = generate_mesh_data(self.geometry, self.mesh_size)
            surface = surface_from_mesh(mesh)
            mask = np.abs(surface.centroids[:, 2] - np.max(surface.centroids[:, 2])) < 1e-8
            load = pressure_load(mesh, self.pressure, mask)
            result = solve_structural_harmonic(
                mesh,
                self.material,
                self.frequency,
                load,
            )
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.succeeded.emit(result)


class StructureDialog(QDialog):
    def __init__(
        self,
        mesh_size: float,
        frequency: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mesh_size = mesh_size
        self._thread: StructureThread | None = None
        self.setWindowTitle("Test de structure d’enceinte")
        self.resize(560, 560)
        self.material_combo = QComboBox()
        for material in list_materials():
            self.material_combo.addItem(material.label, material)
        mdf_index = next(
            index
            for index, material in enumerate(list_materials())
            if material.key == "mdf"
        )
        self.material_combo.setCurrentIndex(mdf_index)
        self.length = self._length_spin(0.4, 0.02, 1000.0)
        self.width = self._length_spin(0.3, 0.02, 1000.0)
        self.height = self._length_spin(0.5, 0.02, 1000.0)
        self.thickness = self._length_spin(0.015, 0.001, 1000.0)
        self.frequency = self._spin(frequency, 0.001, 20000.0, 1, " Hz")
        self.pressure = self._spin(100.0, -1e6, 1e6, 1, " Pa")

        form = QFormLayout()
        form.addRow("Matériau", self.material_combo)
        form.addRow("Longueur", self.length)
        form.addRow("Largeur", self.width)
        form.addRow("Hauteur", self.height)
        form.addRow("Épaisseur de paroi", self.thickness)
        form.addRow("Fréquence", self.frequency)
        form.addRow("Pression sur la face supérieure", self.pressure)
        self.result_label = QLabel("Choisissez un matériau et lancez le test structurel.")
        self.result_label.setWordWrap(True)
        self.calculate_button = QPushButton("Calculer la réponse structurelle…")
        self.calculate_button.clicked.connect(self.calculate)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.result_label)
        layout.addWidget(self.calculate_button)

    @staticmethod
    def _spin(value: float, minimum: float, maximum: float, decimals: int, suffix: str) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setSuffix(suffix)
        spin.setValue(value)
        return spin

    @staticmethod
    def _length_spin(value: float, minimum: float, maximum: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(meters_to_mm(minimum), meters_to_mm(maximum))
        spin.setDecimals(1)
        spin.setSingleStep(10.0)
        spin.setSuffix(" mm")
        spin.setValue(meters_to_mm(value))
        return spin

    def calculate(self) -> None:
        try:
            geometry = HollowBoxGeometry(
                mm_to_meters(self.length.value()),
                mm_to_meters(self.width.value()),
                mm_to_meters(self.height.value()),
                mm_to_meters(self.thickness.value()),
            )
            material = self.material_combo.currentData()
        except ValueError as error:
            QMessageBox.warning(self, "Paramètres invalides", str(error))
            return
        self.calculate_button.setEnabled(False)
        self.result_label.setText("Calcul structurel en cours…")
        self._thread = StructureThread(
            geometry,
            self.mesh_size,
            material,
            self.frequency.value(),
            self.pressure.value(),
            self,
        )
        self._thread.succeeded.connect(self._succeeded)
        self._thread.failed.connect(self._failed)
        self._thread.finished.connect(self._finished)
        self._thread.start()

    def _succeeded(self, result) -> None:
        self.result_label.setText(
            f"Déplacement maximal : {meters_to_mm(result.max_displacement):.6g} mm\n"
            f"Vitesse maximale : {meters_to_mm(result.max_velocity):.6g} mm/s"
        )

    def _failed(self, message: str) -> None:
        self.result_label.setText("Échec du calcul structurel.")
        QMessageBox.critical(self, "Erreur structure", message)

    def _finished(self) -> None:
        self.calculate_button.setEnabled(True)
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.deleteLater()

    def closeEvent(self, event) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.wait()
        super().closeEvent(event)
