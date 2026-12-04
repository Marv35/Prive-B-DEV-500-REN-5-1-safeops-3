# État des lieux initial Docker — Jalon 3 (*Collaboration*)

Ce document constitue la référence initiale de l'environnement conteneurisé du projet **SafeOps** avant les modifications d'orchestration et d'isolation réseau prévues dans l'issue `#11` (`docker-compose.yml`).

---

## 1. Synthèse de l'état observé

| Composant / Métrique | Valeur observée | Source de vérification |
| :--- | :--- | :--- |
| **Projet Compose** | `b-dev-500-ren-5-1-safeops-3` | `docker compose config` |
| **Service 1 (sécurisé)** | `vampi-secure` (`Up`, port hôte `5001 -> 5000/tcp`, `vulnerable: "0"`, `tokentimetolive: "3600"`) | `docker compose ps` / `config` |
| **Service 2 (vulnérable)** | `vampi-vulnerable` (`Up`, port hôte `5002 -> 5000/tcp`, `vulnerable: "1"`, `tokentimetolive: "3600"`) | `docker compose ps` / `config` |
| **Réseau actif** | Réseau unique par défaut : `b-dev-500-ren-5-1-safeops-3_default` (`172.18.0.2` et `172.18.0.3`) | `docker compose config` / `logs` |
| **Images construites** | `b-dev-500-ren-5-1-safeops-3-vampi-secure:latest` (338 MB) et `b-dev-500-ren-5-1-safeops-3-vampi-vulnerable:latest` (338 MB) | `docker images` |
| **Serveur applicatif** | Serveur de développement Flask (`python app.py`) avec `Debug mode: on` et `Debugger PIN` actif | `docker compose logs` |

---

## 2. Interprétation détaillée des sorties

### 2.1. État des conteneurs et exposition réseau (`docker compose ps` & `config`)
* **Démarrage fonctionnel :** Les deux conteneurs (`vampi-secure` et `vampi-vulnerable`) démarrent sans erreur et répondent aux requêtes HTTP (`GET /`, `GET /ui/`, `GET /openapi.json` validés sur `vampi-secure`).
* **Différenciation des modes :** Les variables d'environnement distinguent correctement l'instance non vulnérable (`vulnerable: "0"` sur `5001`) de l'instance vulnérable (`vulnerable: "1"` sur `5002`), avec une durée de vie de jeton JWT fixée à `3600` secondes.
* **Absence d'isolation réseau :** Les deux services sont rattachés au même réseau `default` (`b-dev-500-ren-5-1-safeops-3_default`), dans le même sous-réseau (`172.18.0.2` et `172.18.0.3`). Ils peuvent donc communiquer librement entre eux sans cloisonnement.
* **Exposition large sur l'hôte :** Les ports sont publiés sur toutes les interfaces réseau (`0.0.0.0:5001->5000/tcp` et `0.0.0.0:5002->5000/tcp`) plutôt que restreints à l'interface locale si l'accès externe n'est pas requis.

### 2.2. Journaux d'exécution applicatifs (`docker compose logs`)
* **Serveur de développement Flask en cours d'exécution :** Les deux conteneurs exécutent directement `python app.py` avec le serveur intégré Werkzeug (`WARNING: This is a development server. Do not use it in a production deployment.`).
* **Mode Debug actif :** Les journaux indiquent explicitement `* Debug mode: on` et `* Debugger is active!` (avec affichage du `Debugger PIN` dans les logs) sur `vampi-secure` comme sur `vampi-vulnerable`.

### 2.3. Images Docker locales (`docker images`)
* **Double build d'images identiques :** Compose construit deux images distinctes (`vampi-secure:latest` et `vampi-vulnerable:latest`) à partir du même contexte et du même `Dockerfile`, chacune occupant `338 MB` sur disque (`80.7 MB` de contenu), alors que seule la variable d'environnement `vulnerable` diffère entre les deux services.
* **Image de test résiduelle :** L'image `hello-world:latest` est toujours présente localement (`In Use` par un ancien conteneur arrêté).

---

## 3. Ce qui ne va pas et ce qui doit être corrigé (vs Cahier des charges)

Le tableau suivant recense les écarts identifiés par rapport aux objectifs du projet **SafeOps** et aux exigences du **Jalon 3 — Collaboration** :

| Point problématique identifié | Constat factuel dans l'état actuel | Exigence du cahier des charges / Risque | Action corrective attendue |
| :--- | :--- | :--- | :--- |
| **1. Absence d'isolation réseau entre services** | Les deux services partagent l'unique réseau `b-dev-500-ren-5-1-safeops-3_default` (`172.18.0.2` et `172.18.0.3`). | **Jalon 3 (Issue #11) :** *Orchestrer et isoler les services via `docker-compose.yml`.* Un réseau partagé par défaut permet des communications latérales non maîtrisées entre une instance vulnérable et une instance sécurisée. | Déclarer des réseaux dédiés et isolés dans `docker-compose.yml` (par exemple un réseau distinct par service ou une segmentation explicite) et ne plus dépendre du réseau `default` partagé. |
| **2. Exposition réseau trop large sur l'hôte** | Les ports `5001` et `5002` sont publiés sur `0.0.0.0` et `[::]` (`0.0.0.0:5001->5000/tcp`). | **Principe de moindre exposition :** En environnement local de développement/test, exposer sur `0.0.0.0` rend l'API vulnérable accessible depuis tout le réseau local de la machine hôte. | Restreindre l'écoute hôte à `127.0.0.1` (`127.0.0.1:5001:5000` et `127.0.0.1:5002:5000`) dans `docker-compose.yml`. |
| **3. Mode Debug Flask actif (`Debug mode: on`)** | Le débogueur interactif Werkzeug est actif dans les deux conteneurs, y compris sur `vampi-secure`. | **Sécurisation de l'exécution :** Le mode debug expose une surface d'attaque critique (exécution de code à distance via la console Werkzeug en cas d'accès au PIN) et contredit le rôle de l'instance `vampi-secure`. | Désactiver le mode debug (au minimum sur `vampi-secure`, ou via configuration/variables d'environnement maîtrisées sans réécrire l'architecture de l'application). |
| **4. Absence de durcissement et de contrôle de santé dans Compose** | Aucun `healthcheck`, aucune politique `restart`, ni restriction de privilèges conteneur (`read_only`, `cap_drop`, `security_opt`) dans `docker compose config`. | **Jalon 3 — Collaboration :** Garantir une orchestration robuste, observable et conforme aux bonnes pratiques DevSecOps. | Ajouter les directives de résilience et de durcissement pertinentes dans `docker-compose.yml` (`healthcheck`, `restart`, `no-new-privileges`, etc.). |
| **5. Duplication inutile du build d'image** | Deux images identiques de `338 MB` (`vampi-secure` et `vampi-vulnerable`) sont buildées séparément à partir du même `Dockerfile`. | **Optimisation des builds et de la future chaîne CI/CD (Jalon 4) :** Éviter de construire et scanner deux fois exactement la même image lorsqu'une seule image paramétrable par variable d'environnement suffit. | Utiliser une image commune (`image: vampi:local` ou référence partagée) configurée au runtime via `environment` (`vulnerable: "0"` vs `vulnerable: "1"`). |
| **6. Présence d'artefacts Docker inutiles** | Image `hello-world:latest` encore présente dans `docker images`. | **Hygiène de l'environnement :** Garder un environnement propre avant les scans de vulnérabilités (Trivy Collaboration). | Nettoyer les conteneurs arrêtés et images inutilisées (`docker container prune` / `docker rmi hello-world`). |

---

## 4. Plan d'action pour clôturer l'issue `#11`

1. **Mettre à jour `docker-compose.yml` :**
   * Créer des réseaux dédiés (`networks:`) pour isoler `vampi-secure` et `vampi-vulnerable`.
   * Restreindre la publication des ports à `127.0.0.1` (`127.0.0.1:5001:5000` et `127.0.0.1:5002:5000`).
   * Unifier la référence d'image entre les deux services tout en conservant leurs variables d'environnement distinctes (`vulnerable`, `tokentimetolive`).
   * Ajouter un `healthcheck` et les options de durcissement conteneur adaptées.
2. **Valider la nouvelle configuration :**
   * Vérifier la syntaxe et le rendu avec `docker compose config`.
   * Redéployer avec `docker compose up -d --build` et contrôler `docker compose ps`, `docker compose logs` et `docker network inspect`.
   * Vérifier que l'isolation réseau empêche la communication directe entre `vampi-vulnerable` et `vampi-secure`.
3. **Finaliser le workflow Git :**
   * Exécuter les contrôles `pre-commit` sur la branche dédiée à l'issue `#11`.
   * Ouvrir la Pull Request vers `main` pour revue par l'équipe avant fusion.
