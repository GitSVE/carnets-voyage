# Carnets de voyage

Appli de voyage (itinéraire, carnet, dépenses partagées) — https://gitsve.github.io/carnets-voyage/

Données stockées sur le téléphone (IndexedDB « carnets-voyage »). Sauvegardes JSON depuis l'accueil.

## Mettre en ligne une nouvelle version

1. Changer `VERSION` dans `sw.js` (sinon le téléphone garde les anciens fichiers) et `VERSION_APPLI` dans `index.html`.
2. Envoyer sur la branche `essai` : GitHub rejoue les essais de `tests/essais.py` (onglet Actions).
3. Quand tout est vert, envoyer sur `main` : c'est la mise en ligne.
