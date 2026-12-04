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
            "annotations": {"list": []},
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
           description="HTTP : Traefik, Roundcube, Loki, Tempo. TCP : SMTP (3025), IMAP (3143), PostgreSQL (5432).",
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
           [cible(f'100 * sum(rate(traefik_service_requests_total{{{TRAEFIK}, code=~"5.."}}[$__rate_interval])) '
                  f"/ {total} or vector(0)")], "percent",
           seuils_=((None, "green"), (1, "orange"), (5, "red")), decimales=2, sparkline=True)
    t.stat("Erreurs 4xx", 4, 5,
           [cible(f'100 * sum(rate(traefik_service_requests_total{{{TRAEFIK}, code=~"4.."}}[$__rate_interval])) '
                  f"/ {total} or vector(0)")], "percent",
           seuils_=((None, "green"), (10, "orange"), (25, "red")), decimales=2, sparkline=True)
    t.stat("Disponibilité du webmail (période)", 4, 5,
           [cible('100 * avg(avg_over_time(probe_success{instance="http://traefik:80/"}[$__range]))', instant=True)],
           "percent", seuils_=((None, "red"), (99, "orange"), (99.9, "green")), decimales=2,
           description="Part des sondes HTTP réussies sur le parcours utilisateur (via Traefik) sur la période affichée.")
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
             [cible(f'sum by (classe) (label_replace(rate({req}[$__rate_interval]), "classe", "${{1}}xx", "code", "(.).."))',
                    "{{classe}}")],
             "reqps", empile=True, min_=0,
             surcharges=[_couleur("2xx", "green"), _couleur("3xx", "blue"), _couleur("4xx", "orange"),
                         _couleur("5xx", "red")],
             description="Inclut les sondes blackbox (une requête toutes les 15 s).")
    t.courbe("Latence (p50, p95, p99)", 12, 9,
             [cible(f"histogram_quantile(0.50, sum by (le) (rate({dur}[$__rate_interval])))", "p50"),
              cible(f"histogram_quantile(0.95, sum by (le) (rate({dur}[$__rate_interval])))", "p95", "B"),
              cible(f"histogram_quantile(0.99, sum by (le) (rate({dur}[$__rate_interval])))", "p99", "C")],
             "s", min_=0, description="Calculée à partir de l'histogramme Traefik (seuils de 50 ms à 10 s).")
    t.courbe("Taux d'erreurs 4xx / 5xx", 12, 8,
             [cible(f'100 * (sum(rate(traefik_service_requests_total{{{TRAEFIK}, code=~"4.."}}[$__rate_interval])) or vector(0)) / {total}',
                    "4xx"),
              cible(f'100 * (sum(rate(traefik_service_requests_total{{{TRAEFIK}, code=~"5.."}}[$__rate_interval])) or vector(0)) / {total}',
                    "5xx", "B")],
             "percent", min_=0, surcharges=[_couleur("4xx", "orange"), _couleur("5xx", "red")])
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
    t.stat("Dernier import dans DefectDojo", 12, 6,
           [cible("max(security_defectdojo_last_import_timestamp_seconds) * 1000")], "dateTimeFromNow",
           couleur="value", seuils_=((None, "blue"),), sans_valeur=PAS_ENCORE,
           description="python scripts/sync_defectdojo.py (après chaque exécution sur main).")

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


def main() -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    for tableau, fichier in ((infrastructure(), "infrastructure.json"), (application(), "application.json"),
                             (securite(), "securite.json")):
        chemin = SORTIE / fichier
        chemin.write_text(json.dumps(tableau.json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                          newline="\n")
        print(f"{chemin.relative_to(SORTIE.parent.parent.parent)} : {len(tableau.panneaux)} panneaux")


if __name__ == "__main__":
    main()
