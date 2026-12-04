# Composants tiers

Le fichier `profiles/docker-baseline.json` provient du projet Moby (composant `moby/profiles`), à la référence utilisée pour notre campagne :
https://github.com/moby/moby/blob/54cd494d0b39/vendor/github.com/moby/profiles/seccomp/default.json

Le projet [moby/profiles](https://github.com/moby/profiles/blob/main/LICENSE) publie ses profils sous licence Apache-2.0. Une copie du texte de la licence figure dans [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).

Les fichiers `profiles/cp/P0.json` et `profiles/sqlite/P0.json` sont des copies reformattées du profil de référence. Les profils P1 à P8 de chaque application sont des versions modifiées par les auteurs de cette expérimentation : les règles des appels candidats sont adaptées pour imposer les refus EPERM ou ENOSYS. Ces fichiers restent identiques aux fichiers utilisés pendant la campagne ; leurs empreintes sont conservées.

Cette mention concerne les composants tiers ; elle ne définit pas la licence des contributions originales du binôme.
