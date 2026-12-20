from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .bem import (
    DriverModel,
    compute_directivity,
    solve_bem,
    write_directivity_csv,
)
from .geometry import BoxGeometry, ExtrudedProfileGeometry, Geometry, StepGeometry
from .mesh import generate_mesh_data
from .units import mm_to_meters, meters_to_mm


class BEMThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        geometry: Geometry,
        mesh_size: float,
        driver: DriverModel,
        frequency: float,
        sound_speed: float,
        directivity_radius: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.geometry = geometry
        self.mesh_size = mesh_size
        self.driver = driver
        self.frequency = frequency
        self.sound_speed = sound_speed
        self.directivity_radius = directivity_radius

    def run(self) -> None:
        try:
            mesh = generate_mesh_data(self.geometry, self.mesh_size)
            result = solve_bem(
                mesh,
                self.driver,
                self.frequency,
                self.sound_speed,
            )
            directivity = compute_directivity(
                result,
                self.directivity_radius,
                self.sound_speed,
            )
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.succeeded.emit((result, directivity))


class BEMDialog(QDialog):
    def __init__(
        self,
        geometry: Geometry,
        mesh_size: float,
        sound_speed: float,
        frequency: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.geometry = geometry
        self.mesh_size = mesh_size
        self.sound_speed = sound_speed
        self._thread: BEMThread | None = None
        self._directivity = None
        self.setWindowTitle("Rayonnement acoustique externe — BEM")
        self.resize(620, 720)
        minimum, maximum = self._geometry_bounds(geometry)
        center_x = (minimum[0] + maximum[0]) / 2.0
        center_y = (minimum[1] + maximum[1]) / 2.0
        default_radius = max(0.005, 0.25 * min(maximum[0] - minimum[0], maximum[1] - minimum[1]))

        self.axis_combo = QComboBox()
        self.axis_combo.addItem("Plan X", "x")
        self.axis_combo.addItem("Plan Y", "y")
        self.axis_combo.addItem("Plan Z", "z")
        self.axis_combo.setCurrentIndex(2)
        self.side_combo = QComboBox()
        self.side_combo.addItem("Face min", "min")
        self.side_combo.addItem("Face max", "max")
        self.side_combo.setCurrentIndex(1)
        self.center_u = self._length_spin(center_x, -1000.0, 1000.0)
        self.center_v = self._length_spin(center_y, -1000.0, 1000.0)
        self.radius = self._length_spin(default_radius, 0.001, 1000.0)
        self.resonance = self._spin(50.0, 0.1, 20000.0, 1, " Hz")
        self.qts = self._spin(0.5, 0.01, 10.0, 2, "")
        self.velocity_scale = self._spin(0.01, 0.0, 1000.0, 6, " m/s/V")
        self.voltage = self._spin(1.0, -1000.0, 1000.0, 2, " V")
        self.frequency = self._spin(frequency, 0.001, 20000.0, 1, " Hz")
        self.directivity_radius = self._length_spin(1.0, 0.01, 1000.0)

        form = QFormLayout()
        form.addRow("Axe du haut-parleur", self.axis_combo)
        form.addRow("Face", self.side_combo)
        form.addRow("Centre U", self.center_u)
        form.addRow("Centre V", self.center_v)
        form.addRow("Rayon du cône équivalent", self.radius)
        form.addRow("Fréquence de résonance fs", self.resonance)
        form.addRow("Qts", self.qts)
        form.addRow("Échelle de vitesse", self.velocity_scale)
        form.addRow("Tension", self.voltage)
        form.addRow("Fréquence d’étude", self.frequency)
        form.addRow("Rayon de directivité", self.directivity_radius)
        self.result_label = QLabel("Réglez le haut-parleur, puis lancez le calcul BEM.")
        self.result_label.setWordWrap(True)
        self.calculate_button = QPushButton("Calculer le rayonnement BEM…")
        self.calculate_button.clicked.connect(self.calculate)
        self.save_button = QPushButton("Enregistrer la directivité CSV…")
        self.save_button.clicked.connect(self.save_csv)
        self.save_button.setEnabled(False)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.result_label)
        layout.addWidget(self.calculate_button)
        layout.addWidget(self.save_button)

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

    @staticmethod
    def _geometry_bounds(geometry: Geometry) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        if isinstance(geometry, BoxGeometry):
            return (0.0, 0.0, 0.0), (geometry.length, geometry.width, geometry.height)
        if isinstance(geometry, StepGeometry):
            if geometry.bounds is None:
                raise ValueError("Les bounds du fichier STEP ne sont pas calculés.")
            return geometry.bounds
        if isinstance(geometry, ExtrudedProfileGeometry):
            minimum = (
                min(point.x for point in geometry.points),
                min(point.y for point in geometry.points),
                0.0,
            )
            maximum = (
                max(point.x for point in geometry.points),
                max(point.y for point in geometry.points),
                geometry.height,
            )
            return minimum, maximum
        raise TypeError("Type de géométrie non pris en charge.")

    def calculate(self) -> None:
        driver = DriverModel(
            axis=self.axis_combo.currentData(),
            side=self.side_combo.currentData(),
            center=(mm_to_meters(self.center_u.value()), mm_to_meters(self.center_v.value())),
            radius=mm_to_meters(self.radius.value()),
            resonance_hz=self.resonance.value(),
            qts=self.qts.value(),
            velocity_scale=self.velocity_scale.value(),
            voltage=self.voltage.value(),
        )
        self.calculate_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self.result_label.setText("Calcul BEM en cours…")
        self._thread = BEMThread(
            self.geometry,
            self.mesh_size,
            driver,
            self.frequency.value(),
            self.sound_speed,
            mm_to_meters(self.directivity_radius.value()),
            self,
        )
        self._thread.succeeded.connect(self._succeeded)
        self._thread.failed.connect(self._failed)
        self._thread.finished.connect(self._finished)
        self._thread.start()

    def _succeeded(self, result) -> None:
        bem_result, self._directivity = result
        maximum_surface = float(np.max(np.abs(bem_result.pressure)))
        maximum_directivity = float(np.max(np.abs(self._directivity.pressure)))
        self.result_label.setText(
            f"Pression de surface maximale : {maximum_surface:.6g}\n"
            f"Pression de directivité maximale : {maximum_directivity:.6g}\n"
            f"Vitesse du cône : {bem_result.driver_velocity}"
        )
        self.save_button.setEnabled(True)

    def _failed(self, message: str) -> None:
        self.result_label.setText("Échec du calcul BEM.")
        QMessageBox.critical(self, "Erreur BEM", message)

    def _finished(self) -> None:
        self.calculate_button.setEnabled(True)
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.deleteLater()

    def save_csv(self) -> None:
        if self._directivity is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer la directivité",
            "directivite.csv",
            "Fichiers CSV (*.csv)",
        )
        if not path:
            return
        destination = Path(path)
        if destination.suffix.lower() != ".csv":
            destination = destination.with_suffix(".csv")
        write_directivity_csv(self._directivity, destination)
        self.result_label.setText(self.result_label.text() + f"\nCSV : {destination}")

    def closeEvent(self, event) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.wait()
        super().closeEvent(event)
