from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import TypeAlias


def _finite(name: str, value: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} doit être un nombre.") from None
    if not isfinite(result):
        raise ValueError(f"{name} doit être fini.")
    return result


def _positive(name: str, value: float) -> float:
    result = _finite(name, value)
    if result <= 0:
        raise ValueError(f"{name} doit être strictement positif.")
    return result


@dataclass(frozen=True)
class Point2D:
    x: float
    y: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "x", _finite("x", self.x))
        object.__setattr__(self, "y", _finite("y", self.y))


@dataclass(frozen=True)
class BoxGeometry:
    length: float
    width: float
    height: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "length", _positive("longueur", self.length))
        object.__setattr__(self, "width", _positive("largeur", self.width))
        object.__setattr__(self, "height", _positive("hauteur", self.height))

    def volume(self) -> float:
        return self.length * self.width * self.height


def _signed_area(points: tuple[Point2D, ...]) -> float:
    return 0.5 * sum(
        point.x * points[(index + 1) % len(points)].y
        - points[(index + 1) % len(points)].x * point.y
        for index, point in enumerate(points)
    )


def _orientation(a: Point2D, b: Point2D, c: Point2D) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _on_segment(a: Point2D, b: Point2D, point: Point2D) -> bool:
    return (
        min(a.x, b.x) <= point.x <= max(a.x, b.x)
        and min(a.y, b.y) <= point.y <= max(a.y, b.y)
    )


def _segments_intersect(a: Point2D, b: Point2D, c: Point2D, d: Point2D) -> bool:
    o1 = _orientation(a, b, c)
    o2 = _orientation(a, b, d)
    o3 = _orientation(c, d, a)
    o4 = _orientation(c, d, b)
    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and (
        (o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)
    ):
        return True
    if o1 == 0 and _on_segment(a, b, c):
        return True
    if o2 == 0 and _on_segment(a, b, d):
        return True
    if o3 == 0 and _on_segment(c, d, a):
        return True
    if o4 == 0 and _on_segment(c, d, b):
        return True
    return False


def _has_self_intersection(points: tuple[Point2D, ...]) -> bool:
    count = len(points)
    for first in range(count):
        a = points[first]
        b = points[(first + 1) % count]
        for second in range(first + 1, count):
            if second == first or (second + 1) % count == first:
                continue
            if (second + 1) % count == first or second == (first + 1) % count:
                continue
            c = points[second]
            d = points[(second + 1) % count]
            if _segments_intersect(a, b, c, d):
                return True
    return False


@dataclass(frozen=True)
class ExtrudedProfileGeometry:
    points: tuple[Point2D, ...]
    height: float

    def __post_init__(self) -> None:
        points = tuple(self.points)
        if len(points) < 3:
            raise ValueError("Le profil doit contenir au moins trois points.")
        if any(not isinstance(point, Point2D) for point in points):
            raise ValueError("Le profil doit être composé de points 2D.")
        object.__setattr__(self, "points", points)
        object.__setattr__(self, "height", _positive("hauteur", self.height))
        for index, point in enumerate(points):
            if point == points[(index + 1) % len(points)]:
                raise ValueError("Deux points consécutifs du profil sont identiques.")
        if _signed_area(points) == 0:
            raise ValueError("Le profil doit avoir une aire non nulle.")
        if _has_self_intersection(points):
            raise ValueError("Le profil ne doit pas s’auto-intersecter.")

    def area(self) -> float:
        return abs(_signed_area(self.points))

    def volume(self) -> float:
        return self.area() * self.height


@dataclass(frozen=True)
class HollowBoxGeometry:
    length: float
    width: float
    height: float
    wall_thickness: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "length", _positive("longueur", self.length))
        object.__setattr__(self, "width", _positive("largeur", self.width))
        object.__setattr__(self, "height", _positive("hauteur", self.height))
        object.__setattr__(self, "wall_thickness", _positive("épaisseur de paroi", self.wall_thickness))
        if 2.0 * self.wall_thickness >= min(self.length, self.width, self.height):
            raise ValueError("L’épaisseur de paroi est trop grande pour cette boîte.")

    def volume(self) -> float:
        inner_length = self.length - 2.0 * self.wall_thickness
        inner_width = self.width - 2.0 * self.wall_thickness
        inner_height = self.height - 2.0 * self.wall_thickness
        return self.length * self.width * self.height - inner_length * inner_width * inner_height


@dataclass(frozen=True)
class StepGeometry:
    file_path: Path
    bounds: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None

    def __post_init__(self) -> None:
        path = Path(self.file_path)
        object.__setattr__(self, "file_path", path)
        if path.suffix.lower() not in (".step", ".stp"):
            raise ValueError("Le fichier CAO doit avoir l’extension .step ou .stp.")
        if not path.is_file():
            raise ValueError(f"Fichier STEP introuvable : {path}")
        if self.bounds is not None:
            minimum, maximum = self.bounds
            if len(minimum) != 3 or len(maximum) != 3:
                raise ValueError("Les bounds STEP doivent contenir trois coordonnées.")
            if any(maximum[index] < minimum[index] for index in range(3)):
                raise ValueError("Les bounds STEP sont invalides.")

    def volume(self) -> float:
        if self.bounds is None:
            raise ValueError("Les bounds du fichier STEP ne sont pas calculés.")
        minimum, maximum = self.bounds
        return float(
            (maximum[0] - minimum[0])
            * (maximum[1] - minimum[1])
            * (maximum[2] - minimum[2])
        )


Geometry: TypeAlias = BoxGeometry | ExtrudedProfileGeometry | HollowBoxGeometry | StepGeometry
