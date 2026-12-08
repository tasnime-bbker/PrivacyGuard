"""FR-S73 — historique des évaluations d'exposition, comparaison, rapport mensuel.

- `DepotRisque` : l'historique chiffré d'un utilisateur, sur le modèle de
  `DepotPersona`. Le chiffrement passe par le même protocole `Chiffreur` (A,
  AES-GCM par propriétaire), aucune cryptographie maison. Le dépôt est réservé au
  propriétaire, exportable, et son effacement est total.
- `comparer(avant, apres)` : écarts de score, global et par scénario, et
  trouvailles apparues ou disparues.
- `RapportMensuel` : une simple structure de données, faite de codes et de chiffres.
  Le déclenchement mensuel revient à A (A4), le rendu à C (Q10).

Le journal ne contient que des motifs codés, jamais d'identifiant.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from app.contracts_models import (
    RiskActionCode,
    RiskAssessment,
    RiskLevel,
    RiskScenario,
)
from app.persona.stockage import AccesRefuse, Chiffreur

BUT_RISQUE = "risk-assessment-v1"   # finalité liée au chiffré (données authentifiées)
_journal = logging.getLogger("app.risk")


class DepotRisque:
    """Historique chiffré ; lecture, export et effacement par le seul propriétaire."""

    def __init__(self, chiffreur: Chiffreur) -> None:
        self._chiffreur = chiffreur
        self._chiffres: dict[str, list[str]] = {}

    @staticmethod
    def _autoriser(demandeur: str, user_id: str) -> None:
        if not demandeur or demandeur != user_id:
            _journal.warning("risque: accès refusé (acces_refuse)")
            raise AccesRefuse("acces_refuse")

    def enregistrer(self, demandeur: str, evaluation: RiskAssessment) -> None:
        """Chiffre et ajoute l'évaluation à l'historique de son propriétaire."""
        self._autoriser(demandeur, evaluation.user_id)
        self._chiffres.setdefault(evaluation.user_id, []).append(self._chiffreur.encrypt(
            evaluation.user_id, evaluation.model_dump(mode="json"), BUT_RISQUE))
        _journal.info("risque: évaluation enregistrée")

    def historique(self, demandeur: str, user_id: str) -> list[RiskAssessment]:
        """Toutes les évaluations du propriétaire, de la plus ancienne à la plus récente."""
        self._autoriser(demandeur, user_id)
        evaluations = []
        for chiffre in self._chiffres.get(user_id, []):
            try:
                contenu = self._chiffreur.decrypt(user_id, chiffre, BUT_RISQUE)
            except Exception:
                _journal.warning("risque: accès refusé (dechiffrement_impossible)")
                raise AccesRefuse("dechiffrement_impossible") from None
            evaluation = RiskAssessment.model_validate_json(json.dumps(contenu))
            if evaluation.user_id != user_id:
                _journal.warning("risque: accès refusé (proprietaire_incoherent)")
                raise AccesRefuse("proprietaire_incoherent")
            evaluations.append(evaluation)
        _journal.info("risque: historique lu")
        return sorted(evaluations, key=lambda e: e.assessed_at)

    def derniere(self, demandeur: str, user_id: str) -> RiskAssessment | None:
        evaluations = self.historique(demandeur, user_id)
        return evaluations[-1] if evaluations else None

    def exporter(self, demandeur: str, user_id: str) -> str | None:
        """Export de l'historique en JSON (liste d'objets I-11 partie risque)."""
        evaluations = self.historique(demandeur, user_id)
        if not evaluations:
            return None
        _journal.info("risque: historique exporté")
        return json.dumps([e.model_dump(mode="json") for e in evaluations],
                          ensure_ascii=False, indent=2)

    def effacer(self, demandeur: str, user_id: str) -> int:
        """Effacement total de l'historique. Rend le nombre d'évaluations effacées."""
        self._autoriser(demandeur, user_id)
        nombre = len(self._chiffres.pop(user_id, []))
        _journal.info("risque: historique effacé" if nombre
                      else "risque: aucun historique à effacer")
        return nombre

    def chiffres(self) -> dict[str, list[str]]:
        """Copie du contenu stocké (chiffrés seulement), pour l'inspection et les tests."""
        return {user: list(chiffres) for user, chiffres in self._chiffres.items()}


# --- Comparaison --------------------------------------------------------------------------
@dataclass(frozen=True)
class EcartScenario:
    scenario: RiskScenario
    avant: int
    apres: int
    ecart: int


@dataclass(frozen=True)
class ComparaisonRisque:
    """Évolution entre deux évaluations du même utilisateur."""

    ecart_global: int
    ecarts_scenarios: tuple[EcartScenario, ...]
    apparues: tuple[str, ...]    # identifiants opaques, triés
    disparues: tuple[str, ...]
    meme_bareme: bool            # faux : les scores ne sont pas comparables tels quels


def comparer(avant: RiskAssessment, apres: RiskAssessment) -> ComparaisonRisque:
    if avant.user_id != apres.user_id:
        raise ValueError("comparaison de deux utilisateurs refusée")
    if apres.assessed_at < avant.assessed_at:
        raise ValueError("évaluations dans le désordre : `avant` doit précéder `apres`")
    ids_avant = {c.finding_id for c in avant.contributions}
    ids_apres = {c.finding_id for c in apres.contributions}
    return ComparaisonRisque(
        ecart_global=apres.global_score - avant.global_score,
        ecarts_scenarios=tuple(
            EcartScenario(a.scenario, a.score, b.score, b.score - a.score)
            for a, b in zip(avant.scenarios, apres.scenarios, strict=True)),
        apparues=tuple(sorted(ids_apres - ids_avant)),
        disparues=tuple(sorted(ids_avant - ids_apres)),
        meme_bareme=avant.bareme_version == apres.bareme_version,
    )


# --- Rapport mensuel ------------------------------------------------------------------------
@dataclass(frozen=True)
class RapportMensuel:
    """Données du rapport mensuel (FR-S73) : codes et chiffres, aucun texte."""

    user_id: str
    mois: str                    # « AAAA-MM »
    bareme_version: str          # celui de la dernière évaluation du mois
    evaluations: int
    score_debut: int
    score_fin: int
    niveau_fin: RiskLevel
    comparaison: ComparaisonRisque
    action_prioritaire: tuple[RiskActionCode, float] | None   # (code, gain)

    @property
    def apparues(self) -> int:
        return len(self.comparaison.apparues)

    @property
    def disparues(self) -> int:
        return len(self.comparaison.disparues)

    def en_dict(self) -> dict:
        """Forme JSON pour A et C : des comptes, pas d'identifiant de trouvaille."""
        return {
            "user_id": self.user_id,
            "mois": self.mois,
            "bareme_version": self.bareme_version,
            "evaluations": self.evaluations,
            "score_debut": self.score_debut,
            "score_fin": self.score_fin,
            "niveau_fin": self.niveau_fin.value,
            "ecart_global": self.comparaison.ecart_global,
            "ecarts_scenarios": [
                {**asdict(e), "scenario": e.scenario.value}
                for e in self.comparaison.ecarts_scenarios],
            "apparues": self.apparues,
            "disparues": self.disparues,
            "meme_bareme": self.comparaison.meme_bareme,
            "action_prioritaire": (None if self.action_prioritaire is None else
                                   {"code": self.action_prioritaire[0].value,
                                    "gain": self.action_prioritaire[1]}),
        }


def construire_rapport_mensuel(user_id: str, annee: int, mois: int,
                               evaluations: Sequence[RiskAssessment]
                               ) -> RapportMensuel | None:
    """Rapport du mois (UTC) : première et dernière évaluation du mois. None si aucune."""
    if not 1 <= mois <= 12:
        raise ValueError("mois invalide")
    if any(e.user_id != user_id for e in evaluations):
        raise ValueError("évaluation d'un autre utilisateur refusée")
    du_mois = sorted((e for e in evaluations
                      if (e.assessed_at.year, e.assessed_at.month) == (annee, mois)),
                     key=lambda e: e.assessed_at)
    if not du_mois:
        return None
    debut, fin = du_mois[0], du_mois[-1]
    premiere = fin.actions[0] if fin.actions else None
    return RapportMensuel(
        user_id=user_id,
        mois=f"{annee:04d}-{mois:02d}",
        bareme_version=fin.bareme_version,
        evaluations=len(du_mois),
        score_debut=debut.global_score,
        score_fin=fin.global_score,
        niveau_fin=fin.level,
        comparaison=comparer(debut, fin),
        action_prioritaire=None if premiere is None else (premiere.code, premiere.gain),
    )
