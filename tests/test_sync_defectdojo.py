"""Synchronisation GitHub Actions -> DefectDojo (scripts/sync_defectdojo.py)."""
import io
import zipfile

import pytest

import sync_defectdojo as sync


def test_seuls_les_artefacts_de_rapports_sont_telecharges():
    assert sync.ARTEFACTS["security.yml"] == ["rapport-gitleaks", "rapport-semgrep", "rapport-trivy-fs",
                                              "rapport-trivy-image"]
    assert sync.ARTEFACTS["deploy-dast.yml"] == ["rapport-zap"]
    assert all("image-webmail" not in noms for noms in sync.ARTEFACTS.values())


def zip_avec(nom_membre: str) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr(nom_membre, "{}")
    return tampon.getvalue()


class FauxGitHub(sync.GitHub):
    def __init__(self, archive: bytes):
        super().__init__("jeton")
        self.archive = archive

    def get(self, chemin, params=None):
        return {"artifacts": [{"name": "rapport-zap", "archive_download_url": "https://x", "expired": False},
                              {"name": "image-webmail", "archive_download_url": "https://y", "expired": False}]}

    def telecharger(self, url):
        assert url == "https://x"               # l'image n'est jamais téléchargée
        return self.archive


def test_extraction_d_un_artefact(tmp_path):
    recus = FauxGitHub(zip_avec("zap-report.json")).artefacts("p/d", 1, ["rapport-zap"], tmp_path)
    assert recus == ["rapport-zap"] and (tmp_path / "rapport-zap/zap-report.json").exists()


def test_archive_piegee_refusee(tmp_path):
    with pytest.raises(RuntimeError, match="chemin refusé"):
        FauxGitHub(zip_avec("../../evasion.json")).artefacts("p/d", 1, ["rapport-zap"], tmp_path)


def test_nouvelles_executions(monkeypatch):
    runs = {"security.yml": {"databaseId": 10}, "deploy-dast.yml": {"databaseId": 20}}
    monkeypatch.setattr(sync, "derniere_execution", lambda gh, depot, wf, branche: runs[wf])
    assert set(sync.nouvelles_executions(None, "p/d", "main", {})) == {"security.yml", "deploy-dast.yml"}
    assert sync.nouvelles_executions(None, "p/d", "main", {"security.yml": 10, "deploy-dast.yml": 20}) == {}
    assert list(sync.nouvelles_executions(None, "p/d", "main", {"security.yml": 10, "deploy-dast.yml": 19})) \
        == ["deploy-dast.yml"]
