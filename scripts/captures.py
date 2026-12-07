"""Captures d'écran automatiques de la plateforme d'observabilité (Playwright).

Produit, dans docs/captures/ (fenêtre 1600x900, capture pleine page) :
  01-prometheus-targets.png       Cibles Prometheus
  02-grafana-loki-logs-acces.png  Logs d'accès Traefik dans Loki, une ligne dépliée (lien vers la trace)
  03-grafana-tempo-trace.png      La trace Tempo correspondant à cette ligne
  04-grafana-service-graph.png    Graphe de services Tempo
  05-dashboard-infrastructure.png Tableau de bord Infrastructure (hauteur complète)
  06-dashboard-application.png    Tableau de bord Application (hauteur complète)
  07-dashboard-securite.png       Tableau de bord Sécurité (hauteur complète)

Captures d'alerting (phase 5), prises seulement sur demande (--seulement), pendant
que des alertes sont actives : scripts/demo_alertes.py les déclenche au bon moment.
  08-prometheus-alertes.png       Page Alerts de Prometheus
  09-alertmanager.png             Alertes reçues par Alertmanager
  10-dashboard-securite-alertes.png  Tableau de bord Sécurité, panneau « Alertes actives »
  11-mail-alerte.png              E-mail d'alerte dans Roundcube (boîte alertes@)
  12-mail-resolution.png          E-mail de résolution dans Roundcube

Captures DefectDojo (phase 9), sur demande : --seulement defectdojo pendant la démonstration
(vulnérabilité critique active), --seulement correction après le réimport qui la clôt.
  31-defectdojo-produit.png       Produit DefectDojo : un engagement par pipeline, un test par outil
  32-defectdojo-findings.png      Vulnérabilités actives, de la plus grave à la moins grave
  33-dashboard-securite-defectdojo.png  Tableau de bord Sécurité alimenté par DefectDojo
  34-mail-vulnerabilite-critique.png    E-mail « Nouvelle vulnérabilité critique »
  35-dashboard-securite-apres-correction.png
  36-mail-vulnerabilite-resolue.png

Captures de la phase 10 bis, sur demande, --depuis/--jusqua en ms (défaut : 6 dernières heures) :
--seulement livraison,experience,anomalies,mail-runbook
  58-dashboard-application-livraison.png    Rangée « Livraison continue » (version, déploiements, registre)
  59-dashboard-application-disponibilite-annotations.png  Sondes, avec annotations de déploiement
  60-dashboard-experience-utilisateur.png   Tableau « Expérience utilisateur » (SLO, budget, Apdex)
  61-dashboard-application-anomalies.png    Trafic et latence face à leur référence dynamique
  62-dashboard-infrastructure-prevision.png Projections predict_linear (disque, mémoire)
  63-mail-alerte-runbook.png                E-mail d'alerte avec le lien vers le runbook

Captures des tests de charge (phase 10), sur demande, après scripts/test_charge.py :
--seulement k6 (exécutions les plus récentes de chaque profil, lues dans load-tests/k6/results/).
  37-k6-terminal-charge.png       Sortie de k6 dans le terminal, profil charge (seuils respectés)
  38-k6-terminal-stress.png       Sortie de k6, profil stress (seuils franchis)
  39-dashboard-k6-stress.png      Tableau « Tests de charge k6 » sur la période du stress
  40-dashboard-application-stress.png   Application pendant le stress (latence, débit, erreurs)
  41-dashboard-infrastructure-stress.png  Infrastructure pendant le stress (CPU, RAM des conteneurs)
  42-dashboard-k6-pic.png         Tableau « Tests de charge k6 » sur la période du pic
--seulement alerte-mail, pendant que l'alerte ServeurMailIndisponible est active :
  43-prometheus-alerte-serveur-mail.png       Page Alerts de Prometheus
  44-dashboard-infrastructure-serveur-mail.png  Haut du tableau Infrastructure (alertes, sondes)
--seulement mail-latence, après un pic qui a déclenché LatenceP95Elevee :
  45-mail-alerte-latence-pic.png  E-mail « Latence p95 élevée » dans la boîte alertes@

Optimisation guidée par l'observabilité (phase 10) : --seulement optimisation compare deux
stress côte à côte (--k6-avant TESTID, par défaut le plus ancien ; après = le plus récent) ;
--seulement page-erreur --depuis <ms> --jusqua <ms> sur la période de l'incident provoqué
(PostgreSQL saturé).
  46-k6-avant-apres-charge-reponse.png   Vue d'ensemble, VU, débit et latence : avant | après
  47-k6-avant-apres-plateforme.png       CPU et mémoire des conteneurs : avant | après
  48-dashboard-application-page-erreur.png  Sondes : HTTP verte, sonde de contenu en échec
  49-mail-alerte-page-erreur.png  E-mail « Webmail en erreur (page de connexion inutilisable) »
  50-k6-terminal-stress-apres.png Sortie de k6, stress après corrections

Vérification de l'alerting corrigé (phase 10), profil k6 stresscourt :
--seulement alerting-direct, PENDANT l'effondrement (vers la fin du palier de 130 VU) :
  51-prometheus-alertes-effondrement.png  Alertes en cours dans Prometheus (ForceBrute comprise)
  52-alertmanager-force-brute-inhibee.png Alertmanager : ForceBruteConnexion inhibée
--seulement alerting-apres, après le test et le redémarrage de GreenMail :
  53-dashboard-application-stresscourt.png  Vue d'ensemble et trafic : 5xx au point d'entrée
  54-k6-jvm-greenmail.png         Rangée « Effet sur la plateforme » : tas Java et ramasse-miettes
  55-mails-alertes-stresscourt.png Boîte alertes@ : alertes reçues, aucune force brute

Scénario de soutenance (phase 11, scripts/demo_soutenance.py) :
--seulement demo-vuln, pendant que les vulnérabilités de la PR vulnérable sont actives :
  72-defectdojo-demo-sqli-cle.png  DefectDojo : injection SQL (Semgrep) et clé d'API (Gitleaks)
  73-dashboard-securite-demo.png   Tableau Sécurité : 2 Critical, alerte VulnerabiliteCritique
  74-mail-vulnerabilite-demo.png   E-mail « [ALERTE CRITICAL] Nouvelle vulnérabilité critique »
--seulement demo-k6, après le test de charge de la démonstration (profil charge) :
  75-dashboard-k6-demo.png, 76-dashboard-infrastructure-demo.png, 77-dashboard-application-demo.png

Prérequis : les piles app et observability sont démarrées, fichier .env présent.
Utilisation (depuis la racine du dépôt) :
  .venv\\Scripts\\python scripts/captures.py              # génère du trafic puis capture (01 à 07)
  .venv\\Scripts\\python scripts/captures.py --sans-trafic
  .venv\\Scripts\\python scripts/captures.py --visible    # navigateur affiché (débogage)
  .venv\\Scripts\\python scripts/captures.py --sans-trafic --seulement alertes-prometheus,alertmanager
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, TimeoutError as PWTimeout, sync_playwright

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "docs" / "captures"
LARGEUR, HAUTEUR = 1600, 900

WEBMAIL = "http://localhost:8080"
GRAFANA = "http://127.0.0.1:3000"
PROMETHEUS = "http://127.0.0.1:9090"

REQUETE_LOKI = '{service="traefik", log_type="access"}'

TABLEAUX = (("dsw-infrastructure", "05-dashboard-infrastructure.png"),
            ("dsw-application", "06-dashboard-application.png"),
            ("dsw-securite", "07-dashboard-securite.png"))

# Captures disponibles (option --seulement) ; les captures d'alertes ne sont pas prises par défaut.
CAPTURES_DEFAUT = ("prometheus", "loki", "service-graph", "dashboards")
CAPTURES_ALERTES = ("alertes-prometheus", "alertmanager", "dashboard-securite-alertes", "mail-alerte")
# Phase 8 (DAST) : à prendre juste après un scan ZAP local (scripts : voir docs/scenarios-demo.md).
CAPTURES_DAST = ("zap-rapport", "loki-zap", "dashboards-zap")
# Phase 9 (DefectDojo) : « defectdojo » pendant la démonstration (vulnérabilité active),
# « correction » après le réimport qui la clôt (voir docs/scenarios-demo.md).
CAPTURES_DEFECTDOJO = ("defectdojo", "correction")
# Phase 10 (tests de charge k6) : après scripts/test_charge.py.
CAPTURES_K6 = ("k6", "alerte-mail", "mail-latence", "optimisation", "page-erreur", "alerting-direct",
               "alerting-apres")
# Phase 10 bis (livraison continue, expérience utilisateur, anomalies, incidents), sur une
# période choisie (--depuis / --jusqua en ms) qui couvre un déploiement, un retour arrière et
# une panne (docs/scenarios-demo.md).
CAPTURES_10BIS = ("livraison", "experience", "anomalies", "mail-runbook")
# Phase 11 (scénario de soutenance, scripts/demo_soutenance.py) : « demo-vuln » pendant que les
# vulnérabilités de la PR vulnérable sont actives (après --preparer), « demo-k6 » après le
# test de charge de la démonstration (profil charge).
CAPTURES_11 = ("demo-vuln", "demo-k6")
RESULTATS_K6 = RACINE / "load-tests" / "k6" / "results"
DEFECTDOJO = "http://127.0.0.1:8081"
# Requêtes de ZAP, reconnues à leur User-Agent (option -config de deploy-dast.yml).
FILTRE_ZAP = '{service="traefik", log_type="access"} |= "OWASP-ZAP-DAST"'

# Comptes visés par les tentatives de connexion échouées simulées.
COMPTES_ESSAYES = ("admin", "root", "postmaster", "test")


def lire_env() -> dict[str, str]:
    """Lit le fichier .env (format CLE=valeur) sans dépendance externe."""
    fichier = RACINE / ".env"
    if not fichier.exists():
        sys.exit("Fichier .env introuvable : copier .env.example en .env.")
    valeurs = {}
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            cle, val = ligne.split("=", 1)
            valeurs[cle.strip()] = val.strip()
    return valeurs


def url_explore(datasource_type: str, uid: str, requete: dict, depuis: str = "now-30m") -> str:
    """Construit l'URL d'un volet Explore de Grafana (format « panes »)."""
    volet = {
        "a": {
            "datasource": uid,
            "queries": [{"refId": "A", "datasource": {"type": datasource_type, "uid": uid}, **requete}],
            "range": {"from": depuis, "to": "now"},
        }
    }
    panes = urllib.parse.quote(json.dumps(volet, separators=(",", ":")))
    return f"{GRAFANA}/explore?schemaVersion=1&orgId=1&panes={panes}"


def capturer(page: Page, nom: str, pleine_page: bool = True) -> Path:
    chemin = SORTIE / nom
    page.screenshot(path=str(chemin), full_page=pleine_page)
    print(f"  -> {chemin.relative_to(RACINE)} ({chemin.stat().st_size // 1024} Kio)")
    return chemin


# ------------------------------------------------------------------ trafic
def generer_trafic(navigateur, env: dict[str, str], tours: int) -> None:
    """Parcours utilisateur réel dans Roundcube : une tentative de connexion
    échouée (mauvais mot de passe), puis connexion, boîte de réception, rédaction,
    paramètres, carnet d'adresses, une page 404, déconnexion.
    Chaque parcours utilise son propre contexte de navigateur (cookies séparés),
    pour ne pas toucher à la session Grafana."""
    utilisateur = f"{env['TEST_USER_LOGIN']}@{env['MAIL_DOMAIN']}"
    for i in range(tours):
        contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
        page = contexte.new_page()
        page.goto(WEBMAIL + "/")
        # Connexion échouée (alimente le tableau de bord Sécurité).
        compte = COMPTES_ESSAYES[i % len(COMPTES_ESSAYES)]
        page.fill("#rcmloginuser", f"{compte}@{env['MAIL_DOMAIN']}")
        page.fill("#rcmloginpwd", "mot-de-passe-invalide")
        with page.expect_response(lambda r: "_task=login" in r.url and r.request.method == "POST"):
            page.click("#rcmloginsubmit")
        page.wait_for_load_state("networkidle")
        page.goto(WEBMAIL + "/")
        page.fill("#rcmloginuser", utilisateur)
        page.fill("#rcmloginpwd", env["TEST_USER_PASSWORD"])
        page.click("#rcmloginsubmit")
        page.wait_for_url(re.compile(r"_task=mail"), timeout=15000)
        page.wait_for_load_state("networkidle")
        for chemin in ("/?_task=mail&_action=compose", "/?_task=settings", "/?_task=addressbook", "/?_task=mail&_mbox=INBOX"):
            page.goto(WEBMAIL + chemin)
            page.wait_for_load_state("networkidle")
        page.goto(WEBMAIL + f"/page-inexistante-{i}")
        page.goto(WEBMAIL + "/?_task=mail&_mbox=INBOX")
        page.wait_for_load_state("networkidle")   # sinon les appels AJAX en cours finissent en 499
        # Déconnexion par un clic sur le lien : le JavaScript de Roundcube y ajoute
        # le jeton CSRF (un GET /?_task=logout sans jeton est refusé en 403).
        with page.expect_response(lambda r: "_task=logout" in r.url):
            page.locator("a.logout").first.click()
        page.wait_for_load_state("networkidle")
        contexte.close()
        print(f"  tour {i + 1}/{tours} terminé")


# ------------------------------------------------------------------ Grafana
def connexion_grafana(page: Page, env: dict[str, str]) -> None:
    page.goto(GRAFANA + "/login")
    page.fill("input[name='user']", env["GRAFANA_ADMIN_USER"])
    page.fill("input[name='password']", env["GRAFANA_ADMIN_PASSWORD"])
    page.click("button[type='submit']")
    page.wait_for_url(lambda u: "/login" not in u, timeout=15000)


def capture_prometheus(page: Page) -> None:
    page.goto(PROMETHEUS + "/targets")
    # L'interface interroge le serveur en continu : pas de « networkidle », on attend
    # que la dernière cible (traefik, ordre alphabétique) et ses badges soient affichés.
    page.get_by_text("traefik:8082").first.wait_for(timeout=20000)
    page.get_by_text(re.compile(r"^up$", re.I)).last.wait_for(timeout=20000)
    page.wait_for_timeout(1000)
    capturer(page, "01-prometheus-targets.png")


def visite_fraiche(navigateur, env: dict[str, str]) -> None:
    """Une visite Roundcube juste avant la capture Loki : blackbox sonde Traefik
    toutes les 15 s, sans cela les lignes les plus récentes seraient des sondes."""
    generer_trafic(navigateur, env, 1)
    # Attendre que Loki ait reçu la visite (Alloy envoie en quelques secondes).
    requete = '{service="traefik", log_type="access"} |= "_task=mail"'
    for _ in range(30):
        params = urllib.parse.urlencode({"query": requete, "limit": 1, "start": str(int((time.time() - 60) * 1e9))})
        with urllib.request.urlopen(f"http://127.0.0.1:3100/loki/api/v1/query_range?{params}") as rep:
            if json.load(rep)["data"]["result"]:
                return
        time.sleep(1)


def preparer_explore(page: Page) -> None:
    """Ferme le menu de navigation de Grafana pour élargir la zone utile."""
    menu = page.locator("[aria-label='Fermer le menu']")
    if menu.count() and menu.first.is_visible():
        menu.first.click()


def capture_loki(page: Page) -> str:
    """Capture les logs d'accès avec une ligne de navigation Roundcube dépliée ;
    renvoie le trace_id de cette ligne."""
    page.goto(url_explore("loki", "loki", {"expr": REQUETE_LOKI, "queryType": "range"}, depuis="now-15m"))
    page.get_by_text("DownstreamStatus").first.wait_for(timeout=30000)
    preparer_explore(page)
    # Une rangée par log, sans retour à la ligne : plusieurs logs restent visibles
    # au-dessus et au-dessous de la ligne dépliée.
    page.locator("[aria-label='Configurer le retour à la ligne']").click()
    page.get_by_text("Désactiver le retour à la ligne", exact=True).click()
    # Histogramme « Volume des journaux » replié pour gagner de la hauteur.
    volume = page.get_by_role("button", name=re.compile("Volume des journaux"))
    if volume.count():
        volume.first.click()
    page.wait_for_timeout(800)

    # Une requête de navigation Roundcube réussie (200), pas une sonde blackbox
    # ni une requête AJAX interrompue par le navigateur (499).
    ligne = page.locator(".log-line-body").filter(
        has_text=re.compile(r'"DownstreamStatus":200,.*_task=mail')).first
    ligne.wait_for(timeout=15000)
    ligne.click()
    lien = page.get_by_text("Voir la trace").first
    lien.wait_for(timeout=15000)
    # Remonter en haut (requête visible), puis défiler juste assez pour le lien.
    page.evaluate("""() => document.querySelectorAll('*').forEach(e => {
        if (e.scrollHeight > e.clientHeight + 5 && getComputedStyle(e).overflowY.match(/auto|scroll/)) e.scrollTop = 0; })""")
    lien.evaluate("e => e.scrollIntoView({block: 'nearest', inline: 'start'})")
    # Les rangées sans retour à la ligne débordent : on annule tout défilement
    # horizontal pour garder l'horodatage et le début du log visibles.
    page.evaluate("""() => document.querySelectorAll('*').forEach(e => { if (e.scrollLeft) e.scrollLeft = 0; })""")
    page.wait_for_timeout(800)
    capturer(page, "02-grafana-loki-logs-acces.png")

    # trace_id de la ligne dépliée : lu dans le lien « Voir la trace »
    lien.click()
    page.wait_for_url(re.compile(r"panes=.*tempo", re.S), timeout=15000)
    etat = urllib.parse.unquote(urllib.parse.urlparse(page.url).query)
    m = re.search(r'"query":"([0-9a-f]{16,32})"', etat)
    if not m:
        raise RuntimeError("trace_id introuvable dans l'URL après le clic sur « Voir la trace »")
    return m.group(1)


def capture_trace(page: Page, trace_id: str) -> None:
    page.goto(url_explore("tempo", "tempo", {"queryType": "traceql", "query": trace_id}, depuis="now-1h"))
    preparer_explore(page)
    page.get_by_text("ReverseProxy").first.wait_for(timeout=30000)
    page.wait_for_timeout(800)
    capturer(page, "03-grafana-tempo-trace.png")


def capture_service_graph(page: Page) -> None:
    # Fenêtre courte : seules les relations actuelles entre services apparaissent.
    page.goto(url_explore("tempo", "tempo", {"queryType": "serviceMap"}, depuis="now-5m"))
    preparer_explore(page)
    noeud = page.get_by_text("roundcube", exact=True).first
    noeud.wait_for(state="attached", timeout=30000)
    page.wait_for_timeout(2500)   # stabilisation de la disposition du graphe
    # Le tableau des débits occupe le haut de l'écran : on fait défiler jusqu'au
    # graphe de nœuds pour qu'il soit entièrement visible.
    page.get_by_text("Graphique de nœud", exact=True).last.evaluate(
        "e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(800)
    capturer(page, "04-grafana-service-graph.png")


def capture_tableau(page: Page, uid: str, nom: str, pleine_hauteur: bool = True) -> None:
    """Capture un tableau de bord sur toute sa hauteur : largeur 1600 px, hauteur
    de la fenêtre portée à celle du contenu (Grafana fait défiler un conteneur
    interne, une capture « pleine page » classique s'arrêterait à 900 px)."""
    page.goto(f"{GRAFANA}/d/{uid}?orgId=1&from=now-1h&to=now&kiosk")
    page.locator(".react-grid-layout, [data-testid='dashboard-grid']").first.wait_for(timeout=30000)
    page.wait_for_timeout(2000)
    if not pleine_hauteur:   # haut du tableau de bord seulement (1600x900)
        page.locator("[aria-label='Panel loading bar']").first.wait_for(state="detached", timeout=30000)
        page.wait_for_timeout(2500)
        capturer(page, nom, pleine_page=False)
        return
    hauteur = page.evaluate("""() => Math.max(document.documentElement.scrollHeight,
        ...[...document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight + 5
            && getComputedStyle(e).overflowY.match(/auto|scroll/)).map(e => e.scrollHeight + e.getBoundingClientRect().top))""")
    page.set_viewport_size({"width": LARGEUR, "height": int(hauteur) + 20})
    # Tous les panneaux sont maintenant visibles : attendre la fin de leurs requêtes.
    page.wait_for_timeout(1500)
    page.locator("[aria-label='Panel loading bar']").first.wait_for(state="detached", timeout=30000)
    page.wait_for_timeout(2500)
    capturer(page, nom)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


# ------------------------------------------------------------------ DAST (phase 8)
def capture_rapport_zap(page: Page, rapport: Path, nom: str) -> None:
    """Rapport HTML ZAP (modèle « modern ») : synthèse par niveau de risque et liste des
    alertes (types, niveaux, nombre d'instances), sans le graphique d'en-tête."""
    page.set_viewport_size({"width": LARGEUR, "height": 1500})
    page.goto(rapport.resolve().as_uri())
    page.wait_for_load_state("networkidle")
    page.get_by_text("Summary of Alerts").first.evaluate("e => e.scrollIntoView({block: 'start'})")
    page.wait_for_timeout(1000)
    capturer(page, nom, pleine_page=False)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


def capture_loki_zap(page: Page, depuis: str) -> None:
    """Explore Loki : requêtes de ZAP vues par Traefik, par code de statut HTTP."""
    expr = f"sum by (status) (count_over_time({FILTRE_ZAP} [1m]))"
    page.goto(url_explore("loki", "loki", {"expr": expr, "queryType": "range"}, depuis=depuis))
    page.get_by_text('{status="200"}').first.wait_for(timeout=30000)   # légende du graphique
    preparer_explore(page)
    page.wait_for_timeout(2500)
    capturer(page, "24-grafana-loki-attaque-zap.png", pleine_page=False)


def capture_tableau_periode(page: Page, uid: str, nom: str, depuis: str) -> None:
    """Comme capture_tableau, sur la période du scan (« depuis » → maintenant)."""
    global_url = f"{GRAFANA}/d/{uid}?orgId=1&from={depuis}&to=now&kiosk"
    page.goto(global_url)
    page.locator(".react-grid-layout, [data-testid='dashboard-grid']").first.wait_for(timeout=30000)
    page.wait_for_timeout(2000)
    hauteur = page.evaluate("""() => Math.max(document.documentElement.scrollHeight,
        ...[...document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight + 5
            && getComputedStyle(e).overflowY.match(/auto|scroll/)).map(e => e.scrollHeight + e.getBoundingClientRect().top))""")
    page.set_viewport_size({"width": LARGEUR, "height": int(hauteur) + 20})
    page.wait_for_timeout(1500)
    page.locator("[aria-label='Panel loading bar']").first.wait_for(state="detached", timeout=30000)
    page.wait_for_timeout(2500)
    capturer(page, nom)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


# ------------------------------------------------------------------ DefectDojo (phase 9)
def connexion_defectdojo(page: Page, env: dict[str, str]) -> None:
    page.goto(DEFECTDOJO + "/login")
    page.fill("#id_username", env.get("DD_ADMIN_USER", "admin"))
    page.fill("#id_password", env["DD_ADMIN_PASSWORD"])
    page.locator("button.login-btn").click()
    page.wait_for_url(re.compile(r"/dashboard|/product|/$"), timeout=30000)


def id_produit_defectdojo(page: Page) -> int:
    """Identifiant du produit « Webmail Roundcube » (appelé « asset » dans l'interface 3.5)."""
    page.goto(DEFECTDOJO + "/asset")
    lien = page.locator("a[href*='/asset/'], a[href*='/product/']").filter(has_text="Webmail Roundcube").first
    lien.wait_for()
    return int(re.search(r"/(?:asset|product)/(\d+)", lien.get_attribute("href")).group(1))


def capture_defectdojo(page: Page, env: dict[str, str]) -> None:
    """Produit (engagements = pipelines, tests = outils) puis vulnérabilités actives."""
    connexion_defectdojo(page, env)
    produit = id_produit_defectdojo(page)
    page.goto(f"{DEFECTDOJO}/asset/{produit}/engagements")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    capturer(page, "31-defectdojo-produit.png")
    # Vulnérabilités actives du produit, triées de la plus grave à la moins grave.
    page.goto(f"{DEFECTDOJO}/product/{produit}/finding/open?o=numerical_severity")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    capturer(page, "32-defectdojo-findings.png", pleine_page=False)


def capture_tableau_haut(page: Page, uid: str, nom: str, hauteur: int) -> None:
    """Haut d'un tableau de bord sur « hauteur » pixels (sections Alertes et Vulnérabilités)."""
    page.set_viewport_size({"width": LARGEUR, "height": hauteur})
    page.goto(f"{GRAFANA}/d/{uid}?orgId=1&from=now-1h&to=now&kiosk")
    page.locator(".react-grid-layout, [data-testid='dashboard-grid']").first.wait_for(timeout=30000)
    page.wait_for_timeout(2000)
    page.locator("[aria-label='Panel loading bar']").first.wait_for(state="detached", timeout=30000)
    page.wait_for_timeout(2500)
    capturer(page, nom, pleine_page=False)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


def capture_mail_securite(navigateur, env: dict[str, str], motif: str, nom: str) -> None:
    """E-mail d'alerte de sécurité dans la boîte alertes@ (Roundcube)."""
    contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
    page = contexte.new_page()
    page.goto(WEBMAIL + "/")
    page.fill("#rcmloginuser", f"alertes@{env['MAIL_DOMAIN']}")
    page.fill("#rcmloginpwd", env["ALERT_MAILBOX_PASSWORD"])
    page.click("#rcmloginsubmit")
    page.wait_for_url(re.compile(r"_task=mail"), timeout=15000)
    page.locator("#messagelist tbody tr").first.wait_for()
    page.wait_for_load_state("networkidle")
    ouvrir_mail(page, motif, "Nouvelle vulnérabilité critique")
    capturer(page, nom)
    contexte.close()


def capture_defectdojo_demo(page: Page, env: dict[str, str]) -> None:
    """Phase 11 : vulnérabilités actives, l'injection SQL (Semgrep) et la clé (Gitleaks) en tête."""
    connexion_defectdojo(page, env)
    produit = id_produit_defectdojo(page)
    page.goto(f"{DEFECTDOJO}/product/{produit}/finding/open?o=numerical_severity")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    capturer(page, "72-defectdojo-demo-sqli-cle.png", pleine_page=False)


# ------------------------------------------------------------------ tests de charge (phase 10)
def derniere_analyse_k6(profil: str) -> dict:
    """Analyse la plus récente d'un profil (écrite par scripts/test_charge.py)."""
    fichiers = sorted(RESULTATS_K6.glob(f"{profil}-*-analyse.json"))
    if not fichiers:
        sys.exit(f"aucune analyse k6 pour le profil {profil} : lancer scripts/test_charge.py {profil}")
    return json.loads(fichiers[-1].read_text(encoding="utf-8"))


def periode_k6(analyse: dict) -> tuple[int, int]:
    """Période du test en millisecondes, élargie : 1 min avant, 4 min après (délais « for » des alertes)."""
    debut = time.mktime(time.strptime(analyse["debut"], "%Y-%m-%dT%H:%M:%S"))
    fin = time.mktime(time.strptime(analyse["fin"], "%Y-%m-%dT%H:%M:%S"))
    return int((debut - 60) * 1000), int((fin + 240) * 1000)


def sortie_terminal_k6(texte: str) -> str:
    """Sortie de k6 telle qu'un terminal l'affiche à la fin : la barre de progression se
    réécrit sur place dans un vrai terminal, on n'en garde donc que la dernière position.
    Les lignes de docker compose (« Container … ») sont retirées."""
    lignes = [l for l in texte.splitlines() if not l.lstrip().startswith("Container ")]
    progression = [i for i, l in enumerate(lignes) if l.startswith("running (")]
    if progression:
        garder = set(range(len(lignes))) - {i for p in progression[:-1] for i in (p, p + 1)}
        lignes = [l for i, l in enumerate(lignes) if i in garder]
    # Messages d'erreur répétés (un par itération interrompue) : les 2 premiers, puis le
    # nombre de lignes masquées (ajout signalé entre crochets, absent de la sortie de k6).
    # Messages de journal de k6 pendant le test (requête expirée, parcours interrompu) : les 3
    # premiers, puis une seule ligne donnant le nombre des autres (ajout signalé entre
    # crochets, absent de la sortie de k6). Lignes longues (pile d'appels) raccourcies : « … ».
    regroupees, masques, position = [], 0, None
    for l in lignes:
        if re.match(r'time="[^"]+" level=(error|warning)', l) and "thresholds" not in l \
                and "deprecated" not in l:
            if masques == 0 and sum(1 for x in regroupees if x.startswith("time=") and "deprecated" not in x) < 3:
                regroupees.append(l if len(l) <= 170 else l[:170] + " …")
                continue
            if position is None:
                position = len(regroupees)
                regroupees.append("")
            masques += 1
            continue
        if position is not None and not l.strip() and regroupees and not regroupees[-1].strip():
            continue      # lignes vides laissées entre les messages masqués
        regroupees.append(l)
    if position is not None:
        regroupees[position] = (f"[… {masques} autres messages d'erreur ou d'avertissement de k6 "
                                f"(parcours interrompus, requêtes expirées) masqués pour la capture …]")
    lignes = regroupees
    debut = next((i for i, l in enumerate(lignes) if "Grafana" in l and "/‾‾/" in l), 0)
    # Lignes vides laissées par la barre de progression : deux au plus à la suite.
    return re.sub(r"\n{4,}", "\n\n\n", "\n".join(lignes[max(debut - 1, 0):])).strip("\n")


def capture_terminal_k6(page: Page, analyse: dict, nom: str) -> None:
    """Rendu, dans une fenêtre de terminal, de la sortie réelle de k6 enregistrée par
    scripts/test_charge.py (load-tests/k6/results/<testid>.txt)."""
    import html
    texte = sortie_terminal_k6((RESULTATS_K6 / f"{analyse['testid']}.txt").read_text(encoding="utf-8"))
    commande = f"PS C:\\Projets\\devsecops-webmail&gt; python scripts/test_charge.py {analyse['profil']}"
    page.set_viewport_size({"width": 1100, "height": 400})
    page.set_content(f"""<html><body style="margin:0;background:#1e1e1e;display:inline-block;min-width:100%">
      <div style="background:#2d2d2d;color:#ddd;font:13px Segoe UI,sans-serif;padding:6px 12px">
        Windows PowerShell — {analyse['testid']}</div>
      <pre style="margin:0;padding:12px 16px;color:#d4d4d4;font:13px/1.35 'Cascadia Mono',Consolas,monospace;
        white-space:pre">{commande}\n{html.escape(texte)}</pre></body></html>""")
    page.wait_for_timeout(500)
    capturer(page, nom)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


def capture_tableau_k6(page: Page, uid: str, nom: str, analyse: dict) -> None:
    """Tableau de bord sur toute sa hauteur, sur la période d'un test (variable testid fixée)."""
    debut, fin = periode_k6(analyse)
    page.goto(f"{GRAFANA}/d/{uid}?orgId=1&from={debut}&to={fin}&var-testid={analyse['testid']}&kiosk")
    page.locator(".react-grid-layout, [data-testid='dashboard-grid']").first.wait_for(timeout=30000)
    page.wait_for_timeout(2000)
    hauteur = page.evaluate("""() => Math.max(document.documentElement.scrollHeight,
        ...[...document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight + 5
            && getComputedStyle(e).overflowY.match(/auto|scroll/)).map(e => e.scrollHeight + e.getBoundingClientRect().top))""")
    page.set_viewport_size({"width": LARGEUR, "height": int(hauteur) + 20})
    page.wait_for_timeout(1500)
    page.locator("[aria-label='Panel loading bar']").first.wait_for(state="detached", timeout=30000)
    page.wait_for_timeout(3000)
    capturer(page, nom)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


def captures_k6(page: Page) -> None:
    charge, stress, pic = (derniere_analyse_k6(p) for p in ("charge", "stress", "pic"))
    capture_terminal_k6(page, charge, "37-k6-terminal-charge.png")
    capture_terminal_k6(page, stress, "38-k6-terminal-stress.png")
    capture_tableau_k6(page, "dsw-k6", "39-dashboard-k6-stress.png", stress)
    capture_tableau_k6(page, "dsw-application", "40-dashboard-application-stress.png", stress)
    capture_tableau_k6(page, "dsw-infrastructure", "41-dashboard-infrastructure-stress.png", stress)
    capture_tableau_k6(page, "dsw-k6", "42-dashboard-k6-pic.png", pic)


def image_lignes(page: Page, uid: str, de: str, jusqua: str | None, debut: int, fin: int,
                 testid: str | None = None) -> bytes:
    """Image (PNG) des rangées d'un tableau de bord comprises entre le titre de rangée « de »
    et celui de « jusqua » (exclu ; None = jusqu'en bas), sur une période donnée (ms)."""
    url = f"{GRAFANA}/d/{uid}?orgId=1&from={debut}&to={fin}&kiosk"
    if testid:
        url += f"&var-testid={testid}"
    page.goto(url)
    page.locator(".react-grid-layout, [data-testid='dashboard-grid']").first.wait_for(timeout=30000)
    page.wait_for_timeout(2000)
    hauteur = page.evaluate("""() => Math.max(document.documentElement.scrollHeight,
        ...[...document.querySelectorAll('*')].filter(e => e.scrollHeight > e.clientHeight + 5
            && getComputedStyle(e).overflowY.match(/auto|scroll/)).map(e => e.scrollHeight + e.getBoundingClientRect().top))""")
    page.set_viewport_size({"width": LARGEUR, "height": int(hauteur) + 20})
    page.wait_for_timeout(1500)
    page.locator("[aria-label='Panel loading bar']").first.wait_for(state="detached", timeout=30000)
    page.wait_for_timeout(3000)
    y0 = page.get_by_text(de, exact=True).first.bounding_box()["y"] - 6
    y1 = (page.get_by_text(jusqua, exact=True).first.bounding_box()["y"] - 6) if jusqua else int(hauteur)
    image = page.screenshot(clip={"x": 0, "y": y0, "width": LARGEUR, "height": y1 - y0})
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})
    return image


def composer_cote_a_cote(page: Page, images: list[tuple[str, str, bytes]], nom: str) -> None:
    """Assemble des images côte à côte, chacune sous un bandeau (titre, sous-titre)."""
    import base64
    import html
    colonnes = "".join(
        f"""<div style="width:{LARGEUR}px"><div style="background:{'#7a2e2e' if i == 0 else '#2e6b3a'};color:#fff;
          padding:10px 16px;font:600 22px Segoe UI,sans-serif">{html.escape(titre)}
          <div style="font:400 15px Segoe UI,sans-serif;opacity:.9">{html.escape(sous_titre)}</div></div>
          <img style="display:block" src="data:image/png;base64,{base64.b64encode(img).decode()}"></div>"""
        for i, (titre, sous_titre, img) in enumerate(images))
    page.set_viewport_size({"width": len(images) * (LARGEUR + 20), "height": 400})
    page.set_content(f"""<html><body style="margin:0;background:#111217;display:inline-block">
      <div style="display:flex;gap:20px;padding:0 0 0 0">{colonnes}</div></body></html>""")
    page.wait_for_timeout(800)
    capturer(page, nom)
    page.set_viewport_size({"width": LARGEUR, "height": HAUTEUR})


def captures_optimisation(page: Page, testid_avant: str | None) -> None:
    """Stress avant et après les corrections de la phase 10, côte à côte."""
    if testid_avant:
        avant = json.loads((RESULTATS_K6 / f"{testid_avant}-analyse.json").read_text(encoding="utf-8"))
    else:
        avant = json.loads(sorted(RESULTATS_K6.glob("stress-*-analyse.json"))[0].read_text(encoding="utf-8"))
    apres = derniere_analyse_k6("stress")
    if apres["testid"] == avant["testid"]:
        sys.exit("un seul stress analysé : lancer scripts/test_charge.py stress --vider-paliers")
    bandeaux = [("AVANT", "Apache 150 processus / PostgreSQL 100 connexions ; GreenMail : tas 192 Mio, "
                          "ramasse-miettes Serial ; boîte jamais vidée"),
                ("APRÈS", "Apache 80 processus / PostgreSQL 100 connexions ; GreenMail : tas 640 Mio, "
                          "ramasse-miettes G1 ; boîte allégée à chaque palier")]
    for (de, jusqua), nom in ((("Vue d'ensemble (période affichée)", "Détail par étape du parcours"),
                               "46-k6-avant-apres-charge-reponse.png"),
                              (("Effet sur la plateforme", None), "47-k6-avant-apres-plateforme.png")):
        images = []
        for (titre, sous_titre), analyse in zip(bandeaux, (avant, apres)):
            debut, fin = periode_k6(analyse)
            images.append((f"{titre} — {analyse['testid']}", sous_titre,
                           image_lignes(page, "dsw-k6", de, jusqua, debut, fin, analyse["testid"])))
        composer_cote_a_cote(page, images, nom)
    capture_terminal_k6(page, apres, "50-k6-terminal-stress-apres.png")


def capture_page_erreur(page: Page, debut: str, fin: str) -> None:
    """Rangée « Disponibilité » du tableau Application pendant l'incident provoqué."""
    image = image_lignes(page, "dsw-application", "Disponibilité (sondes blackbox)", "Connexions au webmail",
                         int(debut), int(fin))
    (SORTIE / "48-dashboard-application-page-erreur.png").write_bytes(image)
    print("  -> docs/captures/48-dashboard-application-page-erreur.png")


def capture_mail_alerte(navigateur, env: dict[str, str], motifs: tuple[str, ...], nom: str) -> None:
    """E-mail d'alerte (boîte alertes@) dont le sujet contient tous les motifs."""
    contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
    page = contexte.new_page()
    page.goto(WEBMAIL + "/")
    page.fill("#rcmloginuser", f"alertes@{env['MAIL_DOMAIN']}")
    page.fill("#rcmloginpwd", env["ALERT_MAILBOX_PASSWORD"])
    page.click("#rcmloginsubmit")
    page.wait_for_url(re.compile(r"_task=mail"), timeout=15000)
    page.locator("#messagelist tbody tr").first.wait_for()
    page.wait_for_load_state("networkidle")
    ouvrir_mail(page, *motifs)
    capturer(page, nom)
    contexte.close()


# ------------------------------------------------------------------ phase 10 bis
def periode(depuis: str, jusqua: str, defaut_heures: int = 6) -> tuple[int, int]:
    fin = int(jusqua) if jusqua.isdigit() else int(time.time() * 1000)
    debut = int(depuis) if depuis.isdigit() else fin - defaut_heures * 3600 * 1000
    return debut, fin


def captures_livraison(page: Page, debut: int, fin: int) -> None:
    """Déploiement réussi puis retour arrière : annotations Grafana et rangée « Livraison continue »."""
    for (de, jusqua), nom in ((("Livraison continue (agent de déploiement)", "Logs d'accès (Traefik → Loki, liens vers Tempo)"),
                               "58-dashboard-application-livraison.png"),
                              (("Disponibilité (sondes blackbox)", "Connexions au webmail"),
                               "59-dashboard-application-disponibilite-annotations.png")):
        (SORTIE / nom).write_bytes(image_lignes(page, "dsw-application", de, jusqua, debut, fin))
        print(f"  -> docs/captures/{nom}")


def capture_experience(page: Page, debut: int, fin: int) -> None:
    """Tableau « Expérience utilisateur » entier (SLO, budget d'erreur, Apdex, étapes)."""
    image = image_lignes(page, "dsw-experience", "Objectif de service : 99 % de parcours réussis sur 30 jours",
                         None, debut, fin)
    (SORTIE / "60-dashboard-experience-utilisateur.png").write_bytes(image)
    print("  -> docs/captures/60-dashboard-experience-utilisateur.png")


def captures_anomalies(page: Page, debut: int, fin: int) -> None:
    """Référence dynamique (tableau Application) et prévisions predict_linear (Infrastructure)."""
    for uid, de, jusqua, nom in (
            ("dsw-application", "Détection d'anomalies (référence dynamique)",
             "Livraison continue (agent de déploiement)", "61-dashboard-application-anomalies.png"),
            ("dsw-infrastructure", "Prévision de saturation (predict_linear)", "Conteneurs (cAdvisor)",
             "62-dashboard-infrastructure-prevision.png")):
        (SORTIE / nom).write_bytes(image_lignes(page, uid, de, jusqua, debut, fin))
        print(f"  -> docs/captures/{nom}")


def capture_mail_runbook(navigateur, env: dict[str, str]) -> None:
    """E-mail d'alerte critical avec le bouton « Procédure (runbook) »."""
    capture_mail_alerte(navigateur, env, ("[ALERTE CRITICAL]", "Webmail indisponible"),
                        "63-mail-alerte-runbook.png")


def capture_alerting_direct(page: Page) -> None:
    """Pendant l'effondrement : alertes en cours dans Prometheus, puis Alertmanager avec les
    alertes inhibées affichées (ForceBruteConnexion inhibée par ImapEnEchecRecent)."""
    page.goto(PROMETHEUS + "/alerts?state=firing")
    page.get_by_text("TraefikAucunServeurSain").first.wait_for()
    page.wait_for_timeout(1500)
    for bouton in page.locator("button.mantine-Accordion-control").all():
        texte = bouton.inner_text()
        if "firing" in texte.lower() and any(n in texte for n in (
                "TraefikAucunServeurSain", "TauxErreurs5xxEleve", "ForceBruteConnexion", "ImapEnEchecRecent")):
            bouton.click()
            page.wait_for_timeout(300)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(1000)
    capturer(page, "51-prometheus-alertes-effondrement.png")
    page.goto("http://127.0.0.1:9093/#/alerts?silenced=false&inhibited=true&active=true")
    page.get_by_text("ForceBruteConnexion").first.wait_for()
    page.wait_for_timeout(1500)
    page.get_by_text("Expand all groups").click()
    page.wait_for_timeout(1000)
    capturer(page, "52-alertmanager-force-brute-inhibee.png")


def captures_alerting_apres(navigateur, page: Page, env: dict[str, str]) -> None:
    analyse = derniere_analyse_k6("stresscourt")
    debut, fin = periode_k6(analyse)
    image = image_lignes(page, "dsw-application", "Vue d'ensemble", "Disponibilité (sondes blackbox)", debut, fin)
    (SORTIE / "53-dashboard-application-stresscourt.png").write_bytes(image)
    print("  -> docs/captures/53-dashboard-application-stresscourt.png")
    image = image_lignes(page, "dsw-k6", "Effet sur la plateforme", None, debut, fin, analyse["testid"])
    (SORTIE / "54-k6-jvm-greenmail.png").write_bytes(image)
    print("  -> docs/captures/54-k6-jvm-greenmail.png")
    contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
    p = contexte.new_page()
    p.goto(WEBMAIL + "/")
    p.fill("#rcmloginuser", f"alertes@{env['MAIL_DOMAIN']}")
    p.fill("#rcmloginpwd", env["ALERT_MAILBOX_PASSWORD"])
    p.click("#rcmloginsubmit")
    p.wait_for_url(re.compile(r"_task=mail"), timeout=15000)
    p.locator("#messagelist tbody tr").first.wait_for()
    p.wait_for_load_state("networkidle")
    p.wait_for_timeout(1500)
    capturer(p, "55-mails-alertes-stresscourt.png")
    contexte.close()


def capture_mail_latence(navigateur, env: dict[str, str]) -> None:
    """E-mail d'alerte LatenceP95Elevee envoyé pendant le test de pic (boîte alertes@)."""
    contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
    page = contexte.new_page()
    page.goto(WEBMAIL + "/")
    page.fill("#rcmloginuser", f"alertes@{env['MAIL_DOMAIN']}")
    page.fill("#rcmloginpwd", env["ALERT_MAILBOX_PASSWORD"])
    page.click("#rcmloginsubmit")
    page.wait_for_url(re.compile(r"_task=mail"), timeout=15000)
    page.locator("#messagelist tbody tr").first.wait_for()
    page.wait_for_load_state("networkidle")
    ouvrir_mail(page, "[ALERTE WARNING]", "Latence p95")
    capturer(page, "45-mail-alerte-latence-pic.png")
    contexte.close()


def capture_alerte_serveur_mail(page: Page) -> None:
    """Alerte ServeurMailIndisponible en cours (GreenMail à court de mémoire après le stress)."""
    page.goto(PROMETHEUS + "/alerts")
    page.get_by_text("ServeurMailIndisponible").first.wait_for()
    page.wait_for_timeout(1500)
    for bouton in page.locator("button.mantine-Accordion-control").all():
        if "ServeurMailIndisponible" in bouton.inner_text():
            bouton.click()
            page.wait_for_timeout(300)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(1000)
    capturer(page, "43-prometheus-alerte-serveur-mail.png")
    capture_tableau_haut(page, "dsw-infrastructure", "44-dashboard-infrastructure-serveur-mail.png", 900)


# ------------------------------------------------------------------ alerting
def capture_alertes_prometheus(page: Page) -> None:
    """Page Alerts de Prometheus, limitée aux règles déclenchées, détails dépliés."""
    page.goto(PROMETHEUS + "/alerts")
    page.get_by_text("ForceBruteConnexion").first.wait_for()
    page.wait_for_timeout(1500)
    # Déplie les règles en cours (« firing ») pour montrer les labels et annotations.
    for bouton in page.locator("button.mantine-Accordion-control").all():
        if "firing" in bouton.inner_text().lower():
            bouton.click()
            page.wait_for_timeout(300)
    # Retour en haut : l'en-tête de Prometheus est fixe, il serait dessiné au milieu de la capture.
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(1000)
    capturer(page, "08-prometheus-alertes.png")


def capture_alertmanager(page: Page) -> None:
    page.goto("http://127.0.0.1:9093/#/alerts")
    page.get_by_text("ForceBruteConnexion").first.wait_for()
    page.wait_for_timeout(1500)
    page.get_by_text("Expand all groups").click()   # groupes repliés par défaut
    page.wait_for_timeout(800)
    for bouton in page.get_by_role("button", name=re.compile(r"Info")).all():
        bouton.click()
    page.wait_for_timeout(800)
    capturer(page, "09-alertmanager.png")


def ouvrir_mail(page: Page, *motifs: str) -> None:
    ligne = page.locator("#messagelist tbody tr")
    for motif in motifs:
        ligne = ligne.filter(has_text=motif)
    ligne.first.click()
    cadre = page.frame_locator("#messagecontframe")
    cadre.get_by_text("Ouvrir le tableau de bord Grafana").first.wait_for()
    page.wait_for_timeout(1500)


def capture_mails(navigateur, env: dict[str, str]) -> None:
    """Boîte alertes@ dans Roundcube : un e-mail d'alerte, puis un e-mail de résolution."""
    contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
    page = contexte.new_page()
    page.goto(WEBMAIL + "/")
    page.fill("#rcmloginuser", f"alertes@{env['MAIL_DOMAIN']}")
    page.fill("#rcmloginpwd", env["ALERT_MAILBOX_PASSWORD"])
    page.click("#rcmloginsubmit")
    page.wait_for_url(re.compile(r"_task=mail"), timeout=15000)
    page.locator("#messagelist tbody tr").first.wait_for()
    page.wait_for_load_state("networkidle")
    ouvrir_mail(page, "[ALERTE CRITICAL]", "Force brute")
    capturer(page, "11-mail-alerte.png")
    ouvrir_mail(page, "[RÉSOLU]", "Webmail indisponible")
    capturer(page, "12-mail-resolution.png")
    contexte.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sans-trafic", action="store_true", help="ne pas générer de trafic avant les captures")
    parser.add_argument("--tours", type=int, default=5, help="nombre de parcours utilisateur (défaut : 5)")
    parser.add_argument("--attente", type=int, default=30, help="secondes d'attente après le trafic (défaut : 30)")
    parser.add_argument("--visible", action="store_true", help="afficher le navigateur")
    parser.add_argument("--seulement", help="captures à prendre, séparées par des virgules, parmi : "
                        + ", ".join(CAPTURES_DEFAUT + CAPTURES_ALERTES + CAPTURES_DAST + CAPTURES_DEFECTDOJO + CAPTURES_K6 + CAPTURES_10BIS) + " (défaut : les 4 premières)")
    parser.add_argument("--rapport-zap-avant", default="reports/zap-avant/zap-report.html",
                        help="rapport HTML ZAP avant corrections (capture 23)")
    parser.add_argument("--rapport-zap", default="reports/zap-local/zap-report.html",
                        help="rapport HTML ZAP après corrections (capture 29)")
    parser.add_argument("--depuis", default="now-1h",
                        help="début de période des captures DAST et page-erreur (défaut : now-1h ; ms pour page-erreur)")
    parser.add_argument("--jusqua", default="now", help="fin de période de la capture page-erreur (ms)")
    parser.add_argument("--k6-avant", help="testid du stress « avant » (capture optimisation ; défaut : le plus ancien)")
    args = parser.parse_args()
    cles = args.seulement.split(",") if args.seulement else list(CAPTURES_DEFAUT)
    inconnues = set(cles) - set(CAPTURES_DEFAUT + CAPTURES_ALERTES + CAPTURES_DAST + CAPTURES_DEFECTDOJO + CAPTURES_K6
                                + CAPTURES_10BIS + CAPTURES_11)
    if inconnues:
        parser.error(f"capture inconnue : {', '.join(sorted(inconnues))}")

    env = lire_env()
    SORTIE.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=not args.visible)
        contexte = navigateur.new_context(viewport={"width": LARGEUR, "height": HAUTEUR}, locale="fr-FR")
        page = contexte.new_page()
        page.set_default_timeout(20000)

        if not args.sans_trafic:
            print(f"Génération de trafic sur le webmail ({args.tours} parcours)…")
            generer_trafic(navigateur, env, args.tours)
            print(f"Attente de {args.attente} s (collecte Prometheus, ingestion Loki et Tempo)…")
            time.sleep(args.attente)

        print("Captures :")
        try:
            if "prometheus" in cles:
                capture_prometheus(page)
            if "zap-rapport" in cles:
                capture_rapport_zap(page, RACINE / args.rapport_zap_avant, "23-zap-rapport-avant-corrections.png")
                capture_rapport_zap(page, RACINE / args.rapport_zap, "29-zap-rapport-apres-corrections.png")
            if {"loki", "service-graph", "dashboards", "dashboard-securite-alertes", "loki-zap", "dashboards-zap",
                "defectdojo", "correction", "k6", "alerte-mail", "optimisation", "page-erreur", "alerting-apres",
                "livraison", "experience", "anomalies", "demo-vuln", "demo-k6"} & set(cles):
                connexion_grafana(page, env)
            if "loki" in cles:
                visite_fraiche(navigateur, env)
                trace_id = capture_loki(page)
                print(f"  trace_id de la ligne dépliée : {trace_id}")
                capture_trace(page, trace_id)
            if "service-graph" in cles:
                capture_service_graph(page)
            if "dashboards" in cles:
                for uid, nom in TABLEAUX:
                    capture_tableau(page, uid, nom)
            if "alertes-prometheus" in cles:
                capture_alertes_prometheus(page)
            if "alertmanager" in cles:
                capture_alertmanager(page)
            if "dashboard-securite-alertes" in cles:
                capture_tableau(page, "dsw-securite", "10-dashboard-securite-alertes.png", pleine_hauteur=False)
            if "loki-zap" in cles:
                capture_loki_zap(page, args.depuis)
            if "dashboards-zap" in cles:
                capture_tableau_periode(page, "dsw-securite", "25-dashboard-securite-attaque-zap.png", args.depuis)
                capture_tableau_periode(page, "dsw-application", "26-dashboard-application-attaque-zap.png", args.depuis)
            if "mail-alerte" in cles:
                capture_mails(navigateur, env)
            if "defectdojo" in cles:
                capture_defectdojo(page, env)
                capture_tableau_haut(page, "dsw-securite", "33-dashboard-securite-defectdojo.png", 1750)
                capture_mail_securite(navigateur, env, "[ALERTE CRITICAL]", "34-mail-vulnerabilite-critique.png")
            if "correction" in cles:
                capture_tableau_haut(page, "dsw-securite", "35-dashboard-securite-apres-correction.png", 1750)
                capture_mail_securite(navigateur, env, "[RÉSOLU]", "36-mail-vulnerabilite-resolue.png")
            if "k6" in cles:
                captures_k6(page)
            if "alerte-mail" in cles:
                capture_alerte_serveur_mail(page)
            if "mail-latence" in cles:
                capture_mail_latence(navigateur, env)
            if "optimisation" in cles:
                captures_optimisation(page, args.k6_avant)
            if "alerting-direct" in cles:
                capture_alerting_direct(page)
            if "alerting-apres" in cles:
                captures_alerting_apres(navigateur, page, env)
            if "page-erreur" in cles:
                capture_page_erreur(page, args.depuis, args.jusqua)
                capture_mail_alerte(navigateur, env, ("[ALERTE CRITICAL]", "Webmail en erreur"),
                                    "49-mail-alerte-page-erreur.png")
            debut, fin = periode(args.depuis, args.jusqua)
            if "livraison" in cles:
                captures_livraison(page, debut, fin)
            if "experience" in cles:
                capture_experience(page, debut, fin)
            if "anomalies" in cles:
                captures_anomalies(page, debut, fin)
            if "mail-runbook" in cles:
                capture_mail_runbook(navigateur, env)
            if "demo-vuln" in cles:
                capture_defectdojo_demo(page, env)
                capture_tableau_haut(page, "dsw-securite", "73-dashboard-securite-demo.png", 1750)
                capture_mail_securite(navigateur, env, "[ALERTE CRITICAL]", "74-mail-vulnerabilite-demo.png")
            if "demo-k6" in cles:
                charge = derniere_analyse_k6("charge")
                capture_tableau_k6(page, "dsw-k6", "75-dashboard-k6-demo.png", charge)
                capture_tableau_k6(page, "dsw-infrastructure", "76-dashboard-infrastructure-demo.png", charge)
                capture_tableau_k6(page, "dsw-application", "77-dashboard-application-demo.png", charge)
        except PWTimeout as exc:
            page.screenshot(path=str(SORTIE / "erreur.png"), full_page=True)
            sys.exit(f"Échec : {exc}\nÉtat de la page enregistré dans docs/captures/erreur.png")
        finally:
            navigateur.close()


if __name__ == "__main__":
    main()
