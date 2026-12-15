"""Outil de la partie 8 (CAP) : écrit et lit des réservations dans le replica set rs0.

  python src/cap.py status                          état des 3 nœuds
  python src/cap.py ping                            une écriture toutes les 0,5 s (Ctrl+C pour arrêter)
  python src/cap.py write --w 1 --n 50 --tag essai   écrit 50 réservations avec writeConcern w:1
  python src/cap.py write --w majority --n 1 --tag essai --wtimeout 3000
  python src/cap.py count --tag essai                compte les réservations d'un tag
  python src/cap.py read --pref secondaryPreferred   lit une réservation (préférence de lecture)
"""
import argparse
import datetime as dt
import time

from pymongo import MongoClient, ReadPreference
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

RS_URI = "mongodb://mongo1:27021,mongo2:27022,mongo3:27023/?replicaSet=rs0"


def make_client():
    # Délais courts pour voir les pannes tout de suite (défaut : 30 s)
    return MongoClient(RS_URI, serverSelectionTimeoutMS=3000, connectTimeoutMS=2000,
                       socketTimeoutMS=5000, retryWrites=False)


def bookings(client, w=1, wtimeout=None):
    wc = WriteConcern(w=w, wtimeout=wtimeout) if wtimeout else WriteConcern(w=w)
    return client["reservations"].get_collection("bookings", write_concern=wc)


def now():
    return dt.datetime.now().strftime("%H:%M:%S.%f")[:-3]


def cmd_status(_args):
    client = make_client()
    try:
        st = client.admin.command("replSetGetStatus",
                                  read_preference=ReadPreference.PRIMARY_PREFERRED)
        for m in st["members"]:
            print(f"  {m['name']:<14} {m['stateStr']:<12} santé={'OK' if m['health'] == 1 else 'injoignable'}")
    except PyMongoError as e:
        print(f"  Impossible de joindre le replica set : {type(e).__name__}")


def cmd_ping(_args):
    client = make_client()
    coll = bookings(client, w="majority", wtimeout=2000)
    i = 0
    print("Une réservation toutes les 0,5 s avec w:majority. Ctrl+C pour arrêter.")
    while True:
        i += 1
        t0 = time.perf_counter()
        try:
            coll.insert_one({"tag": "ping", "n": i, "ts": dt.datetime.now()})
            host, port = client.primary or ("?", 0)
            print(f"{now()}  #{i:<4} OK      primaire={host}:{port}  "
                  f"({(time.perf_counter() - t0) * 1000:.0f} ms)", flush=True)
        except PyMongoError as e:
            print(f"{now()}  #{i:<4} ÉCHEC   {type(e).__name__}", flush=True)
        time.sleep(0.5)


def cmd_write(args):
    client = make_client()
    w = "majority" if args.w == "majority" else int(args.w)
    coll = bookings(client, w=w, wtimeout=args.wtimeout)
    ok = 0
    for i in range(args.n):
        try:
            coll.insert_one({"tag": args.tag, "n": i, "ts": dt.datetime.now()})
            ok += 1
        except PyMongoError as e:
            print(f"  écriture #{i} : ÉCHEC ({type(e).__name__}: {str(e)[:90]})")
    print(f"{now()}  {ok}/{args.n} écritures CONFIRMÉES par le serveur (w={args.w}, tag={args.tag})")


def cmd_count(args):
    client = make_client()
    coll = client["reservations"].get_collection(
        "bookings", read_preference=ReadPreference.PRIMARY_PREFERRED)
    try:
        print(f"{now()}  {coll.count_documents({'tag': args.tag})} réservations avec tag={args.tag}")
    except PyMongoError as e:
        print(f"  ÉCHEC : {type(e).__name__}")


PREFERENCES = {
    "primary": ReadPreference.PRIMARY,
    "primaryPreferred": ReadPreference.PRIMARY_PREFERRED,
    "secondary": ReadPreference.SECONDARY,
    "secondaryPreferred": ReadPreference.SECONDARY_PREFERRED,
    "nearest": ReadPreference.NEAREST,
}


def cmd_read(args):
    client = make_client()
    coll = client["reservations"].get_collection("bookings",
                                                 read_preference=PREFERENCES[args.pref])
    try:
        doc = coll.find_one(sort=[("ts", -1)])
        print(f"{now()}  lecture OK (pref={args.pref}) : dernière réservation tag={doc and doc['tag']} n={doc and doc['n']}")
    except PyMongoError as e:
        print(f"{now()}  lecture ÉCHEC (pref={args.pref}) : {type(e).__name__}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("ping")
    w = sub.add_parser("write")
    w.add_argument("--w", default="1")
    w.add_argument("--n", type=int, default=10)
    w.add_argument("--tag", default="essai")
    w.add_argument("--wtimeout", type=int, default=None)
    c = sub.add_parser("count")
    c.add_argument("--tag", default="essai")
    r = sub.add_parser("read")
    r.add_argument("--pref", default="primary", choices=list(PREFERENCES))
    args = p.parse_args()
    {"status": cmd_status, "ping": cmd_ping, "write": cmd_write,
     "count": cmd_count, "read": cmd_read}[args.cmd](args)


if __name__ == "__main__":
    main()
