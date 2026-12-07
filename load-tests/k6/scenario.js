// Test de charge du webmail Roundcube (phase 10).
//
// Parcours d'un utilisateur virtuel (une itération) :
//   1. page de connexion (lecture du jeton CSRF « _token ») ;
//   2. connexion (POST _task=login) ;
//   3. liste de la boîte de réception (requête AJAX, comme le navigateur) ;
//   4. ouverture d'un e-mail ;
//   5. rédaction puis envoi d'un e-mail (à soi-même : la boîte n'est jamais vide) ;
//   6. déconnexion.
//
// Profils (variable PROFIL) : smoke, charge, stress, pic. Voir PROFILS ci-dessous.
//
// Lancement local (métriques envoyées à Prometheus par remote write) :
//   docker compose -f docker-compose.observability.yml run --rm -e PROFIL=charge k6
// Variables : CIBLE (défaut http://traefik), K6_UTILISATEUR, K6_MOT_DE_PASSE (jamais en dur).

import http from 'k6/http';
import { check, fail, sleep } from 'k6';
import { Counter, Trend } from 'k6/metrics';

const CIBLE = (__ENV.CIBLE || 'http://traefik').replace(/\/$/, '');
const UTILISATEUR = __ENV.K6_UTILISATEUR;
const MOT_DE_PASSE = __ENV.K6_MOT_DE_PASSE;
const PROFIL = __ENV.PROFIL || 'smoke';
// Temps de réflexion entre deux actions (secondes) : un humain ne clique pas en continu.
const REFLEXION = Number(__ENV.REFLEXION || 1);

// --------------------------------------------------------------------- profils
const PROFILS = {
  // Vérification rapide : le parcours fonctionne-t-il ? (1 VU, 1 min)
  smoke: {
    executor: 'constant-vus', vus: 1, duration: '1m',
  },
  // Charge nominale : montée à 20 VU, palier, descente (5 min au total).
  charge: {
    executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '30s',
    stages: [
      { duration: '1m', target: 20 },
      { duration: '3m', target: 20 },
      { duration: '1m', target: 0 },
    ],
  },
  // Stress : paliers croissants de 2 min (30 s de montée + 90 s de palier) jusqu'au
  // point de rupture. Les paliers servent à mesurer chaque niveau séparément.
  stress: {
    executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '30s',
    stages: [20, 40, 60, 80, 100, 130, 160, 200].flatMap((vus) => [
      { duration: '30s', target: vus },
      { duration: '90s', target: vus },
    ]).concat([{ duration: '1m', target: 0 }]),
  },
  // Stress court jusqu'à la rupture (phase 10, vérification de l'alerting) : paliers de
  // 2 min à 40, 80 et 100 VU, puis 130 VU pendant 5 min (GreenMail a cédé dès 130 VU au
  // stress précédent) : le temps que les alertes à fenêtre de 5 min se déclenchent.
  stresscourt: {
    executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '30s',
    stages: [40, 80, 100].flatMap((vus) => [
      { duration: '30s', target: vus },
      { duration: '90s', target: vus },
    ]).concat([
      { duration: '30s', target: 130 },
      { duration: '4m30s', target: 130 },
      { duration: '1m', target: 0 },
    ]),
  },
  // Pic (spike) : trafic faible, afflux brutal (×30 en 10 s), puis retour au calme.
  pic: {
    executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '30s',
    stages: [
      { duration: '30s', target: 5 },
      { duration: '1m', target: 5 },
      { duration: '10s', target: 150 },
      { duration: '1m', target: 150 },
      { duration: '10s', target: 5 },
      { duration: '1m30s', target: 5 },
      { duration: '10s', target: 0 },
    ],
  },
};

if (!PROFILS[PROFIL]) {
  throw new Error(`PROFIL inconnu : ${PROFIL} (attendu : ${Object.keys(PROFILS).join(', ')})`);
}

export const options = {
  scenarios: { [PROFIL]: PROFILS[PROFIL] },
  thresholds: {
    // Objectifs de service : p95 < 800 ms, moins de 1 % d'erreurs HTTP.
    http_req_duration: ['p(95)<800'],
    http_req_failed: ['rate<0.01'],
    // Erreurs fonctionnelles (page attendue absente, envoi refusé…) : moins de 1 %.
    checks: ['rate>0.99'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  // Label testid (PROFIL-AAAAMMJJ-HHMMSS) : ajouté par la ligne de commande (--tag testid=…).
  // Pas de label « url » : il contient l'UID du message et l'identifiant de rédaction,
  // et ferait exploser le nombre de séries dans Prometheus. Le label « name » suffit.
  systemTags: ['status', 'method', 'name', 'scenario', 'expected_response', 'check', 'error_code'],
  // Roundcube s'attend à un vrai navigateur (cookies, redirections suivies).
  userAgent: 'Mozilla/5.0 (compatible; k6-test-de-charge; webmail-devsecops)',
};

const parcoursDuree = new Trend('webmail_parcours_duree', true);
const emailsEnvoyes = new Counter('webmail_emails_envoyes');
// Échecs fonctionnels par étape : compteur (et non taux cumulé) pour mesurer chaque palier.
const echecs = new Counter('webmail_echecs_fonctionnels');

// -------------------------------------------------------------------- outils
function verifier(r, etape, controles) {
  const ok = check(r, controles);
  if (!ok) {
    echecs.add(1, { etape });
  }
  return ok;
}

function extraire(texte, motif, quoi) {
  const m = texte && texte.match(motif);
  if (!m) {
    // Compté, sans message : sous forte charge, un message par itération noierait la
    // sortie (127 000 lignes au premier stress). Le parcours s'arrête là (voir appelant).
    echecs.add(1, { etape: quoi });
    return null;
  }
  return m[1];
}

function ajax(jeton, nom) {
  // En-têtes envoyés par rcmail.http_get() : sans X-Roundcube-Request, Roundcube refuse
  // la requête (protection CSRF des actions AJAX).
  return {
    headers: { 'X-Roundcube-Request': jeton, 'X-Requested-With': 'XMLHttpRequest' },
    tags: { name: nom },
  };
}

export function setup() {
  if (!UTILISATEUR || !MOT_DE_PASSE) {
    fail('Variables K6_UTILISATEUR et K6_MOT_DE_PASSE requises');
  }
  const r = http.get(`${CIBLE}/`);
  if (r.status !== 200) {
    fail(`Webmail injoignable : ${CIBLE} (HTTP ${r.status})`);
  }
}

// ------------------------------------------------------------------ parcours
export default function () {
  const debut = Date.now();
  // Chaque itération est un nouvel utilisateur : cookies vidés (nouvelle session).
  http.cookieJar().clear(CIBLE);

  // 1. Page de connexion : cookie de pré-session et jeton CSRF.
  let r = http.get(`${CIBLE}/?_task=login`, { tags: { name: '1 page de connexion' } });
  verifier(r, 'page de connexion', {
    'connexion : page affichée (200)': (x) => x.status === 200,
    'connexion : formulaire présent': (x) => (x.body || '').includes('id="rcmloginuser"'),
  });
  const tokenLogin = extraire(r.body, /name="_token" value="([^"]+)"/, 'jeton _token de la page de connexion');
  if (!tokenLogin) {
    return; // page de connexion sans formulaire (page d'erreur) : parcours interrompu
  }
  sleep(REFLEXION);

  // 2. Connexion : 302 vers la boîte de réception (redirection suivie par k6).
  r = http.post(`${CIBLE}/?_task=login`, {
    _token: tokenLogin, _task: 'login', _action: 'login', _timezone: 'Europe/Paris',
    _url: '', _user: UTILISATEUR, _pass: MOT_DE_PASSE,
  }, { tags: { name: '2 connexion' } });
  const connecte = verifier(r, 'connexion', {
    'connexion : réussie (boîte de réception)': (x) => x.status === 200 && (x.body || '').includes('_task=logout'),
  });
  if (!connecte) {
    return; // inutile de poursuivre sans session (l'échec est compté par le check)
  }
  // Jeton des requêtes de la session (différent de celui de la page de connexion).
  const jeton = extraire(r.body, /"request_token":"([^"]+)"/, 'request_token de la session');
  if (!jeton) {
    return;
  }
  sleep(REFLEXION);

  // 3. Liste de la boîte de réception (comme le navigateur, en AJAX).
  r = http.get(`${CIBLE}/?_task=mail&_action=list&_mbox=INBOX&_page=1&_remote=1`,
    ajax(jeton, '3 liste de la boîte'));
  verifier(r, 'liste', {
    'liste : réponse JSON (200)': (x) => x.status === 200 && (x.body || '').startsWith('{'),
  });
  const uids = [...(r.body || '').matchAll(/add_message_row\((\d+)/g)].map((m) => m[1]);
  sleep(REFLEXION);

  // 4. Ouverture d'un e-mail (au hasard parmi les plus récents).
  if (uids.length > 0) {
    const uid = uids[Math.floor(Math.random() * uids.length)];
    r = http.get(`${CIBLE}/?_task=mail&_mbox=INBOX&_uid=${uid}&_action=show`, { tags: { name: '4 lecture e-mail' } });
    verifier(r, 'lecture', {
      'lecture : e-mail affiché': (x) => x.status === 200 && (x.body || '').includes('id="messagebody"'),
    });
    sleep(REFLEXION);
  }

  // 5a. Rédaction : Roundcube attribue un identifiant de brouillon (_id) par redirection.
  r = http.get(`${CIBLE}/?_task=mail&_action=compose`, { tags: { name: '5 rédaction' } });
  verifier(r, 'rédaction', {
    'rédaction : formulaire affiché': (x) => x.status === 200 && (x.body || '').includes('name="_to"'),
  });
  const idRedaction = extraire(r.body, /"compose_id":"([^"]+)"/, 'compose_id');
  const identite = extraire(r.body, /name="_from"[^>]*>\s*<option value="(\d+)"/, 'identité _from');
  if (!idRedaction || !identite) {
    return;
  }
  sleep(REFLEXION * 2); // le temps d'écrire

  // 5b. Envoi (formulaire de rédaction, réponse dans une iframe : _framed=1).
  r = http.post(`${CIBLE}/?_task=mail&_framed=1`, {
    _token: jeton, _task: 'mail', _action: 'send', _id: idRedaction, _attachments: '',
    _from: identite, _to: UTILISATEUR, _cc: '', _bcc: '', _replyto: '', _followupto: '',
    _subject: `Test de charge k6 (${PROFIL}) — VU ${__VU}, itération ${__ITER}`,
    _message: `Message envoyé par le test de charge k6, profil ${PROFIL}.\n`,
    _is_html: '0', _priority: '0', _store_target: 'Sent', _draft_saveid: '', _draft: '',
  }, { tags: { name: '6 envoi e-mail' } });
  const envoye = verifier(r, 'envoi', {
    'envoi : accepté par Roundcube': (x) => x.status === 200 && (x.body || '').includes('sent_successfully'),
  });
  if (envoye) {
    emailsEnvoyes.add(1);
  }
  sleep(REFLEXION);

  // 6. Déconnexion : retour à la page de connexion.
  r = http.get(`${CIBLE}/?_task=logout&_token=${jeton}`, { tags: { name: '7 déconnexion' } });
  verifier(r, 'déconnexion', {
    'déconnexion : retour à la page de connexion': (x) => x.status === 200 && (x.body || '').includes('id="rcmloginuser"'),
  });

  parcoursDuree.add(Date.now() - debut);
  sleep(REFLEXION);
}
