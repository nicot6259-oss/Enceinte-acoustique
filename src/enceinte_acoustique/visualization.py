from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QLabel,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .fem import AcousticMode
from .mesh import MeshData
from .slices import PlanarSlice, axis_bounds, extract_planar_slice


class SliceWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._slice: PlanarSlice | None = None
        self.setMinimumSize(480, 360)

    def set_slice(self, slice_data: PlanarSlice) -> None:
        self._slice = slice_data
        self.update()

    @staticmethod
    def _color(value: float) -> QColor:
        value = max(-1.0, min(1.0, value))
        if value >= 0:
            intensity = int(255 * (1.0 - value))
            return QColor(255, intensity, intensity)
        intensity = int(255 * (1.0 + value))
        return QColor(intensity, intensity, 255)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f5f7fa"))
        if self._slice is None or not self._slice.triangles:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Aucune intersection avec le plan")
            return
        min_x, max_x, min_y, max_y = self._slice.bounds
        available = self.rect().adjusted(24, 24, -24, -24)
        span_x = max(max_x - min_x, 1e-9)
        span_y = max(max_y - min_y, 1e-9)
        scale = min(available.width() / span_x, available.height() / span_y)
        center_x = (min_x + max_x) / 2.0
        center_y = (min_y + max_y) / 2.0

        def to_screen(point: tuple[float, float]) -> QPointF:
            return QPointF(
                available.center().x() + (point[0] - center_x) * scale,
                available.center().y() + (point[1] - center_y) * scale,
            )

        painter.setPen(QPen(QColor(80, 80, 80, 80), 0.5))
        for triangle in self._slice.triangles:
            polygon = QPolygonF([to_screen(point) for point in triangle.points])
            painter.setBrush(self._color(triangle.value))
            painter.drawPolygon(polygon)
        painter.setPen(QColor("#333333"))
        painter.drawText(
            QPointF(available.bottomLeft().x(), available.bottomLeft().y() + 20),
            "Pression normalisée : bleu négatif, blanc zéro, rouge positif",
        )


class ModeVisualizationDialog(QDialog):
    def __init__(
        self,
        mesh: MeshData,
        modes: list[AcousticMode],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mesh = mesh
        self.modes = [mode for mode in modes if mode.mode_shape is not None]
        if not self.modes:
            raise ValueError("Aucun mode avec forme modale à visualiser.")
        self.setWindowTitle("Visualisation des modes acoustiques")
        self.resize(900, 620)

        self.mode_combo = QComboBox()
        for mode in self.modes:
            self.mode_combo.addItem(
                f"Mode {mode.index} — {mode.frequency_hz:.2f} Hz",
                mode,
            )
        if len(self.modes) > 1:
            self.mode_combo.setCurrentIndex(1)
        self.axis_combo = QComboBox()
        self.axis_combo.addItem("Plan X (coupe YZ)", "x")
        self.axis_combo.addItem("Plan Y (coupe XZ)", "y")
        self.axis_combo.addItem("Plan Z (coupe XY)", "z")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setValue(500)
        self.position_label = QLabel()
        self.slice_widget = SliceWidget()

        form = QFormLayout()
        form.addRow("Mode", self.mode_combo)
        form.addRow("Orientation du plan", self.axis_combo)
        form.addRow("Position du plan", self.slider)
        form.addRow("Coupe", self.position_label)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.slice_widget, 1)

        self.mode_combo.currentIndexChanged.connect(self._update_slice)
        self.axis_combo.currentIndexChanged.connect(self._axis_changed)
        self.slider.valueChanged.connect(self._update_slice)
        self._axis_changed()

    def _axis_changed(self, *args) -> None:
        axis = self.axis_combo.currentData()
        self._axis_min, self._axis_max = axis_bounds(self.mesh, axis)
        self.slider.blockSignals(True)
        self.slider.setValue(500)
        self.slider.blockSignals(False)
        self._update_slice()

    def _update_slice(self, *args) -> None:
        mode = self.mode_combo.currentData()
        axis = self.axis_combo.currentData()
        ratio = self.slider.value() / 1000.0
        position = self._axis_min + ratio * (self._axis_max - self._axis_min)
        slice_data = extract_planar_slice(self.mesh, mode.mode_shape, axis, position)
        self.slice_widget.set_slice(slice_data)
        self.position_label.setText(
            f"{axis} = {position:.4f} m — {len(slice_data.triangles)} triangles"
        )
