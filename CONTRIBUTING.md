# Guide de Contribution — Projet SafeOps

Ce document définit les règles de travail collaboratif, de gestion de version et de sécurité pour l'équipe du projet **SafeOps**.

## 1. Équipe et rôles

- **Chef de projet :** `arsicbt`
- **Collaborateurs :** `ErwannJouet`, `Marv35`

## 2. Règles Git, branches et Pull Requests

- **Interdiction des commits directs sur `main` :** la branche `main` doit rester propre, stable et protégée. Tout travail se fait dans une branche dédiée créée depuis une issue (ex. `feat/...`, `fix/...`, `docs/...`, `ci/...`, ou branche issue d'un numéro d'issue).
- **Pull Requests (PR) obligatoires :** toute intégration vers `main` passe par une *Pull Request* ouverte depuis une branche dédiée et liée à l'issue concernée (ex. `Closes #<numéro>` dans la description de la PR).
- **Revue par les pairs :** chaque *Pull Request* doit être relue et approuvée par au moins un autre membre de l'équipe (`arsicbt`, `ErwannJouet`, `Marv35`) avant d'être fusionnée.
- **Stratégie de fusion :** privilégier une fusion propre et cohérente (ex. *Squash and merge* pour regrouper les micro-ajustements ou *Merge commit* lorsque l'historique de branche doit rester distinct).

## 3. Convention de commits et qualité de l'historique

Nous suivons la convention **Conventional Commits** : [https://www.conventionalcommits.org/](https://www.conventionalcommits.org/).

- **Format :** `<type>(<périmètre optionnel>): <description courte à l'impératif>`
- **Types courants :** `feat`, `fix`, `docs`, `ci`, `chore`, `refactor`, `test`
- **Exemples :**
  - `docs(security): add threshold strategy and false positive rules in SECURITY.md`
  - `ci(cd): add GHCR publish, SBOM and signature workflow`
  - `fix(docker): bind exposed ports to localhost`
- **Qualité de l'historique :**
  - Faire des commits atomiques, ciblés et faciles à relire.
  - Éviter les commits « fourre-tout » ou l'ajout de fichiers inutiles/sensibles (caches, artefacts temporaires, secrets).

## 4. Garde-fous locaux (`pre-commit`) et sécurité

- Installer et activer `pre-commit` en local (`pre-commit install`) afin d'exécuter les contrôles configurés dans `.pre-commit-config.yaml` (blocage des commits directs sur `main`, détection de secrets, validation de fichiers).
- Ne jamais contourner un hook ou une vérification de sécurité (`--no-verify` ou désactivation de *gate*) sans justification claire et documentée.

## 5. Workflow quotidien recommandé

1. Mettre à jour la branche principale en local (`git checkout main && git pull`).
2. Créer ou rejoindre la branche dédiée à l'issue (`git checkout -b <nom-de-branche>`).
3. Effectuer les modifications et exécuter les contrôles `pre-commit` avant de valider.
4. Pousser la branche sur le dépôt distant et ouvrir une *Pull Request* vers `main` en référençant l'issue.
5. Faire relire la PR par un coéquipier, appliquer les retours éventuels, puis fusionner après validation.