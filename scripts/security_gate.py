"""Security gate : applique la politique de blocage aux rapports des outils de sécurité.

Lit les rapports JSON natifs (Gitleaks, Semgrep, Trivy), ramène chaque résultat à une
échelle commune (critical, high, medium, low, unknown), applique security/policy.yml et :
  - écrit un résumé Markdown (tableau par outil et par sévérité, décision, détail) ;
    en CI, il est ajouté au Job Summary GitHub (--resume "$GITHUB_STEP_SUMMARY") ;
  - écrit resultat.json (décision et compteurs) et security_metrics.prom (métriques
    security_findings / security_pipeline_status, exportées vers Prometheus en phase 9) ;
  - sort avec le code 1 si la politique bloque, 0 sinon.

Un rapport manquant pour un outil bloquant bloque la pipeline (fail-closed) : un outil
qui a planté ne doit pas être pris pour un outil qui n'a rien trouvé.

Utilisation :
  python scripts/security_gate.py --politique security/policy.yml --rapports reports \
      --sortie reports/gate [--resume "$GITHUB_STEP_SUMMARY"]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

SEVERITES = ("critical", "high", "medium", "low", "unknown")
ICONES = {"critical": "🟥", "high": "🟧", "medium": "🟨", "low": "🟦", "unknown": "⬜"}
DETAIL_MAX = 40  # lignes de détail par tableau, pour garder un résumé lisible


@dataclass
class Resultat:
    outil: str
    severite: str
    identifiant: str
    titre: str
    emplacement: str
    corrigeable: bool = True
    lien: str = ""


# --------------------------------------------------------------------------- lecture des rapports

def severite_normalisee(valeur: str | None) -> str:
    v = (valeur or "").strip().lower()
    return {"error": "high", "warning": "medium", "info": "low", "note": "low",
            "moderate": "medium", "negligible": "low"}.get(v, v if v in SEVERITES else "unknown")


def severite_cvss(score) -> str | None:
    """Barème GitHub pour la métadonnée security-severity (score CVSS)."""
    try:
        s = float(score)
    except (TypeError, ValueError):
        return None
    return "critical" if s >= 9 else "high" if s >= 7 else "medium" if s >= 4 else "low"


def lire_gitleaks(donnees, outil: str, conf: dict) -> list[Resultat]:
    sev = severite_normalisee(conf.get("severite", "critical"))
    return [Resultat(outil, sev, f.get("RuleID", "?"), f.get("Description", "Secret détecté"),
                     f"{f.get('File', '?')}:{f.get('StartLine', '?')} (commit {str(f.get('Commit', ''))[:7]})")
            for f in donnees or []]


def lire_semgrep(donnees, outil: str, conf: dict) -> list[Resultat]:
    res = []
    for r in donnees.get("results", []):
        extra = r.get("extra", {})
        meta = extra.get("metadata", {}) or {}
        sev = severite_cvss(meta.get("security-severity")) or severite_normalisee(extra.get("severity"))
        regle = r.get("check_id", "?").split(".")[-1]
        message = " ".join(str(extra.get("message", "")).split())
        lien = meta.get("source") or (meta.get("references") or [""])[0]
        res.append(Resultat(outil, sev, regle, message[:160],
                            f"{r.get('path', '?')}:{r.get('start', {}).get('line', '?')}", True, lien))
    return res


def lire_trivy(donnees, outil: str, conf: dict) -> list[Resultat]:
    res = []
    for cible in donnees.get("Results", []) or []:
        nom_cible = cible.get("Target", "?")
        for v in cible.get("Vulnerabilities") or []:
            correctif = v.get("FixedVersion") or ""
            titre = v.get("Title") or v.get("Description", "")[:120]
            res.append(Resultat(
                outil, severite_normalisee(v.get("Severity")), v.get("VulnerabilityID", "?"),
                f"{v.get('PkgName')} {v.get('InstalledVersion')} → {correctif or 'pas de correctif'} : {titre}"[:200],
                nom_cible, bool(correctif), v.get("PrimaryURL", "")))
        for m in cible.get("Misconfigurations") or []:
            if m.get("Status", "FAIL") != "FAIL":
                continue
            ligne = (m.get("CauseMetadata") or {}).get("StartLine")
            res.append(Resultat(outil, severite_normalisee(m.get("Severity")), m.get("ID") or m.get("AVDID", "?"),
                                m.get("Title", ""), f"{nom_cible}:{ligne}" if ligne else nom_cible,
                                True, m.get("PrimaryURL", "")))
        for s in cible.get("Secrets") or []:
            res.append(Resultat(outil, severite_normalisee(s.get("Severity")), s.get("RuleID", "?"),
                                s.get("Title", ""), f"{nom_cible}:{s.get('StartLine', '?')}"))
    return res


LECTEURS = {"gitleaks": lire_gitleaks, "semgrep": lire_semgrep, "trivy": lire_trivy}


# --------------------------------------------------------------------------- évaluation

def evaluer(politique: dict, dossier: Path) -> dict:
    seuils = politique["seuils"]
    lignes = []          # une ligne du tableau par outil (et une ligne « sans correctif »)
    bloquants, non_bloquants = [], []
    erreurs = []

    for outil, conf in politique["outils"].items():
        fichier = dossier / conf["rapport"]
        libelle = conf.get("libelle", outil)
        if not fichier.is_file():
            message = f"Rapport manquant pour {libelle} : {conf['rapport']}"
            if conf.get("bloquant", True):
                erreurs.append(message)
            lignes.append({"outil": outil, "libelle": libelle, "effet": "rapport manquant",
                           "compteurs": None, "bloquant": conf.get("bloquant", True)})
            continue
        donnees = json.loads(fichier.read_text(encoding="utf-8") or "null")
        resultats = LECTEURS[conf["format"]](donnees, outil, conf)

        if not conf.get("bloquant", True):
            non_bloquants += resultats
            lignes.append({"outil": outil, "libelle": libelle, "effet": "informatif",
                           "compteurs": compter(resultats), "bloquant": False})
            continue

        if conf.get("bloquer_sans_correctif", True):
            actifs, sans_correctif = resultats, []
        else:
            actifs = [r for r in resultats if r.corrigeable]
            sans_correctif = [r for r in resultats if not r.corrigeable]
        bloquants += actifs
        lignes.append({"outil": outil, "libelle": libelle, "effet": "bloquant",
                       "compteurs": compter(actifs), "bloquant": True})
        if sans_correctif:
            non_bloquants += sans_correctif
            lignes.append({"outil": f"{outil}-sans-correctif", "libelle": f"{libelle} — sans correctif",
                           "effet": "non bloquant (aucun correctif publié)",
                           "compteurs": compter(sans_correctif), "bloquant": False})

    total = compter(bloquants)
    regles = []
    for sev in SEVERITES:
        s = seuils.get(sev, {"action": "informer"})
        action = s.get("action", "informer")
        valeur = total[sev]
        if action == "bloquer":
            ok = valeur <= int(s.get("max", 0))
            etat = "ok" if ok else "bloque"
            seuil = f"≤ {s.get('max', 0)}"
        elif action == "avertir":
            etat = "avertissement" if valeur else "ok"
            seuil = "avertissement"
        else:
            etat, seuil = "info", "compté"
        regles.append({"severite": sev, "action": action, "seuil": seuil, "valeur": valeur, "etat": etat})

    bloque = bool(erreurs) or any(r["etat"] == "bloque" for r in regles)
    return {"bloque": bloque, "erreurs": erreurs, "lignes": lignes, "regles": regles, "total": total,
            "bloquants": bloquants, "non_bloquants": non_bloquants}


def compter(resultats: list[Resultat]) -> dict[str, int]:
    c = {s: 0 for s in SEVERITES}
    for r in resultats:
        c[r.severite] += 1
    return c


# --------------------------------------------------------------------------- sorties

def echapper(texte: str) -> str:
    return str(texte).replace("|", "\\|").replace("\n", " ").replace("<", "&lt;")


def tableau_detail(resultats: list[Resultat], libelles: dict) -> list[str]:
    ordre = {s: i for i, s in enumerate(SEVERITES)}
    resultats = sorted(resultats, key=lambda r: (ordre[r.severite], r.outil, r.identifiant))
    md = ["| Sévérité | Outil | Identifiant | Description | Emplacement |", "|---|---|---|---|---|"]
    for r in resultats[:DETAIL_MAX]:
        ident = f"[{echapper(r.identifiant)}]({r.lien})" if r.lien.startswith("http") else f"`{echapper(r.identifiant)}`"
        md.append(f"| {ICONES[r.severite]} {r.severite} | {echapper(libelles.get(r.outil, r.outil))} | {ident} "
                  f"| {echapper(r.titre)} | `{echapper(r.emplacement)}` |")
    if len(resultats) > DETAIL_MAX:
        md.append(f"\n… et {len(resultats) - DETAIL_MAX} autres : voir les rapports JSON/SARIF en artefacts.")
    return md


def resume_markdown(ev: dict, politique_chemin: str) -> str:
    sha = os.environ.get("GITHUB_SHA", "")[:7] or "local"
    ref = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME", "local")
    libelles = {l["outil"]: l["libelle"] for l in ev["lignes"]}
    md = []
    if ev["bloque"]:
        md.append("## ❌ Security gate : pipeline bloquée")
    elif any(r["etat"] == "avertissement" for r in ev["regles"]):
        md.append("## ⚠️ Security gate : pipeline autorisée, avec avertissements")
    else:
        md.append("## ✅ Security gate : pipeline autorisée")
    md.append(f"\nCommit `{sha}` · branche `{ref}` · politique `{politique_chemin}`\n")

    for e in ev["erreurs"]:
        md.append(f"> [!CAUTION]\n> {e} : l'outil a échoué, la pipeline est bloquée par précaution.\n")

    md.append("### Vulnérabilités par outil et par sévérité\n")
    md.append("| Outil | 🟥 Critical | 🟧 High | 🟨 Medium | 🟦 Low | ⬜ Unknown | Total | Effet |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---|")

    def ligne(nom, c, effet, gras=False):
        if c is None:
            return f"| {nom} | — | — | — | — | — | — | ❗ {effet} |"
        b = "**" if gras else ""
        cellules = " | ".join(f"{b}{c[s]}{b}" for s in SEVERITES)
        return f"| {b}{nom}{b} | {cellules} | {b}{sum(c.values())}{b} | {effet} |"

    for l in [l for l in ev["lignes"] if l["bloquant"]]:
        md.append(ligne(l["libelle"], l["compteurs"], "bloquant" if l["compteurs"] is not None else l["effet"]))
    md.append(ligne("Total pris en compte", ev["total"], "soumis à la politique", gras=True))
    for l in [l for l in ev["lignes"] if not l["bloquant"]]:
        md.append(ligne(f"<sub>{l['libelle']}</sub>", l["compteurs"], f"<sub>{l['effet']}</sub>"))

    md.append("\n### Décision\n")
    md.append("| Sévérité | Règle | Valeur | Résultat |")
    md.append("|---|---|---:|---|")
    etats = {"ok": "✅ conforme", "bloque": "❌ **blocage**", "avertissement": "⚠️ avertissement", "info": "ℹ️ compté"}
    for r in ev["regles"]:
        regle = {"bloquer": f"bloquer si > {r['seuil'][2:]}", "avertir": "avertir", "informer": "informer"}[r["action"]]
        md.append(f"| {ICONES[r['severite']]} {r['severite']} | {regle} | {r['valeur']} | {etats[r['etat']]} |")

    prises = [r for r in ev["bloquants"] if r.severite in ("critical", "high")]
    if prises:
        md.append("\n### Vulnérabilités Critical et High prises en compte\n")
        md += tableau_detail(prises, libelles)
    moyennes = [r for r in ev["bloquants"] if r.severite not in ("critical", "high")]
    if moyennes:
        md.append(f"\n<details><summary>Medium, Low et Unknown pris en compte ({len(moyennes)})</summary>\n")
        md += tableau_detail(moyennes, libelles)
        md.append("\n</details>")
    hors = [r for r in ev["non_bloquants"] if r.severite in ("critical", "high")]
    if hors:
        md.append(f"\n<details><summary>Critical et High non bloquants : sans correctif ou code tiers ({len(hors)})</summary>\n")
        md += tableau_detail(hors, libelles)
        md.append("\n</details>")
    md.append("\nRapports complets (JSON et SARIF) : artefacts `rapport-*` de cette exécution.")
    return "\n".join(md) + "\n"


def metriques_prometheus(ev: dict, workflow: str) -> str:
    lignes = ["# HELP security_findings Vulnérabilités prises en compte par la security gate.",
              "# TYPE security_findings gauge"]
    for l in ev["lignes"]:
        if l["bloquant"] and l["compteurs"]:
            for sev in SEVERITES:
                lignes.append(f'security_findings{{severity="{sev}",tool="{l["outil"]}"}} {l["compteurs"][sev]}')
    lignes += ["# HELP security_pipeline_status 1 = pipeline autorisée, 0 = bloquée par la politique.",
               "# TYPE security_pipeline_status gauge",
               f'security_pipeline_status{{workflow="{workflow}"}} {0 if ev["bloque"] else 1}',
               "# HELP security_pipeline_last_run_timestamp_seconds Horodatage de la dernière exécution.",
               "# TYPE security_pipeline_last_run_timestamp_seconds gauge",
               f'security_pipeline_last_run_timestamp_seconds{{workflow="{workflow}"}} {int(time.time())}']
    return "\n".join(lignes) + "\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--politique", default="security/policy.yml")
    p.add_argument("--rapports", default="reports", help="dossier des rapports téléchargés")
    p.add_argument("--sortie", default="reports/gate")
    p.add_argument("--resume", help="fichier où AJOUTER le résumé Markdown (ex. $GITHUB_STEP_SUMMARY)")
    p.add_argument("--workflow", default=os.environ.get("GITHUB_WORKFLOW", "security"))
    a = p.parse_args()

    politique = yaml.safe_load(Path(a.politique).read_text(encoding="utf-8"))
    ev = evaluer(politique, Path(a.rapports))
    md = resume_markdown(ev, a.politique)

    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "resume.md").write_text(md, encoding="utf-8")
    (sortie / "security_metrics.prom").write_text(metriques_prometheus(ev, a.workflow), encoding="utf-8")
    (sortie / "resultat.json").write_text(json.dumps({
        "bloque": ev["bloque"], "erreurs": ev["erreurs"], "regles": ev["regles"], "total": ev["total"],
        "outils": [{k: v for k, v in l.items()} for l in ev["lignes"]],
        "bloquants": [asdict(r) for r in ev["bloquants"]],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.resume:
        with open(a.resume, "a", encoding="utf-8") as f:
            f.write(md)

    # Affichage console + annotations GitHub (visibles en tête de l'exécution).
    for l in ev["lignes"]:
        c = l["compteurs"]
        detail = "rapport manquant" if c is None else " ".join(f"{s}={c[s]}" for s in SEVERITES)
        print(f"{l['libelle']:<45} {detail}  [{l['effet']}]")
    gh = os.environ.get("GITHUB_ACTIONS") == "true"
    for r in ev["regles"]:
        if r["etat"] == "bloque":
            msg = f"{r['valeur']} vulnérabilité(s) {r['severite']} (règle : {r['seuil']})"
            print(f"::error title=Security gate::{msg}" if gh else f"BLOCAGE : {msg}")
        elif r["etat"] == "avertissement":
            msg = f"{r['valeur']} vulnérabilité(s) {r['severite']} : à corriger"
            print(f"::warning title=Security gate::{msg}" if gh else f"AVERTISSEMENT : {msg}")
    for e in ev["erreurs"]:
        print(f"::error title=Security gate::{e}" if gh else f"ERREUR : {e}")
    print("Décision :", "BLOQUÉE" if ev["bloque"] else "AUTORISÉE")
    return 1 if ev["bloque"] else 0


if __name__ == "__main__":
    sys.exit(main())
