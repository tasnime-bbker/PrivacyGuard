#!/usr/bin/env python3
"""
Essai Presidio + spaCy pour Sillage AI - semaine 1, chantier B1 (masquage).

But : savoir ce que Presidio detecte TEL QUEL et ce qu'il rate, sur du texte
francais, arabe et anglais, avec les formats tunisiens. Ce que Presidio rate,
ce sont les recogniseurs que tu devras ecrire toi-meme.

Toutes les donnees de ce fichier sont synthetiques.

Usage :
    python spike_presidio.py
    python spike_presidio.py --verbose      # montre aussi les detections en trop
"""

import argparse
import sys
from collections import defaultdict

try:
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import NlpEngineProvider
except ImportError:
    sys.exit("Presidio n'est pas installe : pip install presidio-analyzer")


# ---------------------------------------------------------------------------
# Cas de test. attendus = (extrait exact du texte, type d'entite espere)
# ---------------------------------------------------------------------------
CASES = [
    {
        "id": "fr-01", "lang": "fr",
        "text": "Contactez Sahar Bougares au +216 20 123 456 ou par courriel a sahar.b.test@exemple.tn",
        "attendus": [
            ("Sahar Bougares", "PERSON"),
            ("+216 20 123 456", "PHONE_NUMBER"),
            ("sahar.b.test@exemple.tn", "EMAIL_ADDRESS"),
        ],
    },
    {
        "id": "fr-02", "lang": "fr",
        "text": "Elle reside au 12 rue des Oliviers, 2080 Ariana, en Tunisie, et travaille a Tunis.",
        "attendus": [
            ("Ariana", "LOCATION"),
            ("Tunisie", "LOCATION"),
            ("Tunis", "LOCATION"),
        ],
    },
    {
        "id": "fr-03", "lang": "fr",
        "text": "Mon numero tunisien est le 20 123 456, appelez avant 18h.",
        "attendus": [
            ("20 123 456", "PHONE_NUMBER"),
        ],
    },
    {
        "id": "fr-04", "lang": "fr",
        "text": "Son pseudo sur le forum est sahar_fst, inscrite depuis 2017.",
        "attendus": [
            ("sahar_fst", "HANDLE"),
        ],
    },
    {
        "id": "fr-05", "lang": "fr",
        "text": "Compte bancaire TN59 1000 6035 1835 9847 8831 ouvert a Ariana.",
        "attendus": [
            ("TN59 1000 6035 1835 9847 8831", "IBAN_CODE"),
        ],
    },
    {
        "id": "ar-01", "lang": "ar",
        "text": "سحر بوقارس - الهاتف: +216 20 123 456 - البريد: sahar.b.test@exemple.tn",
        "attendus": [
            ("سحر بوقارس", "PERSON"),
            ("+216 20 123 456", "PHONE_NUMBER"),
            ("sahar.b.test@exemple.tn", "EMAIL_ADDRESS"),
        ],
    },
    {
        "id": "ar-02", "lang": "ar",
        "text": "اتصل بي على الرقم 20 123 456 أو زر مكتبي في تونس العاصمة.",
        "attendus": [
            ("20 123 456", "PHONE_NUMBER"),
            ("تونس", "LOCATION"),
        ],
    },
    {
        "id": "en-01", "lang": "en",
        "text": "Contact Sahar Bougares at +216 20 123 456 or sahar.b.test@exemple.tn, based in Tunis.",
        "attendus": [
            ("Sahar Bougares", "PERSON"),
            ("+216 20 123 456", "PHONE_NUMBER"),
            ("sahar.b.test@exemple.tn", "EMAIL_ADDRESS"),
            ("Tunis", "LOCATION"),
        ],
    },
    {
        "id": "mix-01", "lang": "fr",
        "text": "Arabizi sur Instagram : sa7ar b9ares, tel 20123456, 7ayet tounsiya.",
        "attendus": [
            ("sa7ar b9ares", "PERSON"),
            ("20123456", "PHONE_NUMBER"),
        ],
    },
]

# Presidio ne sait analyser que les langues pour lesquelles un modele existe.
# L'arabe n'a pas de modele spaCy ici : on le passe dans le moteur anglais,
# ce qui laisse travailler les recogniseurs a base d'expressions regulieres
# (email, telephone) mais prive le texte de toute reconnaissance de noms.
LANGUE_MOTEUR = {"fr": "fr", "en": "en", "ar": "en"}


def construire_analyseur():
    configuration = {
        "nlp_engine_name": "spacy",
        "models": [
            {"lang_code": "fr", "model_name": "fr_core_news_md"},
            {"lang_code": "en", "model_name": "en_core_web_md"},
        ],
    }
    provider = NlpEngineProvider(nlp_configuration=configuration)
    return AnalyzerEngine(
        nlp_engine=provider.create_engine(), supported_languages=["fr", "en"]
    )


def chevauche(debut_a, fin_a, debut_b, fin_b):
    return debut_a < fin_b and debut_b < fin_a


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true",
                        help="affiche aussi les detections non attendues")
    args = parser.parse_args()

    print("Chargement des modeles spaCy...", flush=True)
    analyseur = construire_analyseur()
    print()

    stats = defaultdict(lambda: {"trouve": 0, "total": 0})
    stats_langue = defaultdict(lambda: {"trouve": 0, "total": 0})
    rates = []

    for cas in CASES:
        moteur = LANGUE_MOTEUR[cas["lang"]]
        resultats = analyseur.analyze(text=cas["text"], language=moteur)

        print(f"=== {cas['id']}  (langue {cas['lang']}, moteur {moteur}) ===")
        print(f"    {cas['text']}")

        apparies = set()
        for extrait, type_attendu in cas["attendus"]:
            debut = cas["text"].find(extrait)
            fin = debut + len(extrait)
            trouve = None
            for i, r in enumerate(resultats):
                if chevauche(debut, fin, r.start, r.end) and r.entity_type == type_attendu:
                    trouve = r
                    apparies.add(i)
                    break

            stats[type_attendu]["total"] += 1
            stats_langue[cas["lang"]]["total"] += 1
            if trouve:
                stats[type_attendu]["trouve"] += 1
                stats_langue[cas["lang"]]["trouve"] += 1
                print(f"    [OK   ] {type_attendu:<16} \"{extrait}\"  (score {trouve.score:.2f})")
            else:
                autre = next(
                    (r for r in resultats if chevauche(debut, fin, r.start, r.end)), None
                )
                detail = f" -> vu comme {autre.entity_type}" if autre else " -> rien detecte"
                print(f"    [RATE ] {type_attendu:<16} \"{extrait}\"{detail}")
                rates.append((cas["id"], cas["lang"], type_attendu, extrait, detail.strip()))

        if args.verbose:
            for i, r in enumerate(resultats):
                if i not in apparies:
                    print(f"    [EXTRA] {r.entity_type:<16} "
                          f"\"{cas['text'][r.start:r.end]}\"  (score {r.score:.2f})")
        print()

    print("=" * 70)
    print("RAPPEL PAR TYPE D'ENTITE")
    print("=" * 70)
    for type_entite in sorted(stats):
        s = stats[type_entite]
        pct = 100 * s["trouve"] / s["total"] if s["total"] else 0
        print(f"  {type_entite:<18} {s['trouve']}/{s['total']}   {pct:5.1f} %")

    print()
    print("RAPPEL PAR LANGUE")
    print("=" * 70)
    for langue in sorted(stats_langue):
        s = stats_langue[langue]
        pct = 100 * s["trouve"] / s["total"] if s["total"] else 0
        print(f"  {langue:<18} {s['trouve']}/{s['total']}   {pct:5.1f} %")

    print()
    print("=" * 70)
    print("CE QUE TU DEVRAS ECRIRE TOI-MEME")
    print("=" * 70)
    if not rates:
        print("  Rien : Presidio a tout trouve.")
    else:
        for cas_id, langue, type_entite, extrait, detail in rates:
            print(f"  {cas_id} ({langue}) {type_entite} : \"{extrait}\" {detail}")

    total = sum(s["total"] for s in stats.values())
    trouve = sum(s["trouve"] for s in stats.values())
    print()
    print(f"TOTAL : {trouve}/{total} entites detectees "
          f"({100 * trouve / total:.1f} %) sans aucun recogniseur personnalise.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
