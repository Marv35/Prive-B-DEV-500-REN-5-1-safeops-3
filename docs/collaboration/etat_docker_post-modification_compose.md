# État Docker post-modification de `docker-compose.yaml` (Issue #11 — Collaboration)

Ce document fait suite à l'état initial avant modification et analyse les sorties des commandes de configuration, de build/démarrage, d'exécution applicative (`curl` et `logs`), d'inspection réseau (`docker network inspect`) et de validation active de l'isolation inter-conteneurs après la mise à jour de `docker-compose.yaml`.

## 1. Synthèse factuelle des commandes exécutées

| Commande / Étape | Résultat observé | Détails techniques | 
| ----- | ----- | ----- | 
| **`docker compose config`** | Validé sans erreur | Projet `b-dev-500-ren-5-1-safeops-3`, 2 services (`vampi-secure`, `vampi-vulnerable`), réseaux dédiés `net-vampi-secure` et `net-vampi-vulnerable` (`bridge`), `restart: unless-stopped`, ports `5001:5000` et `5002:5000`. | 
| **`docker compose up -d --build`** | Succès (`56.1s`, 18/18 étapes) | Base `python:3.11-alpine@sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, build multi-stage (`builder` -> `stage-1`), contexte transféré de `86.23MB` (`.dockerignore` de `95B`), création des 2 réseaux et démarrage des 2 conteneurs. | 
| **`docker compose ps`** | 2 conteneurs `Up` | `vampi-secure` (`0.0.0.0:5001->5000/tcp`) et `vampi-vulnerable` (`0.0.0.0:5002->5000/tcp`), commande `"python app.py"`. | 
| **`docker compose logs --tail=30`** | Serveur actif avec Debug ON | `Werkzeug/2.2.3 Python/3.11.18`, écoute sur `0.0.0.0:5000` (`172.19.0.2` et `172.20.0.2`), `Debug mode: on` et `Debugger PIN` affichés. | 
| **`curl` sur `:5001` et `:5002`** | `HTTP/1.1 200 OK` | `:5001` retourne `"vulnerable":0` ; `:5002` retourne `"vulnerable":1`. | 
| **`docker network inspect`** | Segmentation réseau confirmée | `default` (`172.18.0.0/16`) sans conteneur (`Containers: {}`), `net-vampi-secure` (`172.19.0.0/16`) avec uniquement `vampi-secure` (`172.19.0.2/16`), `net-vampi-vulnerable` (`172.20.0.0/16`) avec uniquement `vampi-vulnerable` (`172.20.0.2/16`). | 
| **Tests actifs d'isolation inter-conteneurs** | Isolation prouvée | Depuis `vampi-secure` vers `vampi-vulnerable` (`172.20.0.2:5000`) : résolution DNS rejetée (`socket.gaierror: [Errno -2] Name does not resolve`) et connexion TCP directe expirée (`TimeoutError: timed out`). |

## 2. Preuve pratique de l'isolation réseau (Tests actifs)

Afin de confirmer que la segmentation définie dans `docker-compose.yaml` bloque réellement toute communication latérale entre les deux instances, des tests actifs ont été exécutés directement depuis le conteneur `vampi-secure` vers `vampi-vulnerable`.

### Identification de l'adresse cible
* **Commande :** `docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' vampi-vulnerable`
* **Résultat :** `172.20.0.2` (sur le sous-réseau isolé `172.20.0.0/16`).

### Test A - Résolution DNS inter-services
* **Commande :**
  ```bash
  docker exec vampi-secure python -c "import socket; print(socket.gethostbyname('vampi-vulnerable'))"
  ```
* **Sortie observée :**
  ```text
  socket.gaierror: [Errno -2] Name does not resolve
  ```
* **Analyse :** Le résolveur DNS interne de Docker ne partage pas les noms de conteneurs entre deux réseaux `bridge` distincts (`net-vampi-secure` et `net-vampi-vulnerable`).

### Test B - Connexion TCP directe par adresse IP
* **Commande :**
  ```bash
  docker exec vampi-secure python -c "import socket; s = socket.socket(); s.settimeout(3); print(s.connect(('172.20.0.2', 5000)))"
  ```
* **Sortie observée :**
  ```text
  TimeoutError: timed out
  ```
* **Analyse :** Même en ciblant explicitement l'adresse IP privée `172.20.0.2` sur le port `5000`, aucun routage ni flux TCP n'est autorisé entre les deux réseaux. L'isolation est donc effective tant au niveau de la découverte (DNS) que du transport réseau (TCP), tout en conservant l'accès depuis l'hôte via les ports exposés (`5001` et `5002`).

## 3. Ce qu'il faut interpréter de cet état

### Ce qui est validé et acquis pour l'issue #11
* **Segmentation réseau prouvée en pratique :** les deux services ne partagent plus le réseau `default` ; chacun évolue dans son propre réseau `bridge` dédié (`172.19.0.0/16` vs `172.20.0.0/16`), et les tests actifs confirment l'impossibilité de communiquer d'un conteneur à l'autre.
* **Séparation fonctionnelle des deux instances VAmPI :** `vampi-secure` (`vulnerable: "0"` sur `:5001`) et `vampi-vulnerable` (`vulnerable: "1"` sur `:5002`) fonctionnent indépendamment avec `tokentimetolive: "3600"` et `restart: unless-stopped`.
* **Éléments de durcissement présents dans le build :** le `Dockerfile` actuel s'appuie sur `python:3.11-alpine` épinglé par digest SHA256 et une structure multi-stage (`builder` / `stage-1`).

### Points restant à surveiller ou finaliser (hors périmètre direct de `docker-compose.yaml`)
* **Serveur Flask de développement et mode debug actifs (`Debug mode: on`) :** les logs affichent `Debugger is active!` et l'avertissement de serveur de développement Werkzeug via `python app.py`. Ce point doit être contrôlé lors de la revue de sécurité / configuration applicative.
* **Paquets supplémentaires dans l'étape `builder` (`Dockerfile`) :** `RUN apk --update add bash nano g++` est présent dans `builder` ; il faudra vérifier avec le `Dockerfile` final de l'issue #10 qu'aucun outil superflu ne subsiste dans l'image finale et qu'un utilisateur non-root (`USER`) est bien configuré.
* **Contexte de build volumineux (`86.23MB`) malgré `.dockerignore` :** `.dockerignore` doit être complété (exclusion de `venv/`, `.git/`, `__pycache__/`, etc.) pour réduire le temps et le poids du transfert de contexte (`39.5s`).
* **Avertissement de casse (`FromAsCasing`) :** corriger `as` en `AS` dans le `Dockerfile` pour éliminer le warning de build.
