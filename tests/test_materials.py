import unittest

from enceinte_acoustique.materials import MATERIALS, get_material, list_materials


class MaterialLibraryTests(unittest.TestCase):
    def test_standard_enclosure_materials_are_present(self) -> None:
        self.assertIn("mdf", MATERIALS)
        self.assertIn("birch_plywood", MATERIALS)
        self.assertIn("spruce_solid", MATERIALS)

    def test_material_properties_are_physical(self) -> None:
        for material in list_materials():
            self.assertGreater(material.density_kg_m3, 0.0)
            self.assertGreater(material.youngs_modulus_pa, 0.0)
            self.assertGreater(material.poisson_ratio, -1.0)
            self.assertLess(material.poisson_ratio, 0.5)
            self.assertGreaterEqual(material.loss_factor, 0.0)

    def test_get_material(self) -> None:
        self.assertEqual(get_material("mdf"), MATERIALS["mdf"])
        with self.assertRaises(ValueError):
            get_material("inconnu")

    def test_list_materials(self) -> None:
        self.assertEqual(len(list_materials()), len(MATERIALS))


if __name__ == "__main__":
    unittest.main()
