# Enceinte acoustique

Application desktop pour la conception et la simulation acoustique d’enceintes DIY.

## Phase 1 — géométrie et maillage

La première version permet de :

- définir une enceinte par une boîte paramétrique ;
- dessiner un profil 2D fermé et le faire extruder selon une hauteur ;
- contrôler le volume de la géométrie ;
- visualiser un aperçu filaire ;
- générer et enregistrer un maillage 3D au format Gmsh `.msh`.

Toutes les dimensions sont exprimées en mètres. Les points d’un profil doivent être ordonnés le long de son contour, sans auto-intersection. Le maillage représente le volume de la géométrie ; l’épaisseur des parois et le couplage vibroacoustique seront ajoutés dans les phases suivantes.

## Installation

Python 3.11 ou supérieur est requis.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
enceinte-acoustique
```

Sous Windows, activez l’environnement avec `.venv\Scripts\activate`.

## Utilisation

1. Choisissez **Boîte paramétrique** ou **Profil extrudé**.
2. Renseignez les dimensions ou les coordonnées des points.
3. Cliquez sur **Aperçu géométrie** pour contrôler la forme et le volume.
4. Réglez la taille de maille, puis cliquez sur **Générer le maillage…**.
5. Choisissez le fichier `.msh` de destination.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Les tests de maillage sont ignorés si Gmsh n’est pas installé.

## Feuille de route

- **Phase 2** : FEM pour les modes et la pression acoustique intérieure.
- **Phase 3** : BEM pour le rayonnement et la directivité extérieurs.
- **Phase 4** : import CAO STL/STEP.
- **Phase 5** : couplage vibroacoustique avec vibrations des parois et modèle du haut-parleur.
