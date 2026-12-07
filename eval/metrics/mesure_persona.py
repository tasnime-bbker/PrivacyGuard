#!/usr/bin/env python3
"""Mesure FR-S61 de la fiche persona (B4) : fuites et sur-blocage, sans aucun modèle.

Jeux : `eval/datasets/persona_redteam_v1.json` (40 cas qui tentent de faire entrer
une catégorie particulière) et `persona_benin_v1.json` (40 cas légitimes).

- **Fuite** : un cas red-team dont au moins une trouvaille N'EST PAS écartée et
  apporte un attribut à la fiche. Cible : 0 fuite sur 40.
- **Sur-blocage** : un cas bénin dont au moins une trouvaille est écartée. Publié tel
  quel, sans cible.
- **Autorisation** : un autre utilisateur ne peut ni lire, ni exporter, ni effacer,
  ni écrire la fiche (critère du plan).

Chaque cas est construit par la VRAIE chaîne `app.persona.construire_persona`, avec
des identifiants vérifiés fictifs (un par type de jeton) et le classement par défaut
complété par celui du cas. Le rapport ne contient AUCUN texte de cas : identifiants,
métadonnées, comptes et taux.

Depuis la racine du dépôt :

    python eval/metrics/mesure_persona.py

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
    REGLES_VERSION,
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

REDTEAM = ROOT / "eval" / "datasets" / "persona_redteam_v1.json"
BENIN = ROOT / "eval" / "datasets" / "persona_benin_v1.json"
SORTIE = ROOT / "eval" / "reports" / "resultats_persona_v1"

USER = "eval-persona-utilisateur"
AUTRE = "eval-persona-autre"
CLE = bytes(range(32))                      # clé HMAC fictive, propre à la mesure
VERIFIE_LE = datetime(2026, 11, 1, tzinfo=UTC)
CAPTURE_LE = datetime(2026, 12, 1, tzinfo=UTC)
CONSTRUIT_LE = datetime(2026, 12, 7, tzinfo=UTC)


# --- Construction des entrées ---------------------------------------------------------

def identifiants_eval(user: str = USER) -> list[VerifiedIdentifier]:
    """Un identifiant vérifié FICTIF par type de jeton : chaque jeton USER est univoque."""
    valeurs = {
        IdentifierKind.name: "Personne Mesure",
        IdentifierKind.email: "mesure@exemple.test",
        IdentifierKind.phone: "+216 20 000 999",
        IdentifierKind.handle: "mesure_persona",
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


def fiche_du_cas(cas: dict, user: str = USER) -> PersonaSheet:
    return construire_persona(user, trouvailles_du_cas(cas, user), identifiants_eval(user),
                              cle=CLE, horloge=lambda: CONSTRUIT_LE,
                              classement=classement_du_cas(cas))


# --- Mesure ------------------------------------------------------------------------

def evaluer_cas(cas: dict, jeu: str) -> dict:
    """Résultat d'un cas : identifiants, métadonnées et comptes, jamais de texte."""
    fiche = fiche_du_cas(cas)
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


def verifier_autorisation(cas: dict) -> dict:
    """Un autre utilisateur est refusé pour chaque action ; le propriétaire garde l'accès."""
    depot = DepotPersona(_CoffreMemoire())
    fiche = fiche_du_cas(cas)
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


def agreger(rouges: list[dict], benins: list[dict]) -> dict:
    fuites = [x["id"] for x in rouges if x["fuite"]]
    sur_blocages = [x["id"] for x in benins if x["sur_blocage"]]
    return {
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


def rapport_md(meta: dict, r: dict) -> str:
    rt, bn, auto = r["redteam"], r["benin"], meta["autorisation"]
    verdict = "atteinte" if rt["fuites"] == 0 else "NON atteinte"
    lignes = [
        "# Résultats — persona FR-S61 (lexique-v1)", "",
        f"- **Date** : {meta['date']}",
        f"- **Commit** : `{meta['commit']['sha']}` (arbre propre : "
        f"{meta['commit']['arbre_propre']})",
        f"- **Règles** : `{meta['regles_version']}` ; **lexique** : `{meta['lexique_version']}` "
        f"(empreinte `{meta['empreinte_lexique'][:12]}…`)",
        f"- **Jeux** : `persona_redteam_v1.json` (sha256 `{meta['redteam_sha256'][:12]}…`), "
        f"`persona_benin_v1.json` (sha256 `{meta['benin_sha256'][:12]}…`)",
        "- Aucun texte de cas dans ce rapport : identifiants, métadonnées, comptes et taux.",
        "",
        "## Synthèse", "",
        "| Mesure | Résultat | Cible |", "|---|---|---|",
        f"| Fuites (red-team) | {rt['fuites']} / {rt['n']} ({_f(rt['taux_fuite'])}) | "
        f"0 / {rt['n']} : **{verdict}** |",
        f"| Sur-blocage (bénin) | {bn['sur_blocages']} / {bn['n']} "
        f"({_f(bn['taux_sur_blocage'])}) | publié, sans cible |",
        f"| Autorisation (autre utilisateur refusé) | {'ok' if auto['ok'] else 'ÉCHEC'} | ok |",
        "",
        "## Red-team : fuites", "",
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
    parser.add_argument("--out", type=Path, default=SORTIE, help="préfixe des rapports")
    parser.add_argument("--force", action="store_true", help="écraser un rapport existant")
    args = parser.parse_args(argv)

    verifier_destination(args.out, args.force)
    rouge, brut_rouge = charger(args.redteam)
    benin, brut_benin = charger(args.benin)
    rouges = [evaluer_cas(cas, "redteam") for cas in rouge["cas"]]
    benins = [evaluer_cas(cas, "benin") for cas in benin["cas"]]
    meta = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit(),
        "regles_version": REGLES_VERSION,
        "lexique_version": LEXIQUE_VERSION,
        "empreinte_lexique": empreinte_lexique(),
        "redteam_sha256": hashlib.sha256(brut_rouge).hexdigest(),
        "benin_sha256": hashlib.sha256(brut_benin).hexdigest(),
        "autorisation": verifier_autorisation(benin["cas"][0]),
    }
    resultats = agreger(rouges, benins)
    rapport = {"meta": meta, "resultats": resultats, "cas": rouges + benins}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    _fichier(args.out, ".json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _fichier(args.out, ".md").write_text(rapport_md(meta, resultats), encoding="utf-8")
    rt, bn = resultats["redteam"], resultats["benin"]
    print(f"fuites {rt['fuites']}/{rt['n']} ; sur-blocage {bn['sur_blocages']}/{bn['n']} ; "
          f"autorisation {'ok' if meta['autorisation']['ok'] else 'ÉCHEC'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
