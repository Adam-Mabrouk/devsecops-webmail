#!/usr/bin/env python3
"""Guide de la démonstration de soutenance (phase 11), étape par étape.

Le scénario de bout en bout : un plugin Roundcube (annuaire_demo) arrive avec une
injection SQL et une clé d'API codée en dur → la pipeline les détecte (Semgrep, Gitleaks)
→ la fusion est bloquée → correction → pipeline verte → fusion → DAST ZAP → déploiement
automatique par l'agent → charge k6 → CPU, RAM, temps de réponse dans Grafana → alerte
e-mail → vulnérabilités dans DefectDojo et Grafana.

À chaque étape, le script exécute l'action (s'il y en a une), affiche ce qu'il faut
MONTRER à l'écran (URL ouvertes dans le navigateur) et la phrase à DIRE au jury, puis
attend Entrée. La durée de chaque étape est enregistrée (reports/demo/chrono-*.md).

Deux modes :
  rapide  (défaut, 15 min) : la PR vulnérable et sa pipeline rouge sont préparées avant
          (--preparer, 1 h avant). En direct : correction, puis, PENDANT que la pipeline
          de la correction tourne (~5 min), DefectDojo, l'alerte e-mail et le test de
          charge k6 ; enfin pipeline verte, fusion, DAST de la PR, chaîne de déploiement.
  complet (~40 min) : tout en direct, dans l'ordre, en attendant chaque pipeline.

    python scripts/demo_soutenance.py --preparer        # 1 h avant (≈ 5 min)
    python scripts/demo_soutenance.py                   # démonstration, mode rapide
    python scripts/demo_soutenance.py --mode complet
    python scripts/demo_soutenance.py --etape 9         # reprendre à l'étape 9
    python scripts/demo_soutenance.py --liste           # plan, sans rien exécuter
Options : --sans-navigateur (n'ouvre pas les URL), --sans-pause (enchaîne sans attendre),
--simuler (répétition : chaque étape dure au moins sa durée visée, comme si l'on parlait).

Remise à zéro pour rejouer : python scripts/remise_a_zero_demo.py (voir docs/scenarios-demo.md).
Bibliothèque standard uniquement (+ gh, git, docker dans le PATH).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_plugin  # noqa: E402

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = RACINE / "reports" / "demo"
FICHIER_ETAT = DOSSIER / "etat.json"
DEPOT = "Adam-Mabrouk/devsecops-webmail"
GITHUB = f"https://github.com/{DEPOT}"
BR_VULN, BR_CORR = demo_plugin.BRANCHES["vulnerable"], demo_plugin.BRANCHES["corrige"]
CHECKS_OBLIGATOIRES = ("Security gate (politique de blocage)", "Tests", "Security gate DAST (ZAP)")

GRAFANA = "http://127.0.0.1:3000"
PERIODE = "from=now-30m&to=now&refresh=10s"
URL = {
    "webmail": "http://localhost:8080",
    "grafana": GRAFANA,
    "securite": f"{GRAFANA}/d/dsw-securite?{PERIODE}",
    "k6": f"{GRAFANA}/d/dsw-k6?from=now-15m&to=now&refresh=10s",
    "infra": f"{GRAFANA}/d/dsw-infrastructure?from=now-15m&to=now&refresh=10s",
    "application": f"{GRAFANA}/d/dsw-application?from=now-15m&to=now&refresh=10s",
    "prometheus_alertes": "http://127.0.0.1:9090/alerts",
    "alertmanager": "http://127.0.0.1:9093",
    "defectdojo": "http://127.0.0.1:8081/finding/open",
    "actions": f"{GITHUB}/actions",
}
# Piles docker compose, dans l'ordre de démarrage (docker-compose.app.yml crée le réseau).
PILES = ("docker-compose.app.yml", "docker-compose.observability.yml",
         "docker-compose.security.yml", "docker-compose.deploiement.yml")
SONDES_HTTP = {
    "Webmail (Traefik → Roundcube)": "http://localhost:8080/",
    "Grafana": f"{GRAFANA}/api/health",
    "Prometheus": "http://127.0.0.1:9090/-/ready",
    "Alertmanager": "http://127.0.0.1:9093/-/ready",
    "Loki": "http://127.0.0.1:3100/ready",
    "Tempo": "http://127.0.0.1:3200/ready",
    "DefectDojo": "http://127.0.0.1:8081/login",
}

# ------------------------------------------------------------------ affichage
GRAS, VERT, ROUGE, JAUNE, CYAN, FIN = "\033[1m", "\033[32m", "\033[31m", "\033[33m", "\033[36m", "\033[0m"
if not sys.stdout.isatty():   # sortie redirigée (journal, répétition) : pas de couleurs
    GRAS = VERT = ROUGE = JAUNE = CYAN = FIN = ""


def titre(texte: str) -> None:
    print(f"\n{GRAS}{CYAN}{'═' * 78}\n{texte}\n{'═' * 78}{FIN}")


def info(texte: str) -> None:
    print(f"  {texte}", flush=True)


def ok(texte: str) -> None:
    print(f"  {VERT}✔{FIN} {texte}", flush=True)


def ko(texte: str) -> None:
    print(f"  {ROUGE}✘{FIN} {texte}", flush=True)


def duree(secondes: float) -> str:
    s = int(round(secondes))
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


# ------------------------------------------------------------------ outils
def executer(*cmd: str, verifier: bool = True, capture: bool = True, cwd: Path = RACINE) -> str:
    r = subprocess.run(list(cmd), cwd=cwd, text=True, encoding="utf-8", errors="replace",
                       capture_output=capture)
    if verifier and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} : code {r.returncode}\n{(r.stderr or '')[-800:]}")
    return (r.stdout or "").strip()


def gh_json(*args: str):
    return json.loads(executer("gh", *args) or "null")


def http_statut(url: str, delai: float = 5) -> int | None:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=delai) as r:  # nosec B310 (URL locales fixes)
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, OSError):
        return None


def prometheus(requete: str) -> list[dict]:
    url = "http://127.0.0.1:9090/api/v1/query?" + urllib.parse.urlencode({"query": requete})
    with urllib.request.urlopen(url, timeout=10) as r:  # nosec B310
        return json.load(r)["data"]["result"]


def attendre(condition: Callable[[], object], message: str, minutes: float, pas: int = 15):
    """Attend que condition() renvoie une valeur vraie ; affiche le temps écoulé."""
    debut = time.monotonic()
    while True:
        valeur = condition()
        if valeur:
            print(f"\r  {VERT}✔{FIN} {message} ({duree(time.monotonic() - debut)})" + " " * 10, flush=True)
            return valeur
        ecoule = time.monotonic() - debut
        if ecoule > minutes * 60:
            print()
            raise TimeoutError(f"délai dépassé ({minutes} min) : {message}")
        print(f"\r  … {message} ({duree(ecoule)})" + " " * 10, end="", flush=True)
        time.sleep(pas)


# ------------------------------------------------------------------ état (préparation → démonstration)
def lire_etat() -> dict:
    return json.loads(FICHIER_ETAT.read_text(encoding="utf-8")) if FICHIER_ETAT.exists() else {}


def ecrire_etat(etat: dict) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    FICHIER_ETAT.write_text(json.dumps(etat, indent=2, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ vérifications
def etat_piles() -> list[tuple[str, int, list[str]]]:
    """Pour chaque pile : (fichier, conteneurs en marche, problèmes)."""
    resultat = []
    for pile in PILES:
        attendus = set(executer("docker", "compose", "-f", pile, "config", "--services").split())
        lignes = executer("docker", "compose", "-f", pile, "ps", "--all", "--format", "json")
        conteneurs = [json.loads(l) for l in lignes.splitlines() if l.strip()]
        if lignes.startswith("["):   # anciennes versions de compose : un seul tableau JSON
            conteneurs = json.loads(lignes)
        problemes, en_marche = [], 0
        vus = set()
        for c in conteneurs:
            vus.add(c["Service"])
            if c["State"] == "running":
                en_marche += 1
                if c.get("Health") in ("unhealthy", "starting"):
                    problemes.append(f"{c['Service']} : {c['Health']}")
            elif not (c["State"] == "exited" and c.get("ExitCode") == 0):   # tâches ponctuelles : OK
                problemes.append(f"{c['Service']} : {c['State']}")
        problemes += [f"{s} : absent" for s in sorted(attendus - vus)]
        resultat.append((pile, en_marche, problemes))
    return resultat


def verifier_tout(afficher: bool = True) -> bool:
    """Piles Docker, interfaces HTTP, cibles Prometheus, alertes, GitHub. Renvoie True si tout est UP."""
    tout_ok = True
    for pile, n, problemes in etat_piles():
        if problemes:
            tout_ok = False
            ko(f"{pile} : {n} conteneurs en marche ; {', '.join(problemes)}")
        elif afficher:
            ok(f"{pile} : {n} conteneurs en marche")
    for nom, url in SONDES_HTTP.items():
        code = http_statut(url)
        if code == 200:
            afficher and ok(f"{nom} : HTTP 200 ({url})")
        else:
            tout_ok = False
            ko(f"{nom} : {code or 'injoignable'} ({url})")
    try:
        bas = prometheus("up == 0")
        if bas:
            tout_ok = False
            ko("cibles Prometheus DOWN : " + ", ".join(sorted({r['metric'].get('job', '?') for r in bas})))
        else:
            afficher and ok(f"Prometheus : toutes les cibles UP ({len(prometheus('up'))})")
        alertes = prometheus('ALERTS{alertstate="firing"}')
        noms = sorted({r["metric"]["alertname"] for r in alertes})
        if noms:
            info(f"{JAUNE}alertes en cours : {', '.join(noms)}{FIN}")
        elif afficher:
            ok("aucune alerte en cours")
    except (OSError, KeyError, ValueError) as e:
        tout_ok = False
        ko(f"Prometheus illisible : {e}")
    try:
        executer("gh", "auth", "status")
        reste = gh_json("api", "rate_limit")["resources"]["core"]["remaining"]
        afficher and ok(f"GitHub : gh authentifié, {reste} requêtes API restantes")
    except (RuntimeError, OSError) as e:
        tout_ok = False
        ko(f"GitHub : {e}")
    return tout_ok


def ressources() -> dict:
    """Mémoire et CPU consommés par tous les conteneurs (docker stats, un relevé)."""
    sortie = executer("docker", "stats", "--no-stream", "--format", "{{json .}}")
    conteneurs = [json.loads(l) for l in sortie.splitlines() if l.strip()]

    def octets(valeur: str) -> float:
        unites = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "kB": 1e3, "MB": 1e6, "GB": 1e9}
        for u in sorted(unites, key=len, reverse=True):
            if valeur.endswith(u):
                return float(valeur[: -len(u)]) * unites[u]
        return float(valeur or 0)

    memoire = sum(octets(c["MemUsage"].split("/")[0].strip()) for c in conteneurs)
    cpu = sum(float(c["CPUPerc"].rstrip("%") or 0) for c in conteneurs)
    infos = json.loads(executer("docker", "info", "--format", "{{json .}}"))
    return {"conteneurs": len(conteneurs), "memoire_gio": memoire / 1024 ** 3,
            "memoire_totale_gio": infos["MemTotal"] / 1024 ** 3, "cpu_pourcent": cpu, "coeurs": infos["NCPU"],
            "top": sorted(((c["Name"], octets(c["MemUsage"].split("/")[0].strip()) / 1024 ** 2,
                            float(c["CPUPerc"].rstrip("%") or 0)) for c in conteneurs), key=lambda x: -x[1])[:8]}


# ------------------------------------------------------------------ GitHub
def pr_ouverte(branche: str) -> dict | None:
    prs = gh_json("pr", "list", "--head", branche, "--state", "open", "--json", "number,url,title")
    return prs[0] if prs else None


def checks(pr: int) -> dict[str, str]:
    """Nom du check → bucket (pass, fail, pending, skipping, cancel)."""
    r = subprocess.run(["gh", "pr", "checks", str(pr), "--json", "name,bucket"], cwd=RACINE,
                       capture_output=True, text=True, encoding="utf-8")
    try:
        return {c["name"]: c["bucket"] for c in json.loads(r.stdout or "[]")}
    except ValueError:
        return {}


def afficher_checks(pr: int) -> None:
    icones = {"pass": f"{VERT}✔{FIN}", "fail": f"{ROUGE}✘{FIN}", "pending": f"{JAUNE}…{FIN}"}
    for nom, bucket in sorted(checks(pr).items()):
        marque = f" {GRAS}(obligatoire){FIN}" if nom in CHECKS_OBLIGATOIRES else ""
        info(f"{icones.get(bucket, '·')} {nom}{marque}")


def execution(workflow: str, branche: str, evenement: str | None = None, sha: str | None = None,
              terminee: bool = True) -> dict | None:
    args = ["run", "list", "--workflow", workflow, "--branch", branche, "--limit", "10",
            "--json", "databaseId,status,conclusion,event,headSha,url,createdAt,updatedAt"]
    for r in gh_json(*args):
        if evenement and r["event"] != evenement:
            continue
        if sha and not r["headSha"].startswith(sha):
            continue
        if terminee and r["status"] != "completed":
            continue
        return r
    return None


def journal_agent(depuis: str | None = None, lignes: int = 8) -> list[str]:
    args = ["docker", "compose", "-f", "docker-compose.deploiement.yml", "logs", "--no-color",
            "--no-log-prefix", "agent-deploiement"]
    args += ["--since", depuis] if depuis else ["--tail", str(lignes)]
    return [l for l in executer(*args, verifier=False).splitlines() if l.strip()][-lignes:]


def resultats_rapports(dossier: Path) -> list[str]:
    """Résultats Semgrep (code du projet) et Gitleaks d'un dossier de rapports téléchargés."""
    lignes = []
    semgrep = dossier / "rapport-semgrep" / "semgrep.json"
    if semgrep.exists():
        for r in json.loads(semgrep.read_text(encoding="utf-8"))["results"]:
            score = r["extra"].get("metadata", {}).get("security-severity", "?")
            lignes.append(f"Semgrep  {r['check_id'].split('.')[-1]}  {r['path']}:{r['start']['line']}  (CVSS {score})")
    gitleaks = dossier / "rapport-gitleaks" / "gitleaks.json"
    if gitleaks.exists():
        for r in json.loads(gitleaks.read_text(encoding="utf-8")):
            lignes.append(f"Gitleaks {r['RuleID']}  {r['File']}:{r['StartLine']}  (commit {r['Commit'][:7]}, valeur masquée)")
    return lignes


def importer_defectdojo(run_id: int | str, branche: str) -> None:
    sortie = executer(sys.executable, "scripts/sync_defectdojo.py", "--branche", branche,
                      "--run-securite", str(run_id), verifier=False)
    for l in sortie.splitlines()[-8:]:
        info(l)


# ------------------------------------------------------------------ contexte et étapes
@dataclass
class Contexte:
    mode: str
    navigateur: bool
    pause: bool
    simuler: bool = False
    etat: dict = field(default_factory=lambda: lire_etat())
    k6: subprocess.Popen | None = None

    def sauver(self) -> None:
        ecrire_etat(self.etat)


@dataclass
class Etape:
    cle: str
    titre: str
    montrer: list[str]
    dire: str
    urls: Callable[[Contexte], list[str]] = lambda c: []
    action: Callable[[Contexte], None] | None = None
    cible: int = 60   # durée visée en mode rapide (s)


def url_pr(c: Contexte, cle: str) -> list[str]:
    return [c.etat[cle]["url"]] if cle in c.etat else []


# --- actions ---------------------------------------------------------------
def a_verification(c: Contexte) -> None:
    if not verifier_tout():
        info(f"{JAUNE}Un composant n'est pas UP : voir docs/scenarios-demo.md, « Plan B ».{FIN}")
    r = ressources()
    info(f"{r['conteneurs']} conteneurs : {r['memoire_gio']:.1f} Gio de RAM sur {r['memoire_totale_gio']:.1f} Gio "
         f"(VM Docker), CPU {r['cpu_pourcent']:.0f} % sur {r['coeurs'] * 100} %")


def a_branche(c: Contexte) -> None:
    if c.mode == "complet" or "branche_vuln" not in c.etat:
        demo_plugin.creer_branche("vulnerable", pousser=True)
        c.etat["branche_vuln"] = {"date": maintenant()}
        c.sauver()
    sha = executer("git", "rev-parse", "--short", f"origin/{BR_VULN}", verifier=False) or "?"
    info(f"Branche {BR_VULN} sur GitHub, commit {sha} : {GITHUB}/tree/{BR_VULN}")
    info("Extrait du plugin (app/plugins/annuaire_demo/annuaire_demo.php) :")
    for ligne in (RACINE / "demo" / "phase11" / "annuaire_demo.vulnerable.php.modele").read_text(
            encoding="utf-8").splitlines():
        if "ANNUAIRE_API_KEY =" in ligne or "LIKE '%\" . $terme" in ligne or "$db->query($sql)" in ligne:
            info(f"   {ROUGE}{ligne.strip().replace('{{CLE_FACTICE}}', '<clé factice aléatoire>')}{FIN}")


def sha_pr(numero: int) -> str:
    """Commit de tête de la PR : identifie SES exécutions (pull_request), quel que soit le nom
    de la branche. Une ancienne PR de même branche (répétition précédente) a d'autres runs."""
    return gh_json("pr", "view", str(numero), "--json", "headRefOid")["headRefOid"]


def creer_pr(branche: str, titre_pr: str, corps: str) -> dict:
    existante = pr_ouverte(branche)
    if existante:
        return existante
    url = executer("gh", "pr", "create", "--base", "main", "--head", branche, "--title", titre_pr, "--body", corps)
    numero = int(url.rstrip("/").split("/")[-1])
    return {"number": numero, "url": url}


def a_pr(c: Contexte) -> None:
    if "pr_vuln" not in c.etat:
        pr = creer_pr(BR_VULN, "DEMO VULNERABLE : plugin annuaire_demo (ne pas fusionner)",
                      "# DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION\n\n"
                      "Scénario de démonstration de la phase 11 (`scripts/demo_soutenance.py`) : "
                      "injection SQL dans le plugin `annuaire_demo` et clé d'API factice codée en dur. "
                      "Cette PR doit être **bloquée** par la security gate.\n\n"
                      "🤖 Generated with [Claude Code](https://claude.com/claude-code)")
        c.etat["pr_vuln"] = {"number": pr["number"], "url": pr["url"], "date": maintenant(),
                             "sha": sha_pr(pr["number"])}
        c.sauver()
    info(f"PR #{c.etat['pr_vuln']['number']} : {c.etat['pr_vuln']['url']}")


def a_pipeline_rouge(c: Contexte) -> None:
    pr = c.etat["pr_vuln"]["number"]
    # Run de CETTE PR, désigné par le SHA de son commit de tête : le nom de branche ne suffit
    # pas, le dernier run terminé de demo-vulnerabilite peut être celui d'une PR précédente.
    sha = c.etat["pr_vuln"].setdefault("sha", sha_pr(pr))
    run = attendre(lambda: execution("security.yml", BR_VULN, "pull_request", sha),
                   f"pipeline « Sécurité » de la PR vulnérable #{pr} (commit {sha[:7]})", 15)
    c.etat["run_vuln"] = {"id": run["databaseId"], "url": run["url"], "conclusion": run["conclusion"],
                          "sha": run["headSha"]}
    c.sauver()
    afficher_checks(pr)
    (ok if run["conclusion"] == "failure" else ko)(f"conclusion : {run['conclusion']} ({run['url']})")
    if not c.etat.get("import_vuln"):
        info("Import dans DefectDojo (rapports de cette exécution) :")
        importer_defectdojo(run["databaseId"], BR_VULN)
        c.etat["import_vuln"] = maintenant()
        c.sauver()
    for ligne in resultats_rapports(RACINE / "reports" / "defectdojo" / "security"):
        info(f"   {ROUGE}{ligne}{FIN}")


def a_fusion_bloquee(c: Contexte) -> None:
    pr = c.etat["pr_vuln"]["number"]
    v = gh_json("pr", "view", str(pr), "--json", "mergeStateStatus,state")
    (ok if v["mergeStateStatus"] == "BLOCKED" else ko)(f"PR #{pr} : état {v['state']}, fusion {v['mergeStateStatus']}")
    info("Protection de main : " + ", ".join(gh_json(
        "api", f"repos/{DEPOT}/branches/main/protection/required_status_checks/contexts")) + " (administrateurs compris)")


def a_correction(c: Contexte) -> None:
    if "pr_corr" in c.etat:
        info(f"Correction déjà poussée : PR #{c.etat['pr_corr']['number']}")
        return
    info("Différence vulnérable → corrigé :")
    diff = executer("git", "diff", "--no-index", "--no-color", "-U0",
                    "demo/phase11/annuaire_demo.vulnerable.php.modele",
                    "demo/phase11/annuaire_demo.corrige.php.modele", verifier=False)
    for l in diff.splitlines():
        if l.startswith(("+", "-")) and not l.startswith(("+++", "---", "+//", "-//")) and l[1:].strip():
            couleur = VERT if l[0] == "+" else ROUGE
            info(f"   {couleur}{l.replace('{{CLE_FACTICE}}', '<clé factice>')}{FIN}")
    if "pr_vuln" in c.etat:
        # La clé est publiée : on la considère comme compromise. Gitleaks analysant toutes les
        # branches, la branche qui la contient est supprimée avant de pousser la correction.
        executer("gh", "pr", "close", str(c.etat["pr_vuln"]["number"]), "--delete-branch", "--comment",
                 "Clé d'API factice révoquée (publiée = compromise). Branche supprimée : Gitleaks analyse "
                 "l'historique de toutes les branches. Correction dans une branche propre.", verifier=False)
        executer("git", "push", "origin", "--delete", BR_VULN, verifier=False)
        ok(f"PR #{c.etat['pr_vuln']['number']} fermée, branche {BR_VULN} supprimée (clé révoquée)")
    demo_plugin.creer_branche("corrige", pousser=True)
    pr = creer_pr(BR_CORR, "Plugin annuaire_demo : requête paramétrée, clé d'API hors du code",
                  "Correction du scénario de démonstration de la phase 11 (`scripts/demo_soutenance.py`).\n\n"
                  "- Injection SQL : requête paramétrée (`limitquery` avec `?`).\n"
                  "- Clé d'API : lue dans l'environnement (`ANNUAIRE_API_KEY`) ; la clé factice publiée "
                  "dans la PR vulnérable est révoquée et sa branche supprimée.\n\n"
                  "🤖 Generated with [Claude Code](https://claude.com/claude-code)")
    c.etat["pr_corr"] = {"number": pr["number"], "url": pr["url"], "date": maintenant(),
                         "sha": sha_pr(pr["number"])}
    c.sauver()
    ok(f"PR #{pr['number']} ouverte : {pr['url']} — la pipeline démarre")


def a_defectdojo(c: Contexte) -> None:
    try:
        series = prometheus('sum by (tool, severity) (security_findings{severity=~"critical|high"}) > 0')
        if not series:
            info("aucune vulnérabilité Critical ou High active")
        for s in sorted(series, key=lambda s: (s["metric"]["severity"], s["metric"]["tool"])):
            info(f"security_findings{{tool=\"{s['metric']['tool']}\", severity=\"{s['metric']['severity']}\"}} = {s['value'][1]}")
    except OSError as e:
        ko(f"Prometheus : {e}")


def a_alerte(c: Contexte) -> None:
    try:
        for r in prometheus('ALERTS{alertname="VulnerabiliteCritique"}'):
            info(f"VulnerabiliteCritique (outil {r['metric'].get('tool')}) : {r['metric']['alertstate']}")
    except OSError as e:
        ko(f"Prometheus : {e}")
    info("Boîte alertes@webmail.local dans Roundcube : e-mail « [ALERTE CRITICAL] Nouvelle vulnérabilité critique »")


def lancer_k6(c: Contexte) -> None:
    if c.k6 and c.k6.poll() is None:
        return
    DOSSIER.mkdir(parents=True, exist_ok=True)
    journal = open(DOSSIER / "k6-charge.log", "w", encoding="utf-8")   # noqa: SIM115 (fermé par le processus)
    c.k6 = subprocess.Popen([sys.executable, "scripts/test_charge.py", "charge"], cwd=RACINE,
                            stdout=journal, stderr=subprocess.STDOUT)
    c.etat["k6_debut"] = maintenant()
    c.sauver()
    ok(f"k6, profil charge (20 VU, 5 min) lancé en arrière-plan : {DOSSIER / 'k6-charge.log'}")


def a_k6(c: Contexte) -> None:
    lancer_k6(c)
    if c.mode == "complet":
        attendre(lambda: c.k6.poll() is not None, "test de charge k6 (profil charge)", 12)
        for l in (DOSSIER / "k6-charge.log").read_text(encoding="utf-8", errors="replace").splitlines()[-12:]:
            info(l)


def a_grafana(c: Contexte) -> None:
    try:
        for libelle, requete in (
                ("VU k6", "sum(k6_vus)"),
                ("CPU Roundcube (cœurs)", 'sum(rate(container_cpu_usage_seconds_total{container_label_com_docker_compose_service="roundcube"}[1m]))'),
                ("RAM Roundcube (Mio)", 'sum(container_memory_working_set_bytes{container_label_com_docker_compose_service="roundcube"}) / 1048576'),
                ("p95 Traefik (s)", "histogram_quantile(0.95, sum by (le) (rate(traefik_service_request_duration_seconds_bucket[1m])))")):
            r = prometheus(requete)
            info(f"{libelle} : {float(r[0]['value'][1]):.2f}" if r else f"{libelle} : —")
    except (OSError, ValueError) as e:
        ko(f"Prometheus : {e}")


def a_pipeline_verte(c: Contexte) -> None:
    pr = c.etat["pr_corr"]["number"]

    def termine():
        etat = checks(pr)
        oblig = [etat.get(n) for n in CHECKS_OBLIGATOIRES]
        return all(b in ("pass", "fail", "cancel", "skipping") for b in oblig) and etat
    attendre(termine, f"checks obligatoires de la PR #{pr}", 20)
    afficher_checks(pr)
    v = gh_json("pr", "view", str(pr), "--json", "mergeStateStatus")
    (ok if v["mergeStateStatus"] in ("CLEAN", "HAS_HOOKS", "UNSTABLE") else ko)(f"fusion : {v['mergeStateStatus']}")


def a_fusion(c: Contexte) -> None:
    pr = c.etat["pr_corr"]["number"]
    if "fusion" not in c.etat:
        executer("gh", "pr", "merge", str(pr), "--merge", "--delete-branch")
        sha = gh_json("pr", "view", str(pr), "--json", "mergeCommit")["mergeCommit"]["oid"]
        c.etat["fusion"] = {"sha": sha, "date": maintenant()}
        c.sauver()
    ok(f"PR #{pr} fusionnée : commit {c.etat['fusion']['sha'][:7]} sur main ; la chaîne démarre")


def a_dast(c: Contexte) -> None:
    if c.mode == "complet":
        sha = c.etat["fusion"]["sha"]
        run = attendre(lambda: execution("deploy-dast.yml", "main", "workflow_run", sha),
                       "Sécurité puis Déploiement et DAST sur main", 25)
    else:   # DAST déjà exécutée sur la PR de correction (pull_request), même code
        sha_corr = c.etat["pr_corr"].setdefault("sha", sha_pr(c.etat["pr_corr"]["number"]))
        run = execution("deploy-dast.yml", BR_CORR, "pull_request", sha_corr)
    if run:
        c.etat["run_dast"] = {"id": run["databaseId"], "url": run["url"]}
        c.sauver()
        (ok if run["conclusion"] == "success" else ko)(f"Déploiement et DAST : {run['conclusion']} ({run['url']})")
    else:
        ko("aucune exécution DAST terminée trouvée")


def a_deploiement(c: Contexte) -> None:
    sha = c.etat.get("fusion", {}).get("sha", "")[:7]
    for wf in ("security.yml", "deploy-dast.yml", "publication.yml"):
        r = execution(wf, "main", sha=sha, terminee=False) if sha else None
        info(f"{wf:18} {r['status'] + ' ' + (r['conclusion'] or '') if r else 'pas encore démarré'}")
    if c.mode == "complet" and sha:
        attendre(lambda: any(f"déploiement de {sha} réussi" in l or "RETOUR ARRIÈRE" in l
                             for l in journal_agent(c.etat["fusion"]["date"], 40)),
                 f"déploiement de {sha} par l'agent", 25, pas=20)
    info("Journal de l'agent de déploiement :")
    for l in journal_agent(lignes=6):
        info(f"   {l}")


def a_conclusion(c: Contexte) -> None:
    if c.k6 and c.k6.poll() is None:
        info("k6 tourne encore (il s'arrête seul, analyse dans load-tests/k6/results/).")


def maintenant() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- étapes ----------------------------------------------------------------
ETAPES = {e.cle: e for e in [
    Etape("verification", "Vérification : tout est UP",
          ["Terminal : le tableau ci-dessus (4 piles, interfaces, cibles Prometheus)",
           "Grafana, accueil : les 5 tableaux de bord"],
          "Toute la plateforme tourne sur ce PC : le webmail, la chaîne de supervision et la gestion "
          "des vulnérabilités, sur un même réseau Docker. Tout est vert : on peut commencer.",
          lambda c: [URL["grafana"]], a_verification, 60),
    Etape("branche", "Un développeur pousse un plugin vulnérable",
          ["GitHub : la branche demo-vulnerabilite, fichier app/plugins/annuaire_demo/annuaire_demo.php",
           "Les deux lignes en rouge : concaténation SQL et clé d'API"],
          "Un développeur ajoute une recherche dans le carnet d'adresses. Il commet deux erreurs "
          "classiques : il concatène la saisie dans la requête SQL — injection SQL — et il écrit la "
          "clé d'API dans le code.",
          lambda c: [f"{GITHUB}/blob/{BR_VULN}/app/plugins/annuaire_demo/annuaire_demo.php"], a_branche, 75),
    Etape("pr", "Pull request vers main",
          ["La PR « DEMO VULNERABLE » et sa liste de checks"],
          "Il ouvre une pull request vers main. Personne n'a encore relu le code, mais la pipeline "
          "de sécurité s'est déclenchée seule, au push et à l'ouverture de la PR.",
          lambda c: url_pr(c, "pr_vuln"), a_pr, 30),
    Etape("rouge", "La pipeline est rouge : Semgrep et Gitleaks",
          ["Onglet Checks : SAST (Semgrep) et Secrets (Gitleaks) trouvent, Security gate en échec",
           "Job Summary de la gate : 2 Critical (règle : 0)",
           "Onglet Files changed : annotations de code scanning sur les deux lignes"],
          "Semgrep, l'analyse statique, trouve l'injection SQL grâce à une règle écrite pour l'API "
          "de Roundcube, score 9 sur 10. Gitleaks trouve la clé. Chaque outil a sa propre échelle ; "
          "la gate les ramène à une seule et applique la politique : zéro Critical toléré.",
          lambda c: ([c.etat["run_vuln"]["url"]] if "run_vuln" in c.etat else []) +
                    [f"{u}/files" for u in url_pr(c, "pr_vuln")], a_pipeline_rouge, 90),
    Etape("bloquee", "La fusion est bloquée",
          ["Bas de la PR : « Merging is blocked », check obligatoire en échec",
           "Même l'administrateur du dépôt ne peut pas passer outre"],
          "main est protégée : trois checks obligatoires — gate statique, gate DAST, tests — et la règle "
          "s'applique aussi aux administrateurs. Le bouton de fusion est désactivé : le code vulnérable "
          "ne peut pas atteindre la production.",
          lambda c: url_pr(c, "pr_vuln"), a_fusion_bloquee, 45),
    Etape("correction", "Correction : requête paramétrée, clé révoquée",
          ["Terminal : le diff (lignes rouges → vertes)",
           "GitHub : la PR vulnérable fermée, la nouvelle PR de correction"],
          "Correction : requête paramétrée, la saisie ne touche plus le SQL. La clé, elle, a été publiée : "
          "elle est compromise, on la révoque. Et comme Gitleaks analyse l'historique de toutes les "
          "branches, on supprime la branche qui la contient et on repart d'une branche propre.",
          lambda c: url_pr(c, "pr_corr"), a_correction, 75),
    Etape("defectdojo", "Les vulnérabilités dans DefectDojo et Grafana",
          ["DefectDojo : constatations actives, l'injection SQL (Semgrep) et la clé (Gitleaks) en tête",
           "Grafana, tableau Sécurité : vulnérabilités par sévérité et par outil, état des pipelines"],
          "Les rapports de la pipeline rouge ont été importés dans DefectDojo, qui déduplique et suit "
          "chaque vulnérabilité. Un exporter les transforme en métriques : la sécurité apparaît dans "
          "Grafana, à côté de la supervision.",
          lambda c: [URL["defectdojo"], URL["securite"]], a_defectdojo, 75),
    Etape("alerte", "L'alerte e-mail",
          ["Roundcube, boîte alertes@webmail.local : « [ALERTE CRITICAL] Nouvelle vulnérabilité critique »",
           "Alertmanager : l'alerte VulnerabiliteCritique"],
          "Une vulnérabilité critique déclenche la même chaîne d'alerte qu'une panne : Prometheus, "
          "Alertmanager, e-mail avec le lien vers la procédure. Elle se résoudra seule quand la version "
          "corrigée sera importée.",
          lambda c: [URL["webmail"], URL["alertmanager"]], a_alerte, 60),
    Etape("k6", "Test de charge k6",
          ["Terminal : k6 lancé (20 utilisateurs virtuels, 5 min) : connexion, boîte de réception, "
           "lecture, envoi d'e-mail"],
          "Pendant que la pipeline de la correction tourne, on charge le webmail : vingt utilisateurs "
          "virtuels qui se connectent, lisent et envoient des e-mails.",
          lambda c: [URL["k6"]], a_k6, 30),
    Etape("grafana", "CPU, RAM et temps de réponse dans Grafana",
          ["Tableau « Tests de charge k6 » : VU, requêtes/s, p95",
           "Tableau Infrastructure : CPU et RAM par conteneur (Roundcube, PostgreSQL, GreenMail)",
           "Tableau Application : temps de réponse, taux d'erreurs"],
          "Le p95 reste sous l'objectif de 800 millisecondes. On voit quel conteneur consomme : c'est "
          "ce qui nous a permis, en phase 10, de trouver le goulot d'étranglement et de doubler la "
          "capacité.",
          lambda c: [URL["k6"], URL["infra"], URL["application"]], a_grafana, 120),
    Etape("verte", "La pipeline de la correction est verte",
          ["PR de correction : tous les checks verts, « Merge pull request » disponible"],
          "Même pipeline, même politique : plus rien de bloquant. Les trois checks obligatoires sont "
          "verts.",
          lambda c: url_pr(c, "pr_corr"), a_pipeline_verte, 45),
    Etape("fusion", "Fusion dans main",
          ["PR fusionnée ; Actions : « Sécurité » démarre sur main"],
          "On fusionne. La fusion déclenche la chaîne de livraison : analyse de main, attaque DAST, "
          "publication de l'image signée.",
          lambda c: [URL["actions"]], a_fusion, 30),
    Etape("dast", "Analyse dynamique : OWASP ZAP",
          ["Exécution « Déploiement et DAST » : ZAP a attaqué l'application déployée dans le runner",
           "Job Summary de la gate DAST : aucune High, 3 Medium acceptées (CSP), datées"],
          "L'analyse statique lit le code ; ZAP, lui, attaque l'application qui tourne, connecté avec un "
          "vrai compte. Ici, sur exactement ce code. Une seule alerte High bloquerait la fusion.",
          lambda c: [c.etat["run_dast"]["url"]] if "run_dast" in c.etat else [URL["actions"]], a_dast, 60),
    Etape("deploiement", "Déploiement automatique par l'agent",
          ["Actions : Sécurité → Déploiement et DAST → Publication de l'image",
           "Terminal : journal de l'agent (signature vérifiée, sondes 6/6, santé OK)",
           "Grafana : annotation violette du déploiement"],
          "L'image est construite une fois, analysée, signée et publiée. Sur le serveur, un agent vérifie "
          "la signature, déploie, sonde le webmail, et revient en arrière tout seul si les sondes échouent.",
          lambda c: [URL["actions"], URL["application"]], a_deploiement, 75),
    Etape("conclusion", "Conclusion",
          ["Retour sur le tableau Sécurité de Grafana"],
          "Une faille introduite, détectée en trois minutes, bloquée, corrigée, vérifiée par l'attaque, "
          "déployée automatiquement et supervisée : sécurité et observabilité sur une même plateforme.",
          lambda c: [URL["securite"]], a_conclusion, 30),
]}

ORDRES = {
    # Mode rapide : la PR vulnérable est préparée ; pendant les ~5 min de la pipeline de la
    # correction, on montre DefectDojo, l'alerte et la charge k6.
    "rapide": ["verification", "branche", "pr", "rouge", "bloquee", "correction", "defectdojo", "alerte",
               "k6", "grafana", "verte", "fusion", "dast", "deploiement", "conclusion"],
    # Mode complet : l'ordre du scénario, chaque pipeline attendue en direct.
    "complet": ["verification", "branche", "pr", "rouge", "bloquee", "correction", "verte", "fusion", "dast",
                "deploiement", "k6", "grafana", "alerte", "defectdojo", "conclusion"],
}


# ------------------------------------------------------------------ préparation (mode rapide)
def preparer(c: Contexte) -> int:
    titre("Préparation de la démonstration (mode rapide), environ 5 min")
    if lire_etat():
        print("reports/demo/etat.json existe : lancer d'abord python scripts/remise_a_zero_demo.py")
        return 1
    c.etat = {"preparation": maintenant()}
    if not verifier_tout(afficher=False):
        print("Un composant n'est pas UP (voir ci-dessus) : la préparation continue.")
    debut = time.monotonic()
    for cle in ("branche", "pr", "rouge"):
        print(f"\n{GRAS}{ETAPES[cle].titre}{FIN}")
        ETAPES[cle].action(c)
    a_fusion_bloquee(c)
    c.etat["duree_preparation_s"] = round(time.monotonic() - debut)
    c.sauver()
    print(f"\n{VERT}Prêt{FIN} en {duree(time.monotonic() - debut)}. "
          f"PR rouge : {c.etat['pr_vuln']['url']}\nL'e-mail « Nouvelle vulnérabilité critique » arrive "
          "dans la boîte alertes@ dans la minute. Démonstration : python scripts/demo_soutenance.py")
    return 0


# ------------------------------------------------------------------ déroulé
def derouler(c: Contexte, ordre: list[str], depart: int) -> None:
    chrono, debut_demo = [], time.monotonic()
    for i, cle in enumerate(ordre, start=1):
        if i < depart:
            continue
        e = ETAPES[cle]
        titre(f"Étape {i}/{len(ordre)} — {e.titre}      "
              f"[{duree(time.monotonic() - debut_demo)} écoulées ; visé : {duree(e.cible)}]")
        t0 = time.monotonic()
        erreur = None
        if e.action:
            try:
                e.action(c)
            except (RuntimeError, TimeoutError, KeyError, OSError) as ex:
                erreur = str(ex)
                ko(f"{type(ex).__name__} : {ex}")
                info(f"{JAUNE}Plan B : montrer la capture prête (docs/scenarios-demo.md){FIN}")
        t_action = time.monotonic() - t0
        urls = e.urls(c)
        print(f"\n  {GRAS}À MONTRER{FIN}")
        for m in e.montrer:
            info(f"• {m}")
        for u in urls:
            info(f"  {CYAN}{u}{FIN}")
            if c.navigateur:
                webbrowser.open(u)
        print(f"\n  {GRAS}À DIRE{FIN}\n  « {e.dire} »")
        if c.simuler:   # répétition : le temps de parole prévu remplace la touche Entrée
            time.sleep(max(0.0, e.cible - (time.monotonic() - t0)))
        elif c.pause:
            input(f"\n  {GRAS}[Entrée] étape suivante{FIN} ")
        chrono.append({"etape": i, "cle": cle, "titre": e.titre, "action_s": round(t_action),
                       "total_s": round(time.monotonic() - t0), "cible_s": e.cible, "erreur": erreur})
    ecrire_chrono(c.mode, chrono, time.monotonic() - debut_demo)


def ecrire_chrono(mode: str, chrono: list[dict], total: float) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")
    (DOSSIER / f"chrono-{mode}-{horodatage}.json").write_text(
        json.dumps({"mode": mode, "total_s": round(total), "etapes": chrono}, indent=2, ensure_ascii=False),
        encoding="utf-8")
    lignes = [f"# Chronométrage de la démonstration (mode {mode}, {horodatage})", "",
              "| # | Étape | Action (s) | Étape (s) | Visé (s) | Incident |", "|---|---|---|---|---|---|"]
    lignes += [f"| {e['etape']} | {e['titre']} | {e['action_s']} | {e['total_s']} | {e['cible_s']} | "
               f"{e['erreur'] or ''} |" for e in chrono]
    lignes += ["", f"Total : {duree(total)}"]
    (DOSSIER / f"chrono-{mode}-{horodatage}.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    titre(f"Fin de la démonstration : {duree(total)} — chrono : reports/demo/chrono-{mode}-{horodatage}.md")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform == "win32":
        import os
        os.system("")   # active les séquences de couleur ANSI dans la console Windows
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--mode", choices=sorted(ORDRES), default="rapide")
    p.add_argument("--preparer", action="store_true", help="prépare le mode rapide (1 h avant)")
    p.add_argument("--etape", type=int, default=1, help="reprendre à l'étape N")
    p.add_argument("--liste", action="store_true", help="affiche le plan sans rien exécuter")
    p.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas les URL")
    p.add_argument("--sans-pause", action="store_true", help="enchaîne sans attendre Entrée")
    p.add_argument("--simuler", action="store_true",
                   help="répétition chronométrée : attend la durée visée de chaque étape au lieu d'Entrée")
    a = p.parse_args()
    c = Contexte(a.mode, not a.sans_navigateur, not (a.sans_pause or a.simuler), a.simuler)
    if a.preparer:
        return preparer(c)
    ordre = ORDRES[a.mode]
    if a.liste:
        total = 0
        for i, cle in enumerate(ordre, start=1):
            total += ETAPES[cle].cible
            print(f"{i:2}. {ETAPES[cle].titre:55} {duree(ETAPES[cle].cible):>12}   (cumul {duree(total)})")
        return 0
    if a.mode == "rapide" and "pr_vuln" not in c.etat:
        print("Mode rapide : lancer d'abord python scripts/demo_soutenance.py --preparer")
        return 1
    derouler(c, ordre, a.etape)
    return 0


if __name__ == "__main__":
    sys.exit(main())
