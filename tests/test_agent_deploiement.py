"""Agent de déploiement (deploiement/agent.py) : décision de santé, .env, cycle complet simulé."""
import json

import pytest

import agent


@pytest.mark.parametrize("resultats, attendu", [
    ([True] * 6, True),
    ([False, True, True, True, True, True], True),       # 5/6, la dernière réussit
    ([True, True, True, True, True, False], False),      # la dernière échoue : dégradation en cours
    ([False, False, True, True, True, True], False),     # 4/6 seulement
    ([], False),
])
def test_decision_sante(resultats, attendu):
    assert agent.decision_sante(resultats, seuil=5) is attendu


def test_decouper_reference():
    assert agent.decouper_reference("ghcr.io/proprio/depot/image") == ("ghcr.io", "proprio/depot/image")


def test_ecrire_variable_env_remplace_et_ajoute(tmp_path):
    f = tmp_path / ".env"
    f.write_text("A=1\nROUNDCUBE_IMAGE=\nB=2\n", encoding="utf-8")
    agent.ecrire_variable_env("ROUNDCUBE_IMAGE", "ghcr.io/x@sha256:abc", f)
    agent.ecrire_variable_env("NOUVELLE", "v", f)
    assert f.read_text(encoding="utf-8") == "A=1\nROUNDCUBE_IMAGE=ghcr.io/x@sha256:abc\nB=2\nNOUVELLE=v\n"


class Simulation:
    """Remplace le registre, cosign, docker compose et les sondes par des réponses choisies."""

    def __init__(self, monkeypatch, tmp_path, signature=True, sante=(True,), compose_ok=True):
        self.deployes, self.annotations = [], []
        self.sante = list(sante)
        monkeypatch.setattr(agent, "FICHIER_ETAT", tmp_path / "etat.json")
        monkeypatch.setattr(agent, "FICHIER_ENV", tmp_path / ".env")
        (tmp_path / ".env").write_text("ROUNDCUBE_IMAGE=\n", encoding="utf-8")
        monkeypatch.setattr(agent, "empreinte_etiquette", lambda *a, **k: "sha256:" + "b" * 64)
        monkeypatch.setattr(agent, "verifier_signature", lambda ref: (signature, "test"))
        monkeypatch.setattr(agent, "image_actuelle", lambda: "webmail-roundcube:local")
        monkeypatch.setattr(agent, "revision_image", lambda ref: "c" * 40)
        monkeypatch.setattr(agent, "executer", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
        monkeypatch.setattr(agent, "compose_up", self.compose_up)
        monkeypatch.setattr(agent, "verifier_sante", lambda *a, **k: (self.sante.pop(0), [True] * 6))
        monkeypatch.setattr(agent, "annoter", lambda debut, fin, texte, etiquettes: self.annotations.append(etiquettes))
        self.compose_ok = compose_ok

    def compose_up(self, reference):
        self.deployes.append(reference)
        return self.compose_ok, ""


def test_cycle_deploie_une_version_signee_et_saine(monkeypatch, tmp_path):
    s = Simulation(monkeypatch, tmp_path, sante=(True,))
    etat = agent.charger_etat(tmp_path / "etat.json")
    assert agent.cycle(etat) == "succes"
    assert s.deployes == [agent.DEPOT_IMAGE + "@sha256:" + "b" * 64]
    assert "ROUNDCUBE_IMAGE=" + s.deployes[0] in (tmp_path / ".env").read_text(encoding="utf-8")
    assert s.annotations[0][0] == "succes"
    assert agent.cycle(etat) is None            # même empreinte : rien à faire


def test_cycle_retour_arriere_si_les_sondes_echouent(monkeypatch, tmp_path):
    s = Simulation(monkeypatch, tmp_path, sante=(False, True))
    etat = agent.charger_etat(tmp_path / "etat.json")
    assert agent.cycle(etat) == "retour_arriere"
    assert s.deployes == [agent.DEPOT_IMAGE + "@sha256:" + "b" * 64, "webmail-roundcube:local"]
    assert s.annotations[0][0] == "retour-arriere"
    sauve = json.loads((tmp_path / "etat.json").read_text(encoding="utf-8"))
    assert "sha256:" + "b" * 64 in sauve["rejetes"]
    assert agent.cycle(etat) is None            # version refusée : jamais redéployée


def test_cycle_refuse_une_image_non_signee(monkeypatch, tmp_path):
    s = Simulation(monkeypatch, tmp_path, signature=False)
    etat = agent.charger_etat(tmp_path / "etat.json")
    assert agent.cycle(etat) == "signature_refusee"
    assert s.deployes == []                     # rien n'a été déployé


def test_metriques_exposees():
    texte = agent.Metriques().texte()
    assert 'deploiement_total{resultat="retour_arriere"} 0' in texte
    assert "deploiement_verification_registre_timestamp_seconds" in texte
