#!/usr/bin/env python3
"""Webhook Alertmanager -> issues GitHub (phase 10 bis, gestion des incidents).

Alertmanager envoie ici les alertes de sévérité critical (route dédiée, « continue » : les
e-mails partent toujours). Pour chaque alerte :
  - firing   : ouvre une issue « [Incident] <titre> » (étiquettes incident, critical, domaine),
               sauf si une issue ouverte existe déjà pour la même alerte (empreinte) ;
  - resolved : ajoute un commentaire (fin, durée) et ferme l'issue.
L'empreinte (fingerprint) d'Alertmanager identifie une alerte : elle est écrite dans le corps
de l'issue (commentaire HTML), ce qui permet de retrouver l'issue sans base de données, même
après un redémarrage du conteneur.

Jeton GitHub : variable GITHUB_TOKEN (fichier .env uniquement, jamais dans le dépôt), droits
Issues en écriture sur ce dépôt. Service sans port publié : seul Alertmanager (webmail-net)
l'appelle. Métriques Prometheus sur /metrics.
Bibliothèque standard uniquement.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEPOT = os.environ.get("GITHUB_DEPOT", "Adam-Mabrouk/devsecops-webmail")
API = os.environ.get("GITHUB_API", "https://api.github.com").rstrip("/")
JETON = os.environ.get("GITHUB_TOKEN", "")
PORT = int(os.environ.get("PORT", "9131"))
RUNBOOKS = os.environ.get("RUNBOOKS_URL", f"https://github.com/{DEPOT}/blob/main/docs/runbooks")
ETIQUETTES = {  # nom -> (couleur, description), créées au besoin
    "incident": ("b60205", "Incident ouvert automatiquement par Alertmanager"),
    "critical": ("d93f0b", "Alerte de sévérité critical"),
}
MARQUE = re.compile(r"<!-- empreinte-alerte: ([0-9a-f]+) -->")
VERROU = threading.Lock()   # une alerte à la fois : pas de doublon si deux envois se croisent
COMPTEURS = {"ouverte": 0, "fermee": 0, "deja_ouverte": 0, "deja_fermee": 0, "erreur": 0}


def journal(message: str) -> None:
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), message, flush=True)


class GitHub:
    def __init__(self, jeton: str, depot: str = DEPOT, api: str = API):
        self.jeton, self.depot, self.api = jeton, depot, api

    def appel(self, methode: str, chemin: str, donnees: dict | None = None):
        req = urllib.request.Request(
            f"{self.api}/{chemin.lstrip('/')}", method=methode,
            data=json.dumps(donnees).encode() if donnees is not None else None,
            headers={"Authorization": f"Bearer {self.jeton}", "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "incidents-github",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            contenu = r.read()
            return json.loads(contenu) if contenu else None

    def issues_ouvertes(self) -> dict[str, dict]:
        """Issues ouvertes étiquetées incident, par empreinte d'alerte."""
        res = {}
        page = 1
        while True:
            lot = self.appel("GET", f"repos/{self.depot}/issues?labels=incident&state=open&per_page=100&page={page}")
            for issue in lot:
                m = MARQUE.search(issue.get("body") or "")
                if m:
                    res[m.group(1)] = issue
            if len(lot) < 100:
                return res
            page += 1

    def assurer_etiquette(self, nom: str, couleur: str, description: str) -> None:
        try:
            self.appel("GET", f"repos/{self.depot}/labels/{urllib.request.quote(nom)}")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            self.appel("POST", f"repos/{self.depot}/labels", {"name": nom, "color": couleur, "description": description})


# ------------------------------------------------------------------ contenu des issues
def titre_issue(alerte: dict) -> str:
    a, l = alerte.get("annotations", {}), alerte.get("labels", {})
    titre = a.get("titre") or l.get("alertname", "Alerte")
    cible = l.get("service") or l.get("container_label_com_docker_compose_service") or l.get("cible")
    return f"[Incident] {titre}" + (f" — {cible}" if cible else "")


def corps_issue(alerte: dict) -> str:
    a, l = alerte.get("annotations", {}), alerte.get("labels", {})
    nom = l.get("alertname", "")
    etiquettes = "\n".join(f"| `{k}` | `{v}` |" for k, v in sorted(l.items()))
    return f"""## {a.get('titre', nom)}

**{a.get('resume', '')}**

{a.get('description', '')}

| | |
|---|---|
| Alerte | `{nom}` (sévérité **{l.get('severity', '?')}**, domaine {l.get('domaine', '?')}) |
| Début | {alerte.get('startsAt', '?')} (UTC) |
| Procédure (runbook) | [docs/runbooks/{nom}.md]({RUNBOOKS}/{nom}.md) |
| Tableau de bord | {a.get('dashboard', '—')} (sur le poste de supervision) |
| Règle | {alerte.get('generatorURL', '—')} |

<details><summary>Labels de l'alerte</summary>

| Label | Valeur |
|---|---|
{etiquettes}

</details>

Issue ouverte automatiquement par Alertmanager (`observability/incidents-github/`). Elle sera
commentée puis fermée à la résolution de l'alerte. Consigner ici le diagnostic et les actions.

<!-- empreinte-alerte: {alerte.get('fingerprint', '')} -->
"""


def duree(debut: str, fin: str) -> str:
    def lire(t: str) -> float:
        t = re.sub(r"\.\d+", "", t).replace("Z", "+00:00")
        return time.mktime(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S"))
    try:
        s = int(lire(fin) - lire(debut))
    except ValueError:
        return "?"
    return f"{s // 3600} h {s % 3600 // 60:02d} min {s % 60:02d} s" if s >= 3600 else f"{s // 60} min {s % 60:02d} s"


# ------------------------------------------------------------------ traitement
def traiter(gh: GitHub, charge: dict) -> list[str]:
    actions = []
    with VERROU:
        ouvertes = None
        for alerte in charge.get("alerts", []):
            l = alerte.get("labels", {})
            if l.get("severity") != "critical" or not alerte.get("fingerprint"):
                continue
            if ouvertes is None:
                ouvertes = gh.issues_ouvertes()
            empreinte = alerte["fingerprint"]
            existante = ouvertes.get(empreinte)
            if alerte.get("status") == "firing":
                if existante:
                    COMPTEURS["deja_ouverte"] += 1
                    continue
                for nom, (couleur, description) in ETIQUETTES.items():
                    gh.assurer_etiquette(nom, couleur, description)
                domaine = l.get("domaine")
                if domaine:
                    gh.assurer_etiquette(domaine, "5319e7", f"Domaine {domaine}")
                issue = gh.appel("POST", f"repos/{gh.depot}/issues", {
                    "title": titre_issue(alerte), "body": corps_issue(alerte),
                    "labels": ["incident", "critical"] + ([domaine] if domaine else [])})
                ouvertes[empreinte] = issue
                COMPTEURS["ouverte"] += 1
                actions.append(f"issue #{issue['number']} ouverte : {l.get('alertname')}")
            else:
                if not existante:
                    COMPTEURS["deja_fermee"] += 1
                    continue
                numero = existante["number"]
                gh.appel("POST", f"repos/{gh.depot}/issues/{numero}/comments", {"body": (
                    f"✅ Alerte **résolue** le {alerte.get('endsAt', '?')} (UTC), après "
                    f"{duree(alerte.get('startsAt', ''), alerte.get('endsAt', ''))}. Fermeture automatique.\n\n"
                    f"Avant de considérer l'incident clos : cause, correction, et prévention "
                    f"(voir la section « Après l'incident » du [runbook]({RUNBOOKS}/{l.get('alertname')}.md)).")})
                gh.appel("PATCH", f"repos/{gh.depot}/issues/{numero}", {"state": "closed", "state_reason": "completed"})
                ouvertes.pop(empreinte, None)
                COMPTEURS["fermee"] += 1
                actions.append(f"issue #{numero} fermée : {l.get('alertname')}")
    return actions


class Gestionnaire(BaseHTTPRequestHandler):
    gh: GitHub = None

    def _repondre(self, code: int, corps: bytes = b"", type_: str = "text/plain; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):  # noqa: N802
        if self.path != "/metrics":
            self._repondre(404)
            return
        lignes = ["# HELP incidents_github_total Actions du webhook sur les issues GitHub.",
                  "# TYPE incidents_github_total counter"]
        lignes += [f'incidents_github_total{{action="{k}"}} {v}' for k, v in sorted(COMPTEURS.items())]
        self._repondre(200, ("\n".join(lignes) + "\n").encode(), "text/plain; version=0.0.4; charset=utf-8")

    def do_POST(self):  # noqa: N802
        if self.path != "/alertmanager":
            self._repondre(404)
            return
        try:
            longueur = int(self.headers.get("Content-Length", "0"))
            if longueur > 1_000_000:
                self._repondre(413)
                return
            charge = json.loads(self.rfile.read(longueur))
            for action in traiter(self.gh, charge):
                journal(action)
            self._repondre(200, b"ok")
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            COMPTEURS["erreur"] += 1
            journal(f"échec : {type(e).__name__}: {e}")
            self._repondre(500, b"erreur")   # Alertmanager réessaiera

    def log_message(self, *args):
        pass


def main() -> int:
    if not JETON:
        sys.exit("GITHUB_TOKEN manquant (fichier .env)")
    Gestionnaire.gh = GitHub(JETON)
    journal(f"webhook prêt sur :{PORT}/alertmanager -> issues de {DEPOT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Gestionnaire).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
