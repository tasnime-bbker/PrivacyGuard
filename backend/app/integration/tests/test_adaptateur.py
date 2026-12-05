"""Tests de l'adaptateur amont → RawCapture (données inventées).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from app.contracts_models import CaptureMode, RawCapture
from app.integration import (
    CaptureAmont,
    KindCapture,
    depuis_posts_apify,
    depuis_results_json,
    est_non_texte,
)


def _par_prefixe(caps, prefixe):
    return [c for c in caps if c.capture.id.startswith(prefixe)]


def test_toutes_les_captures_sont_valides(results_factice, date_ingestion):
    caps = depuis_results_json(results_factice, date_ingestion=date_ingestion)
    assert caps
    assert all(isinstance(c, CaptureAmont) for c in caps)
    assert all(isinstance(c.capture, RawCapture) for c in caps)


def test_partage_contenu_vs_decouverte(results_factice, date_ingestion):
    caps = depuis_results_json(results_factice, date_ingestion=date_ingestion)
    # Contenu = posts Facebook + commentaires LinkedIn scrapés.
    contenu = [c for c in caps if c.kind is KindCapture.content]
    assert {c.capture.id for c in contenu} >= {"amont-Facebook-post-0000", "amont-LinkedIn-comment-0000"}
    # Découverte = résultats de recherche, mentions, profils, idcrawl.
    decouverte = [c for c in caps if c.kind is KindCapture.discovery]
    assert any(c.capture.id.startswith("amont-dork-") for c in decouverte)
    assert any(c.capture.id.startswith("amont-Facebook-mention-") for c in decouverte)
    assert any(c.capture.id.startswith("amont-idcrawl-") for c in decouverte)


def test_dates_normalisees_contenu_et_none_decouverte(results_factice, date_ingestion):
    caps = depuis_results_json(results_factice, date_ingestion=date_ingestion)
    fb = _par_prefixe(caps, "amont-Facebook-post-0000")[0]
    li = _par_prefixe(caps, "amont-LinkedIn-comment-0000")[0]
    assert fb.published_at is not None and fb.published_at.year == 2025   # naïve
    assert li.published_at is not None and li.published_at.year == 2025   # ISO-Z
    # Un post au texte vide : la date manquante reste None (jamais inventée).
    vide = _par_prefixe(caps, "amont-Facebook-post-0001")[0]
    assert vide.published_at is None
    # La découverte n'a pas de date de publication.
    dork = _par_prefixe(caps, "amont-dork-0000")[0]
    assert dork.published_at is None


def test_base64_ecarte_et_signale(results_factice, date_ingestion):
    caps = depuis_results_json(results_factice, date_ingestion=date_ingestion)
    cand = _par_prefixe(caps, "amont-candidat-0000")[0]
    assert cand.had_base64 is True
    assert "data:" not in cand.capture.raw_text          # jamais dans le texte
    profil_idc = _par_prefixe(caps, "amont-idcrawl-profil-0000")[0]
    assert profil_idc.had_base64 is True
    assert "data:" not in profil_idc.capture.raw_text


def test_categorie_domaine_amont_alimente_source_fuite(results_factice, date_ingestion):
    caps = depuis_results_json(results_factice, date_ingestion=date_ingestion)
    fuite = _par_prefixe(caps, "amont-dork-0000")[0]      # catégorie amont "paste / leak site"
    assert fuite.domain_category == "paste / leak site"
    assert fuite.alimente_source_fuite is True
    autre = _par_prefixe(caps, "amont-dork-0001")[0]      # "other website"
    assert autre.alimente_source_fuite is False


def test_modes_contenu_vs_decouverte(results_factice, date_ingestion):
    caps = depuis_results_json(results_factice, date_ingestion=date_ingestion)
    fb = _par_prefixe(caps, "amont-Facebook-post-0000")[0]
    assert fb.capture.source.mode is CaptureMode.public_page
    assert fb.capture.http_status == 200                  # page récupérée
    dork = _par_prefixe(caps, "amont-dork-0000")[0]
    assert dork.capture.source.mode is CaptureMode.search_api
    assert dork.capture.http_status is None


def test_apify_pose_le_post_pas_le_commentaire(posts_apify_factice, date_ingestion):
    caps = depuis_posts_apify(posts_apify_factice, date_ingestion=date_ingestion)
    # Un seul POST retenu ; le commentaire brut n'est pas recompté.
    assert len(caps) == 1
    post = caps[0]
    assert post.kind is KindCapture.content
    assert post.published_at is not None and post.published_at.year == 2023  # postedAt imbriqué
    assert "Contenu d'un post" in post.capture.raw_text


def test_est_non_texte():
    assert est_non_texte("data:image/png;base64,AAAA") is True
    assert est_non_texte("https://example.com") is False
    assert est_non_texte(None) is False
