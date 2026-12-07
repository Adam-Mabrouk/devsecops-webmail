#!/usr/bin/env python3
"""Captures d'écran de la console DevSecOps (phase 13), pour docs/captures/.

    .venv\\Scripts\\python scripts/captures_console.py              # toutes les vues
    .venv\\Scripts\\python scripts/captures_console.py --seulement 81 87

La console doit tourner (python scripts/console.py). Le script ne déclenche AUCUNE action :
il ouvre chaque vue, attend que les données soient chargées et la photographie en
1920 × 1080 (format du vidéoprojecteur). Les actions (analyse, k6, ZAP) se lancent avant,
depuis la console, pour que la capture montre leur résultat.

  80-console-architecture.png         Étape 1 : 5 blocs, 9 services UP, cibles Prometheus
  81-console-analyse-bloquee.png      Étape 2 : version vulnérable, BLOQUÉ, 2 CRITICAL (CWE-798, CWE-89)
  82-console-analyse-autorisee.png    Étape 2 : version corrigée, AUTORISÉ
  83-console-pipeline.png             Étape 3 : PR vulnérable rouge et bloquée, PR corrigée verte
  84-console-dast.png                 Étape 4 : dernier DAST de main + ZAP baseline local
  85-console-deploiement.png          Étape 5 : SHA en production, signature, sondes 6/6, push → production
  86-console-charge.png               Étape 6 : k6 20 VU / 30 s, p95, erreurs, CPU, RAM
  87-console-securite-observee.png    Étape 7 : vulnérabilités actives, alertes, dernier e-mail
  88-console-preparation.png          Onglet Préparation : checklist
  89-console-securite.png             Onglet Sécurité de la console
  90-console-pr-preparee.png          Étape 3 après --preparer : PR de la préparation, run importé vérifié par SHA
  91-console-pret-remise.png          Onglet Préparation : bandeau, checklist, bouton de remise à zéro
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "docs" / "captures"
VUES = {  # numéro -> (fichier, onglet, étape (touche), sélecteur à attendre)
    80: ("80-console-architecture.png", "demo", 0, "#r-architecture .schema"),
    81: ("81-console-analyse-bloquee.png", "demo", 1, "#r-analyse .decision.bloque"),
    82: ("82-console-analyse-autorisee.png", "demo", 1, "#r-analyse .decision.autorise"),
    83: ("83-console-pipeline.png", "demo", 2, "#r-pipeline table"),
    84: ("84-console-dast.png", "demo", 3, "#r-dast .decision"),
    85: ("85-console-deploiement.png", "demo", 4, "#r-deploiement .chiffres"),
    86: ("86-console-charge.png", "demo", 5, "#r-charge .chiffres"),
    87: ("87-console-securite-observee.png", "demo", 6, "#r-observee .chiffres"),
    88: ("88-console-preparation.png", "preparation", None, "#r-preparation .checklist"),
    89: ("89-console-securite.png", "securite", None, ".grille-securite"),
    90: ("90-console-pr-preparee.png", "demo", 2, "#r-pipeline table"),
    91: ("91-console-pret-remise.png", "preparation", None, "#r-preparation .checklist"),
}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default="http://127.0.0.1:8765/")
    p.add_argument("--seulement", type=int, nargs="*", help="numéros des captures à prendre")
    a = p.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        navigateur = pw.chromium.launch()
        page = navigateur.new_page(viewport={"width": 1920, "height": 1080}, locale="fr-FR",
                                   timezone_id="Europe/Paris")
        for numero, (fichier, onglet, etape, attendu) in VUES.items():
            if a.seulement and numero not in a.seulement:
                continue
            page.goto(a.url, wait_until="load")
            if onglet != "demo":
                page.click(f'.onglet[data-onglet="{onglet}"]')
            elif etape:
                page.click(f'.etapes button[data-etape="{etape}"]')
            try:
                page.wait_for_selector(attendu, timeout=60_000)
            except Exception:   # noqa: BLE001  (capture quand même : elle montrera l'état réel)
                print(f"  {fichier} : « {attendu} » non trouvé, capture de l'état affiché")
            page.wait_for_timeout(1500)
            # Barre fixe masquée (sinon superposée au contenu en pleine page) ; la CSP de la console
            # refuse tout style injecté, d'où le passage par le DOM.
            page.eval_on_selector(".navigation", "n => n.style.display = 'none'")
            page.screenshot(path=str(SORTIE / fichier), full_page=True)
            print(f"  {fichier}")
        navigateur.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
