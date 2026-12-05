"""Profil de l'utilisateur déclaré, pour la résolution d'entité.

Agrégat **propre au module** : il regroupe par genre les valeurs vérifiées de
l'utilisateur (nom, e-mail, téléphone, pseudo, ville, employeur, établissement) et
ses adresses précises. On ne touche **pas** au contrat partagé `VerifiedIdentifier`
pour un besoin interne (décision B) : `ProfilUtilisateur` se **construit** à partir
d'une liste de `VerifiedIdentifier`, plus les attributs que le contrat ne porte pas
(adresse, formes de ville/nom supplémentaires).

Noms de variables en anglais, commentaires en français.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.contracts_models import IdentifierKind, VerifiedIdentifier

from .normalisation import normaliser_telephone


@dataclass(frozen=True)
class ProfilUtilisateur:
    """Valeurs vérifiées de l'utilisateur, prêtes pour la comparaison du barème.

    Les téléphones sont déjà normalisés en forme nationale à 8 chiffres. Chaque
    ensemble peut être vide : un critère sans valeur de référence ne s'allume jamais.
    """

    user_id: str
    emails: frozenset[str] = field(default_factory=frozenset)
    phones: frozenset[str] = field(default_factory=frozenset)   # forme nationale 8 chiffres
    handles: frozenset[str] = field(default_factory=frozenset)
    cities: frozenset[str] = field(default_factory=frozenset)
    employers: frozenset[str] = field(default_factory=frozenset)
    schools: frozenset[str] = field(default_factory=frozenset)
    names: frozenset[str] = field(default_factory=frozenset)
    addresses: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def depuis_identifiants(
        cls,
        identifiers: Iterable[VerifiedIdentifier],
        *,
        adresses: Iterable[str] = (),
        villes_supplementaires: Iterable[str] = (),
        noms_supplementaires: Iterable[str] = (),
    ) -> ProfilUtilisateur:
        """Construit le profil à partir des identifiants vérifiés + attributs annexes.

        `adresses`, `villes_supplementaires` et `noms_supplementaires` portent ce que
        le contrat `VerifiedIdentifier` ne décrit pas (adresse précise, graphies de
        ville/nom en arabe non dupliquées dans les identifiants vérifiés).
        """
        par_genre: dict[IdentifierKind, set[str]] = {}
        user_id = ""
        for identifiant in identifiers:
            user_id = user_id or identifiant.user_id
            par_genre.setdefault(identifiant.kind, set()).add(identifiant.value)

        phones_bruts = par_genre.get(IdentifierKind.phone, set())
        phones = {n for n in (normaliser_telephone(v) for v in phones_bruts) if n is not None}

        return cls(
            user_id=user_id,
            emails=frozenset(par_genre.get(IdentifierKind.email, set())),
            phones=frozenset(phones),
            handles=frozenset(par_genre.get(IdentifierKind.handle, set())),
            cities=frozenset(par_genre.get(IdentifierKind.city, set()) | set(villes_supplementaires)),
            employers=frozenset(par_genre.get(IdentifierKind.employer, set())),
            schools=frozenset(par_genre.get(IdentifierKind.school, set())),
            names=frozenset(par_genre.get(IdentifierKind.name, set()) | set(noms_supplementaires)),
            addresses=frozenset(adresses),
        )
