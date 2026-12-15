"""CORRECTION partie 1 : les limites de la recherche par mots-clés."""
from recherche import recherche_texte
from lab import listings, show

# Un seul index texte par collection : on y met le titre et la description.
listings.create_index([("name", "text"), ("description", "text")],
                      default_language="french", name="texte_fr")

for q in ["calme", "silencieux", "quiet", "appartement silencieux près d'un parc"]:
    n = listings.count_documents({"$text": {"$search": q}})
    print(f"=== « {q} » : {n} annonces trouvées")
    show(recherche_texte(q, 3))

# Racinisation (stemming) : le pluriel est-il reconnu ?
for q in ["appartement", "appartements"]:
    print(f"« {q} » : {listings.count_documents({'$text': {'$search': q}})} annonces")
