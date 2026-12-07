"""Tests de la console DevSecOps (phase 13) : les protections de la console elle-même.

Flask n'est pas une dépendance du job « Tests » de la CI (tests/requirements.txt n'est pas
modifié en phase 13) : ces tests s'exécutent en local, dans le .venv où la console tourne
(pip install -r console/requirements.txt), et sont ignorés en CI.
"""
from __future__ import annotations

import threading
from pathlib import Path

import pytest

pytest.importorskip("flask")

import console  # noqa: E402  (scripts/ est dans sys.path : tests/conftest.py)

PORT = 8765


@pytest.fixture()
def client():
    app = console.creer_app(PORT)
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c, app.config["JETON_CSRF"]


def post(c, chemin, jeton=None, **entetes):
    h = {"Host": f"127.0.0.1:{PORT}", **entetes}
    if jeton:
        h["X-Jeton-CSRF"] = jeton
    return c.post(chemin, headers=h)


def test_hote_etranger_refuse(client):
    c, _ = client
    assert c.get("/", headers={"Host": "attaquant.example"}).status_code == 403
    assert c.get("/", headers={"Host": f"127.0.0.1:{PORT}"}).status_code == 200
    assert c.get("/", headers={"Host": f"localhost:{PORT}"}).status_code == 200


def test_page_porte_le_jeton_et_des_entetes_stricts(client):
    c, jeton = client
    r = c.get("/", headers={"Host": f"127.0.0.1:{PORT}"})
    assert jeton in r.get_data(as_text=True)
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe" not in csp
    assert r.headers["X-Frame-Options"] == "DENY"


def test_post_sans_jeton_ou_mauvais_jeton_refuse(client):
    c, _ = client
    assert post(c, "/api/action/k6").status_code == 403
    assert post(c, "/api/action/k6", "faux").status_code == 403


def test_origine_etrangere_refusee(client):
    c, jeton = client
    assert post(c, "/api/action/k6", jeton, Origin="http://attaquant.example").status_code == 403


def test_action_hors_liste_blanche(client):
    c, jeton = client
    for nom in ("rm", "shell", "..%2Fk6", "k6;whoami"):
        assert post(c, f"/api/action/{nom}", jeton).status_code == 404


def test_une_seule_execution_par_type(client, monkeypatch):
    c, jeton = client
    feu = threading.Event()
    monkeypatch.setitem(console.ACTIONS, "k6", ("test-verrou", lambda t: feu.wait(5)))
    try:
        assert post(c, "/api/action/k6", jeton).status_code == 202
        assert post(c, "/api/action/k6", jeton).status_code == 409
    finally:
        feu.set()


def test_rapports_noms_controles(client):
    c, _ = client
    h = {"Host": f"127.0.0.1:{PORT}"}
    for nom in ("..%2F..%2F.env", ".env", "a.json", "A.html"):
        assert c.get(f"/rapports/{nom}", headers=h).status_code == 404
    assert c.get("/rapports/zap/autre", headers=h).status_code == 404


def test_secrets_masques():
    console.ajouter_secret("valeur-tres-secrete-123")
    assert "valeur-tres-secrete-123" not in console.masquer("clé : valeur-tres-secrete-123")
    assert "ghp_" not in console.masquer("jeton ghp_" + "a" * 36)


def test_rapport_html_echappe(tmp_path, monkeypatch):
    monkeypatch.setattr(console, "RAPPORTS", tmp_path)
    nom = console.ecrire_rapport("test", "<script>", [("t", ["a"], [["<img src=x onerror=alert(1)>"]])], ["<b>"])
    texte = (tmp_path / nom).read_text(encoding="utf-8")
    assert "<script>" not in texte and "<img" not in texte and "&lt;img" in texte


def test_gate_bloque_le_plugin_vulnerable(tmp_path):
    """La décision vient de la vraie gate (policy.yml + exceptions.yml) appliquée aux rapports."""
    import json
    (tmp_path / "rapport-gitleaks").mkdir()
    (tmp_path / "rapport-semgrep").mkdir()
    (tmp_path / "rapport-trivy-fs").mkdir()
    (tmp_path / "rapport-gitleaks" / "gitleaks.json").write_text(json.dumps([{
        "RuleID": "generic-api-key", "Description": "clé", "File": "/src/app/plugins/annuaire_demo/annuaire_demo.php",
        "StartLine": 25, "Commit": ""}]), encoding="utf-8")
    (tmp_path / "rapport-semgrep" / "semgrep.json").write_text(json.dumps({"results": [{
        "check_id": "regles.roundcube-sqli-entree-utilisateur", "path": "app/plugins/annuaire_demo/annuaire_demo.php",
        "start": {"line": 43}, "extra": {"message": "Injection SQL", "severity": "ERROR",
                                         "metadata": {"security-severity": 9.0, "cwe": ["CWE-89: SQL Injection"]}}}]}),
        encoding="utf-8")
    (tmp_path / "rapport-trivy-fs" / "trivy-fs.json").write_text(json.dumps({"Results": []}), encoding="utf-8")
    gate = console.evaluer_gate(tmp_path, "console")
    assert gate["bloque"] and gate["total"]["critical"] == 2
    assert gate["raisons"] == ["2 vulnérabilité(s) CRITICAL : règle « ≤ 0 »"]
    assert console.cwe_semgrep(tmp_path / "rapport-semgrep" / "semgrep.json") == {
        "app/plugins/annuaire_demo/annuaire_demo.php:43": "CWE-89"}


def test_commandes_sans_shell(tmp_path):
    """Chaque commande est une liste d'arguments fixe (jamais une chaîne passée à un shell)."""
    cmds = console.commandes_analyse(tmp_path, tmp_path, tmp_path)
    assert set(cmds) == set(console.OUTILS_ANALYSE)
    for cmd in cmds.values():
        assert isinstance(cmd, list) and cmd[0] == "docker" and all(isinstance(a, str) for a in cmd)
    assert console.IMAGES["semgrep"] in cmds["semgrep"] and console.IMAGES["trivy"] in cmds["trivy-fs"]


def test_ecoute_locale_uniquement():
    assert console.HOTE == "127.0.0.1"
    source = Path(console.__file__).read_text(encoding="utf-8")
    assert "shell=True" not in source and ".innerHTML" not in (console.RACINE / "console" / "static" / "console.js").read_text(encoding="utf-8")
