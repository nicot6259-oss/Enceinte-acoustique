import unittest
from importlib.util import find_spec

import numpy as np

from enceinte_acoustique.bem import surface_from_mesh
from enceinte_acoustique.geometry import HollowBoxGeometry
from enceinte_acoustique.materials import get_material
from enceinte_acoustique.mesh import MeshData, generate_mesh_data
from enceinte_acoustique.structure import (
    assemble_structural_matrices,
    point_force,
    pressure_load,
    solve_structural_harmonic,
)


class StructuralMatrixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mesh = MeshData(
            nodes=(
                (0.0, 0.0, 0.0),
                (1.0, 0.0, 0.0),
                (0.0, 1.0, 0.0),
                (0.0, 0.0, 1.0),
            ),
            tetrahedra=((0, 1, 2, 3),),
            surface_triangles=(),
        )
        self.material = get_material("mdf")

    def test_rigid_translation_and_mass(self) -> None:
        stiffness, mass = assemble_structural_matrices(self.mesh, self.material)
        translation = np.zeros(12)
        translation[0::3] = 1.0
        residual = np.linalg.norm(stiffness @ translation)
        scale = np.linalg.norm(stiffness.data)
        self.assertLess(residual / scale, 1e-10)
        self.assertAlmostEqual(float(mass.sum()), 3.0 * self.material.density_kg_m3 / 6.0)

    def test_harmonic_point_force(self) -> None:
        result = solve_structural_harmonic(
            self.mesh,
            self.material,
            10.0,
            point_force(self.mesh, 0, (0.0, 0.0, 1.0)),
        )
        self.assertTrue(np.all(np.isfinite(result.displacements)))
        self.assertGreater(result.max_displacement, 0.0)
        self.assertTrue(
            np.allclose(
                result.velocities,
                1j * 2.0 * np.pi * 10.0 * result.displacements,
            )
        )


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class HollowBoxStructureTests(unittest.TestCase):
    def test_mdf_shell_under_pressure(self) -> None:
        geometry = HollowBoxGeometry(0.4, 0.3, 0.5, 0.015)
        mesh = generate_mesh_data(geometry, 0.1)
        surface = surface_from_mesh(mesh)
        mask = np.abs(surface.centroids[:, 2] - np.max(surface.centroids[:, 2])) < 1e-8
        load = pressure_load(mesh, 100.0, mask)
        result = solve_structural_harmonic(mesh, get_material("mdf"), 50.0, load)
        self.assertTrue(np.all(np.isfinite(result.displacements)))
        self.assertGreater(result.max_displacement, 0.0)
        self.assertGreater(result.max_velocity, 0.0)

    def test_wall_thickness_must_fit(self) -> None:
        with self.assertRaises(ValueError):
            HollowBoxGeometry(0.4, 0.3, 0.5, 0.2)


if __name__ == "__main__":
    unittest.main()
