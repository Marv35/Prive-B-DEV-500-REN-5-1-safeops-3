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
 │ 2/4 scan-image : rapports Trivy horodatés, SBOM, upload, puis gate          │
 │                  CRITICAL/HIGH corrigeables BLOQUANTE                       │
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 3/4 sign-attest : signature keyless Cosign + attestations (SBOM, vuln, SLSA)│
 └──────────────────────────────────┬──────────────────────────────────────────┘
                                    ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 4/4 verify : vérification signature + attestations (1 step/type) + résumé  │
 └─────────────────────────────────────────────────────────────────────────────┘
```

Si `Security CI` échoue, le job `build-push` est ignoré (*skipped*) et tous les jobs suivants le sont aussi, car ils en dépendent par `needs`.

---

## 2. Les jobs et les étapes

### 2.1 Les 4 jobs

| Job | Dépend de | Permissions | Rôle |
| :--- | :--- | :--- | :--- |
| **1/4 `build-push`** | — (porte la condition de déclenchement) | `contents: read`, `packages: write` | Construit l'image au commit validé par la CI et la publie sur GHCR (avec provenance BuildKit) |
| **2/4 `scan-image`** | `build-push` | `contents: read`, `packages: read` | Scanne l'image publiée, écrit les rapports horodatés, génère le SBOM, archive les artefacts, puis **bloque** sur CRITICAL/HIGH corrigeable. Expose l'horodatage `ts` en `outputs` |
| **3/4 `sign-attest`** | `build-push`, `scan-image` | `packages: write`, `id-token: write` | Signe l'image (keyless) et attache les attestations SBOM (`cyclonedx`), scan (`vuln`) et provenance (`slsaprovenance`) |
| **4/4 `verify`** | `build-push`, `scan-image`, `sign-attest` | `packages: read` | Vérifie la signature et chaque attestation dans des steps distincts, puis publie le résumé de livraison |

Séparer les jobs permet de donner à chacun **uniquement les droits dont il a besoin** (seul `sign-attest` écrit sur le registre et obtient l'identité OIDC pour signer/attester ; `verify` lit l'image en lecture seule avec `packages: read`), d'isoler la vérification de la signature et de voir immédiatement quel job a échoué.

`sign-attest` et `verify` déclarent aussi `build-push` dans leurs `needs` : GitHub n'expose que les `outputs` des jobs **directement** listés dans `needs`. Sans cela, le digest et le nom de l'image sont vides et `cosign` reçoit la référence `@` (correction de l'issue #71). Pour la même raison, `verify` déclare `scan-image` : il lit son output `ts` pour afficher le nom exact de l'artefact `trivy-image-<TS>` dans le résumé.

### 2.2 Les étapes de sécurité

| Étape | Objectif | Outil et référence | Politique |
| :--- | :--- | :--- | :--- |
| **Contrôle du commit publié** (`build-push`) | Garantir que l'image est construite à partir du commit validé par la CI | `actions/checkout` avec `ref: head_sha`, contrôle `git rev-parse HEAD` | **Bloquant** : échoue si le commit récupéré diffère du `head_sha` de la CI |
| **Build & Push** (`build-push`) | Construire l'image durcie ([Dockerfile](../../Dockerfile)) et la publier avec les tags `sha-<7 caractères du commit validé>` et `latest` (sur la branche par défaut) | `docker/setup-buildx-action` `v4.4.1`, `docker/metadata-action` `v6.2.0`, `docker/build-push-action` `v7.4.0` | Bloquant en cas d'échec de build ou de publication |
| **Provenance BuildKit** (`build-push`) | Générer les métadonnées de provenance lors du build de l'image | Option `provenance: mode=max` de `docker/build-push-action` (`sbom: false`, géré ensuite) | Extraite et attestée au job 3, vérifiée au job 4 |
| **Rapports de scan horodatés** (`scan-image`) | Conserver un rapport de **toutes** les vulnérabilités de l'image, en trois formats | Trivy (`aquasecurity/setup-trivy` `v0.3.1`, `version: v0.77.0`) : `trivy image --format json`, puis `trivy convert --format table` et `trivy convert --format cosign-vuln` | Non bloquant (`--exit-code 0`) : les fichiers existent même si la gate échoue ensuite |
| **SBOM** (`scan-image`) | Produire la nomenclature logicielle de l'image au format CycloneDX | `trivy image --format cyclonedx` | Fichier `sbom-<TS>.cdx.json` |
| **Publication des artefacts** (`scan-image`) | Conserver les rapports même si la gate échoue | `actions/upload-artifact` `v7.0.2`, `if: ${{ !cancelled() }}`, `retention-days: 7` | Placé **avant** la gate : l'artefact existe toujours, sauf annulation manuelle |
| **Gate de vulnérabilités** (`scan-image`) | Bloquer toute CVE critique ou haute **corrigeable** | Lecture du rapport JSON avec `jq` : échec si au moins une CVE `CRITICAL` ou `HIGH` a un `FixedVersion` non vide | **Bloquant**, step séparé exécuté après l'écriture et l'upload des rapports ; interrompt le workflow avant la signature et les attestations |
| **Signature** (`sign-attest`) | Garantir l'authenticité et l'intégrité de l'image sans clé privée statique | Cosign (`sigstore/cosign-installer` `v4.1.4`), `cosign sign --yes` en mode *keyless* OIDC | Step dédié, sans nouvelle tentative |
| **Attestations SBOM et scan** (`sign-attest`) | Lier cryptographiquement le SBOM (`cyclonedx`) et le rapport de scan (`vuln`) à l'image | `cosign attest --yes --type cyclonedx` et `--type vuln` | Un step dédié par type, sans nouvelle tentative |
| **Attestation de provenance** (`sign-attest`) | Lier la provenance BuildKit (`slsaprovenance`) à l'image | `docker buildx imagetools inspect ... .Provenance` puis `cosign attest --yes --type slsaprovenance` | **3 tentatives** (attente 30 s puis 60 s) pour absorber les erreurs passagères de Rekor |
| **Vérification de la signature** (`verify`) | Contrôler le certificat, l'émetteur et l'identité du workflow signataire | `cosign verify` | **Bloquant**, dans un job et un step distincts de la signature |
| **Vérification des attestations** (`verify`) | Confirmer que chaque attestation (`cyclonedx`, `vuln`, `slsaprovenance`) est présente dans GHCR et signée par l'identité attendue | `cosign verify-attestation --type <type>` | **Bloquant**, un step distinct par type d'attestation |

### Pourquoi utiliser le digest (`@sha256:...`) plutôt que le tag

Un tag Docker (`latest` ou `sha-...`) est mutable : il peut être réassigné à une autre image. Dès le job `build-push`, le workflow récupère le **digest immuable** de l'image et le transmet aux jobs suivants (par `outputs`). Il sert au scan Trivy, au SBOM, à la signature, aux attestations et à toutes les vérifications : toutes les opérations portent exactement sur l'artefact produit par ce run.

### Pourquoi le tag `sha-<commit>` vient du commit validé par la CI

Avec le déclencheur `workflow_run`, `github.sha` désigne la **tête de `main` au moment où la CD démarre**, pas le commit que la CI a testé. Si un commit arrive entre-temps, l'image publiée contiendrait du code que la CI n'a pas validé. Le workflow utilise donc `github.event.workflow_run.head_sha` pour récupérer le dépôt, vérifie que `git rev-parse HEAD` lui est égal, et construit le tag à partir de ce commit. Lors d'un lancement manuel, il retombe sur `github.sha`.

### Pourquoi un scan en deux temps (rapport, puis gate)

Un `trivy image --exit-code 1` n'écrit aucun fichier : le résultat n'existe alors que dans le log du run, et il n'y a rien à archiver ni à rattacher à l'image. Le scan est donc fait en deux temps :

1. **Écriture des rapports** avec `--exit-code 0` : le JSON complet, converti ensuite en tableau (`.txt`) et en format `cosign-vuln` (`.vuln.json`) à partir de ce même JSON, ce qui garantit que les trois fichiers décrivent exactement le même scan.
2. **Gate séparée** : un step `jq` relit le JSON et échoue s'il trouve au moins une CVE `CRITICAL` ou `HIGH` pour laquelle un correctif existe. Chaque CVE bloquante est affichée en annotation d'erreur (`::error title=Trivy CD Gate::...`) avec le paquet, la version installée et la version corrigée.

Tous les fichiers d'un run partagent le même horodatage UTC, calculé une seule fois dans le step « Horodater les rapports » (format `YYYYMMDDTHHMMSSZ`, par exemple `trivy-image-20261208T083229Z.txt`).

### Pourquoi « corrigeable = bloquant » (équivalent de `--ignore-unfixed`)

Le filtre `(.FixedVersion // "") != ""` écarte seulement les CVE **sans** version corrigée disponible. Avec la sévérité `CRITICAL`/`HIGH`, le gate bloque toute vulnérabilité pour laquelle un correctif existe. Si ce correctif est inaccessible (par exemple parce qu'une dépendance impose une version maximale), la CVE doit être **justifiée** : exclusion dans [.trivyignore](../../.trivyignore) et dette inscrite dans [SECURITY.md](../../SECURITY.md). Tant que ce n'est pas fait, la CD échoue, ce qui est voulu.

Le fichier `.trivyignore` est lu automatiquement par Trivy, car le job `scan-image` fait un checkout du dépôt. Conséquence à connaître : une CVE ignorée **disparaît aussi du rapport** (JSON, TXT, attestation `vuln`). Elle doit donc rester documentée dans `SECURITY.md`.

### Pourquoi publier les rapports même si la gate échoue

L'upload des artefacts est placé **avant** la gate et utilise `if: ${{ !cancelled() }}`. Lorsque la gate échoue, le rapport complet reste disponible pour analyser l'échec, alors qu'avec un simple `--exit-code 1` il n'existerait nulle part. Les jobs `sign-attest` et `verify` sont alors *skipped* (ils dépendent de `scan-image`) : une image qui échoue la gate n'est jamais signée ni attestée.

### Le rapport de scan rattaché à l'image

Le rapport n'est pas seulement archivé en artefact (7 jours) : il est aussi **attaché à l'image dans GHCR** sous forme d'attestation `vuln` :

- le fichier `trivy-image-<TS>.vuln.json` (format `cosign-vuln`) est le prédicat de `cosign attest --type vuln` ;
- l'attestation est signée par l'identité OIDC du workflow, et stockée comme objet OCI à côté de l'image ;
- elle reste donc consultable et vérifiable après l'expiration de l'artefact GitHub.

Elle se vérifie avec `cosign verify-attestation --type vuln` (voir section 4) et son contenu se lit avec `jq`.

### Pourquoi `cosign attest` plutôt que `cosign attach sbom`

`cosign attach sbom` est déprécié dans les versions récentes de Cosign et attache le fichier **sans signature cryptographique**. `cosign attest --type cyclonedx --predicate "$SBOM_FILE"`, suivi de `cosign verify-attestation`, garantit que le SBOM est signé par l'identité OIDC du workflow GitHub Actions et vérifiable par tout consommateur de l'image.

### Pourquoi 3 tentatives pour l'attestation de provenance

Chaque signature et attestation est inscrite dans **Rekor**, le journal de transparence public de Sigstore. Ce service renvoie parfois des erreurs `500` passagères (constaté le 2026-12-11 : `unexpected result from transparency log`), qui faisaient échouer toute la CD alors que l'image était saine. Le step de l'attestation `slsaprovenance` retente donc jusqu'à 3 fois (attente de 30 s puis 60 s), avec un avertissement visible dans le run à chaque échec. Après 3 échecs, le step échoue : la CD reste bloquante, une image n'est jamais livrée sans provenance attestée.

**Limites :**
- seule l'attestation `slsaprovenance` a ce mécanisme ; la signature, l'attestation `cyclonedx` et l'attestation `vuln` n'ont pas de nouvelle tentative et peuvent échouer sur une erreur passagère de Rekor (il suffit alors de relancer le run) ;
- la CD dépend de la disponibilité de Sigstore (Fulcio, Rekor). Une panne longue bloque la livraison.

### Pourquoi séparer `sign-attest` et `verify` (et un step par type)

Regrouper la création dans `sign-attest` puis les contrôles dans `verify` avec un step par type permet de :
- isoler la vérification dans un job distinct en lecture seule (`packages: read`) ;
- vérifier qu'un échec de vérification (par exemple une identité OIDC inattendue) fait échouer `verify` alors que `sign-attest` a réussi ;
- identifier immédiatement quel contrôle (`signature`, `cyclonedx`, `vuln` ou `slsaprovenance`) est en défaut.

---

## 3. Sécurité du workflow lui-même

| Mesure | Mise en œuvre | Ce que ça empêche |
| :--- | :--- | :--- |
| **Aucune permission par défaut** | `permissions: {}` au niveau du workflow, puis droits explicites **par job** (voir tableau 2.1) | Limite l'exposition du `GITHUB_TOKEN` : seul `sign-attest` a `packages: write` et `id-token: write` pour publier les signatures/attestations ; `verify` n'a que `packages: read` |
| **Jeton Git non conservé** | `persist-credentials: false` sur chaque `actions/checkout` | Empêche la persistance du jeton d'authentification dans `.git/config` |
| **Aucun secret statique** | Authentification GHCR via `secrets.GITHUB_TOKEN` éphémère et signature/attestations Cosign *keyless* via OIDC | Évite de stocker des clés privées de signature ou des PAT longue durée dans les secrets du dépôt |
| **Actions épinglées par SHA complet** | `actions/checkout@3d3c42e5... # v7.0.1`, `docker/build-push-action@c3c9e263... # v7.4.0`, etc. | Protège contre le déplacement malveillant d'un tag Git ; le commentaire `# vX.Y.Z` permet à Dependabot de proposer les mises à jour |
| **Outil de scan à version figée** | `aquasecurity/setup-trivy` avec `version: v0.77.0` et `cache: true` | Garantit la cohérence de version de Trivy avec la CI (`trivy_scan.yml`) |
| **Déclenchement conditionné à la CI** | `workflow_run` sur `Security CI` (`branches: [main]`) avec condition `conclusion == 'success'` sur `build-push` | Empêche la publication si les contrôles de la CI ont échoué ; les jobs suivants sont alors *skipped* |
| **Commit publié = commit validé** | Checkout au `head_sha` de la CI et contrôle explicite | Empêche de publier du code que la CI n'a pas testé |
| **Identité de signature stricte** | La vérification exige l'identité `https://github.com/<owner>/<repo>/.github/workflows/sec_cd.yml@refs/heads/<branche>` de **ce** dépôt et de **ce** workflow (regex `IDENTITY_REGEXP` ancrée avec `^` et `$`) | Empêche d'accepter la signature ou les attestations d'un autre workflow ou d'un autre dépôt |
| **Rapport toujours conservé** | Upload des artefacts en `if: ${{ !cancelled() }}`, placé avant la gate | Garantit la traçabilité : un échec de la gate laisse toujours un rapport exploitable |
| **Concurrence maîtrisée** | `concurrency` par ref avec `cancel-in-progress: false` | Évite d'interrompre brutalement une publication ou une signature/attestation en cours |
| **Nom d'image en minuscules** | Conversion `${GITHUB_REPOSITORY,,}` dans `build-push`, transmise aux autres jobs par `outputs` | Évite le rejet par GHCR dû aux majuscules de `EpitechBachelorPromo2027` |
| **Rétention de 7 jours** | `retention-days: 7` sur les artefacts `trivy-image-<TS>` et `cd-reports-<run_id>` | Respecte la limite fixée par le dépôt Epitech ; une valeur plus haute pourrait faire échouer l'upload |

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
| Trivy | v0.77.0 | `version: ${{ env.TRIVY_VERSION }}` (`v0.77.0`) |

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

1. **Résumé GitHub Actions (`$GITHUB_STEP_SUMMARY`) :** publié en fin de job `verify`, il affiche le commit validé par la CI, l'image par digest (`ghcr.io/.../b-dev-500-ren-5-1-safeops-3@sha256:...`), les tags publiés (`sha-<commit>`, `latest`), les artefacts `trivy-image-<TS>` et `cd-reports-<run_id>` (rétention 7 jours) et la confirmation des vérifications Cosign (`signature`, `cyclonedx`, `vuln`, `slsaprovenance`).
2. **Artefact `trivy-image-<TS>`** (conservé **7 jours**) : le rapport de scan de l'image, horodaté en UTC (par exemple `trivy-image-20261208T083229Z`).

   | Fichier | Contenu |
   | :--- | :--- |
   | `trivy-image-<TS>.json` | Rapport de scan complet de l'image, au format JSON |
   | `trivy-image-<TS>.txt` | Le même rapport en tableau lisible |

3. **Artefact `cd-reports-<run_id>`** (conservé **7 jours**) : tous les fichiers générés par `scan-image`, utilisés ensuite par `sign-attest`.

   | Fichier | Contenu |
   | :--- | :--- |
   | `trivy-image-<TS>.json` | Rapport de scan complet de l'image, au format JSON |
   | `trivy-image-<TS>.txt` | Le même rapport en tableau lisible |
   | `trivy-image-<TS>.vuln.json` | Rapport au format `cosign-vuln`, prédicat de l'attestation `vuln` |
   | `sbom-<TS>.cdx.json` | SBOM CycloneDX de l'image, prédicat de l'attestation `cyclonedx` |

   Les artefacts sont conservés même lorsque la gate bloque (`if: ${{ !cancelled() }}`), pour permettre d'analyser l'échec. Les rapports à garder au-delà de 7 jours doivent être archivés dans `reports/` par une PR.
4. **Packages GHCR du dépôt :** l'image conteneur et les objets OCI associés (signature, attestations `cyclonedx`, `vuln` et `slsaprovenance`) sont visibles dans l'onglet *Packages* du dépôt.

### Vérifier localement une image signée et ses attestations

Tout utilisateur disposant de `cosign` et de Docker peut contrôler l'authenticité de l'image publiée sur GHCR et de ses attestations avant de l'exécuter :

```sh
IMAGE_REF="ghcr.io/epitechbachelorpromo2027/b-dev-500-ren-5-1-safeops-3@sha256:<DIGEST>"
IDENTITY='^https://github\.com/EpitechBachelorPromo2027/B-DEV-500-REN-5-1-safeops-3/\.github/workflows/sec_cd\.yml@refs/heads/.+$'
ISSUER="https://token.actions.githubusercontent.com"

# 1. Vérifier la signature de l'image
cosign verify "$IMAGE_REF" \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"

# 2. Vérifier l'attestation SBOM CycloneDX
cosign verify-attestation "$IMAGE_REF" \
  --type cyclonedx \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"

# 3. Vérifier l'attestation du rapport de scan Trivy
cosign verify-attestation "$IMAGE_REF" \
  --type vuln \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"

# 4. Vérifier l'attestation de provenance SLSA
cosign verify-attestation "$IMAGE_REF" \
  --type slsaprovenance \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"
```

Le digest se trouve dans le résumé du run ou dans l'onglet *Packages*.

### Lire le rapport de scan attaché à l'image

Une fois l'attestation `vuln` vérifiée, son contenu (le rapport de scan Trivy au format `cosign-vuln`) s'extrait avec `jq` :

```sh
cosign verify-attestation "$IMAGE_REF" \
  --type vuln \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER" \
  | jq -r '.payload | @base64d | fromjson | .predicate'
```

> [!NOTE]
> Pour exécuter cette vérification depuis un poste extérieur, le package GHCR doit être public, ou le testeur doit d'abord faire un `docker login ghcr.io` avec un compte autorisé.

---

## 5. Historique des exécutions

> **À compléter** au fil des exécutions : une ligne par run significatif, avec un lien vers le run GitHub Actions.

| Date | Déclencheur | Résultat | Commentaire |
| :--- | :--- | :--- | :--- |
| *(à renseigner)* | `workflow_dispatch` | Gate rouge attendue | Test avec une image de base volontairement vulnérable : la gate échoue, l'artefact `trivy-image-<TS>` est publié, `sign-attest` et `verify` sont *skipped* |
| *(à renseigner)* | `workflow_run` (après `Security CI`) | Vert attendu | Run complet : artefact `trivy-image-<TS>` présent, signature et attestations `cyclonedx`, `vuln`, `slsaprovenance` vérifiées |

---

## 6. Limites

- **La CD échoue tant que les CVE CRITICAL/HIGH corrigeables ne sont pas traitées.** C'est voulu, mais la livraison dépend de la correction des dépendances ou de la documentation des dettes dans [SECURITY.md](../../SECURITY.md) et [.trivyignore](../../.trivyignore).
- **Le gate ignore les CVE sans correctif** : un risque réel peut exister sans bloquer la livraison. Ces cas sont suivis par les scans de la CI et le registre de dettes.
- **Les CVE présentes dans `.trivyignore` disparaissent du rapport**, y compris de l'attestation `vuln`. Leur justification doit rester dans `SECURITY.md`.
- **L'attestation `vuln` est un instantané.** Elle reflète le scan au moment du run : une CVE publiée après ne la modifie pas, il faut re-scanner l'image.
- **Retries limités à la provenance.** Seule l'attestation `slsaprovenance` est retentée en cas d'erreur Rekor ; les autres opérations Cosign échouent immédiatement et nécessitent de relancer le run.
- **Prédicat de provenance extrait depuis l'image inspectée.** Le job `sign-attest` extrait `.Provenance` via `docker buildx imagetools inspect` avant de l'attester via Cosign, plutôt que de générer une attestation de provenance native GitHub (`actions/attest-build-provenance`).
- **Runners Epitech.** Leur configuration (éphémère ou non) dépend de l'école : l'équipe n'a pas la main dessus. Les jobs supposent que Docker, `buildx`, `cosign`, `trivy` et la connexion à GHCR y sont disponibles.
- **Rétention de 7 jours** des artefacts : les rapports durables doivent être archivés dans `reports/`.
- **Pas de déploiement.** Le workflow s'arrête à la publication, au scan, à la signature et aux attestations de l'image : aucun environnement public n'est mis à jour.
- **Visibilité du paquet GHCR.** Une image privée n'est lisible que par des comptes autorisés, y compris pour la vérification locale.
