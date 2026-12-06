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

Précisions sur les workflows exportateurs :

- **Document de référence (grille tarifaire)** : seul le nom du fichier est repris dans le brouillon. Son contenu et ses prix ne sont pas lus ; aucun prix n'est jamais inventé, les montants restent à compléter.
- **Pièces manquantes** : aide indicative fondée sur les pièces mentionnées dans le texte fourni (mots-clés et formulations du type « il manque », « pas encore reçu »). Les fichiers eux-mêmes, leur validité et leur conformité ne sont pas vérifiés. Une mention ambiguë (par exemple une facture proforma) est signalée « à vérifier ».
- **Extraction** : les valeurs incertaines (date ambiguë comme 03/04/2027, date invalide, plusieurs Incoterms, devise « $ » ou « dinars », numéro de commande sans repère explicite) sont marquées « à vérifier » avec un motif (`review_reason`) et ne sont jamais présentées comme certaines.

Pour les cabinets d'avocats, l'application se limite au tri, au résumé et à la préparation de brouillons. Elle ne fournit aucun avis juridique et ne remplace pas un avocat.

## Garde-fous

- **Validation humaine** : les actions importantes (envoyer un courriel, modifier un dossier, supprimer un fichier, produire un document juridique) sont seulement préparées. Elles apparaissent dans la page « Validations » et ne sont exécutées qu'après approbation.
- **Permissions limitées** : chaque workflow liste les connexions et les droits dont il a besoin ; rien n'est accordé implicitement.
- **Journal d'activité** : chaque opération (création, test, approbation, activation, exécution, validation, pause) est journalisée, sans le contenu des textes traités.
- **Historique des exécutions** : chaque test ou exécution conserve un court extrait masqué du texte (120 caractères, adresses e-mail et longs numéros masqués), une empreinte HMAC du texte (anti-doublon) et le résultat produit (champs extraits et brouillons), pour permettre la relecture.
- **Rétention** : les exécutions et les actions déjà décidées sont supprimées après `RETENTION_DAYS` jours (365 par défaut). Une exécution liée à une action encore en attente est conservée jusqu'à la décision. La purge s'applique au démarrage, lors des tests, exécutions et consultations de l'historique, et via `python -m app.retention` ou `POST /api/admin/retention/purge`. Les comptes, automatisations, documents importés et le journal d'activité ne sont pas concernés. La politique est consultable via `GET /api/retention`.
- **Suspension simple** : chaque automatisation peut être mise en pause, et un bouton « Tout suspendre » arrête toutes les automatisations d'un coup.
- Le workflow doit être testé puis approuvé avant toute activation, et les règles ne peuvent être modifiées que lorsqu'il est en pause. Toute modification ayant un effet sur le comportement (réponses, déclencheur, horaire, événement) invalide le test et l'approbation précédents : un nouveau test puis une nouvelle approbation sont exigés, y compris pour une automatisation en pause.
- Une exécution répétée à l'identique dans les 30 secondes (double clic) renvoie l'exécution existante sans créer d'actions en double ; une action déjà décidée ne peut pas l'être une seconde fois.

## Modes d'exécution et intégrations

- **À la demande** : utilisable dès maintenant, l'utilisateur colle le texte à traiter.
- **À une heure définie** et **à la suite d'un événement** (temps réel) : ces modes nécessitent des intégrations fonctionnelles (boîte mail, CRM, stockage de documents). L'agent ne peut pas agir dans la boîte mail, le CRM ou les documents du client sans autorisations et connexions adaptées.

Aucune intégration réelle n'est branchée dans cette version. Les modes planifié et événementiel ne peuvent donc pas être activés, et les actions approuvées restent à exécuter manuellement (statut `manual_required`).

## Sécurité

- **MFA** : après le mot de passe, `/api/auth/login` renvoie un défi signé (cookie HttpOnly `vc_mfa`, 5 minutes, usage unique, 5 essais). `/api/auth/mfa/verify` exige ce défi : une adresse e-mail et un code TOTP seuls ne suffisent pas. Un code TOTP déjà utilisé est refusé. Relancer la configuration MFA ne la désactive plus ; la désactivation exige un code valide.
- **Secret TOTP** : chiffré en base si `MFA_ENCRYPTION_KEY` (clé Fernet) est défini ; sinon stocké en clair (anciens secrets lisibles dans les deux cas). Recommandé en production.
- **Jetons** : chaque jeton porte un identifiant (`jti`). La déconnexion et la rotation du jeton de renouvellement enregistrent la révocation en base : elle vaut pour tous les processus et survit à un redémarrage.
- **CSRF** : les requêtes POST/PUT/PATCH/DELETE dont l'en-tête `Origin` (ou `Referer`) n'est ni l'API ni une origine de `ALLOWED_ORIGINS` sont refusées (403), en plus des cookies `SameSite`.
- **Limitation de débit** : réponse 429 au-delà de `RATE_LIMIT_PER_MIN` requêtes par minute, par IP et par route. Le compteur est en mémoire, propre à chaque processus : avec plusieurs workers, la limite effective est multipliée ; un stockage partagé (Redis, par exemple) serait nécessaire pour une limite globale.

## Documents

- Formats acceptés : PDF, JPEG, PNG, 10 Mo maximum ; le type détecté doit correspondre à l'extension. Chaque utilisateur ne voit que ses documents.
- **OCR** : aucun moteur n'est configuré par défaut ; l'analyse répond alors 503 avec un message explicite, sans inventer de données. Un moteur Tesseract optionnel existe pour les images (pas pour les PDF).
- **Contrôle de qualité visuelle** : non implémenté ; l'API répond 503 (indisponible) plutôt que de renvoyer des résultats fictifs.
- L'outil ne vérifie ni l'authenticité, ni la validité, ni la conformité réglementaire des documents.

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

Voir `backend/.env.example` pour les autres variables (origines autorisées, durées des jetons, rétention, clé de chiffrement MFA, limitation de débit, stockage).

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
