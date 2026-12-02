# Documentation Technique

> **VAmPI (Vulnerable API)** est une application volontairement vulnérable, développée en Python avec Flask. Elle sert principalement à **apprendre, tester et démontrer les vulnérabilités de sécurité des API REST**.
> 

## **1. VAmPI concrétement**

VAmPI simule une véritable API REST permettant de gérer des utilisateurs et des livres.

Elle propose notamment :

- La création de comptes utilisateurs.
- L'authentification avec identifiant et mot de passe.
- La génération de jetons JWT.
- La consultation et la modification des profils.
- La création et la consultation de livres.
- La gestion de données privées associées aux livres.

L'application fonctionne avec **Python, Flask** et une base de données **SQLite**.

## **2. Pourquoi est-elle volontairement vulnérable ?**

VAmPI contient des failles de sécurité inspirées de l'OWASP API Security Top 10.

Voici quelques exemples :

| Vulnérabilité | Explication |
| --- | --- |
| SQL Injection | Possibilité de manipuler des requêtes SQL. |
| BOLA | Accès possible à des ressources appartenant à d'autres utilisateurs. |
| Mass Assignment | Modification non autorisée de certains attributs. |
| JWT Weak Secret | Contournement possible de l'authentification. |
| Excessive Data Exposure | Exposition excessive d'informations sensibles. |
| RegexDOS | Exploitation de certaines expressions régulières pour provoquer un déni de service. |
| Lack of Rate Limiting | Absence de limitation du nombre de requêtes. |

L'intérêt est de disposer d'une application sur laquelle on peut effectuer des tests de sécurité dans un environnement contrôlé.

## **4. Pourquoi ne pas utiliser directement une application sécurisée ?**

Parce que VAmPI permet de vérifier que nos outils DevSecOps détectent réellement des problèmes.

Par exemple :

- **Gitleaks** doit détecter les secrets exposés.
- **Semgrep** peut identifier des pratiques de programmation dangereuses.
- **Trivy** doit analyser les vulnérabilités des dépendances et des images.
- **Hadolint** doit contrôler les bonnes pratiques Docker.

Nous pouvons ainsi observer les résultats avant et après nos ajustements.

VAmPI possède également un paramètre `vulnerable` permettant de distinguer un environnement vulnérable (`1`) d'un environnement sécurisé (`0`).

## **5. Conclusion: Notre mission**

Imaginons que VAmPI est une voiture volontairement conçue avec plusieurs défauts de sécurité.

Notre travail SafeOps consiste à mettre en place :

- Un contrôle qualité avant chaque modification.
- Des inspections automatiques.
- Des règles empêchant l'intégration de code non validé.
- Un emballage sécurisé (Docker).
- Une chaîne de livraison contrôlée et vérifiable.

**En résumé : VAmPI est le terrain d'expérimentation ; SafeOps est l'ensemble des mécanismes DevSecOps que l'on construit pour contrôler, sécuriser et livrer cette application.**
