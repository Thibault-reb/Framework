# Rapport de test du TP (16/12/2026)

Déroulé complet du sujet (`TP_SUJET.md` au commit `f1eaa89`), en copiant les blocs de code du sujet comme le ferait un étudiant.

**Environnement** : Docker Desktop 29.6 sous Windows (16 cœurs, 16 Go). Le client Python tourne dans un conteneur Linux `python:3.12-slim` **limité à 4 CPU** (comme la VM), qui partage le réseau du conteneur `atlas` : `localhost:27017` et `mongo1:27021` s'y résolvent comme sur la VM. Les conteneurs MongoDB, eux, n'étaient pas limités : les temps côté serveur (index, requêtes) seront un peu plus longs sur la VM.

`setup_vm.sh` n'a pas été testé (pas de VM Ubuntu sous la main) ; tout le reste l'a été.

## Verdict par partie

| Partie | Fonctionne ? | Écart avec le sujet ou la correction |
|---|---|---|
| 0 | ✅ | Images : 2,1 Go + 1,3 Go, `pull` en 2 min 45. `start.sh` en 44 s. Import des embeddings en 6 s. |
| 1 | ✅ | Chiffres identiques à la correction. |
| 2 | ✅ | Placeholder à remplir (mesures ci-dessous). |
| 3 | ✅ | Index prêt en 9 s ici (40 s dans la correction). |
| 4 | ⚠️ | **« Montmartre » ne montre pas la victoire des mots-clés** (vecteur 5/5). |
| 5 | ✅ | Post-filtrage : **0** résultat (1 dans la correction) ; classement par quartier différent. |
| 6 | ⚠️ | Courbe de rappel très nette, mais **quasiment aucun écart de temps** entre approché et exact. |
| 7 | ⚠️ | Cohérence à terme bien visible. **La démo de négation « ascenseur » ne marche pas.** |
| 8A | ⚠️ | Panne après `kill` : ≈ 7 s (≈ 20 s dans la correction). `docker stop` finit en SIGKILL. |
| 8B | ✅ | Conforme. |
| 8C | ✅ | 50 écritures perdues, 51 documents dans le rollback. Marge de temps serrée (voir plus bas). |

## Mesures pour compléter `CORRECTION.md`

### Partie 0
- `countDocuments({price: {$exists: false}})` = **8 688** ✅

### Partie 2 (`⟨MESURES_PARTIE_2⟩`)

```
            0      1      2      3      4
   0     1.00   0.78   0.57   0.47   0.10
   1     0.78   1.00   0.67   0.32   0.09
   2     0.57   0.67   1.00   0.21   0.13
   3     0.47   0.32   0.21   1.00   0.19
   4     0.10   0.09   0.13   0.19   1.00
```
Classement : A (0,78) > B (0,57) > C (0,47) > D (0,10).
- La paire **C** (« au calme » / « très animé ») obtient **0,47** alors que les sens sont opposés : le vecteur capte d'abord le **sujet** (un logement et son ambiance). C'est une bonne transition vers la négation de la partie 7.
- B (français / anglais) = 0,57 : le multilingue marche, mais moins bien qu'une paraphrase dans la même langue.
- Débit : **17 annonces/s** sur 4 CPU, soit 20 000 annonces en **20 min**, 80 000 en 80 min, 10 M en environ **7 jours**. Mesure confirmée par un vrai calcul complet, à environ 14 annonces/s.

### Partie 3
- Document moyen **6,1 Ko, dont 4,8 Ko de vecteur** ✅. Index `PENDING → BUILDING → READY` en 9 s (16 cœurs).

### Partie 4 (`⟨MESURES_PARTIE_4⟩`)

Pertinents sur 5, notés à la lecture :

| Requête | `$text` | vecteur | Remarque |
|---|---|---|---|
| appartement silencieux | 1 | 5 | `$text` ne remonte que le mot « appartement » (écrit à la française dans des textes anglais), sans rapport avec le calme |
| quiet flat near a park | 1–2 | 2–3 | Pas de victoire nette : les deux trouvent « quiet » mais rarement « park » |
| idéal pour télétravailler | 0 | 2–3 | `$text` ne trouve que le mot « idéal ». Le vecteur remonte « Wifi Excellent », « FAST WIFI »… **et « ⚠️ No Wi-Fi »** (négation ratée, à exploiter !) |
| famille avec enfants | 2 | 5 | `$text` tombe dans le piège du quartier « **Enfants Rouges** » : exemple parfait |
| Montmartre | 4 | 5 | Le vecteur gagne aussi : le modèle connaît très bien Montmartre |

**Requêtes où les mots-clés gagnent vraiment** (nombre de résultats sur 5 qui contiennent le mot) :

| Requête | `$text` | vecteur |
|---|---|---|
| Nespresso | 5 | 1 |
| PS5 | 4 | 0 |
| Dyson | 5 | 0 |
| Bichat (nom de rue) | 5 | 0 |
| Netflix, sauna, Pigalle, piano | 5 | 4–5 (le modèle les connaît) |

→ Remplacer « Montmartre » par **« Nespresso »** ou **« rue Bichat »**, ou les ajouter, et reformuler la question 4.2 (marque ou nom de rue peu connus, plutôt que « nom propre » en général).

### Partie 5
- Pré-filtrage **10** résultats, post-filtrage **0** (et non 1). Stable d'une exécution à l'autre.
- Requête C : Ménilmontant 46 · Buttes-Chaumont 42 · Buttes-Montmartre 40 · Popincourt 35 · Vaugirard 27 · Passy 19 · Gobelins 19 · Observatoire 18. Après reconstruction de l'index, les comptes bougent de ±1 (HNSW n'est pas déterministe) : la correction doit le dire.
- Q2 : l'erreur est bien `Path 'accommodates' needs to be indexed as filter` ✅

### Partie 6 (`⟨MESURES_PARTIE_6⟩`)

```
 numCandidates | rappel@10 | temps moyen
            10 |      0.70 |      9.0 ms
            20 |      0.82 |      9.1 ms
            50 |      0.85 |      8.4 ms
           100 |      0.89 |      8.3 ms
           200 |      0.93 |      8.7 ms
           500 |      0.95 |      9.5 ms
          1000 |      0.97 |     10.3 ms
         exact |      1.00 |     12.0 ms
```
Le rappel est très lisible. Le **temps est quasiment plat** : sur 20 000 vecteurs, le coût fixe (aller-retour réseau, pipeline) domine. Les étudiants risquent de conclure « il n'y a pas de compromis ». Il faut le dire dans le sujet, ou faire calculer le coût théorique (question 6.3) comme vraie réponse.

### Partie 7
- `find_one` immédiat : trouvé. `$vectorSearch` le trouve après **244 à 771 ms** (5 à 14 essais) sur 3 exécutions.
- Négation, avec la métrique du script : **6/20** en commun pour les deux paires (et non 11–14 et 7–9). Peu convaincant.
- Mesure plus parlante, via `amenities` :
  - « avec ascenseur » : 9/20 ont un ascenseur ; « **sans** ascenseur » : **0/20**. **Le modèle gère donc cette négation**, car les annonces écrivent elles-mêmes « no elevator ».
  - « animaux acceptés » : 6/20 acceptent les animaux ; « animaux **interdits** » : **4/20** les acceptent, alors que la moyenne parisienne est de 13 %. Là, l'échec est réel.
- → La partie 7B affirme quelque chose que l'exemple « ascenseur » contredit. Il faut la reformuler : la négation est **peu fiable**, et la vérification doit se faire avec les `amenities`. Garder l'exemple animaux, et ajouter le « No Wi-Fi » de la partie 4.

### Partie 8A
- `docker stop mongo1` : **0 échec**, le primaire passe à `mongo2` en moins d'une seconde ✅
  - Mais `docker stop` met **11 s** : mongod prévoit jusqu'à 15 s pour s'arrêter (`waitTimeMillis: 15000` dans les logs), Docker le tue au bout de 10 s. **L'arrêt « propre » finit par un SIGKILL.** → ajouter `stop_grace_period: 30s` aux services `mongoN` du compose.
  - `cap.py status` lancé 4 s après affiche encore `mongo1 SECONDARY santé=OK` : les autres nœuds ne l'ont pas encore déclaré mort, puisqu'un nœud n'est marqué down qu'après 10 s sans heartbeat. Ça va surprendre : dire d'attendre environ 10 s, ou l'expliquer.
- `docker kill mongo1` : 2 écritures en échec, **≈ 7 s sans écriture** (premier échec 3,5 s après le kill, première réussite 10,8 s après). Nouveau primaire : `mongo3`.
- Retour de `mongo1` comme primaire : 12 à 13 s.

### Partie 8B ✅
`mongo1` SECONDARY, écritures et lecture `primary` en `ServerSelectionTimeoutError`, lecture `secondaryPreferred` OK. Retour à la normale en 12 s.

### Partie 8C ✅

| Moment | Observé |
|---|---|
| Étape 1 | 50/50 `w:1` confirmées, `w:majority` en `WTimeoutError`, count = 50 |
| Étape 2 | `mongo3` PRIMARY, `perdu` = 0, `majo` = 0 |
| Étape 3 | `mongo1` PRIMARY, `perdu` = 0 |
| Étape 4 | `removed.….bson` : **51 documents** |

**Chronométrage du bloc de l'étape 1** : partition en place à +1,5 s, 50 écritures `w:1` finies à +5,1 s, écriture `w:majority` finie à **+9,8 s**, juste sous les 10 s. Sur une VM plus lente, `mongo1` peut perdre son rôle de primaire avant l'écriture `majority` : on aurait `NotWritablePrimary` au lieu de `WTimeoutError`, et seulement 50 documents dans le rollback, ce qui casse la question 8.3.2. → Passer à **`--wtimeout 1500`** pour garder de la marge.

Remarque sur le scénario : avec deux `network disconnect`, `mongo2` et `mongo3` sont aussi **coupés l'un de l'autre**. Ce n'est pas une partition « 1 contre 2 » : aucun primaire ne peut être élu pendant la coupure, l'élection n'a lieu qu'à la reconnexion. Il faut l'expliquer dans le sujet ou dans la correction (Q8.3.1).

## Autres problèmes trouvés

1. **Le `drop()` de `prepare_data.py` efface aussi les index.** Il supprime l'index texte, et sans doute l'index vectoriel. La ligne « Tout réinitialiser » de l'annexe B, ainsi que le conseil donné pour « embed_listings importe 0 embedding », oublient de relancer `etape1_texte.py` et `etape3_index.py`. Résultat : `OperationFailure: text index required for $text query` à la partie 4 (constaté pendant le test).
2. RAM pendant le TP : `atlas` monte à **2,1 Go**, chaque `mongoN` à environ 230 Mo, et le modèle Python à environ 1 Go. Ça tient dans 8 Go.
3. Sortie de `sentence-transformers` : chaque script affiche une barre `Loading weights: 100%|███…`. C'est sans gravité, mais ça encombre la sortie de la partie 4 dans `less`.
4. Les ajouts en cours dans la partie 0 du sujet (conteneurs, tableau par partie) sont utiles, mais ils allongent une partie déjà la plus chargée en temps.

## Durées d'exécution (hors lecture et réflexion)

| Étape | Durée |
|---|---|
| `docker compose pull` | 2 min 45 |
| `start.sh` | 44 s |
| `prepare_data.py` + import des embeddings | 11 s + 6 s |
| Calcul des embeddings (si `npz` absent) | ≈ 20–25 min (4 CPU) |
| Parties 1 à 7 (scripts) | < 1 min chacune (partie 2 : 45 s) |
| Partie 8 (attentes comprises) | ≈ 4 min de commandes, dont 1 min 30 de `sleep` |
