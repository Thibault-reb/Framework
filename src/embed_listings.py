"""Ajoute à chaque annonce son embedding (vecteur de 384 nombres) dans le champ "embedding".

Deux modes :
  python src/embed_listings.py            -> IMPORTE les vecteurs précalculés de
                                             data/embeddings.npz (quelques secondes)
  python src/embed_listings.py --calculer -> les CALCULE avec le modèle (20 à 40 min
                                             pour 20 000 annonces sur un processeur)

En mode calcul, lancez-le en arrière-plan :
  nohup python src/embed_listings.py --calculer > embed.log 2>&1 &
Il est relançable : seules les annonces sans embedding sont traitées. À la fin, il
enregistre data/embeddings.npz s'il n'existe pas encore.
"""
import sys
import time
from pathlib import Path

import numpy as np
from pymongo import MongoClient, UpdateOne

ATLAS_URI = "mongodb://localhost:27017/?directConnection=true"
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EXPORT = Path("data/embeddings.npz")
BATCH = 128


def texte_annonce(doc):
    """Le texte encodé : titre + description."""
    return f"{doc.get('name', '')}. {doc.get('description', '')}"


def importer(coll):
    data = np.load(EXPORT)
    existants = set(coll.distinct("_id"))
    ops = [UpdateOne({"_id": int(i)}, {"$set": {"embedding": v.tolist()}})
           for i, v in zip(data["ids"], data["vectors"]) if int(i) in existants]
    for k in range(0, len(ops), 1000):
        coll.bulk_write(ops[k:k + 1000])
    print(f"{len(ops)} embeddings importés depuis {EXPORT}")
    print(f"{coll.count_documents({'embedding': {'$exists': False}})} annonces sans embedding")
    print("TERMINÉ")


def calculer(coll):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL_NAME)
    todo = list(coll.find({"embedding": {"$exists": False}}, {"name": 1, "description": 1}))
    total = len(todo)
    print(f"{total} annonces à encoder (modèle {MODEL_NAME})", flush=True)
    start = time.time()
    for i in range(0, total, BATCH):
        batch = todo[i:i + BATCH]
        vectors = model.encode([texte_annonce(d) for d in batch], normalize_embeddings=True)
        coll.bulk_write([UpdateOne({"_id": d["_id"]}, {"$set": {"embedding": v.tolist()}})
                         for d, v in zip(batch, vectors)])
        done = i + len(batch)
        rate = done / (time.time() - start)
        print(f"{done:>6}/{total}  ({rate:5.0f} annonces/s, reste ~{(total - done) / rate / 60:4.1f} min)",
              flush=True)
    print(f"Calcul terminé en {(time.time() - start) / 60:.1f} min", flush=True)
    if not EXPORT.exists():
        docs = list(coll.find({"embedding": {"$exists": True}}, {"embedding": 1}))
        np.savez_compressed(EXPORT, ids=np.array([d["_id"] for d in docs], dtype=np.int64),
                            vectors=np.array([d["embedding"] for d in docs], dtype=np.float32))
        print(f"Vecteurs enregistrés dans {EXPORT}")
    print("TERMINÉ", flush=True)


def main():
    coll = MongoClient(ATLAS_URI)["airbnb"]["listings"]
    if "--calculer" in sys.argv or not EXPORT.exists():
        calculer(coll)
    else:
        importer(coll)


if __name__ == "__main__":
    main()
