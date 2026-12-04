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

### Ce qui reste problématique ou à surveiller (écarts / risques)
* **Serveur Flask de développement et mode debug actifs dans les logs :** les journaux affichent `Debug mode: on`, `Debugger is active!` (avec un PIN affiché dans les logs) et l'avertissement `WARNING: This is a development server. Do not use it in a production deployment.` via `python app.py`. Exposer le débogueur Flask/Werkzeug, même en environnement de test/démo, représente un risque de sécurité important s'il est mal protégé ou laissé actif.
* **Paquets supplémentaires installés dans l'étape `builder` (`Dockerfile`) :** la sortie du build montre `RUN apk --update add bash nano g++` dans `builder`. Bien que la copie finale cible `/usr/local/lib` et `/usr/local/bin`, la présence de compilateur/outils (`g++`, `bash`, `nano`) dans l'étape de build doit être vérifiée dans le `Dockerfile` final pour s'assurer qu'aucun outil superflu ou paquet non nécessaire ne subsiste dans l'image finale ni n'alourdit la surface d'attaque/les vulnérabilités.
* **Contexte de build volumineux (`86.23MB`) malgré `.dockerignore` :** `transferring context: 86.23MB` indique que des dossiers volumineux (par exemple `venv/`, `.git/`, caches ou fichiers non nécessaires au runtime) sont encore envoyés au démon Docker lors du build, ce qui ralentit le transfert (`39.5s`) et signale que `.dockerignore` est encore incomplet.
* **Avertissement de casse dans le `Dockerfile` (`FromAsCasing`) :** `WARN: FromAsCasing: 'as' and 'FROM' keywords' casing do not match (line 1)` signale une incohérence de casse (`AS` vs `as`), à corriger pour maintenir un `Dockerfile` propre.
* **Réseaux déclarés avec `Internal: false` et exposition directe des deux ports sur l'hôte (`0.0.0.0:5001` et `0.0.0.0:5002`) :** les deux réseaux `bridge` sont externes (`Internal: false`) et les deux instances sont publiées sur toutes les interfaces (`0.0.0.0` et `[::]`). C'est cohérent pour tester les deux instances en local, mais il faut vérifier si l'isolation prévue par l'issue `#11` et le cahier des charges exige un réseau `internal: true` ou des restrictions supplémentaires selon le rôle des services.
* **Test d'isolation inter-conteneurs non encore prouvé par un test actif :** `docker network inspect` confirme que chaque conteneur est seul sur son réseau, mais aucun test de connectivité (ex. tentative d'appel/résolution entre `vampi-secure` et `vampi-vulnerable`) n'a encore été exécuté et consigné dans cette session.

---

## 3. Ce qu'il reste à faire (référence pour la suite)

1. **Finaliser et durcir le `Dockerfile` et le `.dockerignore` avec votre collègue :**
   * Corriger l'avertissement `FromAsCasing` (`AS` en majuscules).
   * Vérifier l'utilisateur non-root (`USER`), la suppression des dépendances/outils inutiles et l'absence de `debug=True` / serveur de dev non souhaité selon les exigences du projet.
   * Renforcer `.dockerignore` (exclure `venv/`, `.git/`, `__pycache__/`, rapports/docs inutiles au runtime) afin de réduire drastiquement la taille du contexte de build (`86.23MB`).
2. **Compléter la validation de l'isolation réseau et du cycle de vie :**
   * Exécuter un test concret d'isolation entre `vampi-secure` et `vampi-vulnerable` (et vérifier le comportement de la base via `/createdb` si nécessaire) puis arrêter proprement la stack avec `docker compose down`.
3. **Finaliser les livrables de la phase Collaboration :**
   * Mettre à jour la documentation (`README.md` / docs de collaboration) avec l'architecture et l'isolation réseau validées.
   * Produire le rapport Trivy de la phase Collaboration dans `reports/trivy/` sur `main` via PR, puis enchaîner sur les workflows CI/CD (`sec_ci.yml` et `sec_cd.yml`) du jalon suivant.