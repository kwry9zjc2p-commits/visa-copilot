# Copilote PME — système visuel

Cette interface reprend et adapte la piste transactionnelle claire décrite dans la collection [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md), en particulier son analyse Shopify-inspired. Le dépôt source indique une licence MIT; cette interface est une adaptation indépendante pour Copilote PME, sans affiliation ni approbation de Shopify. La spécification de référence est disponible dans [design-md/shopify/DESIGN.md](https://github.com/VoltAgent/awesome-design-md/blob/main/design-md/shopify/DESIGN.md).

## Direction

Copilote PME est un outil de travail, pas une vitrine marketing. Les pages produit utilisent donc une toile crème très légère, des surfaces blanches, une typographie sans-serif système et des accents menthe. Les couleurs sémantiques des états (succès, avertissement, erreur, statut) restent distinctes afin de conserver leur signification.

## Tokens

- Toile de page : `#fbfbf5`.
- Surface principale : `#ffffff`.
- Texte principal : `#111311`.
- Action principale : `#111311`, avec texte blanc.
- Accent menthe : `#c1fbd4`; réserver les verts plus foncés aux éléments de texte et aux états nécessitant un contraste lisible.
- Bordures : gris chaud clair `#e7e7df`.
- Typographie : `Inter` si disponible, puis polices système; ne pas charger une police propriétaire ou ajouter une requête externe inutile.

## Composants

- Boutons principaux et secondaires en forme de pilule; hauteur cible d’au moins 44 px.
- Cartes blanches à rayon modéré, avec bordure fine et ombre très discrète.
- Champs blancs avec bordure visible, hauteur d’au moins 44 px et focus clavier nettement identifiable.
- Accent menthe pour la sélection, les étapes et les détails de marque; ne pas l’utiliser à la place des couleurs sémantiques d’erreur ou d’avertissement.
- Conserver les libellés, contrastes, états de focus, liens de saut et préférences de mouvement réduit existants.

## Principes d’usage

1. Prioriser la lisibilité et les actions métier plutôt que les décorations.
2. Garder les pages de travail sur le thème clair; ne pas appliquer le thème marketing sombre de la référence aux tableaux de bord.
3. Réserver les boutons remplis aux actions principales; les actions secondaires utilisent une bordure neutre.
4. Ne pas présenter une action comme exécutée si l’API ne l’a pas réellement exécutée.
5. Préserver le fonctionnement en français, anglais, arabe et en direction RTL.
