# CD de sécurité : `.github/workflows/sec_cd.yml`

## 1. À retenir

La CD prend le code validé par la CI, en fait une image Docker, la publie sur GHCR (le registre d'images de GitHub), puis prouve que cette image est sûre et vient bien de ce dépôt. Elle ne déploie rien.

Elle compte **4 jobs, exécutés dans l'ordre**. Si l'un échoue, les suivants ne démarrent pas.

```text
Security CI verte sur main
        │
        ▼
1/4 build-push   →  construit l'image et la publie sur GHCR
        ▼
2/4 scan-image   →  cherche les vulnérabilités, bloque si CRITICAL/HIGH corrigeable
        ▼
3/4 sign-attest  →  signe l'image et y attache 3 attestations
        ▼
4/4 verify       →  contrôle la signature et les attestations
```

| Mot | Sens |
| :--- | :--- |
| **Digest** | Empreinte unique de l'image (`@sha256:...`). Un tag peut changer d'image, pas un digest. |
| **SBOM** | Liste de tous les composants présents dans l'image. |
| **Provenance** | Description du build : dépôt, commit et étapes d'origine de l'image. |
| **Attestation** | Document signé, attaché à l'image dans GHCR. |

## 2. Quand la CD se lance

- **Automatiquement**, quand `Security CI` réussit après un push sur `main`. Si la CI échoue, tous les jobs sont ignorés (*skipped*).
- **À la main**, avec le bouton *Run workflow*, sans condition sur la CI.
- **Jamais sur une PR** : seule la CI s'exécute.

Le nom dans `workflows: ["Security CI"]` doit être identique au `name:` de [sec_ci.yml](../../.github/workflows/sec_ci.yml), sinon la CD ne se lance jamais seule.

## 3. Ce que fait chaque job

### Job 1/4 : `build-push`, construire et publier

1. Récupère le commit exact validé par la CI et vérifie que c'est le bon.
2. Construit l'image avec Docker Buildx, qui enregistre aussi la provenance.
3. Publie l'image sur GHCR avec le tag `sha-<commit>`, plus `latest` sur `main`.
4. Transmet le digest de l'image aux jobs suivants.

**Pourquoi :** sans ce contrôle, un commit arrivé entre-temps pourrait être publié sans avoir été testé.

### Job 2/4 : `scan-image`, chercher les vulnérabilités

1. Scanne l'image publiée avec Trivy et écrit les rapports (JSON, tableau, format Cosign).
2. Génère le SBOM au format CycloneDX.
3. Publie les rapports en artefacts du run, gardés 7 jours (limite du dépôt Epitech).
4. **Bloque la CD** si une vulnérabilité CRITICAL ou HIGH a un correctif disponible.

**Pourquoi dans cet ordre :** les rapports sont publiés avant le blocage, pour pouvoir lire ce qui a échoué.

### Job 3/4 : `sign-attest`, signer et attester

1. Signe l'image avec Cosign, **sans clé à stocker** : GitHub fournit une identité temporaire (OIDC).
2. Attache 3 attestations signées :

   | Type Cosign | Contenu |
   | :--- | :--- |
   | `cyclonedx` | Le SBOM |
   | `vuln` | Le rapport de scan Trivy |
   | `slsaprovenance1` | La provenance du build |

3. **Bloque la CD** si la provenance est vide.

**Pourquoi ce contrôle :** Cosign signe un contenu vide (`{}`) sans erreur si le format ou le type ne correspond pas. La provenance se lit sous `.Provenance.SLSA`, et le type dépend de sa version : `slsaprovenance1` pour la v1, `slsaprovenance` pour la v0.2.

### Job 4/4 : `verify`, contrôler le résultat

1. Vérifie la signature de l'image.
2. Vérifie chacune des 3 attestations, dans une étape séparée pour voir laquelle échoue.
3. Contrôle que la provenance signée n'est pas vide.
4. Publie le résumé du run : commit, digest, tags et artefacts.

**Pourquoi un job à part :** il n'a que des droits de lecture et n'accepte que l'identité de ce workflow, dans ce dépôt. Une image signée par un autre workflow est refusée.

## 4. Sécurité du workflow

- **Droits minimaux :** aucun par défaut (`permissions: {}`), puis chaque job reçoit seulement les siens.

  | Job | Permissions |
  | :--- | :--- |
  | `build-push` | `contents: read`, `packages: write` |
  | `scan-image` | `contents: read`, `packages: read` |
  | `sign-attest` | `packages: write`, `id-token: write` |
  | `verify` | `packages: read` |

- **Aucun secret stocké :** jeton GitHub temporaire et signature sans clé.
- **Versions figées :** actions épinglées par SHA, Trivy à la même version que dans la CI.
- **Digest partout :** scan, signature et vérification portent sur la même image, jamais sur un tag.

## 5. Vérifier une image

Il faut `cosign`, `jq` et, si le paquet est privé, un `docker login ghcr.io`. Le digest est dans le résumé du run ou dans l'onglet *Packages*.

```sh
IMAGE_REF="ghcr.io/epitechbachelorpromo2027/b-dev-500-ren-5-1-safeops-3@sha256:<DIGEST>"
IDENTITY='^https://github\.com/EpitechBachelorPromo2027/B-DEV-500-REN-5-1-safeops-3/\.github/workflows/sec_cd\.yml@refs/heads/.+$'
ISSUER="https://token.actions.githubusercontent.com"

# Signature
cosign verify "$IMAGE_REF" \
  --certificate-identity-regexp="$IDENTITY" \
  --certificate-oidc-issuer="$ISSUER"

# Attestations : une par type, enregistrée dans <type>.json
for TYPE in cyclonedx vuln slsaprovenance1; do
  cosign verify-attestation "$IMAGE_REF" --type "$TYPE" \
    --certificate-identity-regexp="$IDENTITY" \
    --certificate-oidc-issuer="$ISSUER" > "$TYPE.json" || echo "ÉCHEC : $TYPE"
done

# Contenu d'une attestation (ici la provenance)
jq -r '.payload | @base64d | fromjson | .predicate' slsaprovenance1.json
```

## 6. Limites

- Les CVE sans correctif ne bloquent pas. Celles de [.trivyignore](../../.trivyignore) disparaissent aussi des rapports et doivent être justifiées dans [SECURITY.md](../../SECURITY.md).
- Le scan est un instantané : une CVE publiée après le run n'y figure pas.
- La CD dépend de Sigstore. Seule l'attestation de provenance est retentée (3 fois) ; pour les autres opérations, relancer le run.
- Le tag `latest` est posé dès le job 1 : il peut désigner une image refusée ensuite. Seul un digest vérifié est fiable.
