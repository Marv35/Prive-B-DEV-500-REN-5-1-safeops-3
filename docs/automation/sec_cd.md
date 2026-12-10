# CD de sécurité : `.github/workflows/sec_cd.yml`

Ce document décrit le workflow de livraison continue sécurisée exécuté par GitHub Actions sur les runners auto-hébergés d'Epitech : ce qu'il construit et vérifie, comment il est sécurisé, comment lire et contrôler ses résultats sur GHCR et quelles sont ses limites.

---

## 1. Vue d'ensemble

| Élément | Valeur |
| :--- | :--- |
| **Fichier** | [.github/workflows/sec_cd.yml](../../.github/workflows/sec_cd.yml) |
| **Déclencheurs** | Fin réussie du workflow **`Security CI`** ([sec_ci.yml](../../.github/workflows/sec_ci.yml)) sur `main` (`workflow_run`), ou lancement manuel (`workflow_dispatch`) |
| **Runner** | `self-hosted` sur le dépôt Epitech (runners Epitech, Linux x86_64) |
| **Jobs** | 6 jobs, chacun avec ses propres permissions et un `timeout-minutes` (5 à 15 minutes) |
| **Registre cible** | GitHub Container Registry (`ghcr.io`), image `ghcr.io/<owner>/<repo>` (en minuscules) |
| **Workflow amont** | [sec_ci.yml](../../.github/workflows/sec_ci.yml) (issue #13) — voir [sec_ci.md](./sec_ci.md) |

> [!IMPORTANT]
> Le nom indiqué dans `workflows: ["Security CI"]` doit être **identique** au `name:` de `sec_ci.yml`. Si les deux diffèrent, `sec_cd` ne se déclenche jamais automatiquement.

```text
 Security CI réussi sur main (workflow_run)   ou   lancement manuel (workflow_dispatch)
                                      │
                                      ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 1/6 build-push : checkout au commit validé par la CI, build, push sur GHCR  │
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 2/6 scan-and-sbom : rapport Trivy complet, SBOM, gate CRITICAL/HIGH BLOQUANT│
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 3/6 sign-image : signature keyless Cosign, puis vérification (2 steps)      │
 └───────────────┬─────────────────────────────────────────────┬───────────────┘
                 ▼                                             ▼
 ┌───────────────────────────────────────┐   ┌─────────────────────────────────┐
 │ 4/6 attest-sbom : attestation CycloneDX│   │ 5/6 verify-provenance :         │
 │ signée, puis vérification (2 steps)    │   │ provenance présente dans GHCR   │
 └───────────────────┬───────────────────┘   └────────────────┬────────────────┘
                     └─────────────────────┬──────────────────┘
                                           ▼
                      6/6 delivery-summary : résumé dans GITHUB_STEP_SUMMARY
```

Si `Security CI` échoue, le job 1 est ignoré (*skipped*) et tous les jobs suivants le sont aussi, car ils en dépendent par `needs`.

---

## 2. Les jobs et les étapes

### 2.1 Les 6 jobs

| Job | Dépend de | Permissions | Rôle |
| :--- | :--- | :--- | :--- |
| **1/6 `build-push`** | — (porte la condition de déclenchement) | `contents: read`, `packages: write` | Construit l'image au commit validé par la CI et la publie sur GHCR |
| **2/6 `scan-and-sbom`** | 1 | `contents: read`, `packages: read` | Scanne l'image publiée, enregistre le rapport, génère le SBOM, **bloque** sur CRITICAL/HIGH corrigeable |
| **3/6 `sign-image`** | 1, 2 | `packages: write`, `id-token: write` | Signe l'image (keyless), puis vérifie la signature |
| **4/6 `attest-sbom`** | 1, 2, 3 | `packages: write`, `id-token: write` | Attache le SBOM à l'image en attestation signée, puis la vérifie |
| **5/6 `verify-provenance`** | 1, 3 | `packages: read` | Contrôle que l'attestation de provenance est attachée à l'image |
| **6/6 `delivery-summary`** | 1 à 5 | aucune | Publie le résumé de livraison |

Séparer les jobs permet de donner à chacun **uniquement les droits dont il a besoin** (seuls les jobs 3 et 4 reçoivent `id-token: write`) et de voir immédiatement quelle étape a échoué.

### 2.2 Les étapes de sécurité

| Étape | Objectif | Outil et référence | Politique |
| :--- | :--- | :--- | :--- |
| **Contrôle du commit publié** (job 1) | Garantir que l'image est construite à partir du commit validé par la CI | `actions/checkout` avec `ref: head_sha`, contrôle `git rev-parse HEAD` | **Bloquant** : échoue si le commit récupéré diffère du `head_sha` de la CI |
| **Build & Push** (job 1) | Construire l'image durcie ([Dockerfile](../../Dockerfile)) et la publier avec les tags `sha-<7 caractères du commit validé>` et `latest` (sur la branche par défaut) | `docker/setup-buildx-action` `v4.4.1`, `docker/metadata-action` `v6.2.0`, `docker/build-push-action` `v7.4.0` | Bloquant en cas d'échec de build ou de publication |
| **Provenance** (job 1) | Attacher à l'image une attestation de provenance (SLSA) décrivant comment elle a été construite | Option `provenance: mode=max` de `docker/build-push-action` (BuildKit) | Contrôlée par le job 5 |
| **Rapport de scan complet** (job 2) | Conserver un rapport horodaté de **toutes** les vulnérabilités de l'image | Trivy (`aquasecurity/setup-trivy` `v0.3.1`), `trivy image --format json`, puis `trivy convert --format table` | Non bloquant (`--exit-code 0`) : le rapport existe même si le gate échoue |
| **SBOM** (job 2) | Produire la nomenclature logicielle de l'image au format CycloneDX | `trivy image --format cyclonedx` | Fichier `sbom-<TS>.cdx.json` |
| **Gate de vulnérabilités** (job 2) | Bloquer toute CVE critique ou haute **corrigeable** | `trivy image --severity CRITICAL,HIGH --ignore-unfixed --exit-code 1` | **Bloquant** : interrompt le workflow avant la signature et l'attestation |
| **Signature** (job 3) | Garantir l'authenticité et l'intégrité de l'image sans clé privée statique | Cosign (`sigstore/cosign-installer` `v4.1.4`), `cosign sign` en mode *keyless* OIDC | Step dédié |
| **Vérification de la signature** (job 3) | Contrôler le certificat, l'émetteur et l'identité du workflow signataire | `cosign verify` | **Bloquant**, step distinct de la signature |
| **Attestation du SBOM** (job 4) | Lier cryptographiquement le SBOM CycloneDX à l'image dans le registre | `cosign attest --type cyclonedx` | Step dédié |
| **Vérification de l'attestation** (job 4) | Confirmer que l'attestation est bien présente dans GHCR et signée par la bonne identité | `cosign verify-attestation` | **Bloquant**, step distinct de l'attestation |
| **Contrôle de la provenance** (job 5) | Confirmer que la provenance est attachée à l'image publiée | `docker buildx imagetools inspect --format '{{ json .Provenance }}'` | **Bloquant** : échoue si aucune provenance n'est trouvée |

### Pourquoi utiliser le digest (`@sha256:...`) plutôt que le tag

Un tag Docker (`latest` ou `sha-...`) est mutable : il peut être réassigné à une autre image. Dès le job 1, le workflow récupère le **digest immuable** de l'image et le transmet aux jobs suivants (par `outputs`). Il sert au scan Trivy, au SBOM, à la signature, à l'attestation et au contrôle de provenance : toutes les vérifications portent exactement sur l'artefact produit par ce run.

### Pourquoi le tag `sha-<commit>` vient du commit validé par la CI

Avec le déclencheur `workflow_run`, `github.sha` désigne la **tête de `main` au moment où la CD démarre**, pas le commit que la CI a testé. Si un commit arrive entre-temps, l'image publiée contiendrait du code que la CI n'a pas validé. Le workflow utilise donc `github.event.workflow_run.head_sha` pour récupérer le dépôt, vérifie que `git rev-parse HEAD` lui est égal, et construit le tag à partir de ce commit. Lors d'un lancement manuel, il retombe sur `github.sha`.

### Pourquoi `--ignore-unfixed` sur le scan image CD

`--ignore-unfixed` écarte seulement les CVE **sans** version corrigée disponible. Avec `--severity CRITICAL,HIGH`, le gate bloque toute vulnérabilité critique ou haute pour laquelle un correctif existe. Si ce correctif est inaccessible (par exemple parce qu'une dépendance impose une version maximale), la CVE doit être **justifiée** : exclusion dans [.trivyignore](../../.trivyignore) et dette inscrite dans [SECURITY.md](../../SECURITY.md). Tant que ce n'est pas fait, la CD échoue, ce qui est voulu.

### Pourquoi `cosign attest` plutôt que `cosign attach sbom`

`cosign attach sbom` est déprécié dans les versions récentes de Cosign et attache le fichier **sans signature cryptographique**. `cosign attest --type cyclonedx --predicate "$SBOM_FILE"`, suivi de `cosign verify-attestation`, garantit que le SBOM est signé par l'identité OIDC du workflow GitHub Actions et vérifiable par tout consommateur de l'image.

### Pourquoi signer, vérifier et attester dans des steps séparés

Un step par action permet de savoir **immédiatement laquelle a échoué** (signature, vérification, attestation) et de relancer ou de diagnostiquer précisément. Les vérifications sont aussi des steps à part entière, visibles dans l'interface, et non une ligne parmi d'autres d'un script.

---

## 3. Sécurité du workflow lui-même

| Mesure | Mise en œuvre | Ce que ça empêche |
| :--- | :--- | :--- |
| **Aucune permission par défaut** | `permissions: {}` au niveau du workflow, puis droits explicites **par job** (voir tableau 2.1) | Limite l'exposition du `GITHUB_TOKEN` : seuls les jobs de signature et d'attestation obtiennent le jeton OIDC |
| **Jeton Git non conservé** | `persist-credentials: false` sur chaque `actions/checkout` | Empêche la persistance du jeton d'authentification dans `.git/config` |
| **Aucun secret statique** | Authentification GHCR via `secrets.GITHUB_TOKEN` éphémère et signature Cosign *keyless* via OIDC | Évite de stocker des clés privées de signature ou des PAT longue durée dans les secrets du dépôt |
| **Actions épinglées par SHA complet** | `actions/checkout@3d3c42e5... # v7.0.1`, `docker/build-push-action@c3c9e263... # v7.4.0`, etc. | Protège contre le déplacement malveillant d'un tag Git ; le commentaire `# vX.Y.Z` permet à Dependabot de proposer les mises à jour |
| **Déclenchement conditionné à la CI** | `workflow_run` sur `Security CI` (`branches: [main]`) avec condition `conclusion == 'success'` sur le job 1 | Empêche la publication si les contrôles de la CI ont échoué ; les jobs suivants sont alors *skipped* |
| **Commit publié = commit validé** | Checkout au `head_sha` de la CI et contrôle explicite | Empêche de publier du code que la CI n'a pas testé |
| **Identité de signature stricte** | La vérification exige `.../.github/workflows/sec_cd.yml@refs/heads/...` de **ce** dépôt | Empêche d'accepter la signature d'un autre workflow ou d'un autre dépôt |
| **Concurrence maîtrisée** | `concurrency` par ref avec `cancel-in-progress: false` | Évite d'interrompre brutalement une publication ou une signature en cours |
| **Nom d'image en minuscules** | Conversion `${GITHUB_REPOSITORY,,}` dans le job 1, transmise aux autres par `outputs` | Évite le rejet par GHCR dû aux majuscules de `EpitechBachelorPromo2027` |
| **Rétention de 7 jours** | `retention-days: 7` sur l'artefact | Respecte la limite fixée par le dépôt Epitech ; une valeur plus haute pourrait faire échouer l'upload |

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
| `actions/download-artifact` | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| `sigstore/cosign-installer` | v4.1.4 | `881c63bd87e38389154debd8331404ce7ca8a3ab` |

---

## 4. Lire et vérifier les résultats

### Quand la CD s'exécute

| Action | La CD se lance ? |
| :--- | :--- |
| Ouverture ou mise à jour d'une PR vers `main` | **Non** (seule la CI `sec_ci.yml` s'exécute) |
| Push / fusion sur `main` après réussite de `Security CI` | **Oui** (déclenchement automatique via `workflow_run`) |
| Push / fusion sur `main` si `Security CI` échoue | **Non** : le workflow apparaît, mais ses jobs sont *skipped* |
| Bouton *Run workflow* dans l'onglet *Actions* | **Oui** (`workflow_dispatch`, sans condition sur la CI) |

### Résultats produits

1. **Résumé GitHub Actions (`$GITHUB_STEP_SUMMARY`) :** affiche le commit validé par la CI, l'image par digest (`ghcr.io/.../b-dev-500-ren-5-1-safeops-3@sha256:...`), les tags publiés (`sha-<commit>`, `latest`) et l'état des contrôles (scan, signature, SBOM, provenance).
2. **Artefact `cd-reports-<run_id>`** (conservé **7 jours**), qui contient trois fichiers horodatés en UTC :

   | Fichier | Contenu |
   | :--- | :--- |
   | `trivy-image-<TS>.json` | Rapport de scan complet de l'image, au format JSON |
   | `trivy-image-<TS>.txt` | Le même rapport en tableau lisible |
   | `sbom-<TS>.cdx.json` | SBOM CycloneDX de l'image |

   L'artefact est conservé même lorsque le gate bloque, pour permettre d'analyser l'échec. Les rapports à garder au-delà de 7 jours doivent être archivés dans `reports/` par une PR.
3. **Packages GHCR du dépôt :** l'image conteneur et les objets OCI associés (signature, attestation SBOM, attestation de provenance) sont visibles dans l'onglet *Packages* du dépôt.

### Vérifier localement une image signée, son SBOM et sa provenance

Tout utilisateur disposant de `cosign` et de Docker peut contrôler l'authenticité de l'image publiée sur GHCR avant de l'exécuter :

```sh
IMAGE_REF="ghcr.io/epitechbachelorpromo2027/b-dev-500-ren-5-1-safeops-3@sha256:<DIGEST>"
IDENTITY='^https://github\.com/EpitechBachelorPromo2027/B-DEV-500-REN-5-1-safeops-3/\.github/workflows/sec_cd\.yml@refs/heads/.+$'
ISSUER="https://token.actions.githubusercontent.com"

# 1. Vérifier la signature de l'image
cosign verify "$IMAGE_REF" \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"

# 2. Vérifier et extraire l'attestation SBOM CycloneDX
cosign verify-attestation "$IMAGE_REF" \
  --type cyclonedx \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"

# 3. Lire l'attestation de provenance attachée au build
docker buildx imagetools inspect "$IMAGE_REF" --format '{{ json .Provenance }}'
```

Le digest se trouve dans le résumé du run ou dans l'onglet *Packages*.

---

## 5. Historique des exécutions

> **À compléter** au fil des exécutions : une ligne par run significatif, avec un lien vers le run GitHub Actions.

| Date | Déclencheur | Résultat | Commentaire |
| :--- | :--- | :--- | :--- |
| | | | |

---

## 6. Limites

- **La CD échoue tant que les CVE HIGH corrigeables ne sont pas traitées.** C'est voulu, mais la livraison dépend de la correction des dépendances ou de la documentation des dettes dans [SECURITY.md](../../SECURITY.md).
- **Provenance non signée par Cosign.** Elle est générée et attachée par BuildKit (`provenance: mode=max`), puis seulement **vérifiée présente** par le job 5. Son authenticité n'est pas contrôlée par une signature distincte.
- **Le gate ignore les CVE sans correctif** (`--ignore-unfixed`) : un risque réel peut exister sans bloquer la livraison. Ces cas sont suivis par les scans de la CI et le registre de dettes.
- **Runners Epitech.** Leur configuration (éphémère ou non) dépend de l'école : l'équipe n'a pas la main dessus. Les jobs supposent que Docker, `buildx` et la connexion à GHCR y sont disponibles.
- **Rétention de 7 jours** des artefacts : les rapports durables doivent être archivés dans `reports/`.
- **Pas de déploiement.** Le workflow s'arrête à la publication, à la signature et à l'attestation de l'image : aucun environnement public n'est mis à jour.
- **Visibilité du paquet GHCR.** Une image privée n'est lisible que par des comptes autorisés, y compris pour la vérification locale.
