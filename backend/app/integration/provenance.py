"""Décision d'entité par PROVENANCE pour les captures de contenu.

Le barème d'ER (`app.er`) répond à « est-ce bien cette personne, ou un homonyme ? ».
Cette question ne se pose que pour la **découverte** (trouvée en cherchant la
personne ailleurs). Pour le **contenu**, scrapé du profil même du sujet, l'identité
vient de la **provenance** — le statut du profil d'origine — et **pas du texte** :
un post écrit par la personne sur son mur ne contient ni son e-mail ni son pseudo,
et le barème (nom = poids 0) le rejetterait à tort.

On n'appelle donc pas le barème pour le contenu, et on **ne le modifie pas** : sa
mesure (0 fausse confirmation, 104/104 homonymes rejetés) reste valable telle quelle.
La règle de provenance vit ici, à la frontière, pas dans le barème.

**Jamais `confirme` par défaut** : un profil encore en attente de confirmation donne
`a_revoir`.

**Règle « nom_seul »** (découverte) : une capture que le barème rejette mais qui
contient au moins un MOT ENTIER du nom vérifié (casse et accents ignorés ; particules
et mots d'une lettre exclus) devient `a_revoir`, avec le signal `nom_seul` et une
probabilité 0,0 : elle est montrée à l'utilisateur (« ce peut être un homonyme ») mais
ne compte pas dans le risque tant qu'il ne l'a pas confirmée. Confirmée, elle prend
`PROBA_NOM_SEUL_CONFIRME`. Le barème, lui, reste intact.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable

from app.contracts_models import ErScore
from app.er import DecisionEr, ProfilUtilisateur, ResultatEr, resoudre_entite

from .adaptateur import CaptureAmont, KindCapture

# Score d'entité synthétique du contenu : ce n'est PAS un score du barème (voir le
# docstring). Les valeurs sont choisies pour rester dans la bonne bande si on les
# relisait avec `app.er.decider` (≥0,85 confirme ; 0,50–0,85 a_revoir).
_PROBA_CONTENU = {DecisionEr.confirme: 1.0, DecisionEr.a_revoir: 0.6}

SIGNAL_NOM_SEUL = "nom_seul"
# Probabilité d'une trouvaille nom_seul que l'utilisateur a confirmée (« c'est moi »).
PROBA_NOM_SEUL_CONFIRME = 0.85
# Particules de nom trop courantes pour désigner quelqu'un à elles seules.
PARTICULES = frozenset({"de", "du", "des", "la", "le", "el", "ben", "bin", "bou", "van",
                        "von", "di", "da", "al"})
_MOT = re.compile(r"[^\W_]+")


def _sans_accents(texte: str) -> str:
    """Minuscules sans diacritiques (NFD, marques combinantes retirées)."""
    decompose = unicodedata.normalize("NFD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c)).casefold()


def mots_du_nom(noms: Iterable[str]) -> tuple[str, ...]:
    """Mots significatifs des noms vérifiés, dans leur graphie d'origine, sans doublon.

    Exclus : les mots d'une lettre (initiales) et les `PARTICULES`. Ordre stable.
    """
    vus: set[str] = set()
    mots: list[str] = []
    for nom in sorted(noms):
        for mot in _MOT.findall(nom):
            cle = _sans_accents(mot)
            if len(cle) < 2 or cle in PARTICULES or cle in vus:
                continue
            vus.add(cle)
            mots.append(mot)
    return tuple(mots)


def contient_mot_du_nom(texte: str, noms: Iterable[str]) -> bool:
    """Le texte contient-il un mot ENTIER du nom ? Casse et accents ignorés.

    Seuls les caractères alphanumériques « collent » : « Linae » ou « Lina2 » ne
    correspondent pas à « Lina », « lina_testeur » si.
    """
    plat = _sans_accents(texte)
    for mot in mots_du_nom(noms):
        motif = rf"(?<![^\W_]){re.escape(_sans_accents(mot))}(?![^\W_])"
        if re.search(motif, plat):
            return True
    return False


def decision_par_provenance(statut: str | None) -> DecisionEr:
    """Profil `confirmed` → `confirme` ; `needs_confirmation` ou inconnu → `a_revoir`.

    Jamais `confirme` par défaut : l'absence d'un statut explicite « confirmé » vaut
    « à revoir ».
    """
    return DecisionEr.confirme if statut == "confirmed" else DecisionEr.a_revoir


def resoudre_entite_amont(
    amont: CaptureAmont,
    profil: ProfilUtilisateur,
    *,
    resolveur: Callable[..., ResultatEr] = resoudre_entite,
) -> ResultatEr:
    """Décision d'entité d'une capture amont, selon son origine.

    - `discovery` : barème ER tel quel (`app.er.resoudre_entite`) ; s'il rejette une
      capture qui porte un mot du nom vérifié, règle `nom_seul` (`a_revoir`, p = 0,0) ;
    - `content`   : décision héritée du statut du profil d'origine (provenance). Le
      `ResultatEr` rendu porte un `ErScore` **marqué provenance** (`signals`), qui
      n'est pas un score du barème ; seul `.decision` est consommé en aval (risque).
    """
    if amont.kind is KindCapture.discovery:
        resultat = resolveur(amont.capture, profil)
        texte = f"{amont.capture.title}\n{amont.capture.raw_text}"
        if resultat.decision is DecisionEr.rejete and contient_mot_du_nom(texte, profil.names):
            return ResultatEr(er=ErScore(probability=0.0, signals={SIGNAL_NOM_SEUL: 1.0}),
                              decision=DecisionEr.a_revoir,
                              contributions=resultat.contributions)
        return resultat

    decision = decision_par_provenance(amont.provenance_statut)
    return ResultatEr(
        er=ErScore(probability=_PROBA_CONTENU[decision], signals={"provenance": 1.0}),
        decision=decision,
        contributions=(),
    )
