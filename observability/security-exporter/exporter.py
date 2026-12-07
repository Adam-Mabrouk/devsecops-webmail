#!/usr/bin/env python3
"""Exporter Prometheus des métriques de sécurité (phase 9).

Relie la partie sécurité (GitHub Actions, DefectDojo) à la partie observabilité :

  DefectDojo (API v2, compte sans droits d'administration)
    security_findings{severity, tool}           vulnérabilités ACTIVES : ni doublon, ni corrigée,
                                                ni risque accepté (exceptions.yml reportées
                                                par scripts/sync_defectdojo.py)
    security_findings_risk_accepted{tool}       vulnérabilités couvertes par une exception
    security_defectdojo_last_import_timestamp_seconds{tool}
  security/exceptions.yml (monté en lecture seule)
    security_exceptions_active                  exceptions non expirées
    security_exception_expiry_timestamp_seconds{reference, outils}
    security_exceptions_next_expiry_timestamp_seconds
  API GitHub (dépôt public) : avec GITHUB_TOKEN (jeton à granularité fine, limité à ce dépôt,
  .env uniquement) le quota passe à 5 000 requêtes/h ; sans jeton, 60 requêtes/h par IP.
  Requêtes conditionnelles ETag : les réponses 304 ne sont pas décomptées.
    security_pipeline_status{workflow}          1 = succès, 0 = échec (dernière exécution terminée sur main)
    security_pipeline_last_run_timestamp_seconds{workflow}
    security_pipeline_duration_seconds{workflow}
    security_pipeline_info{workflow, conclusion, commit, run_id}
  Fonctionnement
    security_exporter_source_up{source}         1 = dernière collecte réussie
    security_exporter_last_success_timestamp_seconds{source}

Les sources sont interrogées en tâche de fond (DefectDojo toutes les 60 s, GitHub toutes les
300 s) ; /metrics sert la dernière photographie : un scrape ne déclenche aucun appel externe.
Une source en panne garde ses dernières valeurs et passe security_exporter_source_up à 0.
Bibliothèque standard + PyYAML ; l'exporter n'émet que des requêtes GET.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

DD_URL = os.environ.get("DD_URL", "http://defectdojo:8080").rstrip("/")
DD_TOKEN = os.environ.get("DD_TOKEN", "")
DD_PRODUIT = os.environ.get("DD_PRODUIT", "Webmail Roundcube")
GITHUB_DEPOT = os.environ.get("GITHUB_DEPOT", "Adam-Mabrouk/devsecops-webmail")
GITHUB_BRANCHE = os.environ.get("GITHUB_BRANCHE", "main")
# Facultatif : sans jeton, l'API publique limite à 60 requêtes/h par IP (partagées avec gh,
# les scripts et le navigateur de l'hôte) et SourceSecuriteInjoignable peut se déclencher.
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
WORKFLOWS = [w.strip() for w in os.environ.get("WORKFLOWS", "security.yml,deploy-dast.yml").split(",") if w.strip()]
EXCEPTIONS = os.environ.get("EXCEPTIONS", "/config/exceptions.yml")
INTERVALLE_DD = int(os.environ.get("INTERVALLE_DD", "60"))
INTERVALLE_GH = int(os.environ.get("INTERVALLE_GH", "300"))
PORT = int(os.environ.get("PORT", "9120"))

# Titre du test DefectDojo (scripts/sync_defectdojo.py) -> libellé « tool » (security/policy.yml)
OUTILS = {"Gitleaks": "gitleaks", "Semgrep": "semgrep", "Trivy fs": "trivy-fs",
          "Trivy image": "trivy-image", "ZAP": "zap"}
SEVERITES = ("Critical", "High", "Medium", "Low", "Info")
UA = "webmail-devsecops-security-exporter"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("security-exporter")

verrou = threading.Lock()
series: dict[str, list[str]] = {}          # source -> lignes d'exposition
etat: dict[str, tuple[int, float]] = {}    # source -> (up, dernier succès)


# ------------------------------------------------------------------ format Prometheus
def echapper(v: str) -> str:
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def ligne(nom: str, valeur: float, **etiquettes: str) -> str:
    lbl = ",".join(f'{k}="{echapper(v)}"' for k, v in etiquettes.items())
    return f"{nom}{{{lbl}}} {valeur}" if lbl else f"{nom} {valeur}"


AIDE = {
    "security_findings": ("gauge", "Vulnérabilités actives dans DefectDojo (hors doublons, corrigées, risques acceptés)."),
    "security_findings_risk_accepted": ("gauge", "Vulnérabilités couvertes par une acceptation de risque (exceptions.yml)."),
    "security_defectdojo_last_import_timestamp_seconds": ("gauge", "Date du dernier import dans DefectDojo, par outil."),
    "security_exceptions_active": ("gauge", "Exceptions de security/exceptions.yml non expirées."),
    "security_exception_expiry_timestamp_seconds": ("gauge", "Date d'expiration de chaque exception (00:00 UTC)."),
    "security_exceptions_next_expiry_timestamp_seconds": ("gauge", "Expiration la plus proche parmi les exceptions actives."),
    "security_pipeline_status": ("gauge", "Dernière exécution terminée du workflow sur main : 1 succès, 0 échec."),
    "security_pipeline_last_run_timestamp_seconds": ("gauge", "Début de la dernière exécution terminée du workflow."),
    "security_pipeline_duration_seconds": ("gauge", "Durée de la dernière exécution terminée du workflow."),
    "security_pipeline_info": ("gauge", "Détails de la dernière exécution (conclusion, commit, identifiant)."),
    "security_exporter_source_up": ("gauge", "1 si la dernière collecte de la source a réussi."),
    "security_exporter_last_success_timestamp_seconds": ("gauge", "Date de la dernière collecte réussie de la source."),
}


def exposition() -> str:
    with verrou:
        lignes = [l for lst in series.values() for l in lst]
        for source, (up, succes) in etat.items():
            lignes.append(ligne("security_exporter_source_up", up, source=source))
            if succes:
                lignes.append(ligne("security_exporter_last_success_timestamp_seconds", succes, source=source))
    sortie = []
    for nom, (type_, aide) in AIDE.items():
        corps = [l for l in lignes if l.split("{")[0].split(" ")[0] == nom]
        if corps:
            sortie += [f"# HELP {nom} {aide}", f"# TYPE {nom} {type_}", *corps]
    return "\n".join(sortie) + "\n"


def publier(source: str, lignes: list[str] | None) -> None:
    with verrou:
        if lignes is None:      # échec : on garde les dernières valeurs connues
            etat[source] = (0, etat.get(source, (0, 0.0))[1])
        else:
            series[source] = lignes
            etat[source] = (1, time.time())


# ------------------------------------------------------------------ HTTP sortant (GET uniquement)
def get_json(url: str, entetes: dict[str, str]) -> tuple[int, dict | None, dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **entetes})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r), dict(r.headers)
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, None, dict(e.headers)
        raise


def ts(iso: str | None) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() if iso else 0.0


# ------------------------------------------------------------------ DefectDojo
def dd(chemin: str, **params) -> dict:
    url = f"{DD_URL}/api/v2/{chemin}?{urllib.parse.urlencode(params)}"
    return get_json(url, {"Authorization": f"Token {DD_TOKEN}"})[1]


def collecter_defectdojo() -> list[str]:
    produits = dd("products/", name=DD_PRODUIT, limit=1)["results"]
    if not produits:
        log.warning("produit « %s » absent de DefectDojo (lancer scripts/sync_defectdojo.py)", DD_PRODUIT)
        return []
    produit = produits[0]["id"]
    lignes = []
    for eng in dd("engagements/", product=produit, limit=100)["results"]:
        for test in dd("tests/", engagement=eng["id"], limit=100)["results"]:
            outil = OUTILS.get(test["title"])
            if not outil:
                continue
            base = {"test": test["id"], "duplicate": "false", "limit": 1}
            for sev in SEVERITES:
                n = dd("findings/", active="true", severity=sev, **base)["count"]
                lignes.append(ligne("security_findings", n, severity=sev.lower(), tool=outil))
            n = dd("findings/", risk_accepted="true", **base)["count"]
            lignes.append(ligne("security_findings_risk_accepted", n, tool=outil))
            imports = dd("test_imports/", test=test["id"], ordering="-created", limit=1)["results"]
            quand = ts(imports[0]["created"]) if imports else ts(test.get("updated"))
            lignes.append(ligne("security_defectdojo_last_import_timestamp_seconds", quand, tool=outil))
    return lignes


# ------------------------------------------------------------------ exceptions.yml
def collecter_exceptions() -> list[str]:
    with open(EXCEPTIONS, encoding="utf-8") as f:
        exceptions = (yaml.safe_load(f) or {}).get("exceptions") or []
    aujourdhui = date.today()
    lignes, actives = [], []
    for e in exceptions:
        exp = e["expiration"] if isinstance(e["expiration"], date) else date.fromisoformat(str(e["expiration"]))
        quand = datetime(exp.year, exp.month, exp.day, tzinfo=timezone.utc).timestamp()
        lignes.append(ligne("security_exception_expiry_timestamp_seconds", quand, reference=e["reference"],
                            outils=",".join(e.get("outils") or ["tous"])))
        if exp >= aujourdhui:      # même règle que security_gate.py : valide jusqu'au jour inclus
            actives.append(quand)
    lignes.append(ligne("security_exceptions_active", len(actives)))
    if actives:
        lignes.append(ligne("security_exceptions_next_expiry_timestamp_seconds", min(actives)))
    return lignes


# ------------------------------------------------------------------ GitHub (jeton facultatif)
cache_gh: dict[str, tuple[str, dict]] = {}   # workflow -> (ETag, dernière réponse)


def collecter_github() -> list[str]:
    lignes = []
    for wf in WORKFLOWS:
        url = (f"https://api.github.com/repos/{GITHUB_DEPOT}/actions/workflows/{wf}/runs?"
               + urllib.parse.urlencode({"branch": GITHUB_BRANCHE, "status": "completed", "per_page": 1}))
        etag, precedent = cache_gh.get(wf, ("", {}))
        entetes_req = {"If-None-Match": etag} if etag else {}
        if GITHUB_TOKEN:
            entetes_req["Authorization"] = f"Bearer {GITHUB_TOKEN}"
        code, corps, entetes = get_json(url, entetes_req)
        if code == 304:
            corps = precedent
        else:
            cache_gh[wf] = (entetes.get("ETag", ""), corps)
        log.debug("GitHub %s : %s, quota restant %s", wf, code, entetes.get("X-RateLimit-Remaining"))
        runs = (corps or {}).get("workflow_runs") or []
        if not runs:
            continue
        r = runs[0]
        debut, fin = ts(r.get("run_started_at") or r["created_at"]), ts(r["updated_at"])
        lignes += [
            ligne("security_pipeline_status", 1 if r["conclusion"] == "success" else 0, workflow=wf),
            ligne("security_pipeline_last_run_timestamp_seconds", debut, workflow=wf),
            ligne("security_pipeline_duration_seconds", max(fin - debut, 0), workflow=wf),
            ligne("security_pipeline_info", 1, workflow=wf, conclusion=r["conclusion"] or "inconnue",
                  commit=r["head_sha"][:7], run_id=str(r["id"])),
        ]
    return lignes


# ------------------------------------------------------------------ boucles et serveur
def boucle(source: str, collecte, intervalle: int) -> None:
    while True:
        try:
            publier(source, collecte())
        except Exception as e:    # une source en panne ne doit pas arrêter les autres
            log.warning("collecte %s en échec : %s", source, e)
            publier(source, None)
        time.sleep(intervalle)


class Gestionnaire(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/metrics":
            corps, type_ = exposition().encode(), "text/plain; version=0.0.4; charset=utf-8"
        elif self.path == "/":
            corps, type_ = b"security-exporter : voir /metrics\n", "text/plain; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *args):   # pas une ligne de journal par scrape
        pass


def main() -> None:
    if not DD_TOKEN:
        log.warning("DD_TOKEN vide : la source DefectDojo restera en échec")
    log.info("API GitHub %s", "authentifiée (jeton fourni)" if GITHUB_TOKEN else "anonyme (60 requêtes/h par IP)")
    for source, fonction, intervalle in (("defectdojo", collecter_defectdojo, INTERVALLE_DD),
                                         ("exceptions", collecter_exceptions, INTERVALLE_DD),
                                         ("github", collecter_github, INTERVALLE_GH)):
        threading.Thread(target=boucle, args=(source, fonction, intervalle), daemon=True, name=source).start()
    log.info("écoute sur :%d (DefectDojo %s, dépôt %s, workflows %s)", PORT, DD_URL, GITHUB_DEPOT, WORKFLOWS)
    ThreadingHTTPServer(("0.0.0.0", PORT), Gestionnaire).serve_forever()


if __name__ == "__main__":
    main()
