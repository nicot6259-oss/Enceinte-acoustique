from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from .geometry import BoxGeometry, ExtrudedProfileGeometry, Geometry, HollowBoxGeometry, StepGeometry


@dataclass(frozen=True)
class MeshResult:
    node_count: int
    volume_element_count: int
    surface_element_count: int
    output_path: Path


@dataclass(frozen=True)
class MeshData:
    nodes: tuple[tuple[float, float, float], ...]
    tetrahedra: tuple[tuple[int, int, int, int], ...]
    surface_triangles: tuple[tuple[int, int, int], ...]

    @property
    def node_count(self) -> int:
        return len(self.nodes)

    @property
    def tetrahedron_count(self) -> int:
        return len(self.tetrahedra)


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


def _validate_geometry_and_size(geometry: Geometry, mesh_size: float) -> float:
    if not isinstance(geometry, (BoxGeometry, ExtrudedProfileGeometry, HollowBoxGeometry, StepGeometry)):
        raise TypeError("Type de géométrie non pris en charge.")
    try:
        size = float(mesh_size)
    except (TypeError, ValueError):
        raise ValueError("La taille de maille doit être un nombre.") from None
    if not isfinite(size) or size <= 0:
        raise ValueError("La taille de maille doit être strictement positive et finie.")
    return size


def _import_gmsh():
    try:
        import gmsh
    except ImportError:
        raise RuntimeError(
            "Gmsh est requis pour générer le maillage. Installez les dépendances du projet."
        ) from None
    return gmsh


@contextmanager
def _meshed_model(geometry: Geometry, mesh_size: float):
    size = _validate_geometry_and_size(geometry, mesh_size)
    gmsh = _import_gmsh()
    gmsh.initialize(interruptible=False)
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
        elif isinstance(geometry, ExtrudedProfileGeometry):
            _add_extruded_profile(gmsh, geometry, size)
            gmsh.model.geo.synchronize()
        elif isinstance(geometry, HollowBoxGeometry):
            outer = gmsh.model.occ.addBox(
                0.0,
                0.0,
                0.0,
                geometry.length,
                geometry.width,
                geometry.height,
            )
            thickness = geometry.wall_thickness
            inner = gmsh.model.occ.addBox(
                thickness,
                thickness,
                thickness,
                geometry.length - 2.0 * thickness,
                geometry.width - 2.0 * thickness,
                geometry.height - 2.0 * thickness,
            )
            gmsh.model.occ.cut([(3, outer)], [(3, inner)])
            gmsh.model.occ.synchronize()
        else:
            entities = gmsh.model.occ.importShapes(str(geometry.file_path))
            gmsh.model.occ.dilate(entities, 0.0, 0.0, 0.0, 0.001, 0.001, 0.001)
            gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMin", size)
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.model.mesh.generate(3)
        yield gmsh
    finally:
        gmsh.finalize()


def _extract_elements(gmsh, dimension: int, element_type: int, nodes_per_element: int, index_by_tag: dict[int, int]):
    element_types, _, element_node_tags = gmsh.model.mesh.getElements(dimension)
    elements = []
    for current_type, tags in zip(element_types, element_node_tags):
        if int(current_type) != element_type:
            continue
        flat_tags = [int(tag) for tag in tags]
        for start in range(0, len(flat_tags), nodes_per_element):
            elements.append(
                tuple(index_by_tag[tag] for tag in flat_tags[start : start + nodes_per_element])
            )
    return tuple(elements)


def generate_mesh_data(geometry: Geometry, mesh_size: float = 0.05) -> MeshData:
    with _meshed_model(geometry, mesh_size) as gmsh:
        node_tags, coordinates, _ = gmsh.model.mesh.getNodes()
        index_by_tag = {int(tag): index for index, tag in enumerate(node_tags)}
        nodes = tuple(
            (
                float(coordinates[3 * index]),
                float(coordinates[3 * index + 1]),
                float(coordinates[3 * index + 2]),
            )
            for index in range(len(node_tags))
        )
        tetrahedra = _extract_elements(gmsh, 3, 4, 4, index_by_tag)
        if not tetrahedra:
            raise RuntimeError("Le maillage ne contient pas de tétraèdres à quatre nœuds.")
        surface_triangles = _extract_elements(gmsh, 2, 2, 3, index_by_tag)
        return MeshData(nodes, tetrahedra, surface_triangles)


def generate_mesh(
    geometry: Geometry,
    output_path: str | Path,
    mesh_size: float = 0.05,
) -> MeshResult:
    size = _validate_geometry_and_size(geometry, mesh_size)
    destination = Path(output_path)
    if destination.suffix.lower() != ".msh":
        raise ValueError("Le fichier de maillage doit avoir l’extension .msh.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with _meshed_model(geometry, size) as gmsh:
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
