#!/usr/bin/env python3
"""Agrège les rapports de la CI de sécurité et produit les métriques par sévérité.

Entrée  : un dossier contenant les rapports JSON du run :
          - gitleaks.json, semgrep.json (jobs de sec_ci.yml) ;
          - trivy-repo-<horodatage>.json et trivy-image-<horodatage>.json
            (workflow réutilisable trivy_scan.yml, issue #9).
          Un rapport absent est signalé, sans faire échouer le script.
Sorties : metrics.json et metrics.md dans ce même dossier, et le tableau
          Markdown ajouté au résumé du workflow ($GITHUB_STEP_SUMMARY).

Correspondance des sévérités vers une échelle commune :
  - Trivy   : CRITICAL / HIGH / MEDIUM / LOW / UNKNOWN (inchangées)
  - Semgrep : ERROR -> HIGH, WARNING -> MEDIUM, INFO -> LOW
              (les règles récentes déjà en CRITICAL/HIGH/MEDIUM/LOW sont conservées)
  - Gitleaks: tout secret détecté -> CRITICAL
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
SEMGREP_MAP = {"ERROR": "HIGH", "WARNING": "MEDIUM", "INFO": "LOW"}


def load(reports: Path, pattern: str):
    """Charge le rapport correspondant au motif (le plus récent s'il y en a plusieurs)."""
    matches = sorted(reports.glob(pattern))
    if not matches:
        return None
    with matches[-1].open(encoding="utf-8") as f:
        return json.load(f)


def gitleaks_metrics(data):
    counts = Counter()
    findings = []
    for item in data or []:
        counts["CRITICAL"] += 1
        findings.append(
            f"`{item.get('RuleID')}` — {item.get('File')}:{item.get('StartLine')}"
        )
    return counts, findings


def semgrep_metrics(data):
    counts = Counter()
    findings = []
    for result in (data or {}).get("results", []):
        raw = result["extra"].get("severity", "")
        # Anciennes règles : ERROR/WARNING/INFO ; règles récentes : déjà CRITICAL/HIGH/...
        severity = raw if raw in SEVERITIES else SEMGREP_MAP.get(raw, "UNKNOWN")
        counts[severity] += 1
        if severity in ("CRITICAL", "HIGH"):
            rule = result["check_id"].split(".")[-1]
            findings.append(f"`{rule}` — {result['path']}:{result['start']['line']}")
    return counts, findings


def trivy_vuln_metrics(data):
    counts = Counter()
    findings = []
    for target in (data or {}).get("Results", []):
        for vuln in target.get("Vulnerabilities") or []:
            severity = vuln.get("Severity", "UNKNOWN")
            counts[severity] += 1
            if severity in ("CRITICAL", "HIGH"):
                fixed = vuln.get("FixedVersion") or "aucun correctif"
                findings.append(
                    f"`{vuln['VulnerabilityID']}` ({severity}) — "
                    f"{vuln['PkgName']} {vuln['InstalledVersion']} → {fixed}"
                )
    return counts, findings


def trivy_secret_metrics(data):
    counts = Counter()
    findings = []
    for target in (data or {}).get("Results", []):
        for secret in target.get("Secrets") or []:
            severity = secret.get("Severity", "UNKNOWN")
            counts[severity] += 1
            findings.append(f"`{secret.get('RuleID')}` ({severity}) — "
                            f"{target.get('Target')}:{secret.get('StartLine')}")
    return counts, findings


def trivy_misconfig_metrics(data):
    counts = Counter()
    findings = []
    for target in (data or {}).get("Results", []):
        for misconf in target.get("Misconfigurations") or []:
            if misconf.get("Status") == "PASS":
                continue
            severity = misconf.get("Severity", "UNKNOWN")
            counts[severity] += 1
            if severity in ("CRITICAL", "HIGH"):
                findings.append(f"`{misconf.get('ID')}` ({severity}) — "
                                f"{target.get('Target')} : {misconf.get('Title')}")
    return counts, findings


def trivy_image_metrics(data):
    counts, findings = trivy_vuln_metrics(data)
    secret_counts, secret_findings = trivy_secret_metrics(data)
    counts.update(secret_counts)
    return counts, findings + secret_findings


def main() -> int:
    reports = Path(sys.argv[1] if len(sys.argv) > 1 else "sec-reports")
    tools = [
        ("Secrets — historique Git (Gitleaks)", "gitleaks.json", gitleaks_metrics),
        ("Secrets — fichiers actuels (Trivy)", "trivy-repo-*.json", trivy_secret_metrics),
        ("SAST — code source (Semgrep)", "semgrep.json", semgrep_metrics),
        ("SCA — dépendances (Trivy)", "trivy-repo-*.json", trivy_vuln_metrics),
        ("Configuration — Dockerfile (Trivy)", "trivy-repo-*.json", trivy_misconfig_metrics),
        ("Image Docker (Trivy)", "trivy-image-*.json", trivy_image_metrics),
    ]

    metrics = {}
    totals = Counter()
    lines = [
        "## Métriques de sécurité",
        "",
        "| Analyse | CRITICAL | HIGH | MEDIUM | LOW | UNKNOWN | Total |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    details = []

    for label, filename, parser in tools:
        data = load(reports, filename)
        if data is None:
            metrics[label] = None
            lines.append(f"| {label} | — | — | — | — | — | rapport absent |")
            continue
        counts, findings = parser(data)
        metrics[label] = {s: counts.get(s, 0) for s in SEVERITIES}
        totals.update(counts)
        row = " | ".join(str(counts.get(s, 0)) for s in SEVERITIES)
        lines.append(f"| {label} | {row} | {sum(counts.values())} |")
        if findings:
            details.append(f"<details><summary>{label} — {len(findings)} résultat(s) "
                           "prioritaire(s)</summary>\n")
            details.extend(f"- {finding}" for finding in findings)
            details.append("\n</details>\n")

    row = " | ".join(f"**{totals.get(s, 0)}**" for s in SEVERITIES)
    lines.append(f"| **Total** | {row} | **{sum(totals.values())}** |")
    lines.append("")
    lines.append("Échelle commune : Semgrep ERROR → HIGH, WARNING → MEDIUM, "
                 "INFO → LOW ; tout secret Gitleaks → CRITICAL.")
    lines.append("")
    lines.extend(details)
    markdown = "\n".join(lines) + "\n"

    metrics["total"] = {s: totals.get(s, 0) for s in SEVERITIES}
    (reports / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n",
                                          encoding="utf-8")
    (reports / "metrics.md").write_text(markdown, encoding="utf-8")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(markdown)
    print(markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
