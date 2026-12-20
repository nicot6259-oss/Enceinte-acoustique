# Enceinte acoustique

Application desktop pour la conception et la simulation acoustique d’enceintes DIY.

## Phase 1 — géométrie et maillage

La première version permet de :

- définir une enceinte par une boîte paramétrique ;
- dessiner un profil 2D fermé et le faire extruder selon une hauteur ;
- contrôler le volume de la géométrie ;
- visualiser un aperçu filaire ;
- générer et enregistrer un maillage 3D au format Gmsh `.msh`.

Toutes les dimensions sont exprimées en mètres. Les points d’un profil doivent être ordonnés le long de son contour, sans auto-intersection. Le maillage représente le volume de la géométrie.

## Phase 2 — FEM acoustique intérieure

La phase 2 ajoute une FEM tétraédrique P1 pour une cavité fermée à parois rigides :

- calcul des modes propres acoustiques et de leurs fréquences ;
- prise en compte de la vitesse du son et du nombre de modes demandés ;
- calcul d’une réponse harmonique amortie à une source ponctuelle placée au centre de la géométrie ;
- export de la pression intérieure normalisée dans un fichier CSV avec coordonnées, amplitude et phase.

La condition aux limites de paroi rigide est naturelle dans la formulation FEM. Le mode statique à 0 Hz est inclus dans les résultats. La pression est normalisée : la calibration absolue avec un haut-parleur nécessite le modèle du pilote prévu dans la phase 4. Les vibrations des parois et le couplage intérieur/extérieur seront traités dans la phase 6.

## Phase 3 — visualisation des modes

La phase 3 ajoute une fenêtre de visualisation des formes modales :

- calcul et normalisation des vecteurs propres ;
- sélection du mode et de l’orientation du plan de coupe X, Y ou Z ;
- curseur pour déplacer dynamiquement le plan dans la géométrie ;
- affichage des triangles de coupe avec une échelle bleu-blanc-rouge pour la pression normalisée.

## Phase 4 — BEM extérieure et haut-parleur à cône

La phase 4 ajoute le rayonnement acoustique extérieur par éléments de bord :

- discrétisation de la surface de l’enceinte avec normales sortantes ;
- parois rigides et condition de vitesse normale sur le haut-parleur ;
- modèle de cône équivalent avec fréquence de résonance `fs`, `Qts`, échelle de vitesse et tension réglables ;
- calcul de la pression de surface et de la directivité extérieure ;
- export de la directivité dans un fichier CSV.

Le cône est représenté par un piston équivalent sur la face choisie ; sa géométrie de cône n’est pas maillée. Pour une calibration absolue, utilisez les paramètres constructeur du haut-parleur.

## Phase 5 — import de géométries STEP

La phase 5 ajoute un onglet **Fichier STEP** :

- sélection de fichiers `.step` ou `.stp` ;
- import CAO via le moteur OpenCascade de Gmsh ;
- calcul des bounds et aperçu de la boîte englobante ;
- génération du maillage 3D, puis utilisation dans les simulations FEM et BEM.

La géométrie peut être conçue dans un logiciel libre et exportée au format STEP.

## Phase 6 préparatoire — solveur structurel 3D

Cette étape prépare la vibroacoustique complète avec :

- une géométrie `HollowBoxGeometry` représentant une coque de paroi avec épaisseur ;
- une FEM élastique tétraédrique P1 pour les déplacements et les vitesses ;
- les propriétés des matériaux de la bibliothèque ;
- une réponse harmonique amortie avec charges de pression ou de force ponctuelle ;
- un dialogue **Tester la structure d’enceinte** pour tester une coque MDF ou un autre matériau.

Le couplage structure–acoustique complet et la visualisation combinée FEM/BEM restent à implémenter. L’intégration et le test de votre propre STEP des parois restent à votre main.

## Unités

L’interface affiche les dimensions en **millimètres**, et les coordonnées des fichiers CSV de pression sont aussi exprimées en mm. Les calculs physiques restent en **unités SI** — mètres, secondes, kilogrammes — pour garantir la cohérence de la FEM, de la BEM et de la structure. Les fichiers de maillage `.msh` sont générés en mètres. Les fichiers STEP sont importés par OpenCascade en mm, puis normalisés en mètres avant le maillage et les simulations.

## Installation

Python 3.11 ou supérieur est requis.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
enceinte-acoustique
```

Sous Windows, activez l’environnement avec `.venv\Scripts\activate`. Sous Linux, Gmsh et Qt peuvent nécessiter des bibliothèques système ; le workflow CI les installe explicitement.

## Utilisation

1. Choisissez **Boîte paramétrique** ou **Profil extrudé**.
2. Renseignez les dimensions en mm ou les coordonnées des points en mm.
3. Cliquez sur **Aperçu géométrie** pour contrôler la forme et le volume.
4. Réglez la taille de maille, puis cliquez sur **Générer le maillage…** pour enregistrer un fichier `.msh`.
5. Pour les modes intérieurs, réglez le nombre de modes et la vitesse du son, puis cliquez sur **Calculer les modes FEM…**.
6. Pour la pression intérieure, réglez la fréquence et l’amortissement, cliquez sur **Calculer la pression FEM…**, puis choisissez le fichier CSV de destination.
7. Pour visualiser un mode, cliquez sur **Visualiser les modes en coupes…**, choisissez le mode et l’axe, puis déplacez le curseur de position.
8. Pour le rayonnement extérieur, cliquez sur **Calculer le rayonnement BEM…**, réglez le cône équivalent et la fréquence, lancez le calcul, puis exportez la directivité CSV.
9. Pour utiliser une géométrie externe, ouvrez l’onglet **Fichier STEP**, sélectionnez le fichier `.step` ou `.stp`, puis lancez le maillage ou une simulation.
10. Pour tester la réponse structurelle d’une coque, cliquez sur **Tester la structure d’enceinte…**, choisissez le matériau et les dimensions, puis lancez le calcul.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Les tests de maillage, de FEM, de coupes, de BEM, de STEP et de structure sont ignorés si Gmsh n’est pas installé. La validation FEM compare les fréquences d’une boîte avec la solution analytique ; la BEM est validée sur une sphère avec une solution analytique.

## Bibliothèque de matériaux

La bibliothèque Python `enceinte_acoustique.materials` fournit des propriétés en unités SI pour les matériaux courants d’enceinte :

| Clé | Matériau | Densité (kg/m³) | Module d’Young (GPa) |
|---|---|---:|---:|
| `mdf` | MDF | 750 | 2,5 |
| `birch_plywood` | Contreplaqué de bouleau | 650 | 12 |
| `spruce_solid` | Épicéa massif | 450 | 11 |
| `pine_solid` | Pin massif | 500 | 10 |
| `oak_solid` | Chêne massif | 700 | 12 |
| `particleboard` | Panneau d’aggloméré | 650 | 2,5 |
| `poplar_plywood` | Contreplaqué de peuplier | 500 | 7 |
| `aluminum` | Aluminium, à titre de comparaison | 2700 | 70 |

Chaque matériau contient aussi un coefficient de Poisson et un facteur de perte indicatif. Ces valeurs sont des ordres de grandeur pour la conception ; le bois est anisotrope et les propriétés réelles doivent être vérifiées auprès du fabricant.

## Raccourci Windows

Après l’installation de l’application, créez un raccourci sur le bureau avec :

```powershell
powershell -ExecutionPolicy Bypass -File scripts\create_windows_shortcut.ps1
```

Le script crée `Enceinte acoustique.lnk` pointant vers `.venv\Scripts\enceinte-acoustique.exe`. Vous pouvez préciser un autre exécutable ou une icône avec les paramètres `-Target`, `-Icon` et `-Name`.

## Dépannage Windows

Si vous voyez `signal only work in main thread of main interpreter`, mettez le projet à jour avec `python -m pip install -e .`. Gmsh est initialisé avec `interruptible=False` pour autoriser les calculs dans les threads de l’interface.

## Feuille de route

- **Phase 1** : géométrie et maillage — livrée.
- **Phase 2** : FEM intérieure pour les modes et la pression — livrée.
- **Phase 3** : visualisation des modes avec des plans de coupe mobiles — livrée.
- **Phase 4** : BEM extérieure avec un haut-parleur à cône, sa fréquence de résonance et son amortissement réglables — livrée.
- **Phase 5** : import CAO STEP, avec une géométrie conçue dans un logiciel libre — livrée.
- **Phase 6** : couplage vibroacoustique et visualisation dynamique simultanée des résultats FEM intérieurs et BEM extérieurs sur des coupes — solveur structurel préparatoire livrée, couplage complet à venir.
