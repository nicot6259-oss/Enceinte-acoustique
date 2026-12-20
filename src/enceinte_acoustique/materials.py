from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Material:
    key: str
    label: str
    density_kg_m3: float
    youngs_modulus_pa: float
    poisson_ratio: float
    loss_factor: float
    notes: str


MATERIALS: dict[str, Material] = {
    "mdf": Material(
        "mdf",
        "MDF — panneau de fibres de densité moyenne",
        750.0,
        2.5e9,
        0.30,
        0.03,
        "Valeurs indicatives ; propriétés très dépendantes de la fabrication et de l’humidité.",
    ),
    "birch_plywood": Material(
        "birch_plywood",
        "Contreplaqué de bouleau",
        650.0,
        12.0e9,
        0.30,
        0.02,
        "Valeurs indicatives dans le plan du panneau ; vérifier la fiche du fabricant.",
    ),
    "spruce_solid": Material(
        "spruce_solid",
        "Épicéa massif",
        450.0,
        11.0e9,
        0.30,
        0.02,
        "Valeurs dans le sens du fil ; le bois massif est anisotrope.",
    ),
    "pine_solid": Material(
        "pine_solid",
        "Pin massif",
        500.0,
        10.0e9,
        0.30,
        0.025,
        "Valeurs dans le sens du fil ; le bois massif est anisotrope.",
    ),
    "oak_solid": Material(
        "oak_solid",
        "Chêne massif",
        700.0,
        12.0e9,
        0.30,
        0.02,
        "Valeurs dans le sens du fil ; le bois massif est anisotrope.",
    ),
    "particleboard": Material(
        "particleboard",
        "Panneau d’aggloméré",
        650.0,
        2.5e9,
        0.30,
        0.035,
        "Valeurs indicatives ; propriétés variables selon la densité et le traitement.",
    ),
    "poplar_plywood": Material(
        "poplar_plywood",
        "Contreplaqué de peuplier",
        500.0,
        7.0e9,
        0.30,
        0.025,
        "Panneau généralement plus léger ; valeurs indicatives.",
    ),
    "aluminum": Material(
        "aluminum",
        "Aluminium — à titre de comparaison",
        2700.0,
        70.0e9,
        0.33,
        0.001,
        "Matériau métallique de référence pour les prototypes, pas un panneau DIY courant.",
    ),
}


def list_materials() -> tuple[Material, ...]:
    return tuple(MATERIALS.values())


def get_material(key: str) -> Material:
    try:
        return MATERIALS[key]
    except KeyError:
        choices = ", ".join(MATERIALS)
        raise ValueError(f"Matériau inconnu « {key} ». Choisissez parmi : {choices}.") from None
