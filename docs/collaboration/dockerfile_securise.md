# Dockerfile et `.dockerignore` sécurisés (Issue #10 — Collaboration)

Ce document décrit les modifications apportées au [Dockerfile](../../Dockerfile) et au [.dockerignore](../../.dockerignore), et les vérifications qui les valident.

- **Rapport des commandes** : [reports/docker/dockerfile_securise_2026-12-05_1531.txt](../../reports/docker/dockerfile_securise_2026-12-05_1531.txt)

---

## 1. Synthèse avant / après

| Critère | Avant | Après |
| :--- | :--- | :--- |
| **Image de base** | `python:3.11-alpine` (tag flottant) | `python:3.11.18-alpine3.24`, épinglée par digest SHA256 |
| **Correctifs système** | Aucun : 49 CVE Alpine (openssl, busybox, zlib, krb5) | `apk upgrade --no-cache` : **0 CVE Alpine** |
| **Utilisateur** | `root` | `vampi` (UID/GID `10001`, sans shell, sans mot de passe) |
| **Droits sur le code** | Modifiable | Code en lecture seule (propriétaire `root`), seul `database/` accessible en écriture |
| **Multi-stage** | Oui, mais `bash`, `nano` et `g++` installés dans le builder | Builder réduit à `pip` dans un environnement virtuel ; aucun outil superflu |
| **Outils d'installation dans l'image finale** | `pip`, `setuptools`, `wheel`, `pre-commit` | Aucun (retirés) |
| **`HEALTHCHECK`** | Absent | Requête HTTP sur `/` toutes les 30 s |
| **Mode par défaut** | `vulnerable=1` | `vulnerable=0` (sécurisé par défaut, surchargé par Compose) |
| **Contenu copié** | Tout le dépôt (`.git/`, `.venv/`, `reports/`, `docs/`, `__pycache__/`...) | Liste blanche : 7 entrées strictement nécessaires |
| **Taille de l'image** | 180 MB | 129 MB |
| **`trivy config Dockerfile`** | 3 erreurs (DS-0002, DS-0025, DS-0026) | **0** |

---

## 2. Choix techniques

### 2.1 Image de base minimale et maintenue

- **Alpine** est une distribution minimale (~8 MB) : moins de paquets, donc moins de surface d'attaque et moins de CVE potentielles.
- **Python 3.11** reçoit des correctifs de sécurité jusqu'en octobre 2027. La version n'a pas été montée : les dépendances de VAmPI (SQLAlchemy 2.0.2, Flask 2.2.2) sont anciennes, et leur mise à jour relève du code applicatif.
- **Épinglage par digest** : le tag `3.11-alpine` change à chaque publication. Le digest `sha256:...` garantit que tout le monde construit à partir des mêmes octets et qu'une image de base modifiée ne peut pas être substituée.
- **`apk upgrade --no-cache`** : l'image de base publiée embarquait des paquets Alpine vulnérables pour lesquels un correctif existait déjà.

### 2.2 Exécution non-root

- L'utilisateur `vampi` est créé avec un UID fixe (`10001`), pour des droits prévisibles sur l'hôte et dans les volumes.
- Le code appartient à `root` : si l'application est compromise (injection SQL, débogueur Werkzeug...), l'attaquant ne peut ni modifier le code ni installer de paquet.
- Seul `database/`, où la base SQLite est créée au démarrage (`docker_entrypoint.py`, issue #62) et réinitialisée par `/createdb`, est accessible en écriture à `vampi`.

### 2.3 Multi-stage build

- **Étape `builder`** : crée un environnement virtuel `/opt/venv` et y installe les dépendances. `pre-commit` (outil de développement présent dans `requirements.txt`) est filtré, puis `pip` et `setuptools` sont retirés.
- **Étape finale** : ne récupère que `/opt/venv` et le code. Aucun outil de compilation ni gestionnaire de paquets Python n'y subsiste.

### 2.4 `.dockerignore` en liste blanche

Tout est exclu (`*`), puis seuls les fichiers nécessaires sont réautorisés :

- `app.py`, `config.py` ;
- `api_views/`, `models/` ;
- `database/__init__.py` ;
- `openapi_specs/openapi3.yml` ;
- `requirements.txt`.

Avantage par rapport à une liste noire : un fichier ajouté plus tard au dépôt (secret, `.env`, rapport, base de données locale) n'entre **jamais** dans l'image par oubli. Les caches Python, bases SQLite et fichiers `.env` sont exclus à nouveau même à l'intérieur des dossiers autorisés.

---

## 3. Vérifications effectuées

Toutes les sorties sont dans le [rapport](../../reports/docker/dockerfile_securise_2026-12-05_1531.txt).

| Vérification | Résultat |
| :--- | :--- |
| `docker compose up -d --build` | Les 2 conteneurs démarrent et passent à l'état `healthy` |
| `docker exec <conteneur> id` | `uid=10001(vampi)` sur les deux conteneurs |
| Contenu de `/vampi` | Uniquement le code applicatif et la spécification OpenAPI |
| Écriture dans `/vampi/app.py` | `Permission denied` |
| `python -m pip` | `No module named pip` |
| `GET /` sur `:5001` et `:5002` | `"vulnerable":0` et `"vulnerable":1` |
| `GET /createdb` | `Database populated.` (écriture dans `database/` fonctionnelle) |
| `trivy config Dockerfile` | 0 mauvaise configuration |

---

## 4. Limites et points restants

- **Dépendances applicatives vulnérables** : Trivy relève encore 23 CVE dans `PyJWT 2.6.0`, `Werkzeug 2.2.3` et `Flask 2.2.2`. Elles viennent de `requirements.txt` et de VAmPI lui-même ; leur correction passe par une mise à jour des dépendances, hors du périmètre du Dockerfile.
- ~~**Mode debug Flask actif et serveur de développement**~~ : corrigé, voir la section 5.
- ~~**`debug=True` reste écrit dans `app.py`**~~ : corrigé pour l'instance sécurisée par l'issue #17 (voir [SECURITY.md](../../SECURITY.md), section 4.4). Avec `vulnerable=1`, `python app.py` active toujours le débogueur, volontairement.
- **Reproductibilité partielle** : `apk upgrade` et les dépendances non épinglées (`swagger-ui-bundle`) installent la dernière version du jour. Deux builds à des dates différentes peuvent donc différer. Il faut reconstruire régulièrement l'image et mettre à jour le digest de base.
- **Durcissement à l'exécution** : `read_only`, `cap_drop: [ALL]` et `security_opt: no-new-privileges` se configurent dans `docker-compose.yaml`. L'image est compatible avec ces options (seul `database/` doit rester accessible en écriture, via un volume ou un `tmpfs`).

---

## 5. Correctif : débogueur Werkzeug et exposition des ports

### 5.1 Constat

- **Débogueur Werkzeug exposé.** L'image lançait `python app.py`, qui démarre Flask avec `debug=True`. Toute erreur 500 (par exemple `GET /books/v1` avant `/createdb`) renvoyait la page du débogueur Werkzeug : trace complète, requête SQL, code source, et une **console Python interactive** (`EVALEX = true`) protégée uniquement par un PIN affiché dans les logs du conteneur. C'était vrai aussi sur `vampi-secure`, car l'interrupteur `vulnerable=0` ne couvre pas ce point.
- **Ports publiés sur toutes les interfaces.** `5001:5000` et `5002:5000` exposaient les deux API sur `0.0.0.0`, donc à tout le réseau local de la machine hôte, y compris l'instance volontairement vulnérable.

### 5.2 Correction

| Fichier | Modification |
| :--- | :--- |
| [Dockerfile](../../Dockerfile) | `CMD` lance **Gunicorn** (`config:vuln_app`, 1 processus et 4 threads depuis l'issue #17) au lieu de `python app.py`. Gunicorn n'exécute jamais `app.run(debug=True)`, donc le débogueur n'est jamais activé. `--no-control-socket` désactive le socket d'administration de Gunicorn, inutile ici |
| [requirements.txt](../../requirements.txt) | Ajout de `gunicorn==27.0.1`, version épinglée |
| [docker-compose.yaml](../../docker-compose.yaml) | Ports publiés uniquement sur la boucle locale : `127.0.0.1:5001:5000` et `127.0.0.1:5002:5000` |

Le point d'entrée est `config:vuln_app` et non `app:vuln_app` : importer `app.py` en premier provoque une erreur d'import circulaire (`cannot import name 'vuln' from partially initialized module 'app'`).

### 5.3 Vérifications

| Vérification | Résultat |
| :--- | :--- |
| `docker compose ps` | Les 2 conteneurs sont `healthy`, ports `127.0.0.1:5001` et `127.0.0.1:5002` |
| Processus dans le conteneur | `gunicorn ... config:vuln_app`, utilisateur `vampi` |
| `GET /books/v1` avant `/createdb` | HTTP 500 avec un JSON générique, **sans débogueur ni trace** |
| `GET /` sur `:5001` et `:5002` | `"vulnerable":0` et `"vulnerable":1` |
| `/createdb` puis `GET /books/v1` | HTTP 200 sur les deux instances |
| Accès depuis l'IP réseau de la machine (`<IP>:5002`) | Connexion refusée |
| `trivy config Dockerfile` | 0 mauvaise configuration |
| `trivy image` | Aucune vulnérabilité ajoutée par Gunicorn |

### 5.4 Limites

- La trace complète de l'erreur reste écrite dans les **logs** du conteneur (`docker logs`). C'est utile pour le diagnostic, mais quiconque a accès au démon Docker peut la lire.
- La limitation à `127.0.0.1` empêche l'accès depuis le réseau. Elle ne protège pas contre un autre programme local ou un autre utilisateur de la machine.
- La base SQLite reste dans la couche en écriture du conteneur : elle est perdue à chaque recréation, et `/createdb` doit être rappelé.


## 6. Correctif : vulnérabilités critiques Alpine (`krb5-libs` et `sqlite-libs`)

### 6.1 Constat

- Lors de l'étape `2/4 Scan de l'image publiée et génération du SBOM` (`Gate - bloquer sur les vulnérabilités CRITICAL et HIGH corrigeables`), Trivy a bloqué le pipeline (`exit code 1`) sur deux vulnérabilités `CRITICAL` corrigeables dans l'image Alpine :
  - `CVE-2026-137717` sur `krb5-libs` (`1.22.3-r0` -> `1.22.4-r0`)
  - `CVE-2026-119586` sur `sqlite-libs` (`3.54.1-r0` -> `3.54.1-r1`)

### 6.2 Correction

| Fichier | Modification |
| :--- | :--- |
| [Dockerfile](../../Dockerfile) | Rafraîchissement de l'index (`apk update`) et installation/mise à jour explicite de `krb5-libs=1.22.4-r0` et `sqlite-libs=3.54.1-r1` via `apk add --no-cache` dans le bloc `RUN` système |

### 6.3 Vérifications

| Vérification | Résultat |
| :--- | :--- |
| Build de l'image Docker | `krb5-libs` (`1.22.4-r0`) et `sqlite-libs` (`3.54.1-r1`) installés sans erreur |
| Workflow `sec_cd.yml` (étape 2 Trivy gate) | Aucune vulnérabilité `CRITICAL` ou `HIGH` corrigeable bloquante sur ces paquets |