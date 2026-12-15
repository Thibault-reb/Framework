"""Outils communs du TP (fournis, à ne pas modifier).

  from lab import listings, embed, show, Chrono
"""
import time

from pymongo import MongoClient

ATLAS_URI = "mongodb://localhost:27017/?directConnection=true"
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

client = MongoClient(ATLAS_URI)
db = client["airbnb"]
listings = db["listings"]

_model = None


def get_model():
    """Charge le modèle d'embeddings une seule fois (environ 5 s)."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def embed(text):
    """Transforme un texte en vecteur de 384 nombres (liste Python)."""
    return get_model().encode(text, normalize_embeddings=True).tolist()


def show(docs, n_chars=110):
    """Affiche joliment une liste d'annonces (avec leur score s'il existe)."""
    docs = list(docs)
    if not docs:
        print("   (aucun résultat)")
    for i, d in enumerate(docs, 1):
        score = d.get("score")
        s = f"{score:.3f}" if isinstance(score, (int, float)) else "  -  "
        price = d.get("price")
        p = f"{price:>6.0f} €" if price is not None else "     ? €"
        quartier = d.get("neighbourhood_cleansed", "?")
        print(f"{i:>2}. [{s}] {p} | {quartier[:20]:<20} | {d.get('name', '')[:55]}")
        print(f"      {d.get('description', '')[:n_chars]}...")
    print()


class Chrono:
    """Mesure une durée en millisecondes :
        with Chrono() as c:
            ...
        print(c.ms)
    """

    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = (time.perf_counter() - self.t0) * 1000
