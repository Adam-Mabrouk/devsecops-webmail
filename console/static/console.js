// Console DevSecOps (phase 13) : rendu des 7 étapes, flux en direct (SSE), navigation.
// Sécurité : toute donnée est insérée par textContent (jamais innerHTML) ; chaque POST porte
// le jeton anti-CSRF lu dans la page ; les liens externes s'ouvrent avec rel="noopener".
"use strict";

const JETON = document.querySelector('meta[name="jeton-csrf"]').content;
const OUVERTURE = Date.now();
const CLES = ["architecture", "analyse", "pipeline", "dast", "deploiement", "charge", "observee"];
const ETAPE_DE_TACHE = { analyse: "analyse", pipeline: "pipeline", "zap-prepare": "dast", "zap-local": "dast",
  k6: "charge", demo: "preparation" };
const ACTION_VERS_TACHE = { "analyse-vulnerable": "analyse", "analyse-corrigee": "analyse", "pipeline-complete": "pipeline",
  "zap-prepare": "zap-prepare", "zap-local": "zap-local", k6: "k6", preparer: "demo", "remise-a-zero": "demo" };
const PERIODES = { architecture: 10, analyse: 30, pipeline: 30, dast: 30, deploiement: 60, charge: 15, observee: 10, preparation: 20 };
const enCours = new Set();
let etapeCourante = 0;
let construction = {};

// ------------------------------------------------------------------ petits outils DOM
function el(tag, attrs, ...enfants) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k === "href") { n.href = v; n.target = "_blank"; n.rel = "noopener noreferrer"; }
    else n.setAttribute(k, v);
  }
  for (const e of enfants.flat()) if (e !== null && e !== undefined && e !== false) n.append(e instanceof Node ? e : document.createTextNode(String(e)));
  return n;
}
const remplacer = (id, ...enfants) => { const c = document.getElementById(id); if (c) c.replaceChildren(...enfants.flat().filter(Boolean)); };
const sev = (s) => el("span", { class: `sev sev-${String(s || "UNKNOWN").toUpperCase()}`, text: String(s || "UNKNOWN").toUpperCase() });
const pastille = (ok, texte) => el("span", { class: `pastille ${ok === null ? "inconnu" : ok ? "ok" : "ko"}`, text: texte });
const chiffre = (valeur, libelle, etat) => el("div", { class: `chiffre ${etat || ""}` },
  el("div", { class: "valeur", text: valeur ?? "—" }), el("div", { class: "libelle", text: libelle }));
const vide = (texte) => el("p", { class: "vide", text: texte });
const hhmm = (iso) => iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "?";
const jourHeure = (iso) => iso ? new Date(iso).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "?";
function duree(s) {
  if (s === null || s === undefined) return "—";
  s = Math.round(s);
  return s >= 60 ? `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`;
}
// Résultat obtenu avant l'ouverture de la console : « préparé à HH:MM », sinon « en direct ».
function horodatage(iso, texteDirect) {
  if (!iso) return null;
  const prepare = new Date(iso).getTime() < OUVERTURE;
  return el("span", { class: `horodatage ${prepare ? "prepare" : "direct"}`,
    text: prepare ? `préparé à ${hhmm(iso)} (${jourHeure(iso)})` : `${texteDirect || "en direct"} · ${hhmm(iso)}` });
}
function tableau(entetes, lignes) {
  return el("table", { class: "donnees" }, el("tr", {}, entetes.map((e) => el("th", { text: e }))),
    lignes.map((l) => el("tr", {}, l.map((c) => (c instanceof Node ? el("td", {}, c) : el("td", { text: c ?? "" }))))));
}

// ------------------------------------------------------------------ API
async function lire(etape) {
  const r = await fetch(`/api/etat/${etape}`, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
async function agir(action, bouton) {
  if (bouton && bouton.dataset.confirmer && !window.confirm(bouton.dataset.confirmer)) return;
  const r = await fetch(`/api/action/${encodeURIComponent(action)}`, { method: "POST", headers: { "X-Jeton-CSRF": JETON } });
  const corps = await r.json().catch(() => ({}));
  if (r.status === 409) { alert(corps.message || "Déjà en cours."); return; }
  if (!r.ok) { alert(`Action refusée (HTTP ${r.status})`); return; }
  const tache = ACTION_VERS_TACHE[action];
  enCours.add(tache);
  majBoutons();
  const journal = document.querySelector(`[data-journal="${ETAPE_DE_TACHE[tache]}"]`);
  if (journal) { journal.open = true; journal.querySelector("pre").textContent = ""; }
}
function majBoutons() {
  document.querySelectorAll("[data-action]").forEach((b) => {
    const t = ACTION_VERS_TACHE[b.dataset.action];
    b.disabled = enCours.has(t);
    if (!b.dataset.libelle) b.dataset.libelle = b.textContent;
    b.textContent = enCours.has(t) ? "En cours…" : b.dataset.libelle;
  });
}
function journalTaches(etape, taches) {
  const zone = document.querySelector(`[data-journal="${etape}"] pre`);
  for (const [nom, t] of Object.entries(taches || {})) {
    if (!t) continue;
    if (t.en_cours) enCours.add(nom); else enCours.delete(nom);
    if (zone && t.journal && t.journal.length && !zone.textContent) zone.textContent = t.journal.join("\n") + "\n";
  }
  majBoutons();
}

// ------------------------------------------------------------------ « Comment c'est construit »
function rendreConstruction() {
  document.querySelectorAll("[data-construit]").forEach((zone) => {
    const c = construction[zone.dataset.construit];
    if (!c) return;
    zone.replaceChildren(
      el("h3", { text: "Comment c'est construit" }),
      el("div", { class: "etiquettes" }, c.outils.map((o) => el("span", { class: "etiquette", text: o }))),
      el("ul", {}, c.fichiers.map((f) => el("li", {}, el("a", { href: f.url }, el("code", { text: f.chemin }))))),
      ...c.explication.map((p) => el("p", { text: p })));
  });
}

// ------------------------------------------------------------------ 1. architecture
const BLOCS = [
  ["cicd", "CI/CD sécurisée", "GitHub Actions : Gitleaks, Semgrep, Trivy, ZAP, security gate"],
  ["deploiement", "Déploiement continu", "Image signée (cosign) sur ghcr.io, agent pull + sondes"],
  ["application", "Application", "Traefik → Roundcube, PostgreSQL, GreenMail"],
  ["observabilite", "Observabilité", "Métriques, logs, traces, alertes"],
  ["securite", "Gestion des vulnérabilités", "DefectDojo + exporter → Prometheus"],
];
function rendreArchitecture(d) {
  const pipelineOk = Object.values(d.pipeline || {});
  const blocs = BLOCS.map(([cle, titre, role]) => {
    let services = d.services.filter((s) => s.bloc === cle);
    if (cle === "cicd") services = Object.entries(d.pipeline || {}).map(([wf, v]) => ({ nom: wf, ok: v === 1, detail: v === 1 ? "dernière exécution verte" : "dernière exécution rouge" }));
    const ok = services.length ? services.every((s) => s.ok) : null;
    return el("div", { class: `bloc ${ok === null ? "" : ok ? "ok" : "ko"}` },
      el("h3", { text: titre }), el("p", { class: "role", text: role }),
      services.length ? services.map((s) => el("div", { class: "service", title: s.detail || "" },
        el("span", { text: s.nom }), pastille(s.ok, s.ok ? "UP" : "DOWN"))) : vide("—"));
  });
  remplacer("r-architecture",
    el("div", { class: "chiffres" },
      chiffre(`${d.up}/${d.total}`, "services UP", d.up === d.total ? "ok" : "ko"),
      chiffre(`${d.cibles_up}/${d.cibles}`, "cibles Prometheus UP", d.cibles_up === d.cibles ? "ok" : "attention"),
      chiffre(pipelineOk.length ? `${pipelineOk.filter((v) => v === 1).length}/${pipelineOk.length}` : "—", "pipelines de main vertes",
        pipelineOk.every((v) => v === 1) ? "ok" : "ko")),
    el("div", { class: "schema" }, blocs),
    el("p", { class: "fleches", text: "Le code passe la gate → l'image signée est déployée → l'application est observée ; "
      + "les rapports de sécurité alimentent DefectDojo, puis Prometheus et Grafana." }),
    horodatage(d.date, "sondé"));
}

// ------------------------------------------------------------------ 2. analyses
function rendreAnalyse(d) {
  const r = d.resultat;
  if (!r) { remplacer("r-analyse", vide("Aucune analyse encore. Cliquer sur « Analyser la version vulnérable » (moins de 60 s).")); return; }
  const bloque = r.decision === "BLOQUÉ";
  const total = r.gate.total || {};
  const ddOk = r.defectdojo && !String(r.defectdojo[0] || "").startsWith("échec");
  remplacer("r-analyse",
    horodatage(r.date, `analyse ${r.variante === "vulnerable" ? "de la version vulnérable" : "de la version corrigée"}`),
    el("div", { class: `decision ${bloque ? "bloque" : "autorise"}` },
      el("span", { class: "mot", text: r.decision }),
      el("div", {}, el("div", { text: `Security gate (security/policy.yml + exceptions.yml) — plugin ${r.variante === "vulnerable" ? "vulnérable" : "corrigé"}` }),
        r.gate.raisons.length ? el("ul", {}, r.gate.raisons.map((t) => el("li", { text: t }))) : el("div", { text: "Aucune règle bloquante déclenchée." }))),
    el("div", { class: "chiffres" },
      chiffre(total.critical ?? 0, "CRITICAL", total.critical ? "ko" : "ok"),
      chiffre(total.high ?? 0, "HIGH", total.high > 3 ? "ko" : total.high ? "attention" : "ok"),
      chiffre(total.medium ?? 0, "MEDIUM", total.medium ? "attention" : "ok"),
      chiffre(duree(r.duree_scan), "durée des 3 analyses", r.duree_scan < 60 ? "ok" : "attention")),
    r.failles.length
      ? tableau(["Sévérité", "Outil", "Faille", "CWE", "Fichier:ligne"],
        r.failles.map((f) => [sev(f.severite), f.outil, el("span", { title: f.titre, text: f.regle }), f.cwe || "—", el("span", { class: "fichier", text: f.emplacement })]))
      : vide("Aucune faille bloquante."),
    el("div", { class: "deux-colonnes" },
      el("div", {}, el("div", { class: "bloc-titre", text: "Par outil" }),
        tableau(["Outil", "Durée", "CRITICAL", "HIGH"], (r.gate.outils || []).filter((o) => o.compteurs).map((o) =>
          [o.libelle, r.durees[o.outil] !== undefined ? `${r.durees[o.outil]} s` : "—", String(o.compteurs.critical), String(o.compteurs.high)]))),
      el("div", {}, el("div", { class: "bloc-titre", text: "Envoyé vers" }),
        el("ul", {},
          el("li", {}, "DefectDojo : ", pastille(r.defectdojo ? ddOk : null, r.defectdojo ? (ddOk ? "importé" : "échec") : "en cours…")),
          el("li", {}, "Prometheus / Grafana : ", pastille(r.prometheus ? true : null, r.prometheus ? `${r.prometheus.critical} CRITICAL vues` : "en attente de l'exporter"))),
        el("div", { class: "liens" },
          el("a", { href: `/rapports/${r.rapport}`, download: "" }, "Rapport HTML de l'analyse"),
          el("a", { href: "http://127.0.0.1:8081/finding/open" }, "DefectDojo"),
          el("a", { href: "http://127.0.0.1:3000/d/dsw-securite?from=now-30m&to=now&refresh=10s" }, "Grafana Sécurité")))));
}

// ------------------------------------------------------------------ 3. pipeline
function etatJob(c) {
  if (c === "SUCCESS") return pastille(true, "SUCCÈS");
  if (["FAILURE", "CANCELLED", "TIMED_OUT"].includes(c)) return pastille(false, "ÉCHEC");
  if (c === "SKIPPED" || c === "NEUTRAL") return pastille(null, "IGNORÉ");
  return el("span", { class: "pastille attente", text: "EN COURS" });
}
function cartePr(pr, titre) {
  if (!pr) return el("div", {}, el("div", { class: "bloc-titre", text: titre }), vide("Aucune PR trouvée (lancer la préparation)."));
  const fusion = pr.fusionnee ? pastille(true, `FUSIONNÉE ${jourHeure(pr.fusionnee)}`)
    : pr.fusion === "BLOCKED" ? pastille(false, "FUSION BLOQUÉE") : pastille(null, `${pr.etat} · ${pr.fusion || "?"}`);
  return el("div", {},
    el("div", { class: "bloc-titre", text: titre }),
    el("p", {}, el("a", { href: pr.url }, `PR #${pr.numero}`), " ", fusion, " ", horodatage(pr.creee, "ouverte")),
    el("p", { text: pr.titre }),
    pr.run_importe ? el("p", {}, "Run importé dans DefectDojo : ", el("a", { href: pr.run_importe.url }, `#${pr.run_importe.id}`),
      " ", pastille(pr.run_importe.conforme, pr.run_importe.conforme ? `commit ${String(pr.run_importe.sha).slice(0, 7)} = tête de la PR`
        : "run d'une autre PR")) : null,
    el("div", { class: "chiffres" }, chiffre(pr.rouges, "jobs en échec", pr.rouges ? "ko" : "ok"), chiffre(pr.verts, "jobs réussis", "ok")),
    tableau(["Job", "État", "Durée"], pr.jobs.filter((j) => j.conclusion !== "SKIPPED").map((j) =>
      [el("span", {}, el("a", { href: j.url }, j.nom), j.obligatoire ? el("span", { class: "etiquette obligatoire", text: "obligatoire" }) : null),
        etatJob(j.conclusion), duree(j.duree)])));
}
function rendrePipeline(d) {
  remplacer("r-pipeline",
    el("div", { class: "deux-colonnes" }, cartePr(d.vulnerable, d.vulnerable && d.vulnerable.source === "preparation"
      ? "PR vulnérable (préparation en cours)" : "PR vulnérable (dernière répétition, non préparée)"), cartePr(d.corrigee, "PR corrigée")),
    el("div", { class: "bloc-titre", text: "Dernières exécutions sur main" }),
    tableau(["Workflow", "Événement", "État", "Durée", "Commit", "Heure"], (d.runs_main || []).map((r) =>
      [el("a", { href: r.url }, r.workflowName), r.event, etatJob(r.status === "completed" ? String(r.conclusion || "").toUpperCase() : "EN_COURS"),
        duree(r.duree), String(r.headSha || "").slice(0, 7), jourHeure(r.createdAt)])),
    el("div", { class: "liens" }, el("a", { href: `https://github.com/${document.querySelector('meta[name="depot"]').content}/actions` }, "GitHub Actions")));
}

// ------------------------------------------------------------------ 4. DAST
function blocZap(z, titre, source) {
  if (!z) return el("div", {}, el("div", { class: "bloc-titre", text: titre }), vide(source === "prepare"
    ? "Pas encore récupéré : bouton « Récupérer le dernier scan de main »." : "Aucun scan local (optionnel)."));
  const m = z.meta || {};
  return el("div", {},
    el("div", { class: "bloc-titre", text: titre }),
    el("p", {}, horodatage(m.date, "scan terminé"), " ", m.url ? el("a", { href: m.url }, `exécution ${m.run_id} (commit ${m.commit})`) : m.source || ""),
    el("div", { class: `decision ${z.decision === "BLOQUÉ" ? "bloque" : "autorise"}` }, el("span", { class: "mot", text: z.decision }),
      el("div", { text: z.gate.raisons.length ? z.gate.raisons.join(" ; ") : "Gate DAST : aucune alerte High (seuil : 0)" })),
    el("div", { class: "chiffres" },
      chiffre(z.par_risque.High, "HIGH", z.par_risque.High ? "ko" : "ok"),
      chiffre(z.par_risque.Medium, "MEDIUM", z.par_risque.Medium ? "attention" : "ok"),
      chiffre(z.par_risque.Low, "LOW"), chiffre(z.par_risque.Informational, "INFO"),
      m.requetes_loki !== undefined && m.requetes_loki !== null ? chiffre(m.requetes_loki, "requêtes vues dans Loki") : null),
    tableau(["Risque", "Alerte ZAP", "CWE", "Instances"], z.alertes.filter((a) => a.risque !== "Informational").slice(0, 4)
      .map((a) => [sev(a.risque), a.nom, a.cwe || "—", String(a.instances)])),
    el("p", { class: "vide", text: `${z.nb_alertes} types d'alertes au total (dont ${z.par_risque.Informational} INFO) : détail dans le rapport HTML.` }),
    el("div", { class: "liens" }, z.html ? el("a", { href: `/rapports/zap/${source}`, download: "" }, "Rapport HTML ZAP") : null));
}
function rendreDast(d) {
  remplacer("r-dast",
    el("div", { class: "deux-colonnes" }, blocZap(d.prepare, "Dernier DAST de main (GitHub Actions)", "prepare"), blocZap(d.local, "ZAP baseline local", "local")),
    el("div", { class: "deux-colonnes" },
      el("div", {}, el("div", { class: "bloc-titre", text: "Corrections appliquées (Traefik, en-têtes de sécurité)" }),
        el("ul", { class: "liste-colonnes" }, d.corrections.map((c) => el("li", {}, el("code", { text: c }))))),
      el("div", {}, el("div", { class: "bloc-titre", text: "Risques acceptés pour ZAP (exceptions.yml)" }),
        d.exceptions_zap.length ? el("ul", {}, d.exceptions_zap.map((e) => el("li", {}, el("code", { text: e })))) : vide("aucun"))));
}

// ------------------------------------------------------------------ 5. déploiement
function rendreDeploiement(d) {
  if (!d.sha) { remplacer("r-deploiement", vide("Aucun déploiement trouvé dans le journal de l'agent."), el("pre", { text: (d.journal || []).join("\n") })); return; }
  remplacer("r-deploiement",
    horodatage(d.deploye, "déployé"),
    el("div", { class: "chiffres" },
      chiffre(d.sha, "version en production (commit)", "ok"),
      chiffre(d.signature ? "VALIDE" : "ABSENTE", "signature cosign vérifiée", d.signature ? "ok" : "ko"),
      chiffre(d.sondes, "sondes après déploiement", d.sondes_ok ? "ok" : "ko"),
      chiffre(duree(d.duree_push_prod), "push → production", "ok")),
    el("p", {}, "Identité de signature : ", el("code", { text: d.identite || "?" })),
    el("p", {}, "Image : ", el("code", { text: d.image || "?" })),
    d.etapes && d.etapes.length ? tableau(["Étape de la chaîne", "Résultat", "Durée"], d.etapes.map((e) =>
      [el("a", { href: e.url }, e.workflow), etatJob(String(e.conclusion || "").toUpperCase()), duree(e.duree)])
      .concat([["Agent : vérification, déploiement, sondes", pastille(d.sondes_ok, d.sondes_ok ? "SUCCÈS" : "ÉCHEC"), "—"]])) : null,
    el("div", { class: "bloc-titre", text: "Journal de l'agent" }), el("pre", { class: "extrait", text: (d.bloc || []).join("\n") }),
    el("div", { class: "liens" }, el("a", { href: d.url_commit }, `Commit ${d.sha} sur GitHub`),
      el("a", { href: "http://127.0.0.1:3000/d/dsw-application?from=now-24h&to=now" }, "Grafana Application (annotations de déploiement)")));
}

// ------------------------------------------------------------------ 6. charge
function rendreCharge(d) {
  const r = d.dernier || {};
  const v = d.direct || {};
  const enDirect = d.en_cours;
  const p95 = enDirect ? v.p95_ms : r.p95_ms;
  const err = enDirect ? v.erreurs_pct : r.erreurs_pct;
  const pics = r.pics || {};
  remplacer("r-charge",
    enDirect ? el("span", { class: "horodatage direct", text: `k6 en cours · ${v.vus ?? "…"} VU · ${v.req_s ?? "…"} req/s` })
      : r.fin ? horodatage(r.fin, "test terminé") : vide("Aucun test encore : « Lancer k6 (30 s, 20 VU) »."),
    el("div", { class: "chiffres" },
      chiffre(p95 !== undefined && p95 !== null ? `${Math.round(p95)} ms` : "—", "latence p95 (objectif < 800 ms)", p95 == null ? "" : p95 < 800 ? "ok" : "ko"),
      chiffre(err !== undefined && err !== null ? `${err} %` : "—", "erreurs HTTP (objectif < 1 %)", err == null ? "" : err < 1 ? "ok" : "ko"),
      chiffre(enDirect ? v.cpu_roundcube_pct != null ? `${Math.round(v.cpu_roundcube_pct)} %` : "—" : pics.cpu_roundcube_pct != null ? `${Math.round(pics.cpu_roundcube_pct)} %` : "—",
        enDirect ? "CPU Roundcube" : "CPU Roundcube (pic)"),
      chiffre(enDirect ? v.ram_vm_pct != null ? `${Math.round(v.ram_vm_pct)} %` : "—" : pics.ram_vm_pct != null ? `${Math.round(pics.ram_vm_pct)} %` : "—",
        enDirect ? "RAM VM Docker" : "RAM VM Docker (pic)", "")),
    !enDirect && r.requetes ? el("p", { text: `${r.requetes} requêtes, ${r.req_s} req/s, vérifications réussies ${r.checks_pct} % — seuils k6 ${r.seuils_ok ? "respectés" : "NON respectés"}.` }) : null,
    el("div", { class: "liens" },
      r.grafana ? el("a", { href: r.grafana }, "Grafana : tableau k6 sur la période du test") : null,
      r.rapport ? el("a", { href: `/rapports/${r.rapport}`, download: "" }, "Rapport HTML du test") : null,
      el("a", { href: "http://127.0.0.1:3000/d/dsw-infrastructure?from=now-15m&to=now&refresh=10s" }, "Grafana Infrastructure")));
}

// ------------------------------------------------------------------ 7. sécurité observée
function rendreObservee(d) {
  const sevs = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
  const somme = (s) => Object.values(d.findings[s] || {}).reduce((a, b) => a + b, 0);
  const outils = [...new Set(Object.values(d.findings).flatMap((o) => Object.keys(o)))].sort();
  const mail = d.email;
  remplacer("r-observee",
    el("div", { class: "chiffres" },
      sevs.map((s) => chiffre(somme(s), `${s} actives (DefectDojo)`, s === "CRITICAL" ? (somme(s) ? "ko" : "ok") : s === "HIGH" && somme(s) > 3 ? "ko" : "")),
      chiffre(d.acceptes, "risques acceptés"),
      chiffre(d.alertes.length, "alertes en cours", d.alertes.length ? "attention" : "ok")),
    el("div", { class: "deux-colonnes" },
      el("div", {}, el("div", { class: "bloc-titre", text: "Vulnérabilités actives par outil" }),
        tableau(["Outil"].concat(sevs), outils.map((o) => [o].concat(sevs.map((s) => String((d.findings[s] || {})[o] ?? 0)))))),
      el("div", {}, el("div", { class: "bloc-titre", text: "Alertes en cours (Alertmanager)" }),
        d.alertes.length ? tableau(["Sévérité", "Alerte", "Depuis"], d.alertes.map((a) => [sev(a.severite), el("span", { title: a.resume, text: a.nom }), hhmm(a.debut)]))
          : vide("Aucune alerte en cours."),
        el("div", { class: "bloc-titre", text: "Dernier e-mail d'alerte (alertes@webmail.local)" }),
        mail && mail.sujet ? el("p", {}, el("strong", { text: mail.sujet }), el("br"), `reçu le ${jourHeure(mail.date)} — ${mail.nombre} e-mail(s) dans la boîte`)
          : vide(mail ? "Boîte vide." : "Boîte injoignable (GreenMail)."))),
    el("div", { class: "liens" },
      el("a", { href: d.liens.defectdojo }, "DefectDojo"), el("a", { href: d.liens.alertmanager }, "Alertmanager"),
      el("a", { href: d.liens.prometheus }, "Prometheus → Alerts"), el("a", { href: d.liens.grafana }, "Grafana Sécurité"),
      el("a", { href: d.liens.webmail }, "Roundcube (boîte alertes@)")),
    horodatage(d.date, "lu"));
}

// ------------------------------------------------------------------ préparation
function rendrePreparation(d) {
  remplacer("r-preparation",
    el("div", { class: `decision ${d.pret ? "autorise" : "bloque"}` }, el("span", { class: "mot", text: d.pret ? "PRÊT" : "PAS PRÊT" }),
      el("div", { text: d.pret ? "Tout est en place pour la soutenance." : "Voir les points en rouge ci-dessous." })),
    el("ul", { class: "checklist" }, d.points.map((p) => el("li", {},
      el("span", { class: `coche ${p.ok ? "ok" : "ko"}`, text: p.ok ? "✔" : "✘" }),
      el("div", {}, el("div", { text: `${p.libelle} — ${p.ok ? "OK" : "À FAIRE"}` }), el("div", { class: "detail", text: p.detail }))))),
    horodatage(d.date, "vérifié"));
}

const RENDUS = { architecture: rendreArchitecture, analyse: rendreAnalyse, pipeline: rendrePipeline, dast: rendreDast,
  deploiement: rendreDeploiement, charge: rendreCharge, observee: rendreObservee, preparation: rendrePreparation };

async function rafraichir(etape) {
  const id = `r-${etape}`;
  try {
    const d = await lire(etape);
    RENDUS[etape](d);
    journalTaches(etape, d.taches);
  } catch (e) {
    const zone = document.getElementById(id);
    if (zone && !zone.childElementCount) zone.replaceChildren(vide(`Lecture impossible : ${e.message}`));
  }
}

// ------------------------------------------------------------------ bandeau « Prêt pour la démo »
async function majBandeau() {
  const b = document.getElementById("bandeau-demo");
  try {
    const d = await lire("bandeau");
    b.className = `bandeau-demo ${d.etat}`;
    b.textContent = d.etat === "pas-pret" ? `${d.texte} — ${d.details.join(" · ")}` : d.texte;
  } catch (e) { b.className = "bandeau-demo inconnu"; b.textContent = "État de la démo : inconnu"; }
}

// ------------------------------------------------------------------ flux en direct (SSE)
function ecouter() {
  const etat = document.getElementById("connexion");
  const source = new EventSource("/api/flux");
  source.onopen = () => { etat.className = "pastille ok"; etat.textContent = "en direct"; };
  source.onerror = () => { etat.className = "pastille ko"; etat.textContent = "flux coupé"; };
  source.onmessage = (m) => {
    const e = JSON.parse(m.data);
    const etape = ETAPE_DE_TACHE[e.tache];
    if (e.evenement === "journal") {
      const pre = document.querySelector(`[data-journal="${etape}"] pre`);
      if (pre) { pre.append(e.ligne + "\n"); pre.scrollTop = pre.scrollHeight; }
    } else if (e.evenement === "debut") {
      enCours.add(e.tache); majBoutons(); majBandeau();
    } else if (e.evenement === "fin") {
      enCours.delete(e.tache); majBoutons();
      const pre = document.querySelector(`[data-journal="${etape}"] pre`);
      if (pre) pre.append(`— ${e.ok ? "terminé" : "ÉCHEC"} en ${duree(e.duree)} —\n`);
      if (etape) rafraichir(etape);
      majBandeau();
    } else if (e.evenement === "resultat" && etape) {
      rafraichir(etape);
    }
  };
}

// ------------------------------------------------------------------ navigation et chronomètre
function afficherEtape(i) {
  etapeCourante = Math.max(0, Math.min(CLES.length - 1, i));
  document.querySelectorAll("#onglet-demo .carte").forEach((c, j) => c.classList.toggle("visible", j === etapeCourante));
  document.querySelectorAll(".etapes button").forEach((b, j) => b.classList.toggle("actif", j === etapeCourante));
  document.getElementById("position").textContent = `Étape ${etapeCourante + 1} / ${CLES.length}`;
  rafraichir(CLES[etapeCourante]);
}
function afficherOnglet(nom) {
  document.querySelectorAll(".onglet").forEach((b) => b.classList.toggle("actif", b.dataset.onglet === nom));
  document.querySelectorAll(".onglet-contenu").forEach((m) => m.classList.toggle("cache", m.id !== `onglet-${nom}`));
  if (nom === "preparation") rafraichir("preparation");
}
const chrono = { restant: 300, minuteur: null };
function majChrono() {
  const v = document.getElementById("chrono-valeur");
  const s = Math.abs(chrono.restant);
  v.textContent = `${chrono.restant < 0 ? "-" : ""}${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  v.className = chrono.restant <= 0 ? "fini" : chrono.restant <= 60 ? "alerte" : "";
}
function basculerChrono() {
  const b = document.getElementById("chrono-bouton");
  if (chrono.minuteur) { clearInterval(chrono.minuteur); chrono.minuteur = null; b.textContent = "Reprendre"; return; }
  chrono.minuteur = setInterval(() => { chrono.restant -= 1; majChrono(); }, 1000);
  b.textContent = "Pause";
}

document.addEventListener("DOMContentLoaded", async () => {
  document.querySelectorAll("[data-action]").forEach((b) => b.addEventListener("click", () => agir(b.dataset.action, b)));
  document.querySelectorAll("[data-rafraichir]").forEach((b) => b.addEventListener("click", () => rafraichir(b.dataset.rafraichir)));
  document.querySelectorAll(".etapes button").forEach((b) => b.addEventListener("click", () => afficherEtape(Number(b.dataset.etape))));
  document.querySelectorAll(".onglet").forEach((b) => b.addEventListener("click", () => afficherOnglet(b.dataset.onglet)));
  document.getElementById("precedent").addEventListener("click", () => afficherEtape(etapeCourante - 1));
  document.getElementById("suivant").addEventListener("click", () => afficherEtape(etapeCourante + 1));
  document.getElementById("chrono-bouton").addEventListener("click", basculerChrono);
  document.getElementById("chrono-zero").addEventListener("click", () => { chrono.restant = 300; majChrono(); });
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea") || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.key >= "1" && e.key <= "7") { afficherOnglet("demo"); afficherEtape(Number(e.key) - 1); }
    else if (e.key === "ArrowRight" || e.key === "PageDown") afficherEtape(etapeCourante + 1);
    else if (e.key === "ArrowLeft" || e.key === "PageUp") afficherEtape(etapeCourante - 1);
    else if (e.key.toLowerCase() === "c") basculerChrono();
  });
  try { construction = await (await fetch("/api/construction")).json(); rendreConstruction(); } catch (e) { /* encadrés vides */ }
  ecouter();
  majBandeau();
  setInterval(majBandeau, 10000);
  afficherEtape(0);
  CLES.slice(1).forEach((c) => rafraichir(c));   // tout est prêt avant d'y arriver
  // Actualisation périodique de l'étape affichée (plus fréquente pendant un test de charge).
  let tic = 0;
  setInterval(() => {
    tic += 1;
    const etape = document.getElementById("onglet-preparation").classList.contains("cache") ? CLES[etapeCourante] : "preparation";
    const periode = etape === "charge" && enCours.has("k6") ? 3 : PERIODES[etape];
    if (tic % periode === 0) rafraichir(etape);
  }, 1000);
});
