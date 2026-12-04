# État Docker post-modification de `docker-compose.yaml` (Issue #11 — Collaboration)

Ce document fait suite à l'état initial avant modification et analyse les sorties des commandes de configuration, de build/démarrage, d'exécution applicative (`curl` et `logs`) et d'inspection réseau (`docker network inspect`) après la mise à jour de `docker-compose.yaml`.

---

## 1. Synthèse des commandes exécutées

| Commande / Étape | Résultat observé | Détails techniques |
| :--- | :--- | :--- |
| **`docker compose config`** | Validé sans erreur | Projet `b-dev-500-ren-5-1-safeops-3`, 2 services (`vampi-secure`, `vampi-vulnerable`), réseaux dédiés `net-vampi-secure` et `net-vampi-vulnerable` (`bridge`), `restart: unless-stopped`, ports `5001:5000` et `5002:5000`. |
| **`docker compose up -d --build`** | Succès (`56.1s`, 18/18 étapes) | Base `python:3.11-alpine@sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1`, build multi-stage (`builder` -> `stage-1`), contexte transféré de `86.23MB` (`.dockerignore` de `95B`), création des 2 réseaux et démarrage des 2 conteneurs. |
| **`docker compose ps`** | 2 conteneurs `Up` | `vampi-secure` (`0.0.0.0:5001->5000/tcp`) et `vampi-vulnerable` (`0.0.0.0:5002->5000/tcp`), commande `"python app.py"`. |
| **`docker compose logs --tail=30`** | Serveur actif avec Debug ON | `Werkzeug/2.2.3 Python/3.11.18`, écoute sur `0.0.0.0:5000` (`172.19.0.2` et `172.20.0.2`), `Debug mode: on` et `Debugger PIN` affichés. |
| **`curl` sur `:5001` et `:5002`** | `HTTP/1.1 200 OK` | `:5001` retourne `"vulnerable":0` ; `:5002` retourne `"vulnerable":1`. |
| **`docker network inspect`** | Segmentation réseau confirmée | `default` (`172.18.0.0/16`) sans conteneur (`Containers: {}`), `net-vampi-secure` (`172.19.0.0/16`) avec uniquement `vampi-secure` (`172.19.0.2/16`), `net-vampi-vulnerable` (`172.20.0.0/16`) avec uniquement `vampi-vulnerable` (`172.20.0.2/16`). |

---

## 2. Ce qu'il faut interpréter de cet état

### Ce qui a progressé par rapport à l'état initial
* **Segmentation réseau effective au niveau Compose et Docker :** les deux services ne partagent plus le réseau `default` ; chacun est rattaché à son propre réseau `bridge` dédié (`172.19.0.0/16` vs `172.20.0.0/16`), ce qui empêche la résolution directe et la communication latérale entre `vampi-secure` et `vampi-vulnerable` sur un réseau applicatif commun.
* **Séparation claire des deux modes VAmPI :** `vampi-secure` tourne avec `vulnerable: "0"` sur le port hôte `5001` et `vampi-vulnerable` avec `vulnerable: "1"` sur le port hôte `5002`, avec `tokentimetolive: "3600"` et `restart: unless-stopped`.
* **Éléments de durcissement visibles dans le build :** le `Dockerfile` utilisé emploie déjà une image `python:3.11-alpine` épinglée par digest SHA256 et une structure multi-stage (`builder` / `stage-1`) qui copie `/usr/local/lib` et `/usr/local/bin` vers l'image finale.
