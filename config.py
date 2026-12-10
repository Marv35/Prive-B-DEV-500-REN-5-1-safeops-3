import os
import secrets
import sys
import connexion
from flask import jsonify
from flask_sqlalchemy import SQLAlchemy
from connexion.exceptions import ProblemException
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

vuln_app = connexion.App(__name__, specification_dir='./openapi_specs')

SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(vuln_app.app.root_path, 'database/database.db')
vuln_app.app.config['SQLALCHEMY_DATABASE_URI'] = SQLALCHEMY_DATABASE_URI
vuln_app.app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Clé de signature des JWT.
# - vulnerable=1 (instance de démonstration) : clé d'origine de VAmPI, faible et
#   connue de tous, conservée volontairement pour montrer la falsification de jetons.
# - vulnerable=0 (instance sécurisée) :
#   * si JWT_SECRET_KEY est fournie, elle est utilisée ; une clé de moins de
#     32 caractères est refusée (l'application ne démarre pas) ;
#   * sinon, une clé aléatoire est générée au démarrage. Les jetons émis deviennent
#     invalides au redémarrage. Gunicorn est lancé avec --preload (Dockerfile) :
#     ce module est importé une seule fois, avant la création des workers, qui
#     partagent donc la même clé.
# La variable est lue ici et non depuis app.py : importer app.py depuis config.py
# provoquerait une importation circulaire.
_JWT_MIN_LENGTH = 32
if int(os.getenv('vulnerable', 1)):
    vuln_app.app.config['SECRET_KEY'] = 'random'  # nosemgrep: avoid_hardcoded_config_SECRET_KEY -- instance volontairement vulnérable (vulnerable=1)
else:
    _jwt_secret = os.getenv('JWT_SECRET_KEY', '')
    if not _jwt_secret:
        _jwt_secret = secrets.token_urlsafe(48)
        print("JWT_SECRET_KEY not set: a random signing key was generated "
              "(tokens will be invalid after a restart).", file=sys.stderr)
    elif len(_jwt_secret) < _JWT_MIN_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET_KEY must be at least {_JWT_MIN_LENGTH} characters long "
            "(generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\")"
        )
    vuln_app.app.config['SECRET_KEY'] = _jwt_secret
# start the db
db = SQLAlchemy(vuln_app.app)

# Limitation de débit (Flask-Limiter), utilisée sur /users/v1/login (api_views/users.py).
# Active uniquement sur l'instance sécurisée (vulnerable=0) : l'instance de démonstration
# garde la force brute illimitée d'origine. Compteurs en mémoire, propres à chaque
# worker Gunicorn (voir SECURITY.md, section 4.5).
vuln_app.app.config['RATELIMIT_ENABLED'] = not int(os.getenv('vulnerable', 1))
limiter = Limiter(get_remote_address, app=vuln_app.app, storage_uri="memory://",
                  headers_enabled=True)


def rate_limit_handler(error):
    # Réponse 429 au même format que les autres erreurs de VAmPI
    # (sinon Connexion renvoie son propre format application/problem+json).
    response = jsonify({
        "status": "fail",
        "message": "Too many login attempts. Please try again later.",
    })
    response.status_code = 429
    return response


vuln_app.app.register_error_handler(429, rate_limit_handler)

def custom_problem_handler(error):
    # Custom error handler for clarity in structure
    response = jsonify({
        "status": "fail",
        "message": getattr(error, "detail", "An error occurred"),
    })
    response.status_code = error.status
    return response
vuln_app.add_error_handler(ProblemException, custom_problem_handler)

vuln_app.add_api('openapi3.yml')
