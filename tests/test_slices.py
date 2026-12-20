import unittest
from importlib.util import find_spec

import numpy as np

from enceinte_acoustique.fem import compute_modes
from enceinte_acoustique.geometry import BoxGeometry
from enceinte_acoustique.mesh import MeshData, generate_mesh_data
from enceinte_acoustique.slices import axis_bounds, extract_planar_slice


class SliceValidationTests(unittest.TestCase):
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
        self.shape = np.array([1.0, 0.0, 0.0, 0.0])

    def test_tetrahedron_slice(self) -> None:
        slice_data = extract_planar_slice(self.mesh, self.shape, "z", 0.5)
        self.assertEqual(len(slice_data.triangles), 1)
        self.assertEqual(slice_data.bounds, (0.0, 1.0, 0.0, 1.0))
        self.assertEqual(slice_data.position, 0.5)

    def test_plane_outside_geometry(self) -> None:
        slice_data = extract_planar_slice(self.mesh, self.shape, "z", 2.0)
        self.assertEqual(slice_data.triangles, ())

    def test_invalid_axis(self) -> None:
        with self.assertRaises(ValueError):
            extract_planar_slice(self.mesh, self.shape, "a", 0.5)

    def test_axis_bounds(self) -> None:
        self.assertEqual(axis_bounds(self.mesh, "x"), (0.0, 1.0))
        self.assertEqual(axis_bounds(self.mesh, "z"), (0.0, 1.0))


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class ModeVisualizationTests(unittest.TestCase):
    def test_mode_shapes_and_dynamic_slices(self) -> None:
        mesh = generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.08)
        modes = compute_modes(mesh, mode_count=3, with_shapes=True)
        for mode in modes:
            self.assertIsNotNone(mode.mode_shape)
            self.assertEqual(mode.mode_shape.shape, (mesh.node_count,))
            self.assertAlmostEqual(float(np.max(np.abs(mode.mode_shape))), 1.0)

        mode = modes[1]
        for axis in ("x", "y", "z"):
            minimum, maximum = axis_bounds(mesh, axis)
            slice_data = extract_planar_slice(
                mesh,
                mode.mode_shape,
                axis,
                (minimum + maximum) / 2.0,
            )
            self.assertGreater(len(slice_data.triangles), 0)
            self.assertEqual(slice_data.axis, axis)

    def test_slice_shape_must_match_mesh(self) -> None:
        mesh = generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.15)
        with self.assertRaises(ValueError):
            extract_planar_slice(mesh, np.array([1.0]), "z", 0.25)


if __name__ == "__main__":
    unittest.main()
