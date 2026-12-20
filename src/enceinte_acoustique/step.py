from __future__ import annotations

from pathlib import Path

from .geometry import StepGeometry


def step_bounds(path: str | Path) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    geometry = StepGeometry(path)
    try:
        import gmsh
    except ImportError:
        raise RuntimeError("Gmsh est requis pour importer un fichier STEP.") from None
    gmsh.initialize(interruptible=False)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("step_bounds")
        entities = gmsh.model.occ.importShapes(str(geometry.file_path))
        gmsh.model.occ.dilate(entities, 0.0, 0.0, 0.0, 0.001, 0.001, 0.001)
        gmsh.model.occ.synchronize()
        entities = gmsh.model.getEntities()
        if not entities:
            raise ValueError("Le fichier STEP ne contient aucune géométrie importable.")
        boxes = [gmsh.model.occ.getBoundingBox(dim, tag) for dim, tag in entities]
        minimum = tuple(min(box[index] for box in boxes) for index in range(3))
        maximum = tuple(max(box[index + 3] for box in boxes) for index in range(3))
        return minimum, maximum
    finally:
        gmsh.finalize()


def load_step_geometry(path: str | Path) -> StepGeometry:
    geometry = StepGeometry(path)
    return StepGeometry(geometry.file_path, step_bounds(geometry.file_path))
