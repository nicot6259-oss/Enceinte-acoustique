import unittest

from enceinte_acoustique.geometry import BoxGeometry, ExtrudedProfileGeometry, Point2D


class BoxGeometryTests(unittest.TestCase):
    def test_volume(self) -> None:
        geometry = BoxGeometry(0.4, 0.3, 0.5)
        self.assertAlmostEqual(geometry.volume(), 0.06)

    def test_dimensions_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            BoxGeometry(0.4, 0.0, 0.5)

    def test_dimensions_must_be_finite(self) -> None:
        with self.assertRaises(ValueError):
            BoxGeometry(float("inf"), 0.3, 0.5)


class ExtrudedProfileGeometryTests(unittest.TestCase):
    def test_area_and_volume(self) -> None:
        geometry = ExtrudedProfileGeometry(
            (
                Point2D(0.0, 0.0),
                Point2D(0.4, 0.0),
                Point2D(0.4, 0.3),
                Point2D(0.0, 0.3),
            ),
            0.5,
        )
        self.assertAlmostEqual(geometry.area(), 0.12)
        self.assertAlmostEqual(geometry.volume(), 0.06)

    def test_concave_profile_is_supported(self) -> None:
        geometry = ExtrudedProfileGeometry(
            (
                Point2D(0.0, 0.0),
                Point2D(2.0, 0.0),
                Point2D(2.0, 2.0),
                Point2D(1.0, 1.0),
                Point2D(0.0, 2.0),
            ),
            2.0,
        )
        self.assertAlmostEqual(geometry.area(), 3.0)
        self.assertAlmostEqual(geometry.volume(), 6.0)

    def test_profile_requires_three_points(self) -> None:
        with self.assertRaises(ValueError):
            ExtrudedProfileGeometry((Point2D(0.0, 0.0), Point2D(1.0, 0.0)), 1.0)

    def test_consecutive_points_must_differ(self) -> None:
        with self.assertRaises(ValueError):
            ExtrudedProfileGeometry(
                (Point2D(0.0, 0.0), Point2D(0.0, 0.0), Point2D(1.0, 0.0)),
                1.0,
            )

    def test_self_intersecting_profile_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "auto-intersecter"):
            ExtrudedProfileGeometry(
                (
                    Point2D(0.0, 0.0),
                    Point2D(2.0, 1.0),
                    Point2D(0.0, 2.0),
                    Point2D(1.0, 0.0),
                ),
                1.0,
            )

    def test_height_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            ExtrudedProfileGeometry(
                (Point2D(0.0, 0.0), Point2D(1.0, 0.0), Point2D(0.0, 1.0)),
                -1.0,
            )


if __name__ == "__main__":
    unittest.main()
