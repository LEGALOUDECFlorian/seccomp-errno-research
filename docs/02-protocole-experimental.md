# Protocole expérimental — seccomp, cp et SQLite

Ce document décrit le protocole effectivement appliqué lors de la campagne du 2 décembre 2026. Il a été consolidé après la collecte à partir du protocole initial, des scripts et des relevés. Il ne constitue pas une préinscription antérieure aux résultats. Les expériences s’inscrivent dans un travail de recherche de 16 heures, ce qui a conduit à retenir deux applications et à écarter les mesures de performance.

## 1. Question et hypothèse

**Problématique :** En quoi la stratégie de retour d'erreur de seccomp influence-t-elle les autorisations nécessaires au bon fonctionnement des applications conteneurisées ?

**Hypothèse réfutable :** Une stratégie différenciée de retour d'erreur seccomp permet de réduire le nombre d'appels système autorisés, tout en préservant les fonctionnalités et les garanties de sécurité des applications conteneurisées, par rapport à une stratégie uniforme.

**Traduction opérationnelle dans cette expérience :** comparer le nombre maximal d'appels système candidats pouvant être refusés avec EPERM, ENOSYS ou une combinaison des deux, tout en préservant les fonctionnalités testées et les objectifs de confinement définis. Cette opérationnalisation ne remplace pas l'hypothèse originale. Les contrôles portent sur les refus effectifs, la conservation des autres règles et les critères fonctionnels et d'intégrité définis ; ils ne démontrent pas la préservation de toutes les garanties de sécurité.

Les exercices echo et clone3 sont pédagogiques. Les injections strace réalisées sur cp et SQLite sont exploratoires. Les deux tests P0 déjà réalisés valident la faisabilité mais ne sont pas comptés dans la campagne. Les pilotes suggéraient une absence de gain différencié sur les scénarios retenus avant la campagne. Nous avons conservé les candidats malgré cette indication préliminaire, afin de ne pas orienter la campagne vers un résultat favorable.

## 2. Environnement et répartition

| Paramètre | Valeur |
|---|---|
| OS / architecture | Debian 13.8 / amd64 |
| Machine virtuelle | KVM, 4 vCPU, 8 Gio de RAM |
| Outils | strace 6.13, Python 3.13.5, libseccomp 2.6.0 |
| Noyau | 6.12.118+deb13-amd64 |
| Docker Engine | 29.10.1, commit 54cd494d0b39 |
| containerd / runc | 2.4.2 / 1.5.3 |
| Système de fichiers des scénarios | OverlayFS |
| Réseau des conteneurs | none |
| Profil de départ | [Moby, commit 54cd494d0b39](https://raw.githubusercontent.com/moby/moby/54cd494d0b39/vendor/github.com/moby/profiles/seccomp/default.json) |
| SHA256 du profil | 6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6 |
| Action par défaut | SCMP_ACT_ERRNO, errno 1 |

Le relevé des versions est disponible dans [environment.txt](environment.txt). Le [profil de référence](../profiles/docker-baseline.json) a été téléchargé et accepté par Docker. Son équivalence exhaustive avec le filtre intégré n'a pas été démontrée. P0 est le profil JSON explicite, et non une affirmation d'équivalence exhaustive. Les quatre candidats ont une règle ALLOW sans condition observée dans ce fichier.

| Application | Version | A | B | Responsable principal |
|---|---|---|---|---|
| cp | 9.7 | ioctl (appel entier) | copy_file_range | labadmin |
| SQLite | 3.46.1 | fchown | ftruncate | littlewebmouse |

### Justification du choix des applications et des candidats

La consultation préalable des documentations techniques de Coreutils cp et SQLite a contribué au choix des applications. Pour cp, les possibilités de copie alternative orientaient l’étude vers les mécanismes de repli ; pour SQLite, les opérations sur les fichiers et la gestion des erreurs système présentaient un intérêt pour la problématique. Le choix tenait aussi compte des contraintes pratiques : applications non modifiées, scénarios courts, contrôles objectifs, remise à zéro simple et travail en parallèle.

L’étude exploratoire (observation puis injection d’erreurs avec strace) a permis de retenir ioctl et copy_file_range pour cp, fchown et ftruncate pour SQLite. Les candidats et scénarios ont été fixés avant la campagne principale. Les lectures approfondies du code versionné, consignées après collecte, servent à expliquer les résultats, sans être présentées comme des prédictions formulées avant les tests. Les dates et passages exacts des consultations initiales ne sont pas établis. Voir le [journal technique](03-journal-technique.md) et la [problématique et l’état de l’art](01-problematique-et-etat-de-l-art.md).

Images locales figées par identifiant (Image ID, et non digest de manifeste de registre) :
- cp : sha256:9819cb25e7949f1db333aa41f27a96883eda811ae50ee321b31dcee380a8397d
- SQLite : sha256:7c5dee00d6ccf80cd7215b1dd96c7466da6161e439e9364f09a82f59146770b6

Ces identifiants sont imposés par le lanceur. Ils sont inscrits dans les relevés ; le lanceur ne recalcule pas leur empreinte à chaque exécution. Les images elles-mêmes ne sont pas incluses dans l’archive.

## 3. Matrice commune

| Profil | A | B | Nombre de refus configurés |
|---|---|---|---:|
| P0 | ALLOW | ALLOW | 0 |
| P1 | EPERM | ALLOW | 1 |
| P2 | ALLOW | EPERM | 1 |
| P3 | EPERM | EPERM | 2 |
| P4 | ENOSYS | ALLOW | 1 |
| P5 | ALLOW | ENOSYS | 1 |
| P6 | ENOSYS | ENOSYS | 2 |
| P7 | EPERM | ENOSYS | 2 |
| P8 | ENOSYS | EPERM | 2 |

P0 est le profil Docker de référence sans modification des règles. ALLOW désigne ici les autorisations des deux candidats, non une autorisation générale de tous les appels système.

Les variables indépendantes sont les états ALLOW, EPERM (1, opération non permise) et ENOSYS (38, fonction non implémentée) des deux appels. Les deux erreurs ont été retenues à la suite des lectures techniques et du cas connu de `clone3` : dans notre exercice préparatoire, ENOSYS permettait un repli vers `clone`, contrairement à EPERM. Les valeurs sont celles de notre environnement Linux amd64. Variables dépendantes : réussite fonctionnelle, refus observés, nombre d'appels candidats refusables. Contrôles : image, noyau, scénario, données initiales, réseau, capacités Docker par défaut, autres règles seccomp et outils de mesure. Chaque profil doit conserver toutes les autres règles. Le script [generate-profiles.py](../experiments/generate-profiles.py) retire les candidats concernés de leurs règles existantes et ajoute un refus explicite `SCMP_ACT_ERRNO` avec `errnoRet`. Le script [verify-profiles.py](../experiments/verify-profiles.py) compare les règles par appel système et les autres paramètres du JSON au profil de référence. Les 18 profils sont disponibles dans [profiles/cp](../profiles/cp/) et [profiles/sqlite](../profiles/sqlite/). Un appel refusé n'est pas exécuté par le noyau ; le code est retourné au programme. Aucun usage de strace inject dans la campagne.

## 4. Scénarios et critères

### cp

Le [script de test](../seccomp-campagne/cp-test.sh) prépare un fichier, effectue la copie sous `strace` et contrôle le résultat.

Fichier déterministe de 4 Mio (bytes 0..255 répétés 16384 fois), SHA256 2b07811057df887086f06a67edc6ebf911de8b6741156e7a2eb1416a4b8b1b2e. cp --debug --reflink=auto ; comparer contenu avec cmp et vérifier taille 4194304, sortie 0. Observer ioctl, copy_file_range, read, write. P0 : ioctl FICLONE retourne EOPNOTSUPP naturellement ; copy_file_range réussit. Interdire ioctl entier ne démontre pas seulement une restriction de FICLONE et peut affecter d'autres usages hors scénario.

### SQLite

Le mode WAL (Write-Ahead Logging) enregistre les modifications dans un journal avant leur report dans la base principale lors du checkpoint. Il permet ici d’étudier la gestion des fichiers auxiliaires WAL et SHM, en complément des mécanismes de copie de `cp`.

Le [script de test](../seccomp-campagne/sqlite-test.sh) exécute le [scénario SQL du kit de campagne](../seccomp-campagne/workload.sql).

Base neuve, WAL, synchronous=FULL, création de table, transaction de 1000 lignes, checkpoint TRUNCATE, contrôle d'intégrité et réouverture sous le même profil. Sorties attendues exactes : wal, 1000, 0|0|0, ok ; puis 1000, 500500, ok. Codes de sortie 0. Relever propriétaire et mode de la base principale et comparer au P0. Les fichiers auxiliaires peuvent être supprimés à la fermeture : leurs permissions ne sont pas validées ici. Aucun test de panne ni de concurrence ; le scénario ne démontre pas la durabilité complète. Le processus s'exécute avec l'utilisateur par défaut de l'image (root dans les observations SQLite).

## 5. Exécution et collecte

La campagne principale reste inchangée : trois répétitions par profil, 27 conteneurs neufs par application, 54 au total. Avant cette campagne, le binôme a décidé d'ajouter une vérification croisée : une exécution de chacun des neuf profils sur l'application de l'autre opérateur, soit 18 exécutions supplémentaires, conservées séparément. Total : 72 exécutions analysées, hors préparation et validations individuelles.

| Phase | labadmin | littlewebmouse | Total |
|---|---|---|---:|
| Vérification croisée | SQLite P0–P8 | cp P0–P8 | 18 |
| Campagne principale | cp P0–P8 × 3 | SQLite P0–P8 × 3 | 54 |

Ordre fixe P0–P8 pour chaque série. Exécution parallèle possible ; aucune mesure temporelle. Le contrôle croisé précède la campagne principale. Les tests de validation du lanceur et les premières injections strace sont hors campagne. Les deux opérateurs utilisent le même [lanceur](../seccomp-campagne/run-seccomp-test), installé sous `/usr/local/sbin/`. Les scripts, profils et le scénario SQL sont placés sous `/opt/seccomp-campaign/` dans des copies protégées appartenant à root. Le second opérateur reçoit uniquement les permissions sudo nécessaires aux deux applications et aux profils P0 à P8. Aucun script modifiable par un utilisateur non privilégié ne doit être exécuté en root.

Chaque essai crée un conteneur neuf avec `docker run --rm --pull=never --network none`, applique son profil seccomp explicite et utilise l’image locale imposée par le lanceur. Le scénario SQL est monté en lecture seule. `strace` observe les retours du noyau ; il n’injecte plus d’erreurs. Les conteneurs sont supprimés après exécution. Cela évite de réutiliser l’état du conteneur précédent, mais ne réinitialise pas les caches du système hôte.

### Préparation pour une reproduction

Les commandes suivantes sont des instructions de reproduction, pas des relevés d’exécution supplémentaires. Depuis la racine du dépôt, sur une VM Linux dédiée disposant de Docker et Python 3 :

```bash
python3 experiments/verify-profiles.py
sha256sum -c docs/campaign-sha256.txt
```

Les Dockerfiles utilisés sont [experiments/Dockerfile](../experiments/Dockerfile) et [experiments/sqlite/Dockerfile](../experiments/sqlite/Dockerfile). Les commandes de construction consignées dans le journal sont :

```bash
sudo docker build -t seccomp-lab:training experiments/
sudo docker build -t seccomp-lab:sqlite experiments/sqlite/
sudo docker image inspect seccomp-lab:training seccomp-lab:sqlite --format '{{.Id}}'
```

Ces Dockerfiles ne figent pas toutes les versions des paquets ni le digest de l’image de base. Une reconstruction peut donc produire des images différentes. Pour reproduire strictement la campagne, il faut disposer des images originales correspondant aux identifiants ci-dessus. À défaut, contrôler les versions, utiliser une copie adaptée du lanceur avec les nouveaux identifiants et documenter cette nouvelle campagne séparément. Ne pas modifier le lanceur historique du dépôt ni écraser les résultats d’origine.

Pour installer le kit sur une VM de reproduction avec les images requises (commandes proposées pour publication) :

```bash
sudo install -d -m 0755 /opt/seccomp-campaign/profiles/{cp,sqlite}
sudo install -o root -g root -m 0644 seccomp-campagne/{cp-test.sh,sqlite-test.sh,workload.sql} /opt/seccomp-campaign/
for app in cp sqlite; do
  sudo install -o root -g root -m 0644 profiles/"$app"/P{0..8}.json /opt/seccomp-campaign/profiles/"$app"/
done
sudo install -o root -g root -m 0755 seccomp-campagne/run-seccomp-test /usr/local/sbin/run-seccomp-test
sudo /usr/local/sbin/run-seccomp-test cp P0
sudo /usr/local/sbin/run-seccomp-test sqlite P0
```

Les commandes supposent Bash, un répertoire d’installation neuf et un administrateur autorisé. Les deux P0 doivent être validés avant toute collecte. Le fichier SQL du kit est à utiliser : la version dans `experiments/sqlite/` contient les mêmes instructions, mais sa mise en forme diffère.

### Collecte des relevés

Les boucles suivantes reprennent la collecte effectivement utilisée, avec un répertoire de sortie neuf pour ne pas écraser les relevés publiés. Choisir l’application et l’opérateur selon la phase. Les commandes historiques écrivaient sous `results/`.

```bash
# Croisement : app=sqlite et operateur=labadmin, ou cp et littlewebmouse
out=$(mktemp -d "$PWD/reproduction-cross-check.XXXXXX")
app=sqlite
operateur=labadmin
mkdir -p "$out/$app/pilot/cross-check"
# labadmin : sudo -v au préalable
for profil in P{0..8}; do
  fichier="$out/$app/pilot/cross-check/${profil}-${operateur}.log"
  sudo -n /usr/local/sbin/run-seccomp-test "$app" "$profil" > "$fichier" 2>&1
  code=$?
  echo "LAUNCHER_EXIT=$code" >> "$fichier"
  echo "Code lanceur : $code"
done
```

```bash
# Campagne : app=cp pour labadmin, sqlite pour littlewebmouse
out=$(mktemp -d "$PWD/reproduction-campaign.XXXXXX")
app=cp
mkdir -p "$out/$app/campaign"
# labadmin : sudo -v au préalable
for repetition in {1..3}; do
  for profil in P{0..8}; do
    fichier="$out/$app/campaign/${profil}-R${repetition}.log"
    sudo -n /usr/local/sbin/run-seccomp-test "$app" "$profil" > "$fichier" 2>&1
    code=$?
    echo "LAUNCHER_EXIT=$code" >> "$fichier"
    echo "Code lanceur : $code"
  done
done
```

La collecte effective utilise les logs et leurs marqueurs plutôt que le CSV proposé avant la collecte. Ne pas utiliser set -e : un échec applicatif est une observation. Un échec sudo, un code Docker 125/126/127, une trace absente ou un échec de préparation sont des incidents techniques. Un refus non atteint est NON_ATTEINT, pas une preuve dynamique. Une erreur naturelle d'un appel autorisé n'est pas un refus seccomp. Les sorties sont redirigées dans des fichiers distincts ; toute reproduction ultérieure doit utiliser un nouveau dossier pour éviter un écrasement.

## 6. Analyse

Un profil est retenu pour la comparaison si ses trois répétitions sont fonctionnellement valides, ses refus attendus sont observés et les autres règles sont inchangées ; pour SQLite, relever et comparer également propriétaire et mode de la base principale au témoin. Une divergence ou une validation incomplète doit être rapportée, pas transformée en réussite. Le score est le nombre des deux appels candidats refusés dans le profil retenu, pas le nombre d'invocations ni une mesure de risque.

- Uniforme EPERM : meilleur score parmi P0, P1, P2, P3.
- Uniforme ENOSYS : meilleur score parmi P0, P4, P5, P6.
- Famille différenciée : meilleur score parmi P0 à P8 ; signaler séparément P7/P8, les seuls profils réellement mixtes.

Un gain strict de la famille différenciée sur les deux stratégies uniformes soutient l'hypothèse pour ce scénario. Une égalité indique une absence de gain observé. Si la validation est incomplète, ne pas conclure sur un maximum non établi. Comparer les résultats des deux applications, expliquer les replis ou les échecs et les limites. Aucun résultat n'est généralisable à toutes les applications ni à tous les scénarios. La réduction du nombre d'appels autorisés ne prouve pas une réduction équivalente du risque. Pas de validation exhaustive de sécurité, de performances ou de résistance aux pannes.

## 7. Contrôles et conservation

Contrôles effectués après collecte sur les [relevés cp](../results/cp/) et [SQLite](../results/sqlite/) :

| Contrôle | Résultat observé |
|---|---|
| Vérification statique des profils avant installation | 18/18 OK |
| Nombre de logs | 27 principaux + 9 croisés par application |
| Marqueurs APP_EXIT, REOPEN_EXIT (si atteint), FUNCTIONAL, LAUNCHER_EXIT | Concordants par configuration |
| Comptes et retours des appels candidats | Concordants dans les quatre observations de chaque configuration |
| Identifiants des images | 36 occurrences de l'ID attendu par application |
| Empreintes des profils | 72/72 correspondent aux profils installés |
| Repli cp lorsque copy_file_range est refusé | 24/24 : 16 lectures et 16 écritures de 262144 octets |
| Manifeste SHA256 des résultats | 72 entrées, 72 vérifications réussies |

Commandes de contrôle depuis la racine du dépôt (lecture seule ; les chemins des profils ont été adaptés à la copie publiée) :

```bash
for app in cp sqlite; do
  for profil in P{0..8}; do
    for fichier in results/$app/pilot/cross-check/${profil}-*.log results/$app/campaign/${profil}-R*.log; do
      echo "===== $fichier ====="
      grep -E '^(ioctl|copy_file_range|fchown|ftruncate)\(' "$fichier" | sed -E 's/\(.*\) += / = /' | sort | uniq -c
      grep -E '^(APP_EXIT|REOPEN_EXIT|FUNCTIONAL|LAUNCHER_EXIT)=' "$fichier"
    done
  done
done
```

```bash
for app in cp sqlite; do
  grep -h '^IMAGE=' results/$app/campaign/*.log results/$app/pilot/cross-check/*.log | sort | uniq -c
  for profil in P{0..8}; do
    chemin="profiles/$app/$profil.json"
    if ! empreinte=$(sha256sum "$chemin"); then
      echo "ERREUR TECHNIQUE : $chemin"
      continue
    fi
    attendu=${empreinte%% *}
    for fichier in results/$app/campaign/${profil}-R*.log results/$app/pilot/cross-check/${profil}-*.log; do
      if grep -q "^$attendu " "$fichier"; then echo "OK : $fichier"; else echo "ANOMALIE : $fichier"; fi
    done
  done
done
```

```bash
for profil in P2 P3 P5 P6 P7 P8; do
  for fichier in results/cp/campaign/${profil}-R*.log results/cp/pilot/cross-check/${profil}-*.log; do
    echo "===== $fichier ====="
    grep -cE '^read\(3,.*= 262144$' "$fichier"
    grep -cE '^write\(4,.*= 262144$' "$fichier"
  done
done
```

Le [manifeste original](campaign-sha256.txt) contient les empreintes des 72 relevés. Vérification ultérieure sans le régénérer :

```bash
wc -l docs/campaign-sha256.txt
sha256sum -c docs/campaign-sha256.txt
```

Les relevés originaux et leur manifeste sont conservés sans modification. Une archive de clôture et son empreinte ont également été créées. Les images Docker et la configuration système complète ne sont pas incluses. Le manifeste permet de détecter les modifications par rapport à une copie fiable ; il n’est pas signé.

## 8. Écarts et limites de validation

- Ajout des 18 vérifications croisées décidé avant la campagne principale, après les validations initiales ; aucune modification des candidats ni des scénarios n'est rapportée pendant la collecte.
- Collecte par logs et marqueurs au lieu du CSV initialement proposé. Les échecs sudo initiaux sont hors campagne ; le chemin de vérification des empreintes a été corrigé sans relancer les expériences.
- La propriété et le mode de la base SQLite sont journalisés mais ne sont pas inclus dans le test automatique FUNCTIONAL. Le contrôle complémentaire après collecte a confirmé `DB_OWNER_MODE=0:0 644` dans les 12 fichiers des profils P0, P1 et P4 (quatre observations par profil). Le propriétaire, le groupe et le mode de la base principale sont donc concordants dans les scénarios réussis ; les fichiers auxiliaires et les autres contextes de propriété ne sont pas validés. Ce contrôle a été effectué sur les traces existantes, sans nouvelle exécution. Commande utilisée :

```bash
for profil in P0 P1 P4; do
  grep -H '^DB_OWNER_MODE=' results/sqlite/campaign/${profil}-R*.log results/sqlite/pilot/cross-check/${profil}-*.log
done
```

- Les contrôles sont ciblés et ne démontrent ni équivalence complète au filtre Docker intégré, ni absence absolue de biais, ni réduction mesurée du risque. Même infrastructure, ordre fixe, un scénario par application, sélection après exploration, deux codes d'erreur, absence de mesure temporelle et de validation de sécurité exhaustive.
- La sélection documentaire puis exploratoire est raisonnée et non aléatoire : elle peut favoriser des applications ou appels tolérant les refus. Les trois autorisations supprimables sur quatre ne constituent pas une estimation de la fréquence de ce phénomène dans les applications Linux. Ce biais de sélection ne remet pas en cause la comparaison contrôlée des stratégies sur les candidats retenus, mais limite sa portée.

## 9. Suite de la lecture

Le [journal technique](03-journal-technique.md) présente la préparation, les observations exploratoires et les choix ayant conduit au dispositif final. La [synthèse expérimentale](04-synthese-experimentale.md) présente les résultats, leur interprétation et les limites de la recherche. Toute expérience supplémentaire constitue une extension distincte de cette campagne.
