"""Adaptateur : sorties brutes du pipeline amont → `RawCapture` du contrat.

Le pipeline de la collègue produit un `results.json` agrégé (plus des fichiers
bruts par agent) **sans aucun champ du contrat** : ni `fetched_at`, ni
`content_hash`, ni `source`. Cet adaptateur comble la couche de normalisation
absente, sans rien ajouter à `contracts/`.

Partage **contenu vs découverte** par PROVENANCE :
  - **contenu** : rédigé et récupéré sur la présence même du sujet (posts et
    commentaires scrapés de ses profils) ;
  - **découverte** : trouvé en cherchant le sujet ailleurs (résultats de
    recherche, profils, agrégateurs).

Les champs que le contrat ne porte pas — date de publication, catégorie de
domaine (pour l'amplificateur `source_fuite` de B5) — vivent sur `CaptureAmont`,
à côté de la `RawCapture`, **jamais** dans le contrat.

Discipline : un champ commençant par ``data:`` (image base64) n'est **jamais** du
texte ; il est écarté et seulement signalé par `had_base64`.

Noms d'API en français ; commentaires en français.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from urllib.parse import urlparse

from app.agents.google_dork_agent import category_of
from app.contracts_models import CaptureMode, CaptureSource, RawCapture
from app.contracts_models.models import sha256_hex

from .dates import normaliser_date

# Catégories de domaine (telles que définies par google_dork_agent.category_of)
# qui doivent allumer l'amplificateur `source_fuite` du score de risque (B5).
CATEGORIES_FUITE = frozenset({"paste / leak site", "people-search / data broker"})

_RETENTION_JOURS = 90
_DOMAINE_PLATEFORME = {
    "Facebook": "facebook.com", "LinkedIn": "linkedin.com",
    "Instagram": "instagram.com", "Twitter": "twitter.com", "X": "twitter.com",
}
_CATEGORIE_INCONNUE = "other website"


class KindCapture(str, Enum):
    """Nature de la capture pour la chaîne aval."""

    content = "content"       # post ou commentaire rédigé (scrapé)
    discovery = "discovery"   # résultat de recherche ou profil (pointeur)


@dataclass(frozen=True)
class CaptureAmont:
    """Une `RawCapture` enrichie des champs hors contrat dont la chaîne a besoin."""

    capture: RawCapture
    kind: KindCapture
    domain_category: str            # catégorie de domaine amont (alimente source_fuite B5)
    published_at: datetime | None   # date de publication normalisée, None si absente
    had_base64: bool                # un champ « data: » a été rencontré puis écarté
    provenance_statut: str | None = None  # statut du profil d'origine (content) : confirmed / needs_confirmation

    @property
    def alimente_source_fuite(self) -> bool:
        """Vrai si la catégorie de domaine doit allumer l'amplificateur B5."""
        return self.domain_category in CATEGORIES_FUITE


# --- Helpers ----------------------------------------------------------------
def est_non_texte(valeur: object) -> bool:
    """Un champ commençant par ``data:`` (image base64 en ligne) n'est pas du texte."""
    return isinstance(valeur, str) and valeur.startswith("data:")


def _texte(*parties: object) -> tuple[str, bool]:
    """Assemble le texte à partir de champs, en écartant les ``data:``.

    Renvoie ``(texte, had_base64)`` ; ``had_base64`` est vrai si au moins un champ
    commençait par ``data:``.
    """
    morceaux: list[str] = []
    had_base64 = False
    for partie in parties:
        if est_non_texte(partie):
            had_base64 = True
            continue
        if isinstance(partie, str):
            nettoye = partie.strip()
            if nettoye:
                morceaux.append(nettoye)
    return "\n".join(morceaux), had_base64


def _domaine(url: object) -> str:
    if not isinstance(url, str) or not url:
        return ""
    try:
        hote = (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""
    return hote.removeprefix("www.")


def categorie_domaine(domaine: str, categorie_amont: object = None) -> str:
    """Catégorie de domaine amont : celle fournie si présente, sinon `category_of`."""
    if isinstance(categorie_amont, str) and categorie_amont.strip():
        return categorie_amont
    if not domaine:
        return _CATEGORIE_INCONNUE
    return category_of(domaine)


def _langue(texte: str) -> str:
    """Langue grossière : arabe si écriture arabe présente, français par défaut.

    La couche 1 du masquage est indépendante de la langue (recogniseurs regex) ;
    cette heuristique ne sert qu'à renseigner `RawCapture.lang`.
    """
    for caractere in texte:
        if "؀" <= caractere <= "ۿ":
            return "ar"
    return "fr"


def _construire(
    *,
    cap_id: str,
    user_id: str,
    url: object,
    platform: object,
    mode: CaptureMode,
    http_status: int | None,
    title: object,
    raw_text: str,
    date_ingestion: datetime,
    kind: KindCapture,
    domain_category: str,
    published_at: datetime | None,
    had_base64: bool,
    provenance_statut: str | None = None,
) -> CaptureAmont:
    domaine = _domaine(url) or _DOMAINE_PLATEFORME.get(str(platform), "") or "inconnu.local"
    url_final = url if isinstance(url, str) and url.startswith("http") else f"https://{domaine}/"
    capture = RawCapture(
        id=cap_id,
        user_id=user_id,
        source=CaptureSource(url=url_final, domain=domaine, mode=mode),
        fetched_at=date_ingestion,
        http_status=http_status,
        title=title if isinstance(title, str) else "",
        lang=_langue(raw_text),
        raw_text=raw_text,
        content_hash=sha256_hex(raw_text),
        retention_until=date_ingestion + timedelta(days=_RETENTION_JOURS),
    )
    return CaptureAmont(
        capture=capture, kind=kind, domain_category=domain_category,
        published_at=published_at, had_base64=had_base64, provenance_statut=provenance_statut,
    )


def statuts_profils(data: dict) -> dict[str, str]:
    """Statut (`confirmed` / `needs_confirmation`) par plateforme, depuis `selected_candidates`.

    C'est le statut du profil que l'utilisateur a confirmé (ou pas encore) ; un contenu
    scrapé de ce profil en hérite sa décision d'entité (voir `provenance.py`).
    """
    out: dict[str, str] = {}
    for cand in data.get("selected_candidates", []) if isinstance(data.get("selected_candidates"), list) else []:
        if isinstance(cand, dict) and cand.get("platform") and isinstance(cand.get("status"), str):
            out[str(cand["platform"])] = cand["status"]
    return out


# --- Conversion depuis results.json -----------------------------------------
def depuis_results_json(
    data: dict, *, user_id: str = "amont", date_ingestion: datetime | None = None,
) -> list[CaptureAmont]:
    """Convertit le `results.json` agrégé en captures (contenu + découverte)."""
    quand = date_ingestion or datetime.now(UTC)
    captures: list[CaptureAmont] = []

    # Statut du profil par plateforme (pour la décision par provenance du contenu) :
    # un contenu scrapé hérite du statut du candidat confirmé/en attente de même plateforme.
    statuts = statuts_profils(data)

    def ajouter(**kwargs) -> None:
        captures.append(_construire(user_id=user_id, date_ingestion=quand, **kwargs))

    # --- agent_runs : contenu (posts/commentaires scrapés) + mentions (découverte)
    for run in data.get("agent_runs", []) if isinstance(data.get("agent_runs"), list) else []:
        if not isinstance(run, dict):
            continue
        plat = run.get("platform")

        # Posts Facebook scrapés : CONTENU, date naïve.
        for i, post in enumerate(run.get("posts", []) if isinstance(run.get("posts"), list) else []):
            if not isinstance(post, dict):
                continue
            raw, b64 = _texte(post.get("text"), post.get("shared_text"))
            dom = _domaine(post.get("url")) or _DOMAINE_PLATEFORME.get(str(plat), "")
            ajouter(
                cap_id=f"amont-{plat}-post-{i:04d}", url=post.get("url"), platform=plat,
                mode=CaptureMode.public_page, http_status=200, title="", raw_text=raw,
                kind=KindCapture.content, domain_category=categorie_domaine(dom),
                published_at=normaliser_date(post.get("date")), had_base64=b64,
                provenance_statut=statuts.get(str(plat)),
            )

        # Commentaires LinkedIn scrapés (forme aplatie, 323) : CONTENU, date ISO-Z.
        for i, com in enumerate(
            run.get("linkedin_post_comments", [])
            if isinstance(run.get("linkedin_post_comments"), list) else []
        ):
            if not isinstance(com, dict):
                continue
            raw, b64 = _texte(com.get("comment_text"))
            ajouter(
                cap_id=f"amont-{plat}-comment-{i:04d}",
                url=com.get("comment_url") or com.get("post_url"), platform=plat,
                mode=CaptureMode.public_page, http_status=200, title="", raw_text=raw,
                kind=KindCapture.content, domain_category=categorie_domaine("linkedin.com"),
                published_at=normaliser_date(com.get("comment_date")), had_base64=b64,
                provenance_statut=statuts.get(str(plat)),
            )

        # Mentions et liens à revoir : trouvés par recherche → DÉCOUVERTE (pas de date canonique).
        for cle, prefixe in (("mentions", "mention"), ("links_to_review", "link")):
            for i, m in enumerate(run.get(cle, []) if isinstance(run.get(cle), list) else []):
                if not isinstance(m, dict):
                    continue
                raw, b64 = _texte(m.get("comment_text"), m.get("title"))
                dom = _domaine(m.get("url")) or _DOMAINE_PLATEFORME.get(str(plat), "")
                ajouter(
                    cap_id=f"amont-{plat}-{prefixe}-{i:04d}", url=m.get("url"), platform=plat,
                    mode=CaptureMode.search_api, http_status=None, title=m.get("title"),
                    raw_text=raw, kind=KindCapture.discovery,
                    domain_category=categorie_domaine(dom), published_at=None, had_base64=b64,
                )

        # Fiche de profil de la plateforme (record unique) : DÉCOUVERTE.
        for i, rec in enumerate(run.get("records", []) if isinstance(run.get("records"), list) else []):
            if not isinstance(rec, dict):
                continue
            raw, b64 = _texte(rec.get("headline"), rec.get("about"))
            ajouter(
                cap_id=f"amont-{plat}-profil-{i:04d}", url=rec.get("linkedinUrl") or rec.get("url"),
                platform=plat, mode=CaptureMode.search_api, http_status=None, title="",
                raw_text=raw, kind=KindCapture.discovery,
                domain_category=categorie_domaine(_DOMAINE_PLATEFORME.get(str(plat), "")),
                published_at=None, had_base64=b64,
            )

    # --- results : résultats de recherche (google_dork) → DÉCOUVERTE, catégorie amont
    for i, res in enumerate(data.get("results", []) if isinstance(data.get("results"), list) else []):
        if not isinstance(res, dict):
            continue
        raw, b64 = _texte(res.get("title"), res.get("snippet"))
        ajouter(
            cap_id=f"amont-dork-{i:04d}", url=res.get("url"), platform=None,
            mode=CaptureMode.search_api, http_status=None, title=res.get("title"), raw_text=raw,
            kind=KindCapture.discovery,
            domain_category=categorie_domaine(res.get("domain", ""), res.get("category")),
            published_at=None, had_base64=b64,
        )

    # --- selected_candidates : profils confirmés → DÉCOUVERTE (avatar base64 écarté)
    for i, cand in enumerate(
        data.get("selected_candidates", []) if isinstance(data.get("selected_candidates"), list) else []
    ):
        if not isinstance(cand, dict):
            continue
        raw, b64 = _texte(cand.get("display_name"), cand.get("headline"), cand.get("avatar_data_url"))
        dom = _domaine(cand.get("profile")) or _DOMAINE_PLATEFORME.get(str(cand.get("platform")), "")
        ajouter(
            cap_id=f"amont-candidat-{i:04d}", url=cand.get("profile"), platform=cand.get("platform"),
            mode=CaptureMode.search_api, http_status=None, title="", raw_text=raw,
            kind=KindCapture.discovery, domain_category=categorie_domaine(dom),
            published_at=None, had_base64=b64,
        )

    # --- idcrawl_data : profils + liens + sections → DÉCOUVERTE
    captures.extend(_depuis_idcrawl(data.get("idcrawl_data"), user_id=user_id, quand=quand))
    return captures


def _depuis_idcrawl(idc: object, *, user_id: str, quand: datetime) -> list[CaptureAmont]:
    out: list[CaptureAmont] = []
    if not isinstance(idc, dict):
        return out

    def ajouter(**kwargs) -> None:
        out.append(_construire(user_id=user_id, date_ingestion=quand, **kwargs))

    for i, prof in enumerate(idc.get("profiles", []) if isinstance(idc.get("profiles"), list) else []):
        if not isinstance(prof, dict):
            continue
        raw, b64 = _texte(prof.get("name"), prof.get("headline"), prof.get("bio"),
                          prof.get("avatarDataUrl"))
        dom = _domaine(prof.get("url")) or _DOMAINE_PLATEFORME.get(str(prof.get("platform")), "")
        ajouter(
            cap_id=f"amont-idcrawl-profil-{i:04d}", url=prof.get("url"), platform=prof.get("platform"),
            mode=CaptureMode.search_api, http_status=None, title="", raw_text=raw,
            kind=KindCapture.discovery, domain_category=categorie_domaine(dom),
            published_at=None, had_base64=b64,
        )

    for i, lien in enumerate(idc.get("other_links", []) if isinstance(idc.get("other_links"), list) else []):
        if not isinstance(lien, dict):
            continue
        raw, b64 = _texte(lien.get("text"))
        dom = _domaine(lien.get("url"))
        ajouter(
            cap_id=f"amont-idcrawl-lien-{i:04d}", url=lien.get("url"), platform=lien.get("platform"),
            mode=CaptureMode.search_api, http_status=None, title="", raw_text=raw,
            kind=KindCapture.discovery, domain_category=categorie_domaine(dom),
            published_at=None, had_base64=b64,
        )

    sections = idc.get("sections")
    if isinstance(sections, dict):
        for nom_section, section in sections.items():
            items = section.get("items") if isinstance(section, dict) else None
            for i, item in enumerate(items if isinstance(items, list) else []):
                if not isinstance(item, dict):
                    continue
                # On ne concatène que des champs textuels sûrs (pas d'URL/base64).
                raw, b64 = _texte(*(v for k, v in item.items() if k not in {"url", "imageUrl"}))
                url_item = item.get("url")
                dom = _domaine(url_item)
                # Sans URL cible, l'exposition est portée par l'agrégateur people-search.
                cat = categorie_domaine(dom) if dom else "people-search / data broker"
                ajouter(
                    cap_id=f"amont-idcrawl-{nom_section[:12]}-{i:04d}", url=url_item,
                    platform=None, mode=CaptureMode.search_api, http_status=None, title="",
                    raw_text=raw, kind=KindCapture.discovery, domain_category=cat,
                    published_at=None, had_base64=b64,
                )
    return out


# --- Conversion depuis apify/posts.json (structure hétérogène) --------------
def depuis_posts_apify(
    records: list, *, user_id: str = "amont", date_ingestion: datetime | None = None,
    statut_linkedin: str | None = None,
) -> list[CaptureAmont]:
    """Convertit le `posts.json` brut d'Apify : 2 sous-types MÉLANGÉS à distinguer.

    Un POST a `content` + `postedAt` (objet imbriqué) ; un COMMENTAIRE a
    `commentary` + `createdAt`. On ne traite ici que les **posts** : les
    commentaires bruts sont la forme pré-agrégée des `linkedin_post_comments`
    déjà convertis depuis results.json, et ne sont pas recomptés.
    """
    quand = date_ingestion or datetime.now(UTC)
    out: list[CaptureAmont] = []
    for i, rec in enumerate(records if isinstance(records, list) else []):
        if not isinstance(rec, dict) or rec.get("type") == "comment":
            continue
        if "content" not in rec and "postedAt" not in rec:
            continue  # ni post ni date → on ignore
        raw, b64 = _texte(rec.get("content"))
        url = rec.get("linkedinUrl") or rec.get("shareLinkedinUrl")
        out.append(_construire(
            cap_id=f"amont-LinkedIn-apifypost-{i:04d}", user_id=user_id, url=url,
            platform="LinkedIn", mode=CaptureMode.public_page, http_status=200, title="",
            raw_text=raw, date_ingestion=quand, kind=KindCapture.content,
            domain_category=categorie_domaine("linkedin.com"),
            published_at=normaliser_date(rec.get("postedAt")), had_base64=b64,
            provenance_statut=statut_linkedin,
        ))
    return out
