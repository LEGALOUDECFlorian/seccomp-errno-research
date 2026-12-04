# Journal technique — Seccomp, GNU Coreutils cp et SQLite

Ce document retrace les manipulations qui nous ont permis de passer de notre question de recherche à une campagne de tests contrôlée. Il complète la [problématique et l’état de l’art](01-problematique-et-etat-de-l-art.md), le [protocole expérimental](02-protocole-experimental.md) et la [synthèse expérimentale](04-synthese-experimentale.md). Les exercices et les injections exploratoires sont distincts des 72 exécutions retenues pour l’analyse finale.

## 1. Préparation de l’environnement

Nous avons utilisé une VM Debian dédiée sur un hyperviseur Proxmox, avec un snapshot initial. Nous souhaitions isoler les manipulations des autres services et permettre aux deux opérateurs de travailler dans un environnement commun. L’infrastructure physique étant partagée, nous n’avons pas retenu les mesures de latence dans la campagne.

| Élément | Configuration |
|---|---|
| Hôte | AMD Ryzen 5 PRO 2400GE, 32 Go RAM |
| VM | KVM, 4 vCPU, 8 Go RAM, disque 60 Go |
| Système | Debian 13.8, x86-64, noyau `6.12.118+deb13-amd64` |
| Docker Engine | 29.10.1 (commit serveur `54cd494`) |
| containerd / runc | 2.4.2 / 1.5.3 |
| strace / Python / libseccomp | 6.13 / 3.13.5 / 2.6.0 (VM) |

L’inventaire original est disponible dans [environment.txt](environment.txt). Nous avons installé Docker et les outils d’observation, notamment strace, jq et Python. `docker info` indiquait AppArmor, seccomp avec profil intégré et cgroup namespace. Le conteneur `hello-world` a fonctionné.

Les accès distants étaient limités à SSH par clés via Tailscale, avec des règles réseau restreignant les communications vers les autres services. Les deux comptes partageaient le répertoire de travail grâce à un groupe et des ACL. L’accès aux opérations Docker nécessaires à la campagne a ensuite été limité à un lanceur spécifique, installé avec des scripts et profils protégés. Les tests réseau réalisés ne constituent pas une validation exhaustive de l’isolation.

## 2. Prise en main de strace et seccomp

Avant de sélectionner les applications de la campagne, nous avons vérifié que nous pouvions observer les appels système, distinguer les erreurs naturelles des refus imposés et interpréter les codes de sortie. `strace` observe les interactions avec le noyau ; `-c` fournit un résumé, `-e trace=` sélectionne les appels, `-y` précise les chemins associés aux descripteurs et `-f` suit les processus ou threads enfants. Une trace ne représente pas nécessairement tous les besoins futurs d’une application.

Les valeurs `errnoRet` utilisées sur notre architecture sont 1 (EPERM, opération non permise) et 38 (ENOSYS, fonction non implémentée). Avec `SCMP_ACT_ERRNO`, l’appel ciblé n’est pas exécuté. L’application peut cependant réagir différemment selon l’erreur retournée.

La trace originale de l’exercice echo est conservée dans [results/echo-baseline.trace](../results/echo-baseline.trace). Les profils et scripts pédagogiques sont conservés dans [profiles](../profiles/) et [experiments](../experiments/). Les commandes ci-dessous reprennent les manipulations documentées ; les boucles équivalentes regroupent les commandes répétitives. Le Dockerfile pédagogique actuellement conservé correspond à la version enrichie avec Python.

### 2.1 — Exercice 1 — Observer un programme sur la VM

#### Objectif

Comprendre la différence entre un appel système, ses arguments, son retour, le nombre d’invocations et le nombre de types d’appels distincts.

#### Commandes exécutées

```bash
/bin/echo "Bonjour"
strace /bin/echo "Bonjour"
strace -e trace=write /bin/echo "Bonjour"
strace -c /bin/echo "Bonjour"
strace -o results/echo-baseline.trace /bin/echo "Bonjour"
```

#### Résultats

```text
write(1, "Bonjour\n", 8) = 8
```

`1` représente stdout, la chaîne contient 8 octets (saut de ligne compris) et le retour 8 indique que les 8 octets ont été écrits.

Le résumé `strace -c` a recensé 40 invocations, 18 types d’appels et une erreur. La trace contient notamment un `access` retournant ENOENT lors de la recherche de `/etc/ld.so.preload` ; l’exécution se poursuit normalement.

**Intérêt :** une erreur n’est pas nécessairement fatale. Un appel observé n’est pas nécessairement indispensable ; un appel absent de cette trace peut être nécessaire dans un scénario différent. Le temps affiché par strace ne constitue pas une mesure fiable de performance applicative sans protocole dédié.

### 2.2 — Exercice 2 — Observer le même programme dans Docker

#### Construction de l’image pédagogique

Fichier initial `experiments/Dockerfile` :

```dockerfile
FROM debian:13-slim
RUN apt-get update && \
    apt-get install -y --no-install-recommends strace && \
    rm -rf /var/lib/apt/lists/*
```

```bash
sudo docker build -t seccomp-lab:training experiments/
sudo docker run --rm seccomp-lab:training /bin/echo "Bonjour"
sudo docker run --rm seccomp-lab:training strace -c /bin/echo "Bonjour"
sudo docker run --rm seccomp-lab:training grep Seccomp /proc/self/status
```

#### Résultats

| Mesure | VM | Conteneur |
|---|---:|---:|
| Invocations recensées | 40 | 36 |
| Types d’appels recensés | 18 | 18 |
| Erreurs recensées | 1 | 1 |
| Affichage de Bonjour | Réussi | Réussi |

Les quatre invocations supplémentaires de la VM concernent `mmap`, `openat`, `fstat` et `close`. Les environnements étant différents, cette variation ne peut pas être attribuée à seccomp.

```text
Seccomp:         2
Seccomp_filters: 1
```

Le processus observé est en mode filtrage (2), avec un filtre. Cela ne décrit pas le contenu complet de la politique.

**Intérêt :** validation du fonctionnement de Docker, de strace dans le conteneur et de l’activation du confinement. Identification d’un biais expérimental potentiel lié aux différences d’environnement.

### 2.3 — Exercice 3 — Créer des profils et filtrer write

#### Groupe témoin pédagogique

`profiles/training-baseline.json` :

```json
{
    "defaultAction": "SCMP_ACT_ALLOW",
    "syscalls": []
}
```

Ce profil remplace le profil standard Docker par une politique volontairement permissive. Il ne doit pas servir de référence de sécurité pour la campagne finale.

#### Difficultés rencontrées

Première difficulté : Docker a retourné `unexpected end of JSON input` et un code 125, car les fichiers JSON étaient vides ou non enregistrés. Après enregistrement, les trois profils étaient présents et lisibles.

```bash
ls -lh profiles/
cat profiles/training-eperm.json
jq -e . profiles/training-eperm.json
jq -e . profiles/training-enosys.json
```

`jq -e` permet notamment de détecter un fichier vide par son code de sortie. Il ne valide pas à lui seul la conformité au schéma seccomp.

Deuxième difficulté : les profils initiaux interdisaient toutes les utilisations de `write`. Docker a alors renvoyé pour les deux codes :

```text
OCI runtime start failed: cannot start an already running container
Code de sortie : 125
```

L’interdiction globale de `write` pouvait gêner les communications internes du runtime. La cause exacte n’a pas été confirmée par les journaux. Le problème a disparu après restriction de la règle au descripteur 1. `docker ps -a` ne montrait aucun conteneur résiduel au moment de la vérification.

Ces échecs de lancement ne doivent pas être comptés comme des échecs fonctionnels de `echo`.

#### Profils corrigés

`profiles/training-eperm.json` :

```json
{
    "defaultAction": "SCMP_ACT_ALLOW",
    "syscalls": [
        {
            "names": ["write"],
            "action": "SCMP_ACT_ERRNO",
            "errnoRet": 1,
            "args": [
                {"index": 0, "value": 1, "op": "SCMP_CMP_EQ"}
            ]
        }
    ]
}
```

`profiles/training-enosys.json` contient la même règle avec `"errnoRet": 38`.

Le premier argument de `write` est filtré : seule la valeur 1 (stdout dans cet exercice) est interdite. Les écritures vers stderr (descripteur 2) restent possibles. Le filtre porte sur la valeur numérique du descripteur, pas sur la nature intrinsèque du fichier auquel il renvoie.

#### Exécution et vérification

Les trois profils ont été testés d’abord sans strace pour observer le code de sortie et le message, puis avec strace pour confirmer le retour du noyau. Commandes équivalentes regroupées :

```bash
for profil in training-baseline training-eperm training-enosys; do
    sudo docker run --rm --network none \
      --security-opt "seccomp=profiles/${profil}.json" \
      seccomp-lab:training strace -e trace=write /bin/echo "Bonjour"
    echo "Code de sortie : $?"
done
```

| Profil | Retour write(1, …) | Bonjour affiché | Code de sortie |
|---|---|---|---:|
| Témoin | 8 | Oui | 0 |
| EPERM | -1 EPERM | Non | 1 |
| ENOSYS | -1 ENOSYS | Non | 1 |

Extraits des traces :

```text
write(1, "Bonjour\n", 8) = -1 EPERM (Operation not permitted)
write(2, "echo: ", 6) = 6
+++ exited with 1 +++
```

```text
write(1, "Bonjour\n", 8) = -1 ENOSYS (Function not implemented)
write(2, "echo: ", 6) = 6
+++ exited with 1 +++
```

**Intérêt :** le code d’erreur peut être contrôlé indépendamment de la règle d’interdiction. Le filtrage par argument fonctionne. Les messages changent mais le résultat fonctionnel est identique : aucun repli permettant l’affichage n’a été observé.

### 2.4 — Exercice 4 — Observer un mécanisme de repli clone3 / clone

#### Objectif et préparation

Vérifier si une fonctionnalité peut être préservée avec ENOSYS alors qu’elle échoue avec EPERM, sans implémenter nous-mêmes de repli.

L’image pédagogique a été enrichie avec Python :

```dockerfile
FROM debian:13-slim
RUN apt-get update && \
    apt-get install -y --no-install-recommends strace python3 && \
    rm -rf /var/lib/apt/lists/*
```

```bash
sudo docker build -t seccomp-lab:training experiments/
```

Fichier `experiments/thread-test.py` :

```python
import threading


def worker():
    print("Thread exécuté avec succès")


thread = threading.Thread(target=worker)
thread.start()
thread.join()

print("Programme terminé")
```

Le script est monté en lecture seule et le réseau est désactivé. `strace -f` suit les threads créés. Le programme s’appuie sur les bibliothèques existantes pour la création du thread.

#### Profils

Le témoin est `training-baseline.json`. `profiles/clone3-eperm.json` :

```json
{
    "defaultAction": "SCMP_ACT_ALLOW",
    "syscalls": [
        {"names": ["clone3"], "action": "SCMP_ACT_ERRNO", "errnoRet": 1}
    ]
}
```

`profiles/clone3-enosys.json` est identique, avec `"errnoRet": 38`. Dans ces trois profils, `clone` reste autorisé.

#### Commandes

Reproduction des trois configurations personnalisées :

```bash
for profil in training-baseline clone3-eperm clone3-enosys; do
    sudo docker run --rm --network none \
      --security-opt "seccomp=profiles/${profil}.json" \
      -v "$PWD/experiments/thread-test.py:/tmp/thread-test.py:ro" \
      seccomp-lab:training \
      strace -f -e trace=clone,clone3 python3 /tmp/thread-test.py
    echo "Code de sortie : $?"
done
```

Vérification complémentaire avec le profil standard Docker :

```bash
sudo docker run --rm --network none \
  -v "$PWD/experiments/thread-test.py:/tmp/thread-test.py:ro" \
  seccomp-lab:training \
  strace -f -e trace=clone,clone3 python3 /tmp/thread-test.py
echo "Code de sortie : $?"
```

#### Résultats observés le 2 décembre 2026

| Configuration | Retour clone3 | Appel clone observé | Thread exécuté | Sortie |
|---|---|---|---|---:|
| Témoin pédagogique | 10 | Non | Oui | 0 |
| EPERM | -1 EPERM | Non | Non | 1 |
| ENOSYS | -1 ENOSYS | Oui, retour 10 | Oui | 0 |
| Docker standard | -1 ENOSYS | Oui, retour 10 | Oui | 0 |

Extraits abrégés des traces réelles (arguments omis) :

```text
# Témoin
clone3(...) = 10
Thread exécuté avec succès
Programme terminé
+++ exited with 0 +++

# EPERM
clone3(...) = -1 EPERM (Operation not permitted)
RuntimeError: can't start new thread
+++ exited with 1 +++

# ENOSYS et profil Docker standard
clone3(...) = -1 ENOSYS (Function not implemented)
clone(...) = 10
Thread exécuté avec succès
Programme terminé
+++ exited with 0 +++
```

```mermaid
flowchart TD
    A[Python : thread.start] --> B[glibc : création de thread]
    B --> C[clone3]
    C -->|Succès| D[Thread créé]
    C -->|EPERM| E[RuntimeError — sortie 1]
    C -->|ENOSYS| F[Repli vers clone]
    F -->|Succès observé| D
    D --> G[Sortie 0]
```

#### Interprétation et limites

Les deux profils de refus personnalisés ont les mêmes autorisations, mais des codes différents. La fonctionnalité est préservée uniquement avec ENOSYS. Ce résultat est cohérent avec le mécanisme de repli connu de glibc.

Le profil standard Docker présente déjà ce comportement dans l’environnement testé. Le test ne prouve pas que toutes les versions de Docker ont cette politique, ni que nos profils permissifs offrent un niveau de sécurité équivalent.

Il n’a pas été testé si `clone` pouvait être interdit lorsque `clone3` est autorisé. Nous ne pouvons donc pas conclure à une configuration minimale ou à une diminution globale du risque. Les configurations ont été observées une fois chacune pour cet exercice ; aucune mesure statistique de performance n’a été réalisée.

**Intérêt scientifique :** validation pratique du phénomène qui motive notre problématique. Ce comportement est déjà connu : `clone3` sert de contrôle positif pédagogique, et non de découverte ni de candidat principal à une amélioration du profil standard.


## 3. Étude exploratoire : sélectionner les applications et les appels candidats

La consultation des documentations de GNU Coreutils et SQLite nous a orientés vers deux applications existantes, aux finalités vérifiables et aux comportements différents. Nous ne cherchions pas à programmer nous-mêmes un mécanisme de repli. Nous avons choisi `cp` pour ses différentes méthodes de copie et SQLite pour la gestion de fichiers auxiliaires, des transactions et de la persistance des données en mode WAL.

Dans cette phase, `strace -e inject=...` simule les erreurs pour observer les réactions. Les traces portant la mention `INJECTED` ne démontrent pas un refus effectif par un profil seccomp. Les extraits ci-dessous proviennent des relevés transcrits dans l’étude exploratoire ; les fichiers de traces complets de cette phase ne figurent pas dans l’archive du projet.

### 3.1 — Application A — GNU Coreutils cp 9.7

#### Pourquoi cp ?

La copie de fichiers offre une fonctionnalité facile à vérifier avec `cmp` et SHA256. L'application peut employer plusieurs chemins de copie : clonage, transfert optimisé et lecture/écriture classique. Cela permet d'étudier si un appel utilisé est réellement indispensable et si le code d'erreur influence le choix d'un chemin alternatif.

#### Premier test : copie classique

```bash
sudo docker run --rm --network none seccomp-lab:training sh -c '
  dd if=/dev/urandom of=/tmp/source bs=1M count=4 status=none
  strace -e trace=copy_file_range,ioctl,read,write,statx \
    cp --reflink=never /tmp/source /tmp/destination
  sha256sum /tmp/source /tmp/destination
'
```

Un fichier de 4 Mio est copié. `--reflink=never` a été choisi initialement pour éviter le clonage, mais ce choix limite justement les chemins optimisés que nous cherchons à observer.

Résultats : appels `read` et `write` par blocs de 262144 octets, sortie 0, aucune invocation de `copy_file_range`, `ioctl` ou `statx` visible. Les deux empreintes SHA256 sont identiques (`6ec377d09b639664b4fc3df134e9cc824f1d88fd0c55b30d55a0425cac89dbf4`).

**Intérêt :** vérifier la fonctionnalité de référence et comprendre que les options d'une application peuvent influencer les appels observés. Ce premier scénario n'est pas adapté pour étudier un refus de `copy_file_range`, puisqu'il ne l'utilise pas.

#### Second test : permettre les optimisations

```bash
sudo docker run --rm --network none seccomp-lab:training sh -c '
  set -e
  cp --version | head -n 1
  stat -f -c "%T" /tmp
  dd if=/dev/urandom of=/tmp/source bs=1M count=4 status=none
  strace -s 0 -e trace=copy_file_range,ioctl,statx,lseek \
    cp --debug --reflink=auto /tmp/source /tmp/destination
  sha256sum /tmp/source /tmp/destination
  cmp /tmp/source /tmp/destination
  echo "Copie valide"
'
```

`--reflink=auto` permet à cp de tenter le clonage ; `--debug` renseigne sur la stratégie sélectionnée. `cmp` vérifie directement l'identité des octets, `set -e` arrête le script en cas d'échec.

Sortie observée (arguments longs abrégés) :

```text
cp (GNU coreutils) 9.7
overlayfs
ioctl(4, BTRFS_IOC_CLONE or FICLONE, 3) = -1 EOPNOTSUPP (Operation not supported)
copy_file_range(3, NULL, 4, NULL, ..., 0) = 4194304
copy_file_range(3, NULL, 4, NULL, ..., 0) = 0
lseek(0, 0, SEEK_CUR) = 0
copy offload: yes, reflink: unsupported, sparse detection: no
+++ exited with 0 +++
Copie valide
```

Les deux SHA256 sont identiques (`7058f000c190dc65a2a9a233f8fd04f63fddc5c74d9fa8f05a562e26aab2b7b6`).

Interprétation : le clonage FICLONE échoue naturellement dans cette configuration ; cp utilise ensuite `copy_file_range` avec succès. EOPNOTSUPP ne signifie pas que seccomp a interdit l'appel. La cause exacte du retour n'a pas été isolée, mais aucun refus personnalisé n'a été appliqué.

#### Refus individuel de copy_file_range

Les deux commandes effectivement exécutées ne diffèrent que par EPERM/ENOSYS. Elles sont présentées ci-dessous sous forme d'une boucle équivalente, pour éviter la duplication ; chaque itération lance un conteneur neuf.

```bash
for error in EPERM ENOSYS; do
  sudo docker run --rm --network none -e ERR="$error" seccomp-lab:training sh -c '
    dd if=/dev/zero of=/tmp/source bs=1M count=4 status=none
    strace -s 0 -e trace=copy_file_range,ioctl \
      -e inject=copy_file_range:error=$ERR \
      cp --debug --reflink=auto /tmp/source /tmp/destination
    echo "Code de sortie cp : $?"
    cmp /tmp/source /tmp/destination
    echo "Code de verification : $?"
  '
done
```

| Erreur | ioctl FICLONE | copy_file_range | Sortie cp | Sortie cmp |
|---|---|---|---:|---:|
| EPERM | EOPNOTSUPP naturel | -1 EPERM (INJECTED) | 0 | 0 |
| ENOSYS | EOPNOTSUPP naturel | -1 ENOSYS (INJECTED) | 0 | 0 |

Dans les deux cas, `copy offload: unsupported, reflink: unsupported, sparse detection: no`. La copie est valide. Le chemin alternatif exact n'était pas visible dans ces traces, puisque read/write n'étaient pas sélectionnés.

Le passage de `/dev/urandom` à `/dev/zero` rend le contenu reproductible, mais peut influencer la gestion des fichiers creux. Les comparaisons avec le témoin précédent sont donc préliminaires ; le futur témoin devra utiliser strictement les mêmes données et options.

#### Refus individuel de ioctl

```bash
sudo docker run --rm --network none seccomp-lab:training sh -c '
  dd if=/dev/zero of=/tmp/source bs=1M count=4 status=none
  for error in EPERM ENOSYS; do
    echo "===== Test $error ====="
    rm -f /tmp/destination
    strace -s 0 -e trace=ioctl,copy_file_range \
      -e inject=ioctl:error=$error \
      cp --debug --reflink=auto /tmp/source /tmp/destination
    echo "Code de sortie cp : $?"
    cmp /tmp/source /tmp/destination
    echo "Code de verification : $?"
  done
'
```

| Erreur | ioctl FICLONE | copy_file_range | Sortie cp | Sortie cmp |
|---|---|---|---:|---:|
| EPERM | -1 EPERM (INJECTED) | 4194304 puis 0 | 0 | 0 |
| ENOSYS | -1 ENOSYS (INJECTED) | 4194304 puis 0 | 0 | 0 |

`copy offload: yes` dans les deux cas. Le refus simulé de FICLONE est toléré et le transfert optimisé prend le relais.

Limite : `ioctl` est une interface générique à de nombreuses opérations. Le test ne démontre pas que toutes ses utilisations peuvent être interdites. Si la campagne cible uniquement FICLONE par filtrage d'argument, il faudra compter une opération restreinte et non un syscall entièrement interdit ; ne pas mélanger ces deux métriques.

#### Double refus uniforme

```bash
sudo docker run --rm --network none seccomp-lab:training sh -c '
  dd if=/dev/zero of=/tmp/source bs=1M count=4 status=none
  for error in EPERM ENOSYS; do
    echo "===== Double refus $error ====="
    rm -f /tmp/destination
    strace -s 0 -e trace=ioctl,copy_file_range,read,write \
      -e inject=ioctl:error=$error \
      -e inject=copy_file_range:error=$error \
      cp --debug --reflink=auto /tmp/source /tmp/destination
    echo "Code de sortie cp : $?"
    cmp /tmp/source /tmp/destination
    echo "Code de verification : $?"
  done
'
```

Extraits :

```text
===== Double refus EPERM =====
ioctl(...) = -1 EPERM (Operation not permitted) (INJECTED)
copy_file_range(...) = -1 EPERM (Operation not permitted) (INJECTED)
read(3, ..., 262144) = 262144
write(4, ..., 262144) = 262144
[alternance de lectures et écritures jusqu'à la fin du fichier]
copy offload: unsupported, reflink: unsupported, sparse detection: no
Code de sortie cp : 0
Code de verification : 0
===== Double refus ENOSYS =====
ioctl(...) = -1 ENOSYS (Function not implemented) (INJECTED)
copy_file_range(...) = -1 ENOSYS (Function not implemented) (INJECTED)
[même chemin de copie par read/write]
Code de sortie cp : 0
Code de verification : 0
```

Les 4 Mio sont transférés par lecture/écriture classique (16 blocs de 256 Kio). Le mécanisme de repli est directement visible.

```mermaid
flowchart TD
  A[cp --reflink=auto] --> B[ioctl FICLONE]
  B -->|Erreur naturelle ou injectée| C[copy_file_range]
  C -->|Réussite| E[Copie valide]
  C -->|EPERM ou ENOSYS injecté| D[read / write]
  D --> E
```

#### Bilan et décision cp

| Configuration exploratoire | ioctl | copy_file_range | Copie valide |
|---|---|---|---|
| Témoin optimisé | EOPNOTSUPP naturel | Succès | Oui |
| Refus A EPERM | EPERM | Succès | Oui |
| Refus A ENOSYS | ENOSYS | Succès | Oui |
| Refus B EPERM | EOPNOTSUPP naturel | EPERM | Oui |
| Refus B ENOSYS | EOPNOTSUPP naturel | ENOSYS | Oui |
| Double EPERM | EPERM | EPERM | Oui |
| Double ENOSYS | ENOSYS | ENOSYS | Oui |

Les refus sont simulés, pas imposés par seccomp. Les deux codes sont tolérés dans le scénario. Les combinaisons mixtes n'ont pas été testées. Le candidat A est `ioctl`, le candidat B `copy_file_range`, Leur autorisation initiale et leur interdiction complète seront vérifiées lors de la construction des profils définitifs.

**Décision :** retenir cp comme cas comparatif de repli fonctionnel. Il peut fournir un résultat négatif concernant l'avantage de la stratégie différenciée. Le test ne couvre ni toutes les options de cp, ni les métadonnées, ni les performances. Aucun gain de sécurité n'est démontré à ce stade.

### 3.2 — Application B — SQLite 3.46.1

#### Pourquoi SQLite ?

SQLite offre un scénario différent : création d'une base persistante, transactions, synchronisation des données et réouverture. L'interface en ligne de commande évite de développer une application spécifique. Nous pouvons vérifier un résultat concret (nombre de lignes, somme des identifiants, intégrité structurelle), tout en étudiant la tolérance aux refus d'opérations sur les fichiers.

#### Préparation

```bash
mkdir -p experiments/sqlite profiles/sqlite results/sqlite/pilot
```

`experiments/sqlite/Dockerfile` :

```dockerfile
FROM seccomp-lab:training
RUN apt-get update && \
    apt-get install -y --no-install-recommends sqlite3 && \
    rm -rf /var/lib/apt/lists/*
```

```bash
sudo docker build -t seccomp-lab:sqlite experiments/sqlite/
sudo docker run --rm --network none seccomp-lab:sqlite sqlite3 --version
```

Version observée : 3.46.1, 2024-08-13, 64 bits, identifiant de source `c9c2ab54ba1f5f46360f1b4f35d849cd3f080e6fc2b6c60e91b16c63f69aalt1`.

#### Scénario SQL réellement utilisé

Fichier `experiments/sqlite/workload.sql` :

```sql
.bail on

PRAGMA journal_mode=WAL;
PRAGMA synchronous=FULL;

CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    content TEXT NOT NULL
);

BEGIN TRANSACTION;

WITH RECURSIVE compteur(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM compteur WHERE n < 1000
)
INSERT INTO documents (id, content)
SELECT n, printf('%01024d', n)
FROM compteur;

COMMIT;

SELECT COUNT(*) FROM documents;

PRAGMA wal_checkpoint(TRUNCATE);
PRAGMA integrity_check;
```

Le mode WAL journalise les modifications avant leur report dans la base principale. `synchronous=FULL` conserve les exigences de synchronisation ; nous ne cherchons pas à contourner la durabilité. La transaction insère 1000 lignes avec un texte de 1024 caractères. Le checkpoint TRUNCATE reporte les données et tronque le WAL en cas de succès. `integrity_check` vérifie la cohérence structurelle. `.bail on` arrête le script à la première erreur.

#### Témoin et inventaire des appels

```bash
sudo docker run --rm --network none \
  -v "$PWD/experiments/sqlite/workload.sql:/tmp/workload.sql:ro" \
  seccomp-lab:sqlite sh -c '
    set -e
    sqlite3 --version
    stat -f -c "%T" /tmp
    strace -c sqlite3 /tmp/test.db < /tmp/workload.sql
    echo "===== Verification apres reouverture ====="
    sqlite3 /tmp/test.db "
      SELECT COUNT(*) FROM documents;
      SELECT SUM(id) FROM documents;
      PRAGMA integrity_check;
    "
  '
```

Sortie fonctionnelle :

```text
overlayfs
wal
1000
0|0|0
ok
===== Verification apres reouverture =====
1000
500500
ok
```

Le checkpoint rapporte 0 (pas de blocage), 0 et 0 après troncature. Le nombre de lignes et la somme 1000 × 1001 / 2 sont conformes. La réouverture vérifie la persistance après fermeture normale, pas la résistance à une panne.

Résumé strace : 1628 invocations, 16 erreurs, 33 types recensés dans le tableau (hors appels non comptabilisés par strace). Extrait :

| Appel | Invocations | Erreurs |
|---|---:|---:|
| pwrite64 | 1024 | 0 |
| pread64 | 343 | 0 |
| fdatasync | 10 | 0 |
| ftruncate | 3 | 0 |
| fcntl | 62 | 0 |
| mmap | 31 | 0 |
| fchown | 3 | 0 |
| ioctl | 3 | 3 |
| openat | 18 | 2 |
| newfstatat | 15 | 7 |
| access | 2 | 2 |
| connect | 2 | 2 |

Les erreurs sont compatibles avec un scénario fonctionnel réussi. Leur origine ne se déduit pas d'un simple résumé. `fallocate` et `fsync` n'ont pas été observés. `fdatasync` et `fcntl` sont volontairement préservés en raison de leur rôle dans la durabilité et le verrouillage ; pread64/pwrite64 ne sont pas retenus pour ce pilote. Le temps strace (0,016214 s cumulé) n'est pas une mesure de latence applicative.

#### Identification précise des opérations

Premier essai sans workload, entrée `/dev/null` :

```bash
sudo docker run --rm --network none \
  -v "$PWD/experiments/sqlite/workload.sql:/tmp/workload.sql:ro" \
  seccomp-lab:sqlite strace -y -e trace=ftruncate,fchown,ioctl \
  sqlite3 /tmp/test.db < /dev/null
```

Quatre appels ioctl TCGETS échouent avec ENOTTY ; aucun fchown/ftruncate ; sortie 0. Ce test ne charge pas le scénario SQL et sert seulement à distinguer le démarrage du CLI du travail de la base.

Véritable scénario :

```bash
sudo docker run --rm --network none \
  -v "$PWD/experiments/sqlite/workload.sql:/tmp/workload.sql:ro" \
  seccomp-lab:sqlite sh -c '
    strace -y -e trace=ftruncate,fchown,ioctl \
      sqlite3 /tmp/test.db < /tmp/workload.sql
  '
```

Extraits :

```text
ioctl(2<pipe:[...]>, TCGETS, ...) = -1 ENOTTY
ioctl(1<pipe:[...]>, TCGETS, ...) = -1 ENOTTY
ioctl(0</tmp/workload.sql>, TCGETS, ...) = -1 ENOTTY
fchown(4</tmp/test.db-journal>, 0, 0) = 0
wal
fchown(4</tmp/test.db-wal>, 0, 0) = 0
fchown(5</tmp/test.db-shm>, 0, 0) = 0
ftruncate(5</tmp/test.db-shm>, 3) = 0
1000
ftruncate(3</tmp/test.db>, 1376256) = 0
ftruncate(4</tmp/test.db-wal>, 0) = 0
0|0|0
ok
+++ exited with 0 +++
```

`ioctl` sert ici à détecter les terminaux dans le CLI. On l'écarte pour privilégier le moteur SQLite. `fchown` ajuste les propriétaires des fichiers auxiliaires ; `ftruncate` intervient dans la gestion des tailles de SHM, de la base et du WAL. Les deux réussissent au témoin et sont donc retenus comme candidats exploratoires, avec des rôles distincts.

#### Refus individuels avec strace

```bash
sudo docker run --rm --network none \
  -v "$PWD/experiments/sqlite/workload.sql:/tmp/workload.sql:ro" \
  seccomp-lab:sqlite sh -c '
    for syscall in fchown ftruncate; do
      for error in EPERM ENOSYS; do
        echo "===== $syscall / $error ====="
        rm -f /tmp/test.db*
        strace -y -e trace=fchown,ftruncate \
          -e inject=$syscall:error=$error \
          sqlite3 /tmp/test.db < /tmp/workload.sql
        echo "Code de sortie SQLite : $?"
        echo "===== Verification ====="
        sqlite3 -batch -bail /tmp/test.db "
          SELECT COUNT(*) FROM documents;
          SELECT SUM(id) FROM documents;
          PRAGMA integrity_check;
        "
        echo "Code de verification : $?"
        echo
      done
    done
  '
```

Chaque itération supprime les fichiers de la base dans le conteneur. La vérification est réalisée sans injection, pour examiner l'état laissé par SQLite. Il ne faut pas confondre le code de sortie de cette vérification avec celui du workload.

**fchown — résultats observés :**

```text
fchown(4</tmp/test.db-journal>, 0, 0) = -1 EPERM (INJECTED)
fchown(4</tmp/test.db-wal>, 0, 0) = -1 EPERM (INJECTED)
fchown(5</tmp/test.db-shm>, 0, 0) = -1 EPERM (INJECTED)
[les trois ftruncate réussissent]
wal / 1000 / 0|0|0 / ok
Code de sortie SQLite : 0
1000 / 500500 / ok
Code de verification : 0
```

Avec ENOSYS, les mêmes trois appels échouent avec ENOSYS et tous les critères fonctionnels restent conformes. Aucun syscall de remplacement n'a été identifié : il s'agit d'une tolérance à l'erreur, plutôt que d'un mécanisme de repli démontré. Les fichiers sont créés dans un conteneur exécuté en root (UID/GID demandés 0/0) ; cela limite la portée du résultat. À ce stade exploratoire, les propriétaires et modes de fichiers n'ont pas été mesurés explicitement ; la campagne définitive journalisera ceux de la base principale.

**ftruncate — résultats observés :**

```text
ftruncate(5</tmp/test.db-shm>, 3) = -1 EPERM (INJECTED)
Runtime error near line 6: disk I/O error (10)
fchown(5</tmp/test.db-shm>, 0, 0) = 0
ftruncate(5</tmp/test.db-shm>, 3) = -1 EPERM (INJECTED)
+++ exited with 1 +++
Code de sortie SQLite : 1
Error: in prepare, no such table: documents
Code de verification : 1
```

Avec ENOSYS, le même échec est observé (deux refus sur le fichier SHM, erreur I/O 10, table absente, codes 1). La sélection du mode WAL avait réussi, mais la création de la table échoue. Les insertions, le checkpoint et integrity_check ne sont pas atteints. Cela ne démontre pas une corruption de la base : la fonctionnalité prévue n'a pas pu être réalisée.

#### Bilan et décision SQLite

| Critère | Témoin | fchown EPERM | fchown ENOSYS | ftruncate EPERM | ftruncate ENOSYS |
|---|---|---|---|---|---|
| WAL | Oui | Oui | Oui | Oui | Oui |
| Création table | Oui | Oui | Oui | Non | Non |
| Nombre de lignes | 1000 | 1000 | 1000 | Non atteint | Non atteint |
| Checkpoint | 0/0/0 | 0/0/0 | 0/0/0 | Non atteint | Non atteint |
| Intégrité | ok | ok | ok | Non vérifiée | Non vérifiée |
| Réouverture : données attendues | Oui | Oui | Oui | Non | Non |
| Sortie SQLite / vérification | 0/0* | 0/0 | 0/0 | 1/1 | 1/1 |

*Le témoin s'est terminé sans erreur apparente sous `set -e` ; les deux codes n'ont pas été imprimés séparément.

**Décision :** retenir SQLite, A = fchown et B = ftruncate, Leur autorisation initiale sera vérifiée dans le profil de référence. Ces appels offrent un contraste entre tolérance à l'échec et dépendance fonctionnelle. Les doubles refus et stratégies mixtes restent à tester. La durabilité en cas de panne, la concurrence entre connexions et les changements de propriétaire effectifs ne sont pas validés par ce scénario.


## 4. Passage à un protocole définitif

Les observations exploratoires nous ont conduits à retenir `ioctl` et `copy_file_range` pour cp, `fchown` et `ftruncate` pour SQLite. Nous avons conservé les deux codes d’erreur même lorsque les premières observations ne montraient pas de différence fonctionnelle. Nous voulions confronter notre hypothèse aux résultats, et non sélectionner uniquement des cas favorables.

### 4.1 Choix du profil de référence et génération

Nous avons abandonné les profils permissifs utilisés dans les exercices pour partir du [profil Moby correspondant au commit Docker](https://raw.githubusercontent.com/moby/moby/54cd494d0b39/vendor/github.com/moby/profiles/seccomp/default.json), conservé dans [profiles/docker-baseline.json](../profiles/docker-baseline.json). L’action par défaut est `SCMP_ACT_ERRNO`, avec `defaultErrnoRet=1`. Les quatre candidats sont autorisés sans condition dans cette référence. Son équivalence exhaustive avec le filtre intégré Docker n’a pas été démontrée.

Empreinte SHA-256 du profil d’origine :

```text
6416b47770785a41ac59073cdc77d9fe98517df2799dc83ef207e622de3053f6
```

Le [générateur Python](../experiments/generate-profiles.py) crée neuf profils par application : pour chaque candidat refusé, il retire son nom des règles existantes, supprime les groupes devenus vides et ajoute une règle explicite `SCMP_ACT_ERRNO` avec le code choisi. Le [script de vérification](../experiments/verify-profiles.py) compare les règles par appel système et les autres paramètres à la référence.

```bash
python3 experiments/generate-profiles.py
python3 experiments/verify-profiles.py
```

Résultat consigné : 18 profils conformes sur 18. P0 conserve les deux candidats autorisés, P1–P3 utilisent EPERM, P4–P6 ENOSYS et P7–P8 combinent les codes. La matrice complète figure dans le [protocole](02-protocole-experimental.md). Les refus portent sur les appels entiers, pas uniquement sur leurs arguments. Cette vérification est statique ; les traces de la campagne permettent ensuite de contrôler les retours effectivement observés.

### 4.2 Fixer les données et les critères

Pour cp, nous avons remplacé les fichiers aléatoires puis remplis de zéros par un fichier déterministe de 4 Mio, constitué de la séquence des octets 0 à 255 répétée 16 384 fois. Nous évitons ainsi de comparer des contenus différents ou un fichier entièrement nul susceptible d’influencer la détection des zones creuses.

```bash
python3 -c 'import sys; sys.stdout.buffer.write(bytes(range(256)) * 16384)' > /tmp/source
```

Le scénario définitif conserve `cp --debug --reflink=auto`, vérifie la sortie 0, la taille de 4 194 304 octets et l’identité des fichiers avec `cmp`. Les empreintes sont journalisées. Pour SQLite, nous conservons la charge WAL de l’exploration, les contrôles d’intégrité et la réouverture sous le même profil. Les résultats attendus sont détaillés dans le protocole.

Les deux scénarios ont été validés avec P0 : les fonctionnalités attendues sont atteintes et les candidats sont observés. À partir de cette étape, strace sert uniquement à observer ; les refus sont imposés par seccomp.

## 5. Mettre en place un lanceur commun

Pour éviter les différences de manipulation entre opérateurs, nous avons utilisé le kit [seccomp-campagne](../seccomp-campagne/) :

| Fichier | Rôle |
|---|---|
| [run-seccomp-test](../seccomp-campagne/run-seccomp-test) | Sélection de l’application, de l’image et du profil, lancement et journalisation |
| [cp-test.sh](../seccomp-campagne/cp-test.sh) | Création du fichier, copie sous strace, validation fonctionnelle |
| [sqlite-test.sh](../seccomp-campagne/sqlite-test.sh) | Exécution du SQL, vérification des sorties, réouverture et verdict |
| [workload.sql](../seccomp-campagne/workload.sql) | Charge SQL utilisée par le lanceur |

Les copies des scripts et profils utilisées sur la VM étaient installées dans `/opt/seccomp-campaign`, le lanceur dans `/usr/local/sbin`. Nous avons vérifié les empreintes du kit avant installation. Les fichiers installés étaient protégés contre la modification par les opérateurs non privilégiés ; les droits sudo étaient limités aux commandes prévues. L’objectif était de ne pas exécuter avec privilèges des scripts modifiables depuis l’espace partagé.

Le lanceur vérifie les arguments, fixe le PATH et le socket Docker, sélectionne l’image locale par son identifiant et journalise l’empreinte du profil. Les options utilisées sont `--rm --pull=never --network none` et `--security-opt seccomp=...`. Le SQL est monté en lecture seule. Chaque essai dispose ainsi d’un conteneur neuf ; cela ne réinitialise pas les caches de l’hôte. L’identifiant d’image local est fixé, mais le lanceur ne recalcule pas une empreinte indépendante de son contenu avant chaque essai. Les images elles-mêmes ne figurent pas dans l’archive.

### Validation avant collecte

Nous avons testé cp avec P0/P3 et SQLite avec P0/P1 : les quatre validations ont réussi. L’autre opérateur a également exécuté cp P0 avec les mêmes retours et le même verdict. Une première tentative d’autorisation sudo avait échoué avant tout lancement applicatif ; après vérification des autorisations, le test a réussi. La cause exacte du premier refus n’a pas été établie. Ces validations ne font pas partie des 72 exécutions.

## 6. Réalisation de la campagne

Nous avons ajouté une vérification croisée avant la campagne principale : chaque opérateur exécute une fois les neuf profils de l’application de l’autre, puis trois répétitions des neuf profils sur son application principale. Les deux opérateurs utilisent la même VM et les mêmes scripts.

| Série | cp | SQLite | Total |
|---|---:|---:|---:|
| Contrôles croisés | 9 | 9 | 18 |
| Campagne principale | 27 | 27 | 54 |
| Total | 36 | 36 | 72 |

Boucle Bash de la campagne principale, telle que documentée (avec `app=sqlite` pour l’autre application) :

```bash
app=cp
for repetition in {1..3}; do
  for profil in P{0..8}; do
    fichier="results/$app/campaign/${profil}-R${repetition}.log"
    sudo -n /usr/local/sbin/run-seccomp-test "$app" "$profil" > "$fichier" 2>&1
    code=$?
    echo "LAUNCHER_EXIT=$code" >> "$fichier"
    echo "Code lanceur : $code"
  done
done
```

Cette commande historique écrirait dans les relevés existants si elle était relancée telle quelle. Pour reproduire les tests sans les écraser, suivre les instructions du [protocole expérimental](02-protocole-experimental.md). Les contrôles croisés utilisent une seule boucle P0–P8 et des fichiers distincts sous `pilot/cross-check/`.

Nous avons conservé les échecs fonctionnels comme résultats, sans modifier les scénarios, les candidats ou les profils pendant la collecte. Les marqueurs `APP_EXIT`, `FUNCTIONAL`, `LAUNCHER_EXIT` et, pour SQLite lorsque la réouverture est atteinte, `REOPEN_EXIT` et `DB_OWNER_MODE`, permettent de distinguer les étapes du test.

### Exemples de relevés définitifs

Extrait abrégé de [cp P3-R1](../results/cp/campaign/P3-R1.log) :

```text
ioctl(4, BTRFS_IOC_CLONE or FICLONE, 3) = -1 EPERM (Operation not permitted)
copy_file_range(3, NULL, 4, NULL, 9223372035781033984, 0) = -1 EPERM (Operation not permitted)
read(3, ""..., 262144)                  = 262144
write(4, ""..., 262144)                 = 262144
[...]
FUNCTIONAL=PASS
LAUNCHER_EXIT=0
```

Extrait abrégé de [SQLite P2-R1](../results/sqlite/campaign/P2-R1.log) :

```text
Runtime error near line 4: disk I/O error (10)
ftruncate(5</tmp/test.db-shm>, 3)       = -1 EPERM (Operation not permitted)
[...]
APP_EXIT=1
FUNCTIONAL=FAIL
LAUNCHER_EXIT=1
```

Le premier illustre un refus réel suivi d’un repli fonctionnel ; le second un refus qui empêche la création de la table. Le script final n’effectue pas la réouverture lorsque le premier scénario échoue, contrairement aux vérifications exploratoires. Les résultats complets figurent dans la [synthèse expérimentale](04-synthese-experimentale.md).

## 7. Contrôles et conservation des relevés

Après la collecte, nous avons contrôlé les fichiers sans relancer les expériences. Les vérifications ont porté sur les marqueurs fonctionnels, les retours des appels, les images et les empreintes des profils.

| Contrôle | Résultat consigné |
|---|---|
| Profils vérifiés statiquement | 18/18 |
| Relevés présents | 54 principaux + 18 croisés |
| Verdicts cp | 36 PASS |
| Verdicts SQLite | 12 PASS, 24 FAIL |
| Retours des candidats | Concordants entre les quatre observations par configuration |
| Images attendues | 36 occurrences par application |
| Empreintes des profils | 72/72 conformes |
| Repli cp lorsque copy_file_range est refusé | 24/24 : 16 lectures et 16 écritures de 256 Kio |
| Propriétés de la base principale SQLite | 12/12 réussites : `0:0 644` |
| Empreintes des relevés | 72/72 conformes |

Le script SQLite journalise les propriétés de la base principale sans les comparer automatiquement ; nous avons effectué cette comparaison séparément. Elle ne couvre pas les propriétés des fichiers auxiliaires ni les autres contextes de droits. Un premier contrôle des empreintes des profils utilisait un chemin incomplet ; la correction de la commande a permis de valider les 72 correspondances, sans modifier les traces.

Le [manifeste SHA-256](campaign-sha256.txt) permet de contrôler les relevés depuis la racine du dépôt :

```bash
find results -type f -name '*.log' | wc -l
sha256sum -c docs/campaign-sha256.txt
```

Nous avons archivé le laboratoire et créé une empreinte de l’archive sur la VM. Le manifeste n’est pas signé : il permet de détecter les modifications relativement à une copie fiable, pas de prouver à lui seul l’antériorité des résultats. Les relevés sont conservés dans [results](../results/) avec leurs chemins d’origine. Les traces d’exploration citées plus haut sont des transcriptions, et non des fichiers bruts ajoutés après coup.

## 8. Bilan technique et suite de la lecture

Notre démarche nous a permis de distinguer les appels observés, ceux dont le refus est toléré et ceux indispensables au scénario. Le cas clone3 avait confirmé l’existence d’un effet du code d’erreur, sans constituer un résultat nouveau. L’exploration de cp et SQLite a montré des comportements différents, puis les profils dérivés de Moby ont permis de les confronter à un véritable confinement.

Après la campagne, nous avons rapproché les traces des implémentations de [GNU Coreutils 9.7](https://github.com/coreutils/coreutils/blob/v9.7/src/copy.c) et [SQLite 3.46.1](https://github.com/sqlite/sqlite/blob/version-3.46.1/src/os_unix.c). Cette analyse post-expérimentale, les résultats consolidés, la réponse à notre hypothèse et les limites sont présentés dans la [synthèse expérimentale](04-synthese-experimentale.md). Nous ne confondons pas la réussite fonctionnelle du scénario avec une démonstration de réduction du risque ou de garanties de sécurité générales.
