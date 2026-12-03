# Guide de Contribution - Projet SafeOps

Ce document définit les règles de travail collaboratif et de gestion de version pour l'équipe du projet.

## 1. Équipe et Rôles

* **Chef de projet :** `arsicbt`
* **Collaborateurs :** `ErwannJouet`, `Marv35`

## 2. Règles Git et Branches

* **Interdiction des commits directs sur `main` :** La branche `main` doit rester propre, stable et protégée. Tout travail doit s'effectuer dans une branche dédiée via les issues (par exemple `feat/...`, `fix/...`, `docs/...`, `ci/...`).
* **Pull Requests (PR) obligatoires :** Toute fusion vers `main` passe par une *Pull Request* ouverte depuis une branche dédiée.
* **Revue par les pairs :** Chaque *Pull Request* doit être relue et validée par au moins un autre membre de l'équipe (`arsicbt`, `ErwannJouet`, `Marv35`) avant d'être fusionnée.

## 3. Qualité de l'Historique Git

* L'historique Git fait l'objet d'une attention particulière lors de l'évaluation du projet :
  * Privilégiez des commits atomiques, cohérents et faciles à relire.
  * Rédigez des messages de commit clairs et descriptifs (indiquant l'intention et le périmètre).
  * Évitez les commits « fourre-tout » ou les fichiers inutiles/sensibles dans l'historique.

## 4. Garde-fous Locaux (`pre-commit`) et Sécurité

* Installez et activez `pre-commit` dans votre environnement local afin d'exécuter les contrôles configurés dans `.pre-commit-config.yaml` (blocage des commits directs sur `main`, validation YAML/JSON, détection de secrets).
* Ne contournez jamais les contrôles de sécurité ou de qualité sans justification explicite et documentée.

## 5. Workflow Quotidien Recommandé

1. Récupérer les dernières modifications sur `main` (`git checkout main && git pull`).
2. Positionner vous sur votre branch de trvail créer à partir des issues (`git checkout <branche-de-trvail>`).
3. Réaliser les changements et vérifier les contrôles `pre-commit` avant de commit.
4. Pousser la branche sur GitHub et ouvrir une *Pull Request* vers `main`.
5. Demander une relecture à un collaborateur, corriger les retours si nécessaire, puis fusionner une fois approuvé.
