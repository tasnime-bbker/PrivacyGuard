"""Fixtures pour les tests d'intégration — données INVENTÉES (aucune donnée réelle).

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contracts_models import CaptureMode, CaptureSource, RawCapture
from app.contracts_models.models import sha256_hex
from app.integration import CaptureAmont, KindCapture

_QUAND = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def date_ingestion() -> datetime:
    return _QUAND


@pytest.fixture
def faire_amont():
    """Fabrique une `CaptureAmont` minimale (données inventées) pour les tests."""
    def _faire(kind: KindCapture, *, provenance_statut=None, raw_text="texte",
               domain_category="social network") -> CaptureAmont:
        contenu = kind is KindCapture.content
        cap = RawCapture(
            id="t1", user_id="amont",
            source=CaptureSource(
                url="https://x.example/1", domain="x.example",
                mode=CaptureMode.public_page if contenu else CaptureMode.search_api),
            fetched_at=_QUAND, http_status=200 if contenu else None, title="", lang="fr",
            raw_text=raw_text, content_hash=sha256_hex(raw_text), retention_until=_QUAND,
        )
        return CaptureAmont(capture=cap, kind=kind, domain_category=domain_category,
                            published_at=None, had_base64=False, provenance_statut=provenance_statut)
    return _faire


@pytest.fixture
def results_factice() -> dict:
    """Un `results.json` miniature, entièrement inventé, couvrant chaque forme."""
    return {
        "results": [  # découverte : résultats de recherche (catégorie amont)
            {"searched": "Test User", "searched_type": "name", "category": "paste / leak site",
             "domain": "pastebin.example", "exact_match": True,
             "title": "Fuite", "url": "https://pastebin.example/abc", "snippet": "un extrait"},
            {"searched": "Test User", "searched_type": "name", "category": "other website",
             "domain": "blog.example", "exact_match": False,
             "title": "Blog", "url": "https://blog.example/x", "snippet": "autre"},
        ],
        "selected_candidates": [  # découverte : profil avec avatar base64
            {"id": "c1", "platform": "LinkedIn", "profile": "https://www.linkedin.com/in/testuser",
             "image_url": "https://img.example/a.jpg", "display_name": "Test User",
             "headline": "Ingénieur", "confidence": 95, "status": "confirmed",
             "avatar_data_url": "data:image/png;base64,AAAABBBBCCCC"},
        ],
        "agent_runs": [
            {"source": "facebook", "platform": "Facebook", "profile": "https://facebook.com/testuser",
             "state": "complete", "message": "ok", "output_file": "x",
             "posts": [
                 {"post_id": "p1", "date": "2025-06-03 12:18:18", "author": "Test User",
                  "text": "Un vrai post avec du texte.", "shared_text": "", "url": "https://facebook.com/p1",
                  "reactions": 1, "comments": 0, "shares": 0, "photo_urls": [], "video_ids": [],
                  "local_photos": []},
                 {"post_id": "p2", "date": "", "author": "Test User", "text": "", "shared_text": "",
                  "url": "https://facebook.com/p2", "reactions": 0, "comments": 0, "shares": 0,
                  "photo_urls": [], "video_ids": [], "local_photos": []},  # texte vide
             ],
             "mentions": [
                 {"group_or_page_name": "G", "page": "g", "url": "https://facebook.com/m1",
                  "title": "Mention", "type": "post", "comment_text": "mention trouvée par recherche",
                  "age": "1d", "age_days": 1, "likes": 0, "truncated": False, "priority": 1,
                  "raw_snippet": "..."},
             ]},
            {"source": "apify", "platform": "LinkedIn", "profile": "https://www.linkedin.com/in/testuser",
             "state": "complete", "message": "ok", "output_file": "y", "record_count": 1,
             "records": [{"id": "r1", "publicIdentifier": "testuser", "linkedinUrl":
                          "https://www.linkedin.com/in/testuser", "firstName": "Test",
                          "lastName": "User", "emails": ["test.user@example.com"],
                          "headline": "Ingénieur", "about": "bio", "companyName": "ACME"}],
             "linkedin_post_comments": [
                 {"commenter_name": "X", "comment_text": "Bravo pour ton poste !",
                  "comment_date": "2025-06-03T12:18:18Z", "post_url":
                  "https://www.linkedin.com/posts/abc", "comment_url":
                  "https://www.linkedin.com/feed/update/def"},
             ]},
        ],
        "idcrawl_data": {
            "requestedName": "Test User", "searchedName": "Test User",
            "profiles": [
                {"match": "strong", "platform": "Instagram", "name": "Test User",
                 "url": "https://instagram.com/testuser", "imageUrl": "https://img.example/b.jpg",
                 "avatarDataUrl": "data:image/png;base64,ZZZZ", "headline": None,
                 "followers": None, "bio": None},
            ],
            "other_links": [
                {"text": "un lien", "url": "https://blog.example/post", "strongMatch": True,
                 "looseMatch": False, "platform": "Other"},
            ],
            "sections": {
                "Email Addresses": {"foundOnSite": None, "captured": 1, "hiddenBehindShowMore": 0,
                                    "items": [{"email": "test.user@example.com", "masked": False}]},
            },
        },
    }


@pytest.fixture
def posts_apify_factice() -> list[dict]:
    """Un `posts.json` Apify miniature : un POST + un COMMENTAIRE (sous-types mêlés)."""
    return [
        {"type": "post", "id": "lp1", "linkedinUrl": "https://www.linkedin.com/posts/zzz",
         "content": "Contenu d'un post LinkedIn.",
         "postedAt": {"timestamp": 1700000000000, "date": "2023-11-14T22:13:20Z"}},
        {"type": "comment", "id": "lc1", "commentary": "un commentaire brut",
         "createdAt": "2023-11-15T10:00:00Z", "createdAtTimestamp": 1700042400000,
         "postId": "lp1"},
    ]
