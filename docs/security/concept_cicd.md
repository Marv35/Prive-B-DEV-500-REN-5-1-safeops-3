# SafeOps - Fiche de notes : CI/CD et sécurité


> **En une phrase.** **SafeOps** sécurise et automatise l'intégration et la livraison continue de **VAmPI**, une API Flask volontairement vulnérable, pour que seul du code contrôlé atteigne `main`, **sans réécrire l'application**.

>
> **Comment lire cette fiche**
> - On explique chaque notion avec un exemple pris dans **notre** dépôt.
> - On dit **pourquoi** on a fait chaque choix, pas seulement lequel.
> - Elle complète [SECURITY.md](../SECURITY.md) (nos mécanismes et leurs limites) et [automatisation_securite.md](automatisation_securite.md) (le workflow Trivy) **A CORRIGER ET ADAPTER AVEC NOS NOUVELLE DOC**.

## Sommaire

1. [Le projet en bref](#1-le-projet-en-bref)
2. [Les documents de départ](#2-les-documents-de-départ)
3. [Comment on en est arrivé là](#3-comment-on-en-est-arrivé-là)
4. [Les concepts à retenir](#4-les-concepts-à-retenir)
5. [Les outils](#5-les-outils)
6. [Où on en est](#6-où-on-en-est)
7. [Limites connues](#7-limites-connues)
8. [À retenir](#8-à-retenir)
9. [Questions possibles du jury](#9-questions-possibles-du-jury)
10. [Annexes](#annexes)

---

## 1. Le projet en bref

### 1.1 Le chemin d'un changement

Tout ce qu'on met en place sert un seul but : **qu'aucun changement n'arrive sur `main` sans avoir passé des contrôles**.

```mermaid
flowchart LR
    A["Branche de travail"] --> B["Hooks pre-commit"]
    B --> C["Push et Pull Request"]
    C --> D["Scans Trivy<br/>reporting seulement"]
    D --> E["Revue par un autre membre"]
    E --> F["Merge sur main"]
    C -.-> G["CI avec gates<br/>sec_ci.yml"]
    F -.-> H["CD : GHCR, SBOM,<br/>signature, vérification"]
    classDef ok fill:#d9f2ef,stroke:#057879,color:#1f2a2e
    classDef todo fill:#fff4d6,stroke:#b8860b,color:#1f2a2e,stroke-dasharray: 4 3
    class A,B,C,D,E,F ok
    class G,H todo
```

Les traits pleins existent déjà. Les traits pointillés sont les prochaines issues.

### 1.2 Ce qu'on protège, et contre quoi

| Risque | Ce qui le couvre chez nous |
|---|---|
| Un secret poussé par erreur | Hook Gitleaks, scanner `secret` de Trivy |
| Un commit direct sur `main` | Hook `no-commit-to-branch`, Pull Request relue |
| Une dépendance vulnérable | Trivy (SCA), Dependabot |
| Une dépendance qui vieillit | Dependabot, chaque semaine |
| Une image Docker fragile | Dockerfile durci, scan d'image Trivy | 
| Une faille dans notre code | SAST | 
| Une image publiée non vérifiable | SBOM, signature *keyless*, vérification |

### 1.3 Chiffres clés

| Indicateur | Valeur |
|---|---|
| Équipe | **3** personnes : `arsicbt` (chef de projet), `ErwannJouet`, `Marv35` |
| Application cible | VAmPI, commit figé `f16052d` |
| Hooks pre-commit | **5** : `check-yaml`, `check-json`, `check-merge-conflict`, `no-commit-to-branch`, `gitleaks` |
| Workflows écrits par l'équipe | **2** : `trivy_scan.yml`, `repository_mirroring.yml` |
| Écosystèmes surveillés par Dependabot | **3** : `pip`, `github-actions`, `docker` |
| Baseline Trivy | **15** CVE (1 CRITICAL, 6 HIGH, 6 MEDIUM, 2 LOW), 3 misconfigurations Dockerfile, 1 secret à qualifier |

---

## 2. Les documents de départ

Source : le cahier des charges `CahierdesCharges_SafeOps_V3`. Il fixe **quatre jalons** et une règle générale.

| Jalon | Ce qu'il demande, en bref |
|---|---|
| **1 Inspection** | Cloner VAmPI hors du dépôt, cartographier l'application, écrire `CONTRIBUTING.md`, premier scan Trivy |
| **2 Contribution** | `.gitignore`, pre-commit, `SECURITY.md`, copier les sources sans `.git/` ni `.github/`, nouveau scan |
| **3 Collaboration** | Dockerfile sécurisé, `.dockerignore`, `docker-compose.yml`, README, nouveau scan |
| **4 Automation** | `sec_ci.yml` (secrets, SAST, SCA), gates, dettes et faux positifs, `sec_cd.yml` (GHCR, SBOM, scan, signature) |

> **La règle qui commande tout.** Aucune vulnérabilité ignorée, aucun gate désactivé et aucun contournement de garde-fou sans **justification technique factuelle** et **traçabilité documentée**.

```mermaid
mindmap
  root((SafeOps))
    Gouvernance
      GitFlow
      Pull Request relue
      main stable
    Inspection
      Cartographie
      Scan Trivy initial
    Contribution
      gitignore
      pre-commit
      SECURITY.md
    Collaboration
      Dockerfile durci
      Docker Compose
    Automation
      CI
        Secrets
        SAST
        SCA
      CD
        GHCR
        SBOM
        Signature keyless
      Gates et dettes
```

---

## 3. Comment on en est arrivé là

### 3.1 La démarche

```mermaid
flowchart TD
    I["Inspection<br/>cartographie + scan initial"] --> B["Baseline Trivy<br/>15 CVE"]
    B --> P["Pre-commit<br/>hooks locaux"]
    P --> D["Dockerfile durci<br/>et Docker Compose"]
    D --> T["Scans Trivy sur GitHub<br/>reporting seulement"]
    T --> DB["Dependabot<br/>PR hebdomadaires"]
    DB --> G["Gates et dettes<br/>issue en pause"]
    G --> CI["sec_ci.yml"]
    CI --> CD["sec_cd.yml"]
    classDef ok fill:#d9f2ef,stroke:#057879,color:#1f2a2e
    classDef todo fill:#fff4d6,stroke:#b8860b,color:#1f2a2e
    class I,B,P,D,T,DB ok
    class G,CI,CD todo
```

On est parti d'un **état des lieux chiffré** (la baseline), pas d'une liste d'outils. Chaque étape suivante se mesure contre ce point de départ.

### 3.2 Nos décisions, en clair

| Décision | Pourquoi |
|---|---|
| **Scans Trivy en *reporting only*** (`--exit-code 0`) avant d'avoir des gates | VAmPI est volontairement vulnérable : un scan trouvera toujours quelque chose. On mesure d'abord l'avancement, on bloquera quand les seuils seront définis. |
| **Un seul scan JSON, converti ensuite en table et SARIF** | Les trois formats sont cohérents entre eux, et on ne scanne qu'une fois. |
| **Le workflow ne commite pas les rapports** | `main` est protégée ; donner `contents: write` au workflow élargirait ses droits. Les rapports sont publiés en artifacts (7 jours) et archivés à la main dans `reports/`. |
| **SARIF envoyé seulement sur le dépôt miroir** | Le dépôt Epitech n'a pas *GitHub Code Security* et on n'a pas les droits admin : l'upload y est refusé. Sur le miroir personnel, il fonctionne. |
| **Actions épinglées par SHA complet** | Un tag peut être déplacé vers du code malveillant, un hash de commit non. Le commentaire `# v7.0.1` garde la version lisible. |
| **Image Docker épinglée par digest** | Même logique : le digest désigne le contenu exact de l'image. |
| **Gunicorn à la place de `python app.py`** | `app.py` lance Flask avec `debug=True`, ce qui expose une console Python dans le navigateur à chaque erreur 500. |
| **Dependabot sans fusion automatique** | Chaque mise à jour passe par une PR relue. Si elle casse VAmPI : on adapte le code ou on documente la dette. |
| **`.trivyignore` vide au départ** | On n'ignore rien tant qu'on n'a pas une justification écrite (raison, risque, auteur, date, PR). |

---

## 4. Les concepts à retenir

### 4.1 Les grandes idées

| Terme | Sens | Chez nous |
|---|---|---|
| **DevSecOps** | Intégrer la sécurité aux étapes automatiques du développement, au lieu de la vérifier à la fin | Tout le projet |
| **Shift-left** | Détecter les problèmes le plus tôt possible | Hook Gitleaks : un secret est arrêté avant le commit |
| **Supply chain** (chaîne d'approvisionnement) | Tout ce qu'on reçoit de l'extérieur : bibliothèques, images, actions, outils | Dependabot, épinglage par SHA et digest |
| **Moindre privilège** | Donner uniquement les droits nécessaires | `permissions: contents: read` par défaut dans `trivy_scan.yml` |

### 4.2 CI/CD : le vocabulaire

| Terme | Sens | Chez nous |
|---|---|---|
| **CI** | Contrôles automatiques à chaque changement | `trivy_scan.yml` (aujourd'hui), `sec_ci.yml` (à venir) |
| **CD** | Construire et publier le produit automatiquement | `sec_cd.yml` 🔜. Pas de déploiement public : on s'arrête à GHCR |
| **Pipeline** | L'enchaînement complet des étapes | |
| **Workflow** | Un pipeline décrit dans un fichier YAML de `.github/workflows/` | |
| **Job** | Groupe d'étapes sur une même machine ; des jobs indépendants tournent en parallèle | `trivy-repo` et `trivy-image` |
| **Step** | Une étape dans un job | « Checkout code », « Scan Trivy du dépôt »... |
| **Action** | Brique réutilisable | `actions/checkout`, `actions/upload-artifact` |
| **Runner** | La machine qui exécute les jobs. *GitHub-hosted* : éphémère, détruite après le run. *Self-hosted* : une machine de l'organisation | `ubuntu-latest` aujourd'hui ; le sujet privilégie les runners Epitech |
| **Trigger** | L'événement qui lance le workflow | `push` sur `main`, `pull_request`, `workflow_dispatch` (manuel) |
| **Artifact** | Fichier produit par un run, téléchargeable | Rapports `.txt`, `.json`, `.sarif`, 7 jours |
| **Cache** | Données réutilisées d'un run à l'autre | Base de vulnérabilités de Trivy |
| **Concurrency** | Évite les runs en double | On annule l'ancien run d'une PR, jamais ceux de `main` |
| **Job Summary** | Page Markdown du run | Tableau du nombre de findings par sévérité |
| **`GITHUB_TOKEN`** | Jeton temporaire du run ; `permissions` règle ses droits | Seuls les jobs d'upload SARIF reçoivent `security-events: write` |

### 4.3 Les bonnes pratiques exigées

| Pratique | Pourquoi | 
|---|---|
| Permissions minimales | Un job compromis fait peu de dégâts | 
| Actions épinglées par SHA complet | Résiste au déplacement d'un tag | 
| Jobs et steps nommés explicitement | Lisible par un humain | 
| Un job par responsabilité | Clarté et parallélisation | 
| Durée maîtrisée (moins de 10 minutes) | Exigence du sujet |
| Rapports en artifacts + métriques par sévérité | Traçabilité | 

### 4.4 Les types d'analyse

| Analyse | Ce qu'elle examine | Exemple | Chez nous |
|---|---|---|---|
| **SCA** (*Software Composition Analysis*) | Les **dépendances** : leurs versions sont comparées à une base de CVE | `PyJWT 2.6.0` a 13 CVE connues | Trivy sur `requirements.txt` |
| **SAST** (*Static Application Security Testing*) | **Notre code**, sans l'exécuter | Une requête SQL construite par concaténation | Outil à choisir (Semgrep cité dans [technical_stack.md](../inspection/technical_stack.md)) |
| **Scan de secrets** | Mots de passe, tokens, clés oubliés | Un JWT dans un fichier | Gitleaks, Trivy |
| **Misconfigurations** | Configuration de Dockerfile ou d'infrastructure | Conteneur lancé en `root` | Trivy |
| **Scan d'image** | Les paquets de l'image Docker finale | Paquets Alpine vulnérables | Job `trivy-image` |
| **DAST** | L'application en fonctionnement, attaquée de l'extérieur | Requêtes malveillantes | Hors périmètre du sujet |

> Trivy **ne voit pas** les failles volontaires de VAmPI (injection SQL, BOLA...) : ce sont des défauts de code. Ils relèvent du SAST.

### 4.5 Vulnérabilités : lire un résultat

| Terme | Sens |
|---|---|
| **CVE** | Identifiant public d'une faille connue. Exemple : `CVE-2023-30861`, Flask expose un cookie de session via un cache |
| **CVSS** | Score de gravité de 0 à 10 |
| **Sévérité** | **LOW** (0,1 à 3,9) · **MEDIUM** (4,0 à 6,9) · **HIGH** (7,0 à 8,9) · **CRITICAL** (9,0 à 10) |
| **Version corrigée** | Première version qui corrige la faille ; l'outil l'indique |
| **Exploitabilité** | Une CVE ne compte vraiment que si le code touché est utilisé et atteignable dans notre application |
| **Versionnage sémantique** | `MAJEUR.MINEUR.CORRECTIF` : un changement majeur peut casser la compatibilité, un correctif non |

### 4.6 Décider quoi faire d'un résultat

```mermaid
flowchart TD
    R["Alerte d'un scan"] --> Q1{"Vrai problème dans<br/>notre contexte ?"}
    Q1 -- "Non" --> FP["Faux positif<br/>exclusion ciblée et justifiée"]
    Q1 -- "Oui" --> Q2{"Une version corrigée<br/>existe et ne casse rien ?"}
    Q2 -- "Oui" --> FIX["Corriger<br/>mise à jour ou code adapté"]
    Q2 -- "Non" --> DET["Dette de sécurité<br/>CVE, risque, motif du blocage"]
```

| Terme | Sens | Chez nous |
|---|---|---|
| **Gate** | Contrôle **bloquant** : s'il échoue, la PR ne peut pas être fusionnée | `sec_ci.yml` |
| **Reporting only** | Contrôle qui produit un rapport sans jamais bloquer | `trivy_scan.yml` |
| **Seuil** | Gravité à partir de laquelle un gate bloque | À documenter dans `SECURITY.md` |
| **Baseline** | Premier scan de référence, le « avant » | 15 CVE |
| **Faux positif** | Alerte qui n'est pas un vrai problème dans notre contexte. Exemple : le JWT d'exemple dans `openapi_specs/openapi3.yml` | `.trivyignore` prêt, sans entrée |
| **Dette de sécurité** | Faille connue qu'on ne peut pas corriger maintenant, **documentée** au lieu d'être cachée | Registre en section 2.2 de `SECURITY.md` |
| **Breaking change** | Mise à jour qui casse le code | Cas probable : Flask 3 avec `connexion` 2.x |

> Une exclusion n'est **jamais** un moyen de « faire passer le pipeline ». Elle est ciblée, justifiée, datée, et on ne baisse pas les seuils globaux.

---

## 5. Les outils

### 5.1 Vue d'ensemble

| Outil | Rôle | Où chez nous |
|---|---|---|
| **Git / GitHub** | Versionnage, PR, relectures | Tout le dépôt |
| **GitHub Actions** | Exécute les workflows | `.github/workflows/` |
| **pre-commit** | Lance des contrôles à chaque `git commit` | `.pre-commit-config.yaml` |
| **Gitleaks** | Détecte les secrets | Hook pre-commit |
| **Trivy** | SCA, secrets, misconfigurations, scan d'image | `trivy_scan.yml`, `reports/trivy/` |
| **Dependabot** | Propose les mises à jour de dépendances | `.github/dependabot.yml` |
| **Docker / Compose** | Isole et lance l'application | `Dockerfile`, `docker-compose.yaml` |
| **Gunicorn** | Serveur WSGI de production | `CMD` du Dockerfile |
| **`jq`** | Lit le JSON des rapports | Job Summary de `trivy_scan.yml` |

### 5.2 pre-commit et Gitleaks

**pre-commit** est un framework : on déclare des *hooks* dans un fichier, et ils s'exécutent avant chaque commit une fois `pre-commit install` lancé.

- `check-yaml`, `check-json` : syntaxe des fichiers.
- `check-merge-conflict` : marqueurs de conflit oubliés.
- `no-commit-to-branch` : interdit de commiter directement sur `main`.
- `gitleaks` : cherche des secrets avec des règles (motifs et entropie). Un second réglage, en `manual`, scanne tous les fichiers.

**Limites** : `git commit --no-verify` contourne tout, et chacun doit avoir lancé `pre-commit install`. Gitleaks ne repère pas un secret faible comme `SECRET_KEY = 'random'`. C'est pour ça que la CI doit **refaire** ces contrôles côté serveur.

### 5.3 Trivy

Scanner open source. On l'utilise de deux façons :

- `trivy fs` : le dépôt (dépendances, secrets, Dockerfile).
- `trivy image` : l'image construite.

Trois formats de sortie : **table** (lisible, exigé par le sujet), **JSON** (exploitable avec `jq`), **SARIF** (format standard des outils de sécurité, lisible par GitHub).

```mermaid
flowchart LR
    T["Déclencheur<br/>push main, PR, manuel"] --> J1["Job trivy-repo"]
    T --> J2["Job trivy-image"]
    J1 --> S1["Scan JSON"]
    J2 --> S2["Build local puis scan JSON"]
    S1 --> C["Conversion table + SARIF"]
    S2 --> C
    C --> M["Job Summary<br/>métriques par sévérité"]
    C --> A["Artifacts 7 jours"]
    C -.-> U["Upload SARIF<br/>dépôt miroir seulement"]
```

### 5.4 Dependabot

Il ouvre une PR quand une version plus récente d'une dépendance existe. Deux fonctions à ne pas confondre :

| Fonction | Principe | Chez nous |
|---|---|---|
| **Version updates** | Configurée par un fichier du dépôt | `dependabot.yml`, chaque semaine |
| **Alerts / security updates** | Se règle dans les réglages du dépôt, réservé aux admins | Non disponible |

Le `cooldown` (7 jours sur `pip`) évite de proposer une version publiée depuis trop peu de temps. Quand une PR casse VAmPI, on adapte le code **ou** on inscrit une dette.

### 5.5 Docker et Compose

| Choix | Pourquoi |
|---|---|
| **Multi-stage** (`builder` puis image finale) | Les outils de build ne sont pas dans l'image finale : plus petite, moins de failles |
| **Alpine** épinglée par version **et** digest | Image minimale, contenu exact connu |
| **Utilisateur non-root** (`vampi`, UID 10001) | Limite l'impact d'une évasion du conteneur |
| **`apk upgrade`** puis retrait de `pip` et `setuptools` | Correctifs système appliqués, rien ne peut installer de paquet à l'exécution |
| **`HEALTHCHECK`** | Vérifie que le conteneur répond |
| **`.dockerignore`** | Exclut caches et fichiers sensibles du contexte de build |
| **Compose** | Isole deux services : une instance vulnérable et une instance sécurisée |

### 5.6 VAmPI, l'application cible

| Composant | Rôle |
|---|---|
| **Flask** | Framework web Python |
| **Connexion** | Construit les routes depuis la spécification **OpenAPI** |
| **Swagger UI** | Interface pour tester l'API (`/ui/`) |
| **SQLAlchemy** | Accès à la base SQLite |
| **PyJWT / JWT** | Jetons signés d'authentification |

Le switch `vulnerable=1` active des failles **volontaires**. Le but n'est donc pas d'atteindre zéro résultat, mais de **mesurer, expliquer et justifier**.

### 5.7 Prévu pour la CD

| Notion | Sens |
|---|---|
| **GHCR** | Registre d'images de GitHub (`ghcr.io`) |
| **SBOM** | Inventaire des composants d'une image (formats SPDX ou CycloneDX). Quand une CVE est publiée, on sait tout de suite si on est touché |
| **Signature *keyless*** | Signature sans clé privée à gérer : un certificat de courte durée est lié à l'identité du workflow (jeton OIDC). Écosystème **Sigstore**, outil usuel **cosign** |
| **Vérification** | Avant usage, on contrôle que la signature est valide et vient de l'identité attendue |
| **`id-token: write`** | Permission nécessaire pour obtenir ce jeton d'identité |

> [!NOTE]
> Les outils de SBOM et de signature ne sont pas encore choisis dans le dépôt. Cette section décrit les notions demandées par le sujet.

---

## 6. Où on en est

| Jalon | Livrables | 
|---|---|
| **1 Inspection** | Cartographie dans `docs/inspection/`, `CONTRIBUTING.md`, scan Trivy initial | 
| **2 Contribution** | `.gitignore`, pre-commit, `SECURITY.md`, sources copiées, rapport Trivy | 
| **3 Collaboration** | Dockerfile, `.dockerignore`, Compose, README |
| **4 Automation** | Scans Trivy sur GitHub (reporting) | 
| | Dependabot | 
| | `.trivyignore` (prêt, vide) | 
| | Gates et dette de sécurité (issue #14) | 
| | `sec_ci.yml` : secrets, SAST, SCA, métriques | 
| | `sec_cd.yml` : GHCR, SBOM, scan, signature, vérification |

---

## 7. Limites connues

- **Pas de droits administrateur** : Dependabot alerts et GitHub Code Security ne sont pas activables. On le documente, on ne le contourne pas.
- **Les scans ne protègent rien pour l'instant** : ils mesurent. Le blocage arrive avec `sec_ci.yml`.
- **Les hooks sont contournables** et ne couvrent que ceux qui les ont installés.
- **Artifacts éphémères** : 7 jours. Les rapports importants doivent être archivés dans `reports/trivy/` via une PR.
- **Onglet Security** actif uniquement sur le miroir personnel.
- **Runner** : `trivy_scan.yml` tourne sur `ubuntu-latest`, alors que le sujet privilégie les runners self-hosted Epitech pour la CI.
- **Workflow hérité** : dans la dernière archive du dépôt que j'ai vue, `docker-image.yml` (d'origine VAmPI) est encore dans `.github/workflows/`. Il se déclenche sur `master`, publie sur Docker Hub et n'épingle aucune action. Notre propre doc dit qu'il ne devrait pas y être : à vérifier.
- **Un résultat de scan n'est pas un verdict** : il faut vérifier si la faille est exploitable chez nous avant de décider.

---

## 8. À retenir

> [!TIP]
> **Six idées pour la soutenance**
> 1. **VAmPI est volontairement vulnérable** : on mesure et on justifie, on ne vise pas zéro.
> 2. **Les hooks locaux ne suffisent pas** : ils sont contournables, donc la CI refait les contrôles.
> 3. **On épingle par hash** (actions par SHA, image par digest) : un tag peut bouger.
> 4. **Sans droits admin, on documente la limite** au lieu de la cacher.
> 5. **On n'ignore rien sans justification écrite** : exclusion ciblée, datée, relue en PR.
> 6. **Une CVE n'est pas un verdict** : on vérifie l'exploitabilité, puis on corrige, on exclut ou on documente une dette.

---

## 9. Questions possibles du jury

<details>
<summary><b>Pourquoi vos scans Trivy ne bloquent-ils pas le pipeline ?</b></summary>

VAmPI est volontairement vulnérable : un scan trouvera toujours des résultats. On a d'abord mis en place des scans en *reporting only* pour **mesurer l'avancement** par rapport à la baseline. Le blocage viendra avec `sec_ci.yml` et une stratégie de seuils documentée dans `SECURITY.md`.
</details>

<details>
<summary><b>Pourquoi épingler les actions par SHA plutôt que par tag ?</b></summary>

Un tag comme `@v4` peut être déplacé par son mainteneur vers un autre code, y compris malveillant. Un hash de commit désigne un contenu précis. Le commentaire `# v7.0.1` à côté du hash garde la version lisible, et Dependabot met à jour les deux.
</details>

<details>
<summary><b>Pourquoi le workflow ne commite-t-il pas les rapports dans le dépôt ?</b></summary>

`main` est protégée, et il faudrait donner `contents: write` au workflow : ce serait élargir ses droits, contre le principe du moindre privilège. Les rapports sont publiés en artifacts, puis les plus importants sont archivés à la main dans `reports/trivy/` via une PR.
</details>

<details>
<summary><b>Pourquoi l'onglet Security n'affiche-t-il rien sur le dépôt Epitech ?</b></summary>

L'upload de SARIF demande *GitHub Code Security*, que personne dans l'équipe n'a les droits d'activer. Le workflow ne tente l'upload que sur le dépôt miroir personnel. Sur le dépôt Epitech, le fichier SARIF reste généré et téléchargeable dans les artifacts, et le Job Summary donne les métriques.
</details>

<details>
<summary><b>Quelle est la différence entre SCA et SAST ?</b></summary>

Le SCA analyse nos **dépendances** en comparant leurs versions à une base de CVE (exemple : PyJWT 2.6.0). Le SAST analyse **notre propre code** à la recherche de motifs dangereux. Trivy fait du SCA ; il ne détecte pas les failles volontaires de VAmPI, qui relèvent du SAST.
</details>

<details>
<summary><b>Comment traitez-vous un faux positif sans baisser le seuil ?</b></summary>

On le met dans un fichier d'exclusion dédié (`.trivyignore`), avec une raison, un risque, un auteur, une date et idéalement une date d'expiration, validé en PR. Le seuil global reste inchangé : on n'exclut que cette alerte précise.
</details>

<details>
<summary><b>Que faites-vous si une mise à jour Dependabot casse VAmPI ?</b></summary>

Si le code peut être adapté, on l'adapte dans la même PR. Sinon, on ne fusionne pas : on inscrit une **dette de sécurité** dans `SECURITY.md` (CVE, risque, motif du blocage), puis on ferme la PR avec un lien vers cette entrée.
</details>

<details>
<summary><b>Pourquoi Dependabot ne suffit-il pas à détecter les CVE ?</b></summary>

On n'a que les *version updates* : Dependabot propose les versions plus récentes. Les *alerts* et *security updates*, qui signalent une CVE sur une version déjà installée, demandent un réglage administrateur que nous n'avons pas. La détection repose donc sur les scans Trivy.
</details>

<details>
<summary><b>Pourquoi Gunicorn et un utilisateur non-root ?</b></summary>

`python app.py` lance Flask avec `debug=True`, qui expose une console Python à chaque erreur 500. Gunicorn n'exécute jamais `app.run()`, donc le débogueur n'est jamais activé. L'utilisateur non-root limite ce qu'un attaquant pourrait faire s'il sortait de l'application.
</details>

<details>
<summary><b>Qu'est-ce qu'un SBOM et à quoi sert la signature *keyless* ?</b></summary>

Un SBOM est l'inventaire des composants d'une image : quand une CVE est publiée, on sait tout de suite si on est concerné. La signature *keyless* prouve qu'une image vient bien de notre workflow sans qu'on ait de clé privée à protéger ; on la vérifie avant usage. Ces deux étapes sont prévues dans `sec_cd.yml`, pas encore en place.
</details>

---

## Annexes

### A. Sources dans le dépôt

| Sujet | Document |
|---|---|
| Cahier des charges | `CahierdesCharges_SafeOps_V3` |
| Règles Git | [CONTRIBUTING.md](../../CONTRIBUTING.md) |
| Mécanismes de sécurité et limites | [SECURITY.md](../SECURITY.md) |
| Workflow Trivy | [automatisation_securite.md](automatisation_securite.md) |
| Premier scan Trivy | [inspection_initial_scan_of_Trivy.md](inspection_initial_scan_of_Trivy.md) |
| Dockerfile durci | [dockerfile_securise.md](../collaboration/dockerfile_securise.md) |
| Pre-commit | [pre-commit_check.md](../contribution/pre-commit_check.md) |
| Stack technique de VAmPI | [technical_stack.md](../inspection/technical_stack.md) |

### B. Fichiers de sécurité du dépôt

```text
.
├── .pre-commit-config.yaml          hooks locaux (5)
├── .trivyignore                     faux positifs (vide, règles en en-tête)
├── .gitignore / .dockerignore
├── Dockerfile                       multi-stage, non-root, gunicorn
├── docker-compose.yaml              instance vulnérable + instance sécurisée
├── requirements.txt
├── .github/
│   ├── dependabot.yml               pip, github-actions, docker
│   └── workflows/
│       ├── trivy_scan.yml           scans repo + image, reporting seulement
│       └── repository_mirroring.yml miroir vers le dépôt personnel
├── reports/trivy/                   rapports archivés
└── docs/
    ├── SECURITY.md
    └── security/
        ├── automatisation_securite.md
        └── concepts_cicd.md         cette fiche
```
