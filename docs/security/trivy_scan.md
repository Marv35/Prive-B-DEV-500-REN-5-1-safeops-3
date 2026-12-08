# Documentation - `trivy_scan.yml`

Workflow GitHub Actions de scan Trivy du projet SafeOps (VAmPI). Fichier : `.github/workflows/trivy_scan.yml`.

## 1. Objectif

Mesurer l'état de sécurité du dépôt et de l'image Docker avec Trivy, **sans jamais bloquer** le pipeline (mode *reporting only*). VAmPI est volontairement vulnérable : on ne cherche pas à faire échouer la CI, on cherche à **suivre l'avancement des corrections** run après run.

Le blocage (gates) est géré ailleurs, dans `sec_ci.yml` (par exemple Gitleaks, bloquant) et `sec_cd.yml`.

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
- Le job `metrics` de `sec_ci.yml` (`needs: sca`) récupère ensuite les artefacts produits ici (`trivy-repo-reports-*`, `trivy-image-reports-*`) pour calculer les métriques globales.

## 3. Vue d'ensemble

```text
sec_ci.yml (PR -> main / push main)
   |
   +-- secret-scan (Gitleaks, bloquant)
   +-- sast (Semgrep)
   +-- sca  ---> trivy_scan.yml
   |               |-- trivy-repo  : fs scan (vuln + secret + misconfig)
   |               '-- trivy-image : build + image scan (vuln + secret)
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
| 3 | Scan Trivy du dépôt (JSON) | `trivy fs --scanners vuln,secret,misconfig` avec `--exit-code 0` (ne bloque jamais). Génère un horodatage `TS` (UTC) exporté dans `GITHUB_ENV`. |
| 4 | Convertir le rapport | `trivy convert` du JSON vers un **tableau texte** (`.txt`) et un **SARIF** (`.sarif`). Un seul scan, trois formats. |
| 5 | Métriques dans le Job Summary | Tableau par sévérité (CRITICAL, HIGH, MEDIUM, LOW, UNKNOWN) avec nombre de CVE, secrets et misconfigurations, calculé avec `jq`. Visible directement dans la page du run. |
| 6 | Sauvegarder les rapports | Upload en artefact `trivy-repo-reports-<TS>` (`.json`, `.txt`, `.sarif`), rétention 7 jours. |
| 7 | Envoyer le SARIF | Upload vers l'onglet Security, **uniquement sur le dépôt perso** (section 6). |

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

## 6. Dépôt Epitech vs dépôt perso

Le workflow s'exécute **sur les deux dépôts** (scan, rapports, métriques, artefacts). La seule étape réservée au dépôt perso est l'**envoi SARIF vers l'onglet Security** :

```yaml
if: ${{ !cancelled() && github.repository == env.SARIF_UPLOAD_REPO }}
```

**Pourquoi ?** Le dépôt Epitech n'a pas GitHub Code Security (pas de droits admin) : GitHub refuse l'upload SARIF et le job échouerait. Sur Epitech, ces étapes sont donc *skipped*. Sur le dépôt perso (miroir), les résultats Trivy apparaissent dans **Security > Code scanning**, avec les catégories `trivy-repo` et `trivy-image`.

|  | Dépôt Epitech | Dépôt perso (miroir) |
| --- | --- | --- |
| Runner | `self-hosted` | `ubuntu-latest` |
| Scan, rapports, Job Summary, artefacts | Oui | Oui |
| Upload SARIF vers l'onglet Security | Non (skipped) | Oui |

## 7. Rapports produits

Tous les fichiers sont écrits dans `reports/trivy/` **sur le runner** (rien n'est commité) et publiés en artefacts :

- `trivy-repo-<TS>.json | .txt | .sarif`
- `trivy-image-<TS>.json | .txt | .sarif`

`TS` est au format `YYYYMMDDTHHMMSSZ` (UTC), ce qui satisfait l'exigence de rapports horodatés. Le **JSON** est la source de vérité (utilisé par `jq` et par le script de métriques de la CI), le **table** est lisible par un humain, le **SARIF** alimente GitHub Security.

## 8. Points d'attention

- **Jamais bloquant** : `--exit-code 0` partout. Pour bloquer sur une sévérité, il faudra un gate explicite (dans `sec_ci.yml` ou `sec_cd.yml`), pas ici.
- **Rétention 7 jours** : maximum autorisé par le dépôt, donc l'historique long terme se lit via les métriques et les runs, pas via les artefacts.
- **Misconfigurations** : uniquement dans le scan du dépôt, pas dans celui de l'image.
- **Dockerfile absent** : le scan d'image est ignoré sans erreur, pratique avant le jalon Collaboration.
- **Mise à jour de Trivy** : bumper `version: v0.77.0` dans les **deux** jobs en même temps.
- **Lancement manuel** (`workflow_dispatch`) : fonctionne, mais sans passer par `sec_ci.yml` donc sans job `metrics`.
