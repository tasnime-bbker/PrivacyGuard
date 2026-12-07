"""Branchement fiche persona (B4) -> score d'exposition (B5) : `types_depuis_persona`.

Données fictives du paquet persona (`app.persona.tests.donnees`).
"""

from __future__ import annotations

from app.contracts_models import PersonaAttributeKind, RiskStatus
from app.persona import construire_persona
from app.persona.tests.donnees import CLE, USER, horloge, identifiants_verifies, trouvaille
from app.risk import EntreeRisque, evaluer_risque, types_depuis_persona


def test_types_come_from_the_attributes_proved_by_each_finding() -> None:
    identifiants = identifiants_verifies()
    trouvailles = [trouvaille("f1", trouves=identifiants[:2]),
                   trouvaille("f2", trouves=identifiants[2:3])]
    fiche = construire_persona(USER, trouvailles, identifiants, cle=CLE, horloge=horloge)
    types = types_depuis_persona(fiche)
    assert set(types) == {"f1", "f2"}
    assert PersonaAttributeKind.email in types["f1"]
    assert PersonaAttributeKind.telephone in types["f2"]
    for fid, kinds in types.items():
        attendus = {a.kind for a in fiche.attributes if fid in a.finding_ids}
        assert kinds == attendus


def test_persona_types_feed_the_assessment() -> None:
    identifiants = identifiants_verifies()
    datee = trouvaille("f1", trouves=identifiants[1:2])
    fiche = construire_persona(USER, [datee], identifiants, cle=CLE, horloge=horloge)
    evaluation = evaluer_risque(
        USER, [EntreeRisque(datee.finding, publiee_le=datee.fetched_at)],
        types_persona=types_depuis_persona(fiche), horloge=horloge)
    assert evaluation.status == RiskStatus.ok
    kinds = types_depuis_persona(fiche)["f1"]
    attendus = ["coordonnee"] + [k.value for k in PersonaAttributeKind if k in kinds]
    assert [t.value for t in evaluation.contributions[0].data_types] == attendus
    assert "email" in attendus


def test_empty_sheet_gives_no_type() -> None:
    fiche = construire_persona(USER, [], identifiants_verifies(), cle=CLE, horloge=horloge)
    assert types_depuis_persona(fiche) == {}
