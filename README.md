# Carnets de voyage

Appli de voyage (itinéraire, carnet, dépenses partagées) — https://gitsve.github.io/carnets-voyage/

Données stockées sur le téléphone (IndexedDB « carnets-voyage »). Sauvegardes JSON depuis l'accueil.

## Mettre en ligne une nouvelle version

1. Modifier l'appli, puis lancer `python3 tests/version.py 0.14.1` : le numéro va dans `index.html` et `sw.js`, avec l'empreinte de chaque fichier. À relancer après toute modification.
2. Envoyer sur la branche `essai` : GitHub rejoue les essais de `tests/essais.py` (onglet Actions).
3. Quand tout est vert, envoyer sur `main` : c'est la mise en ligne.

Un nouveau fichier utilisé par l'appli s'ajoute à la liste `FICHIERS` de `sw.js`. Si le format d'un fichier de données change, changer aussi son nom.

## Comment le téléphone se met à jour

- L'appli s'ouvre depuis la copie du téléphone, sans attendre le réseau.
- Une nouvelle version se télécharge en arrière-plan : seulement les fichiers changés, chacun vérifié. Elle sert à l'ouverture suivante, ou tout de suite avec « Passer à la version … » en bas de l'accueil.
- S'il manque un fichier, l'ancienne version reste en place, et le téléchargement reprend à l'ouverture suivante.
- Pour revenir en arrière : remettre les anciens fichiers et les publier sous un nouveau numéro.
