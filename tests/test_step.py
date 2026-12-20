import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from enceinte_acoustique.bem import surface_from_mesh
from enceinte_acoustique.geometry import StepGeometry
from enceinte_acoustique.mesh import generate_mesh, generate_mesh_data
from enceinte_acoustique.step import load_step_geometry


class StepValidationTests(unittest.TestCase):
    def test_extension_is_required(self) -> None:
        with self.assertRaises(ValueError):
            StepGeometry("enceinte.txt")

    def test_file_must_exist(self) -> None:
        with self.assertRaises(ValueError):
            StepGeometry("fichier-inexistant.step")


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class StepMeshTests(unittest.TestCase):
    def test_step_import_bounds_and_mesh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            step_path = Path(directory) / "box.step"
            import gmsh

            gmsh.initialize(interruptible=False)
            try:
                gmsh.option.setNumber("General.Terminal", 0)
                gmsh.model.occ.addBox(0.0, 0.0, 0.0, 0.4, 0.3, 0.5)
                gmsh.model.occ.synchronize()
                gmsh.write(str(step_path))
            finally:
                gmsh.finalize()

            geometry = load_step_geometry(step_path)
            self.assertIsNotNone(geometry.bounds)
            self.assertAlmostEqual(geometry.volume(), 0.06, places=5)
            mesh = generate_mesh_data(geometry, 0.15)
            self.assertGreater(mesh.node_count, 0)
            self.assertGreater(mesh.tetrahedron_count, 0)
            self.assertGreater(len(mesh.surface_triangles), 0)
            surface = surface_from_mesh(mesh)
            self.assertEqual(surface.normals.shape, (len(mesh.surface_triangles), 3))
            output = Path(directory) / "box.msh"
            result = generate_mesh(geometry, output, 0.15)
            self.assertGreater(result.node_count, 0)
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
