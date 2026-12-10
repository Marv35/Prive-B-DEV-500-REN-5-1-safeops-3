# Documentation - `trivy_scan.yml`

Workflow GitHub Actions de scan Trivy du projet SafeOps (VAmPI). Fichier : `.github/workflows/trivy_scan.yml`.

## 1. Objectif

Mesurer l'état de sécurité du dépôt et de l'image Docker avec Trivy, publier les rapports complets, puis **bloquer le pipeline via une étape dédiée (« Gate »)** s'il reste des vulnérabilités `CRITICAL` ou `HIGH` corrigeables (issue #14).

Les scans eux-mêmes utilisent `--exit-code 0` afin de ne jamais interrompre le job avant la génération, l'affichage et l'archivage des rapports. Le blocage n'intervient qu'à la toute fin du job, garantissant que l'équipe dispose toujours des livrables pour analyser les alertes.

## 2. Comment il est déclenché

| Déclencheur | Rôle |
| --- | --- |
| `workflow_call` | **Usage principal.** Le workflow est appelé par `sec_ci.yml` via le job `sca`. |
| `workflow_dispatch` | Lancement manuel : onglet Actions > Trivy scan > Run workflow. |

Il n'a **volontairement pas** de déclencheurs `push` / `pull_request` propres. Sinon Trivy tournerait deux fois : une fois lui-même, une fois via la CI.

### Lien avec `sec_ci.yml`

Dans `sec_ci.yml`, le job SCA est simplement :

```yaml
sca:
  name: SCA (Trivy)
  uses: ./.github/workflows/trivy_scan.yml
  permissions:
    contents: read
    actions: read
    security-events: write
```

Points importants :

- `sec_ci.yml` tourne sur les **PR vers `main`** et les **push sur `main`** : le scan Trivy tourne donc sur exactement ces événements.
- Un workflow appelé **ne peut pas avoir plus de permissions** que le job appelant. C'est pour ça que `sca` redéclare `actions: read` et `security-events: write` : ils servent uniquement à l'envoi SARIF.
- Le job `metrics` de `sec_ci.yml` (`needs: sca`) récupère ensuite les artefacts produits ici (`trivy-repo-reports-*`, `trivy-image-reports-*`) pour calculer les métriques globales (y compris en cas d'échec de la Gate, les artefacts ayant déjà été uploadés).

- **`Dockerfile` (issue #10)** : image Alpine épinglée par digest, multi-stage, utilisateur non-root. C'est lui que construit le job `trivy-image`. Les CVE restantes viennent des dépendances de `requirements.txt` (Flask, PyJWT, Werkzeug), pas du système.
- **`docker-compose.yaml`** : le sujet nomme le livrable `docker-compose.yml` (Compose accepte les deux, mais autant suivre le sujet). Les ports sont désormais publiés uniquement sur `127.0.0.1`, et l'image lance Gunicorn au lieu du serveur de debug Flask (voir [dockerfile_securise.md](../collaboration/dockerfile_securise.md), section 5).
## 3. Vue d'ensemble

```text
sec_ci.yml (PR -> main / push main)
   |
   +-- secret-scan (Gitleaks, bloquant)
   +-- sast (Semgrep)
   +-- sca  ---> trivy_scan.yml
   |               |-- trivy-repo  : fs scan (vuln + secret + misconfig) -> rapports -> Gate
   |               '-- trivy-image : build + image scan (vuln + secret)   -> rapports -> Gate
   '-- metrics (needs: secret-scan, sast, sca)
```

Les deux jobs `trivy-repo` et `trivy-image` sont **indépendants** et tournent **en parallèle**.

## 4. Configuration globale

- **Permissions par défaut** : `contents: read` (moindre privilège). Chaque job ajoute `actions: read` et `security-events: write` uniquement pour l'upload SARIF.
- **Concurrency** : groupe `trivy-<ref>`. Les anciens runs d'une **PR** sont annulés (`cancel-in-progress` vrai seulement si l'événement est `pull_request`) ; ceux de `main` ne sont jamais annulés, pour garder l'historique complet.
- **Variable `SARIF_UPLOAD_REPO`** : nom du dépôt perso (`Marv35/Prive-B-DEV-500-REN-5-1-safeops-3`). Elle sert de condition pour l'envoi SARIF (voir section 6).
- **Runner** : choisi dynamiquement.
  - Dépôt Epitech (`EpitechBachelorPromo2027/B-DEV-500-REN-5-1-safeops-3`) : `self-hosted` (exigence du sujet).
  - Tout autre dépôt (miroir perso) : `ubuntu-latest`, car il n'a pas de runner self-hosted.
- **Timeout** : 10 minutes par job.
- **Supply chain** : toutes les actions sont épinglées par SHA complet et Trivy est figé en `v0.77.0` (sinon la dernière version publiée serait utilisée). La base de vulnérabilités est mise en cache (`cache: true` sur `setup-trivy`). Le checkout utilise `persist-credentials: false`.

## 5. Détail des jobs

### 5.1 `trivy-repo` : scan du dépôt

| # | Étape | Ce qu'elle fait |
| --- | --- | --- |
| 1 | Checkout code | Récupère le code. |
| 2 | Install Trivy | Installe Trivy `v0.77.0` avec cache de la base. |
| 3 | Scan Trivy du dépôt (JSON) | `trivy fs --scanners vuln,secret,misconfig` avec `--exit-code 0` (ne bloque pas à cette étape). Génère un horodatage `TS` (UTC) exporté dans `GITHUB_ENV`. |
| 4 | Convertir le rapport | `trivy convert` du JSON vers un **tableau texte** (`.txt`) et un **SARIF** (`.sarif`). Un seul scan, trois formats. |
| 5 | Métriques dans le Job Summary | Tableau par sévérité (CRITICAL, HIGH, MEDIUM, LOW, UNKNOWN) avec nombre de CVE, secrets et misconfigurations, calculé avec `jq`. Visible directement dans la page du run. |
| 6 | Sauvegarder les rapports | Upload en artefact `trivy-repo-reports-<TS>` (`.json`, `.txt`, `.sarif`), rétention 7 jours. |
| 7 | Envoyer le SARIF | Upload vers l'onglet Security, **uniquement sur le dépôt perso** (section 6). |
| 8 | Gate - CRITICAL/HIGH corrigeables | Vérifie avec `jq` s'il reste des CVE `CRITICAL` ou `HIGH` ayant une `FixedVersion`. Fait échouer le job (`exit 1`) si c'est le cas (section 7). |

### 5.2 `trivy-image` : scan de l'image Docker

Même logique, avec un garde-fou en plus.

1. **Checkout code**.
2. **Vérifier la présence du Dockerfile** : si `Dockerfile` n'existe pas dans la branche, `exists=false`, un message est écrit dans le Job Summary et **toutes les étapes suivantes sont ignorées** (`if: steps.check.outputs.exists == 'true'`). Le job reste vert.
3. **Build de l'image** : `docker build --tag vampi:scan .` (local au runner, **aucune publication**).
4. **Install Trivy** (même version figée, même cache).
5. **Scan de l'image** : `trivy image --scanners vuln,secret` (pas de `misconfig` ici : c'est le rôle du scan du dépôt), `--exit-code 0`.
6. **Conversion** en table + SARIF.
7. **Job Summary** : tableau par sévérité (CVE et secrets).
8. **Artefact** `trivy-image-reports-<TS>`, rétention 7 jours.
9. **Envoi SARIF** vers l'onglet Security, uniquement sur le dépôt perso.
10. **Gate - CRITICAL/HIGH corrigeables** : même contrôle bloquant que sur le dépôt (section 7), exécuté uniquement si le `Dockerfile` existe.

## 6. Dépôt Epitech vs dépôt perso

Le workflow s'exécute **sur les deux dépôts** (scan, rapports, métriques, artefacts, gate). La seule étape réservée au dépôt perso est l'**envoi SARIF vers l'onglet Security** :

```yaml
if: ${{ !cancelled() && github.repository == env.SARIF_UPLOAD_REPO }}
```

**Pourquoi ?** Le dépôt Epitech n'a pas GitHub Code Security (pas de droits admin) : GitHub refuse l'upload SARIF et le job échouerait. Sur Epitech, ces étapes sont donc *skipped*. Sur le dépôt perso (miroir), les résultats Trivy apparaissent dans **Security > Code scanning**, avec les catégories `trivy-repo` et `trivy-image`.

|  | Dépôt Epitech | Dépôt perso (miroir) |
| --- | --- | --- |
| Runner | `self-hosted` | `ubuntu-latest` |
| Scan, rapports, Job Summary, artefacts, Gate | Oui | Oui |
| Upload SARIF vers l'onglet Security | Non (skipped) | Oui |

## 7. Fonctionnement de la Gate (issue #14)

La dernière étape de chaque job (`Gate - CRITICAL/HIGH corrigeables`) applique la politique de blocage du projet sur le rapport JSON généré précédemment :

```bash
jq '[.Results[]?.Vulnerabilities[]? | select((.Severity=="CRITICAL" or .Severity=="HIGH") and (.FixedVersion // "") != "")] | length' "$F"
```

- **Critères de blocage** : le job échoue (`exit 1`) dès qu'au moins **1 vulnérabilité** remplit ces deux conditions :
  1. Sa sévérité est **`CRITICAL`** ou **`HIGH`**.
  2. Un correctif existe (**`FixedVersion` non vide**). Les vulnérabilités sans correctif disponible ne bloquent pas le pipeline afin de ne pas paralyser les livraisons sur une dette technique externe non résoluble.
- **Positionnement en fin de job** : l'étape s'exécute avec `if: ${{ !cancelled() }}` après l'upload des artefacts et l'envoi SARIF. Ainsi, même si la Gate échoue, les rapports sont déjà sauvegardés et exploitables.
- **Diagnostic rapide** :
  - Pour chaque CVE bloquante, une annotation d'erreur GitHub Actions (`::error title=Trivy ...::`) affiche directement dans la PR la sévérité, l'identifiant CVE, le paquet concerné, la version installée et la version corrective cible (`InstalledVersion -> FixedVersion`).
  - Un verdict clair (`OK` ou `ECHEC` avec le compteur `N`) est ajouté à la fin du **Job Summary**.
- **Gestion des exceptions** : les faux positifs ou risques acceptés et justifiés passent uniquement par le fichier `.trivyignore` à la racine du dépôt (lu nativement par Trivy lors du scan).

## 8. Rapports produits

Tous les fichiers sont écrits dans `reports/trivy/` **sur le runner** (rien n'est commité) et publiés en artefacts :

- `trivy-repo-<TS>.json | .txt | .sarif`
- `trivy-image-<TS>.json | .txt | .sarif`

`TS` est au format `YYYYMMDDTHHMMSSZ` (UTC), ce qui satisfait l'exigence de rapports horodatés. Le **JSON** est la source de vérité (utilisé par `jq` pour le Job Summary et la Gate, ainsi que par le script de métriques de la CI), le **table** est lisible par un humain, le **SARIF** alimente GitHub Security.

## 9. Points d'attention

- **Bloquant sur CRITICAL/HIGH corrigeables** : les scans tournent avec `--exit-code 0` pour garantir la publication des rapports, mais l'étape finale `Gate` fait échouer le workflow s'il reste des CVE `CRITICAL` ou `HIGH` ayant une `FixedVersion`.
- **Exceptions via `.trivyignore`** : ne jamais désactiver la Gate pour faire passer une PR ; documenter toute exception légitime dans `.trivyignore`.
- **Rétention 7 jours** : maximum autorisé par le dépôt, donc l'historique long terme se lit via les métriques et les runs, pas via les artefacts.
- **Misconfigurations** : uniquement dans le scan du dépôt, pas dans celui de l'image.
- **Dockerfile absent** : le scan d'image et sa Gate sont ignorés sans erreur, pratique avant le jalon Collaboration.
- **Mise à jour de Trivy** : bumper `version: v0.77.0` dans les **deux** jobs en même temps.
- **Lancement manuel** (`workflow_dispatch`) : fonctionne, mais sans passer par `sec_ci.yml` donc sans job `metrics`.