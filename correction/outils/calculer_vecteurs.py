"""(Enseignant) Calcule les vecteurs fournis aux étudiants. Ni MongoDB ni Docker requis.

  python correction/outils/calculer_vecteurs.py              -> data/requetes.json (quelques secondes)
  python correction/outils/calculer_vecteurs.py --annonces   -> aussi data/embeddings.npz (10 à 40 min)

Prérequis :  pip install -r correction/outils/requirements-enseignant.txt
Les étudiants n'ont PAS besoin du modèle : ils n'utilisent que ces deux fichiers.
Pour ajouter une requête au TP, ajoutez-la à REQUETES, relancez, committez data/requetes.json.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "src"))
from prepare_data import COLUMNS, N_LISTINGS, to_document  # noqa: E402

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CSV = RACINE / "data" / "listings.csv.gz"
EMBEDDINGS = RACINE / "data" / "embeddings.npz"
REQUETES_JSON = RACINE / "data" / "requetes.json"

REQUETES = [
    # Partie 2.4 : la matrice de similarité (comprendre les embeddings)
    "appartement au calme, loin du bruit",
    "logement silencieux",
    "quiet flat",
    "studio en plein cœur de Pigalle, très animé",
    "recette de la tarte aux pommes",
    # Partie 2.4 : le duel
    "appartement silencieux",
    "quiet flat near a park",
    "idéal pour télétravailler",
    "logement pour une famille avec enfants",
    "Montmartre",
    # Partie 2.4 : sens + filtres
    "appartement calme avec balcon près d'un parc",
    # Partie 3.2 : cohérence à terme (le texte de la nouvelle annonce)
    "Péniche insolite amarrée sur la Seine, réveil avec les canards",
    # Suggestions de la barre de recherche (mode « sens »)
    "studio lumineux sous les toits",
    "loft industriel pour un groupe d'amis",
    "chambre chez l'habitant pas chère",
    "vue sur la tour Eiffel",
    "proche des gares pour un séjour d'affaires",
    "maison avec jardin",
    "cozy flat near the Marais",
    "logement accessible en fauteuil roulant",
    "appartement de luxe avec terrasse",
    "appartement avec ascenseur",
    "appartement sans ascenseur",
    "Gare du Nord",
    "rooftop",
    "logement avec animaux acceptés",
    "logement où les animaux sont interdits",
]


def texte_annonce(doc):
    """Le texte encodé pour une annonce : titre + description."""
    return f"{doc.get('name', '')}. {doc.get('description', '')}"


def annonces_du_tp():
    """Les mêmes 20 000 annonces que src/prepare_data.py (même filtre, même graine)."""
    df = pd.read_csv(CSV, low_memory=False)
    df = df[[c for c in COLUMNS if c in df.columns]]
    df = df[df["description"].notna() & (df["description"].str.len() >= 80)]
    df = df.sample(n=min(N_LISTINGS, len(df)), random_state=42)
    return [to_document(row) for row in df.to_dict("records")]


def main():
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(MODEL_NAME)

    vecteurs = model.encode(REQUETES, normalize_embeddings=True)
    REQUETES_JSON.write_text(json.dumps(
        {"modele": MODEL_NAME,
         "requetes": {q: [round(float(x), 6) for x in v] for q, v in zip(REQUETES, vecteurs)}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(REQUETES)} requêtes -> {REQUETES_JSON.relative_to(RACINE)}")

    if "--annonces" in sys.argv:
        docs = annonces_du_tp()
        print(f"{len(docs)} annonces à encoder...", flush=True)
        t0 = time.time()
        v = model.encode([texte_annonce(d) for d in docs], batch_size=128,
                         normalize_embeddings=True, show_progress_bar=True)
        np.savez_compressed(EMBEDDINGS, ids=np.array([d["_id"] for d in docs], dtype=np.int64),
                            vectors=np.asarray(v, dtype=np.float32))
        print(f"{EMBEDDINGS.relative_to(RACINE)} : {EMBEDDINGS.stat().st_size / 1e6:.1f} Mo "
              f"en {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
