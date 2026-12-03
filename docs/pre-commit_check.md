# Validation des Garde-fous Locaux (`pre-commit`)

Ce document trace l'exécution complète des hooks `pre-commit` sur l'ensemble des fichiers du dépôt après l'intégration du code source de **VAmPI** (Milestone 2 - Contribution).

## 1. Contexte de l'exécution

- **Branche de travail :** `8-milestone-2---contribution-copy-the-vampi-source-code-and-validate-the-safeguards`
- **Commande exécutée :** `pre-commit run --all-files`
- **Objectif :** Vérifier la conformité syntaxique, le formatage et l'absence de secrets sur la totalité des fichiers suivis du projet avant l'ouverture de la *Pull Request*.

## 2. Résultats détaillés des contrôles

| Hook / Contrôle | Identifiant | Statut initial | Action effectuée / Détails |
| :--- | :--- | :---: | :--- |
| **Validation YAML** | `check-yaml` | `Passed` | Tous les fichiers YAML (`.pre-commit-config.yaml`, `docker-compose.yaml`, `openapi_specs/openapi3.yml`, workflows) sont valides. |
| **Validation JSON** | `check-json` | `Passed` | Tous les fichiers JSON (notamment la collection Postman) sont syntaxiquement valides. |
| **Marqueurs de conflit** | `check-merge-conflict` | `Passed` | Aucun marqueur de conflit Git résiduel détecté. |
| **Fin de ligne (`EOF`)** | `end-of-file-fixer` | `Failed` *(auto-corrigé, puis retiré)* | Ajout automatique d'un saut de ligne final sur 6 fichiers (`exit code: 1`), puis retrait du hook pour passer en mode détection uniquement. |
| **Espaces en fin de ligne** | `trailing-whitespace` | `Failed` *(auto-corrigé, puis retiré)* | Suppression automatique des espaces superflus en fin de ligne sur 5 fichiers (`exit code: 1`), puis retrait du hook pour passer en mode détection uniquement. |
| **Protection de `main`** | `no-commit-to-branch` | `Passed` | Le travail est bien effectué sur une branche dédiée et non directement sur `main`. |
| **Détection de secrets** | `gitleaks` | `Passed` *(staged)* / `Failed` *(manuel complet)* | Aucun secret dans la zone de *staging*, mais 7 détections lors du scan complet manuel du répertoire. |

## 3. Fichiers modifiés automatiquement par les hooks (exécution initiale)

Lors de la première passe avant le passage en mode détection uniquement, les hooks de formatage (`end-of-file-fixer` et `trailing-whitespace`) ont automatiquement corrigé les fichiers suivants :

- `README.md` *(suppression d'espaces en fin de ligne)*
- `.github/FUNDING.yml` *(ajout de fin de ligne)*
- `api_views/books.py` *(ajout de fin de ligne)*
- `api_views/users.py` *(suppression d'espaces en fin de ligne)*
- `openapi_specs/VAmPI.postman_collection.json` *(ajout de fin de ligne)*
- `reports/trivy-2026-12-03_0028.txt` *(ajout de fin de ligne)*
- `docs/context.md` *(suppression d'espaces en fin de ligne)*
- `docs/technical_stack.md` *(ajout de fin de ligne + suppression d'espaces en fin de ligne)*
- `docs/Inspection_initial_scan_of_Trivy.md` *(ajout de fin de ligne + suppression d'espaces en fin de ligne)*

## 4. Scan complet des secrets (`Gitleaks` en mode manuel)

Afin d'éviter toute modification automatique des fichiers du dépôt et de contrôler l'ensemble de l'arborescence (au-delà des seuls changements *staged*), `.pre-commit-config.yaml` a été ajusté en mode **détection uniquement** avec un hook manuel `gitleaks dir . --verbose --redact`.

- **Commande exécutée :** `pre-commit run --hook-stage manual --all-files`
- **Volume analysé :** ~49,26 Mo en 4,38 s
- **Résultat :** `Failed` (`exit code: 1` — **7 détections signalées**)

### Détail des 7 détections remontées

| Fichier | Ligne | Règle (`RuleID`) | Entropie | Analyse / Statut |
| :--- | :---: | :--- | :---: | :--- |
| `.venv/Lib/site-packages/sqlalchemy/ext/mypy/plugin.py` | `158` | `generic-api-key` | `3.57` | **Faux positif (environnement virtuel local `.venv/`)** — code interne de la bibliothèque SQLAlchemy, non suivi par Git. |
| `.venv/Lib/site-packages/sqlalchemy/ext/mypy/plugin.py` | `260` | `generic-api-key` | `3.57` | **Faux positif (`.venv/`)** — code interne SQLAlchemy. |
| `.venv/Lib/site-packages/sqlalchemy/ext/mypy/plugin.py` | `268` | `generic-api-key` | `3.57` | **Faux positif (`.venv/`)** — code interne SQLAlchemy. |
| `.venv/Lib/site-packages/sqlalchemy/ext/mypy/decl_class.py` | `517` | `generic-api-key` | `3.57` | **Faux positif (`.venv/`)** — code interne SQLAlchemy. |
| `.venv/Lib/site-packages/sqlalchemy/orm/mapped_collection.py` | `304` | `generic-api-key` | `3.74` | **Faux positif (`.venv/`)** — code interne SQLAlchemy. |
| `.venv/Lib/site-packages/sqlalchemy/orm/unitofwork.py` | `247` | `generic-api-key` | `4.39` | **Faux positif (`.venv/`)** — code interne SQLAlchemy. |
| `openapi_specs/openapi3.yml` | `193` | `jwt` | `5.45` | **Exemple de jeton JWT dans la spécification OpenAPI de VAmPI** — valeur d'exemple statique issue du dépôt source d'origine. |

### Enseignements pour la suite

1. **Périmètre de `gitleaks dir .` :** l'analyse du répertoire courant inspecte également les répertoires locaux non suivis par Git comme `.venv/` (6 des 7 détections proviennent des dépendances installées dans `.venv/Lib/site-packages/sqlalchemy/`).
2. **Spécification OpenAPI (`openapi_specs/openapi3.yml:193`) :** Gitleaks identifie le jeton JWT d'exemple présent dans la documentation OpenAPI de VAmPI, ce qui valide le bon fonctionnement du moteur de détection.
3. **Complémentarité avec la CI :** les garde-fous locaux (`pre-commit`) s'exécutent côté développeur et seront doublés par les contrôles automatisés dans les pipelines GitHub Actions (`sec_ci.yml`).
