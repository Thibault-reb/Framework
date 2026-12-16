// CORRECTION partie 1 : découvrir MongoDB.
// docker exec atlas mongosh airbnb --quiet --eval "$(cat correction/partie1.js)"
const L = db.listings;

print("--- 1.2");
print("annonces                         :", L.countDocuments({}));

print("--- 1.3");
print("Popincourt                       :", L.countDocuments({neighbourhood_cleansed: "Popincourt"}));
print("< 100 € et >= 4 voyageurs        :", L.countDocuments({price: {$lt: 100}, accommodates: {$gte: 4}}));
print("chambre privée ou partagée       :", L.countDocuments({room_type: {$in: ["Private room", "Shared room"]}}));
printjson(L.find({price: {$exists: true}}, {_id: 0, name: 1, price: 1}).sort({price: -1}).limit(3).toArray());
print("sans prix ($exists: false)       :", L.countDocuments({price: {$exists: false}}));
print("prix null                        :", L.countDocuments({price: null}));
print("Wifi                             :", L.countDocuments({amenities: "Wifi"}));
print("Wifi ET ascenseur ($all)         :", L.countDocuments({amenities: {$all: ["Wifi", "Elevator"]}}));
print("Wifi OU ascenseur ($in)          :", L.countDocuments({amenities: {$in: ["Wifi", "Elevator"]}}));
print("tableau exact [Wifi, Elevator]   :", L.countDocuments({amenities: ["Wifi", "Elevator"]}));
// À vous (1.3)
print("À vous : demande du client       :", L.countDocuments({room_type: "Entire home/apt",
      accommodates: {$gte: 4}, amenities: "Washer", price: {$lte: 150}}));

print("--- 1.4");
printjson(L.updateOne({_id: 11235220}, {$set: {price: 180}, $inc: {vues: 1},
                       $push: {avis: {auteur: "Léa", note: 5, texte: "Superbe vue !"}}}));
printjson(L.findOne({_id: 11235220}, {name: 1, price: 1, vues: 1, avis: 1}));
L.updateOne({_id: 11235220}, {$unset: {price: "", vues: "", avis: ""}});

print("--- 1.5");
printjson(L.aggregate([
  {$match: {room_type: "Entire home/apt", price: {$exists: true}}},
  {$group: {_id: "$neighbourhood_cleansed", annonces: {$sum: 1}, prix_moyen: {$avg: "$price"},
            prix_median: {$median: {input: "$price", method: "approximate"}}}},
  {$sort: {prix_median: -1}},
  {$limit: 5},
]).toArray());

print("--- 2.2 Q1 (coordonnées dans le bon ordre, puis inversées)");
print(L.countDocuments({location: {$geoWithin: {$centerSphere: [[2.2945, 48.8584], 0.5 / 6378.1]}}}),
      L.countDocuments({location: {$geoWithin: {$centerSphere: [[48.8584, 2.2945], 0.5 / 6378.1]}}}));
print("--- 2.3 (index texte requis)");
["calme", "silencieux", "quiet", "appartement", "appartements"]
  .forEach(m => print(`« ${m} » :`, L.countDocuments({$text: {$search: m}})));
