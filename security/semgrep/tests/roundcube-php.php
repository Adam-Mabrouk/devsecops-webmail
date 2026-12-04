<?php
// Fichier de test des règles Semgrep (semgrep --test) : NON déployé, exclu du scan.
// Les commentaires « ruleid » marquent les lignes qui DOIVENT être détectées,
// « ok » celles qui ne doivent pas l'être (pas de faux positif).

class test_plugin extends rcube_plugin
{
    function sqli()
    {
        $db = rcmail::get_instance()->get_dbh();
        $id = rcube_utils::get_input_string('_id', rcube_utils::INPUT_GET);

        // ruleid: roundcube-sqli-entree-utilisateur
        $db->query("SELECT * FROM contacts WHERE contact_id = " . $id);

        // ruleid: roundcube-sqli-entree-utilisateur
        $db->query("DELETE FROM contacts WHERE name = '$id'");

        // ok: roundcube-sqli-entree-utilisateur
        $db->query("SELECT * FROM contacts WHERE contact_id = ?", $id);

        // ok: roundcube-sqli-entree-utilisateur
        $db->query("SELECT * FROM contacts WHERE contact_id = " . intval($id));

        // ok: roundcube-sqli-entree-utilisateur
        $db->query("SELECT * FROM contacts WHERE name = " . $db->quote($id));
    }

    function xss()
    {
        $nom = rcube_utils::get_input_string('_nom', rcube_utils::INPUT_GET);
        $rcmail = rcmail::get_instance();

        // ruleid: roundcube-xss-sortie-non-echappee
        echo "<p>Bonjour " . $nom . "</p>";

        // ruleid: roundcube-xss-sortie-non-echappee
        $rcmail->output->add_footer("<div>" . $nom . "</div>");

        // ok: roundcube-xss-sortie-non-echappee
        echo "<p>Bonjour " . rcube::Q($nom) . "</p>";

        // ok: roundcube-xss-sortie-non-echappee
        echo htmlspecialchars($nom, ENT_QUOTES);
    }

    function deserialisation()
    {
        // ruleid: roundcube-deserialisation-entree-utilisateur
        $prefs = unserialize($_COOKIE['prefs']);

        // ok: roundcube-deserialisation-entree-utilisateur
        $prefs = json_decode($_COOKIE['prefs'], true);
    }
}

function config()
{
    // ruleid: roundcube-des-key-codee-en-dur
    $config['des_key'] = "valeur-de-test-factice";

    // ok: roundcube-des-key-codee-en-dur
    $config['des_key'] = getenv('ROUNDCUBEMAIL_DES_KEY');
}
