import unittest

from enceinte_acoustique.units import mm_to_meters, meters_to_mm


class UnitConversionTests(unittest.TestCase):
    def test_meters_to_mm(self) -> None:
        self.assertEqual(meters_to_mm(0.4), 400.0)
        self.assertEqual(meters_to_mm(0.015), 15.0)

    def test_mm_to_meters(self) -> None:
        self.assertEqual(mm_to_meters(400.0), 0.4)
        self.assertEqual(mm_to_meters(15.0), 0.015)

    def test_round_trip(self) -> None:
        self.assertAlmostEqual(mm_to_meters(meters_to_mm(0.123)), 0.123)


if __name__ == "__main__":
    unittest.main()
