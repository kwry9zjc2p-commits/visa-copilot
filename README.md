# Copilote PME

Copilote PME transforme les tâches répétitives des petites entreprises en automatisations guidées. L'utilisateur choisit son activité, décrit la tâche, précise les règles, examine le workflow proposé, le teste sur un exemple, l'approuve puis choisit son mode d'exécution.

Le produit est pensé comme une plateforme générale, mais la première offre cible les **petites entreprises exportatrices**.

Backend : FastAPI. Frontend : Next.js.

## Parcours

1. Choisir son activité (entreprise exportatrice, cabinet d'avocats, etc.).
2. Décrire la tâche à automatiser, ou partir d'un modèle.
3. Répondre à quelques questions pour clarifier les règles.
4. Examiner les étapes et les connexions nécessaires proposées.
5. Tester l'automatisation sur un exemple fictif ou sur son propre texte.
6. Approuver le workflow, puis choisir le mode d'exécution : à la demande, à une heure définie ou à la suite d'un événement.

Si une demande sort du périmètre (paiements, avis juridique, signature, etc.), l'application l'indique clairement au lieu de proposer un workflow.

## Automatisations disponibles

| Activité | Automatisation | Statut |
| --- | --- | --- |
| Entreprise exportatrice | Préparer un brouillon de réponse ou de devis à partir d'une demande reçue | Disponible |
| Entreprise exportatrice | Extraire les informations d'une commande et les organiser | Disponible |
| Entreprise exportatrice | Repérer les pièces manquantes d'un dossier et préparer une relance | Disponible |
| Cabinet d'avocats | Trier et résumer une demande entrante, préparer un brouillon d'accusé de réception | Limité |
| Agence, autre | — | Bientôt |

Pour les cabinets d'avocats, l'application se limite au tri, au résumé et à la préparation de brouillons. Elle ne fournit aucun avis juridique et ne remplace pas un avocat.

## Garde-fous

- **Validation humaine** : les actions importantes (envoyer un courriel, modifier un dossier, supprimer un fichier, produire un document juridique) sont seulement préparées. Elles apparaissent dans la page « Validations » et ne sont exécutées qu'après approbation.
- **Permissions limitées** : chaque workflow liste les connexions et les droits dont il a besoin ; rien n'est accordé implicitement.
- **Historique** : chaque opération (création, test, approbation, activation, exécution, validation, pause) est journalisée, sans le contenu des textes traités.
- **Suspension simple** : chaque automatisation peut être mise en pause, et un bouton « Tout suspendre » arrête toutes les automatisations d'un coup.
- Le workflow doit être testé puis approuvé avant toute activation, et les règles ne peuvent être modifiées que lorsqu'il est en pause.

## Modes d'exécution et intégrations

- **À la demande** : utilisable dès maintenant, l'utilisateur colle le texte à traiter.
- **À une heure définie** et **à la suite d'un événement** (temps réel) : ces modes nécessitent des intégrations fonctionnelles (boîte mail, CRM, stockage de documents). L'agent ne peut pas agir dans la boîte mail, le CRM ou les documents du client sans autorisations et connexions adaptées.

Aucune intégration réelle n'est branchée dans cette version. Les modes planifié et événementiel ne peuvent donc pas être activés, et les actions approuvées restent à exécuter manuellement (statut `manual_required`).

## Moteur

Le moteur actuel (`backend/app/automation/engine.py`) est **déterministe** : il repose sur des règles et des mots-clés (expressions régulières). Il n'appelle encore aucun modèle d'IA. Le catalogue des activités, modèles et actions hors périmètre se trouve dans `backend/app/automation/catalog.py`.

## Lancer le backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export JWT_SECRET="une_valeur_longue_et_aleatoire"
export JWT_REFRESH_SECRET="une_autre_valeur_longue_et_aleatoire"
export DATABASE_URL="sqlite:///./app.db"
uvicorn app.main:app --reload
```

Voir `backend/.env.example` pour les autres variables (origines autorisées, durées des jetons, rétention).

## Lancer le frontend

```bash
cd frontend
npm install
export JWT_SECRET="la_meme_valeur_que_le_backend"
npm run dev
```

L'authentification utilise des cookies HttpOnly ; aucun mot de passe ni document n'est stocké dans le navigateur.

## Tests

```bash
# Backend
cd backend && python -m pytest -q

# Frontend
cd frontend
npm test
npm run typecheck
npm run build
```

## Avertissement

Copilote PME prépare des brouillons et organise des informations ; il ne prend aucune décision à la place de l'utilisateur. Les contenus produits doivent être relus avant usage. L'application ne fournit aucun conseil juridique, fiscal ou douanier et ne remplace pas un professionnel qualifié. Les exemples fournis sont fictifs.
