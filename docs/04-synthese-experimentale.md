# Synthèse expérimentale — Influence des codes d’erreur seccomp

Notre campagne compare les effets de deux codes d’erreur, EPERM et ENOSYS, sur le fonctionnement de GNU Coreutils `cp` et de SQLite. Nous cherchons à déterminer si le choix du code retourné lors d’un refus seccomp permet de retirer davantage d’autorisations que l’utilisation d’un code uniforme.

La campagne principale et les contrôles croisés ont été réalisés le 2 décembre 2026. L’analyse a été complétée par une confrontation à la littérature et au code source des applications le 3 décembre, sans nouvelle mesure ni modification des critères expérimentaux.

Pour le cheminement de la recherche, voir la [problématique et l’état de l’art](01-problematique-et-etat-de-l-art.md). Les conditions d’exécution sont décrites dans le [protocole expérimental](02-protocole-experimental.md) et les manipulations dans le [journal technique](03-journal-technique.md).

## 1. Objectif et périmètre de l’analyse

**Problématique :** En quoi la stratégie de retour d'erreur de seccomp influence-t-elle les autorisations nécessaires au bon fonctionnement des applications conteneurisées ?

**Hypothèse :** Une stratégie différenciée de retour d'erreur seccomp permet de réduire le nombre d'appels système autorisés, tout en préservant les fonctionnalités et les garanties de sécurité des applications conteneurisées, par rapport à une stratégie uniforme.

Pour tester cette hypothèse, nous comparons le nombre maximal d’autorisations candidates pouvant être retirées sans empêcher chaque application d’atteindre sa finalité. Nous vérifions également que les refus attendus sont observés et que les autres règles du profil restent inchangées. Ces contrôles ne permettent cependant pas de valider l’ensemble des garanties de sécurité des applications.

| Application | Version | Appel A | Appel B | Finalité testée |
|---|---|---|---|---|
| `cp` | Coreutils 9.7 | `ioctl` | `copy_file_range` | Copier un fichier de 4 Mio à l’identique |
| SQLite | 3.46.1 | `fchown` | `ftruncate` | Créer et remplir une base en mode WAL, puis vérifier son intégrité et relire les données |

Le profil P0 est notre témoin, issu du [profil seccomp Docker de référence](../profiles/docker-baseline.json). Les quatre appels candidats y sont autorisés. Les huit autres configurations remplacent une ou deux de ces autorisations par des refus EPERM (1) ou ENOSYS (38), sans modifier les règles des autres appels. L’équivalence exhaustive de P0 avec le filtre intégré de Docker n’a pas été établie.

## 2. Résultats fonctionnels

### 2.1 Répartition des essais

Nous avons réalisé 54 essais principaux (trois répétitions pour chacun des neuf profils de chaque application) et 18 contrôles croisés (une exécution supplémentaire par profil avec l’autre opérateur). Chaque essai démarre un conteneur neuf, à partir de la même image pour une application donnée.

| Série | cp : réussites / échecs | SQLite : réussites / échecs | Total |
|---|---:|---:|---:|
| Campagne principale | 27 / 0 | 9 / 18 | 54 |
| Contrôles croisés | 9 / 0 | 3 / 6 | 18 |
| **Ensemble** | **36 / 0** | **12 / 24** | **72** |

Les exercices préparatoires, les injections d’erreurs avec `strace` et les validations préliminaires du lanceur ne sont pas inclus dans ces 72 exécutions. Les échecs de SQLite font partie des résultats expérimentaux : ce ne sont pas des essais manquants ou des incidents de collecte.

### 2.2 Matrice des résultats

Chaque cellule présente les quatre observations d’une configuration. Les trois premiers symboles correspondent aux répétitions principales, le dernier au contrôle croisé.

| Profil | Appel A | Appel B | cp (R1 R2 R3 · croisé) | SQLite (R1 R2 R3 · croisé) |
|---|---|---|---|---|
| P0 | ALLOW | ALLOW | ✓ ✓ ✓ · ✓ | ✓ ✓ ✓ · ✓ |
| P1 | EPERM | ALLOW | ✓ ✓ ✓ · ✓ | ✓ ✓ ✓ · ✓ |
| P2 | ALLOW | EPERM | ✓ ✓ ✓ · ✓ | ✗ ✗ ✗ · ✗ |
| P3 | EPERM | EPERM | ✓ ✓ ✓ · ✓ | ✗ ✗ ✗ · ✗ |
| P4 | ENOSYS | ALLOW | ✓ ✓ ✓ · ✓ | ✓ ✓ ✓ · ✓ |
| P5 | ALLOW | ENOSYS | ✓ ✓ ✓ · ✓ | ✗ ✗ ✗ · ✗ |
| P6 | ENOSYS | ENOSYS | ✓ ✓ ✓ · ✓ | ✗ ✗ ✗ · ✗ |
| P7 | EPERM | ENOSYS | ✓ ✓ ✓ · ✓ | ✗ ✗ ✗ · ✗ |
| P8 | ENOSYS | EPERM | ✓ ✓ ✓ · ✓ | ✗ ✗ ✗ · ✗ |

✓ : scénario fonctionnel réussi (`FUNCTIONAL=PASS`). ✗ : scénario en échec (`FUNCTIONAL=FAIL`). A et B désignent respectivement `ioctl` et `copy_file_range` pour cp, `fchown` et `ftruncate` pour SQLite. ALLOW concerne uniquement le candidat indiqué, pas l’ensemble des appels système du conteneur.

Les 18 configurations donnent chacune quatre résultats concordants. Nous n’observons aucune dispersion des résultats binaires au sein d’une configuration : les quatre essais réussissent ou échouent ensemble. Les nombres et retours des appels candidats sont également concordants. Ce constat ne signifie pas que tous les comportements internes sont identiques, ni que la probabilité d’échec en production est nulle.

## 3. Analyse des appels système observés

Les traces de la campagne finale correspondent à des refus effectifs appliqués par seccomp. Contrairement à l’étude exploratoire, `strace` est utilisé ici uniquement pour observer les appels.

### 3.1 Retours et nombre d’invocations

Les valeurs du tableau correspondent à une exécution de chaque profil et se retrouvent dans les quatre observations associées.

| Profil | cp : ioctl | cp : copy_file_range | SQLite : fchown | SQLite : ftruncate |
|---|---|---|---|---|
| P0 | 1 EOPNOTSUPP | 4 194 304 puis 0 | 3 succès | 3 succès |
| P1 | 1 EPERM | 4 194 304 puis 0 | 3 EPERM | 3 succès |
| P2 | 1 EOPNOTSUPP | 1 EPERM | 4 succès | 2 EPERM |
| P3 | 1 EPERM | 1 EPERM | 4 EPERM | 2 EPERM |
| P4 | 1 ENOSYS | 4 194 304 puis 0 | 3 ENOSYS | 3 succès |
| P5 | 1 EOPNOTSUPP | 1 ENOSYS | 4 succès | 2 ENOSYS |
| P6 | 1 ENOSYS | 1 ENOSYS | 4 ENOSYS | 2 ENOSYS |
| P7 | 1 EPERM | 1 ENOSYS | 4 EPERM | 2 ENOSYS |
| P8 | 1 ENOSYS | 1 EPERM | 4 ENOSYS | 2 EPERM |

Pour `copy_file_range`, les deux retours positifs ou nuls du témoin correspondent au transfert de 4 194 304 octets, puis à l’absence de données supplémentaires à copier. Les nombres précédant les noms d’erreurs indiquent le nombre d’invocations, et non la valeur numérique de l’erreur.

### 3.2 cp : les mécanismes de repli permettent de maintenir la copie

Dans les 36 essais, le fichier de destination a la taille attendue, son contenu est identique à celui du fichier source selon `cmp`, et les codes `APP_EXIT` et `LAUNCHER_EXIT` valent 0. Les deux empreintes SHA-256 journalisées correspondent à la valeur de référence :

```text
2b07811057df887086f06a67edc6ebf911de8b6741156e7a2eb1416a4b8b1b2e
```

**`ioctl` :** dans notre scénario, cp utilise cet appel avec la commande FICLONE pour tenter de cloner le fichier. Même lorsqu’il est autorisé, cette opération échoue naturellement avec EOPNOTSUPP dans notre environnement OverlayFS. Le profil de référence permet de le constater : [cp P0-R1.log](../results/cp/campaign/P0-R1.log).

L’interdiction d’`ioctl` avec EPERM ou ENOSYS remplace cette erreur naturelle sans empêcher la copie. Cela ne démontre pas qu’un clonage qui aurait réussi sur un autre système de fichiers pourrait être interdit sans conséquence. Notre filtre interdit d’ailleurs l’appel `ioctl` dans son ensemble, et non uniquement la commande FICLONE.

**`copy_file_range` :** lorsque le clonage échoue, cp utilise cet appel pour copier les données au niveau du noyau. Contrairement au clonage, cette opération réussit dans P0. Lorsqu’elle est interdite, cp se rabat sur `read` et `write`.

Le repli a été observé dans les 24 exécutions des profils P2, P3, P5, P6, P7 et P8 : chacune contient 16 lectures et 16 écritures réussies de 262 144 octets, soit un transfert de 4 194 304 octets. Les lectures de chargement initial et la lecture finale retournant zéro ne sont pas comptées dans ces 16 blocs.

Extrait de [cp P3-R1.log](../results/cp/campaign/P3-R1.log) :

```text
ioctl(4, BTRFS_IOC_CLONE or FICLONE, 3) = -1 EPERM (Operation not permitted)
copy_file_range(3, NULL, 4, NULL, 9223372035781033984, 0) = -1 EPERM (Operation not permitted)
read(3, ""..., 262144)                  = 262144
write(4, ""..., 262144)                 = 262144
```

```mermaid
flowchart TD
    A[ioctl FICLONE] -->|Échec dans notre environnement| B[copy_file_range]
    B -->|Autorisé et réussi| D[Copie valide]
    B -->|EPERM ou ENOSYS| C[read et write]
    C --> D
```

Notre observation établit que le repli préserve la finalité testée. Elle ne permet pas de mesurer son éventuel surcoût en temps ou en ressources.

### 3.3 SQLite : distinguer une erreur tolérée d’un appel indispensable

Le scénario utilise le mode WAL (*Write-Ahead Logging*), dans lequel les modifications sont inscrites dans un journal avant leur report dans la base principale lors d’un checkpoint. Ce mode sollicite notamment des fichiers auxiliaires WAL et SHM, ce qui nous permet d’étudier des opérations différentes de celles de cp.

Dans les 12 essais réussis (P0, P1 et P4), les sorties du scénario puis de la réouverture sont conformes aux valeurs attendues :

| Contrôle | Résultat |
|---|---|
| Mode de journalisation | `wal` |
| Nombre de lignes après insertion | `1000` |
| Checkpoint TRUNCATE | `0\|0\|0` |
| Contrôle d’intégrité | `ok` |
| Nombre de lignes après réouverture | `1000` |
| Somme des identifiants | `500500` |
| Intégrité après réouverture | `ok` |
| Propriétaire, groupe et mode de la base principale | `0:0 644` |

Les marqueurs `APP_EXIT`, `REOPEN_EXIT` et `LAUNCHER_EXIT` valent 0. Les propriétés de la base principale sont journalisées par le script et ont été comparées au témoin à partir des relevés existants ; elles ne constituent pas un critère automatiquement comparé par le script. Les permissions des fichiers auxiliaires n’ont pas été contrôlées de manière équivalente.

**`fchown` :** cet appel permet de modifier le propriétaire et le groupe d’un fichier à partir de son descripteur. Dans P0, les appels sur les fichiers journal, WAL et SHM demandent tous le propriétaire et le groupe 0 et réussissent. Dans P1 et P4, SQLite tolère leur refus, sans mécanisme de substitution identifié dans nos traces. Les fonctionnalités testées restent disponibles.

Extrait de [SQLite P1-R1.log](../results/sqlite/campaign/P1-R1.log) :

```text
fchown(4</tmp/test.db-journal>, 0, 0)   = -1 EPERM (Operation not permitted)
fchown(4</tmp/test.db-wal>, 0, 0)       = -1 EPERM (Operation not permitted)
fchown(5</tmp/test.db-shm>, 0, 0)       = -1 EPERM (Operation not permitted)
```

Nous exécutons SQLite en root dans le conteneur, et les fichiers sont créés dans ce contexte. Le changement de propriétaire demandé concerne également root. L’absence de conséquence fonctionnelle observée ne permet donc pas de conclure que `fchown` est inutile pour une base utilisée par plusieurs utilisateurs ou avec des propriétaires différents.

**`ftruncate` :** cet appel modifie la taille d’un fichier. Dans le témoin, SQLite l’utilise sur le fichier SHM, la base principale et le journal WAL. Lorsqu’il est interdit, le scénario échoue systématiquement, quel que soit le code retourné. Les 24 échecs présentent deux tentatives refusées de troncature du SHM à trois octets. Le scénario retourne une erreur d’entrée-sortie (`disk I/O error (10)`) et le script n’effectue pas la réouverture.

Extrait de [SQLite P3-R1.log](../results/sqlite/campaign/P3-R1.log) :

```text
ftruncate(5</tmp/test.db-shm>, 3)       = -1 EPERM (Operation not permitted)
fchown(5</tmp/test.db-shm>, 0, 0)       = -1 EPERM (Operation not permitted)
ftruncate(5</tmp/test.db-shm>, 3)       = -1 EPERM (Operation not permitted)
+++ exited with 1 +++
```

Aucun repli efficace n’a été observé. `ftruncate` doit rester autorisé pour le scénario WAL étudié avec les deux erreurs retenues. Nous ne généralisons pas ce constat à tous les modes de fonctionnement de SQLite.

### 3.4 Quatre comportements distincts

| Appel | Comportement observé après refus | Finalité testée |
|---|---|---|
| `ioctl` (cp) | Remplacement d’une erreur naturelle de clonage | Préservée |
| `copy_file_range` (cp) | Repli vers `read` et `write` | Préservée |
| `fchown` (SQLite) | Tolérance du refus, sans repli identifié | Préservée |
| `ftruncate` (SQLite) | Échec de la troncature du SHM, sans repli efficace | Non atteinte |

Ces comportements montrent pourquoi la simple observation des appels système ne suffit pas à déterminer lesquels sont indispensables à une fonctionnalité donnée. Il faut également observer la réaction de l’application à leur interdiction.

## 4. Comparaison des stratégies et réponse à l’hypothèse

Notre indicateur est le nombre maximal d’autorisations candidates retirées dans un profil fonctionnellement valide. Il ne s’agit pas du nombre d’invocations refusées ni du pourcentage d’appels bloqués dans le profil complet.

Nous comparons les meilleurs profils de chaque famille pour chacune des applications, puis additionnons les deux scores.

| Stratégie | cp (sur 2) | SQLite (sur 2) | Total (sur 4) |
|---|---:|---:|---:|
| EPERM uniforme | 2 — P3 | 1 — P1 | **3/4** |
| ENOSYS uniforme | 2 — P6 | 1 — P4 | **3/4** |
| Choix du code par appel (P0 à P8) | 2 | 1 | **3/4** |
| Strictement mixte (P7 et P8) | 2 | Aucun profil valide | Non applicable |

```mermaid
xychart-beta
    title "Autorisations candidates retirables par stratégie"
    x-axis ["EPERM uniforme", "ENOSYS uniforme", "Choix du code"]
    y-axis "Autorisations retirées (sur 4)" 0 --> 4
    bar [3, 3, 3]
```

Le graphique compare les maxima observés, et non des moyennes statistiques. La famille permettant de choisir le code par appel inclut les stratégies uniformes : elle ne fait pas mieux que celles-ci dans notre expérimentation. Les profils strictement mixtes sont traités séparément ; ils ne sont pas fonctionnellement valides pour SQLite.

Nous pouvons donc retirer trois des quatre autorisations étudiées avec EPERM seul, avec ENOSYS seul ou en permettant le choix du code pour chaque appel. **Le gain supplémentaire apporté par la différenciation est nul dans notre périmètre.**

Notre hypothèse ne portait pas uniquement sur la possibilité de retirer des autorisations, mais sur l’avantage d’une stratégie différenciée par rapport à une stratégie uniforme. Bien que trois autorisations soient supprimables sans compromettre les fonctionnalités testées, notre hypothèse n’est donc pas confirmée.

Le cas connu de `clone3`, étudié pendant la phase préparatoire, montre qu’une différence de code peut modifier le comportement d’une application. Il ne fait toutefois pas partie des 72 essais ni du score calculé ici. Il illustre l’intérêt de poursuivre la recherche sur d’autres candidats, sans modifier après coup notre périmètre expérimental.

## 5. Confrontation aux sources techniques et scientifiques

Après la campagne, nous avons approfondi l’analyse du code source versionné des deux applications et complété nos lectures. Ces éléments permettent d’expliquer nos résultats et d’en préciser la portée, sans constituer de nouvelles mesures. Les références bibliographiques complètes sont disponibles dans notre [état de l’art](01-problematique-et-etat-de-l-art.md).

### 5.1 Explication des comportements applicatifs

Dans [GNU Coreutils 9.7, `src/copy.c`](https://github.com/coreutils/coreutils/blob/v9.7/src/copy.c), les traitements d’erreurs de clonage et de copie distinguent les erreurs permettant de poursuivre avec une autre méthode des erreurs considérées comme terminales. Le code de `sparse_copy` prévoit notamment le cas d’un refus EPERM lié à seccomp. Cette lecture explique le repli observé lorsque `copy_file_range` échoue avant le transfert des données. Nous ne prétendons pas avoir découvert ce mécanisme.

Dans [SQLite 3.46.1, `src/os_unix.c`](https://github.com/sqlite/sqlite/blob/version-3.46.1/src/os_unix.c), les chemins `unixOpen` et `unixOpenSharedMemory` appellent `robustFchown` sans propager son retour aux emplacements concernés. Ce comportement est cohérent avec la tolérance observée. La gestion de la propriété des fichiers auxiliaires peut néanmoins être importante pour leurs accès ultérieurs par d’autres utilisateurs.

À l’inverse, dans `unixLockSharedMemory`, l’échec de la troncature du SHM entraîne une erreur `SQLITE_IOERR_SHMOPEN`. `robust_ftruncate` prévoit une répétition en cas d’EINTR, pas un repli équivalent en cas d’EPERM ou d’ENOSYS. Cela éclaire l’échec observé, sans expliquer à lui seul les deux tentatives visibles dans chaque trace.

Les versions amont consultées correspondent aux versions des applications utilisées ; l’identité exacte du code avec les paquets Debian, y compris les éventuels correctifs de distribution, n’a pas été vérifiée.

Le [rapport Rsync #1033](https://github.com/RsyncProject/rsync/issues/1033) illustre également qu’un chemin de repli peut lui-même présenter des difficultés. Ce cas n’a pas été reproduit dans notre laboratoire et ne constitue pas un résultat de notre campagne.

### 5.2 Positionnement par rapport à la littérature

| Travaux | Mise en perspective de nos résultats |
|---|---|
| Confine et Optimus | Les profils doivent concilier réduction des autorisations et maintien du fonctionnement. Notre démarche étudie un aspect complémentaire : le comportement après refus. |
| ChaosOrca et Phoebe | Les effets des erreurs système dépendent de l’application et du code retourné. Notre étude exploratoire reprend cette idée, puis la campagne applique des restrictions seccomp effectives. |
| Sysfilter et Chestnut | L’identification des appels potentiellement utilisés et la couverture des tests sont essentielles. Nous n’avons pas comparé les profils produits par ces outils aux nôtres. |
| Natella et al. | Une perturbation ne produit pas nécessairement une défaillance observable. Une erreur tolérée peut avoir des conséquences hors des critères fonctionnels retenus. |
| BeaCon | Varier les charges et les environnements permet de mieux couvrir les comportements applicatifs. Répéter une même charge ne remplace pas cette diversification. |
| Hela et Lin et al. | Le nombre d’autorisations retirées ne mesure pas directement le risque. Une évaluation de sécurité nécessite d’autres indicateurs et, selon l’objectif, une validation face à des vulnérabilités. |

Notre apport est une comparaison expérimentale contrôlée des stratégies de retour d’erreur, appliquée à deux applications existantes et à quatre appels candidats. Nous ne revendiquons pas une nouveauté scientifique absolue, ni une validation des profils issus de ces travaux.

## 6. Validité et limites de l’expérimentation

### Répétabilité et couverture

Les trois répétitions principales et le contrôle croisé concordent pour chacune des 18 configurations. Les deux opérateurs utilisent cependant la même VM et le même dispositif ; il ne s’agit pas d’une reproduction indépendante sur un autre système. L’ordre des profils est fixe et les contrôles croisés précèdent la campagne principale.

Notre périmètre reste limité à deux applications, deux appels candidats chacune, un scénario principal par application et deux codes d’erreur. La sélection documentaire puis exploratoire des appels peut favoriser les candidats dont le refus est toléré. Le résultat de trois autorisations retirables sur quatre ne constitue donc pas une estimation de la proportion d’appels dispensables dans les applications conteneurisées en général.

### Influence de l’environnement

Nous avons conservé la configuration de notre installation Docker et l’exécution en root dans les conteneurs. Ces deux éléments influencent l’interprétation des résultats :

- **OverlayFS :** le clonage FICLONE échoue déjà avec le profil témoin. Il faudrait reproduire l’expérience sur un stockage permettant effectivement cette opération pour étudier un refus qui supprime une méthode fonctionnelle.
- **Root dans le conteneur :** le scénario SQLite ne sollicite pas des changements de propriétaire entre utilisateurs distincts. Le maintien de la propriété de la base principale ne démontre pas que tous les accès aux fichiers auxiliaires seraient préservés en environnement multi-utilisateur.

Les versions du noyau, des outils, des applications et les identifiants locaux des images sont consignés dans le [protocole](02-protocole-experimental.md) et le [relevé d’environnement](environment.txt). L’archive ne contient pas les images Docker elles-mêmes et leur reconstruction à partir des Dockerfiles ne garantit pas des images strictement identiques.

### Fonctionnement, sécurité et performances

Nous n’avons pas mesuré les performances, la concurrence des accès, la résistance aux pannes ou la résistance à des exploits. Le choix de ne pas mesurer la latence tient notamment à l’utilisation d’une VM sur un hyperviseur partagé. Le repli vers d’autres appels peut présenter un coût ou modifier les chemins de code sollicités, mais ces effets n’ont pas été quantifiés.

Les vérifications SQLite couvrent le nombre de lignes, la somme des identifiants et l’intégrité de la base ; elles ne comparent pas individuellement le contenu de chaque ligne. Les tests ne couvrent pas toutes les fonctionnalités des deux applications.

Les autres règles seccomp sont conservées et les refus des candidats sont observés. Cela ne suffit pas à démontrer la préservation des garanties globales de sécurité. Retirer trois autorisations candidates sur quatre ne signifie pas réduire de 75 % la surface d’attaque du conteneur ni son risque de compromission.

## 7. Traçabilité des résultats

Les relevés originaux sont conservés sans modification dans le dépôt :

| Série | cp | SQLite |
|---|---|---|
| 27 essais principaux par application | [campaign](../results/cp/campaign/) | [campaign](../results/sqlite/campaign/) |
| 9 contrôles croisés par application | [cross-check](../results/cp/pilot/cross-check/) | [cross-check](../results/sqlite/pilot/cross-check/) |

Depuis la racine du dépôt, les contrôles suivants permettent de vérifier l’intégrité des relevés et la conformité statique des profils :

```bash
sha256sum -c docs/campaign-sha256.txt
python3 experiments/verify-profiles.py
```

Les 72 relevés sont conformes au [manifeste SHA-256](campaign-sha256.txt), les 18 profils passent la vérification statique et les empreintes des profils inscrites dans les relevés correspondent aux fichiers JSON archivés. Les contrôles portent sur les marqueurs fonctionnels, les retours des candidats et les indicateurs détaillés ci-dessus ; ils ne constituent pas un audit exhaustif de toutes les opérations du conteneur. Le manifeste n’est pas signé : il permet de détecter une modification par comparaison à une copie fiable, pas de garantir à lui seul l’authenticité des données.

## 8. Intérêt de la démarche en entreprise

Lorsqu’une entreprise durcit ses conteneurs, elle doit limiter les autorisations sans provoquer d’interruption de service. Notre démarche fournit une manière de distinguer les appels observés des appels indispensables à une fonctionnalité, puis de vérifier les restrictions avec des tests automatisés avant un éventuel déploiement.

Les profils testés pourraient servir de point de départ à une validation plus large dans une chaîne DevSecOps : tests de non-régression, nouvelles charges, configurations utilisateurs différentes et réévaluation après mise à jour des applications. Il ne s’agit pas de recommander directement nos profils expérimentaux pour la production.

## 9. Perspectives

Une prochaine campagne pourrait approfondir trois aspects :

1. **Diversifier l’environnement :** tester cp sur un système de fichiers où FICLONE réussit initialement, et SQLite avec des utilisateurs non privilégiés ou des propriétaires distincts, tout en conservant les mêmes critères fonctionnels lorsque cela est possible.
2. **Étendre la couverture :** sélectionner d’autres appels et applications, notamment des cas documentés où EPERM et ENOSYS provoquent des réactions différentes ; valider ensuite les profils figés sur des charges non utilisées lors de leur sélection. Une nouvelle hypothèse et ses critères seraient définis avant les essais.
3. **Évaluer les conséquences du durcissement :** mesurer le coût des mécanismes de repli sur un hôte dédié et étudier séparément la criticité des appels retirés, sans assimiler un simple comptage d’autorisations à une réduction du risque.

Ces prolongements sont des propositions, non des expériences déjà réalisées.

## 10. Conclusion

Nos résultats montrent qu’un appel système utilisé par une application n’est pas nécessairement indispensable à la fonctionnalité étudiée. `cp` conserve sa capacité de copie grâce à ses mécanismes de repli. SQLite tolère le refus de `fchown`, mais échoue lorsque `ftruncate` est interdit dans notre scénario WAL.

Nous avons réussi à retirer trois des quatre autorisations étudiées sans compromettre les fonctionnalités testées. Cependant, nous obtenons le même résultat avec une stratégie uniforme EPERM, une stratégie uniforme ENOSYS ou le choix du code par appel.

**Dans notre périmètre de test (deux applications, quatre appels système), nous n’avons pas identifié de cas où différencier les codes d’erreur permet de retirer davantage d’autorisations qu’une stratégie uniforme. Notre hypothèse n’est donc pas confirmée.**

Notre contribution réside dans cette comparaison et dans la démarche permettant de vérifier les effets fonctionnels d’un refus seccomp. L’absence de gain observé ne permet pas d’exclure l’intérêt de la différenciation dans d’autres situations. Les garanties globales de sécurité et la généralisation des résultats restent à établir.
