from __future__ import annotations

import csv
from dataclasses import dataclass
from math import isfinite, pi
from pathlib import Path

import numpy as np
from scipy.linalg import solve

from .mesh import MeshData

_AXES = {"x": 0, "y": 1, "z": 2}


@dataclass(frozen=True)
class DriverModel:
    axis: str
    side: str
    center: tuple[float, float]
    radius: float
    resonance_hz: float
    qts: float
    velocity_scale: float
    voltage: float = 1.0


@dataclass(frozen=True)
class BEMSurface:
    centroids: np.ndarray
    normals: np.ndarray
    areas: np.ndarray


@dataclass(frozen=True)
class BEMResult:
    surface: BEMSurface
    pressure: np.ndarray
    normal_derivative: np.ndarray
    frequency_hz: float
    driver_velocity: complex


@dataclass(frozen=True)
class DirectivityResult:
    theta: np.ndarray
    phi: np.ndarray
    pressure: np.ndarray
    radius: float
    center: np.ndarray


def _positive_finite(name: str, value: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} doit être un nombre.") from None
    if not isfinite(result) or result <= 0:
        raise ValueError(f"{name} doit être strictement positif et fini.")
    return result


def surface_from_mesh(mesh: MeshData) -> BEMSurface:
    nodes = np.asarray(mesh.nodes, dtype=float)
    triangles = np.asarray(mesh.surface_triangles, dtype=int)
    if triangles.ndim != 2 or triangles.shape[1] != 3:
        raise ValueError("La surface doit être composée de triangles.")
    if len(triangles) == 0:
        raise ValueError("Le maillage ne contient aucun triangle de surface.")
    vertices = nodes[triangles]
    cross = np.cross(vertices[:, 1] - vertices[:, 0], vertices[:, 2] - vertices[:, 0])
    areas = 0.5 * np.linalg.norm(cross, axis=1)
    if np.any(areas <= 1e-14):
        raise ValueError("La surface contient des triangles dégénérés.")
    normals = cross / (2.0 * areas[:, None])
    centroids = np.mean(vertices, axis=1)

    opposite_by_face = {}
    for tetrahedron in mesh.tetrahedra:
        for face in ((0, 1, 2), (0, 1, 3), (0, 2, 3), (1, 2, 3)):
            opposite = next(index for index in range(4) if index not in face)
            key = tuple(sorted(int(tetrahedron[index]) for index in face))
            opposite_by_face[key] = int(tetrahedron[opposite])
    mesh_center = np.mean(nodes, axis=0)
    for index, triangle in enumerate(triangles):
        key = tuple(sorted(int(node) for node in triangle))
        opposite = opposite_by_face.get(key)
        if opposite is None:
            direction = centroids[index] - mesh_center
            if np.dot(normals[index], direction) < 0:
                normals[index] *= -1.0
        else:
            direction = nodes[opposite] - centroids[index]
            if np.dot(normals[index], direction) > 0:
                normals[index] *= -1.0
    return BEMSurface(centroids, normals, areas)


def cone_velocity(driver: DriverModel, frequency_hz: float) -> complex:
    frequency = _positive_finite("fréquence", frequency_hz)
    resonance = _positive_finite("fréquence de résonance", driver.resonance_hz)
    qts = _positive_finite("Qts", driver.qts)
    radius = _positive_finite("rayon du haut-parleur", driver.radius)
    if not isfinite(driver.velocity_scale) or driver.velocity_scale < 0:
        raise ValueError("L’échelle de vitesse doit être positive ou nulle et finie.")
    if not isfinite(driver.voltage):
        raise ValueError("La tension d’alimentation doit être finie.")
    if len(driver.center) != 2 or not all(isfinite(value) for value in driver.center):
        raise ValueError("Le centre du haut-parleur doit être un point 2D fini.")
    ratio = frequency / resonance
    response = (1j * ratio) / (1.0 - ratio**2 + 1j * ratio / qts)
    return driver.voltage * driver.velocity_scale * response


def driver_mask(surface: BEMSurface, driver: DriverModel) -> np.ndarray:
    if driver.axis not in _AXES:
        raise ValueError("L’axe du haut-parleur doit être x, y ou z.")
    if driver.side not in ("min", "max"):
        raise ValueError("Le côté du haut-parleur doit être min ou max.")
    _positive_finite("rayon du haut-parleur", driver.radius)
    axis = _AXES[driver.axis]
    bound = (
        float(np.min(surface.centroids[:, axis]))
        if driver.side == "min"
        else float(np.max(surface.centroids[:, axis]))
    )
    scale = max(1.0, float(np.max(np.abs(surface.centroids))))
    on_plane = np.abs(surface.centroids[:, axis] - bound) <= 1e-8 * scale
    projection_axes = [index for index in range(3) if index != axis]
    centered = surface.centroids[:, projection_axes] - np.asarray(driver.center)
    inside = np.linalg.norm(centered, axis=1) <= driver.radius
    mask = on_plane & inside
    if not np.any(mask):
        raise ValueError(
            "Aucun triangle ne correspond au haut-parleur. Affinez le maillage ou agrandissez son rayon."
        )
    return mask


def normal_derivative_on_surface(
    surface: BEMSurface,
    driver: DriverModel,
    frequency_hz: float,
    air_density: float = 1.21,
) -> tuple[np.ndarray, complex]:
    density = _positive_finite("masse volumique de l’air", air_density)
    frequency = _positive_finite("fréquence", frequency_hz)
    velocity = cone_velocity(driver, frequency)
    mask = driver_mask(surface, driver)
    derivative = np.zeros(len(surface.centroids), dtype=complex)
    derivative[mask] = -1j * 2.0 * pi * frequency * density * velocity
    return derivative, velocity


def _green_and_normal_derivative(
    observation: np.ndarray,
    source: np.ndarray,
    source_normals: np.ndarray,
    wavenumber: float,
) -> tuple[np.ndarray, np.ndarray]:
    difference = source - observation
    distance = np.linalg.norm(difference, axis=-1)
    if np.any(distance <= 1e-12):
        raise ValueError("Le point d’observation est sur la surface discrétisée.")
    green = np.exp(1j * wavenumber * distance) / (4.0 * pi * distance)
    derivative = green * (1j * wavenumber - 1.0 / distance) * np.sum(
        source_normals * difference, axis=-1
    ) / distance
    return green, derivative


def solve_bem_surface(
    surface: BEMSurface,
    normal_derivative: np.ndarray,
    frequency_hz: float,
    speed_of_sound: float = 343.0,
) -> np.ndarray:
    frequency = _positive_finite("fréquence", frequency_hz)
    sound_speed = _positive_finite("vitesse du son", speed_of_sound)
    derivative = np.asarray(normal_derivative, dtype=complex)
    if derivative.shape != (len(surface.centroids),):
        raise ValueError("La dérivée normale ne correspond pas à la surface.")
    wavenumber = 2.0 * pi * frequency / sound_speed
    count = len(surface.centroids)
    stiffness = np.zeros((count, count), dtype=complex)
    single_layer = np.zeros((count, count), dtype=complex)

    for observation in range(count):
        for source in range(count):
            if observation == source:
                continue
            green, normal_derivative_value = _green_and_normal_derivative(
                surface.centroids[observation],
                surface.centroids[source],
                surface.normals[source],
                wavenumber,
            )
            stiffness[observation, source] = surface.areas[source] * normal_derivative_value
            single_layer[observation, source] = surface.areas[source] * green
    for index in range(count):
        effective_radius = np.sqrt(surface.areas[index] / pi)
        self_green = np.exp(1j * wavenumber * effective_radius) / (
            4.0 * pi * effective_radius
        )
        single_layer[index, index] = surface.areas[index] * self_green

    system = stiffness - 0.5 * np.eye(count)
    right_hand_side = single_layer @ derivative
    return solve(system, right_hand_side)


def evaluate_bem_field(
    surface: BEMSurface,
    pressure: np.ndarray,
    normal_derivative: np.ndarray,
    points: np.ndarray,
    frequency_hz: float,
    speed_of_sound: float = 343.0,
) -> np.ndarray:
    sound_speed = _positive_finite("vitesse du son", speed_of_sound)
    frequency = _positive_finite("fréquence", frequency_hz)
    wavenumber = 2.0 * pi * frequency / sound_speed
    pressure = np.asarray(pressure, dtype=complex)
    derivative = np.asarray(normal_derivative, dtype=complex)
    points = np.asarray(points, dtype=float)
    if points.ndim == 1:
        points = points.reshape(1, 3)
    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError("Les points d’observation doivent être des coordonnées 3D.")
    result = np.zeros(len(points), dtype=complex)
    for index, point in enumerate(points):
        green, normal_derivative_value = _green_and_normal_derivative(
            point,
            surface.centroids,
            surface.normals,
            wavenumber,
        )
        result[index] = np.sum(
            surface.areas * (pressure * normal_derivative_value - derivative * green)
        )
    return result


def solve_bem(
    mesh: MeshData,
    driver: DriverModel,
    frequency_hz: float,
    speed_of_sound: float = 343.0,
    air_density: float = 1.21,
) -> BEMResult:
    surface = surface_from_mesh(mesh)
    derivative, velocity = normal_derivative_on_surface(
        surface,
        driver,
        frequency_hz,
        air_density,
    )
    pressure = solve_bem_surface(
        surface,
        derivative,
        frequency_hz,
        speed_of_sound,
    )
    return BEMResult(surface, pressure, derivative, frequency_hz, velocity)


def compute_directivity(
    result: BEMResult,
    radius: float,
    speed_of_sound: float = 343.0,
    theta_count: int = 37,
    phi_count: int = 72,
) -> DirectivityResult:
    radius = _positive_finite("rayon de directivité", radius)
    if theta_count < 2 or phi_count < 2:
        raise ValueError("La grille de directivité doit avoir au moins deux points par axe.")
    center = (np.min(result.surface.centroids, axis=0) + np.max(result.surface.centroids, axis=0)) / 2.0
    theta = np.linspace(0.0, pi, theta_count)
    phi = np.linspace(0.0, 2.0 * pi, phi_count, endpoint=False)
    theta_grid, phi_grid = np.meshgrid(theta, phi, indexing="ij")
    points = center + radius * np.stack(
        (
            np.sin(theta_grid) * np.cos(phi_grid),
            np.sin(theta_grid) * np.sin(phi_grid),
            np.cos(theta_grid),
        ),
        axis=-1,
    )
    pressure = evaluate_bem_field(
        result.surface,
        result.pressure,
        result.normal_derivative,
        points.reshape(-1, 3),
        result.frequency_hz,
        speed_of_sound,
    ).reshape(theta_count, phi_count)
    return DirectivityResult(theta, phi, pressure, radius, center)


def write_directivity_csv(directivity: DirectivityResult, output_path: str | Path) -> Path:
    destination = Path(output_path)
    if destination.suffix.lower() != ".csv":
        raise ValueError("Le fichier de directivité doit avoir l’extension .csv.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "theta_deg",
                "phi_deg",
                "pressure_real",
                "pressure_imag",
                "pressure_amplitude",
                "phase_rad",
            ]
        )
        for theta_index, theta in enumerate(directivity.theta):
            for phi_index, phi in enumerate(directivity.phi):
                pressure = directivity.pressure[theta_index, phi_index]
                writer.writerow(
                    [
                        f"{np.degrees(theta):.10g}",
                        f"{np.degrees(phi):.10g}",
                        f"{pressure.real:.10g}",
                        f"{pressure.imag:.10g}",
                        f"{abs(pressure):.10g}",
                        f"{np.angle(pressure):.10g}",
                    ]
                )
    return destination
