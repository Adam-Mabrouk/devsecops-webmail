"""Security gate : applique la politique de blocage aux rapports des outils de sécurité.

Lit les rapports JSON natifs (Gitleaks, Semgrep, Trivy), ramène chaque résultat à une
échelle commune (critical, high, medium, low, unknown), retire les risques formellement
acceptés (security/exceptions.yml), applique security/policy.yml et :
  - écrit un résumé Markdown (tableau par outil et par sévérité, décision, exceptions,
    détail) ; en CI, il est ajouté au Job Summary (--resume "$GITHUB_STEP_SUMMARY") ;
  - écrit resultat.json (décision et compteurs) et security_metrics.prom (métriques
    security_findings / security_pipeline_status, exportées vers Prometheus en phase 9) ;
  - sort avec le code 1 si la politique bloque, 0 sinon.

Principes (fail-closed) :
  - un rapport manquant pour un outil bloquant bloque : un outil en panne n'est pas un
    outil qui n'a rien trouvé ;
  - une exception expirée, trop longue pour la sévérité, mal formée ou portant sur un
    outil interdit (secrets) n'est pas appliquée : le résultat redevient bloquant.

Utilisation :
  python scripts/security_gate.py --politique security/policy.yml --rapports reports \
      --sortie reports/gate [--resume "$GITHUB_STEP_SUMMARY"]
  python scripts/security_gate.py --rapports reports --proposer-exceptions
      # affiche un squelette YAML pour les Critical/High bloquants non couverts
Variable GATE_DATE=AAAA-MM-JJ : date de référence (tests d'expiration), défaut aujourd'hui.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import yaml

SEVERITES = ("critical", "high", "medium", "low", "unknown")
ICONES = {"critical": "🟥", "high": "🟧", "medium": "🟨", "low": "🟦", "unknown": "⬜"}
DETAIL_MAX = 40  # lignes de détail par tableau, pour garder un résumé lisible
CHAMPS_EXCEPTION = ("ids", "justification", "accepte_par", "date", "expiration")


@dataclass
class Resultat:
    outil: str
    severite: str
    identifiant: str
    titre: str
    emplacement: str
    corrigeable: bool = True
    lien: str = ""
    composant: str = ""
    exception: str = ""      # référence de l'exception appliquée ou refusée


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
                     f"{f.get('File', '?')}:{f.get('StartLine', '?')} (commit {str(f.get('Commit', ''))[:7]})",
                     composant=f.get("File", ""))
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
                            f"{r.get('path', '?')}:{r.get('start', {}).get('line', '?')}", True, lien,
                            composant=r.get("path", "")))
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
                nom_cible, bool(correctif), v.get("PrimaryURL", ""), composant=v.get("PkgName", "")))
        for m in cible.get("Misconfigurations") or []:
            if m.get("Status", "FAIL") != "FAIL":
                continue
            ligne = (m.get("CauseMetadata") or {}).get("StartLine")
            res.append(Resultat(outil, severite_normalisee(m.get("Severity")), m.get("ID") or m.get("AVDID", "?"),
                                m.get("Title", ""), f"{nom_cible}:{ligne}" if ligne else nom_cible,
                                True, m.get("PrimaryURL", ""), composant=nom_cible))
        for s in cible.get("Secrets") or []:
            res.append(Resultat(outil, severite_normalisee(s.get("Severity")), s.get("RuleID", "?"),
                                s.get("Title", ""), f"{nom_cible}:{s.get('StartLine', '?')}", composant=nom_cible))
    return res


def lire_zap(donnees, outil: str, conf: dict) -> list[Resultat]:
    """Rapport ZAP « traditional-json » : un résultat par type d'alerte et par site.

    riskcode 3/2/1/0 = High/Medium/Low/Informational ; Informational est classé
    « unknown » (compté, jamais bloquant). Les alertes de confiance « False Positive »
    (confidence 0, marquées dans ZAP) sont ignorées.
    """
    risques = {"3": "high", "2": "medium", "1": "low", "0": "unknown"}
    res = []
    for site in donnees.get("site", []) or []:
        for a in site.get("alerts", []) or []:
            if str(a.get("confidence")) == "0":
                continue
            instances = a.get("instances") or []
            premiere = instances[0] if instances else {}
            emplacement = f"{premiere.get('method', '')} {premiere.get('uri', site.get('@name', '?'))}".strip()
            nb = int(a.get("count") or len(instances) or 1)
            if nb > 1:
                emplacement += f" (+{nb - 1})"
            cwe = a.get("cweid")
            lien = f"https://www.zaproxy.org/docs/alerts/{a.get('pluginid')}/" if a.get("pluginid") else ""
            res.append(Resultat(outil, risques.get(str(a.get("riskcode")), "unknown"),
                                str(a.get("alertRef") or a.get("pluginid", "?")),
                                f"{a.get('name') or a.get('alert')}" + (f" (CWE-{cwe})" if cwe and str(cwe) not in ("-1", "0") else ""),
                                emplacement, True, lien, composant=site.get("@name", "")))
    return res


LECTEURS = {"gitleaks": lire_gitleaks, "semgrep": lire_semgrep, "trivy": lire_trivy, "zap": lire_zap}


# --------------------------------------------------------------------------- exceptions

def en_date(valeur) -> date:
    return valeur if isinstance(valeur, date) else date.fromisoformat(str(valeur))


def charger_exceptions(chemin: Path | None, erreurs: list[str]) -> list[dict]:
    """Lit et valide security/exceptions.yml. Une entrée invalide est ignorée ET bloque."""
    if chemin is None or not chemin.is_file():
        return []
    contenu = yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}
    exceptions = []
    for i, e in enumerate(contenu.get("exceptions") or [], start=1):
        ref = e.get("reference") or f"exception n°{i}"
        manquants = [c for c in CHAMPS_EXCEPTION if not e.get(c)]
        try:
            debut, fin = en_date(e.get("date")), en_date(e.get("expiration"))
        except (TypeError, ValueError):
            debut = fin = None
            manquants.append("date ou expiration au format AAAA-MM-JJ")
        if manquants:
            erreurs.append(f"Exception invalide « {ref} » ({chemin}) : champ(s) manquant(s) {', '.join(manquants)}")
            continue
        ids = e["ids"] if isinstance(e["ids"], list) else [e["ids"]]
        exceptions.append({**e, "reference": ref, "ids": set(map(str, ids)), "debut": debut, "fin": fin,
                           "outils": set(e.get("outils") or []), "composants": set(e.get("composants") or []),
                           "couverts": 0, "refus": defaultdict(int)})
    return exceptions


def chercher_exception(r: Resultat, exceptions: list[dict]) -> dict | None:
    for e in exceptions:
        if (r.identifiant in e["ids"] and (not e["outils"] or r.outil in e["outils"])
                and (not e["composants"] or r.composant in e["composants"])):
            return e
    return None


def appliquer_exceptions(resultats: list[Resultat], exceptions: list[dict], regles: dict,
                         aujourd_hui: date) -> tuple[list[Resultat], list[Resultat]]:
    """Sépare les résultats en (bloquants, acceptés). Toute exception non valable est refusée."""
    interdits = set(regles.get("outils_sans_exception") or [])
    durees = regles.get("duree_max_jours") or {}
    bloquants, acceptes = [], []
    for r in resultats:
        e = chercher_exception(r, exceptions)
        if e is None:
            bloquants.append(r)
            continue
        r.exception = e["reference"]
        if r.outil in interdits:
            motif = "outil sans exception possible"
        elif e["fin"] < aujourd_hui:
            motif = "expirée"
        elif r.severite in durees and (e["fin"] - e["debut"]).days > int(durees[r.severite]):
            motif = f"durée > {durees[r.severite]} j pour {r.severite}"
        else:
            e["couverts"] += 1
            acceptes.append(r)
            continue
        e["refus"][motif] += 1
        bloquants.append(r)
    return bloquants, acceptes


# --------------------------------------------------------------------------- évaluation

def evaluer(politique: dict, dossier: Path, chemin_exceptions: Path | None, aujourd_hui: date,
            profil: str | None = None) -> dict:
    # Un profil choisit les outils évalués et peut remplacer les seuils globaux
    # (ex. « dast » : ZAP seul, High bloquant dès 1).
    conf_profil = (politique.get("profils") or {}).get(profil or "", {}) if profil else {}
    if profil and not conf_profil:
        sys.exit(f"Profil inconnu dans la politique : {profil}")
    seuils = {**politique["seuils"], **(conf_profil.get("seuils") or {})}
    outils_profil = conf_profil.get("outils")
    regles_exc = politique.get("exceptions") or {}
    lignes = []          # une ligne du tableau par outil
    bloquants, acceptes, non_bloquants = [], [], []
    erreurs: list[str] = []
    exceptions = charger_exceptions(chemin_exceptions, erreurs)
    if outils_profil is not None:
        # Une exception limitée à des outils hors du profil ne concerne pas cette
        # évaluation (sinon elle serait déclarée à tort « inutilisée »).
        exceptions = [e for e in exceptions
                      if not e.get("outils") or set(e["outils"]) & set(outils_profil)]

    for outil, conf in politique["outils"].items():
        if outils_profil is not None and outil not in outils_profil:
            continue
        fichier = dossier / conf["rapport"]
        libelle = conf.get("libelle", outil)
        if not fichier.is_file():
            if conf.get("bloquant", True):
                erreurs.append(f"Rapport manquant pour {libelle} : {conf['rapport']}")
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

        actifs, couverts = appliquer_exceptions(resultats, exceptions, regles_exc, aujourd_hui)
        bloquants += actifs
        acceptes += couverts
        lignes.append({"outil": outil, "libelle": libelle, "effet": "bloquant",
                       "compteurs": compter(actifs), "bloquant": True})

    if acceptes:
        lignes.append({"outil": "exceptions", "libelle": "Risques acceptés (security/exceptions.yml)",
                       "effet": "accepté, avec expiration", "compteurs": compter(acceptes), "bloquant": False})

    total = compter(bloquants)
    regles = []
    for sev in SEVERITES:
        s = seuils.get(sev, {"action": "informer"})
        action = s.get("action", "informer")
        valeur = total[sev]
        if action == "bloquer":
            etat = "ok" if valeur <= int(s.get("max", 0)) else "bloque"
            seuil = f"≤ {s.get('max', 0)}"
        elif action == "avertir":
            etat, seuil = ("avertissement" if valeur else "ok"), "avertissement"
        else:
            etat, seuil = "info", "compté"
        regles.append({"severite": sev, "action": action, "seuil": seuil, "valeur": valeur, "etat": etat})

    # État de chaque exception, pour le résumé (et pour faire le ménage).
    alerte_jours = int(regles_exc.get("alerte_avant_expiration_jours", 14))
    etat_exceptions = []
    for e in exceptions:
        restant = (e["fin"] - aujourd_hui).days
        if e["refus"]:
            etat = "refusée : " + ", ".join(f"{m} ({n})" for m, n in e["refus"].items())
        elif not e["couverts"]:
            etat = "inutilisée (à retirer)" if restant >= 0 else "expirée, inutilisée (à retirer)"
        elif restant <= alerte_jours:
            etat = f"active, expire dans {restant} j"
        else:
            etat = "active"
        etat_exceptions.append({"reference": e["reference"], "ids": sorted(e["ids"]), "accepte_par": e["accepte_par"],
                                "expiration": e["fin"].isoformat(), "jours_restants": restant,
                                "couverts": e["couverts"], "refus": dict(e["refus"]), "etat": etat})

    bloque = bool(erreurs) or any(r["etat"] == "bloque" for r in regles)
    return {"bloque": bloque, "erreurs": erreurs, "lignes": lignes, "regles": regles, "total": total,
            "bloquants": bloquants, "acceptes": acceptes, "non_bloquants": non_bloquants,
            "exceptions": etat_exceptions, "alerte_jours": alerte_jours, "profil": profil}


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
        if r.exception:
            ident += f"<br><sub>exception « {echapper(r.exception)} » refusée</sub>"
        md.append(f"| {ICONES[r.severite]} {r.severite} | {echapper(libelles.get(r.outil, r.outil))} | {ident} "
                  f"| {echapper(r.titre)} | `{echapper(r.emplacement)}` |")
    if len(resultats) > DETAIL_MAX:
        md.append(f"\n… et {len(resultats) - DETAIL_MAX} autres : voir les rapports JSON/SARIF en artefacts.")
    return md


def resume_markdown(ev: dict, politique_chemin: str) -> str:
    # GATE_COMMIT : commit réellement analysé, si différent de GITHUB_SHA (deploy-dast.yml
    # déploie la tête de la PR, alors que GITHUB_SHA désigne le commit de fusion temporaire).
    sha = (os.environ.get("GATE_COMMIT") or os.environ.get("GITHUB_SHA", ""))[:7] or "local"
    ref = os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME", "local")
    libelles = {l["outil"]: l["libelle"] for l in ev["lignes"]}
    nom = f"Security gate ({ev['profil']})" if ev.get("profil") else "Security gate"
    md = []
    if ev["bloque"]:
        md.append(f"## ❌ {nom} : pipeline bloquée")
    elif any(r["etat"] == "avertissement" for r in ev["regles"]):
        md.append(f"## ⚠️ {nom} : pipeline autorisée, avec avertissements")
    else:
        md.append(f"## ✅ {nom} : pipeline autorisée")
    md.append(f"\nCommit `{sha}` · branche `{ref}` · politique `{politique_chemin}`\n")

    for e in ev["erreurs"]:
        md.append(f"> [!CAUTION]\n> {e} : la pipeline est bloquée par précaution.\n")

    md.append("### Vulnérabilités par outil et par sévérité\n")
    md.append("| Outil | 🟥 Critical | 🟧 High | 🟨 Medium | 🟦 Low | ⬜ Unknown / Info | Total | Effet |")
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
        regle = {"bloquer": f"bloquer si > {r['seuil'][2:]}", "avertir": "avertir", "informer": "accepter (compter)"}[r["action"]]
        md.append(f"| {ICONES[r['severite']]} {r['severite']} | {regle} | {r['valeur']} | {etats[r['etat']]} |")

    prises = [r for r in ev["bloquants"] if r.severite in ("critical", "high")]
    if prises:
        md.append("\n### Vulnérabilités Critical et High prises en compte\n")
        md += tableau_detail(prises, libelles)

    if ev["exceptions"]:
        md.append(f"\n### Risques acceptés (`security/exceptions.yml`)\n")
        md.append("| Exception | Identifiants | Accepté par | Expire le | Résultats couverts | État |")
        md.append("|---|---|---|---|---:|---|")
        for e in ev["exceptions"]:
            ids = ", ".join(e["ids"][:4]) + (f" (+{len(e['ids']) - 4})" if len(e["ids"]) > 4 else "")
            icone = "❌" if e["etat"].startswith("refusée") else "⏳" if "expire dans" in e["etat"] else \
                "🧹" if "inutilisée" in e["etat"] else "✅"
            md.append(f"| {echapper(e['reference'])} | <sub>{echapper(ids)}</sub> | {echapper(e['accepte_par'])} "
                      f"| {e['expiration']} ({e['jours_restants']} j) | {e['couverts']} | {icone} {echapper(e['etat'])} |")

    moyennes = [r for r in ev["bloquants"] if r.severite not in ("critical", "high")]
    if moyennes:
        md.append(f"\n<details><summary>Medium, Low et Unknown pris en compte ({len(moyennes)})</summary>\n")
        md += tableau_detail(moyennes, libelles)
        md.append("\n</details>")
    hors = [r for r in ev["non_bloquants"] if r.severite in ("critical", "high")]
    if hors:
        md.append(f"\n<details><summary>Critical et High du code tiers, informatifs ({len(hors)})</summary>\n")
        md += tableau_detail(hors, libelles)
        md.append("\n</details>")
    md.append("\nRapports complets (JSON et SARIF) : artefacts `rapport-*` de cette exécution.")
    return "\n".join(md) + "\n"


def metriques_prometheus(ev: dict, workflow: str) -> str:
    lignes = ["# HELP security_findings Vulnérabilités prises en compte par la security gate (hors risques acceptés).",
              "# TYPE security_findings gauge"]
    for l in ev["lignes"]:
        if l["bloquant"] and l["compteurs"]:
            for sev in SEVERITES:
                lignes.append(f'security_findings{{severity="{sev}",tool="{l["outil"]}"}} {l["compteurs"][sev]}')
    acceptes = compter(ev["acceptes"])
    lignes += ["# HELP security_findings_accepted Vulnérabilités couvertes par une exception en cours de validité.",
               "# TYPE security_findings_accepted gauge"]
    lignes += [f'security_findings_accepted{{severity="{s}"}} {acceptes[s]}' for s in SEVERITES]
    lignes += ["# HELP security_pipeline_status 1 = pipeline autorisée, 0 = bloquée par la politique.",
               "# TYPE security_pipeline_status gauge",
               f'security_pipeline_status{{workflow="{workflow}"}} {0 if ev["bloque"] else 1}',
               "# HELP security_pipeline_last_run_timestamp_seconds Horodatage de la dernière exécution.",
               "# TYPE security_pipeline_last_run_timestamp_seconds gauge",
               f'security_pipeline_last_run_timestamp_seconds{{workflow="{workflow}"}} {int(time.time())}']
    return "\n".join(lignes) + "\n"


def proposer_exceptions(ev: dict) -> str:
    """Squelette YAML pour les Critical/High bloquants non couverts, regroupés par composant."""
    groupes: dict[tuple, set] = defaultdict(set)
    for r in ev["bloquants"]:
        if r.severite in ("critical", "high"):
            groupes[(r.outil, r.composant, r.severite)].add(r.identifiant)
    sortie = []
    for (outil, composant, sev), ids in sorted(groupes.items()):
        sortie.append({"reference": f"{composant or outil} ({sev})", "outils": [outil], "composants": [composant],
                       "ids": sorted(ids), "severite_max": sev, "justification": "À RÉDIGER",
                       "accepte_par": "À RENSEIGNER", "date": date.today().isoformat(), "expiration": "AAAA-MM-JJ"})
    return yaml.safe_dump({"exceptions": sortie}, allow_unicode=True, sort_keys=False)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--politique", default="security/policy.yml")
    p.add_argument("--exceptions", default=None, help="défaut : valeur « exceptions.fichier » de la politique")
    p.add_argument("--rapports", default="reports", help="dossier des rapports téléchargés")
    p.add_argument("--sortie", default="reports/gate")
    p.add_argument("--resume", help="fichier où AJOUTER le résumé Markdown (ex. $GITHUB_STEP_SUMMARY)")
    p.add_argument("--workflow", default=os.environ.get("GITHUB_WORKFLOW", "security"))
    p.add_argument("--profil", help="profil de la politique (outils et seuils), ex. securite, dast ; "
                                    "défaut : « profil_par_defaut » de la politique")
    p.add_argument("--proposer-exceptions", action="store_true",
                   help="afficher un squelette d'exceptions pour les Critical/High bloquants, sans rien écrire")
    a = p.parse_args()

    politique = yaml.safe_load(Path(a.politique).read_text(encoding="utf-8"))
    chemin_exc = a.exceptions or (politique.get("exceptions") or {}).get("fichier")
    aujourd_hui = date.fromisoformat(os.environ["GATE_DATE"]) if os.environ.get("GATE_DATE") else date.today()
    profil = a.profil or politique.get("profil_par_defaut")
    ev = evaluer(politique, Path(a.rapports), Path(chemin_exc) if chemin_exc else None, aujourd_hui, profil)

    if a.proposer_exceptions:
        print(proposer_exceptions(ev))
        return 0

    md = resume_markdown(ev, a.politique)
    sortie = Path(a.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / "resume.md").write_text(md, encoding="utf-8")
    (sortie / "security_metrics.prom").write_text(metriques_prometheus(ev, a.workflow), encoding="utf-8")
    (sortie / "resultat.json").write_text(json.dumps({
        "bloque": ev["bloque"], "date_reference": aujourd_hui.isoformat(), "erreurs": ev["erreurs"],
        "regles": ev["regles"], "total": ev["total"], "outils": ev["lignes"], "exceptions": ev["exceptions"],
        "bloquants": [asdict(r) for r in ev["bloquants"]],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.resume:
        with open(a.resume, "a", encoding="utf-8") as f:
            f.write(md)

    # Affichage console + annotations GitHub (visibles en tête de l'exécution).
    gh = os.environ.get("GITHUB_ACTIONS") == "true"

    def annoter(niveau: str, message: str):
        print(f"::{niveau} title=Security gate::{message}" if gh else f"{niveau.upper()} : {message}")

    for l in ev["lignes"]:
        c = l["compteurs"]
        detail = "rapport manquant" if c is None else " ".join(f"{s}={c[s]}" for s in SEVERITES)
        print(f"{l['libelle']:<45} {detail}  [{l['effet']}]")
    for r in ev["regles"]:
        if r["etat"] == "bloque":
            annoter("error", f"{r['valeur']} vulnérabilité(s) {r['severite']} (règle : {r['seuil']})")
        elif r["etat"] == "avertissement":
            annoter("warning", f"{r['valeur']} vulnérabilité(s) {r['severite']} : à corriger")
    for e in ev["exceptions"]:
        if e["etat"].startswith("refusée"):
            annoter("error", f"Exception « {e['reference']} » {e['etat']}")
        elif "expire dans" in e["etat"] or "inutilisée" in e["etat"]:
            annoter("warning", f"Exception « {e['reference']} » : {e['etat']}")
    for e in ev["erreurs"]:
        annoter("error", e)
    print("Décision :", "BLOQUÉE" if ev["bloque"] else "AUTORISÉE")
    return 1 if ev["bloque"] else 0


if __name__ == "__main__":
    sys.exit(main())
