"""Débrief annoté d'une simulation (FR-P09), en codes seulement.

Aucun appel au modèle, aucun texte libre : l'issue est un `DebriefOutcome`, les cases
cochées sont des triplets `(ClueCode, ClueField, début)` pris tels quels (aucune
conversion de type), et le débrief ne contient que des codes que C traduit. Rien de
ce que l'utilisateur a pu taper n'est reçu ni stocké ; rien n'est journalisé.

États des indices :
- sans cases cochées (`source=evenement`) : déduits de l'issue (`STATE_FROM_EVENT`) :
  signale → repere, clique → manque, ignore → non_evalue ;
- avec cases cochées (`source=coches`) : repere si l'indice `(code, champ, début)` est
  coché, sinon manque. Un indice coché absent du message est refusé (`ValueError`).
Les indices du débrief sont ceux du message : même ordre, mêmes plages.

Recommandations : table figée `debrief-v1`, codes de B7 (`RecommendationCode`), sans
doublon, dans un ordre fixe ; elles ne dépendent que de l'issue et des indices du
message, jamais des cases cochées.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable

from app.contracts_models import RecommendationCode
from app.contracts_models.simulation import (
    STATE_FROM_EVENT,
    ClueCode,
    ClueField,
    ClueState,
    DebriefClue,
    DebriefOutcome,
    DebriefSource,
    SimulationDebrief,
    SimulationMessage,
)

VERSION_DEBRIEF = "debrief-v1"

R = RecommendationCode
O_ = DebriefOutcome

# --- Table figée debrief-v1 -------------------------------------------------------------------------
TOUJOURS: tuple[RecommendationCode, ...] = (R.verifier_par_canal_officiel,)
PAR_ISSUE: dict[DebriefOutcome, tuple[RecommendationCode, ...]] = {
    O_.signale: (R.signaler_message, R.supprimer_message),
    O_.ignore: (R.signaler_message, R.supprimer_message),
    O_.clique: (R.ne_pas_cliquer,),
}
# Après un clic seulement, dans cet ordre : (indices déclencheurs, recommandations).
APRES_CLIC: tuple[tuple[frozenset[ClueCode], tuple[RecommendationCode, ...]], ...] = (
    (frozenset({ClueCode.demande_identifiants}),
     (R.changer_mot_de_passe, R.activer_double_authentification, R.deconnecter_sessions)),
    (frozenset({ClueCode.demande_paiement}),
     (R.contacter_banque, R.surveiller_comptes)),
    (frozenset({ClueCode.piece_jointe_inattendue, ClueCode.code_qr_inattendu}),
     (R.analyser_appareil,)),
)


def _issue(outcome: object) -> DebriefOutcome:
    if isinstance(outcome, DebriefOutcome):
        return outcome
    if isinstance(outcome, str) and outcome in {o.value for o in DebriefOutcome}:
        return DebriefOutcome(outcome)
    raise ValueError("issue hors vocabulaire")


def recommandations(outcome: DebriefOutcome,
                    codes: Iterable[ClueCode]) -> list[RecommendationCode]:
    """Recommandations de la table `debrief-v1` pour une issue et les indices du message."""
    issue = _issue(outcome)
    presents = set(codes)
    if any(not isinstance(c, ClueCode) for c in presents):
        raise ValueError("indice hors vocabulaire")
    resultat = list(TOUJOURS) + list(PAR_ISSUE[issue])
    if issue is DebriefOutcome.clique:
        for declencheurs, recos in APRES_CLIC:
            if presents & declencheurs:
                resultat += recos
    sans_doublon: list[RecommendationCode] = []
    for r in resultat:
        if r not in sans_doublon:
            sans_doublon.append(r)
    return sans_doublon


def _cle_cochee(coche: object) -> tuple[ClueCode, ClueField, int]:
    """Triplet coché, sans conversion : (ClueCode, ClueField, entier ≥ 0)."""
    if not (isinstance(coche, tuple) and len(coche) == 3):
        raise ValueError("case cochée : triplet (code, champ, début) attendu")
    code, champ, debut = coche
    if not isinstance(code, ClueCode) or not isinstance(champ, ClueField):
        raise ValueError("case cochée : code ou champ hors vocabulaire")
    if not isinstance(debut, int) or isinstance(debut, bool) or debut < 0:
        raise ValueError("case cochée : début entier attendu")
    return code, champ, debut


def construire_debrief(
    message: SimulationMessage,
    outcome: DebriefOutcome,
    indices_coches: Collection[tuple[ClueCode, ClueField, int]] | None = None,
) -> SimulationDebrief:
    """Débrief du message pour une issue, déduit de l'événement ou des cases cochées."""
    if not isinstance(message, SimulationMessage):
        raise TypeError("seul un SimulationMessage est accepté")
    issue = _issue(outcome)
    cles_message = [(c.code, c.field, c.start) for c in message.clues]

    if indices_coches is None:
        source = DebriefSource.evenement
        etats = [STATE_FROM_EVENT[issue]] * len(cles_message)
    else:
        if isinstance(indices_coches, str | bytes) or not isinstance(indices_coches, Iterable):
            raise ValueError("cases cochées : collection de triplets attendue")
        coches = {_cle_cochee(c) for c in indices_coches}
        if not coches <= set(cles_message):
            raise ValueError("case cochée : indice absent du message")
        source = DebriefSource.coches
        etats = [ClueState.repere if k in coches else ClueState.manque for k in cles_message]

    return SimulationDebrief(
        simulation_id=message.simulation_id,
        outcome=issue,
        source=source,
        clues=[DebriefClue(code=c.code, field=c.field, start=c.start, end=c.end, state=e)
               for c, e in zip(message.clues, etats, strict=True)],
        recommendations=recommandations(issue, (c.code for c in message.clues)),
    )
