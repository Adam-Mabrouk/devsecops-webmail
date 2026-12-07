<?php
// Plugin Roundcube de démonstration (phase 11), VERSION CORRIGÉE.
// Modèle utilisé par scripts/demo_soutenance.py pour créer la branche demo-correction
// (copié dans app/plugins/annuaire_demo/annuaire_demo.php).
//
// Corrections par rapport à annuaire_demo.vulnerable.php.modele :
//   1. requête paramétrée : le terme recherché est transmis à part (« ? »), jamais
//      concaténé dans le SQL ; le pilote PDO l'échappe ;
//   2. plus de clé dans le code : elle vient de l'environnement du conteneur. La clé
//      publiée dans la branche vulnérable est considérée comme compromise : on la
//      RÉVOQUE, la retirer du code ne suffit pas.

/**
 * annuaire_demo : recherche rapide dans le carnet d'adresses de l'utilisateur connecté
 * (action AJAX ?_task=addressbook&_action=plugin.annuaire_demo-rechercher&_q=<terme>).
 */
class annuaire_demo extends rcube_plugin
{
    public $task = 'addressbook';

    public function init()
    {
        $this->register_action('plugin.annuaire_demo-rechercher', [$this, 'rechercher']);
    }

    /** Clé du service d'annuaire d'entreprise (fictif), fournie par l'environnement. */
    private function cle_api()
    {
        return getenv('ANNUAIRE_API_KEY') ?: null;
    }

    public function rechercher()
    {
        $rcmail = rcmail::get_instance();
        $db     = $rcmail->get_dbh();
        $terme  = rcube_utils::get_input_string('_q', rcube_utils::INPUT_GET);

        // Requête paramétrée, 20 résultats au plus.
        $resultat = $db->limitquery(
            'SELECT name, email FROM ' . $db->table_name('contacts', true)
                . ' WHERE user_id = ? AND del <> 1 AND name LIKE ?',
            0, 20, $rcmail->user->ID, '%' . $terme . '%'
        );

        $contacts = [];
        while ($resultat && ($ligne = $db->fetch_assoc($resultat))) {
            $contacts[] = ['nom' => $ligne['name'], 'email' => $ligne['email']];
        }

        $rcmail->output->command('plugin.annuaire_demo_resultats', $contacts);
        $rcmail->output->send();
    }
}
