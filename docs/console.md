# Console DevSecOps de soutenance (phase 13)

Une page locale, en français et à thème sombre, qui déroule la démonstration en 7 étapes. Elle est lisible au vidéoprojecteur : texte de 20 px minimum, chiffres en grand, sévérités toujours écrites en toutes lettres. C'est l'outil principal de la soutenance (5 minutes).

## Démarrer

```powershell
.venv\Scripts\python -m pip install -r console\requirements.txt   # une fois (Flask, épinglé)
.venv\Scripts\python scripts\console.py                             # ouvre http://127.0.0.1:8765
```

Options : `--port 8770`, `--sans-navigateur`. Les quatre piles Docker doivent être démarrées ; `gh` doit être connecté (`gh auth status`).

## Une heure avant

Onglet **Préparation** → « Préparer la soutenance ». Le bouton lance `scripts/demo_soutenance.py --preparer` (≈ 5 min : PR vulnérable rouge et bloquée), récupère le rapport ZAP du dernier DAST de `main` et met la base Trivy en cache. La checklist doit afficher **PRÊT** : services UP, PR vulnérable ouverte et bloquée, PR corrigée fusionnée, scan ZAP de moins de 24 h, au moins 4 Gio de RAM libres sur l'hôte. Ensuite, ne plus rien pousser sur GitHub.

Le bandeau sous l'en-tête indique en permanence l'état de la démo : **Prêt pour la démo**, **Préparation en cours**, **Remise à zéro en cours**, ou **Pas prêt** suivi des points à faire.

## Après une répétition

Onglet **Préparation** → « Remettre à zéro après répétition », puis confirmer. Le bouton lance `scripts/remise_a_zero_demo.py` (PR et branches de démonstration, `main` si le plugin y a été fusionné, DefectDojo, boîte `alertes@`, état), puis archive les résultats de la console. La préparation et la remise à zéro ne tournent jamais en même temps. « Déclencher la pipeline complète » est refusé tant que `demo-vulnerabilite` existe : Gitleaks y verrait la clé, et `main` deviendrait rouge.

## Pendant la soutenance (5 min)

| Touche | Étape | À cliquer | À dire |
|---|---|---|---|
| 1 | Architecture | — | 5 blocs sur un réseau ; tout est UP, en direct |
| 2 | Analyses | « Analyser la version vulnérable » (≈ 10 s) | Mêmes outils et même politique que la CI : BLOQUÉ, injection SQL CWE-89 et clé codée en dur CWE-798, envoyées dans DefectDojo et Grafana |
| 3 | Pipeline | — | Sur GitHub, la même faille rend la PR rouge et sa fusion impossible ; la PR corrigée est verte et fusionnée |
| 4 | DAST | — (bouton ZAP local en option, ≈ 1 min) | ZAP attaque l'application déployée : 0 High ; les corrections sont posées par Traefik |
| 5 | Déploiement | — | L'image fusionnée est signée, vérifiée, sondée 6/6 ; durée push → production |
| 6 | Charge | « Lancer k6 » (30 s) | p95, erreurs, CPU, RAM en direct ; lien Grafana sur la période |
| 7 | Sécurité observée | — | L'analyse de l'étape 2 a déclenché l'alerte et l'e-mail |

Raccourcis : `1` à `7` (étapes), `←` et `→`, `C` (chronomètre de 5 min). Après la soutenance, « Analyser la version corrigée » clôture les failles de la démo dans DefectDojo (retour à 0 CRITICAL).

Chaque carte montre « Comment c'est construit » : outil et version (lus dans le dépôt), fichier de configuration (lien GitHub) et deux lignes d'explication. Un résultat obtenu avant l'ouverture de la page porte la mention **« préparé à HH:MM »**. Chaque analyse produit un rapport HTML téléchargeable.

## Analyse manuelle dans le terminal (`scan_manuel.ps1`)

Le même contrôle que l'étape 2, mais dans un terminal PowerShell : on voit la commande Docker exacte, puis les résultats. Utile en plan B si le navigateur ou la console posent problème, ou pour montrer au jury que la console ne fait rien de plus qu'appeler les outils.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\scan_manuel.ps1                  # Gitleaks puis Semgrep
powershell -ExecutionPolicy Bypass -File scripts\scan_manuel.ps1 -Outil gitleaks  # un seul outil
powershell -ExecutionPolicy Bypass -File scripts\scan_manuel.ps1 -Outil semgrep
```

| Point | Comportement |
|---|---|
| Cible | Version **vulnérable** du plugin (`demo/phase11/annuaire_demo.vulnerable.php.modele`), copiée dans un dossier temporaire sous `app/plugins/annuaire_demo/annuaire_demo.php`, avec une clé factice tirée au hasard |
| Semgrep | Image `SEMGREP_IMAGE` lue dans `security.yml` (version et empreinte), mêmes `--config` que la pipeline : `p/php`, `p/owasp-top-ten`, `p/secrets`, `security/semgrep/regles` |
| Gitleaks | Même version que la pipeline (`GITLEAKS_VERSION`), en image officielle épinglée par empreinte : la pipeline utilise le binaire de cette version, vérifié par SHA-256. Le script refuse de tourner si les deux versions divergent. Mode `dir`, car le plugin vulnérable n'est pas dans l'historique de `main` |
| Affichage | Avant chaque outil, la commande exacte ; ensuite un tableau règle / fichier / ligne / sévérité, au barème de la security gate (secret → CRITICAL ; Semgrep selon le CVSS `security-severity`) |
| Secret | Gitleaks en `--redact` ; le rapport texte de Semgrep, qui recopie les lignes de code, est masqué ; le dossier temporaire est supprimé à la fin |
| Effets | Aucun : rien n'est écrit dans `reports/`, rien n'est envoyé à DefectDojo, donc ni métrique ni alerte |

Résultat attendu (≈ 10 s, mesuré le 7 décembre 2026) :

| Outil | Règle | Fichier | Ligne | Sévérité |
|---|---|---|---:|---|
| Gitleaks | `generic-api-key` | `app/plugins/annuaire_demo/annuaire_demo.php` | 25 | CRITICAL (secret) |
| Semgrep | `roundcube-sqli-entree-utilisateur` | `app/plugins/annuaire_demo/annuaire_demo.php` | 43 | CRITICAL (CVSS 9.0) |

## Sécurité de la console

Voir le rapport, § 4.14.3. En résumé :

- écoute sur 127.0.0.1 uniquement, et contrôle de l'en-tête `Host` ;
- liste blanche de 8 actions, sans aucune commande libre ;
- jeton anti-CSRF et contrôle de l'en-tête `Origin` ;
- une seule exécution par type d'action ;
- secrets masqués partout ;
- CSP stricte ;
- 0 résultat Semgrep, Gitleaks et Trivy.

## Fichiers

| Fichier | Rôle |
|---|---|
| `scripts/console.py` | Serveur Flask : sondes, actions (liste blanche), flux SSE, rapports |
| `console/templates/index.html`, `console/static/console.css`, `console/static/console.js` | Interface (sans framework) |
| `console/requirements.txt` | Flask, Werkzeug, PyYAML (épinglés, analysés par Trivy fs) |
| `scripts/captures_console.py` | Captures 80 à 91 (Playwright, 1920 × 1080) |
| `scripts/scan_manuel.ps1` | Gitleaks puis Semgrep sur le plugin vulnérable, dans le terminal, sans DefectDojo ni alerte |
| `tests/test_console.py` | Tests des protections |
| `reports/console/` (ignoré par Git) | Résultats, rapports HTML, rapports ZAP |
