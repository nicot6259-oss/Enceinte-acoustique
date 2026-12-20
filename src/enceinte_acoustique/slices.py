from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np

from .mesh import MeshData

_AXES = {"x": 0, "y": 1, "z": 2}
_EDGES = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))


@dataclass(frozen=True)
class SliceTriangle:
    points: tuple[tuple[float, float], tuple[float, float], tuple[float, float]]
    value: float


@dataclass(frozen=True)
class PlanarSlice:
    axis: str
    position: float
    triangles: tuple[SliceTriangle, ...]
    bounds: tuple[float, float, float, float]


def _axis_index(axis: str) -> int:
    if axis not in _AXES:
        raise ValueError("L’axe de coupe doit être x, y ou z.")
    return _AXES[axis]


def axis_bounds(mesh: MeshData, axis: str) -> tuple[float, float]:
    axis_index = _axis_index(axis)
    nodes = np.asarray(mesh.nodes, dtype=float)
    return float(np.min(nodes[:, axis_index])), float(np.max(nodes[:, axis_index]))


def extract_planar_slice(
    mesh: MeshData,
    mode_shape: np.ndarray,
    axis: str = "z",
    position: float = 0.0,
) -> PlanarSlice:
    axis_index = _axis_index(axis)
    try:
        plane_position = float(position)
    except (TypeError, ValueError):
        raise ValueError("La position du plan doit être un nombre.") from None
    if not isfinite(plane_position):
        raise ValueError("La position du plan doit être finie.")
    nodes = np.asarray(mesh.nodes, dtype=float)
    tetrahedra = np.asarray(mesh.tetrahedra, dtype=int)
    values = np.asarray(mode_shape, dtype=float)
    if values.shape != (len(nodes),):
        raise ValueError("La forme modale ne correspond pas au nombre de nœuds.")
    if not np.all(np.isfinite(values)):
        raise ValueError("La forme modale doit contenir des valeurs finies.")

    projection_axes = tuple(index for index in range(3) if index != axis_index)
    projected_nodes = nodes[:, list(projection_axes)]
    bounds = (
        float(np.min(projected_nodes[:, 0])),
        float(np.max(projected_nodes[:, 0])),
        float(np.min(projected_nodes[:, 1])),
        float(np.max(projected_nodes[:, 1])),
    )
    triangles = []
    tolerance = 1e-10

    for tetrahedron in tetrahedra:
        points = nodes[tetrahedron]
        tetra_values = values[tetrahedron]
        distances = points[:, axis_index] - plane_position
        if np.all(distances > tolerance) or np.all(distances < -tolerance):
            continue

        intersections = {}
        for index in range(4):
            if abs(distances[index]) <= tolerance:
                point = points[index, list(projection_axes)]
                key = (round(float(point[0]), 9), round(float(point[1]), 9))
                intersections[key] = (point, tetra_values[index])
        for first, second in _EDGES:
            first_distance = distances[first]
            second_distance = distances[second]
            crosses = (first_distance < -tolerance and second_distance > tolerance) or (
                first_distance > tolerance and second_distance < -tolerance
            )
            if not crosses:
                continue
            ratio = first_distance / (first_distance - second_distance)
            point = points[first] + ratio * (points[second] - points[first])
            value = tetra_values[first] + ratio * (
                tetra_values[second] - tetra_values[first]
            )
            projected = point[list(projection_axes)]
            key = (round(float(projected[0]), 9), round(float(projected[1]), 9))
            intersections[key] = (projected, value)

        if len(intersections) < 3:
            continue
        center = np.mean([item[0] for item in intersections.values()], axis=0)
        ordered = sorted(
            intersections.values(),
            key=lambda item: np.arctan2(
                item[0][1] - center[1],
                item[0][0] - center[0],
            ),
        )
        for index in range(1, len(ordered) - 1):
            triangle_items = (ordered[0], ordered[index], ordered[index + 1])
            triangles.append(
                SliceTriangle(
                    points=tuple(
                        (float(item[0][0]), float(item[0][1])) for item in triangle_items
                    ),
                    value=float(np.mean([item[1] for item in triangle_items])),
                )
            )

    return PlanarSlice(axis, plane_position, tuple(triangles), bounds)
