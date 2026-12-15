# TP MongoDB : recherche sémantique sur Airbnb Paris… et ce qui se passe quand un serveur tombe

TP de 2h45 pour le cours « Frameworks et technologies pour la manipulation de données massives » (INSA Toulouse).

Les étudiants cherchent des logements Airbnb parisiens **par le sens** (« appartement calme près d'un parc ») avec la recherche vectorielle de MongoDB, la comparent à la recherche par mots-clés, mesurent le compromis vitesse / précision, puis provoquent des pannes sur un replica set pour **voir le théorème CAP en action** : élection, nœud minoritaire, écritures confirmées puis perdues.

## Démarrage rapide (VM OpenStack Ubuntu 24.04, 4 vCPU / 8 Go RAM / 30 Go disque)

```bash
git clone <URL_DU_DEPOT> tp-mongo && cd tp-mongo
bash scripts/setup_vm.sh          # ~10 min : Docker, Python, modèle, images
exit                              # puis reconnectez-vous en SSH
cd tp-mongo && bash scripts/start.sh
source .venv/bin/activate
python src/prepare_data.py
python src/embed_listings.py      # importe les vecteurs précalculés
```

Le sujet complet est dans [TP_SUJET.md](TP_SUJET.md).

## Contenu du dépôt

| Chemin | Rôle |
|---|---|
| [TP_SUJET.md](TP_SUJET.md) | Le sujet, pas à pas, avec les questions |
| [CORRECTION.md](CORRECTION.md) | Réponses aux questions et résultats de référence (réservé à l'enseignant) |
| [docker-compose.yml](docker-compose.yml) | 1 conteneur `atlas` (MongoDB + recherche) et 3 conteneurs `mongo1..3` (replica set) |
| [scripts/setup_vm.sh](scripts/setup_vm.sh) | Installation complète de la VM |
| [scripts/start.sh](scripts/start.sh) | Démarrage des conteneurs et initialisation du replica set |
| [src/prepare_data.py](src/prepare_data.py) | Téléchargement, nettoyage et chargement des annonces |
| [src/embed_listings.py](src/embed_listings.py) | Import des embeddings précalculés (ou calcul avec `--calculer`) |
| [src/lab.py](src/lab.py) | Outils communs (connexion, encodage, affichage, chrono) |
| [src/cap.py](src/cap.py) | Outil d'écriture / lecture pour les expériences de panne |
| [correction/](correction/) | Les scripts de chaque partie, complets et testés |
| `data/listings.csv.gz` | Données Inside Airbnb figées (à conserver : le site ne garde que le dernier relevé) |
| `data/embeddings.npz` | Embeddings précalculés des 20 000 annonces (le calcul prend 20 à 40 min sur CPU) |

## Données

[Inside Airbnb](https://insideairbnb.com/get-the-data/), Paris, relevé du 16 septembre 2026, licence CC BY 4.0. 20 000 annonces tirées au hasard (graine fixe) parmi celles qui ont une description.
