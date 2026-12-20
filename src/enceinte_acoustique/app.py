from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .fem import compute_modes, compute_pressure, write_pressure_csv
from .geometry import BoxGeometry, ExtrudedProfileGeometry, Geometry, Point2D, StepGeometry
from .mesh import MeshResult, generate_mesh, generate_mesh_data
from .visualization import ModeVisualizationDialog
from .bem_gui import BEMDialog
from .step import load_step_geometry
from .structure_gui import StructureDialog
from .units import mm_to_meters, meters_to_mm


class GeometryPreview(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._geometry: Geometry | None = None
        self.setMinimumSize(480, 360)

    def set_geometry(self, geometry: Geometry) -> None:
        self._geometry = geometry
        self.update()

    def _vertices_and_edges(self) -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
        if isinstance(self._geometry, BoxGeometry):
            length = self._geometry.length
            width = self._geometry.width
            height = self._geometry.height
            vertices = [
                (x, y, z)
                for z in (0.0, height)
                for y in (0.0, width)
                for x in (0.0, length)
            ]
            edges = [
                (0, 1),
                (0, 2),
                (1, 3),
                (2, 3),
                (4, 5),
                (4, 6),
                (5, 7),
                (6, 7),
                (0, 4),
                (1, 5),
                (2, 6),
                (3, 7),
            ]
            return vertices, edges
        if isinstance(self._geometry, ExtrudedProfileGeometry):
            count = len(self._geometry.points)
            bottom = [(point.x, point.y, 0.0) for point in self._geometry.points]
            top = [(point.x, point.y, self._geometry.height) for point in self._geometry.points]
            vertices = bottom + top
            edges = []
            for index in range(count):
                following = (index + 1) % count
                edges.append((index, following))
                edges.append((index + count, following + count))
                edges.append((index, index + count))
            return vertices, edges
        if isinstance(self._geometry, StepGeometry) and self._geometry.bounds is not None:
            minimum, maximum = self._geometry.bounds
            vertices = [
                (x, y, z)
                for z in (minimum[2], maximum[2])
                for y in (minimum[1], maximum[1])
                for x in (minimum[0], maximum[0])
            ]
            edges = [
                (0, 1),
                (0, 2),
                (1, 3),
                (2, 3),
                (4, 5),
                (4, 6),
                (5, 7),
                (6, 7),
                (0, 4),
                (1, 5),
                (2, 6),
                (3, 7),
            ]
            return vertices, edges
        return [], []

    @staticmethod
    def _project(vertex: tuple[float, float, float]) -> QPointF:
        x, y, z = vertex
        return QPointF((x - y) * 0.8660254, (x + y) * 0.5 - z)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f5f7fa"))
        if self._geometry is None:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Définissez une géométrie")
            return
        vertices, edges = self._vertices_and_edges()
        if not vertices:
            return
        projected = [self._project(vertex) for vertex in vertices]
        min_x = min(point.x() for point in projected)
        max_x = max(point.x() for point in projected)
        min_y = min(point.y() for point in projected)
        max_y = max(point.y() for point in projected)
        available = QRectF(self.rect()).adjusted(36, 36, -36, -36)
        span_x = max(max_x - min_x, 1e-9)
        span_y = max(max_y - min_y, 1e-9)
        scale = min(available.width() / span_x, available.height() / span_y)
        center_x = (min_x + max_x) / 2
        center_y = (min_y + max_y) / 2

        def to_screen(point: QPointF) -> QPointF:
            return QPointF(
                available.center().x() + (point.x() - center_x) * scale,
                available.center().y() + (point.y() - center_y) * scale,
            )

        screen_points = [to_screen(point) for point in projected]
        painter.setPen(QPen(QColor("#1f6feb"), 2))
        for start, end in edges:
            painter.drawLine(screen_points[start], screen_points[end])
        painter.setBrush(QColor("#1f6feb"))
        painter.setPen(Qt.PenStyle.NoPen)
        for point in screen_points:
            painter.drawEllipse(point, 3.5, 3.5)


class MeshThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        geometry: Geometry,
        output_path: Path,
        mesh_size: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.geometry = geometry
        self.output_path = output_path
        self.mesh_size = mesh_size

    def run(self) -> None:
        try:
            result = generate_mesh(self.geometry, self.output_path, self.mesh_size)
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.succeeded.emit(result)


class FemThread(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        geometry: Geometry,
        mesh_size: float,
        operation: str,
        mode_count: int,
        frequency: float,
        loss_factor: float,
        sound_speed: float,
        source_point: tuple[float, float, float],
        output_path: Path | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.geometry = geometry
        self.mesh_size = mesh_size
        self.operation = operation
        self.mode_count = mode_count
        self.frequency = frequency
        self.loss_factor = loss_factor
        self.sound_speed = sound_speed
        self.source_point = source_point
        self.output_path = output_path

    def run(self) -> None:
        try:
            mesh = generate_mesh_data(self.geometry, self.mesh_size)
            if self.operation == "modes":
                modes = compute_modes(
                    mesh,
                    speed_of_sound=self.sound_speed,
                    mode_count=self.mode_count,
                )
                result = ("modes", modes)
            elif self.operation == "shapes":
                modes = compute_modes(
                    mesh,
                    speed_of_sound=self.sound_speed,
                    mode_count=self.mode_count,
                    with_shapes=True,
                )
                result = ("shapes", mesh, modes)
            else:
                pressure = compute_pressure(
                    mesh,
                    frequency_hz=self.frequency,
                    source_point=self.source_point,
                    speed_of_sound=self.sound_speed,
                    loss_factor=self.loss_factor,
                )
                output_path = write_pressure_csv(mesh, pressure, self.output_path)
                result = ("pressure", pressure, output_path)
        except Exception as error:
            self.failed.emit(str(error))
        else:
            self.succeeded.emit(result)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Enceinte acoustique — Géométrie, maillage et FEM intérieure")
        self.resize(1100, 860)
        self._mesh_thread: MeshThread | None = None
        self._fem_thread: FemThread | None = None
        self.step_geometry: StepGeometry | None = None
        central = QWidget()
        layout = QHBoxLayout(central)
        controls_layout = QVBoxLayout()
        information = QLabel(
            "Géométrie, maillage, FEM, BEM et test de structure d’enceinte. "
            "Dimensions affichées en mm ; calculs en unités SI."
        )
        information.setWordWrap(True)
        controls_layout.addWidget(information)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._create_box_tab(), "Boîte paramétrique")
        self.tabs.addTab(self._create_profile_tab(), "Profil extrudé")
        self.tabs.addTab(self._create_step_tab(), "Fichier STEP")
        controls_layout.addWidget(self.tabs, 1)
        layout.addLayout(controls_layout, 1)

        preview_layout = QVBoxLayout()
        self.preview = GeometryPreview()
        preview_layout.addWidget(self.preview, 1)
        self.mesh_size = self._dimension_spin(0.05)
        self.mesh_size.setMinimum(0.001)
        preview_layout.addWidget(QLabel("Taille de maille"))
        preview_layout.addWidget(self.mesh_size)
        self.preview_button = QPushButton("Aperçu géométrie")
        self.preview_button.clicked.connect(self.show_preview)
        preview_layout.addWidget(self.preview_button)
        self.mesh_button = QPushButton("Générer le maillage…")
        self.mesh_button.clicked.connect(self.generate_mesh_file)
        preview_layout.addWidget(self.mesh_button)

        self.mode_count_spin = QSpinBox()
        self.mode_count_spin.setRange(1, 20)
        self.mode_count_spin.setValue(6)
        self.frequency_spin = QDoubleSpinBox()
        self.frequency_spin.setRange(0.001, 20000.0)
        self.frequency_spin.setDecimals(1)
        self.frequency_spin.setSingleStep(10.0)
        self.frequency_spin.setSuffix(" Hz")
        self.frequency_spin.setValue(100.0)
        self.loss_spin = QDoubleSpinBox()
        self.loss_spin.setRange(0.0, 1.0)
        self.loss_spin.setDecimals(3)
        self.loss_spin.setSingleStep(0.01)
        self.loss_spin.setValue(0.01)
        self.sound_speed_spin = QDoubleSpinBox()
        self.sound_speed_spin.setRange(100.0, 500.0)
        self.sound_speed_spin.setDecimals(1)
        self.sound_speed_spin.setSuffix(" m/s")
        self.sound_speed_spin.setValue(343.0)
        fem_form = QFormLayout()
        fem_form.addRow("Nombre de modes", self.mode_count_spin)
        fem_form.addRow("Fréquence", self.frequency_spin)
        fem_form.addRow("Amortissement", self.loss_spin)
        fem_form.addRow("Vitesse du son", self.sound_speed_spin)
        preview_layout.addWidget(QLabel("Acoustique intérieure — phase 2"))
        preview_layout.addLayout(fem_form)
        self.modes_button = QPushButton("Calculer les modes FEM…")
        self.modes_button.clicked.connect(self.calculate_modes)
        preview_layout.addWidget(self.modes_button)
        self.visualize_button = QPushButton("Visualiser les modes en coupes…")
        self.visualize_button.clicked.connect(self.visualize_modes)
        preview_layout.addWidget(self.visualize_button)
        self.pressure_button = QPushButton("Calculer la pression FEM…")
        self.pressure_button.clicked.connect(self.calculate_pressure)
        preview_layout.addWidget(self.pressure_button)
        self.bem_button = QPushButton("Calculer le rayonnement BEM…")
        self.bem_button.clicked.connect(self.calculate_bem)
        preview_layout.addWidget(self.bem_button)
        self.structure_button = QPushButton("Tester la structure d’enceinte…")
        self.structure_button.clicked.connect(self.test_structure)
        preview_layout.addWidget(self.structure_button)
        layout.addLayout(preview_layout, 2)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Dimensions en mm ; calculs en unités SI.")
        self.show_preview()

    @staticmethod
    def _dimension_spin(value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(1.0, 1000000.0)
        spin.setDecimals(1)
        spin.setSingleStep(10.0)
        spin.setSuffix(" mm")
        spin.setValue(meters_to_mm(value))
        return spin

    def _create_box_tab(self) -> QWidget:
        tab = QWidget()
        form = QFormLayout(tab)
        self.length_spin = self._dimension_spin(0.4)
        self.width_spin = self._dimension_spin(0.3)
        self.height_spin = self._dimension_spin(0.5)
        form.addRow("Longueur", self.length_spin)
        form.addRow("Largeur", self.width_spin)
        form.addRow("Hauteur", self.height_spin)
        return tab

    def _create_profile_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.profile_table = QTableWidget(4, 2)
        self.profile_table.setHorizontalHeaderLabels(["X (mm)", "Y (mm)"])
        self.profile_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        default_points = [
            Point2D(0.0, 0.0),
            Point2D(0.4, 0.0),
            Point2D(0.4, 0.3),
            Point2D(0.0, 0.3),
        ]
        for row, point in enumerate(default_points):
            self._set_profile_point(row, point)
        layout.addWidget(self.profile_table)
        point_buttons = QHBoxLayout()
        add_button = QPushButton("Ajouter un point")
        add_button.clicked.connect(self._add_profile_point)
        remove_button = QPushButton("Supprimer la ligne")
        remove_button.clicked.connect(self._remove_profile_point)
        point_buttons.addWidget(add_button)
        point_buttons.addWidget(remove_button)
        layout.addLayout(point_buttons)
        self.extrusion_height = self._dimension_spin(0.5)
        height_layout = QHBoxLayout()
        height_layout.addWidget(QLabel("Hauteur d’extrusion"))
        height_layout.addWidget(self.extrusion_height)
        height_layout.addStretch()
        layout.addLayout(height_layout)
        return tab

    def _create_step_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.step_path_label = QLabel("Aucun fichier STEP sélectionné.")
        self.step_path_label.setWordWrap(True)
        self.step_bounds_label = QLabel()
        self.step_bounds_label.setWordWrap(True)
        browse_button = QPushButton("Parcourir un fichier STEP…")
        browse_button.clicked.connect(self.select_step_file)
        layout.addWidget(self.step_path_label)
        layout.addWidget(self.step_bounds_label)
        layout.addWidget(browse_button)
        layout.addStretch()
        return tab

    def select_step_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Ouvrir un fichier STEP",
            "",
            "Fichiers CAO (*.step *.stp)",
        )
        if not path:
            return
        try:
            geometry = load_step_geometry(path)
        except Exception as error:
            QMessageBox.critical(self, "Erreur STEP", str(error))
            return
        self.step_geometry = geometry
        self.step_path_label.setText(str(geometry.file_path))
        minimum, maximum = geometry.bounds
        self.step_bounds_label.setText(
            f"Bounds : ({meters_to_mm(minimum[0]):.1f}, {meters_to_mm(minimum[1]):.1f}, {meters_to_mm(minimum[2]):.1f}) → "
            f"({meters_to_mm(maximum[0]):.1f}, {meters_to_mm(maximum[1]):.1f}, {meters_to_mm(maximum[2]):.1f}) mm"
        )
        self.show_preview()

    def _set_profile_point(self, row: int, point: Point2D) -> None:
        self.profile_table.setItem(row, 0, QTableWidgetItem(f"{meters_to_mm(point.x):.1f}"))
        self.profile_table.setItem(row, 1, QTableWidgetItem(f"{meters_to_mm(point.y):.1f}"))

    def _add_profile_point(self) -> None:
        row = self.profile_table.rowCount()
        x_item = self.profile_table.item(row - 1, 0) if row else None
        y_item = self.profile_table.item(row - 1, 1) if row else None
        try:
            x = float(x_item.text().replace(",", ".")) + 50.0 if x_item else 0.0
            y = float(y_item.text().replace(",", ".")) if y_item else 0.0
        except ValueError:
            x, y = 0.0, 0.0
        self.profile_table.insertRow(row)
        self._set_profile_point(row, Point2D(mm_to_meters(x), mm_to_meters(y)))

    def _remove_profile_point(self) -> None:
        row = self.profile_table.currentRow()
        if row >= 0:
            self.profile_table.removeRow(row)

    def current_geometry(self) -> Geometry:
        if self.tabs.currentIndex() == 0:
            return BoxGeometry(
                mm_to_meters(self.length_spin.value()),
                mm_to_meters(self.width_spin.value()),
                mm_to_meters(self.height_spin.value()),
            )
        if self.tabs.currentIndex() == 2:
            if self.step_geometry is None:
                raise ValueError("Sélectionnez un fichier STEP.")
            return self.step_geometry
        points = []
        for row in range(self.profile_table.rowCount()):
            x_item = self.profile_table.item(row, 0)
            y_item = self.profile_table.item(row, 1)
            if x_item is None or y_item is None:
                raise ValueError(f"Renseignez les coordonnées du point {row + 1}.")
            try:
                x = float(x_item.text().replace(",", "."))
                y = float(y_item.text().replace(",", "."))
            except ValueError:
                raise ValueError(f"Coordonnées invalides pour le point {row + 1}.") from None
            points.append(Point2D(mm_to_meters(x), mm_to_meters(y)))
        return ExtrudedProfileGeometry(
            tuple(points),
            mm_to_meters(self.extrusion_height.value()),
        )

    @staticmethod
    def _geometry_center(geometry: Geometry) -> tuple[float, float, float]:
        if isinstance(geometry, BoxGeometry):
            return geometry.length / 2.0, geometry.width / 2.0, geometry.height / 2.0
        if isinstance(geometry, StepGeometry):
            if geometry.bounds is None:
                raise ValueError("Les bounds du fichier STEP ne sont pas calculés.")
            minimum, maximum = geometry.bounds
            return tuple((minimum[index] + maximum[index]) / 2.0 for index in range(3))
        count = len(geometry.points)
        return (
            sum(point.x for point in geometry.points) / count,
            sum(point.y for point in geometry.points) / count,
            geometry.height / 2.0,
        )

    def _set_tasks_enabled(self, enabled: bool) -> None:
        self.preview_button.setEnabled(enabled)
        self.mesh_button.setEnabled(enabled)
        self.modes_button.setEnabled(enabled)
        self.visualize_button.setEnabled(enabled)
        self.pressure_button.setEnabled(enabled)
        self.bem_button.setEnabled(enabled)
        self.structure_button.setEnabled(enabled)

    def show_preview(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        self.preview.set_geometry(geometry)
        if isinstance(geometry, StepGeometry):
            self.statusBar().showMessage(
                f"STEP : {geometry.file_path.name} — boîte englobante {geometry.volume() * 1e6:.1f} cm³"
            )
        else:
            self.statusBar().showMessage(f"Volume : {geometry.volume() * 1e6:.1f} cm³")

    def generate_mesh_file(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer le maillage",
            "enceinte.msh",
            "Fichiers Gmsh (*.msh)",
        )
        if not path:
            return
        destination = Path(path)
        if destination.suffix.lower() != ".msh":
            destination = destination.with_suffix(".msh")
        self._set_tasks_enabled(False)
        self.statusBar().showMessage("Génération du maillage…")
        self._mesh_thread = MeshThread(geometry, destination, mm_to_meters(self.mesh_size.value()), self)
        self._mesh_thread.succeeded.connect(self._mesh_succeeded)
        self._mesh_thread.failed.connect(self._mesh_failed)
        self._mesh_thread.finished.connect(self._mesh_thread_finished)
        self._mesh_thread.start()

    def _mesh_succeeded(self, result: MeshResult) -> None:
        self.statusBar().showMessage(
            f"Maillage enregistré : {result.node_count} nœuds, "
            f"{result.volume_element_count} éléments 3D — {result.output_path}"
        )

    def _mesh_failed(self, message: str) -> None:
        self.statusBar().showMessage("Échec de la génération du maillage.")
        QMessageBox.critical(self, "Erreur de maillage", message)

    def _mesh_thread_finished(self) -> None:
        self._set_tasks_enabled(True)
        thread = self._mesh_thread
        self._mesh_thread = None
        if thread is not None:
            thread.deleteLater()

    def calculate_modes(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        self._start_fem(geometry, "modes")

    def visualize_modes(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        self._start_fem(geometry, "shapes")

    def calculate_pressure(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Enregistrer la pression intérieure",
            "pression.csv",
            "Fichiers CSV (*.csv)",
        )
        if not path:
            return
        destination = Path(path)
        if destination.suffix.lower() != ".csv":
            destination = destination.with_suffix(".csv")
        self._start_fem(geometry, "pressure", destination)

    def calculate_bem(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        dialog = BEMDialog(
            geometry,
            mm_to_meters(self.mesh_size.value()),
            self.sound_speed_spin.value(),
            self.frequency_spin.value(),
            self,
        )
        dialog.exec()
        dialog.deleteLater()

    def test_structure(self) -> None:
        dialog = StructureDialog(
            mm_to_meters(self.mesh_size.value()),
            self.frequency_spin.value(),
            self,
        )
        dialog.exec()
        dialog.deleteLater()

    def _start_fem(self, geometry: Geometry, operation: str, output_path: Path | None = None) -> None:
        self._set_tasks_enabled(False)
        self.statusBar().showMessage("Calcul FEM intérieur…")
        self._fem_thread = FemThread(
            geometry=geometry,
            mesh_size=mm_to_meters(self.mesh_size.value()),
            operation=operation,
            mode_count=self.mode_count_spin.value(),
            frequency=self.frequency_spin.value(),
            loss_factor=self.loss_spin.value(),
            sound_speed=self.sound_speed_spin.value(),
            source_point=self._geometry_center(geometry),
            output_path=output_path,
            parent=self,
        )
        self._fem_thread.succeeded.connect(self._fem_succeeded)
        self._fem_thread.failed.connect(self._fem_failed)
        self._fem_thread.finished.connect(self._fem_thread_finished)
        self._fem_thread.start()

    def _fem_succeeded(self, result) -> None:
        kind = result[0]
        if kind == "modes":
            modes = result[1]
            lines = [
                f"Mode {mode.index} : {mode.frequency_hz:.2f} Hz" for mode in modes
            ]
            self.statusBar().showMessage(f"{len(modes)} modes acoustiques calculés.")
            QMessageBox.information(self, "Modes acoustiques intérieurs", "\n".join(lines))
        elif kind == "shapes":
            _, mesh, modes = result
            self.statusBar().showMessage("Ouverture de la visualisation des modes.")
            dialog = ModeVisualizationDialog(mesh, modes, self)
            dialog.exec()
            dialog.deleteLater()
        else:
            _, pressure, output_path = result
            self.statusBar().showMessage(
                f"Pression normalisée maximale : {pressure.max_pressure:.6g} — {output_path}"
            )

    def _fem_failed(self, message: str) -> None:
        self.statusBar().showMessage("Échec du calcul FEM intérieur.")
        QMessageBox.critical(self, "Erreur FEM", message)

    def _fem_thread_finished(self) -> None:
        self._set_tasks_enabled(True)
        thread = self._fem_thread
        self._fem_thread = None
        if thread is not None:
            thread.deleteLater()

    def closeEvent(self, event) -> None:
        if self._mesh_thread is not None and self._mesh_thread.isRunning():
            self._mesh_thread.wait()
        if self._fem_thread is not None and self._fem_thread.isRunning():
            self._fem_thread.wait()
        super().closeEvent(event)


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Enceinte acoustique")
    window = MainWindow()
    window.show()
    return application.exec()
