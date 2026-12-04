# Seccomp — Influence des codes d'erreur sur le durcissement des conteneurs

Recherche expérimentale sur le filtrage des appels système dans les conteneurs Linux avec Docker et seccomp.

**Auteurs :** Yasmina Bravo et Florian Le Galoudec  
**Cadre :** laboratoire de durcissement des systèmes — 16 heures de recherche, novembre–décembre 2026.  
**Axe :** réduction de surface et confinement.

## Contexte et objectif

Le durcissement d'un conteneur consiste notamment à limiter les appels système accessibles à ses applications. Cependant, un appel système utilisé lors d'une exécution n'est pas nécessairement indispensable à son fonctionnement : certaines applications disposent de mécanismes de repli ou tolèrent certaines erreurs.

Avec seccomp, il est possible d'interdire un appel système et de choisir le code d'erreur retourné à l'application. Nous nous sommes intéressés à deux codes Linux : `EPERM` (1, opération non permise) et `ENOSYS` (38, fonction non implémentée), dans notre environnement amd64.

**Problématique :**

> En quoi la stratégie de retour d'erreur de seccomp influence-t-elle les autorisations nécessaires au bon fonctionnement des applications conteneurisées ?

Notre hypothèse était qu'une stratégie différenciée permettrait de retirer davantage d'autorisations qu'une stratégie uniforme, tout en préservant les fonctionnalités et les garanties de sécurité des applications. L'expérimentation évalue les fonctionnalités définies, les refus effectifs et la conservation des autres règles ; elle ne permet pas de démontrer l'ensemble des garanties de sécurité.

## Démarche expérimentale

Nous avons commencé par observer les appels système avec `strace`, puis injecté des erreurs afin d'étudier les réactions des applications. Ces tests exploratoires nous ont permis de sélectionner quatre appels candidats.

| Application | Appels système étudiés | Finalité testée |
|---|---|---|
| GNU Coreutils `cp` 9.7 | `ioctl`, `copy_file_range` | Copier un fichier de 4 Mio à l'identique |
| SQLite 3.46.1 en mode WAL | `fchown`, `ftruncate` | Créer une base, insérer 1 000 lignes, contrôler son intégrité et relire les données |

Nous avons ensuite construit neuf profils seccomp par application à partir du profil Docker de référence fourni par Moby. Seules les règles des appels candidats varient. Durant la campagne finale, les refus sont appliqués par seccomp ; `strace` sert uniquement à observer les appels.

| Applications | Appels candidats | Profils | Exécutions |
|:---:|:---:|:---:|:---:|
| 2 | 4 | 18 | 72 |

La campagne comprend 54 essais principaux et 18 contrôles croisés entre les deux opérateurs. Chaque essai est réalisé dans un conteneur neuf, sans accès réseau externe. Les quatre observations de chaque configuration donnent le même résultat fonctionnel.

## Principaux résultats

| Appel système | Comportement observé après refus | Finalité atteinte |
|---|---|:---:|
| `ioctl` | Le clonage FICLONE échouait déjà naturellement ; `cp` utilise une autre méthode de copie. | Oui |
| `copy_file_range` | Repli vers `read` et `write`. | Oui |
| `fchown` | Erreur tolérée par SQLite dans le scénario étudié. | Oui |
| `ftruncate` | Échec de SQLite lors de la gestion de sa mémoire partagée. | Non |

| Application | Essais réussis | Essais en échec |
|---|---:|---:|
| `cp` | 36 | 0 |
| SQLite | 12 | 24 |

```mermaid
xychart-beta
    title "Nombre maximal d'autorisations candidates retirables"
    x-axis ["EPERM uniforme", "ENOSYS uniforme", "Choix par appel"]
    y-axis "Autorisations sur 4" 0 --> 4
    bar [3, 3, 3]
```

**Trois des quatre autorisations étudiées peuvent être retirées sans compromettre les fonctionnalités testées.** Cependant, nous obtenons le même maximum avec EPERM uniforme, ENOSYS uniforme ou la possibilité de choisir le code par appel (y compris les stratégies uniformes).

Notre hypothèse initiale n'est donc pas confirmée dans notre périmètre expérimental. Les profils strictement mixtes, qui imposent les deux erreurs simultanément sur des appels distincts, fonctionnent pour `cp` mais pas pour SQLite.

Ces résultats distinguent les appels utilisés des appels indispensables à une finalité donnée. Ils ne constituent ni une mesure de la réduction globale du risque ni une validation de ces profils pour un usage en production.

## Documentation

| Document | Contenu |
|---|---|
| [01 — Problématique et état de l'art](docs/01-problematique-et-etat-de-l-art.md) | Origine de la recherche, réorientation d'eBPF vers seccomp, littérature et hypothèse. |
| [02 — Protocole expérimental](docs/02-protocole-experimental.md) | Environnement, matrice des profils, critères fonctionnels et conditions de reproduction. |
| [03 — Journal technique](docs/03-journal-technique.md) | Commandes, observations, tests exploratoires et construction de la campagne. |
| [04 — Synthèse expérimentale](docs/04-synthese-experimentale.md) | Résultats, interprétation, confrontation aux sources, limites et perspectives. |

## Organisation du dépôt

```text
.
├── docs/                 # Documentation, environnement et manifeste SHA-256
├── experiments/          # Dockerfiles, scripts Python et exercice clone3
├── profiles/             # Profil Docker de référence et profils seccomp
├── results/              # Traces et 72 relevés de la campagne
└── seccomp-campagne/     # Lanceur commun, scripts de test et scénario SQL
```

Les principaux éléments techniques sont accessibles directement :

- [Génération des profils](experiments/generate-profiles.py) et [vérification des profils](experiments/verify-profiles.py).
- [Profil Docker de référence](profiles/docker-baseline.json), [profils cp](profiles/cp/) et [profils SQLite](profiles/sqlite/).
- [Lanceur commun](seccomp-campagne/run-seccomp-test), [test cp](seccomp-campagne/cp-test.sh), [test SQLite](seccomp-campagne/sqlite-test.sh) et [scénario SQL](seccomp-campagne/workload.sql).
- [Relevés cp](results/cp/) et [relevés SQLite](results/sqlite/), comprenant les répétitions principales et les contrôles croisés.

## Vérification et reproduction

Depuis la racine du dépôt, sur un environnement Linux disposant de Python 3 et de `sha256sum` :

```bash
python3 experiments/verify-profiles.py
sha256sum -c docs/campaign-sha256.txt
```

La première commande vérifie les 18 profils par rapport au profil de référence ; la seconde contrôle l'intégrité des 72 relevés expérimentaux. Elles ne nécessitent pas de relancer les conteneurs.

L'environnement utilisé repose sur Debian 13.8 (amd64), le noyau Linux 6.12.118+deb13-amd64, Docker Engine 29.10.1 et strace 6.13. L'inventaire détaillé figure dans [environment.txt](docs/environment.txt).

Pour relancer les expériences, consulter la section « Préparation pour une reproduction » du [protocole expérimental](docs/02-protocole-experimental.md#préparation-pour-une-reproduction). Les images originales ne sont pas incluses dans le dépôt. Les Dockerfiles permettent de reconstruire les environnements, mais toutes les dépendances ne sont pas figées. Le lanceur historique utilise les identifiants des images originales ; une reconstruction nécessite donc de vérifier les versions et, si nécessaire, d'adapter une copie du lanceur. Les nouveaux relevés doivent être conservés séparément des résultats d'origine.

## Limites et perspectives

Notre étude porte sur deux applications, quatre appels candidats et des scénarios fonctionnels définis. Le clonage FICLONE échoue naturellement dans notre environnement OverlayFS et SQLite s'exécute en root dans le conteneur. Ces conditions peuvent influencer les résultats. Aucune mesure de latence ou de réduction effective du risque n'a été réalisée.

Une suite possible serait de reproduire les tests sur d'autres systèmes de fichiers et avec des utilisateurs non privilégiés, puis d'étendre la démarche à d'autres applications et charges de travail.

En entreprise, cette approche pourrait contribuer à valider des profils seccomp plus restrictifs dans une chaîne DevSecOps, avant leur déploiement, en vérifiant que les fonctionnalités attendues restent disponibles.

## À propos de ce dépôt

Ce dépôt rassemble les ressources techniques issues de notre travail en binôme. Il constitue un complément aux cahiers de laboratoire individuels, qui conservent la chronologie, les observations et les contributions de chacun. La documentation a été consolidée après les séances pour faciliter la consultation ; les scripts, profils et relevés historiques sont conservés comme références de l'expérimentation.

L'utilisation de ChatGPT dans la démarche est décrite dans la section [Assistance à la recherche](docs/01-problematique-et-etat-de-l-art.md#9-assistance-à-la-recherche).

Les conditions de redistribution des profils Moby sont indiquées dans [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
