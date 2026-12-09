"""Journal des réponses « c'est moi / pas moi » de l'espace d'analyse.

Reprend `JournalDecisionsFichier` (une ligne JSON par réponse, sans texte) et ajoute
l'effacement des réponses d'un utilisateur, à appeler quand A efface un compte
(voir README.md, « Effacement »).
"""

from __future__ import annotations

import os
import threading

from app.er import JournalDecisionsFichier, ReponseUtilisateur


class JournalAnalyse(JournalDecisionsFichier):
    """Journal fichier, protégé par un verrou, avec effacement par utilisateur."""

    _verrou = threading.Lock()

    def enregistrer(self, reponse: ReponseUtilisateur) -> None:
        with self._verrou:
            super().enregistrer(reponse)

    def effacer(self, user_id: str) -> int:
        """Retire toutes les réponses de `user_id`. Rend le nombre de lignes retirées."""
        with self._verrou:
            if not self._chemin.exists():
                return 0
            gardees, retirees = [], 0
            for ligne in self._chemin.read_text(encoding="utf-8").splitlines():
                if not ligne.strip():
                    continue
                if ReponseUtilisateur.model_validate_json(ligne).user_id == user_id:
                    retirees += 1
                else:
                    gardees.append(ligne)
            temporaire = self._chemin.with_suffix(".tmp")
            temporaire.write_text("".join(f"{ligne}\n" for ligne in gardees), encoding="utf-8")
            os.replace(temporaire, self._chemin)
            return retirees
