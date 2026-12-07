#!/usr/bin/env python3
"""Agent de déploiement continu du webmail, en mode « pull » (phase 10 bis).

Le dépôt GitHub est public : un runner auto-hébergé sur le PC exécuterait le code de
n'importe quelle pull request. C'est donc le PC qui va chercher les nouvelles versions ;
GitHub n'a aucun accès entrant.

Boucle (toutes les INTERVALLE secondes) :
  1. lit l'empreinte de l'étiquette « main » de l'image sur ghcr.io (API du registre) ;
  2. si elle est nouvelle (ni déployée, ni déjà refusée), vérifie la signature Sigstore :
     seule l'identité du workflow publication.yml sur main est acceptée (cosign verify) ;
  3. télécharge l'image PAR EMPREINTE (le contenu vérifié est celui déployé) ;
  4. recrée le conteneur roundcube avec docker compose (projet webmail-app, sans toucher
     aux autres services) et attend son contrôle de santé ;
  5. vérifie la santé par les sondes blackbox (page de connexion fonctionnelle, à travers
     Traefik) : NB_SONDES sondes espacées ; échec si moins de SEUIL_SONDES réussissent
     ou si la dernière échoue ;
  6. en cas d'échec : retour arrière automatique vers l'image précédente (vérifiée à son
     tour), et l'empreinte est mise sur liste noire (pas de boucle de redéploiement) ;
  7. chaque déploiement crée une annotation Grafana (région début -> fin, étiquettes
     deploiement + résultat), visible sur les tableaux de bord ;
  8. expose ses métriques sur :9130 (Prometheus, job deploiement-agent).

L'image déployée est aussi écrite dans .env (ROUNDCUBE_IMAGE) : un « docker compose up »
lancé à la main depuis le PC garde la même version au lieu de reconstruire l'image locale.

Usage : python agent.py            (boucle)
        python agent.py --une-fois (un seul cycle, pour les tests)
Bibliothèque standard uniquement ; binaires docker, docker compose et cosign dans l'image.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# ------------------------------------------------------------------ configuration
DEPOT_IMAGE = os.environ.get("IMAGE_DEPOT", "ghcr.io/adam-mabrouk/devsecops-webmail/webmail-roundcube")
ETIQUETTE = os.environ.get("ETIQUETTE", "main")
IDENTITE = os.environ.get(
    "IDENTITE_SIGNATURE",
    "https://github.com/Adam-Mabrouk/devsecops-webmail/.github/workflows/publication.yml@refs/heads/main")
EMETTEUR = os.environ.get("EMETTEUR_OIDC", "https://token.actions.githubusercontent.com")
INTERVALLE = int(os.environ.get("INTERVALLE", "60"))
DOSSIER_DEPOT = Path(os.environ.get("DOSSIER_DEPOT", "/depot"))
FICHIER_ENV = DOSSIER_DEPOT / ".env"
FICHIER_COMPOSE = DOSSIER_DEPOT / "docker-compose.app.yml"
PROJET = os.environ.get("PROJET_COMPOSE", "webmail-app")
SERVICE = os.environ.get("SERVICE", "roundcube")
FICHIER_ETAT = Path(os.environ.get("FICHIER_ETAT", "/etat/etat.json"))
BLACKBOX = os.environ.get("BLACKBOX_URL", "http://blackbox-exporter:9115")
SONDES = [  # (module blackbox, cible) : le parcours réel, à travers Traefik
    ("http_webmail_contenu", "http://traefik:80/?_task=login"),
    ("http_2xx", "http://traefik:80/"),
]
NB_SONDES = int(os.environ.get("NB_SONDES", "6"))
SEUIL_SONDES = int(os.environ.get("SEUIL_SONDES", "5"))
PAUSE_SONDES = float(os.environ.get("PAUSE_SONDES", "10"))
# Traefik contrôle Roundcube toutes les 15 s : on lui laisse le temps de voir le nouveau conteneur.
ATTENTE_AVANT_SONDES = float(os.environ.get("ATTENTE_AVANT_SONDES", "20"))
GRAFANA = os.environ.get("GRAFANA_URL", "http://grafana:3000")
PORT_METRIQUES = int(os.environ.get("PORT_METRIQUES", "9130"))

ACCEPT_MANIFESTES = ", ".join([
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
])


def journal(message: str) -> None:
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), message, flush=True)


# ------------------------------------------------------------------ fichiers
def lire_env(fichier: Path | None = None) -> dict[str, str]:
    fichier = fichier or FICHIER_ENV
    env = {}
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            if "=" in ligne and not ligne.lstrip().startswith("#"):
                cle, valeur = ligne.split("=", 1)
                env[cle.strip()] = valeur.strip()
    return env


def ecrire_variable_env(cle: str, valeur: str, fichier: Path | None = None) -> None:
    """Remplace (ou ajoute) CLE=valeur. Écriture en place : .env est un fichier monté seul,
    un renommage atomique casserait le montage."""
    fichier = fichier or FICHIER_ENV
    lignes = fichier.read_text(encoding="utf-8").splitlines() if fichier.exists() else []
    nouvelles, vu = [], False
    for ligne in lignes:
        if ligne.startswith(f"{cle}="):
            if not vu:
                nouvelles.append(f"{cle}={valeur}")
            vu = True
        else:
            nouvelles.append(ligne)
    if not vu:
        nouvelles.append(f"{cle}={valeur}")
    with open(fichier, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(nouvelles) + "\n")


def charger_etat(fichier: Path | None = None) -> dict:
    fichier = fichier or FICHIER_ETAT
    if fichier.exists():
        try:
            return json.loads(fichier.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            journal(f"état illisible ({fichier}) : on repart de zéro")
    return {"deploye": None, "historique": [], "rejetes": []}


def sauver_etat(etat: dict, fichier: Path | None = None) -> None:
    fichier = fichier or FICHIER_ETAT
    fichier.parent.mkdir(parents=True, exist_ok=True)
    tmp = fichier.with_suffix(".tmp")
    tmp.write_text(json.dumps(etat, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(fichier)


# ------------------------------------------------------------------ registre (ghcr.io)
def decouper_reference(depot: str) -> tuple[str, str]:
    """ghcr.io/proprietaire/depot/image -> (ghcr.io, proprietaire/depot/image)."""
    registre, _, nom = depot.partition("/")
    return registre, nom


def jeton_registre(registre: str, nom: str, identifiants: tuple[str, str] | None = None) -> str:
    """Jeton de lecture anonyme (paquet public) ; identifiants facultatifs (paquet privé)."""
    url = f"https://{registre}/token?" + urllib.parse.urlencode({"scope": f"repository:{nom}:pull",
                                                                  "service": registre})
    req = urllib.request.Request(url)
    if identifiants:
        req.add_header("Authorization", "Basic " + base64.b64encode(":".join(identifiants).encode()).decode())
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["token"]


def empreinte_etiquette(depot: str, etiquette: str, identifiants: tuple[str, str] | None = None) -> str:
    registre, nom = decouper_reference(depot)
    jeton = jeton_registre(registre, nom, identifiants)
    req = urllib.request.Request(f"https://{registre}/v2/{nom}/manifests/{etiquette}", method="HEAD",
                                 headers={"Authorization": f"Bearer {jeton}", "Accept": ACCEPT_MANIFESTES})
    with urllib.request.urlopen(req, timeout=30) as r:
        empreinte = r.headers.get("Docker-Content-Digest", "")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", empreinte):
        raise RuntimeError(f"empreinte invalide pour {depot}:{etiquette} : {empreinte!r}")
    return empreinte


# ------------------------------------------------------------------ commandes
def executer(cmd: list[str], env: dict | None = None, delai: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=delai,
                          env={**os.environ, **(env or {})})


def verifier_signature(reference: str) -> tuple[bool, str]:
    r = executer(["cosign", "verify", "--certificate-identity", IDENTITE,
                  "--certificate-oidc-issuer", EMETTEUR, reference], delai=180)
    lignes = (r.stderr or r.stdout).strip().splitlines()
    return r.returncode == 0, lignes[-1] if lignes else ""


def image_actuelle() -> str | None:
    """Image (référence) du conteneur roundcube en service, telle que compose l'a créé."""
    r = executer(["docker", "ps", "--filter", f"label=com.docker.compose.project={PROJET}",
                  "--filter", f"label=com.docker.compose.service={SERVICE}", "--format", "{{.Image}}"])
    lignes = [l for l in r.stdout.split() if l]
    return lignes[0] if lignes else None


def revision_image(reference: str) -> str:
    r = executer(["docker", "image", "inspect", reference, "--format",
                  '{{ index .Config.Labels "org.opencontainers.image.revision" }}'])
    return r.stdout.strip() if r.returncode == 0 else ""


def compose_up(reference: str) -> tuple[bool, str]:
    """Recrée uniquement le service roundcube avec l'image donnée, et attend sa santé."""
    cmd = ["docker", "compose", "--project-name", PROJET, "--project-directory", str(DOSSIER_DEPOT),
           "-f", str(FICHIER_COMPOSE), "--env-file", str(FICHIER_ENV),
           "up", "-d", "--no-deps", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "180", SERVICE]
    r = executer(cmd, env={"ROUNDCUBE_IMAGE": reference}, delai=300)
    sortie = (r.stderr + r.stdout).strip()
    return r.returncode == 0, sortie[-500:]


# ------------------------------------------------------------------ santé
def sonde(module: str, cible: str) -> bool:
    url = f"{BLACKBOX}/probe?" + urllib.parse.urlencode({"module": module, "target": cible})
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            texte = r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return False
    return re.search(r"^probe_success 1(\.0)?$", texte, re.M) is not None


def decision_sante(resultats: list[bool], seuil: int = SEUIL_SONDES) -> bool:
    """Assez de sondes réussies, et la dernière réussie (pas de dégradation en cours)."""
    return bool(resultats) and sum(resultats) >= seuil and resultats[-1]


def verifier_sante(attente: float = ATTENTE_AVANT_SONDES) -> tuple[bool, list[bool]]:
    time.sleep(attente)
    resultats = []
    for i in range(NB_SONDES):
        resultats.append(all(sonde(m, c) for m, c in SONDES))
        if i < NB_SONDES - 1:
            time.sleep(PAUSE_SONDES)
    return decision_sante(resultats), resultats


# ------------------------------------------------------------------ Grafana
def annoter(debut: float, fin: float, texte: str, etiquettes: list[str]) -> None:
    env = lire_env()
    utilisateur, mot_de_passe = env.get("GRAFANA_ADMIN_USER"), env.get("GRAFANA_ADMIN_PASSWORD")
    if not (utilisateur and mot_de_passe):
        journal("annotation Grafana impossible : identifiants absents de .env")
        return
    corps = json.dumps({"time": int(debut * 1000), "timeEnd": int(fin * 1000),
                        "tags": ["deploiement", *etiquettes], "text": texte}).encode()
    req = urllib.request.Request(f"{GRAFANA}/api/annotations", data=corps, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": "Basic " + base64.b64encode(f"{utilisateur}:{mot_de_passe}".encode()).decode()})
    try:
        urllib.request.urlopen(req, timeout=15).read()
    except (urllib.error.URLError, OSError) as e:
        journal(f"annotation Grafana impossible : {e}")


# ------------------------------------------------------------------ métriques
class Metriques:
    def __init__(self):
        self.verrou = threading.Lock()
        self.total = {"succes": 0, "retour_arriere": 0, "signature_refusee": 0, "echec_retour_arriere": 0}
        self.dernier = {}
        self.info = {"image": "", "revision": ""}
        self.derniere_verification = 0.0
        self.erreurs_registre = 0

    def resultat(self, resultat: str) -> None:
        with self.verrou:
            self.total[resultat] = self.total.get(resultat, 0) + 1
            self.dernier[resultat] = time.time()

    def texte(self) -> str:
        with self.verrou:
            l = ["# HELP deploiement_total Déploiements tentés par l'agent, par résultat.",
                 "# TYPE deploiement_total counter"]
            l += [f'deploiement_total{{resultat="{k}"}} {v}' for k, v in sorted(self.total.items())]
            l += ["# HELP deploiement_dernier_timestamp_seconds Heure du dernier déploiement, par résultat.",
                  "# TYPE deploiement_dernier_timestamp_seconds gauge"]
            l += [f'deploiement_dernier_timestamp_seconds{{resultat="{k}"}} {v}' for k, v in sorted(self.dernier.items())]
            l += ["# HELP deploiement_info Version du webmail en service (déployée par l'agent).",
                  "# TYPE deploiement_info gauge",
                  f'deploiement_info{{image="{self.info["image"]}",revision="{self.info["revision"]}"}} 1',
                  "# HELP deploiement_verification_registre_timestamp_seconds Dernière lecture réussie du registre.",
                  "# TYPE deploiement_verification_registre_timestamp_seconds gauge",
                  f"deploiement_verification_registre_timestamp_seconds {self.derniere_verification}",
                  "# HELP deploiement_erreurs_registre_total Lectures du registre en échec.",
                  "# TYPE deploiement_erreurs_registre_total counter",
                  f"deploiement_erreurs_registre_total {self.erreurs_registre}"]
            return "\n".join(l) + "\n"


METRIQUES = Metriques()


class Gestionnaire(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 (API de http.server)
        if self.path != "/metrics":
            self.send_error(404)
            return
        corps = METRIQUES.texte().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *args):  # pas de journal par requête de Prometheus
        pass


# ------------------------------------------------------------------ cycle
def cycle(etat: dict) -> str | None:
    """Un passage de la boucle. Renvoie le résultat d'un éventuel déploiement."""
    env = lire_env()
    identifiants = (env["GHCR_UTILISATEUR"], env["GHCR_JETON"]) if env.get("GHCR_JETON") else None
    try:
        empreinte = empreinte_etiquette(DEPOT_IMAGE, ETIQUETTE, identifiants)
    except (urllib.error.URLError, OSError, RuntimeError, KeyError, json.JSONDecodeError) as e:
        METRIQUES.erreurs_registre += 1
        journal(f"registre illisible : {e}")
        return None
    METRIQUES.derniere_verification = time.time()
    deja = (etat.get("deploye") or {}).get("empreinte")
    if empreinte == deja or empreinte in etat.get("rejetes", []):
        return None

    reference = f"{DEPOT_IMAGE}@{empreinte}"
    debut = time.time()
    journal(f"nouvelle version : {DEPOT_IMAGE}:{ETIQUETTE} -> {empreinte}")

    ok, detail = verifier_signature(reference)
    if not ok:
        journal(f"signature REFUSÉE ({detail}) : version ignorée")
        etat.setdefault("rejetes", []).append(empreinte)
        sauver_etat(etat)
        METRIQUES.resultat("signature_refusee")
        annoter(debut, time.time(), f"Déploiement refusé : signature invalide ({empreinte[:19]})",
                ["signature-refusee"])
        return "signature_refusee"
    journal(f"signature valide ({IDENTITE})")

    r = executer(["docker", "pull", "-q", reference], delai=900)
    if r.returncode != 0:
        journal(f"téléchargement impossible : {r.stderr.strip()[-300:]}")
        return None   # nouvel essai au prochain cycle (réseau)
    revision = revision_image(reference)
    courte = revision[:7] or empreinte[7:19]
    precedente = (etat.get("deploye") or {}).get("reference") or image_actuelle()
    journal(f"déploiement de {courte} (précédente : {precedente})")

    ok, detail = compose_up(reference)
    resultats: list[bool] = []
    if ok:
        ok, resultats = verifier_sante()
        journal(f"sondes après déploiement : {sum(resultats)}/{len(resultats)} réussies -> "
                f"{'santé OK' if ok else 'ÉCHEC'}")
    else:
        journal(f"le conteneur n'est pas devenu sain : {detail}")

    if ok:
        etat["deploye"] = {"empreinte": empreinte, "reference": reference, "revision": revision, "depuis": time.time()}
        etat.setdefault("historique", []).append({**etat["deploye"], "resultat": "succes"})
        etat["historique"] = etat["historique"][-50:]
        sauver_etat(etat)
        ecrire_variable_env("ROUNDCUBE_IMAGE", reference)
        METRIQUES.info = {"image": reference, "revision": revision}
        METRIQUES.resultat("succes")
        annoter(debut, time.time(), f"Déploiement de {courte} réussi (sondes {sum(resultats)}/{len(resultats)})",
                ["succes", courte])
        journal(f"déploiement de {courte} réussi")
        return "succes"

    # ---- retour arrière
    etat.setdefault("rejetes", []).append(empreinte)
    etat.setdefault("historique", []).append({"empreinte": empreinte, "reference": reference, "revision": revision,
                                              "depuis": time.time(), "resultat": "retour_arriere"})
    sauver_etat(etat)
    if not precedente:
        journal("aucune version précédente connue : retour arrière impossible")
        METRIQUES.resultat("echec_retour_arriere")
        annoter(debut, time.time(), f"Déploiement de {courte} en échec, aucune version précédente",
                ["echec", courte])
        return "echec_retour_arriere"
    journal(f"RETOUR ARRIÈRE vers {precedente}")
    ok_retour, detail = compose_up(precedente)
    if ok_retour:
        ok_retour, resultats_retour = verifier_sante()
        journal(f"sondes après retour arrière : {sum(resultats_retour)}/{len(resultats_retour)}")
    resultat = "retour_arriere" if ok_retour else "echec_retour_arriere"
    METRIQUES.resultat(resultat)
    annoter(debut, time.time(),
            f"Déploiement de {courte} annulé : sondes {sum(resultats)}/{len(resultats)} ; "
            f"retour arrière vers {precedente.split('@')[-1][:19]} {'réussi' if ok_retour else 'EN ÉCHEC'}",
            ["retour-arriere", courte])
    return resultat


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--une-fois", action="store_true", help="un seul cycle, puis sortie")
    a = p.parse_args()
    etat = charger_etat()
    deploye = etat.get("deploye") or {}
    METRIQUES.info = {"image": deploye.get("reference", image_actuelle() or ""), "revision": deploye.get("revision", "")}
    if not a.une_fois:
        serveur = ThreadingHTTPServer(("0.0.0.0", PORT_METRIQUES), Gestionnaire)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
    journal(f"agent démarré : {DEPOT_IMAGE}:{ETIQUETTE}, toutes les {INTERVALLE} s ; "
            f"en service : {METRIQUES.info['image'] or 'inconnu'}")
    while True:
        try:
            cycle(etat)
        except Exception as e:  # l'agent ne doit jamais s'arrêter sur une erreur imprévue
            journal(f"erreur inattendue : {type(e).__name__}: {e}")
        if a.une_fois:
            return 0
        time.sleep(INTERVALLE)


if __name__ == "__main__":
    sys.exit(main())
