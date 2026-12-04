#!/usr/bin/env python3
"""Synchronise les rapports de sécurité de GitHub Actions vers DefectDojo (phase 9).

1. Trouve la dernière exécution terminée de chaque workflow sur main (gh run list).
2. Télécharge ses artefacts (gh run download) : rapports Gitleaks, Semgrep, Trivy, ZAP.
3. Les importe dans DefectDojo par l'API « reimport-scan » :
     produit    « Webmail Roundcube » (type « Webmail DevSecOps ») ;
     engagement  un par pipeline : « Pipeline Sécurité (security.yml) »,
                 « Pipeline DAST (deploy-dast.yml) » ;
     test        un par outil : Gitleaks, Semgrep, Trivy fs, Trivy image, ZAP.
   Le réimport dans le MÊME test garde l'historique (une entrée par import, avec le
   commit et l'exécution) et déduplique : une vulnérabilité déjà connue n'est pas
   recréée, une vulnérabilité absente du nouveau rapport est clôturée (mitigée), une
   vulnérabilité qui revient est réactivée.
4. Reporte security/exceptions.yml en « acceptations de risque » DefectDojo (même
   responsable, justification et date d'expiration) : les CVE acceptées ne sont plus
   comptées comme actives, et DefectDojo les réactive lui-même à l'échéance.

Usage (racine du dépôt, gh authentifié, pile docker-compose.security.yml démarrée) :
    python scripts/sync_defectdojo.py                       # dernières exécutions de main
    python scripts/sync_defectdojo.py --run-dast <id>       # une exécution précise
    python scripts/sync_defectdojo.py --sans-telechargement # réimporte reports/defectdojo/
    python scripts/sync_defectdojo.py --init-lecteur        # crée le compte lecture seule de l'exporter

Authentification : DEFECTDOJO_API_KEY du .env, sinon compte DD_ADMIN_USER / DD_ADMIN_PASSWORD.
Dépendances : bibliothèque standard + PyYAML (scripts/requirements-gate.txt).
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import secrets
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent
TYPE_PRODUIT = "Webmail DevSecOps"
PRODUIT = "Webmail Roundcube"

# workflow -> engagement, et pour chaque test : (titre, type d'analyse DefectDojo, artefact/fichier, outil de policy.yml)
PIPELINES = {
    "security.yml": ("Pipeline Sécurité (security.yml)", [
        ("Gitleaks", "Gitleaks Scan", "rapport-gitleaks/gitleaks.json", "gitleaks"),
        ("Semgrep", "Semgrep JSON Report", "rapport-semgrep/semgrep.json", "semgrep"),
        ("Trivy fs", "Trivy Scan", "rapport-trivy-fs/trivy-fs.json", "trivy-fs"),
        ("Trivy image", "Trivy Scan", "rapport-trivy-image/trivy-image.json", "trivy-image"),
    ]),
    "deploy-dast.yml": ("Pipeline DAST (deploy-dast.yml)", [
        ("ZAP", "ZAP Scan", "rapport-zap/zap-report.xml", "zap"),
    ]),
}
TITRE_PAR_OUTIL = {outil: titre for _, tests in PIPELINES.values() for titre, _, _, outil in tests}


# ------------------------------------------------------------------ utilitaires
def lire_env() -> dict[str, str]:
    env = {}
    fichier = RACINE / ".env"
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                k, v = ligne.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def ecrire_env(cle: str, valeur: str) -> None:
    fichier = RACINE / ".env"
    lignes = fichier.read_text(encoding="utf-8").splitlines()
    lignes = [l for l in lignes if not l.startswith(f"{cle}=")] + [f"{cle}={valeur}"]
    fichier.write_text("\n".join(lignes) + "\n", encoding="utf-8")


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout


class DefectDojo:
    def __init__(self, url: str, jeton: str):
        self.url, self.jeton = url.rstrip("/"), jeton

    @staticmethod
    def connexion(url: str, utilisateur: str, mot_de_passe: str) -> str:
        req = urllib.request.Request(f"{url.rstrip('/')}/api/v2/api-token-auth/",
                                     data=json.dumps({"username": utilisateur, "password": mot_de_passe}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["token"]

    def appel(self, methode: str, chemin: str, donnees=None, params: dict | None = None, multipart=None):
        url = f"{self.url}/api/v2/{chemin.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        entetes = {"Authorization": f"Token {self.jeton}", "Accept": "application/json"}
        corps = None
        if multipart is not None:
            corps, type_contenu = encoder_multipart(*multipart)
            entetes["Content-Type"] = type_contenu
        elif donnees is not None:
            corps = json.dumps(donnees).encode()
            entetes["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=corps, headers=entetes, method=methode)
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                contenu = r.read()
                return json.loads(contenu) if contenu else None
        except urllib.error.HTTPError as e:
            sys.exit(f"DefectDojo {methode} {chemin} : HTTP {e.code} {e.read().decode('utf-8', 'replace')[:600]}")

    def tous(self, chemin: str, params: dict) -> list[dict]:
        res, params = [], {**params, "limit": 500, "offset": 0}
        while True:
            page = self.appel("GET", chemin, params=params)
            res += page["results"]
            if not page.get("next"):
                return res
            params["offset"] += 500

    def premier(self, chemin: str, params: dict) -> dict | None:
        r = self.appel("GET", chemin, params={**params, "limit": 1})["results"]
        return r[0] if r else None


def encoder_multipart(champs: dict, fichiers: dict) -> tuple[bytes, str]:
    frontiere = uuid.uuid4().hex
    morceaux = []
    for nom, valeur in champs.items():
        if valeur is None:
            continue
        morceaux.append(f'--{frontiere}\r\nContent-Disposition: form-data; name="{nom}"\r\n\r\n{valeur}\r\n'.encode())
    for nom, chemin in fichiers.items():
        type_mime = mimetypes.guess_type(chemin.name)[0] or "application/octet-stream"
        morceaux.append(f'--{frontiere}\r\nContent-Disposition: form-data; name="{nom}"; filename="{chemin.name}"\r\n'
                        f"Content-Type: {type_mime}\r\n\r\n".encode() + chemin.read_bytes() + b"\r\n")
    morceaux.append(f"--{frontiere}--\r\n".encode())
    return b"".join(morceaux), f"multipart/form-data; boundary={frontiere}"


# ------------------------------------------------------------------ GitHub
def derniere_execution(depot: str, workflow: str, branche: str) -> dict | None:
    runs = json.loads(gh("run", "list", "-R", depot, "--workflow", workflow, "--branch", branche, "--status", "completed",
                         "--limit", "1", "--json", "databaseId,headSha,conclusion,createdAt,event,url"))
    return runs[0] if runs else None


def execution(depot: str, identifiant: str) -> dict:
    r = json.loads(gh("api", f"repos/{depot}/actions/runs/{identifiant}"))
    return {"databaseId": r["id"], "headSha": r["head_sha"], "conclusion": r["conclusion"],
            "createdAt": r["created_at"], "event": r["event"], "url": r["html_url"], "headBranch": r["head_branch"]}


# ------------------------------------------------------------------ import
def importer(dd: DefectDojo, depot: str, workflow: str, run: dict, dossier: Path, branche: str) -> list[str]:
    engagement, tests = PIPELINES[workflow]
    lignes = []
    for titre, type_analyse, rapport, _ in tests:
        fichier = dossier / rapport
        if not fichier.exists():
            lignes.append(f"  {titre:12} : rapport absent ({rapport}), ignoré")
            continue
        champs = {
            "scan_type": type_analyse, "test_title": titre,
            "product_type_name": TYPE_PRODUIT, "product_name": PRODUIT, "engagement_name": engagement,
            "auto_create_context": "true", "deduplication_on_engagement": "true",
            "close_old_findings": "true",          # absent du nouveau rapport -> clôturé (mitigé)
            "do_not_reactivate": "false",          # revenu dans le rapport -> réactivé
            "active": "true", "verified": "true", "minimum_severity": "Info",
            "scan_date": run["createdAt"][:10], "engagement_end_date": (date.today() + timedelta(days=365)).isoformat(),
            "version": run["headSha"][:7], "commit_hash": run["headSha"], "branch_tag": branche,
            "build_id": str(run["databaseId"]),
            "source_code_management_uri": f"https://github.com/{depot}/commit/{run['headSha']}",
        }
        r = dd.appel("POST", "reimport-scan/", multipart=(champs, {"file": fichier}))
        stats = (r.get("statistics") or {}).get("delta") or {}
        def compte(cle: str) -> int:   # delta[cle][sévérité] = {"active": n, "verified": n, ..., "total": n}
            par_sev = stats.get(cle) or {}
            return sum((v.get("total", v.get("active", 0)) if isinstance(v, dict) else v)
                       for k, v in par_sev.items() if k in ("critical", "high", "medium", "low", "info"))
        lignes.append(f"  {titre:12} : test {r.get('test_id', r.get('test'))} ; nouveaux {compte('created')}, "
                      f"clôturés {compte('closed')}, réactivés {compte('reactivated')}, inchangés {compte('untouched')}")
    produit = dd.premier("products/", {"name": PRODUIT})
    eng = dd.premier("engagements/", {"name": engagement, "product": produit["id"]}) if produit else None
    if eng:   # type CI/CD et lien vers le dépôt (visible dans l'interface)
        dd.appel("PATCH", f"engagements/{eng['id']}/", {
            "engagement_type": "CI/CD", "source_code_management_uri": f"https://github.com/{depot}",
            "build_id": str(run["databaseId"]), "commit_hash": run["headSha"], "branch_tag": branche,
            "description": f"Rapports de {workflow} importés par scripts/sync_defectdojo.py. "
                           f"Dernière exécution : {run['url']}"})
    return lignes


# ------------------------------------------------------------------ exceptions -> acceptations de risque
def identifiants(f: dict, alias: dict[str, str]) -> set[str]:
    ids = {v.get("vulnerability_id") for v in f.get("vulnerability_ids") or []}
    ids |= {f.get("vuln_id_from_tool"), f.get("cve"), alias.get(f.get("title", "").casefold())}
    return {i for i in ids if i}


def alias_zap(dossier: Path) -> dict[str, str]:
    """Titre d'alerte (en minuscules) -> alertRef (ex. « csp: script-src unsafe-eval » -> 10055-10).

    L'analyseur ZAP de DefectDojo ne garde que le pluginid (10055), commun à toutes les
    variantes CSP ; les exceptions visent l'alertRef précis : on le relit dans le rapport
    JSON du même scan (pas d'analyse XML : Semgrep, use-defused-xml-parse).
    """
    rapport = dossier / "deploy-dast" / "rapport-zap" / "zap-report.json"
    if not rapport.exists():
        return {}
    sites = json.loads(rapport.read_text(encoding="utf-8")).get("site") or []
    return {(a.get("alert") or a.get("name") or "").strip().casefold(): a["alertRef"]
            for site in sites for a in site.get("alerts") or [] if a.get("alertRef")}


def synchroniser_exceptions(dd: DefectDojo, chemin: Path, proprietaire: int, alias: dict[str, str]) -> list[str]:
    produit = dd.premier("products/", {"name": PRODUIT})
    if not produit:
        return ["  produit absent : rien à accepter"]
    tests = {t["title"]: t["id"]
             for eng in dd.tous("engagements/", {"product": produit["id"]})
             for t in dd.tous("tests/", {"engagement": eng["id"]})}
    existants = {ra["name"]: ra for ra in dd.tous("risk_acceptance/", {})}
    exceptions = (yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}).get("exceptions") or []
    lignes = []
    for e in exceptions:
        nom = f"exceptions.yml : {e['reference']}"
        expiration = e["expiration"] if isinstance(e["expiration"], date) else date.fromisoformat(str(e["expiration"]))
        if expiration < date.today():
            lignes.append(f"  {e['reference']:34} : expirée le {expiration}, non reportée (DefectDojo l'a réactivée)")
            continue
        outils = e.get("outils") or list(TITRE_PAR_OUTIL)
        if "gitleaks" in outils:
            outils = [o for o in outils if o != "gitleaks"]       # jamais d'exception sur un secret
        ids, composants = {str(i) for i in e["ids"]}, set(e.get("composants") or [])
        trouvees = []
        for outil in outils:
            test = tests.get(TITRE_PAR_OUTIL.get(outil, ""))
            if not test:
                continue
            for f in dd.tous("findings/", {"test": test, "duplicate": "false", "is_mitigated": "false"}):
                if identifiants(f, alias) & ids and (not composants or f.get("component_name") in composants):
                    trouvees.append(f["id"])
        if not trouvees:
            lignes.append(f"  {e['reference']:34} : aucune vulnérabilité correspondante")
            continue
        corps = {"name": nom[:300], "owner": proprietaire, "accepted_findings": sorted(set(trouvees)),
                 "expiration_date": expiration.isoformat(), "decision": "A", "recommendation": "A",
                 "decision_details": " ".join(str(e["justification"]).split()),
                 "recommendation_details": " ".join(str(e.get("mesures", "")).split()),
                 "accepted_by": str(e["accepte_par"])[:200], "reactivate_expired": True, "restart_sla_expired": False}
        if nom in existants:
            dd.appel("PATCH", f"risk_acceptance/{existants[nom]['id']}/", corps)
            action = "mise à jour"
        else:
            dd.appel("POST", "risk_acceptance/", corps)
            action = "créée"
        lignes.append(f"  {e['reference']:34} : {action}, {len(set(trouvees))} vulnérabilité(s), expire le {expiration}")
    return lignes


# ------------------------------------------------------------------ compte de l'exporter
def init_lecteur(dd: DefectDojo, url: str) -> None:
    """Compte sans droits d'administration pour l'exporter Prometheus (rôle Reader)."""
    nom = "exporter-metriques"
    mot_de_passe = secrets.token_urlsafe(24)
    if not dd.premier("users/", {"username": nom}):
        dd.appel("POST", "users/", {"username": nom, "email": "exporter@webmail.local", "first_name": "Exporter",
                                    "last_name": "Prometheus", "is_active": True, "is_staff": False,
                                    "is_superuser": False, "password": mot_de_passe})
    # Accès au type de produit (liste « authorized_users ») : un utilisateur ni superuser ni
    # staff peut lire ses produits, mais pas supprimer ni administrer. DefectDojo 3.5 (édition
    # libre) ne gère plus les rôles par produit et n'expose ni cette liste ni le changement de
    # mot de passe dans l'API : console Django, code (et mot de passe) sur l'entrée standard.
    code = "\n".join([
        "from dojo.models import Dojo_User, Product_Type",
        f"u = Dojo_User.objects.get(username={nom!r})",
        f"u.set_password({mot_de_passe!r}); u.is_superuser = False; u.is_staff = False; u.save()",
        f"pt, _ = Product_Type.objects.get_or_create(name={TYPE_PRODUIT!r})",
        "pt.authorized_users.add(u)",
        "",
    ])
    subprocess.run(["docker", "compose", "-f", str(RACINE / "docker-compose.security.yml"), "exec", "-T", "uwsgi",
                    "python", "manage.py", "shell"], input=code, text=True, check=True, capture_output=True)
    jeton = DefectDojo.connexion(url, nom, mot_de_passe)
    ecrire_env("DD_EXPORTER_TOKEN", jeton)
    lecture = DefectDojo(url, jeton).appel("GET", "findings/", params={"limit": 1})
    print(f"Compte {nom} prêt, jeton écrit dans .env (DD_EXPORTER_TOKEN) ; "
          f"vulnérabilités visibles par ce compte : {lecture['count']}")


# ------------------------------------------------------------------ main
def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--branche", default="main")
    p.add_argument("--run-securite", help="exécution de security.yml (défaut : la dernière terminée sur la branche)")
    p.add_argument("--run-dast", help="exécution de deploy-dast.yml (défaut : la dernière terminée sur la branche)")
    p.add_argument("--dossier", default="reports/defectdojo")
    p.add_argument("--exceptions", default="security/exceptions.yml")
    p.add_argument("--sans-telechargement", action="store_true", help="réimporter les rapports déjà téléchargés")
    p.add_argument("--init-lecteur", action="store_true", help="créer le compte lecture seule de l'exporter")
    a = p.parse_args()

    env = lire_env()
    url = env.get("DEFECTDOJO_URL", "http://localhost:8081")
    jeton = env.get("DEFECTDOJO_API_KEY") or DefectDojo.connexion(url, env.get("DD_ADMIN_USER", "admin"),
                                                                     env["DD_ADMIN_PASSWORD"])
    dd = DefectDojo(url, jeton)
    if a.init_lecteur:
        init_lecteur(dd, url)
        return 0

    depot = json.loads(gh("repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
    choix = {"security.yml": a.run_securite, "deploy-dast.yml": a.run_dast}
    for workflow, (engagement, _) in PIPELINES.items():
        run = execution(depot, choix[workflow]) if choix[workflow] else derniere_execution(depot, workflow, a.branche)
        if not run:
            print(f"{workflow} : aucune exécution terminée sur {a.branche}")
            continue
        dossier = RACINE / a.dossier / workflow.removesuffix(".yml")
        if not a.sans_telechargement:
            if dossier.exists():
                for f in sorted(dossier.rglob("*"), reverse=True):
                    f.unlink() if f.is_file() else f.rmdir()
            dossier.mkdir(parents=True, exist_ok=True)
            gh("run", "download", str(run["databaseId"]), "-R", depot, "-D", str(dossier))
        print(f"{workflow} : exécution {run['databaseId']} ({run['conclusion']}, commit {run['headSha'][:7]}) "
              f"-> engagement « {engagement} »")
        for ligne in importer(dd, depot, workflow, run, dossier, run.get("headBranch") or a.branche):
            print(ligne)

    proprietaire = dd.premier("users/", {"username": env.get("DD_ADMIN_USER", "admin")})["id"]
    print("Acceptations de risque (security/exceptions.yml) :")
    for ligne in synchroniser_exceptions(dd, RACINE / a.exceptions, proprietaire, alias_zap(RACINE / a.dossier)):
        print(ligne)

    produit = dd.premier("products/", {"name": PRODUIT})
    if produit:
        print("Vulnérabilités actives (hors doublons et risques acceptés) :")
        for sev in ("Critical", "High", "Medium", "Low", "Info"):
            n = dd.appel("GET", "findings/", params={"test__engagement__product": produit["id"], "active": "true",
                                                    "duplicate": "false", "severity": sev, "limit": 1})["count"]
            print(f"  {sev:8} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
