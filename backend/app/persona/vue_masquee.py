"""Persona MASQUÉE pour la simulation d'hameçonnage (B6) : jetons et codes seulement.

Aucune valeur, aucune référence HMAC, aucun domaine. Les jetons ont exactement la
forme émise par le masquage (`<USER_T>`, `<USER_T_n>`) : la politique d'entrée de
la passerelle LLM les accepte. Ville, employeur et établissement n'ont pas de jeton
de masquage : seule leur PRÉSENCE est signalée.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.contracts_models import (
    AttackerScenarioCode,
    InterestCategory,
    PersonaAttributeKind,
    PersonaSheet,
    ServiceCategory,
)

K = PersonaAttributeKind
JETON_DU_TYPE: dict[PersonaAttributeKind, str] = {
    K.nom: "PERSON",
    K.email: "EMAIL",
    K.telephone: "PHONE",
    K.pseudo: "HANDLE",
}
SANS_JETON = (K.ville, K.employeur, K.etablissement)


@dataclass(frozen=True)
class PersonaMasquee:
    jetons: tuple[str, ...]
    attributs_sans_jeton: tuple[PersonaAttributeKind, ...]
    centres_interet: tuple[InterestCategory, ...]
    services: tuple[ServiceCategory, ...]
    relations: dict[str, int]
    scenarios: tuple[AttackerScenarioCode, ...]

    def en_dict(self) -> dict[str, object]:
        """Données simples (chaînes, entiers) pour `simulation_engine`."""
        return {
            "jetons": list(self.jetons),
            "attributs_sans_jeton": [k.value for k in self.attributs_sans_jeton],
            "centres_interet": [c.value for c in self.centres_interet],
            "services": [s.value for s in self.services],
            "relations": dict(self.relations),
            "scenarios": [s.value for s in self.scenarios],
        }


def vue_masquee(fiche: PersonaSheet) -> PersonaMasquee:
    jetons: list[str] = []
    for kind, type_jeton in JETON_DU_TYPE.items():
        nombre = sum(1 for a in fiche.attributes if a.kind is kind)
        jetons += [f"<USER_{type_jeton}>" if n == 1 else f"<USER_{type_jeton}_{n}>"
                   for n in range(1, nombre + 1)]
    presents = {a.kind for a in fiche.attributes}
    return PersonaMasquee(
        jetons=tuple(jetons),
        attributs_sans_jeton=tuple(k for k in SANS_JETON if k in presents),
        centres_interet=tuple(a.interest for a in fiche.attributes if a.interest is not None),
        services=tuple(a.service for a in fiche.attributes if a.service is not None),
        relations={r.relation_type.value: r.mentions for r in fiche.relations},
        scenarios=tuple(s.code for s in fiche.scenarios),
    )
