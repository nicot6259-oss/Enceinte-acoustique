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
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .geometry import BoxGeometry, ExtrudedProfileGeometry, Geometry, Point2D
from .mesh import MeshResult, generate_mesh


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


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Enceinte acoustique — Géométrie et maillage")
        self.resize(1100, 700)
        self._mesh_thread: MeshThread | None = None
        central = QWidget()
        layout = QHBoxLayout(central)
        controls_layout = QVBoxLayout()
        information = QLabel(
            "Phase 1 : géométrie et maillage 3D. Toutes les dimensions sont en mètres."
        )
        information.setWordWrap(True)
        controls_layout.addWidget(information)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._create_box_tab(), "Boîte paramétrique")
        self.tabs.addTab(self._create_profile_tab(), "Profil extrudé")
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
        layout.addLayout(preview_layout, 2)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Dimensions en mètres.")
        self.show_preview()

    @staticmethod
    def _dimension_spin(value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(0.001, 1000.0)
        spin.setDecimals(3)
        spin.setSingleStep(0.01)
        spin.setSuffix(" m")
        spin.setValue(value)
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
        self.profile_table.setHorizontalHeaderLabels(["X (m)", "Y (m)"])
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

    def _set_profile_point(self, row: int, point: Point2D) -> None:
        self.profile_table.setItem(row, 0, QTableWidgetItem(f"{point.x:.3f}"))
        self.profile_table.setItem(row, 1, QTableWidgetItem(f"{point.y:.3f}"))

    def _add_profile_point(self) -> None:
        row = self.profile_table.rowCount()
        x_item = self.profile_table.item(row - 1, 0) if row else None
        y_item = self.profile_table.item(row - 1, 1) if row else None
        try:
            x = float(x_item.text().replace(",", ".")) + 0.05 if x_item else 0.0
            y = float(y_item.text().replace(",", ".")) if y_item else 0.0
        except ValueError:
            x, y = 0.0, 0.0
        self.profile_table.insertRow(row)
        self._set_profile_point(row, Point2D(x, y))

    def _remove_profile_point(self) -> None:
        row = self.profile_table.currentRow()
        if row >= 0:
            self.profile_table.removeRow(row)

    def current_geometry(self) -> Geometry:
        if self.tabs.currentIndex() == 0:
            return BoxGeometry(
                self.length_spin.value(),
                self.width_spin.value(),
                self.height_spin.value(),
            )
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
            points.append(Point2D(x, y))
        return ExtrudedProfileGeometry(tuple(points), self.extrusion_height.value())

    def show_preview(self) -> None:
        try:
            geometry = self.current_geometry()
        except ValueError as error:
            QMessageBox.warning(self, "Géométrie invalide", str(error))
            return
        self.preview.set_geometry(geometry)
        self.statusBar().showMessage(f"Volume : {geometry.volume():.6f} m³")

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
        self.preview_button.setEnabled(False)
        self.mesh_button.setEnabled(False)
        self.statusBar().showMessage("Génération du maillage…")
        self._mesh_thread = MeshThread(geometry, destination, self.mesh_size.value(), self)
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
        self.preview_button.setEnabled(True)
        self.mesh_button.setEnabled(True)
        thread = self._mesh_thread
        self._mesh_thread = None
        if thread is not None:
            thread.deleteLater()

    def closeEvent(self, event) -> None:
        if self._mesh_thread is not None and self._mesh_thread.isRunning():
            self._mesh_thread.wait()
        super().closeEvent(event)


def main() -> int:
    application = QApplication(sys.argv)
    application.setApplicationName("Enceinte acoustique")
    window = MainWindow()
    window.show()
    return application.exec()
