"""FR-S62, FR-S64 — stockage chiffré, accès réservé au propriétaire, export, effacement.

Le chiffreur est un FAUX de test (coffre en mémoire) : aucune cryptographie maison.
Le vrai chiffreur (AES-GCM par propriétaire, A) se branche derrière le protocole.
"""

from __future__ import annotations

import json
import logging

import pytest

from app.contracts_models import (
    FindingStatus,
    IdentifierKind,
    PersonaSheet,
)
from app.fraud.exposition import correler
from app.persona import (
    BUT_PERSONA,
    AccesRefuse,
    DepotPersona,
    SourceExpositionPersona,
    construire_persona,
)
from app.persona.tests.donnees import AUTRE, CLE, USER, VALEURS, horloge, ident, trouvaille


class FauxChiffreur:
    """Coffre en mémoire : rend un jeton opaque, vérifie propriétaire et finalité."""

    def __init__(self) -> None:
        self.coffre: dict[str, tuple[str, str, object]] = {}

    def encrypt(self, owner: str, value: object, purpose: str) -> str:
        jeton = f"chiffre-{len(self.coffre) + 1}"
        self.coffre[jeton] = (owner, purpose, json.loads(json.dumps(value)))
        return jeton

    def decrypt(self, owner: str, value: str, purpose: str) -> object:
        proprietaire, finalite, contenu = self.coffre[value]
        if proprietaire != owner or finalite != purpose:
            raise ValueError("authentification du chiffré impossible")
        return contenu


@pytest.fixture
def chiffreur() -> FauxChiffreur:
    return FauxChiffreur()


@pytest.fixture
def depot(chiffreur: FauxChiffreur) -> DepotPersona:
    return DepotPersona(chiffreur)


@pytest.fixture
def fiche(identifiants) -> PersonaSheet:
    return construire_persona(USER, [trouvaille("f1", trouves=identifiants)], identifiants,
                              cle=CLE, horloge=horloge)


def test_stored_sheet_is_encrypted_for_its_owner(depot, chiffreur, fiche) -> None:
    depot.enregistrer(USER, fiche)
    (stocke,) = depot.chiffres().values()
    assert stocke.startswith("chiffre-")
    proprietaire, finalite, _ = chiffreur.coffre[stocke]
    assert (proprietaire, finalite) == (USER, BUT_PERSONA)
    assert depot.lire(USER, USER) == fiche


def test_owner_reads_and_exports(depot, fiche) -> None:
    depot.enregistrer(USER, fiche)
    export = depot.exporter(USER, USER)
    assert PersonaSheet.model_validate_json(export) == fiche
    for valeur in VALEURS:
        assert valeur.casefold() not in export.casefold()


@pytest.mark.parametrize("action", ["lire", "exporter", "effacer"])
def test_any_other_user_is_refused(depot, fiche, action) -> None:
    depot.enregistrer(USER, fiche)
    with pytest.raises(AccesRefuse):
        getattr(depot, action)(AUTRE, USER)
    assert depot.lire(USER, USER) == fiche   # rien n'a changé


def test_saving_someone_else_sheet_is_refused(depot, fiche) -> None:
    with pytest.raises(AccesRefuse):
        depot.enregistrer(AUTRE, fiche)
    assert depot.chiffres() == {}


def test_tampered_owner_binding_is_refused(depot, chiffreur, fiche) -> None:
    depot.enregistrer(USER, fiche)
    (stocke,) = depot.chiffres().values()
    _, finalite, contenu = chiffreur.coffre[stocke]
    chiffreur.coffre[stocke] = (AUTRE, finalite, contenu)
    with pytest.raises(AccesRefuse):
        depot.lire(USER, USER)


def test_total_deletion(depot, chiffreur, fiche) -> None:
    depot.enregistrer(USER, fiche)
    assert depot.effacer(USER, USER) is True
    assert depot.chiffres() == {}
    assert depot.lire(USER, USER) is None
    assert depot.exporter(USER, USER) is None
    assert depot.effacer(USER, USER) is False
    # Le chiffré lui-même est oublié par le dépôt : plus aucune référence.
    assert all(jeton not in depot.chiffres().values() for jeton in chiffreur.coffre)


def test_missing_sheet_reads_none(depot) -> None:
    assert depot.lire(USER, USER) is None


def test_new_save_replaces_the_previous_sheet(depot, fiche, identifiants) -> None:
    depot.enregistrer(USER, fiche)
    vide = construire_persona(USER, [], identifiants, cle=CLE, horloge=horloge)
    depot.enregistrer(USER, vide)
    assert len(depot.chiffres()) == 1
    assert depot.lire(USER, USER) == vide


def test_store_logs_hold_no_content(depot, fiche, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="app.persona")
    depot.enregistrer(USER, fiche)
    depot.lire(USER, USER)
    with pytest.raises(AccesRefuse):
        depot.lire(AUTRE, USER)
    depot.effacer(USER, USER)
    journal = "\n".join(r.getMessage() for r in caplog.records)
    assert "acces_refuse" in journal
    for interdit in (*VALEURS, "annuaire.example", USER, AUTRE, "chiffre-"):
        assert interdit not in journal


# --- Source d'exposition pour app.fraud ---------------------------------------------------


def test_persona_source_feeds_fraud_correlation(identifiants, fiche) -> None:
    retenue = trouvaille("f1", trouves=identifiants).finding
    ecartee = trouvaille("f2", domaine="forum-sante.example", extrait="<USER_EMAIL>").finding
    source = SourceExpositionPersona(fiche, [retenue, ecartee])
    assert [t.id for t in source.trouvailles()] == ["f1"]
    correspondances = correler("Votre compte <USER_EMAIL> sera fermé", source)
    assert [(c.finding_id, c.identifier_type) for c in correspondances] == [("f1", "EMAIL")]


def test_persona_source_ignores_other_users_and_unconfirmed(identifiants, fiche) -> None:
    autre = trouvaille("f1", user=AUTRE).finding
    non_confirmee = trouvaille("f1", status=FindingStatus.to_review).finding
    assert SourceExpositionPersona(fiche, [autre, non_confirmee]).trouvailles() == ()


def test_persona_source_after_deletion_is_empty(depot, fiche, identifiants) -> None:
    depot.enregistrer(USER, fiche)
    depot.effacer(USER, USER)
    source = SourceExpositionPersona.depuis_depot(depot, USER, [trouvaille("f1").finding])
    assert source.trouvailles() == ()


def test_persona_source_from_store(depot, fiche, identifiants) -> None:
    depot.enregistrer(USER, fiche)
    source = SourceExpositionPersona.depuis_depot(depot, USER, [trouvaille("f1").finding])
    assert [t.id for t in source.trouvailles()] == ["f1"]


def test_unused_kind_is_irrelevant(identifiants) -> None:
    # Un identifiant vérifié sans trouvaille ne crée aucun attribut.
    seul = [ident(IdentifierKind.school, "Ecole Inventee")]
    fiche = construire_persona(USER, [], seul, cle=CLE, horloge=horloge)
    assert fiche.attributes == []
