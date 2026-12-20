# Vérification sécurité backend — 2026-12-19

## Portée et statut

Dépôt : `kwry9zjc2p-commits/visa-copilot`

Branche de travail : `audit/backend-security-hardening` (PR #2, ouverte en brouillon vers `main`)

Base examinée : `main` à `97221ef335d1c29937b6a551e9096992628cac97`
Périmètre : les neuf constats prioritaires du rapport initial couvrant CSRF, rotation des refresh tokens, rejeu TOTP, admission du rate limiter sensible, quotas d’upload, migrations de schéma, secrets MFA historiques, OCR et portée du limiteur général.

**Ce rapport documente des correctifs et des tests sur la branche de la PR. Il ne constitue ni une approbation de production, ni une recommandation de fusion ou de déploiement.** Aucun changement n’a été fait sur `main`; la PR n’a pas été fusionnée et le backend n’a pas été déployé.

## Résumé

Six risques de sécurité/concurrence ont été confirmés et corrigés sur la branche : politique CSRF permissive en l’absence de provenance, consommation non atomique des refresh tokens, rejeu TOTP concurrent, dépassement concurrent des admissions du limiteur sensible, dépassement concurrent des quotas d’upload et secrets MFA historiques en clair. Le défaut de borne de durée Tesseract a également été corrigé. Les migrations non versionnées restent une dette d’exploitation; le constat OCR était partiel, et le limiteur général en mémoire reste volontairement local à chaque processus.

Validation locale : **183 tests réussis** avec `pytest -q`; `python -m compileall -q app tests` et `git diff --check` réussis. Les tests concurrents couvrent SQLite fichier. Aucun serveur PostgreSQL ni Docker n’étant disponible, aucune validation d’intégration PostgreSQL n’a eu lieu. Les tests émettent des avertissements préexistants/importants à traiter, notamment des clés JWT de test trop courtes et la dépréciation Python de `crypt` via `passlib`.

## Vérification des neuf constats

| # | Constat initial | Évaluation du code | Correctif / état |
|---|---|---|---|
| 1 | CSRF : requête dangereuse acceptée quand `Origin` et `Referer` sont absents | **Confirmé.** La politique laissait passer certaines requêtes sans provenance vérifiable. | **Corrigé.** Les requêtes dangereuses échouent désormais fermé si aucune origine/référent autorisé et vérifiable n’est fourni. Les tests de clients HTTP envoient l’Origin attendu; des cas sans origine et d’origine étrangère sont testés. |
| 2 | Rotation des refresh tokens non atomique | **Confirmé.** Vérifier puis révoquer séparément permettait à deux requêtes concurrentes d’utiliser le même JTI. | **Corrigé.** `token_store.consume()` consomme le JTI par insertion atomique avec conflit ignoré; un seul appel concurrent peut le consommer. Test de concurrence SQLite fichier. |
| 3 | Rejeu TOTP possible entre défis concurrents | **Confirmé.** La lecture du dernier pas TOTP suivie d’une écriture non conditionnelle permettait une course. | **Corrigé.** Comparaison-et-échange SQL conditionnel (`advance_totp_step`) : une seule requête peut faire avancer le pas. Test concurrent sur SQLite fichier. |
| 4 | Admission sensible du rate limiter non atomique | **Confirmé.** La vérification de blocage et l’incrément séparés pouvaient laisser dépasser le seuil sous concurrence. | **Corrigé.** Réservation/incrément conditionnels atomiques en base; les tentatives sensibles sont comptées avant validation des identifiants/codes, succès compris, et le compteur du compte est réinitialisé après une connexion réussie. Test de concurrence SQLite fichier. |
| 5 | Quotas de fichiers et d’octets dépassables par des uploads concurrents | **Confirmé.** Plusieurs uploads pouvaient vérifier le même quota avant leurs insertions. | **Corrigé.** Verrou d’écriture SQLite (`BEGIN IMMEDIATE`) ou verrou de ligne PostgreSQL (`FOR UPDATE`) autour de la vérification et de la mutation en base. En cas d’échec du commit, le fichier enregistré est supprimé. Le chemin PostgreSQL est implémenté mais non exécuté ici. |
| 6 | Modifications de schéma au démarrage sans versionnement | **Confirmé comme dette d’exploitation**, pas comme vulnérabilité immédiate démontrée. | **Non résolu dans ce changement.** L’absence de ledger Alembic, les verrous et la difficulté de retour arrière justifient une recommandation distincte : introduire des migrations versionnées et tester les chemins de mise à niveau sur des copies de bases représentatives. |
| 7 | Secrets MFA historiques possiblement stockés en clair | **Confirmé.** Des valeurs historiques pouvaient rester en clair même après configuration de chiffrement. | **Corrigé avec migration rétrocompatible.** `migrate_legacy_mfa_secrets()` chiffre les secrets historiques éligibles et est idempotente; le lifespan l’exécute après validation de la configuration et avant de servir les requêtes. Test de migration/répétition dans la suite. Prévoir une sauvegarde et une vérification adaptée à l’environnement réel avant mise en production. |
| 8 | OCR synchrone pouvant bloquer la capacité de traitement | **Partiellement confirmé.** Les routes OCR sont des handlers FastAPI synchrones, donc exécutés dans le pool de threads plutôt que de bloquer directement la boucle async. Tesseract pouvait néanmoins occuper longtemps un worker; un OCR personnalisé peut encore ne pas être borné. | **Partiellement corrigé.** Tesseract utilise désormais un délai maximal de 30 secondes; test du timeout. Une file de travaux bornée et une limite de concurrence restent des améliorations possibles pour les charges élevées et les moteurs OCR personnalisés. |
| 9 | Limiteur général en mémoire non partagé entre processus | **Confirmé et déjà documenté comme best-effort.** Chaque processus possède son état; les limites ne sont donc pas globales en déploiement multi-worker. | **Non modifié.** Il reste un garde-fou local contre les rafales, non une limite globale. Si une limite globale est requise, la déplacer vers un stockage partagé ou une passerelle. |

## Changements de code et tests

Les changements sont dans `backend/app/security.py`, `token_store.py`, `rate_limit.py`, `routes/auth.py`, `routes/mfa.py`, `routes/documents.py`, `main.py` et `ocr.py`, avec tests de régression/concurrence dans `backend/tests/`. Le README précise la sémantique de décompte des tentatives et le statut des migrations versionnées.

Résultats constatés dans le clone local, sur `audit/backend-security-hardening` :

- `pytest -q` : **183 passed**, code de sortie 0 (66,40 s).
- `tests/test_security_concurrency.py` : **5 passed** lors de l’exécution ciblée précédente, avec SQLite fichier.
- Suite ciblée auth/sécurité/documents : **104 passed** lors de l’exécution ciblée précédente.
- `python -m compileall -q app tests` : réussi.
- `git diff --check` : réussi.

Les avertissements incluent des longueurs de secrets JWT inférieures aux recommandations cryptographiques dans les fixtures de tests et la dépréciation de `crypt` importé par `passlib`. Ils ne sont pas assimilés à un échec des tests, mais les fixtures devraient être renforcées et la dépendance évaluée séparément.

## Limites et recommandations non signées

- **PostgreSQL n’était pas disponible** (pas de serveur PostgreSQL ni Docker); aucun test réel des verrous, de l’upsert conditionnel ou des migrations sur PostgreSQL n’a été réalisé. Exécuter les tests d’intégration et les scénarios de concurrence sur PostgreSQL avant toute décision de production.
- SQLite fichier valide les scénarios concurrents ciblés sur SQLite seulement et ne prouve pas le comportement de production sur PostgreSQL.
- Les migrations Alembic/versionnées restent à mettre en place. Le README recommande explicitement de sauvegarder et d’essayer les migrations sur une copie.
- Vérifier séparément en intégration la limite de requête complète, les contraintes du proxy, les opérations logout/refresh simultanées et les flux d’automatisation à forte concurrence; ces sujets ne sont pas déclarés résolus par les neuf correctifs ci-dessus.
- Revoir la gestion des clés et remplacer les clés JWT courtes des tests. Les contrôles d’exécution de production et les secrets réels doivent être validés dans l’environnement de déploiement, absent de cette vérification.

## Porte de livraison

Ces résultats autorisent uniquement à examiner les changements sur la branche de la PR. Ils **n’autorisent pas** une fusion, un déploiement, ni une déclaration de préparation production. Garder la PR ouverte et en brouillon; obtenir une revue indépendante, valider PostgreSQL et les migrations versionnées, puis prendre séparément toute décision de fusion/déploiement.
