#!/usr/bin/env python3
"""Lance un profil de test de charge k6 puis en calcule les résultats (phase 10).

    python scripts/test_charge.py smoke charge stress pic     # lance et analyse
    python scripts/test_charge.py --analyser stress-20261206-120000   # réanalyse

Pour chaque profil :
  1. empêche la mise en veille de Windows (une veille fige la VM Docker et fausse les
     durées : constaté au premier essai, une requête « durait » 1 h 04) ;
  2. vide INBOX et Sent du compte de test (IMAP) et y dépose un e-mail : chaque profil
     part du même état, la boîte ne grossit pas d'un test à l'autre ;
  3. lance k6 (service « k6 » de docker-compose.observability.yml) ; la sortie du
     terminal est enregistrée dans load-tests/k6/results/<testid>.txt ;
  4. calcule, à partir du résumé k6 et de Prometheus : VU max, requêtes/s, p50/p95/p99,
     taux d'erreur, CPU et RAM max de Roundcube, PostgreSQL, Traefik et GreenMail,
     alertes déclenchées ; pour stress et pic, les mêmes mesures palier par palier et le
     point de rupture. Résultat : <testid>-analyse.json et .md (même dossier).
     S'y ajoutent, lus dans les journaux des conteneurs (docker logs) : les refus de
     connexion de PostgreSQL (« too many clients ») et les OutOfMemoryError de GreenMail.

Option --vider-paliers (stress) : au début de chaque palier, la boîte de test est allégée
(INBOX réduite aux 100 e-mails les plus récents, Sent vidé), pour que la taille de la boîte
ne s'ajoute pas à la charge (phase 10, optimisation). Les 100 plus récents sont gardés : la
liste affichée par Roundcube (page 1, 50 e-mails) n'en contient pas d'autres, un VU ne tente
donc jamais d'ouvrir un e-mail qui vient d'être supprimé.

Bibliothèque standard uniquement.
"""
from __future__ import annotations

import argparse
import datetime as dt
import imaplib
import json
import math
import os
import smtplib
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from email.message import EmailMessage
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
RESULTATS = RACINE / "load-tests" / "k6" / "results"
PROMETHEUS = os.environ.get("PROMETHEUS_URL", "http://127.0.0.1:9090")
SVC = "container_label_com_docker_compose_service"
SERVICES = {"roundcube": "Roundcube", "db": "PostgreSQL", "traefik": "Traefik", "mailserver": "GreenMail"}
SLO_P95 = 0.8      # s
SLO_ERREURS = 0.01

# Paliers analysés séparément (même découpage que load-tests/k6/scenario.js) :
# (nom, début, fin) en secondes depuis le début du scénario. On ne garde que la fin de
# chaque palier (60 s), après la montée, pour mesurer un régime établi.
PALIERS = {
    "smoke": [("1 VU", 0, 60)],
    "charge": [("20 VU (palier)", 120, 240)],
    "stress": [(f"{v} VU", i * 120 + 60, i * 120 + 120)
               for i, v in enumerate([20, 40, 60, 80, 100, 130, 160, 200])],
    "stresscourt": [("40 VU", 60, 120), ("80 VU", 180, 240), ("100 VU", 300, 360), ("130 VU", 420, 660)],
    "pic": [("avant le pic (5 VU)", 25, 80), ("pic (150 VU)", 110, 160),
            ("après le pic (5 VU)", 190, 250)],
}


def journal(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def empecher_veille() -> None:
    if sys.platform == "win32":
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)


def lire_env() -> dict[str, str]:
    env = {}
    for ligne in (RACINE / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in ligne and not ligne.lstrip().startswith("#"):
            k, v = ligne.split("=", 1)
            env[k.strip()] = v.strip()
    return env


# ------------------------------------------------------------ boîte de test
def reinitialiser_boite(env: dict[str, str]) -> None:
    adresse = f"{env['TEST_USER_LOGIN']}@{env['MAIL_DOMAIN']}"
    supprimes = 0
    # Par lots de 200, avec reprise : après un stress, GreenMail coupe la connexion sur un
    # « STORE 1:* » portant sur plus de 1 000 messages (constaté).
    for _ in range(20):
        try:
            with imaplib.IMAP4("127.0.0.1", 3143) as imap:
                imap.login(adresse, env["TEST_USER_PASSWORD"])
                restants = 0
                for dossier in ("INBOX", "Sent"):
                    if imap.select(dossier)[0] != "OK":
                        continue
                    _, ids = imap.search(None, "ALL")
                    n = len(ids[0].split())
                    if n:
                        lot = min(n, 200)
                        imap.store(f"1:{lot}", "+FLAGS", "\\Deleted")
                        imap.expunge()
                        supprimes += lot
                        restants += n - lot
                if not restants:
                    break
        except (imaplib.IMAP4.abort, OSError) as exc:
            journal(f"IMAP : {exc}, nouvel essai")
            time.sleep(3)
    else:
        sys.exit("impossible de vider la boîte de test")
    msg = EmailMessage()
    msg["From"], msg["To"] = f"alertes@{env['MAIL_DOMAIN']}", adresse
    msg["Subject"] = "Bienvenue (e-mail de départ du test de charge)"
    msg.set_content("E-mail déposé avant chaque test de charge : l'étape « lecture » a toujours un message.")
    with smtplib.SMTP("127.0.0.1", 3025) as smtp:
        smtp.login(f"alertes@{env['MAIL_DOMAIN']}", env["ALERT_MAILBOX_PASSWORD"])
        smtp.send_message(msg)
    journal(f"boîte {adresse} réinitialisée ({supprimes} e-mail(s) supprimé(s), 1 déposé)")


def alleger_boite(env: dict[str, str], garder: int = 100) -> None:
    """INBOX réduite aux `garder` e-mails les plus récents, Sent vidé (par lots de 200)."""
    adresse = f"{env['TEST_USER_LOGIN']}@{env['MAIL_DOMAIN']}"
    debut, supprimes = time.monotonic(), {"INBOX": 0, "Sent": 0}
    for _ in range(20):
        try:
            with imaplib.IMAP4("127.0.0.1", 3143, timeout=30) as imap:
                imap.login(adresse, env["TEST_USER_PASSWORD"])
                restants = 0
                for dossier, a_garder in (("INBOX", garder), ("Sent", 0)):
                    if imap.select(dossier)[0] != "OK":
                        continue
                    _, ids = imap.search(None, "ALL")
                    trop = len(ids[0].split()) - a_garder
                    if trop > 0:
                        lot = min(trop, 200)      # les plus anciens d'abord (numéros 1 à lot)
                        imap.store(f"1:{lot}", "+FLAGS", "\\Deleted")
                        imap.expunge()
                        supprimes[dossier] += lot
                        restants += trop - lot
                if not restants:
                    break
        except (imaplib.IMAP4.error, imaplib.IMAP4.abort, OSError) as exc:
            journal(f"IMAP (allègement) : {exc}, nouvel essai")
            time.sleep(2)
    journal(f"boîte allégée en {time.monotonic() - debut:.1f} s : {supprimes['INBOX']} e-mail(s) supprimé(s) "
            f"dans INBOX, {supprimes['Sent']} dans Sent")


def secondes_k6(ligne: str) -> float | None:
    """Temps écoulé du scénario dans une ligne « running (1m02.0s), … » de k6."""
    m = re.match(r"running \((?:(\d+)h)?(?:(\d+)m)?([\d.]+)s\)", ligne)
    if not m:
        return None
    h, mn, s = m.groups()
    return int(h or 0) * 3600 + int(mn or 0) * 60 + float(s)


# --------------------------------------------------------------- lancement k6
def lancer(profil: str, env: dict[str, str] | None = None) -> str:
    testid = f"{profil}-{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}"
    RESULTATS.mkdir(parents=True, exist_ok=True)
    sortie = RESULTATS / f"{testid}.txt"
    cmd = ["docker", "compose", "-f", str(RACINE / "docker-compose.observability.yml"), "run", "--rm",
           "-e", f"PROFIL={profil}", "-e", f"TESTID={testid}", "-e", "K6_NO_COLOR=true", "k6"]
    journal(f"k6 : profil {profil}, testid {testid}")
    # Début de chaque palier (secondes depuis le début du scénario), sauf le premier :
    # la boîte vient d'être réinitialisée.
    debuts_paliers = [a - 60 for _, a, _ in PALIERS.get(profil, [])][1:] if env else []
    with sortie.open("w", encoding="utf-8", newline="\n") as f:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", cwd=RACINE)
        garder = True
        for ligne in proc.stdout:
            ecoule = secondes_k6(ligne) if debuts_paliers else None
            if ecoule is not None and ecoule >= debuts_paliers[0]:
                debuts_paliers.pop(0)
                # Dans un fil séparé : la lecture de la sortie de k6 ne doit pas attendre.
                threading.Thread(target=alleger_boite, args=(env,), daemon=True).start()
            # Barre de progression : deux lignes par seconde (« running (…) » puis
            # « <profil> [ xx% ] ») ; on n'en garde qu'une paire toutes les 30 s.
            if ligne.startswith("running ("):
                garder = _toutes_les_30s(ligne)
            elif not ligne.startswith(f"{profil} ") or "[" not in ligne:
                garder = True
            if not garder:
                continue
            f.write(ligne)
            sys.stdout.write(ligne)
        code = proc.wait()
    # Code 99 = seuils franchis (attendu pour stress) ; autre code non nul = erreur.
    journal(f"k6 terminé, code {code}" + (" (seuils franchis)" if code == 99 else ""))
    if code not in (0, 99):
        sys.exit(f"échec de k6 (code {code}), voir {sortie}")
    return testid


def _toutes_les_30s(ligne: str) -> bool:
    # « running (0m30.0s) » : on garde les secondes multiples de 30.
    try:
        duree = ligne.split("(", 1)[1].split(")", 1)[0]
        secondes = float(duree.split("m")[-1].rstrip("s"))
        return round(secondes) % 30 == 0
    except (IndexError, ValueError):
        return True


# ---------------------------------------------------------------- Prometheus
def requete(expr: str, t: float) -> list[dict]:
    url = f"{PROMETHEUS}/api/v1/query?" + urllib.parse.urlencode({"query": expr, "time": f"{t:.3f}"})
    with urllib.request.urlopen(url, timeout=30) as r:
        donnees = json.load(r)
    if donnees["status"] != "success":
        raise RuntimeError(f"{expr} : {donnees}")
    return donnees["data"]["result"]


def scalaire(expr: str, t: float) -> float | None:
    res = requete(expr, t)
    if not res:
        return None
    v = float(res[0]["value"][1])
    return None if math.isnan(v) else v


def bornes(testid: str) -> tuple[float, float]:
    """Début et fin du scénario : premier et dernier échantillon de k6_vus pour ce testid."""
    sel = f'k6_vus{{testid="{testid}"}}'
    maintenant = time.time()
    debut = scalaire(f"min_over_time(timestamp({sel})[6h:5s])", maintenant)
    fin = scalaire(f"max_over_time(timestamp({sel})[6h:5s])", maintenant)
    if debut is None or fin is None:
        sys.exit(f"aucune métrique k6 pour testid={testid} dans Prometheus")
    return debut, fin


def mesures_k6(testid: str, t: float, d: int) -> dict:
    s = f'testid="{testid}"'
    fenetre = f"[{d}s]"
    total = f"sum(increase(k6_http_reqs_total{{{s}}}{fenetre}))"
    hist = f"sum(increase(k6_http_req_duration_seconds{{{s}}}{fenetre}))"
    m = {
        "vus_max": scalaire(f"max(max_over_time(k6_vus{{{s}}}{fenetre}))", t),
        "requetes_s": (scalaire(total, t) or 0) / d,
        "p50": scalaire(f"histogram_quantile(0.50, {hist})", t),
        "p95": scalaire(f"histogram_quantile(0.95, {hist})", t),
        "p99": scalaire(f"histogram_quantile(0.99, {hist})", t),
        "erreurs_http": scalaire(f'(sum(increase(k6_http_reqs_total{{{s}, expected_response="false"}}{fenetre})) '
                                 f"or vector(0)) / {total}", t),
        "echecs_fonctionnels": scalaire(f"sum(increase(k6_webmail_echecs_fonctionnels_total{{{s}}}{fenetre})) "
                                        "or vector(0)", t),
        "iterations": scalaire(f"sum(increase(k6_iterations_total{{{s}}}{fenetre}))", t),
        "p95_traefik": scalaire("histogram_quantile(0.95, sum by (le) (increase("
                                f'traefik_service_request_duration_seconds_bucket{{service="roundcube@file"}}{fenetre})))', t),
    }
    return m


def ressources(t: float, d: int) -> dict:
    sel = f'{SVC}=~"{"|".join(SERVICES)}"'
    res: dict[str, dict] = {nom: {} for nom in SERVICES}
    for cle, expr in {
        "cpu_max": f"max_over_time((sum by ({SVC}) (rate(container_cpu_usage_seconds_total{{{sel}}}[1m])) * 100)[{d}s:15s])",
        "ram_max": f"max_over_time((sum by ({SVC}) (container_memory_working_set_bytes{{{sel}}}))[{d}s:15s])",
        "ram_limite": f"max by ({SVC}) (container_spec_memory_limit_bytes{{{sel}}})",
        "processus_max": f"max_over_time((sum by ({SVC}) (container_processes{{{sel}}}))[{d}s:15s])",
        "oom": f"sum by ({SVC}) (increase(container_oom_events_total{{{sel}}}[{d}s]))",
        # JVM de GreenMail (agent JMX exporter, phase 10) : absent des tests plus anciens.
        "tas_java_max": f'label_replace(max_over_time(sum(jvm_memory_used_bytes{{job="greenmail-jvm", area="heap"}})[{d}s:15s]), '
                        f'"{SVC}", "mailserver", "", "")',
        "gc_max": f'label_replace(max_over_time((100 * sum(rate(jvm_gc_collection_seconds_sum{{job="greenmail-jvm"}}[1m])))[{d}s:15s]), '
                  f'"{SVC}", "mailserver", "", "")',
    }.items():
        for serie in requete(expr, t):
            nom = serie["metric"].get(SVC)
            if nom in res:
                res[nom][cle] = float(serie["value"][1])
    return res


def alertes(debut: float, fin: float) -> list[dict]:
    """Alertes passées à « firing » pendant le test ou dans les 3 min qui suivent
    (délais « for: 2m » des règles de CPU, mémoire et latence)."""
    t = fin + 180
    d = int(t - debut)

    def cle(lbl: dict) -> tuple:
        return lbl["alertname"], lbl.get(SVC) or lbl.get("cible") or lbl.get("service") or lbl.get("tool") or ""

    # Alertes déjà en cours avant le test : sans rapport avec lui, ignorées.
    avant = {cle(s["metric"]) for s in requete('ALERTS{alertstate="firing"}', debut - 15)}
    vues = []
    for serie in requete(f'max_over_time(ALERTS{{alertstate="firing"}}[{d}s])', min(t, time.time())):
        nom, detail = cle(serie["metric"])
        if (nom, detail) in avant:
            continue
        vues.append({"alerte": nom, "severite": serie["metric"].get("severity", ""), "detail": detail})
    return sorted(vues, key=lambda a: (a["alerte"], a["detail"]))


def erreurs_journaux(debut: float, fin: float) -> dict[str, list[float]]:
    """Horodatages des refus « too many clients » (PostgreSQL) et des OutOfMemoryError
    (GreenMail) entre debut et fin, lus par docker logs (le conteneur doit être le même que
    pendant le test : une recréation efface ses journaux)."""
    motifs = {"too_many_clients": ("db", "too many clients"), "oom_greenmail": ("mailserver", "OutOfMemoryError")}
    res: dict[str, list[float]] = {}
    for cle, (service, motif) in motifs.items():
        conteneur = subprocess.run(["docker", "compose", "-f", str(RACINE / "docker-compose.app.yml"), "ps", "-aq",
                                    service], capture_output=True, text=True, cwd=RACINE).stdout.strip()
        if not conteneur:
            continue
        proc = subprocess.run(["docker", "logs", "-t", "--since", f"{debut:.0f}", "--until", f"{fin + 30:.0f}",
                               conteneur], capture_output=True, text=True, encoding="utf-8", errors="replace")
        instants = []
        for ligne in (proc.stdout + proc.stderr).splitlines():
            if motif in ligne:
                try:
                    instants.append(dt.datetime.fromisoformat(ligne.split(" ", 1)[0][:26] + "+00:00").timestamp())
                except ValueError:
                    pass
        res[cle] = instants
    return res


def resume_k6(testid: str) -> dict:
    chemin = RESULTATS / f"{testid}.json"
    if not chemin.exists():
        return {}
    m = json.loads(chemin.read_text(encoding="utf-8"))["metrics"]
    duree = m.get("http_req_duration", {})
    echecs = m.get("http_req_failed", {})
    checks = m.get("checks", {})
    return {
        "vus_max": m.get("vus_max", {}).get("max") or m.get("vus", {}).get("max"),
        "requetes": m.get("http_reqs", {}).get("count"),
        "requetes_s": m.get("http_reqs", {}).get("rate"),
        "p50": (duree.get("med") or 0) / 1000, "p95": (duree.get("p(95)") or 0) / 1000,
        "p99": (duree.get("p(99)") or 0) / 1000, "max": (duree.get("max") or 0) / 1000,
        "erreurs_http": echecs.get("value"),
        "checks_ok": checks.get("value"),
        "iterations": m.get("iterations", {}).get("count"),
        "emails": m.get("webmail_emails_envoyes", {}).get("count"),
    }


def analyser(testid: str) -> dict:
    profil = testid.split("-", 1)[0]
    debut, fin = bornes(testid)
    d = max(int(fin - debut), 30)
    analyse = {
        "testid": testid, "profil": profil,
        "debut": dt.datetime.fromtimestamp(debut).isoformat(timespec="seconds"),
        "fin": dt.datetime.fromtimestamp(fin).isoformat(timespec="seconds"),
        "k6": resume_k6(testid),
        "global": mesures_k6(testid, fin, d),
        "ressources": ressources(fin, d),
        "alertes": alertes(debut, fin),
        "paliers": [],
    }
    journaux = erreurs_journaux(debut, fin)
    analyse["journaux"] = {k: len(v) for k, v in journaux.items()}
    for nom, a, b in PALIERS.get(profil, []):
        if debut + b > fin + 10:
            break
        t = debut + b
        p = {"palier": nom, **mesures_k6(testid, t, b - a), "ressources": ressources(t, b - a)}
        # Journaux : sur tout le palier (montée comprise), pour ne rien perdre entre deux paliers.
        p["journaux"] = {k: sum(1 for x in v if t - 120 <= x < t) if profil == "stress" else
                         sum(1 for x in v if debut + a <= x < t) for k, v in journaux.items()}
        p["slo_respecte"] = (p["p95"] is not None and p["p95"] < SLO_P95
                             and (p["erreurs_http"] or 0) < SLO_ERREURS and not p["echecs_fonctionnels"])
        analyse["paliers"].append(p)
    rupture = next((p["palier"] for p in analyse["paliers"] if not p["slo_respecte"]), None)
    analyse["premier_palier_hors_slo"] = rupture
    base = RESULTATS / f"{testid}-analyse"
    base.with_suffix(".json").write_text(json.dumps(analyse, ensure_ascii=False, indent=2), encoding="utf-8")
    base.with_suffix(".md").write_text(markdown(analyse), encoding="utf-8")
    print(markdown(analyse))
    return analyse


# -------------------------------------------------------------------- rendu
def ms(v: float | None) -> str:
    return "—" if v is None else f"{v * 1000:,.0f} ms".replace(",", " ")


def pct(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:.2f} %"


def mio(v: float | None) -> str:
    return "—" if v is None else f"{v / 2**20:,.0f} Mio".replace(",", " ")


def markdown(a: dict) -> str:
    k, g = a["k6"], a["global"]
    l = [f"## {a['testid']} ({a['debut']} → {a['fin']})", "",
         "| VU max | Requêtes | Req/s | p50 | p95 | p99 | max | Erreurs HTTP | Checks OK | Itérations | E-mails |",
         "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
         f"| {k.get('vus_max')} | {k.get('requetes')} | {k.get('requetes_s', 0):.1f} | {ms(k.get('p50'))} | "
         f"{ms(k.get('p95'))} | {ms(k.get('p99'))} | {ms(k.get('max'))} | {pct(k.get('erreurs_http'))} | "
         f"{pct(k.get('checks_ok'))} | {k.get('iterations')} | {k.get('emails')} |", "",
         f"p95 vue par Traefik : {ms(g['p95_traefik'])}", "",
         "| Conteneur | CPU max (% d'un cœur) | RAM max | Limite | Processus max | OOM |",
         "|---|---:|---:|---:|---:|---:|"]
    for nom, libelle in SERVICES.items():
        r = a["ressources"].get(nom, {})
        l.append(f"| {libelle} | {r.get('cpu_max', 0):.0f} % | {mio(r.get('ram_max'))} | {mio(r.get('ram_limite'))} | "
                 f"{r.get('processus_max', 0):.0f} | {r.get('oom', 0):.0f} |")
    gm = a["ressources"].get("mailserver", {})
    if "tas_java_max" in gm:
        l += ["", f"JVM GreenMail : tas utilisé max {mio(gm['tas_java_max'])}, ramasse-miettes max {gm.get('gc_max', 0):.0f} % du temps"]
    j = a.get("journaux", {})
    l += ["", f"Journaux : {j.get('too_many_clients', '—')} refus « too many clients » (PostgreSQL), "
              f"{j.get('oom_greenmail', '—')} OutOfMemoryError (GreenMail)"]
    l += ["", "Alertes déclenchées : " + (", ".join(f"{x['alerte']} ({x['detail']})" for x in a["alertes"])
                                         or "aucune")]
    if a["paliers"]:
        l += ["", "| Palier | VU | Req/s | p50 | p95 | p99 | Erreurs HTTP | Échecs fonct. | CPU Roundcube | RAM Roundcube "
                  "| CPU PostgreSQL | CPU GreenMail | RAM GreenMail | Tas Java GreenMail | GC GreenMail | Processus Roundcube "
                  "| « too many clients » | SLO |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for p in a["paliers"]:
            r = p["ressources"]
            l.append(f"| {p['palier']} | {p['vus_max'] or 0:.0f} | {p['requetes_s']:.1f} | {ms(p['p50'])} | "
                     f"{ms(p['p95'])} | {ms(p['p99'])} | {pct(p['erreurs_http'])} | {p['echecs_fonctionnels'] or 0:.0f} | "
                     f"{r['roundcube'].get('cpu_max', 0):.0f} % | {mio(r['roundcube'].get('ram_max'))} | "
                     f"{r['db'].get('cpu_max', 0):.0f} % | {r['mailserver'].get('cpu_max', 0):.0f} % | "
                     f"{mio(r['mailserver'].get('ram_max'))} | {mio(r['mailserver'].get('tas_java_max'))} | "
                     f"{r['mailserver'].get('gc_max', 0):.0f} % | {r['roundcube'].get('processus_max', 0):.0f} | "
                     f"{p.get('journaux', {}).get('too_many_clients', '—')} | {'✅' if p['slo_respecte'] else '❌'} |")
        l += ["", f"Premier palier hors objectifs (p95 ≥ 800 ms ou erreurs ≥ 1 %) : "
                  f"{a['premier_palier_hors_slo'] or 'aucun'}"]
    return "\n".join(l) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("profils", nargs="*", choices=["smoke", "charge", "stress", "stresscourt", "pic"], help="profils à lancer")
    p.add_argument("--analyser", metavar="TESTID", nargs="+", help="analyser des exécutions déjà faites")
    p.add_argument("--vider-paliers", action="store_true",
                   help="stress : alléger la boîte de test au début de chaque palier")
    p.add_argument("--pause", type=int, default=180,
                   help="pause entre deux profils (s), le temps que les ressources redescendent")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console Windows : ✓, ✗, →
    if a.analyser:
        for testid in a.analyser:
            analyser(testid)
        return
    if not a.profils:
        p.error("indiquer au moins un profil, ou --analyser")
    empecher_veille()
    env = lire_env()
    for i, profil in enumerate(a.profils):
        if i:
            journal(f"pause de {a.pause} s")
            time.sleep(a.pause)
        reinitialiser_boite(env)
        testid = lancer(profil, env if a.vider_paliers else None)
        time.sleep(15)             # dernier envoi remote write + relevé cAdvisor
        analyser(testid)


if __name__ == "__main__":
    main()
