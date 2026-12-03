#!/usr/bin/env python3
"""
Presidio seul contre GLiNER - Sillage AI, chantier B1 (masquage).

Rejoue EXACTEMENT les memes cas que spike_presidio.py, cette fois avec GLiNER
multilingue, et compare les deux approches entite par entite.

Pour un masquage, le RAPPEL prime : une donnee personnelle ratee fuite vers le
modele. Les detections en trop coutent de la lisibilite, pas de la
confidentialite. Les deux sont comptees separement.

Prerequis : gliner et presidio-analyzer installes, modele urchade/gliner_multi-v2.1
deja present dans le cache Hugging Face.

Usage :
    python eval/metrics/compare_presidio_gliner.py
    python eval/metrics/compare_presidio_gliner.py --seuil 0.3
    python eval/metrics/compare_presidio_gliner.py --verbose
"""

import argparse
import sys
from collections import defaultdict

try:
    from spike_presidio import CASES, LANGUE_MOTEUR, chevauche, construire_analyseur
except ImportError:
    sys.exit("spike_presidio.py doit se trouver dans le meme dossier que ce script.")

try:
    from gliner import GLiNER
except ImportError:
    sys.exit("GLiNER n'est pas installe : pip install gliner")

MODELE_GLINER = "urchade/gliner_multi-v2.1"

# GLiNER prend des libelles en langage naturel. On les relie aux types
# d'entites de Presidio pour pouvoir comparer les deux sur la meme echelle.
LIBELLES = {
    "person": "PERSON",
    "phone number": "PHONE_NUMBER",
    "email address": "EMAIL_ADDRESS",
    "location": "LOCATION",
    "username": "HANDLE",
    "bank account number": "IBAN_CODE",
}


def detections_presidio(analyseur, cas):
    moteur = LANGUE_MOTEUR[cas["lang"]]
    resultats = analyseur.analyze(text=cas["text"], language=moteur)
    return [
        {"start": r.start, "end": r.end, "type": r.entity_type, "score": r.score}
        for r in resultats
    ]


def detections_gliner(modele, cas, seuil):
    # GLiNER est multilingue : l'arabe passe directement, sans repli sur l'anglais.
    entites = modele.predict_entities(cas["text"], list(LIBELLES), threshold=seuil)
    sorties = []
    for e in entites:
        type_presidio = LIBELLES.get(e["label"])
        if type_presidio:
            sorties.append({
                "start": e["start"], "end": e["end"],
                "type": type_presidio, "score": e["score"],
            })
    return sorties


def cherche(detections, debut, fin, type_attendu):
    for d in detections:
        if chevauche(debut, fin, d["start"], d["end"]) and d["type"] == type_attendu:
            return d
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seuil", type=float, default=0.4,
                        help="seuil de confiance GLiNER (defaut 0.4 ; plus bas = plus de rappel)")
    parser.add_argument("--verbose", action="store_true",
                        help="affiche le detail des detections en trop")
    args = parser.parse_args()

    print("Chargement de Presidio et des modeles spaCy...", flush=True)
    analyseur = construire_analyseur()
    print(f"Chargement de GLiNER ({MODELE_GLINER})...", flush=True)
    modele = GLiNER.from_pretrained(MODELE_GLINER)
    print(f"Seuil GLiNER : {args.seuil}\n", flush=True)

    stats = {
        "presidio": defaultdict(lambda: {"trouve": 0, "total": 0}),
        "gliner": defaultdict(lambda: {"trouve": 0, "total": 0}),
    }
    stats_langue = {
        "presidio": defaultdict(lambda: {"trouve": 0, "total": 0}),
        "gliner": defaultdict(lambda: {"trouve": 0, "total": 0}),
    }
    extras = {"presidio": 0, "gliner": 0}
    gains, pertes = [], []

    for cas in CASES:
        dets = {
            "presidio": detections_presidio(analyseur, cas),
            "gliner": detections_gliner(modele, cas, args.seuil),
        }

        print(f"=== {cas['id']}  (langue {cas['lang']}) ===")
        print(f"    {cas['text']}")

        utilisees = {"presidio": set(), "gliner": set()}
        for extrait, type_attendu in cas["attendus"]:
            debut = cas["text"].find(extrait)
            fin = debut + len(extrait)
            ligne = {}
            for outil in ("presidio", "gliner"):
                trouve = cherche(dets[outil], debut, fin, type_attendu)
                stats[outil][type_attendu]["total"] += 1
                stats_langue[outil][cas["lang"]]["total"] += 1
                if trouve:
                    stats[outil][type_attendu]["trouve"] += 1
                    stats_langue[outil][cas["lang"]]["trouve"] += 1
                    utilisees[outil].add((trouve["start"], trouve["end"], trouve["type"]))
                ligne[outil] = trouve

            marque = lambda d: f"OK {d['score']:.2f}" if d else "RATE    "  # noqa: E731
            print(f"    {type_attendu:<16} \"{extrait[:34]:<34}\" "
                  f"| presidio {marque(ligne['presidio'])} "
                  f"| gliner {marque(ligne['gliner'])}")

            if ligne["gliner"] and not ligne["presidio"]:
                gains.append((cas["id"], cas["lang"], type_attendu, extrait))
            if ligne["presidio"] and not ligne["gliner"]:
                pertes.append((cas["id"], cas["lang"], type_attendu, extrait))

        for outil in ("presidio", "gliner"):
            for d in dets[outil]:
                if (d["start"], d["end"], d["type"]) not in utilisees[outil]:
                    extras[outil] += 1
                    if args.verbose:
                        print(f"    [EXTRA {outil}] {d['type']:<16} "
                              f"\"{cas['text'][d['start']:d['end']]}\" ({d['score']:.2f})")
        print()

    largeur = 70
    print("=" * largeur)
    print("RAPPEL PAR TYPE D'ENTITE")
    print("=" * largeur)
    print(f"  {'Type':<18} {'Presidio':>12} {'GLiNER':>12}")
    types = sorted(set(stats["presidio"]) | set(stats["gliner"]))
    for type_entite in types:
        p, g = stats["presidio"][type_entite], stats["gliner"][type_entite]
        pp = 100 * p["trouve"] / p["total"] if p["total"] else 0
        gg = 100 * g["trouve"] / g["total"] if g["total"] else 0
        print(f"  {type_entite:<18} {p['trouve']}/{p['total']} {pp:5.1f} %"
              f"   {g['trouve']}/{g['total']} {gg:5.1f} %")

    print()
    print("RAPPEL PAR LANGUE")
    print("=" * largeur)
    print(f"  {'Langue':<18} {'Presidio':>12} {'GLiNER':>12}")
    for langue in sorted(set(stats_langue["presidio"]) | set(stats_langue["gliner"])):
        p, g = stats_langue["presidio"][langue], stats_langue["gliner"][langue]
        pp = 100 * p["trouve"] / p["total"] if p["total"] else 0
        gg = 100 * g["trouve"] / g["total"] if g["total"] else 0
        print(f"  {langue:<18} {p['trouve']}/{p['total']} {pp:5.1f} %"
              f"   {g['trouve']}/{g['total']} {gg:5.1f} %")

    print()
    print("=" * largeur)
    print("CE QUE GLINER RATTRAPE")
    print("=" * largeur)
    if gains:
        for cas_id, langue, type_entite, extrait in gains:
            print(f"  + {cas_id} ({langue}) {type_entite} : \"{extrait}\"")
    else:
        print("  Rien.")

    print()
    print("CE QUE GLINER PERD PAR RAPPORT A PRESIDIO")
    print("=" * largeur)
    if pertes:
        for cas_id, langue, type_entite, extrait in pertes:
            print(f"  - {cas_id} ({langue}) {type_entite} : \"{extrait}\"")
    else:
        print("  Rien.")

    print()
    print("=" * largeur)
    total = sum(s["total"] for s in stats["presidio"].values())
    tp = sum(s["trouve"] for s in stats["presidio"].values())
    tg = sum(s["trouve"] for s in stats["gliner"].values())
    print(f"  Presidio : {tp}/{total} ({100 * tp / total:.1f} %)   "
          f"detections en trop : {extras['presidio']}")
    print(f"  GLiNER   : {tg}/{total} ({100 * tg / total:.1f} %)   "
          f"detections en trop : {extras['gliner']}")
    print()
    print("  Rappel = part des donnees personnelles effectivement reperees.")
    print("  Detections en trop = texte masque inutilement (cout de lisibilite,")
    print("  pas de confidentialite). Pour un masquage, le rappel prime.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
