#!/usr/bin/env python3
"""Remet la démonstration de soutenance (phase 11) dans son état initial, et vérifie que la
machine tient avec toutes les piles démarrées.

    python scripts/remise_a_zero_demo.py                  # tout (≈ 15 min si main contient le plugin)
    python scripts/remise_a_zero_demo.py --sans-main      # sans retirer le plugin de main
    python scripts/remise_a_zero_demo.py --ressources-seulement --duree 300
                                                          # relevé RAM/CPU seul (ex. pendant un k6)

Étapes :
  1. GitHub : ferme les PR ouvertes des branches demo-vulnerabilite et demo-correction,
     supprime ces branches (distantes et locales). Gitleaks analyse toutes les branches :
     une branche vulnérable oubliée rendrait rouge toute autre pipeline.
  2. main : si le plugin annuaire_demo y a été fusionné, ouvre une PR qui le retire
     (branche demo-remise-a-zero), attend les checks obligatoires, puis la fusionne.
     La chaîne Sécurité → DAST → Publication redéploie ensuite l'image sans le plugin
     (≈ 10 min, en arrière-plan, rien à faire).
  3. DefectDojo : réimporte les dernières exécutions de main (les vulnérabilités de la
     démonstration sont clôturées ; l'alerte VulnerabiliteCritique se résout).
  4. Boîte alertes@ vidée (les e-mails de la démonstration précédente disparaissent).
  5. reports/demo/etat.json archivé : la préparation (--preparer) peut être relancée.
  6. Vérification : tout est UP, puis relevé RAM/CPU de tous les conteneurs (pic sur
     --duree secondes), mémoire de l'hôte Windows ; verdict par rapport aux seuils.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo_plugin  # noqa: E402
import demo_soutenance as d  # noqa: E402

BRANCHE_RAZ = "demo-remise-a-zero"
SEUIL_RAM = 0.85   # part de la mémoire de la VM Docker (même seuil que l'alerte MemoireElevee)
SEUIL_CPU = 0.80   # part des cœurs (même seuil que l'alerte CPU)


def nettoyer_github() -> None:
    d.titre("1. GitHub : PR et branches de démonstration")
    for branche in (d.BR_VULN, d.BR_CORR, BRANCHE_RAZ):
        pr = d.pr_ouverte(branche)
        if pr and branche != BRANCHE_RAZ:
            d.executer("gh", "pr", "close", str(pr["number"]), "--comment", "Remise à zéro de la démonstration.")
            d.ok(f"PR #{pr['number']} ({branche}) fermée")
        distante = d.executer("git", "ls-remote", "--heads", "origin", branche, verifier=False)
        if distante and branche != BRANCHE_RAZ:
            d.executer("git", "push", "origin", "--delete", branche)
            d.ok(f"branche distante {branche} supprimée")
        if d.executer("git", "branch", "--list", branche, verifier=False):
            d.executer("git", "branch", "-D", branche)
            d.ok(f"branche locale {branche} supprimée")
    d.executer("git", "fetch", "--prune", "--quiet", "origin")


def retirer_de_main(attendre: bool) -> None:
    d.titre("2. main : retrait du plugin annuaire_demo")
    d.executer("git", "fetch", "--quiet", "origin")
    present = d.executer("git", "ls-tree", "-d", "--name-only", "origin/main", "app/plugins/annuaire_demo",
                         verifier=False)
    if not present:
        d.ok("main ne contient pas le plugin : rien à faire")
        return
    pr = d.pr_ouverte(BRANCHE_RAZ)
    if not pr:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="demo-raz-") as tmp:
            arbre = Path(tmp) / "arbre"
            d.executer("git", "worktree", "add", "--quiet", "-B", BRANCHE_RAZ, str(arbre), "origin/main")
            try:
                d.executer("git", "rm", "-r", "--quiet", "app/plugins/annuaire_demo",
                           "app/config/annuaire_demo.inc.php", cwd=arbre)
                dockerfile = arbre / "app" / "Dockerfile"
                texte = dockerfile.read_text(encoding="utf-8")
                dockerfile.write_text(texte.replace(demo_plugin.AJOUT_DOCKERFILE, ""), encoding="utf-8", newline="\n")
                if "annuaire_demo" in dockerfile.read_text(encoding="utf-8"):
                    sys.exit("app/Dockerfile : lignes du plugin non reconnues, à retirer à la main")
                d.executer("git", "add", "app/Dockerfile", cwd=arbre)
                d.executer("git", "commit", "--quiet", "-m",
                           "Remise à zéro de la démonstration : retrait du plugin annuaire_demo\n\n"
                           "main revient à l'état d'avant la démonstration de la phase 11 "
                           "(scripts/remise_a_zero_demo.py).\n\n"
                           "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", cwd=arbre)
                d.executer("git", "push", "--quiet", "-u", "origin", BRANCHE_RAZ, cwd=arbre)
            finally:
                d.executer("git", "worktree", "remove", "--force", str(arbre), verifier=False)
        pr = d.creer_pr(BRANCHE_RAZ, "Remise à zéro de la démonstration : retrait du plugin annuaire_demo",
                        "Retire de `main` le plugin de démonstration fusionné pendant la répétition, pour "
                        "pouvoir rejouer le scénario (`scripts/remise_a_zero_demo.py`).\n\n"
                        "🤖 Generated with [Claude Code](https://claude.com/claude-code)")
    d.ok(f"PR #{pr['number']} : {pr['url']}")
    if not attendre:
        d.info("Fusionner la PR quand ses checks sont verts (gh pr merge --merge --delete-branch).")
        return

    def termine():
        etat = d.checks(pr["number"])
        return all(etat.get(n) in ("pass", "fail", "cancel") for n in d.CHECKS_OBLIGATOIRES) and etat
    etat = d.attendre(termine, f"checks obligatoires de la PR #{pr['number']}", 25)
    if any(etat.get(n) != "pass" for n in d.CHECKS_OBLIGATOIRES):
        d.afficher_checks(pr["number"])
        sys.exit("Un check obligatoire est rouge : PR non fusionnée")
    d.executer("gh", "pr", "merge", str(pr["number"]), "--merge", "--delete-branch")
    d.ok(f"PR #{pr['number']} fusionnée ; la chaîne redéploie l'image sans le plugin (≈ 10 min)")


def reimporter_defectdojo() -> None:
    d.titre("3. DefectDojo : retour à l'état de main")
    sortie = d.executer(sys.executable, "scripts/sync_defectdojo.py", verifier=False)
    for ligne in sortie.splitlines()[-7:]:
        d.info(ligne)


def vider_boite() -> None:
    d.titre("4. Boîte alertes@ vidée")
    try:
        import demo_alertes
        demo_alertes.BoiteAlertes().vider()
        d.ok("boîte alertes@ vide")
    except Exception as e:   # noqa: BLE001 (GreenMail indisponible : on continue)
        d.ko(f"boîte non vidée : {e}")


def archiver_etat() -> None:
    d.titre("5. État de la démonstration")
    if d.FICHIER_ETAT.exists():
        cible = d.DOSSIER / f"etat-{datetime.now():%Y%m%d-%H%M%S}.json"
        d.FICHIER_ETAT.rename(cible)
        d.ok(f"état archivé : {cible.relative_to(d.RACINE)}")
    else:
        d.ok("aucun état à archiver")


def memoire_hote() -> tuple[float, float] | None:
    """(Gio utilisés, Gio au total) de Windows, mémoire de la VM Docker comprise."""
    try:
        sortie = subprocess.run(["powershell", "-NoProfile", "-Command",
                                 "$o=Get-CimInstance Win32_OperatingSystem; "
                                 "\"$($o.TotalVisibleMemorySize) $($o.FreePhysicalMemory)\""],
                                capture_output=True, text=True, timeout=30).stdout.split()
        total, libre = (int(x) / 1024 ** 2 for x in sortie)
        return total - libre, total
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def releve_ressources(duree: int) -> dict:
    d.titre(f"6. Ressources : toutes les piles démarrées (pic sur {duree} s)")
    pic = None
    fin = time.monotonic() + duree
    while True:
        r = d.ressources()
        if pic is None or r["memoire_gio"] > pic["memoire_gio"]:
            pic = {**r, "cpu_max": max(r["cpu_pourcent"], (pic or {}).get("cpu_max", 0))}
        else:
            pic["cpu_max"] = max(pic["cpu_max"], r["cpu_pourcent"])
        if time.monotonic() >= fin:
            break
        time.sleep(5)
    hote = memoire_hote()
    part_ram = pic["memoire_gio"] / pic["memoire_totale_gio"]
    part_cpu = pic["cpu_max"] / (pic["coeurs"] * 100)
    (d.ok if part_ram < SEUIL_RAM else d.ko)(
        f"RAM des {pic['conteneurs']} conteneurs : {pic['memoire_gio']:.1f} Gio / {pic['memoire_totale_gio']:.1f} Gio "
        f"de la VM Docker ({part_ram:.0%}, seuil {SEUIL_RAM:.0%})")
    (d.ok if part_cpu < SEUIL_CPU else d.ko)(
        f"CPU max : {pic['cpu_max']:.0f} % sur {pic['coeurs'] * 100} % ({part_cpu:.0%}, seuil {SEUIL_CPU:.0%})")
    if hote:
        d.info(f"Hôte Windows : {hote[0]:.1f} Gio utilisés sur {hote[1]:.1f} Gio ({hote[0] / hote[1]:.0%})")
    d.info("Conteneurs les plus gourmands (RAM) :")
    for nom, mio, cpu in pic["top"]:
        d.info(f"   {nom:50} {mio:7.0f} Mio  {cpu:6.1f} % CPU")
    pic["hote_gio"] = hote
    d.DOSSIER.mkdir(parents=True, exist_ok=True)
    fichier = d.DOSSIER / f"ressources-{datetime.now():%Y%m%d-%H%M%S}.json"
    fichier.write_text(json.dumps(pic, indent=2, ensure_ascii=False), encoding="utf-8")
    d.info(f"relevé : {fichier.relative_to(d.RACINE)}")
    return pic


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--sans-main", action="store_true", help="ne retire pas le plugin de main")
    p.add_argument("--sans-attendre", action="store_true", help="ouvre la PR de retrait sans attendre ni fusionner")
    p.add_argument("--ressources-seulement", action="store_true", help="relevé RAM/CPU seul")
    p.add_argument("--duree", type=int, default=30, help="durée du relevé RAM/CPU (s)")
    a = p.parse_args()
    if not a.ressources_seulement:
        nettoyer_github()
        if not a.sans_main:
            retirer_de_main(not a.sans_attendre)
        reimporter_defectdojo()
        vider_boite()
        archiver_etat()
        d.titre("Vérification : tout est UP")
        d.verifier_tout()
    releve_ressources(a.duree)
    return 0


if __name__ == "__main__":
    sys.exit(main())
