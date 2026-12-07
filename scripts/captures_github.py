r"""Captures d'écran des pages GitHub du projet (Playwright).

Le dépôt est public depuis la phase 7 : les pages d'Actions et de pull request sont
capturées telles qu'un visiteur NON CONNECTÉ les voit (vraies captures du site) :

  13-github-actions-main.png        Exécution de security.yml sur main : jobs, annotations
  15-github-artefacts.png           Artefacts de cette exécution (section de la même page)
  16-github-run-bloque.png          Exécution bloquée par la security gate (PR de démonstration)
  17-github-pr-bloquee-checks.png   Onglet Checks de la PR de démonstration
  18-github-pr-secret-detecte.png   PR de démonstration : secret signalé par code scanning

Phase 8 (option --dast <id d'exécution de deploy-dast.yml>), seule capture prise :
  27-github-dast-execution.png      Exécution « Déploiement et DAST » : jobs, annotations, artefacts

Pages réservées aux utilisateurs connectés (option --connecte) : Chromium s'ouvre en mode
visible sur https://github.com/login et attend que l'utilisateur se connecte lui-même
(double authentification comprise ; le script ne demande ni ne lit aucun mot de passe).
La session est enregistrée HORS du dépôt (--session, défaut %USERPROFILE%\.github-session-captures.json)
pour les exécutions suivantes, puis supprimée avec --effacer-session. Aucune page n'est
modifiée : le script ne fait que naviguer et capturer.

  14-github-job-summary.png         Job Summary réel de l'exécution sur main (--run-main)
  19-github-job-summary-bloque.png  Job Summary réel de l'exécution bloquée (--run-bloque)
  22-github-protection-main.png     Settings > Branches > règle de main (page d'édition, rien n'est enregistré)
  28-github-dast-job-summary.png    Job Summary réel de la gate DAST (--dast)
  30-github-security-zap.png        Security > Code scanning, filtre sur l'outil ZAP (« ZAP Medium Issue »)

Phase 10 bis (option --phase10bis), vraies pages publiques :
  56-github-publication.png         Exécution « Publication de l'image » (workflow_run après la DAST)
  57-ghcr-paquet.png                Paquet ghcr.io de l'image (étiquettes SHA, main, signatures)
  64-github-issue-incident.png      Issue ouverte par Alertmanager puis fermée à la résolution
  65-github-issues-incidents.png    Liste des issues « incident » (ouvertes et fermées automatiquement)
  66-github-job-tests.png           Exécution de security.yml avec le job « Tests » (option --run-tests)
  67-github-protection-main.png     Protection de main (reconstitution à partir de l'API : page réservée
                                    au propriétaire), checks obligatoires « Security gate » et « Tests »

Phase 11 (option --phase11 <PR vulnérable> <PR de correction>), vraies pages publiques :
  68-github-pr-demo-checks.png      PR vulnérable, onglet Checks : Semgrep, Gitleaks et gate en échec
  69-github-pr-demo-code-scanning.png PR vulnérable : alertes de code scanning sur les deux lignes
  70-github-pr-correction.png       PR de correction : checks verts, fusionnée
  71-github-chaine-main.png         Actions : Sécurité → Déploiement et DAST → Publication sur main
Phase 11, page réservée (--connecte --pr-bloquee <PR vulnérable>, PR encore ouverte) :
  21-github-pr-fusion-bloquee.png   Bloc de fusion : « Merging is blocked », checks obligatoires

Utilisation (depuis la racine du dépôt, venv des captures, gh authentifié) :
  .venv\Scripts\python scripts/captures_github.py --run-main <id> --run-bloque <id> --pr <numéro>
  (sans option : dernière exécution push de main, dernière exécution en échec, PR liée)
  .venv\Scripts\python scripts/captures_github.py --connecte --run-main <id> --run-bloque <id> --dast <id> --effacer-session
"""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "docs" / "captures"
LARGEUR = 1600

CSS = """
* { box-sizing: border-box; }
body { margin: 0; background: #f6f8fa; color: #1f2328;
       font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; }
.page { padding: 24px 32px 16px; }
.entete { background: #fff; border: 1px solid #d1d9e0; border-radius: 6px; padding: 16px 20px; margin-bottom: 16px; }
.entete h1 { font-size: 22px; font-weight: 600; margin: 0 0 6px; }
.entete .meta { color: #59636e; }
.entete .meta b { color: #1f2328; }
.chiffres { display: flex; gap: 40px; margin-top: 12px; }
.chiffres div span { display: block; color: #59636e; font-size: 12px; }
.chiffres div strong { font-size: 16px; }
.boite { background: #fff; border: 1px solid #d1d9e0; border-radius: 6px; margin-bottom: 16px; }
.boite h2 { font-size: 14px; margin: 0; padding: 12px 16px; border-bottom: 1px solid #d1d9e0; background: #f6f8fa;
            border-radius: 6px 6px 0 0; }
.graphe { display: flex; align-items: center; gap: 48px; padding: 28px 32px; }
.colonne { display: flex; flex-direction: column; gap: 12px; }
.job { background: #fff; border: 1px solid #d1d9e0; border-radius: 6px; padding: 10px 14px; width: 380px;
       display: flex; justify-content: space-between; box-shadow: 0 1px 0 rgba(31,35,40,.04); }
.job .d { color: #59636e; font-variant-numeric: tabular-nums; }
.fleche { font-size: 28px; color: #8c959f; }
.ic { font-weight: 700; margin-right: 8px; }
table.t { width: 100%; border-collapse: collapse; }
table.t th, table.t td { text-align: left; padding: 10px 16px; border-top: 1px solid #d1d9e0; vertical-align: top; }
table.t th { background: #f6f8fa; font-weight: 600; border-top: none; }
code, .mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; }
.annot { padding: 10px 16px; border-top: 1px solid #d1d9e0; }
.annot:first-of-type { border-top: none; }
.annot .titre { font-weight: 600; }
.annot .msg { color: #59636e; }
.pied { color: #59636e; font-size: 12px; padding: 4px 32px 18px; }
/* Rendu Markdown (sous-ensemble de github-markdown-css) */
.markdown { background: #fff; border: 1px solid #d1d9e0; border-radius: 6px; padding: 24px 32px; }
.markdown h2 { font-size: 22px; border-bottom: 1px solid #d1d9e0; padding-bottom: 6px; margin-top: 0; }
.markdown h3 { font-size: 17px; margin: 24px 0 10px; }
.markdown table { border-collapse: collapse; margin: 8px 0 16px; display: table; }
.markdown th, .markdown td { border: 1px solid #d1d9e0; padding: 6px 13px; }
.markdown th { background: #f6f8fa; font-weight: 600; }
.markdown tr:nth-child(2n) td { background: #f6f8fa; }
.markdown code { background: rgba(129,139,152,.12); padding: 2px 5px; border-radius: 6px; }
.markdown a { color: #0969da; text-decoration: none; }
.markdown details { margin: 8px 0; }
.markdown summary { cursor: pointer; color: #0969da; }
.markdown-alert { border-left: 4px solid #cf222e; padding: 4px 14px; margin: 10px 0; }
"""


def gh_json(*args: str):
    sortie = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return json.loads(sortie)


def depot() -> str:
    return gh_json("repo", "view", "--json", "nameWithOwner")["nameWithOwner"]


def capturer_pages(repo: str, run_main: dict, run_bloque: dict | None, pr: int | None) -> None:
    base = f"https://github.com/{repo}"
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        onglet = navigateur.new_page(viewport={"width": LARGEUR, "height": 900})

        def ouvrir(url: str):
            reponse = onglet.goto(url, wait_until="networkidle")
            if reponse is None or reponse.status != 200:
                sys.exit(f"Page inaccessible sans connexion ({reponse.status if reponse else '?'}) : {url}")
            onglet.wait_for_timeout(1500)

        def capture(nom: str, **options):
            onglet.screenshot(path=str(SORTIE / nom), **options)
            print("capture :", SORTIE / nom)

        ouvrir(f"{base}/actions/runs/{run_main['id']}")
        capture("13-github-actions-main.png", full_page=True)
        # Section « Artifacts » de la même page : du titre à la dernière ligne du tableau.
        titre = onglet.get_by_role("heading", name="Artifacts").bounding_box()
        derniere = onglet.get_by_text("security-gate", exact=True).last.bounding_box()
        capture("15-github-artefacts.png", full_page=True, clip={
            "x": titre["x"] - 30, "y": titre["y"] - 30, "width": LARGEUR - titre["x"] + 6,
            "height": derniere["y"] + derniere["height"] + 40 - titre["y"]})

        if run_bloque:
            ouvrir(f"{base}/actions/runs/{run_bloque['id']}")
            capture("16-github-run-bloque.png", full_page=True)
        if pr:
            ouvrir(f"{base}/pull/{pr}/checks")
            capture("17-github-pr-bloquee-checks.png", full_page=True)
            ouvrir(f"{base}/pull/{pr}")
            capture("18-github-pr-secret-detecte.png", full_page=True)
        navigateur.close()


def capturer_phase10bis(repo: str, run_publication: str, issue: int, run_tests: str | None) -> None:
    base = f"https://github.com/{repo}"
    paquet = f"{base}/pkgs/container/{repo.split('/')[1]}%2Fwebmail-roundcube"
    pages = [(f"{base}/actions/runs/{run_publication}", "56-github-publication.png"),
             (paquet, "57-ghcr-paquet.png"),
             (f"{base}/issues/{issue}", "64-github-issue-incident.png"),
             (f"{base}/issues?q=label%3Aincident", "65-github-issues-incidents.png")]
    if run_tests:
        pages.append((f"{base}/actions/runs/{run_tests}", "66-github-job-tests.png"))
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        onglet = navigateur.new_page(viewport={"width": LARGEUR, "height": 900})
        for url, nom in pages:
            reponse = onglet.goto(url, wait_until="networkidle")
            if reponse is None or reponse.status != 200:
                sys.exit(f"Page inaccessible sans connexion : {url}")
            onglet.wait_for_timeout(1500)
            # Paquet : le haut de page suffit (versions, signatures) ; le README du dépôt suit.
            onglet.screenshot(path=str(SORTIE / nom), full_page=nom != "57-ghcr-paquet.png")
            print("capture :", SORTIE / nom)
        navigateur.close()


def capturer_protection(repo: str) -> None:
    """Reconstitution de la protection de main à partir de l'API (données réelles)."""
    pr = gh_json("api", f"repos/{repo}/branches/main/protection")
    oui = lambda v: "✔ oui" if v else "✖ non"   # noqa: E731
    revues = pr.get("required_pull_request_reviews") or {}
    lignes = [
        ("Pull request obligatoire avant fusion", oui(bool(revues))),
        ("Approbations requises", str(revues.get("required_approving_review_count", "—"))),
        ("Branche à jour avec main avant fusion (strict)", oui(pr["required_status_checks"]["strict"])),
        ("Checks obligatoires", "<br>".join(f"<code>{html.escape(c['context'])}</code>"
                                           for c in pr["required_status_checks"]["checks"])),
        ("Règles appliquées aux administrateurs", oui(pr["enforce_admins"]["enabled"])),
        ("Conversations résolues avant fusion", oui(pr["required_conversation_resolution"]["enabled"])),
        ("Poussée forcée autorisée", oui(pr["allow_force_pushes"]["enabled"])),
        ("Suppression de la branche autorisée", oui(pr["allow_deletions"]["enabled"])),
    ]
    corps = "".join(f"<tr><td>{html.escape(a)}</td><td>{b}</td></tr>" for a, b in lignes)
    document = f"""<html><head><meta charset="utf-8"><style>{CSS}
      table{{border-collapse:collapse;width:100%}} td{{border:1px solid #d0d7de;padding:10px 14px;font-size:15px}}
      td:first-child{{width:45%;background:#f6f8fa}}</style></head><body>
      <div class="boite"><h2>{html.escape(repo)} — Settings → Branches → règle de protection de <code>main</code></h2>
      <table>{corps}</table></div>
      <p class="pied">Reconstitution locale à partir de l'API GitHub
      (<code>GET repos/{html.escape(repo)}/branches/main/protection</code>), le {datetime.now():%d/%m/%Y %H:%M} :
      la page des paramètres n'est visible que du propriétaire du dépôt.</p></body></html>"""
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        onglet = navigateur.new_page(viewport={"width": LARGEUR, "height": 600})
        onglet.set_content(document, wait_until="load")
        onglet.screenshot(path=str(SORTIE / "67-github-protection-main.png"), full_page=True)
        navigateur.close()
    print("capture (reconstitution) :", SORTIE / "67-github-protection-main.png")


# ------------------------------------------------------------------ pages réservées (connecté)
SESSION_DEFAUT = Path.home() / ".github-session-captures.json"
OUTIL_ZAP = "ZAP Medium Issue"   # nom de l'outil écrit par le rapport SARIF de ZAP


def attendre(onglet, condition, message: str, minutes: int) -> None:
    """Attend (sans rien cliquer) qu'une condition sur la page devienne vraie."""
    print(message, flush=True)
    for _ in range(minutes * 30):
        if condition():
            return
        onglet.wait_for_timeout(2000)
    sys.exit(f"Délai dépassé ({minutes} min) : {message}")


def connecte(contexte) -> bool:
    return any(c["name"] == "logged_in" and c["value"] == "yes" for c in contexte.cookies("https://github.com"))


def capturer_connecte(repo: str, session: Path, runs: dict[str, str | None], pr_bloquee: int | None = None) -> None:
    base = f"https://github.com/{repo}"
    if pr_bloquee:   # phase 11 : seulement le bloc de fusion de la PR bloquée (capture 21)
        capturer_session(session, [(f"{base}/pull/{pr_bloquee}", "21-github-pr-fusion-bloquee.png", "pr")])
        return
    regle = gh_json("api", "graphql", "-f", "query={repository(owner:\"%s\",name:\"%s\")"
                    "{branchProtectionRules(first:10){nodes{databaseId pattern}}}}" % tuple(repo.split("/")))
    id_regle = next(n["databaseId"] for n in regle["data"]["repository"]["branchProtectionRules"]["nodes"]
                    if n["pattern"] == "main")
    filtre = f'is:open branch:main tool:"{OUTIL_ZAP}"'
    pages = [(f"{base}/security/code-scanning?query={quote(filtre)}", "30-github-security-zap.png", None),
             (f"{base}/settings/branch_protection_rules/{id_regle}", "22-github-protection-main.png", None)]
    for cle, nom in (("main", "14-github-job-summary.png"), ("bloque", "19-github-job-summary-bloque.png"),
                     ("dast", "28-github-dast-job-summary.png")):
        if runs.get(cle):
            pages.append((f"{base}/actions/runs/{runs[cle]}", nom, "summary"))
    capturer_session(session, pages)


def capturer_session(session: Path, pages: list[tuple[str, str, str | None]]) -> None:
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch(headless=False)
        contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": 900}, locale="fr-FR",
                                          storage_state=str(session) if session.exists() else None)
        onglet = contexte.new_page()
        if not connecte(contexte):
            onglet.goto("https://github.com/login")
            attendre(onglet, lambda: connecte(contexte),
                     "Connectez-vous à GitHub dans la fenêtre Chromium (double authentification comprise)…", 15)
            onglet.wait_for_timeout(2000)
        contexte.storage_state(path=str(session))
        print(f"Session enregistrée hors du dépôt : {session}")

        for url, nom, type_ in pages:
            # Pas de « networkidle » : une page GitHub connectée garde des connexions en direct ouvertes.
            onglet.goto(url, wait_until="load", timeout=60000)
            onglet.wait_for_timeout(3000)
            # Page « Confirm access » (mode sudo de GitHub) : l'utilisateur la valide lui-même.
            attendre(onglet, lambda: "/sessions/sudo" not in onglet.url and not onglet.get_by_text(
                     "Confirm access", exact=False).count(),
                     "Si GitHub demande « Confirm access », confirmez dans la fenêtre…", 10)
            if "/login" in onglet.url:
                sys.exit(f"Session expirée : relancer pour se reconnecter ({url})")
            if type_ == "pr":
                # Bloc de fusion, en bas de la conversation : défiler, puis capturer la fenêtre.
                for _ in range(6):
                    onglet.mouse.wheel(0, 4000)
                    onglet.wait_for_timeout(800)
                onglet.wait_for_timeout(3000)
                bloc = onglet.get_by_text("Merging is blocked", exact=False).first
                if bloc.count():
                    bloc.scroll_into_view_if_needed()
                    onglet.mouse.wheel(0, 250)
                    onglet.wait_for_timeout(1500)
                    onglet.screenshot(path=str(SORTIE / nom))
                    print("capture (connecté) :", SORTIE / nom)
                    continue
                print("« Merging is blocked » introuvable : page entière")
            if type_ == "summary":
                # Le Job Summary est chargé à la demande sous le graphe des jobs : défiler jusqu'en bas.
                for _ in range(6):
                    onglet.mouse.wheel(0, 4000)
                    onglet.wait_for_timeout(800)
                onglet.wait_for_timeout(3000)
            onglet.wait_for_timeout(2000)
            onglet.screenshot(path=str(SORTIE / nom), full_page=True)
            print("capture (connecté) :", SORTIE / nom)
        contexte.storage_state(path=str(session))
        navigateur.close()


def capturer_phase11(repo: str, pr_vuln: int, pr_corr: int) -> None:
    base = f"https://github.com/{repo}"
    pages = [(f"{base}/pull/{pr_vuln}/checks", "68-github-pr-demo-checks.png"),
             (f"{base}/pull/{pr_vuln}", "69-github-pr-demo-code-scanning.png"),
             (f"{base}/pull/{pr_corr}", "70-github-pr-correction.png"),
             (f"{base}/actions?query=branch%3Amain", "71-github-chaine-main.png")]
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        onglet = navigateur.new_page(viewport={"width": LARGEUR, "height": 900})
        for url, nom in pages:
            # « load » + attente : les pages de checks gardent des connexions ouvertes (pas de networkidle).
            reponse = onglet.goto(url, wait_until="load", timeout=60000)
            if reponse is None or reponse.status != 200:
                sys.exit(f"Page inaccessible sans connexion : {url}")
            onglet.wait_for_timeout(5000)
            onglet.screenshot(path=str(SORTIE / nom), full_page=nom != "71-github-chaine-main.png")
            print("capture :", SORTIE / nom)
        navigateur.close()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run-main", help="exécution de security.yml sur main (défaut : dernier push)")
    p.add_argument("--run-bloque", help="exécution bloquée par la gate (défaut : dernier échec)")
    p.add_argument("--pr", type=int, help="pull request de démonstration (défaut : celle de l'exécution bloquée)")
    p.add_argument("--dast", help="exécution de deploy-dast.yml : ne prend que les captures 27 et 28 (phase 8)")
    p.add_argument("--phase10bis", metavar="RUN_PUBLICATION",
                   help="exécution de publication.yml : captures 56, 57, 64, 65 (et 66 avec --run-tests)")
    p.add_argument("--issue", type=int, help="issue d'incident à capturer (avec --phase10bis)")
    p.add_argument("--run-tests", help="exécution de security.yml avec le job Tests (capture 66)")
    p.add_argument("--phase11", type=int, nargs=2, metavar=("PR_VULNERABLE", "PR_CORRECTION"),
                   help="captures 68 à 71 (scénario de soutenance)")
    p.add_argument("--pr-bloquee", type=int, help="avec --connecte : capture 21 seulement (PR bloquée ouverte)")
    p.add_argument("--connecte", action="store_true",
                   help="pages réservées aux utilisateurs connectés : 30, 22, et 14/19/28 avec --run-main/--run-bloque/--dast")
    p.add_argument("--session", type=Path, default=SESSION_DEFAUT, help="fichier de session (hors du dépôt)")
    p.add_argument("--effacer-session", action="store_true", help="supprime le fichier de session à la fin")
    a = p.parse_args()
    repo = depot()
    if a.connecte:
        if RACINE in a.session.resolve().parents:
            sys.exit("Le fichier de session doit être HORS du dépôt")
        SORTIE.mkdir(parents=True, exist_ok=True)
        try:
            capturer_connecte(repo, a.session, {"main": a.run_main, "bloque": a.run_bloque, "dast": a.dast},
                              a.pr_bloquee)
        finally:
            if a.effacer_session and a.session.exists():
                a.session.unlink()
                print("Session supprimée :", a.session)
        return 0
    if a.phase11:
        SORTIE.mkdir(parents=True, exist_ok=True)
        capturer_phase11(repo, *a.phase11)
        return 0
    if a.phase10bis:
        SORTIE.mkdir(parents=True, exist_ok=True)
        capturer_phase10bis(repo, a.phase10bis, a.issue, a.run_tests)
        capturer_protection(repo)
        return 0
    SORTIE.mkdir(parents=True, exist_ok=True)

    if a.dast:
        run_dast = gh_json("api", f"repos/{repo}/actions/runs/{a.dast}")
        with sync_playwright() as pw:
            navigateur = pw.chromium.launch()
            onglet = navigateur.new_page(viewport={"width": LARGEUR, "height": 900})
            reponse = onglet.goto(f"https://github.com/{repo}/actions/runs/{a.dast}", wait_until="networkidle")
            if reponse is None or reponse.status != 200:
                sys.exit("Page d'exécution inaccessible sans connexion")
            onglet.wait_for_timeout(1500)
            onglet.screenshot(path=str(SORTIE / "27-github-dast-execution.png"), full_page=True)
            navigateur.close()
        print("capture :", SORTIE / "27-github-dast-execution.png")
        return 0

    def run(identifiant):
        return gh_json("api", f"repos/{repo}/actions/runs/{identifiant}")

    id_main = a.run_main or gh_json("run", "list", "--workflow", "security.yml", "--branch", "main", "--event", "push",
                                    "--limit", "1", "--json", "databaseId")[0]["databaseId"]
    echecs = gh_json("run", "list", "--workflow", "security.yml", "--status", "failure", "--limit", "1", "--json", "databaseId")
    id_bloque = a.run_bloque or (echecs[0]["databaseId"] if echecs else None)
    run_main, run_bloque = run(id_main), run(id_bloque) if id_bloque else None
    pr = a.pr or (run_bloque["pull_requests"][0]["number"] if run_bloque and run_bloque["pull_requests"] else None)

    SORTIE.mkdir(parents=True, exist_ok=True)
    capturer_pages(repo, run_main, run_bloque, pr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
