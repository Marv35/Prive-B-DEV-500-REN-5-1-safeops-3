# Justification du `.gitignore`

Ce document explique pourquoi le `.gitignore` de départ (template Python standard de GitHub, embarqué par VAmPI) a été réécrit : ce qui a été **ajouté**, ce qui a été **retiré**, et pourquoi.

## Objectif

Empêcher que des fichiers **sensibles** (secrets, clés, base de données locale) ou **inutiles** (caches, builds, fichiers d'IDE) soient versionnés par erreur.

Le `.gitignore` est la **première ligne de défense**. Il évite les commits accidentels, mais il ne remplace pas la détection de secrets (hook pre-commit, gate CI).

## Ce qui a été ajouté

| Ajout | Pourquoi |
| --- | --- |
| `.env.*` (avec exception `!.env.example`) | Le template ne couvrait que `.env`. Les variantes (`.env.local`, `.env.prod`) contiennent souvent des secrets. L'exception permet de versionner un modèle sans valeurs réelles. |
| `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.crt` | Clés privées et certificats : fuite classique et critique. |
| `id_rsa*`, `id_ed25519*` | Clés SSH, qui peuvent traîner dans un dossier de travail. |
| `secrets/`, `credentials*.json`, `*.token` | Noms de fichiers courants pour des identifiants ou jetons (cloud, API). |
| `*.db`, `*.sqlite`, `*.sqlite3` | VAmPI crée sa base SQLite via `GET /createdb`. Le template n'ignorait que `db.sqlite3` (nom Django), qui ne correspond pas à VAmPI. La base contient des données factices mais ne doit pas être versionnée. |
| `.ruff_cache/` | Cache du linter Ruff, absent du template d'origine. |
| `*.tmp`, `*.bak`, `*.swp`, `*~` | Fichiers temporaires et sauvegardes d'éditeurs, qui peuvent contenir une copie de code ou de secrets. |
| `.vscode/`, `*.iml` | Réglages d'IDE spécifiques à chaque développeur. |
| `.DS_Store`, `Thumbs.db` | Fichiers générés par macOS et Windows. |
| `docker-compose.override.yml` | Surcharge locale de Compose (ports, variables), propre à chaque poste. |
| `.pre-commit-cache/` | Cache local de pre-commit. |

## Ce qui a été retiré

| Retrait | Pourquoi |
| --- | --- |
| Sections Django, Scrapy, Sphinx, Jupyter, SageMath, Celery, mkdocs, PyInstaller, traductions (`*.mo`, `*.pot`) | VAmPI n'utilise aucun de ces outils. Des règles inutiles rendent le fichier plus long et plus difficile à justifier. |
| `lib/`, `lib64/`, `var/`, `downloads/`, `parts/`, `sdist/`, `eggs/`, `develop-eggs/` | Noms trop génériques : ils pourraient masquer un dossier légitime du projet. On ne garde que ce qui est lié au packaging Python réellement produit (`build/`, `dist/`, `wheels/`, `*.egg-info/`). |
| `local_settings.py`, `db.sqlite3` (hérités de Django) | Remplacés par des règles adaptées à VAmPI (`*.db`, `*.sqlite*`, `instance/`). |

## Ce qui est volontairement conservé

- Les caches et artefacts Python (`__pycache__/`, `*.py[cod]`, `*.egg-info/`, `build/`, `dist/`)
- Les environnements virtuels (`.venv/`, `venv/`, `env/`, `ENV/`)
- Les sorties de tests et de couverture (`.pytest_cache/`, `.coverage`, `htmlcov/`, `.tox/`)
- `.mypy_cache/`, `.idea/`, `instance/` (dossier de données de Flask)

## Ce qui n'est volontairement PAS ignoré

- **`reports/`** : le sujet exige les rapports `reports/trivy-DATE.txt` sur `main`.
- **`.env.example`** : modèle de configuration sans secret, utile à l'équipe.

## Limites

- Le `.gitignore` **n'agit pas sur les fichiers déjà suivis** par Git. Il faut les retirer avec `git rm --cached <fichier>`.
- Il ne détecte **aucun secret écrit en dur** dans un fichier versionné (par exemple une clé JWT faible dans `app.py` ou `config.py`). C'est le rôle de Gitleaks (pre-commit puis CI).
- Il se base sur des **noms de fichiers**, pas sur leur contenu : un secret placé dans un fichier au nom banal ne sera pas ignoré.
- Il peut être contourné avec `git add -f`. Seuls les hooks et la CI rattrapent ce cas.

## Vérification

```bash
# Savoir quelle règle ignore un fichier
git check-ignore -v <fichier>

# Lister les fichiers ignorés présents dans le dossier
git status --ignored
```

Ce fichier évoluera : une fois le code de VAmPI intégré, on l'ajustera selon les fichiers réellement présents (par exemple le nom exact de la base SQLite).
