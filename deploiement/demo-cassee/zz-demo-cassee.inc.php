<?php
// DEMO VULNERABLE - NE PAS UTILISER EN PRODUCTION
// Panne volontaire (phase 10 bis, démonstration du retour arrière) : base de données
// injoignable. Inclus après la configuration générée par l'image (ordre alphabétique).
$config['db_dsnw'] = 'pgsql://demo:demo@base-inexistante-demo:5432/roundcube';
