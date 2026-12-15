"""CORRECTION partie 7 : la base et l'index de recherche sont-ils toujours d'accord ?"""
import time

from recherche import recherche_vecteur
from lab import embed, listings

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
