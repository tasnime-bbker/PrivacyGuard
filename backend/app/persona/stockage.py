"""FR-S62, FR-S64 — fiche chiffrée, réservée à son propriétaire, exportable, effaçable.

Le chiffrement n'est PAS fait ici : il passe par un `Chiffreur`, protocole qui a la
même signature que `encrypt` / `decrypt` de A (`services/scan_archive.py`,
AES-GCM avec une clé dérivée par propriétaire). Aucune cryptographie maison. Le
branchement réel et les routes (GET/DELETE /persona, export) relèvent de A ou C :
voir `docs/contrats/notes-changement-I-11.md`.

Le dépôt en mémoire ne garde QUE le chiffré. Toute action d'un autre utilisateur
que le propriétaire est refusée et journalisée par un motif codé, sans identifiant.
"""

from __future__ import annotations

import json
import logging
from typing import Protocol

from app.contracts_models import PersonaSheet

BUT_PERSONA = "persona-sheet-v1"   # finalité liée au chiffré (données authentifiées)
_journal = logging.getLogger("app.persona")


class Chiffreur(Protocol):
    """Même signature que `ScanArchive.encrypt` / `decrypt` (A)."""

    def encrypt(self, owner: str, value: object, purpose: str) -> str: ...

    def decrypt(self, owner: str, value: str, purpose: str) -> object: ...


class AccesRefuse(PermissionError):
    """Action refusée : demandeur autre que le propriétaire, ou chiffré invalide."""


class DepotPersona:
    """Une fiche chiffrée par utilisateur ; lecture, export et effacement par lui seul."""

    def __init__(self, chiffreur: Chiffreur) -> None:
        self._chiffreur = chiffreur
        self._chiffres: dict[str, str] = {}

    @staticmethod
    def _autoriser(demandeur: str, user_id: str) -> None:
        if not demandeur or demandeur != user_id:
            _journal.warning("persona: accès refusé (acces_refuse)")
            raise AccesRefuse("acces_refuse")

    def enregistrer(self, demandeur: str, fiche: PersonaSheet) -> None:
        """Chiffre et remplace la fiche du demandeur (qui doit en être le propriétaire)."""
        self._autoriser(demandeur, fiche.user_id)
        self._chiffres[fiche.user_id] = self._chiffreur.encrypt(
            fiche.user_id, fiche.model_dump(mode="json"), BUT_PERSONA)
        _journal.info("persona: fiche enregistrée")

    def lire(self, demandeur: str, user_id: str) -> PersonaSheet | None:
        self._autoriser(demandeur, user_id)
        chiffre = self._chiffres.get(user_id)
        if chiffre is None:
            return None
        try:
            contenu = self._chiffreur.decrypt(user_id, chiffre, BUT_PERSONA)
        except Exception:
            _journal.warning("persona: accès refusé (dechiffrement_impossible)")
            raise AccesRefuse("dechiffrement_impossible") from None
        fiche = PersonaSheet.model_validate_json(json.dumps(contenu))
        if fiche.user_id != user_id:
            _journal.warning("persona: accès refusé (proprietaire_incoherent)")
            raise AccesRefuse("proprietaire_incoherent")
        return fiche

    def exporter(self, demandeur: str, user_id: str) -> str | None:
        """Export FR-S64 : la fiche du propriétaire en JSON (contrat I-11)."""
        fiche = self.lire(demandeur, user_id)
        if fiche is None:
            return None
        _journal.info("persona: fiche exportée")
        return fiche.model_dump_json(indent=2)

    def effacer(self, demandeur: str, user_id: str) -> bool:
        """Effacement total : le chiffré est retiré du dépôt. Vrai si une fiche existait."""
        self._autoriser(demandeur, user_id)
        existait = self._chiffres.pop(user_id, None) is not None
        _journal.info("persona: fiche effacée" if existait else "persona: aucune fiche à effacer")
        return existait

    def chiffres(self) -> dict[str, str]:
        """Copie du contenu stocké (chiffrés seulement), pour l'inspection et les tests."""
        return dict(self._chiffres)
