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

## Dossiers de commande et d'expédition

Menu « Dossiers » (`/dossiers`). Un dossier regroupe tout ce qui concerne une commande ou une expédition d'un utilisateur.

- **Fiche** : référence, client et contact, dates de commande et de livraison souhaitée, statut (ouvert, en préparation, prêt à expédier, expédié, clôturé, annulé), produits et quantités, devise (code ISO), montant, destination, Incoterm et lieu, conditions de paiement, notes. **Tous les champs sont facultatifs** : rien n'est exigé que l'entreprise ne connaît pas encore.
- **Suivi de commande export** : un dossier suit une commande de sa réception jusqu'à l'expédition, en trois étapes (créer la fiche, joindre les documents et tenir la liste des pièces, préparer une relance à vérifier).
- **Statuts d'avancement** : « À compléter », « Prêt à vérifier », « En attente du client », « Prêt à expédier », « Expédié », « Clôturé », « Annulé ». Le statut est toujours choisi par l'utilisateur. L'API renvoie seulement une suggestion (`suggested_status`) entre « À compléter » et « Prêt à vérifier », calculée à partir de la liste des pièces, de la référence et du client. Les anciens statuts `open` et `in_preparation` sont convertis en `to_complete` au démarrage.
- **Texte collé** : `POST /api/dossiers/from-text` crée un dossier à partir d'un courriel ou d'un bon de commande collé (20 000 caractères au maximum) ; `POST /api/dossiers/{id}/import-text` complète uniquement les champs vides d'un dossier existant et liste les différences sans rien écraser. L'extraction est la même que celle de l'automatisation de commande, toutes les valeurs reprises sont marquées « à vérifier », les prix unitaires ne sont jamais déduits et le texte collé n'est pas conservé.
- **Relances** : chaque dossier indique (`follow_ups`) les relances à valider, approuvées mais à envoyer soi-même, et celles que l'utilisateur a déclarées envoyées, avec la date de la dernière. Rien n'est envoyé par l'application ; après une relance déclarée envoyée, la fiche propose de passer le dossier « En attente du client » sans le faire automatiquement.
- **Création** : fiche vide (`/dossiers/new`) ou à partir d'un résultat d'automatisation (bouton « Créer un dossier à partir de ce résultat » sous un test ou une exécution). Un résultat peut aussi être repris dans un dossier existant : seuls les champs vides sont remplis, les conflits sont listés sans rien écraser.
- **Recherche et filtres** : texte (référence, client, destination), statut, type, archivés, « à vérifier » ; pagination côté API.
- **Provenance de chaque donnée** : « Saisie manuelle », « Texte analysé » (avec l'exécution d'origine) ou « Lu dans un document joint » (choisi par l'utilisateur ; aucun document n'est lu automatiquement). Une valeur issue d'un texte reste « à vérifier » tant qu'elle n'est pas confirmée ou corrigée. Une valeur ambiguë (date 05/06/2027, nombre « 1,500 », devise « $ », plusieurs Incoterms) n'est jamais convertie en certitude : le champ reste vide et les valeurs possibles sont affichées.
- **Règles de saisie** : montants en décimal exact (« 12 500,00 » accepté, « 1,500 » refusé comme ambigu), dates ISO valides, Incoterm parmi les 11 de 2020, devise en code ISO à 3 lettres. Aucun prix, devise, quantité, date, Incoterm ou pièce jointe n'est inventé.
- **Modifications concurrentes** : chaque dossier porte une version ; une modification fondée sur une version dépassée est refusée (409) et la fiche est rechargée.
- **Archivage** : un dossier archivé est en lecture seule ; il doit être archivé avant de pouvoir être supprimé (avec confirmation).
- **Pièces du dossier** : liste modifiable par dossier, avec les statuts « présent », « manquant », « à confirmer », une note et éventuellement un document joint. Une liste type de pièces export peut être ajoutée. Les pièces repérées dans un texte sont marquées « Détecté dans un texte (indicatif) ».
- **Documents joints** : plusieurs documents par dossier (importés depuis la fiche ou choisis dans la bibliothèque), avec nom, type, taille, date d'ajout et état d'analyse. Détacher un document le laisse dans la bibliothèque ; le supprimer de la bibliothèque le détache de tous les dossiers.
- **Brouillons** : relance pour pièces manquantes ou demande de précisions, en français, anglais ou arabe, construits uniquement à partir des données du dossier (les valeurs non confirmées sont signalées). Ils peuvent être copiés, téléchargés (.txt) ou placés dans « Validations ». Un brouillon identique déjà en attente n'est pas dupliqué.
- **Export CSV** (`/dossiers/export`) : choix des colonnes, filtres, aperçu, séparateur `;` (Excel en français) ou `,`, UTF-8 avec BOM pour les accents et l'arabe. Les cellules commençant par `=`, `+`, `-` ou `@` sont neutralisées (injection de formules). 5 000 lignes au plus par export.
- **Limites** : 5 000 dossiers par utilisateur, 100 lignes de produits, 50 pièces et 50 documents par dossier.
- **Isolation** : toutes les routes `/api/dossiers` filtrent par propriétaire ; un dossier, un document ou une exécution d'un autre utilisateur répond 404.

## Garde-fous

- **Validation humaine** : les actions importantes (envoyer un courriel, modifier un dossier, supprimer un fichier, produire un document juridique) sont seulement préparées. Elles apparaissent dans la page « Validations » avec l'un des statuts suivants : « À valider », « Approuvé — à effectuer », « Effectué manuellement », « Rejeté ». Un brouillon en attente peut être corrigé avant décision. Comme aucun connecteur n'est branché, une approbation n'envoie rien : l'utilisateur effectue l'action lui-même puis clique sur « Marquer comme effectué » (date et auteur enregistrés). Le statut « Exécuté automatiquement » n'existe pas dans cette version, faute d'exécution réelle.
- **Permissions limitées** : chaque workflow liste les connexions et les droits dont il a besoin ; rien n'est accordé implicitement.
- **Journal d'activité** : chaque opération (création, test, approbation, activation, exécution, validation, pause) est journalisée, sans le contenu des textes traités.
- **Historique des exécutions** : chaque test ou exécution conserve un court extrait masqué du texte (120 caractères, adresses e-mail et longs numéros masqués), une empreinte HMAC du texte (anti-doublon) et le résultat produit (champs extraits et brouillons), pour permettre la relecture.
- **Rétention** : les exécutions et les actions terminées (rejetées ou effectuées manuellement) sont supprimées après `RETENTION_DAYS` jours (365 par défaut). Une action « Approuvé — à effectuer » n'est jamais purgée tant qu'elle n'est pas marquée comme effectuée, et l'exécution liée à une action non terminée est conservée. Les dossiers et leurs listes de pièces ne sont pas purgés (l'utilisateur les archive ou les supprime). La purge s'applique au démarrage, lors des tests, exécutions et consultations de l'historique, et via `python -m app.retention` ou `POST /api/admin/retention/purge`. Les comptes, automatisations, documents importés et le journal d'activité ne sont pas concernés. La politique est consultable via `GET /api/retention`.
- **Suspension simple** : chaque automatisation peut être mise en pause, et un bouton « Tout suspendre » arrête toutes les automatisations d'un coup.
- Le workflow doit être testé puis approuvé avant toute activation, et les règles ne peuvent être modifiées que lorsqu'il est en pause. Toute modification ayant un effet sur le comportement (réponses, déclencheur, horaire, événement) invalide le test et l'approbation précédents : un nouveau test puis une nouvelle approbation sont exigés, y compris pour une automatisation en pause.
- Une exécution répétée à l'identique dans les 30 secondes (double clic) renvoie l'exécution existante sans créer d'actions en double ; une action déjà décidée ne peut pas l'être une seconde fois.

## Modes d'exécution et intégrations

- **À la demande** : utilisable dès maintenant, l'utilisateur colle le texte à traiter.
- **À une heure définie** et **à la suite d'un événement** (temps réel) : ces modes nécessitent des intégrations fonctionnelles (boîte mail, CRM, stockage de documents). L'agent ne peut pas agir dans la boîte mail, le CRM ou les documents du client sans autorisations et connexions adaptées.

Aucune intégration réelle n'est branchée dans cette version. Les modes planifié et événementiel ne peuvent donc pas être activés, et les actions approuvées restent à exécuter manuellement (statut `manual_required`, affiché « Approuvé — à effectuer ») jusqu'à ce que l'utilisateur les marque comme effectuées. Aucune intégration Google Sheets, CRM, e-mail ou stockage externe n'est proposée : l'export se fait par fichier CSV téléchargé.

## Sécurité

- **Connexion** : un échec renvoie toujours « Invalid credentials », et un compte inexistant coûte le même calcul bcrypt qu'un compte existant (pas de différence de durée révélant les adresses inscrites). Les adresses e-mail sont comparées sans tenir compte de la casse. L'inscription, elle, indique qu'une adresse est déjà prise (nécessaire en libre-service) ; elle est limitée par IP.
- **Limites de tentatives (partagées, en base)** : comptées atomiquement dans `rate_limit_buckets`, donc communes aux processus qui partagent la base et conservées après un redémarrage, sans Redis. Les clés sont des empreintes SHA-256 (ni e-mail ni IP en clair). Réponse 429 « Trop de tentatives » :
  - connexion : `LOGIN_MAX_FAILURES_PER_ACCOUNT` (10 / 15 min) et `LOGIN_MAX_FAILURES_PER_IP` (50 / 15 min) comptent les tentatives avant vérification du mot de passe, y compris celles qui réussissent ; le compteur compte est réinitialisé après une connexion réussie. Une adresse inexistante reçoit le même traitement ;
  - codes MFA : `MFA_MAX_FAILURES_PER_ACCOUNT` (10 / 15 min) par compte, tous défis confondus, y compris l'activation et la désactivation ; une vérification TOTP réussie réinitialise le compteur ;
  - inscription : `REGISTER_MAX_PER_IP_PER_HOUR` (20) ; import de documents : `UPLOAD_MAX_PER_USER_PER_HOUR` (120).
  - Pas de réinitialisation de mot de passe dans cette version (aucun endpoint) : à limiter de la même façon si elle est ajoutée.
- **Limite générale** : `RATE_LIMIT_PER_MIN` requêtes par minute, par IP et par route (les identifiants dans l'URL sont regroupés). Ce compteur reste en mémoire, par processus, et sa taille est bornée : il lisse les rafales, les limites de sécurité ci-dessus ne dépendent pas de lui.
- **Adresse IP derrière un proxy** : lancer uvicorn avec `--proxy-headers --forwarded-allow-ips=<IP du proxy>`, sinon tous les utilisateurs partagent l'IP du proxy pour les limites par IP.
- **MFA** : après le mot de passe, `/api/auth/login` renvoie un défi signé (cookie HttpOnly `vc_mfa`, audience dédiée, 5 minutes, usage unique, 5 essais). `/api/auth/mfa/verify` exige ce défi : une adresse e-mail et un code TOTP seuls ne suffisent pas. La dernière étape TOTP est avancée par une mise à jour conditionnelle en base, dans la transaction de consommation du défi ; un code déjà utilisé ou présenté simultanément sur deux défis ne produit qu'une seule session. Relancer la configuration MFA ne la désactive plus ; la désactivation exige un code valide.
- **Secret TOTP** : chiffré en base avec `MFA_ENCRYPTION_KEY` (clé Fernet), obligatoire en production. Au démarrage, les secrets historiques en clair sont chiffrés de façon idempotente avant de servir les requêtes. Sans clé (développement uniquement), il est stocké en clair.
- **Jetons (PyJWT)** : émetteur (`JWT_ISSUER`, `copilote-pme` par défaut), audience, type, `jti`, dates d'émission et d'expiration, identifiant du compte et version de session sont exigés et vérifiés. Un jeton expiré, d'un autre type (renouvellement utilisé comme accès, défi MFA utilisé comme session), d'une autre audience ou signé `none` est refusé. Algorithmes acceptés : HS256, HS384, HS512.
- **Révocation** : la déconnexion et la rotation du jeton de renouvellement enregistrent la révocation en base (tous processus, après redémarrage). La rotation consomme le JTI par une insertion atomique : une seule requête concurrente peut recevoir une nouvelle paire de jetons. L'activation ou la désactivation de la MFA, un changement de rôle par un administrateur et `POST /api/auth/logout-all` (« se déconnecter partout ») invalident toutes les sessions existantes du compte ; la session courante est renouvelée après un changement MFA. Les sessions ouvertes avant cette version doivent se reconnecter une fois.
- **Cookies** : HttpOnly, `SameSite=Lax` (`Strict` pour le défi MFA), `Secure` dès que `ENV` n'est pas `dev`, `development`, `test` ou `local`.
- **CSRF** : les requêtes POST/PUT/PATCH/DELETE sont refusées (403) si `Origin` et `Referer` manquent, sont malformés/opaques, valent `null` ou ne correspondent pas à l'origine de l'API ou à `ALLOWED_ORIGINS`. `Sec-Fetch-Site` ne remplace pas une origine vérifiable.
- **CORS** : seules les origines de `ALLOWED_ORIGINS` reçoivent les en-têtes CORS ; méthodes GET, POST, PATCH, DELETE.
- **Taille des requêtes** : 1 Mo par défaut (`MAX_BODY_BYTES`), 10 Mo (+ enveloppe multipart) pour l'import de document ; refus 413 avant lecture complète, y compris sans `Content-Length`.
- **En-têtes** : l'API envoie `Cache-Control: no-store`, une CSP `default-src 'none'; frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, et HSTS hors développement. Le frontend (`frontend/next.config.js`) envoie une CSP limitant scripts, images et connexions à lui-même et à l'API, interdit l'affichage dans une iframe et masque `X-Powered-By`. La CSP garde `'unsafe-inline'` pour les scripts car Next.js injecte des scripts en ligne sans nonce.
- **Erreurs** : une erreur interne renvoie « Internal Server Error » sans trace ni chemin.

### Démarrage en production

`ENV` vaut `production` par défaut : oublier la variable ne passe pas en mode développement. Hors `dev`/`development`/`test`/`local`, l'API refuse de démarrer si :

- `JWT_SECRET` ou `JWT_REFRESH_SECRET` est absent, vaut une valeur d'exemple, fait moins de 32 caractères, ou si les deux sont identiques ;
- `JWT_ALG` n'est pas HS256, HS384 ou HS512 ;
- `ALLOWED_ORIGINS` est vide, contient `*`, une origine en `http://` ou un chemin ;
- `MFA_ENCRYPTION_KEY` est absente ou n'est pas une clé Fernet valide.

En local, définir explicitement `ENV=dev`.

### Données conservées

| Donnée | Où | Durée |
|---|---|---|
| Compte (e-mail, empreinte bcrypt du mot de passe, secteur, rôle, MFA, version de session) | `users` | jusqu'à suppression manuelle (pas de suppression de compte dans l'interface) |
| Secret TOTP (chiffré en production) | `users.mfa_secret` | tant que la MFA est active |
| Fichiers importés | `STORAGE_DIR`, nommés par identifiant aléatoire, permissions 0600, non servis publiquement | jusqu'à suppression par l'utilisateur |
| Texte lu par l'OCR | non enregistré (renvoyé une seule fois, 2 000 caractères au plus) | — |
| Texte collé dans un dossier | non enregistré ; seules les valeurs retenues (à vérifier) le sont | — |
| Exécutions : extrait masqué (120 caractères), empreinte HMAC, résultat (champs, brouillons) | `automation_runs` | `RETENTION_DAYS` (365 par défaut), sauf action non terminée |
| Actions terminées | `pending_actions` | `RETENTION_DAYS` |
| Dossiers, checklists, liens de documents | `dossiers`, `checklist_items`, `dossier_documents` | jusqu'à suppression par l'utilisateur |
| Journal d'activité (type d'opération, identifiants, noms de champs ; jamais le texte traité) | `audit_logs` | non purgé |
| Jetons révoqués, défis MFA, compteurs de tentatives | `revoked_tokens`, `auth_challenges`, `rate_limit_buckets` | jusqu'à leur expiration (purge au démarrage et via la purge de rétention) |

Aucun mot de passe, jeton, secret ni contenu de document n'est écrit dans les journaux applicatifs (le changement de rôle journalise seulement des identifiants).

## Documents

- Formats acceptés : PDF, JPEG, PNG, 10 Mo maximum ; le type détecté doit correspondre à l'extension. Chaque utilisateur ne voit que ses documents. Quotas par compte : `MAX_DOCUMENTS_PER_USER` (500) et `MAX_STORAGE_MB_PER_USER` (500 Mo), avec sérialisation transactionnelle par compte (verrou de ligne PostgreSQL, verrou d'écriture SQLite). Si l'insertion DB échoue après l'écriture du fichier, le fichier non référencé est supprimé. Le nom affiché est nettoyé (dossiers, caractères de contrôle et d'inversion de sens retirés) ; le fichier est stocké sous un identifiant aléatoire.
- Chaque document affiche sa date d'ajout, son état d'analyse (« Non analysé », « Analyse indisponible », « Aucun texte lisible », « À vérifier manuellement ») et le nombre de dossiers auxquels il est joint.
- **OCR** : aucun moteur n'est configuré par défaut ; l'analyse répond alors 503 avec un message explicite (« Analyse indisponible »), sans inventer de données. Un moteur Tesseract optionnel existe pour les images (pas pour les PDF) et son appel est limité à 30 secondes. Les routes OCR synchrones sont exécutées par le pool de threads FastAPI ; un moteur personnalisé doit également imposer ses propres bornes d'exécution.
- **Contrôle de qualité visuelle** : non implémenté ; l'API répond 503 (indisponible) plutôt que de renvoyer des résultats fictifs.
- L'outil ne vérifie ni l'authenticité, ni la validité, ni la conformité réglementaire des documents.

## Moteur

Le moteur actuel (`backend/app/automation/engine.py`) est **déterministe** : il repose sur des règles et des mots-clés (expressions régulières). Il n'appelle encore aucun modèle d'IA. Le catalogue des activités, modèles et actions hors périmètre se trouve dans `backend/app/automation/catalog.py`.

## Base de données et migrations

Les tables sont créées au démarrage (`create_all`), puis de légères migrations idempotentes s'appliquent (`run_light_migrations` dans `backend/app/main.py`) sans supprimer de données :

- nouvelles tables `dossiers`, `dossier_documents`, `checklist_items` ;
- colonne `documents.analysis_status` ;
- table `pending_actions` : `automation_id` et `run_id` deviennent facultatifs (actions préparées depuis un dossier), nouvelles colonnes `dossier_id`, `done_at`, `done_by`. Sous SQLite la table est reconstruite en copiant les lignes ; sous PostgreSQL des `ALTER TABLE` sont appliqués.

Les tests couvrent une base vide et une base créée avec le schéma précédent (`backend/tests/fixtures/schema_50aa521.sql`). Il n'y a toujours pas de ledger de migrations Alembic : les adaptations de schéma existantes s'exécutent au démarrage et peuvent nécessiter des verrous. Le chemin PostgreSQL n'a pas été exécuté sur un vrai serveur : sauvegardez la base, planifiez séparément le versionnement des migrations et testez toute migration sur une copie avant la production.

## Lancer le backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export JWT_SECRET="une_valeur_longue_et_aleatoire"
export JWT_REFRESH_SECRET="une_autre_valeur_longue_et_aleatoire"
export DATABASE_URL="sqlite:///./app.db"
export ENV=dev   # sans cette ligne, les règles de production s'appliquent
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

## Non implémenté

- **Équipe et rôles** (assignation, commentaires, droits par membre) : non livrés. Le modèle actuel est mono-utilisateur ; une sécurité d'équipe sérieuse exige des organisations et des autorisations côté API, pas seulement des écrans.
- **Envoi réel, synchronisation tableur/CRM, déclencheurs planifiés ou événementiels, lecture automatique des PDF** : nécessitent des connecteurs et des autorisations du client, non branchés.

## Avertissement

Copilote PME prépare des brouillons et organise des informations ; il ne prend aucune décision à la place de l'utilisateur. Les contenus produits doivent être relus avant usage. L'application ne fournit aucun conseil juridique, fiscal ou douanier et ne remplace pas un professionnel qualifié. Les exemples fournis sont fictifs.
