from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from .geometry import BoxGeometry, ExtrudedProfileGeometry, Geometry


@dataclass(frozen=True)
class MeshResult:
    node_count: int
    volume_element_count: int
    surface_element_count: int
    output_path: Path


def _add_extruded_profile(gmsh, geometry: ExtrudedProfileGeometry, mesh_size: float) -> None:
    point_tags = [
        gmsh.model.geo.addPoint(point.x, point.y, 0.0, mesh_size)
        for point in geometry.points
    ]
    line_tags = [
        gmsh.model.geo.addLine(
            point_tags[index],
            point_tags[(index + 1) % len(point_tags)],
        )
        for index in range(len(point_tags))
    ]
    curve_loop = gmsh.model.geo.addCurveLoop(line_tags)
    surface = gmsh.model.geo.addPlaneSurface([curve_loop])
    gmsh.model.geo.extrude([(2, surface)], 0.0, 0.0, geometry.height)


def generate_mesh(
    geometry: Geometry,
    output_path: str | Path,
    mesh_size: float = 0.05,
) -> MeshResult:
    if not isinstance(geometry, (BoxGeometry, ExtrudedProfileGeometry)):
        raise TypeError("Type de géométrie non pris en charge.")
    try:
        size = float(mesh_size)
    except (TypeError, ValueError):
        raise ValueError("La taille de maille doit être un nombre.") from None
    if not isfinite(size) or size <= 0:
        raise ValueError("La taille de maille doit être strictement positive et finie.")
    destination = Path(output_path)
    if destination.suffix.lower() != ".msh":
        raise ValueError("Le fichier de maillage doit avoir l’extension .msh.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        import gmsh
    except ImportError:
        raise RuntimeError(
            "Gmsh est requis pour générer le maillage. Installez les dépendances du projet."
        ) from None

    gmsh.initialize()
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("enceinte")
        if isinstance(geometry, BoxGeometry):
            gmsh.model.occ.addBox(
                0.0,
                0.0,
                0.0,
                geometry.length,
                geometry.width,
                geometry.height,
            )
            gmsh.model.occ.synchronize()
        else:
            _add_extruded_profile(gmsh, geometry, size)
            gmsh.model.geo.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMin", size)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.model.mesh.generate(3)
        gmsh.write(str(destination))
        node_tags, _, _ = gmsh.model.mesh.getNodes()
        _, volume_tags, _ = gmsh.model.mesh.getElements(3)
        _, surface_tags, _ = gmsh.model.mesh.getElements(2)
        return MeshResult(
            node_count=len(node_tags),
            volume_element_count=sum(len(tags) for tags in volume_tags),
            surface_element_count=sum(len(tags) for tags in surface_tags),
            output_path=destination,
        )
    finally:
        gmsh.finalize()
