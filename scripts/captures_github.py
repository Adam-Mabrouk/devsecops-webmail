"""Captures d'écran d'une exécution GitHub Actions (dépôt privé).

Le dépôt est privé : Playwright n'a pas de session GitHub et ne peut pas ouvrir les
pages d'Actions. Ce script reconstitue donc localement les trois vues utiles, à partir
des données RÉELLES de l'API GitHub (via `gh api`, déjà authentifié), puis les capture :

  13-github-actions-jobs.png      Résumé de l'exécution : jobs, statuts, durées, annotations
  14-github-job-summary.png       Job Summary de la security gate (Markdown rendu par
                                  l'API Markdown de GitHub, le même moteur que l'interface)
  15-github-artefacts.png         Artefacts publiés (nom, taille, expiration, empreinte)

Chaque image porte en pied de page la mention « reconstitution locale » et l'identifiant
de l'exécution, pour qu'on ne la confonde pas avec une capture du site.

Utilisation (depuis la racine du dépôt, venv des captures) :
  .venv\\Scripts\\python scripts/captures_github.py                 # dernière exécution de « Sécurité »
  .venv\\Scripts\\python scripts/captures_github.py --run 123456789
"""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "docs" / "captures"
LARGEUR = 1600

ICONE = {"success": ("✔", "#1a7f37"), "failure": ("✖", "#cf222e"), "cancelled": ("⊘", "#6e7781"),
         "skipped": ("⊘", "#6e7781"), None: ("●", "#bf8700"), "neutral": ("●", "#6e7781")}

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


def duree(debut: str | None, fin: str | None) -> str:
    if not debut or not fin:
        return "—"
    s = int((datetime.fromisoformat(fin.replace("Z", "+00:00")) -
             datetime.fromisoformat(debut.replace("Z", "+00:00"))).total_seconds())
    return f"{s // 60} min {s % 60:02d} s" if s >= 60 else f"{s} s"


def taille(octets: int) -> str:
    return f"{octets / 1024 / 1024:.1f} Mo" if octets >= 1024 * 1024 else f"{octets / 1024:.1f} Ko"


def page(contenu: str, run: dict) -> str:
    pied = (f"Reconstitution locale à partir des données de l'API GitHub (<code>gh api</code>) — "
            f"dépôt privé {html.escape(run['repository']['full_name'])}, exécution "
            f"{run['id']} (#{run['run_number']}).")
    return (f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><style>{CSS}</style></head>"
            f"<body><div class='page'>{contenu}</div><div class='pied'>{pied}</div></body></html>")


def entete(run: dict, jobs: list, artefacts: list) -> str:
    ic, couleur = ICONE.get(run["conclusion"], ICONE[None])
    evenement = {"push": "Push", "pull_request": "Pull request", "workflow_dispatch": "Manuel"}.get(run["event"], run["event"])
    return f"""
    <div class='entete'>
      <h1><span class='ic' style='color:{couleur}'>{ic}</span>{html.escape(run['display_title'])}
          <span style='color:#59636e;font-weight:400'>· {html.escape(run['name'])} #{run['run_number']}</span></h1>
      <div class='meta'>Déclenché par <b>{evenement}</b> sur la branche <b>{html.escape(run['head_branch'])}</b>,
          commit <code>{run['head_sha'][:7]}</code></div>
      <div class='chiffres'>
        <div><span>Statut</span><strong style='color:{couleur}'>{run['conclusion'] or run['status']}</strong></div>
        <div><span>Durée totale</span><strong>{duree(run['run_started_at'], run['updated_at'])}</strong></div>
        <div><span>Jobs</span><strong>{len(jobs)}</strong></div>
        <div><span>Artefacts</span><strong>{len(artefacts)}</strong></div>
      </div>
    </div>"""


def bloc_job(job: dict) -> str:
    ic, couleur = ICONE.get(job["conclusion"], ICONE[None])
    return (f"<div class='job'><span><span class='ic' style='color:{couleur}'>{ic}</span>"
            f"{html.escape(job['name'])}</span><span class='d'>{duree(job['started_at'], job['completed_at'])}</span></div>")


def vue_jobs(repo: str, run: dict, jobs: list, artefacts: list) -> str:
    analyses = [j for j in jobs if not j["name"].startswith("Security gate")]
    gate = [j for j in jobs if j["name"].startswith("Security gate")]
    # Annotations regroupées par message (la même alerte revient dans chaque job d'analyse).
    groupes: dict[tuple[str, str], list[str]] = {}
    for j in jobs:
        for a in gh_json("api", f"repos/{repo}/check-runs/{j['id']}/annotations"):
            groupes.setdefault((a["annotation_level"], a["message"]), []).append(j["name"])
    annotations = sorted(groupes.items(), key=lambda g: g[0][0] != "failure")
    lignes_annot = "".join(
        f"<div class='annot'><span class='titre' style='color:{'#cf222e' if niveau == 'failure' else '#9a6700'}'>"
        f"{'✖' if niveau == 'failure' else '⚠'} {html.escape(message[:200])}</span>"
        f"<div class='msg'>{len(noms)} occurrence(s), job(s) : {html.escape(', '.join(dict.fromkeys(noms)))}</div></div>"
        for (niveau, message), noms in annotations) or "<div class='annot msg'>Aucune annotation.</div>"
    etapes = "".join(
        f"<tr><td>{html.escape(j['name'])}</td><td>{len(j['steps'])}</td>"
        f"<td>{sum(1 for s in j['steps'] if s['conclusion'] == 'success')}</td>"
        f"<td>{duree(j['started_at'], j['completed_at'])}</td>"
        f"<td style='color:{ICONE.get(j['conclusion'], ICONE[None])[1]}'>{j['conclusion']}</td></tr>" for j in jobs)
    contenu = entete(run, jobs, artefacts) + f"""
    <div class='boite'><h2>security.yml — on: {html.escape(run['event'])}</h2>
      <div class='graphe'>
        <div class='colonne'>{''.join(bloc_job(j) for j in analyses)}</div>
        <div class='fleche'>⟶</div>
        <div class='colonne'>{''.join(bloc_job(j) for j in gate)}</div>
      </div></div>
    <div class='boite'><h2>Jobs</h2><table class='t'>
      <tr><th>Job</th><th>Étapes</th><th>Réussies</th><th>Durée</th><th>Conclusion</th></tr>{etapes}</table></div>
    <div class='boite'><h2>Annotations ({sum(len(n) for _, n in annotations)}, regroupées par message)</h2>{lignes_annot}</div>"""
    return page(contenu, run)


def vue_resume(repo: str, run: dict, jobs: list, artefacts: list) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["gh", "run", "download", str(run["id"]), "-n", "security-gate", "-D", tmp, "-R", repo],
                       check=True, capture_output=True)
        markdown = (Path(tmp) / "resume.md").read_text(encoding="utf-8")
    rendu = subprocess.run(["gh", "api", "markdown", "-f", f"text={markdown}", "-f", "mode=gfm", "-f", f"context={repo}"],
                           capture_output=True, text=True, encoding="utf-8", check=True).stdout
    gate = next(j for j in jobs if j["name"].startswith("Security gate"))
    contenu = (entete(run, jobs, artefacts) +
               f"<div class='boite'><h2>Summary — {html.escape(gate['name'])}</h2></div>"
               f"<div class='markdown'>{rendu}</div>")
    # Sections repliables laissées fermées, comme dans l'interface GitHub.
    return page(contenu, run)


def vue_artefacts(repo: str, run: dict, jobs: list, artefacts: list) -> str:
    lignes = "".join(
        f"<tr><td><b>{html.escape(a['name'])}</b></td><td>{taille(a['size_in_bytes'])}</td>"
        f"<td>{a['expires_at'][:10]}</td><td class='mono'>{html.escape((a.get('digest') or '')[:23])}…</td></tr>"
        for a in sorted(artefacts, key=lambda a: a["name"]))
    contenu = entete(run, jobs, artefacts) + f"""
    <div class='boite'><h2>Artefacts — produits pendant l'exécution</h2><table class='t'>
      <tr><th>Nom</th><th>Taille</th><th>Expire le</th><th>Empreinte</th></tr>{lignes}</table></div>"""
    return page(contenu, run)


def contenu_artefacts(repo: str, run: dict) -> str:
    """Liste des fichiers de chaque artefact (téléchargés), ajoutée sous le tableau."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["gh", "run", "download", str(run["id"]), "-D", tmp, "-R", repo], check=True, capture_output=True)
        lignes = []
        for d in sorted(Path(tmp).iterdir()):
            fichiers = ", ".join(f"<code>{f.name}</code> ({taille(f.stat().st_size)})" for f in sorted(d.iterdir()))
            lignes.append(f"<tr><td><b>{d.name}</b></td><td>{fichiers}</td></tr>")
    return ("<div class='boite'><h2>Contenu des artefacts</h2><table class='t'><tr><th>Artefact</th>"
            f"<th>Fichiers</th></tr>{''.join(lignes)}</table></div>")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", help="identifiant de l'exécution (défaut : dernière exécution du workflow security.yml)")
    a = p.parse_args()
    repo = depot()
    run_id = a.run or gh_json("run", "list", "--workflow", "security.yml", "--limit", "1",
                              "--json", "databaseId")[0]["databaseId"]
    run = gh_json("api", f"repos/{repo}/actions/runs/{run_id}")
    jobs = gh_json("api", f"repos/{repo}/actions/runs/{run_id}/jobs")["jobs"]
    artefacts = gh_json("api", f"repos/{repo}/actions/runs/{run_id}/artifacts")["artifacts"]

    vues = {
        "13-github-actions-jobs.png": vue_jobs(repo, run, jobs, artefacts),
        "14-github-job-summary.png": vue_resume(repo, run, jobs, artefacts),
        "15-github-artefacts.png": vue_artefacts(repo, run, jobs, artefacts).replace(
            "</div><div class='pied'>", contenu_artefacts(repo, run) + "</div><div class='pied'>"),
    }
    SORTIE.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        onglet = navigateur.new_page(viewport={"width": LARGEUR, "height": 900})
        for nom, document in vues.items():
            onglet.set_content(document, wait_until="load")
            onglet.screenshot(path=str(SORTIE / nom), full_page=True)
            print("capture :", SORTIE / nom)
        navigateur.close()
    print(f"Exécution {run_id} ({run['event']}, {run['conclusion']}) : {run['html_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
