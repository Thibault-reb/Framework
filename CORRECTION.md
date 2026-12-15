# Correction du TP MongoDB : recherche sémantique et CAP

**Document réservé à l'enseignant.**

Les scripts complets de chaque partie sont dans [correction/](correction/). Ils se lancent depuis la racine du dépôt, `.venv` activé : `python correction/etape1_texte.py`.

Les valeurs ci-dessous ont été mesurées sur le jeu de données fourni (20 000 annonces, relevé Inside Airbnb Paris du 16/09/2026) avec Docker Desktop, 8 cœurs. Sur une VM OpenStack à 4 vCPU, les **comptages** sont identiques (mêmes données, même graine), les **temps** peuvent varier d'un facteur 2 environ.

---

## Partie 0 : installation

**Q1.** `price` : la chaîne `"$1,234.00"` devient le nombre `1234.0` (type `double`). Sans cela, impossible d'écrire `price < 150` (une comparaison de chaînes donnerait `"$90.00" > "$150.00"`), ni de déclarer le prix comme champ `filter` de l'index vectoriel. `amenities` : la chaîne devient un vrai tableau, ce qui permet `{"amenities": "Elevator"}` (MongoDB cherche dans le tableau) ou `$unwind` pour compter les équipements.

**Q2.** C'est le **schéma flexible** (schemaless) : chaque document a ses propres champs. En SQL, la colonne existerait pour toutes les lignes, avec la valeur `NULL`.

**Q3.** **8 688 annonces sur 20 000 (43 %)** n'ont pas de prix. Inside Airbnb ne relève le prix que des annonces réservables au moment de la collecte.

---

## Partie 1 : mots-clés

Résultats de référence :

| Requête | Annonces trouvées |
|---|---|
| calme | 1 791 |
| silencieux | **1** |
| quiet | 5 793 |
| appartement silencieux près d'un parc | 5 572 |
| appartement / appartements | 4 720 / 4 720 |

**À vous** : `'"quiet street" -noisy'` donne **588** annonces (589 sans le `-noisy`), contre 5 793 pour `quiet`.

**Q1.** L'index texte est un **index inversé** : il ne retrouve que les documents qui contiennent le mot (ou sa racine). Il ignore le **sens** : « silencieux », « calme », « quiet » sont trois clés différentes, sans lien entre elles. Seule la racinisation rapproche les formes d'un même mot (« appartement » et « appartements » donnent bien le même résultat).

**Q2.** Les descriptions sont **majoritairement en anglais** : Inside Airbnb collecte la version traduite en anglais affichée par Airbnb, même pour des annonces rédigées en français (les titres, eux, restent souvent en français). L'index `french` applique la racinisation et les mots vides **français** à des textes anglais : « the », « and » sont indexés comme des mots ordinaires, et les mots anglais sont mal racinisés.

**Q3.** Un **OU** : un document est renvoyé s'il contient **au moins un** des mots (« appartement » suffit). Le score `textScore` classe en tête ceux qui en contiennent le plus. Pour exiger une expression, il faut des guillemets.

**Q4.** Il faut choisir une langue par défaut. Contournements : un champ `language` dans chaque document (option `language_override`), des champs séparés par langue dans un même index, ou un vrai moteur plein texte (MongoDB Search / Lucene, Elasticsearch) avec un analyseur par langue.

---

## Partie 2 : embeddings

⟨MESURES_PARTIE_2⟩

**Q2.** `float32` : 384 × 4 = **1 536 octets** (1,5 Ko). `float64` : 384 × 8 = **3 072 octets**. En pratique, la partie 3 mesure **4,8 Ko** : dans un tableau BSON, chaque élément stocke aussi un octet de type et sa **clé** sous forme de chaîne (`"0"`, `"1"`, … `"383"`), soit ≈ 12,5 octets par nombre. Le type BSON *binary vector* (float32 ou int8) ramène cela à 1,5 Ko, voire 384 octets en int8.

**Q4.** Non : chaque embedding ne dépend que de son texte, on calcule **uniquement** celui de la nouvelle annonce. Mais si on change de modèle, **tous** les vecteurs doivent être recalculés (les vecteurs de deux modèles ne sont pas comparables, et la dimension peut changer), et l'index reconstruit.

---

## Partie 3 : index vectoriel

Résultats de référence : taille moyenne d'un document **6,1 Ko, dont 4,8 Ko pour le vecteur (≈ 78 %)**. L'index passe de `PENDING` à `BUILDING` puis `READY` en **≈ 40 s**.

**Q1.** ≈ 78 %. Une requête `find()` qui affiche des annonces transférerait 5 fois plus de données que nécessaire : il faut une projection `{"embedding": 0}` (ou ne lister que les champs utiles, comme `CHAMPS` dans `recherche.py`).

**Q2.** Ils permettent le **pré-filtrage** : `mongot` indexe ces champs à côté des vecteurs et peut restreindre la recherche aux documents qui respectent le filtre (partie 5).

**Q3.** La construction est **asynchrone**, faite par `mongot`. Pendant ce temps, l'index n'est pas `queryable` : une recherche ne renvoie rien (ou une erreur), sans bloquer la base. C'est la même logique que la partie 7.

**Q4.** Avantages : une seule source de vérité (pas de synchronisation entre deux systèmes), une seule requête pour le sens, les filtres et l'agrégation (partie 5), une seule infrastructure à exploiter et sécuriser. Inconvénients : documents beaucoup plus lourds, l'index vectoriel partage les ressources de la base, moins d'options avancées qu'une base vectorielle spécialisée (quantification fine, nombreux algorithmes d'index).

---

## Partie 4 : duel

⟨MESURES_PARTIE_4⟩

**Q3.** Non. Le `textScore` dépend du nombre d'occurrences des mots et de la longueur des champs : il n'est pas borné. Le `vectorSearchScore` avec la similarité cosinus vaut `(1 + cos) / 2`, entre 0 et 1. Les deux échelles n'ont rien à voir : on ne peut pas additionner les scores bruts.

**Q4.** La **recherche hybride** lance les deux recherches et fusionne les **rangs** plutôt que les scores, par exemple avec la *Reciprocal Rank Fusion* : score = Σ 1 / (60 + rang). Les versions récentes de MongoDB l'offrent directement avec l'étape `$rankFusion`. On peut aussi router la requête : nom propre ou code exact vers les mots-clés, phrase descriptive vers le sens.

---

## Partie 5 : filtres et agrégation

Résultats de référence : **pré-filtrage 10 résultats, post-filtrage 1 seul**. Requête C : Buttes-Montmartre (46), Popincourt (42), Ménilmontant (30), Buttes-Chaumont (26) arrivent en tête : les quartiers de l'Est et du Nord, autour des parcs des Buttes-Chaumont et de Belleville.

**À vous** : remplacer `"_id": "$neighbourhood_cleansed"` par `"_id": "$room_type"`.

**Q1.** Le post-filtrage prend les 10 meilleures annonces de **tout Paris**, puis garde celles du 11e à moins de 150 € : il en reste 1. Si aucune des 10 n'est dans le 11e, on obtient **zéro** résultat, même si des centaines d'annonces correspondent. Augmenter `limit` coûte cher et ne garantit rien. Le pré-filtrage cherche directement les 10 meilleures **parmi** celles qui respectent le filtre.

**Q2.** Erreur : `Path 'accommodates' needs to be indexed as filter`. `mongot` ne voit que les champs déclarés dans la définition de l'index : il faut ajouter `{"type": "filter", "path": "accommodates"}` et laisser l'index se reconstruire.

**Q3.** Avec une base vectorielle séparée : 1) demander les identifiants à la base vectorielle, 2) envoyer ces identifiants à MongoDB (`$in`), 3) agréger dans MongoDB ou dans l'application. Deux allers-retours, deux systèmes à garder synchronisés, et le même problème de `limit` qu'en post-filtrage si les filtres ne sont pas dupliqués dans la base vectorielle.

**Q4.** `$avg` **ignore** les documents où le champ est absent. Le prix moyen est donc calculé sur les seules annonces qui ont un prix, c'est-à-dire les annonces réservables au moment du relevé : un **biais de sélection** à mentionner dans toute conclusion.

---

## Partie 6 : approché contre exact

⟨MESURES_PARTIE_6⟩

**Q3.** La recherche exacte est en O(N) : passer de 20 000 à 100 millions de documents multiplie son temps par **5 000**. HNSW est en O(log N) environ : log(10⁸) / log(2·10⁴) ≈ 18,4 / 9,9 ≈ **×1,9**. À cette échelle, l'exact devient inutilisable en ligne, l'approché reste quasi constant.

**Q4.** Location : un rappel de 0,9 est très acceptable, l'utilisateur voit 9 des 10 meilleurs logements et ne peut pas savoir qu'il en manque un. Détection de doublons d'identité (fraude) : rater un doublon, c'est laisser passer un fraudeur, il faut un rappel proche de 1 (recherche exacte, ou `numCandidates` très élevé, éventuellement sur un sous-ensemble pré-filtré).

---

## Partie 7 : cohérence base / index

Résultats de référence : `find_one` trouve l'annonce **immédiatement** ; `$vectorSearch` la trouve après **1 à 2 s** selon la charge.

Négation : « avec / sans ascenseur » : **11 à 14 résultats sur 20 en commun** ; « animaux acceptés / interdits » : **7 à 9 sur 20**.

**Q1.** Pendant 1 à 2 s, la base et l'index se contredisent : c'est la **cohérence à terme** (*eventual consistency*). `mongot` lit l'oplog de `mongod` et applique les modifications à son index de façon asynchrone.

**Q2.** Pour une barre de recherche, non : une nouvelle annonce visible 2 s plus tard ne gêne personne. Inacceptable par exemple pour un contrôle anti-fraude qui vérifie qu'une carte bancaire n'a pas déjà été utilisée, ou pour un stock que l'on vérifie juste après l'avoir modifié.

**Q3.** Oui, fortement. L'embedding résume le **sujet** du texte (« ascenseur », « animaux ») ; la négation tient à un seul petit mot qui pèse peu dans le vecteur. Contournement : ne pas demander la négation au modèle, mais à un **filtre structuré**. Déclarer `amenities` comme champ `filter` dans l'index, puis `filtre={"amenities": "Elevator"}`, ou `{"amenities": {"$nin": ["Elevator"]}}` pour « sans ascenseur ».

---

## Partie 8 : CAP

### Expérience A

Résultats de référence :
- `docker stop mongo1` : **aucune écriture en échec**. La ligne suivante affiche directement `primaire=mongo2`.
- `docker kill mongo1` : **≈ 20 s d'échecs** (`ServerSelectionTimeoutError`), puis `OK primaire=mongo2`. La première écriture réussie prend ≈ 1,8 s.

**Q1.** Avec `docker stop` (SIGTERM), le primaire **sait** qu'il s'arrête : il attend qu'un secondaire soit à jour, lui passe la main (*step down*), et l'élection est immédiate. Avec `docker kill` (SIGKILL), personne n'est prévenu : les secondaires envoient un *heartbeat* toutes les 2 s, attendent **10 s** sans réponse (`electionTimeoutMillis`), puis votent. S'y ajoutent les délais du client (3 s de `serverSelectionTimeoutMS` par tentative).

**Q2.** Il a sacrifié la **disponibilité (A)** : pendant l'élection, il refuse les écritures plutôt que d'en accepter sur un nœud qui ne serait peut-être pas le seul primaire. Il garantit la **cohérence (C)**.

**Q3.** `mongo1` a la **priorité 2** (`start.sh`). Quand il revient et a rattrapé son retard, il déclenche une élection (*priority takeover*) et reprend le rôle de primaire.

### Expérience B

Résultats de référence : `mongo1` passe **SECONDARY** au bout de ≈ 10 s ; les écritures et la lecture `primary` échouent (`ServerSelectionTimeoutError`), la lecture `secondaryPreferred` réussit.

**Q1.** Un nœud ne peut être primaire qu'avec la **majorité** des votes (2 sur 3). Seul, `mongo1` ne sait pas si les deux autres sont morts ou simplement coupés de lui par le réseau. S'ils étaient vivants de l'autre côté d'une partition, ils pourraient élire leur propre primaire : deux primaires accepteraient des écritures contradictoires (*split brain*), par exemple la même chambre réservée deux fois. La règle de majorité garantit qu'il ne peut exister qu'un seul primaire.

**Q2.** La lecture sur un secondaire peut être **périmée** : il n'a peut-être pas reçu les dernières écritures. `secondaryPreferred` privilégie la **disponibilité (A)** des lectures, `primary` privilégie la **cohérence (C)**.

**Q3.** Slide 22 : « MongoDB, CP : writes on the primary only; a minority side cannot elect one, so writes stop ». C'est exactement l'expérience B : côté minoritaire, plus de primaire, donc plus d'écriture. Le système reste cohérent mais n'est plus disponible en écriture.

### Expérience C

Résultats de référence :

| Moment | Observation |
|---|---|
| Après la partition | `50/50 écritures CONFIRMÉES (w=1)` ; `w=majority` : `WTimeoutError` ; `count` = 50 |
| Après crash et élection | `mongo2` PRIMARY ; `count --tag perdu` = **0** ; `count --tag majo` = **0** |
| Après retour de `mongo1` | `mongo1` repasse PRIMARY ; `count --tag perdu` = **0** |
| Fichier de rollback | **51 documents** : les 50 `perdu` et la `majo` |

**Q1.** **50 réservations confirmées sont perdues.** 1) Les secondaires sont isolés : `mongo1` reste primaire quelques secondes et accepte les écritures `w:1`, confirmées dès qu'**il** les a écrites. 2) Il crashe avant de les avoir transmises. 3) `mongo2` et `mongo3`, majoritaires, élisent un primaire qui n'a jamais vu ces écritures, et de nouvelles écritures arrivent sur cette histoire. 4) Au retour de `mongo1`, son histoire diverge de celle du nouveau primaire : il **annule** (*rollback*) ses écritures non répliquées pour se resynchroniser, et les range dans `/data/db/rollback`.

**Q2.** Non, elle **était écrite** sur `mongo1` : le `WTimeoutError` signifie seulement que la majorité n'a pas confirmé dans le délai, pas que l'écriture est annulée. On la retrouve dans le fichier de rollback (51ᵉ document). Un échec de write concern laisse donc l'état **incertain** : l'application doit relire ou réessayer de façon idempotente.

**Q3.** Avec `w:majority`, aucune des 50 réservations n'aurait été confirmée (chacune aurait échoué après 3 s) : le client aurait **su** qu'elles n'étaient pas garanties, et aucune donnée confirmée n'aurait été perdue. Le prix : une latence plus élevée en temps normal (attendre un secondaire) et des écritures impossibles pendant la partition, donc moins de disponibilité.

**Q4.** (a) Réservation payée : `w:"majority"` (et `j: true`) : perdre une réservation payée est inacceptable, on préfère refuser et faire réessayer (C). (b) Compteur de vues : `w:1`, voire un compteur en mémoire (Redis) : en perdre quelques-unes ne gêne personne, on veut de la vitesse (A). (c) Favoris : `w:1` est défendable (perte rare et sans gravité), `w:"majority"` aussi car le volume est faible : l'important est de justifier.

**Q5.** Nous l'avons testé en préparant le TP : avec `docker pause`, **aucune écriture n'est perdue**. Le processus est gelé, mais le noyau continue de recevoir les paquets TCP envoyés par le primaire dans les tampons de ses sockets. Au réveil, les secondaires lisent ces données en attente et récupèrent les écritures. `docker network disconnect` coupe réellement le réseau : c'est une vraie partition.

---

## Synthèse : éléments attendus

1. Le sens plutôt que les mots : synonymes, paraphrases, autre langue. Mais pas de correspondance exacte fiable (noms propres, codes), mauvaise gestion de la négation, coût de calcul des vecteurs, résultats approchés.
2. Schéma : client → `mongod` (documents, oplog) → `mongot` (index vectoriel, mis à jour à partir de l'oplog, **cohérence à terme**, partie 7) ; `mongod` primaire → secondaires (réplication via l'oplog, **cohérence réglable** par `w` et `readPreference`, partie 8).
3. Par défaut CP (un seul primaire, écritures refusées en minorité). Mais `w:1` accepte le risque de perdre des écritures confirmées, et `readPreference: secondary` accepte des lectures périmées : on déplace le curseur vers A. `exact` / `numCandidates` est un compromis **précision / vitesse**, sans lien avec CAP : il ne concerne pas la répartition sur plusieurs nœuds ni les pannes.
4. Embeddings : calcul sur GPU ou en batch distribué (Spark), au fil de l'eau pour les nouvelles annonces. Mémoire : 100 M × 1,5 Ko = 150 Go de vecteurs en float32, d'où la quantification (int8, binaire). **Sharding** de la collection et des nœuds de recherche dédiés. Coût : le temps de calcul des embeddings et la RAM de l'index HNSW dominent.

---

## Notes pour l'enseignant

- **Données figées** : Inside Airbnb ne garde en ligne que le dernier relevé. Conservez `data/listings.csv.gz` et `data/embeddings.npz` dans le dépôt (Git LFS ou release). Si vous changez de relevé, régénérez les vecteurs : `python src/prepare_data.py` puis `python src/embed_listings.py --calculer` (après avoir supprimé l'ancien `data/embeddings.npz`).
- **Timing mesuré** : installation complète ≈ 10 min sur une bonne connexion (≈ 4 Go à télécharger). Si le réseau de la VM est lent, préparez une image OpenStack avec Docker et les images déjà téléchargées.
- **Partie 8.3** : le seul passage délicat. Si un groupe n'observe aucune perte, c'est presque toujours que le bloc de l'étape 1 a mis plus de 10 s ou que `mongo1` n'était pas primaire.
