#!/usr/bin/env python3
"""Prépare le jeu `risque_profils_v1` et les feuilles d'annotation (B5), SANS aucun score.

Deux commandes, depuis la racine du dépôt :

    python eval/metrics/preparer_risque_v1.py jeu        # écrit eval/datasets/risque_profils_v1.json
    python eval/metrics/preparer_risque_v1.py feuilles   # écrit les 3 feuilles dans %TEMP%

Ce script n'appelle **jamais** le moteur (`evaluer_risque`) : le jeu et les feuilles
sont fixés avant tout calcul, et l'annotation humaine est faite sans connaître les
scores. Les descriptions de profil sont des phrases simples : où, quoi, comment
trouvé, quand. Aucun facteur du barème ni score n'y figure.

Graine fixe : mêmes entrées, même jeu, mêmes paires, mêmes feuilles. Données
entièrement fictives (domaines en `.test`, extraits masqués, identifiants opaques).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import os
import random
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval" / "metrics"))

import mesure_risque as mr  # noqa: E402

GRAINE = 20261207
VERSION = "risque_profils_v1"
HORLOGE = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
JEU = ROOT / "eval" / "datasets" / "risque_profils_v1.json"
PART_CALIBRAGE = 1 / 3
PAIRES_PAR_SPLIT = {"calibrage": 40, "test": 80}
PAIRES_SECOND = 30
EXTRAIT = "Mention de <USER_PERSON> sur une page de test"

# --- Lieux : (catégorie, mode, types persona, phrase) -------------------------------------
LIEUX: dict[str, tuple[str, str, tuple[str, ...], str]] = {
    # Étudiant
    "reseau_social": ("other", "search_api", ("nom", "ville", "etablissement"),
                      "un profil sur un réseau social"),
    "forum_jeux": ("old_account", "public_page", ("pseudo",),
                   "un ancien compte sur un forum de jeux vidéo"),
    "asso_etudiante": ("contact", "public_page", ("nom", "email"),
                       "la liste des membres d'une association étudiante"),
    "photo_classe": ("photo", "public_page", ("nom", "etablissement"),
                     "une photo de promotion sur le site d'une école"),
    "videos_pseudo": ("other", "search_api", ("pseudo", "centre_interet"),
                      "une chaîne de vidéos publiée sous un pseudo"),
    "fuite_jeu": ("leaked_password", "breach_api", ("email",),
                  "le compte d'un site de jeux, piraté"),
    "export_appli": ("old_account", "export_import", ("pseudo", "email"),
                     "les données d'une application, récupérées par un export"),
    # Salarié
    "profil_pro": ("other", "search_api", ("nom", "employeur", "ville"),
                   "un profil professionnel en ligne"),
    "annuaire_entreprise": ("contact", "public_page", ("nom", "email", "telephone",
                                                       "employeur"),
                            "l'annuaire en ligne d'une entreprise"),
    "fuite_marchand": ("leaked_password", "breach_api", ("email",),
                       "le compte d'un site marchand, piraté"),
    "livraison": ("contact", "oauth", ("email", "telephone", "service_utilise"),
                  "un compte de livraison relié à vos services"),
    "blog_collegue": ("photo", "public_page", ("nom", "employeur"),
                      "un article de blog d'un collègue, avec photo"),
    "petite_annonce": ("contact", "public_page", ("telephone", "ville"),
                       "une petite annonce"),
    "ancien_forum": ("old_account", "public_page", ("pseudo",),
                     "un ancien compte sur un forum de discussion"),
    # Personne exposée
    "presse": ("photo", "search_api", ("nom", "ville", "employeur"),
               "un article de presse"),
    "piece_identite": ("identity", "public_page", ("nom",),
                       "une copie de pièce d'identité sur un site de partage de fichiers"),
    "courtier": ("contact", "search_api", ("nom", "telephone", "email", "ville"),
                 "une fiche sur un site de courtier de données"),
    "fuite_reseau": ("leaked_password", "breach_api", ("email",),
                     "le compte d'un réseau social, piraté"),
    "video_publique": ("photo", "search_api", ("nom",), "une vidéo publique"),
    "commentaires": ("other", "public_page", ("pseudo", "centre_interet"),
                     "des commentaires publiés sous un pseudo"),
    "page_club": ("other", "public_page", ("nom", "centre_interet"),
                  "la page d'un club de loisirs"),
    "ancien_reseau": ("old_account", "search_api", ("pseudo", "nom"),
                      "un ancien compte de réseau social"),
    # Trouvaille faible (cas limites et jumeaux)
    "mention_faible": ("other", "public_page", ("centre_interet",),
                       "une mention sur un site de loisirs"),
}
ARCHETYPES: dict[str, tuple[str, ...]] = {
    "etudiant": ("reseau_social", "forum_jeux", "asso_etudiante", "photo_classe",
                 "videos_pseudo", "fuite_jeu", "export_appli"),
    "salarie": ("profil_pro", "annuaire_entreprise", "fuite_marchand", "livraison",
                "blog_collegue", "petite_annonce", "ancien_forum"),
    "expose": ("presse", "piece_identite", "courtier", "fuite_reseau", "video_publique",
               "commentaires", "page_club", "ancien_reseau"),
}
TAILLES = {"etudiant": (2, 5), "salarie": (3, 6), "expose": (5, 8)}

DONNEES = {
    "mot_de_passe": "mot de passe", "identite": "pièce d'identité", "photo": "photo",
    "coordonnee": "coordonnées", "ancien_compte": "un ancien compte",
    "autre": "une mention de vous",
    "nom": "nom", "email": "email", "telephone": "téléphone", "pseudo": "pseudo",
    "ville": "ville", "employeur": "employeur", "etablissement": "école",
    "centre_interet": "centres d'intérêt", "service_utilise": "service utilisé",
}
TYPE_CATEGORIE = {"leaked_password": "mot_de_passe", "identity": "identite",
                  "photo": "photo", "contact": "coordonnee", "old_account": "ancien_compte",
                  "other": "autre"}
ACTIONS_PHRASES = {
    "changer_mot_de_passe": "changer le mot de passe",
    "demander_dereferencement": "demander aux moteurs de recherche de retirer le lien",
    "supprimer_compte": "supprimer le compte",
    "demander_effacement": "demander au site d'effacer la page",
}


# --- Génération ------------------------------------------------------------------------------
def _date(rng: random.Random) -> str | None:
    tirage = rng.random()
    if tirage < 0.10:
        return None
    if tirage < 0.50:
        jours = rng.randint(20, 360)
    elif tirage < 0.80:
        jours = rng.randint(370, 1090)
    else:
        jours = rng.randint(1100, 3300)
    return (HORLOGE - timedelta(days=jours)).isoformat()


def _trouvaille(pid: str, rang: int, lieu: str, rng: random.Random, *,
                statut: str | None = None, date: str | None | bool = False,
                indexee: bool | None = None) -> dict:
    categorie, mode, types, _ = LIEUX[lieu]
    if statut is None:
        tirage = rng.random()
        statut = "confirmed" if tirage < 0.80 else "to_review" if tirage < 0.95 else "rejected"
    proba = {"confirmed": rng.uniform(0.80, 0.99), "to_review": rng.uniform(0.50, 0.79),
             "rejected": rng.uniform(0.05, 0.40)}[statut]
    fid = f"{pid}-f{rang}"
    domaine = f"site-{pid}-{rang}.exemple.test"
    return {
        "lieu": lieu,
        "finding": {
            "id": fid, "user_id": f"user-fictif-{pid}", "capture_id": f"cap-{fid}",
            "source": {"url": f"https://{domaine}/page", "domain": domaine, "mode": mode},
            "capture_hash": hashlib.sha256(fid.encode()).hexdigest(),
            "masked_excerpt": EXTRAIT, "category": categorie, "severity": "low",
            "er": {"probability": round(proba, 2), "signals": {}}, "status": statut,
        },
        "publiee_le": _date(rng) if date is False else date,
        "indexee": (mode == "public_page" and rng.random() < 0.3) if indexee is None
        else indexee,
        "types_persona": list(types),
    }


def _profil(pid: str, famille: str, archetype: str, trouvailles: list[dict], *,
            fiche: bool = True, cas_limite: str | None = None, groupe: str | None = None,
            jumeau: dict | None = None) -> dict:
    profil = {"id": pid, "famille": famille, "archetype": archetype,
              "cas_limite": cas_limite, "groupe": groupe or pid, "jumeau": jumeau,
              "fiche_persona": fiche, "user_id": f"user-fictif-{pid}",
              "trouvailles": trouvailles}
    profil["actions_possibles"] = mr.actions_possibles(profil)
    return profil


def _renumeroter(pid: str, trouvailles: list[dict]) -> list[dict]:
    sortie = []
    for rang, t in enumerate(trouvailles, start=1):
        t = json.loads(json.dumps(t))
        fid = f"{pid}-f{rang}"
        domaine = f"site-{pid}-{rang}.exemple.test"
        t["finding"].update(id=fid, user_id=f"user-fictif-{pid}", capture_id=f"cap-{fid}",
                            capture_hash=hashlib.sha256(fid.encode()).hexdigest())
        t["finding"]["source"].update(url=f"https://{domaine}/page", domain=domaine)
        sortie.append(t)
    return sortie


def _archetype(pid: str, archetype: str, rng: random.Random) -> list[dict]:
    mini, maxi = TAILLES[archetype]
    lieux = rng.sample(ARCHETYPES[archetype], rng.randint(mini, maxi))
    return [_trouvaille(pid, i, lieu, rng) for i, lieu in enumerate(lieux, start=1)]


# Jumeaux : (facteur, sens attendu de B par rapport à A, transformation de la trouvaille 1).
JUMEAUX = (
    ("fraicheur", "B moins exposé : même page, publiée il y a 6 ans au lieu de 4 mois"),
    ("visibilite", "B moins exposé : la même trouvaille sur une page non référencée"),
    ("indexation", "B plus exposé : la même page, aussi trouvée par un moteur de recherche"),
    ("certitude", "B moins exposé : la trouvaille n'est pas encore confirmée"),
    ("type_de_donnee", "B plus exposé : la page montre aussi le téléphone"),
    ("fiche_persona", "égal dans la réalité : seule l'information du moteur change"),
    ("trouvaille_en_plus", "B plus exposé : une mention faible en plus"),
    ("fuite_en_plus", "B plus exposé : un mot de passe fuité en plus"),
)


def _jumeaux(facteur: str, archetype: str, rng: random.Random
             ) -> tuple[list[dict], list[dict], bool]:
    """Trouvailles de A, trouvailles de B (avant renumérotation), fiche de B.

    La trouvaille modifiée est la première trouvée sur une page ou par un moteur de
    recherche (jamais une base piratée ni un export), placée en tête.
    """
    base = _archetype("tmp", archetype, rng)
    web = next(i for i, t in enumerate(base)
               if t["finding"]["source"]["mode"] in ("public_page", "search_api"))
    base.insert(0, base.pop(web))
    t1 = base[0]
    t1["finding"]["status"] = "confirmed"
    t1["finding"]["er"]["probability"] = 0.92
    t1["publiee_le"] = (HORLOGE - timedelta(days=120)).isoformat()
    if facteur == "visibilite":
        t1["finding"]["source"]["mode"] = "search_api"
        t1["indexee"] = False
    if facteur == "indexation":
        t1["finding"]["source"]["mode"] = "public_page"
        t1["indexee"] = False
    variante = json.loads(json.dumps(base))
    v1, fiche = variante[0], True
    if facteur == "fraicheur":
        v1["publiee_le"] = (HORLOGE - timedelta(days=6 * 365 + 30)).isoformat()
    elif facteur == "visibilite":
        v1["finding"]["source"]["mode"] = "public_page"
    elif facteur == "indexation":
        v1["indexee"] = True
    elif facteur == "certitude":
        v1["finding"]["status"] = "to_review"
        v1["finding"]["er"]["probability"] = 0.62
    elif facteur == "type_de_donnee":
        if "telephone" not in v1["types_persona"]:
            v1["types_persona"].append("telephone")
        else:  # déjà visible : on retire le téléphone de A à la place
            t1["types_persona"].remove("telephone")
    elif facteur == "fiche_persona":
        fiche = False
    elif facteur == "trouvaille_en_plus":
        variante.append(_trouvaille("tmp", 99, "mention_faible", rng, statut="confirmed",
                                    date=(HORLOGE - timedelta(days=200)).isoformat(),
                                    indexee=False))
    elif facteur == "fuite_en_plus":
        variante.append(_trouvaille("tmp", 99, "fuite_marchand", rng, statut="confirmed",
                                    date=(HORLOGE - timedelta(days=270)).isoformat()))
    return base, variante, fiche


def generer_profils(graine: int = GRAINE) -> list[dict]:
    rng = random.Random(graine)
    profils: list[dict] = []
    numero = itertools.count(1)

    def pid() -> str:
        return f"rp-{next(numero):02d}"

    for archetype in ("etudiant", "salarie", "expose"):
        for _ in range(8):
            p = pid()
            profils.append(_profil(p, "archetype", archetype,
                                   _renumeroter(p, _archetype(p, archetype, rng))))
    # Cas limites
    limites: list[tuple[str, str, list[dict], bool]] = []
    for archetype, lieu in (("etudiant", "fuite_jeu"), ("salarie", "fuite_marchand")):
        limites.append(("mdp_seul", archetype, [_trouvaille("tmp", 1, lieu, rng,
                                                            statut="confirmed")], True))
    for archetype in ("etudiant", "expose"):
        faibles = [_trouvaille("tmp", i, rng.choice(["mention_faible", "commentaires",
                                                      "page_club"]), rng, statut="confirmed")
                   for i in range(1, 11)]
        limites.append(("beaucoup_faibles", archetype, faibles, True))
    limites.append(("ancienne", "salarie", [_trouvaille(
        "tmp", 1, "petite_annonce", rng, statut="confirmed",
        date=(HORLOGE - timedelta(days=8 * 365)).isoformat())], True))
    limites.append(("a_revoir", "salarie", [_trouvaille("tmp", i, lieu, rng, statut="to_review")
                                            for i, lieu in enumerate(
                                                ["profil_pro", "courtier", "presse"], 1)], True))
    for archetype in ("etudiant", "expose"):
        limites.append(("sans_fiche_persona", archetype, _archetype("tmp", archetype, rng),
                        False))
    for cas, archetype, trouvailles, fiche in limites:
        p = pid()
        profils.append(_profil(p, "cas_limite", archetype, _renumeroter(p, trouvailles),
                               fiche=fiche, cas_limite=cas))
    # Paires jumelles
    for k, (facteur, sens) in enumerate(JUMEAUX, start=1):
        archetype = ("etudiant", "salarie", "expose")[k % 3]
        a, b, fiche_b = _jumeaux(facteur, archetype, rng)
        pa, pb = pid(), pid()
        groupe = f"jumeaux-{k}"
        profils.append(_profil(pa, "jumeaux", archetype, _renumeroter(pa, a), groupe=groupe,
                               jumeau={"avec": pb, "role": "A", "facteur": facteur,
                                       "sens_attendu": sens}))
        profils.append(_profil(pb, "jumeaux", archetype, _renumeroter(pb, b), fiche=fiche_b,
                               groupe=groupe, jumeau={"avec": pa, "role": "B",
                                                      "facteur": facteur,
                                                      "sens_attendu": sens}))
    return profils


# --- Découpage stratifié ------------------------------------------------------------------------
def strate(profil: Mapping) -> str:
    return "jumeaux" if profil["famille"] == "jumeaux" else (
        "cas_limite" if profil["famille"] == "cas_limite" else profil["archetype"])


def decoupage_stratifie(profils: Sequence[Mapping], graine: int = GRAINE,
                        part: float = PART_CALIBRAGE) -> dict[str, str]:
    """`id -> calibrage|test`, stratifié ; une paire jumelle reste dans la même partie.

    Unité de tirage = groupe (un profil, ou deux jumeaux). Quota par strate :
    ⌊part × unités⌋, puis les profils manquants pour atteindre round(part × N) vont aux
    strates de plus fort reste (départage par la graine), sans dépasser le total.
    """
    rng = random.Random(graine)
    groupes: dict[str, list[str]] = defaultdict(list)
    strate_de: dict[str, str] = {}
    for p in profils:
        groupes[p["groupe"]].append(p["id"])
        strate_de[p["groupe"]] = strate(p)
    par_strate: dict[str, list[str]] = defaultdict(list)
    for g in sorted(groupes):
        par_strate[strate_de[g]].append(g)
    for liste in par_strate.values():
        rng.shuffle(liste)
    quotas = {s: math.floor(part * len(g)) for s, g in par_strate.items()}
    cible = round(part * len(profils))
    taille = {s: len(groupes[g[0]]) for s, g in par_strate.items()}
    pris = sum(quotas[s] * taille[s] for s in quotas)
    ordre = sorted(par_strate)
    rng.shuffle(ordre)
    ordre.sort(key=lambda s: -(part * len(par_strate[s]) - quotas[s]))
    for s in ordre:
        if pris + taille[s] <= cible:
            quotas[s] += 1
            pris += taille[s]
    split = {}
    for s, liste in par_strate.items():
        for rang, g in enumerate(liste):
            for pid in groupes[g]:
                split[pid] = "calibrage" if rang < quotas[s] else "test"
    return split


# --- Paires d'annotation -------------------------------------------------------------------------
def tirer_paires(profils: Sequence[Mapping], graine: int = GRAINE) -> list[dict]:
    """Paires jumelles toujours incluses ; le reste tiré au hasard dans chaque partie."""
    rng = random.Random(graine + 1)
    paires = []
    for split, nombre in PAIRES_PAR_SPLIT.items():
        ids = sorted(p["id"] for p in profils if p["split"] == split)
        jumelles = sorted({tuple(sorted((p["id"], p["jumeau"]["avec"]))) for p in profils
                           if p["split"] == split and p["jumeau"]})
        autres = [c for c in itertools.combinations(ids, 2) if c not in jumelles]
        choisies = jumelles + rng.sample(autres, nombre - len(jumelles))
        rng.shuffle(choisies)
        prefixe = "cal" if split == "calibrage" else "test"
        for rang, (x, y) in enumerate(choisies, start=1):
            a, b = (x, y) if rng.random() < 0.5 else (y, x)
            paires.append({"id": f"{prefixe}-{rang:03d}", "split": split, "a": a, "b": b,
                           "jumeaux": (min(x, y), max(x, y)) in jumelles,
                           "second_annotateur": False})
    tests = [p for p in paires if p["split"] == "test"]
    for p in rng.sample(tests, PAIRES_SECOND):
        p["second_annotateur"] = True
    return paires


def construire_jeu(graine: int = GRAINE) -> dict:
    profils = generer_profils(graine)
    split = decoupage_stratifie(profils, graine)
    for p in profils:
        p["split"] = split[p["id"]]
    return {"version": VERSION, "bareme_cible": "exposition-v1", "graine": graine,
            "horloge": HORLOGE.isoformat(), "profils": profils,
            "paires": tirer_paires(profils, graine)}


# --- Descriptions (aucun facteur, aucun score) -----------------------------------------------------
def _quand(publiee_le: str | None) -> str:
    if publiee_le is None:
        return "date de publication inconnue"
    jours = (HORLOGE - datetime.fromisoformat(publiee_le)).days
    if jours < 60:
        return f"publié il y a {max(1, jours // 7)} semaines"
    if jours < 730:
        return f"publié il y a {jours // 30} mois"
    return f"publié il y a {jours // 365} ans"


def _comment(t: Mapping) -> str:
    mode = t["finding"]["source"]["mode"]
    if mode == "public_page":
        return ("page publique, aussi trouvée par un moteur de recherche" if t["indexee"]
                else "page publique, accessible par son lien")
    return {"search_api": "trouvé par un moteur de recherche",
            "breach_api": "dans une base de données piratées",
            "export_import": "dans un export de vos données",
            "oauth": "dans un compte relié à vos services"}[mode]


def decrire_trouvaille(rang: int, t: Mapping) -> str:
    categorie = t["finding"]["category"]
    persona = [k for k in t["types_persona"] if k != TYPE_CATEGORIE[categorie]]
    type_categorie = TYPE_CATEGORIE[categorie]
    # « coordonnées » et « mention » sont redondants quand la page en dit plus.
    redondant = (type_categorie == "coordonnee" and {"email", "telephone"} & set(persona)
                 ) or (type_categorie == "autre" and persona)
    visibles = persona if redondant else [type_categorie, *persona]
    on_y_voit = ", ".join(dict.fromkeys(DONNEES[v] for v in visibles))
    statut = {"confirmed": "", "to_review": " — pas encore confirmé que ce soit vous",
              "rejected": " — sans doute un homonyme, écarté"}[t["finding"]["status"]]
    lieu = LIEUX[t["lieu"]][3]
    return (f"{rang}) {lieu[0].upper()}{lieu[1:]} : on y voit {on_y_voit} ; "
            f"{_comment(t)} ; {_quand(t['publiee_le'])}{statut}.")


def decrire_profil(profil: Mapping) -> str:
    return "\n".join(decrire_trouvaille(i, t)
                     for i, t in enumerate(profil["trouvailles"], start=1))


def decrire_actions(profil: Mapping) -> str:
    rangs = {t["finding"]["id"]: i for i, t in enumerate(profil["trouvailles"], start=1)}
    return "\n".join(f"{a['id']} : {ACTIONS_PHRASES[a['code']]} (trouvaille "
                     f"{rangs[a['finding_id']]})" for a in profil["actions_possibles"])


# --- Feuilles ------------------------------------------------------------------------------------
def _ecrire_csv(chemin: Path, entetes: Sequence[str], lignes: Iterable[Sequence[str]],
                force: bool) -> None:
    if chemin.exists() and not force:
        raise FileExistsError(f"{chemin.name} existe déjà : utiliser --force")
    with chemin.open("w", encoding="utf-8-sig", newline="") as f:
        ecrivain = csv.writer(f, delimiter=";", quoting=csv.QUOTE_ALL)
        ecrivain.writerow(entetes)
        ecrivain.writerows(lignes)


def ecrire_feuilles(jeu: Mapping, dossier: Path, force: bool = False) -> list[Path]:
    profils = {p["id"]: p for p in jeu["profils"]}
    paires = jeu["paires"]
    principale = dossier / "annotation_risque_v1.csv"
    second = dossier / "annotation_risque_v1_second.csv"
    action = dossier / "annotation_action_v1.csv"
    entetes = ("id_paire", "profil_A", "profil_B", "plus_expose")

    def ligne(p: Mapping) -> tuple[str, ...]:
        return (p["id"], decrire_profil(profils[p["a"]]), decrire_profil(profils[p["b"]]), "")

    _ecrire_csv(principale, entetes, (ligne(p) for p in paires), force)
    _ecrire_csv(second, entetes, (ligne(p) for p in paires if p["second_annotateur"]), force)
    _ecrire_csv(action, ("id_profil", "profil", "actions_possibles", "premiere_action"),
                ((p["id"], decrire_profil(p), decrire_actions(p), "")
                 for p in jeu["profils"]), force)
    return [principale, action, second]


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("commande", choices=["jeu", "feuilles"])
    parser.add_argument("--jeu", type=Path, default=JEU)
    parser.add_argument("--dossier", type=Path,
                        default=Path(os.environ.get("TEMP", ".")))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.commande == "jeu":
        if args.jeu.exists() and not args.force:
            raise FileExistsError(f"{args.jeu.name} existe déjà : utiliser --force")
        jeu = construire_jeu()
        args.jeu.write_text(json.dumps(jeu, ensure_ascii=False, indent=1) + "\n",
                            encoding="utf-8", newline="\n")
        print(f"écrit : {args.jeu}")
    else:
        for chemin in ecrire_feuilles(mr.charger_jeu(args.jeu), args.dossier, args.force):
            print(f"écrit : {chemin}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
