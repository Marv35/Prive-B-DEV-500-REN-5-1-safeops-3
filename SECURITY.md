# Sécurité du projet

Ce document recense les **mécanismes de sécurité réellement en place** dans ce dépôt : outils, contrôles automatiques, configurations et corrections du code.

Il ne liste pas les vulnérabilités de VAmPI. Leur inventaire se trouve dans le [README](README.md) et dans le dossier [docs/](docs).

---

## Comment contribuer à ce fichier

### Quand le mettre à jour

Mettez ce fichier à jour **dans la même pull request** que le changement dès que vous :

- ajoutez un outil ou un contrôle de sécurité (hook pre-commit, étape de CI, scanner, etc.) ;
- corrigez une vulnérabilité dans le code de VAmPI ;
- modifiez ou retirez un mécanisme déjà décrit ici.

### Ce qu'il faut documenter

Chaque mécanisme a sa propre section, avec **trois rubriques obligatoires** :

| Rubrique | Question à laquelle répondre |
| --- | --- |
| **Objectif** | Quelle vulnérabilité ou quel risque ce mécanisme traite-t-il ? |
| **Méthode et outil** | Quel outil, quelle version, où est-il configuré, quand s'exécute-t-il, comment l'installer ou le lancer ? |
| **Limites** | Qu'est-ce qu'il ne détecte pas ? Comment peut-on le contourner ? Qu'est-ce qui reste non vérifié ou hors de notre contrôle ? |

### Règles

- **Ne documentez que ce qui existe** dans le dépôt, pas ce qui est prévu.
- **Indiquez le fichier de configuration** concerné, avec un lien (par exemple [.pre-commit-config.yaml](.pre-commit-config.yaml)).
- **Soyez précis et honnêtes sur les limites.** Un mécanisme sans limite identifiée est un mécanisme mal compris.
- **Si un mécanisme est retiré**, supprimez sa section.

### Modèle à copier

```markdown
## <Numéro>. <Nom du mécanisme> (<outil>)

### Objectif
<Le risque ou la vulnérabilité traitée, et pourquoi c'est important.>

### Méthode et outil
- **Outil** : <nom et version>
- **Configuration** : <lien vers le fichier>
- **Déclenchement** : <à quel moment il s'exécute : commit, push, PR, manuel...>
- **Utilisation** : <commandes pour l'installer ou le lancer>

### Limites
- <Ce qui n'est pas détecté.>
- <Comment il peut être contourné.>
- <Ce qui reste non vérifié ou hors de notre contrôle.>
```

## 1. Contrôles locaux avant commit (pre-commit)

Des hooks [pre-commit](https://pre-commit.com) s'exécutent automatiquement à chaque `git commit`. Si l'un d'eux échoue, le commit est refusé.

- **Configuration** : [.pre-commit-config.yaml](.pre-commit-config.yaml)
- **Installation** (une fois par clone) :

  **Linux / macOS**

  ```sh
  python3 -m venv .venv               # crée un environnement virtuel
  source .venv/bin/activate           # l'active
  pip install -r requirements.txt     # installe pre-commit
  pre-commit install                  # active les hooks dans .git/hooks
  ```

  **Windows (PowerShell)**

  ```powershell
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  pre-commit install
  ```

- **Lancement manuel sur tout le dépôt** : `pre-commit run --all-files`

Les limites communes à tous les hooks sont regroupées en [1.4](#14-limites-communes-à-tous-les-hooks).

### 1.1 Détection de secrets (gitleaks)

#### Objectif

Empêcher qu'un secret (mot de passe, token, clé d'API, clé privée) soit commité. Une fois poussé sur GitHub, un secret doit être considéré comme compromis : il reste lisible dans l'historique, même après la suppression du fichier.

#### Méthode et outil

- **Outil** : [gitleaks](https://github.com/gitleaks/gitleaks) `v8.30.1`, hook `gitleaks`
- **Déclenchement** : à chaque commit
- **Fonctionnement** : gitleaks analyse uniquement les changements préparés (`git add`). Il les compare à un ensemble de règles : formats de clés connus (AWS, GitHub, JWT, clés privées...) et chaînes longues et aléatoires placées près d'un mot-clé comme `secret`, `password` ou `token`.

#### Limites

- **L'historique n'est pas analysé.** Seuls les nouveaux changements sont contrôlés. Un scan complet (`gitleaks detect --source .`) relève déjà un token JWT d'exemple dans [openapi3.yml](openapi_specs/openapi3.yml). Il est antérieur au hook et reste à qualifier : vrai secret ou faux positif.
- **Les secrets faibles ne sont pas détectés.** La clé de signature des JWT de l'instance vulnérable, `SECRET_KEY = 'random'` dans [config.py](config.py), passe sans alerte : elle est trop courte et pas assez aléatoire pour les règles de gitleaks. C'est pourtant une vulnérabilité réelle, car elle permet de forger des tokens. Elle est conservée volontairement pour l'instance de démonstration (`vulnerable=1`) ; l'instance sécurisée utilise une clé externe (voir [4.1](#41-clé-de-signature-des-jwt)).
- **Faux positifs possibles** : une valeur d'exemple ou de test peut bloquer un commit. Toute exception (fichier `.gitleaksignore` ou commentaire `gitleaks:allow`) doit être justifiée dans la pull request.

### 1.2 Interdiction des commits directs sur `main` (no-commit-to-branch)

#### Objectif

Obliger chaque modification à passer par une branche dédiée puis par une pull request relue, comme l'exige le [CONTRIBUTING.md](CONTRIBUTING.md). Aucun changement, y compris un changement qui affaiblirait la sécurité, ne doit arriver sur `main` sans relecture.

#### Méthode et outil

- **Outil** : hook `no-commit-to-branch` de [pre-commit-hooks](https://github.com/pre-commit/pre-commit-hooks) `v6.0.0`, avec l'argument `--branch main`
- **Fonctionnement** : le commit est refusé si la branche courante est `main`.

#### Limites

- **Il ne bloque que le commit local.** Un `git push` direct vers `main` reste possible, par exemple depuis un clone sans hooks. Seule une règle de protection de branche côté GitHub peut l'empêcher.
- **Il ne garantit pas qu'une relecture a eu lieu.** Exiger une approbation avant fusion se configure aussi côté GitHub.

### 1.3 Contrôles d'intégrité des fichiers

#### Objectif

Éviter de commiter des fichiers de configuration cassés ou des marqueurs de conflit oubliés. Une configuration invalide peut désactiver un contrôle sans que personne le remarque (par exemple un `.pre-commit-config.yaml` mal formé).

#### Méthode et outil

Hooks de [pre-commit-hooks](https://github.com/pre-commit/pre-commit-hooks) `v6.0.0` :

| Hook | Rôle |
| --- | --- |
| `check-yaml` | Refuse un fichier YAML invalide (spécification OpenAPI, configuration, workflows) |
| `check-json` | Refuse un fichier JSON invalide (collection Postman) |
| `check-merge-conflict` | Refuse un fichier contenant des marqueurs de conflit (`<<<<<<<`, `>>>>>>>`) |
| `end-of-file-fixer`, `trailing-whitespace` | Normalisent la fin de ligne et la fin de fichier (hygiène, pas sécurité) |

#### Limites

- **Seule la syntaxe est vérifiée.** Un YAML valide peut contenir une configuration dangereuse : ces hooks ne valident pas le contenu de la spécification OpenAPI.

### 1.4 Limites communes à tous les hooks

- **L'activation n'est pas automatique.** Les hooks ne s'exécutent que si chaque collaborateur a lancé `pre-commit install` dans son clone. Rien ne le vérifie.
- **Ils sont contournables.** `git commit --no-verify` ignore tous les hooks. Le [CONTRIBUTING.md](CONTRIBUTING.md) l'interdit sans justification, mais rien ne l'empêche techniquement.
- **Le contrôle côté serveur est partiel.** La CI de sécurité (section 3) relance la détection de secrets (Gitleaks) sur tout l'historique à chaque pull request. Les autres hooks (YAML/JSON, conflits de fusion, `no-commit-to-branch`) ne sont pas rejoués côté serveur.
- **Les dépendances externes ne sont pas contrôlées.** Les hooks sont téléchargés depuis GitHub à la version épinglée par un tag (`rev`). Un tag peut être déplacé par le mainteneur du dépôt distant ; seul un épinglage par hash de commit l'empêcherait.

---

## 2. Mises à jour automatiques des dépendances (Dependabot)

[Dependabot](https://docs.github.com/en/code-security/dependabot/dependabot-version-updates) ouvre automatiquement une pull request quand une version plus récente d'une dépendance existe. Chaque PR suit les règles du [CONTRIBUTING.md](CONTRIBUTING.md) : relue par un autre membre de l'équipe avant fusion, aucune fusion automatique.

- **Configuration** : [.github/dependabot.yml](.github/dependabot.yml)

Les limites sont décrites dans chaque sous-section ([2.1](#21-mises-à-jour-de-versions-pip-github-actions-docker), [2.2](#22-mises-à-jour-bloquantes-et-dettes-de-sécurité)).

### 2.1 Mises à jour de versions (pip, GitHub Actions, Docker)

#### Objectif

Réduire le temps pendant lequel le projet utilise une dépendance vulnérable ou obsolète. VAmPI repose sur des versions anciennes (`flask==2.2.2`, `PyJWT==2.6.0`, `sqlalchemy==2.0.2`...) : sans suivi, les correctifs publiés ensuite ne sont jamais intégrés. Pour les actions et l'image Docker, l'enjeu est de garder des références épinglées par hash sans les laisser vieillir.

#### Méthode et outil

- **Outil** : Dependabot *version updates*, service intégré à GitHub
- **Déclenchement** : chaque lundi à 06:00 (Europe/Paris)
- **Écosystèmes surveillés** :

| Écosystème | Fichier surveillé | Préfixe de commit |
| --- | --- | --- |
| `pip` | [requirements.txt](requirements.txt) | `chore(deps)` |
| `github-actions` | [.github/workflows/](.github/workflows/) | `ci(deps)` |
| `docker` | [Dockerfile](Dockerfile) | `build(deps)` |

- **Délai de carence** : pour `pip`, une version publiée depuis moins de 7 jours n'est pas proposée (`cooldown`), afin de laisser le temps de repérer une version défectueuse ou malveillante.
- **Image Docker** : le tag et le digest sont écrits directement dans chaque `FROM` du Dockerfile, car Dependabot ne résout pas les variables `ARG`.
- **Utilisation** : rien à lancer. Pour forcer une vérification : *Insights > Dependency graph > Dependabot > Check for updates*.

#### Limites

- **Seules les versions sont proposées.** Dependabot ne dit pas si la nouvelle version est exempte de vulnérabilités : c'est le rôle du scan Trivy.
- **Les dépendances non épinglées sont ignorées.** Une ligne de `requirements.txt` sans version exacte (`swagger-ui-bundle`, `pre-commit`) ne reçoit aucune PR.
- **Les dépendances indirectes ne sont pas suivies.** Un paquet installé par un autre (par exemple `Werkzeug`, tiré par Flask) n'a pas de PR dédiée.
- **Les hooks pre-commit ne sont pas couverts.** Les versions (`rev`) de [.pre-commit-config.yaml](.pre-commit-config.yaml) se mettent à jour à la main.
- **L'image Docker est écrite deux fois** (étape `builder` et étape finale) : une PR qui ne modifie qu'une des deux lignes doit être refusée.

### 2.2 Mises à jour bloquantes et dettes de sécurité

#### Objectif

Une mise à jour peut casser VAmPI, dont le code n'est pas réécrit. Le blocage ne doit ni passer inaperçu, ni être résolu en abaissant un seuil ou en désactivant un contrôle : il doit être expliqué et suivi.

#### Méthode et outil

- **Règle de décision** :
  1. la mise à jour passe les contrôles : fusion après relecture ;
  2. elle casse VAmPI et le code peut être adapté : adaptation dans la même PR ;
  3. l'adaptation sort du périmètre : la PR n'est pas fusionnée, une dette est inscrite dans le registre ci-dessous, puis la PR est fermée avec un lien vers cette entrée.
- **Informations obligatoires** : dépendance, versions actuelle et visée, CVE, risque, motif du blocage, statut.

Les dépendances à surveiller en priorité, relevées dans le [rapport Trivy](reports/trivy/trivy-2026-12-03_0028.txt), sont `PyJWT` (`2.6.0`), `Flask` (`2.2.2`) et `Werkzeug` (`2.2.3`). Elles ne sont ajoutées au registre qu'une fois la mise à jour testée et refusée avec un motif factuel.

#### Limites

- **Le registre est tenu à la main.** Rien ne vérifie qu'une PR refusée y a été inscrite.
- **Une dette documentée reste une vulnérabilité.** L'inscription justifie le blocage mais ne corrige rien.

### 2.3 Registre des dettes de sécurité

Mises à jour effectuées dans le cadre de l'issue #14 (testées : `/createdb`, connexion, jeton valide et invalide) :

| Dépendance | Avant | Après | CVE corrigées |
| :--- | :--- | :--- | :--- |
| `PyJWT` | `2.6.0` | `2.15.1` | 13 (1 CRITICAL, 5 HIGH, 6 MEDIUM, 1 LOW) |
| `Flask` | `2.2.2` | `2.2.5` | 1 HIGH (CVE-2023-30861) |

Dettes restantes :

| ID | Dépendance | Version actuelle → visée | CVE | Risque | Motif du blocage | Statut |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| DETTE-001 | `Werkzeug` (via Flask) | `2.2.3` → `3.0.3` | **CVE-2024-34069** (HIGH) | Exécution de code via le débogueur Werkzeug | `connexion==2.14.2` impose `werkzeug<2.3` et `flask<2.3` ; la correction exige la migration vers Connexion 3 (refonte de `config.py`, `app.py` et du `CMD` Docker) | Accepté, exception dans [.trivyignore](.trivyignore) jusqu'au **2027-03-08** |
| DETTE-002 | `Werkzeug` (via Flask) | `2.2.3` → `3.1.9` | CVE-2023-46136, CVE-2024-49766, CVE-2024-49767, CVE-2025-66221, CVE-2026-21860, CVE-2026-27199, CVE-2026-102598 (MEDIUM) | Déni de service ; `safe_join` contournable sous Windows | Même motif que DETTE-001 | Accepté, non bloquant (MEDIUM), reste visible dans les rapports |
| DETTE-003 | `Flask` | `2.2.5` → `3.1.3` | CVE-2026-27205 (LOW) | Fuite d'information via un cache de session | Même motif que DETTE-001 | Accepté, non bloquant (LOW) |

**Atténuation de DETTE-001** : l'image Docker lance Gunicorn, qui n'exécute jamais `app.run(debug=True)`. Le débogueur Werkzeug n'est donc jamais actif dans le conteneur. Le risque subsiste uniquement si l'application est lancée hors Docker avec `python app.py`.

**Sortie de la dette** : migrer vers Connexion 3 (PR Dependabot `connexion-3.3.0`), ce qui débloque Flask 3 et Werkzeug 3 et solde les trois entrées. À réévaluer au plus tard à l'expiration de l'exception : passé cette date, Trivy bloque à nouveau la CI.

---

## 3. CI de sécurité (GitHub Actions)

Le workflow [sec_ci.yml](.github/workflows/sec_ci.yml) analyse automatiquement chaque pull request vers `main` et chaque push sur `main`, sur les runners auto-hébergés d'Epitech. Documentation détaillée : [docs/automation/sec_ci.md](docs/automation/sec_ci.md).

### 3.1 Détection de secrets, SAST et SCA

#### Objectif

Contrôler côté serveur, indépendamment des postes des collaborateurs :

- qu'aucun secret n'est présent dans l'historique Git ;
- les failles du code source (injection SQL, mode debug, mots de passe en clair...) ;
- les dépendances vulnérables, les erreurs de configuration et l'image Docker.

#### Méthode et outil

- **Configuration** : [sec_ci.yml](.github/workflows/sec_ci.yml), qui appelle [trivy_scan.yml](.github/workflows/trivy_scan.yml) (voir [trivy_scan.md](docs/automation/trivy_scan.md))
- **Déclenchement** : pull request vers `main`, push sur `main`, lancement manuel

| Analyse | Outil | Périmètre | Politique |
| :--- | :--- | :--- | :--- |
| Secrets | Gitleaks `8.30.1` | Tout l'historique Git | **Bloquant** |
| SAST | Semgrep `1.188.0` (`p/default`, `p/python`, [.semgrep/vampi-rules.yml](.semgrep/vampi-rules.yml)) | Code source (exclusions : [.semgrepignore](.semgrepignore)) | **Bloquant** (issue #58) : en PR, toute faille **nouvelle** par rapport au commit de base ; sur `main`, tout résultat de sévérité `ERROR` |
| SCA | Trivy `0.77.0` | Dépôt (`vuln`, `secret`, `misconfig`) et image Docker | **Bloquant** sur les vulnérabilités CRITICAL et HIGH ayant un correctif ; le reste est signalé |

- **Résultats** : tableau des vulnérabilités par sévérité dans le résumé de chaque exécution ; rapports JSON, SARIF et texte en artifacts (7 jours).
- **Sécurité du workflow** : aucune permission par défaut (`contents: read` par job), actions épinglées par SHA complet, Gitleaks vérifié par SHA-256, Trivy à version fixe, aucun secret utilisé, `persist-credentials: false`.
- **Faux positifs** : [.gitleaksignore](.gitleaksignore), [.trivyignore](.trivyignore), commentaire `# nosemgrep`, toujours avec une justification validée en PR.

#### Limites

- **Semgrep ne bloque que ce qui est nouveau.** En PR, une faille déjà présente sur `main` ne bloque pas (`--baseline-commit`) : les failles volontaires de VAmPI restent mesurées dans les rapports. Sur `main`, seuls les résultats `ERROR` bloquent : un `WARNING` (par exemple `workflow-run-target-code-checkout` sur `sec_cd.yml`, atténué par les conditions du job `build-push`) reste signalé.
- **Un `# nosemgrep` désactive le blocage.** Chaque annotation doit porter le nom de la règle et une justification, validée en PR. Les résultats masqués restent consultables avec `semgrep scan --disable-nosem`.
- **Les vulnérabilités sans correctif ne bloquent pas.** Une CVE CRITICAL ou HIGH sans version corrigée publiée passe la gate de Trivy ; elle reste visible dans les rapports.
- **Les exceptions désactivent le blocage.** Une CVE inscrite dans `.trivyignore` ne bloque plus ; chaque exception doit avoir une date d'expiration et une entrée dans le registre (section 2.3).
- **Runners auto-hébergés non maîtrisés.** Leur configuration et leur isolation ne sont pas contrôlées par l'équipe ; prérequis supposés : Linux x86_64, `curl`, `sha256sum`, Docker, `jq`, accès réseau.
- **Analyse statique uniquement.** La BOLA, le mass assignment ou l'absence de limitation de débit dépendent de la logique métier et ne sont pas détectés.
- **Résultats variables.** Les règles Semgrep et la base de Trivy sont téléchargées à chaque exécution : les résultats peuvent évoluer sans modification du code.
- **Couverture SCA du dépôt partielle.** `requirements.txt` ne liste que les dépendances directes ; les dépendances transitives ne sont vues que par le scan de l'image Docker.

---

## 4. Corrections du code de VAmPI

Corrections réalisées dans le cadre de l'issue #17. Elles s'appliquent **uniquement à l'instance sécurisée** (`vulnerable=0`, port `5001`). L'instance de démonstration (`vulnerable=1`, port `5002`) garde volontairement les failles d'origine : chaque correction est placée dans une branche `if vuln:` / `else`.

**Failles conservées volontairement sur l'instance sécurisée :**

- `GET /users/v1` reste public : la procédure de démarrage à froid (issue C1) l'utilise pour vérifier que l'application répond (voir les limites de la section 4.2) ;
- `GET /createdb` reste accessible sans authentification : n'importe qui peut réinitialiser la base. Depuis l'issue #62, la base est créée automatiquement au démarrage du conteneur (`docker_entrypoint.py`) et `/createdb` n'est plus nécessaire au démarrage. Il est gardé comme commande de réinitialisation, documentée dans le README : le protéger (jeton administrateur) empêcherait de revenir aux données de départ sans redémarrer le conteneur.

### 4.1 Clé de signature des JWT

#### Objectif

Empêcher la falsification des jetons d'authentification. VAmPI signe ses JWT (HS256) avec la clé codée en dur `SECRET_KEY = 'random'`. Cette clé est publique (elle figure dans le code source) et triviale à deviner : n'importe qui peut forger un jeton valide au nom de n'importe quel utilisateur, administrateur compris.

#### Méthode et outil

- **Configuration** : [config.py](config.py), [Dockerfile](Dockerfile), [docker-compose.yaml](docker-compose.yaml), [.env.example](.env.example)
- **Fonctionnement** (avec `vulnerable=0`) :
  - si la variable d'environnement `JWT_SECRET_KEY` est fournie, [config.py](config.py) l'utilise. Une clé de moins de 32 caractères est refusée : l'application **ne démarre pas** ;
  - si elle est absente, une **clé aléatoire** de 64 caractères (`secrets.token_urlsafe(48)`) est générée au démarrage et un message l'indique dans les logs. Aucune clé n'est donc jamais écrite dans le dépôt, et `docker compose up` fonctionne sans configuration ;
  - Gunicorn tourne avec **un seul processus** (`--workers 1 --threads 4`, voir 4.5) et `--preload` ([Dockerfile](Dockerfile)) : la clé générée est la même pour toutes les requêtes. Avec plusieurs processus sans `--preload`, chacun générerait sa propre clé, et un jeton émis par l'un serait refusé par l'autre ;
  - [docker-compose.yaml](docker-compose.yaml) transmet `JWT_SECRET_KEY` si elle est définie dans un fichier `.env` local (**exclu de Git** par le [.gitignore](.gitignore)) ou dans l'environnement.
- **Avec `vulnerable=1`**, la clé `'random'` est conservée, marquée `# nosemgrep` avec sa justification.
- **Utilisation** :
  - par défaut : `docker compose up -d --build`, rien à configurer ;
  - pour une clé stable entre les redémarrages (facultatif) :

    ```sh
    cp .env.example .env
    python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # génère une clé
    # coller la valeur générée après JWT_SECRET_KEY= dans .env
    docker compose up -d --build
    ```

- **Vérification** :

  | Test | Résultat attendu |
  | :--- | :--- |
  | Jeton administrateur forgé avec la clé `'random'`, envoyé à l'instance sécurisée (`5001`) | `401` : jeton rejeté |
  | Même jeton envoyé à l'instance vulnérable (`5002`) | `200` : accès administrateur (démonstration de la faille) |
  | Démarrage avec `vulnerable=0` et une clé de moins de 32 caractères | Démarrage refusé, message explicite |
  | Démarrage sans `JWT_SECRET_KEY` (et `docker compose up` sans fichier `.env`) | Démarrage normal, clé aléatoire générée, message dans les logs |
  | 20 requêtes `/me` avec le même jeton valide, sans `JWT_SECRET_KEY` | `200` à chaque fois : la clé est la même pour toutes les requêtes |
  | Ancien jeton après un redémarrage, sans `JWT_SECRET_KEY` | `401` : la clé a changé |

#### Limites

- **Clé générée : jetons perdus au redémarrage.** Sans `JWT_SECRET_KEY`, chaque redémarrage du conteneur change la clé : tous les utilisateurs doivent se reconnecter. Acceptable pour ce projet ; en production, il faudrait une clé fixe fournie par un gestionnaire de secrets.
- **Clé fournie : protégée seulement par le fichier `.env` et l'hôte.** Elle est stockée en clair sur la machine et visible dans l'environnement du conteneur (`docker inspect`). Pas de gestionnaire de secrets (Docker secrets, Vault...).
- **Un seul processus, ou `--preload`.** Lancer l'application avec plusieurs processus sans `--preload` rendrait les jetons aléatoirement invalides quand la clé est générée.
- **La longueur est contrôlée, pas l'aléa.** Une clé de 32 caractères prévisible (`aaaa...`) est acceptée : la génération avec `secrets.token_urlsafe` relève de la discipline de chacun.
- **Pas de rotation.** Changer la clé invalide immédiatement tous les jetons en cours ; aucune période de transition n'est gérée.
- **L'instance `5002` reste falsifiable**, par conception.
- **Seule la clé est corrigée.** Les autres faiblesses liées aux jetons (absence de révocation, durée de vie configurable via `tokentimetolive`) ne sont pas traitées ici.

### 4.2 Endpoint de debug `/users/v1/_debug`

#### Objectif

Supprimer une exposition excessive de données. `GET /users/v1/_debug` renvoie, **sans authentification**, tous les comptes avec leur **mot de passe en clair** et leur statut administrateur.

#### Méthode et outil

- **Configuration** : [api_views/users.py](api_views/users.py) (fonction `debug`), [openapi3.yml](openapi_specs/openapi3.yml)
- **Fonctionnement** : avec `vulnerable=0`, l'endpoint est **désactivé** et répond `404 Not found`, comme si la route n'existait pas. Il est désactivé plutôt que réservé aux administrateurs : aucun utilisateur, même administrateur, n'a besoin des mots de passe des autres. Avec `vulnerable=1`, le comportement d'origine est conservé.
- **Vérification** :

  ```sh
  curl -s http://127.0.0.1:5001/users/v1/_debug   # 404, aucune donnée
  curl -s http://127.0.0.1:5002/users/v1/_debug   # 200, mots de passe en clair (démonstration)
  ```

  | Test | `5001` | `5002` |
  | :--- | :--- | :--- |
  | `GET /users/v1/_debug` sans jeton | `404` | `200`, mots de passe affichés |
  | `GET /users/v1/_debug` avec un jeton valide | `404` | `200` |

#### Limites

- **La route reste déclarée** dans [openapi3.yml](openapi_specs/openapi3.yml) et visible dans l'interface Swagger (`/ui`) : son existence n'est pas cachée, seule sa réponse change.
- **Les mots de passe restent stockés en clair** dans la base : la correction supprime un moyen de les lire, pas la faiblesse de stockage.
- **`GET /users/v1` reste public sur `5001`** : il liste le nom et l'e-mail de tous les utilisateurs sans authentification. Cette exposition est conservée volontairement : la procédure de démarrage à froid (issue C1) s'appuie sur `GET /users/v1` → `200` sur les deux instances pour vérifier que l'application fonctionne.

### 4.3 Stockage des mots de passe

#### Objectif

Ne plus stocker ni comparer les mots de passe en clair. Dans VAmPI d'origine, la colonne `password` de la base SQLite contient le mot de passe tel quel : toute fuite de la base (fichier copié, injection SQL, endpoint de debug) donne directement les mots de passe, souvent réutilisés ailleurs par les utilisateurs.

#### Méthode et outil

- **Configuration** : [models/user_model.py](models/user_model.py) (méthodes `hash_password` et `check_password`), [api_views/users.py](api_views/users.py) (connexion et changement de mot de passe)
- **Outil** : `werkzeug.security` (dépendance déjà présente via Flask), algorithme **PBKDF2-SHA256** avec un sel aléatoire par mot de passe et **600 000 itérations** (recommandation OWASP ; la valeur par défaut de Werkzeug 2.2 n'est que de 260 000).
- **Fonctionnement** : toute la logique est centralisée dans le modèle `User`, avec un seul `if vuln:` :
  - `hash_password` calcule la valeur stockée : l'empreinte avec `vulnerable=0`, le mot de passe en clair avec `vulnerable=1` ;
  - `check_password` vérifie un mot de passe saisi : `check_password_hash` (comparaison à temps constant) avec `vulnerable=0`, simple `==` avec `vulnerable=1` ;
  - elles sont utilisées à l'inscription, à la création des comptes de démonstration (`/createdb`), à la connexion et au changement de mot de passe.
- **Semgrep** : les 3 alertes `plaintext-password-comparison` de `api_views/users.py` disparaissent. La comparaison en clair conservée pour `vulnerable=1` et l'injection SQL d'origine (`get_user`) sont marquées `# nosemgrep` avec leur justification.
- **Vérification** :

  ```sh
  # Contenu de la base pour name1
  docker exec vampi-secure     python -c "import sqlite3; print(sqlite3.connect('/vampi/database/database.db').execute(\"select password from users where username='name1'\").fetchone())"
  docker exec vampi-vulnerable python -c "import sqlite3; print(sqlite3.connect('/vampi/database/database.db').execute(\"select password from users where username='name1'\").fetchone())"
  ```

  | Test | `5001` | `5002` |
  | :--- | :--- | :--- |
  | Valeur stockée pour `name1` | `pbkdf2:sha256:600000$<sel>$<empreinte>` | `pass1` (en clair, démonstration) |
  | Connexion avec le bon / un mauvais mot de passe | Acceptée / refusée | Acceptée / refusée |
  | Inscription d'un nouvel utilisateur, puis connexion | OK, mot de passe stocké haché | OK, stocké en clair |
  | Changement de mot de passe, puis connexion avec l'ancien / le nouveau | Refusée / acceptée, nouveau mot de passe haché | Refusée / acceptée |

#### Limites

- **Pas de migration des bases existantes.** Une base créée avant la correction contient des mots de passe en clair, qui ne correspondent plus à aucune empreinte : la connexion échoue jusqu'au prochain `/createdb`. Sans volume Docker, la base est de toute façon recréée (et peuplée automatiquement depuis l'issue #62) avec le conteneur.
- **Coût de calcul.** Chaque connexion prend environ 0,3 s de calcul : c'est voulu (une attaque par force brute est ralentie d'autant), mais cela rend aussi le serveur plus sensible à un afflux de tentatives de connexion, en l'absence de limitation de débit.
- **Énumération par le temps de réponse.** Pour un nom d'utilisateur inexistant, aucune empreinte n'est calculée : la réponse est plus rapide que pour un compte existant, ce qui permet de deviner les comptes valides malgré le message d'erreur générique.
- **Aucune politique de mot de passe.** La longueur et la complexité ne sont pas vérifiées : `pass1` reste accepté.
- **PBKDF2 plutôt qu'Argon2 ou scrypt**, plus résistants aux attaques sur GPU. PBKDF2 a été retenu parce qu'il est fourni par Werkzeug sans nouvelle dépendance.

### 4.4 Mode debug de Flask (`python app.py`)

#### Objectif

Ne pas exposer le débogueur Werkzeug. Lancé directement avec `python app.py`, VAmPI démarre Flask avec `debug=True` sur `0.0.0.0` : à chaque erreur 500, la page renvoyée contient la trace complète, le code source et une **console Python interactive** protégée par un simple PIN, accessible depuis tout le réseau.

#### Méthode et outil

- **Configuration** : [app.py](app.py)
- **Fonctionnement** : avec `vulnerable=0`, le débogueur est **désactivé par défaut** et le serveur n'écoute que sur la boucle locale (`127.0.0.1`). Pour le développement, il peut être activé explicitement avec `FLASK_DEBUG=1`, et l'adresse changée avec `FLASK_RUN_HOST`. Avec `vulnerable=1`, l'appel d'origine est conservé et marqué `# nosemgrep`.
- **Dans Docker**, ce code n'est jamais exécuté : l'image lance Gunicorn (voir [docs/collaboration/dockerfile_securise.md](docs/collaboration/dockerfile_securise.md), section 5). La correction concerne donc les lancements hors Docker.
- **Semgrep** : les alertes `web-app-run-debug-enabled` et `web-app-run-all-interfaces` disparaissent.
- **Vérification** : `python app.py` lancé dans chaque mode, puis `GET /books/v1` avant `/createdb` pour provoquer une erreur 500.

  | Test | `vulnerable=0` | `vulnerable=1` |
  | :--- | :--- | :--- |
  | Log de démarrage | `Debug mode: off`, `Running on http://127.0.0.1:5000` | `Debug mode: on`, `Running on all addresses (0.0.0.0)` |
  | Erreur 500 depuis la machine elle-même | Page d'erreur simple, sans débogueur | Page du débogueur Werkzeug |
  | Accès depuis une autre adresse IP | Connexion refusée | Page du débogueur Werkzeug |

#### Limites

- **`FLASK_DEBUG=1` réactive le débogueur** : c'est un choix explicite du développeur, qui ne doit jamais être fait sur une instance accessible par d'autres.
- **Serveur de développement.** Même sans débogueur, `python app.py` utilise le serveur intégré de Flask, qui n'est pas conçu pour la production. Seule l'image Docker (Gunicorn) doit être exposée.
- **`vulnerable` vaut `1` par défaut dans `app.py`** : `python app.py` sans variable d'environnement démarre en mode vulnérable, avec le débogueur. Il faut lancer `vulnerable=0 python app.py` pour l'instance sécurisée. Ce choix par défaut vient de VAmPI et n'a pas été modifié (l'image Docker, elle, est en `vulnerable=0` par défaut).

### 4.5 Limitation des tentatives de connexion

#### Objectif

Freiner les attaques par force brute sur `POST /users/v1/login`. Dans VAmPI d'origine, rien ne limite le nombre d'essais : un attaquant peut tester une liste de mots de passe sur un compte, ou un mot de passe courant sur tous les comptes, aussi vite que le serveur répond.

#### Méthode et outil

- **Configuration** : [config.py](config.py) (création du limiteur et format de la réponse `429`), [api_views/users.py](api_views/users.py) (limites sur `login_user`), [Dockerfile](Dockerfile), [requirements.txt](requirements.txt)
- **Outil** : [Flask-Limiter](https://flask-limiter.readthedocs.io) `4.1.1`, épinglé. Installé avec Flask `2.2.5` sans changer aucune autre version ; le scan Trivy de l'image ne relève aucune vulnérabilité dans ses dépendances (`limits`, `deprecated`, `wrapt`, `ordered-set`).
- **Fonctionnement** : deux limites cumulées sur la connexion, actives seulement avec `vulnerable=0` (`RATELIMIT_ENABLED`) :
  - **10 tentatives par minute et par adresse IP** : freine un attaquant qui essaie beaucoup de comptes ;
  - **5 tentatives par minute et par compte visé**, quelle que soit l'adresse IP : protège un compte précis, même contre une attaque répartie sur plusieurs adresses.

  Au-delà, la réponse est `429 Too Many Requests`, au format des autres erreurs de VAmPI (`{"status": "fail", "message": ...}`), avec les en-têtes `Retry-After` et `X-RateLimit-*`.
- **Un seul processus Gunicorn** (`--workers 1 --threads 4`) : les compteurs sont gardés en mémoire. Avec 2 processus, chacun tenait ses propres compteurs, et les tests montraient un blocage après 8 tentatives au lieu de 5. Les 4 threads permettent toujours de traiter 4 requêtes en parallèle.
- **Semgrep** : la fonction qui calcule la clé « par compte » lit la requête et renvoie une chaîne ; la règle `directly-returned-format-string` la prend pour une route. C'est un faux positif (la valeur n'est jamais renvoyée au client), marqué `# nosemgrep` avec sa justification.
- **Vérification** :

  ```sh
  for i in $(seq 7); do
    curl -s -o /dev/null -w "%{http_code} " -H 'Content-Type: application/json' \
      -d '{"username":"name1","password":"bad"}' http://127.0.0.1:5001/users/v1/login
  done   # 5001 : 200 200 200 200 200 429 429  (5002 : toujours 200)
  ```

  | Test | `5001` | `5002` |
  | :--- | :--- | :--- |
  | 10 mauvais mots de passe sur `name2` | `200` × 5, puis `429` | `200` × 10 |
  | Bon mot de passe sur un compte bloqué | `429` jusqu'à la fin de la minute | `200` |
  | Connexion à un autre compte pendant le blocage | `200` | `200` |
  | 8 comptes différents depuis la même adresse, après 6 essais | `429` dès la 11e tentative | `200` |
  | Connexion, `/me`, `/books/v1` normaux | `200` | `200` |

#### Limites

- **Verrouillage d'un compte par un tiers.** 5 tentatives ratées sur un compte bloquent aussi son propriétaire pendant une minute. Un attaquant peut l'empêcher de se connecter en répétant ses essais (déni de service ciblé).
- **Adresse IP vue derrière Docker.** Selon la configuration réseau de l'hôte, le conteneur peut voir l'adresse de la passerelle Docker au lieu de celle du client : la limite « par IP » devient alors commune à tous les clients.
- **Compteurs en mémoire.** Ils sont remis à zéro à chaque redémarrage et ne sont pas partagés entre plusieurs conteneurs. Une vraie mise en production demanderait un stockage commun (Redis) et permettrait de repasser à plusieurs processus.
- **Une seule route protégée.** L'inscription, le changement de mot de passe et les autres routes ne sont pas limités.
- **Un seul processus Python.** Le calcul des empreintes de mots de passe (section 4.3) se fait en partie sous le verrou global de Python : les connexions simultanées sont traitées moins vite qu'avec plusieurs processus.

---

## 5. Livraison continue sécurisée (sec_cd)

Le workflow [sec_cd.yml](.github/workflows/sec_cd.yml) construit l'image Docker, la publie sur GHCR, la scanne, la signe, puis vérifie le résultat. Documentation détaillée : [docs/automation/sec_cd.md](docs/automation/sec_cd.md).

- **Déclenchement** : automatique quand `Security CI` réussit après un push sur `main`, ou lancement manuel (*Run workflow*). Jamais sur une pull request.
- **Enchaînement** : 5 jobs à la suite. Si l'un échoue, les suivants ne démarrent pas.
- **Sécurité du workflow** : aucune permission par défaut (`permissions: {}`, puis le minimum par job), actions épinglées par SHA complet, `persist-credentials: false`, aucun secret stocké (seul le jeton temporaire `GITHUB_TOKEN` est utilisé).

| Job | Ce qu'il fait | Sous-section |
| :--- | :--- | :--- |
| 1/5 `build-push` | Contrôle du commit, build, publication sur GHCR | [5.1](#51-publication-ghcr-par-digest) |
| 1/5 `build-push` | Enregistrement de la provenance pendant le build | [5.5](#55-provenance-slsa) |
| 2/5 `scan-image` | Scan de l'image publiée, rapports horodatés, artefacts, gate | [5.2](#52-scan-de-limage-publiée-trivy) |
| 2/5 `scan-image` | Génération du SBOM | [5.3](#53-sbom-cyclonedx-attesté-trivy-cosign) |
| 3/5 `sign-attest` | Signature de l'image | [5.4](#54-signature-keyless-cosign) |
| 3/5 `sign-attest` | Attestations : rapport de scan, SBOM, provenance | [5.2](#52-scan-de-limage-publiée-trivy), [5.3](#53-sbom-cyclonedx-attesté-trivy-cosign), [5.5](#55-provenance-slsa) |
| 4/5 `verify` | Vérification de la signature et des attestations, résumé du run | [5.6](#56-vérification-séparée-cosign) |
| 5/5 `promote` | Tag `latest` posé sur le digest vérifié, depuis `main` seulement | [5.1](#51-publication-ghcr-par-digest) |

Les limites communes à toute la CD sont regroupées en [5.7](#57-limites-communes-à-toute-la-cd).

### 5.1 Publication GHCR par digest

#### Objectif

Garantir que l'image scannée, signée et vérifiée est exactement celle qui a été publiée, et qu'elle vient du commit validé par la CI. Un tag peut être déplacé vers une autre image à tout moment ; un digest (`@sha256:...`) est l'empreinte du contenu et ne peut désigner qu'une seule image.

#### Méthode et outil

- **Outil** : Docker Buildx (`docker/build-push-action` `v7.4.0`), registre GHCR (`ghcr.io`)
- **Configuration** : jobs `build-push` et `promote` de [sec_cd.yml](.github/workflows/sec_cd.yml), [Dockerfile](Dockerfile)
- **Fonctionnement** : le job récupère le commit validé par la CI, construit l'image et la publie avec le tag `sha-<commit court>`. Il transmet ensuite le digest aux jobs suivants, qui n'utilisent jamais un tag. Le job `promote` pose `latest` sur ce digest une fois la vérification réussie.
- **Seuil bloquant** : la CD s'arrête avant le build si le commit récupéré n'est pas celui attendu. Sans ce contrôle, un commit arrivé entre-temps pourrait être publié sans avoir été testé.
- **Utilisation** : `docker pull ghcr.io/epitechbachelorpromo2027/b-dev-500-ren-5-1-safeops-3@sha256:<DIGEST>`. Le digest est affiché dans le résumé du run.

#### Limites

- **L'image est publiée avant d'être scannée.** Si un job suivant échoue, elle reste dans GHCR, sans signature si c'est le scan qui a bloqué. Rien ne la supprime automatiquement.
- **`latest` se déplace.** Il désigne la dernière image vérifiée de `main`, donc une image différente après chaque livraison. Pour une référence fixe, utiliser le digest.
- **Le build n'est pas reproductible.** `apk upgrade` installe les paquets du jour : reconstruire le même commit peut donner un autre digest.

### 5.2 Scan de l'image publiée (Trivy)

#### Objectif

Ne pas signer une image qui contient une vulnérabilité grave que l'on sait corriger. Le scan de la CI (section 3) ne suffit pas : il porte sur une image construite localement, alors que la CD en reconstruit une autre.

#### Méthode et outil

- **Outil** : Trivy `v0.77.0`, la même version que dans la CI
- **Configuration** : job `scan-image` de [sec_cd.yml](.github/workflows/sec_cd.yml), exceptions dans [.trivyignore](.trivyignore)
- **Fonctionnement** : un scan complet, toutes sévérités, écrit les rapports horodatés (JSON, tableau, format `cosign-vuln`). Ils sont publiés en artefacts **avant** la gate, pour pouvoir lire ce qui a échoué. Si la gate passe, le job `sign-attest` attache le rapport à l'image dans une attestation signée de type `vuln`.
- **Seuil bloquant** : au moins une vulnérabilité `CRITICAL` ou `HIGH` **ayant une version corrigée**. La CD s'arrête alors avant la signature.

| Choix | Pourquoi |
| :--- | :--- |
| `CRITICAL` et `HIGH` bloquent | Ce sont les failles au plus fort impact. C'est aussi le seuil de la CI : un même résultat est jugé de la même façon partout. |
| `MEDIUM` et `LOW` ne bloquent pas | Les CVE MEDIUM de Werkzeug (DETTE-002, [section 2.3](#23-registre-des-dettes-de-sécurité)) ne peuvent pas être corrigées sans migrer vers Connexion 3 : la livraison serait bloquée en permanence. Elles restent dans les rapports. |
| Les CVE sans correctif ne bloquent pas | Aucune mise à jour ne les corrige : bloquer n'apporterait rien et pousserait à contourner la gate. Dès qu'un correctif est publié, le run suivant bloque. |

La règle équivaut à `--severity CRITICAL,HIGH --ignore-unfixed`, mais ces options ne figurent pas dans le workflow : la gate relit le rapport JSON avec `jq` et compte les CVE dont le champ `FixedVersion` est renseigné. Un seul scan suffit ainsi pour le rapport complet et pour le blocage.

#### Limites

- **Une CVE sans correctif est livrée.** Une faille CRITICAL non corrigée par son éditeur passe la gate ; elle est seulement visible dans les rapports.
- **Le scan est une photo.** Une CVE publiée après le run n'apparaît ni dans le rapport ni dans l'attestation `vuln`, et aucun nouveau scan de l'image publiée n'est planifié.
- **Une exception masque la CVE.** Une entrée de `.trivyignore` disparaît de la gate, des rapports et de l'attestation : sa justification doit figurer dans le registre ([2.3](#23-registre-des-dettes-de-sécurité)).
- **Seules les vulnérabilités connues sont détectées.** Une faille du code de VAmPI ou une CVE absente de la base de Trivy n'est pas vue.
- **Le contrôle de l'attestation `vuln` est limité** : le job `verify` valide sa signature et la présence du rapport, pas son exactitude.

### 5.3 SBOM CycloneDX attesté (Trivy, Cosign)

#### Objectif

Savoir exactement ce que contient l'image livrée. Quand une nouvelle CVE est annoncée, le SBOM (liste des composants et de leurs versions) permet de dire si l'image est concernée sans la reconstruire. L'attestation signée empêche de remplacer cette liste sans que cela se voie.

#### Méthode et outil

- **Outil** : Trivy `v0.77.0` (format CycloneDX) pour la génération, Cosign pour l'attestation de type `cyclonedx`
- **Configuration** : jobs `scan-image` (génération) et `sign-attest` (attestation) de [sec_cd.yml](.github/workflows/sec_cd.yml)
- **Fonctionnement** : le SBOM est généré à partir du digest publié, puis signé et rattaché à l'image dans GHCR. Il est aussi archivé dans l'artefact `cd-reports-<run_id>`.
- **Seuil bloquant** : la CD s'arrête si le SBOM ne peut pas être généré ou attesté. Une image dont on ne connaît pas le contenu ne peut pas être suivie dans le temps.
- **Utilisation** : commandes de lecture dans [sec_cd.md, section 5](docs/automation/sec_cd.md#5-vérifier-une-image).

#### Limites

- **Le SBOM ne liste que ce que Trivy reconnaît** : paquets Alpine et paquets Python. Un binaire compilé ou copié à la main peut manquer.
- **C'est un inventaire, pas une analyse.** Il ne dit pas si un composant est vulnérable, et personne n'est alerté quand l'un d'eux le devient.
- **Seule la présence de composants est contrôlée.** Un SBOM vide est refusé, mais un SBOM incomplet, correctement signé, passe la vérification.

### 5.4 Signature keyless (Cosign)

#### Objectif

Permettre à quiconque de vérifier que l'image vient bien de notre workflow et n'a pas été remplacée dans le registre. La signature sans clé (*keyless*) évite de stocker une clé privée, qui pourrait fuir ou être volée.

#### Méthode et outil

- **Outil** : Cosign `v3.1.5`, installé par `sigstore/cosign-installer` `v4.1.4`
- **Configuration** : job `sign-attest` de [sec_cd.yml](.github/workflows/sec_cd.yml), seul job à disposer de `id-token: write`
- **Fonctionnement** :
  1. GitHub délivre au job un jeton d'identité temporaire (OIDC) ;
  2. Fulcio, l'autorité de certification de Sigstore, l'échange contre un certificat de courte durée au nom du workflow ;
  3. Cosign signe le digest de l'image et inscrit la signature dans Rekor, un journal public.
- **Seuil bloquant** : la CD s'arrête si la signature échoue. Une image non signée ne peut pas être distinguée d'une image déposée par quelqu'un d'autre.
- **Utilisation** : `cosign verify`, avec les commandes de [sec_cd.md, section 5](docs/automation/sec_cd.md#5-vérifier-une-image).

#### Limites

- **La confiance repose sur Sigstore et GitHub.** Nous ne contrôlons ni Fulcio, ni Rekor, ni l'émetteur OIDC. S'ils sont compromis, la signature ne prouve plus rien ; s'ils sont indisponibles, la CD échoue après 3 tentatives et il faut relancer le run.
- **Le journal Rekor est public.** Le nom du dépôt, du workflow et de la branche ainsi que le commit y restent inscrits, même si le dépôt est privé.
- **La signature prouve l'origine, pas la sécurité.** Une image signée peut contenir des failles.
- **Rien n'oblige à vérifier.** `docker pull` et `docker run` acceptent une image non signée : le contrôle dépend de celui qui utilise l'image.

### 5.5 Provenance SLSA

#### Objectif

Pouvoir remonter d'une image à son origine : dépôt, commit et étapes de build. Une image construite ailleurs ou à partir d'un autre code ne peut alors pas se faire passer pour la nôtre.

#### Méthode et outil

- **Outil** : Buildx (`provenance: mode=max`) pour la génération, Cosign pour l'attestation de type `slsaprovenance1` (SLSA v1) ou `slsaprovenance` (v0.2), selon la version produite
- **Configuration** : jobs `build-push` (génération) et `sign-attest` (extraction et attestation) de [sec_cd.yml](.github/workflows/sec_cd.yml)
- **Fonctionnement** : Buildx enregistre la provenance pendant le build et la publie avec l'image. `sign-attest` la relit par le digest, puis la signe. En cas d'erreur de Sigstore, l'attestation est tentée 3 fois, comme les autres opérations de signature.
- **Seuil bloquant** : la CD s'arrête si la provenance est vide ou de format inconnu. Cosign signe un contenu vide sans erreur : sans ce contrôle, l'attestation serait valide mais ne prouverait rien.

#### Limites

- **La provenance est déclarée par le runner qui construit.** Un runner compromis peut écrire une provenance fausse, qui serait ensuite signée normalement.
- **Elle n'est pas signée dès le build.** Elle passe par GHCR entre les jobs 1 et 3 ; la signature atteste ce que `sign-attest` a lu dans le registre.
- **Seule sa présence est contrôlée.** Le workflow vérifie que le type de build est renseigné, mais ne compare pas le dépôt ni le commit aux valeurs attendues.

### 5.6 Vérification séparée (Cosign)

#### Objectif

Contrôler le résultat comme le ferait un utilisateur extérieur, au lieu de supposer que la signature a fonctionné. Le job qui vérifie n'est pas celui qui signe : il ne peut ni modifier l'image, ni produire une signature.

#### Méthode et outil

- **Outil** : Cosign `v3.1.5`, `jq`
- **Configuration** : job `verify` de [sec_cd.yml](.github/workflows/sec_cd.yml), avec la seule permission `packages: read`
- **Fonctionnement** : une étape par contrôle, pour voir immédiatement lequel échoue : signature, attestation `cyclonedx`, attestation `vuln`, attestation de provenance. Le contenu de chaque attestation est aussi contrôlé, car Cosign peut signer un contenu vide sans erreur. Le job publie ensuite le résumé du run (commit, digest, tags, artefacts).
- **Seuil bloquant** : une signature ou une attestation absente, invalide ou émise par une autre identité que `sec_cd.yml` dans ce dépôt et sur la branche du run, ou une attestation vide. Il n'y a aucune tolérance : une preuve invalide ne vaut pas mieux qu'une absence de preuve.
- **Utilisation** : la même vérification se rejoue depuis un poste avec les commandes de [sec_cd.md, section 5](docs/automation/sec_cd.md#5-vérifier-une-image).

#### Limites

- **La vérification arrive après la publication.** Si elle échoue, le run est rouge et `latest` n'est pas posé, mais l'image et son tag `sha-` restent dans GHCR.
- **Une image de branche passe aussi la vérification du run.** Un lancement manuel vérifie l'identité de sa propre branche, pour pouvoir tester la CD avant fusion. Cette image ne reçoit pas `latest`, et les commandes de [sec_cd.md](docs/automation/sec_cd.md#5-vérifier-une-image), limitées à `main`, la refusent.
- **Elle fait confiance au même workflow.** Une personne capable de modifier `sec_cd.yml` peut modifier la signature et la vérification à la fois : la relecture des pull requests reste nécessaire.
- **Le contrôle du contenu porte sur sa présence**, pas sur son exactitude.

### 5.7 Limites communes à toute la CD

- **Runners auto-hébergés non maîtrisés sur le dépôt Epitech.** Sur le miroir, les jobs tournent sur des runners GitHub éphémères. Sur Epitech, leur configuration et leur isolation dépendent de l'école, et nous ne savons pas s'ils sont détruits après chaque job. Un runner compromis pourrait altérer l'image avant sa signature.
- **Artefacts conservés 7 jours**, limite du dépôt Epitech. Au-delà, seules restent les attestations dans GHCR ; un rapport à garder doit être commité dans `reports/`.
- **Le lancement manuel ne dépend pas de la CI.** *Run workflow* construit, publie et signe une image depuis n'importe quelle branche, même si la CI y est rouge. Seule la gate Trivy de la CD s'applique alors.
- **Aucun déploiement.** La CD s'arrête à une image publiée et vérifiée ; elle ne contrôle pas ce qui est réellement exécuté.
