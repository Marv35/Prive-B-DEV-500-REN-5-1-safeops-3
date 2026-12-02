# Documentation des Flux de Données — Projet SafeOps

Ce document cartographie des flux de données du projet :
1. Les **flux applicatifs internes** de l'API cible **VAmPI** (requêtes HTTP, authentification JWT, persistance en base de données).

---

## 1. Flux de Données Applicatifs (VAmPI)

### 1.1 Vue d'ensemble des composants impliqués

* **Client HTTP / Navigateur :** Interagit avec l'API REST sur le port `5000` (`http://127.0.0.1:5000`) ou via l'interface **Swagger UI** exposée sur `/ui/`.
* **Couche API & Validation (`connexion` / `Flask` / `openapi_specs`) :** Reçoit les requêtes HTTP, valide le format des données entrantes (JSON) par rapport aux spécifications OpenAPI 3 et route les appels vers les contrôleurs Python.
* **Couche Métier & Authentification (`app.py`, `PyJWT`) :** Gère la logique applicative, le comportement dynamique selon le switch `vuln` / `vulnerable` (`1` ou `0`), ainsi que la génération et vérification des jetons JWT (durée de vie définie par `alive` / `tokentimetolive`).
* **Couche Persistance (`Flask-SQLAlchemy` / `SQLAlchemy`) :** Exécute les requêtes vers la base de données relationnelle locale.

### 1.2 Schéma des flux applicatifs

```text
[Client / Swagger UI (/ui/)]
       │
       │ 1. Requête HTTP (JSON / Header Authorization: Bearer <JWT>)
       ▼
[Connexion + Flask (Port 5000)] ──► Validation schéma (openapi_specs / jsonschema)
       │
       ├──► [GET /createdb] ──────────────────────► Initialisation & peuplement BDD
       │
       ├──► [Flux Utilisateurs (/users/v1/...)] ──► Création / Lecture / MAJ / Suppression
       │         └─► [POST /users/v1/login] ──────► Génération JWT (PyJWT, TTL = tokentimetolive)
       │
       └──► [Flux Livres (/books/v1/...)] ────────► Vérification JWT + Lecture/Écriture (Titre + Secret)
                 │
                 ▼
      [SQLAlchemy / Flask-SQLAlchemy]
                 │
                 ▼
       [Base de données locale]
```

### 1.3 Séquence détaillée des flux métier

1. **Initialisation de la base de données (prérequis obligatoire) :**
   * **Entrée :** Requête `GET /createdb`.
   * **Traitement :** Création des tables et insertion des données factices initiales via l'ORM SQLAlchemy.
   * **Sortie :** Confirmation de création (sans cet appel préalable, les autres endpoints génèrent une erreur de base de données).

2. **Consultation publique (utilisateur non authentifié) :**
   * **Entrée :** `GET /` ou `GET /users/v1`.
   * **Traitement :** Lecture des informations basiques des utilisateurs enregistrés en base.
   * **Sortie :** Liste des utilisateurs avec données minimales (à l'exception de l'endpoint exposé `GET /users/v1/_debug` qui divulgue l'ensemble des détails).

3. **Inscription et Authentification :**
   * **Inscription (`POST /users/v1/register`) :** Transmission des identifiants utilisateur $\rightarrow$ enregistrement en base de données.
   * **Connexion (`POST /users/v1/login`) :** Transmission des identifiants $\rightarrow$ vérification en base $\rightarrow$ génération et retour d'un **jeton JWT** signé (`PyJWT`) dont la validité temporelle dépend de `alive` / `tokentimetolive`.
   * **Gestion du compte :** Consultation du profil courant (`GET /me`), consultation par nom d'utilisateur (`GET /users/v1/{username}`), mise à jour de l'email (`PUT /users/v1/{username}/email`), mise à jour du mot de passe (`PUT /users/v1/{username}/password`) et suppression réservée aux administrateurs (`DELETE /users/v1/{username}`).

4. **Gestion des livres et secrets associés (utilisateur authentifié) :**
   * **Création (`POST /books/v1`) :** Envoi du jeton JWT + charge utile JSON (`title`, `secret`) $\rightarrow$ validation du jeton $\rightarrow$ stockage du livre et de son secret associés à l'utilisateur en base (chaque titre de livre est unique par utilisateur).
   * **Consultation globale (`GET /books/v1`) :** Lecture de la liste des livres enregistrés.
   * **Consultation détaillée (`GET /books/v1/{book}`) :** Envoi du jeton JWT + titre du livre $\rightarrow$ récupération du livre et de son `secret` depuis la base de données (destiné uniquement au propriétaire du livre).

### 1.4 Points d'exposition et surfaces d'attaque des flux

* **Endpoints exposés :** `/`, `/createdb`, `/ui/`, `/me`, `/users/v1`, `/users/v1/_debug`, `/users/v1/register`, `/users/v1/login`, `/users/v1/{username}`, `/users/v1/{username}/email`, `/users/v1/{username}/password`, `/books/v1`, `/books/v1/{book}`.
* **failles de sécurité intentionnellement intégrées (OWASP API Top 10) :**
  * *Exposition excessive de données :* fuite de données sensibles via `GET /users/v1/_debug`.
  * *Failles de contrôle d'accès :* accès non autorisé aux secrets d'autrui (*BOLA*), changement de mot de passe non autorisé, modification non filtrée d'attributs (*Mass Assignment*), énumération d'utilisateurs/mots de passe.
  * *Failles d'authentification et d'injection :* contournement JWT via clé de signature faible, injections SQL (*SQLi*) vers la base de données, *RegexDOS* et absence de *rate limiting*.

---

## 2. Flux de Données du Cycle de Vie DevSecOps (SafeOps)

### 2.1 Flux d'intégration et garde-fous locaux (Contribution)

```text
[Poste Développeur (Branche dédiée)]
       │
       │ git commit
       ▼
[Hooks pre-commit (.pre-commit-config.yaml)]
       ├──► Vérification branche (Blocage si commit direct sur main)
       ├──► Validation syntaxique (YAML / JSON / OpenAPI)
       └──► Détection de secrets (Gitleaks / hooks dédiés)
       │
       │ Si conforme : git push + ouverture Pull Request
       ▼
[Dépôt GitHub (Branche dédiée -> PR vers main)]
```

* **Données entrantes :** Modifications du code source VAmPI (issu du commit `f16052d`, hors `.git/` et `.github/`), fichiers de configuration, documentation et fichiers d'infrastructure.
* **Filtres appliqués :** `.gitignore` (exclusion des fichiers sensibles, bases locales et artefacts temporaires) et `.pre-commit-config.yaml`.
* **Flux de validation :** Revue obligatoire de la Pull Request par au moins un autre membre de l'équipe avant fusion sur `main`.

### 2.2 Flux d'isolation réseau en exécution conteneurisée (Collaboration)

* **Contexte de build :** Code source filtré par `.dockerignore` transmis au moteur Docker pour construire une image multi-étapes (*multi-stage*) exécutée sous utilisateur non-root.
* **Flux réseau orchestrés (`docker-compose.yml`) :** Isolation des conteneurs sur des réseaux Docker dédiés, exposition contrôlée du port applicatif `5000` et injection des paramètres d'environnement (`vulnerable`, `tokentimetolive`).

### 2.3 Flux des Pipelines CI/CD et Artefacts (Automation)

```text
[Fusion / Push sur main]
       │
       ▼
[Workflow CI : .github/workflows/sec_ci.yml (Runners éphémères)]
       ├──► Job 1 : Scan de secrets ──────────────┐
       ├──► Job 2 : Analyse SAST (Code Python) ───┼──► Rapports horodatés + Métriques CVE sur GitHub
       └──► Job 3 : Analyse SCA (requirements.txt)┘
       │
       │ Si tous les gates sont validés (selon seuils SECURITY.md)
       ▼
[Workflow CD : .github/workflows/sec_cd.yml (Runners éphémères)]
       ├──► Build image conteneur (Dockerfile)
       ├──► Scan de vulnérabilités de l'image
       ├──► Génération du SBOM
       ├──► Signature keyless & vérification de signature (Cosign)
       └──► Publication vers [GitHub Container Registry (GHCR)]
                 ├──► Image conteneur signée
                 ├──► Attestation de provenance
                 └──► SBOM rattaché à la release
```

* **Données d'entrée des pipelines :** Code source de la branche `main`, dépendances `requirements.txt`, fichiers d'exclusion des faux positifs (`.trivyignore`, `.semgrepignore`, `gitleaks.toml`) et variables/secrets GitHub Actions (`GITHUB_TOKEN` aux permissions minimales).
* **Données de sortie et traçabilité :**
  * Rapports d'audit manuels par jalon sauvegardés dans le dépôt (`reports/trivy-DATE.txt`).
  * Rapports complets horodatés produits par la CI et métriques de vulnérabilités (nombre de CVE par criticité) affichées dans l'interface GitHub.
  * Artefacts immuables publiés dans **GHCR** : image Docker signée, attestation de provenance et SBOM associé à la *release*.