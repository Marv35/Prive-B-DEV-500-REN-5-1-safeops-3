# Documentation SafeOps

Point d'entrée de la documentation. Elle est rangée **par jalon** du projet, dans le même ordre que le sujet : Inspection, Contribution, Collaboration, Automation.

> [!NOTE]
> Trois documents vivent à la **racine** du dépôt, car ce sont des livrables du sujet : [README.md](../README.md), [CONTRIBUTING.md](../CONTRIBUTING.md) et [SECURITY.md](../SECURITY.md). Tout le reste est dans `docs/`.

## Où trouver quoi

| Je cherche... | Document |
| :--- | :--- |
| Ce qu'est VAmPI et comment l'installer | [README.md](../README.md) |
| Les règles Git (branches, PR, commits) | [CONTRIBUTING.md](../CONTRIBUTING.md) |
| Les mécanismes de sécurité, leurs limites, nos seuils, nos dettes | [SECURITY.md](../SECURITY.md) |
| Comment lire un rapport ou un workflow | La section du jalon concerné ci-dessous |

## Par jalon

### 1. Inspection (`docs/inspection/`)

| Document | Contenu |
| :--- | :--- |
| [context.md](inspection/context.md) | Ce qu'est VAmPI et pourquoi il est volontairement vulnérable |
| [technical_stack.md](inspection/technical_stack.md) | Stack technique et outils du projet |
| [data_flow.md](inspection/data_flow.md) | Flux de données et surfaces d'exposition |
| [trivy_scan_initial.md](inspection/trivy_scan_initial.md) | Installation de Trivy et premier scan (baseline) |

### 2. Contribution (`docs/contribution/`)

| Document | Contenu |
| :--- | :--- |
| [gitignore_justification.md](contribution/gitignore_justification.md) | Pourquoi chaque règle du `.gitignore` |
| [pre_commit_validation.md](contribution/pre_commit_validation.md) | Preuves que les hooks `pre-commit` fonctionnent |

### 3. Collaboration (`docs/collaboration/`)

| Document | Contenu |
| :--- | :--- |
| [docker_etat_initial.md](collaboration/docker_etat_initial.md) | État Docker avant durcissement |
| [dockerfile_securise.md](collaboration/dockerfile_securise.md) | Dockerfile et `.dockerignore` durcis : choix, vérifications, limites |
| [compose_isolation_reseau.md](collaboration/compose_isolation_reseau.md) | Isolation des services Compose, preuves par tests |

### 4. Automation (`docs/automation/`)

| Document | Contenu |
| :--- | :--- |
| [sec_ci.md](automation/sec_ci.md) | CI de sécurité : secrets, SAST, SCA, métriques |
| [sec_cd.md](automation/sec_cd.md) | CD : image sur GHCR, SBOM, scan, signature, vérification |
| [trivy_scan.md](automation/trivy_scan.md) | Workflow Trivy réutilisé par la CI |
| `dependabot.md` | Mises à jour automatiques des dépendances *(à rédiger)* |

## Rapports (`reports/`)

Les rapports de scan et de contrôle sont **archivés par outil** : `reports/trivy/`, `reports/docker/`, `reports/pre-commit/`. Les fichiers sont horodatés. Les artifacts de la CI expirent après 7 jours : les rapports importants doivent être commités ici.

## Conventions de la documentation

- **Un dossier par jalon**, un fichier par sujet.
- **Noms de fichiers** en `snake_case`, sans accents ni majuscules.
- **Liens relatifs** vers les fichiers du dépôt, jamais vers une copie.
- **Chaque doc dit ce qui est en place et ce qui reste à faire**, avec ses limites.
- **Un changement de comportement met la doc à jour dans la même pull request.**
