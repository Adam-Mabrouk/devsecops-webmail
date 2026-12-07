<?php
// # DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION
//
// Plugin Roundcube de démonstration (phase 11), VERSION VULNÉRABLE.
// Modèle utilisé par scripts/demo_soutenance.py pour créer la branche demo-vulnerabilite :
// le script le copie dans app/plugins/annuaire_demo/annuaire_demo.php et remplace
// 5y8dBguFpMzVFc0aCVVu3uF5-0kOnKMo4Ge2-lRb3jE par une valeur aléatoire, différente à chaque démonstration.
// Ce fichier (extension .modele) n'est ni analysé par Semgrep ni déployé.
//
// Deux failles volontaires, chacune détectée par la pipeline security.yml :
//   1. injection SQL (CWE-89) : le terme recherché est concaténé dans la requête
//      → Semgrep, règle roundcube-sqli-entree-utilisateur (security/semgrep/regles) ;
//   2. clé d'API codée en dur (CWE-798) → Gitleaks, règle generic-api-key.

/**
 * annuaire_demo : recherche rapide dans le carnet d'adresses de l'utilisateur connecté
 * (action AJAX ?_task=addressbook&_action=plugin.annuaire_demo-rechercher&_q=<terme>).
 */
class annuaire_demo extends rcube_plugin
{
    public $task = 'addressbook';

    // DEMO VULNERABLE : clé du service d'annuaire d'entreprise (fictif) écrite dans le code.
    // Toute personne qui lit le dépôt (public) peut l'utiliser.
    const ANNUAIRE_API_KEY = '5y8dBguFpMzVFc0aCVVu3uF5-0kOnKMo4Ge2-lRb3jE';

    public function init()
    {
        $this->register_action('plugin.annuaire_demo-rechercher', [$this, 'rechercher']);
    }

    public function rechercher()
    {
        $rcmail = rcmail::get_instance();
        $db     = $rcmail->get_dbh();
        $terme  = rcube_utils::get_input_string('_q', rcube_utils::INPUT_GET);

        // DEMO VULNERABLE : injection SQL. Avec _q = %' OR 1=1 -- la clause sur user_id
        // ne filtre plus rien : on lit les contacts de TOUS les utilisateurs.
        $sql = "SELECT name, email FROM " . $db->table_name('contacts', true)
            . " WHERE user_id = " . intval($rcmail->user->ID)
            . " AND del <> 1 AND name LIKE '%" . $terme . "%'";
        $resultat = $db->query($sql);

        $contacts = [];
        while ($resultat && ($ligne = $db->fetch_assoc($resultat))) {
            $contacts[] = ['nom' => $ligne['name'], 'email' => $ligne['email']];
        }

        $rcmail->output->command('plugin.annuaire_demo_resultats', $contacts);
        $rcmail->output->send();
    }
}
