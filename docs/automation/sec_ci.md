# CI de sécurité : `.github/workflows/sec_ci.yml` (Issue #13 — Automation)

Ce document décrit le workflow de sécurité exécuté par GitHub Actions sur les runners auto-hébergés d'Epitech : ce qu'il analyse, comment il est sécurisé, comment lire ses résultats et quelles sont ses limites.

---

## 1. Vue d'ensemble

| Élément | Valeur |
| :--- | :--- |
| **Fichier** | [.github/workflows/sec_ci.yml](../../.github/workflows/sec_ci.yml) |
| **Déclencheurs** | Pull request vers `main`, push sur `main`, lancement manuel (`workflow_dispatch`) |
| **Runner** | `self-hosted` sur le dépôt Epitech (runners Epitech, Linux x86_64) ; `ubuntu-latest` sur le dépôt miroir de l'issue #30, qui n'a pas de runner auto-hébergé |
| **Durée maximale** | 10 à 15 minutes par job (`timeout-minutes`) |
| **Workflow réutilisé** | [trivy_scan.yml](../../.github/workflows/trivy_scan.yml) (issue #9), appelé par le job `sca` — voir [trivy_scan.md](trivy_scan.md) |

```text
 ┌────────────────────┐  ┌─────────────────┐  ┌─────────────────┐
 │ secret-scan        │  │ sast            │  │ sca             │   (en parallèle)
 │ Gitleaks           │  │ Semgrep         │  │ trivy_scan.yml  │
 │ BLOQUANT           │  │ BLOQUANT :      │  │ dépôt + image   │
 │                    │  │ PR : nouvelles  │  │ BLOQUANT si     │
 │                    │  │ failles ; main :│  │ CRIT/HIGH       │
 │                    │  │ sévérité ERROR  │  │ corrigeable     │
 └─────────┬──────────┘  └────────┬────────┘  └────────┬────────┘
           └──────────────────────┼────────────────────┘
                                  ▼
                       ┌────────────────────┐
                       │ metrics            │  tableau par sévérité
                       │ (toujours exécuté) │  + artifact security-metrics
                       └────────────────────┘
```

---

## 2. Les analyses

| Job | Objectif | Outil et version | Périmètre | Politique |
| :--- | :--- | :--- | :--- | :--- |
| `secret-scan` | Détecter un secret (clé, token, mot de passe) commité | Gitleaks `8.30.1` (même version que le hook pre-commit) | **Tout l'historique Git** (`fetch-depth: 0`) | **Bloquant** : un secret fait échouer la CI |
| `sast` | Détecter des failles dans le code source | Semgrep `1.188.0`, règles `p/default`, `p/python` et [.semgrep/](../../.semgrep/vampi-rules.yml) | Code Python, YAML, workflows (exclusions : [.semgrepignore](../../.semgrepignore)) | **Bloquant** (issue #58) : nouvelles failles en PR, sévérité `ERROR` sur `main` |
| `sca` | Détecter des dépendances vulnérables, des secrets dans les fichiers et des erreurs de configuration | Trivy `0.77.0` via le workflow réutilisable [trivy_scan.yml](../../.github/workflows/trivy_scan.yml) (issue #9) | **Dépôt** (`vuln`, `secret`, `misconfig`) et **image Docker** construite localement (`vuln`, `secret`) | **Bloquant** sur les vulnérabilités CRITICAL et HIGH ayant un correctif (issue #14) ; le reste est signalé |
| `metrics` | Agréger les résultats par sévérité | [security_metrics.py](../../.github/scripts/security_metrics.py) | Rapports des 3 jobs | Toujours exécuté, même si un scan échoue |

### Pourquoi réutiliser `trivy_scan.yml`

L'issue #9 avait déjà produit un workflow Trivy complet (dépôt et image Docker, tableau de sévérités, envoi SARIF vers le dépôt miroir, `.trivyignore`). Plutôt que de maintenir une seconde analyse Trivy dans `sec_ci.yml`, le job `sca` **appelle** ce workflow (*reusable workflow*, déclencheur `workflow_call`). Pour éviter que Trivy tourne deux fois par PR, `trivy_scan.yml` n'a plus ses propres déclencheurs `push` / `pull_request` ; il reste lançable seul à la main (`workflow_dispatch`).

### Politique de blocage

| Analyse | Bloque ? | Pourquoi |
| :--- | :--- | :--- |
| **Secrets** (Gitleaks) | Oui, dès le premier résultat | Un secret commité n'est pas une faille de VAmPI mais une **erreur de l'équipe**, irréversible une fois poussée |
| **Dépendances et image** (Trivy) | Oui, si une vulnérabilité **CRITICAL ou HIGH** a une **version corrigée** disponible (issue #14) | Une mise à jour suffit à la corriger : la laisser passer n'a pas de justification. Les CVE sans correctif, ou acceptées comme dette de sécurité dans `.trivyignore`, ne bloquent pas |
| **Code source** (Semgrep) | Oui (issue #58) : en PR, toute faille **introduite par la PR** ; sur `main`, tout résultat de sévérité `ERROR` | VAmPI est **volontairement vulnérable** : bloquer sur toutes ses failles rendrait la CI rouge en permanence. La gate compare donc la PR à son commit de base, et les failles volontaires conservées sont annotées `# nosemgrep` avec leur justification |

#### Fonctionnement de la gate Semgrep

Le step *« Analyser le code (rapport complet) »* produit toujours les rapports JSON, SARIF et texte, sans bloquer. Deux steps décident ensuite du résultat du job :

| Événement | Step | Règle |
| :--- | :--- | :--- |
| Pull request | *Gate - nouvelles failles introduites par la PR* | `semgrep scan --error --baseline-commit <commit de base de la PR>` : seuls les résultats absents du commit de base comptent. Le checkout récupère tout l'historique (`fetch-depth: 0`) pour disposer de ce commit |
| Push sur `main`, lancement manuel | *Gate - sévérité ERROR* | `jq` relit `semgrep.json` : au moins un résultat `ERROR` fait échouer le job, chacun est affiché en annotation |

Tests réalisés en local avant la PR (copie jetable du dépôt) :

| Cas | Résultat |
| :--- | :--- |
| PR qui ajoute `subprocess.call(x, shell=True)` dans `api_views/` | **Échec** (`subprocess-shell-true`, nouvelle faille) |
| PR qui ne modifie que la documentation | Succès |
| PR qui modifie un fichier Python existant sans nouvelle faille | Succès |
| Gate `main` sur l'état actuel du dépôt | Succès (0 résultat `ERROR`) |
| Gate `main` avec le `subprocess.call(..., shell=True)` ajouté | **Échec** (1 résultat `ERROR`) |

**Exclusions** : [.semgrepignore](../../.semgrepignore) reprend `.gitignore` et exclut `reports/` (rapports archivés) et `docs/` (extraits jamais exécutés). Dès que ce fichier existe, Semgrep n'applique plus ses exclusions par défaut : chaque ligne y est donc explicite et commentée. Les faux positifs ponctuels ne sont pas exclus par fichier, mais annotés `# nosemgrep` sur la ligne concernée.

#### Fonctionnement de la gate Trivy

Les scans de `trivy_scan.yml` gardent `--exit-code 0` : ils produisent toujours leurs rapports. Une **dernière étape** de chaque job, *« Gate - CRITICAL/HIGH corrigeables »*, relit le rapport JSON avec `jq` et fait échouer le job s'il reste au moins une vulnérabilité CRITICAL ou HIGH dont le champ `FixedVersion` est renseigné.

- Placée en dernier, elle laisse les artifacts et l'envoi SARIF se faire **avant** l'échec : le détail est toujours disponible.
- Chaque CVE en cause apparaît en **annotation rouge** dans la PR (`::error`), avec la version qui la corrige, et le résumé de l'exécution indique *OK* ou *ECHEC*.
- Les exceptions de [.trivyignore](../../.trivyignore) sont appliquées par Trivy au moment du scan : une CVE ignorée n'est plus dans le rapport et ne bloque pas.

Le choix de lire le JSON plutôt que de passer `--exit-code 1 --severity CRITICAL,HIGH --ignore-unfixed` au scan permet de garder un seul scan complet (toutes sévérités dans les rapports et les métriques) tout en bloquant uniquement sur le seuil.

### Règles Semgrep personnalisées

Les jeux de règles publics ne détectent **pas** les failles principales de VAmPI. Testés seuls, `p/python` et `p/flask` donnent 0 résultat. La cause : le code passe par Connexion (et non `flask.Flask`) et construit ses requêtes SQL dans une variable intermédiaire. Le fichier [.semgrep/vampi-rules.yml](../../.semgrep/vampi-rules.yml) ajoute 4 règles **génériques** (elles décrivent un motif, pas un fichier) :

| Règle | Sévérité | Détecte | CWE |
| :--- | :--- | :--- | :--- |
| `sqlalchemy-text-with-formatted-string` | ERROR | Requête SQL formatée passée à `text()` | CWE-89 |
| `web-app-run-debug-enabled` | ERROR | `.run(debug=True)` | CWE-489 |
| `web-app-run-all-interfaces` | WARNING | `.run(host="0.0.0.0")` | CWE-1327 |
| `plaintext-password-comparison` | WARNING | Comparaison directe avec `user.password` | CWE-256 |

#### Comment fonctionne Semgrep

Semgrep est un **moteur de recherche dans le code**. Contrairement à `grep`, qui cherche un texte exact, il comprend la **structure** du code. Chaque règle décrit une **forme de code dangereuse** (un *pattern*), et Semgrep signale tous les endroits du projet qui ont cette forme.

Il existe des bibliothèques de règles maintenues par la communauté (`p/python`, `p/flask`, `p/default`...). Sur VAmPI, elles donnent :

| Règles utilisées | Résultats sur VAmPI |
| :--- | :--- |
| `p/python` + `p/flask` | **0** |
| `p/default` | La `SECRET_KEY` codée en dur et le JWT d'exemple, mais **ni l'injection SQL, ni `debug=True`** |

#### Pourquoi les règles publiques ne suffisent pas

Ce n'est pas une panne : **le code de VAmPI n'a pas la forme exacte que ces règles attendent.** Exemple avec `debug=True` :

```python
# Forme attendue par la règle publique :      # Code réel de VAmPI (app.py) :
app = Flask(__name__)                          vuln_app = connexion.App(__name__)
app.run(debug=True)                            vuln_app.run(host='0.0.0.0', debug=True)
```

La règle publique cherche un objet **créé par `Flask(...)`**. VAmPI utilise `connexion.App(...)`, une surcouche de Flask. Le danger est identique, mais la forme diffère, donc la règle ne reconnaît rien.

#### Comment lire un motif

Les motifs utilisent trois notations :

| Notation | Signification |
| :--- | :--- |
| `$APP`, `$Q`, `$X`... | Un **joker** : n'importe quelle expression. Si le même joker apparaît deux fois dans un motif, il doit désigner **la même chose** aux deux endroits |
| `...` | N'importe quoi : des arguments, ou des lignes de code entre deux instructions |
| `f"..."` | N'importe quelle f-string (texte avec `{variables}` insérées) |

**Règle `web-app-run-debug-enabled` :**

```yaml
pattern: $APP.run(..., debug=True, ...)
```

Elle signifie : « n'importe quel objet (`$APP`) qui appelle `.run(...)` avec `debug=True` parmi ses arguments ». Elle trouve `vuln_app.run(host='0.0.0.0', debug=True)` dans [app.py](../../app.py), quelle que soit la façon dont `vuln_app` a été créé.

**Règle `sqlalchemy-text-with-formatted-string`**, l'un de ses motifs :

```yaml
pattern: |
  $Q = f"..."     # une variable reçoit une f-string
  ...             # n'importe quelles lignes entre les deux
  text($Q)        # puis CETTE MÊME variable est passée à text(), qui l'exécute en SQL
```

Correspondance avec le code de [models/user_model.py](../../models/user_model.py) (lignes 72-73) :

```text
$Q = f"..."   ↔   user_query = f"SELECT * FROM users WHERE username = '{username}'"
text($Q)      ↔   db.session.execute(text(user_query))
```

Le danger : si un utilisateur envoie `' OR '1'='1` comme nom, ce texte est collé tel quel dans la requête et devient du code SQL au lieu d'une donnée. La règle couvre aussi les autres manières de coller du texte : `+`, `%` et `.format()`.

**Règle `plaintext-password-comparison` :**

```yaml
pattern: $X == $USER.password
```

Elle trouve `request_data.get('password') == user.password` dans [api_views/users.py](../../api_views/users.py). Si l'application peut comparer directement le mot de passe tapé avec la valeur en base, c'est que la base **stocke les mots de passe en clair** : une fuite de la base livrerait tous les mots de passe.

#### Pourquoi ces règles sont légitimes

Elles ne désignent pas « la ligne 72 de `user_model.py` » : elles décrivent **un type d'erreur**. Le même défaut écrit demain dans un autre fichier serait aussi détecté. Chaque règle est rattachée à un identifiant **CWE** (le catalogue de référence des types de failles), ce qui relie chaque résultat à une catégorie reconnue.

#### Vérifier soi-même

Depuis la racine du projet :

```sh
# Règles publiques seules : presque rien
docker run --rm -v "$PWD":/src semgrep/semgrep semgrep scan --config p/python --metrics=off

# Règles VAmPI : injection SQL, debug=True, mots de passe en clair, 0.0.0.0
docker run --rm -v "$PWD":/src semgrep/semgrep semgrep scan --config .semgrep/ --metrics=off
```

Chaque résultat affiche le fichier, la ligne de code concernée et le message de la règle.

**Depuis l'issue #17**, les failles conservées volontairement pour l'instance vulnérable (`vulnerable=1`) portent un commentaire `# nosemgrep` avec leur justification : la seconde commande ne renvoie donc plus rien. Pour voir les résultats que ces commentaires masquent, ajouter `--disable-nosem` :

```sh
docker run --rm -v "$PWD":/src semgrep/semgrep semgrep scan --config .semgrep/ --metrics=off --disable-nosem
```

---

## 3. Sécurité du workflow lui-même

| Mesure | Mise en œuvre | Ce que ça empêche |
| :--- | :--- | :--- |
| **Aucune permission par défaut** | `permissions: {}` au niveau du workflow, puis `contents: read` uniquement dans chaque job | Un job compromis ne peut ni pousser du code, ni modifier des issues ou des PR, ni publier de release |
| **Exception : job `sca`** | `actions: read` et `security-events: write` en plus | Un workflow appelé ne peut pas avoir plus de droits que le job qui l'appelle ; `trivy_scan.yml` en a besoin pour envoyer les SARIF vers l'onglet *Security* du dépôt miroir. Sur le dépôt Epitech, ce step est ignoré : ces droits ne sont pas utilisés |
| **Jeton non conservé** | `persist-credentials: false` sur chaque `actions/checkout` | Le jeton GitHub n'est pas laissé dans `.git/config`, où un outil ou un script pourrait le lire |
| **Aucun secret** | Le workflow n'utilise aucun `secrets.*` | Rien à exfiltrer |
| **Actions épinglées par SHA complet** | `actions/checkout@3d3c42e5...  # v7.0.1`, etc. | Un tag (`v7`) peut être déplacé vers du code malveillant ; un SHA de commit est immuable. Le commentaire `# vX.Y.Z` permet à Dependabot de proposer les mises à jour |
| **Outils à version fixe** | Gitleaks téléchargé à une version fixe et vérifié par **SHA-256** ; Trivy installé par `aquasecurity/setup-trivy` (épinglée par SHA) avec `version: v0.77.0` | Un binaire modifié est rejeté (Gitleaks) ; aucune version de Trivy non testée n'est installée automatiquement |
| **Déclencheur sûr** | `pull_request`, jamais `pull_request_target` | Le code d'une PR ne s'exécute jamais avec des droits élevés |
| **Secrets masqués dans les rapports** | `gitleaks --redact` | Un secret détecté n'est recopié ni dans les logs ni dans les artifacts |
| **Rapports hors du code analysé** | Rapports écrits dans `$RUNNER_TEMP`, vidé par le runner à chaque job | Les outils n'analysent pas leurs propres rapports (faux positifs observés pendant les tests) |
| **Exécutions concurrentes annulées** | `concurrency` + `cancel-in-progress` | Les runners partagés ne sont pas saturés par des exécutions obsolètes |

**Versions épinglées :**

| Action / outil | Version | Référence épinglée |
| :--- | :--- | :--- |
| `actions/checkout` | v7.0.1 | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| `actions/setup-python` | v7.1.0 | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` |
| `actions/upload-artifact` | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| `actions/download-artifact` | v8.0.2 | `9000827ccba6bdab643e8b6fd33ac0654aef8333` |
| `aquasecurity/setup-trivy` (dans `trivy_scan.yml`) | v0.3.1 | `81e514348e19b6112ce2a7e3ecbafe19c1e1f567` |
| `github/codeql-action/upload-sarif` (dans `trivy_scan.yml`, dépôt miroir uniquement) | v4.39.5 | `915412ff23e8b7659517e607487dbeae018f2934` |
| Gitleaks | 8.30.1 | SHA-256 `551f6fc8…2470eb` |
| Trivy | 0.77.0 | `version: v0.77.0` de `setup-trivy` |
| Semgrep | 1.188.0 | version épinglée (`pip install semgrep==1.188.0`) |

---

## 4. Lire les résultats

### Quand et où la CI s'exécute

| Action | La CI se lance ? |
| :--- | :--- |
| `git push` d'une branche de travail | **Non** (seul le hook pre-commit tourne, en local, au commit) |
| Ouverture d'une PR vers `main`, ou nouveau push sur la branche d'une PR ouverte | **Oui** |
| Fusion de la PR dans `main` | **Oui** (push sur `main`) |
| Bouton *Run workflow* dans l'onglet *Actions* | **Oui** (disponible une fois le workflow présent sur `main`) |

Les résultats apparaissent à trois endroits sur GitHub :

1. **En bas de la page de la PR**, au-dessus du bouton *Merge*. Les 4 checks `Security CI / ...` apparaissent, d'abord en cours puis ✅ ou ❌, chacun avec un lien *Details*.
2. **L'onglet *Checks* de la PR** (ou le lien *Details*). À gauche, la liste des jobs : un clic affiche les étapes et leurs logs. La page *Summary* contient le schéma des jobs, le **tableau des métriques** et, en bas, les **artifacts**.
3. **L'onglet *Actions* du dépôt**, avec l'historique de toutes les exécutions du workflow « Security CI ».

**Problèmes possibles au lancement :**

| Symptôme | Cause probable |
| :--- | :--- |
| Job bloqué sur *« Waiting for a runner to pick up this job »* | Aucun runner Epitech disponible, ou label `self-hosted` incorrect |
| ❌ *« Runner Linux x86_64 requis »* | Architecture du runner différente |
| ❌ à l'installation de Gitleaks ou Trivy | `curl`, `tar` ou `sha256sum` absent, ou téléchargement bloqué par le réseau |
| ❌ au *« Build de l'image »* ou au tableau Trivy (`trivy_scan.yml`) | Docker ou `jq` absent du runner |
| ❌ à *« Gate - CRITICAL/HIGH corrigeables »* | **Comportement voulu** : une vulnérabilité CRITICAL ou HIGH corrigeable est présente. Les annotations indiquent la CVE et la version à installer ; mettre à jour la dépendance, ou documenter une dette de sécurité (voir section 5) |
| ❌ à *« Installer Python »* | `setup-python` non compatible avec le système du runner |
| Aucun check n'apparaît | GitHub Actions désactivé, ou en attente d'approbation (*Approve and run* dans l'onglet *Actions*) |

### Artifacts

Ils sont disponibles en bas de la page d'une exécution (onglet *Actions*, puis l'exécution, section *Artifacts*) :

| Artifact | Contenu | Conservation |
| :--- | :--- | :--- |
| `report-gitleaks` | `gitleaks.json`, `gitleaks.sarif` | 7 jours |
| `report-semgrep` | `semgrep.json`, `semgrep.sarif`, `semgrep.txt` | 7 jours |
| `trivy-repo-reports-<horodatage>` | `trivy-repo-<horodatage>.json`, `.sarif`, `.txt` (tableau) | 7 jours |
| `trivy-image-reports-<horodatage>` | `trivy-image-<horodatage>.json`, `.sarif`, `.txt` | 7 jours |
| `security-metrics` | `metrics.json`, `metrics.md` | 7 jours |

**7 jours est la durée maximale autorisée par le dépôt.** Pour garder une trace durable, télécharger les rapports et les ajouter dans `reports/` via une PR.

Les fichiers `.sarif` sont au format standard des outils d'analyse : ils peuvent être importés dans l'onglet *Security* d'un dépôt disposant de GitHub Code Scanning (voir l'issue #30, dépôt miroir).

### Métriques par sévérité

Le job `metrics` affiche un tableau dans le **résumé de l'exécution** (page principale du workflow). Les sévérités sont ramenées à une échelle commune :

- **Trivy** : CRITICAL / HIGH / MEDIUM / LOW / UNKNOWN, inchangées ;
- **Semgrep** : ERROR → HIGH, WARNING → MEDIUM, INFO → LOW (les règles récentes, déjà exprimées en CRITICAL / HIGH / MEDIUM / LOW, sont conservées) ;
- **Gitleaks** : tout secret → CRITICAL.

Résultat obtenu en simulation locale à la mise en service (issue #13), avant les corrections :

| Analyse | CRITICAL | HIGH | MEDIUM | LOW | Total |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Secrets — historique Git (Gitleaks) | 0 | 0 | 0 | 0 | 0 |
| Secrets — fichiers actuels (Trivy) | 0 | 0 | 1 | 0 | 1 |
| SAST — code source (Semgrep) | 0 | 4 | 10 | 0 | 14 |
| SCA — dépendances (Trivy) | 1 | 6 | 6 | 2 | 15 |
| Configuration — Dockerfile (Trivy) | 0 | 0 | 0 | 0 | 0 |
| Image Docker (Trivy) | 1 | 7 | 14 | 2 | 24 |

Après l'issue #14 (PyJWT `2.15.1`, Flask `2.2.5`, dette DETTE-001 acceptée dans `.trivyignore`) :

| Analyse | CRITICAL | HIGH | MEDIUM | LOW | Total |
| :--- | ---: | ---: | ---: | ---: | ---: |
| SCA — dépendances (Trivy) | 0 | 0 | 0 | 1 | 1 |
| Image Docker (Trivy) | 0 | 0 | 7 | 1 | 8 |

Les vulnérabilités restantes (Werkzeug et Flask) sont bloquées par `connexion==2.14.2` et inscrites au registre des dettes de [SECURITY.md](../../SECURITY.md) (section 2.3). Les autres lignes sont inchangées.

Le secret relevé par Trivy est le même JWT d'exemple que celui ignoré par Gitleaks (voir section 5). Trivy le classe en MEDIUM et ne bloque pas.

---

## 5. Gestion des faux positifs

| Outil | Fichier | Règle |
| :--- | :--- | :--- |
| Gitleaks | [.gitleaksignore](../../.gitleaksignore) | Une empreinte par ligne, **avec un commentaire justificatif**, validée en PR. Fichier lu aussi par le hook pre-commit |
| Semgrep | Commentaire `# nosemgrep: <règle>` sur la ligne concernée | Justification obligatoire dans la PR |
| Trivy | [.trivyignore](../../.trivyignore) (issue #9) | Un identifiant par ligne, avec justification, auteur, date, PR et date d'expiration (`exp:`) |

Le même fichier `.trivyignore` sert aussi aux **dettes de sécurité** (issue #14) : une vraie vulnérabilité, impossible à corriger sans casser l'application, acceptée temporairement. Ce n'est pas un faux positif : chaque dette a une entrée dans le registre de [SECURITY.md](../../SECURITY.md) (section 2.3) et une date d'expiration, après laquelle la gate bloque de nouveau. Dette actuelle : **CVE-2024-34069** (Werkzeug, DETTE-001), jusqu'au 2027-03-08.

### Exception actuelle : le JWT d'exemple d'`openapi3.yml`

#### Comment il a été trouvé

En lançant Gitleaks sur l'historique, **sans** le fichier `.gitleaksignore` :

```sh
gitleaks detect --source . -v
```

Sortie obtenue :

```text
Finding:     example: 'eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJleHAiOjE2...
RuleID:      jwt                           ← règle déclenchée : « ressemble à un token JWT »
File:        openapi_specs/openapi3.yml    ← fichier
Line:        193                           ← ligne
Commit:      cb3b8221663fd20f34c131d0b478e95accccd88a   ← commit où le texte est apparu
Fingerprint: cb3b8221663fd20f34c131d0b478e95accccd88a:openapi_specs/openapi3.yml:jwt:193
leaks found: 1
```

Gitleaks fonctionne par **motifs**. Un JWT a une forme très reconnaissable (il commence par `eyJ` et contient trois blocs séparés par des points), donc l'outil lève une alerte **sans savoir si le token est réel**. Semgrep le relève aussi (règle `detected-jwt-token` de `p/default`). Depuis l'issue #58, la ligne qui le **précède** porte `# nosemgrep: detected-jwt-token` : annoter la ligne du jeton elle-même créerait un nouveau commit contenant le JWT, que Gitleaks (bloquant, empreinte liée au commit d'origine) signalerait à nouveau.

#### Pourquoi c'est un faux positif

La ligne 193 d'[openapi3.yml](../../openapi_specs/openapi3.yml) est un champ `example:` : la **documentation de l'API** y montre à quoi ressemble une réponse de `/users/v1/login`. Un JWT n'est pas chiffré, seulement encodé : son contenu se lit en décodant le bloc central en base64.

```text
{"exp": 1670160617, "iat": 1670160557, "sub": "John.Doe"}
```

Le token appartient à un utilisateur fictif (`John.Doe`), avec une durée de vie de 60 secondes, et il a expiré le 2022-12-04. Il ne donne accès à rien.

#### Pourquoi ce commit précis

Gitleaks (`gitleaks git` en CI, `gitleaks detect` en local) **ne lit pas les fichiers dans leur état actuel** : il parcourt l'**historique**, commit par commit, et analyse ce que chaque commit a **ajouté**.

```text
bade66d  first commit              → openapi3.yml n'existe pas encore
cb3b822  feat: add VAmPI project   → AJOUTE openapi3.yml avec le token   ← signalé ici
(commits suivants)                 → le token est toujours présent, mais n'est jamais ajouté à nouveau
```

Le token est entré dans le dépôt **une seule fois**, au commit `cb3b822` (import de VAmPI). C'est donc là que Gitleaks le signale. Pour le vérifier :

```sh
git log -S "n17N4AxTbL4" --oneline     # quel commit a ajouté ce texte ?
# cb3b822 feat: add VAmPI project
```

#### Pourquoi l'ignorer plutôt que supprimer la ligne

- **Supprimer la ligne aujourd'hui ne changerait rien** : le token resterait dans le commit `cb3b822`, que la CI analyse puisqu'elle parcourt tout l'historique. Il faudrait réécrire l'historique Git de toute l'équipe (`git filter-repo` puis `push --force`), ce qui est lourd et risqué pour un faux positif.
- **Sans exception, la CI serait rouge en permanence.** L'équipe finirait par ignorer le signal rouge, ce qu'un contrôle bloquant doit justement éviter.
- **L'exception est précise.** L'empreinte combine commit, fichier, règle et ligne : elle ne couvre que ce résultat. Un vrai token ajouté plus tard, dans un autre commit ou un autre fichier, aura une empreinte différente et bloquera toujours la CI.

---

## 6. Vérifications effectuées avant la mise en service

| Vérification | Résultat |
| :--- | :--- |
| Somme SHA-256 de Gitleaks | Conforme au fichier `checksums.txt` publié |
| SHA des actions | Résolus avec `git ls-remote` ; tags légers, donc SHA de commit |
| Simulation locale : Gitleaks, Semgrep, et les deux scans Trivy avec les commandes exactes de `trivy_scan.yml`, puis le script de métriques | Rapports générés ; le script lit bien les rapports horodatés de `trivy_scan.yml` ; tableau de métriques correct |
| `actionlint` 1.7.12 sur `sec_ci.yml` et `trivy_scan.yml` | Aucune erreur (appel du workflow réutilisable et permissions validés) |
| `zizmor` 1.33.1 (audit de sécurité des workflows) | Version de Trivy non figée dans `trivy_scan.yml` relevée puis corrigée (`version: v0.77.0`) ; reste une suggestion de syntaxe (`$/` au lieu de `./`) non appliquée, `./` étant la syntaxe documentée |
| Semgrep `p/github-actions` sur `.github/` | Aucun résultat sur `sec_ci.yml` |

---

## 7. Limites

- **Runners auto-hébergés.** Contrairement aux runners hébergés par GitHub, ils peuvent conserver un état entre deux exécutions et sont partagés. Le workflow limite le risque (outils et rapports dans `$RUNNER_TEMP`, aucun secret, permissions minimales) mais ne contrôle ni l'image ni l'isolation de ces machines. Prérequis non vérifiés avant la première exécution : Linux x86_64, `curl`, `tar`, `sha256sum`, **Docker** et **`jq`** (utilisés par `trivy_scan.yml`), accès réseau à GitHub, PyPI, au registre Semgrep et à la base de vulnérabilités de Trivy.
- **Couverture SCA du dépôt partielle.** Sur le dépôt, Trivy lit `requirements.txt` sans environnement installé : seules les dépendances **directes** déclarées sont analysées. Les dépendances transitives (Werkzeug, par exemple) ne sont vues que par le **scan de l'image Docker**, qui contient les paquets réellement installés.
- **Trivy non vérifié par hash.** Trivy est installé par `setup-trivy` à une version fixe, mais sans vérification SHA-256 explicite dans le workflow, contrairement à Gitleaks.
- **Dépendance au réseau.** Les règles Semgrep `p/default` et `p/python` et la base de Trivy sont téléchargées à chaque exécution : leur contenu évolue, donc les résultats peuvent varier d'une exécution à l'autre sans modification du code.
- **Semgrep non vérifié par hash.** Semgrep est installé via `pip` à une version épinglée, mais sans vérification des empreintes de ses dépendances (`--require-hashes`).
- **Gate Trivy limitée aux vulnérabilités corrigeables.** Une CVE CRITICAL ou HIGH sans version corrigée publiée ne bloque pas : elle reste visible dans les rapports et doit être suivie manuellement.
- **Exceptions temporaires.** Une entrée de `.trivyignore` désactive le blocage pour cette CVE. La date `exp:` limite le risque d'oubli, mais rien ne vérifie automatiquement que chaque exception a bien son entrée dans le registre des dettes.
- **Analyse statique uniquement.** Le SAST ne détecte ni la BOLA, ni le mass assignment, ni l'absence de limitation de débit : ces failles dépendent de la logique métier et demandent des tests dynamiques (DAST).

