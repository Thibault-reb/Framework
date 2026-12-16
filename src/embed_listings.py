"""Ajoute à chaque annonce son embedding (vecteur de 384 nombres) dans le champ "embedding".

Les vecteurs sont fournis, précalculés, dans data/embeddings.npz : les calculer
demanderait un modèle d'IA et 20 à 40 min de processeur (voir l'annexe A.4).

Usage :  python src/embed_listings.py
"""
import sys
from pathlib import Path

import numpy as np
from pymongo import MongoClient, UpdateOne

ATLAS_URI = "mongodb://localhost:27017/?directConnection=true"
EXPORT = Path(__file__).resolve().parent.parent / "data" / "embeddings.npz"


def main():
    if not EXPORT.exists():
        sys.exit(f"Fichier introuvable : {EXPORT}\n"
                 "Il doit être dans le dépôt : faites « git pull », ou demandez-le à l'enseignant.")
    coll = MongoClient(ATLAS_URI)["airbnb"]["listings"]
    data = np.load(EXPORT)
    existants = set(coll.distinct("_id"))
    ops = [UpdateOne({"_id": int(i)}, {"$set": {"embedding": v.tolist()}})
           for i, v in zip(data["ids"], data["vectors"]) if int(i) in existants]
    for k in range(0, len(ops), 1000):           # par lots de 1 000 : un aller-retour par lot
        coll.bulk_write(ops[k:k + 1000])
    print(f"{len(ops)} embeddings importés depuis data/embeddings.npz")
    print(f"{coll.count_documents({'embedding': {'$exists': False}})} annonces sans embedding")


if __name__ == "__main__":
    main()
