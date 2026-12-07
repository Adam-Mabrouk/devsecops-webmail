"""Génère les tableaux de bord Grafana du projet (« dashboards as code »).

Les fichiers JSON produits dans observability/grafana/dashboards/ sont chargés
automatiquement par Grafana (dossier « DevSecOps Webmail »). Ne pas les modifier
à la main : modifier ce script puis le relancer.

    python scripts/generer_dashboards.py
"""

from __future__ import annotations

import json
from pathlib import Path

SORTIE = Path(__file__).resolve().parent.parent / "observability" / "grafana" / "dashboards"

PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}

TAG = "devsecops-webmail"
SVC = "container_label_com_docker_compose_service"
TRAEFIK = 'service="roundcube@file"'
ENTREE = 'entrypoint="web"'

# Métriques de sécurité (phase 9, observability/security-exporter) :
#   security_findings{severity="critical|high|medium|low|info", tool="gitleaks|semgrep|trivy-fs|trivy-image|zap"}
#   security_findings_risk_accepted{tool}                        couvertes par une exception
#   security_exceptions_active, security_exception_expiry_timestamp_seconds{reference, outils}
#   security_pipeline_status{workflow}                           1 = succès, 0 = échec
#   security_pipeline_last_run_timestamp_seconds{workflow}, security_pipeline_duration_seconds{workflow}
#   security_exporter_source_up{source="defectdojo|exceptions|github"}
PAS_ENCORE = "Pas encore de données"


# ----------------------------------------------------------------- utilitaires
class Grille:
    """Place les panneaux de gauche à droite puis ligne par ligne (24 colonnes)."""

    def __init__(self) -> None:
        self.x = self.y = self.h_ligne = 0
        self.prochain_id = 1

    def place(self, w: int, h: int) -> dict:
        if self.x + w > 24:
            self.x, self.y, self.h_ligne = 0, self.y + self.h_ligne, 0
        pos = {"x": self.x, "y": self.y, "w": w, "h": h}
        self.x += w
        self.h_ligne = max(self.h_ligne, h)
        return pos

    def nouvelle_ligne(self) -> None:
        if self.x:
            self.x, self.y, self.h_ligne = 0, self.y + self.h_ligne, 0

    def ident(self) -> int:
        self.prochain_id += 1
        return self.prochain_id - 1


def cible(expr: str, legende: str = "", ref: str = "A", ds: dict = PROM, instant: bool = False) -> dict:
    t = {"refId": ref, "datasource": ds, "expr": expr, "legendFormat": legende}
    if ds is LOKI:
        t["queryType"] = "instant" if instant else "range"
    else:
        t["instant"] = instant
        t["range"] = not instant
    return t


def seuils(*paliers: tuple) -> dict:
    """paliers : (valeur, couleur) ; le premier palier a la valeur None (base)."""
    return {"mode": "absolute", "steps": [{"value": v, "color": c} for v, c in paliers]}


VERT = ((None, "green"),)


class Tableau:
    def __init__(self, uid: str, titre: str, description: str) -> None:
        self.uid, self.titre, self.description = uid, titre, description
        self.g = Grille()
        self.panneaux: list[dict] = []
        self.variables: list[dict] = []

    # ---- structure
    def ligne(self, titre: str) -> None:
        self.g.nouvelle_ligne()
        self.panneaux.append({"type": "row", "id": self.g.ident(), "title": titre, "collapsed": False,
                              "gridPos": self.g.place(24, 1), "panels": []})

    def _panneau(self, type_: str, titre: str, w: int, h: int, cibles: list[dict], description: str = "",
                 unite: str | None = None, defauts: dict | None = None, options: dict | None = None,
                 surcharges: list | None = None, ds: dict = PROM, transformations: list | None = None) -> dict:
        fd = {"unit": unite} if unite else {}
        fd.update(defauts or {})
        p = {
            "type": type_, "id": self.g.ident(), "title": titre, "description": description,
            "datasource": ds, "gridPos": self.g.place(w, h), "targets": cibles,
            "fieldConfig": {"defaults": fd, "overrides": surcharges or []},
            "options": options or {},
        }
        if transformations:
            p["transformations"] = transformations
        self.panneaux.append(p)
        return p

    # ---- types de panneaux
    def courbe(self, titre, w, h, cibles, unite=None, description="", empile=False, barres=False,
               min_=None, max_=None, surcharges=None, legende_droite=False, ds=PROM, defauts=None,
               intervalle=None):
        custom = {"lineWidth": 1, "fillOpacity": 60 if barres else 12, "showPoints": "never",
                  "drawStyle": "bars" if barres else "line", "spanNulls": False,
                  "stacking": {"mode": "normal" if empile else "none", "group": "A"},
                  "axisSoftMin": 0}
        d = {"custom": custom, "color": {"mode": "palette-classic"}}
        if min_ is not None:
            d["min"] = min_
        if max_ is not None:
            d["max"] = max_
        d.update(defauts or {})
        options = {"legend": {"showLegend": True, "displayMode": "table",
                              "placement": "right" if legende_droite else "bottom",
                              "calcs": ["mean", "max", "lastNotNull"], "sortBy": "Max", "sortDesc": True},
                   "tooltip": {"mode": "multi", "sort": "desc"}}
        p = self._panneau("timeseries", titre, w, h, cibles, description, unite, d, options, surcharges, ds)
        if intervalle:
            p["interval"] = intervalle   # pas minimal des requêtes ($__interval)
        return p

    def stat(self, titre, w, h, cibles, unite=None, description="", seuils_=VERT, correspondances=None,
             couleur="background", calcul="lastNotNull", sans_valeur=None, decimales=None, ds=PROM,
             texte="auto", sparkline=False, orientation="auto", taille_texte=None):
        d = {"thresholds": seuils(*seuils_), "color": {"mode": "thresholds"}, "mappings": correspondances or []}
        if sans_valeur:
            d["noValue"] = sans_valeur
        if decimales is not None:
            d["decimals"] = decimales
        options = {"reduceOptions": {"calcs": [calcul], "fields": "", "values": False},
                   "colorMode": couleur, "graphMode": "area" if sparkline else "none",
                   "textMode": texte, "justifyMode": "center", "orientation": orientation,
                   "wideLayout": True, "showPercentChange": False}
        if taille_texte:
            options["text"] = {"titleSize": taille_texte[0], "valueSize": taille_texte[1]}
        return self._panneau("stat", titre, w, h, cibles, description, unite, d, options, ds=ds)

    def jauge_barres(self, titre, w, h, cibles, unite=None, description="", seuils_=VERT, sans_valeur=None,
                     ds=PROM, max_=None, couleur_fixe=None, par_ligne=False):
        d = {"thresholds": seuils(*seuils_), "color": {"mode": "thresholds"}, "min": 0}
        if couleur_fixe:
            d["color"] = {"mode": "fixed", "fixedColor": couleur_fixe}
        if max_ is not None:
            d["max"] = max_
        if sans_valeur:
            d["noValue"] = sans_valeur
        # par_ligne : Loki renvoie les requêtes instantanées sous forme de tableau
        # (une ligne par série) : une barre par ligne, nommée d'après le label.
        options = {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": par_ligne},
                   "orientation": "horizontal", "displayMode": "gradient", "showUnfilled": True,
                   "valueMode": "color", "namePlacement": "left", "sizing": "auto", "minVizHeight": 16,
                   "maxVizHeight": 28}
        return self._panneau("bargauge", titre, w, h, cibles, description, unite, d, options, ds=ds)

    def chronologie(self, titre, w, h, cibles, description="", correspondances=None, seuils_=VERT):
        d = {"thresholds": seuils(*seuils_), "color": {"mode": "thresholds"},
             "mappings": correspondances or [], "custom": {"fillOpacity": 80, "lineWidth": 0}}
        options = {"showValue": "never", "rowHeight": 0.8, "mergeValues": True, "alignValue": "center",
                   "legend": {"showLegend": False}, "tooltip": {"mode": "single"}}
        return self._panneau("state-timeline", titre, w, h, cibles, description, None, d, options)

    def journaux(self, titre, w, h, expr, description=""):
        options = {"showTime": True, "showLabels": False, "showCommonLabels": False, "wrapLogMessage": False,
                   "prettifyLogMessage": False, "enableLogDetails": True, "enableInfiniteScrolling": False,
                   "dedupStrategy": "none", "sortOrder": "Descending"}
        return self._panneau("logs", titre, w, h, [cible(expr, ds=LOKI)], description, options=options, ds=LOKI)

    def texte(self, titre, w, h, contenu):
        p = self._panneau("text", titre, w, h, [], options={"mode": "markdown", "content": contenu})
        p.pop("datasource")
        return p

    def alertes_actives(self, h=6):
        """Alertes Prometheus en cours (ALERTS), avec leur sévérité : même panneau dans les trois tableaux."""
        cache = {k: True for k in ("Time", "__name__", "Value", "job", "instance", "id",
                                   "container_label_com_docker_compose_project")}
        noms = {"alertstate": "État", "alertname": "Alerte", "severity": "Sévérité", "domaine": "Domaine",
                "service": "Service", "container_label_com_docker_compose_service": "Conteneur",
                "cible": "Sonde", "client_ip": "Adresse IP", "tool": "Outil"}
        ordre = {nom: i for i, nom in enumerate(["alertstate", "severity", "alertname", "domaine", "service",
                                                 "container_label_com_docker_compose_service", "cible",
                                                 "client_ip", "tool"])}
        cible_ = cible('sort_desc(ALERTS{alertstate=~"firing|pending"})', instant=True)
        cible_["format"] = "table"
        etat = [{"type": "value", "options": {
            "firing": {"text": "En cours", "color": "red", "index": 0},
            "pending": {"text": "En attente (délai « for »)", "color": "yellow", "index": 1}}}]
        severite = [{"type": "value", "options": {
            "critical": {"text": "CRITICAL", "color": "dark-red", "index": 0},
            "warning": {"text": "WARNING", "color": "orange", "index": 1}}}]
        cellule = {"type": "color-background", "mode": "basic"}
        surcharges = [
            # Cellules vides (label absent pour cette alerte) : un tiret, et non le texte « aucune alerte ».
            {"matcher": {"id": "byType", "options": "string"}, "properties": [{"id": "noValue", "value": "—"}]},
            {"matcher": {"id": "byName", "options": "État"},
             "properties": [{"id": "mappings", "value": etat}, {"id": "custom.cellOptions", "value": cellule},
                            {"id": "custom.width", "value": 210}]},
            {"matcher": {"id": "byName", "options": "Sévérité"},
             "properties": [{"id": "mappings", "value": severite}, {"id": "custom.cellOptions", "value": cellule},
                            {"id": "custom.width", "value": 110}]},
        ]
        p = self._panneau("table", "Alertes actives", 24, h, [cible_],
                          "Alertes Prometheus en cours ou en attente (délai « for » pas encore écoulé). "
                          "Les notifications partent par e-mail vers alertes@webmail.local via Alertmanager "
                          "(http://127.0.0.1:9093).",
                          defauts={"noValue": "Aucune alerte active", "custom": {"align": "left"}},
                          options={"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
                          surcharges=surcharges,
                          transformations=[{"id": "organize", "options": {
                              "excludeByName": cache, "renameByName": noms, "indexByName": ordre}}])
        return p

    # ---- variables
    def variable_requete(self, nom, libelle, requete):
        self.variables.append({
            "type": "query", "name": nom, "label": libelle, "datasource": PROM,
            "query": {"query": requete, "refId": "variable"}, "definition": requete,
            "refresh": 2, "multi": True, "includeAll": True, "sort": 1,
            "current": {"selected": True, "text": ["Tout"], "value": ["$__all"]},
        })

    def json(self) -> dict:
        return {
            "uid": self.uid, "title": self.titre, "description": self.description,
            "tags": [TAG], "timezone": "browser", "editable": False, "graphTooltip": 1,
            "time": {"from": "now-1h", "to": "now"}, "refresh": "30s",
            "schemaVersion": 39, "version": 1, "weekStart": "monday",
            "timepicker": {"refresh_intervals": ["10s", "30s", "1m", "5m", "15m"]},
            "templating": {"list": self.variables},
            # Déploiements de l'agent (phase 10 bis) : annotations Grafana étiquetées « deploiement »
            # (région début -> fin ; texte : version, résultat, sondes), sur tous les tableaux.
            "annotations": {"list": [{
                "name": "Déploiements", "enable": True, "hide": False, "iconColor": "#8F3BB8",
                "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                "target": {"type": "tags", "tags": ["deploiement"], "matchAny": True, "limit": 100},
            }]},
            "links": [{"type": "dashboards", "tags": [TAG], "asDropdown": False, "includeVars": False,
                       "keepTime": True, "title": "Tableaux de bord", "targetBlank": False, "icon": "external link"}],
            "panels": self.panneaux,
        }


UP_DOWN = [{"type": "value", "options": {"0": {"text": "DOWN", "color": "red", "index": 0},
                                         "1": {"text": "UP", "color": "green", "index": 1}}}]


# ------------------------------------------------------------- Infrastructure
def infrastructure() -> Tableau:
    t = Tableau("dsw-infrastructure", "Infrastructure",
                "Ressources de l'hôte (VM WSL2 de Docker Desktop, node_exporter) et de chaque conteneur (cAdvisor), "
                "état des services.")
    t.variable_requete("service", "Service", f"label_values(container_memory_working_set_bytes, {SVC})")
    sel = f'{SVC}=~"$service", {SVC}!=""'

    t.ligne("Alertes")
    t.alertes_actives()
    t.ligne("État des services")
    t.stat("Cibles Prometheus", 14, 6, [cible("min by (job) (up)", "{{job}}")],
           description="1 = la cible répond à Prometheus. Les jobs blackbox-* sondent les services listés à droite.",
           seuils_=((None, "red"), (1, "green")), correspondances=UP_DOWN, texte="value_and_name",
           taille_texte=(12, 26))
    t.stat("Services applicatifs (sondes blackbox)", 10, 6,
           [cible('max by (cible) (probe_success{cible!=""})', "{{cible}}")],
           description="HTTP : Traefik, Roundcube, Loki, Tempo. IMAP et SMTP : une commande doit aboutir (CAPABILITY, EHLO), "
                       "pas seulement la connexion TCP (phase 10). TCP : PostgreSQL (5432).",
           seuils_=((None, "red"), (1, "green")), correspondances=UP_DOWN, texte="value_and_name",
           taille_texte=(12, 26))

    t.ligne("Hôte (VM Docker Desktop)")
    cpu_hote = '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[$__rate_interval])))'
    ram_hote = "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)"
    disque_hote = '100 * (1 - node_filesystem_avail_bytes{mountpoint="/var/lib"} / node_filesystem_size_bytes{mountpoint="/var/lib"})'
    paliers = ((None, "green"), (70, "orange"), (85, "red"))
    t.stat("CPU", 4, 4, [cible(cpu_hote)], "percent", seuils_=paliers, decimales=1, sparkline=True)
    t.stat("Mémoire", 4, 4, [cible(ram_hote)], "percent", seuils_=paliers, decimales=1, sparkline=True)
    t.stat("Disque Docker (/var/lib)", 4, 4, [cible(disque_hote)], "percent", seuils_=paliers, decimales=1,
           sparkline=True)
    t.stat("Cœurs", 4, 4, [cible('count(count by (cpu) (node_cpu_seconds_total{mode="idle"}))')],
           couleur="value", seuils_=((None, "blue"),))
    t.stat("Mémoire totale", 4, 4, [cible("node_memory_MemTotal_bytes")], "bytes", couleur="value",
           seuils_=((None, "blue"),))
    t.stat("Démarrée depuis", 4, 4, [cible("time() - node_boot_time_seconds")], "s", couleur="value",
           seuils_=((None, "blue"),))
    t.courbe("CPU de l'hôte par mode", 12, 8,
             [cible('100 * sum by (mode) (rate(node_cpu_seconds_total{mode!="idle"}[$__rate_interval])) '
                    '/ scalar(count(count by (cpu) (node_cpu_seconds_total)))', "{{mode}}")],
             "percent", empile=True, min_=0)
    t.courbe("Mémoire de l'hôte", 12, 8,
             [cible("node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes", "Utilisée"),
              cible("node_memory_MemAvailable_bytes", "Disponible", "B")],
             "bytes", empile=True, min_=0)
    t.courbe("Réseau de l'hôte (eth0)", 12, 8,
             [cible('rate(node_network_receive_bytes_total{device="eth0"}[$__rate_interval])', "Reçu"),
              cible('rate(node_network_transmit_bytes_total{device="eth0"}[$__rate_interval])', "Émis", "B")],
             "Bps", surcharges=[_negatif("Émis")])
    t.courbe("Disque de l'hôte (E/S)", 12, 8,
             [cible('sum(rate(node_disk_read_bytes_total{device=~"sd.+"}[$__rate_interval]))', "Lecture"),
              cible('sum(rate(node_disk_written_bytes_total{device=~"sd.+"}[$__rate_interval]))', "Écriture", "B")],
             "Bps", surcharges=[_negatif("Écriture")])

    t.ligne("Prévision de saturation (predict_linear)")
    t.courbe("Disque Docker : espace libre et projection à 24 h", 12, 8,
             [cible('node_filesystem_avail_bytes{mountpoint="/var/lib"}', "Espace libre"),
              cible('predict_linear(node_filesystem_avail_bytes{mountpoint="/var/lib"}[6h], 24 * 3600)',
                    "Projection à 24 h (tendance 6 h)", "B")],
             "bytes", description="Projection sous 0 (et disque à plus de 50 %) pendant 30 min : alerte "
                                  "DisqueBientotPlein.")
    t.courbe("Mémoire : projection à 2 h rapportée à la limite", 12, 8,
             [cible(f"100 * max by ({SVC}) (predict_linear(container_memory_working_set_bytes{{{SVC}!=\"\"}}[1h], 2 * 3600)) "
                    f"/ max by ({SVC}) (container_spec_memory_limit_bytes{{{SVC}!=\"\"}} > 0) "
                    f"and on ({SVC}) min by ({SVC}) (time() - container_start_time_seconds{{{SVC}!=\"\"}}) > 3600",
                    f"{{{{{SVC}}}}}"),
              cible('100 * predict_linear(jvm_memory_used_bytes{job="greenmail-jvm", area="heap"}[30m], 3600) '
                    '/ on (instance) jvm_memory_max_bytes{job="greenmail-jvm", area="heap"}',
                    "Tas Java GreenMail (projection à 1 h)", "B")],
             "percent", min_=0, max_=200, legende_droite=True,
             description="Au-delà de 100 % (ligne rouge) : la tendance atteint la limite (alertes "
                         "MemoireConteneurSaturationPrevue, TasJavaGreenMailSaturationPrevu). Axe borné "
                         "à 200 %. Seuls les conteneurs démarrés depuis plus d'une heure sont projetés : avant, la "
                         "tendance d'une heure contient la montée normale du démarrage et donne des projections de "
                         "plusieurs milliers de % (les alertes l'ignorent : elles exigent en plus un usage réel "
                         "au-delà de 60 % de la limite).")
    _ligne_seuil(t.panneaux[-1], 100)

    t.ligne("Conteneurs (cAdvisor)")
    t.courbe("CPU par conteneur", 12, 9,
             [cible(f"sum by ({SVC}) (rate(container_cpu_usage_seconds_total{{{sel}}}[$__rate_interval])) * 100",
                    f"{{{{{SVC}}}}}")],
             "percent", description="100 % = un cœur entièrement utilisé.", legende_droite=True, min_=0)
    t.courbe("Mémoire par conteneur (working set)", 12, 9,
             [cible(f"sum by ({SVC}) (container_memory_working_set_bytes{{{sel}}})", f"{{{{{SVC}}}}}")],
             "bytes", legende_droite=True, min_=0)
    t.courbe("Réseau par conteneur (reçu + / émis −)", 12, 9,
             [cible(f"sum by ({SVC}) (rate(container_network_receive_bytes_total{{{sel}}}[$__rate_interval]))",
                    f"{{{{{SVC}}}}} reçu"),
              cible(f"sum by ({SVC}) (rate(container_network_transmit_bytes_total{{{sel}}}[$__rate_interval]))",
                    f"{{{{{SVC}}}}} émis", "B")],
             "Bps", legende_droite=True, surcharges=[_negatif_regex(".* émis")])
    t.courbe("Disque par conteneur (lecture + / écriture −)", 12, 9,
             [cible(f"sum by ({SVC}) (rate(container_fs_reads_bytes_total{{{sel}}}[$__rate_interval]))",
                    f"{{{{{SVC}}}}} lecture"),
              cible(f"sum by ({SVC}) (rate(container_fs_writes_bytes_total{{{sel}}}[$__rate_interval]))",
                    f"{{{{{SVC}}}}} écriture", "B")],
             "Bps", legende_droite=True, surcharges=[_negatif_regex(".* écriture")])
    t.ligne("Parcours web pendant les tests de charge (k6)")
    panneaux_ressources_charge(t, K6_SANS_VARIABLE)
    t.ligne("Mémoire actuelle")
    t.jauge_barres("Mémoire actuelle par conteneur", 24, 11,
                   [cible(f"sort_desc(sum by ({SVC}) (container_memory_working_set_bytes{{{sel}}}))",
                          f"{{{{{SVC}}}}}", instant=True)],
                   "bytes", seuils_=((None, "green"), (512 * 2**20, "orange"), (1024 * 2**20, "red")))
    return t


def _negatif(nom: str) -> dict:
    return {"matcher": {"id": "byName", "options": nom},
            "properties": [{"id": "custom.transform", "value": "negative-Y"}]}


def _negatif_regex(motif: str) -> dict:
    return {"matcher": {"id": "byRegexp", "options": motif},
            "properties": [{"id": "custom.transform", "value": "negative-Y"}]}


# ---------------------------------------------------------------- Application
def application() -> Tableau:
    t = Tableau("dsw-application", "Application",
                "Webmail Roundcube vu par Traefik (trafic, latence, erreurs), disponibilité (blackbox), "
                "connexions et logs d'accès reliés aux traces.")
    req = f"traefik_service_requests_total{{{TRAEFIK}}}"
    dur = f"traefik_service_request_duration_seconds_bucket{{{TRAEFIK}}}"
    total = f"sum(rate({req}[$__rate_interval]))"
    def connexions(resultat: str) -> str:
        return f'loki_process_custom_roundcube_logins_total{{service="roundcube", result="{resultat}"}}'


    t.ligne("Alertes")
    t.alertes_actives()
    t.ligne("Vue d'ensemble")
    t.stat("Requêtes / s", 4, 5, [cible(total)], "reqps", couleur="value", decimales=2, sparkline=True,
           seuils_=((None, "blue"),))
    t.stat("Latence p95", 4, 5,
           [cible(f"histogram_quantile(0.95, sum by (le) (rate({dur}[$__rate_interval])))")], "s",
           seuils_=((None, "green"), (0.5, "orange"), (1, "red")), sparkline=True)
    t.stat("Erreurs 5xx", 4, 5,
           [cible(f'100 * sum(rate(traefik_entrypoint_requests_total{{{ENTREE}, code=~"5.."}}[$__rate_interval])) '
                  f"/ sum(rate(traefik_entrypoint_requests_total{{{ENTREE}}}[$__rate_interval])) or vector(0)")],
           "percent", seuils_=((None, "green"), (1, "orange"), (5, "red")), decimales=2, sparkline=True,
           description="Point d'entrée « web » de Traefik : inclut les 503 que Traefik génère lui-même quand "
                       "Roundcube ne passe plus son contrôle de santé (phase 10), absents des métriques de service.")
    t.stat("Erreurs 4xx", 4, 5,
           [cible(f'100 * sum(rate(traefik_service_requests_total{{{TRAEFIK}, code=~"4.."}}[$__rate_interval])) '
                  f"/ {total} or vector(0)")], "percent",
           seuils_=((None, "green"), (10, "orange"), (25, "red")), decimales=2, sparkline=True)
    t.stat("Disponibilité du webmail (période)", 4, 5,
           [cible('100 * avg(avg_over_time(probe_success{job="blackbox-webmail-contenu"}[$__range]))', instant=True)],
           "percent", seuils_=((None, "red"), (99, "orange"), (99.9, "green")), decimales=2,
           description="Part des sondes réussies sur la page de connexion (via Traefik) sur la période affichée. "
                       "La sonde exige le formulaire de connexion : une page d'erreur renvoyée en HTTP 200 "
                       "(base de données saturée) compte comme une indisponibilité (phase 10).")
    t.stat("Connexions (période)", 4, 5,
           [cible(f'sum(increase({connexions("success")}[$__range])) or vector(0)', "Réussies",
                  instant=True),
            cible(f'sum(increase({connexions("failure")}[$__range])) or vector(0)', "Échouées", "B",
                  instant=True)],
           decimales=0, couleur="value", texte="value_and_name",
           seuils_=((None, "green"),))
    _couleurs_connexions(t.panneaux[-1])

    t.ligne("Trafic HTTP (Traefik)")
    t.courbe("Requêtes / s par classe de statut", 12, 9,
             [cible(f'sum by (classe) (label_replace(rate(traefik_entrypoint_requests_total{{{ENTREE}}}[$__rate_interval]), '
                    f'"classe", "${{1}}xx", "code", "(.).."))', "{{classe}}")],
             "reqps", empile=True, min_=0,
             surcharges=[_couleur("2xx", "green"), _couleur("3xx", "blue"), _couleur("4xx", "orange"),
                         _couleur("5xx", "red")],
             description="Point d'entrée « web » de Traefik : inclut les 503 générés par Traefik quand Roundcube "
                         "est retiré (phase 10), et les sondes blackbox (une requête toutes les 15 s).")
    t.courbe("Latence (p50, p95, p99)", 12, 9,
             [cible(f"histogram_quantile(0.50, sum by (le) (rate({dur}[$__rate_interval])))", "p50"),
              cible(f"histogram_quantile(0.95, sum by (le) (rate({dur}[$__rate_interval])))", "p95", "B"),
              cible(f"histogram_quantile(0.99, sum by (le) (rate({dur}[$__rate_interval])))", "p99", "C")],
             "s", min_=0, description="Calculée à partir de l'histogramme Traefik (seuils de 50 ms à 10 s).")
    t.courbe("Taux d'erreurs 4xx / 5xx", 12, 8,
             [cible(f'100 * (sum(rate(traefik_service_requests_total{{{TRAEFIK}, code=~"4.."}}[$__rate_interval])) or vector(0)) / {total}',
                    "4xx"),
              cible(f'100 * (sum(rate(traefik_entrypoint_requests_total{{{ENTREE}, code=~"5.."}}[$__rate_interval])) or vector(0)) '
                    f"/ sum(rate(traefik_entrypoint_requests_total{{{ENTREE}}}[$__rate_interval]))",
                    "5xx (point d'entrée)", "B"),
              cible(f"100 * (1 - max(traefik_service_server_up{{{TRAEFIK}}}))", "Roundcube retiré par Traefik", "C")],
             "percent", min_=0, surcharges=[_couleur("4xx", "orange"), _couleur("5xx (point d'entrée)", "red"),
                                            _couleur("Roundcube retiré par Traefik", "purple")],
             description="5xx mesurés au point d'entrée (503 de Traefik compris). « Roundcube retiré » = 100 % "
                         "quand le contrôle de santé de Traefik échoue.")
    t.courbe("Requêtes / s par méthode", 12, 8,
             [cible(f"sum by (method) (rate({req}[$__rate_interval]))", "{{method}}")], "reqps", min_=0)

    t.ligne("Disponibilité (sondes blackbox)")
    t.chronologie("État des sondes", 12, 8, [cible('probe_success{cible!=""}', "{{cible}}")],
                  correspondances=[{"type": "value", "options": {"0": {"text": "Échec", "color": "red"},
                                                                 "1": {"text": "OK", "color": "green"}}}],
                  seuils_=((None, "red"), (1, "green")))
    t.courbe("Durée des sondes", 12, 8, [cible('probe_duration_seconds{cible!=""}', "{{cible}}")], "s", min_=0,
             legende_droite=True)

    t.ligne("Connexions au webmail")
    t.courbe("Connexions Roundcube", 12, 8,
             [cible(f'sum(increase({connexions("success")}[$__interval])) or vector(0)', "Réussies"),
              cible(f'sum(increase({connexions("failure")}[$__interval])) or vector(0)', "Échouées", "B")],
             "short", barres=True, min_=0, intervalle="1m",
             surcharges=[_couleur("Réussies", "green"), _couleur("Échouées", "red")],
             description="Extraites des logs Roundcube par Alloy (métrique loki_process_custom_roundcube_logins_total).")
    t.journaux("Connexions (logs Roundcube)", 12, 8, '{service="roundcube", event="login"}')

    t.ligne("Tests de charge (k6)")
    t.courbe("Requêtes Traefik et utilisateurs virtuels k6", 12, 8,
             [cible(f"{total}", "Requêtes / s (Traefik)"), _vus(K6_SANS_VARIABLE)],
             "reqps", min_=0, surcharges=[_axe_droit("VU k6")],
             description="Pendant un test (python scripts/test_charge.py), la charge vient de k6. "
                         "Détail : tableau « Tests de charge k6 ».")
    p = t.courbe("Latence p95 : Traefik et client k6", 12, 8,
                 [cible(f"histogram_quantile(0.95, sum by (le) (rate({dur}[$__rate_interval])))", "Traefik (serveur)"),
                  cible(f"histogram_quantile(0.95, sum(rate(k6_http_req_duration_seconds{{{K6_SANS_VARIABLE}}}"
                        "[$__rate_interval])))", "k6 (client)", "B")],
                 "s", min_=0, description="Ligne rouge : objectif des tests de charge (p95 < 800 ms).")
    _ligne_seuil(p, SLO_P95)

    t.ligne("Détection d'anomalies (référence dynamique)")
    t.courbe("Trafic et sa normale (moyenne ± 3 écarts-types)", 12, 8,
             [cible("traefik:requetes:rate5m", "Trafic (5 min)"),
              cible("traefik:requetes:moyenne1h + 3 * clamp_min(traefik:requetes:ecart_type1h, 0.1)",
                    "Normale + 3σ", "B"),
              cible("clamp_min(traefik:requetes:moyenne1h - 3 * clamp_min(traefik:requetes:ecart_type1h, 0.1), 0)",
                    "Normale − 3σ", "C"),
              cible("traefik:requetes:rate5m_meme_heure", "Même heure (hier / semaine passée)", "D")],
             "reqps", min_=0,
             surcharges=[_couleur("Trafic (5 min)", "blue"), _couleur("Normale + 3σ", "orange"),
                         _couleur("Normale − 3σ", "orange"), _couleur("Même heure (hier / semaine passée)", "purple")],
             description="Référence : l'heure qui précède les 15 dernières minutes. Hors de la bande pendant "
                         "5 min (et à plus de 0,5 req/s) : alerte TraficAnormal. Trois fois plus ou moins qu'à la "
                         "même heure : TraficInhabituelPourLHeure.")
    t.courbe("Scores z (écart à la normale, en écarts-types)", 12, 8,
             [cible("traefik:requetes:score_z1h", "Trafic"),
              cible("traefik:latence_p95:score_z1h", "Latence p95", "B"),
              cible("roundcube:connexions_echouees:score_z1h", "Connexions échouées", "C")],
             description="Au-delà de 3 (ligne rouge) : valeur hors des ~99,7 % habituels. Alertes TraficAnormal, "
                         "LatenceAnormale, ConnexionsEchoueesAnormales (avec garde-fous).")
    _ligne_seuil(t.panneaux[-1], 3)

    t.ligne("Livraison continue (agent de déploiement)")
    t.stat("Version en service", 6, 5,
           [cible('deploiement_info{job="deploiement-agent"}', "{{revision}}", instant=True)],
           couleur="none", texte="name", sans_valeur="Image locale (agent arrêté)",
           description="Commit de l'image déployée par l'agent (ghcr.io, signée). Les déploiements apparaissent "
                       "aussi en annotations violettes sur toutes les courbes (début → fin, résultat).")
    t.stat("Déploiements (période)", 10, 5,
           [cible('sum(increase(deploiement_total{resultat="succes"}[$__range])) or vector(0)', "Réussis", instant=True),
            cible('sum(increase(deploiement_total{resultat=~"retour_arriere|echec_retour_arriere"}[$__range])) '
                  'or vector(0)', "Retours arrière", "B", instant=True),
            cible('sum(increase(deploiement_total{resultat="signature_refusee"}[$__range])) or vector(0)',
                  "Signatures refusées", "C", instant=True)],
           decimales=0, couleur="value", texte="value_and_name", seuils_=((None, "green"),))
    t.panneaux[-1]["fieldConfig"]["overrides"] = [_couleur("Réussis", "green"), _couleur("Retours arrière", "orange"),
                                                  _couleur("Signatures refusées", "red")]
    t.stat("Dernière lecture du registre", 8, 5,
           [cible('time() - deploiement_verification_registre_timestamp_seconds{job="deploiement-agent"}', instant=True)],
           "s", decimales=0, seuils_=((None, "green"), (300, "orange"), (900, "red")), sans_valeur="Agent arrêté",
           description="L'agent lit l'étiquette « main » sur ghcr.io toutes les 60 s.")

    t.ligne("Logs d'accès (Traefik → Loki, liens vers Tempo)")
    t.journaux("Logs d'accès", 24, 12,
               '{service="traefik", log_type="access"} | json | line_format '
               '"{{.DownstreamStatus}}  {{.RequestMethod}} {{.RequestPath}}  {{ div .Duration 1000000 }} ms  client={{.ClientHost}}"',
               description="Cliquer sur une ligne puis sur « Voir la trace » pour ouvrir la trace Tempo correspondante.")
    return t


def _couleur(nom: str, couleur: str) -> dict:
    return {"matcher": {"id": "byName", "options": nom},
            "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": couleur}}]}


def _couleurs_connexions(panneau: dict) -> None:
    panneau["fieldConfig"]["overrides"] = [_couleur("Réussies", "green"), _couleur("Échouées", "red")]


# ------------------------------------------------------- Expérience utilisateur
SYN = 'parcours="synthetique"'
ETAPES_SYN = (("connexion", "Connexion"), ("boite", "Boîte de réception"), ("ouverture", "Ouverture d'un e-mail"),
              ("envoi", "Envoi d'un e-mail"))


def _noms_etapes() -> list[dict]:
    """Renomme les séries par étape (label etape -> libellé lisible), dans l'ordre du parcours."""
    return [{"matcher": {"id": "byName", "options": code},
             "properties": [{"id": "displayName", "value": f"{i + 1}. {nom}"}]}
            for i, (code, nom) in enumerate(ETAPES_SYN)]


def experience() -> Tableau:
    t = Tableau("dsw-experience", "Expérience utilisateur",
                "Parcours synthétique continu (une fois par minute : connexion, boîte de réception, ouverture "
                "d'un e-mail, envoi), Apdex et objectif de disponibilité (SLO 99 % sur 30 jours) avec son "
                "budget d'erreur (phase 10 bis).")
    t.ligne("Alertes")
    t.alertes_actives(h=5)

    t.ligne("Objectif de service : 99 % de parcours réussis sur 30 jours")
    t.stat("Disponibilité mesurée (SLI, 30 j)", 5, 5,
           [cible("100 * synthetique:parcours_succes:ratio_rate30d")], "percent", decimales=2,
           seuils_=((None, "red"), (99, "green")), sans_valeur=PAS_ENCORE,
           description="Part des parcours synthétiques complets réussis sur 30 jours glissants (depuis le début "
                       "des mesures si elles ont moins de 30 jours). Objectif : 99 %.")
    t.stat("Budget d'erreur restant (30 j)", 5, 5,
           [cible("100 * synthetique:budget_erreur:restant")], "percent", decimales=1,
           seuils_=((None, "red"), (0, "orange"), (25, "green")), sans_valeur=PAS_ENCORE,
           description="Budget = 1 % des parcours sur 30 jours (~432 parcours, ≈ 7 h 12 min d'échec). "
                       "100 % = intact ; 0 % = épuisé ; négatif = SLO non tenu.")
    t.stat("Consommation du budget (1 h)", 5, 5,
           [cible("synthetique:budget_erreur:taux_consommation1h")], "suffix: ×", decimales=1,
           seuils_=((None, "green"), (1, "yellow"), (6, "orange"), (14.4, "red")), sans_valeur=PAS_ENCORE,
           description="Taux d'échec rapporté au budget (1 %). 1 = le budget dure exactement 30 jours ; "
                       "14,4 = 2 % du budget en une heure (alerte critique) ; 6 sur 6 h = alerte warning.")
    t.stat("Parcours (période)", 9, 5,
           [cible(f'sum(increase(k6_synthetique_parcours_total{{{SYN}, resultat="succes"}}[$__range])) or vector(0)',
                  "Réussis", instant=True),
            cible(f'sum(increase(k6_synthetique_parcours_total{{{SYN}, resultat="echec"}}[$__range])) or vector(0)',
                  "Échoués", "B", instant=True)],
           decimales=0, couleur="value", texte="value_and_name", seuils_=((None, "green"),))
    _couleurs_parcours(t.panneaux[-1])
    t.courbe("Budget d'erreur restant", 12, 8,
             [cible("100 * synthetique:budget_erreur:restant", "Budget restant (30 j)")], "percent",
             description="Chaque parcours échoué consomme ~0,23 % du budget mensuel (1 / 432).")
    p = t.courbe("Taux de consommation du budget", 12, 8,
                 [cible("synthetique:budget_erreur:taux_consommation1h", "Sur 1 h"),
                  cible("synthetique:budget_erreur:taux_consommation6h", "Sur 6 h", "B"),
                  cible("synthetique:budget_erreur:taux_consommation5m", "Sur 5 min", "C")],
                 "suffix: ×", min_=0, description="Ligne rouge : 14,4 (alerte critique BudgetErreurConsommationRapide, "
                                         "sur 1 h ET 5 min). Alerte warning : 6 sur 6 h ET 30 min.")
    _ligne_seuil(p, 14.4)

    t.ligne("Apdex (seuil T = 0,5 s par étape)")
    apdex_seuils = ((None, "red"), (0.5, "orange"), (0.7, "yellow"), (0.85, "green"), (0.94, "dark-green"))
    apdex_texte = [{"type": "range", "options": {"from": 0.94, "to": 1, "result": {"text": "Excellent"}}}]
    t.stat("Apdex (1 h)", 5, 7, [cible("synthetique:apdex:ratio_rate1h")], decimales=2, seuils_=apdex_seuils,
           sans_valeur=PAS_ENCORE, sparkline=True,
           description="(satisfaits + tolérés / 2) / total. Satisfait : étape ≤ 0,5 s ; toléré : ≤ 2 s ; "
                       "frustré : > 2 s ou échec. ≥ 0,94 excellent, ≥ 0,85 bon, ≥ 0,70 passable (alerte en "
                       "dessous, sur 30 min), < 0,50 inacceptable.")
    p = t.jauge_barres("Apdex par étape (1 h)", 7, 7,
                       [cible("synthetique:apdex_par_etape:ratio_rate1h", "{{etape}}")], seuils_=apdex_seuils,
                       max_=1, sans_valeur=PAS_ENCORE)
    p["fieldConfig"]["overrides"] = _noms_etapes()
    p = t.courbe("Apdex dans le temps", 12, 7,
                 [cible("synthetique:apdex:ratio_rate1h", "Apdex 1 h"),
                  cible("synthetique:apdex:ratio_rate30m", "Apdex 30 min", "B")],
                 min_=0, max_=1, description="Ligne orange : 0,70 (alerte ApdexDegrade sur 30 min).")
    _ligne_seuil(p, 0.7, "orange")

    t.ligne("Durée de chaque étape du parcours")
    for code, nom in ETAPES_SYN:
        t.stat(nom, 6, 4,
               [cible(f'k6_synthetique_derniere_duree_secondes{{{SYN}, etape="{code}"}}')], "s", decimales=2,
               seuils_=((None, "green"), (0.5, "yellow"), (2, "red")), sans_valeur=PAS_ENCORE, sparkline=True,
               description="Durée de l'étape au dernier parcours (somme des requêtes HTTP de l'étape, sans temps "
                           "de réflexion). Vert ≤ T (0,5 s), jaune ≤ 4 T, rouge au-delà.")
    p = t.courbe("Durée par étape (dernier parcours, empilée = durée totale)", 12, 9,
                 [cible(f"k6_synthetique_derniere_duree_secondes{{{SYN}}}", "{{etape}}")], "s", empile=True, min_=0)
    p["fieldConfig"]["overrides"] = _noms_etapes()
    p = t.courbe("Durée par étape, p95 sur 15 min", 12, 9,
                 [cible(f"histogram_quantile(0.95, sum by (etape) "
                        f"(rate(k6_synthetique_etape_duree_seconds{{{SYN}}}[15m])))", "{{etape}}")], "s", min_=0,
                 description="Histogramme natif k6 (15 parcours par fenêtre).")
    p["fieldConfig"]["overrides"] = _noms_etapes()
    p = t.chronologie("Réussite de chaque étape (par minute)", 24, 6,
                      [cible(f'1 - clamp_max(sum by (etape) (increase(k6_synthetique_etape_total'
                             f'{{{SYN}, resultat="echec"}}[90s])), 1)', "{{etape}}")],
                      correspondances=[{"type": "value", "options": {"0": {"text": "Échec", "color": "red"},
                                                                     "1": {"text": "OK", "color": "green"}}}],
                      seuils_=((None, "red"), (1, "green")))
    p["fieldConfig"]["overrides"] = _noms_etapes()

    t.ligne("Journaux du parcours synthétique")
    t.journaux("Avertissements et erreurs de k6", 24, 7, '{service="parcours-synthetique"}',
               description="Le parcours ne journalise que ses erreurs (k6 --quiet).")
    return t


def _couleurs_parcours(panneau: dict) -> None:
    panneau["fieldConfig"]["overrides"] = [_couleur("Réussis", "green"), _couleur("Échoués", "red")]


# ------------------------------------------------------------------ Sécurité
def securite() -> Tableau:
    t = Tableau("dsw-securite", "Sécurité",
                "Vulnérabilités détectées par la chaîne CI/CD (phases 6 à 9) et signaux d'attaque observés "
                "en production (connexions échouées, requêtes rejetées).")
    echecs = '{service="roundcube", event="login", result="failure"}'

    t.ligne("Alertes")
    t.alertes_actives()
    t.ligne("Vulnérabilités actives (DefectDojo)")
    t.texte("À propos", 24, 3,
            "Rapports Gitleaks, Semgrep, Trivy et ZAP de la dernière exécution importée (par défaut, la dernière sur "
            "**main**), importés dans "
            "[DefectDojo](http://127.0.0.1:8081) par `scripts/sync_defectdojo.py` (un engagement par pipeline, "
            "un test par outil) puis exportés par `security-exporter`. **Actives** = ni doublon, ni corrigée, "
            "ni couverte par une exception de `security/exceptions.yml` (acceptation de risque).")
    for nom, sev, couleur in (("Critiques", "critical", "dark-red"), ("Élevées", "high", "red"),
                              ("Moyennes", "medium", "orange"), ("Faibles", "low", "yellow")):
        t.stat(f"Vulnérabilités {nom.lower()}", 6, 4,
               [cible(f'sum(security_findings{{severity="{sev}"}})')],
               # base transparente : « pas de données » reste neutre (ni vert ni rouge)
               seuils_=((None, "transparent"), (0, "green"), (1, couleur)), sans_valeur=PAS_ENCORE,
               decimales=0, description="Vulnérabilités actives dans DefectDojo, tous outils confondus.")
    t.jauge_barres("Vulnérabilités actives par outil (hors Info)", 12, 8,
                   [cible('sort_desc(sum by (tool) (security_findings{severity!="info"}))', "{{tool}}", instant=True)],
                   seuils_=((None, "green"), (1, "orange")), sans_valeur=PAS_ENCORE,
                   description="Gitleaks (secrets), Semgrep (code), Trivy fs (dépendances), Trivy image, ZAP (DAST).")
    t.courbe("Évolution par sévérité", 12, 8,
             [cible(f'sum(security_findings{{severity="{sev}"}})', nom, ref=ref)
              for sev, nom, ref in (("critical", "Critiques", "A"), ("high", "Élevées", "B"),
                                    ("medium", "Moyennes", "C"), ("low", "Faibles", "D"))],
             "short", empile=True, min_=0,
             surcharges=[_couleur("Critiques", "dark-red"), _couleur("Élevées", "red"),
                         _couleur("Moyennes", "orange"), _couleur("Faibles", "yellow")],
             description="Une marche = un import (sync_defectdojo.py) : nouvelle vulnérabilité, correction "
                         "(clôturée par le réimport) ou exception ajoutée / expirée.")
    t.jauge_barres("Couvertes par une exception, par outil", 12, 6,
                   [cible("sort_desc(sum by (tool) (security_findings_risk_accepted) > 0)", "{{tool}}", instant=True)],
                   seuils_=((None, "purple"),), sans_valeur="Aucune",
                   description="Acceptations de risque DefectDojo créées à partir de security/exceptions.yml.")
    t.stat("Dernier import dans DefectDojo", 6, 6,
           [cible("max(security_defectdojo_last_import_timestamp_seconds) * 1000")], "dateTimeFromNow",
           couleur="value", seuils_=((None, "blue"),), sans_valeur=PAS_ENCORE,
           description="Import automatique par le conteneur defectdojo-sync (phase 10 bis) dès qu'une exécution "
                       "de security.yml ou deploy-dast.yml se termine sur main (vérification toutes les 5 min).")
    t.stat("Synchronisation automatique", 6, 6,
           [cible('time() - defectdojo_sync_verification_timestamp_seconds{job="defectdojo-sync"}', instant=True)],
           "s", decimales=0, seuils_=((None, "green"), (900, "orange"), (1800, "red")), sans_valeur="Arrêtée",
           description="Temps écoulé depuis la dernière vérification de GitHub par defectdojo-sync (toutes les "
                       "300 s). Au-delà de 30 min : alerte SynchronisationDefectDojoEnRetard.")

    t.ligne("Exceptions de sécurité (security/exceptions.yml)")
    t.stat("Exceptions actives", 6, 8, [cible("security_exceptions_active")],
           seuils_=((None, "blue"),), sans_valeur=PAS_ENCORE, decimales=0,
           description="Exceptions non expirées : chacune a une justification, un responsable et une date de fin.")
    t.stat("Prochaine expiration", 6, 8,
           [cible("security_exceptions_next_expiry_timestamp_seconds - time()")], "dtdurations",
           seuils_=((None, "red"), (7 * 86400, "orange"), (30 * 86400, "green")), sans_valeur=PAS_ENCORE,
           description="Alerte ExceptionSecuriteExpireBientot sous 7 jours : à l'échéance, la security gate "
                       "bloque de nouveau.")
    t.jauge_barres("Temps restant par exception", 12, 8,
                   [cible("sort(security_exception_expiry_timestamp_seconds - time())", "{{reference}}",
                          instant=True)], "dtdurations",
                   seuils_=((None, "red"), (7 * 86400, "orange"), (30 * 86400, "green")), sans_valeur=PAS_ENCORE,
                   max_=200 * 86400)

    t.ligne("Pipelines GitHub Actions (dernière exécution terminée sur main)")
    t.stat("Statut", 8, 5,
           [cible("security_pipeline_status", "{{workflow}}")],
           correspondances=[{"type": "value", "options": {"0": {"text": "Échec (bloquée)", "color": "red"},
                                                          "1": {"text": "Succès", "color": "green"}}}],
           seuils_=((None, "transparent"),), sans_valeur=PAS_ENCORE, texte="value_and_name",
           description="API GitHub publique (sans jeton) : security.yml (SAST, SCA, secrets, image, gate) et "
                       "deploy-dast.yml (ZAP, gate DAST).")
    t.stat("Dernière exécution", 8, 5,
           [cible("security_pipeline_last_run_timestamp_seconds * 1000", "{{workflow}}")], "dateTimeFromNow",
           couleur="value", seuils_=((None, "blue"),), sans_valeur=PAS_ENCORE, texte="value_and_name")
    t.stat("Durée", 8, 5,
           [cible("security_pipeline_duration_seconds", "{{workflow}}")], "s",
           couleur="value", seuils_=((None, "blue"),), sans_valeur=PAS_ENCORE, texte="value_and_name")
    t.chronologie("Statut dans le temps", 16, 5,
                  [cible("security_pipeline_status", "{{workflow}}")],
                  correspondances=[{"type": "value", "options": {"0": {"text": "Échec", "color": "red"},
                                                                 "1": {"text": "Succès", "color": "green"}}}])
    t.stat("Sources des métriques de sécurité", 8, 5,
           [cible("security_exporter_source_up", "{{source}}")],
           correspondances=[{"type": "value", "options": {"0": {"text": "En échec", "color": "red"},
                                                          "1": {"text": "OK", "color": "green"}}}],
           seuils_=((None, "transparent"),), sans_valeur="security-exporter arrêté", texte="value_and_name",
           description="DefectDojo, exceptions.yml et API GitHub. Alerte SourceSecuriteInjoignable après 15 min.")

    t.ligne("Authentification au webmail")
    t.stat("Connexions échouées (période)", 6, 7,
           [cible(f"sum(count_over_time({echecs} [$__range]))", ds=LOKI, instant=True)],
           seuils_=((None, "green"), (1, "orange"), (10, "red")), ds=LOKI, decimales=0, sans_valeur="0")
    t.stat("Adresses IP distinctes en échec", 6, 7,
           [cible(f"count(sum by (client_ip) (count_over_time({echecs} [$__range])))", ds=LOKI, instant=True)],
           seuils_=((None, "green"), (1, "orange"), (5, "red")), ds=LOKI, decimales=0, sans_valeur="0")
    t.jauge_barres("Connexions échouées par adresse IP", 12, 7,
                   [cible(f"sort_desc(sum by (client_ip) (count_over_time({echecs} [$__range])))", "{{client_ip}}",
                          ds=LOKI, instant=True)],
                   seuils_=((None, "orange"), (10, "red")), ds=LOKI, par_ligne=True, sans_valeur="Aucun échec sur la période",
                   description="IP réelle du client (en-tête X-Forwarded-For posé par Traefik).")
    t.courbe("Connexions échouées dans le temps", 12, 8,
             [cible(f"sum by (client_ip) (count_over_time({echecs} [$__interval]))", "{{client_ip}}", ds=LOKI)],
             "short", barres=True, empile=True, min_=0, ds=LOKI, intervalle="1m")
    t.jauge_barres("Comptes visés par les échecs", 12, 8,
                   [cible(f"sort_desc(sum by (user) (count_over_time({echecs} [$__range])))", "{{user}}",
                          ds=LOKI, instant=True)],
                   seuils_=((None, "orange"), (10, "red")), ds=LOKI, par_ligne=True, sans_valeur="Aucun échec sur la période")
    p = t.courbe("Connexions échouées sur 5 min glissantes, par IP (seuil d'alerte : 10)", 24, 7,
                 [cible("roundcube:connexions_echouees_5m:par_ip", "{{client_ip}}")], "short", min_=0,
                 description="Série calculée par le ruler de Loki et écrite dans Prometheus ; "
                             "l'alerte ForceBruteConnexion se déclenche au-delà de 10.")
    p["fieldConfig"]["defaults"]["custom"]["thresholdsStyle"] = {"mode": "line+area"}
    p["fieldConfig"]["defaults"]["thresholds"] = seuils((None, "transparent"), (10, "red"))
    t.journaux("Détail des connexions échouées", 24, 8, echecs)

    t.ligne("Requêtes rejetées (Traefik)")
    acces_4xx = '{service="traefik", log_type="access", status=~"4.."}'
    t.jauge_barres("Réponses 4xx par adresse IP", 12, 8,
                   [cible(f"sort_desc(sum by (ClientHost) (count_over_time({acces_4xx} | json ClientHost [$__range])))",
                          "{{ClientHost}}", ds=LOKI, instant=True)],
                   seuils_=((None, "orange"), (50, "red")), ds=LOKI, par_ligne=True, sans_valeur="Aucune réponse 4xx")
    t.courbe("Réponses 401 / 403 / 404", 12, 8,
             [cible(f'sum by (code) (rate(traefik_service_requests_total{{{TRAEFIK}, code=~"401|403|404"}}[$__rate_interval]))',
                    "{{code}}")],
             "reqps", min_=0, surcharges=[_couleur("401", "red"), _couleur("403", "purple"), _couleur("404", "orange")])
    return t


# ------------------------------------------------------------ Tests de charge
# Métriques k6 reçues par remote write (phase 10, load-tests/k6/scenario.js) :
#   k6_vus, k6_http_reqs_total{name, status, expected_response}, k6_iterations_total,
#   k6_http_req_duration_seconds (histogramme natif), k6_webmail_echecs_fonctionnels_total{etape},
#   k6_webmail_emails_envoyes_total ; toutes portent le label testid (PROFIL-AAAAMMJJ-HHMMSS).
K6 = 'testid=~"$testid"'
K6_SANS_VARIABLE = 'testid!=""'
PARCOURS = "roundcube|db|traefik|mailserver"
NOMS_PARCOURS = {"roundcube": "Roundcube", "db": "PostgreSQL", "traefik": "Traefik", "mailserver": "GreenMail"}
SLO_P95 = 0.8


def _axe_droit(nom: str, unite: str = "short", couleur: str = "purple") -> dict:
    """Série affichée sur un axe à droite, en pointillés (ex. nombre de VU sur une courbe de CPU)."""
    return {"matcher": {"id": "byName", "options": nom},
            "properties": [{"id": "custom.axisPlacement", "value": "right"}, {"id": "unit", "value": unite},
                           {"id": "custom.fillOpacity", "value": 0},
                           {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
                           {"id": "custom.axisLabel", "value": nom},
                           {"id": "color", "value": {"mode": "fixed", "fixedColor": couleur}}]}


def _ligne_seuil(p: dict, valeur: float, couleur: str = "red") -> None:
    p["fieldConfig"]["defaults"]["custom"]["thresholdsStyle"] = {"mode": "line"}
    p["fieldConfig"]["defaults"]["thresholds"] = seuils((None, "transparent"), (valeur, couleur))


def _vus(sel: str = K6) -> dict:
    return cible(f"sum(k6_vus{{{sel}}})", "VU k6", "Z")


def _renommer_services() -> list[dict]:
    return [{"id": "renameByRegex", "options": {"regex": f"^{k}$", "renamePattern": v}}
            for k, v in NOMS_PARCOURS.items()]


def panneaux_ressources_charge(t: Tableau, sel_k6: str) -> None:
    """CPU et mémoire des conteneurs du parcours web, avec le nombre de VU k6 en surimpression."""
    sel = f'{SVC}=~"{PARCOURS}"'
    p = t.courbe("CPU des conteneurs du parcours web (+ VU k6)", 12, 12,
                 [cible(f"sum by ({SVC}) (rate(container_cpu_usage_seconds_total{{{sel}}}[$__rate_interval])) * 100",
                        f"{{{{{SVC}}}}}"), _vus(sel_k6)],
                 "percent", min_=0, surcharges=[_axe_droit("VU k6")],
                 description="100 % = un cœur. L'alerte CpuConteneurEleve se déclenche au-delà de 80 % pendant 2 min.")
    p["transformations"] = _renommer_services()
    p = t.courbe("Mémoire en % de la limite (+ VU k6)", 12, 12,
                 [cible(f"100 * sum by ({SVC}) (container_memory_working_set_bytes{{{sel}}}) "
                        f"/ max by ({SVC}) (container_spec_memory_limit_bytes{{{sel}}} > 0)", f"{{{{{SVC}}}}}"),
                  _vus(sel_k6)],
                 "percent", min_=0, max_=100, surcharges=[_axe_droit("VU k6")],
                 description="Working set / mem_limit. L'alerte MemoireConteneurElevee se déclenche au-delà de 85 %.")
    p["transformations"] = _renommer_services()
    # Phase 10 : JVM de GreenMail (agent JMX exporter), le goulot mesuré par les stress.
    t.courbe("GreenMail : tas Java (+ VU k6)", 12, 9,
             [cible('sum(jvm_memory_used_bytes{job="greenmail-jvm", area="heap"})', "Tas utilisé"),
              cible('sum(jvm_memory_max_bytes{job="greenmail-jvm", area="heap"})', "Tas maximal (-Xmx)", "B"),
              _vus(sel_k6)],
             "bytes", min_=0, surcharges=[_axe_droit("VU k6")],
             description="Mesuré dans la JVM (JMX exporter), contrairement à la mémoire du conteneur : avec -Xms = -Xmx, "
                         "le tas est réservé d'avance et cAdvisor le voit toujours plein.")
    t.courbe("GreenMail : temps passé en ramasse-miettes (+ VU k6)", 12, 9,
             [cible('100 * sum by (gc) (rate(jvm_gc_collection_seconds_sum{job="greenmail-jvm"}[$__rate_interval]))',
                    "{{gc}}"), _vus(sel_k6)],
             "percent", min_=0, surcharges=[_axe_droit("VU k6")],
             description="Part du temps (100 % = une seconde de ramasse-miettes par seconde ; plusieurs threads G1 "
                         "peuvent dépasser 100 %). Une hausse continue annonce l'OutOfMemoryError.")


def tests_de_charge() -> Tableau:
    t = Tableau("dsw-k6", "Tests de charge k6",
                "Tests de charge k6 (load-tests/k6/scenario.js) : charge injectée, temps de réponse vus par le "
                "client, erreurs, et effet sur Traefik, Roundcube, PostgreSQL et GreenMail.")
    t.variables.append({
        "type": "query", "name": "testid", "label": "Exécution (profil-date)", "datasource": PROM,
        "query": {"query": "label_values(k6_vus, testid)", "refId": "variable"},
        "definition": "label_values(k6_vus, testid)", "refresh": 2, "multi": True, "includeAll": True,
        "sort": 2, "current": {"selected": True, "text": ["Tout"], "value": ["$__all"]},
    })
    req = f"k6_http_reqs_total{{{K6}}}"
    hist = f"k6_http_req_duration_seconds{{{K6}}}"
    t.ligne("Alertes")
    t.alertes_actives(h=5)
    t.texte("À propos", 24, 3,
            "Lancement : `python scripts/test_charge.py smoke|charge|stress|pic` (conteneur `grafana/k6`, "
            "métriques envoyées à Prometheus par remote write). Parcours d'un utilisateur virtuel : page de "
            "connexion, connexion, liste de la boîte, lecture, rédaction et envoi d'un e-mail, déconnexion. "
            "**Objectifs** : p95 < 800 ms, erreurs < 1 %. Choisir l'exécution dans la liste en haut, puis "
            "régler la période sur la durée du test.")

    t.ligne("Vue d'ensemble (période affichée)")
    t.stat("VU max", 4, 5, [cible(f"max(max_over_time(k6_vus{{{K6}}}[$__range]))", instant=True)],
           couleur="value", seuils_=((None, "purple"),), sans_valeur="Aucun test", decimales=0)
    t.stat("Requêtes / s (max sur 1 min)", 4, 5,
           [cible(f"max_over_time(sum(rate({req}[1m]))[$__range:15s])", instant=True)], "reqps",
           couleur="value", seuils_=((None, "blue"),), sans_valeur="Aucun test", decimales=1)
    t.stat("Latence p95 (période)", 4, 5,
           [cible(f"histogram_quantile(0.95, sum(increase({hist}[$__range])))", instant=True)], "s",
           seuils_=((None, "green"), (SLO_P95 * 0.75, "orange"), (SLO_P95, "red")), sans_valeur="Aucun test",
           description="Objectif : p95 < 800 ms (seuil k6 http_req_duration).")
    t.stat("Erreurs HTTP (période)", 4, 5,
           [cible(f'(sum(increase(k6_http_reqs_total{{{K6}, expected_response="false"}}[$__range])) or vector(0)) '
                  f"/ sum(increase({req}[$__range]))", instant=True)], "percentunit",
           seuils_=((None, "green"), (0.005, "orange"), (0.01, "red")), decimales=2, sans_valeur="Aucun test",
           description="Statut HTTP ≥ 400 ou absence de réponse (délai dépassé, connexion refusée). Objectif < 1 %.")
    t.stat("Échecs fonctionnels (période)", 4, 5,
           [cible(f"sum(increase(k6_webmail_echecs_fonctionnels_total{{{K6}}}[$__range])) or vector(0)",
                  instant=True)],
           seuils_=((None, "green"), (1, "red")), decimales=0, sans_valeur="Aucun test",
           description="Checks k6 en échec : page attendue absente, envoi refusé, jeton introuvable…")
    t.stat("E-mails envoyés (période)", 4, 5,
           [cible(f"sum(increase(k6_webmail_emails_envoyes_total{{{K6}}}[$__range])) or vector(0)", instant=True)],
           couleur="value", seuils_=((None, "blue"),), decimales=0, sans_valeur="Aucun test")

    t.ligne("Charge injectée et réponse")
    t.courbe("Utilisateurs virtuels et débit", 12, 9,
             [cible(f"sum(rate({req}[$__rate_interval]))", "Requêtes / s"),
              cible(f"sum(rate(k6_webmail_emails_envoyes_total{{{K6}}}[$__rate_interval]))",
                    "Parcours réussis / s", "B"),
              _vus()],
             "reqps", min_=0, surcharges=[_axe_droit("VU k6"), _couleur("Requêtes / s", "blue"),
                                          _couleur("Parcours réussis / s", "green")],
             description="Parcours réussis = e-mail envoyé (parcours complet). Sous forte charge, le débit de "
                         "requêtes peut monter alors que les parcours réussis s'effondrent : ce sont des échecs rapides.")
    p = t.courbe("Temps de réponse côté client (k6)", 12, 9,
                 [cible(f"histogram_quantile({q}, sum(rate({hist}[$__rate_interval])))", f"p{int(q * 100)}", ref)
                  for q, ref in ((0.5, "A"), (0.95, "B"), (0.99, "C"))],
                 "s", min_=0, description="Histogramme natif k6. Ligne rouge : objectif p95 = 800 ms.")
    _ligne_seuil(p, SLO_P95)
    t.courbe("Erreurs HTTP (%)", 12, 8,
             [cible(f'100 * (sum(rate(k6_http_reqs_total{{{K6}, expected_response="false"}}[$__rate_interval])) '
                    f"or vector(0)) / sum(rate({req}[$__rate_interval]))", "Erreurs HTTP")],
             "percent", min_=0, surcharges=[_couleur("Erreurs HTTP", "red")])
    t.courbe("Échecs fonctionnels par étape", 12, 8,
             [cible(f"sum by (etape) (increase(k6_webmail_echecs_fonctionnels_total{{{K6}}}[$__interval]))",
                    "{{etape}}")],
             "short", barres=True, empile=True, min_=0, intervalle="30s")

    t.ligne("Détail par étape du parcours")
    t.courbe("Latence p95 par étape", 12, 9,
             [cible(f"histogram_quantile(0.95, sum by (name) (rate({hist}[$__rate_interval])))", "{{name}}")],
             "s", min_=0, legende_droite=True)
    t.courbe("Requêtes / s par code de statut", 12, 9,
             [cible(f"sum by (status) (rate({req}[$__rate_interval]))", "{{status}}")],
             "reqps", empile=True, min_=0, legende_droite=True,
             surcharges=[_couleur("200", "green"), _couleur("302", "blue"), _couleur("0", "red"),
                         _couleur("500", "dark-red"), _couleur("502", "red"), _couleur("504", "orange")],
             description="Statut 0 = pas de réponse (délai de 60 s dépassé, connexion refusée).")
    t.jauge_barres("Latence p95 par étape (période)", 24, 8,
                   [cible(f"sort_desc(histogram_quantile(0.95, sum by (name) (increase({hist}[$__range]))))",
                          "{{name}}", instant=True)],
                   "s", seuils_=((None, "green"), (SLO_P95 * 0.75, "orange"), (SLO_P95, "red")),
                   sans_valeur="Aucun test")

    t.ligne("Effet sur la plateforme")
    p = t.courbe("Latence p95 : client (k6) et serveur (Traefik)", 12, 9,
                 [cible(f"histogram_quantile(0.95, sum(rate({hist}[$__rate_interval])))", "k6 (client)"),
                  cible(f"histogram_quantile(0.95, sum by (le) (rate(traefik_service_request_duration_seconds_bucket"
                        f"{{{TRAEFIK}}}[$__rate_interval])))", "Traefik (serveur)", "B"), _vus()],
                 "s", min_=0, surcharges=[_axe_droit("VU k6")],
                 description="Un écart entre les deux courbes viendrait du réseau ou du client k6 lui-même. "
                             "Traefik inclut les sondes blackbox ; ses seuils d'histogramme sont plus grossiers.")
    _ligne_seuil(p, SLO_P95)
    t.courbe("Processus dans le conteneur Roundcube (+ VU k6)", 12, 9,
             [cible('sum(container_processes{container_label_com_docker_compose_service="roundcube"})',
                    "Processus Apache/PHP"), _vus()],
             "short", min_=0, surcharges=[_axe_droit("VU k6")],
             description="Apache prefork : un processus par requête en cours (MaxRequestWorkers = 80 depuis "
                         "l'optimisation de la phase 10, 150 avant).")
    panneaux_ressources_charge(t, K6)
    return t


def main() -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    for tableau, fichier in ((infrastructure(), "infrastructure.json"), (application(), "application.json"),
                             (securite(), "securite.json"), (tests_de_charge(), "tests-de-charge.json"),
                             (experience(), "experience-utilisateur.json")):
        chemin = SORTIE / fichier
        chemin.write_text(json.dumps(tableau.json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                          newline="\n")
        print(f"{chemin.relative_to(SORTIE.parent.parent.parent)} : {len(tableau.panneaux)} panneaux")


if __name__ == "__main__":
    main()
