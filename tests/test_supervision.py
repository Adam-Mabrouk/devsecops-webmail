"""Cohérence de la supervision : runbooks, modèle d'e-mail, tableaux de bord générés."""
import json
import re

import yaml

import generer_dashboards
from conftest import RACINE

REGLES = sorted((RACINE / "observability/prometheus").glob("*.rules.yml"))


def alertes():
    return [r["alert"] for f in REGLES for g in yaml.safe_load(f.read_text(encoding="utf-8"))["groups"]
            for r in g["rules"] if "alert" in r]


def test_chaque_alerte_a_son_runbook():
    manquants = [a for a in alertes() if not (RACINE / "docs/runbooks" / f"{a}.md").exists()]
    assert not manquants, f"runbook manquant : {manquants}"


def test_chaque_runbook_correspond_a_une_alerte():
    orphelins = {f.stem for f in (RACINE / "docs/runbooks").glob("*.md")} - set(alertes()) - {"README"}
    assert not orphelins


def test_chaque_alerte_porte_les_annotations_du_mail():
    for f in REGLES:
        for g in yaml.safe_load(f.read_text(encoding="utf-8"))["groups"]:
            for r in g["rules"]:
                if "alert" in r:
                    assert {"titre", "resume", "description", "dashboard"} <= set(r["annotations"]), r["alert"]
                    assert r["labels"]["severity"] in {"critical", "warning", "info"}, r["alert"]


def test_le_mail_contient_le_lien_du_runbook():
    modele = (RACINE / "observability/alertmanager/templates/mail.tmpl").read_text(encoding="utf-8")
    assert "docs/runbooks/{{ .Labels.alertname }}.md" in modele
    assert modele.count('template "mail.runbook"') >= 2        # version texte et version HTML


def test_tableaux_de_bord_a_jour_et_valides():
    """Les JSON commités sont exactement ceux du générateur (jamais modifiés à la main)."""
    tableaux = {"infrastructure.json": generer_dashboards.infrastructure(),
                "application.json": generer_dashboards.application(),
                "securite.json": generer_dashboards.securite(),
                "tests-de-charge.json": generer_dashboards.tests_de_charge(),
                "experience-utilisateur.json": generer_dashboards.experience()}
    for fichier, tableau in tableaux.items():
        attendu = json.dumps(tableau.json(), ensure_ascii=False, indent=2) + "\n"
        assert (generer_dashboards.SORTIE / fichier).read_text(encoding="utf-8") == attendu, fichier
        ids = [p["id"] for p in tableau.panneaux]
        assert len(ids) == len(set(ids)), f"identifiants de panneaux en double : {fichier}"


def test_images_epinglees_dans_les_fichiers_compose():
    for f in RACINE.glob("docker-compose*.yml"):
        for image in re.findall(r"^\s*image:\s*(\S+)", f.read_text(encoding="utf-8"), re.M):
            if image.startswith(("${", "webmail-", "*")):
                continue                         # images construites par le projet, ancres YAML
            assert ":" in image and not image.endswith(":latest"), f"{f.name} : {image}"
