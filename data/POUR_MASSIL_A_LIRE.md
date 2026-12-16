# Catalogue SkinMatch : ce qu'il reste à faire

Situation au 16 décembre 2026, sur **24 109 produits** :

| | Produits |
|---|---|
| Composition complète (avec allergènes, alerte grossesse, substances interdites) | 12 475 |
| Plus commercialisés | 1 490 |
| **Encore sans composition** | **10 144** |

Tout ce qui se trouvait en ligne sur les sites accessibles a déjà été récupéré : sites des marques, VIDAL, pharmacies et parapharmacies en ligne. Les produits restants n'ont pas de fiche en ligne. Ce sont surtout d'anciens formats, des coffrets, des éditions limitées et des produits vendus uniquement en pharmacie. Il faut donc demander leur composition aux marques ou la recopier depuis l'emballage.

## Les fichiers

### 1. `SKIN_MATCH_CATALOGUE_UNIFIE.xlsx`, le catalogue complet

C'est le fichier de référence, à consulter seulement : on ne le remplit pas directement. La feuille « Synthèse » donne les chiffres. Les colonnes utiles :
- « Liste INCI complète (ordre officiel) » : la composition.
- « Allergènes parfumants identifiés » et « Grossesse / allaitement » : calculés automatiquement à partir de la composition.
- « EAN/GTIN » : code-barres sûr.
- « Code-barres proposé (à confirmer) » : code probable, encore à vérifier.

### 2. `demandes_fournisseurs.xlsx`, le travail principal

- **Résumé par marque** : nombre de produits sans composition, marque par marque. On commence par les marques qui en ont le plus, puisqu'une seule demande couvre beaucoup de produits.
- **Compositions manquantes** (10 144 lignes) : remplir la colonne « Composition INCI » et la colonne « Source ». La source peut être une fiche technique de la marque, une photo de l'emballage, un mail du laboratoire…
- **Plus commercialisés** (1 490 lignes) : à compléter seulement si la composition est retrouvée. Sinon, on les laisse tels quels.
- **Codes-barres à fournir** (413 lignes) : produits sans code-barres sûr. Vérifier le code proposé sur l'emballage ou auprès de la marque, puis l'écrire dans la dernière colonne.

### 3. `compositions_a_trancher.xlsx` (333 lignes)

Pour ces produits, deux sites publient deux compositions différentes sous le même code-barres. C'est en général une ancienne et une nouvelle formule. Il faut regarder l'emballage ou demander à la marque, puis écrire A, B ou C dans la colonne « Choix ».

### 4. `MASSYL_codes_barres_a_corriger.xlsx` (100 lignes)

Ces fiches ont un code-barres faux, parce que le même code a été attribué à plusieurs produits différents. Le bon code a été retrouvé : il faut répondre OUI ou NON dans la dernière colonne. Les explications sont dans la feuille « À lire ».

## Règles à respecter

1. **Ne jamais inventer ni « deviner » une composition.** Une seule erreur se retrouve devant les utilisateurs de l'app (allergies, grossesse). Si on n'est pas sûr, on laisse vide.
2. Recopier la liste INCI **en entier et dans l'ordre exact** de l'emballage, de préférence en version INCI (latin/anglais) plutôt qu'en traduction française.
3. Une composition ne vaut que pour **la même formule**. Un autre format (30 ml / 50 ml) a souvent la même composition, mais une version teintée, enfant ou SPF différent n'a pas la même.
4. Un code-barres doit être vérifié sur l'emballage ou dans une source officielle avant d'être noté comme sûr.
5. Toujours remplir la colonne « Source ».

## Une fois rempli

Renvoyer les fichiers remplis sans modifier les autres colonnes (ID produit, code-barres). Elles servent à réintégrer automatiquement les réponses dans le catalogue. Les allergènes et les alertes grossesse sont alors recalculés tout seuls.
