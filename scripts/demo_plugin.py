#!/usr/bin/env python3
"""Crée les branches du scénario de démonstration (phase 11) : plugin Roundcube annuaire_demo.

    python scripts/demo_plugin.py vulnerable   # branche demo-vulnerabilite (injection SQL + clé en dur)
    python scripts/demo_plugin.py corrige      # branche demo-correction (requête paramétrée, clé hors du code)
    option --pousser : pousse la branche sur GitHub (sinon elle reste locale)

La branche part de origin/main, dans un arbre de travail temporaire (git worktree) : le
dossier de travail courant n'est pas touché. Elle ajoute :
  app/plugins/annuaire_demo/annuaire_demo.php   modèle demo/phase11/annuaire_demo.<variante>.php.modele
  app/config/annuaire_demo.inc.php              activation du plugin
  app/Dockerfile                                copie du plugin et de son activation dans l'image

Le secret de la variante vulnérable est FACTICE et tiré au hasard à chaque création
(secrets.token_urlsafe) : aucune valeur n'est écrite dans main, où Gitleaks la bloquerait.

Gitleaks analyse l'historique de TOUTES les branches (security.yml : fetch-depth 0). Tant
que demo-vulnerabilite existe sur GitHub, toute autre pipeline voit aussi le secret : la
correction commence donc par fermer la PR vulnérable et supprimer sa branche (voir
scripts/demo_soutenance.py, étape « correction »).

Bibliothèque standard uniquement.
"""
from __future__ import annotations

import argparse
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MODELES = RACINE / "demo" / "phase11"
BRANCHES = {"vulnerable": "demo-vulnerabilite", "corrige": "demo-correction"}
MESSAGES = {
    "vulnerable": "DEMO VULNERABLE : plugin annuaire_demo (injection SQL, clé d'API codée en dur)\n\n"
                  "# DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION\n"
                  "Scénario de démonstration de la phase 11 : cette branche doit être bloquée\n"
                  "par la security gate (Semgrep : injection SQL ; Gitleaks : clé d'API).",
    "corrige": "Plugin annuaire_demo : requête paramétrée, clé d'API lue dans l'environnement\n\n"
               "Correction du scénario de démonstration de la phase 11. La clé publiée dans\n"
               "demo-vulnerabilite est révoquée ; la branche vulnérable est supprimée.",
}
GITLEAKS_IMAGE = "zricethezav/gitleaks:v8.30.1"   # même version que security.yml
ANCRE_DOCKERFILE = "COPY config/custom.inc.php /var/roundcube/config/custom.inc.php\n"
AJOUT_DOCKERFILE = (
    "\n# Plugin de démonstration de la phase 11 (recherche rapide dans le carnet d'adresses)\n"
    "# et son activation (incluse après ROUNDCUBEMAIL_PLUGINS par le script de démarrage).\n"
    "# Copié dans l'arbre source que le script de démarrage recopie dans /var/www/html :\n"
    "# un dossier créé directement dans /var/www/html (propriété de root) ferait échouer\n"
    "# cette copie, faite en www-data (constaté : erreur 500, plugins archive et\n"
    "# zipdownload introuvables).\n"
    "COPY plugins/annuaire_demo/ /usr/src/roundcubemail/plugins/annuaire_demo/\n"
    "COPY config/annuaire_demo.inc.php /var/roundcube/config/annuaire_demo.inc.php\n"
)


def git(*args: str, cwd: Path = RACINE, capture: bool = False) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, check=True, text=True, encoding="utf-8",
                       stdout=subprocess.PIPE if capture else None)
    return (r.stdout or "").strip()


def gitleaks_detecte(dossier: Path) -> bool | None:
    """Gitleaks (même version que la CI) détecte-t-il un secret dans `dossier` ?
    None si Docker n'est pas disponible (vérification sautée)."""
    try:
        r = subprocess.run(["docker", "run", "--rm", "-v", f"{dossier}:/scan:ro", GITLEAKS_IMAGE,
                            "dir", "/scan", "--no-banner", "--redact", "--exit-code", "3"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode not in (0, 3):
        return None
    return r.returncode == 3


def installer(dossier: Path, variante: str) -> None:
    """Écrit le plugin (variante vulnerable ou corrige) dans l'arbre de travail `dossier`."""
    modele = (MODELES / f"annuaire_demo.{variante}.php.modele").read_text(encoding="utf-8")
    plugin = dossier / "app" / "plugins" / "annuaire_demo"
    plugin.mkdir(parents=True, exist_ok=True)
    for essai in range(5):
        # Valeur factice aléatoire (43 caractères, forte entropie). Gitleaks ignore une valeur
        # qui contient un mot de sa liste d'exclusion (rare) : on vérifie, et on retire au besoin.
        code = modele.replace("{{CLE_FACTICE}}", secrets.token_urlsafe(32))
        (plugin / "annuaire_demo.php").write_text(code, encoding="utf-8", newline="\n")
        if variante != "vulnerable":
            break
        detecte = gitleaks_detecte(plugin)
        if detecte is None:
            print("Docker indisponible : détection Gitleaks non vérifiée localement")
            break
        if detecte:
            print("Gitleaks (local) : clé factice détectée, comme attendu")
            break
    else:
        sys.exit("Gitleaks ne détecte pas la clé factice après 5 essais")
    (dossier / "app" / "config" / "annuaire_demo.inc.php").write_text(
        (MODELES / "annuaire_demo.inc.php.modele").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    dockerfile = dossier / "app" / "Dockerfile"
    texte = dockerfile.read_text(encoding="utf-8")
    if "plugins/annuaire_demo/" not in texte:
        if ANCRE_DOCKERFILE not in texte:
            sys.exit("app/Dockerfile : ligne d'ancrage introuvable")
        texte = texte.replace(ANCRE_DOCKERFILE, ANCRE_DOCKERFILE + AJOUT_DOCKERFILE)
        dockerfile.write_text(texte, encoding="utf-8", newline="\n")


def creer_branche(variante: str, pousser: bool = False, base: str = "origin/main") -> str:
    """Crée (ou recrée) la branche de la variante à partir de `base` ; renvoie son nom."""
    branche = BRANCHES[variante]
    git("fetch", "--quiet", "origin")
    if git("branch", "--list", branche, capture=True):
        git("branch", "-D", branche)
    with tempfile.TemporaryDirectory(prefix="demo-plugin-") as tmp:
        arbre = Path(tmp) / "arbre"
        git("worktree", "add", "--quiet", "-b", branche, str(arbre), base)
        try:
            installer(arbre, variante)
            git("add", "app", cwd=arbre)
            git("commit", "--quiet", "-m", MESSAGES[variante], cwd=arbre)
            if pousser:
                git("push", "--quiet", "-u", "origin", branche, cwd=arbre)
        finally:
            git("worktree", "remove", "--force", str(arbre))
    print(f"Branche {branche} créée depuis {base}" + (" et poussée" if pousser else " (locale)"))
    return branche


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("variante", choices=sorted(BRANCHES))
    p.add_argument("--pousser", action="store_true", help="pousse la branche sur GitHub")
    p.add_argument("--base", default="origin/main", help="point de départ (défaut : origin/main)")
    a = p.parse_args()
    creer_branche(a.variante, a.pousser, a.base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
