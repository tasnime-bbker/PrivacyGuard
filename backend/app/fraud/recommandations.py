"""Recommandations immédiates et parcours « j'ai déjà cliqué / répondu » (FR-D09).

Règles déterministes, à partir du niveau et des signaux relevés. Le contrat ne
porte que des CODES ; les phrases françaises ci-dessous sont une aide pour le
consommateur (C peut les traduire en AR et EN).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType

from app.contracts_models import FraudSignalName, RecommendationCode, Severity

R = RecommendationCode
S = FraudSignalName

_SIGNAUX_IDENTIFIANTS = frozenset({S.demande_identifiants, S.identifiants_dans_url})
_SIGNAUX_LIEN = frozenset({S.identifiants_dans_url, S.ressemble_marque_connue,
                           S.hote_mixte_ou_idn, S.hote_invalide, S.url_non_chiffree})
_ELEVES = frozenset({Severity.high, Severity.critical})

_IMMEDIATES = {
    Severity.low: (R.verifier_par_canal_officiel,),
    Severity.medium: (R.ne_pas_cliquer, R.ne_pas_repondre, R.verifier_par_canal_officiel),
    Severity.high: (R.ne_pas_cliquer, R.ne_pas_repondre, R.verifier_par_canal_officiel,
                    R.signaler_message, R.supprimer_message),
}
_IMMEDIATES[Severity.critical] = _IMMEDIATES[Severity.high]

PHRASES: Mapping[RecommendationCode, str] = MappingProxyType({
    R.ne_pas_cliquer: "Ne cliquez sur aucun lien et n'ouvrez aucune pièce jointe.",
    R.ne_pas_repondre: "Ne répondez pas et ne communiquez aucune information.",
    R.verifier_par_canal_officiel: (
        "Vérifiez auprès de l'organisation par un canal que vous connaissez déjà "
        "(application officielle, numéro au dos de votre carte), jamais par le message."
    ),
    R.signaler_message: "Signalez le message comme hameçonnage à votre messagerie.",
    R.supprimer_message: "Supprimez le message après l'avoir signalé.",
    R.changer_mot_de_passe: (
        "Changez tout de suite le mot de passe du compte concerné, et partout où vous "
        "l'avez réutilisé."
    ),
    R.activer_double_authentification: "Activez la double authentification sur ce compte.",
    R.deconnecter_sessions: "Déconnectez toutes les sessions ouvertes depuis les paramètres.",
    R.contacter_banque: (
        "Si vous avez payé ou donné vos coordonnées bancaires, appelez votre banque pour "
        "faire opposition."
    ),
    R.analyser_appareil: "Lancez une analyse antivirus de l'appareil utilisé.",
    R.surveiller_comptes: "Surveillez vos comptes et relevés dans les prochains jours.",
})


def _ordonner(codes: set[RecommendationCode]) -> list[RecommendationCode]:
    return [code for code in RecommendationCode if code in codes]


def immediates(niveau: Severity) -> list[RecommendationCode]:
    return list(_IMMEDIATES[niveau])


def deja_clique(niveau: Severity, signaux: Iterable[FraudSignalName]) -> list[RecommendationCode]:
    """Parcours « j'ai déjà cliqué / répondu », toujours non vide."""
    presents = set(signaux)
    codes = {R.surveiller_comptes}
    if presents & _SIGNAUX_IDENTIFIANTS or niveau in _ELEVES:
        codes |= {R.changer_mot_de_passe, R.activer_double_authentification,
                  R.deconnecter_sessions}
    if S.demande_paiement in presents:
        codes.add(R.contacter_banque)
    if presents & _SIGNAUX_LIEN or niveau in _ELEVES:
        codes.add(R.analyser_appareil)
    return _ordonner(codes)
