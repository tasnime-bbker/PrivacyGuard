"""Trois comportements de la chaîne, sur des données INVENTÉES (part. 4 de la tâche).

Aucune donnée réelle n'entre ici. Chaque test répond à une question précise et sert
aussi de documentation exécutable du comportement observé.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.contracts_models import IdentifierKind, VerifiedIdentifier
from app.contracts_models.pii import contains_cleartext_pii
from app.er import ProfilUtilisateur, resoudre_entite
from app.er.normalisation import contient_handle
from app.integration import depuis_results_json
from app.masking import detect_layer1, process

_QUAND = datetime(2026, 1, 1, tzinfo=UTC)


def _ids() -> list[VerifiedIdentifier]:
    def vi(kind, value):
        return VerifiedIdentifier(user_id="amont", kind=kind, value=value,
                                  verified_at=_QUAND, method="test")
    return [
        vi(IdentifierKind.name, "Test User"),
        vi(IdentifierKind.email, "test.user@example.com"),
        vi(IdentifierKind.handle, "testuser"),
    ]


# --- (a) E-mail DÉJÀ masqué : xxxxxx****@gmail.com ---------------------------
def test_email_deja_masque_reconnu_mais_pas_une_fuite() -> None:
    """Le détecteur EMAIL reconnaît-il un e-mail déjà masqué, et doit-il ?

    OUI, le détecteur (Presidio, couche 1) le reconnaît comme EMAIL_ADDRESS : il le
    re-tokeniserait (défense en profondeur, inoffensif). Mais le GARDE anti-fuite
    `contains_cleartext_pii` ne le considère PAS comme une donnée en clair — la partie
    identifiante est déjà étoilée. Les deux sont cohérents pour la chaîne : une entrée
    déjà masquée ressort masquée, sans jamais déclencher d'erreur de fuite.
    """
    masque = "Contact xxxxxx****@gmail.com for info"
    types = {d.entity_type for d in detect_layer1(masque, "en")}
    assert "EMAIL_ADDRESS" in types                       # reconnu par le détecteur
    assert contains_cleartext_pii("xxxxxx****@gmail.com") is None  # mais pas une fuite
    # À comparer : un e-mail en clair EST une fuite.
    assert contains_cleartext_pii("john.doe@gmail.com") == "john.doe@gmail.com"


# --- (b) Deux variantes de pseudo (avec / sans séparateur) -------------------
def test_contient_handle_ne_rapproche_pas_les_variantes_de_separateur() -> None:
    """`contient_handle` rapproche-t-il `sahar_fst` et `saharfst` ?

    NON : la correspondance est un jeton entier EXACT ; le séparateur doit coïncider.
    Un pseudo écrit sans son underscore n'est donc pas rapproché — limite assumée
    (pas de rapprochement flou, pour ne pas confondre des pseudos distincts).
    """
    assert contient_handle("mon pseudo sahar_fst ici", "sahar_fst") is True   # séparateur présent
    assert contient_handle("mon pseudo saharfst ici", "sahar_fst") is False   # variante sans séparateur
    assert contient_handle("voir sahar_fst la", "saharfst") is False          # l'inverse non plus
    # Et il ne confond pas le pseudo avec la partie locale d'un e-mail.
    assert contient_handle("sahar_fst@gmail.com", "sahar_fst") is False


# --- (c) Capture au texte vide, de bout en bout -----------------------------
def test_capture_texte_vide_de_bout_en_bout() -> None:
    """Que rend la chaîne complète sur un texte vide ?

    Rien : l'ER rejette (aucun identifiant dans un texte vide ; le nom seul pèse 0) et
    le portillon de masquage renvoie None (le document ne part nulle part, donc n'est
    jamais classé). Aucun `Finding` n'est produit.
    """
    results = {
        "agent_runs": [{
            "platform": "Facebook", "profile": "https://facebook.com/x", "state": "complete",
            "posts": [{"post_id": "p", "date": "", "author": "a", "text": "", "shared_text": "",
                       "url": "https://facebook.com/p"}],
        }],
    }
    caps = depuis_results_json(results, date_ingestion=_QUAND)
    vide = next(c for c in caps if c.capture.id.startswith("amont-Facebook-post-"))
    assert vide.capture.raw_text == ""

    ids = _ids()
    profil = ProfilUtilisateur.depuis_identifiants(ids)

    res_er = resoudre_entite(vide.capture, profil)
    assert res_er.decision.value == "rejete"                       # pas les données de l'utilisateur

    masque = process(vide.capture.raw_text, ids, lang=vide.capture.lang, use_gliner=False)
    assert masque is None                                          # portillon : rien à envoyer au modèle

    # Contrôle : un texte contenant l'e-mail vérifié, lui, franchit le portillon.
    assert process("écris à test.user@example.com", ids, lang="fr", use_gliner=False) is not None
