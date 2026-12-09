import os
import connexion
from flask import jsonify
from flask_sqlalchemy import SQLAlchemy
from connexion.exceptions import ProblemException

vuln_app = connexion.App(__name__, specification_dir='./openapi_specs')

SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(vuln_app.app.root_path, 'database/database.db')
vuln_app.app.config['SQLALCHEMY_DATABASE_URI'] = SQLALCHEMY_DATABASE_URI
vuln_app.app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Clé de signature des JWT.
# - vulnerable=1 (instance de démonstration) : clé d'origine de VAmPI, faible et
#   connue de tous, conservée volontairement pour montrer la falsification de jetons.
# - vulnerable=0 (instance sécurisée) : clé fournie par la variable d'environnement
#   JWT_SECRET_KEY, au moins 32 caractères. Sans elle, l'application refuse de démarrer
#   plutôt que de se rabattre sur une clé faible.
# La variable est lue ici et non depuis app.py : importer app.py depuis config.py
# provoquerait une importation circulaire.
_JWT_MIN_LENGTH = 32
if int(os.getenv('vulnerable', 1)):
    vuln_app.app.config['SECRET_KEY'] = 'random'  # nosemgrep: avoid_hardcoded_config_SECRET_KEY -- instance volontairement vulnérable (vulnerable=1)
else:
    _jwt_secret = os.getenv('JWT_SECRET_KEY', '')
    if len(_jwt_secret) < _JWT_MIN_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET_KEY must be set to at least {_JWT_MIN_LENGTH} characters when vulnerable=0 "
            "(generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\")"
        )
    vuln_app.app.config['SECRET_KEY'] = _jwt_secret
# start the db
db = SQLAlchemy(vuln_app.app)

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
