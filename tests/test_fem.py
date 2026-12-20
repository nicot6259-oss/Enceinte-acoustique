import csv
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

import numpy as np

from enceinte_acoustique.fem import (
    assemble_fem_matrices,
    compute_modes,
    compute_pressure,
    write_pressure_csv,
)
from enceinte_acoustique.geometry import BoxGeometry
from enceinte_acoustique.mesh import MeshData, generate_mesh_data


class FemMatrixTests(unittest.TestCase):
    def test_single_tetrahedron_matrices(self) -> None:
        mesh = MeshData(
            nodes=(
                (0.0, 0.0, 0.0),
                (1.0, 0.0, 0.0),
                (0.0, 1.0, 0.0),
                (0.0, 0.0, 1.0),
            ),
            tetrahedra=((0, 1, 2, 3),),
            surface_triangles=(),
        )
        matrices = assemble_fem_matrices(mesh)
        self.assertAlmostEqual(float(matrices.mass.sum()), 1.0 / 6.0)
        self.assertTrue(np.allclose(matrices.stiffness.sum(axis=1), 0.0, atol=1e-12))

    def test_invalid_mode_count(self) -> None:
        mesh = MeshData(
            nodes=(
                (0.0, 0.0, 0.0),
                (1.0, 0.0, 0.0),
                (0.0, 1.0, 0.0),
                (0.0, 0.0, 1.0),
            ),
            tetrahedra=((0, 1, 2, 3),),
            surface_triangles=(),
        )
        with self.assertRaises(ValueError):
            compute_modes(mesh, mode_count=0)


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class InteriorAcousticTests(unittest.TestCase):
    def test_box_modes_match_analytical_solution(self) -> None:
        length, width, height = 0.4, 0.3, 0.5
        sound_speed = 343.0
        mesh = generate_mesh_data(BoxGeometry(length, width, height), 0.1)
        modes = compute_modes(mesh, speed_of_sound=sound_speed, mode_count=4)
        analytical = []
        for x_index in range(4):
            for y_index in range(4):
                for z_index in range(4):
                    if x_index == y_index == z_index == 0:
                        frequency = 0.0
                    else:
                        frequency = sound_speed / 2.0 * np.sqrt(
                            (x_index / length) ** 2
                            + (y_index / width) ** 2
                            + (z_index / height) ** 2
                        )
                    analytical.append(frequency)
        analytical.sort()
        self.assertAlmostEqual(modes[0].frequency_hz, 0.0, places=6)
        for mode, expected in zip(modes[1:], analytical[1:4]):
            self.assertLess(abs(mode.frequency_hz - expected) / expected, 0.08)

    def test_sparse_modes_solver(self) -> None:
        mesh = generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.08)
        self.assertGreater(mesh.node_count, 250)
        modes = compute_modes(mesh, mode_count=4)
        self.assertAlmostEqual(modes[0].frequency_hz, 0.0, places=6)
        self.assertLess(abs(modes[1].frequency_hz - 343.0) / 343.0, 0.08)

    def test_pressure_response_and_csv(self) -> None:
        mesh = generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.1)
        result = compute_pressure(
            mesh,
            frequency_hz=100.0,
            source_point=(0.2, 0.15, 0.25),
            loss_factor=0.05,
        )
        self.assertTrue(np.all(np.isfinite(result.pressures)))
        self.assertGreater(result.max_pressure, 0.0)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "pressure.csv"
            write_pressure_csv(mesh, result, output)
            with output.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(len(rows), mesh.node_count + 1)
            self.assertEqual(rows[0][0], "x_mm")

    def test_pressure_requires_positive_frequency(self) -> None:
        mesh = generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.15)
        with self.assertRaises(ValueError):
            compute_pressure(mesh, 0.0, (0.2, 0.15, 0.25))


if __name__ == "__main__":
    unittest.main()
