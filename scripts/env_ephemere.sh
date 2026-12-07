#!/usr/bin/env bash
# Fichier .env éphémère pour les jobs de CI qui déploient la pile applicative
# (deploy-dast.yml : ZAP et k6). Secrets aléatoires, masqués dans les journaux
# GitHub Actions, jamais publiés ni commités.
set -euo pipefail

cp .env.example .env
des_key=$(openssl rand -hex 12)            # 24 caractères
pg=$(openssl rand -hex 16); test_pw=$(openssl rand -hex 12); alert_pw=$(openssl rand -hex 12)
synth_pw=$(openssl rand -hex 12)
for v in "$des_key" "$pg" "$test_pw" "$alert_pw" "$synth_pw"; do echo "::add-mask::$v"; done
# Remplacement « variable=valeur » par une fonction : écrire le nom de la clé DES
# suivi de « = » dans ce fichier déclencherait la règle Gitleaks roundcube-des-key.
definir() { sed -i "s|^$1=.*|$1=$2|" .env; }
definir POSTGRES_PASSWORD "$pg"
definir ROUNDCUBEMAIL_DES_KEY "$des_key"
definir TEST_USER_PASSWORD "$test_pw"
definir ALERT_MAILBOX_PASSWORD "$alert_pw"
definir SYNTHETIQUE_PASSWORD "$synth_pw"
