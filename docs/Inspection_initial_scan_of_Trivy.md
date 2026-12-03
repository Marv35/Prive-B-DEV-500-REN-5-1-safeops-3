
## Ce qui a été fait
 
1. **Installation de Trivy** (voir ci-dessous).
2. **Scan avec Trivy** (vulnérabilités, secrets, misconfigurations) en format table.
3. **Rapport enregistré** dans `reports/trivy-202X-XX-XX_XXXX.txt`.
## Installation des outils
 
### Trivy (Debian/Ubuntu, via le dépôt officiel Aqua)
 
```sh
# 1) Outils de base : wget (téléchargement) et gnupg (gestion des clés)
sudo apt-get install -y wget gnupg
 
# 2) Récupérer la clé publique d'Aqua et la convertir au format attendu par apt
wget -qO - https://aquasecurity.github.io/trivy-repo/deb/public.key | gpg --dearmor | sudo tee /usr/share/keyrings/trivy.gpg >/dev/null
 
# 3) Déclarer le dépôt, restreint à cette clé de signature
echo "deb [signed-by=/usr/share/keyrings/trivy.gpg] https://aquasecurity.github.io/trivy-repo/deb generic main" | sudo tee /etc/apt/sources.list.d/trivy.list
 
# 4) Mettre à jour la liste des paquets puis installer
sudo apt-get update && sudo apt-get install -y trivy
 
# 5) Vérifier
trivy --version
```
 
Pourquoi ces étapes : Trivy n'est pas dans les dépôts par défaut. On ajoute donc le dépôt d'Aqua, et la clé permet à `apt` de vérifier la signature des paquets (intégrité de ce qu'on installe).
 
Alternative sans installation : `docker run --rm -v "<dossier>:/src:ro" aquasec/trivy:latest fs /src`. Non retenue ici, car Trivy sera relancé à chaque jalon.
 
## Commandes

```sh
# Scan, depuis le dépôt de l'équipe
mkdir -p reports
trivy fs --scanners vuln,secret,misconfig --format table \
  --output "reports/trivy-$(date +%Y-%m-%d_%H%M).txt" \
  .
```

- `fs` : scan d'un dossier (code source, pas une appli qui tourne)
- `--scanners vuln,secret,misconfig` : CVE des dépendances, secrets exposés, mauvaises configurations
- `--format table` : format exigé par le sujet
- `--output` : écrit le rapport dans un fichier horodaté

## Problème rencontré

Un premier rapport était vide (cellules `-`, « not scanned ») : Trivy pointait sur le dépôt de l'équipe, qui ne contient pas encore le code. Il fallait lui donner le chemin du clone VAmPI, entre guillemets à cause de l'espace dans `Bachelor EPITECH`.

## Résultats (baseline)

| Cible | Vulnérabilités | Secrets | Misconfigurations |
| --- | --- | --- | --- |
| `requirements.txt` | 15 | - | - |
| `Dockerfile` | - | - | 3 |
| `openapi_specs/openapi3.yml` | - | 1 | - |

Vulnérabilités des dépendances : 1 CRITICAL, 6 HIGH, 6 MEDIUM, 2 LOW.

Ce rapport sert de point de comparaison « avant » pour les scans des jalons suivants.

## Limites

- Trivy lit `requirements.txt` sans environnement Python installé (avertissement `site-packages not found`) : il se base sur les versions déclarées.
- Les failles volontaires de VAmPI (SQLi, BOLA, etc.) sont des défauts de code, non détectés par Trivy. Elles relèvent du SAST (jalon CI).
- Le secret de `openapi3.yml` reste à qualifier (vrai ou faux positif) au jalon *Contribution*.