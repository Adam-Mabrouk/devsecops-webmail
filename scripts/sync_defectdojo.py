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

Usage (racine du dépôt, pile docker-compose.security.yml démarrée) :
    python scripts/sync_defectdojo.py                       # dernières exécutions de main
    python scripts/sync_defectdojo.py --run-dast <id>       # une exécution précise
    python scripts/sync_defectdojo.py --sans-telechargement # réimporte reports/defectdojo/
    python scripts/sync_defectdojo.py --init-lecteur        # crée le compte lecture seule de l'exporter
    python scripts/sync_defectdojo.py --boucle 300          # automatique (phase 10 bis, conteneur
                                                            # defectdojo-sync) : toutes les 5 min, importe
                                                            # chaque nouvelle exécution terminée sur main

Authentification :
  - DefectDojo : DEFECTDOJO_API_KEY, sinon compte DD_ADMIN_USER / DD_ADMIN_PASSWORD ;
  - GitHub (API REST, artefacts) : GITHUB_TOKEN, sinon le jeton de « gh auth token ».
Les variables viennent de l'environnement, puis du fichier .env.
Dépendances : bibliothèque standard + PyYAML (scripts/requirements-gate.txt).
"""
from __future__ import annotations

import argparse
import io
import json
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
# Artefacts utiles par workflow (et seulement eux : l'exécution « Sécurité » de main porte
# aussi l'image du webmail, ~400 Mo, inutile ici).
ARTEFACTS = {wf: sorted({rapport.split("/")[0] for _, _, rapport, _ in tests}) for wf, (_, tests) in PIPELINES.items()}
DEPOT_DEFAUT = "Adam-Mabrouk/devsecops-webmail"


# ------------------------------------------------------------------ utilitaires
VARIABLES = ("DEFECTDOJO_URL", "DEFECTDOJO_API_KEY", "DD_ADMIN_USER", "DD_ADMIN_PASSWORD", "GITHUB_TOKEN",
             "GITHUB_DEPOT")


def lire_env() -> dict[str, str]:
    """Fichier .env, surchargé par les variables d'environnement (conteneur defectdojo-sync)."""
    env = {}
    fichier = RACINE / ".env"
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                k, v = ligne.split("=", 1)
                env[k.strip()] = v.strip()
    env.update({k: os.environ[k] for k in VARIABLES if os.environ.get(k)})
    return env


def ecrire_env(cle: str, valeur: str) -> None:
    fichier = RACINE / ".env"
    lignes = fichier.read_text(encoding="utf-8").splitlines()
    lignes = [l for l in lignes if not l.startswith(f"{cle}=")] + [f"{cle}={valeur}"]
    fichier.write_text("\n".join(lignes) + "\n", encoding="utf-8")


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):   # la redirection est suivie à la main (sans jeton)
        return None


class GitHub:
    """API REST de GitHub (remplace la CLI gh, absente du conteneur)."""

    def __init__(self, jeton: str, api: str = "https://api.github.com"):
        self.jeton, self.api = jeton, api.rstrip("/")
        self.ouvreur = urllib.request.build_opener(SansRedirection)

    @staticmethod
    def jeton_local(env: dict[str, str]) -> str:
        if env.get("GITHUB_TOKEN"):
            return env["GITHUB_TOKEN"]
        try:
            return subprocess.run(["gh", "auth", "token"], check=True, capture_output=True, text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            sys.exit("Jeton GitHub introuvable : définir GITHUB_TOKEN (.env) ou se connecter avec gh auth login")

    def _requete(self, url: str, accept: str = "application/vnd.github+json") -> urllib.request.Request:
        return urllib.request.Request(url, headers={"Authorization": f"Bearer {self.jeton}", "Accept": accept,
                                                    "X-GitHub-Api-Version": "2022-11-28",
                                                    "User-Agent": "sync-defectdojo"})

    def get(self, chemin: str, params: dict | None = None):
        url = f"{self.api}/{chemin.lstrip('/')}" + ("?" + urllib.parse.urlencode(params) if params else "")
        with self.ouvreur.open(self._requete(url), timeout=60) as r:
            return json.load(r)

    def telecharger(self, url: str) -> bytes:
        """Archive d'un artefact : GitHub répond 302 vers un stockage signé, à appeler SANS le jeton."""
        try:
            with self.ouvreur.open(self._requete(url), timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise
            destination = e.headers["Location"]
        with urllib.request.urlopen(destination, timeout=600) as r:
            return r.read()

    def artefacts(self, depot: str, run_id: int | str, noms: list[str], dossier: Path) -> list[str]:
        """Télécharge et extrait les artefacts demandés (un sous-dossier par artefact, comme gh run download)."""
        liste = self.get(f"repos/{depot}/actions/runs/{run_id}/artifacts", {"per_page": 100})["artifacts"]
        recus = []
        for a in liste:
            if a["name"] not in noms or a.get("expired"):
                continue
            cible = dossier / a["name"]
            cible.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(self.telecharger(a["archive_download_url"]))) as z:
                for membre in z.namelist():
                    chemin = (cible / membre).resolve()
                    if not chemin.is_relative_to(cible.resolve()):   # archive piégée (« ../ »)
                        raise RuntimeError(f"chemin refusé dans l'artefact {a['name']} : {membre}")
                z.extractall(cible)
            recus.append(a["name"])
        return recus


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
def _run(r: dict) -> dict:
    return {"databaseId": r["id"], "headSha": r["head_sha"], "conclusion": r["conclusion"],
            "createdAt": r["created_at"], "event": r["event"], "url": r["html_url"], "headBranch": r["head_branch"]}


def derniere_execution(gh: GitHub, depot: str, workflow: str, branche: str) -> dict | None:
    runs = gh.get(f"repos/{depot}/actions/workflows/{workflow}/runs",
                  {"branch": branche, "status": "completed", "per_page": 1})["workflow_runs"]
    return _run(runs[0]) if runs else None


def execution(gh: GitHub, depot: str, identifiant: str) -> dict:
    return _run(gh.get(f"repos/{depot}/actions/runs/{identifiant}"))


# ------------------------------------------------------------------ import
# Sévérités alignées sur la security gate (phase 11) : sans cela, DefectDojo classe tout résultat
# Semgrep « ERROR » en High et tout secret Gitleaks en High, alors que la gate (policy.yml) compte
# une injection SQL de score CVSS 9.0 et un secret comme Critical. Une seule échelle pour toute la
# plateforme : la gate, DefectDojo, Grafana et l'alerte VulnerabiliteCritique disent la même chose.
def severite_cvss(score) -> str | None:
    """Même barème que scripts/security_gate.py (métadonnée Semgrep security-severity)."""
    try:
        s = float(score)
    except (TypeError, ValueError):
        return None
    return "CRITICAL" if s >= 9 else "HIGH" if s >= 7 else "MEDIUM" if s >= 4 else "LOW"


def semgrep_aligne(fichier: Path) -> Path:
    """Copie du rapport Semgrep dont extra.severity suit le score CVSS (lu par l'analyseur DefectDojo)."""
    donnees = json.loads(fichier.read_text(encoding="utf-8"))
    for r in donnees.get("results", []):
        extra = r.setdefault("extra", {})
        sev = severite_cvss((extra.get("metadata") or {}).get("security-severity"))
        if sev:
            extra["severity"] = sev
    copie = fichier.with_name(fichier.stem + ".defectdojo.json")
    copie.write_text(json.dumps(donnees), encoding="utf-8")
    return copie


def semgrep_severites(dd: DefectDojo, test_id, rapport: Path) -> int:
    """Le réimport ne change pas la sévérité d'un résultat déjà connu : on la corrige ici."""
    attendu = {(r["check_id"], r["path"], r["start"]["line"]): r["extra"]["severity"].capitalize()
               for r in json.loads(rapport.read_text(encoding="utf-8")).get("results", [])
               if r.get("extra", {}).get("severity", "").upper() in ("CRITICAL", "HIGH", "MEDIUM", "LOW")}
    n = 0
    for f in dd.tous("findings/", {"test": test_id, "active": "true"}):
        sev = attendu.get((f.get("title"), f.get("file_path"), f.get("line")))
        if sev and f.get("severity") != sev:
            dd.appel("PATCH", f"findings/{f['id']}/", {"severity": sev})
            n += 1
    return n


def gitleaks_critique(dd: DefectDojo, test_id) -> int:
    """Secrets du test passés en Critical (policy.yml : gitleaks, severite: critical)."""
    n = 0
    for f in dd.tous("findings/", {"test": test_id, "active": "true"}):
        if f.get("severity") != "Critical":
            dd.appel("PATCH", f"findings/{f['id']}/", {"severity": "Critical"})
            n += 1
    return n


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
        envoi = semgrep_aligne(fichier) if type_analyse == "Semgrep JSON Report" else fichier
        r = dd.appel("POST", "reimport-scan/", multipart=(champs, {"file": envoi}))
        test_id = r.get("test_id", r.get("test"))
        corriges = 0
        if test_id and type_analyse == "Gitleaks Scan":
            corriges = gitleaks_critique(dd, test_id)
        elif test_id and type_analyse == "Semgrep JSON Report":
            corriges = semgrep_severites(dd, test_id, envoi)
        if corriges:
            lignes.append(f"  {titre:12} : sévérité de {corriges} résultat(s) alignée sur la politique de blocage")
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


# ------------------------------------------------------------------ synchronisation
def connecter(env: dict[str, str]) -> tuple[DefectDojo, str]:
    url = env.get("DEFECTDOJO_URL", "http://localhost:8081")
    jeton = env.get("DEFECTDOJO_API_KEY") or DefectDojo.connexion(url, env.get("DD_ADMIN_USER", "admin"),
                                                                     env["DD_ADMIN_PASSWORD"])
    return DefectDojo(url, jeton), url


def synchroniser(dd: DefectDojo, gh: GitHub, depot: str, env: dict[str, str], a, runs: dict[str, dict | None]) -> None:
    """Importe les exécutions données (workflow -> exécution), puis les exceptions."""
    for workflow, (engagement, _) in PIPELINES.items():
        run = runs.get(workflow)
        if not run:
            continue
        dossier = RACINE / a.dossier / workflow.removesuffix(".yml")
        if not a.sans_telechargement:
            if dossier.exists():
                for f in sorted(dossier.rglob("*"), reverse=True):
                    f.unlink() if f.is_file() else f.rmdir()
            dossier.mkdir(parents=True, exist_ok=True)
            recus = gh.artefacts(depot, run["databaseId"], ARTEFACTS[workflow], dossier)
            print(f"{workflow} : artefacts téléchargés : {', '.join(recus) or 'aucun'}")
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


# ------------------------------------------------------------------ mode automatique (--boucle)
class EtatBoucle:
    """Exécutions déjà importées et métriques Prometheus du mode automatique (:9121/metrics)."""

    def __init__(self, fichier: Path):
        self.fichier = fichier
        self.importes: dict[str, int] = json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else {}
        self.verrou = threading.Lock()
        self.total = {"importe": 0, "erreur": 0}
        self.derniere_verification = 0.0
        self.dernier_import = 0.0

    def sauver(self) -> None:
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        self.fichier.write_text(json.dumps(self.importes, indent=2), encoding="utf-8")

    def metriques(self) -> str:
        with self.verrou:
            l = ["# HELP defectdojo_sync_total Synchronisations automatiques vers DefectDojo, par résultat.",
                 "# TYPE defectdojo_sync_total counter"]
            l += [f'defectdojo_sync_total{{resultat="{k}"}} {v}' for k, v in sorted(self.total.items())]
            l += ["# HELP defectdojo_sync_verification_timestamp_seconds Dernière vérification réussie de GitHub.",
                  "# TYPE defectdojo_sync_verification_timestamp_seconds gauge",
                  f"defectdojo_sync_verification_timestamp_seconds {self.derniere_verification}",
                  "# HELP defectdojo_sync_import_timestamp_seconds Dernier import réussi dans DefectDojo.",
                  "# TYPE defectdojo_sync_import_timestamp_seconds gauge",
                  f"defectdojo_sync_import_timestamp_seconds {self.dernier_import}",
                  "# HELP defectdojo_sync_execution Dernière exécution importée, par workflow (identifiant GitHub).",
                  "# TYPE defectdojo_sync_execution gauge"]
            l += [f'defectdojo_sync_execution{{workflow="{wf}"}} {rid}' for wf, rid in sorted(self.importes.items())]
            return "\n".join(l) + "\n"


def nouvelles_executions(gh: GitHub, depot: str, branche: str, importes: dict[str, int]) -> dict[str, dict]:
    """Workflows dont la dernière exécution terminée sur la branche n'a pas encore été importée."""
    nouvelles = {}
    for workflow in PIPELINES:
        run = derniere_execution(gh, depot, workflow, branche)
        if run and importes.get(workflow) != run["databaseId"]:
            nouvelles[workflow] = run
    return nouvelles


def boucle(a, env: dict[str, str], gh: GitHub, depot: str) -> int:
    etat = EtatBoucle(RACINE / a.dossier / "etat-synchronisation.json")

    class Gestionnaire(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            corps = etat.metriques().encode()
            self.send_response(200 if self.path == "/metrics" else 404)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.end_headers()
            self.wfile.write(corps if self.path == "/metrics" else b"")

        def log_message(self, *args):
            pass

    serveur = ThreadingHTTPServer(("0.0.0.0", a.port_metriques), Gestionnaire)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    print(f"Synchronisation automatique : {depot} (branche {a.branche}), toutes les {a.boucle} s", flush=True)
    while True:
        try:
            nouvelles = nouvelles_executions(gh, depot, a.branche, etat.importes)
            etat.derniere_verification = time.time()
            if nouvelles:
                print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "nouvelles exécutions : " +
                      ", ".join(f"{wf} {r['databaseId']}" for wf, r in nouvelles.items()), flush=True)
                dd, _ = connecter(env)
                synchroniser(dd, gh, depot, env, a, nouvelles)
                etat.importes.update({wf: r["databaseId"] for wf, r in nouvelles.items()})
                etat.sauver()
                with etat.verrou:
                    etat.total["importe"] += 1
                    etat.dernier_import = time.time()
        except (urllib.error.URLError, OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile, SystemExit) as e:
            with etat.verrou:
                etat.total["erreur"] += 1
            print(f"synchronisation en échec : {type(e).__name__}: {e}", flush=True)
        sys.stdout.flush()
        time.sleep(a.boucle)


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
    p.add_argument("--boucle", type=int, metavar="SECONDES",
                   help="mode automatique : vérifie GitHub toutes les N secondes et importe les nouvelles exécutions")
    p.add_argument("--port-metriques", type=int, default=9121, help="port des métriques en mode --boucle")
    a = p.parse_args()

    env = lire_env()
    if a.init_lecteur:
        dd, url = connecter(env)
        init_lecteur(dd, url)
        return 0

    gh = GitHub(GitHub.jeton_local(env))
    depot = env.get("GITHUB_DEPOT", DEPOT_DEFAUT)
    if a.boucle:
        return boucle(a, env, gh, depot)

    dd, _ = connecter(env)
    choix = {"security.yml": a.run_securite, "deploy-dast.yml": a.run_dast}
    runs = {}
    for workflow in PIPELINES:
        runs[workflow] = (execution(gh, depot, choix[workflow]) if choix[workflow]
                          else derniere_execution(gh, depot, workflow, a.branche))
        if not runs[workflow]:
            print(f"{workflow} : aucune exécution terminée sur {a.branche}")
    synchroniser(dd, gh, depot, env, a, runs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
