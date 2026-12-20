import csv
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

import numpy as np

from enceinte_acoustique.bem import (
    BEMSurface,
    DriverModel,
    compute_directivity,
    cone_velocity,
    evaluate_bem_field,
    solve_bem,
    solve_bem_surface,
    write_directivity_csv,
)
from enceinte_acoustique.geometry import BoxGeometry
from enceinte_acoustique.mesh import generate_mesh_data


def sphere_surface(radius: float, theta_count: int, phi_count: int) -> BEMSurface:
    centroids = []
    normals = []
    areas = []
    for theta_index in range(theta_count):
        theta0 = theta_index * np.pi / theta_count
        theta1 = (theta_index + 1) * np.pi / theta_count
        for phi_index in range(phi_count):
            phi0 = phi_index * 2.0 * np.pi / phi_count
            phi1 = (phi_index + 1) * 2.0 * np.pi / phi_count

            def point(theta: float, phi: float) -> np.ndarray:
                return radius * np.array(
                    [np.sin(theta) * np.cos(phi), np.sin(theta) * np.sin(phi), np.cos(theta)]
                )

            vertices = (
                point(theta0, phi0),
                point(theta1, phi0),
                point(theta1, phi1),
                point(theta0, phi1),
            )
            for triangle in ((vertices[0], vertices[1], vertices[2]), (vertices[0], vertices[2], vertices[3])):
                triangle = np.asarray(triangle)
                cross = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
                area = 0.5 * np.linalg.norm(cross)
                if area < 1e-12:
                    continue
                centroid = np.mean(triangle, axis=0)
                normal = cross / (2.0 * area)
                if np.dot(normal, centroid) < 0:
                    normal = -normal
                centroids.append(centroid)
                normals.append(normal)
                areas.append(area)
    return BEMSurface(np.asarray(centroids), np.asarray(normals), np.asarray(areas))


class DriverModelTests(unittest.TestCase):
    def test_cone_resonance(self) -> None:
        driver = DriverModel("z", "max", (0.0, 0.0), 0.05, 50.0, 0.5, 0.01, 2.0)
        velocity = cone_velocity(driver, 50.0)
        self.assertAlmostEqual(abs(velocity), 0.01)


class SphereBEMTests(unittest.TestCase):
    def test_sphere_matches_analytical_solution(self) -> None:
        radius = 0.1
        frequency = 100.0
        wavenumber = 2.0 * np.pi * frequency / 343.0
        surface_pressure = 1.0
        normal_derivative_value = surface_pressure * (1j * wavenumber - 1.0 / radius)
        surface = sphere_surface(radius, 8, 16)
        derivative = np.full(len(surface.centroids), normal_derivative_value, dtype=complex)
        pressure = solve_bem_surface(surface, derivative, frequency)
        self.assertLess(abs(np.mean(pressure) - surface_pressure), 0.1)
        point = np.array([[0.0, 0.0, 2.0 * radius]])
        value = evaluate_bem_field(surface, pressure, derivative, point, frequency)[0]
        exact = radius * np.exp(1j * wavenumber * radius) / (2.0 * radius)
        self.assertLess(abs(value / exact - 1.0), 0.15)


@unittest.skipUnless(find_spec("gmsh"), "Gmsh n’est pas installé")
class BoxBEMTests(unittest.TestCase):
    def test_box_bem_directivity_and_csv(self) -> None:
        mesh = generate_mesh_data(BoxGeometry(0.4, 0.3, 0.5), 0.1)
        driver = DriverModel("z", "max", (0.2, 0.15), 0.075, 50.0, 0.5, 0.01)
        result = solve_bem(mesh, driver, 100.0)
        self.assertTrue(np.all(np.isfinite(result.pressure)))
        self.assertGreater(np.count_nonzero(result.normal_derivative), 0)
        directivity = compute_directivity(result, 1.0)
        self.assertEqual(directivity.pressure.shape, (37, 72))
        self.assertTrue(np.all(np.isfinite(directivity.pressure)))
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "directivity.csv"
            write_directivity_csv(directivity, output)
            with output.open(newline="", encoding="utf-8") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(len(rows), 37 * 72 + 1)


if __name__ == "__main__":
    unittest.main()
