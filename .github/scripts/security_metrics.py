#!/usr/bin/env python3
"""Agrège les rapports de la CI de sécurité et produit les métriques par sévérité.

Entrée  : un dossier contenant gitleaks.json, semgrep.json et trivy.json
          (un rapport absent est signalé, sans faire échouer le script).
Sorties : metrics.json et metrics.md dans ce même dossier, et le tableau
          Markdown ajouté au résumé du workflow ($GITHUB_STEP_SUMMARY).

Correspondance des sévérités vers une échelle commune :
  - Trivy   : CRITICAL / HIGH / MEDIUM / LOW / UNKNOWN (inchangées)
  - Semgrep : ERROR -> HIGH, WARNING -> MEDIUM, INFO -> LOW
  - Gitleaks: tout secret détecté -> CRITICAL
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
SEMGREP_MAP = {"ERROR": "HIGH", "WARNING": "MEDIUM", "INFO": "LOW"}


def load(path: Path):
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as f:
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
        severity = SEMGREP_MAP.get(result["extra"].get("severity", ""), "UNKNOWN")
        counts[severity] += 1
        if severity in ("CRITICAL", "HIGH"):
            rule = result["check_id"].split(".")[-1]
            findings.append(f"`{rule}` — {result['path']}:{result['start']['line']}")
    return counts, findings


def trivy_metrics(data):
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


def main() -> int:
    reports = Path(sys.argv[1] if len(sys.argv) > 1 else "sec-reports")
    tools = [
        ("Secrets (Gitleaks)", "gitleaks.json", gitleaks_metrics),
        ("SAST (Semgrep)", "semgrep.json", semgrep_metrics),
        ("SCA (Trivy)", "trivy.json", trivy_metrics),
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
        data = load(reports / filename)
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
