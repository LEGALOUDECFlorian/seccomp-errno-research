# Problématique et état de l’art

**Influence des stratégies de retour d’erreur seccomp sur le durcissement des applications conteneurisées**

## 1. Contexte et enjeux

Les conteneurs Linux partagent le noyau du système hôte. Les appels système constituent l’une des interfaces par lesquelles les applications accèdent aux ressources et aux fonctionnalités de ce noyau. Limiter les appels accessibles participe donc au durcissement des conteneurs, en complément des autres mécanismes d’isolation.

Seccomp permet d’appliquer des règles de filtrage aux appels système. L’enjeu est de réduire les autorisations accordées aux applications sans empêcher leur fonctionnement. Un appel autorisé et utilisé lors d’une exécution est-il pour autant indispensable ? Une application peut disposer de plusieurs moyens d’effectuer une même opération ou être capable de poursuivre son exécution malgré certaines erreurs.

En entreprise, cette question rejoint le principe du moindre privilège et la continuité de service. Un profil de sécurité plus restrictif doit pouvoir être validé avant son déploiement, notamment par des tests fonctionnels intégrés à une démarche DevSecOps.

## 2. De notre sujet initial à seccomp

Notre recherche a débuté le 30 novembre 2026 autour de l’axe « Réduction de surface et confinement ». Nous nous sommes d’abord intéressés à eBPF et aux problèmes de concurrence de type TOCTOU (*Time Of Check To Time Of Use*), qui peuvent apparaître lorsque des données changent entre leur vérification et leur utilisation.

Nous avions formulé une première problématique :

> Dans un conteneur confiné par une politique eBPF attachée aux tracepoints d'appels système, dans quelle proportion le blocage d'accès aux fichiers (openat) peut-il être contourné par concurrence mémoire en espace utilisateur (TOCTOU) ?

Cette formulation constituait une piste de recherche, non une démonstration de la capacité des tracepoints à bloquer les appels système. Les tracepoints servent à l’observation ; un mécanisme d’application de politique aurait dû être précisé pour étudier un refus effectif.

### Premières lectures

| Publication | Apport à notre réflexion |
|---|---|
| [Jia et al. — Programmable System Call Security with eBPF (2023)](https://arxiv.org/abs/2302.10366) | Difficultés de lecture sécurisée des arguments indirects des appels système dans les politiques utilisant eBPF. |
| [Bhattacharyya et al. — Midas: Systematic Kernel TOCTTOU Protection (2022)](https://www.usenix.org/conference/usenixsecurity22/presentation/bhattacharyya) | Protection contre les problèmes de doubles lectures de données issues de l’espace utilisateur. |
| [Guo et Zeng — Trace Me If You Can: Bypassing Linux Syscall Tracing (2022)](https://i.blackhat.com/USA-22/Wednesday/US-22-Guo-Trace-me-if-you-can.pdf) | Présentation technique montrant notamment un contournement du traçage de `openat` par TOCTOU. |
| [Houssel et al. — A Study of Kernel Telemetry Options for Security-Oriented Provenance (2026)](https://arxiv.org/abs/2608.11418v2) | Étude de la télémétrie du noyau, des arguments indirects et de leur observation en environnement conteneurisé. |

Les deux premières publications nous ont permis de mieux comprendre le problème. En poursuivant nos lectures, nous avons identifié des travaux très proches du mécanisme que nous souhaitions étudier. Le contournement du traçage ne démontre pas à lui seul celui d’une politique de blocage, mais la proximité des recherches existantes réduisait le périmètre dans lequel nous pouvions espérer apporter une contribution distincte.

Le 1er décembre, compte tenu du temps disponible (16 heures au total) et de notre volonté de ne pas simplement reproduire une démonstration existante, nous avons réorienté notre recherche. Deux pistes ont été envisagées : le vieillissement des politiques de confinement lors des mises à jour et l’influence de la gestion des erreurs sur le confinement seccomp. Nous avons retenu la seconde. Aucune campagne expérimentale TOCTOU n’a été menée.

## 3. État de l’art : corpus initial

La publication Confine constitue le point de départ scientifique de notre nouvelle orientation. Nous avons rapproché ses enseignements de ceux de travaux sur la disponibilité des applications et sur l’injection d’erreurs d’appels système.

### 3.1. Confine — génération de politiques restrictives

Ghavamnia, S., Palit, T., Benameur, A. et Polychronakis, M. (2020). *Confine: Automated System Call Policy Generation for Container Attack Surface Reduction*. RAID 2020, pp. 443–458. [Publication](https://www.usenix.org/conference/raid2020/presentation/ghavanmnia) · [PDF](https://www.usenix.org/system/files/raid20-ghavamnia.pdf) · [Code](https://github.com/shamedgh/confine).

Confine cherche à générer automatiquement des politiques seccomp restrictives sans dépendre d’un entraînement dynamique exhaustif. Une observation initiale des exécutables lancés dans le conteneur est complétée par une analyse statique des binaires et de leurs bibliothèques. Les auteurs soulignent notamment que des chemins rarement exécutés, comme les traitements d’erreurs, peuvent échapper à un profilage dynamique (§4–5). Les besoins peuvent également différer selon la bibliothèque C utilisée (§6.1).

Sur 150 images retenues, les auteurs rapportent 146 conteneurs fonctionnels dans leurs conditions de validation ; quatre cas présentent des difficultés d’extraction. Environ la moitié du corpus bénéficie du filtrage d’au moins 145 appels sur un référentiel de 326, avec une plage annoncée de 100 à 219 appels filtrés (§7.2). L’analyse associe aussi les restrictions à 51 CVE historiques supplémentaires (§7.3), sans que cela corresponde à 51 exploitations reproduites. La validation approfondie porte sur dix applications, ce qui ne garantit pas la couverture de tous les usages.

**Apport à notre projet :** Confine nous amène à nous interroger sur les autorisations réellement nécessaires. Notre étude ne cherche pas à reproduire sa génération automatique de profils, mais à examiner si le comportement d’une application face à un refus permet de retirer certaines autorisations et si le code d’erreur choisi change ce résultat.

### 3.2. ChaosOrca — comportement face aux erreurs

Simonsson, J., Zhang, L., Morin, B., Baudry, B. et Monperrus, M. (2021). *Observability and Chaos Engineering on System Calls for Containerized Applications in Docker*. [Prépublication arXiv v4](https://arxiv.org/abs/1907.13039v4) · [Code](https://github.com/KTH/royal-chaos/tree/master/chaosorca).

ChaosOrca combine observation et perturbation des appels système pour étudier la résilience de TTorrent, Nginx et Bookinfo sans modifier leur code. Les auteurs étudient notamment EACCES, EPERM, ENOENT, EIO, EINTR et ENOSYS ainsi que des délais. Ils évaluent le comportement applicatif en complément des métriques système.

Le tableau 4 rapporte, pour une perturbation de `open` dans Nginx sans délai, des réponses HTTP différentes : 403 avec EACCES, 404 avec ENOENT et 500 avec EPERM, ENOSYS ou EIO. La nature de l’erreur peut donc modifier le comportement visible, sans qu’ENOSYS soit systématiquement préférable.

**Apport à notre projet :** nous reprenons le principe d’observer les réactions aux erreurs, mais notre objectif est différent : comparer le nombre d’autorisations pouvant être retirées d’un profil seccomp, et non mesurer uniquement la résilience face aux perturbations.

### 3.3. Phoebe — choix des perturbations et validation fonctionnelle

Zhang, L., Morin, B., Baudry, B. et Monperrus, M. (2021). *Maximizing Error Injection Realism for Chaos Engineering with System Calls*. [Prépublication arXiv v7](https://arxiv.org/abs/2006.04444v7) · [Code](https://github.com/KTH/royal-chaos/tree/master/phoebe).

Phoebe observe les erreurs naturelles pour construire des modèles définis par un appel système, un code d’erreur et une fréquence. Les auteurs utilisent des critères comportementaux propres aux applications étudiées, HedWig et TTorrent. Ils rapportent 84 millions d’invocations naturellement en échec, concernant 23 appels distincts, et respectivement 32 et 33 modèles d’erreurs synthétisés. La JVM peut elle-même produire ou traiter certaines erreurs (§V.C), ce qui complique leur attribution.

**Apport à notre projet :** sélectionner explicitement les erreurs, contrôler l’environnement logiciel et définir des critères fonctionnels propres à chaque application. Contrairement à Phoebe, nos refus sont déterministes : nous ne cherchons pas à simuler une fréquence de panne en production.

### 3.4. Optimus — compromis entre restriction et disponibilité

Yang, S., Kang, B. B. et Nam, J. (2024). *Optimus: association-based dynamic system call filtering for container attack surface reduction*. Journal of Cloud Computing, 13, article 71. [DOI](https://doi.org/10.1186/s13677-024-00639-3).

Optimus associe surveillance eBPF, analyse d’associations entre appels système et génération de profils. Lorsqu’un besoin nouveau est identifié, sa validation peut nécessiter une décision humaine. Le renouvellement des conteneurs permet d’appliquer les nouveaux profils, plutôt que de rendre directement plus permissif un filtre déjà installé. Sur 71 images, les auteurs annoncent 25 % d’appels supplémentaires filtrés par rapport aux approches statiques comparées.

**Apport à notre projet :** cette publication illustre le compromis entre moindre privilège et disponibilité lorsque les besoins applicatifs évoluent. Nous étudions un autre levier : la possibilité de conserver une restriction en adaptant l’erreur retournée, sans modifier l’application ni renouveler dynamiquement sa politique en cours d’exécution.

## 4. Du comportement applicatif à la politique de refus

Les lectures précédentes nous ont amenés à rapprocher deux dimensions : la restriction des appels système et le comportement des applications lorsqu’un appel échoue.

La documentation de seccomp confirme que l’action `SECCOMP_RET_ERRNO` empêche l’exécution de l’appel ciblé et communique une erreur au processus. La configuration OCI permet notamment de spécifier cette erreur avec `errnoRet`.

Nous avons retenu deux codes :

| Code | Valeur dans notre environnement x86-64 | Signification |
|---|---:|---|
| `EPERM` | 1 | Opération non permise |
| `ENOSYS` | 38 | Fonction non implémentée |

Dans les deux cas, seccomp interdit l’appel. Cependant, une application peut interpréter ENOSYS comme l’absence d’une fonctionnalité et utiliser une autre méthode, alors qu’EPERM peut entraîner une réaction différente.

Les discussions autour de `clone3` dans runc et glibc illustrent un cas déjà connu : lorsque glibc reçoit ENOSYS, elle peut utiliser `clone` à la place, tandis qu’EPERM peut empêcher la création du thread. Nous avons reproduit ce comportement lors d’un exercice préparatoire, décrit dans le [journal technique](03-journal-technique.md). Docker utilisait déjà ce retour ENOSYS pour `clone3` dans notre environnement ; il ne s’agit donc ni d’une découverte ni d’une amélioration démontrée du profil Docker.

L’existence de stratégies différenciées dans des implémentations comme Chromium et systemd confirme également que le principe n’est pas nouveau en lui-même.

### Références techniques de cadrage

- [Linux Kernel — Seccomp BPF](https://docs.kernel.org/userspace-api/seccomp_filter.html) et [seccomp(2)](https://man7.org/linux/man-pages/man2/seccomp.2.html) : fonctionnement des filtres et actions de refus.
- [Docker — Seccomp security profiles](https://docs.docker.com/engine/security/seccomp/) et [OCI Runtime Specification — Linux configuration](https://github.com/opencontainers/runtime-spec/blob/main/config-linux.md) : configuration des profils.
- [runc — issue #2151](https://github.com/opencontainers/runc/issues/2151), [OCI — issue #1266](https://github.com/opencontainers/runtime-spec/issues/1266) et [glibc — discussion clone3](https://sourceware.org/pipermail/libc-alpha/2021-July/129507.html) : compatibilité des codes de refus.
- [Chromium — baseline policy](https://chromium.googlesource.com/chromium/src.git/+/refs/heads/main/sandbox/linux/seccomp-bpf-helpers/baseline_policy.cc) et [systemd — nspawn-seccomp.c](https://github.com/systemd/systemd/blob/main/src/nspawn/nspawn-seccomp.c) : exemples d’implémentations à mettre en perspective.

## 5. Problématique et hypothèse

### Problématique retenue

> En quoi la stratégie de retour d'erreur de seccomp influence-t-elle les autorisations nécessaires au bon fonctionnement des applications conteneurisées ?

### Hypothèse réfutable

> Une stratégie différenciée de retour d'erreur seccomp permet de réduire le nombre d'appels système autorisés, tout en préservant les fonctionnalités et les garanties de sécurité des applications conteneurisées, par rapport à une stratégie uniforme.

Nous cherchons à comparer les autorisations pouvant être retirées avec EPERM uniquement, ENOSYS uniquement, puis en laissant le choix du code d’erreur pour chaque appel candidat.

La comparaison porte sur les fonctionnalités effectivement testées et sur la conservation des autres règles de confinement. Elle ne constitue pas une validation exhaustive des garanties de sécurité mentionnées dans l’hypothèse. Le nombre d’autorisations retirées n’est pas une mesure directe du risque.

## 6. Délimitation de notre expérimentation

Nous avons retenu deux applications existantes, sans modifier leur code : GNU Coreutils `cp` et SQLite. Nous recherchions des scénarios courts, reproductibles et dont la finalité pouvait être vérifiée.

`cp` présente plusieurs méthodes de copie et des mécanismes de repli. SQLite en mode WAL (*Write-Ahead Logging*) permet d’étudier des contraintes différentes, notamment la gestion des fichiers auxiliaires, des transactions et de la persistance des données. Dans ce mode, les modifications sont inscrites dans le journal WAL avant leur report dans la base principale lors d’un checkpoint.

La consultation de leurs documentations a orienté la sélection des applications. Les observations et injections exploratoires avec `strace` nous ont ensuite permis de retenir deux appels candidats pour chacune :

| Application | Appels candidats | Finalité vérifiée |
|---|---|---|
| `cp` | `ioctl`, `copy_file_range` | Copier un fichier à l’identique. |
| SQLite | `fchown`, `ftruncate` | Créer et remplir une base, vérifier son intégrité et relire les données après réouverture. |

Nous sommes ensuite passés de la simulation d’erreurs à des restrictions effectives avec seccomp. Le [protocole expérimental](02-protocole-experimental.md) présente la matrice des profils et les critères de validation ; le [journal technique](03-journal-technique.md) retrace les observations et les choix ayant conduit à ce dispositif.

Le choix raisonné des applications et des candidats permet d’étudier des comportements contrastés, mais ne permet pas d’estimer la fréquence générale des mécanismes de repli ou de tolérance aux refus.

## 7. Mise en perspective complémentaire

Les références suivantes complètent l’état de l’art consolidé. Nous distinguons leur apport à l’interprétation des résultats du corpus ayant servi au cadrage initial. Chestnut et Sysfilter figurent également dans le cahier de notre binôme à la séance du 1er décembre ; leur analyse détaillée et leur confrontation à notre campagne apparaissent dans les compléments du 3 décembre. Nous ne leur attribuons pas rétroactivement de décisions expérimentales non documentées.

### Génération de profils et couverture fonctionnelle

- **Chestnut — Canella, C., Werner, M., Gruss, D. et Schwarz, M. (2021).** *Automating Seccomp Filter Generation for Linux Applications*. CCSW, pp. 139–151. [DOI](https://doi.org/10.1145/3474123.3486762). Combine analyse statique et affinage dynamique facultatif. Sur 18 applications, les auteurs rapportent en moyenne 86,5 % d’appels bloqués par leur méthode compilateur et 82,5 % par leur méthode binaire, dans leur référentiel. SQLite figure dans l’évaluation. La couverture des suites de tests est un élément essentiel de la validation.
- **Sysfilter — DeMarinis, N., Williams-King, K., Jin, D., Fonseca, R. et Kemerlis, V. P. (2020).** *sysfilter: Automated System Call Filtering for Commodity Software*. RAID, pp. 459–474. [PDF](https://www.usenix.org/system/files/raid20-demarinis.pdf). Extrait statiquement des appels potentiellement nécessaires à partir des binaires et dépendances. Les auteurs évaluent 411 binaires, notamment GNU Coreutils et SQLite, avec environ 38 500 tests. Le filtre présenté utilise une action de terminaison plutôt qu’une comparaison d’errno.
- **BeaCon — Kang, H., Marin, E., You, M., Perino, D., Shin, S. et Kim, J. (2026).** *BeaCon: Automatic container policy generation using environment-aware dynamic analysis*. Computers & Security, 162, 104789. [DOI](https://doi.org/10.1016/j.cose.2025.104789) · [Prépublication étudiée](https://arxiv.org/html/2512.00414v1). Explore plusieurs environnements et charges pour améliorer la couverture du profilage. L’amélioration moyenne de 16,5 % annoncée concerne les quinze conteneurs présentant les meilleurs gains, et non tout le corpus. Nos répétitions dans une même VM ne remplacent pas cette diversification des usages.

### Évaluation de la sécurité

- **Hela — Li, S., Zhou, J., Li, X., Meng, W., Gong, B. et Hu, J. (2026).** *Hela: A System Call Restriction Framework for Protecting the Entire Containers Lifecycle*. IEEE Transactions on Cloud Computing, 14(2), 967–984. [DOI](https://doi.org/10.1109/TCC.2026.3677796). Étudie des restrictions adaptées aux phases du cycle de vie des conteneurs. Son indicateur ASES pondère notamment les appels selon des associations historiques avec des CVE et leur gravité. Cette approche montre l’intérêt de distinguer nombre d’appels filtrés et exposition estimée aux vulnérabilités.
- **Lin, X., Lei, L., Wang, Y., Jing, J., Sun, K. et Zhou, Q. (2018).** *A Measurement Study on Linux Container Security: Attacks and Countermeasures*. ACSAC, pp. 418–429. [DOI](https://doi.org/10.1145/3274694.3274720). Les auteurs évaluent les interactions des mécanismes de protection des conteneurs ; 50 des 88 exploits sélectionnés restent efficaces sur leur plateforme Docker 17.09.1-ce par défaut. Ce résultat est propre à leur environnement historique. Notre expérimentation ne mesure pas la résistance aux exploits.

### Injection de fautes et interprétation du comportement

- **Natella, R., Cotroneo, D. et Madeira, H. S. (2016).** *Assessing Dependability with Software Fault Injection: A Survey*. ACM Computing Surveys, 48(3), article 44. [DOI](https://doi.org/10.1145/2841425). Distingue faute, erreur interne et défaillance observable. La sélection des perturbations et des charges conditionne l’interprétation ; une exécution fonctionnellement réussie n’exclut pas des conséquences latentes. Cette distinction éclaire également nos essais combinés de refus.

### Sources techniques d’interprétation

L’analyse approfondie des sources de [GNU Coreutils 9.7 (`copy.c`)](https://github.com/coreutils/coreutils/blob/v9.7/src/copy.c) et de [SQLite 3.46.1 (`os_unix.c`)](https://github.com/sqlite/sqlite/blob/version-3.46.1/src/os_unix.c) a été menée après la campagne. Elle permet de rapprocher les mécanismes implémentés des traces recueillies. Le [rapport Rsync #1033](https://github.com/RsyncProject/rsync/issues/1033) fournit également un exemple de difficulté dans un chemin de repli ; nous n’avons pas reproduit ce cas.

Les résultats de cette analyse figurent dans la [synthèse expérimentale](04-synthese-experimentale.md).

## 8. Positionnement et portée

Notre démarche se situe à la croisée des travaux sur la génération de profils restrictifs et de ceux sur la réaction des applications aux erreurs système. Nous ne cherchons ni à découvrir les mécanismes de repli existants ni à proposer une nouvelle méthode de génération automatique de profils. Nous comparons le degré de restriction atteignable selon les stratégies de retour d’erreur, sur des scénarios fonctionnels définis.

La littérature consultée ne suffit pas à établir une nouveauté absolue. Nous n’avons pas exécuté les outils de génération de profils étudiés ni comparé directement leurs politiques aux nôtres.

Dans la campagne menée le 2 décembre, nous avons constaté que trois des quatre autorisations candidates pouvaient être retirées sans échec des fonctionnalités testées, mais que le choix différencié des codes d’erreur n’apportait pas de gain supplémentaire par rapport aux stratégies uniformes. Notre hypothèse n’est donc pas confirmée dans ce périmètre. Ce résultat n’exclut pas un intérêt de cette approche pour d’autres applications ou environnements.

L’intérêt pratique de notre travail réside dans la distinction entre un appel observé et une autorisation indispensable, ainsi que dans la démarche de validation des restrictions avant leur déploiement. La [synthèse expérimentale](04-synthese-experimentale.md) détaille les résultats et leurs limites.

## 9. Assistance à la recherche

Nous avons utilisé ChatGPT pour assister la recherche documentaire, la formulation des pistes de recherche, la structuration du protocole, la préparation des scripts et l’interprétation des observations. Les décisions expérimentales, les exécutions et la confrontation aux résultats relèvent du travail du binôme. Les relevés et les sources sont les références de nos conclusions.
