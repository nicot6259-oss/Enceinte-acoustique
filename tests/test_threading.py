import threading
import unittest
from importlib.util import find_spec

from enceinte_acoustique.geometry import BoxGeometry
from enceinte_acoustique.mesh import generate_mesh_data


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class ThreadedGmshTests(unittest.TestCase):
    def test_mesh_generation_in_worker_thread(self) -> None:
        errors = []
        results = []

        def target() -> None:
            try:
                results.append(generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.15))
            except Exception as error:
                errors.append(error)

        thread = threading.Thread(target=target)
        thread.start()
        thread.join(timeout=60)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        self.assertGreater(results[0].node_count, 0)


if __name__ == "__main__":
    unittest.main()
