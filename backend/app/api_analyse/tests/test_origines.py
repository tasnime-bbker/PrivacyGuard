"""Route `GET /api/analyse/{session}/origines` : le texte d'origine, pour l'affichage.

Propriétaire seul, `Cache-Control: no-store`, rien dans les journaux, aucun appel au
modèle. Les textes viennent de l'instantané analysé, relevés à la fin de l'analyse :
la route ne relit jamais la collecte. Données INVENTÉES uniquement.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from .conftest import EMAIL, NOM, PSEUDO
from .test_routes import SESSION, _code, _lancer, contexte  # noqa: F401 - fixture


def _origines(client):
    return client.get(f"/api/analyse/{SESSION}/origines")


def test_origines_avant_analyse_refusees(contexte) -> None:  # noqa: F811
    client, _, _ = contexte
    reponse = _origines(client)
    assert reponse.status_code == 409 and _code(reponse) == "ANALYSE_NON_LANCEE"


def test_origines_session_d_un_autre_compte(contexte) -> None:  # noqa: F811
    client, _, sessions = contexte
    _lancer(client)
    sessions.sessions.clear()  # le magasin ne rend la session qu'à son propriétaire
    reponse = _origines(client)
    assert reponse.status_code == 404 and _code(reponse) == "SESSION_ABSENTE"


def test_origines_rend_le_texte_et_les_identifiants(contexte, caplog) -> None:  # noqa: F811
    client, services, _ = contexte
    _lancer(client)
    classes_avant = len(services.lanceur.classeur.recus)
    with caplog.at_level(logging.DEBUG):
        reponse = _origines(client)
    assert reponse.status_code == 200
    assert reponse.headers["cache-control"] == "no-store"
    corps = reponse.json()
    trouvailles = client.get(f"/api/analyse/{SESSION}/trouvailles").json()["trouvailles"]
    annuaire = next(t for t in trouvailles if t["id"] == "t-amont-dork-0000")
    origine = corps["origines"][annuaire["id"]]
    assert NOM in origine["texte"] and EMAIL in origine["texte"]
    assert origine["url"] == "https://annuaire.example/fiche-1"
    assert {0, 1} <= set(origine["identifiants"])
    types = {(i["type"], i["valeur"]) for i in corps["identifiants"]}
    assert ("name", NOM) in types and ("email", EMAIL) in types
    assert corps["comptes"] == [{"plateforme": "LinkedIn",
                                 "url": f"https://reseau-pro.example/in/{PSEUDO}",
                                 "nom": NOM}]
    # Rien en clair dans les journaux, aucun nouvel appel au modèle.
    assert NOM not in caplog.text and EMAIL not in caplog.text
    assert len(services.lanceur.classeur.recus) == classes_avant


class InstantaneVerrouille:
    """Comme A sous Windows quand `results.json` est en cours de remplacement."""

    def __init__(self) -> None:
        self.appels = 0

    def __call__(self, session_id: str, session: dict) -> dict:
        self.appels += 1
        raise PermissionError("[WinError 5] Accès refusé")


def test_origines_ne_relit_pas_la_collecte(contexte) -> None:  # noqa: F811
    """Cas réel : relire l'instantané réécrit le fichier de A et échoue (500)."""
    client, _, sessions = contexte
    _lancer(client)
    verrou = InstantaneVerrouille()
    sessions.instantane = verrou
    reponse = _origines(client)
    assert reponse.status_code == 200
    assert "t-amont-dork-0000" in reponse.json()["origines"]
    assert verrou.appels == 0


def test_origines_appels_simultanes(contexte) -> None:  # noqa: F811
    client, _, _ = contexte
    _lancer(client)
    with ThreadPoolExecutor(max_workers=4) as groupe:
        codes = list(groupe.map(lambda _: _origines(client).status_code, range(8)))
    assert codes == [200] * 8


def test_origines_restent_celles_de_l_analyse(contexte) -> None:  # noqa: F811
    """Une collecte relue depuis ne change pas le texte montré pour une trouvaille."""
    client, _, sessions = contexte
    _lancer(client)
    sessions.instantanes[SESSION]["results"][0]["snippet"] = "Texte remplacé depuis."
    texte = _origines(client).json()["origines"]["t-amont-dork-0000"]["texte"]
    assert EMAIL in texte and "remplacé" not in texte
