from config import vuln_app
import os

'''
 Decide if you want to server a vulnerable version or not!
 DO NOTE: some functionalities will still be vulnerable even if the value is set to 0
          as it is a matter of bad practice. Such an example is the debug endpoint.
'''
vuln = int(os.getenv('vulnerable', 1))
# vuln=1
# token alive for how many seconds?
alive = int(os.getenv('tokentimetolive', 60))


# Lancement direct (python app.py), hors Docker : l'image Docker utilise Gunicorn,
# qui n'exécute jamais ce bloc.
if __name__ == '__main__':
    if vuln:  # Debug mode (Werkzeug interactive debugger) exposed on every network interface
        vuln_app.run(host='0.0.0.0', port=5000, debug=True)  # nosemgrep: web-app-run-debug-enabled, web-app-run-all-interfaces -- instance volontairement vulnérable (vulnerable=1)
    else:
        # Instance sécurisée : débogueur désactivé par défaut (activable explicitement avec
        # FLASK_DEBUG=1 pour le développement) et écoute sur la boucle locale uniquement
        # (FLASK_RUN_HOST pour la changer).
        debug_mode = os.getenv('FLASK_DEBUG', '0') == '1'
        host = os.getenv('FLASK_RUN_HOST', '127.0.0.1')
        vuln_app.run(host=host, port=5000, debug=debug_mode)
