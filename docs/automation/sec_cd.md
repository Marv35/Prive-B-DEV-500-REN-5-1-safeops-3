# CD de sécurité : `.github/workflows/sec_cd.yml`

Ce document décrit le workflow de livraison continue sécurisée exécuté par GitHub Actions sur les runners auto-hébergés d'Epitech : ce qu'il construit et vérifie, comment il est sécurisé, comment lire et contrôler ses résultats sur GHCR et quelles sont ses limites.

---

## 1. Vue d'ensemble

| Élément | Valeur |
| :--- | :--- |
| **Fichier** | [.github/workflows/sec_cd.yml](../../.github/workflows/sec_cd.yml) |
| **Déclencheurs** | Fin réussie du workflow **`Security CI`** ([sec_ci.yml](../../.github/workflows/sec_ci.yml)) sur `main` (`workflow_run`), ou lancement manuel (`workflow_dispatch`) |
| **Runner** | `self-hosted` sur le dépôt Epitech (runners Epitech, Linux x86_64) |
| **Jobs** | 4 jobs enchaînés (`build-push` → `scan-image` → `sign-attest` → `verify`), chacun avec ses propres permissions et un `timeout-minutes` (10 à 15 minutes) |
| **Registre cible** | GitHub Container Registry (`ghcr.io`), image `ghcr.io/<owner>/<repo>` (en minuscules) |
| **Workflow amont** | [sec_ci.yml](../../.github/workflows/sec_ci.yml) (issue #13) — voir [sec_ci.md](./sec_ci.md) |

> [!IMPORTANT]
> Le nom indiqué dans `workflows: ["Security CI"]` doit être **identique** au `name:` de `sec_ci.yml`. Si les deux diffèrent, `sec_cd` ne se déclenche jamais automatiquement.

```text
 Security CI réussi sur main (workflow_run)   ou   lancement manuel (workflow_dispatch)
                                      │
                                      ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 1/4 build-push : checkout au commit validé par la CI, build, push sur GHCR  │
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 2/4 scan-image : rapport Trivy complet, SBOM, gate CRITICAL/HIGH BLOQUANT  │
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 3/4 sign-attest : signature keyless Cosign + attestations (SBOM, vuln, SLSA)│
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 4/4 verify : vérification signature + attestations (1 step/type) + résumé  │
 └─────────────────────────────────────────────────────────────────────────────┘
 