"""Lance le travailleur d'analyse dans un sous-processus, en arrière-plan.

Codes d'erreur rendus (jamais de texte du sous-processus) :
- `MASQUAGE_INDISPONIBLE` : le masquage n'est pas installé ;
- `DELAI_DEPASSE` : le travailleur a dépassé le délai, il est arrêté ;
- `ANALYSE_ECHOUEE` : plantage, sortie illisible ou mal formée.

Les lignes `{"repli": "<NomErreur>"}` du travailleur sont comptées, puis journalisées
par motif (un nom de classe d'erreur, jamais de texte).
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .chaine import Progression, ResultatAnalyse
from .travailleur import CODE_MASQUAGE_INDISPONIBLE, lire_sortie

DOSSIER_BACKEND = Path(__file__).resolve().parents[2]
DELAI_DEFAUT_S = 30 * 60.0  # le classement prend plusieurs secondes par document

Fin = Callable[[ResultatAnalyse | None, str | None], None]

_journal = logging.getLogger(__name__)
_MOTIF = re.compile(r"[A-Za-z]{1,64}")


class LanceurSousProcessus:
    def __init__(self, *, commande: list[str] | None = None, delai_s: float = DELAI_DEFAUT_S,
                 dossier: Path = DOSSIER_BACKEND) -> None:
        self.commande = commande or [sys.executable, "-m", "app.api_analyse.travailleur"]
        self.delai_s = delai_s
        self.dossier = dossier

    def lancer(self, entree: dict[str, Any], *, progression: Progression, fin: Fin) -> None:
        """Démarre l'analyse dans un fil ; `fin(resultat, erreur)` est appelé à la fin."""
        def travail() -> None:
            resultat, erreur = self.executer(entree, progression=progression)
            fin(resultat, erreur)

        threading.Thread(target=travail, name="analyse-b", daemon=True).start()

    def executer(self, entree: dict[str, Any], *,
                 progression: Progression) -> tuple[ResultatAnalyse | None, str | None]:
        processus = subprocess.Popen(  # noqa: S603 - commande fixe, sans entrée utilisateur
            self.commande, cwd=self.dossier, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        replis: Counter[str] = Counter()
        lecteur = threading.Thread(target=_lire_progression,
                                   args=(processus.stderr, progression, replis), daemon=True)
        lecteur.start()
        depasse = threading.Event()

        def arreter() -> None:
            depasse.set()
            processus.kill()

        minuterie = threading.Timer(self.delai_s, arreter)
        minuterie.start()
        try:
            try:
                assert processus.stdin is not None and processus.stdout is not None
                processus.stdin.write(json.dumps(entree, ensure_ascii=False).encode("utf-8"))
                processus.stdin.close()
            except (BrokenPipeError, OSError):
                pass
            sortie = processus.stdout.read()
            code = processus.wait()
        finally:
            minuterie.cancel()
        lecteur.join(timeout=5)
        _journaliser_replis(replis)
        if depasse.is_set():
            return None, "DELAI_DEPASSE"
        if code == CODE_MASQUAGE_INDISPONIBLE:
            return None, "MASQUAGE_INDISPONIBLE"
        if code != 0:
            return None, "ANALYSE_ECHOUEE"
        try:
            return lire_sortie(json.loads(sortie.decode("utf-8"))), None
        except (ValueError, UnicodeDecodeError):
            return None, "ANALYSE_ECHOUEE"


def _journaliser_replis(replis: Counter[str]) -> None:
    for motif, nombre in sorted(replis.items()):
        _journal.warning("analyse : %d repli(s) de classement, motif %s", nombre, motif)


def _lire_progression(flux, progression: Progression,
                      replis: Counter[str] | None = None) -> None:
    """Lit les lignes {"faits", "total"} et compte les lignes {"repli": motif} ; ignore
    toute autre ligne sans la garder. Un motif qui n'est pas un nom de classe est ignoré."""
    for brute in flux:
        try:
            ligne = json.loads(brute.decode("utf-8", errors="ignore"))
        except ValueError:
            continue
        if isinstance(ligne, dict) and set(ligne) == {"repli"}:
            motif = ligne["repli"]
            if replis is not None and isinstance(motif, str) and _MOTIF.fullmatch(motif):
                replis[motif] += 1
            continue
        if isinstance(ligne, dict) and set(ligne) == {"faits", "total"}:
            try:
                progression(int(ligne["faits"]), int(ligne["total"]))
            except (TypeError, ValueError):
                continue
