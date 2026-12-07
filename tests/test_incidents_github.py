"""Webhook Alertmanager -> issues GitHub (observability/incidents-github/webhook.py)."""
import webhook


class FauxGitHub:
    """API GitHub en mémoire : issues, commentaires, étiquettes."""

    depot = "proprio/depot"

    def __init__(self):
        self.issues, self.commentaires, self.etiquettes = {}, [], set()

    def issues_ouvertes(self):
        return {webhook.MARQUE.search(i["body"]).group(1): i for i in self.issues.values() if i["state"] == "open"}

    def assurer_etiquette(self, nom, couleur, description):
        self.etiquettes.add(nom)

    def appel(self, methode, chemin, donnees=None):
        if methode == "POST" and chemin.endswith("/issues"):
            numero = len(self.issues) + 1
            self.issues[numero] = {**donnees, "number": numero, "state": "open"}
            return self.issues[numero]
        if methode == "POST" and chemin.endswith("/comments"):
            self.commentaires.append(donnees["body"])
            return {}
        if methode == "PATCH":
            self.issues[int(chemin.rsplit("/", 1)[1])]["state"] = donnees["state"]
            return {}
        raise AssertionError((methode, chemin))


def alerte(statut, severite="critical", empreinte="abc123"):
    return {"status": statut, "fingerprint": empreinte, "startsAt": "2026-12-07T10:00:00Z",
            "endsAt": "2026-12-07T10:12:30Z" if statut == "resolved" else "0001-01-01T00:00:00Z",
            "labels": {"alertname": "WebmailIndisponible", "severity": severite, "service": "webmail",
                       "domaine": "application"},
            "annotations": {"titre": "Webmail indisponible", "resume": "La sonde échoue.", "description": "…"}}


def test_alerte_critique_ouvre_une_issue_avec_runbook():
    gh = FauxGitHub()
    webhook.traiter(gh, {"alerts": [alerte("firing")]})
    issue = gh.issues[1]
    assert issue["title"] == "[Incident] Webmail indisponible — webmail"
    assert "docs/runbooks/WebmailIndisponible.md" in issue["body"]
    assert issue["labels"] == ["incident", "critical", "application"]


def test_pas_de_doublon_si_alertmanager_renvoie_l_alerte():
    gh = FauxGitHub()
    webhook.traiter(gh, {"alerts": [alerte("firing")]})
    webhook.traiter(gh, {"alerts": [alerte("firing")]})
    assert len(gh.issues) == 1


def test_resolution_commente_et_ferme():
    gh = FauxGitHub()
    webhook.traiter(gh, {"alerts": [alerte("firing")]})
    webhook.traiter(gh, {"alerts": [alerte("resolved")]})
    assert gh.issues[1]["state"] == "closed"
    assert "12 min 30 s" in gh.commentaires[0]


def test_alerte_warning_ignoree():
    gh = FauxGitHub()
    webhook.traiter(gh, {"alerts": [alerte("firing", severite="warning")]})
    assert gh.issues == {}
