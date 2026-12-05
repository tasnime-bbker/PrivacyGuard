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

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from collections.abc import Callable

from app.contracts_models import ErScore
from app.er import DecisionEr, ProfilUtilisateur, ResultatEr, resoudre_entite

from .adaptateur import CaptureAmont, KindCapture

# Score d'entité synthétique du contenu : ce n'est PAS un score du barème (voir le
# docstring). Les valeurs sont choisies pour rester dans la bonne bande si on les
# relisait avec `app.er.decider` (≥0,85 confirme ; 0,50–0,85 a_revoir).
_PROBA_CONTENU = {DecisionEr.confirme: 1.0, DecisionEr.a_revoir: 0.6}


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

    - `discovery` : barème ER tel quel (`app.er.resoudre_entite`), rien ne change ;
    - `content`   : décision héritée du statut du profil d'origine (provenance). Le
      `ResultatEr` rendu porte un `ErScore` **marqué provenance** (`signals`), qui
      n'est pas un score du barème ; seul `.decision` est consommé en aval (risque).
    """
    if amont.kind is KindCapture.discovery:
        return resolveur(amont.capture, profil)

    decision = decision_par_provenance(amont.provenance_statut)
    return ResultatEr(
        er=ErScore(probability=_PROBA_CONTENU[decision], signals={"provenance": 1.0}),
        decision=decision,
        contributions=(),
    )
