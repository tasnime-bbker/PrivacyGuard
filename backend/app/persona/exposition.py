"""Source d'exposition pour l'analyse de fraude (`app.fraud.SourceExposition`).

Satisfait le protocole `trouvailles() -> Sequence[Finding]` sans modifier `app.fraud`
(typage structurel, aucun import). Ne rend que les trouvailles RETENUES par la fiche :
confirmées, de l'utilisateur, citées comme preuve d'un attribut. Une trouvaille
écartée pour catégorie particulière n'en sort donc jamais. Sans fiche (jamais
construite ou effacée) : aucune trouvaille.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.contracts_models import Finding, FindingStatus, PersonaSheet

from .stockage import DepotPersona


class SourceExpositionPersona:
    def __init__(self, fiche: PersonaSheet | None, trouvailles: Sequence[Finding]) -> None:
        if fiche is None:
            self._liste: tuple[Finding, ...] = ()
            return
        preuves = {fid for attribut in fiche.attributes for fid in attribut.finding_ids}
        self._liste = tuple(sorted(
            (t for t in trouvailles if t.id in preuves and t.user_id == fiche.user_id
             and t.status is FindingStatus.confirmed),
            key=lambda t: t.id))

    @classmethod
    def depuis_depot(cls, depot: DepotPersona, user_id: str,
                     trouvailles: Sequence[Finding]) -> SourceExpositionPersona:
        """Source de l'utilisateur, lue dans son dépôt (en son nom)."""
        return cls(depot.lire(user_id, user_id), trouvailles)

    def trouvailles(self) -> Sequence[Finding]:
        return self._liste
