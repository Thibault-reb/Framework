# TP MongoDB : construire la barre de recherche d'Airbnb Paris… et survivre aux pannes

**Durée : 2h45, déploiement compris. Travail en binôme ou trinôme sur une VM OpenStack.**

## Le scénario

Vous rejoignez une start-up qui construit un moteur de recherche de logements à Paris. Vous disposez de **20 000 annonces Airbnb réelles**. Chaque annonce est un objet riche et irrégulier : un titre, une description en français ou en anglais, un prix (parfois absent), une liste d'équipements de longueur variable, une position GPS…

Les clients tapent des demandes comme :

> « Un appartement entier pour 4, avec lave-linge, à 150 € maximum, près de la tour Eiffel, au calme. »

Pour y répondre, la barre de recherche doit **filtrer** (prix, quartier, équipements), chercher **autour d'un lieu**, chercher **par mots-clés** et **par le sens** (« au calme » doit trouver « quiet »), afficher des **statistiques**, répondre **vite**, et continuer à fonctionner quand un serveur tombe. Vous allez construire tout cela sur **MongoDB**, et vous demander à chaque étape : *pourquoi MongoDB, plutôt que rien d'autre ou qu'une autre technologie ?*

## Objectifs d'apprentissage

À la fin du TP, vous saurez :

1. **Modéliser** des objets hétérogènes en documents (champs absents, tableaux, sous-documents) et **justifier** le choix entre imbriquer et référencer.
2. **Écrire** des requêtes MongoDB (filtres, tableaux, projection, tri, géographie, mots-clés, sens) et des **pipelines d'agrégation** (`$group`, `$facet`, `$bucket`).
3. **Lire un plan d'exécution** (`explain`) et **choisir un index composé** avec la règle ESR, en mesurant son effet.
4. **Utiliser MongoDB comme base vectorielle** : créer un index vectoriel, combiner recherche par le sens et filtres, expliquer le pré-filtrage.
5. **Provoquer et expliquer** une élection, une perte de disponibilité en minorité et une perte d'écritures confirmées dans un replica set, et **relier** chaque observation au théorème CAP.

**Prérequis** : bases de Python, notion de JSON, cours sur le théorème CAP. Aucune connaissance de MongoDB ni d'IA n'est nécessaire.

## Les données

| Élément | Détail |
|---|---|
| Source | [Inside Airbnb](https://insideairbnb.com/get-the-data/), Paris, relevé du 16 septembre 2026 |
| Licence | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Fichier | `data/listings.csv.gz` (40 Mo, 77 149 annonces), fourni dans le dépôt |
| Échantillon | 20 000 annonces avec une description d'au moins 80 caractères, tirées au hasard (graine fixe : tout le monde a les mêmes) |
| Champs gardés | `name`, `description`, `neighbourhood_cleansed` (quartier), `room_type`, `property_type`, `accommodates` (voyageurs), `price`, `amenities` (équipements), `review_scores_rating` (note sur 5), `number_of_reviews`, `location` (GeoJSON), `listing_url` |
| Vecteurs | `data/embeddings.npz` (28,6 Mo) : un vecteur de 384 nombres par annonce, précalculé (partie 2.4) ; `data/requetes.json` : les vecteurs de 27 requêtes |

## Organisation

| Niveau | Partie | Contenu | Durée | Fin conseillée |
|---|---|---|---|---|
| 1. Prise en main | 0 | Installation et mise en place | 20 min | 0h20 |
| | 1 | Découvrir MongoDB : le modèle document, les requêtes, l'agrégation | 30 min | 0h50 |
| 2. Cœur du TP | 2 | Le cas concret : la barre de recherche Airbnb | 1h20 | 2h10 |
| 3. Approfondissement | 3 | Pannes et théorème CAP | 35 min | 2h45 |

Dans le sujet, vous trouverez :

- 📋 du code ou des commandes **fournis**, à copier-coller ;
- 🛠️ du code **à écrire vous-même** (il n'est pas donné : la documentation et les indices suffisent) ;
- 🔮 une **prédiction** à écrire **avant** d'exécuter (c'est là que vous apprenez : ne trichez pas) ;
- ✔️ le **résultat attendu**, pour vérifier votre travail ;
- ❓ des **questions** à traiter dans votre compte rendu ;
- 💡 **à quoi sert** l'étape que vous allez faire.

Les explications détaillées du code fourni sont en **annexe A**, le dépannage en **annexe B**, les liens vers la documentation officielle en **annexe C**.

---

# Niveau 1 : prise en main

## Partie 0 : installation et mise en place (20 min)

### 0.1 Ce que vous allez installer, et à quoi sert chaque pièce

```
  Votre PC                                VM Ubuntu (OpenStack)
 ┌──────────────┐  tunnel SSH   ┌──────────────────────────────────────────────────────────────┐
 │  Navigateur  │──────────────►│  Serveur web (app/serveur.py, Flask, port 8000)               │
 │  (le front)  │  port 8000    │        │ appelle VOS fonctions (app/recherche.py)             │
 └──────────────┘               │        ▼                                                     │
                                │  Conteneur « atlas » (port 27017)   Replica set « rs0 »      │
                                │  ┌───────────────────────────────┐  ┌──────┐┌──────┐┌──────┐ │
                                │  │ mongod : documents, index     │  │mongo1││mongo2││mongo3│ │
                                │  │ mongot : recherche vectorielle│  │27021 ││27022 ││27023 │ │
                                │  └───────────────────────────────┘  └──────┘└──────┘└──────┘ │
                                │     Parties 1 et 2 (requêtes)         Partie 3 (pannes, CAP) │
                                └──────────────────────────────────────────────────────────────┘
```

| Composant | Ce que c'est | À quoi il sert dans le TP |
|---|---|---|
| **Conteneur `atlas`** | Image officielle `mongodb-atlas-local:9.0` : deux processus, `mongod` et `mongot` | La base des parties 1 et 2 |
| **`mongod`** | Le serveur de base de données MongoDB | Stocker les documents, exécuter les requêtes, maintenir les index classiques |
| **`mongot`** | Le moteur de recherche de MongoDB (basé sur Apache Lucene) | Maintenir l'index **vectoriel** de la partie 2.4 |
| **`mongo1`, `mongo2`, `mongo3`** | Trois serveurs `mongod` qui forment un **replica set** (`rs0`) : trois copies des mêmes données | Provoquer des pannes à la partie 3 |
| **`mongosh`** | Le shell de MongoDB (JavaScript), déjà présent dans les conteneurs | Explorer et interroger la base à la main (partie 1) |
| **`app/serveur.py` + `app/static/index.html`** | Un petit serveur web et la page de la barre de recherche (fournis) | **Visualiser** ce que font vos requêtes : résultats, carte, plan d'exécution, statistiques |
| **`app/recherche.py`** | Le moteur de recherche : **c'est le fichier que vous écrivez** | Le cœur de la partie 2 |
| **`app/verifier.py`** | Des tests automatiques (fournis) | Savoir si vos fonctions donnent les bons résultats |

### 0.2 Créer la VM

Dans l'interface OpenStack, faites les étapes **dans cet ordre** :

**1. Créer un groupe de sécurité qui autorise SSH.** Par défaut, OpenStack bloque toutes les connexions entrantes vers une VM.
*Réseau → Groupes de sécurité → Créer un groupe de sécurité* (par exemple `ssh`), puis *Gérer les règles → Ajouter une règle* : règle **SSH** (TCP, port 22), entrée (*Ingress*).

**2. Lancer l'instance.** *Calcul → Instances → Lancer une instance* :

| Paramètre | Valeur |
|---|---|
| Image | `ubuntu-24.04` |
| Gabarit (*flavor*) | un gabarit INSA d'au moins **4 vCPU et 8 Go de RAM**, par exemple `insa-jumbo` |
| Réseau | votre réseau privé |
| Groupe de sécurité | celui de l'étape 1 (`ssh`) |
| Paire de clés | la vôtre (gardez le fichier `.pem` téléchargé à sa création) |

**3. Relier votre réseau à la passerelle.** Sans cela, OpenStack refusera d'associer une IP flottante à la VM, car son réseau privé n'a aucune sortie vers l'extérieur.
*Réseau → Routeurs → Créer un routeur* en choisissant le **réseau externe** comme passerelle, puis, dans ce routeur, *Interfaces → Ajouter une interface* sur le sous-réseau de votre VM.

**4. Associer une IP flottante.** Dans la liste des instances, menu de votre VM → *Associer une IP flottante* → `+` pour en allouer une, puis *Associer*.

**5. Se connecter, avec la clé et avec un tunnel** vers le port 8000, qui servira au front :

```bash
chmod 400 key.pem                  # une seule fois (Linux / macOS) : SSH refuse une clé lisible par tous
ssh -i key.pem -L 8000:localhost:8000 ubuntu@<IP_FLOTTANTE>
```

> **À quoi sert `-L 8000:localhost:8000` ?** Plus tard, un serveur web tournera **sur la VM**, sur son port 8000. Grâce à cette option, quand vous ouvrez `http://localhost:8000` dans le navigateur de **votre PC**, vous accédez en réalité au port 8000 **de la VM** : SSH fait passer la connexion par le tunnel. Vous n'avez donc aucun port à ouvrir sur la VM, à part SSH. Le tunnel ne fonctionne que tant que cette session SSH est ouverte.
>
> Vous aurez besoin de **deux terminaux** sur la VM : ouvrez une deuxième session SSH (la même commande), ou utilisez `tmux`.

### 0.3 Installer l'environnement


```bash
git clone https://github.com/Thibault-reb/Framework.git tp-mongo
cd tp-mongo
bash infra/setup_vm.sh
```

> Pendant que le script tourne, lisez l'**annexe A.1** pour comprendre ce qu'il fait.

Quand le script affiche `Installation terminée.`, **déconnectez-vous puis reconnectez-vous** :

```bash
exit
ssh -i key.pem -L 8000:localhost:8000 ubuntu@<IP_FLOTTANTE>
cd tp-mongo
```

### 0.4 Démarrer les conteneurs


```bash
bash infra/start.sh
```

> Le script démarre les 4 conteneurs, attend que `atlas` soit prêt, puis **initialise le replica set** (annexe A.2).

Vous devez obtenir à la fin :
```
  mongo1:27021  PRIMARY
  mongo2:27022  SECONDARY
  mongo3:27023  SECONDARY
Tout est prêt.
```

### 0.5 Charger les annonces

```bash
source .venv/bin/activate          
python src/prepare_data.py
```

> 💡 Dans MongoDB, chaque annonce est stockée sous la forme d'un **document** : un objet au format JSON, avec des champs et leurs valeurs, par exemple `{"name": "Studio Montmartre", "price": 80, "amenities": ["Wifi", "Kitchen"]}`. Les documents sont rangés dans une **collection**, ici `airbnb.listings`. C'est l'équivalent d'une ligne dans une table SQL, en plus souple. Pour comprendre ce que fait le script, lisez l'**annexe A.3**.

Vous devez voir `20000 annonces chargées dans airbnb.listings`, puis un exemple de document.

**Question**

Dans le fichier CSV, le prix est du texte ("$1,234.00"). Le script le transforme en nombre (1234.0). Pourquoi ? Donnez un exemple de recherche qui ne marcherait pas si le prix restait du texte.

---

## Partie 1 : découvrir MongoDB (30 min)

### 1.1 MongoDB en résumé

Vous venez de charger 20 000 annonces : chacune est devenue un **document**. C'est pour cela qu'on dit que MongoDB est une base de données **orientée documents**.

MongoDB s'organise comme une base SQL, mais avec d'autres noms :

| En SQL | Dans MongoDB | Dans ce TP |
|---|---|---|
| base de données | base de données | `airbnb` |
| table | **collection** | `listings` |
| ligne | **document** | une annonce |

La différence tient à ce que peut contenir un document. Une ligne SQL est une suite de valeurs simples, toutes définies à l'avance. Un document, lui, est un objet JSON :

- une valeur peut être une **liste** (comme les équipements d'une annonce) ou un autre objet (un **sous-document**, comme sa position GPS) ;
- deux documents d'une même collection n'ont pas besoin d'avoir les mêmes champs : il n'y a **pas de schéma imposé**. Une annonce sans prix n'a tout simplement pas de champ `price`.

Voici la même annonce stockée dans les deux mondes.

**En SQL** : il faut 3 tables, et 2 jointures pour relire une annonce complète.

```sql
listings          (id, name, price, lat, lon)
amenities         (id, label)
listing_amenities (listing_id, amenity_id)   -- relie chaque annonce à ses équipements
```

**Dans MongoDB** : 1 seul document, lu en une seule fois.

```js
{
  _id: 11235220,
  name: "60m² closed to the Eiffel Tower",
  price: 180,                       // champ absent si le prix est inconnu
  amenities: ["Wifi", "Washer"],    // un tableau
  location: {                       // un sous-document
    type: "Point",
    coordinates: [2.29, 48.85]
  }
}
```

**Ses atouts, et ce qui le rend intéressant en Big Data :**

| Atout | Ce que ça veut dire | Où vous le verrez |
|---|---|---|
| **Modèle flexible** | On stocke l'objet tel qu'il est utilisé par l'application, champs absents, tableaux, sous-documents compris ; on ajoute un champ sans migration | Parties 1.2, 1.3, 2.4 |
| **Requêtes riches** | Filtres sur n'importe quel champ, y compris dans les tableaux et sous-documents ; géographie ; texte ; vecteurs | Parties 1.2, 2.1 à 2.4 |
| **Index** | Comme l'index à la fin d'un livre : au lieu de lire les 20 000 annonces pour trouver celles à moins de 150 €, MongoDB consulte une liste triée par prix et va directement aux bonnes. Il existe des index pour les nombres et le texte, mais aussi pour les positions GPS et pour la recherche par le sens | Parties 2.1 à 2.4 |
| **Pipeline d'agrégation** | Des étapes enchaînées (`$match`, `$group`, `$sort`…) exécutées **dans** la base, près des données | Parties 1.4, 2.5 |
| **Réplication** | Les données sont copiées sur plusieurs serveurs (un **replica set**). Si l'un tombe en panne, un autre prend le relais automatiquement et le site continue de fonctionner | Partie 3 |

MongoDB est fait pour servir une application en direct : répondre en quelques millisecondes à des milliers de recherches, comme celles des visiteurs d'un site, et enregistrer en continu les nouvelles annonces ou les réservations. Grâce aux index, chaque recherche ne lit que les documents utiles, même dans une très grande collection.

Dans un replica set de 3 serveurs, un seul serveur, le **primaire**, accepte les écritures. Pour le rester, il doit pouvoir communiquer avec la majorité des autres serveurs. S'il ne peut pas, par exemple à cause d'une coupure réseau, il arrête d'accepter les écritures et les autres serveurs doivent élire un nouveau primaire. Pendant ce temps, le site ne peut plus écrire : par défaut, MongoDB préfère la **cohérence** à la **disponibilité**. Ce choix se règle requête par requête. Vous le vérifierez à la partie 3.

### 1.2 Premier contact et requêtes

Dans le terminal connecté à la VM, ouvrez le shell de MongoDB. Gardez-le ouvert pour les parties 1 et 2 :

```bash
docker exec -it atlas mongosh airbnb
```

Commencez par regarder ce que contient la base :
```js
show collections
db.listings.countDocuments({})
db.listings.findOne()
```

Pour chercher des annonces, deux commandes suffisent :

- `countDocuments(filtre)` **compte** les annonces qui respectent le filtre ;
- `find(filtre, projection)` les **affiche**. La projection, facultative, choisit les champs à montrer.

Le filtre décrit ce que l'on cherche, sous la forme d'un petit document :

- `{room_type: "Private room"}` : le champ doit valoir exactement cette valeur ;
- `{price: {$lt: 100}}` : pour toute autre condition, on utilise un **opérateur**, qui commence par `$`. Ici `$lt` signifie « inférieur à » (*less than*). La [liste des opérateurs](https://www.mongodb.com/docs/manual/reference/operator/query/) est dans la documentation.


```js
db.listings.countDocuments({neighbourhood_cleansed: "Popincourt"})
db.listings.countDocuments({price: {$lt: 100}, accommodates: {$gte: 4}})
db.listings.countDocuments({room_type: {$in: ["Private room", "Shared room"]}})
db.listings.find({price: {$exists: true}}, {_id: 0, name: 1, price: 1}).sort({price: -1}).limit(3)
db.listings.countDocuments({amenities: "Wifi"})
db.listings.countDocuments({amenities: {$all: ["Wifi", "Elevator"]}})
db.listings.countDocuments({amenities: {$in: ["Wifi", "Elevator"]}})
db.listings.countDocuments({amenities: ["Wifi", "Elevator"]})
```

**À vous de jouer** : comptez les annonces qui répondent à la demande du client, sans la partie « près de la tour Eiffel » : **logement entier** (`room_type: "Entire home/apt"`), **au moins 4 voyageurs**, avec **lave-linge** (`"Washer"`), à **150 € maximum**.
Vous devez trouver **348** annonces. Gardez votre filtre : vous le traduirez en Python à la partie 2.1.

### 1.3 Écrire

Le site évolue : on veut maintenant afficher le **nombre de vues** de chaque annonce et les **avis** des voyageurs. Aucune annonce n'a encore ces champs. En SQL, il faudrait d'abord modifier la structure des tables. Dans MongoDB, on les ajoute directement au document.

Prenons l'annonce 11235220, qui n'a pas de prix. En une seule commande, on lui donne un prix, on compte une vue et on ajoute un premier avis :

```js
db.listings.updateOne(
  {_id: 11235220},                      // l'annonce à modifier
  {$set:  {price: 180},                 // donne une valeur à un champ
   $inc:  {vues: 1},                    // ajoute 1 à un compteur (créé à 0 s'il n'existe pas)
   $push: {avis: {auteur: "Léa", note: 5, texte: "Superbe vue !"}}}   // ajoute un élément à un tableau
)
db.listings.findOne({_id: 11235220}, {name: 1, price: 1, vues: 1, avis: 1})
```

L'annonce a maintenant des champs `vues` et `avis` que les 19 999 autres n'ont pas, et MongoDB l'accepte sans problème.

Remettez l'annonce dans son état d'origine, car les vérifications de la partie 2 comptent sur les données de départ :
```js
db.listings.updateOne({_id: 11235220}, {$unset: {price: "", vues: "", avis: ""}})
```

### 1.4 Agréger

Un **pipeline d'agrégation** est une suite d'étapes : chaque étape reçoit les documents de la précédente et passe son résultat à la suivante (`$match` ≈ `WHERE`, `$group` ≈ `GROUP BY`, `$sort` ≈ `ORDER BY`).

**Prédiction** : quel est le quartier le plus cher pour un logement entier ? Le prix moyen sera-t-il supérieur ou inférieur au prix médian ?


```js
db.listings.aggregate([
  {$match: {room_type: "Entire home/apt", price: {$type: "number"}}},
  {$group: {_id: "$neighbourhood_cleansed",
            annonces: {$sum: 1},
            prix_moyen: {$avg: "$price"},
            prix_median: {$median: {input: "$price", method: "approximate"}}}},
  {$sort: {prix_median: -1}},
  {$limit: 5}
])
```

**Questions**

1. `{price: {$exists: false}}` et `{price: null}` donnent-ils le même résultat ? Pourquoi ? Dans quel cas seraient-ils différents ?
2. `{amenities: "Wifi"}`, `$all` et `$in` ne donnent pas le même nombre d'annonces : expliquez ce que fait chacun. Pourquoi `{amenities: ["Wifi", "Elevator"]}` ne trouve-t-il aucune annonce ?
3. En 1.3, MongoDB a accepté sans rien dire des champs `vues` et `avis` sur une seule annonce. Quel risque cette souplesse fait-elle courir ? *(Que se passerait-il si un développeur écrivait `prix` au lieu de `price` ?)*
4. On a rangé les avis dans l'annonce. Une annonce très populaire reçoit 3 000 avis, et un document ne peut pas dépasser 16 Mo. Quand vaut-il mieux ranger les avis dans une collection `avis` séparée ?

---

# Niveau 2 : cœur du TP

## Partie 2 : le cas concret, la barre de recherche Airbnb (1h20)

### 2.0 Le besoin et l'architecture (5 min)

Votre barre de recherche doit répondre à six besoins. Pour chacun, MongoDB propose un outil, que vous allez mettre en œuvre dans `app/recherche.py` :

| Besoin du client | Outil MongoDB | Partie | Fonction à écrire |
|---|---|---|---|
| « 150 € max, logement entier, 4 voyageurs, lave-linge » | `find` + **index composé** | 2.1 | `construire_filtre`, `rechercher_filtres` |
| « près de la tour Eiffel » | index **`2dsphere`** + `$geoNear` | 2.2 | `rechercher_autour` |
| « balcon », « Montmartre » | index **texte** + `$text` | 2.3 | `rechercher_texte` |
| « au calme » doit trouver « quiet » | index **vectoriel** + `$vectorSearch` | 2.4 | `rechercher_sens`, `similaires` |
| « combien d'annonces, à quel prix ? » | **agrégation** `$facet` | 2.5 | `facettes` |
| « ça marche même si un serveur tombe » | **replica set** | 3 | (aucune : expériences) |

📋 Dans votre **second terminal** (`.venv` activé), lancez le serveur web et laissez-le tourner :
```bash
python app/serveur.py
```

Ouvrez **http://localhost:8000** dans le navigateur de votre PC (grâce au tunnel SSH). Choisissez « Filtres seuls » et cliquez sur « Rechercher ».

✔️ La page affiche « 🛠️ À implémenter : 2.1 construire_filtre ». C'est normal : le front appelle vos fonctions, qui ne sont pas encore écrites. Le serveur redémarre tout seul chaque fois que vous enregistrez `app/recherche.py` : il suffit de relancer la recherche dans la page.

> 💡 Pour vérifier vos fonctions sans le front, dans un **troisième terminal** (ou en arrêtant le serveur) : `python app/verifier.py` (toutes les parties) ou `python app/verifier.py 2.1` (une seule).

### 2.1 Les filtres, et l'index qui les rend rapides (20 min)

🛠️ **À écrire** dans [app/recherche.py](../app/recherche.py) : `construire_filtre(criteres)` puis `rechercher_filtres(criteres, k)`. Les docstrings précisent ce que chaque fonction reçoit et doit renvoyer. Partez du filtre que vous avez écrit dans `mongosh` en 1.2 : en Python, un filtre est un `dict`, et les opérateurs s'écrivent entre guillemets (`{"price": {"$lte": 150}}`). Documentation : [find et opérateurs](https://www.mongodb.com/docs/manual/reference/operator/query/), [pymongo `find`](https://pymongo.readthedocs.io/en/stable/api/pymongo/collection.html#pymongo.collection.Collection.find).

✔️ `python app/verifier.py 2.1` affiche 8 ✅. Dans le front, la demande du client (logement entier, 4 voyageurs, Washer, 150 € max) affiche des annonces notées 5 ★, et le panneau « Plan d'exécution » se remplit.

> 💡 Le **plan d'exécution** (`explain`) dit comment MongoDB a trouvé les résultats : `COLLSCAN` = il a lu **toute** la collection ; `IXSCAN` = il a parcouru un **index** ; `FETCH` = il a lu les documents pointés par l'index ; `SORT` = il a dû **trier en mémoire** ; `LIMIT` = il s'est arrêté dès qu'il avait assez de résultats.

**🔬 Expérience « observer et expliquer » : quel index pour cette recherche ?**

Dans le front, réglez : mode « Filtres seuls », **quartier Popincourt**, **prix max 150**, rien d'autre. Les résultats sont triés par note (20 affichés). Vous allez exécuter **la même recherche** avec quatre index différents, un seul à la fois.

🔮 **Prédiction** : pour chaque ligne du tableau, combien de documents MongoDB va-t-il lire ? Y aura-t-il un tri en mémoire ?

📋 Dans `mongosh`, avant chaque ligne du tableau, créez l'index indiqué, relancez la recherche dans le front, notez le plan, puis supprimez l'index :
```js
db.listings.getIndexes()                         // au départ : seulement _id_
db.listings.createIndex({price: 1})              // ligne 2 (puis dropIndex avec le même argument)
db.listings.dropIndex({price: 1})
// lignes 3 et 4 : même principe avec les index du tableau
```

| | Index présent | Étapes du plan | Clés lues | Documents lus | `SORT` en mémoire ? |
|---|---|---|---|---|---|
| 1 | aucun (sauf `_id`) | | | | |
| 2 | `{price: 1}` | | | | |
| 3 | `{neighbourhood_cleansed: 1, price: 1}` | | | | |
| 4 | `{neighbourhood_cleansed: 1, review_scores_rating: -1, number_of_reviews: -1, price: 1}` | | | | |

✔️ À la ligne 1, MongoDB lit les 20 000 documents. Gardez l'index de la ligne 4 : il servira dans la suite.

❓ **Questions**

1. Expliquez l'écart entre la ligne 1 et la ligne 4 (documents lus, temps). Sur 100 millions d'annonces, que deviendrait la ligne 1 ?
2. Pourquoi la ligne 3 lit-elle exactement 285 documents, mais doit-elle trier ? Pourquoi la ligne 4 n'a-t-elle **ni** tri **ni** lecture inutile ? À quoi correspond l'étape `LIMIT` ?
3. La règle **ESR** dit : dans un index composé, mettez d'abord les champs testés par **É**galité, puis ceux du **S**ort (tri), puis ceux testés par intervalle (**R**ange). Vérifiez-la sur votre tableau. Que se passerait-il avec l'index `{price: 1, neighbourhood_cleansed: 1}` ?
4. Un index accélère les lectures mais a un coût. Lequel ? (`db.listings.stats().indexSizes` peut vous aider.) Un index sur `room_type`, qui ne prend que 4 valeurs, serait-il utile ?
5. Relancez la demande du client (logement entier, 4 voyageurs, Washer, 150 € max, **sans** quartier) : quel plan obtenez-vous ? Proposez un index pour cette recherche, créez-le et vérifiez dans le front. *(Un index sur un champ tableau comme `amenities` est un index **multikey** : une entrée par élément du tableau.)*

### 2.2 Autour d'un lieu (10 min)

Chaque annonce a un champ `location` au format **GeoJSON** : `{type: "Point", coordinates: [longitude, latitude]}`. Un index **`2dsphere`** permet de chercher par distance sur la sphère terrestre.

📋 Dans `mongosh` :
```js
db.listings.createIndex({location: "2dsphere"})
```

🛠️ **À écrire** : `rechercher_autour(point, rayon_m, criteres, k)`, avec l'étape [`$geoNear`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/geoNear/).

🔮 **Prédiction** : combien d'annonces à moins de 500 m de la tour Eiffel ?

✔️ `python app/verifier.py 2.2` affiche 3 ✅. Dans le front, mode « Autour d'un lieu » : les annonces apparaissent sur la carte, dans le cercle, avec leur distance.

❓ **Questions**

1. Dans quel ordre GeoJSON attend-il les coordonnées ? Que se passe-t-il si on les inverse ? Essayez dans `mongosh` les deux versions :
   ```js
   db.listings.countDocuments({location: {$geoWithin: {$centerSphere: [[2.2945, 48.8584], 0.5 / 6378.1]}}})
   db.listings.countDocuments({location: {$geoWithin: {$centerSphere: [[48.8584, 2.2945], 0.5 / 6378.1]}}})
   ```
   Pourquoi ce genre d'erreur est-il dangereux ? (Le rayon est en radians : distance / rayon de la Terre en km.)
2. Comment feriez-vous cette recherche dans une base SQL sans extension géographique ? Qu'apporte un index dédié ?

### 2.3 Les mots-clés (10 min)

Un **index texte** découpe les textes en mots, les réduit à leur racine (« appartements » → « appart ») et construit un **index inversé** : pour chaque mot, la liste des documents qui le contiennent. C'est le principe d'un moteur de recherche classique (et du TP MapReduce sur l'index inversé).

📋 Dans `mongosh` :
```js
db.listings.createIndex({name: "text", description: "text"}, {default_language: "french", name: "texte_fr"})
```

🛠️ **À écrire** : `rechercher_texte(q, criteres, k)`, avec l'opérateur [`$text`](https://www.mongodb.com/docs/manual/reference/operator/query/text/) et le score `{"$meta": "textScore"}`.

✔️ `python app/verifier.py 2.3` affiche 4 ✅.

🔮 **Prédiction** : sur 20 000 annonces parisiennes, combien contiennent « calme » ? « silencieux » ? « quiet » ? Vérifiez dans `mongosh` avec `db.listings.countDocuments({$text: {$search: "..."}})`, puis essayez « appartement silencieux » dans le front (mode « Mots-clés »).

❓ **Questions**

1. Pourquoi « silencieux » ne trouve-t-il presque rien, alors que des milliers de logements sont calmes ?
2. Ouvrez quelques descriptions : dans quelle langue sont-elles écrites majoritairement ? Pourquoi est-ce un problème pour un index déclaré en `french`, sachant que MongoDB n'autorise qu'**un seul** index texte par collection ?
3. Avec « appartement silencieux », les premiers résultats parlent-ils de calme ? Quel opérateur logique `$text` applique-t-il entre les mots ?

### 2.4 La recherche par le sens (25 min)

**Les embeddings.** Un **embedding** est une liste de nombres (ici 384) calculée par un modèle d'IA à partir d'un texte. Le modèle a été entraîné pour que **deux textes de même sens aient des vecteurs proches**, même sans mot commun, et même dans deux langues différentes. Chercher « par le sens », c'est chercher les **vecteurs les plus proches** de celui de la requête. On mesure la proximité par la **similarité cosinus** : 1 = même direction (même sens), 0 = aucun rapport.

> 💡 Calculer les vecteurs demande un modèle de 470 Mo et 20 à 40 minutes de processeur pour 20 000 annonces : ils vous sont **fournis**, calculés par l'enseignant avec le modèle multilingue `paraphrase-multilingual-MiniLM-L12-v2`. Ceux des requêtes aussi : en mode « Par le sens », le front propose 27 requêtes (`python app/base.py` les liste). Dans un vrai site, un service calculerait le vecteur de chaque requête à la volée.

🔮 **Prédiction** : classez ces paires de la plus proche à la plus éloignée : (A) « appartement au calme, loin du bruit » / « logement silencieux » ; (B) la même / « quiet flat » ; (C) la même / « studio en plein cœur de Pigalle, très animé » ; (D) la même / « recette de la tarte aux pommes ».

📋 Puis, dans l'ordre :
```bash
python src/similarite.py          # la matrice de similarité des 5 phrases
python src/embed_listings.py      # ajoute le champ "embedding" aux 20 000 annonces
python src/index_vectoriel.py     # demande à mongot l'index vectoriel, attend qu'il soit prêt
```

> 💡 `embed_listings.py` ajoute un champ à des documents **existants** (`$set`, par lots de 1 000 avec `bulk_write`) : aucune migration de schéma. `index_vectoriel.py` demande à **`mongot`** (pas à `mongod`) de ranger les vecteurs dans un graphe **HNSW**, où chaque vecteur est relié à ses voisins proches : on y « saute » de voisin en voisin vers la requête, sans comparer aux 20 000 vecteurs. Lisez sa définition d'index : les champs de type `filter` sont ceux qu'on pourra combiner à la recherche par le sens.

✔️ `20000 embeddings importés`, `0 annonces sans embedding`, puis `Index prêt en …` (≈ 30 s).

🛠️ **À écrire** : `rechercher_sens(q, criteres, k, num_candidates, exact)` et `similaires(listing_id, k)`, avec l'étape [`$vectorSearch`](https://www.mongodb.com/docs/atlas/atlas-vector-search/vector-search-stage/). Comme `$geoNear`, `$vectorSearch` est une étape de pipeline d'agrégation, qui doit être la première.

✔️ `python app/verifier.py 2.4` affiche 5 ✅. Dans le front, le bouton « Logements similaires » d'une annonce fonctionne.

**Le duel.** Dans le front, lancez chaque requête en mode « Mots-clés » puis « Par le sens », et comptez combien des 5 premiers résultats sont **vraiment pertinents** (lisez les descriptions) :

| Requête | 🔮 Qui gagne ? | Pertinents / 5 : mots-clés | Pertinents / 5 : sens |
|---|---|---|---|
| appartement silencieux | | | |
| quiet flat near a park | | | |
| idéal pour télétravailler | | | |
| Montmartre | | | |

**🔬 Expérience « observer et expliquer » : filtrer avant ou après ?** Mode « Par le sens », requête « appartement calme avec balcon près d'un parc », quartier **Popincourt**, prix max **150**.

🔮 **Prédiction** : votre fonction passe les critères **à** `$vectorSearch` (**pré-filtrage**). Si on cherchait d'abord les 20 annonces les plus proches de tout Paris, **puis** qu'on filtrait avec un `$match` (**post-filtrage**), combien de résultats resterait-il ?

🛠️ Vérifiez : modifiez **temporairement** `rechercher_sens` pour faire du post-filtrage (pas d'option `filter`, mais une étape `{"$match": construire_filtre(criteres)}` juste après `$vectorSearch`), relancez la recherche dans le front, notez le nombre de résultats, puis **remettez le pré-filtrage**.

❓ **Questions**

1. Quelle part de la taille d'un document représente le vecteur (affichée par `index_vectoriel.py`) ? Pourquoi la projection `CHAMPS` est-elle importante ?
2. Votre classement des 4 paires était-il juste ? Laquelle vous a surpris, et pourquoi la paire (C) n'est-elle pas plus éloignée ?
3. Sur quelles requêtes du duel le sens gagne-t-il nettement ? Expliquez avec la notion d'embedding et avec la question 2.3.2. Sur « Montmartre » ? Comment combineriez-vous les deux recherches ? *(Cherchez « recherche hybride ».)*
4. Expliquez l'écart entre pré-filtrage et post-filtrage. Pourquoi le post-filtrage peut-il renvoyer **zéro** résultat alors que des annonces correspondent ? Pourquoi les champs du filtre doivent-ils être déclarés dans l'index ?
5. Comparez « appartement avec ascenseur » et « appartement sans ascenseur » en mode « Par le sens ». Le modèle a-t-il compris la négation ? Comment garantir « sans ascenseur » à coup sûr ?
6. On aurait pu stocker les vecteurs dans une base vectorielle dédiée (Qdrant, Milvus…) et les annonces dans MongoDB. Citez un avantage et un inconvénient de tout garder dans le même document.

### 2.5 Les statistiques de la recherche (10 min)

Sous la carte, le front affiche des statistiques sur **toutes** les annonces qui respectent les filtres (pas seulement les 20 affichées) : nombre, répartition par type, par tranche de prix, quartiers les plus représentés avec leur prix médian.

🛠️ **À écrire** : `facettes(criteres)`, en **un seul** pipeline : `$match`, puis [`$facet`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/facet/), qui exécute plusieurs sous-pipelines sur les mêmes documents, avec [`$group`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/group/), [`$bucket`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/bucket/) et [`$count`](https://www.mongodb.com/docs/manual/reference/operator/aggregation/count/).

✔️ `python app/verifier.py 2.5` affiche 5 ✅. Dans le front, avec les critères du client, le panneau annonce 348 annonces.

❓ **Questions**

1. Pourquoi faut-il **un seul** pipeline `$facet` plutôt que quatre requêtes ? Pourquoi le `$match` doit-il être en **premier** ?
2. `$median` ignore les annonces sans prix. Est-ce un biais ? *(Inside Airbnb ne relève le prix que des annonces réservables au moment de la collecte.)*

### 2.6 Bilan : pourquoi MongoDB pour cette barre de recherche ?

❓ **Questions** (dans le compte rendu, pas de manipulation)

1. Récapitulez ce que MongoDB vous a permis de faire **dans une seule base et une seule requête** : filtres, géographie, texte, sens, statistiques.
2. Comparez avec au moins **deux** alternatives, pour ce besoin précis : PostgreSQL (avec PostGIS et pgvector), Elasticsearch, une base vectorielle dédiée, Cassandra, HDFS + Spark. Pour chacune : ce qui serait plus simple, ce qui serait plus difficile.
3. Quelles limites de MongoDB avez-vous rencontrées (index texte, négation, vecteurs précalculés, champs `filter` à déclarer…) ?

### 🚀 Bonus si vous êtes en avance : recherche approchée contre exacte (10 min)

Par défaut, `$vectorSearch` est une recherche **approchée** (ANN) : en parcourant le graphe HNSW, elle explore `numCandidates` candidats et garde les `limit` meilleurs, quitte à rater de vrais plus proches voisins. Avec `exact: true`, MongoDB compare la requête à **tous** les vecteurs (ENN). On mesure la qualité avec le **rappel@10** : parmi les 10 vrais plus proches voisins, combien la recherche approchée en retrouve-t-elle ?

🔮 **Prédiction** : quel rappel pour `numCandidates` = 10, 100, 1000 ? La recherche exacte sera-t-elle beaucoup plus lente ?

📋
```bash
python app/experience_ann.py
```

❓ Tracez le rappel et le temps en fonction de `numCandidates`. Pourquoi, sur 20 000 documents, la recherche exacte n'est-elle pas beaucoup plus lente ? Estimez le rapport des temps pour 100 millions d'annonces (exact : proportionnel à N ; HNSW : à peu près proportionnel à log N). Un rappel de 0,9 est-il acceptable pour un site de location ? Pour détecter des doublons de pièces d'identité ?

---

# Niveau 3 : approfondissement

## Partie 3 : pannes et théorème CAP (35 min)

Jusqu'ici, tout tournait sur un seul serveur. Un vrai site utilise un **replica set** : plusieurs serveurs qui gardent chacun une **copie complète** des données. Un seul, le **primaire**, accepte les écritures ; il les transmet aux **secondaires** via son journal d'opérations (l'**oplog**). Si le primaire disparaît, les autres organisent une **élection** : il faut la **majorité** des voix (2 sur 3) pour devenir primaire.

### 3.1 Avant les pannes : deux sortes de cohérence (5 min)

Dans le conteneur `atlas`, les documents sont gérés par `mongod`, mais l'index vectoriel par **un autre processus**, `mongot`, qui lit l'oplog de `mongod` **de façon asynchrone**.

🔮 **Prédiction** : on insère une annonce, puis on la cherche **immédiatement**. La trouve-t-on par son `_id` ? Par le sens ?

📋 Arrêtez le serveur web (Ctrl+C) : il ne sert plus. Puis :
```bash
python app/coherence.py      # lancez-le 2 ou 3 fois
```

❓ Pendant combien de temps la base et l'index ont-ils été en désaccord ? Comment s'appelle ce modèle de cohérence ? Est-ce grave pour une barre de recherche ? Donnez un exemple d'application où ce serait inacceptable.

### 3.2 Les outils

L'outil [src/cap.py](../src/cap.py) (annexe A.6) écrit et lit des « réservations » dans le replica set `rs0`. Vous pouvez quitter `mongosh` (`exit`) : il vous faut deux terminaux Python.

📋
```bash
python src/cap.py status
```

### 3.3 Expérience A : arrêt propre contre crash (10 min)

📋 **Terminal 1** : une réservation toutes les 0,5 s, avec confirmation par la majorité.
```bash
python src/cap.py ping
```

🔮 **Prédiction** : si on **arrête proprement** le primaire, combien de temps les écritures échouent-elles ? Et s'il **crashe** brutalement ?

📋 **Terminal 2** : arrêt propre (comme une maintenance planifiée).
```bash
docker stop mongo1
python src/cap.py status
```
Observez le terminal 1. Puis redémarrez `mongo1` et attendez qu'il redevienne primaire (≈ 15 s, il a la priorité la plus haute) :
```bash
docker start mongo1
python src/cap.py status         # répétez jusqu'à voir mongo1 PRIMARY
```

📋 **Terminal 2** : crash brutal (comme une coupure de courant).
```bash
docker kill mongo1
```
Observez le terminal 1 : notez l'heure du premier `ÉCHEC` et du premier `OK` suivant. Puis :
```bash
docker start mongo1
```
Arrêtez le `ping` (Ctrl+C) quand `mongo1` est redevenu primaire.

❓ **Questions**

1. Combien de temps les écritures ont-elles été impossibles dans chaque cas ? Pourquoi une telle différence ? *(Indice : un primaire qui s'arrête proprement peut passer la main ; après un crash, les secondaires attendent 10 s sans nouvelles, le paramètre `electionTimeoutMillis`, avant de déclencher une élection.)*
2. Pendant l'élection, le système a refusé les écritures plutôt que de les accepter n'importe où. A-t-il sacrifié C ou A ?
3. Pourquoi `mongo1` redevient-il primaire tout seul quand il revient ?

### 3.4 Expérience B : seul contre tous (8 min)

On arrête deux nœuds sur trois. Le dernier, `mongo1`, fonctionne parfaitement… mais il est **seul**.

🔮 **Prédiction** : `mongo1` accepte-t-il les écritures ? Les lectures ?

📋
```bash
docker stop mongo2 mongo3
sleep 12
python src/cap.py status
python src/cap.py write --w 1 --n 2 --tag minorite
python src/cap.py read --pref primary
python src/cap.py read --pref secondaryPreferred
docker start mongo2 mongo3
```

❓ **Questions**

1. Pourquoi `mongo1`, en parfait état, refuse-t-il les écritures ? Que pourrait-il arriver s'il les acceptait alors que `mongo2` et `mongo3` étaient en réalité vivants mais isolés de lui par une **partition réseau** ? *(Cherchez « split brain ».)*
2. La lecture `secondaryPreferred` fonctionne. Quel risque prend-on ? Quelle lettre de CAP privilégie-t-on avec ce réglage, et laquelle avec `primary` ?
3. Retrouvez la ligne « MongoDB » du tableau du cours sur le théorème CAP et expliquez-la avec vos propres observations.

### 3.5 Expérience C : des réservations confirmées… puis perdues (12 min)

C'est l'expérience la plus importante. On va **couper le réseau** des deux secondaires (une vraie partition, pas un arrêt), écrire sur le primaire isolé, puis faire crasher ce primaire.

Attendez que `mongo1` soit primaire (`python src/cap.py status`).

🔮 **Prédiction** : le client reçoit « OK » pour 50 réservations écrites avec `w:1`. Après le crash du primaire et l'élection d'un nouveau, combien de ces 50 réservations existent encore ?

📋 **Étape 1** : partition réseau, puis écritures sur le primaire isolé. Copiez ce bloc **d'un coup** : il faut écrire dans les 10 s avant que `mongo1` ne réalise qu'il est seul.
```bash
docker network disconnect tp-mongo_default mongo2 && \
docker network disconnect tp-mongo_default mongo3 && \
python src/cap.py write --w 1 --n 50 --tag perdu && \
python src/cap.py write --w majority --n 1 --tag majo --wtimeout 3000 && \
python src/cap.py count --tag perdu
```
✔️ `50/50 écritures CONFIRMÉES` pour `w=1`, un échec `WTimeoutError` pour `w=majority`, et 50 réservations comptées.

📋 **Étape 2** : crash du primaire, fin de la partition, élection.
```bash
docker kill mongo1
docker network connect tp-mongo_default mongo2
docker network connect tp-mongo_default mongo3
sleep 20
python src/cap.py status
python src/cap.py count --tag perdu
python src/cap.py count --tag majo
```

📋 **Étape 3** : l'ancien primaire revient.
```bash
docker start mongo1
sleep 25
python src/cap.py status
python src/cap.py count --tag perdu
```

📋 **Étape 4** : où sont passées les réservations ? MongoDB les a sorties de la base et rangées dans des fichiers de *rollback* sur `mongo1`.
```bash
docker exec mongo1 sh -c 'for f in $(find /data/db/rollback -name "*.bson"); do
  echo "$f : $(bsondump --quiet $f | wc -l) documents"; bsondump --quiet $f | head -2; done'
```

❓ **Questions**

1. Combien de réservations confirmées au client ont disparu ? Expliquez, étape par étape, pourquoi.
2. L'écriture `w:majority` a **échoué** côté client (`WTimeoutError`). Est-elle pour autant absente de `mongo1` à ce moment-là ? Où la retrouvez-vous à l'étape 4 ? Qu'en déduisez-vous sur la signification d'un échec de *write concern* ?
3. Avec `w:majority`, le client aurait-il reçu « OK » pour les 50 réservations ? Aurait-il perdu des données confirmées ? Quel est le prix à payer ?
4. Pour la barre de recherche et le site de réservation, quel *write concern* choisissez-vous pour : (a) une réservation payée ; (b) le compteur de vues d'une annonce ; (c) la mise à jour du prix d'une annonce ? Justifiez avec CAP.
5. Pourquoi a-t-on utilisé `docker network disconnect` et pas `docker pause` pour isoler les secondaires ? *(Indice : un conteneur en pause ne lit plus ses données réseau, mais le noyau, lui, continue de les recevoir dans un tampon.)*

---

## Synthèse (dans le compte rendu)

1. Faites un schéma de l'architecture complète (navigateur, serveur web, `mongod`, `mongot`, replica set) et placez-y les deux types de cohérence observés : entre la base et l'index (3.1), entre les nœuds du replica set (3.3 à 3.5).
2. « MongoDB est CP. » Nuancez cette affirmation avec les réglages `w` et `readPreference` vus dans ce TP.
3. Ce TP utilise 20 000 annonces sur une VM. Que faudrait-il changer pour 100 millions d'annonces et 10 000 recherches par seconde ? Pensez au **sharding** (quelle clé de partitionnement choisiriez-vous, et pourquoi pas le quartier ?), à la taille des index et des vecteurs en mémoire, au calcul des embeddings.

## Nettoyage

```bash
docker compose -f infra/docker-compose.yml down -v      # supprime les conteneurs ET les données
```

---

# Annexe A : explication du code fourni

## A.1 `infra/setup_vm.sh`

1. **Création de l'environnement python**
2. **Docker** : le script installe Docker, puis donne  le droit de s'en servir sans `sudo`. Ce droit ne s'applique qu'à la connexion suivante, d'où la reconnexion.
3. **Noms des serveurs** : le script permet à la VM de reconnaître les noms `mongo1`, `mongo2` et `mongo3`, ceux des trois conteneurs MongoDB de la partie 3.
4. **Téléchargement de MongoDB** : le script télécharge les images Docker de MongoDB (les « modèles » à partir desquels Docker crée les conteneurs).
5. **Bibliothèques Python** : le script installe dans `.venv` les bibliothèques du TP, listées dans [requirements.txt](../requirements.txt), dont `pymongo` pour parler à MongoDB depuis Python.

## A.2 `infra/docker-compose.yml` et `infra/start.sh`

`docker-compose.yml` décrit les 4 conteneurs du TP :

- **`atlas`** : un serveur MongoDB qui contient le moteur de recherche vectorielle (`mongot`).
- **`mongo1`, `mongo2`, `mongo3`** : trois serveurs MongoDB qui gardent chacun une copie des mêmes données (un **replica set**).

Les données des 4 conteneurs sont conservées quand on les redémarre ; `docker compose down -v` les efface.

`start.sh` démarre ces conteneurs, attend qu'ils soient prêts, puis indique à `mongo1`, `mongo2` et `mongo3` qu'ils forment un groupe, avec `mongo1` comme serveur principal.

## A.3 `src/prepare_data.py`

**Le fichier de départ** : `data/listings.csv.gz`, fourni dans le dépôt. Il vient du site [Inside Airbnb](https://insideairbnb.com/get-the-data/), qui publie les annonces Airbnb visibles en ligne à une date donnée. Ici : les 77 149 annonces de Paris relevées le 16 septembre 2026. Chaque ligne est une annonce, chaque colonne une information (titre, description, quartier, prix, équipements, position GPS, note…).

Le script fait trois choses :

1. **Il lit le fichier CSV** et tire 20 000 annonces au hasard (graine fixe donc les mêmes pour tous les groupes).
2. **Il transforme chaque ligne en document** :
   - le prix `"$1,234.00"` (texte) devient le nombre `1234.0` ;
   - les équipements deviennent un vrai tableau : `["Wifi", "Kitchen", …]` ;
   - la latitude et la longitude deviennent un point GPS
   - les balises HTML sont retirées des descriptions
   - un champ sans valeur n'est pas ajouté au document ;
   - l'`_id` de chaque document est l'identifiant Airbnb de l'annonce.
3. **Il vide la collection, puis y insère les 20 000 documents.**

## A.4 `src/embed_listings.py`, `src/index_vectoriel.py`, `src/similarite.py`

- `embed_listings.py` lit `data/embeddings.npz` (deux tableaux NumPy : `ids` et `vectors`, 20 000 × 384 nombres `float32`) et ajoute à chaque annonce son vecteur avec `UpdateOne(... {"$set": {"embedding": ...}})`, envoyés par lots de 1 000 avec `bulk_write` : **un aller-retour réseau par lot** au lieu d'un par document.
- `index_vectoriel.py` mesure la taille des documents (`$bsonSize`), crée l'index de recherche `vector_index` (type `vectorSearch`) avec `create_search_index`, puis interroge `list_search_indexes` jusqu'à ce qu'il soit `queryable`. La création est **asynchrone** : `mongot` construit l'index en arrière-plan.
- `similarite.py` calcule la similarité cosinus de 5 phrases. Les vecteurs sont **normalisés** (longueur 1) : la similarité cosinus est alors un simple produit scalaire.
- Les vecteurs ont été calculés avec `correction/outils/calculer_vecteurs.py` (réservé à l'enseignant), à partir du texte `titre. description`. Ceux des requêtes l'ont été avec le **même** modèle : c'est indispensable, car les vecteurs de deux modèles différents ne sont pas comparables.

## A.5 `app/` : le front et son serveur

- **`base.py`** : la connexion (`listings`), la projection `CHAMPS` (tous les champs utiles au front, **sauf** le vecteur) et `vecteur_requete(texte)`, qui lit le vecteur d'une requête dans `data/requetes.json`.
- **`serveur.py`** : un serveur [Flask](https://flask.palletsprojects.com/). La route `/` sert la page ; `/api/recherche`, `/api/facettes` et `/api/similaires/<id>` lisent les critères du formulaire, appellent **vos** fonctions et renvoient du JSON. Pour les modes « Filtres seuls » et « Mots-clés », il appelle aussi `explain()` sur votre curseur et résume le plan (étapes, index utilisé, clés et documents lus). Les identifiants Airbnb sont convertis en texte : ils dépassent la précision des nombres JavaScript (2⁵³).
- **`static/index.html`** : la page, en HTML et JavaScript sans framework, avec la carte [Leaflet](https://leafletjs.com/) (fonds OpenStreetMap).
- **`verifier.py`** : appelle vos fonctions sur des cas dont le résultat est connu.
- **`experience_ann.py`**, **`coherence.py`** : les expériences du bonus 2 et de la partie 3.1.

## A.6 `src/cap.py`

L'URI `mongodb://mongo1:27021,mongo2:27022,mongo3:27023/?replicaSet=rs0` donne au pilote la liste des nœuds : il découvre seul qui est primaire et **suit les élections**. Réglages volontairement courts pour voir les pannes tout de suite : `serverSelectionTimeoutMS=3000` (sans primaire, erreur `ServerSelectionTimeoutError` après 3 s au lieu de 30) ; `retryWrites=False` (sinon le pilote réessaie une fois, ce qui masquerait une partie de la panne).

| Commande | Ce qu'elle fait |
|---|---|
| `status` | `replSetGetStatus` : l'état (PRIMARY, SECONDARY, injoignable) de chaque nœud |
| `ping` | une insertion toutes les 0,5 s avec `w:"majority", wtimeout=2000`, affiche le primaire et la latence |
| `write --w 1 --n 50 --tag X` | `n` insertions avec le *write concern* choisi : `w:1` = confirmé dès que le primaire a écrit ; `w:"majority"` = confirmé quand 2 nœuds sur 3 ont écrit |
| `count --tag X` | compte les documents d'un tag, en lisant sur le primaire s'il existe (`primaryPreferred`) |
| `read --pref P` | lit la dernière réservation avec la préférence de lecture `P` |

`wtimeout` : durée maximale d'attente de la confirmation par la majorité. Si le délai expire, l'écriture **n'est pas annulée** sur le primaire : le client est seulement prévenu qu'elle n'est pas confirmée.

| Commande Docker | Effet | Ce que ça simule |
|---|---|---|
| `docker stop mongo1` | SIGTERM : MongoDB s'arrête proprement (et passe la main s'il est primaire) | une maintenance planifiée |
| `docker kill mongo1` | SIGKILL : le processus meurt instantanément | un crash, une coupure de courant |
| `docker network disconnect tp-mongo_default mongo2` | le conteneur tourne, mais plus personne ne peut le joindre | une partition réseau |
| `docker network connect tp-mongo_default mongo2` | le reconnecte | la fin de la partition |

---

# Annexe B : dépannage

| Problème | Solution |
|---|---|
| `permission denied ... docker.sock` | Vous ne vous êtes pas reconnecté après `setup_vm.sh` : `exit`, puis reconnectez-vous en SSH. |
| `start.sh` attend `atlas` indéfiniment | `docker logs atlas` ; vérifiez la RAM libre (`free -h`) : il faut ≈ 1,5 Go pour ce conteneur. |
| `http://localhost:8000` ne répond pas | Le serveur tourne-t-il (`python app/serveur.py`) ? Le tunnel est-il ouvert (`ssh -i key.pem -L 8000:localhost:8000 …`) ? |
| Le front affiche « À implémenter » alors que la fonction est écrite | Avez-vous enregistré le fichier ? Regardez le terminal du serveur : une erreur de syntaxe l'empêche de redémarrer. |
| `ModuleNotFoundError` | Lancez les scripts depuis la racine du dépôt, avec `.venv` activé. |
| `text index required for $text query` | Créez l'index texte (partie 2.3). |
| `$geoNear requires a 2d or 2dsphere index` | Créez l'index `2dsphere` (partie 2.2). |
| `Pas de vecteur fourni pour « … »` | En mode « Par le sens », seules les requêtes proposées par la liste ont un vecteur. Copiez-les exactement. |
| L'index vectoriel reste `PENDING` plus de 2 min | `mongot` est bloqué : `docker restart atlas`, attendez `healthy` (`docker ps`), relancez `python src/index_vectoriel.py`. |
| `$vectorSearch` renvoie une liste vide | L'index n'est pas prêt ou les vecteurs ne sont pas importés (partie 2.4). |
| `Path '...' needs to be indexed as filter` | Le champ du filtre n'est pas déclaré comme `filter` dans l'index vectoriel. |
| Partie 3.5 : 0 écriture perdue | Le bloc de l'étape 1 a mis plus de 10 s, ou `mongo1` n'était pas primaire au départ. Remettez tout en place (`docker network connect ...`, `docker start mongo1`), attendez `mongo1 PRIMARY`, recommencez. |
| `Error response ... is already connected` | Le conteneur est déjà sur le réseau, ignorez le message. |
| Tout réinitialiser | `docker compose -f infra/docker-compose.yml down -v && bash infra/start.sh && python src/prepare_data.py`, puis recréez les index des parties 2.1 à 2.4. |

---

# Annexe C : documentation officielle

| Sujet | Lien |
|---|---|
| Modèle document, CRUD | https://www.mongodb.com/docs/manual/crud/ |
| Opérateurs de requête | https://www.mongodb.com/docs/manual/reference/operator/query/ |
| Index, règle ESR | https://www.mongodb.com/docs/manual/tutorial/equality-sort-range-guideline/ |
| `explain` | https://www.mongodb.com/docs/manual/reference/explain-results/ |
| Requêtes géographiques | https://www.mongodb.com/docs/manual/geospatial-queries/ |
| Index texte | https://www.mongodb.com/docs/manual/core/indexes/index-types/index-text/ |
| Agrégation | https://www.mongodb.com/docs/manual/aggregation/ |
| Recherche vectorielle | https://www.mongodb.com/docs/atlas/atlas-vector-search/vector-search-stage/ |
| Replica set, élections | https://www.mongodb.com/docs/manual/replication/ |
| Write concern, read preference | https://www.mongodb.com/docs/manual/reference/write-concern/ |
| Sharding | https://www.mongodb.com/docs/manual/sharding/ |
| PyMongo | https://pymongo.readthedocs.io/en/stable/ |
