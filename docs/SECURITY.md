# Sécurité du projet

Ce document recense les **mécanismes de sécurité réellement en place** dans ce dépôt : outils, contrôles automatiques, configurations et corrections du code.

Il ne liste pas les vulnérabilités de VAmPI. Leur inventaire se trouve dans le [README](../README.md) et dans le dossier [docs/](.).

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
- **Indiquez le fichier de configuration** concerné, avec un lien (par exemple [.pre-commit-config.yaml](../.pre-commit-config.yaml)).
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

---

## Mécanismes en place

<!-- Ajoutez les sections des mécanismes ci-dessous, en suivant le modèle. -->

## 1. Contrôles locaux avant commit (pre-commit)

Des hooks [pre-commit](https://pre-commit.com) s'exécutent automatiquement à chaque `git commit`. Si l'un d'eux échoue, le commit est refusé.

- **Configuration** : [.pre-commit-config.yaml](../.pre-commit-config.yaml)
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

- **L'historique n'est pas analysé.** Seuls les nouveaux changements sont contrôlés. Un scan complet (`gitleaks detect --source .`) relève déjà un token JWT d'exemple dans [openapi3.yml](../openapi_specs/openapi3.yml). Il est antérieur au hook et reste à qualifier : vrai secret ou faux positif.
- **Les secrets faibles ne sont pas détectés.** La clé de signature des JWT, `SECRET_KEY = 'random'` dans [config.py](../config.py), passe sans alerte : elle est trop courte et pas assez aléatoire pour les règles de gitleaks. C'est pourtant une vulnérabilité réelle, car elle permet de forger des tokens.
- **Faux positifs possibles** : une valeur d'exemple ou de test peut bloquer un commit. Toute exception (fichier `.gitleaksignore` ou commentaire `gitleaks:allow`) doit être justifiée dans la pull request.

### 1.2 Interdiction des commits directs sur `main` (no-commit-to-branch)

#### Objectif

Obliger chaque modification à passer par une branche dédiée puis par une pull request relue, comme l'exige le [CONTRIBUTING.md](../CONTRIBUTING.md). Aucun changement, y compris un changement qui affaiblirait la sécurité, ne doit arriver sur `main` sans relecture.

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
- **Ils sont contournables.** `git commit --no-verify` ignore tous les hooks. Le [CONTRIBUTING.md](../CONTRIBUTING.md) l'interdit sans justification, mais rien ne l'empêche techniquement.
- **Il n'y a pas de contrôle côté serveur.** Aucune étape de CI ne relance ces contrôles sur les pull requests. Un commit qui a échappé aux hooks locaux arrive donc tel quel sur GitHub.
- **Les dépendances externes ne sont pas contrôlées.** Les hooks sont téléchargés depuis GitHub à la version épinglée par un tag (`rev`). Un tag peut être déplacé par le mainteneur du dépôt distant ; seul un épinglage par hash de commit l'empêcherait.



<!-- Fin de la section 1 (pre-commit). Ajoutez le mécanisme suivant en dessous, en suivant le modèle. -->

---

## 2. Mises à jour automatiques des dépendances (Dependabot)

[Dependabot](https://docs.github.com/en/code-security/dependabot/dependabot-version-updates) ouvre automatiquement une pull request quand une version plus récente d'une dépendance existe. Chaque PR suit les règles du [CONTRIBUTING.md](../../CONTRIBUTING.md) : relue par un autre membre de l'équipe avant fusion, aucune fusion automatique.

- **Configuration** : [.github/dependabot.yml](../../.github/dependabot.yml)
- **Documentation détaillée** : [DEPENDABOT.md](../DEPENDABOT.md)

Les limites communes à tous les mécanismes sont regroupées en [2.3](#23-limites-communes-à-dependabot).

### 2.1 Mises à jour de versions (pip, GitHub Actions, Docker)

#### Objectif

Réduire le temps pendant lequel le projet utilise une dépendance vulnérable ou obsolète. VAmPI repose sur des versions anciennes (`flask==2.2.2`, `PyJWT==2.6.0`, `sqlalchemy==2.0.2`...) : sans suivi, les correctifs publiés ensuite ne sont jamais intégrés. Pour les actions et l'image Docker, l'enjeu est de garder des références épinglées par hash sans les laisser vieillir.

#### Méthode et outil

- **Outil** : Dependabot *version updates*, service intégré à GitHub
- **Déclenchement** : chaque lundi à 06:00 (Europe/Paris)
- **Écosystèmes surveillés** :

| Écosystème | Fichier surveillé | Préfixe de commit |
| --- | --- | --- |
| `pip` | [requirements.txt](../../requirements.txt) | `chore(deps)` |
| `github-actions` | [.github/workflows/](../../.github/workflows/) | `ci(deps)` |
| `docker` | [Dockerfile](../../Dockerfile) | `build(deps)` |

- **Délai de carence** : pour `pip`, une version publiée depuis moins de 7 jours n'est pas proposée (`cooldown`), afin de laisser le temps de repérer une version défectueuse ou malveillante.
- **Image Docker** : le tag et le digest sont écrits directement dans chaque `FROM` du Dockerfile, car Dependabot ne résout pas les variables `ARG`.
- **Utilisation** : rien à lancer. Pour forcer une vérification : *Insights > Dependency graph > Dependabot > Check for updates*.

#### Limites

- **Seules les versions sont proposées.** Dependabot ne dit pas si la nouvelle version est exempte de vulnérabilités : c'est le rôle du scan Trivy.
- **Les dépendances non épinglées sont ignorées.** Une ligne de `requirements.txt` sans version exacte (`swagger-ui-bundle`, `pre-commit`) ne reçoit aucune PR.
- **Les dépendances indirectes ne sont pas suivies.** Un paquet installé par un autre (par exemple `Werkzeug`, tiré par Flask) n'a pas de PR dédiée.
- **Les hooks pre-commit ne sont pas couverts.** Les versions (`rev`) de [.pre-commit-config.yaml](../../.pre-commit-config.yaml) se mettent à jour à la main.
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
- **Mise à jour du registre** : dans la même pull request que la décision.

**Registre des dettes de sécurité**

| Dépendance | Version actuelle | Version visée | CVE | Risque | Motif du blocage | Statut |
| --- | --- | --- | --- | --- | --- | --- |
| *Aucune dette confirmée à ce jour* | | | | | | |

Les dépendances à surveiller en priorité, relevées dans le [rapport Trivy](../../reports/trivy/trivy-2026-12-03_0028.txt), sont `PyJWT` (`2.6.0`), `Flask` (`2.2.2`) et `Werkzeug` (`2.2.3`). Elles ne sont ajoutées au registre qu'une fois la mise à jour testée et refusée avec un motif factuel.

#### Limites

- **Le registre est tenu à la main.** Rien ne vérifie qu'une PR refusée y a été inscrite.
- **Une dette documentée reste une vulnérabilité.** L'inscription justifie le blocage mais ne corrige rien.

### 2.3 Limites communes à Dependabot

- **Dependabot alerts et security updates ne sont pas activés.** Ces fonctions se règlent dans *Settings > Code security*, réservé aux administrateurs, et l'équipe n'a pas ces droits. Seules les mises à jour de versions fonctionnent, via le fichier de configuration. Si un administrateur les active, cette section devra être mise à jour.
- **Pas de PR de correction ciblée.** Quand une CVE touche une version déjà installée, aucune PR dédiée n'est ouverte : la détection repose sur les scans Trivy.
- **Une PR n'a de valeur que si elle est testée.** Tant qu'aucune étape de CI ne s'exécute sur les pull requests, la validation repose sur un test manuel (`docker compose up --build`).
- **Dependabot s'exécute chez GitHub**, pas sur les runners *self-hosted* Epitech : sa disponibilité ne dépend pas de nous.
