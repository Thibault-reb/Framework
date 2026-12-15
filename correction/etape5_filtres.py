"""CORRECTION partie 5 : combiner le sens, les filtres et l'agrégation."""
from recherche import recherche_vecteur
from lab import embed, listings, show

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
