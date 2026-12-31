# syntax=docker/dockerfile:1
#
# Image durcie de VAmPI (issue #10).
# - Base minimale et maintenue : Python 3.11 sur Alpine, épinglée par version ET par digest.
# - Build multi-stage : les outils de construction restent dans l'étape « builder ».
# - Exécution sans privilèges : utilisateur dédié, non-root, sans shell de connexion.

ARG PYTHON_IMAGE=python:3.11.18-alpine3.24@sha256:7fbad8e4652eae0186429a6f26cf5b23e27e8c6fd7ac4d0cfd7a6988cdeea1e1

# ---------------------------------------------------------------------------
# Étape 1 : builder — installe les dépendances Python dans un environnement virtuel
# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
COPY requirements.txt .

# pre-commit est un outil de développement : il est retiré de la liste avant installation.
# pip et setuptools (installés d'office par venv) sont ensuite supprimés : inutiles à l'exécution.
RUN grep -v '^pre-commit' requirements.txt > requirements-runtime.txt \
 && python -m venv /opt/venv \
 && /opt/venv/bin/pip install -r requirements-runtime.txt \
 && /opt/venv/bin/pip uninstall -y setuptools pip

# ---------------------------------------------------------------------------
# Étape 2 : image finale — uniquement l'interpréteur, les dépendances et le code
# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE}

# Variables par défaut : instance NON vulnérable (sécurisée par défaut).
# docker-compose.yaml les surcharge pour chaque service.
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    vulnerable=0 \
    tokentimetolive=60

# 1. Applique les correctifs de sécurité Alpine publiés depuis la création de l'image
#    de base (openssl, busybox, zlib...), sans conserver de cache.
# 2. Crée un utilisateur système dédié (UID/GID fixes, pas de mot de passe, pas de shell).
# 3. Retire pip/setuptools/wheel de l'image de base : rien ne doit pouvoir
#    installer de paquet dans l'image finale.
RUN apk upgrade --no-cache \
 && apk add --no-cache 'krb5-libs>=1.22.5-r0' 'sqlite-libs>=3.54.1-r1' \
 && addgroup -S -g 10001 vampi \
 && adduser -S -D -H -u 10001 -G vampi -s /sbin/nologin vampi \
 && python -m pip uninstall -y pip setuptools wheel

COPY --from=builder /opt/venv /opt/venv

WORKDIR /vampi

# Le code appartient à root et reste en lecture seule pour l'utilisateur vampi.
# Seul le dossier database/ (base SQLite créée au démarrage, réinitialisable par /createdb)
# lui est accessible en écriture.
COPY . .
RUN chown vampi:vampi database \
 && chmod 0750 database

USER vampi:vampi

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/', timeout=3)"]

# Serveur WSGI de production (Gunicorn) au lieu de `python app.py` :
# app.py lance Flask avec debug=True, ce qui expose le débogueur Werkzeug
# (console Python interactive dans le navigateur à chaque erreur 500).
# Gunicorn n'exécute jamais app.run(), donc le débogueur n'est jamais activé.
# - config:vuln_app : point d'entrée importé via config.py (importer app.py en
#   premier provoque une erreur d'import circulaire avec models/).
# - --no-control-socket : pas de socket d'administration de Gunicorn, inutile ici.
# - --preload : l'application est importée une seule fois, avant la création des
#   workers. Si JWT_SECRET_KEY est absente, la clé aléatoire générée par config.py
#   est ainsi partagée par tous les workers (sinon un jeton signé par un worker
#   serait refusé par l'autre).
# - --workers 1 --threads 4 : un seul processus, 4 requêtes traitées en parallèle.
#   Les compteurs de limitation de débit (Flask-Limiter, en mémoire) sont ainsi
#   partagés : avec 2 processus, chacun aurait ses propres compteurs et les limites
#   de /users/v1/login seraient en pratique doublées.
# Point d'entrée (issue #62) : initialise la base SQLite si elle n'existe pas, puis
# remplace son propre processus par la commande CMD ci-dessous (gunicorn reste le PID 1).
# Sans lui, GET /users/v1 et /books/v1 renvoient 500 tant que /createdb n'a pas été appelé.
ENTRYPOINT ["python", "/vampi/docker_entrypoint.py"]

CMD ["gunicorn", \
     "--bind", "0.0.0.0:5000", \
     "--workers", "1", \
     "--threads", "4", \
     "--preload", \
     "--access-logfile", "-", \
     "--no-control-socket", \
     "config:vuln_app"]
