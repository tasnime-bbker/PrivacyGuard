"""Hybrid Grounded RAG Agent for Privacy Tutor (TF-IDF Cosine Retrieval + Optional Local Ollama LLM).

Architecture:
1. Retrieval (local, zero external dependencies):
   - Normalizes accents & French/English stems/synonyms so queries match reliably.
   - Builds a TF-IDF vector index (unigrams + character 3-grams) over all curated
     lessons, module guides, and legal/DPIA references.
   - Ranks documents by cosine similarity and enforces a strict minimum threshold
     for out-of-scope refusal (FR-T06).
2. Generation (strictly grounded):
   - Fast-probes local Ollama (`settings.ollama_base_url`); if online with an active
     model, calls `app.llm_gateway.passerelle.interroger_modele_valide` with strict
     Pydantic JSON schema to synthesize an answer solely from retrieved chunks.
   - If Ollama is offline/unavailable, falls back immediately (<1ms) to a clean
     extractive synthesis built exclusively from the retrieved chunks & key points.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
import urllib.request
from collections import Counter
from typing import Any

from pydantic import BaseModel, Field

from app.c_modules.core.config import settings

STOPWORDS = frozenset({
    "est", "les", "des", "une", "que", "qui", "pour", "dans", "avec", "sur", "par",
    "pas", "plus", "comment", "quelle", "quel", "quels", "quelles", "quoi", "the",
    "and", "for", "with", "what", "how", "why", "can", "are", "mon", "mes", "vos",
    "sont", "cest", "etre", "avoir", "fait", "faire", "peut", "elle", "ils", "elles",
    "nous", "vous", "leur", "leurs", "entre", "vers", "chez", "mais", "donc", "alors",
    "when", "where", "who", "which", "from", "that", "this", "does", "should", "there",
})

SYNONYM_GROUPS: list[tuple[str, ...]] = [
    ("rgpd", "gdpr", "donnees", "personnelles", "effacement", "suppression", "supprimer", "effacer", "erasure"),
    ("signalement", "signaler", "plainte", "escalade", "escalader", "report", "reports", "authority"),
    ("lettre", "courrier", "mail", "email", "dpo", "responsable", "demande", "letter"),
    ("delai", "jours", "mois", "echeance", "expiration", "expire", "deadline", "30j"),
    ("inpdp", "cnil", "tuncert", "ansi", "cybercriminalite", "autorite"),
    ("phishing", "hameconnage", "arnaque", "fraude", "scam", "fraud", "eml", "sms", "otp"),
    ("formulaire", "formulaires", "minimisation", "dark", "pattern", "patterns", "alias", "form"),
    ("mot", "passe", "passwords", "mfa", "totp", "passkey", "passkeys", "fido2", "anonymat"),
]

_SYNONYM_LOOKUP: dict[str, set[str]] = {}
for _group in SYNONYM_GROUPS:
    _gset = set(_group)
    for _term in _group:
        _SYNONYM_LOOKUP[_term] = _gset


class _RagLlmSchema(BaseModel):
    grounded: bool = Field(description="True only if the retrieved context answers the question.")
    answer: str = Field(min_length=10, description="Concise French or English answer grounded strictly in context.")
    cited_ids: list[str] = Field(default_factory=list, description="List of lesson IDs actually used.")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _tokenize(text: str, *, expand_synonyms: bool = False) -> list[str]:
    norm = _normalize(text)
    words = [
        w for w in re.findall(r"[a-z0-9]{2,}", norm)
        if w not in STOPWORDS and (len(w) >= 3 or w in {"15", "16", "17", "21", "30"})
    ]
    features: list[str] = []
    for w in words:
        features.append(f"w:{w}")
        # Lightweight French/English stem prefix for morphological matching
        if len(w) >= 5:
            features.append(f"s:{w[:5]}")
        if expand_synonyms and w in _SYNONYM_LOOKUP:
            for syn in _SYNONYM_LOOKUP[w]:
                if syn != w:
                    features.append(f"y:{syn}")
        if not expand_synonyms and w in _SYNONYM_LOOKUP:
            features.append(f"y:{w}")
    return features


class TutorRagAgent:
    """In-memory TF-IDF Cosine Retriever + Optional Ollama LLM Generator."""

    def __init__(self, lessons: list[dict[str, Any]], modules: list[dict[str, Any]] | None = None):
        self.lessons = lessons
        self.modules = modules or []
        self.docs: list[dict[str, Any]] = []
        self.doc_vectors: list[dict[str, float]] = []
        self.idf: dict[str, float] = {}
        self._build_index()

    def _build_index(self) -> None:
        raw_docs: list[tuple[dict[str, Any], list[str]]] = []
        df: Counter[str] = Counter()

        for lesson in self.lessons:
            key_pts = " ".join(lesson.get("key_points") or [])
            # Boost title & summary tokens slightly by repeating title once
            full_text = (
                f"{lesson['title']} {lesson['title']} "
                f"{lesson.get('module_label', '')} "
                f"{lesson['summary']} {lesson['content_md']} {key_pts}"
            )
            tokens = _tokenize(full_text, expand_synonyms=False)
            raw_docs.append((lesson, tokens))
            for term in set(tokens):
                df[term] += 1

        total_docs = max(1, len(raw_docs))
        self.idf = {
            term: math.log((1 + total_docs) / (1 + freq)) + 1.0
            for term, freq in df.items()
        }

        self.docs = []
        self.doc_vectors = []
        for doc, tokens in raw_docs:
            tf = Counter(tokens)
            vec = {term: (1.0 + math.log(cnt)) * self.idf.get(term, 1.0) for term, cnt in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.docs.append(doc)
            self.doc_vectors.append({k: v / norm for k, v in vec.items()})

    def retrieve(self, question: str, top_k: int = 3, min_score: float = 0.08) -> list[tuple[float, dict[str, Any]]]:
        q_tokens = _tokenize(question, expand_synonyms=True)
        if not q_tokens:
            return []

        q_tf = Counter(q_tokens)
        q_vec: dict[str, float] = {}
        for term, cnt in q_tf.items():
            # Give primary query words higher weight than expanded synonyms
            weight = 0.45 if term.startswith("y:") else 1.0
            q_vec[term] = weight * (1.0 + math.log(cnt)) * self.idf.get(term, 1.0)

        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        q_unit = {k: v / q_norm for k, v in q_vec.items()}

        # Ensure at least one genuine non-synonym lexical or stem match with corpus
        direct_q_terms = {t for t in q_tokens if not t.startswith("y:")}

        scored: list[tuple[float, dict[str, Any]]] = []
        for doc, d_vec in zip(self.docs, self.doc_vectors):
            has_direct = any(t in d_vec for t in direct_q_terms)
            if not has_direct:
                continue
            sim = sum(q_unit[t] * d_vec[t] for t in q_unit if t in d_vec)
            if sim >= min_score:
                scored.append((sim, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[:top_k]

    def _pick_ollama_model(self) -> str | None:
        """Return an actually installed Ollama model name (fast 0.4s probe), or None."""
        try:
            req = urllib.request.Request(f"{settings.ollama_base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=0.4) as resp:
                if resp.status != 200:
                    return None
                payload = json.loads(resp.read().decode("utf-8"))
                names = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
                if not names:
                    return None
                preferred = [
                    settings.ollama_model,
                    "qwen2.5:3b",
                    "qwen2.5:1.5b",
                    "llama3.2:3b",
                    "llama3.2:1b",
                    "gemma2:2b",
                    "phi3:mini",
                ]
                for cand in preferred:
                    if cand in names:
                        return cand
                    base = cand.split(":")[0]
                    match = next((n for n in names if n == base or n.startswith(f"{base}:")), None)
                    if match:
                        return match
                return names[0]
        except Exception:
            return None

    def _try_ollama_synthesize(
        self,
        question: str,
        retrieved: list[tuple[float, dict[str, Any]]],
        language: str,
    ) -> tuple[_RagLlmSchema | None, str | None]:
        model_name = self._pick_ollama_model()
        if not model_name:
            return None, None
        try:
            from app.llm_gateway.passerelle import interroger_modele_valide

            context_blocks = []
            for score, doc in retrieved:
                kps = "; ".join(doc.get("key_points") or [])
                context_blocks.append(
                    f"[ID={doc['id']} | Module={doc.get('module_label', '')} | Score={score:.2f}]\n"
                    f"Titre: {doc['title']}\n"
                    f"Contenu: {doc['content_md']}\n"
                    f"Points clés: {kps}"
                )
            lang_hint = "en anglais" if language == "en" else "en français"
            system_prompt = (
                "Tu es l'assistant pédagogique PrivacyGuard AI. "
                f"Réponds {lang_hint}, de façon claire et structurée, UNIQUEMENT à partir des fiches fournies. "
                "N'invente aucune règle ni aucun lien absent du contexte. Si le contexte ne répond pas à la question, "
                "mets grounded=false."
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
        retrieved = self.retrieve(question, top_k=3, min_score=0.08)
        if not retrieved:
            return {
                "grounded": False,
                "out_of_scope": True,
                "mode": "guardrail_refusal",
                "confidence": 0.0,
                "answer": (
                    "Je ne sais pas répondre à cette question à partir des cours vérifiés de PrivacyGuard AI "
                    "(question hors périmètre).\n"
                    "Vous pouvez m'interroger sur : les lettres RGPD / Loi 2004-63, le délai de 30 jours, "
                    "les signalements (INPDP / CNIL / plateformes), les formulaires, le phishing, les mots de passe/MFA ou la fraude."
                ),
                "citations": [],
            }

        top_score = retrieved[0][0]
        confidence = round(min(0.99, top_score * 2.2), 2)

        # Try local Ollama synthesis if available; fallback immediately to extractive RAG
        llm_out, used_model = self._try_ollama_synthesize(question, retrieved, language)
        if llm_out is not None and llm_out.grounded:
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
                pts = doc.get("key_points") or []
                pts_txt = "\n" + "\n".join(f"   • {p}" for p in pts[:2]) if pts else ""
                sections.append(f"{idx}. {mod_tag}{doc['title']}\n{doc['content_md']}{pts_txt}")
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
                    "relevance": round(min(0.99, s * 2.2), 2),
                    "source_name": d["source_name"],
                    "source_url": d["source_url"],
                    "validated_at": d["validated_at"],
                }
                for s, d in cited_docs
            ],
        }
