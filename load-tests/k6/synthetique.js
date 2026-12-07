// Parcours synthétique continu du webmail (phase 10 bis) : expérience utilisateur mesurée
// en permanence, même sans utilisateur réel.
//
// Une fois par minute (exécuteur constant-arrival-rate, un seul processus k6 qui tourne 24 h
// puis redémarre : ses compteurs restent cumulatifs, exploitables par increase()/rate()), un
// utilisateur dédié (compte synthetique@, distinct du compte des tests de charge) enchaîne :
//   1. connexion        : page de connexion + POST login (jusqu'à la boîte de réception) ;
//   2. boîte            : liste AJAX de la boîte de réception ;
//   3. ouverture        : affichage de l'e-mail le plus récent ;
//   4. envoi            : rédaction + envoi d'un e-mail à soi-même (ouvert au parcours suivant).
// Puis, hors mesure : suppression de l'e-mail lu (la boîte reste à 1 ou 2 messages ; GreenMail
// garde tout en mémoire) et déconnexion.
//
// Métriques (remote write vers Prometheus, label parcours="synthetique", sans testid : les
// tableaux des tests de charge ne les voient pas) :
//   k6_synthetique_etape_duree_seconds{etape}        histogramme natif de la durée de chaque étape
//   k6_synthetique_derniere_duree_secondes{etape}    durée de l'étape au dernier parcours
//   k6_synthetique_etape_total{etape, resultat}      étapes réussies / échouées
//   k6_synthetique_parcours_total{resultat}          parcours complets réussis / échoués (SLO)
//   k6_synthetique_apdex_total{etape, categorie}     satisfait (≤ T), tolere (≤ 4T), frustre (> 4T ou échec)
// Apdex et SLO : règles d'enregistrement de observability/prometheus/alert.rules.yml (groupe
// experience-utilisateur), tableau de bord « Expérience utilisateur ».

import http from 'k6/http';
import { check, fail } from 'k6';
import { Counter, Gauge, Trend } from 'k6/metrics';

const CIBLE = (__ENV.CIBLE || 'http://traefik').replace(/\/$/, '');
const UTILISATEUR = __ENV.K6_UTILISATEUR;
const MOT_DE_PASSE = __ENV.K6_MOT_DE_PASSE;
// Seuil Apdex T (secondes) : une étape est « satisfaisante » sous T, « tolérable » sous 4T.
const APDEX_T = Number(__ENV.APDEX_T || 0.5);

export const options = {
  scenarios: {
    synthetique: {
      executor: 'constant-arrival-rate',
      rate: 1, timeUnit: '1m',          // un parcours par minute
      duration: __ENV.DUREE || '24h',   // puis k6 s'arrête et Docker le relance (restart)
      preAllocatedVUs: 1, maxVUs: 2,    // un parcours lent (> 1 min) ne bloque pas le suivant
      gracefulStop: '30s',
    },
  },
  // Pas de label url (UID du message) : le label name suffit, comme dans scenario.js.
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'check'],
  userAgent: 'Mozilla/5.0 (compatible; k6-parcours-synthetique; webmail-devsecops)',
  setupTimeout: '2m',
};

const dureeEtape = new Trend('synthetique_etape_duree', true);
const derniereDuree = new Gauge('synthetique_derniere_duree_secondes');
const etapes = new Counter('synthetique_etape');
const parcours = new Counter('synthetique_parcours');
const apdex = new Counter('synthetique_apdex');

const ETAPES = ['connexion', 'boite', 'ouverture', 'envoi'];

function ajax(jeton, nom) {
  return { headers: { 'X-Roundcube-Request': jeton, 'X-Requested-With': 'XMLHttpRequest' }, tags: { name: nom } };
}

// Exécute une étape : fonction qui renvoie { ok, reponses: [...] } ; mesure la somme des durées
// des requêtes HTTP de l'étape (temps vu par l'utilisateur, sans temps de réflexion).
function etape(nom, fonction) {
  let resultat;
  try {
    resultat = fonction();
  } catch (e) {
    resultat = { ok: false, reponses: [] };
  }
  const secondes = resultat.reponses.reduce((s, r) => s + (r ? r.timings.duration : 0), 0) / 1000;
  const ok = resultat.ok;
  dureeEtape.add(secondes * 1000, { etape: nom });
  derniereDuree.add(secondes, { etape: nom });
  etapes.add(1, { etape: nom, resultat: ok ? 'succes' : 'echec' });
  const categorie = !ok || secondes > 4 * APDEX_T ? 'frustre' : secondes > APDEX_T ? 'tolere' : 'satisfait';
  apdex.add(1, { etape: nom, categorie });
  return resultat;
}

function connexion() {
  const page = http.get(`${CIBLE}/?_task=login`, { tags: { name: 'synthétique 1 page de connexion' } });
  const m = (page.body || '').match(/name="_token" value="([^"]+)"/);
  if (!m) {
    return { ok: false, reponses: [page] };
  }
  const r = http.post(`${CIBLE}/?_task=login`, {
    _token: m[1], _task: 'login', _action: 'login', _timezone: 'Europe/Paris', _url: '',
    _user: UTILISATEUR, _pass: MOT_DE_PASSE,
  }, { tags: { name: 'synthétique 1 connexion' } });
  const jeton = ((r.body || '').match(/"request_token":"([^"]+)"/) || [])[1];
  const ok = check(r, { 'synthétique : connexion réussie': (x) => x.status === 200 && !!jeton });
  return { ok, reponses: [page, r], jeton };
}

function liste(jeton) {
  const r = http.get(`${CIBLE}/?_task=mail&_action=list&_mbox=INBOX&_page=1&_remote=1`, ajax(jeton, 'synthétique 2 boîte'));
  const ok = check(r, { 'synthétique : boîte affichée': (x) => x.status === 200 && (x.body || '').startsWith('{') });
  const uids = [...(r.body || '').matchAll(/add_message_row\((\d+)/g)].map((x) => Number(x[1]));
  return { ok, reponses: [r], uids };
}

function envoyer(jeton, sujet) {
  const redaction = http.get(`${CIBLE}/?_task=mail&_action=compose`, { tags: { name: 'synthétique 4 rédaction' } });
  const id = ((redaction.body || '').match(/"compose_id":"([^"]+)"/) || [])[1];
  const identite = ((redaction.body || '').match(/name="_from"[^>]*>\s*<option value="(\d+)"/) || [])[1];
  if (!id || !identite) {
    return { ok: false, reponses: [redaction] };
  }
  const r = http.post(`${CIBLE}/?_task=mail&_framed=1`, {
    _token: jeton, _task: 'mail', _action: 'send', _id: id, _attachments: '', _from: identite,
    _to: UTILISATEUR, _cc: '', _bcc: '', _replyto: '', _followupto: '', _subject: sujet,
    _message: 'Message du parcours synthétique (supprimé par le parcours suivant).\n',
    _is_html: '0', _priority: '0', _store_target: '', _draft_saveid: '', _draft: '',   // pas de copie dans Envoyés
  }, { tags: { name: 'synthétique 4 envoi' } });
  const ok = check(r, { 'synthétique : e-mail envoyé': (x) => x.status === 200 && (x.body || '').includes('sent_successfully') });
  return { ok, reponses: [redaction, r] };
}

function supprimer(jeton, uid) {
  // Suppression définitive (pas de corbeille sur ce compte), hors mesure.
  http.post(`${CIBLE}/?_task=mail&_action=delete`, { _uid: String(uid), _mbox: 'INBOX', _remote: '1' },
    ajax(jeton, 'synthétique nettoyage'));
}

function deconnecter(jeton) {
  http.get(`${CIBLE}/?_task=logout&_token=${jeton}`, { tags: { name: 'synthétique déconnexion' } });
}

// Au démarrage (toutes les 24 h) : un e-mail au moins dans la boîte, pour la première ouverture.
export function setup() {
  if (!UTILISATEUR || !MOT_DE_PASSE) {
    fail('Variables K6_UTILISATEUR et K6_MOT_DE_PASSE requises');
  }
  const c = connexion();
  if (c.ok) {
    if (liste(c.jeton).uids.length === 0) {
      envoyer(c.jeton, 'Parcours synthétique : e-mail initial');
    }
    deconnecter(c.jeton);
  }
}

// Toutes les séries reçoivent un échantillon (+0) à CHAQUE parcours. La sortie remote write de
// k6 n'envoie que les séries qui ont reçu un échantillon depuis le dernier envoi : une série
// sans échantillon devient « stale » au bout de 5 min. Sans cet entretien, le premier échec
// après une longue période sans échec (une série qui renaît à N+1) échapperait à increase(),
// donc au SLO, et une catégorie Apdex absente rendrait le calcul de l'Apdex vide.
function entretenirSeries() {
  for (const nom of ETAPES) {
    for (const resultat of ['succes', 'echec']) etapes.add(0, { etape: nom, resultat });
    for (const categorie of ['satisfait', 'tolere', 'frustre']) apdex.add(0, { etape: nom, categorie });
  }
  for (const resultat of ['succes', 'echec']) parcours.add(0, { resultat });
}

export default function () {
  entretenirSeries();
  http.cookieJar().clear(CIBLE);
  const executees = new Set();
  const lancer = (nom, fonction) => { executees.add(nom); return etape(nom, fonction); };

  const c = lancer('connexion', connexion);
  let ok = c.ok;
  let uids = [];
  if (ok) {
    const b = lancer('boite', () => liste(c.jeton));
    ok = b.ok;
    uids = b.uids || [];
  }
  let lu = null;
  if (ok) {
    ok = lancer('ouverture', () => {
      if (uids.length === 0) {
        return { ok: false, reponses: [] };   // boîte vide : l'envoi précédent a échoué
      }
      lu = Math.max(...uids);                 // le plus récent : envoyé par le parcours précédent
      const r = http.get(`${CIBLE}/?_task=mail&_mbox=INBOX&_uid=${lu}&_action=show`,
        { tags: { name: 'synthétique 3 ouverture' } });
      return { ok: check(r, { 'synthétique : e-mail affiché': (x) => x.status === 200 && (x.body || '').includes('id="messagebody"') }),
        reponses: [r] };
    }).ok;
  }
  if (ok) {
    ok = lancer('envoi', () => envoyer(c.jeton, `Parcours synthétique ${new Date().toISOString()}`)).ok;
  }
  // Étapes jamais atteintes (une étape précédente a échoué) : un échec chacune, pour que chaque
  // étape compte le même nombre d'essais et que l'Apdex ne s'améliore pas quand tout casse.
  for (const nom of ETAPES) {
    if (!executees.has(nom)) {
      etapes.add(1, { etape: nom, resultat: 'echec' });
      apdex.add(1, { etape: nom, categorie: 'frustre' });
    }
  }
  parcours.add(1, { resultat: ok ? 'succes' : 'echec' });

  // Hors mesure : suppression de l'e-mail lu (le nouvel e-mail reste pour le parcours suivant).
  if (c.ok) {
    if (lu !== null) {
      supprimer(c.jeton, lu);
    }
    deconnecter(c.jeton);
  }
}
