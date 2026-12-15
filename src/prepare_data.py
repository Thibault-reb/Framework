"""Télécharge les annonces Inside Airbnb de Paris, les nettoie et les charge
dans MongoDB (conteneur "atlas"), SANS les embeddings.

Usage :  python src/prepare_data.py
Variables d'environnement facultatives :
  AIRBNB_URL   URL du fichier listings.csv.gz (par défaut : version figée ci-dessous)
  N_LISTINGS   nombre d'annonces à garder (par défaut 20000)
"""
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import pandas as pd
from pymongo import MongoClient

# Version figée des données (Inside Airbnb, Paris, relevé du 16/09/2026).
# Inside Airbnb ne garde en ligne que le dernier relevé : l'enseignant doit
# conserver une copie de ce fichier (data/listings.csv.gz) pour les années suivantes.
DEFAULT_URL = ("https://data.insideairbnb.com/france/ile-de-france/paris/"
               "2026-09-16/data/listings.csv.gz")
DATA_URL = os.environ.get("AIRBNB_URL", DEFAULT_URL)
LOCAL_FILE = Path("data/listings.csv.gz")
N_LISTINGS = int(os.environ.get("N_LISTINGS", "20000"))
ATLAS_URI = "mongodb://localhost:27017/?directConnection=true"

COLUMNS = ["id", "listing_url", "name", "description", "neighbourhood_cleansed",
           "latitude", "longitude", "room_type", "property_type", "accommodates",
           "price", "amenities", "review_scores_rating", "number_of_reviews"]


def download():
    if LOCAL_FILE.exists():
        print(f"Fichier déjà présent : {LOCAL_FILE}")
        return
    LOCAL_FILE.parent.mkdir(exist_ok=True)
    print(f"Téléchargement de {DATA_URL} ...")
    req = urllib.request.Request(DATA_URL, headers={"User-Agent": "Mozilla/5.0 (TP INSA)"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r, open(LOCAL_FILE, "wb") as f:
            f.write(r.read())
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Échec du téléchargement ({e}).\n"
                 "Copiez le fichier listings.csv.gz fourni par l'enseignant dans data/, "
                 "ou indiquez une autre URL avec AIRBNB_URL=...")
    print(f"  {LOCAL_FILE.stat().st_size / 1e6:.1f} Mo")


def clean_html(text):
    text = re.sub(r"<br\s*/?>", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_price(value):
    if pd.isna(value):
        return None
    try:
        return float(str(value).replace("$", "").replace(",", ""))
    except ValueError:
        return None


def to_document(row):
    doc = {"_id": int(row["id"])}
    for col in ["listing_url", "name", "neighbourhood_cleansed", "room_type", "property_type"]:
        if col in row and pd.notna(row[col]):
            doc[col] = str(row[col])
    doc["description"] = clean_html(str(row["description"]))
    price = parse_price(row.get("price"))
    if price is not None:
        doc["price"] = price
    for col, cast in [("accommodates", int), ("number_of_reviews", int),
                      ("review_scores_rating", float)]:
        if col in row and pd.notna(row[col]):
            doc[col] = cast(row[col])
    if pd.notna(row.get("amenities")):
        try:
            doc["amenities"] = json.loads(row["amenities"])
        except (ValueError, TypeError):
            pass
    if pd.notna(row.get("latitude")) and pd.notna(row.get("longitude")):
        doc["location"] = {"type": "Point",
                           "coordinates": [float(row["longitude"]), float(row["latitude"])]}
    return doc


def main():
    download()
    df = pd.read_csv(LOCAL_FILE, low_memory=False)
    print(f"{len(df)} annonces dans le fichier")
    df = df[[c for c in COLUMNS if c in df.columns]]
    df = df[df["description"].notna() & (df["description"].str.len() >= 80)]
    n = min(N_LISTINGS, len(df))
    df = df.sample(n=n, random_state=42)
    docs = [to_document(row) for row in df.to_dict("records")]

    coll = MongoClient(ATLAS_URI)["airbnb"]["listings"]
    coll.drop()
    coll.insert_many(docs)
    print(f"{coll.count_documents({})} annonces chargées dans airbnb.listings")
    print("Exemple :", {k: v for k, v in coll.find_one().items() if k != "description"})


if __name__ == "__main__":
    main()
