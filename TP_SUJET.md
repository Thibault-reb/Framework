# TP MongoDB : chercher un Airbnb par le sens… et survivre aux pannes

**Durée : 2h45. Travail en binôme ou trinôme sur une VM OpenStack.**

## Le scénario

Vous travaillez pour une start-up qui veut concurrencer la barre de recherche d'Airbnb. Les clients ne tapent pas des mots-clés : ils écrivent ce qu'ils veulent, en français ou en anglais, avec leurs propres mots.

> « Un appartement calme avec un balcon, près d'un parc, à moins de 150 € la nuit. »

Une recherche par mots-clés classique rate tout ce qui est écrit autrement (« silencieux », « quiet », « au calme, loin du bruit »). Vous allez construire une **recherche sémantique** avec MongoDB, mesurer ce qu'elle apporte et ce qu'elle coûte, puis vérifier ce que devient votre base quand un serveur tombe en panne. C'est le **théorème CAP** vu en cours, mais en vrai.

## Ce que vous saurez faire à la fin

- Créer et interroger un **index texte** et un **index vectoriel** dans MongoDB.
- Expliquer ce qu'est un **embedding** et pourquoi deux phrases différentes peuvent avoir des vecteurs proches.
- Combiner dans **un seul pipeline d'agrégation** une recherche par le sens, des filtres et des statistiques.
- Mesurer le compromis **vitesse / précision** d'une recherche approchée (ANN).
- Observer une **élection**, un **nœud minoritaire** et une **perte d'écritures confirmées** dans un replica set, et relier chaque observation au théorème CAP.

## Organisation

| Partie | Contenu | Durée | Fin conseillée |
|---|---|---|---|
| 0 | Installation et chargement des données | 25 min | 0h25 |
| 1 | Les limites de la recherche par mots-clés | 15 min | 0h40 |
| 2 | Comprendre les embeddings | 10 min | 0h50 |
| 3 | Créer l'index vectoriel | 15 min | 1h05 |
| 4 | Duel : sens contre mots-clés | 25 min | 1h30 |
| 5 | Sens, filtres et agrégation dans un pipeline | 15 min | 1h45 |
| 6 | Recherche approchée contre exacte | 20 min | 2h05 |
| 7 | La base et l'index sont-ils d'accord ? | 10 min | 2h15 |
| 8 | Pannes et théorème CAP | 30 min | 2h45 |

À chaque partie, vous trouverez :
- 📋 du code à **copier-coller** ;
- 🔮 une **prédiction** à écrire **avant** d'exécuter le code (c'est là que vous apprenez : ne trichez pas) ;
- ❓ des **questions de compréhension** à traiter dans votre compte rendu.

Les explications détaillées du code fourni sont en **annexe A**, et un guide de dépannage en **annexe B**.

---

## Partie 0 : installation et chargement des données (25 min)

### 0.1 Créer la VM

Dans l'interface OpenStack, lancez une instance avec :

| Paramètre | Valeur |
|---|---|
| Image | `ubuntu-24.04` |
| Flavor | **4 vCPU, 8 Go de RAM** minimum (par exemple `m1.large`), disque ≥ 30 Go |
| Paire de clés | la vôtre |
| Groupe de sécurité | SSH (port 22) ouvert |

Associez une IP flottante, puis connectez-vous :

```bash
ssh ubuntu@<IP_DE_LA_VM>
```

> 💡 **Conseil** : utilisez **VS Code avec l'extension Remote - SSH** pour éditer les fichiers directement sur la VM. Sinon, `nano` fait l'affaire. Vous aurez aussi besoin de **deux terminaux** à la partie 8 : ouvrez deux sessions SSH, ou utilisez `tmux`.

### 0.2 Installer l'environnement (≈ 10 min, lancez-le tout de suite)

📋
```bash
git clone <URL_DU_DEPOT> tp-mongo
cd tp-mongo
bash scripts/setup_vm.sh
```

Le script installe Docker, crée un environnement Python dans `.venv`, télécharge le modèle d'IA (≈ 460 Mo) et les images Docker (≈ 3,4 Go). Lisez l'**annexe A.1 et A.2** pendant qu'il tourne : vous devez comprendre ce que vous lancez.

Quand il a fini, **déconnectez-vous et reconnectez-vous** (pour utiliser `docker` sans `sudo`) :

```bash
exit
ssh ubuntu@<IP_DE_LA_VM>
cd tp-mongo
```

### 0.3 Démarrer les conteneurs

#### Pourquoi des conteneurs ?

Un **conteneur** est un processus isolé qui embarque tout ce dont il a besoin pour tourner : le programme (ici `mongod`), ses bibliothèques et sa configuration. Il part d'une **image** (un modèle figé, téléchargée à l'étape 0.2) et il a son propre système de fichiers, son propre nom d'hôte et sa propre adresse réseau. Contrairement à une machine virtuelle, il n'embarque pas de système d'exploitation complet : il partage le noyau Linux de la VM. Un conteneur démarre donc en une seconde et ne coûte presque rien en mémoire.

Dans ce TP, les conteneurs nous rendent quatre services :

| Besoin | Sans conteneurs | Avec conteneurs |
|---|---|---|
| **Installer MongoDB** | Ajouter un dépôt apt, configurer le service, gérer les conflits de versions… | Une ligne dans `docker-compose.yml` |
| **Avoir tous la même version** | Chaque VM a sa version, les résultats diffèrent | Les images sont figées (`atlas-local:9.0`, `mongo:8.0`) : tout le monde a le même résultat |
| **Simuler un cluster de 3 serveurs** | Il faudrait 3 VM, avec le réseau entre elles à configurer | 3 conteneurs sur **une seule VM** : chacun se comporte comme une machine à part, avec son nom (`mongo1`, `mongo2`, `mongo3`) et ses données |
| **Provoquer des pannes (partie 8)** | Débrancher un serveur, couper le réseau à la main… | `docker stop`, `docker kill`, `docker network disconnect` : une commande, et c'est réversible |

Le dernier point est essentiel : à la partie 8, vous allez **tuer** des serveurs et **couper le réseau** entre eux pour observer le théorème CAP. Avec de vrais serveurs, ce serait long et risqué ; ici, un conteneur tué se relance en une commande, sans abîmer votre VM.

#### Lancer les conteneurs

📋
```bash
bash scripts/start.sh
```

Le script fait trois choses (détails en annexe A.2) :

1. `docker compose up -d` lit `docker-compose.yml` et démarre les **4 conteneurs** en arrière-plan (`-d`, *detached*).
2. Il **attend** que chaque base soit prête à répondre. Une base qui vient de démarrer n'accepte pas tout de suite les connexions : `atlas` peut mettre jusqu'à une minute, le temps de lancer son moteur de recherche.
3. Il **initialise le replica set** : il présente les 3 nœuds `mongo1`, `mongo2`, `mongo3` les uns aux autres (`rs.initiate`), puis ils élisent un **primaire**, le seul qui accepte les écritures. Les deux autres deviennent **secondaires** : ils copient en continu les écritures du primaire.

Vous devez obtenir à la fin :
```
  mongo1:27021  PRIMARY
  mongo2:27022  SECONDARY
  mongo3:27023  SECONDARY
Tout est prêt.
```

Vérifiez que les 4 conteneurs tournent :

📋
```bash
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
```

Vous devez voir `atlas`, `mongo1`, `mongo2` et `mongo3` avec le statut `Up` (et `healthy` pour `atlas`). La colonne `Ports` montre le lien entre la VM et chaque conteneur : par exemple `0.0.0.0:27021->27021/tcp` signifie que ce qui arrive sur le port 27021 **de la VM** est transmis au port 27021 **du conteneur** `mongo1`. C'est ainsi que vos scripts Python, qui tournent sur la VM et non dans un conteneur, parlent aux bases.

#### Ce que vous avez maintenant

Vous avez **deux bases MongoDB distinctes**, qui ne partagent aucune donnée :

```
  ┌───────────────────────────── VM Ubuntu ─────────────────────────────┐
  │                                                                     │
  │  Conteneur "atlas" (port 27017)        Replica set "rs0"            │
  │  ┌──────────────────────────────┐      ┌────────┐┌────────┐┌────────┐│
  │  │ mongod : stocke les docs     │      │ mongo1 ││ mongo2 ││ mongo3 ││
  │  │ mongot : index de recherche  │      │ :27021 ││ :27022 ││ :27023 ││
  │  └──────────────────────────────┘      └────────┘└────────┘└────────┘│
  │   Parties 1 à 7 (recherche)             Partie 8 (pannes, CAP)      │
  └─────────────────────────────────────────────────────────────────────┘
```

Pourquoi deux bases plutôt qu'une ?

- **`atlas`** (parties 1 à 7) est la version locale de MongoDB Atlas, le service cloud de MongoDB. En plus de la base (`mongod`), elle contient **`mongot`**, le moteur qui construit les index de recherche plein texte et vectorielle. C'est lui qui rend possibles `$search` et `$vectorSearch` ; une image `mongo` classique ne l'a pas. Un seul nœud suffit : ici, on étudie la recherche, pas la tolérance aux pannes.
- **`rs0`** (partie 8) est un **replica set** : la même base copiée sur 3 nœuds. Si le primaire tombe, les secondaires en élisent un nouveau et la base reste disponible. Il faut au moins 3 nœuds pour qu'une **majorité** (2 sur 3) puisse encore voter quand l'un d'eux disparaît.

Les séparer permet de tout casser à la partie 8 sans toucher aux données ni aux index des parties précédentes.

#### À quoi servira chaque conteneur, partie par partie

Dans le scénario, `atlas` joue le **moteur de recherche** du site de location (trouver une annonce), et `rs0` joue la **base des réservations** (ne jamais perdre une réservation confirmée).

| Partie | Conteneur | Ce qu'il fait concrètement | Ce que vous observez |
|---|---|---|---|
| 0.4 | `atlas` (`mongod`) | Stocke les 20 000 annonces Airbnb (collection `airbnb.listings`) et leurs embeddings | Des documents JSON aux champs variables |
| 1 | `atlas` (`mongod`) | Recherche par **mots-clés** avec l'index texte classique (`$text`) | Les limites des mots-clés : synonymes, autres langues |
| 2 | aucun | Le modèle d'IA tourne en Python sur la VM, pas dans la base | Ce qu'est un embedding |
| 3 | `atlas` (`mongot`) | Construit l'**index vectoriel** (graphe HNSW) à partir du champ `embedding` | Un index qui se construit en arrière-plan, séparément de la base |
| 4 et 5 | `atlas` (`mongot` + `mongod`) | `mongot` trouve les annonces **proches par le sens** (`$vectorSearch`), `mongod` enchaîne filtres et agrégations | Recherche sémantique contre mots-clés, pré-filtrage contre post-filtrage |
| 6 | `atlas` (`mongot`) | Recherche **approchée** (HNSW) contre recherche **exacte** (tous les vecteurs) | Le compromis vitesse contre qualité |
| 7 | `atlas` (`mongod` → `mongot`) | `mongot` recopie les écritures de `mongod` avec un petit retard | Un document visible par `find` mais pas encore par `$vectorSearch` |
| 8 | `mongo1`, `mongo2`, `mongo3` | Stockent les réservations, en 3 copies ; vous arrêtez, tuez et isolez des nœuds (`docker stop`, `docker kill`, `docker network disconnect`) | Élection d'un nouveau primaire, écritures refusées ou perdues : le théorème CAP en vrai |

Vous parlerez à `atlas` via `src/lab.py` (port 27017), et au replica set via `src/cap.py` (ports 27021 à 27023).

> 💡 Les données sont stockées dans des **volumes** Docker, en dehors des conteneurs : un conteneur arrêté, tué ou relancé ne perd rien. Si la VM redémarre, relancez simplement `bash scripts/start.sh`.

### 0.4 Charger les annonces et leurs embeddings

📋
```bash
source .venv/bin/activate          # à refaire dans chaque nouveau terminal
python src/prepare_data.py
```

Vous devez voir `20000 annonces chargées dans airbnb.listings`, puis un exemple de document.

Chaque annonce a besoin de son **embedding**, un vecteur de 384 nombres qui représente le sens de sa description (vous verrez ce que c'est à la partie 2). Les calculer pour 20 000 annonces prend 20 à 40 minutes sur le processeur de votre VM : ils vous sont donc fournis, **précalculés** dans `data/embeddings.npz`, avec exactement le même modèle. Importez-les :

📋
```bash
python src/embed_listings.py
```

Vous devez voir `20000 embeddings importés` puis `0 annonces sans embedding`.

> 💡 Pour les calculer vous-même (par curiosité, après le TP) : `nohup python src/embed_listings.py --calculer > embed.log 2>&1 &`, après avoir rechargé les annonces avec `prepare_data.py`.

❓ **Questions**
1. Ouvrez [src/prepare_data.py](src/prepare_data.py). Dans le fichier CSV d'origine, le prix est la chaîne `"$1,234.00"` et les équipements sont une chaîne qui contient une liste JSON. Que devient chacun de ces champs dans MongoDB, et pourquoi est-ce important pour la suite ?
2. Le script n'ajoute le champ `price` **que s'il existe**. Comment s'appelle cette propriété des bases documentaires ? Quel serait l'équivalent en SQL ?
3. Combien d'annonces n'ont pas de prix ? Trouvez-le avec une seule commande :
   ```bash
   docker exec atlas mongosh airbnb --quiet --eval 'db.listings.countDocuments({price: {$exists: false}})'
   ```

---

## Partie 1 : les limites de la recherche par mots-clés (15 min)

Un **index texte** découpe chaque description en mots, les réduit à leur racine (« appartements » → « appart ») et construit un **index inversé** : pour chaque mot, la liste des documents qui le contiennent. C'est le principe d'un moteur de recherche classique.

### 1.1 Les fonctions de recherche

Créez le fichier `src/recherche.py`. Vous le compléterez à la partie 4.

📋 `src/recherche.py`
```python
"""Nos fonctions de recherche (parties 1 et 4)."""
from lab import embed, listings

CHAMPS = {"name": 1, "description": 1, "price": 1, "neighbourhood_cleansed": 1, "room_type": 1}


# ---------- Partie 1 : recherche par mots-clés ----------
def recherche_texte(requete, k=5):
    return list(
        listings.find({"$text": {"$search": requete}},
                      {**CHAMPS, "score": {"$meta": "textScore"}})
        .sort([("score", {"$meta": "textScore"})])
        .limit(k)
    )
```

### 1.2 L'expérience

🔮 **Prédiction** (notez vos réponses avant d'exécuter) : sur 20 000 annonces parisiennes, combien en trouve-t-on pour « calme » ? Pour « silencieux » ? Pour « quiet » ? Le résultat pour « appartement » et « appartements » sera-t-il identique ?

📋 `src/etape1_texte.py`
```python
from lab import listings, show
from recherche import recherche_texte

# Un seul index texte par collection : on y met le titre et la description.
listings.create_index([("name", "text"), ("description", "text")],
                      default_language="french", name="texte_fr")

for q in ["calme", "silencieux", "quiet", "appartement silencieux près d'un parc"]:
    n = listings.count_documents({"$text": {"$search": q}})
    print(f"=== « {q} » : {n} annonces trouvées")
    show(recherche_texte(q, 3))

# Racinisation (stemming) : le pluriel est-il reconnu ?
for q in ["appartement", "appartements"]:
    print(f"« {q} » : {listings.count_documents({'$text': {'$search': q}})} annonces")
```

```bash
python src/etape1_texte.py
```

✍️ **À vous** (2 min) : `$search` accepte aussi une phrase exacte entre guillemets et l'exclusion d'un mot avec un tiret. Comptez les annonces qui contiennent l'expression exacte « quiet street » mais pas le mot « noisy ». *Indice : `'"quiet street" -noisy'`.* Comparez avec le nombre d'annonces qui contiennent simplement « quiet ».

❓ **Questions**
1. Comparez vos prédictions aux résultats. Pourquoi « silencieux » ne trouve-t-il presque rien, alors que des milliers de logements sont calmes ?
2. Ouvrez quelques descriptions : dans quelle langue sont-elles écrites majoritairement ? Pourquoi est-ce un problème pour un index déclaré en `french` ?
3. La requête « appartement silencieux près d'un parc » renvoie des milliers d'annonces. Quel opérateur logique `$text` applique-t-il entre les mots ?
4. MongoDB n'autorise qu'**un seul** index texte par collection. Quelle conséquence pour un site qui veut chercher en français *et* en anglais ?

---

## Partie 2 : comprendre les embeddings (10 min)

Un **embedding** est une liste de nombres (ici 384) calculée par un réseau de neurones à partir d'un texte. Le modèle a été entraîné pour que **deux textes de même sens aient des vecteurs proches**, même s'ils n'ont aucun mot en commun, et même dans deux langues différentes.

On mesure la proximité avec la **similarité cosinus** : 1 = même direction (même sens), 0 = aucun rapport.

🔮 **Prédiction** : classez ces paires de la plus proche à la plus éloignée :
(A) « appartement au calme, loin du bruit » / « logement silencieux »
(B) « appartement au calme, loin du bruit » / « quiet flat »
(C) « appartement au calme, loin du bruit » / « studio en plein cœur de Pigalle, très animé »
(D) « appartement au calme, loin du bruit » / « recette de la tarte aux pommes »

📋 `src/etape2_embeddings.py`
```python
from sentence_transformers import util

from lab import Chrono, get_model, listings

model = get_model()
phrases = [
    "appartement au calme, loin du bruit",            # 0
    "logement silencieux",                            # 1
    "quiet flat",                                     # 2
    "studio en plein cœur de Pigalle, très animé",    # 3
    "recette de la tarte aux pommes",                 # 4
]
vecteurs = model.encode(phrases, normalize_embeddings=True)
print("Forme :", vecteurs.shape)
print("Début du vecteur 0 :", vecteurs[0][:6].round(3))

sim = util.cos_sim(vecteurs, vecteurs)
print("\nSimilarité cosinus (1 = même sens, 0 = sans rapport)")
print("      " + "".join(f"{j:>7}" for j in range(len(phrases))))
for i in range(len(phrases)):
    print(f"{i:>4}  " + "".join(f"{sim[i][j]:7.2f}" for j in range(len(phrases))))

# Combien de temps pour encoder des annonces ?
docs = list(listings.find({}, {"name": 1, "description": 1}).limit(500))
textes = [f"{d['name']}. {d['description']}" for d in docs]
with Chrono() as c:
    model.encode(textes, normalize_embeddings=True)
debit = len(textes) / (c.ms / 1000)
print(f"\n{len(textes)} annonces encodées en {c.ms / 1000:.1f} s -> {debit:.0f} annonces/s")
for n in [20_000, 80_000, 10_000_000]:
    print(f"  {n:>10,} annonces -> {n / debit / 60:8.1f} min")
```

```bash
python src/etape2_embeddings.py
```

❓ **Questions**
1. Votre classement était-il juste ? Quelle paire vous a le plus surpris ?
2. Un vecteur de 384 nombres décimaux : combien d'octets au minimum en `float32` ? En `float64` (le type par défaut d'un nombre en BSON) ?
3. D'après votre mesure, combien de temps aurait pris l'encodage des 20 000 annonces si on ne vous avait pas fourni les vecteurs ? Et pour 10 millions d'annonces ? Proposez deux solutions pour un vrai site.
4. Quand on ajoute **une** nouvelle annonce sur le site, faut-il recalculer les embeddings de toutes les autres ? Et si on change de modèle ?

---

## Partie 3 : créer l'index vectoriel (15 min)

Chercher les vecteurs les plus proches en comparant la requête aux 20 000 vecteurs, un par un, fonctionne… mais pas avec 100 millions de documents. Un **index vectoriel** organise les vecteurs dans une structure appelée **HNSW** (*Hierarchical Navigable Small World*) : un graphe où chaque vecteur est relié à ses voisins proches. Pour chercher, on part d'un point d'entrée et on « saute » de voisin en voisin vers la requête, sans tout parcourir.

Dans MongoDB, cet index n'est **pas** géré par le moteur de base de données (`mongod`), mais par un processus séparé, **`mongot`**, qui lit les modifications de la base et maintient son propre index.

🔮 **Prédiction** : une annonce fait environ 1,3 Ko sans son vecteur. Quelle part de la taille du document représente le vecteur de 384 nombres ?

📋 `src/etape3_index.py`
```python
import time

from pymongo.operations import SearchIndexModel

from lab import listings

total = listings.count_documents({})
avec = listings.count_documents({"embedding": {"$exists": True}})
print(f"{avec}/{total} annonces ont un embedding")

# Combien pèse un vecteur dans un document ?
tailles = listings.aggregate([
    {"$match": {"embedding": {"$exists": True}}},
    {"$group": {"_id": None,
                "document": {"$avg": {"$bsonSize": "$$ROOT"}},
                "vecteur": {"$avg": {"$bsonSize": {"v": "$embedding"}}}}},
]).next()
print(f"Taille moyenne d'un document : {tailles['document'] / 1024:.1f} Ko "
      f"dont vecteur : {tailles['vecteur'] / 1024:.1f} Ko")

definition = {
    "fields": [
        {"type": "vector", "path": "embedding", "numDimensions": 384, "similarity": "cosine"},
        {"type": "filter", "path": "price"},
        {"type": "filter", "path": "room_type"},
        {"type": "filter", "path": "neighbourhood_cleansed"},
    ]
}
if "vector_index" not in [i["name"] for i in listings.list_search_indexes()]:
    listings.create_search_index(
        SearchIndexModel(definition=definition, name="vector_index", type="vectorSearch"))
    print("Index vector_index demandé")

t0 = time.time()
while True:
    idx = listings.list_search_indexes("vector_index").next()
    print(f"  t+{time.time() - t0:4.0f} s  status={idx.get('status')}  queryable={idx.get('queryable')}")
    if idx.get("queryable"):
        break
    time.sleep(3)
print("Index prêt.")
```

```bash
python src/etape3_index.py
```

❓ **Questions**
1. Quelle part de la taille d'un document représente le vecteur ? Pourquoi est-il utile d'**exclure** le champ `embedding` (projection) dans les requêtes `find()` qui n'en ont pas besoin ?
2. À quoi servent les trois champs de type `filter` déclarés dans l'index ? (Vous le vérifierez à la partie 5.)
3. Pourquoi `create_search_index` rend-il la main immédiatement alors que l'index n'est pas prêt ? Que se passerait-il si une recherche arrivait pendant la construction ?
4. On aurait pu stocker les vecteurs dans une base vectorielle dédiée (Qdrant, Milvus…) et les annonces dans MongoDB. Citez un avantage et un inconvénient de tout garder dans le même document.

---

## Partie 4 : duel, sens contre mots-clés (25 min)

### 4.1 La recherche sémantique

Ajoutez cette fonction **à la fin** de `src/recherche.py` :

📋
```python
# ---------- Partie 4 : recherche sémantique ----------
def recherche_vecteur(requete=None, k=5, num_candidates=200, filtre=None,
                      exact=False, vecteur=None):
    """requete : texte à chercher (ou vecteur : un vecteur déjà calculé)."""
    etape = {
        "index": "vector_index",
        "path": "embedding",
        "queryVector": vecteur if vecteur is not None else embed(requete),
        "limit": k,
    }
    if exact:
        etape["exact"] = True                    # recherche exhaustive (ENN)
    else:
        etape["numCandidates"] = num_candidates  # recherche approchée (ANN, HNSW)
    if filtre:
        etape["filter"] = filtre
    pipeline = [
        {"$vectorSearch": etape},
        {"$project": {**CHAMPS, "score": {"$meta": "vectorSearchScore"}}},
    ]
    return list(listings.aggregate(pipeline))
```

Remarquez que `$vectorSearch` est une **étape d'un pipeline d'agrégation**, comme `$match` ou `$group`. Elle doit toujours être la première.

### 4.2 Le duel

🔮 **Prédiction** : pour chacune des 5 requêtes ci-dessous, qui va gagner, les mots-clés ou le sens ? Remplissez la colonne « Prédiction » du tableau avant d'exécuter.

📋 `src/etape4_duel.py`
```python
from lab import show
from recherche import recherche_texte, recherche_vecteur

REQUETES = [
    "appartement silencieux",
    "quiet flat near a park",
    "idéal pour télétravailler",
    "logement pour une famille avec enfants",
    "Montmartre",
]

for q in REQUETES:
    print("#" * 100)
    print(f"REQUÊTE : « {q} »")
    print("--- Mots-clés ($text)")
    show(recherche_texte(q, 5), n_chars=90)
    print("--- Sémantique ($vectorSearch)")
    show(recherche_vecteur(q, 5), n_chars=90)
```

```bash
python src/etape4_duel.py | less       # q pour quitter
```

Pour chaque requête, comptez combien des 5 résultats sont **vraiment pertinents** (lisez les descriptions) :

| Requête | Prédiction : qui gagne ? | Pertinents / 5 : `$text` | Pertinents / 5 : vecteur |
|---|---|---|---|
| appartement silencieux | | | |
| quiet flat near a park | | | |
| idéal pour télétravailler | | | |
| logement pour une famille avec enfants | | | |
| Montmartre | | | |

✍️ **À vous** (5 min) : ajoutez deux requêtes de votre choix : une où vous pensez que le sens gagne, une où vous pensez que les mots-clés gagnent. Vérifiez.

❓ **Questions**
1. Sur quelles requêtes la recherche sémantique gagne-t-elle nettement ? Expliquez avec la notion d'embedding.
2. Sur « Montmartre », que constatez-vous ? Pourquoi un nom propre ou une référence exacte (un code, un numéro) est-il un cas favorable aux mots-clés ?
3. Le score `$text` et le score `$vectorSearch` sont-ils comparables entre eux ? Que représente chacun ?
4. Imaginez la barre de recherche idéale : comment combineriez-vous les deux approches ? *(Ce principe s'appelle la recherche hybride.)*

---

## Partie 5 : sens, filtres et agrégation dans un pipeline (15 min)

Le client veut : « calme avec balcon, près d'un parc, **à moins de 150 €**, dans le **11e arrondissement** » (`Popincourt` dans les données).

Deux façons de filtrer :
- **pré-filtrage** : le filtre est donné **à** `$vectorSearch`, qui ne cherche que parmi les annonces qui le respectent ;
- **post-filtrage** : on cherche les 10 meilleures annonces de tout Paris, **puis** on applique un `$match`.

🔮 **Prédiction** : avec `limit: 10`, combien de résultats obtiendra-t-on avec chaque méthode ?

📋 `src/etape5_filtres.py`
```python
from lab import embed, listings, show
from recherche import recherche_vecteur

Q = "appartement calme avec balcon près d'un parc"
FILTRE = {"price": {"$lt": 150}, "neighbourhood_cleansed": "Popincourt"}

# A. Pré-filtrage : le filtre est appliqué PENDANT la recherche vectorielle
print("=== A. Pré-filtrage (filter dans $vectorSearch)")
res_a = recherche_vecteur(Q, k=10, filtre=FILTRE)
show(res_a, n_chars=80)

# B. Post-filtrage : on cherche d'abord les 10 meilleurs de tout Paris, PUIS on filtre
print("=== B. Post-filtrage ($match après $vectorSearch)")
res_b = list(listings.aggregate([
    {"$vectorSearch": {"index": "vector_index", "path": "embedding",
                       "queryVector": embed(Q), "numCandidates": 200, "limit": 10}},
    {"$match": FILTRE},
    {"$project": {"name": 1, "description": 1, "price": 1, "neighbourhood_cleansed": 1,
                  "score": {"$meta": "vectorSearchScore"}}},
]))
show(res_b, n_chars=80)
print(f"Pré-filtrage : {len(res_a)} résultats / post-filtrage : {len(res_b)} résultats\n")

# C. Sens + agrégation dans UN SEUL pipeline :
#    dans quels quartiers trouve-t-on le plus d'annonces « calmes avec balcon », et à quel prix ?
print("=== C. Les 300 annonces les plus proches, regroupées par quartier")
for r in listings.aggregate([
    {"$vectorSearch": {"index": "vector_index", "path": "embedding",
                       "queryVector": embed(Q), "numCandidates": 1500, "limit": 300}},
    {"$group": {"_id": "$neighbourhood_cleansed",
                "annonces": {"$sum": 1},
                "prix_moyen": {"$avg": "$price"},
                "score_moyen": {"$avg": {"$meta": "vectorSearchScore"}}}},
    {"$sort": {"annonces": -1}},
    {"$limit": 8},
]):
    prix = f"{r['prix_moyen']:.0f} €" if r["prix_moyen"] else "?"
    print(f"  {r['_id']:<22} {r['annonces']:>4} annonces   prix moyen {prix:>6}   score moyen {r['score_moyen']:.3f}")
```

```bash
python src/etape5_filtres.py
```

✍️ **À vous** (3 min) : dans la requête C, regroupez par type de logement (`room_type`) au lieu du quartier.

❓ **Questions**
1. Expliquez la différence de nombre de résultats entre A et B. Dans quel cas le post-filtrage peut-il renvoyer **zéro** résultat alors que des annonces correspondent ?
2. Essayez d'utiliser dans le filtre A un champ qui n'est **pas** déclaré comme `filter` dans l'index (par exemple `"accommodates": {"$gte": 4}`). Que se passe-t-il ? Pourquoi ?
3. La requête C répond à une question **analytique** (« où sont les logements calmes, et à quel prix ? ») à partir d'une recherche **par le sens**. Pourquoi serait-ce plus compliqué avec une base vectorielle séparée de la base des annonces ?
4. 43 % des annonces n'ont pas de prix. Comment `$avg` les traite-t-il ? Est-ce un biais pour votre analyse ?

---

## Partie 6 : recherche approchée contre exacte (20 min)

Par défaut, `$vectorSearch` est une recherche **approchée** (ANN, *Approximate Nearest Neighbors*) : en parcourant le graphe HNSW, elle explore `numCandidates` candidats et garde les `limit` meilleurs. Elle peut donc **rater** de vrais plus proches voisins. Avec `exact: true`, MongoDB compare la requête à **tous** les vecteurs (ENN) : résultat parfait, mais coût proportionnel au nombre de documents.

On mesure la qualité avec le **rappel@10** : parmi les 10 vrais plus proches voisins (donnés par la recherche exacte), combien la recherche approchée en retrouve-t-elle ?

🔮 **Prédiction** : remplissez la colonne « rappel prédit » avant d'exécuter.

| `numCandidates` | Rappel@10 prédit | Rappel@10 mesuré | Temps moyen (ms) |
|---|---|---|---|
| 10 | | | |
| 20 | | | |
| 50 | | | |
| 100 | | | |
| 200 | | | |
| 500 | | | |
| 1000 | | | |
| exact | 1,00 | 1,00 | |

📋 `src/etape6_rappel.py`
```python
from lab import Chrono, embed
from recherche import recherche_vecteur

REQUETES = [
    "appartement calme avec balcon", "studio lumineux sous les toits",
    "loft industriel pour un groupe d'amis", "chambre chez l'habitant pas chère",
    "vue sur la tour Eiffel", "proche des gares pour un séjour d'affaires",
    "maison avec jardin pour une famille", "cozy flat near the Marais",
    "logement accessible en fauteuil roulant", "appartement de luxe avec terrasse",
]
VECTEURS = {q: embed(q) for q in REQUETES}       # on encode une fois pour toutes
K = 10
REPETITIONS = 3


def mesure(**params):
    """Renvoie (temps moyen en ms, résultats par requête)."""
    resultats, temps = {}, []
    for q in REQUETES:
        for _ in range(REPETITIONS):
            with Chrono() as c:
                res = recherche_vecteur(vecteur=VECTEURS[q], k=K, **params)
            temps.append(c.ms)
        resultats[q] = {d["_id"] for d in res}
    return sum(temps) / len(temps), resultats


mesure(exact=True)                       # échauffement (caches)
t_exact, verite = mesure(exact=True)     # la « vérité » : les 10 vrais plus proches voisins

print(f"{'numCandidates':>14} | {'rappel@10':>9} | {'temps moyen':>11}")
print("-" * 42)
for nc in [10, 20, 50, 100, 200, 500, 1000]:
    t, res = mesure(num_candidates=nc)
    rappel = sum(len(res[q] & verite[q]) for q in REQUETES) / (K * len(REQUETES))
    print(f"{nc:>14} | {rappel:>9.2f} | {t:>8.1f} ms")
print(f"{'exact':>14} | {1:>9.2f} | {t_exact:>8.1f} ms")
```

```bash
python src/etape6_rappel.py
```

❓ **Questions**
1. Tracez (sur papier ou en Python) le rappel et le temps en fonction de `numCandidates`. Décrivez le compromis.
2. Sur 20 000 documents, la recherche exacte est-elle vraiment plus lente ? Pourquoi ?
3. Le coût de la recherche exacte est proportionnel au nombre de documents, celui de HNSW croît à peu près comme son logarithme. Estimez le rapport des temps pour **100 millions** d'annonces.
4. Pour un site de location, un rappel de 0,9 est-il acceptable ? Et pour un système qui détecte des doublons de pièces d'identité ? Justifiez.

---

## Partie 7 : la base et l'index sont-ils d'accord ? (10 min)

Rappel de la partie 3 : les documents sont stockés par `mongod`, mais l'index vectoriel est maintenu par **un autre processus**, `mongot`, qui suit les modifications **de façon asynchrone**. Deux systèmes, une même donnée : sont-ils toujours d'accord ?

🔮 **Prédiction** : on insère une annonce, puis on la cherche **immédiatement** avec son propre vecteur. `find_one` la trouve-t-il ? Et `$vectorSearch` ?

📋 `src/etape7_coherence.py`
```python
import time

from lab import embed, listings
from recherche import recherche_vecteur

# ---------- A. Cohérence à terme entre mongod (la base) et mongot (l'index) ----------
texte = "Péniche insolite amarrée sur la Seine, réveil avec les canards"
v = embed(texte)
doc_id = f"test-{int(time.time())}"
recherche_vecteur(vecteur=v, k=1, num_candidates=50)    # échauffement (la 1re requête est lente)
listings.insert_one({"_id": doc_id, "name": "Péniche test", "description": texte,
                     "embedding": v})
t0 = time.perf_counter()
print(f"Insertion de {doc_id} confirmée par MongoDB.")
print(f"find_one immédiat : {'TROUVÉ' if listings.find_one({'_id': doc_id}) else 'absent'}")

essais = 0
while True:
    essais += 1
    top = recherche_vecteur(vecteur=v, k=1, num_candidates=50)
    if top and top[0]["_id"] == doc_id:
        break
    time.sleep(0.05)
print(f"$vectorSearch le trouve après {(time.perf_counter() - t0) * 1000:.0f} ms "
      f"({essais} essais, {essais - 1} recherches sans lui)")
listings.delete_one({"_id": doc_id})

# ---------- B. Les embeddings comprennent-ils la négation ? ----------
print()
for avec, sans in [("appartement avec ascenseur", "appartement sans ascenseur"),
                   ("logement avec animaux acceptés", "logement où les animaux sont interdits")]:
    a = {d["_id"] for d in recherche_vecteur(avec, k=20)}
    b = {d["_id"] for d in recherche_vecteur(sans, k=20)}
    print(f"« {avec} » / « {sans} » : {len(a & b)}/20 résultats en commun")
```

```bash
python src/etape7_coherence.py       # lancez-le 2 ou 3 fois
```

❓ **Questions**
1. Pendant combien de temps la base et l'index ont-ils été en désaccord ? Comment s'appelle ce modèle de cohérence ?
2. Est-ce grave pour une barre de recherche ? Donnez un exemple d'application où ce délai serait inacceptable.
3. Les résultats « avec » et « sans » ascenseur se recouvrent-ils ? Pourquoi un embedding gère-t-il mal la négation ? Comment contourner le problème (pensez aux champs `filter` de la partie 5 et au champ `amenities`) ?

---

## Partie 8 : pannes et théorème CAP (30 min)

On quitte le conteneur `atlas` pour le **replica set** `rs0` : trois serveurs qui gardent chacun une **copie complète** des données. Un seul, le **primaire**, accepte les écritures ; il les transmet aux **secondaires** via son journal d'opérations (l'**oplog**). Si le primaire disparaît, les autres organisent une **élection** : il faut la **majorité** des voix (2 sur 3) pour devenir primaire.

L'outil [src/cap.py](src/cap.py) est fourni (voir annexe A.6). Il écrit et lit des « réservations ».

📋 Vérifiez l'état du cluster :
```bash
python src/cap.py status
```

### 8.1 Expérience A : arrêt propre contre crash (10 min)

Ouvrez **deux terminaux** (n'oubliez pas `cd tp-mongo && source .venv/bin/activate` dans le second).

📋 **Terminal 1** : une réservation toutes les 0,5 s, avec confirmation par la majorité.
```bash
python src/cap.py ping
```

🔮 **Prédiction** : si on **arrête proprement** le primaire, combien de temps les écritures échouent-elles ? Et si le primaire **crashe** brutalement ?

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
2. Pendant l'élection, le système a refusé de répondre plutôt que d'accepter des écritures n'importe où. A-t-il sacrifié C ou A ?
3. Pourquoi `mongo1` redevient-il primaire tout seul quand il revient ?

### 8.2 Expérience B : seul contre tous (8 min)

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
3. Retrouvez la ligne « MongoDB » du tableau du cours (slide 22) et expliquez-la avec vos propres observations.

### 8.3 Expérience C : des réservations confirmées… puis perdues (12 min)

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
Vous devez voir `50/50 écritures CONFIRMÉES` pour `w=1`, un échec `WTimeoutError` pour `w=majority`, et 50 réservations comptées.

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
2. L'écriture `w:majority` a **échoué** côté client (`WTimeoutError`). Est-elle pour autant absente de `mongo1` à ce moment-là ? Où la retrouvez-vous à l'étape 4 ? Qu'en déduisez-vous sur la signification d'un échec de write concern ?
3. Avec `w:majority`, le client aurait-il reçu « OK » pour les 50 réservations ? Aurait-il perdu des données confirmées ? Quel est le prix à payer ?
4. Vous concevez la base d'un vrai site de location. Quel *write concern* choisissez-vous pour : (a) une réservation payée ; (b) le compteur de vues d'une annonce ; (c) l'ajout d'une annonce aux favoris ? Justifiez avec CAP.
5. Pourquoi a-t-on utilisé `docker network disconnect` et pas `docker pause` pour isoler les secondaires ? *(Indice : un conteneur en pause ne lit plus ses données réseau, mais le noyau, lui, continue de les recevoir dans un tampon.)*

---

## Synthèse (dans le compte rendu)

1. En trois phrases : qu'apporte la recherche sémantique par rapport à un index texte, et qu'est-ce qu'elle ne sait pas faire ?
2. Faites un schéma de l'architecture `mongod` / `mongot` et placez-y les deux types de cohérence observés : entre la base et l'index (partie 7), entre les nœuds du replica set (partie 8).
3. « MongoDB est CP. » Nuancez cette affirmation avec les réglages `w` et `readPreference` vus dans ce TP. Le réglage `exact` / `numCandidates` de la partie 6 est aussi un compromis : a-t-il un rapport avec CAP ? Pourquoi ?
4. Ce TP utilise 20 000 annonces. Listez ce qui changerait avec 100 millions d'annonces (calcul des embeddings, mémoire de l'index, sharding, coût).

## Nettoyage

```bash
docker compose down -v      # supprime les conteneurs ET les données
```

---

# Annexe A : explication du code fourni

## A.1 `scripts/setup_vm.sh`

Le script prépare une VM Ubuntu 24.04 vierge, en 5 étapes :

1. **Paquets système** : `curl` (téléchargements), `git`, `python3-venv` (environnements Python isolés). Ubuntu 24.04 interdit d'installer des paquets Python dans le Python du système (PEP 668), d'où l'environnement virtuel.
2. **Docker Engine** depuis le dépôt officiel de Docker (le paquet `docker.io` d'Ubuntu est plus ancien et n'a pas toujours le plugin `docker compose`). La clé GPG du dépôt est ajoutée dans `/etc/apt/keyrings`. `usermod -aG docker $USER` ajoute votre utilisateur au groupe `docker` : c'est pour cela qu'il faut se reconnecter.
3. **`/etc/hosts`** : on ajoute `127.0.0.1 mongo1 mongo2 mongo3`. Pourquoi ? Les membres du replica set se connaissent sous les noms `mongo1:27021`, etc. Quand votre script Python se connecte, le serveur lui renvoie cette liste de noms. Sur la VM, ces noms doivent donc pointer vers la VM elle-même, où Docker expose les ports 27021 à 27023.
4. **`docker compose pull`** en arrière-plan (`&`), pour télécharger les images pendant l'installation Python. `wait $PULL_PID` attend sa fin.
5. **Python** : `torch` est installé depuis l'index **CPU** de PyTorch. Sans cela, pip téléchargerait la version GPU (plusieurs Go de bibliothèques NVIDIA inutiles sur une VM sans GPU). Le modèle est pré-téléchargé dans `~/.cache/huggingface`.

## A.2 `docker-compose.yml` et `scripts/start.sh`

- **`atlas`** utilise l'image `mongodb/mongodb-atlas-local:9.0`, qui contient deux processus : `mongod` (la base) et `mongot` (le moteur de recherche, basé sur Apache Lucene, qui gère les index de recherche et les index vectoriels). L'image a un *healthcheck* intégré : `start.sh` attend que Docker le déclare `healthy`. Il tourne en **replica set à un seul nœud**, car `mongot` suit les modifications via l'oplog, qui n'existe qu'en replica set. D'où le `directConnection=true` dans l'URI : on parle à ce nœud directement.
- **`mongo1`, `mongo2`, `mongo3`** utilisent l'image `mongo:8.0`, avec :
  - `--replSet rs0` : ce nœud fait partie du replica set `rs0` ;
  - `--bind_ip_all` : accepte les connexions de toutes les interfaces (nécessaire en conteneur) ;
  - `--port 2702x` : chaque nœud écoute sur un port **différent**, pour que le même couple nom:port fonctionne à l'intérieur du réseau Docker et depuis la VM ;
  - `--wiredTigerCacheSizeGB 0.25` : limite le cache mémoire (par défaut, chaque nœud prendrait la moitié de la RAM).
- Les **volumes** nommés conservent les données entre deux redémarrages. `docker compose down -v` les supprime.
- **`start.sh`** lance les conteneurs, attend `atlas`, puis exécute `rs.initiate(...)` dans `mongo1` avec `mongosh`. La priorité 2 de `mongo1` fait de lui le primaire préféré : le TP est ainsi reproductible. Le `try/catch` rend le script relançable sans erreur.

## A.3 `src/prepare_data.py`

1. **Téléchargement** du fichier `listings.csv.gz` d'Inside Airbnb (≈ 40 Mo, environ 77 000 annonces) s'il n'est pas déjà dans `data/`.
2. **Sélection** : on garde les annonces dont la description fait au moins 80 caractères, puis on en tire 20 000 au hasard avec une graine fixe (`random_state=42`) : tout le monde a les mêmes données.
3. **Nettoyage**, dans `to_document` :
   - `clean_html` retire les balises HTML (`<br />`, `<b>`) des descriptions ;
   - `parse_price` transforme `"$1,234.00"` en nombre `1234.0` (sinon impossible de filtrer `price < 150`) ;
   - `amenities` passe d'une chaîne à un vrai tableau (`json.loads`) ;
   - latitude et longitude deviennent un point GeoJSON `location` (utilisable avec un index `2dsphere`) ;
   - un champ n'est ajouté **que s'il a une valeur** : pas de `null`, le champ est absent.
4. **Chargement** : `drop()` vide la collection (le script est relançable), puis `insert_many` insère tout en une fois. L'`_id` est l'identifiant Airbnb.

## A.4 `src/embed_listings.py`

**Mode par défaut (import)** : lit `data/embeddings.npz`, un fichier NumPy qui contient deux tableaux, `ids` (les `_id` des annonces) et `vectors` (20 000 × 384 nombres en `float32`). Pour chaque annonce présente dans la base, il ajoute le vecteur avec un `$set`, par lots de 1 000 opérations. Ce fichier a été produit par le mode calcul ci-dessous ; comme `prepare_data.py` tire toujours les mêmes 20 000 annonces (graine fixe), les identifiants correspondent.

**Mode `--calculer`** :
- Charge le modèle `paraphrase-multilingual-MiniLM-L12-v2` : un modèle de la famille *Sentence Transformers*, multilingue (50+ langues), qui produit des vecteurs de **384 dimensions**. Il lit au plus 128 *tokens* (≈ 100 mots) : la fin des longues descriptions est ignorée.
- Ne traite que les documents **sans** champ `embedding` : on peut l'interrompre et le relancer.
- Encode par lots de 128 textes (`titre. description`) avec `normalize_embeddings=True` : chaque vecteur est ramené à une longueur de 1, ce qui rend la similarité cosinus équivalente à un simple produit scalaire.
- Écrit les vecteurs avec `bulk_write` et des `UpdateOne(... {"$set": {"embedding": ...}})` : **un aller-retour réseau par lot** au lieu d'un par document. On ajoute un champ à des documents existants sans toucher au reste : c'est la souplesse du modèle document.
- À la fin, enregistre tous les vecteurs dans `data/embeddings.npz` si ce fichier n'existe pas encore.

## A.5 `src/lab.py`

- `listings` : la collection `airbnb.listings` du conteneur `atlas`.
- `get_model()` : charge le modèle une seule fois (variable globale `_model`), car le chargement prend quelques secondes.
- `embed(texte)` : renvoie le vecteur d'un texte sous forme de liste Python (format attendu par `queryVector`).
- `show(docs)` : affiche le rang, le score, le prix, le quartier, le titre et le début de la description.
- `Chrono` : un *context manager* qui mesure le temps du bloc `with` en millisecondes (`time.perf_counter`, horloge haute précision).

## A.6 `src/cap.py`

L'URI `mongodb://mongo1:27021,mongo2:27022,mongo3:27023/?replicaSet=rs0` donne au pilote la liste des nœuds et le nom du replica set. Le pilote découvre seul qui est primaire et **suit les élections**.

Réglages volontairement courts pour voir les pannes tout de suite :
- `serverSelectionTimeoutMS=3000` : si aucun serveur adapté (par exemple aucun primaire) n'est trouvé en 3 s, erreur `ServerSelectionTimeoutError` (30 s par défaut) ;
- `retryWrites=False` : par défaut, le pilote réessaie **une fois** une écriture échouée pendant une élection, ce qui masquerait une partie de la panne.

Les commandes :

| Commande | Ce qu'elle fait |
|---|---|
| `status` | `replSetGetStatus` : l'état (PRIMARY, SECONDARY, injoignable) de chaque nœud vu par le cluster |
| `ping` | une insertion toutes les 0,5 s avec `w:"majority", wtimeout=2000`, affiche le primaire et la latence |
| `write --w 1 --n 50 --tag X` | `n` insertions avec le *write concern* choisi : `w:1` = confirmé dès que le primaire a écrit ; `w:"majority"` = confirmé quand 2 nœuds sur 3 ont écrit |
| `count --tag X` | compte les documents d'un tag, en lisant sur le primaire s'il existe (`primaryPreferred`) |
| `read --pref P` | lit la dernière réservation avec la préférence de lecture `P` (`primary`, `secondaryPreferred`…) |

`wtimeout` : durée maximale d'attente de la confirmation par la majorité. Attention : si le délai expire, l'écriture **n'est pas annulée** sur le primaire, le client est seulement prévenu qu'elle n'est pas confirmée.

## A.7 Commandes Docker utilisées à la partie 8

| Commande | Effet | Ce que ça simule |
|---|---|---|
| `docker stop mongo1` | envoie SIGTERM : MongoDB s'arrête proprement (et passe la main s'il est primaire) | une maintenance planifiée |
| `docker kill mongo1` | envoie SIGKILL : le processus meurt instantanément | un crash, une coupure de courant |
| `docker network disconnect tp-mongo_default mongo2` | retire le conteneur du réseau : il tourne, mais plus personne ne peut le joindre | une partition réseau |
| `docker network connect tp-mongo_default mongo2` | le reconnecte | la fin de la partition |

---

# Annexe B : dépannage

| Problème | Solution |
|---|---|
| `permission denied ... docker.sock` | Vous ne vous êtes pas reconnecté après `setup_vm.sh`. Faites `exit` puis reconnectez-vous en SSH. |
| `start.sh` attend `atlas` indéfiniment | `docker logs atlas` ; vérifiez la RAM libre (`free -h`) : il faut ≈ 2 Go pour ce conteneur. |
| `ServerSelectionTimeoutError` avec `mongo1:27021` | La ligne `127.0.0.1 mongo1 mongo2 mongo3` manque dans `/etc/hosts` (`cat /etc/hosts`). |
| `ModuleNotFoundError: lab` | Lancez les scripts depuis la racine du dépôt (`python src/etape1_texte.py`), avec `.venv` activé. |
| `$vectorSearch` renvoie une liste vide | L'index n'est pas prêt (`python src/etape3_index.py`) ou les embeddings n'ont pas été importés (`python src/embed_listings.py`). |
| `Path '...' needs to be indexed as filter` à la partie 5 | Le champ du filtre n'est pas déclaré comme `filter` dans l'index (c'est la question 5.2). |
| `embed_listings.py` importe 0 embedding | Les annonces chargées ne sont pas celles du fichier précalculé : rechargez-les avec `python src/prepare_data.py` **sans** changer `N_LISTINGS`. |
| Partie 8.3 : 0 écriture perdue | Le bloc de l'étape 1 a mis plus de 10 s, ou `mongo1` n'était pas primaire au départ. Remettez tout en place (`docker network connect ...`, `docker start mongo1`), attendez `mongo1 PRIMARY`, recommencez. |
| `Error response ... is already connected` | Le conteneur est déjà sur le réseau, ignorez le message. |
| Tout réinitialiser | `docker compose down -v && bash scripts/start.sh && python src/prepare_data.py && python src/embed_listings.py` |
