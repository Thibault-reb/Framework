# TP MongoDB : construire la barre de recherche d'Airbnb Paris… et survivre aux pannes

TP de 2h45 pour le cours « Frameworks et technologies pour la manipulation de données massives » (INSA Toulouse, 5e année SDBD).

Sur 20 000 annonces Airbnb parisiennes réelles, les étudiants découvrent MongoDB (modèle document, requêtes, agrégation), puis construisent le moteur d'une **barre de recherche** avec un front web : filtres et **index composés** (mesurés avec `explain`), recherche **autour d'un lieu**, **mots-clés**, recherche **par le sens** (index vectoriel), **statistiques** (`$facet`). Ils finissent par provoquer des pannes sur un replica set de 3 nœuds pour **voir le théorème CAP en action** : élection, nœud minoritaire, écritures confirmées puis perdues.

- **Sujet étudiant** : [sujet/TP_SUJET.md](sujet/TP_SUJET.md) (et [PDF](sujet/TP_SUJET.pdf))
- **Corrigé** : [correction/CORRECTION.md](correction/CORRECTION.md)

## Prérequis

- Une VM OpenStack **Ubuntu 24.04**, **4 vCPU, 8 Go de RAM, 30 Go de disque**, avec accès Internet et SSH.
- Aucun droit administrateur sur le poste : tout tourne sur la VM ; le front s'ouvre dans le navigateur du poste par un tunnel SSH.

## Déploiement (≈ 10 min, dont ≈ 5 min de téléchargement)

```bash
ssh -i key.pem -L 8000:localhost:8000 ubuntu@<IP_FLOTTANTE>
git clone <URL_DU_DEPOT> tp-mongo && cd tp-mongo
bash infra/setup_vm.sh            # Docker, Python (.venv), images Docker (≈ 3,4 Go)
exit                              # puis reconnectez-vous (groupe docker) :
ssh -i key.pem -L 8000:localhost:8000 ubuntu@<IP_FLOTTANTE>
cd tp-mongo
bash infra/start.sh               # 4 conteneurs + initialisation du replica set (≈ 1 min)
source .venv/bin/activate
python src/prepare_data.py        # 20 000 annonces dans MongoDB (≈ 20 s)
```

Vérification : `start.sh` affiche `mongo1 PRIMARY`, `mongo2 SECONDARY`, `mongo3 SECONDARY` ; `prepare_data.py` affiche `20000 annonces chargées dans airbnb.listings`. La suite est dans le sujet.

Pour voir le TP terminé (démonstration, vidéo), avec la correction :

```bash
bash correction/test_complet.sh        # rejoue tout le TP et crée les index (≈ 1 min)
python app/serveur.py --correction     # puis http://localhost:8000 sur votre poste
```

## Ressources consommées

| | Mesure |
|---|---|
| RAM | ≈ 2 Go en tout : `atlas` 1,3 à 1,6 Go, `mongo1` ≈ 0,2 Go, `mongo2` et `mongo3` ≈ 0,1 Go, Python ≈ 0,1 Go |
| CPU | < 10 % au repos ; 1 à 2 cœurs pendant la construction de l'index vectoriel (≈ 30 s) |
| Disque | images 3,4 Go, volumes ≈ 1,3 Go |
| Versions fixées | `mongodb/mongodb-atlas-local:9.0`, `mongo:8.0`, Python : [requirements.txt](requirements.txt) |

## Contenu du dépôt

| Chemin | Rôle |
|---|---|
| [sujet/](sujet/) | Le sujet étudiant (Markdown et PDF) |
| [correction/](correction/) | Le corrigé : réponses, code complet, sorties de référence ([sorties/](correction/sorties/)), script de test complet, outils de l'enseignant |
| [infra/](infra/) | `docker-compose.yml` (1 conteneur `atlas` = `mongod` + `mongot` ; 3 conteneurs `mongo1..3` en replica set), `setup_vm.sh`, `start.sh` |
| [src/](src/) | Scripts fournis : chargement des données, import des vecteurs, index vectoriel, similarité, outil de pannes `cap.py` |
| [app/](app/) | Le front et son serveur (fournis), **`recherche.py` à compléter par les étudiants**, `verifier.py` (tests), expériences |
| [data/](data/) | Les données (voir ci-dessous) |

## Données

| Fichier | Contenu | Source |
|---|---|---|
| `data/listings.csv.gz` (40 Mo) | Annonces Airbnb de Paris, relevé du 16/09/2026 (77 149 annonces) | [Inside Airbnb](https://insideairbnb.com/get-the-data/), licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `data/embeddings.npz` (28,6 Mo) | Un vecteur de 384 nombres par annonce de l'échantillon | Calculé avec [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) par `correction/outils/calculer_vecteurs.py` |
| `data/requetes.json` | Les vecteurs des 27 requêtes du TP | Idem |

Inside Airbnb ne garde en ligne que le dernier relevé : le fichier est conservé dans le dépôt pour que le TP reste reproductible. Les vecteurs sont précalculés pour que les VM n'aient besoin d'aucun modèle d'IA (ni `torch`, ni téléchargement depuis Hugging Face).
