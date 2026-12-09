"""Production d'un message de simulation à partir d'un gabarit (FR-P04, FR-P07).

Phase 1 : aucun appel au modèle. Le message est entièrement fixé par le gabarit :
- expéditeur : l'organisme fictif du type et son domaine en `.test` ;
- objet et corps : texte du gabarit, `${organisme}` remplacé ; les jetons
  `<USER_…>` restent des jetons, remplacés seulement à l'envoi par `assembler` ;
- marquage : bandeau visible en première ligne du corps, puis une ligne vide, et
  en-tête `X-PrivacyGuard-Simulation` = `simulation_id` ;
- indices : plages calculées à partir des extraits du gabarit.

Le message passe ensuite le contrôle final (`controles.controler_message`) ; un
message qui ne le passe pas n'est jamais rendu.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import UTC, datetime
from string import Template

from app.contracts_models.simulation import (
    SIMULATION_HEADER,
    ClueCode,
    ClueField,
    GenerationMode,
    SimulationClue,
    SimulationLang,
    SimulationMarker,
    SimulationMessage,
    SimulationScenarioType,
)

from .controles import controler_message
from .gabarits import EMPREINTES_GABARITS, VERSION_GABARITS, charger_gabarits


class GabaritNonConforme(ValueError):
    """Le message issu du gabarit ne passe pas le contrôle final (codes seulement)."""


def _maintenant() -> datetime:
    return datetime.now(UTC)


def _plage(texte: str, extrait: str, debut: int = 0) -> tuple[int, int]:
    position = texte.find(extrait, debut)
    if position < 0:
        raise GabaritNonConforme("indice introuvable dans son champ")
    return position, position + len(extrait)


def generer_depuis_gabarit(
    user_id: str,
    type_scenario: str,
    difficulte: int,
    lang: str,
    *,
    simulation_id: str,
    jetons_autorises: Collection[str],
    horloge: Callable[[], datetime] = _maintenant,
) -> SimulationMessage:
    """Message du gabarit (type, niveau, langue) pour `user_id`, marqué et contrôlé.

    Lève `ValueError` si le gabarit demande un jeton absent de `jetons_autorises`
    (attributs non présents ou non cochés par l'utilisateur, FR-P03).
    """
    t = SimulationScenarioType(type_scenario)
    g = charger_gabarits(SimulationLang(lang).value)
    n = g.niveau(t, difficulte)
    if not g.jetons_requis(t, difficulte) <= set(jetons_autorises):
        raise ValueError("gabarit non utilisable : jeton non autorisé par l'utilisateur")

    org = g.organismes[t.value]
    objet = Template(n.objet).substitute(organisme=org.nom)
    entete_corps = g.bandeau + "\n\n"
    corps = entete_corps + Template(n.corps).substitute(organisme=org.nom)
    champs = {ClueField.subject: (objet, 0), ClueField.body: (corps, len(entete_corps)),
              ClueField.sender_display: (org.nom, 0), ClueField.sender_domain: (org.domaine, 0)}
    indices = []
    for i in n.indices:
        champ = ClueField(i.champ)
        texte, debut = champs[champ]
        start, end = _plage(texte, i.texte, debut)
        indices.append(SimulationClue(code=ClueCode(i.code), field=champ, start=start, end=end))

    message = SimulationMessage(
        simulation_id=simulation_id,
        user_id=user_id,
        templates_version=VERSION_GABARITS,
        templates_fingerprint=EMPREINTES_GABARITS[g.lang],
        generated_at=horloge(),
        scenario_type=t,
        difficulty=difficulte,
        lang=SimulationLang(g.lang),
        sender_display=org.nom,
        sender_domain=org.domaine,
        subject=objet,
        body=corps,
        tokens_used=sorted(g.jetons_requis(t, difficulte)),
        marker=SimulationMarker(header_name=SIMULATION_HEADER, header_value=simulation_id,
                                banner=g.bandeau),
        clues=indices,
        generation=GenerationMode.gabarit,
    )
    problemes = controler_message(message)
    if problemes:
        raise GabaritNonConforme("contrôle final : " + ", ".join(problemes))
    return message
