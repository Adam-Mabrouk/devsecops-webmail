"""Choix de l'exécution GitHub dans scripts/demo_soutenance.py.

Cas réel du 2026-12-07 : la préparation a recréé demo-vulnerabilite et ouvert la PR #29 ; la
pipeline de cette PR n'était pas terminée, et la sélection par nom de branche a renvoyé le
run de l'ancienne PR #21. Le run doit être désigné par le SHA du commit de tête de la PR.
"""
from __future__ import annotations

import demo_soutenance as ds

ANCIEN = {"databaseId": 47808944423, "status": "completed", "conclusion": "failure", "event": "pull_request",
          "headSha": "39e8eb4aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "url": "u1", "createdAt": "", "updatedAt": ""}
NOUVEAU_EN_COURS = {**ANCIEN, "databaseId": 47864600000, "status": "in_progress", "conclusion": "",
                    "headSha": "13db10cbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "url": "u2"}
NOUVEAU_TERMINE = {**NOUVEAU_EN_COURS, "status": "completed", "conclusion": "failure"}


def test_sans_sha_le_run_d_une_ancienne_pr_est_pris(monkeypatch):
    """Comportement d'avant la correction, gardé pour mémoire : le nom de branche ne suffit pas."""
    monkeypatch.setattr(ds, "gh_json", lambda *a: [NOUVEAU_EN_COURS, ANCIEN])
    assert ds.execution("security.yml", "demo-vulnerabilite", "pull_request")["databaseId"] == 47808944423


def test_avec_sha_on_attend_le_run_de_la_pr(monkeypatch):
    monkeypatch.setattr(ds, "gh_json", lambda *a: [NOUVEAU_EN_COURS, ANCIEN])
    assert ds.execution("security.yml", "demo-vulnerabilite", "pull_request", NOUVEAU_EN_COURS["headSha"]) is None
    monkeypatch.setattr(ds, "gh_json", lambda *a: [NOUVEAU_TERMINE, ANCIEN])
    run = ds.execution("security.yml", "demo-vulnerabilite", "pull_request", NOUVEAU_TERMINE["headSha"])
    assert run["databaseId"] == 47864600000


def test_sha_pr_lit_le_commit_de_tete(monkeypatch):
    appels = []
    monkeypatch.setattr(ds, "gh_json", lambda *a: appels.append(a) or {"headRefOid": "13db10c"})
    assert ds.sha_pr(29) == "13db10c"
    assert appels == [("pr", "view", "29", "--json", "headRefOid")]
