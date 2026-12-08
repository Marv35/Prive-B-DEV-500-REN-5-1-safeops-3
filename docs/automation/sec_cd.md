# CD de sécurité : `.github/workflows/sec_cd.yml` (Issue #16 — Automation)

Ce document décrit le workflow de livraison continue sécurisée exécuté par GitHub Actions sur les runners auto-hébergés d'Epitech : ce qu'il construit et vérifie, comment il est sécurisé, comment lire et contrôler ses résultats sur GHCR et quelles sont ses limites.

---

## 1. Vue d'ensemble

| Élément | Valeur |
| :--- | :--- |
| **Fichier** | [.github/workflows/sec_cd.yml](../../.github/workflows/sec_cd.yml) |
| **Déclencheurs** | Fin réussie de `sec_ci` sur `main` (`workflow_run`), ou lancement manuel (`workflow_dispatch`) |
| **Runner** | `self-hosted` sur le dépôt Epitech (runners Epitech, Linux x86_64) |
| **Durée maximale** | 15 minutes (`timeout-minutes: 15`) |
| **Registre cible** | GitHub Container Registry (`ghcr.io`), image `ghcr.io/<owner>/<repo>` (en minuscules) |
| **Workflow amont** | [sec_ci.yml](../../.github/workflows/sec_ci.yml) (issue #13) — voir [sec_ci.md](./sec_ci.md) |

```text
 ┌───────────────────────────────────────────────────────────────────────────┐
 │ Déclenchement : sec_ci réussi sur main (workflow_run) ou workflow_dispatch│
 └─────────────────────────────────────┬─────────────────────────────────────┘
                                       ▼
 ┌───────────────────────────────────────────────────────────────────────────┐
 │ Job : build-push-and-verify (self-hosted, timeout 15 min)                 │
 │                                                                           │
 │  1. Checkout (persist-credentials: false) & normalisation minuscules GHCR │
 │  2. Buildx + login GHCR + tags (sha-<commit>, latest sur branche défaut)  │
 │  3. Build & Push image Docker sur GHCR (récupération du digest sha256)    │
 │  4. Scan Trivy image (CRITICAL, HIGH, --ignore-unfixed)       -> BLOQUANT │
 │  5. Génération SBOM CycloneDX (reports/cd/) + upload artifact (90 jours)  │
 │  6. Signature keyless Cosign (OIDC) + vérification de signature           │
 │  7. Attestation signée du SBOM CycloneDX + vérification d'attestation     │
 │  8. Publication du résumé dans GITHUB_STEP_SUMMARY                        │
 └───────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Les étapes du pipeline CD

| Étape | Objectif | Outil et référence | Périmètre | Politique |
| :--- | :--- | :--- | :--- | :--- |
| **Normalisation & Build/Push** | Construire l'image Docker durcie et la publier sur GHCR avec des tags traçables (`sha-<commit>` et `latest` sur `main`) | `docker/setup-buildx-action` `v4.4.1`, `docker/metadata-action` `v6.2.0`, `docker/build-push-action` `v7.4.0` | [Dockerfile](../../Dockerfile) et contexte du dépôt ([.dockerignore](../../.dockerignore)) | Bloquant en cas d'échec de build ou de publication |
| **Scan de vulnérabilités de l'image** | Contrôler que l'image publiée par digest (`@sha256:...`) ne contient pas de vulnérabilité critique ou haute corrigée | Trivy (`aquasecurity/setup-trivy` `v0.3.1`), `--severity CRITICAL,HIGH --ignore-unfixed` | Image conteneur complète poussée sur GHCR (OS Alpine + dépendances Python) | **Bloquant** (`--exit-code 1`) : interrompt le workflow avant la signature et l'attestation |
| **Génération & archivage du SBOM** | Produire la nomenclature logicielle complète de l'image au format standard CycloneDX | Trivy (`--format cyclonedx`), `actions/upload-artifact` `v7.0.2` | Image conteneur identifiée par son digest | Conservation en artifact (`sbom-ghcr-<run_id>`) pendant 90 jours |
| **Signature & vérification de l'image** | Garantir l'authenticité et l'intégrité de l'image sans gérer de clé privée statique | Cosign (`sigstore/cosign-installer` `v4.1.4`) en mode *keyless* OIDC | Image sur GHCR (`$IMAGE_REPO@$DIGEST`), identité OIDC du dépôt GitHub | **Bloquant** : vérifie immédiatement le certificat OIDC et l'émetteur GitHub |
| **Attestation & vérification du SBOM** | Lier cryptographiquement le SBOM CycloneDX à l'image signée dans le registre | `cosign attest --type cyclonedx` + `cosign verify-attestation` | Prédicat `reports/cd/sbom-<TS>.cdx.json` attaché au digest de l'image | **Bloquant** : remplace `cosign attach sbom` (déprécié et non signé) |

### Pourquoi utiliser le digest (`@sha256:...`) plutôt que le tag

Un tag Docker (`latest` ou `sha-...`) est mutable : il peut être réassigné à une autre image. Dès l'étape `build_push`, le workflow récupère le **digest immuable** (`steps.build_push.outputs.digest`) et l'utilise pour le scan Trivy, la génération du SBOM, la signature Cosign et l'attestation. La vérification porte ainsi exactement sur l'artefact binaire produit par ce run.

### Pourquoi `--ignore-unfixed` sur le scan image CD

L'application VAmPI embarque des paquets dont certaines CVE n'ont pas encore de correctif amont disponible (*unfixed*) ou font l'objet d'une dette documentée dans [.trivyignore](../../.trivyignore) et [SECURITY.md](../SECURITY.md). L'option `--ignore-unfixed` associée à `--severity CRITICAL,HIGH` permet de bloquer toute régression ou vulnérabilité critique/haute corrigeable sans bloquer la chaîne de livraison sur des failles sans correctif existant.

### Pourquoi `cosign attest` plutôt que `cosign attach sbom`

`cosign attach sbom` est déprécié dans les versions récentes de Cosign et attache le fichier sans signature cryptographique. L'utilisation de `cosign attest --type cyclonedx --predicate "$SBOM_FILE"` suivie de `cosign verify-attestation` garantit que le SBOM est signé par l'identité OIDC du workflow GitHub Actions et vérifiable par tout consommateur de l'image.

---

## 3. Sécurité du workflow lui-même

| Mesure | Mise en œuvre | Ce que ça empêche |
| :--- | :--- | :--- |
| **Aucune permission par défaut** | `permissions: {}` au niveau du workflow, puis droits explicites sur le job (`contents: read`, `packages: write`, `id-token: write`) | Limite l'exposition du `GITHUB_TOKEN` au strict nécessaire (lecture du code, écriture sur GHCR, émission du jeton OIDC pour Cosign) |
| **Jeton Git non conservé** | `persist-credentials: false` sur `actions/checkout` | Empêche la persistance du jeton d'authentification dans `.git/config` |
| **Aucun secret statique** | Authentification GHCR via `secrets.GITHUB_TOKEN` éphémère et signature Cosign *keyless* via OIDC | Évite de stocker et maintenir des clés privées de signature ou des PAT longue durée dans les secrets du dépôt |
| **Actions épinglées par SHA complet** | `actions/checkout@3d3c42e5... # v7.0.1`, `docker/build-push-action@c3c9e263... # v7.4.0`, etc. | Protège contre le déplacement malveillant d'un tag Git ; le commentaire `# vX.Y.Z` permet à Dependabot de proposer les mises à jour |
| **Déclenchement conditionné à la CI** | `workflow_run` sur `sec_ci` (`branches: [main]`) avec condition `conclusion == 'success'` | Empêche la publication automatique d'une image si les contrôles de sécurité de la CI (`secret-scan`, `sast`, `sca`) ont échoué |
| **Concurrence maîtrisée** | `concurrency` par ref avec `cancel-in-progress: false` | Évite d'interrompre brutalement une publication ou une signature en cours sur `main` |
| **Normalisation du nom d'image** | Conversion en minuscules `${GITHUB_REPOSITORY,,}` | Évite les erreurs de rejet GHCR liées aux majuscules du nom d'organisation (`EpitechBachelorPromo2027`) |

**Versions épinglées :**

| Action / outil | Version | Référence épinglée |
| :--- | :--- | :--- |
| `actions/checkout` | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `docker/setup-buildx-action` | v4.4.1 | `f87e5991a6d7451dcb8d9637bfbc97413f497069` |
| `docker/login-action` | v4.8.0 | `8aa5831fb8d48d8f76594c7ddde61ae58019f550` |
| `docker/metadata-action` | v6.2.0 | `dc802804100637a589fabce1cb79ff13a1411302` |
| `docker/build-push-action` | v7.4.0 | `c3c9e263c25d99ce0380d002d59b67737d91b0dc` |
| `aquasecurity/setup-trivy` | v0.3.1 | `81e514348e19b6112ce2a7e3ecbafe19c1e1f567` |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `sigstore/cosign-installer` | v4.1.4 | `881c63bd87e38389154debd8331404ce7ca8a3ab` |

---

## 4. Lire et vérifier les résultats

### Quand la CD s'exécute

| Action | La CD se lance ? |
| :--- | :--- |
| Ouverture ou mise à jour d'une PR vers `main` | **Non** (seule la CI `sec_ci.yml` s'exécute) |
| Push / fusion sur `main` après réussite de `sec_ci` | **Oui** (déclenchement automatique via `workflow_run`) |
| Push / fusion sur `main` si `sec_ci` échoue | **Non** (condition `conclusion == 'success'` non remplie) |
| Bouton *Run workflow* dans l'onglet *Actions* | **Oui** (`workflow_dispatch`) |

### Résultats produits

1. **Résumé GitHub Actions (`$GITHUB_STEP_SUMMARY`) :** affiche la référence exacte de l'image par digest (`ghcr.io/.../b-dev-500-ren-5-1-safeops-3@sha256:...`), les tags publiés (`sha-<commit>`, `latest`), le chemin du SBOM généré et le statut de vérification de la signature et de l'attestation Cosign.
2. **Packages GHCR du dépôt :** l'image conteneur ainsi que les objets OCI associés (signature `.sig` et attestation `.att` stockés dans le registre) sont visibles dans l'onglet *Packages* du dépôt.
3. **Artifact `sbom-ghcr-<run_id>` :** contient le fichier `reports/cd/sbom-<horodatage>.cdx.json` au format CycloneDX, conservé pendant **90 jours** (ou selon la politique de rétention maximale configurée sur l'organisation/dépôt).

### Vérifier localement une image signée et son SBOM

Tout utilisateur disposant de `cosign` peut contrôler l'authenticité de l'image publiée sur GHCR avant de l'exécuter :

```sh
IMAGE_REF="ghcr.io/epitechbachelorpromo2027/b-dev-500-ren-5-1-safeops-3@sha256:<DIGEST>"

# 1. Vérifier la signature de l'image
cosign verify "$IMAGE_REF" \
  --certificate-identity-regexp="^https://github.com/EpitechBachelorPromo2027/B-DEV-500-REN-5-1-safeops-3/" \
  --certificate-oidc-issuer="https://token.actions.githubusercontent.com"

# 2. Vérifier et extraire l'attestation SBOM CycloneDX
cosign verify-attestation "$IMAGE_REF" \
  --type cyclonedx \
  --certificate-identity-regexp="^https://github.com/EpitechBachelorPromo2027/B-DEV-500-REN-5-1-safeops-3/" \
  --certificate-oidc-issuer="https://token.actions.githubusercontent.com"
```

---

## 5. Limites et points d'attention

- **Image poussée avant le scan Trivy :** dans la séquence actuelle, `docker/build-push-action` pousse l'image sur GHCR (`push: true`) avant que `trivy image` ne l'analyse. Si le scan Trivy échoue, l'image n'est ni signée ni attestée (donc rejetée par toute politique exigeant une signature Cosign), mais le manifeste non signé reste présent sur GHCR tant qu'il n'est pas nettoyé.
- **Dépendance aux services externes Sigstore (Fulcio / Rekor) :** la signature *keyless* nécessite un accès réseau sortant depuis le runner `self-hosted` vers les instances publiques Sigstore et enregistre les métadonnées du certificat dans le journal de transparence public Rekor.
- **Version de Trivy non figée explicitement dans `sec_cd.yml` :** contrairement à `trivy_scan.yml` qui fixe `version: v0.77.0` dans `aquasecurity/setup-trivy`, `sec_cd.yml` utilise la version par défaut résolue par `setup-trivy`.
- **Absence de déploiement en environnement cible :** conformément au cahier des charges SafeOps, le pipeline s'arrête à la publication vérifiée, signée et attestée sur GHCR (aucun déploiement automatique sur serveur ou cluster n'est effectué).