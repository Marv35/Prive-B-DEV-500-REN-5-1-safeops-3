# SafeOps - Chaîne d'Intégration et de Livraison Sécurisée (DevSecOps)

Ce dépôt héberge le projet **SafeOps**, dont l'objectif est d'industrialiser et de sécuriser le cycle de vie d'une application existante (**VAmPI**) à travers des garde-fous locaux (*pre-commit*), une conteneurisation durcie, une isolation réseau multi-environnements et des pipelines automatisés d'intégration et de livraison continues (**GitHub Actions**).

---

## 1. Présentation de l'Application Cible (VAmPI)

- **Source de référence :** [`erev0s/VAmPI`](https://github.com/erev0s/VAmPI) — Commit figé `f16052dce83f05847133ec98f01c5193a41de7d8` (`f16052d`).
- **Nature :** API REST volontairement vulnérable en Python conçue pour illustrer les failles de l'**OWASP API Security Top 10**.
- **Objectif SafeOps :** Mettre en place une chaîne DevSecOps fiable (contrôles pré-commit, conteneurisation durcie non-root, isolation réseau Docker Compose, scans SAST/SCA/Secrets, génération de SBOM et signature *keyless* vers GHCR) sans réécrire le code métier de l'application.

---

## 2. Cartographie Technique & Architecture

### 2.1 Stack Technique

| Couche | Technologies / Outils | Rôle |
| :--- | :--- | :--- |
| **Langage & Runtime** | Python 3 (compatible 3.11 / 3.12 ; image conteneur `python:3.11-slim`) | Exécution de l'API |
| **Framework Web & API** | `Flask 2.2.2`, `connexion 2.14.2`, `Werkzeug 2.2.3` | Routage HTTP et validation OpenAPI 3 |
| **Documentation API** | OpenAPI 3 (`openapi_specs/`), `swagger-ui-bundle 0.0.9` | Interface interactive exposée sur `/ui/` |
| **Base de données & ORM** | `SQLAlchemy 2.0.2`, `Flask-SQLAlchemy 3.0.3` | Persistance SQLite des utilisateurs et des livres |
| **Authentification** | `PyJWT 2.6.0`, `itsdangerous 2.2.0` | Génération et vérification des jetons JWT |
| **Garde-fous locaux** | `pre-commit` (`.pre-commit-config.yaml`) | Blocage de `main`, validation YAML/JSON, détection de secrets |
| **Conteneurisation** | Docker (*multi-stage*, non-root, `.dockerignore`), Docker Compose | Exécution isolée, reproductible et segmentée par réseau |
| **Audit & Sécurité** | Trivy (`.trivyignore`), Gitleaks, Semgrep, Cosign, Syft | Scans de vulnérabilités, secrets, SAST, SBOM et signature |
| **CI/CD & Registre** | GitHub Actions (`trivy_scan.yml`, futurs `sec_ci.yml` / `sec_cd.yml`), GHCR | Automatisation des contrôles et publication d'artefacts signés |

### 2.2 Composants et Flux de Données

```text
[Client HTTP / Swagger UI (/ui/)]
       │
       │ Requête HTTP (JSON + Header Authorization: Bearer <JWT>)
       ▼
[Connexion + Flask (Port 5000 interne)] ──► Validation de schéma (openapi_specs / jsonschema)
       │
       ├──► GET /createdb ───────────────► Réinitialisation de la base (créée au démarrage)
       ├──► /users/v1/* ─────────────────► Gestion des comptes & émission JWT (POST /users/v1/login)
       └──► /books/v1/* ─────────────────► Gestion des livres et secrets associés (protégé par JWT)
                 │
                 ▼
       [SQLAlchemy / Base SQLite]
```

- **Variables de configuration applicative (`app.py` / variables d'environnement Docker) :**
  - `vuln` / `vulnerable` (`1` par défaut en mode vulnérable, `0` pour désactiver les comportements vulnérables) : interrupteur global permettant de comparer le comportement de l'API en mode durci (`vampi-secure`) et en mode baseline vulnérable (`vampi-vulnerable`).
  - `alive` / `tokentimetolive` (`60` secondes par défaut) : durée de validité des jetons JWT émis lors de la connexion.

### 2.3 Points d'Exposition et Vulnérabilités Connues (OWASP API Top 10)

- **Endpoints principaux :**
  - `GET /` et `GET /createdb` (réinitialisation de la base ; elle est créée automatiquement au démarrage du conteneur).
  - `GET /ui/` (interface Swagger UI).
  - `GET /me`, `GET /users/v1`, `GET /users/v1/_debug`, `POST /users/v1/register`, `POST /users/v1/login`, `GET /users/v1/{username}`, `PUT /users/v1/{username}/email`, `PUT /users/v1/{username}/password`, `DELETE /users/v1/{username}`.
  - `GET /books/v1`, `POST /books/v1`, `GET /books/v1/{book}`.
- **Surfaces d'exposition connues de la baseline :**
  - Exposition excessive de données (`GET /users/v1/_debug`).
  - Failles de contrôle d'accès (*BOLA* sur la lecture des secrets de livres d'autrui, changement de mot de passe non autorisé, *Mass Assignment*).
  - Faiblesses d'authentification et d'injection (contournement JWT via clé faible, injections SQL, *RegexDoS*, absence de *rate limiting*, énumération d'utilisateurs).

### 2.4 Corrections apportées à l'instance sécurisée

**Décision de périmètre :** seules les failles encore présentes avec `vulnerable=0` sont corrigées, c'est-à-dire sur l'instance sécurisée (`vampi-secure`, port `5001`). L'instance vulnérable (`vampi-vulnerable`, port `5002`) garde volontairement le comportement d'origine de VAmPI, pour pouvoir comparer une attaque qui réussit et la même attaque bloquée. Chaque correction est donc placée dans la branche `else` d'un bloc `if vuln:`.

Les failles que VAmPI corrige déjà lui-même avec `vulnerable=0` (injection SQL, BOLA, *Mass Assignment*, énumération d'utilisateurs, *RegexDoS*, changement du mot de passe d'autrui) n'ont pas été modifiées. Les corrections ajoutées par l'équipe sont les suivantes :

| Faille (avec `vulnerable=0`) | Correction | Détail |
| :--- | :--- | :--- |
| Clé de signature JWT `'random'` codée en dur | Clé lue dans `JWT_SECRET_KEY`, ou générée aléatoirement au démarrage | [SECURITY.md](SECURITY.md) §4.1 |
| `GET /users/v1/_debug` expose tous les mots de passe | Endpoint désactivé (`404`) | [SECURITY.md](SECURITY.md) §4.2 |
| Mots de passe stockés en clair | Empreinte PBKDF2-SHA256 (600 000 itérations) | [SECURITY.md](SECURITY.md) §4.3 |
| Débogueur Werkzeug actif avec `python app.py` | Désactivé par défaut, écoute sur `127.0.0.1` | [SECURITY.md](SECURITY.md) §4.4 |
| Force brute sur `POST /users/v1/login` | 5 essais par minute et par compte, 10 par adresse IP (`429` au-delà) | [SECURITY.md](SECURITY.md) §4.5 |

Failles conservées volontairement sur `5001`, avec leur justification dans [SECURITY.md](SECURITY.md) : `GET /users/v1` reste public (utilisé pour vérifier le démarrage), ainsi que `GET /createdb`, gardé comme commande de réinitialisation de la base.

---

## 3. Installation, Conteneurisation et Exécution Locale

### 3.1 Prérequis
- **Python 3.11 ou 3.12** *(Note : `SQLAlchemy 2.0.2` est incompatible avec Python 3.14 en raison d'une erreur `TypingOnly`)*
- **Docker** et **Docker Compose** (recommandé pour l'exécution isolée)
- **pre-commit** et **Trivy** (pour les contrôles locaux)

### 3.2 Lancement via environnement virtuel Python

```bash
# 1. Créer et activer l'environnement virtuel
python -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .\.venv\Scripts\Activate.ps1   # Windows PowerShell

# 2. Installer les dépendances
pip install -r requirements.txt

# 3. Démarrer l'API
python app.py
```

L'API est accessible sur `http://127.0.0.1:5000` et Swagger UI sur `http://127.0.0.1:5000/ui/`.

> **Mode par défaut :** sans variable d'environnement, `python app.py` démarre en mode **vulnérable** (`vulnerable=1`), avec le débogueur Werkzeug actif et une écoute sur toutes les interfaces. Pour l'instance sécurisée : `vulnerable=0 python app.py` (débogueur désactivé, écoute sur `127.0.0.1` uniquement, voir [SECURITY.md](SECURITY.md) §4.4).

### 3.3 Lancement et Isolation via Docker Compose

L'orchestration (`docker-compose.yaml`) déploie deux instances distinctes placées sur des réseaux Docker `bridge` dédiés afin d'éviter toute communication inter-conteneurs :

| Service / Conteneur | Réseau isolé | Port exposé | Configuration (`vulnerable`) | Rôle |
| :--- | :--- | :--- | :--- | :--- |
| `vampi-secure` | `net-vampi-secure` | `127.0.0.1:5001 -> 5000` | `0` (mode durci) | Validation des correctifs et comportement sécurisé |
| `vampi-vulnerable` | `net-vampi-vulnerable` | `127.0.0.1:5002 -> 5000` | `1` (mode vulnérable) | Environnement témoin pour les tests d'intrusion et outils DAST/SCA |

```bash
# Valider la syntaxe et la résolution de la configuration Compose
docker compose config

# Construire l'image multi-stage durcie et démarrer les deux services
docker compose up -d --build

# Vérifier l'état des conteneurs et l'isolation réseau
docker compose ps
docker network inspect safeops_net-vampi-secure
docker network inspect safeops_net-vampi-vulnerable

# Arrêter et nettoyer les conteneurs et réseaux
docker compose down
```

Le nom de projet Compose est fixé à `safeops` (`name:` en tête de `docker-compose.yaml`) : les noms des réseaux ne dépendent pas du dossier dans lequel le dépôt a été cloné.

> **Base de données :** elle est créée et peuplée automatiquement au démarrage de chaque conteneur (comptes `name1`, `name2` et `admin`), par le point d'entrée `docker_entrypoint.py`. Un redémarrage la conserve. Pour revenir aux données de départ : `GET /createdb` sur l'instance ciblée (`http://127.0.0.1:5001/createdb` ou `http://127.0.0.1:5002/createdb`).

#### Vérifier en 30 secondes

Après `docker compose up -d --build`, attendre quelques secondes que les conteneurs démarrent, puis :

| Commande | Réponse attendue |
| :--- | :--- |
| `docker compose ps` | `vampi-secure` et `vampi-vulnerable` : `Up` puis `(healthy)` après environ 30 s |
| `docker compose exec vampi-secure whoami` | `vampi` (le conteneur ne tourne pas en root) |
| `curl -s http://127.0.0.1:5001/` | JSON contenant `"vulnerable":0` (instance sécurisée) |
| `curl -s http://127.0.0.1:5002/` | JSON contenant `"vulnerable":1` (instance vulnérable) |
| `curl -s http://127.0.0.1:5001/users/v1` | `{"users":[...]}` avec `name1`, `name2`, `admin` (même résultat sur `5002`) |
| `docker network inspect safeops_net-vampi-secure --format '{{range .Containers}}{{.Name}}{{end}}'` | `vampi-secure` (seul conteneur sur ce réseau) |
| `docker compose logs \| grep -c '" 500 '` | `0` (aucune erreur serveur) |

---

## 4. Gouvernance, Documentation et Garde-fous Locaux

- **Workflow Git (`CONTRIBUTING.md`) :** Tout développement s'effectue sur une branche dédiée et fait l'objet d'une *Pull Request* relue avant fusion sur `main`.
- **Hooks `pre-commit` (`.pre-commit-config.yaml`) :**
  - Interdiction des commits directs sur la branche `main` (`no-commit-to-branch`).
  - Validation syntaxique des fichiers YAML et JSON (`check-yaml`, `check-json`).
  - Détection de secrets et clés privées avant chaque commit (`detect-private-key`, détection de secrets).
- **Politique de sécurité (`SECURITY.md`) :** Détaille chaque mécanisme de sécurité (objectif, outil, limites), la stratégie de seuils de sévérité et la gestion des faux positifs (`.trivyignore`) ainsi que des dettes de sécurité documentées.
- **Documentation technique (`docs/`) :**
  - `docs/inspection/` : cartographie initiale (`context.md`, `data_flow.md`, `technical_stack.md`, `trivy_scan_initial.md`).
  - `docs/contribution/` : justifications des configurations locales (`gitignore_justification.md`, `pre_commit_validation.md`).
  - `docs/collaboration/` : Docker et Compose, avant et après durcissement (`docker_etat_initial.md`, `dockerfile_securise.md`, `compose_isolation_reseau.md`).
  - `docs/automation/` : pipelines CI/CD, scans et dépendances (`sec_ci.md`, `sec_cd.md`, `trivy_scan.md`).
  - `docs/guides/` : notes de cours sur les concepts CI/CD et la sécurité (`concepts_cicd.md`).

---

## 5. Architecture des Pipelines CI/CD (GitHub Actions)

### 5.1 Workflows en place

- **`.github/workflows/trivy_scan.yml` :** Analyse automatisée de vulnérabilités et de secrets via Trivy avec génération de rapports multi-formats (`.txt`, `.json`, `.sarif`), résumé dans le *Job Summary* GitHub Actions et conservation en *artifacts*.

### 5.2 Architecture cible CI/CD (`sec_ci.yml` & `sec_cd.yml`)

Les pipelines complets suivent les principes de moindre privilège (`GITHUB_TOKEN` restreint), d'exécution sur runners éphémères, d'épinglage des actions par hash SHA complet et de séparation des responsabilités :

```text
[Push / Merge sur main]
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│  CI : .github/workflows/sec_ci.yml (< 10 min)               │
│  ├── Job 1 : Scan de secrets (Gitleaks / Trivy)             │
│  ├── Job 2 : Analyse statique SAST (Semgrep / CodeQL)       │
│  └── Job 3 : Analyse des dépendances SCA (Trivy)            │
│        └─► Génération des rapports horodatés & métriques    │
└──────────────────────────────┬──────────────────────────────┘
                               │ Si gates validés
                               ▼
┌─────────────────────────────────────────────────────────────┐
│  CD : .github/workflows/sec_cd.yml (4 jobs enchaînés)       │
│  ├── Job 1 build-push  : build + publication GHCR (digest)  │
│  ├── Job 2 scan-image  : scan Trivy BLOQUANT + SBOM         │
│  ├── Job 3 sign-attest : signature keyless Cosign +         │
│  │                       attestations SBOM, scan, SLSA      │
│  └── Job 4 verify      : cosign verify / verify-attestation │
│                          (lecture seule, 1 step par type)   │
└─────────────────────────────────────────────────────────────┘
```

Détail des jobs, permissions et vérification manuelle : [docs/automation/sec_cd.md](docs/automation/sec_cd.md).

### 5.3 Historique des Audits et Métriques

Les rapports d'audit produits à chaque jalon sont archivés dans `reports/` :

- **Scans Trivy (`reports/trivy/`) :** `trivy-2026-12-03_0028.txt` (audit initial de référence).
- **Contrôles Pre-commit (`reports/pre-commit/`) :** `pre-commit_202612-03_1436.txt`, `pre-commit_2026-03-12_1459.txt`.
- **Audits Docker & Compose (`reports/docker/`) :** `docker_2026-04-12_1126.txt`, `docker_2026-04-12_1513.txt`, `docker_2026-04-12-1616.txt`, `dockerfile_securise_2026-12-05_1531.txt`.
- *(À compléter au fil des runs CI/CD)* Tableau de suivi des exécutions sur `main` (captures d'écran des runs GitHub Actions, évolution des CVE par niveau de criticité `CRITICAL` / `HIGH` / `MEDIUM` / `LOW`, et liens vers les artefacts publiés sur GHCR).