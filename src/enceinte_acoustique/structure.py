from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, pi

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve

from .bem import surface_from_mesh
from .materials import Material
from .mesh import MeshData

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
class StructuralResult:
    frequency_hz: float
    displacements: np.ndarray
    velocities: np.ndarray
    max_displacement: float
    max_velocity: float


def assemble_structural_matrices(mesh: MeshData, material: Material) -> tuple[sparse.csr_matrix, sparse.csr_matrix]:
    nodes = np.asarray(mesh.nodes, dtype=float)
    tetrahedra = np.asarray(mesh.tetrahedra, dtype=int)
    if nodes.ndim != 2 or nodes.shape[1] != 3:
        raise ValueError("Les nœuds doivent être des coordonnées 3D.")
    if tetrahedra.ndim != 2 or tetrahedra.shape[1] != 4 or len(tetrahedra) == 0:
        raise ValueError("Le maillage structurel doit contenir des tétraèdres.")
    if material.youngs_modulus_pa <= 0 or material.density_kg_m3 <= 0:
        raise ValueError("Le module d’Young et la masse volumique doivent être positifs.")
    if not -1.0 < material.poisson_ratio < 0.5:
        raise ValueError("Le coefficient de Poisson doit être compris entre -1 et 0,5.")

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

    element_count = len(tetrahedra)
    strain_displacement = np.zeros((element_count, 6, 12))
    for index in range(4):
        nx = gradients[:, index, 0]
        ny = gradients[:, index, 1]
        nz = gradients[:, index, 2]
        strain_displacement[:, 0, 3 * index] = nx
        strain_displacement[:, 1, 3 * index + 1] = ny
        strain_displacement[:, 2, 3 * index + 2] = nz
        strain_displacement[:, 3, 3 * index] = ny
        strain_displacement[:, 3, 3 * index + 1] = nx
        strain_displacement[:, 4, 3 * index + 1] = nz
        strain_displacement[:, 4, 3 * index + 2] = ny
        strain_displacement[:, 5, 3 * index] = nz
        strain_displacement[:, 5, 3 * index + 2] = nx

    young = material.youngs_modulus_pa
    poisson = material.poisson_ratio
    lame_lambda = young * poisson / ((1.0 + poisson) * (1.0 - 2.0 * poisson))
    lame_mu = young / (2.0 * (1.0 + poisson))
    elasticity = np.array(
        [
            [lame_lambda + 2.0 * lame_mu, lame_lambda, lame_lambda, 0.0, 0.0, 0.0],
            [lame_lambda, lame_lambda + 2.0 * lame_mu, lame_lambda, 0.0, 0.0, 0.0],
            [lame_lambda, lame_lambda, lame_lambda + 2.0 * lame_mu, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, lame_mu, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, lame_mu, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, lame_mu],
        ]
    )
    element_stiffness = volumes[:, None, None] * np.einsum(
        "eji,jk,ekl->eil", strain_displacement, elasticity, strain_displacement
    )
    scalar_mass = material.density_kg_m3 * volumes[:, None, None] * _LOCAL_MASS[None, :, :]
    element_mass = np.zeros((element_count, 12, 12))
    for first in range(4):
        for second in range(4):
            for component in range(3):
                element_mass[:, 3 * first + component, 3 * second + component] = scalar_mass[
                    :, first, second
                ]

    element_dofs = (tetrahedra[:, :, None] * 3 + np.arange(3)[None, None, :]).reshape(
        element_count, 12
    )
    rows = np.repeat(element_dofs, 12, axis=1).ravel()
    columns = np.tile(element_dofs, (1, 12)).ravel()
    node_count = len(nodes)
    stiffness = sparse.coo_matrix(
        (element_stiffness.ravel(), (rows, columns)),
        shape=(3 * node_count, 3 * node_count),
    ).tocsr()
    mass = sparse.coo_matrix(
        (element_mass.ravel(), (rows, columns)),
        shape=(3 * node_count, 3 * node_count),
    ).tocsr()
    stiffness = (stiffness + stiffness.T) * 0.5
    mass = (mass + mass.T) * 0.5
    return stiffness, mass


def point_force(mesh: MeshData, node_index: int, force: tuple[complex, complex, complex]) -> np.ndarray:
    if not 0 <= node_index < len(mesh.nodes):
        raise ValueError("Le nœud de force est invalide.")
    load = np.zeros(3 * len(mesh.nodes), dtype=complex)
    load[3 * node_index : 3 * node_index + 3] = np.asarray(force, dtype=complex)
    return load


def pressure_load(
    mesh: MeshData,
    pressure: complex,
    triangle_mask: np.ndarray | None = None,
) -> np.ndarray:
    if not np.isfinite(pressure):
        raise ValueError("La pression doit être finie.")
    surface = surface_from_mesh(mesh)
    triangles = np.asarray(mesh.surface_triangles, dtype=int)
    if triangle_mask is None:
        triangle_mask = np.ones(len(triangles), dtype=bool)
    triangle_mask = np.asarray(triangle_mask, dtype=bool)
    if triangle_mask.shape != (len(triangles),):
        raise ValueError("Le masque de triangles ne correspond pas à la surface.")
    load = np.zeros(3 * len(mesh.nodes), dtype=complex)
    for index in np.flatnonzero(triangle_mask):
        force = -pressure * surface.areas[index] * surface.normals[index] / 3.0
        for node in triangles[index]:
            load[3 * node : 3 * node + 3] += force
    return load


def solve_structural_harmonic(
    mesh: MeshData,
    material: Material,
    frequency_hz: float,
    load: np.ndarray,
    loss_factor: float | None = None,
) -> StructuralResult:
    try:
        frequency = float(frequency_hz)
    except (TypeError, ValueError):
        raise ValueError("La fréquence doit être un nombre.") from None
    if not isfinite(frequency) or frequency <= 0:
        raise ValueError("La fréquence doit être strictement positive et finie.")
    damping = material.loss_factor if loss_factor is None else float(loss_factor)
    if not isfinite(damping) or damping < 0:
        raise ValueError("Le facteur de perte doit être positif ou nul et fini.")
    load = np.asarray(load, dtype=complex)
    if load.shape != (3 * len(mesh.nodes),):
        raise ValueError("Le vecteur de charge ne correspond pas au maillage structurel.")
    stiffness, mass = assemble_structural_matrices(mesh, material)
    angular_frequency = 2.0 * pi * frequency
    dynamic_stiffness = (
        stiffness * (1.0 + 1j * damping) - angular_frequency**2 * mass
    ).tocsc()
    displacement = spsolve(dynamic_stiffness, load)
    if not np.all(np.isfinite(displacement)):
        raise RuntimeError("La résolution structurelle a produit des valeurs non finies.")
    velocity = 1j * angular_frequency * displacement
    displacements = displacement.reshape(-1, 3)
    velocities = velocity.reshape(-1, 3)
    return StructuralResult(
        frequency_hz=frequency,
        displacements=displacements,
        velocities=velocities,
        max_displacement=float(np.max(np.linalg.norm(displacements, axis=1))),
        max_velocity=float(np.max(np.linalg.norm(velocities, axis=1))),
    )
