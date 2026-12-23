"""Point d'entrée du conteneur (issue #62).

1. Initialise la base SQLite si elle n'existe pas encore (mêmes données que GET /createdb).
2. Remplace ce processus par la commande reçue (CMD du Dockerfile : gunicorn ...).

Sans cette étape, GET /users/v1 et GET /books/v1 renvoient 500 tant que /createdb
n'a pas été appelé. L'initialisation a lieu une seule fois, avant le démarrage des
workers Gunicorn. Si la table « users » existe déjà (redémarrage du conteneur), la base
est conservée. /createdb reste disponible pour la réinitialiser.

Écrit en Python plutôt qu'en shell : aucune dépendance aux fins de ligne (CRLF) ni au
bit d'exécution du fichier, et réutilisation directe du code de l'application.
"""
import os
import sys

from sqlalchemy import inspect

# config doit être importé en premier (import circulaire app <-> models sinon).
from config import db, vuln_app
from models.user_model import User


def init_db_if_missing():
    with vuln_app.app.app_context():
        if inspect(db.engine).has_table(User.__tablename__):
            print("Database already initialized: kept as is.", file=sys.stderr)
            return
        db.create_all()
        User.init_db_users()
        print("Database initialized with the demo data (same as GET /createdb).", file=sys.stderr)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit("usage: docker_entrypoint.py <command> [args...]")
    init_db_if_missing()
    # exec : gunicorn devient le processus principal (PID 1) et reçoit directement
    # les signaux d'arrêt de Docker (docker compose stop/down).
    os.execvp(sys.argv[1], sys.argv[1:])  # nosemgrep: dangerous-os-exec-tainted-env-args -- arguments fixés par le CMD du Dockerfile (gunicorn ...), jamais par une entrée utilisateur
