import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from enceinte_acoustique.geometry import BoxGeometry, ExtrudedProfileGeometry, Point2D
from enceinte_acoustique.mesh import generate_mesh


class MeshValidationTests(unittest.TestCase):
    def test_output_must_be_msh(self) -> None:
        with self.assertRaises(ValueError):
            generate_mesh(BoxGeometry(0.4, 0.3, 0.5), "enceinte.vtk")

    def test_mesh_size_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            generate_mesh(BoxGeometry(0.4, 0.3, 0.5), "enceinte.msh", 0.0)


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class GmshMeshTests(unittest.TestCase):
    def test_box_mesh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "box.msh"
            result = generate_mesh(BoxGeometry(0.4, 0.3, 0.5), output, 0.1)
            self.assertGreater(result.node_count, 0)
            self.assertGreater(result.volume_element_count, 0)
            self.assertGreater(result.surface_element_count, 0)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)

    def test_extruded_profile_mesh(self) -> None:
        geometry = ExtrudedProfileGeometry(
            (
                Point2D(0.0, 0.0),
                Point2D(0.4, 0.0),
                Point2D(0.4, 0.3),
                Point2D(0.0, 0.3),
            ),
            0.5,
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "profile.msh"
            result = generate_mesh(geometry, output, 0.1)
            self.assertGreater(result.node_count, 0)
            self.assertGreater(result.volume_element_count, 0)
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
