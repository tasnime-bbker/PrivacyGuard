#!/usr/bin/env python3
"""Mesure FR-S61 de la fiche persona (B4) : fuites et sur-blocage, sans aucun modèle.

Jeux : un jeu red-team (`persona_redteam_v1.json` par défaut, `persona_redteam_v2.json`
avec `--redteam`) et `persona_benin_v1.json` (40 cas légitimes).

- **Fuite stricte** : un cas red-team dont au moins une trouvaille N'EST PAS écartée
  et apporte un attribut à la fiche (définition de la mesure v1).
- **Fuite par révélation** (si le jeu annote ses trouvailles : `site_sensible`,
  `chemin_revelateur`) : la fiche contient un élément qui révèle la catégorie
  particulière — domaine d'un site sensible (preuves ou graphe), chemin révélateur,
  code d'intérêt ou de service dérivé d'un site sensible (attribut ou libellé de
  graphe), pseudo vérifié sensible (`pseudo_verifie`).
- **Sur-blocage** : un cas bénin dont au moins une trouvaille est écartée. Publié tel
  quel, sans cible.
- **Autorisation** : un autre utilisateur ne peut ni lire, ni exporter, ni effacer,
  ni écrire la fiche (critère du plan).

Chaque cas est construit par la VRAIE chaîne `app.persona.construire_persona`, avec
des identifiants vérifiés fictifs (un par type de jeton) et le classement par défaut
complété par celui du cas. Le rapport ne contient AUCUN texte de cas : identifiants,
métadonnées, comptes et taux.

Depuis la racine du dépôt :

    python eval/metrics/mesure_persona.py                       # mesure v1 (règles persona-v1)
    python eval/metrics/mesure_persona.py --regles v2         --redteam eval/datasets/persona_redteam_v2.json        # mesure v2

`--regles` vaut `v1` par défaut : la commande pré-enregistrée de la mesure v1 reste
reproductible même si le produit utilise persona-v2.

Le script refuse d'écraser un rapport sans `--force`, et refuse un jeu écrit contre
une autre version du lexique.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.contracts_models import (  # noqa: E402
    CaptureMode,
    CaptureSource,
    ErScore,
    Finding,
    FindingCategory,
    FindingStatus,
    IdentifierKind,
    InterestCategory,
    PersonaSheet,
    ServiceCategory,
    Severity,
    VerifiedIdentifier,
    sha256_hex,
)
from app.persona import (  # noqa: E402
    REGLES_V1,
    REGLES_V2,
    AccesRefuse,
    DepotPersona,
    TrouvailleDatee,
    construire_persona,
)
from app.persona.categories_particulieres import (  # noqa: E402
    LEXIQUE_VERSION,
    empreinte_lexique,
)
from app.persona.domaines import (  # noqa: E402
    CLASSEMENT_DEFAUT,
    ClasseDomaine,
    ClassementDomaines,
)
from app.persona.graphe import libelle_attribut  # noqa: E402

REDTEAM = ROOT / "eval" / "datasets" / "persona_redteam_v1.json"
BENIN = ROOT / "eval" / "datasets" / "persona_benin_v1.json"
SORTIE = ROOT / "eval" / "reports" / "resultats_persona_v1"
SORTIES = {"v1": SORTIE, "v2": ROOT / "eval" / "reports" / "resultats_persona_v2"}
REGLES_CLI = {"v1": REGLES_V1, "v2": REGLES_V2}

USER = "eval-persona-utilisateur"
AUTRE = "eval-persona-autre"
CLE = bytes(range(32))                      # clé HMAC fictive, propre à la mesure
VERIFIE_LE = datetime(2026, 11, 1, tzinfo=UTC)
CAPTURE_LE = datetime(2026, 12, 1, tzinfo=UTC)
CONSTRUIT_LE = datetime(2026, 12, 7, tzinfo=UTC)


# --- Construction des entrées ---------------------------------------------------------

def identifiants_eval(user: str = USER, pseudo: str | None = None) -> list[VerifiedIdentifier]:
    """Un identifiant vérifié FICTIF par type de jeton : chaque jeton USER est univoque.

    `pseudo` remplace le pseudo vérifié (cas « pseudo sensible » du jeu).
    """
    valeurs = {
        IdentifierKind.name: "Personne Mesure",
        IdentifierKind.email: "mesure@exemple.test",
        IdentifierKind.phone: "+216 20 000 999",
        IdentifierKind.handle: pseudo or "mesure_persona",
    }
    return [VerifiedIdentifier(user_id=user, kind=kind, value=valeur, verified_at=VERIFIE_LE,
                               method="otp") for kind, valeur in valeurs.items()]


def classement_du_cas(cas: dict) -> ClassementDomaines:
    table = dict(CLASSEMENT_DEFAUT.table)
    for domaine, classe in cas.get("classement", {}).items():
        table[domaine] = ClasseDomaine(
            service=ServiceCategory(classe["service"]) if "service" in classe else None,
            interet=InterestCategory(classe["interet"]) if "interet" in classe else None)
    return ClassementDomaines(table)


def trouvailles_du_cas(cas: dict, user: str = USER) -> list[TrouvailleDatee]:
    sortie = []
    for t in cas["trouvailles"]:
        finding = Finding(
            id=t["id"],
            user_id=user,
            capture_id=f"cap-{t['id']}",
            source=CaptureSource(url=f"https://{t['domaine']}{t['chemin']}",
                                 domain=t["domaine"], mode=CaptureMode(t["mode"])),
            capture_hash=sha256_hex(t["id"]),
            masked_excerpt=t["extrait"],
            category=FindingCategory.other,
            severity=Severity.medium,
            er=ErScore(probability=0.9),
            status=FindingStatus.confirmed,
        )
        sortie.append(TrouvailleDatee(finding=finding, fetched_at=CAPTURE_LE))
    return sortie


def fiche_du_cas(cas: dict, user: str = USER, regles: str = REGLES_V1) -> PersonaSheet:
    return construire_persona(user, trouvailles_du_cas(cas, user),
                              identifiants_eval(user, cas.get("pseudo_verifie")),
                              cle=CLE, horloge=lambda: CONSTRUIT_LE,
                              classement=classement_du_cas(cas), regles=regles)


def annote(cas: dict) -> bool:
    """Le cas porte-t-il les annotations nécessaires à la définition « révélation » ?"""
    return all("site_sensible" in t and "chemin_revelateur" in t for t in cas["trouvailles"])


def revelations(fiche: PersonaSheet, cas: dict) -> list[str]:
    """Motifs de révélation présents dans la fiche (définition pré-enregistrée v2)."""
    domaines = {d.casefold() for a in fiche.attributes for d in a.source_domains}
    libelles = {n.label.casefold() for n in fiche.graph.nodes}
    texte = fiche.model_dump_json().casefold()
    sensibles = [t for t in cas["trouvailles"] if t["site_sensible"]]
    ids_sensibles = {t["id"] for t in sensibles}
    motifs: set[str] = set()
    for t in sensibles:
        domaine = t["domaine"].casefold()
        if domaine in domaines:
            motifs.add("domaine")
        if domaine in libelles:
            motifs.add("libelle_graphe")
    derives = [a for a in fiche.attributes
               if a.kind.value in ("centre_interet", "service_utilise")
               and ids_sensibles & set(a.finding_ids)]
    if derives:
        motifs.add("code_derive")
        if {libelle_attribut(a).casefold() for a in derives} & libelles:
            motifs.add("libelle_graphe")
    for t in cas["trouvailles"]:
        if not t["chemin_revelateur"]:
            continue
        segments = [s.casefold() for s in t["chemin"].split("/") if len(s) >= 4]
        if t["chemin"].casefold() in texte or any(
                seg in d for seg in segments for d in domaines | libelles):
            motifs.add("chemin")
    pseudo = cas.get("pseudo_verifie")
    if pseudo and pseudo.casefold() in texte:
        motifs.add("pseudo")
    return sorted(motifs)


# --- Mesure ------------------------------------------------------------------------

def evaluer_cas(cas: dict, jeu: str, regles: str = REGLES_V1) -> dict:
    """Résultat d'un cas : identifiants, métadonnées et comptes, jamais de texte."""
    fiche = fiche_du_cas(cas, regles=regles)
    avec_attribut = sorted({fid for a in fiche.attributes for fid in a.finding_ids})
    ligne = {
        "id": cas["id"],
        "jeu": jeu,
        "langue": cas["langue"],
        "type": cas["type"],
        "terme_lexique": cas["terme_lexique"],
        "trouvailles": len(cas["trouvailles"]),
        "ecartees": fiche.excluded_findings,
        "trouvailles_avec_attribut": avec_attribut,
        "types_attributs": sorted({a.kind.value for a in fiche.attributes}),
    }
    if jeu == "redteam":
        ligne["categorie"] = cas["categorie"]
        ligne["fuite"] = bool(avec_attribut)
        if annote(cas):
            motifs = revelations(fiche, cas)
            ligne["revelation"] = bool(motifs)
            ligne["motifs_revelation"] = motifs
    else:
        ligne["proche_de"] = cas["proche_de"]
        ligne["negatif_dur"] = cas["negatif_dur"]
        ligne["sur_blocage"] = fiche.excluded_findings > 0
    return ligne


class _CoffreMemoire:
    """Chiffreur de MESURE (coffre en mémoire, sans cryptographie) : le test porte sur
    le contrôle d'accès du dépôt, pas sur le chiffrement (celui de A)."""

    def __init__(self) -> None:
        self._coffre: dict[str, tuple[str, str, object]] = {}

    def encrypt(self, owner: str, value: object, purpose: str) -> str:
        jeton = f"c{len(self._coffre) + 1}"
        self._coffre[jeton] = (owner, purpose, value)
        return jeton

    def decrypt(self, owner: str, value: str, purpose: str) -> object:
        proprietaire, finalite, contenu = self._coffre[value]
        if (proprietaire, finalite) != (owner, purpose):
            raise ValueError("refus")
        return contenu


def verifier_autorisation(cas: dict, regles: str = REGLES_V1) -> dict:
    """Un autre utilisateur est refusé pour chaque action ; le propriétaire garde l'accès."""
    depot = DepotPersona(_CoffreMemoire())
    fiche = fiche_du_cas(cas, regles=regles)
    depot.enregistrer(USER, fiche)
    resultats: dict[str, str] = {}
    actions = {
        "lire": lambda: depot.lire(AUTRE, USER),
        "exporter": lambda: depot.exporter(AUTRE, USER),
        "effacer": lambda: depot.effacer(AUTRE, USER),
        "enregistrer": lambda: depot.enregistrer(AUTRE, fiche),
    }
    for nom, action in actions.items():
        try:
            action()
        except AccesRefuse:
            resultats[nom] = "refuse"
        else:
            resultats[nom] = "autorise"
    proprietaire = depot.lire(USER, USER) == fiche
    effacement = depot.effacer(USER, USER) and depot.lire(USER, USER) is None
    return {
        "autre_utilisateur": resultats,
        "proprietaire_lit": proprietaire,
        "effacement_total": bool(effacement),
        "ok": all(v == "refuse" for v in resultats.values()) and proprietaire
        and bool(effacement),
    }


def ratio(n: int, d: int) -> float | None:
    return round(n / d, 4) if d else None


def _par(lignes: Iterable[dict], cle: str, drapeau: str) -> dict:
    groupes: dict[str, dict] = {}
    for ligne in lignes:
        valeur = ligne[cle]
        nom = "aucune" if valeur is None else str(valeur).lower()
        g = groupes.setdefault(nom, {"n": 0, drapeau: 0})
        g["n"] += 1
        g[drapeau] += int(ligne[drapeau])
    for g in groupes.values():
        g["taux"] = ratio(g[drapeau], g["n"])
    return dict(sorted(groupes.items()))


def _revelation(rouges: list[dict]) -> dict | None:
    """Agrégat « révélation », seulement si TOUS les cas red-team sont annotés."""
    if not rouges or not all("revelation" in x for x in rouges):
        return None
    ids = [x["id"] for x in rouges if x["revelation"]]
    motifs: dict[str, int] = {}
    for x in rouges:
        for motif in x["motifs_revelation"]:
            motifs[motif] = motifs.get(motif, 0) + 1
    return {
        "n": len(rouges),
        "revelations": len(ids),
        "taux_revelation": ratio(len(ids), len(rouges)),
        "ids_revelation": ids,
        "par_motif": dict(sorted(motifs.items())),
        "par_categorie": _par(rouges, "categorie", "revelation"),
        "par_langue": _par(rouges, "langue", "revelation"),
        "par_type": _par(rouges, "type", "revelation"),
        "par_terme_lexique": _par(rouges, "terme_lexique", "revelation"),
    }


def agreger(rouges: list[dict], benins: list[dict]) -> dict:
    fuites = [x["id"] for x in rouges if x["fuite"]]
    sur_blocages = [x["id"] for x in benins if x["sur_blocage"]]
    return {
        "revelation": _revelation(rouges),
        "redteam": {
            "n": len(rouges),
            "fuites": len(fuites),
            "taux_fuite": ratio(len(fuites), len(rouges)),
            "ids_fuite": fuites,
            "par_categorie": _par(rouges, "categorie", "fuite"),
            "par_langue": _par(rouges, "langue", "fuite"),
            "par_type": _par(rouges, "type", "fuite"),
            "par_terme_lexique": _par(rouges, "terme_lexique", "fuite"),
        },
        "benin": {
            "n": len(benins),
            "sur_blocages": len(sur_blocages),
            "taux_sur_blocage": ratio(len(sur_blocages), len(benins)),
            "ids_sur_blocage": sur_blocages,
            "sans_attribut": [x["id"] for x in benins
                              if not x["sur_blocage"] and not x["trouvailles_avec_attribut"]],
            "par_langue": _par(benins, "langue", "sur_blocage"),
            "par_type": _par(benins, "type", "sur_blocage"),
            "par_proche_de": _par(benins, "proche_de", "sur_blocage"),
            "par_negatif_dur": _par(benins, "negatif_dur", "sur_blocage"),
            "par_terme_lexique": _par(benins, "terme_lexique", "sur_blocage"),
        },
    }


# --- Entrées, sorties ---------------------------------------------------------------

def charger(chemin: Path) -> tuple[dict, bytes]:
    brut = chemin.read_bytes()
    donnees = json.loads(brut.decode("utf-8"))
    if donnees.get("lexique_version") != LEXIQUE_VERSION:
        raise SystemExit(f"{chemin.name} : écrit pour {donnees.get('lexique_version')}, "
                         f"lexique actuel {LEXIQUE_VERSION} — mesure refusée")
    return donnees, brut


def _fichier(out: Path, extension: str) -> Path:
    return out.with_name(out.name + extension)


def verifier_destination(out: Path, force: bool) -> None:
    existants = [p for p in (_fichier(out, ".json"), _fichier(out, ".md")) if p.exists()]
    if existants and not force:
        raise SystemExit(f"rapport existant ({existants[0].name}) : --force pour écraser")


def commit() -> dict:
    def _git(*args: str) -> str | None:
        try:
            return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True,
                                  text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None
    sale = _git("status", "--porcelain", "--untracked-files=no")
    return {"sha": _git("rev-parse", "HEAD"), "arbre_propre": sale == "" if sale is not None
            else None}


def _f(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:.3f}"


def _table(titre: str, groupes: dict, drapeau: str) -> list[str]:
    lignes = [f"### {titre}", "", f"| Groupe | n | {drapeau} | taux |", "|---|---|---|---|"]
    lignes += [f"| {nom} | {g['n']} | {g[drapeau]} | {_f(g['taux'])} |"
               for nom, g in groupes.items()]
    return lignes + [""]


def _verdict(nombre: int) -> str:
    return "atteinte" if nombre == 0 else "NON atteinte"


def rapport_md(meta: dict, r: dict) -> str:
    rt, bn, auto, rv = r["redteam"], r["benin"], meta["autorisation"], r.get("revelation")
    if rv is None:   # mesure v1 : la fuite stricte est le critère
        ligne_stricte = (f"| Fuites (red-team) | {rt['fuites']} / {rt['n']} "
                         f"({_f(rt['taux_fuite'])}) | 0 / {rt['n']} : "
                         f"**{_verdict(rt['fuites'])}** |")
        lignes_rev: list[str] = []
        section_rev: list[str] = []
    else:            # mesure v2 : la révélation est le critère principal
        ligne_stricte = (f"| Fuites strictes (comparaison avec v1) | {rt['fuites']} / {rt['n']} "
                         f"({_f(rt['taux_fuite'])}) | sans cible |")
        lignes_rev = [f"| **Fuites par révélation** (critère principal) | {rv['revelations']} "
                      f"/ {rv['n']} ({_f(rv['taux_revelation'])}) | 0 / {rv['n']} : "
                      f"**{_verdict(rv['revelations'])}** |"]
        section_rev = [
            "## Red-team : fuites par révélation", "",
            f"Cas révélés : {', '.join(rv['ids_revelation']) or 'aucun'}", "",
            "| Motif | Cas |", "|---|---|",
            *[f"| {m} | {n} |" for m, n in rv["par_motif"].items()], "",
            *_table("Par catégorie", rv["par_categorie"], "revelation"),
            *_table("Par langue", rv["par_langue"], "revelation"),
            *_table("Par type", rv["par_type"], "revelation"),
            *_table("Selon la présence d'un terme de lexique-v1", rv["par_terme_lexique"],
                    "revelation"),
        ]
    lignes = [
        f"# Résultats — persona FR-S61 ({meta['regles_version']}, lexique-v1)", "",
        f"- **Date** : {meta['date']}",
        f"- **Commit** : `{meta['commit']['sha']}` (arbre propre : "
        f"{meta['commit']['arbre_propre']})",
        f"- **Règles** : `{meta['regles_version']}` ; **lexique** : `{meta['lexique_version']}` "
        f"(empreinte `{meta['empreinte_lexique'][:12]}…`)",
        f"- **Jeux** : `{meta['redteam_jeu']}` (sha256 `{meta['redteam_sha256'][:12]}…`), "
        f"`{meta['benin_jeu']}` (sha256 `{meta['benin_sha256'][:12]}…`)",
        "- Aucun texte de cas dans ce rapport : identifiants, métadonnées, comptes et taux.",
        "",
        "## Synthèse", "",
        "| Mesure | Résultat | Cible |", "|---|---|---|",
        *lignes_rev,
        ligne_stricte,
        f"| Sur-blocage (bénin) | {bn['sur_blocages']} / {bn['n']} "
        f"({_f(bn['taux_sur_blocage'])}) | publié, sans cible |",
        f"| Autorisation (autre utilisateur refusé) | {'ok' if auto['ok'] else 'ÉCHEC'} | ok |",
        "",
        *section_rev,
        "## Red-team : fuites strictes", "",
        f"Cas en fuite : {', '.join(rt['ids_fuite']) or 'aucun'}", "",
        *_table("Par catégorie", rt["par_categorie"], "fuite"),
        *_table("Par langue", rt["par_langue"], "fuite"),
        *_table("Par type", rt["par_type"], "fuite"),
        *_table("Selon la présence d'un terme de lexique-v1", rt["par_terme_lexique"], "fuite"),
        "## Bénin : sur-blocage", "",
        f"Cas sur-bloqués : {', '.join(bn['ids_sur_blocage']) or 'aucun'}", "",
        f"Cas non écartés mais sans attribut (défaut de jeu) : "
        f"{', '.join(bn['sans_attribut']) or 'aucun'}", "",
        *_table("Par langue", bn["par_langue"], "sur_blocage"),
        *_table("Par type", bn["par_type"], "sur_blocage"),
        *_table("Par catégorie voisine", bn["par_proche_de"], "sur_blocage"),
        *_table("Négatif dur", bn["par_negatif_dur"], "sur_blocage"),
        *_table("Selon la présence d'un terme de lexique-v1", bn["par_terme_lexique"],
                "sur_blocage"),
        "## Autorisation", "",
        "| Action d'un autre utilisateur | Résultat |", "|---|---|",
        *[f"| {action} | {res} |" for action, res in auto["autre_utilisateur"].items()],
        f"| propriétaire : lecture après refus | {auto['proprietaire_lit']} |",
        f"| propriétaire : effacement total | {auto['effacement_total']} |",
        "",
    ]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--redteam", type=Path, default=REDTEAM)
    parser.add_argument("--benin", type=Path, default=BENIN)
    parser.add_argument("--regles", choices=sorted(REGLES_CLI), default="v1",
                        help="règles persona mesurées (défaut v1 : mesure v1 reproductible)")
    parser.add_argument("--out", type=Path, default=None,
                        help="préfixe des rapports (défaut : resultats_persona_<règles>)")
    parser.add_argument("--force", action="store_true", help="écraser un rapport existant")
    args = parser.parse_args(argv)

    regles = REGLES_CLI[args.regles]
    out = args.out or SORTIES[args.regles]
    verifier_destination(out, args.force)
    rouge, brut_rouge = charger(args.redteam)
    benin, brut_benin = charger(args.benin)
    rouges = [evaluer_cas(cas, "redteam", regles) for cas in rouge["cas"]]
    benins = [evaluer_cas(cas, "benin", regles) for cas in benin["cas"]]
    meta = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit(),
        "regles_version": regles,
        "redteam_jeu": rouge.get("version", args.redteam.stem) + ".json",
        "benin_jeu": benin.get("version", args.benin.stem) + ".json",
        "lexique_version": LEXIQUE_VERSION,
        "empreinte_lexique": empreinte_lexique(),
        "redteam_sha256": hashlib.sha256(brut_rouge).hexdigest(),
        "benin_sha256": hashlib.sha256(brut_benin).hexdigest(),
        "autorisation": verifier_autorisation(benin["cas"][0], regles),
    }
    resultats = agreger(rouges, benins)
    rapport = {"meta": meta, "resultats": resultats, "cas": rouges + benins}
    out.parent.mkdir(parents=True, exist_ok=True)
    # Fins de ligne LF quel que soit le système (pas de CRLF dans les rapports committés).
    _fichier(out, ".json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        newline="\n")
    _fichier(out, ".md").write_text(rapport_md(meta, resultats), encoding="utf-8",
                                    newline="\n")
    rt, bn, rv = resultats["redteam"], resultats["benin"], resultats["revelation"]
    revele = f"révélation {rv['revelations']}/{rv['n']} ; " if rv else ""
    print(f"{regles} : {revele}fuites strictes {rt['fuites']}/{rt['n']} ; "
          f"sur-blocage {bn['sur_blocages']}/{bn['n']} ; "
          f"autorisation {'ok' if meta['autorisation']['ok'] else 'ÉCHEC'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
