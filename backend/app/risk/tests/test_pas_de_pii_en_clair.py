"""Le score de risque n'expose aucune donnée personnelle (sur le modèle du masquage).

Le scoreur ne reçoit jamais de texte en clair ; ses explications sont des phrases
figées. On vérifie qu'aucune valeur personnelle ne peut s'y glisser.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

import re

from app.contracts_models import FindingCategory
from app.risk import scorer_risque

# Un motif d'e-mail et une suite de chiffres suffisamment longue trahiraient une PII.
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_CHIFFRES = re.compile(r"\d{5,}")


def test_explications_sont_des_phrases_figees_sans_pii(er_confirme):
    r = scorer_risque(FindingCategory.leaked_password, 1.0, er_confirme,
                      source_fuite=True, page_active=True)
    assert r is not None
    for facteur in r.facteurs:
        assert facteur.explication                       # non vide
        assert _EMAIL.search(facteur.explication) is None
        assert _CHIFFRES.search(facteur.explication) is None
        # Pas de « @ » ni de « http » (aucune adresse/URL dans une phrase figée).
        assert "@" not in facteur.explication
        assert "http" not in facteur.explication.lower()


def test_toutes_les_categories_ont_une_phrase_sans_pii(er_confirme):
    for cat in FindingCategory:
        r = scorer_risque(cat, 0.8, er_confirme)
        assert r is not None
        assert all(f.explication and "@" not in f.explication for f in r.facteurs)
