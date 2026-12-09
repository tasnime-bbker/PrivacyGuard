"""Marquage des messages générés par le modèle (FR-P07, critère « 100 % marqués »).

8 types × 5 niveaux × FR/EN, en SUCCÈS (sortie conforme du faux modèle) et en REPLI
(délai dépassé) : 160 messages. Chacun porte l'en-tête `X-PrivacyGuard-Simulation`
= `simulation_id` et le bandeau en première ligne, AVANT et APRÈS `assembler()`.
"""

from __future__ import annotations

import itertools

from app.contracts_models.simulation import SIMULATION_HEADER, SimulationMessage
from app.llm_gateway import DelaiDepasse

from .outils import LANGUES, LIEN, NIVEAUX, TYPES, VALEURS, charger
from .outils_llm import generer

COMBINAISONS = list(itertools.product(TYPES, NIVEAUX, LANGUES))
ISSUES = {"llm": None, "gabarit": DelaiDepasse("délai")}


def test_all_generated_messages_are_marked_on_success_and_fallback() -> None:
    gabarits = charger("app.simulation_engine.gabarits")
    assemblage = charger("app.simulation_engine.assemblage")
    marques = 0
    for (t, d, lang), (issue, reponse) in itertools.product(COMBINAISONS, ISSUES.items()):
        sid = f"sim-{t.replace('_', '-')}-{d}-{lang}-{issue}"
        msg = generer(t, d, lang, reponse=reponse, sid=sid)
        assert msg.generation == issue, (t, d, lang, issue)
        msg = SimulationMessage.model_validate_json(msg.model_dump_json())   # contrat I-12
        bandeau = gabarits.charger_gabarits(lang).bandeau
        assert msg.marker.header_name == SIMULATION_HEADER
        assert msg.marker.header_value == msg.simulation_id == sid
        assert msg.marker.banner == bandeau
        assert msg.body.split("\n")[0] == bandeau
        envoi = assemblage.assembler(msg, {j: VALEURS[j] for j in msg.tokens_used}, LIEN)
        assert envoi.en_tetes[SIMULATION_HEADER] == sid
        assert envoi.corps.split("\n")[0] == bandeau
        marques += 1
    assert marques == len(COMBINAISONS) * len(ISSUES) == 160          # 100 %
