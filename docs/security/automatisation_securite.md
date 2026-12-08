# Automatisation des scans Trivy

Ce document décrit le workflow Trivy en place, pourquoi il est construit ainsi, et comment l'utiliser.

---

## 1. Objectif

VAmPI est **volontairement vulnérable** : un scan trouvera toujours des findings. Les scans Trivy servent à **mesurer l'avancement des corrections** et à **bloquer les vulnérabilités graves qu'une mise à jour suffit à corriger**. Ils tournent sur GitHub, sans clone ni installation locale.

> Mode actuel (issue #14) : **bloquant sur les CRITICAL et HIGH corrigeables**. Les scans produisent toujours leurs rapports complets ; une dernière étape « Gate » fait échouer le job s'il reste une vulnérabilité CRITICAL ou HIGH ayant une version corrigée (voir 3.3). Le reste est signalé sans bloquer.
>
> **Intégration à `sec_ci.yml` (issue #13) :** ce workflow est désormais **appelé** par le job `sca` de `sec_ci.yml` (*reusable workflow*). Il fournit l'analyse Trivy de la CI de sécurité, à côté de Gitleaks et de Semgrep, et ses rapports alimentent le tableau de métriques commun. Voir [docs/automation/sec_ci.md](../automation/sec_ci.md).

## 2. Fichiers

| Fichier | Rôle |
|---|---|
| `.github/workflows/trivy_scan.yml` | Scans Trivy automatiques (dépôt + image) |
| `.trivyignore` | Gestion ciblée des faux positifs et des dettes de sécurité acceptées (voir section 4) |
| `docs/security/automatisation_securite.md` | Ce document |

La mise à jour automatique des dépendances (Dependabot) est documentée séparément dans `docs/DEPENDABOT.md`.

## 3. Le workflow `trivy_scan.yml`

### 3.1 Déclencheurs

| Événement | Pourquoi |
|---|---|
| `workflow_call` | Appel par `sec_ci.yml` (job `sca`), qui se déclenche sur les `push` sur `main` et les `pull_request` vers `main` |
| `workflow_dispatch` | Lancement manuel : onglet **Actions** → **Trivy scan** → **Run workflow** |

Les déclencheurs `push` et `pull_request` ont été retirés de ce fichier : `sec_ci.yml` les porte déjà et appelle ce workflow. Les garder aurait lancé Trivy **deux fois** par PR. Les moments d'exécution restent les mêmes : à chaque PR vers `main` et après chaque merge.

Les branches de travail n'ont pas leur propre run : leur résultat apparaît dès qu'une PR est ouverte. Cela évite les runs en double.

`concurrency` annule les anciens runs d'une PR quand on pousse à nouveau, mais **jamais** ceux de `main`, pour ne perdre aucun point de mesure.

### 3.2 Deux jobs indépendants

Ils tournent **en parallèle** (exigence « jobs séparés par responsabilité »).

| Job | Cible | Scanners | Condition |
|---|---|---|---|
| `trivy-repo` | Le dépôt (`trivy fs`) | vulnérabilités, secrets, misconfigurations | Toujours |
| `trivy-image` | L'image Docker (`trivy image`) | vulnérabilités, secrets | Si un `Dockerfile` existe (cas actuel : oui) |

Le `Dockerfile` existe (issue #10) : `trivy-image` construit l'image **localement sur le runner** (`vampi:scan`), la scanne, et ne la publie nulle part (la publication sur GHCR relève de `sec_cd.yml`). Le step « Vérifier la présence du Dockerfile » reste un garde-fou : si le `Dockerfile` est absent d'une branche, le job se termine vert avec une note, sans erreur.

### 3.3 Étapes de chaque job

1. **Checkout code** : récupère le code (`persist-credentials: false` pour ne pas laisser le token dans la config git).
2. **Install Trivy** : version figée (`v0.77.0`), avec cache de la base de vulnérabilités.
3. **Scan** : un seul scan en JSON, avec `--exit-code 0`.
4. **Conversion** : `trivy convert` produit le rapport **table** (`.txt`) et le **SARIF** à partir du JSON. Un seul scan garantit que les trois formats sont cohérents.
5. **Job Summary** : tableau du nombre de findings par sévérité, calculé avec `jq`.
6. **Artefact** : les trois fichiers horodatés, conservés **7 jours** (maximum autorisé par le dépôt).
7. **Upload SARIF** : exécuté uniquement sur le dépôt miroir personnel (voir 3.5).
8. **Gate - CRITICAL/HIGH corrigeables** (issue #14) : relit le rapport JSON avec `jq` et **fait échouer le job** s'il reste une vulnérabilité CRITICAL ou HIGH dont la version corrigée (`FixedVersion`) est connue. Chaque CVE en cause est affichée en annotation dans la PR. Placée en dernier, cette étape laisse les rapports et le SARIF se publier avant l'échec. Les CVE listées dans `.trivyignore` ne sont plus dans le rapport et ne bloquent pas.

### 3.4 Rapports produits

Nom des fichiers : `reports/trivy/trivy-repo-AAAAMMJJTHHMMSSZ.{txt,json,sarif}` et `reports/trivy/trivy-image-AAAAMMJJTHHMMSSZ.{txt,json,sarif}` (heure UTC). Le chemin `reports/trivy/` est celui du dépôt, ce qui permet de commiter un rapport en gardant le même nom.

Où les trouver : page du run → **Summary** (métriques) → **Artifacts** (fichiers).

Les rapports sont écrits sur le runner puis publiés en artefacts. Le workflow **ne les commite pas dans le dépôt** : `main` est protégée (pas de commit direct) et lui donner `contents: write` élargirait ses droits, ce qui va à l'encontre du moindre privilège.

**Les artefacts expirent après 7 jours.** Pour garder une trace durable (scan de référence, étapes marquantes de la progression, comparaison avec le scan initial du jalon 1), télécharger les rapports et les ajouter dans `reports/trivy/` via une PR.

### 3.5 Upload SARIF et onglet Security

Le dépôt Epitech n'a pas **GitHub Code Security** activé et personne dans l'équipe n'a les droits admin : GitHub y refuse l'upload (« Code Security must be enabled for this repository to use code scanning »).

Pour contourner cette limite sans provoquer d'erreur sur le dépôt d'évaluation, le workflow contrôle la variable `SARIF_UPLOAD_REPO` :
- **Sur le dépôt personnel (miroir)** : la condition `github.repository == env.SARIF_UPLOAD_REPO` est vraie ; les fichiers `.sarif` sont envoyés vers l'onglet **Security** avec une **catégorie** distincte par job (`trivy-repo` et `trivy-image`) afin d'éviter qu'un upload n'écrase l'autre.
- **Sur le dépôt Epitech** : l'étape d'upload est automatiquement ignorée (*skipped*). Le fichier `.sarif` reste malgré tout généré et téléchargeable dans les artefacts.

Cette différence d'environnement est documentée dans `SECURITY.md` : le Job Summary et les artefacts garantissent la traçabilité des résultats sur le dépôt Epitech.

### 3.6 Choix de sécurité du workflow

| Choix | Raison |
|---|---|
| `permissions: contents: read` global + droits ciblés par job | Moindre privilège : `actions: read` et `security-events: write` sont restreints aux jobs effectuant l'upload SARIF, sans aucun droit d'écriture sur le code (`contents: write` absent) |
| Actions épinglées par SHA complet | Un tag (`v4`) peut être déplacé vers du code malveillant, un hash de commit non |
| Runner `self-hosted` sur le dépôt Epitech, `ubuntu-latest` sur le dépôt miroir | Le sujet impose les runners auto-hébergés d'Epitech ; le dépôt miroir n'en a pas, il garde donc `ubuntu-latest` (machine éphémère) pour continuer à envoyer les SARIF |
| Version de Trivy figée (`version: v0.77.0`) | Sans ce paramètre, `setup-trivy` installe la dernière version publiée à chaque run |
| `timeout-minutes: 10` | Respecte la limite de durée du sujet |
| Cache de la base Trivy | Évite de retélécharger la base à chaque run |
| Aucun secret utilisé | Trivy n'en a pas besoin ; le `GITHUB_TOKEN` automatique suffit |

## 4. Faux positifs : `.trivyignore`

Le fichier contient une entrée active : **CVE-2024-34069** (Werkzeug), une **dette de sécurité** acceptée jusqu'au 2027-03-08 (issue #14, registre dans `SECURITY.md`, section 2.3). Ce n'est pas un faux positif : la vulnérabilité est réelle, mais sa correction exige la migration vers Connexion 3. Règles :

- une entrée par ligne (CVE ou identifiant de misconfiguration) ;
- toujours un commentaire au-dessus : raison, risque, auteur, date, PR de validation ;
- une date d'expiration `exp:AAAA-MM-JJ` pour forcer la réévaluation ;
- on n'ignore jamais pour « faire passer le pipeline » : on ne baisse pas les seuils globaux.

## 5. Lire les résultats

1. Page du run → **Summary** : le tableau donne le nombre de findings par sévérité. Comparer avec le run précédent montre la progression.
2. **Artifacts** → télécharger le `.txt` pour le détail (paquet, version installée, version corrigée).
3. Pour une CVE : vérifier si le composant est réellement utilisé et exposé dans VAmPI, et si une version corrigée existe. Si la mise à jour casse l'application, adapter le code ou documenter la dette de sécurité (voir `docs/DEPENDABOT.md`).
4. Rappel : avec `vulnerable=1`, certaines vulnérabilités applicatives sont **intentionnelles** et ne sont pas des erreurs de dépendance.

## 6. Remarques sur les fichiers d'origine

- **`docker-image.yml` (VAmPI d'origine) : ne doit pas être dans `.github/workflows/`.** Il se déclenche sur `master`, publie sur Docker Hub avec des secrets `DOCKERHUB_*` et n'épingle aucune action. Le sujet précise que tout ce qui est dans `.github/workflows/` est évalué comme production de l'équipe.
- **`Dockerfile` (issue #10)** : image Alpine épinglée par digest, multi-stage, utilisateur non-root. C'est lui que construit le job `trivy-image`. Les CVE restantes viennent des dépendances de `requirements.txt` (Flask, PyJWT, Werkzeug), pas du système.
- **`docker-compose.yaml`** : le sujet nomme le livrable `docker-compose.yml` (Compose accepte les deux, mais autant suivre le sujet). Les ports sont désormais publiés uniquement sur `127.0.0.1`, et l'image lance Gunicorn au lieu du serveur de debug Flask (voir [dockerfile_securise.md](../collaboration/dockerfile_securise.md), section 5).

## 7. Glossaire

**Trivy** : scanner open source qui détecte vulnérabilités connues, secrets exposés et mauvaises configurations.

**CVE** : identifiant public d'une vulnérabilité connue. **CVSS** : score de gravité de 0 à 10 dont découlent LOW, MEDIUM, HIGH, CRITICAL.

**SCA** : analyse des dépendances. **SAST** : analyse du code source sans l'exécuter.

**SARIF** : format JSON standard des résultats d'outils de sécurité, lisible par GitHub.

**Code scanning** : fonctionnalité GitHub qui affiche ces résultats dans l'onglet Security.

**Runner éphémère** : machine créée pour un job puis détruite.

**`GITHUB_TOKEN`** : jeton temporaire du workflow, dont `permissions` règle les droits.

**Artefact** : fichier produit par un run et conservé pour téléchargement.

**Job Summary** : page Markdown affichée sur la page du run.

**Reporting only / bloquant** : un contrôle reporting only produit un rapport sans faire échouer le pipeline ; un contrôle bloquant le fait échouer au-delà d'un seuil.

**Faux positif** : alerte qui n'est pas une vraie vulnérabilité dans notre contexte.

**Épinglage par SHA** : référencer une action par le hash de son commit plutôt que par un tag modifiable.

**Moindre privilège** : ne donner que les droits strictement nécessaires.

## 8. Limites et suite

- Ce workflow **ne corrige rien** : il mesure et bloque la fusion d'une vulnérabilité CRITICAL ou HIGH corrigeable. Les CVE sans correctif et les dettes inscrites dans `.trivyignore` passent.
- **Artefacts éphémères** : 7 jours seulement ; les rapports importants doivent être archivés dans `reports/trivy/`.
- **Onglet Security conditionnel** : actif uniquement sur le dépôt miroir personnel (ignoré sur le dépôt Epitech faute de Code Security, voir 3.5).
- Trivy ne remplace ni un SAST (Semgrep) ni un scan de secrets dédié (Gitleaks).
- **Runners Epitech** : `trivy-image` a besoin de Docker et le Job Summary de `jq` sur le runner auto-hébergé.
- Suite : `sec_ci.yml` est en place (secrets bloquants, SCA bloquante sur les CRITICAL/HIGH corrigeables, SAST en reporting) ; prochaines étapes : seuil bloquant pour le SAST, puis `sec_cd.yml`.
