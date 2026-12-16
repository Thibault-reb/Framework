# Corrigé du TP MongoDB : la barre de recherche Airbnb Paris… et les pannes

**Document réservé à l'enseignant.**

## Contenu du dossier `correction/`

| Fichier | Rôle |
|---|---|
| [recherche.py](recherche.py) | Version complète de `app/recherche.py` (toutes les fonctions 🛠️ de la partie 2) |
| [partie1.js](partie1.js) | Toutes les requêtes `mongosh` des parties 1, 2.2 et 2.3 |
| [experience_index.py](experience_index.py) | L'expérience de la partie 2.1, mesurée automatiquement |
| [duel.py](duel.py) | Le duel, le pré- et le post-filtrage, la négation (partie 2.4) |
| [test_complet.sh](test_complet.sh) | Rejoue tout le TP (parties 0 à 3.1) et écrit les sorties dans [sorties/](sorties/) |
| [sorties/](sorties/) | Les sorties de référence, produites par `test_complet.sh` |
| [outils/calculer_vecteurs.py](outils/calculer_vecteurs.py) | Recalcule les vecteurs fournis (`data/embeddings.npz`, `data/requetes.json`) |

Commandes utiles (depuis la racine, `.venv` activé) :

```bash
python app/serveur.py --correction        # le front avec la correction (démonstration, vidéo)
python app/verifier.py --correction       # 25 vérifications, toutes ✅
bash correction/test_complet.sh           # tout le TP, ≈ 1 min ; sorties dans correction/sorties/
```

Les valeurs ci-dessous ont été mesurées sur le jeu de données fourni (20 000 annonces, Inside Airbnb Paris, 16/09/2026), MongoDB 9.0.9 (`mongodb-atlas-local:9.0`) et `mongo:8.0`, Docker Desktop 8 cœurs. Sur une VM OpenStack à 4 vCPU, les **comptages** sont identiques (mêmes données, même graine) ; les **temps** peuvent varier d'un facteur 2 ; les résultats de la recherche **approchée** varient légèrement d'une construction d'index à l'autre.

## Ressources mesurées

| Conteneur | RAM (au repos, après le TP) | CPU au repos |
|---|---|---|
| `atlas` (`mongod` + `mongot`) | 1,3 à 1,6 Go | 4 à 7 % |
| `mongo1` (primaire) | 190 à 240 Mo | 3 à 6 % |
| `mongo2`, `mongo3` | ≈ 90 Mo chacun | 2 à 5 % |
| Serveur web + Python | ≈ 100 Mo | < 1 % |
| **Total** | **≈ 2 Go** sur les 8 Go de la VM | |

Disque : images Docker 3,4 Go (`mongodb-atlas-local:9.0` 2,1 Go, `mongo:8.0` 1,3 Go), volumes ≈ 1,3 Go après le TP. Pendant la construction de l'index vectoriel, `atlas` monte brièvement à 1 ou 2 cœurs.

---

## Partie 0 : installation

**Q1.** `price` : la chaîne `"$1,234.00"` devient le nombre `1234.0`. Sans cela, impossible d'écrire `price <= 150` (une comparaison de chaînes donnerait `"$90.00" > "$150.00"`), d'indexer le prix utilement, de calculer une médiane, ou de déclarer le prix comme champ `filter` de l'index vectoriel. `amenities` : la chaîne devient un vrai tableau, ce qui permet `{amenities: "Washer"}` (MongoDB cherche dans le tableau) et un index *multikey*.

**Q2.** Le **schéma flexible** : chaque document a ses propres champs. En SQL, la colonne existerait pour toutes les lignes, avec la valeur `NULL`.

---

## Partie 1 : découvrir MongoDB

Sorties complètes : [sorties/1_partie1.txt](sorties/1_partie1.txt).

| Requête | Résultat |
|---|---|
| `countDocuments({})` | 20 000 |
| Popincourt | 1 773 |
| `price < 100` et `accommodates >= 4` | 131 |
| `Private room` ou `Shared room` | 2 096 |
| 3 plus chères | 21 000 €, 14 000 €, 12 062,50 € |
| `price: {$exists: false}` / `price: null` | **8 688 / 8 688** (43 %) |
| `amenities: "Wifi"` | 18 239 |
| `$all: ["Wifi", "Elevator"]` / `$in` | 6 105 / 18 747 |
| `amenities: ["Wifi", "Elevator"]` | **0** |
| **À vous (1.3)** | **348** |
| 1.5 : quartier le plus cher (médiane, logement entier) | Élysée : 413 annonces, moyenne 588 €, **médiane 355 €** |

**À vous (1.3)** :
```js
db.listings.countDocuments({room_type: "Entire home/apt", accommodates: {$gte: 4}, amenities: "Washer", price: {$lte: 150}})
```

**1.2 Q1.** Texte : `name` ; nombre : `price`, `accommodates` ; tableau : `amenities` ; sous-document : `location`. En SQL : une table `listings`, une table `amenities` et une table d'association `listing_amenities` (3 tables) ; `location` devient deux colonnes. Le document se lit en une seule fois, sans jointure.

**1.2 Q2.** L'identifiant Airbnb (affiché `Long(...)` quand il dépasse 2³¹). `_id` porte un index **unique** créé automatiquement : la seconde insertion échoue avec `E11000 duplicate key error`.

**1.5 Q1.** Ici oui (8 688 tous les deux) : `{price: null}` trouve les documents où le champ vaut `null` **ou est absent**. Ils différeraient si des documents contenaient explicitement `price: null` : `$exists: false` ne les compterait pas. `prepare_data.py` n'écrit jamais de `null`.

**Q2.** Sur un tableau, l'égalité `{amenities: "Wifi"}` est vraie si **un élément** vaut `"Wifi"`. `$all` : le tableau contient **tous** les éléments (ET) ; `$in` : **au moins un** (OU). `{amenities: ["Wifi", "Elevator"]}` : égalité avec **le tableau entier**, ordre compris : aucune annonce n'a exactement ces deux équipements.

**Q3.** Non : 21 000 € la nuit pour un appartement, ce sont des erreurs de saisie ou des prix au mois. Ces valeurs tirent la **moyenne** vers le haut (Élysée : moyenne 588 €, médiane 355 €). La **médiane** décrit mieux un prix typique.

**Q4.** En SQL : `ALTER TABLE` pour ajouter une colonne `vues` (à toutes les lignes) et une table `avis` avec une clé étrangère. Avantage : le modèle évolue sans migration, document par document. Risque : rien n'empêche une faute de frappe (`prix` au lieu de `price`) ou un mauvais type ; la cohérence du schéma devient la responsabilité de l'application (ou d'une validation `$jsonSchema`).

**Q5.** Quand le nombre d'avis n'est **pas borné** : le document grossirait sans limite (16 Mo maximum), chaque lecture de l'annonce chargerait 3 000 avis inutiles, chaque ajout réécrirait un gros document. Règle : on **imbrique** ce qui est petit, borné et lu avec le parent ; on **référence** ce qui est volumineux, non borné ou lu séparément (collection `avis` avec `listing_id`, éventuellement les 5 derniers avis recopiés dans l'annonce).

**Q6.** `$match` filtre ; `$group` joue le rôle du **map** (la clé de regroupement `_id: "$neighbourhood_cleansed"` = la clé émise) **et** du **reduce** (les accumulateurs `$sum`, `$avg`, `$median`). Dans la base : pas d'export des 20 000 documents, le filtre utilise les index, le résultat est immédiat (quelques ms) et toujours à jour. Spark devient pertinent quand les données dépassent une machine ou qu'on croise plusieurs sources, en lot.

---

## Partie 2 : la barre de recherche

Code complet : [recherche.py](recherche.py). Vérification : [sorties/2_verifier_correction.txt](sorties/2_verifier_correction.txt) (25 ✅).

**Erreurs fréquentes à anticiper :**

| Symptôme | Cause | Indication à donner |
|---|---|---|
| 345 au lieu de 348 | `$lt` au lieu de `$lte` | « prix **max** 150 : 150 est-il accepté ? » |
| 2.1 : « Wifi ET Washer » donne trop de résultats | `$in` au lieu d'un `$and` d'égalités | relire la docstring |
| Le front n'affiche pas de plan | `rechercher_filtres` renvoie `list(...)` | renvoyer le curseur |
| 2.2 : 0 résultat, sans erreur | `[lat, lon]` au lieu de `[lon, lat]`, ou rayon en km | GeoJSON = `[longitude, latitude]`, `maxDistance` en mètres |
| 2.2 : erreur `$geoNear was not the first stage in the pipeline` | `$match` placé avant `$geoNear` | utiliser l'option `query` de `$geoNear` |
| 2.3 : résultats dans un ordre quelconque, ou pas de score dans le front | score projeté mais pas trié (ou l'inverse) | projeter **et** trier sur `{"$meta": "textScore"}` |
| 2.4 : erreur `"numCandidates" must be omitted when "exact" is set to true` | les deux options en même temps | `exact` **ou** `numCandidates` |
| 2.4 : `similaires` renvoie l'annonce elle-même | pas d'exclusion | demander `k + 1` et écarter par `$match` |
| 2.5 : `prix_median` à `null` pour un quartier | normal si aucune annonce n'a de prix | — |

### 2.1 Les filtres et l'expérience des index

Sorties : [sorties/2.1_experience_index.txt](sorties/2.1_experience_index.txt). Recherche : Popincourt, prix ≤ 150, triée par note puis avis, 20 résultats ; **285** annonces respectent le filtre.

| | Index | Étapes | Clés lues | Docs lus | `SORT` | Temps |
|---|---|---|---|---|---|---|
| 1 | aucun | `PROJECTION_SIMPLE ← SORT ← COLLSCAN` | 0 | **20 000** | oui | 10-25 ms |
| 2 | `{price}` | `PROJECTION_SIMPLE ← SORT ← FETCH ← IXSCAN` | 3 162 | 3 162 | oui | 6-11 ms |
| 3 | `{quartier, prix}` | `PROJECTION_SIMPLE ← SORT ← FETCH ← IXSCAN` | 285 | 285 | oui | 1-4 ms |
| 4 | `{quartier, note, avis, prix}` | `LIMIT ← PROJECTION_SIMPLE ← FETCH ← IXSCAN` | **76** | **20** | **non** | 0-1 ms |
| (C) | `{prix, quartier}` | `PROJECTION_SIMPLE ← SORT ← FETCH ← IXSCAN` | 1 991 | 285 | oui | 3-4 ms |

**Q1.** Ligne 1 : MongoDB lit les 20 000 documents pour en garder 285, puis les trie. Ligne 4 : il lit 76 entrées d'index et 20 documents, exactement ceux qu'il renvoie. Un COLLSCAN est en **O(N)** : sur 100 millions d'annonces, la ligne 1 lirait 100 millions de documents (des dizaines de secondes, et le cache mémoire est vidé pour les autres requêtes), alors que la ligne 4 lirait toujours ≈ 20 documents.

**Q2.** Ligne 3 : l'index range les clés par quartier puis par prix : MongoDB va directement aux 285 clés « Popincourt, prix ≤ 150 », mais elles sont dans l'ordre du **prix**, pas de la note : il doit toutes les lire et trier en mémoire avant de garder les 20 premières. Ligne 4 : pour Popincourt, les clés sont **déjà dans l'ordre** de la note puis des avis ; MongoDB les parcourt dans l'ordre, vérifie le prix dans l'index (les 76 clés lues incluent des annonces à plus de 150 € ou sans prix, écartées sans lire le document), et **s'arrête** dès qu'il a 20 résultats : c'est l'étape `LIMIT`.

**Q3.** La ligne 4 suit ESR : quartier (Égalité), note et avis (Sort), prix (Range). Avec `{price, neighbourhood_cleansed}` (Range en premier), MongoDB parcourt toutes les clés `price ≤ 150` de tous les quartiers (1 991) pour ne garder que Popincourt, puis trie : c'est la ligne (C), presque aussi mauvaise que l'index `{price}` seul.

**Q4.** Chaque index est une structure à **maintenir** : chaque insertion, modification ou suppression met à jour **tous** les index concernés (écritures plus lentes) ; ils occupent de la place sur disque et surtout en **RAM** (pour être efficaces, ils doivent tenir dans le cache). Mesuré : l'index de la ligne 4 fait ≈ 0,4 Mo, l'index texte **15,8 Mo** (pour ≈ 27 Mo de données sans les vecteurs). Un index sur `room_type` seul est peu utile : 89 % des annonces sont `Entire home/apt`, il ne filtre presque rien (faible **sélectivité**) ; il peut servir dans un index composé, ou pour les valeurs rares (`Shared room`, 38 annonces).

**Q5.** Plan initial : `SORT ← COLLSCAN`, 20 000 documents lus. Un index ESR pour cette recherche : égalités `room_type` et `amenities`, tri `review_scores_rating` et `number_of_reviews`, intervalles `accommodates` et `price` :
```js
db.listings.createIndex({room_type: 1, amenities: 1, review_scores_rating: -1, number_of_reviews: -1, accommodates: 1, price: 1})
```
Mesuré : `LIMIT ← FETCH ← IXSCAN`, **211 clés, 20 documents**. L'index est *multikey* (une entrée par équipement de chaque annonce) : il est plus gros, et un index composé ne peut contenir qu'**un seul** champ tableau. Accepter toute proposition justifiée par ESR (par exemple `{amenities: 1, price: 1}` : 1 836 clés, tri en mémoire, c'est mieux que rien mais moins bon).

### 2.2 Autour d'un lieu

**79** annonces à moins de 500 m de la tour Eiffel (la plus proche à 134 m), dont **3** à 150 € maximum. Coordonnées inversées : **0** (voir [sorties/1_partie1.txt](sorties/1_partie1.txt)).

**Q1.** GeoJSON impose **[longitude, latitude]**. Le point `[48.86, 2.29]` existe (dans l’océan Indien, au large de la Somalie), donc aucune erreur, juste aucun résultat. Une erreur silencieuse est dangereuse : rien ne signale le bug, le site affiche simplement « aucun logement ».

**Q2.** Avec deux colonnes `lat` et `lon` : un pré-filtre par « boîte » (`lat BETWEEN … AND lon BETWEEN …`, qui peut utiliser un index B-tree), puis un calcul de distance (haversine) sur les candidats et un tri. C'est faisable, mais à écrire soi-même, imprécis près des pôles, et l'index B-tree ne sait servir qu'**une** des deux dimensions efficacement. Un index `2dsphere` découpe la sphère en cellules (géométrie S2) et sert les deux dimensions et le tri par distance (PostgreSQL fait de même avec l'extension PostGIS).

### 2.3 Les mots-clés

« calme » **1 791**, « silencieux » **1**, « quiet » **5 793**, « appartement » / « appartements » **4 720 / 4 720**. Avec le critère Popincourt, « calme » : **212**.

**Q1.** L'index texte est un **index inversé** : il ne retrouve que les documents qui contiennent le mot ou sa racine. « silencieux », « calme » et « quiet » sont trois clés sans lien. Seule la racinisation rapproche les formes d'un même mot (« appartement » / « appartements »).

**Q2.** Les descriptions sont **majoritairement en anglais** (Inside Airbnb collecte la version traduite affichée par Airbnb ; les titres restent souvent en français). L'index `french` racinise mal l'anglais et n'écarte pas ses mots vides (« the », « and »). Avec un seul index texte par collection, il faut choisir une langue par défaut, ou un champ `language` par document, ou un vrai moteur plein texte (Atlas Search, Elasticsearch) avec un analyseur par langue.

**Q3.** Non : les premiers résultats parlent d'« appartement » (souvent écrit tel quel dans des descriptions anglaises : « The appartement is… »), presque aucun de calme. `$text` fait un **OU** entre les mots : un seul mot suffit, le score favorise ceux qui en contiennent le plus.

### 2.4 Le sens

Sorties : [sorties/2.4_similarite.txt](sorties/2.4_similarite.txt), [sorties/2.4_import.txt](sorties/2.4_import.txt), [sorties/2.4_index_vectoriel.txt](sorties/2.4_index_vectoriel.txt), [sorties/2.4_duel_filtres.txt](sorties/2.4_duel_filtres.txt).

Matrice de similarité (phrase 0 = « appartement au calme, loin du bruit ») :

| | 1 logement silencieux | 2 quiet flat | 3 studio Pigalle très animé | 4 tarte aux pommes |
|---|---|---|---|---|
| 0 | **0,78** | 0,57 | 0,47 | 0,10 |

Taille : document moyen **1,3 Ko** avant l'import, **6,1 Ko** après, dont **4,8 Ko** de vecteur (≈ 78 %). Index vectoriel prêt en **20 à 30 s**.

Duel (pertinents sur les 5 premiers, en lisant les descriptions) :

| Requête | Mots-clés | Sens | Commentaire |
|---|---|---|---|
| appartement silencieux | 0 à 1 | **5** | `$text` remonte « appartement » ; le sens trouve « très calme », « quiet apartment », « au calme » |
| quiet flat near a park | 3 | 4 à 5 | `$text` exige les mots (« near Montmartre » suffit) ; le sens trouve « green courtyard », « between Jardin du Luxembourg… » |
| idéal pour télétravailler | **0** | 2 à 3 | `$text` ne voit que « idéal » (« idéal pour couple ») ; le sens remonte le wifi rapide… mais aussi « ⚠️ No Wi-Fi » : il capte le **thème**, pas la polarité |
| Montmartre | 5 | 5 | nom propre : les deux réussissent |

Pré-filtrage : **20 résultats** (k = 20), tous dans Popincourt à ≤ 150 €. Post-filtrage : **1 seul** (0 à 2 selon la construction de l'index).

Négation (20 premiers résultats en commun) : « avec / sans ascenseur » **6/20**, « animaux acceptés / interdits » **7/20**.

**Q1.** ≈ 78 % (4,8 Ko sur 6,1). Sans la projection `CHAMPS`, chaque recherche transférerait ≈ 5 fois plus de données vers le serveur web, pour rien. Le vecteur pèse 4,8 Ko et non 1,5 Ko (384 × 4 octets) : un tableau BSON stocke des `double` (8 octets) et, pour chaque élément, un octet de type et sa **clé** en texte (`"0"` … `"383"`). Le type BSON *binary vector* (float32 ou int8) ramènerait cela à 1,5 Ko, voire 384 octets.

**Q2.** Attendu : A (0,78) > B (0,57) > C (0,47) > D (0,10). Surprises fréquentes : B est proche malgré **aucun mot commun et une autre langue** (modèle multilingue). C n'est pas si loin car il parle aussi d'un **logement à Paris** : l'embedding capte d'abord le **sujet**, et « calme » / « animé » n'est qu'une nuance de ce sujet.

**Q3.** « appartement silencieux », « quiet flat near a park », « idéal pour télétravailler » : le vecteur représente le **sens** ; synonymes et traductions ont des vecteurs proches, ce qui résout exactement le problème de 2.3 (index inversé, une seule langue). Sur « Montmartre », les mots-clés font aussi bien, et sont **plus sûrs** sur un nom propre ou un code exact : le sens peut renvoyer « quelque chose d'approchant » (un autre quartier bohème), ce qui serait une erreur pour une référence. **Recherche hybride** : lancer les deux recherches et fusionner les **rangs** (pas les scores, qui ne sont pas comparables : `textScore` n'est pas borné, `vectorSearchScore` est entre 0 et 1), par exemple avec la *Reciprocal Rank Fusion* : score = Σ 1 / (60 + rang). MongoDB 8.1+ propose l'étape `$rankFusion`.

**Q4.** Le post-filtrage prend les 20 annonces les plus proches de **tout Paris**, puis garde celles du 11e à ≤ 150 € : il en reste 1. Si aucune ne correspond, on obtient **zéro**, même si des centaines d'annonces respectent le filtre. Augmenter `limit` coûte cher et ne garantit rien. Le pré-filtrage cherche les plus proches **parmi** celles qui respectent le filtre. Pour cela, `mongot` doit avoir indexé ces champs à côté des vecteurs : c'est le rôle des champs `filter` de la définition ; un champ non déclaré provoque l'erreur `Path '…' needs to be indexed as filter`.

**Q5.** Recouvrement partiel (6/20) : les deux requêtes parlent du même **sujet** (l'ascenseur), le mot « sans » pèse peu dans le vecteur. Le modèle ne garantit rien : certains résultats de « sans ascenseur » ont un ascenseur. Pour garantir la négation, on la demande à un **filtre structuré** : `{"amenities": {"$ne": "Elevator"}}` (ou la case « Elevator » pour « avec »), combiné au sens par le pré-filtrage.

**Q6.** Avantages de tout garder dans MongoDB : une seule source de vérité (pas de synchronisation entre deux systèmes), une seule requête pour le sens, les filtres et l'agrégation, une seule infrastructure à exploiter et sécuriser, et la réplication / les pannes gérées une seule fois. Inconvénients : documents 5 fois plus lourds, l'index vectoriel partage les ressources de la machine, moins d'options qu'une base spécialisée (quantification fine, choix d'algorithmes d'index, très grands volumes de vecteurs).

### 2.5 Les statistiques

Sans critère : total **20 000** ; `Entire home/apt` **17 800**, `Private room` 2 058, `Hotel room` 104, `Shared room` 38 ; **11 312** annonces avec un prix, réparties en 146 / 1 187 / 1 808 / 1 854 / 2 567 / 2 125 / 1 199 / 426 (de 0-50 à 1000+) ; Buttes-Montmartre en tête (2 098). Avec les critères du client : **348**.

**Q1.** Un seul `$facet` : les documents filtrés sont lus **une fois** (le `$match` peut utiliser un index), puis distribués aux quatre sous-pipelines ; un seul aller-retour réseau ; les quatre résultats sont cohérents entre eux (calculés sur le même instantané). Le `$match` doit être en tête pour réduire les documents traités et pouvoir **utiliser un index** : seuls `$match` et `$sort` en début de pipeline le peuvent.

**Q2.** Oui, un **biais de sélection** : les prix ne concernent que les annonces réservables au moment du relevé (57 %). Les annonces sans prix (déjà réservées, peut-être plus demandées ou plus chères) ne sont pas représentées.

### 2.6 Pourquoi MongoDB ?

**Q1.** Dans une seule base, sur le même document : filtres sur des champs simples **et** des tableaux (index composé, *multikey*), géographie (`2dsphere`), texte (index inversé), sens (index vectoriel, pré-filtré par les mêmes critères), statistiques (`$facet`). Le modèle document colle à l'objet « annonce » tel que le front l'affiche, champs absents compris.

**Q2.** Éléments attendus (au moins deux alternatives) :

| Alternative | Plus simple | Plus difficile |
|---|---|---|
| PostgreSQL + PostGIS + pgvector | Transactions, SQL connu, intégrité du schéma, très bon géographique | Équipements en table d'association (ou JSONB), schéma à migrer à chaque nouveau champ, réplication et bascule automatique à outiller (Patroni) |
| Elasticsearch / OpenSearch | Plein texte bien meilleur (analyseurs par langue, synonymes), agrégations rapides | Pas une base principale fiable (pas de transactions, cohérence à terme) : il faut une autre base et synchroniser les deux |
| Base vectorielle dédiée (Qdrant, Milvus) | Recherche vectorielle plus poussée (quantification, très grands volumes) | Aucun filtre riche, ni géographie, ni agrégation : deux systèmes à synchroniser |
| Cassandra | Écritures massives, disponibilité (AP) | Requêtes uniquement par clé de partition : ni filtres ad hoc, ni texte, ni agrégation |
| HDFS + Spark | Analyses en lot sur l'historique complet | Pas de requêtes interactives en millisecondes : chaque recherche relirait les fichiers |

**Q3.** Index texte limité (une langue, pas de synonymes) ; négation non comprise par les embeddings ; vecteurs à calculer hors de MongoDB (ici précalculés), et le **même** modèle pour les annonces et les requêtes ; champs `filter` à déclarer à l'avance ; index vectoriel en cohérence à terme (3.1) ; documents alourdis par les vecteurs.

### Bonus : approché contre exact

Sorties : [sorties/bonus_ann.txt](sorties/bonus_ann.txt). Deux exécutions (l'index est reconstruit entre les deux) :

| `numCandidates` | Rappel@10 | Temps moyen |
|---|---|---|
| 10 | 0,67 à 0,70 | 12-23 ms |
| 50 | 0,83 à 0,88 | 12-23 ms |
| 100 | 0,90 à 0,93 | 12-13 ms |
| 200 | 0,96 | 14-15 ms |
| 1000 | 0,99 | 15-20 ms |
| exact | 1,00 | 21-27 ms |

Le rappel augmente vite puis plafonne ; le temps varie peu, car sur 20 000 vecteurs la recherche exacte ne coûte que ≈ 20 000 produits scalaires de 384 nombres (quelques ms), et le temps mesuré est dominé par l'aller-retour réseau, l'appel `mongod` → `mongot` et la projection. Pour 100 millions d'annonces : exact × 5 000 (O(N)) ; HNSW ≈ log(10⁸) / log(2·10⁴) ≈ 18,4 / 9,9 ≈ **× 1,9**. Location : 0,9 est acceptable (l'utilisateur ne sait pas qu'il manque un logement). Doublons d'identité (fraude) : il faut un rappel proche de 1 (exact, ou `numCandidates` élevé sur un sous-ensemble pré-filtré).

---

## Partie 3 : pannes et CAP

### 3.1 Cohérence base / index

`find_one` trouve l'annonce **immédiatement** ; `$vectorSearch` la trouve après **150 ms à 1 s** selon la charge ([sorties/3.1_coherence.txt](sorties/3.1_coherence.txt)). C'est la **cohérence à terme** (*eventual consistency*) : `mongot` lit l'oplog de `mongod` et applique les modifications à son index de façon asynchrone. Sans gravité pour une barre de recherche (une nouvelle annonce visible une seconde plus tard ne gêne personne). Inacceptable pour, par exemple, vérifier qu'une carte bancaire n'a pas déjà servi, ou un stock contrôlé juste après modification.

### 3.3 Expérience A

Résultats de référence :

- `docker stop mongo1` : **aucune écriture en échec** ; la ligne suivante affiche directement `primaire=mongo2`.
- `docker kill mongo1` : **≈ 20 s d'échecs** (`ServerSelectionTimeoutError`), puis `OK primaire=mongo2`. La première écriture réussie prend ≈ 1,8 s.

**Q1.** Avec `docker stop` (SIGTERM), le primaire **sait** qu'il s'arrête : il attend qu'un secondaire soit à jour, lui passe la main (*step down*), et l'élection est immédiate. Avec `docker kill` (SIGKILL), personne n'est prévenu : les secondaires envoient un *heartbeat* toutes les 2 s, attendent **10 s** sans réponse (`electionTimeoutMillis`), puis votent. S'y ajoutent les délais du client (3 s de `serverSelectionTimeoutMS` par tentative).

**Q2.** La **disponibilité (A)** : pendant l'élection, il refuse les écritures plutôt que d'en accepter sur un nœud qui ne serait peut-être pas le seul primaire. Il garantit la **cohérence (C)**.

**Q3.** `mongo1` a la **priorité 2** (`infra/start.sh`). Quand il revient et a rattrapé son retard, il déclenche une élection (*priority takeover*) et reprend le rôle de primaire.

### 3.4 Expérience B

Résultats de référence : `mongo1` passe **SECONDARY** au bout de ≈ 10 s ; les écritures et la lecture `primary` échouent (`ServerSelectionTimeoutError`) ; la lecture `secondaryPreferred` réussit.

**Q1.** Un nœud ne peut être primaire qu'avec la **majorité** des votes (2 sur 3). Seul, `mongo1` ne sait pas si les deux autres sont morts ou simplement coupés de lui. S'ils étaient vivants de l'autre côté d'une partition, ils pourraient élire leur propre primaire : deux primaires accepteraient des écritures contradictoires (*split brain*), par exemple le même logement réservé deux fois. La règle de majorité garantit qu'il ne peut exister qu'un seul primaire.

**Q2.** La lecture sur un secondaire peut être **périmée**. `secondaryPreferred` privilégie la **disponibilité (A)** des lectures, `primary` la **cohérence (C)**.

**Q3.** Ligne du cours : « MongoDB, CP : writes on the primary only; a minority side cannot elect one, so writes stop ». C'est exactement l'expérience B : côté minoritaire, plus de primaire, plus d'écriture ; le système reste cohérent mais n'est plus disponible en écriture.

### 3.5 Expérience C

| Moment | Observation |
|---|---|
| Après la partition | `50/50 écritures CONFIRMÉES (w=1)` ; `w=majority` : `WTimeoutError` ; `count` = 50 |
| Après crash et élection | `mongo2` PRIMARY ; `count --tag perdu` = **0** ; `count --tag majo` = **0** |
| Après retour de `mongo1` | `mongo1` repasse PRIMARY ; `count --tag perdu` = **0** |
| Fichier de rollback | **51 documents** : les 50 `perdu` et la `majo` |

**Q1.** **50 réservations confirmées sont perdues.** 1) Les secondaires sont isolés : `mongo1` reste primaire quelques secondes et accepte les écritures `w:1`, confirmées dès qu'**il** les a écrites. 2) Il crashe avant de les avoir transmises. 3) `mongo2` et `mongo3`, majoritaires, élisent un primaire qui ne les a jamais vues. 4) Au retour de `mongo1`, son histoire diverge de celle du nouveau primaire : il **annule** (*rollback*) ses écritures non répliquées et les range dans `/data/db/rollback`.

**Q2.** Non, elle **était écrite** sur `mongo1` : `WTimeoutError` signifie seulement que la majorité n'a pas confirmé dans le délai, pas que l'écriture est annulée. On la retrouve dans le fichier de rollback (51ᵉ document). Un échec de *write concern* laisse l'état **incertain** : l'application doit relire, ou réessayer de façon idempotente.

**Q3.** Avec `w:majority`, aucune des 50 réservations n'aurait été confirmée (chacune aurait échoué après le délai) : le client aurait **su** qu'elles n'étaient pas garanties, et aucune donnée confirmée n'aurait été perdue. Le prix : une latence plus élevée en temps normal (attendre un secondaire), et des écritures impossibles pendant la partition, donc moins de disponibilité.

**Q4.** (a) Réservation payée : `w:"majority"` (et `j: true`) : perdre une réservation payée est inacceptable, on préfère refuser et faire réessayer (C). (b) Compteur de vues : `w:1`, voire un compteur en mémoire (Redis) : en perdre quelques-unes ne gêne personne, on veut de la vitesse (A). (c) Prix d'une annonce : `w:"majority"` est préférable (un prix perdu puis réaffiché ancien crée un litige), mais `w:1` se défend si l'hôte peut corriger : l'important est de justifier.

**Q5.** Testé en préparant le TP : avec `docker pause`, **aucune écriture n'est perdue**. Le processus est gelé, mais le noyau continue de recevoir les paquets TCP envoyés par le primaire dans les tampons de ses sockets ; au réveil, les secondaires lisent ces données et récupèrent les écritures. `docker network disconnect` coupe réellement le réseau : c'est une vraie partition.

---

## Synthèse : éléments attendus

1. Navigateur → serveur web (Flask) → `mongod` (documents, index B-tree, `2dsphere`, texte ; oplog) → `mongot` (index vectoriel, mis à jour depuis l'oplog : **cohérence à terme**, 3.1). Primaire `mongod` → secondaires (réplication via l'oplog : **cohérence réglable** par `w` et `readPreference`, 3.3 à 3.5).
2. Par défaut CP (un seul primaire, écritures refusées en minorité). Mais `w:1` accepte le risque de perdre des écritures confirmées, et `readPreference: secondary` accepte des lectures périmées : on déplace le curseur vers A, **opération par opération**.
3. **Sharding** de `listings` sur une clé à forte cardinalité et bien répartie : par exemple `{_id: "hashed"}`, qui répartit uniformément les écritures (mais chaque recherche par critères interroge alors tous les shards : *scatter-gather*), ou une clé composée commençant par un champ souvent présent dans les requêtes. Le quartier est un mauvais choix : 20 valeurs seulement (au plus 20 morceaux, impossibles à redécouper) et très déséquilibrées (Buttes-Montmartre 10 % des annonces, Louvre 2 %) : des shards surchargés (*hot spots*). Mémoire : 100 M × 1,5 Ko = 150 Go de vecteurs en float32, d'où la quantification (int8, binaire) et des nœuds de recherche dédiés pour `mongot`. Calcul des embeddings : en lot distribué (Spark, GPU) pour l'existant, au fil de l'eau pour les nouvelles annonces et pour chaque requête (service dédié). Réplicas en lecture pour absorber 10 000 recherches/s.

---

## Notes pour l'enseignant

- **Aucun modèle d'IA sur les VM.** Les vecteurs des annonces (`data/embeddings.npz`, 28,6 Mo) et de 27 requêtes (`data/requetes.json`) sont dans le dépôt. Les VM n'ont besoin ni de `torch`, ni de `sentence-transformers`, ni d'accès à Hugging Face, qui limite fortement les téléchargements anonymes depuis une même IP. C'était la cause des erreurs `Can't load the model` rencontrées en préparant le TP.
- **Ajouter une requête au mode « Par le sens »** : ajoutez-la à `REQUETES` dans [outils/calculer_vecteurs.py](outils/calculer_vecteurs.py), puis sur votre machine : `pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install -r correction/outils/requirements-enseignant.txt`, `python correction/outils/calculer_vecteurs.py`, et committez `data/requetes.json`.
- **Données figées** : Inside Airbnb ne garde en ligne que le dernier relevé. Conservez `data/listings.csv.gz` dans le dépôt. Si vous changez de relevé, régénérez tous les vecteurs avec `python correction/outils/calculer_vecteurs.py --annonces` (10 à 40 min sur CPU), puis relancez `bash correction/test_complet.sh` et mettez à jour les valeurs de ce document et de `app/verifier.py`.
- **Index vectoriel bloqué en `PENDING`** : observé une fois sur un conteneur `atlas` resté allumé plus d'une journée (`mongot` ne parvenait plus à s'enregistrer). `docker restart atlas` règle le problème, sans perte de données.
- **Partie 3.5** : le seul passage délicat. Si un groupe n'observe aucune perte, c'est presque toujours que le bloc de l'étape 1 a mis plus de 10 s, ou que `mongo1` n'était pas primaire.
- **Si un groupe est en retard** : la partie 2.5 et le bonus peuvent sauter ; garder 2.1 (l'expérience des index) et 2.4, puis la partie 3.
