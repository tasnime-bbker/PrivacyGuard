"""Hybrid Grounded RAG Agent for Privacy Tutor (Bilingual TF-IDF + Optional Local Ollama LLM).

Architecture:
1. Retrieval (local, zero external dependencies):
   - Supports bilingual French & English lesson corpora side-by-side plus PrivacyGuard
     workflow reference guides.
   - Normalizes accents, strips simple plural/inflection suffixes, expands curated privacy
     & security synonym groups cleanly, and keeps a strict out-of-scope guardrail.
   - Detects the user's question language (`fr` or `en`) automatically so English queries
     always receive English answers grounded in the English lessons (and French in French).
2. Generation (strictly grounded):
   - Fast-probes local Ollama (`settings.ollama_base_url`); if online, sends ONLY the
     target-language prompt and target-language context chunks, then verifies that the
     generated answer respects the target language and stays grounded.
   - Otherwise (or if Ollama drifts off-language / fails), synthesizes a crisp, structured
     answer directly from the highest-ranked lessons and workflow key points.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from typing import Any

from pydantic import BaseModel, Field

from app.c_modules.core.config import settings
from app.c_modules.services.ollama_helper import pick_installed_ollama_model

STOPWORDS = frozenset({
    # French
    "est", "les", "des", "une", "que", "qui", "pour", "dans", "avec", "sur", "par",
    "pas", "plus", "comment", "quelle", "quel", "quels", "quelles", "quoi", "mon",
    "mes", "vos", "sont", "cest", "etre", "avoir", "fait", "faire", "peut", "elle",
    "ils", "elles", "nous", "vous", "leur", "leurs", "entre", "vers", "chez", "mais",
    "donc", "alors", "quand", "pourquoi", "combien", "aux", "cet", "cette", "ces",
    # English
    "the", "and", "for", "with", "what", "how", "why", "can", "are", "was", "were",
    "when", "where", "who", "which", "from", "that", "this", "does", "should", "there",
    "make", "making", "role", "use", "used", "using", "about", "into", "your", "have",
})

SYNONYM_GROUPS: list[tuple[str, ...]] = [
    ("report", "reports", "reporting", "signalement", "signalements", "signaler", "escalade", "escalate", "escalation", "complaint", "plainte", "inpdp", "cnil", "tuncert", "ansi", "cybercriminalite", "cybercrime", "authority", "authorities", "directory", "annuaire"),
    ("letter", "letters", "lettre", "lettres", "gdpr", "rgpd", "2004", "erasure", "erase", "effacement", "effacer", "suppression", "supprimer", "rectification", "rectify", "delisting", "dereferencement", "dpo", "controller", "responsable", "deadline", "delai", "days", "jours", "expire", "expired", "expirer"),
    ("self", "search", "selfsearch", "audit", "footprint", "empreinte", "osint", "exposure", "exposition", "score", "risk", "risque", "persona", "graph", "graphe", "scraping", "candidates", "candidats", "results", "resultats", "step", "steps", "etape", "etapes"),
    ("phishing", "hameconnage", "smishing", "fraud", "fraude", "scam", "arnaque", "eml", "sms", "otp", "spf", "dkim", "dmarc", "punycode", "homoglyph", "homoglyphe", "reply", "spoof", "usurpation", "impersonation", "harcelement", "harassment", "cyberbullying"),
    ("form", "forms", "formulaire", "formulaires", "minimization", "minimisation", "dark", "pattern", "patterns", "consent", "consentement", "checkbox", "prechecked", "alias"),
    ("password", "passwords", "mot", "passe", "mfa", "2fa", "totp", "passkey", "passkeys", "fido2", "hibp", "anonymity", "anonymat", "breach", "fuite", "sim", "swapping", "bitwarden", "keepassxc"),
    ("privacy", "donnees", "personnelles", "personal", "data", "dpia", "encryption", "chiffrement", "wifi", "dns", "oauth", "portability", "portabilite", "tutor", "quiz"),
]

_SYNONYM_LOOKUP: dict[str, set[str]] = {}
for _group in SYNONYM_GROUPS:
    _gset = set(_group)
    for _term in _group:
        _SYNONYM_LOOKUP[_term] = _gset

_FRENCH_WORDS = frozenset({
    "comment", "pourquoi", "quand", "quel", "quelle", "quels", "quelles", "combien",
    "est", "sont", "une", "des", "les", "dans", "avec", "pour", "sur", "quoi",
    "signalement", "signalements", "signaler", "lettre", "lettres", "delai", "donnees",
    "personnelles", "fraude", "arnaque", "formulaire", "formulaires", "passe",
    "hameconnage", "rgpd", "meteo", "demain", "etre", "avoir", "mon", "mes", "vos",
})

_ENGLISH_WORDS = frozenset({
    "what", "when", "why", "how", "where", "who", "which", "should", "could", "would",
    "can", "is", "are", "do", "does", "role", "making", "make", "report", "reports",
    "reporting", "letter", "letters", "gdpr", "form", "forms", "fraud", "scam",
    "password", "passwords", "self", "search", "steps", "step", "account", "privacy",
    "exposure", "persona", "delete", "erasure", "explain", "meaning", "check", "risk",
    "score", "phishing", "deadline", "authority", "escalate", "weather", "tomorrow",
})

# Concise curated platform workflow facts anchored to real PrivacyGuard lesson IDs.
_WORKFLOW_SUPPLEMENTS: dict[str, dict[str, str]] = {
    "lesson-reports-01": {
        "fr": (
            "Rôle du signalement dans le parcours Self-Search (5 étapes) : "
            "1) Détails du profil & mot de passe -> 2) Confirmer le compte -> "
            "3) Résultats & Score d'exposition -> 4) Lettres RGPD (demande amiable au site avec délai de 30 jours) -> "
            "5) Signalements (étape finale d'escalade vers INPDP, CNIL, TunCERT ou plateformes comme Meta/Google). "
            "Le signalement sert à alerter une autorité de contrôle ou une plateforme vérifiée avec des preuves datées."
        ),
        "en": (
            "Role of reporting in PrivacyGuard's Self-Search flow (5 steps): "
            "1) Profile Details & password check -> 2) Confirm Account -> "
            "3) Exposure Results & Risk Score -> 4) GDPR Letters (direct erasure/rectification request to the site with a 30-day legal deadline) -> "
            "5) Reports (official escalation step). A Report is used either after a GDPR Letter remains unanswered for 30 days "
            "or immediately in urgent cases (impersonation, non-consensual intimate content, cyberbullying, data breach, or active fraud) "
            "to submit documented evidence to verified authorities (INPDP, CNIL, TunCERT) or platform safety portals (Meta, Google)."
        ),
    },
    "lesson-reports-02": {
        "fr": (
            "Quand faire un signalement : immédiatement sans attendre 30 jours en cas d'urgence "
            "(usurpation d'identité, contenu intime non consenti, harcèlement, fuite de données ou fraude/phishing actif), "
            "ou après expiration des 30 jours d'une lettre RGPD restée sans réponse."
        ),
        "en": (
            "When to file a report: either immediately (no 30-day wait) for urgent threats such as impersonation, "
            "non-consensual intimate content, doxxing/harassment, active fraud/phishing, or data breaches; "
            "or after 30 days once a sent GDPR erasure/rectification letter goes unanswered or is refused."
        ),
    },
    "lesson-rgpd-03": {
        "fr": (
            "Après 30 jours sans réponse à une lettre RGPD, PrivacyGuard débloque l'escalade vers les organismes officiels (INPDP / CNIL) dans l'onglet Signalements."
        ),
        "en": (
            "Once 30 days pass without reply to a GDPR Letter, PrivacyGuard enables escalating the tracked request directly to INPDP or CNIL in Reports."
        ),
    },
}


class _RagLlmSchema(BaseModel):
    grounded: bool = Field(description="True only if the retrieved context answers the question.")
    answer: str = Field(min_length=10, description="Concise answer strictly in the target language, grounded in context.")
    cited_ids: list[str] = Field(default_factory=list, description="List of lesson IDs actually used.")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _resolve_language(question: str, ui_language: str) -> str:
    has_french_accents = bool(re.search(r"[àâäçéèêëîïôöùûüÿœæ]", question.lower()))
    norm_words = re.findall(r"[a-z0-9]+", _normalize(question))
    fr_hits = sum(1 for w in norm_words if w in _FRENCH_WORDS)
    en_hits = sum(1 for w in norm_words if w in _ENGLISH_WORDS)

    if has_french_accents or fr_hits > en_hits:
        return "fr"
    if en_hits > fr_hits:
        return "en"
    return "en" if str(ui_language or "fr").lower().startswith("en") else "fr"


def _looks_wrong_language(answer: str, target_lang: str) -> bool:
    if target_lang == "en":
        if re.search(r"[àâçéèêëîïôùûüœæ]", answer.lower()):
            return True
        words = re.findall(r"[a-z]+", answer.lower())
        fr_markers = sum(1 for w in words if w in {"le", "la", "les", "des", "une", "est", "sont", "pour", "dans", "avec", "vous", "votre"})
        return fr_markers >= 3
    if target_lang == "fr":
        words = re.findall(r"[a-z]+", answer.lower())
        en_markers = sum(1 for w in words if w in {"the", "and", "your", "this", "that", "should", "when", "with", "from"})
        return en_markers >= 4 and not re.search(r"[àâçéèêëîïôùûü]", answer.lower())
    return False


def _stem_variants(w: str) -> list[str]:
    variants = [w]
    if len(w) >= 4 and w.endswith("s"):
        variants.append(w[:-1])
    if len(w) >= 5 and w.endswith("ing"):
        variants.append(w[:-3])
    if len(w) >= 5 and w.endswith("ed"):
        variants.append(w[:-2])
    if len(w) >= 5:
        variants.append(w[:5])
    return variants


def _tokenize(text: str, *, expand_synonyms: bool = False) -> list[str]:
    norm = _normalize(text)
    raw_words = [
        w for w in re.findall(r"[a-z0-9]{2,}", norm)
        if w not in STOPWORDS and (len(w) >= 3 or w in {"15", "16", "17", "21", "30"})
    ]
    features: list[str] = []
    for w in raw_words:
        variants = _stem_variants(w)
        features.append(f"w:{variants[0]}")
        for v in variants[1:]:
            if len(v) >= 3:
                features.append(f"s:{v}")
        syn_terms: set[str] = set()
        for v in variants:
            if v in _SYNONYM_LOOKUP:
                syn_terms |= _SYNONYM_LOOKUP[v]
        if expand_synonyms and syn_terms:
            for syn in syn_terms:
                features.append(f"y:{syn}")
        elif not expand_synonyms and syn_terms:
            features.append(f"y:{w}")
            for v in variants[1:]:
                if v in _SYNONYM_LOOKUP:
                    features.append(f"y:{v}")
    return features


class TutorRagAgent:
    """Bilingual TF-IDF Cosine Retriever + Optional Ollama LLM Generator."""

    def __init__(
        self,
        lessons: list[dict[str, Any]],
        modules: list[dict[str, Any]] | None = None,
        lessons_en: list[dict[str, Any]] | None = None,
        modules_en: list[dict[str, Any]] | None = None,
    ):
        self.lessons = lessons
        self.modules = modules or []
        self.modules_en = modules_en or []
        en_by_id = {d["id"]: d for d in (lessons_en or [])}
        self.docs_by_lang: list[dict[str, dict[str, Any]]] = []
        self.doc_vectors: list[dict[str, float]] = []
        self.idf: dict[str, float] = {}
        self._build_index(en_by_id)

    def _build_index(self, en_by_id: dict[str, dict[str, Any]]) -> None:
        raw_docs: list[tuple[dict[str, dict[str, Any]], list[str]]] = []
        df: Counter[str] = Counter()

        for lesson_fr in self.lessons:
            lid = lesson_fr["id"]
            lesson_en = en_by_id.get(lid, lesson_fr)
            supp = _WORKFLOW_SUPPLEMENTS.get(lid, {})
            supp_fr = supp.get("fr", "")
            supp_en = supp.get("en", "")

            combined_parts = [
                lesson_fr["title"], lesson_fr["title"],
                lesson_fr.get("module_label", ""),
                lesson_fr["summary"], lesson_fr["content_md"],
                " ".join(lesson_fr.get("key_points") or []),
                supp_fr,
                lesson_en["title"], lesson_en["title"],
                lesson_en.get("module_label", ""),
                lesson_en["summary"], lesson_en["content_md"],
                " ".join(lesson_en.get("key_points") or []),
                supp_en,
            ]
            tokens = _tokenize(" ".join(combined_parts), expand_synonyms=False)
            bundle = {
                "fr": {**lesson_fr, "_workflow_note": supp_fr},
                "en": {**lesson_en, "_workflow_note": supp_en},
            }
            raw_docs.append((bundle, tokens))
            for term in set(tokens):
                df[term] += 1

        total_docs = max(1, len(raw_docs))
        self.idf = {
            term: math.log((1 + total_docs) / (1 + freq)) + 1.0
            for term, freq in df.items()
        }

        self.docs_by_lang = []
        self.doc_vectors = []
        for bundle, tokens in raw_docs:
            tf = Counter(tokens)
            vec = {term: (1.0 + math.log(cnt)) * self.idf.get(term, 1.0) for term, cnt in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.docs_by_lang.append(bundle)
            self.doc_vectors.append({k: v / norm for k, v in vec.items()})

    def retrieve(
        self,
        question: str,
        top_k: int = 3,
        min_score: float = 0.08,
        lang: str = "fr",
    ) -> list[tuple[float, dict[str, Any]]]:
        q_tokens = _tokenize(question, expand_synonyms=True)
        if not q_tokens:
            return []

        q_tf = Counter(q_tokens)
        q_vec: dict[str, float] = {}
        for term, cnt in q_tf.items():
            weight = 0.65 if term.startswith("y:") else 1.0
            q_vec[term] = weight * (1.0 + math.log(cnt)) * self.idf.get(term, 1.0)

        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        q_unit = {k: v / q_norm for k, v in q_vec.items()}

        # Allow direct lexical/stem matches OR known domain-synonym matches (while rejecting out-of-scope words).
        direct_or_syn_terms = {t for t in q_tokens}
        norm_q = _normalize(question)
        raw_q_words = set(re.findall(r"[a-z0-9]+", norm_q))

        scored: list[tuple[float, dict[str, Any]]] = []
        for bundle, d_vec in zip(self.docs_by_lang, self.doc_vectors):
            has_match = any(t in d_vec for t in direct_or_syn_terms)
            if not has_match:
                continue

            doc = bundle[lang if lang in bundle else "fr"]
            sim = sum(q_unit[t] * d_vec[t] for t in q_unit if t in d_vec)

            # High-precision boosts for clear user intents (including single keywords like "report")
            title_norm = _normalize(doc["title"])
            if raw_q_words & {"report", "reports", "reporting", "signalement", "signalements", "signaler", "escalade", "escalate"}:
                if doc["id"] in {"lesson-reports-01", "lesson-reports-02", "lesson-rgpd-03"}:
                    sim += 0.28
            if raw_q_words & {"gdpr", "rgpd", "letter", "letters", "lettre", "lettres", "erasure", "effacement", "dpo", "deadline", "delai"}:
                if doc["id"] in {"lesson-rgpd-01", "lesson-rgpd-02", "lesson-rgpd-03", "lesson-rgpd-04"}:
                    sim += 0.22
            if raw_q_words & {"self", "search", "osint", "footprint", "exposure", "persona", "score"}:
                if doc["id"].startswith("lesson-osint-") or doc["id"] == "lesson-reports-01":
                    sim += 0.16
            if any(w in title_norm for w in raw_q_words if len(w) >= 4 and w not in STOPWORDS):
                sim += 0.10

            if sim >= min_score:
                scored.append((sim, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[:top_k]

    def _try_ollama_synthesize(
        self,
        question: str,
        retrieved: list[tuple[float, dict[str, Any]]],
        language: str,
    ) -> tuple[_RagLlmSchema | None, str | None]:
        model_name = pick_installed_ollama_model()
        if not model_name:
            return None, None
        try:
            from app.llm_gateway.passerelle import interroger_modele_valide

            context_blocks = []
            for score, doc in retrieved:
                kps = "; ".join(doc.get("key_points") or [])
                wf = f"\nWorkflow context: {doc['_workflow_note']}" if doc.get("_workflow_note") else ""
                context_blocks.append(
                    f"[ID={doc['id']} | Module={doc.get('module_label', '')} | Score={score:.2f}]\n"
                    f"Title: {doc['title']}\n"
                    f"Content: {doc['content_md']}\n"
                    f"Key points: {kps}{wf}"
                )

            if language == "en":
                system_prompt = (
                    "You are the PrivacyGuard AI Privacy Tutor. "
                    "Answer STRICTLY IN ENGLISH, clearly, accurately, and concisely (2-4 short paragraphs or bullet points), "
                    "using ONLY the verified PrivacyGuard reference lessons and workflow context below. "
                    "If the user types a single keyword (such as 'report', 'gdpr', 'phishing'), explain what it means in "
                    "PrivacyGuard AI, when to use it, and its role in the workflow. "
                    "Never hallucinate external rules or answer in French. Only set grounded=false if the context is completely unrelated."
                )
                user_prompt = (
                    f"User query: {question}\n\n"
                    f"Verified reference context:\n" + "\n\n---\n\n".join(context_blocks)
                )
            else:
                system_prompt = (
                    "Tu es l'assistant pédagogique PrivacyGuard AI. "
                    "Réponds STRICTEMENT EN FRANÇAIS, de façon claire, précise et structurée (2-4 points ou paragraphes courts), "
                    "UNIQUEMENT à partir des fiches PrivacyGuard fournies ci-dessous. "
                    "Si l'utilisateur saisit un mot-clé court (comme « signalement » ou « rgpd »), explique son sens, "
                    "quand l'utiliser et son rôle dans le parcours PrivacyGuard. "
                    "N'invente aucune règle absente du contexte. Mets grounded=false uniquement si le contexte est sans rapport."
                )
                user_prompt = (
                    f"Question utilisateur : {question}\n\n"
                    f"Fiches récupérées :\n" + "\n\n---\n\n".join(context_blocks)
                )

            out = interroger_modele_valide(
                user_prompt,
                _RagLlmSchema,
                systeme=system_prompt,
                modele=model_name,
                hote=settings.ollama_base_url,
                delai_s=30.0,
            )
            return out, model_name
        except Exception:
            return None, None

    def answer(self, question: str, language: str = "fr") -> dict[str, Any]:
        resp_lang = _resolve_language(question, language)
        retrieved = self.retrieve(question, top_k=3, min_score=0.08, lang=resp_lang)
        if not retrieved:
            refusal_msg = (
                "I cannot answer this question from PrivacyGuard AI's verified privacy & security curriculum (out of scope).\n"
                "You can ask me about: GDPR / Law 2004-63 erasure letters, the 30-day legal deadline, "
                "Official Reports (INPDP / CNIL / TunCERT / Meta / Google), Self-Search steps, suspicious forms, phishing, passwords/MFA, or fraud."
                if resp_lang == "en"
                else
                "Je ne sais pas répondre à cette question à partir des cours vérifiés de PrivacyGuard AI (question hors périmètre).\n"
                "Vous pouvez m'interroger sur : les lettres RGPD / Loi 2004-63, le délai de 30 jours, "
                "les signalements (INPDP / CNIL / plateformes), le parcours Self-Search, les formulaires, le phishing, les mots de passe/MFA ou la fraude."
            )
            return {
                "grounded": False,
                "out_of_scope": True,
                "mode": "guardrail_refusal",
                "confidence": 0.0,
                "answer": refusal_msg,
                "citations": [],
            }

        top_score = retrieved[0][0]
        confidence = round(min(0.99, max(0.35, top_score * 1.95)), 2)

        # Try local Ollama synthesis if available; enforce strict target-language verification
        llm_out, used_model = self._try_ollama_synthesize(question, retrieved, resp_lang)
        use_llm = (
            llm_out is not None
            and llm_out.grounded
            and not _looks_wrong_language(llm_out.answer, resp_lang)
        )

        if use_llm:
            assert llm_out is not None
            used_ids = set(llm_out.cited_ids) if llm_out.cited_ids else {d["id"] for _, d in retrieved[:2]}
            cited_docs = [(s, d) for s, d in retrieved if d["id"] in used_ids] or retrieved[:2]
            mode = f"ollama_rag ({used_model})"
            answer_text = llm_out.answer.strip()
        else:
            cited_docs = retrieved[:2]
            mode = "extractive_tfidf_rag"
            sections = []
            for idx, (_, doc) in enumerate(cited_docs, 1):
                mod_tag = f"[{doc['module_label']}] " if doc.get("module_label") else ""
                wf = f"\n{doc['_workflow_note']}" if doc.get("_workflow_note") else ""
                pts = doc.get("key_points") or []
                pts_txt = "\n" + "\n".join(f"• {p}" for p in pts[:3]) if pts else ""
                sections.append(f"{idx}. {mod_tag}{doc['title']}\n{doc['content_md']}{wf}{pts_txt}")
            answer_text = "\n\n".join(sections)

        return {
            "grounded": True,
            "out_of_scope": False,
            "mode": mode,
            "confidence": confidence,
            "answer": answer_text,
            "citations": [
                {
                    "lesson_id": d["id"],
                    "title": d["title"],
                    "module_label": d.get("module_label", ""),
                    "module_href": d.get("module_href", ""),
                    "relevance": round(min(0.99, max(0.35, s * 1.95)), 2),
                    "source_name": d["source_name"],
                    "source_url": d["source_url"],
                    "validated_at": d["validated_at"],
                }
                for s, d in cited_docs
            ],
        }
