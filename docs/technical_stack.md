# Stack Technique - Projet SafeOps

Ce document recense l'ensemble des technologies, bibliothèques, outils et infrastructures constituant la stack technique du projet **SafeOps**.

---

## 1. Application Cible (VAmPI)

* **Nature :** API REST délibérément vulnérable basée sur l'OWASP Top 10 pour les API.
* **Dépôt et version de référence :** `https://github.com/erev0s/VAmPI.git` — Commit exact `f16052dce83f05847133ec98f01c5193a41de7d8` (`f16052d`).
* **Langage :** Python 3.
* **Point d'entrée :** `app.py` (configuration dans `config.py`).
* **Port d'écoute par défaut :** `5000` (`http://127.0.0.1:5000`).
* **Spécifications et documentation d'API intégrées :**
  * **OpenAPI 3** (fichiers situés dans le répertoire `openapi_specs`).
  * **Swagger UI** exposé sur la route `/ui/`.
  * **Collection Postman** incluse.
* **Base de données :** ORM SQLAlchemy (initialisation et peuplement via l'endpoint `GET /createdb`).
* **Paramètres d'exécution :**
  * Activation/désactivation du mode vulnérable : variable `vuln` (`app.py`) ou variable d'environnement `vulnerable` (`1` par défaut, `0` pour le mode sécurisé).
  * Durée de vie des jetons d'authentification : variable `alive` (`app.py`) ou variable d'environnement `tokentimetolive` (en secondes, `60` par défaut).

---

## 2. Dépendances Python (`requirements.txt` / `pip freeze`)

| Catégorie | Package | Version | Rôle technique dans l'application |
| :--- | :--- | :--- | :--- |
| **Framework Web & API** | `Flask` | `2.2.2` | Micro-framework web servant l'API REST. |
| | `connexion` | `2.14.2` | Génération et validation des routes REST à partir des spécifications OpenAPI. |
| | `Werkzeug` | `2.2.3` | Bibliothèque WSGI sous-jacente à Flask (routage, requêtes/réponses). |
| | `swagger-ui-bundle` | `0.0.9` | Fichiers statiques de l'interface Swagger UI (`/ui/`). |
| **Base de données & ORM** | `SQLAlchemy` | `2.0.2` | Boîte à outils SQL et ORM. |
| | `Flask-SQLAlchemy` | `3.0.3` | Intégration de SQLAlchemy dans Flask. |
| | `greenlet` | `3.5.6` | Gestion de coroutines légères utilisée par SQLAlchemy. |
| **Sécurité & Authentification** | `PyJWT` | `2.6.0` | Encodage, décodage et vérification des jetons JWT. |
| | `itsdangerous` | `2.2.0` | Signature cryptographique de données pour Flask. |
| | `certifi` | `2026.11.20` | Certificats racines CA pour la vérification SSL/TLS. |
| | `MarkupSafe` | `2.1.2` | Échappement sécurisé des chaînes HTML/XML. |
| **Validation & Sérialisation** | `jsonschema` | `4.17.3` | Validation des structures JSON selon JSON Schema. |
| | `pyrsistent` | `0.20.0` | Structures de données persistantes (dépendance de `jsonschema`). |
| | `PyYAML` | `6.0.4` | Parseur et sérialiseur YAML (lecture des spécifications OpenAPI). |
| | `attrs` | `26.1.0` | Définition et validation de classes Python. |
| **Réseau & HTTP** | `requests` | `2.34.2` | Client HTTP Python. |
| | `urllib3` | `2.8.0` | Client HTTP bas niveau utilisé par `requests`. |
| | `idna` | `3.20` | Gestion des noms de domaine internationalisés (IDNA). |
| | `charset-normalizer` | `3.5.3` | Détection d'encodage de caractères. |
| **Templates & CLI / Utilitaires** | `Jinja2` | `3.1.6` | Moteur de templates utilisé par Flask. |
| | `click` | `8.5.1` | Création d'interfaces en ligne de commande (CLI). |
| | `clickclick` | `20.10.2` | Extension utilitaire pour `click`. |
| | `inflection` | `0.5.1` | Transformation de chaînes de caractères (`camelCase`, `snake_case`, etc.). |
| | `packaging` | `26.4` | Manipulation et comparaison des versions de packages Python. |
| | `typing_extensions` | `4.16.0` | Rétroportage des annotations de types Python. |

---

## 3. Conteneurisation et Orchestration (Jalon Collaboration)

* **Conteneurisation :** **Docker**
  * Construction multi-étapes (*multi-stage build*).
  * Image de base Python minimale et maintenue.
  * Exécution obligatoire sous un **utilisateur non-root**.
  * Filtrage du contexte de build via `.dockerignore`.
* **Orchestration et isolation :** **Docker Compose** (`docker-compose.yml`)
  * Orchestration des services applicatifs.
  * Isolation des services via des réseaux Docker dédiés.
* **Analyse statique du Dockerfile (recommandée) :** **Hadolint**.

---

## 4. Contrôle de Version et Garde-fous Locaux (Jalon Contribution)

* **Gestionnaire de versions :** **Git** / **GitHub** (branches dédiées et Pull Requests revues obligatoires avant fusion sur `main`).
* **Hooks pré-commit :** **pre-commit** (`.pre-commit-config.yaml`)
  * Blocage des commits directs sur `main`.
  * Validation syntaxique des fichiers YAML et JSON.
  * Détection de secrets en amont du commit (ex. Gitleaks / hooks communautaires).

---

## 5. Pipelines CI/CD et Chaîne de Confiance (Jalon Automation)

* **Plateforme CI/CD :** **GitHub Actions** (`.github/workflows/sec_ci.yml` et `.github/workflows/sec_cd.yml`)
  * Runners éphémères.
  * Épinglage des actions par hash SHA-1 complet (40 caractères).
  * Permissions `GITHUB_TOKEN` restreintes au strict minimum.
* **Outils d'audit et de sécurité (CI) :**
  * **Scan de vulnérabilités / SCA / Conteneurs :** Trivy (obligatoire aux jalons d'audit, sauvegardé dans `reports/trivy-DATE.txt`), ou alternatives listées au sujet (Grype, Snyk).
  * **Détection de secrets :** Gitleaks, TruffleHog ou Trivy.
  * **Analyse statique de code (SAST) :** Semgrep, CodeQL, Bearer ou SonarQube.
  * **Fichiers d'exclusion des faux positifs :** `.trivyignore`, `.semgrepignore`, `gitleaks.toml`.
* **Registre, SBOM et Signature (CD) :**
  * **Registre de conteneurs :** GitHub Container Registry (**GHCR**).
  * **Génération de SBOM :** Syft, Cdxgen, Spdx-sbom-generator ou Trivy (rattaché à la *release* dans le registre).
  * **Signature *keyless* et attestation de provenance :** **Cosign** (vérification automatisée de la signature dans le pipeline CD).
  