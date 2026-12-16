"""Connexion à MongoDB et outils communs (fourni, à ne pas modifier).

  from base import listings, vecteur_requete, CHAMPS

  python app/base.py      -> liste les requêtes « par le sens » dont le vecteur est fourni
"""
import json
from pathlib import Path

from pymongo import MongoClient

ATLAS_URI = "mongodb://localhost:27017/?directConnection=true"
REQUETES_JSON = Path(__file__).resolve().parent.parent / "data" / "requetes.json"

client = MongoClient(ATLAS_URI)
db = client["airbnb"]
listings = db["listings"]

# Les champs renvoyés au front : surtout PAS "embedding" (4,8 Ko par annonce, inutile à l'affichage)
CHAMPS = {"name": 1, "description": 1, "price": 1, "neighbourhood_cleansed": 1, "room_type": 1,
          "accommodates": 1, "review_scores_rating": 1, "number_of_reviews": 1,
          "location": 1, "listing_url": 1}

_vecteurs = None


def requetes_disponibles():
    """Les requêtes dont le vecteur est fourni (data/requetes.json)."""
    global _vecteurs
    if _vecteurs is None:
        _vecteurs = json.loads(REQUETES_JSON.read_text(encoding="utf-8"))["requetes"]
    return _vecteurs


def vecteur_requete(texte):
    """Renvoie le vecteur (384 nombres) d'une requête du TP.

    Calculer un vecteur demande un modèle d'IA de 470 Mo : pour ce TP, ceux des
    requêtes sont précalculés avec le même modèle que les annonces.
    """
    try:
        return requetes_disponibles()[texte]
    except KeyError:
        raise KeyError(f"Pas de vecteur fourni pour « {texte} ». "
                       "Requêtes disponibles : python app/base.py") from None


if __name__ == "__main__":
    print("Requêtes dont le vecteur est fourni (copiez-les exactement) :")
    for q in requetes_disponibles():
        print(f"  {q}")
