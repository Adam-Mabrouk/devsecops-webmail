#!/usr/bin/env python3
"""Console DevSecOps (phase 13) : l'outil de pilotage de la soutenance.

    .venv\\Scripts\\python scripts/console.py            # puis http://127.0.0.1:8765
    .venv\\Scripts\\python scripts/console.py --port 8770 --sans-navigateur

Une page unique, en français, lisible au vidéoprojecteur, qui déroule la démonstration en
7 étapes (architecture, analyses de sécurité en direct, pipeline GitHub, DAST, déploiement
continu, charge, sécurité observée). Chaque étape a un bouton d'action, son résultat en
direct (journal par Server-Sent Events), ses chiffres clés et un encadré « Comment c'est
construit ». Une étape trop longue pour le direct affiche son résultat préparé, avec l'heure.

La console n'ajoute aucune logique de sécurité : elle appelle les outils du projet
(mêmes images épinglées que .github/workflows/security.yml, scripts/security_gate.py avec
security/policy.yml et security/exceptions.yml, scripts/sync_defectdojo.py,
scripts/demo_soutenance.py) et lit les API locales (Prometheus, Loki, Alertmanager).

Sécurité de la console elle-même (voir docs/console.md) :
  - écoute sur 127.0.0.1 uniquement (non configurable) et refuse tout autre en-tête Host
    (protection contre le DNS rebinding) ;
  - liste blanche d'actions (ACTIONS) : aucun paramètre libre, aucune commande composée à
    partir d'une saisie ; subprocess toujours appelé avec une liste d'arguments, sans shell ;
  - jeton anti-CSRF aléatoire par démarrage, exigé (en-tête) sur chaque POST, plus contrôle
    de l'en-tête Origin ; en-têtes CSP stricts, pas de script en ligne ;
  - une seule exécution à la fois par type d'action (HTTP 409 sinon) ;
  - aucun secret affiché : Gitleaks en --redact, et toute valeur secrète de .env (ou la clé
    factice de la démo) est masquée dans les journaux, les résultats et les rapports.

Dépendances : Flask (console/requirements.txt) et PyYAML ; gh, git, docker dans le PATH.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import ctypes
import email
import email.header
import email.utils
import html
import imaplib
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

import yaml
from flask import Flask, Response, abort, jsonify, render_template, request, send_from_directory

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import security_gate  # noqa: E402  (la vraie gate : mêmes lecteurs, même politique)

HOTE = "127.0.0.1"                       # jamais configurable : la console n'est pas exposée
DEPOT = "Adam-Mabrouk/devsecops-webmail"
GITHUB = f"https://github.com/{DEPOT}"
DOSSIER = RACINE / "reports" / "console"   # reports/ est ignoré par Git
RAPPORTS = DOSSIER / "rapports"
ETAT_DEMO = RACINE / "reports" / "demo" / "etat.json"
RESULTATS_K6 = RACINE / "load-tests" / "k6" / "results"
PROMETHEUS, LOKI, ALERTMANAGER = "http://127.0.0.1:9090", "http://127.0.0.1:3100", "http://127.0.0.1:9093"
GRAFANA, DEFECTDOJO, WEBMAIL = "http://127.0.0.1:3000", "http://127.0.0.1:8081", "http://localhost:8080"
SVC = "container_label_com_docker_compose_service"
CREATION = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


# ====================================================================== secrets et masquage
def lire_env() -> dict[str, str]:
    env: dict[str, str] = {}
    fichier = RACINE / ".env"
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                cle, valeur = ligne.split("=", 1)
                env[cle.strip()] = valeur.strip()
    return env


ENV = lire_env()
MOTS_SECRETS = ("PASSWORD", "TOKEN", "KEY", "SECRET", "JETON")
_secrets_a_masquer: set[str] = {v for k, v in ENV.items()
                                if any(m in k.upper() for m in MOTS_SECRETS) and len(v) >= 4}
_verrou_secrets = threading.Lock()
MOTIF_JETONS = re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")


def ajouter_secret(valeur: str) -> None:
    with _verrou_secrets:
        _secrets_a_masquer.add(valeur)


def masquer(texte: str) -> str:
    """Remplace toute valeur secrète connue (et tout jeton GitHub) par « •••••• »."""
    with _verrou_secrets:
        valeurs = sorted(_secrets_a_masquer, key=len, reverse=True)
    for v in valeurs:
        texte = texte.replace(v, "••••••")
    return MOTIF_JETONS.sub("••••••", texte)


# ====================================================================== versions (lues dans le dépôt)
def _lire(chemin: str) -> str:
    try:
        return (RACINE / chemin).read_text(encoding="utf-8")
    except OSError:
        return ""


def _motif(chemin: str, motif: str, defaut: str = "?") -> str:
    m = re.search(motif, _lire(chemin))
    return m.group(1) if m else defaut


SECURITY_YML = (yaml.safe_load(_lire(".github/workflows/security.yml")) or {}).get("env", {})
IMAGES = {
    "gitleaks": f"zricethezav/gitleaks:v{SECURITY_YML.get('GITLEAKS_VERSION', '8.30.1')}",
    "semgrep": SECURITY_YML.get("SEMGREP_IMAGE", "semgrep/semgrep:1.188.0"),
    "trivy": SECURITY_YML.get("TRIVY_IMAGE", "aquasec/trivy:0.77.0"),
    "zap": _motif(".github/workflows/deploy-dast.yml", r'ZAP_IMAGE:\s*"([^"]+)"', "zaproxy/zap-stable:2.17.1"),
}


def version(image: str) -> str:
    return image.split("@")[0].rsplit(":", 1)[-1].lstrip("v")


def lien(chemin: str) -> dict:
    return {"chemin": chemin, "url": f"{GITHUB}/blob/main/{chemin}"}


CONSTRUCTION = {
    "architecture": {
        "outils": [f"Docker Compose, 4 piles", f"Traefik {_motif('docker-compose.app.yml', r'traefik:v([0-9.]+)')}",
                   f"Prometheus {_motif('docker-compose.observability.yml', r'prom/prometheus:v([0-9.]+)')}",
                   f"Grafana {_motif('docker-compose.observability.yml', r'grafana/grafana:([0-9.]+)')}"],
        "fichiers": [lien("docker-compose.app.yml"), lien("docker-compose.observability.yml"),
                     lien("docker-compose.security.yml"), lien("docker-compose.deploiement.yml")],
        "explication": ["Quatre piles Docker Compose partagent le réseau webmail-net : Traefik est la seule porte "
                        "d'entrée (8080), toutes les interfaces d'administration écoutent sur 127.0.0.1.",
                        "Chaque pastille est une sonde en direct : l'API de santé du service ou la cible "
                        "Prometheus correspondante (up == 1)."],
    },
    "analyse": {
        "outils": [f"Gitleaks {version(IMAGES['gitleaks'])}", f"Semgrep {version(IMAGES['semgrep'])}",
                   f"Trivy {version(IMAGES['trivy'])}", "security_gate.py"],
        "fichiers": [lien("security/gitleaks.toml"), lien("security/semgrep/regles"), lien("security/policy.yml"),
                     lien("security/exceptions.yml"), lien("scripts/security_gate.py")],
        "explication": ["Les mêmes images que la pipeline (version et empreinte sha256 lues dans security.yml), "
                        "lancées en parallèle sur le seul plugin de démonstration pour tenir en moins d'une minute.",
                        "La décision vient de la vraie gate (policy.yml + exceptions.yml) ; les résultats sont "
                        "réimportés dans DefectDojo, que l'exporter publie dans Prometheus puis Grafana."],
    },
    "pipeline": {
        "outils": ["GitHub Actions", "Protection de branche main", "gh CLI"],
        "fichiers": [lien(".github/workflows/security.yml"), lien(".github/workflows/deploy-dast.yml"),
                     lien(".github/workflows/publication.yml")],
        "explication": ["Toute modification de main passe par une PR ; les checks « Security gate », « Tests » et "
                        "« Security gate DAST (ZAP) » sont obligatoires, administrateurs compris.",
                        "La PR vulnérable est bloquée (rouge) ; la PR corrigée passe (verte) et sa fusion déclenche "
                        "la chaîne Sécurité → DAST → Publication."],
    },
    "dast": {
        "outils": [f"OWASP ZAP {version(IMAGES['zap'])}", "Loki", "Traefik (en-têtes de sécurité)"],
        "fichiers": [lien("security/zap/automation.yaml"), lien(".github/workflows/deploy-dast.yml"),
                     lien("traefik/dynamic.yml")],
        "explication": ["Dans le runner, ZAP attaque l'application déployée : baseline passif, puis scan actif "
                        "authentifié (session ouverte par scripts/zap_session.py), puis gate DAST (High → blocage).",
                        "Les corrections (en-têtes CSP, anti-clickjacking, nosniff…) sont posées par Traefik ; "
                        "chaque requête de l'attaque est visible dans les journaux d'accès (Loki)."],
    },
    "deploiement": {
        "outils": [f"cosign {_motif('.github/workflows/publication.yml', r'cosign:v([0-9.]+)')}", "ghcr.io",
                   "agent de déploiement (pull)"],
        "fichiers": [lien(".github/workflows/publication.yml"), lien("deploiement/agent.py"),
                     lien("docker-compose.deploiement.yml")],
        "explication": ["La publication signe l'image sans clé (Sigstore, identité OIDC du workflow de main) ; "
                        "l'agent local refuse toute image dont la signature ne correspond pas.",
                        "Après déploiement, 6 sondes vérifient le webmail ; un échec déclenche le retour "
                        "automatique à la version précédente."],
    },
    "charge": {
        "outils": [f"k6 {_motif('docker-compose.observability.yml', r'grafana/k6:([0-9.]+)')}",
                   "Prometheus (remote write)", "cAdvisor"],
        "fichiers": [lien("load-tests/k6/scenario.js"), lien("docker-compose.observability.yml"),
                     lien("scripts/generer_dashboards.py")],
        "explication": ["Chaque utilisateur virtuel se connecte, consulte sa boîte, ouvre un e-mail et en envoie un ; "
                        "k6 envoie ses métriques à Prometheus toutes les 5 s (histogrammes natifs).",
                        "Les tableaux de bord Grafana sont générés « as code » ; le lien ouvre la période exacte du test."],
    },
    "observee": {
        "outils": [f"DefectDojo {_motif('docker-compose.security.yml', r'defectdojo-django:([0-9.]+)')}",
                   f"Alertmanager {_motif('docker-compose.observability.yml', r'prom/alertmanager:v([0-9.]+)')}",
                   "security-exporter", "GreenMail"],
        "fichiers": [lien("observability/prometheus/alert.rules.yml"), lien("observability/alertmanager/alertmanager.yml"),
                     lien("observability/security-exporter/exporter.py")],
        "explication": ["DefectDojo centralise et déduplique les rapports ; l'exporter publie security_findings, "
                        "et la règle VulnerabiliteCritique se déclenche dès 1 Critical active.",
                        "Alertmanager envoie l'e-mail à alertes@webmail.local (lisible dans Roundcube) et ouvre une "
                        "issue GitHub pour les alertes critiques."],
    },
}


# ====================================================================== bus d'événements (SSE)
class Bus:
    def __init__(self) -> None:
        self.abonnes: list[queue.Queue] = []
        self.verrou = threading.Lock()

    def abonner(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=2000)
        with self.verrou:
            self.abonnes.append(q)
        return q

    def desabonner(self, q: queue.Queue) -> None:
        with self.verrou:
            if q in self.abonnes:
                self.abonnes.remove(q)

    def publier(self, evenement: dict) -> None:
        with self.verrou:
            for q in list(self.abonnes):
                try:
                    q.put_nowait(evenement)
                except queue.Full:
                    pass


BUS = Bus()


class Tache:
    """Une action en cours : journal en direct, une seule à la fois par type."""

    def __init__(self, type_: str, action: str = "") -> None:
        self.type, self.action, self.debut, self.lignes, self.fin = type_, action or type_, time.time(), [], None

    def journal(self, texte: str) -> None:
        for ligne in masquer(str(texte)).splitlines() or [""]:
            ligne = f"{datetime.now():%H:%M:%S}  {ligne.rstrip()}"
            self.lignes = (self.lignes + [ligne])[-400:]
            BUS.publier({"evenement": "journal", "tache": self.type, "ligne": ligne})


TACHES: dict[str, Tache] = {}
VERROU_TACHES = threading.Lock()


def demarrer(type_: str, fonction: Callable[[Tache], dict | None], action: str = "") -> bool:
    """Lance `fonction` dans un fil ; False si une tâche du même type tourne déjà."""
    with VERROU_TACHES:
        en_cours = TACHES.get(type_)
        if en_cours and en_cours.fin is None:
            return False
        tache = TACHES[type_] = Tache(type_, action)

    def corps() -> None:
        ok = True
        try:
            fonction(tache)
        except BaseException as e:   # noqa: BLE001  (SystemExit des scripts importés compris)
            ok = False
            tache.journal(f"ÉCHEC : {e}")
        tache.fin = time.time()
        BUS.publier({"evenement": "fin", "tache": type_, "ok": ok, "duree": round(tache.fin - tache.debut)})

    BUS.publier({"evenement": "debut", "tache": type_})
    threading.Thread(target=corps, daemon=True, name=f"tache-{type_}").start()
    return True


def etat_tache(type_: str) -> dict | None:
    t = TACHES.get(type_)
    if not t:
        return None
    return {"en_cours": t.fin is None, "action": t.action, "debut": t.debut, "fin": t.fin, "journal": t.lignes[-200:]}


# ====================================================================== utilitaires
def executer(cmd: list[str], tache: Tache | None = None, timeout: float = 600, cwd: Path = RACINE,
             env: dict | None = None) -> tuple[int, str]:
    """Commande en liste d'arguments (jamais de shell) ; sortie diffusée ligne à ligne si `tache`."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", env=env, creationflags=CREATION)
    sortie: list[str] = []
    minuteur = threading.Timer(timeout, proc.kill)
    minuteur.start()
    try:
        for ligne in proc.stdout:  # type: ignore[union-attr]
            sortie.append(ligne)
            if tache:
                tache.journal(ligne)
        code = proc.wait()
    finally:
        minuteur.cancel()
    return code, "".join(sortie)


def sortie_de(cmd: list[str], timeout: float = 30) -> str:
    try:
        r = subprocess.run(cmd, cwd=RACINE, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=CREATION)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def gh_json(*args: str, timeout: float = 30):
    texte = sortie_de(["gh", *args], timeout)
    try:
        return json.loads(texte) if texte else None
    except json.JSONDecodeError:
        return None


def http(url: str, timeout: float = 4) -> tuple[int | None, bytes]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "console-devsecops"}),
                                    timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except (urllib.error.URLError, OSError, TimeoutError):
        return None, b""


def prom(requete: str, instant: float | None = None) -> list[dict]:
    params = {"query": requete} | ({"time": str(instant)} if instant else {})
    code, corps = http(f"{PROMETHEUS}/api/v1/query?{urllib.parse.urlencode(params)}")
    if code != 200:
        return []
    return json.loads(corps).get("data", {}).get("result", [])


def prom_valeur(requete: str, defaut: float | None = None) -> float | None:
    r = prom(requete)
    try:
        v = float(r[0]["value"][1]) if r else defaut
    except (KeyError, ValueError, IndexError):
        return defaut
    return v if v == v else defaut   # NaN -> défaut


def iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat() if ts else None


def ts_iso(texte: str | None) -> float | None:
    if not texte:
        return None
    try:
        return datetime.fromisoformat(texte.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def sauver(nom: str, donnees: dict) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / f"{nom}.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")


def charger(nom: str) -> dict | None:
    f = DOSSIER / f"{nom}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except (OSError, json.JSONDecodeError):
        return None


class Cache:
    def __init__(self) -> None:
        self.valeurs: dict[str, tuple[float, object]] = {}
        self.verrou = threading.Lock()

    def obtenir(self, cle: str, duree: float, calcul: Callable[[], object]):
        with self.verrou:
            v = self.valeurs.get(cle)
        if v and time.time() - v[0] < duree:
            return v[1]
        resultat = calcul()
        with self.verrou:
            self.valeurs[cle] = (time.time(), resultat)
        return resultat

    def oublier(self, cle: str) -> None:
        with self.verrou:
            self.valeurs.pop(cle, None)


CACHE = Cache()


# ---------------------------------------------------------------------- rapports HTML
STYLE_RAPPORT = ("body{font:18px/1.5 system-ui,sans-serif;background:#0f141b;color:#e6edf3;margin:2rem}"
                 "table{border-collapse:collapse;width:100%}td,th{border:1px solid #30363d;padding:.4rem .6rem;"
                 "text-align:left}th{background:#161b22}.CRITICAL{color:#ff6b6b}.HIGH{color:#ffa94d}"
                 ".MEDIUM{color:#ffd43b}.LOW{color:#74c0fc}h1{font-size:1.6rem}.bloque{color:#ff6b6b}"
                 ".autorise{color:#69db7c}")


def ecrire_rapport(nom: str, titre: str, sections: list[tuple[str, list[str], list[list[str]]]],
                   intro: list[str]) -> str:
    """Rapport HTML autonome (tout est échappé) ; renvoie son nom de fichier."""
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    morceaux = [f"<!DOCTYPE html><html lang='fr'><meta charset='utf-8'><title>{html.escape(titre)}</title>"
                f"<style>{STYLE_RAPPORT}</style><h1>{html.escape(titre)}</h1>"]
    morceaux += [f"<p>{html.escape(masquer(p))}</p>" for p in intro]
    for sous_titre, entetes, lignes in sections:
        morceaux.append(f"<h2>{html.escape(sous_titre)}</h2><table><tr>"
                        + "".join(f"<th>{html.escape(e)}</th>" for e in entetes) + "</tr>")
        for l in lignes:
            morceaux.append("<tr>" + "".join(f"<td class='{html.escape(str(c))}'>{html.escape(masquer(str(c)))}</td>"
                                             for c in l) + "</tr>")
        morceaux.append("</table>")
    morceaux.append(f"<p>Généré par la console DevSecOps (scripts/console.py) le {datetime.now():%d/%m/%Y à %H:%M:%S}.</p>")
    fichier = f"{nom}-{datetime.now():%Y%m%d-%H%M%S}.html"
    (RAPPORTS / fichier).write_text("".join(morceaux), encoding="utf-8")
    return fichier


# ====================================================================== 1. architecture
SERVICES = [  # (bloc, nom, type de sonde, cible)
    ("application", "Roundcube", "http", f"{WEBMAIL}/"),
    ("application", "Traefik", "prom", 'up{job="traefik"}'),
    ("observabilite", "Prometheus", "http", f"{PROMETHEUS}/-/ready"),
    ("observabilite", "Grafana", "http", f"{GRAFANA}/api/health"),
    ("observabilite", "Loki", "http", f"{LOKI}/ready"),
    ("observabilite", "Tempo", "http", "http://127.0.0.1:3200/ready"),
    ("observabilite", "Alertmanager", "http", f"{ALERTMANAGER}/-/ready"),
    ("securite", "DefectDojo", "http", f"{DEFECTDOJO}/login"),
    ("deploiement", "Agent de déploiement", "prom", 'up{job="deploiement-agent"}'),
]


def sonder(service: tuple[str, str, str, str]) -> dict:
    bloc, nom, genre, cible = service
    debut = time.monotonic()
    if genre == "http":
        code, _ = http(cible, 3)
        ok = code is not None and 200 <= code < 400
        detail = f"HTTP {code}" if code else "injoignable"
    else:
        v = prom_valeur(cible)
        ok, detail = v == 1, ("cible Prometheus up" if v == 1 else "cible Prometheus down")
    return {"bloc": bloc, "nom": nom, "ok": ok, "detail": detail, "ms": round((time.monotonic() - debut) * 1000)}


def etat_architecture() -> dict:
    with concurrent.futures.ThreadPoolExecutor(len(SERVICES)) as ex:
        services = list(ex.map(sonder, SERVICES))
    cibles = prom("up")
    pipeline = {r["metric"].get("workflow"): float(r["value"][1]) for r in prom("security_pipeline_status")}
    return {"services": services, "up": sum(s["ok"] for s in services), "total": len(services),
            "cibles_up": sum(1 for c in cibles if c["value"][1] == "1"), "cibles": len(cibles),
            "pipeline": pipeline, "date": iso(time.time())}


# ====================================================================== 2. analyses de sécurité
MODELES = RACINE / "demo" / "phase11"
OUTILS_ANALYSE = ["gitleaks", "semgrep", "trivy-fs"]
CWE_PAR_OUTIL = {"gitleaks": "CWE-798"}


def preparer_sources(dossier: Path, variante: str) -> str | None:
    """Arbre minimal à analyser : le plugin (variante demandée), son activation et le Dockerfile."""
    plugin = dossier / "app" / "plugins" / "annuaire_demo"
    plugin.mkdir(parents=True)
    (dossier / "app" / "config").mkdir(parents=True)
    cle = secrets.token_urlsafe(32)          # clé FACTICE tirée au hasard, jamais affichée
    ajouter_secret(cle)
    modele = (MODELES / f"annuaire_demo.{variante}.php.modele").read_text(encoding="utf-8")
    (plugin / "annuaire_demo.php").write_text(modele.replace("{{CLE_FACTICE}}", cle), encoding="utf-8", newline="\n")
    shutil.copy(MODELES / "annuaire_demo.inc.php.modele", dossier / "app" / "config" / "annuaire_demo.inc.php")
    shutil.copy(RACINE / "app" / "Dockerfile", dossier / "app" / "Dockerfile")
    return cle if variante == "vulnerable" else None


def commandes_analyse(src: Path, regles: Path, sortie: Path) -> dict[str, list[str]]:
    vol_src = f"{src}:/src:ro"
    return {
        "gitleaks": ["docker", "run", "--rm", "-v", vol_src, "-v", f"{RACINE / 'security'}:/conf:ro",
                     "-v", f"{sortie / 'rapport-gitleaks'}:/out", IMAGES["gitleaks"], "dir", "/src",
                     "--config", "/conf/gitleaks.toml", "--redact", "--no-banner", "--exit-code", "0",
                     "--report-format", "json", "--report-path", "/out/gitleaks.json"],
        "semgrep": ["docker", "run", "--rm", "-v", vol_src, "-v", f"{regles}:/regles:ro",
                    "-v", f"{sortie / 'rapport-semgrep'}:/out", "-w", "/src", IMAGES["semgrep"],
                    "semgrep", "scan", "--metrics", "off", "--quiet", "--config", "p/php",
                    "--config", "p/owasp-top-ten", "--config", "p/secrets", "--config", "/regles",
                    "--json-output", "/out/semgrep.json", "."],
        "trivy-fs": ["docker", "run", "--rm", "-v", vol_src, "-v", "console-trivy-cache:/root/.cache/trivy",
                     "-v", f"{sortie / 'rapport-trivy-fs'}:/out", "-w", "/src", IMAGES["trivy"],
                     "fs", "--quiet", "--scanners", "vuln,misconfig", "--exit-code", "0",
                     "--format", "json", "--output", "/out/trivy-fs.json", "."],
    }


def cwe_semgrep(rapport: Path) -> dict[str, str]:
    """emplacement « chemin:ligne » -> CWE (métadonnée Semgrep)."""
    res = {}
    try:
        for r in json.loads(rapport.read_text(encoding="utf-8")).get("results", []):
            cwe = (r.get("extra", {}).get("metadata") or {}).get("cwe") or ""
            cwe = cwe[0] if isinstance(cwe, list) and cwe else cwe
            m = re.match(r"(CWE-\d+)", str(cwe))
            res[f"{r.get('path')}:{r.get('start', {}).get('line')}"] = m.group(1) if m else ""
    except (OSError, json.JSONDecodeError):
        pass
    return res


def politique_console() -> dict:
    """security/policy.yml tel quel, plus un profil « console » limité aux 3 outils lancés :
    mêmes seuils, mêmes exceptions, même lecture des rapports (évite « rapport manquant »)."""
    politique = yaml.safe_load((RACINE / "security" / "policy.yml").read_text(encoding="utf-8"))
    politique.setdefault("profils", {})["console"] = {"outils": OUTILS_ANALYSE}
    return politique


def evaluer_gate(dossier: Path, profil: str) -> dict:
    politique = politique_console()
    exc = (politique.get("exceptions") or {}).get("fichier", "security/exceptions.yml")
    ev = security_gate.evaluer(politique, dossier, RACINE / exc, date.today(), profil)
    raisons = [f"{r['valeur']} vulnérabilité(s) {r['severite'].upper()} : règle « {r['seuil']} »"
               for r in ev["regles"] if r["etat"] == "bloque"] + ev["erreurs"]
    avertissements = [f"{r['valeur']} {r['severite'].upper()} : à corriger"
                      for r in ev["regles"] if r["etat"] == "avertissement"]
    return {"bloque": ev["bloque"], "raisons": raisons, "avertissements": avertissements,
            "total": ev["total"], "outils": [{"outil": l["outil"], "libelle": l["libelle"], "effet": l["effet"],
                                              "compteurs": l["compteurs"]} for l in ev["lignes"]],
            "acceptes": len([e for e in ev["exceptions"] if e.get("etat", "").startswith("appliqu")]),
            "bloquants": ev["bloquants"]}


def importer_defectdojo(dossier: Path, tache: Tache) -> list[str]:
    """Réimport dans les tests de la pipeline Sécurité, comme demo_soutenance.py --preparer.

    Un engagement séparé donnerait deux tests de même titre, donc des séries en double dans
    l'exporter (security_findings{tool}) que Prometheus rejette. Le rapport Trivy image est
    absent : son test n'est pas touché. La prochaine exécution de main importée par
    defectdojo-sync (ou l'analyse de la version corrigée) clôture les failles de la démo."""
    import sync_defectdojo as sd   # import tardif : le module lit .env à l'usage
    dd, _ = sd.connecter(sd.lire_env())
    sha = sortie_de(["git", "rev-parse", "HEAD"]) or "0000000"
    run = {"createdAt": iso(time.time()), "headSha": sha, "databaseId": f"console-{int(time.time())}",
           "url": "http://127.0.0.1 (console DevSecOps)"}
    return sd.importer(dd, DEPOT, "security.yml", run, dossier, "console")


def analyse(variante: str) -> Callable[[Tache], None]:
    def action(tache: Tache) -> None:
        debut = time.monotonic()
        horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")
        sortie = DOSSIER / "analyses" / f"{variante}-{horodatage}"
        for sous in ("rapport-gitleaks", "rapport-semgrep", "rapport-trivy-fs"):
            (sortie / sous).mkdir(parents=True, exist_ok=True)
        src = Path(tempfile.mkdtemp(prefix="console-analyse-"))
        try:
            preparer_sources(src, variante)
            tache.journal(f"Plugin annuaire_demo, version {variante} : {len(list(src.rglob('*.*')))} fichiers à analyser")
            tache.journal("Gitleaks, Semgrep et Trivy fs lancés en parallèle (images de security.yml)")
            cmds = commandes_analyse(src, RACINE / "security" / "semgrep" / "regles", sortie)
            durees: dict[str, float] = {}

            def lancer(outil: str) -> tuple[str, int]:
                t0 = time.monotonic()
                code, _ = executer(cmds[outil], None, timeout=240)
                durees[outil] = round(time.monotonic() - t0, 1)
                tache.journal(f"{outil:9} terminé en {durees[outil]} s (code {code})")
                return outil, code

            with concurrent.futures.ThreadPoolExecutor(3) as ex:
                codes = dict(ex.map(lancer, OUTILS_ANALYSE))
        finally:
            shutil.rmtree(src, ignore_errors=True)
        # Aucune valeur secrète ne reste dans les rapports conservés (Semgrep cite la ligne).
        for f in sortie.rglob("*.json"):
            f.write_text(masquer(f.read_text(encoding="utf-8", errors="replace")), encoding="utf-8")
        duree_scan = round(time.monotonic() - debut, 1)
        tache.journal(f"Analyses terminées en {duree_scan} s ; application de la security gate")
        gate = evaluer_gate(sortie, "console")
        cwe = cwe_semgrep(sortie / "rapport-semgrep" / "semgrep.json")
        failles = []
        for r in gate.pop("bloquants"):
            emplacement = re.sub(r" \(commit \)$", "", r.emplacement).replace("/src/", "")
            failles.append({"outil": r.outil, "severite": r.severite.upper(), "regle": r.identifiant,
                            "titre": masquer(r.titre), "emplacement": emplacement,
                            "cwe": CWE_PAR_OUTIL.get(r.outil) or cwe.get(r.emplacement, "")})
        ordre = {s.upper(): i for i, s in enumerate(security_gate.SEVERITES)}
        failles.sort(key=lambda f: ordre.get(f["severite"], 9))
        decision = "BLOQUÉ" if gate["bloque"] else "AUTORISÉ"
        tache.journal(f"Décision de la gate : {decision}" + (f" ; {gate['raisons'][0]}" if gate["raisons"] else ""))
        fichier = ecrire_rapport(
            f"analyse-{variante}", f"Analyse du plugin annuaire_demo ({variante}) : {decision}",
            [("Failles bloquantes", ["Sévérité", "Outil", "Règle", "CWE", "Fichier:ligne", "Description"],
              [[f["severite"], f["outil"], f["regle"], f["cwe"], f["emplacement"], f["titre"]] for f in failles]),
             ("Par outil", ["Outil", "Effet", "Critical", "High", "Medium", "Low"],
              [[o["libelle"], o["effet"]] + [str((o["compteurs"] or {}).get(s, "—"))
                                             for s in ("critical", "high", "medium", "low")] for o in gate["outils"]])],
            [f"Décision : {decision}."] + gate["raisons"] + [
                f"Durée des analyses : {duree_scan} s ({', '.join(f'{k} {v} s' for k, v in durees.items())}).",
                "Images : " + ", ".join(IMAGES[o.split('-')[0]].split('@')[0] for o in OUTILS_ANALYSE) + ".",
                "Politique : security/policy.yml (seuils) et security/exceptions.yml (risques acceptés)."])
        resultat = {"variante": variante, "date": iso(time.time()), "duree_scan": duree_scan, "durees": durees,
                    "codes": codes, "decision": decision, "gate": gate, "failles": failles, "rapport": fichier,
                    "defectdojo": None, "prometheus": None}
        sauver("analyse", resultat)
        BUS.publier({"evenement": "resultat", "tache": "analyse"})
        # Puis DefectDojo (même engagement à chaque fois : la version corrigée clôture les failles)…
        tache.journal("Import dans DefectDojo (tests Gitleaks, Semgrep, Trivy fs de la pipeline Sécurité) …")
        try:
            lignes = importer_defectdojo(sortie, tache)
            for l in lignes:
                tache.journal(l.strip())
            resultat["defectdojo"] = [l.strip() for l in lignes]
        except BaseException as e:   # noqa: BLE001  (sys.exit du client DefectDojo)
            tache.journal(f"DefectDojo : échec ({e})")
            resultat["defectdojo"] = [f"échec : {e}"]
        sauver("analyse", resultat)
        BUS.publier({"evenement": "resultat", "tache": "analyse"})
        # … et Prometheus, alimenté par l'exporter (collecte toutes les 60 s).
        attendu = sum(1 for f in failles if f["severite"] == "CRITICAL")
        tache.journal("Attente de Prometheus (exporter de sécurité, collecte toutes les 60 s) …")
        limite = time.monotonic() + 100
        while time.monotonic() < limite:
            n = prom_valeur('sum(security_findings{severity="critical",tool=~"gitleaks|semgrep|trivy-fs"})', 0)
            last = prom_valeur('max(security_defectdojo_last_import_timestamp_seconds{tool=~"gitleaks|semgrep"})', 0)
            if last and last >= (ts_iso(resultat["date"]) or 0) - 5 and (n or 0) == attendu:
                resultat["prometheus"] = {"critical": n, "date": iso(time.time())}
                tache.journal(f"Prometheus à jour : {int(n or 0)} CRITICAL (gitleaks, semgrep, trivy-fs) ; "
                              "Grafana → Sécurité se met à jour")
                break
            time.sleep(5)
        else:
            tache.journal("Prometheus pas encore à jour : l'exporter collecte DefectDojo toutes les 60 s")
        sauver("analyse", resultat)
        BUS.publier({"evenement": "resultat", "tache": "analyse"})
    return action


# ====================================================================== 3. pipeline GitHub
CHECKS_OBLIGATOIRES = ("Security gate (politique de blocage)", "Tests", "Security gate DAST (ZAP)")


def lire_etat_demo() -> dict:
    try:
        return json.loads(ETAT_DEMO.read_text(encoding="utf-8")) if ETAT_DEMO.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def duree_s(debut: str | None, fin: str | None) -> int | None:
    a, b = ts_iso(debut), ts_iso(fin)
    return round(b - a) if a and b and b >= a else None


def infos_pr(numero: int | None) -> dict | None:
    if not numero:
        return None
    pr = gh_json("pr", "view", str(numero), "--repo", DEPOT, "--json",
                 "number,title,url,state,mergeStateStatus,mergedAt,createdAt,headRefName,headRefOid,statusCheckRollup")
    if not pr:
        return None
    jobs, vus = [], set()
    # Les plus récents d'abord ; un job par nom (les exécutions push et pull_request de la
    # même branche portent les mêmes jobs) ; les analyses du code scanning (sans workflow) sont
    # résumées par l'onglet Security de GitHub, pas ici.
    for c in sorted(pr.get("statusCheckRollup") or [], key=lambda c: c.get("startedAt") or "", reverse=True):
        if c.get("__typename") != "CheckRun" or not c.get("workflowName") or c.get("name") in vus:
            continue
        vus.add(c.get("name"))
        jobs.append({"obligatoire": c.get("name") in CHECKS_OBLIGATOIRES,"nom": c.get("name"), "workflow": c.get("workflowName"),
                     "conclusion": (c.get("conclusion") or c.get("status") or "").upper(),
                     "duree": duree_s(c.get("startedAt"), c.get("completedAt")), "url": c.get("detailsUrl")})
    jobs.sort(key=lambda j: (not j["obligatoire"], j["conclusion"] == "SUCCESS", j["nom"] or ""))
    rouges = sum(1 for j in jobs if j["conclusion"] in ("FAILURE", "CANCELLED", "TIMED_OUT"))
    return {"numero": pr["number"], "titre": pr["title"], "url": pr["url"], "etat": pr["state"],
            "fusion": pr.get("mergeStateStatus"), "fusionnee": pr.get("mergedAt"), "creee": pr.get("createdAt"),
            "branche": pr.get("headRefName"), "jobs": jobs, "rouges": rouges,
            "verts": sum(1 for j in jobs if j["conclusion"] == "SUCCESS"), "sha": pr.get("headRefOid", "")}


def derniere_pr(branche: str, etat: str = "all") -> int | None:
    prs = gh_json("pr", "list", "--repo", DEPOT, "--head", branche, "--state", etat, "--json", "number", "-L", "1")
    return prs[0]["number"] if prs else None


def etat_pipeline() -> dict:
    demo = lire_etat_demo()
    num_vuln = (demo.get("pr_vuln") or {}).get("number") or derniere_pr("demo-vulnerabilite")
    num_corr = (demo.get("pr_corr") or {}).get("number") or derniere_pr("demo-correction", "merged")
    with concurrent.futures.ThreadPoolExecutor(3) as ex:
        f_vuln, f_corr = ex.submit(infos_pr, num_vuln), ex.submit(infos_pr, num_corr)
        f_runs = ex.submit(gh_json, "run", "list", "--repo", DEPOT, "--branch", "main", "-L", "3", "--json",
                           "databaseId,workflowName,status,conclusion,createdAt,updatedAt,url,event,headSha")
        vuln, corr, runs = f_vuln.result(), f_corr.result(), f_runs.result() or []
    for r in runs:
        r["duree"] = duree_s(r.get("createdAt"), r.get("updatedAt"))
    if vuln:
        # PR créée par la préparation en cours (reports/demo/etat.json), sinon la dernière de la
        # branche (répétition précédente). Le run importé dans DefectDojo doit porter son SHA.
        vuln["source"] = "preparation" if demo.get("pr_vuln") else "historique"
        run = demo.get("run_vuln") if demo.get("pr_vuln") else None
        if run:
            vuln["run_importe"] = {**run, "conforme": bool(run.get("sha")) and run.get("sha") == vuln.get("sha")}
    return {"vulnerable": vuln, "corrigee": corr, "runs_main": runs, "preparation": demo.get("preparation"),
            "date": iso(time.time())}


def branches_demo_distantes() -> list[str]:
    sortie = sortie_de(["git", "ls-remote", "--heads", "origin", "demo-vulnerabilite"], 30)
    return [l.split("refs/heads/")[-1] for l in sortie.splitlines() if "refs/heads/" in l]


def action_pipeline(tache: Tache) -> None:
    # Gitleaks analyse l'historique de TOUTES les branches : tant que demo-vulnerabilite existe,
    # une exécution sur main verrait la clé factice et la gate bloquerait main (vécu le 7/12).
    if branches_demo_distantes():
        raise RuntimeError("refusé : la branche demo-vulnerabilite existe sur GitHub, Gitleaks y verrait la clé "
                           "factice et la pipeline de main serait rouge. Remettre à zéro d'abord.")
    tache.journal("gh workflow run security.yml --ref main (Sécurité → DAST → Publication → déploiement)")
    avant = time.time()
    code, _ = executer(["gh", "workflow", "run", "security.yml", "--repo", DEPOT, "--ref", "main"], tache, 60)
    if code != 0:
        raise RuntimeError("gh workflow run a échoué (gh auth status ?)")
    run_id, dernier = None, ""
    limite = time.monotonic() + 30 * 60
    while time.monotonic() < limite:
        time.sleep(10)
        if not run_id:
            runs = gh_json("run", "list", "--repo", DEPOT, "--workflow", "security.yml", "--event",
                           "workflow_dispatch", "-L", "1", "--json", "databaseId,createdAt,url") or []
            if runs and (ts_iso(runs[0]["createdAt"]) or 0) >= avant - 60:
                run_id = runs[0]["databaseId"]
                tache.journal(f"Exécution {run_id} : {runs[0]['url']}")
                sauver("pipeline-lancee", {"id": run_id, "url": runs[0]["url"], "date": iso(time.time())})
            continue
        run = gh_json("run", "view", str(run_id), "--repo", DEPOT, "--json", "status,conclusion,jobs") or {}
        resume = ", ".join(f"{j['name']} : {(j.get('conclusion') or j.get('status') or '').lower()}"
                           for j in run.get("jobs", []))
        if resume != dernier:
            tache.journal(resume)
            dernier = resume
        if run.get("status") == "completed":
            tache.journal(f"Sécurité terminée : {run.get('conclusion')} ; la suite de la chaîne démarre "
                          "si elle est verte (voir Actions)")
            CACHE.oublier("pipeline")
            return
    tache.journal("Suivi arrêté après 30 min (la pipeline continue sur GitHub)")


# ====================================================================== 4. DAST
ZAP_PREPARE = DOSSIER / "zap-prepare"
ZAP_LOCAL = DOSSIER / "zap-local"


def lire_zap(dossier: Path) -> dict | None:
    rapport = dossier / "rapport-zap" / "zap-report.json"
    meta = charger(f"{dossier.name}-meta") or {}
    if not rapport.exists():
        return None
    donnees = json.loads(rapport.read_text(encoding="utf-8"))
    alertes, par_risque = [], {"High": 0, "Medium": 0, "Low": 0, "Informational": 0}
    for site in donnees.get("site", []) or []:
        for a in site.get("alerts", []) or []:
            risque = str(a.get("riskdesc", "")).split(" ")[0] or "Informational"
            par_risque[risque] = par_risque.get(risque, 0) + 1
            alertes.append({"risque": risque, "nom": a.get("name") or a.get("alert"), "plugin": a.get("pluginid"),
                            "instances": int(a.get("count") or len(a.get("instances") or [])),
                            "cwe": f"CWE-{a['cweid']}" if str(a.get("cweid", "-1")) not in ("-1", "0", "") else ""})
    ordre = {"High": 0, "Medium": 1, "Low": 2, "Informational": 3}
    alertes.sort(key=lambda a: (ordre.get(a["risque"], 9), -a["instances"]))
    gate = evaluer_gate(dossier, "dast")
    gate.pop("bloquants", None)
    html_rapport = fichier_html_zap(dossier)
    return {"meta": meta, "par_risque": par_risque, "alertes": alertes[:12], "nb_alertes": len(alertes),
            "decision": "BLOQUÉ" if gate["bloque"] else "AUTORISÉ", "gate": gate, "html": html_rapport.name if html_rapport else None,
            "version_zap": donnees.get("@version")}


def fichier_html_zap(dossier: Path) -> Path | None:
    """Rapport complet (zap-report.html) de préférence au rapport du seul baseline."""
    fichiers = sorted((dossier / "rapport-zap").glob("*.html"), key=lambda p: p.name != "zap-report.html")
    return fichiers[0] if fichiers else None


def corrections_traefik() -> list[str]:
    conf = yaml.safe_load(_lire("traefik/dynamic.yml")) or {}
    entetes = (((conf.get("http") or {}).get("middlewares") or {}).get("security-headers") or {}).get("headers") or {}
    noms = {"contentTypeNosniff": "X-Content-Type-Options: nosniff", "referrerPolicy": "Referrer-Policy",
            "permissionsPolicy": "Permissions-Policy", "contentSecurityPolicy": "Content-Security-Policy",
            "frameDeny": "X-Frame-Options: DENY", "customFrameOptionsValue": "X-Frame-Options",
            "stsSeconds": "Strict-Transport-Security", "browserXssFilter": "X-XSS-Protection"}
    res = [noms.get(k, k) for k in entetes if k != "customResponseHeaders"]
    res += [f"{k} {'retiré' if v == '' else ''}".strip() for k, v in (entetes.get("customResponseHeaders") or {}).items()]
    return res


def requetes_loki(debut: float, fin: float) -> int | None:
    """Requêtes reçues par Traefik depuis l'hôte (ZAP local, réseau host) pendant le scan."""
    fenetre = max(int(fin - debut) + 30, 60)
    requete = (f'sum(count_over_time({{service="traefik",log_type="access"}} '
               f'|= "\\"ClientHost\\":\\"172.30.0.1\\"" [{fenetre}s]))')
    code, corps = http(f"{LOKI}/loki/api/v1/query?" + urllib.parse.urlencode({"query": requete, "time": str(int(fin + 15) * 10**9)}), 10)
    if code != 200:
        return None
    r = json.loads(corps).get("data", {}).get("result", [])
    return int(float(r[0]["value"][1])) if r else 0


def etat_dast() -> dict:
    return {"prepare": lire_zap(ZAP_PREPARE), "local": lire_zap(ZAP_LOCAL), "corrections": corrections_traefik(),
            "exceptions_zap": [e.get("reference") for e in (yaml.safe_load(_lire("security/exceptions.yml")) or {})
                               .get("exceptions", []) if "zap" in (e.get("outils") or [])],
            "date": iso(time.time())}


def telecharger_zap(tache: Tache) -> None:
    runs = gh_json("run", "list", "--repo", DEPOT, "--workflow", "deploy-dast.yml", "--branch", "main",
                   "--status", "success", "-L", "1", "--json", "databaseId,createdAt,updatedAt,url,headSha") or []
    if not runs:
        raise RuntimeError("aucune exécution réussie de deploy-dast.yml sur main")
    r = runs[0]
    tache.journal(f"Dernier DAST réussi sur main : exécution {r['databaseId']} ({r['createdAt']})")
    tmp = DOSSIER / "zap-prepare-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    code, _ = executer(["gh", "run", "download", str(r["databaseId"]), "--repo", DEPOT, "-n", "rapport-zap",
                        "-D", str(tmp / "rapport-zap")], tache, 180)
    if code != 0:
        raise RuntimeError("téléchargement de l'artefact rapport-zap impossible")
    shutil.rmtree(ZAP_PREPARE, ignore_errors=True)
    tmp.rename(ZAP_PREPARE)
    sauver("zap-prepare-meta", {"source": "GitHub Actions (deploy-dast.yml, main)", "run_id": r["databaseId"],
                                "url": r["url"], "commit": r["headSha"][:7], "date": r["updatedAt"],
                                "telecharge": iso(time.time())})
    tache.journal("Rapport ZAP préparé : " + str(ZAP_PREPARE / "rapport-zap"))


def action_zap_local(tache: Tache) -> None:
    sortie = DOSSIER / "zap-local-tmp" / "rapport-zap"
    shutil.rmtree(sortie.parent, ignore_errors=True)
    sortie.mkdir(parents=True)
    debut = time.time()
    tache.journal(f"ZAP baseline (passif, sans authentification) contre {WEBMAIL} — {IMAGES['zap'].split('@')[0]}")
    cmd = ["docker", "run", "--rm", "--network", "host", "-v", f"{sortie}:/zap/wrk", IMAGES["zap"],
           "zap-baseline.py", "-t", WEBMAIL, "-m", "1", "-I", "-J", "zap-report.json", "-r", "zap-report.html"]
    code, _ = executer(cmd, tache, 600)
    fin = time.time()
    if not (sortie / "zap-report.json").exists():
        raise RuntimeError(f"ZAP n'a pas produit de rapport (code {code})")
    shutil.rmtree(ZAP_LOCAL, ignore_errors=True)
    sortie.parent.rename(ZAP_LOCAL)
    vues = requetes_loki(debut, fin)
    sauver("zap-local-meta", {"source": f"ZAP baseline local contre {WEBMAIL}", "date": iso(fin),
                              "debut": iso(debut), "duree": round(fin - debut), "requetes_loki": vues})
    tache.journal(f"Terminé en {round(fin - debut)} s ; requêtes vues par Traefik dans Loki : {vues}")


# ====================================================================== 5. déploiement continu
def etat_deploiement() -> dict:
    journal = sortie_de(["docker", "compose", "-f", "docker-compose.deploiement.yml", "logs", "--no-color",
                         "--no-log-prefix", "--tail", "400", "agent-deploiement"], 30).splitlines()
    dernier = None
    for i in range(len(journal) - 1, -1, -1):
        m = re.match(r"(\S+) déploiement de (\w+) réussi", journal[i])
        if m:
            dernier = (i, m.group(1), m.group(2))
            break
    res: dict = {"journal": [masquer(l) for l in journal[-8:]], "date": iso(time.time())}
    if not dernier:
        return res
    i, quand, sha = dernier
    bloc = journal[max(0, i - 12):i + 1]
    signature = next((l for l in reversed(bloc) if "signature valide" in l), "")
    sondes = next((l for l in reversed(bloc) if "sondes après déploiement" in l), "")
    m_sondes = re.search(r"(\d+)/(\d+)", sondes)
    m_ident = re.search(r"\((https://[^)]+)\)", signature)
    res.update({"sha": sha, "deploye": quand, "signature": bool(signature),
                "identite": m_ident.group(1) if m_ident else "", "sondes": m_sondes.group(0) if m_sondes else "?",
                "sondes_ok": bool(m_sondes and m_sondes.group(1) == m_sondes.group(2)),
                "bloc": [masquer(l) for l in bloc[-6:]],
                "image": sortie_de(["docker", "inspect", "--format", "{{.Config.Image}}", "webmail-app-roundcube-1"])})
    commit = gh_json("api", f"repos/{DEPOT}/commits/{sha}", timeout=20) or {}
    pousse = ((commit.get("commit") or {}).get("committer") or {}).get("date")
    res["pousse"] = pousse
    res["duree_push_prod"] = duree_s(pousse, quand)
    runs = gh_json("run", "list", "--repo", DEPOT, "--commit", commit.get("sha", sha), "--json",
                   "workflowName,conclusion,createdAt,updatedAt,url", "-L", "10") or []
    res["etapes"] = [{"workflow": r["workflowName"], "conclusion": r.get("conclusion"),
                      "duree": duree_s(r["createdAt"], r["updatedAt"]), "url": r["url"]}
                     for r in sorted(runs, key=lambda r: r["createdAt"])]
    res["url_commit"] = f"{GITHUB}/commit/{sha}"
    return res


# ====================================================================== 6. charge (k6)
def requetes_charge(testid: str) -> dict:
    sel = f'testid="{testid}"'
    return {
        "p95_ms": f"1000 * histogram_quantile(0.95, sum(rate(k6_http_req_duration_seconds{{{sel}}}[30s])))",
        "erreurs_pct": f"100 * avg(k6_http_req_failed_rate{{{sel}}})",
        "vus": f"sum(k6_vus{{{sel}}})",
        "req_s": f"sum(rate(k6_http_reqs_total{{{sel}}}[30s]))",
        "cpu_roundcube_pct": f'100 * sum(rate(container_cpu_usage_seconds_total{{{SVC}="roundcube"}}[1m]))',
        "ram_roundcube_mo": f'sum(container_memory_working_set_bytes{{{SVC}="roundcube"}}) / 1048576',
        "cpu_vm_pct": '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[1m])))',
        "ram_vm_pct": "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)",
    }


def mesures_charge(testid: str | None) -> dict:
    res = {}
    for cle, requete in requetes_charge(testid or "aucun").items():
        if not testid and cle in ("p95_ms", "erreurs_pct", "vus", "req_s"):
            continue
        v = prom_valeur(requete)
        res[cle] = None if v is None else round(v, 1)
    return res


def lien_grafana_k6(debut: float, fin: float | None, testid: str) -> str:
    a = int((debut - 60) * 1000)
    b = int(((fin or time.time()) + 60) * 1000)
    return f"{GRAFANA}/d/dsw-k6?from={a}&to={b}&var-testid={urllib.parse.quote(testid)}"


def action_k6(tache: Tache) -> None:
    testid = f"console-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    debut = time.time()
    sauver("charge", {"testid": testid, "debut": iso(debut), "en_cours": True})
    tache.journal(f"k6 : 20 utilisateurs virtuels pendant 30 s (testid {testid})")
    cmd = ["docker", "compose", "-f", "docker-compose.observability.yml", "run", "--rm", "--no-deps",
           "-e", "PROFIL=smoke", "-e", "K6_NO_COLOR=true", "--entrypoint", "k6", "k6", "run",
           "--vus", "20", "--duration", "30s", "--tag", f"testid={testid}", "--summary-export",
           f"/results/{testid}.json", "/scripts/scenario.js"]
    code, _ = executer(cmd, tache, 240)
    fin = time.time()
    resume = {}
    try:
        resume = json.loads((RESULTATS_K6 / f"{testid}.json").read_text(encoding="utf-8")).get("metrics", {})
    except (OSError, json.JSONDecodeError):
        tache.journal("Résumé k6 introuvable")
    duree = resume.get("http_req_duration", {})
    res = {"testid": testid, "debut": iso(debut), "fin": iso(fin), "en_cours": False, "code": code,
           "p95_ms": round(duree.get("p(95)", 0), 1), "p50_ms": round(duree.get("med", 0), 1),
           "erreurs_pct": round(100 * (resume.get("http_req_failed", {}).get("value") or 0), 2),
           "requetes": int(resume.get("http_reqs", {}).get("count") or 0),
           "req_s": round(resume.get("http_reqs", {}).get("rate") or 0, 1),
           "checks_pct": round(100 * (resume.get("checks", {}).get("value") or 0), 2),
           "seuils_ok": code == 0, "grafana": lien_grafana_k6(debut, fin, testid)}
    res["pics"] = {cle: (lambda v: None if v is None else round(v, 1))(
        prom_valeur(f"max_over_time(({requete})[{int(fin - debut) + 30}s:5s])"))
        for cle, requete in requetes_charge(testid).items() if cle.startswith(("cpu", "ram"))}
    res["rapport"] = ecrire_rapport(
        "k6", f"Test de charge k6 (20 VU, 30 s) — {testid}",
        [("Résultats", ["Mesure", "Valeur", "Objectif"],
          [["Latence p95", f"{res['p95_ms']} ms", "< 800 ms"], ["Latence médiane", f"{res['p50_ms']} ms", ""],
           ["Requêtes", str(res["requetes"]), ""], ["Débit", f"{res['req_s']} req/s", ""],
           ["Erreurs HTTP", f"{res['erreurs_pct']} %", "< 1 %"], ["Vérifications réussies", f"{res['checks_pct']} %", "> 99 %"]]
          + [[k, str(v), ""] for k, v in res["pics"].items()])],
        [f"Seuils k6 : {'respectés' if res['seuils_ok'] else 'NON respectés'}.", f"Grafana : {res['grafana']}"])
    sauver("charge", res)
    tache.journal(f"p95 {res['p95_ms']} ms, erreurs {res['erreurs_pct']} %, {res['requetes']} requêtes "
                  f"({'seuils respectés' if res['seuils_ok'] else 'seuils dépassés'})")


def etat_charge() -> dict:
    dernier = charger("charge") or {}
    en_cours = bool(TACHES.get("k6") and TACHES["k6"].fin is None)
    direct = mesures_charge(dernier.get("testid") if en_cours else None)
    if en_cours and dernier.get("debut"):
        dernier["grafana"] = lien_grafana_k6(ts_iso(dernier["debut"]) or time.time(), None, dernier["testid"])
    return {"dernier": dernier, "en_cours": en_cours, "direct": direct, "date": iso(time.time())}


# ====================================================================== 7. sécurité observée
def dernier_email() -> dict | None:
    domaine, mdp = ENV.get("MAIL_DOMAIN", "webmail.local"), ENV.get("ALERT_MAILBOX_PASSWORD")
    if not mdp:
        return None
    try:
        with imaplib.IMAP4("127.0.0.1", 3143, timeout=5) as imap:
            imap.login(f"alertes@{domaine}", mdp)
            imap.select("INBOX", readonly=True)
            _, donnees = imap.search(None, "ALL")
            ids = donnees[0].split()
            if not ids:
                return {"nombre": 0}
            _, msg = imap.fetch(ids[-1], "(BODY.PEEK[HEADER.FIELDS (SUBJECT DATE)])")
            entetes = email.message_from_bytes(msg[0][1])  # type: ignore[index]
            sujet = str(email.header.make_header(email.header.decode_header(entetes.get("Subject", ""))))
            quand = email.utils.parsedate_to_datetime(entetes.get("Date")) if entetes.get("Date") else None
            return {"nombre": len(ids), "sujet": masquer(sujet), "date": quand.isoformat() if quand else None}
    except (OSError, imaplib.IMAP4.error, IndexError, TypeError, ValueError):
        return None


def etat_observee() -> dict:
    findings: dict[str, dict[str, int]] = {}
    for r in prom("security_findings"):
        sev, outil = r["metric"].get("severity", "?"), r["metric"].get("tool", "?")
        findings.setdefault(sev.upper(), {})[outil] = int(float(r["value"][1]))
    acceptes = prom_valeur("sum(security_findings_risk_accepted)", 0)
    code, corps = http(f"{ALERTMANAGER}/api/v2/alerts?active=true&silenced=false&inhibited=false")
    alertes = []
    if code == 200:
        for a in json.loads(corps):
            l = a.get("labels", {})
            alertes.append({"nom": l.get("alertname") + (f" ({l['tool']})" if l.get("tool") else ""), "severite": (l.get("severity") or "").upper(),
                            "debut": a.get("startsAt"), "resume": masquer((a.get("annotations") or {}).get("summary", ""))})
    ordre = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
    alertes.sort(key=lambda a: ordre.get(a["severite"], 9))
    return {"findings": findings, "acceptes": int(acceptes or 0), "alertes": alertes, "email": dernier_email(),
            "liens": {"defectdojo": f"{DEFECTDOJO}/finding/open", "alertmanager": ALERTMANAGER,
                      "grafana": f"{GRAFANA}/d/dsw-securite?from=now-30m&to=now&refresh=10s", "webmail": WEBMAIL,
                      "prometheus": f"{PROMETHEUS}/alerts"},
            "date": iso(time.time())}


# ====================================================================== préparation de la soutenance
class _Memoire(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def memoire_hote() -> dict | None:
    if sys.platform != "win32":
        return None
    m = _Memoire()
    m.dwLength = ctypes.sizeof(_Memoire)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):  # type: ignore[attr-defined]
        return None
    return {"total_gio": round(m.ullTotalPhys / 2**30, 1), "libre_gio": round(m.ullAvailPhys / 2**30, 1),
            "charge_pct": int(m.dwMemoryLoad)}


def etat_preparation() -> dict:
    archi = CACHE.obtenir("architecture", 10, etat_architecture)
    pipe = CACHE.obtenir("pipeline", 30, etat_pipeline)
    zap = lire_zap(ZAP_PREPARE)
    mem = memoire_hote()
    vuln, corr = pipe.get("vulnerable") or {}, pipe.get("corrigee") or {}
    age_zap = time.time() - (ts_iso((zap or {}).get("meta", {}).get("date")) or 0)
    points = [
        {"libelle": "Tous les services sont UP", "ok": archi["up"] == archi["total"],
         "detail": f"{archi['up']}/{archi['total']} services, {archi['cibles_up']}/{archi['cibles']} cibles Prometheus"},
        {"libelle": "PR vulnérable préparée : ouverte, rouge, fusion bloquée",
         "ok": vuln.get("etat") == "OPEN" and vuln.get("rouges", 0) > 0 and vuln.get("fusion") == "BLOCKED",
         "detail": f"PR #{vuln.get('numero', '?')} : {vuln.get('etat', 'absente')}, {vuln.get('rouges', 0)} job(s) rouge(s), "
                   f"fusion {vuln.get('fusion', '?')}"},
        {"libelle": "PR corrigée : verte et fusionnée", "ok": bool(corr.get("fusionnee")),
         "detail": f"PR #{corr.get('numero', '?')} : {corr.get('etat', 'absente')}, {corr.get('verts', 0)} job(s) vert(s)"},
        {"libelle": "Scan ZAP récent (moins de 24 h)", "ok": bool(zap) and age_zap < 86400,
         "detail": f"exécution du {zap['meta'].get('date', '?')}" if zap else "pas encore téléchargé"},
        {"libelle": "RAM disponible sur l'hôte (≥ 4 Gio libres)", "ok": bool(mem) and mem["libre_gio"] >= 4,
         "detail": f"{mem['libre_gio']} Gio libres sur {mem['total_gio']} ({mem['charge_pct']} % utilisés)" if mem else "inconnue"},
    ]
    return {"points": points, "pret": all(p["ok"] for p in points), "date": iso(time.time())}


def action_preparer(tache: Tache) -> None:
    tache.journal("1/3  python scripts/demo_soutenance.py --preparer (≈ 5 min)")
    code, _ = executer([sys.executable, "scripts/demo_soutenance.py", "--preparer", "--sans-navigateur"], tache, 1800,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    if code != 0:
        tache.journal(f"demo_soutenance.py --preparer : code {code} (voir ci-dessus ; déjà préparé ?)")
    tache.journal("2/3  Rapport ZAP du dernier DAST de main (GitHub Actions)")
    try:
        telecharger_zap(tache)
    except RuntimeError as e:
        tache.journal(f"ZAP : {e}")
    tache.journal("3/3  Base de vulnérabilités de Trivy en cache (analyse en direct plus rapide)")
    executer(["docker", "run", "--rm", "-v", "console-trivy-cache:/root/.cache/trivy", IMAGES["trivy"],
              "image", "--download-db-only", "--quiet"], tache, 300)
    for cle in ("pipeline", "architecture"):
        CACHE.oublier(cle)
    BUS.publier({"evenement": "resultat", "tache": "demo"})


def archiver_resultats_console() -> str | None:
    """Résultats de la console (analyse, charge, ZAP local) rangés à part : la console repart vide.
    Le rapport ZAP préparé (dernier DAST de main) est conservé."""
    noms = [n for n in ("analyse.json", "charge.json", "pipeline-lancee.json", "zap-local-meta.json", "zap-local")
            if (DOSSIER / n).exists()]
    if not noms:
        return None
    archive = DOSSIER / f"archive-{datetime.now():%Y%m%d-%H%M%S}"
    archive.mkdir(parents=True)
    for n in noms:
        (DOSSIER / n).rename(archive / n)
    return archive.name


def action_remise(tache: Tache) -> None:
    tache.journal("1/2  python scripts/remise_a_zero_demo.py (PR et branches de démo, main si le plugin y est, "
                  "DefectDojo, boîte alertes@, état ; ≈ 15 min si une PR de retrait est nécessaire)")
    code, _ = executer([sys.executable, "scripts/remise_a_zero_demo.py"], tache, 3600,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    if code != 0:
        raise RuntimeError(f"remise_a_zero_demo.py : code {code} (voir le journal)")
    archive = archiver_resultats_console()
    tache.journal(f"2/2  Résultats de la console archivés : reports/console/{archive}" if archive
                  else "2/2  Aucun résultat de la console à archiver")
    for cle in ("pipeline", "architecture", "preparation", "observee"):
        CACHE.oublier(cle)
    BUS.publier({"evenement": "resultat", "tache": "demo"})


def etat_bandeau() -> dict:
    """Bandeau du haut : préparation ou remise à zéro en cours, prêt, ou points à faire."""
    t = TACHES.get("demo")
    if t and t.fin is None:
        texte = "Préparation en cours" if t.action == "preparer" else "Remise à zéro en cours"
        return {"etat": "en-cours", "texte": texte, "depuis": iso(t.debut)}
    prep = CACHE.obtenir("preparation", 10, etat_preparation)
    a_faire = [p["libelle"] for p in prep["points"] if not p["ok"]]
    if not a_faire:
        return {"etat": "pret", "texte": "Prêt pour la démo"}
    return {"etat": "pas-pret", "texte": f"Pas prêt : {len(a_faire)} point(s) à faire", "details": a_faire}


# ====================================================================== application Flask
ACTIONS: dict[str, tuple[str, Callable[[Tache], None]]] = {   # liste blanche : nom -> (verrou, fonction)
    "analyse-vulnerable": ("analyse", analyse("vulnerable")),
    "analyse-corrigee": ("analyse", analyse("corrige")),
    "pipeline-complete": ("pipeline", action_pipeline),
    "zap-prepare": ("zap-prepare", telecharger_zap),
    "zap-local": ("zap-local", action_zap_local),
    "k6": ("k6", action_k6),
    "preparer": ("demo", action_preparer),          # même verrou : jamais en même temps
    "remise-a-zero": ("demo", action_remise),
}
ETATS: dict[str, tuple[float, Callable[[], dict]]] = {   # lecture seule, mises en cache
    "architecture": (5, etat_architecture),
    "analyse": (0, lambda: {"resultat": charger("analyse")}),
    "pipeline": (30, etat_pipeline),
    "dast": (5, etat_dast),
    "deploiement": (60, etat_deploiement),
    "charge": (2, etat_charge),
    "observee": (10, etat_observee),
    "preparation": (10, etat_preparation),
    "bandeau": (0, etat_bandeau),
}
TACHES_PAR_ETAPE = {"analyse": ["analyse"], "pipeline": ["pipeline"], "dast": ["zap-prepare", "zap-local"],
                    "charge": ["k6"], "preparation": ["demo"]}
MOTIF_RAPPORT = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}\.html$")


def creer_app(port: int) -> Flask:
    app = Flask(__name__, template_folder=str(RACINE / "console" / "templates"),
                static_folder=str(RACINE / "console" / "static"), static_url_path="/static")
    app.config["JETON_CSRF"] = secrets.token_urlsafe(32)
    hotes = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origines = {f"http://{h}" for h in hotes}

    @app.before_request
    def controles():
        if request.host not in hotes:                      # DNS rebinding
            abort(403)
        if request.method == "POST":
            origine = request.headers.get("Origin")
            if origine is not None and origine not in origines:
                abort(403)
            jeton = request.headers.get("X-Jeton-CSRF", "")
            if not secrets.compare_digest(jeton, app.config["JETON_CSRF"]):
                abort(403)

    @app.after_request
    def entetes(reponse: Response):
        reponse.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["X-Frame-Options"] = "DENY"
        reponse.headers["Referrer-Policy"] = "no-referrer"
        reponse.headers["Cache-Control"] = "no-store"
        return reponse

    @app.get("/")
    def index():
        return render_template("index.html", jeton=app.config["JETON_CSRF"], depot=DEPOT)

    @app.get("/api/construction")
    def construction():
        return jsonify(CONSTRUCTION)

    @app.get("/api/etat/<etape>")
    def etat(etape: str):
        if etape not in ETATS:
            abort(404)
        duree, calcul = ETATS[etape]
        donnees = dict(CACHE.obtenir(etape, duree, calcul) if duree else calcul())
        donnees["taches"] = {t: etat_tache(t) for t in TACHES_PAR_ETAPE.get(etape, [])}
        return jsonify(donnees)

    @app.post("/api/action/<nom>")
    def action(nom: str):
        if nom not in ACTIONS:
            abort(404)
        verrou, fonction = ACTIONS[nom]
        if not demarrer(verrou, fonction, nom):
            return jsonify({"ok": False, "message": "Une exécution de ce type est déjà en cours."}), 409
        return jsonify({"ok": True, "tache": verrou}), 202

    @app.get("/api/flux")
    def flux():
        q = BUS.abonner()

        def generer():
            try:
                yield "retry: 3000\n\n"
                while True:
                    try:
                        evt = q.get(timeout=15)
                        yield f"data: {json.dumps(evt, ensure_ascii=False)}\n\n"
                    except queue.Empty:
                        yield ": battement\n\n"
            finally:
                BUS.desabonner(q)

        return Response(generer(), mimetype="text/event-stream", headers={"X-Accel-Buffering": "no"})

    @app.get("/rapports/<nom>")
    def rapport(nom: str):
        if not MOTIF_RAPPORT.match(nom):
            abort(404)
        return send_from_directory(RAPPORTS, nom, as_attachment=True)

    @app.get("/rapports/zap/<source>")
    def rapport_zap(source: str):
        dossiers = {"prepare": ZAP_PREPARE, "local": ZAP_LOCAL}
        if source not in dossiers:
            abort(404)
        fichier = fichier_html_zap(dossiers[source])
        if not fichier:
            abort(404)
        return send_from_directory(fichier.parent, fichier.name, as_attachment=True,
                                   download_name=f"zap-{source}.html")

    return app


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--sans-navigateur", action="store_true")
    a = p.parse_args()
    DOSSIER.mkdir(parents=True, exist_ok=True)
    app = creer_app(a.port)
    url = f"http://{HOTE}:{a.port}/"
    print(f"Console DevSecOps : {url}  (Ctrl+C pour arrêter ; écoute sur {HOTE} uniquement)")
    if not a.sans_navigateur:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    app.run(host=HOTE, port=a.port, debug=False, threaded=True, use_reloader=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
