"""Politique de blocage (scripts/security_gate.py) : lecture des rapports et décision."""
import json
from datetime import date

import pytest
import yaml

import security_gate as gate
from conftest import RACINE

POLITIQUE = yaml.safe_load((RACINE / "security/policy.yml").read_text(encoding="utf-8"))


def trivy(*severites):
    return {"Results": [{"Target": "image", "Vulnerabilities": [
        {"VulnerabilityID": f"CVE-2026-{i}", "PkgName": "paquet", "InstalledVersion": "1",
         "FixedVersion": "2", "Severity": s, "Title": "faille"} for i, s in enumerate(severites)]}]}


def ecrire_rapports(dossier, gitleaks=(), semgrep=None, trivy_fs=None, trivy_image=None):
    rapports = {
        "rapport-gitleaks/gitleaks.json": list(gitleaks),
        "rapport-semgrep/semgrep.json": semgrep or {"results": []},
        "rapport-semgrep/semgrep-roundcube.json": {"results": []},
        "rapport-trivy-fs/trivy-fs.json": trivy_fs or {"Results": []},
        "rapport-trivy-image/trivy-image.json": trivy_image or {"Results": []},
    }
    for chemin, contenu in rapports.items():
        f = dossier / chemin
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(contenu), encoding="utf-8")


def evaluer(dossier):
    return gate.evaluer(POLITIQUE, dossier, None, date(2026, 12, 7), "securite")


@pytest.mark.parametrize("valeur, attendu", [
    ("CRITICAL", "critical"), ("error", "high"), ("WARNING", "medium"), ("info", "low"),
    ("moderate", "medium"), ("bizarre", "unknown"), (None, "unknown")])
def test_severite_normalisee(valeur, attendu):
    assert gate.severite_normalisee(valeur) == attendu


@pytest.mark.parametrize("score, attendu", [(9.8, "critical"), (7.0, "high"), (5, "medium"), ("1.2", "low"),
                                            ("pas un nombre", None)])
def test_severite_cvss(score, attendu):
    assert gate.severite_cvss(score) == attendu


def test_rapports_propres_ne_bloquent_pas(tmp_path):
    ecrire_rapports(tmp_path)
    assert evaluer(tmp_path)["bloque"] is False


def test_une_critique_bloque(tmp_path):
    ecrire_rapports(tmp_path, trivy_image=trivy("CRITICAL"))
    ev = evaluer(tmp_path)
    assert ev["bloque"] and ev["total"]["critical"] == 1


def test_trois_high_passent_quatre_bloquent(tmp_path):
    ecrire_rapports(tmp_path, trivy_fs=trivy("HIGH", "HIGH", "HIGH"))
    assert evaluer(tmp_path)["bloque"] is False
    ecrire_rapports(tmp_path, trivy_fs=trivy("HIGH", "HIGH", "HIGH", "HIGH"))
    assert evaluer(tmp_path)["bloque"] is True


def test_medium_avertit_sans_bloquer(tmp_path):
    ecrire_rapports(tmp_path, trivy_fs=trivy("MEDIUM"))
    ev = evaluer(tmp_path)
    assert not ev["bloque"]
    assert {r["severite"]: r["etat"] for r in ev["regles"]}["medium"] == "avertissement"


def test_secret_gitleaks_toujours_critique(tmp_path):
    ecrire_rapports(tmp_path, gitleaks=[{"RuleID": "generic-api-key", "File": "a.py", "StartLine": 3,
                                         "Commit": "abcdef0123"}])
    ev = evaluer(tmp_path)
    assert ev["bloque"] and ev["total"]["critical"] == 1


def test_rapport_manquant_bloque(tmp_path):
    ecrire_rapports(tmp_path)
    (tmp_path / "rapport-trivy-image/trivy-image.json").unlink()
    ev = evaluer(tmp_path)
    assert ev["bloque"] and any("Rapport manquant" in e for e in ev["erreurs"])
