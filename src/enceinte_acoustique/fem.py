from __future__ import annotations

import csv
import warnings
from dataclasses import dataclass
from math import isfinite, pi
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.linalg import eigh
from scipy.sparse.linalg import MatrixRankWarning, eigsh, spsolve

from .mesh import MeshData
from .units import meters_to_mm

_REFERENCE_GRADIENTS = np.array(
    [
        [-1.0, -1.0, -1.0],
        [1.0, 0.0, 0.0],
        [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0],
    ]
)
_LOCAL_MASS = (np.ones((4, 4)) + np.eye(4)) / 20.0


@dataclass(frozen=True)
class FEMatrices:
    nodes: np.ndarray
    stiffness: sparse.csr_matrix
    mass: sparse.csr_matrix


@dataclass(frozen=True)
class AcousticMode:
    index: int
    eigenvalue: float
    frequency_hz: float
    mode_shape: np.ndarray | None = None


@dataclass(frozen=True)
class PressureResult:
    frequency_hz: float
    source_node: int
    max_pressure: float
    pressures: np.ndarray


def _positive_finite(name: str, value: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} doit être un nombre.") from None
    if not isfinite(result) or result <= 0:
        raise ValueError(f"{name} doit être strictement positif et fini.")
    return result


def assemble_fem_matrices(mesh: MeshData) -> FEMatrices:
    nodes = np.asarray(mesh.nodes, dtype=float)
    tetrahedra = np.asarray(mesh.tetrahedra, dtype=int)
    if nodes.ndim != 2 or nodes.shape[1] != 3:
        raise ValueError("Les nœuds du maillage doivent être des coordonnées 3D.")
    if tetrahedra.ndim != 2 or tetrahedra.shape[1] != 4:
        raise ValueError("Les éléments volumiques doivent être des tétraèdres à quatre nœuds.")
    if len(tetrahedra) == 0:
        raise ValueError("Le maillage ne contient aucun tétraèdre.")
    if np.any(tetrahedra < 0) or np.any(tetrahedra >= len(nodes)):
        raise ValueError("Le maillage contient des indices de nœuds invalides.")

    vertices = nodes[tetrahedra]
    transforms = np.stack(
        (
            vertices[:, 1] - vertices[:, 0],
            vertices[:, 2] - vertices[:, 0],
            vertices[:, 3] - vertices[:, 0],
        ),
        axis=2,
    )
    determinants = np.linalg.det(transforms)
    volumes = np.abs(determinants) / 6.0
    if np.any(volumes <= 1e-14):
        raise ValueError("Le maillage contient des tétraèdres dégénérés.")

    inverse_transforms = np.linalg.inv(transforms)
    gradients = np.einsum("ij,ejk->eik", _REFERENCE_GRADIENTS, inverse_transforms)
    element_stiffness = volumes[:, None, None] * np.einsum(
        "eik,ejk->eij", gradients, gradients
    )
    element_mass = volumes[:, None, None] * _LOCAL_MASS[None, :, :]

    rows = np.repeat(tetrahedra, 4, axis=1).ravel()
    columns = np.tile(tetrahedra, (1, 4)).ravel()
    node_count = len(nodes)
    stiffness = sparse.coo_matrix(
        (element_stiffness.ravel(), (rows, columns)),
        shape=(node_count, node_count),
    ).tocsr()
    mass = sparse.coo_matrix(
        (element_mass.ravel(), (rows, columns)),
        shape=(node_count, node_count),
    ).tocsr()
    stiffness = (stiffness + stiffness.T) * 0.5
    mass = (mass + mass.T) * 0.5
    return FEMatrices(nodes, stiffness, mass)


def compute_modes(
    mesh: MeshData,
    speed_of_sound: float = 343.0,
    mode_count: int = 6,
    with_shapes: bool = False,
) -> list[AcousticMode]:
    sound_speed = _positive_finite("vitesse du son", speed_of_sound)
    if not isinstance(mode_count, int) or mode_count < 1:
        raise ValueError("Le nombre de modes doit être un entier strictement positif.")
    matrices = assemble_fem_matrices(mesh)
    node_count = len(matrices.nodes)
    count = min(mode_count, node_count)

    if node_count <= 250 or count >= node_count - 1:
        result = eigh(
            matrices.stiffness.toarray(),
            matrices.mass.toarray(),
            eigvals_only=not with_shapes,
        )
    else:
        result = eigsh(
            matrices.stiffness,
            k=count,
            M=matrices.mass,
            sigma=-1e-8,
            which="LM",
            return_eigenvectors=with_shapes,
        )

    if with_shapes:
        eigenvalues, eigenvectors = result
        order = np.argsort(eigenvalues)
        eigenvalues = np.asarray(eigenvalues, dtype=float)[order]
        eigenvectors = eigenvectors[:, order]
    else:
        eigenvalues = np.sort(np.asarray(result, dtype=float))
        eigenvectors = None

    scale = max(1.0, float(np.max(np.abs(eigenvalues))))
    if np.any(eigenvalues < -1e-6 * scale):
        raise RuntimeError("Le solveur propre a produit des valeurs propres négatives.")
    eigenvalues = np.where(np.abs(eigenvalues) < 1e-8 * scale, 0.0, eigenvalues)
    selected = eigenvalues[:count]
    selected_shapes = None
    if eigenvectors is not None:
        selected_shapes = eigenvectors[:, :count].copy()
        for index in range(count):
            shape = selected_shapes[:, index]
            pivot = int(np.argmax(np.abs(shape)))
            if shape[pivot] < 0:
                shape *= -1.0
            maximum = float(np.max(np.abs(shape)))
            if maximum > 0:
                shape /= maximum

    return [
        AcousticMode(
            index=index,
            eigenvalue=float(value),
            frequency_hz=float(sound_speed * np.sqrt(max(value, 0.0)) / (2.0 * pi)),
            mode_shape=None if selected_shapes is None else selected_shapes[:, index].copy(),
        )
        for index, value in enumerate(selected)
    ]


def compute_pressure(
    mesh: MeshData,
    frequency_hz: float,
    source_point: tuple[float, float, float],
    speed_of_sound: float = 343.0,
    loss_factor: float = 0.01,
    source_amplitude: float = 1.0,
) -> PressureResult:
    sound_speed = _positive_finite("vitesse du son", speed_of_sound)
    frequency = _positive_finite("fréquence", frequency_hz)
    try:
        damping = float(loss_factor)
        amplitude = float(source_amplitude)
    except (TypeError, ValueError):
        raise ValueError("Le facteur d’amortissement et l’amplitude doivent être des nombres.") from None
    if not isfinite(damping) or damping < 0:
        raise ValueError("Le facteur d’amortissement doit être positif ou nul et fini.")
    if not isfinite(amplitude):
        raise ValueError("L’amplitude de la source doit être finie.")
    source = np.asarray(source_point, dtype=float)
    if source.shape != (3,) or not np.all(np.isfinite(source)):
        raise ValueError("La position de la source doit être un point 3D fini.")

    matrices = assemble_fem_matrices(mesh)
    angular_frequency = 2.0 * pi * frequency
    wavenumber_squared = (angular_frequency / sound_speed) ** 2 * (1.0 + 1j * damping)
    system = (matrices.stiffness - wavenumber_squared * matrices.mass).tocsc()
    source_node = int(np.argmin(np.linalg.norm(matrices.nodes - source, axis=1)))
    load = np.zeros(len(matrices.nodes), dtype=complex)
    load[source_node] = amplitude

    with warnings.catch_warnings():
        warnings.simplefilter("error", MatrixRankWarning)
        try:
            pressures = spsolve(system, load)
        except MatrixRankWarning as error:
            raise RuntimeError(
                "La matrice est singulière. Changez de fréquence ou augmentez l’amortissement."
            ) from error
    if not np.all(np.isfinite(pressures)):
        raise RuntimeError("Le calcul de pression a produit des valeurs non finies.")
    return PressureResult(
        frequency_hz=frequency,
        source_node=source_node,
        max_pressure=float(np.max(np.abs(pressures))),
        pressures=pressures,
    )


def write_pressure_csv(mesh: MeshData, result: PressureResult, output_path: str | Path) -> Path:
    destination = Path(output_path)
    if destination.suffix.lower() != ".csv":
        raise ValueError("Le fichier de pression doit avoir l’extension .csv.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    nodes = np.asarray(mesh.nodes, dtype=float)
    if len(nodes) != len(result.pressures):
        raise ValueError("Le résultat de pression ne correspond pas au maillage.")
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "x_mm",
                "y_mm",
                "z_mm",
                "pressure_real",
                "pressure_imag",
                "pressure_amplitude",
                "phase_rad",
            ]
        )
        for node, pressure in zip(nodes, result.pressures):
            writer.writerow(
                [
                    f"{meters_to_mm(node[0]):.10g}",
                    f"{meters_to_mm(node[1]):.10g}",
                    f"{meters_to_mm(node[2]):.10g}",
                    f"{pressure.real:.10g}",
                    f"{pressure.imag:.10g}",
                    f"{abs(pressure):.10g}",
                    f"{np.angle(pressure):.10g}",
                ]
            )
    return destination
