# Runbooks : une procédure par alerte

Chaque e-mail d'alerte contient un lien vers la procédure de l'alerte (`docs/runbooks/<alerte>.md`, modèle `observability/alertmanager/templates/mail.tmpl`). Les alertes **critical** ouvrent en plus une issue GitHub (étiquette `incident`), commentée et fermée à la résolution (`observability/incidents-github/`). Le test `tests/test_runbooks.py` vérifie que chaque alerte des règles Prometheus a son runbook.

Structure commune : ce que signifie l'alerte, impact, diagnostic, remédiation, après l'incident.

| Alerte | Sévérité | Domaine | En bref |
|---|---|---|---|
| [BudgetErreurConsommationRapide](BudgetErreurConsommationRapide.md) | critical | application | Le parcours synthétique (connexion, boîte, ouverture, envoi) échoue plus de 14,4 fois plus vite que ne le permet le SLO de 99 % sur 30 jours, sur 1 h ET sur 5 min : 2 % du budget mensuel part en une heure. |
| [ConteneurArrete](ConteneurArrete.md) | critical | infrastructure | cAdvisor ne voit plus un conteneur depuis plus de 60 s, alors qu'il voit les autres : le conteneur s'est arrêté ou a planté. |
| [ForceBruteConnexion](ForceBruteConnexion.md) | critical | securite | Plus de 10 connexions échouées en 5 minutes depuis une même adresse IP (règle Loki). |
| [ServeurMailIndisponible](ServeurMailIndisponible.md) | critical | application | La sonde IMAP (`a1 CAPABILITY`) ou SMTP (`EHLO`) vers GreenMail réussit moins de 80 % du temps sur 5 minutes. |
| [SignatureImageRefusee](SignatureImageRefusee.md) | critical | securite | Une image est apparue sur `ghcr.io/…/webmail-roundcube:main` sans signature valide du workflow `publication.yml` de `main`. |
| [TauxErreurs5xxEleve](TauxErreurs5xxEleve.md) | critical | application | Plus de 5 % des requêtes du point d'entrée « web » de Traefik finissent en 5xx, y compris les 503 générés par Traefik quand Roundcube n'est plus sain. |
| [TraefikAucunServeurSain](TraefikAucunServeurSain.md) | critical | application | Roundcube passe le contrôle de santé de Traefik (GET /, délai 5 s, toutes les 15 s) moins de 80 % du temps sur 3 minutes : Traefik répond 503 à sa place. |
| [VulnerabiliteCritique](VulnerabiliteCritique.md) | critical | securite | DefectDojo compte au moins une vulnérabilité critique active (ni corrigée, ni couverte par une exception), importée depuis les rapports de `main`. |
| [WebmailIndisponible](WebmailIndisponible.md) | critical | application | La sonde HTTP blackbox `http://traefik:80/` (le chemin d'un utilisateur) réussit moins de 80 % du temps sur 5 minutes. |
| [WebmailPageErreur](WebmailPageErreur.md) | critical | application | La sonde de contenu `http://traefik:80/?_task=login` ne trouve plus le formulaire de connexion, ou trouve un texte d'erreur Roundcube. |
| [AgentDeploiementInjoignable](AgentDeploiementInjoignable.md) | warning | application | L'agent de déploiement ne lit plus le registre ghcr.io depuis 15 minutes, ou ne répond plus à Prometheus. |
| [ApdexDegrade](ApdexDegrade.md) | warning | application | L'Apdex du parcours (T = 0,5 s par étape) est sous 0,70 sur 30 minutes : les étapes sont lentes (plus de 2 s = frustrant) ou échouent. |
| [BudgetErreurConsommationLente](BudgetErreurConsommationLente.md) | warning | application | Le parcours synthétique échoue plus de 6 fois plus vite que le SLO ne le permet, sur 6 h ET sur 30 min : dégradation durable mais partielle. |
| [ConnexionsEchoueesAnormales](ConnexionsEchoueesAnormales.md) | warning | securite | Les connexions échouées, toutes adresses confondues, s'écartent de plus de 3 écarts-types de leur normale (et dépassent 0,05/s) : force brute distribuée ou bourrage d'identifiants, invisible au seuil par adresse de `ForceBruteConnexion`. |
| [CpuConteneurEleve](CpuConteneurEleve.md) | warning | infrastructure | Un conteneur utilise plus de 80 % d'un cœur pendant plus de 2 minutes. |
| [DeploiementAnnule](DeploiementAnnule.md) | warning | application | L'agent de déploiement a installé une nouvelle image, les sondes ont échoué, et il est revenu à la version précédente. |
| [DisqueBientotPlein](DisqueBientotPlein.md) | warning | infrastructure | La tendance des 6 dernières heures prolongée de 24 h amène l'espace libre du disque Docker à zéro. |
| [ExceptionSecuriteExpireBientot](ExceptionSecuriteExpireBientot.md) | warning | securite | Une exception de `security/exceptions.yml` expire dans moins de 7 jours (ou a expiré). |
| [LatenceAnormale](LatenceAnormale.md) | warning | application | La latence p95 dépasse le double de sa normale et 3 écarts-types, au-delà de 0,3 s, pendant 5 minutes : dérive avant le seuil fixe de 1 s. |
| [LatenceP95Elevee](LatenceP95Elevee.md) | warning | application | 95 % des requêtes vers Roundcube (vues par Traefik) répondent en plus de 1 s depuis 2 minutes. |
| [MemoireConteneurElevee](MemoireConteneurElevee.md) | warning | infrastructure | La mémoire d'un conteneur dépasse 85 % de sa limite (`mem_limit`) pendant 2 minutes. |
| [MemoireConteneurSaturationPrevue](MemoireConteneurSaturationPrevue.md) | warning | infrastructure | La mémoire d'un conteneur, déjà au-delà de 60 % de sa limite, atteindra la limite dans moins de 2 h au rythme de la dernière heure. |
| [MemoireHoteSaturationPrevue](MemoireHoteSaturationPrevue.md) | warning | infrastructure | La mémoire disponible de la machine Docker (VM WSL2), déjà sous 30 %, sera épuisée dans moins de 2 h au rythme de la dernière heure. |
| [ParcoursSynthetiqueAbsent](ParcoursSynthetiqueAbsent.md) | warning | application | Aucun parcours synthétique n'a été reçu depuis 10 minutes : l'expérience utilisateur et le SLO ne sont plus mesurés. |
| [SourceSecuriteInjoignable](SourceSecuriteInjoignable.md) | warning | securite | `security-exporter` n'arrive plus à lire une de ses sources (DefectDojo, exceptions, API GitHub) depuis 15 minutes. |
| [SynchronisationDefectDojoEnRetard](SynchronisationDefectDojoEnRetard.md) | warning | securite | Le conteneur `defectdojo-sync` n'a pas vérifié GitHub depuis 30 minutes, ou ne répond plus. |
| [TasJavaGreenMailSaturationPrevu](TasJavaGreenMailSaturationPrevu.md) | warning | infrastructure | Le tas Java de GreenMail, déjà à plus de 50 %, atteindra son maximum (`-Xmx`) dans moins d'une heure au rythme des 30 dernières minutes. |
| [TraficAnormal](TraficAnormal.md) | warning | application | Le trafic s'écarte de plus de 3 écarts-types de sa normale (heure qui précède les 15 dernières minutes), et de plus de 0,5 req/s, pendant 5 minutes. |
| [TraficInhabituelPourLHeure](TraficInhabituelPourLHeure.md) | warning | application | Le trafic est 3 fois supérieur, ou 3 fois inférieur, à celui de la même heure hier (et la semaine passée quand l'historique existe), pendant 15 minutes. |
| [ImapEnEchecRecent](ImapEnEchecRecent.md) | info | application | Alerte technique, jamais notifiée : au moins une sonde IMAP a échoué dans les 7 dernières minutes. |
