"""C5: Privacy Tutor — 21 Curated Micro-Lessons, 7-Theme Placement, Spaced Repetition, Charter, Certificate & RAG."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user
from app.core.database import Profile, TutorProgress, get_db

router = APIRouter(prefix="/api/v1/tutor", tags=["C5-tutor"])

THEMES = [
    {"id": "passwords_mfa", "label": "Mots de passe & MFA"},
    {"id": "phishing_social_engineering", "label": "Phishing & Ingénierie sociale"},
    {"id": "digital_rights_rgpd", "label": "Droits numériques (RGPD / Loi 2004-63)"},
    {"id": "data_minimization", "label": "Minimisation & Formulaires"},
    {"id": "digital_footprint", "label": "Empreinte numérique & OSINT"},
    {"id": "device_hygiene", "label": "Hygiène appareils & Navigateur"},
    {"id": "social_privacy", "label": "Vie privée sur les réseaux sociaux"},
]


def _build_catalogue() -> list[dict[str, Any]]:
    raw = [
        # 1. passwords_mfa (3 lessons)
        ("lesson-passwords-01", "passwords_mfa", "beginner", 4, "Mots de passe uniques et gestionnaires locaux",
         "Pourquoi ne jamais réutiliser un mot de passe entre services et comment choisir un gestionnaire.",
         "La réutilisation d'un mot de passe permet l'attaque par credential stuffing dès qu'un site subit une fuite. Utilisez un gestionnaire chiffré (Bitwarden, KeePassXC) avec une phrase secrète longue.",
         "ANSSI — Recommandations mots de passe", "https://www.ssi.gouv.fr/guide/recommandations-relatives-a-lauthentification-multifacteur-et-aux-mots-de-passe/",
         "Pourquoi éviter le même mot de passe sur plusieurs sites ?", ["Pour mémoriser moins vite", "Pour éviter qu'une fuite compromette tous vos autres comptes", "Pour accélérer la connexion"], 1),
        ("lesson-passwords-02", "passwords_mfa", "beginner", 5, "Contrôle k-anonymat sans exposer son secret",
         "Vérifier si un mot de passe a fuité via les 5 premiers caractères du hash SHA-1.",
         "Le protocole k-anonymat (Have I Been Pwned Range API) calcule le SHA-1 localement dans le navigateur et n'envoie que les 5 premiers caractères hexadécimaux. Votre mot de passe réel ne quitte jamais votre appareil.",
         "HIBP / NIST SP 800-63B", "https://haveibeenpwned.com/API/v3",
         "Combien de caractères du hash SHA-1 quittent le navigateur en mode k-anonymat ?", ["Tous (40)", "Les 5 premiers uniquement", "Aucun hash n'est calculé"], 1),
        ("lesson-passwords-03", "passwords_mfa", "intermediate", 6, "MFA TOTP et Passkeys (FIDO2) vs SMS",
         "Pourquoi préférer une application TOTP ou une Passkey face au SIM swapping.",
         "L'authentification par SMS est vulnérable au SIM swapping et à l'interception. Privilégiez une application TOTP (Aegis, FreeOTP) ou une Passkey FIDO2 liée au domaine pour résister au phishing.",
         "CNIL — Authentification multifacteur", "https://www.cnil.fr/fr/mots-de-passe-une-nouvelle-recommandation-pour-maitriser-sa-securite",
         "Quelle méthode MFA résiste le mieux au phishing et au SIM swapping ?", ["Code par SMS", "Passkey FIDO2 / clé matérielle", "Question secrète"], 1),

        # 2. phishing_social_engineering (3 lessons)
        ("lesson-phishing-01", "phishing_social_engineering", "beginner", 5, "Déjouer l'urgence artificielle et l'usurpation",
         "Repérer les trois leviers psychologiques d'un message frauduleux.",
         "Un message d'hameçonnage combine presque toujours l'urgence (« sous 24h »), une autorité (banque, Poste Tunisienne, CNSS) et une demande sensible (code OTP, paiement). Passez toujours par l'application officielle.",
         "Cybermalveillance / ANSI", "https://www.cybermalveillance.gouv.fr/tous-nos-contenus/fiches-reflexes/hameconnage-phishing",
         "Quel réflexe adopter face à un SMS bancaire demandant un code OTP ?", ["Cliquer vite", "Contacter la banque via son canal officiel sans cliquer", "Transférer le code"], 1),
        ("lesson-phishing-02", "phishing_social_engineering", "intermediate", 6, "Détecter homoglyphes, punycode et Reply-To piégés",
         "Lire un domaine suspect et vérifier SPF/DKIM/DMARC dans un .eml.",
         "Les attaquants utilisent des domaines sosies (p0ste-tn.xyz au lieu de poste.tn) ou le punycode (xn--). Dans un email, vérifiez si l'adresse Reply-To diffère de From et si SPF/DMARC échouent.",
         "RFC 7208 / DMARC.org", "https://dmarc.org/overview/",
         "Que révèle un champ Reply-To différent du domaine officiel dans un email ?", ["Une signature valide", "Un possible détournement de réponse par un tiers", "Un chiffrement TLS"], 1),
        ("lesson-phishing-03", "phishing_social_engineering", "advanced", 5, "Réagir en moins de 5 minutes après un clic",
         "Plan d'urgence si vous avez déjà cliqué ou saisi des identifiants.",
         "Si vous avez saisi un mot de passe ou un code bancaire : changez le mot de passe depuis un appareil sain, révoquez les sessions actives, faites opposition bancaire et conservez le fichier .eml pour signalement.",
         "CERT / ANSI Tunisie", "https://www.ansi.tn/",
         "Quelle est la première action après saisie d'un mot de passe sur un faux site ?", ["Supprimer son historique", "Changer le mot de passe et révoquer les sessions", "Ignorer"], 1),

        # 3. digital_rights_rgpd (3 lessons)
        ("lesson-rgpd-01", "digital_rights_rgpd", "beginner", 5, "Loi tunisienne 2004-63 et rôle de l'INPDP",
         "Vos droits fondamentaux sur vos données personnelles en Tunisie.",
         "La loi organique n° 2004-63 du 27 juillet 2004 protège les données personnelles en Tunisie. Elle garantit le droit d'accès, d'opposition et d'effacement sous contrôle de l'INPDP.",
         "INPDP Tunisie", "https://www.inpdp.nat.tn/",
         "Quelle autorité supervise la protection des données en Tunisie ?", ["INPDP", "ARCEP", "OMC"], 0),
        ("lesson-rgpd-02", "digital_rights_rgpd", "intermediate", 6, "Exercer l'effacement (Art. 17) et le délai d'un mois",
         "Rédiger une demande recevable avec preuves SHA-256 et suivre l'échéance.",
         "Sous le RGPD (Article 17), le responsable de traitement dispose d'un mois pour répondre à votre demande d'effacement ou de déréférencement. Conservez toujours l'URL, la date et l'empreinte de preuve.",
         "CNIL — Droit à l'effacement", "https://www.cnil.fr/fr/le-droit-leffacement-supprimer-vos-donnees-en-ligne",
         "Quel est le délai légal standard de réponse à une demande d'effacement RGPD ?", ["48 heures", "1 mois", "6 mois"], 1),
        ("lesson-rgpd-03", "digital_rights_rgpd", "advanced", 7, "Constituer un dossier d'escalade recevable",
         "Passer du refus ou silence à une plainte structurée auprès de l'autorité.",
         "En l'absence de réponse après 30 jours, rassemblez la chronologie des échanges, les captures horodatées et les empreintes SHA-256 pour saisir l'INPDP ou la CNIL.",
         "CNIL / INPDP Guide Plaintes", "https://www.cnil.fr/fr/plaintes",
         "Que doit contenir un dossier d'escalade après 30 jours sans réponse ?", ["Uniquement un lien", "Chronologie, preuve d'envoi et captures horodatées", "Votre mot de passe"], 1),

        # 4. data_minimization (3 lessons)
        ("lesson-min-01", "data_minimization", "beginner", 4, "Minimisation : ne donner que l'indispensable",
         "Évaluer la proportionnalité de chaque champ avant de valider un formulaire.",
         "Selon l'article 5 du RGPD, la collecte doit être adéquate, pertinente et limitée au nécessaire. Une newsletter n'exige que votre email (ou un alias), jamais votre CIN ou date de naissance.",
         "CNIL — Principe de minimisation", "https://www.cnil.fr/fr/definition/minimisation-des-donnees",
         "Une boutique demandant votre numéro CIN pour une simple newsletter respecte-t-elle la minimisation ?", ["Oui", "Non, c'est excessif", "Seulement en HTTP"], 1),
        ("lesson-min-02", "data_minimization", "beginner", 5, "Déjouer les dark patterns dans les formulaires",
         "Repérer les cases pré-cochées, le confirm-shaming et le consentement forcé.",
         "Un consentement valide doit être libre, spécifique et actif. Les cases marketing pré-cochées ou les boutons culpabilisants constituent des dark patterns contraires à la réglementation.",
         "CNIL — Design & Dark Patterns", "https://www.cnil.fr/fr/design-et-rgpd",
         "Une case marketing pré-cochée est-elle un consentement valide ?", ["Oui par défaut", "Non, le consentement doit résulter d'un acte positif clair", "Oui sur mobile"], 1),
        ("lesson-min-03", "data_minimization", "intermediate", 5, "Utiliser des alias email pour compartimenter ses comptes",
         "Tracer les fuites et limiter la corrélation entre services avec des alias.",
         "Les alias (ex. nom+service@domaine ou relais jetables) permettent d'identifier immédiatement quel service a vendu ou fuité votre adresse et de bloquer les spams ciblés.",
         "EFF — Compartimentation", "https://ssd.eff.org/",
         "Quel est l'avantage principal d'un alias unique par service ?", ["Augmenter la vitesse Wi-Fi", "Identifier la source d'une fuite et cloisonner son identité", "Remplacer le chiffrement HTTPS"], 1),

        # 5. digital_footprint (3 lessons)
        ("lesson-osint-01", "digital_footprint", "beginner", 5, "Ce qu'un attaquant déduit en 5 minutes d'OSINT",
         "Comprendre la corrélation entre nom, ville, employeur et anciens profils.",
         "En croisant un annuaire professionnel, une ancienne inscription de forum et une fuite publique, un attaquant construit un prétexte de spear phishing très crédible. Réduire ces attributs coupe la chaîne.",
         "EFF Surveillance Self-Defense", "https://ssd.eff.org/",
         "Pourquoi combiner ville, employeur et email facilite le spear phishing ?", ["Cela rend les prétextes beaucoup plus crédibles", "Cela bloque les spams", "Aucun impact"], 0),
        ("lesson-osint-02", "digital_footprint", "intermediate", 5, "Fermer les comptes dormants à risque",
         "Prioriser la suppression des anciens comptes présents dans des fuites.",
         "Les comptes créés il y a des années et oubliés conservent d'anciens mots de passe et données personnelles. Priorisez la fermeture des comptes ayant subi une brèche.",
         "PrivacyGuides — Hygiène comptes", "https://www.privacyguides.org/",
         "Quels comptes anciens faut-il supprimer en priorité ?", ["Ceux utilisés hier", "Ceux associés à des fuites connues ou données sensibles", "Aucun"], 1),
        ("lesson-osint-03", "digital_footprint", "intermediate", 4, "Vérifier son identité avant toute recherche",
         "Pourquoi le principe P1 (self-search only) protège contre le harcèlement.",
         "Un outil de recherche d'exposition ne doit jamais permettre d'enquêter sur un tiers. La vérification préalable de propriété (OTP, bio-code) garantit l'usage strictement personnel.",
         "PrivacyGuard Architecture P1", "https://www.cnil.fr/fr",
         "Que garantit la vérification obligatoire d'un identifiant avant scan ?", ["Le blocage des recherches sur des tiers non consentants", "Des pubs ciblées", "L'envoi automatique de SMS"], 0),

        # 6. device_hygiene (3 lessons)
        ("lesson-dev-01", "device_hygiene", "beginner", 4, "Mises à jour, chiffrement disque et verrouillage",
         "Fermer les failles connues sur smartphone et ordinateur.",
         "Activez le chiffrement complet du disque (BitLocker, FileVault, chiffrement Android/iOS), un code PIN fort et les mises à jour automatiques de sécurité.",
         "ANSSI — Hygiène numérique", "https://www.ssi.gouv.fr/guide/guide-dhygiene-informatique/",
         "Pourquoi activer le chiffrement complet du disque ?", ["Pour économiser la batterie", "Pour protéger les données en cas de vol ou perte de l'appareil", "Pour accélérer le Wi-Fi"], 1),
        ("lesson-dev-02", "device_hygiene", "intermediate", 5, "Permissions minimales des extensions navigateur",
         "Contrôler ce qu'une extension lit sur vos pages web.",
         "Une extension analysant des formulaires ne doit jamais lire les valeurs saisies (FR-F10) ni demander l'accès à tout votre historique si activeTab suffit.",
         "Chrome Extensions Security", "https://developer.chrome.com/docs/extensions/develop/concepts/permission-warnings",
         "Quelle bonne pratique respecte le moindre privilège pour une extension Manifest V3 ?", ["Lire toutes les frappes clavier", "Limiter les permissions (activeTab) et ne jamais lire input.value", "Désactiver HTTPS"], 1),
        ("lesson-dev-03", "device_hygiene", "intermediate", 4, "Séparer Wi-Fi public, VPN et DNS chiffrés",
         "Limiter l'interception sur les réseaux non fiables.",
         "Sur un Wi-Fi public, évitez les opérations sensibles sans VPN de confiance et activez le DNS sur HTTPS (DoH) ainsi que la vérification stricte HTTPS.",
         "EFF — Réseaux publics", "https://ssd.eff.org/",
         "Que protège le HTTPS sur un Wi-Fi public ?", ["Le contenu échangé entre votre navigateur et le serveur", "L'alimentation électrique", "Le mot de passe du routeur"], 0),

        # 7. social_privacy (3 lessons)
        ("lesson-soc-01", "social_privacy", "beginner", 4, "Durcir la visibilité de ses profils sociaux",
         "Limiter l'indexation par les moteurs de recherche et la visibilité des listes d'amis.",
         "Désactivez l'indexation publique par les moteurs de recherche, masquez votre numéro de téléphone/email et restreignez les listes de contacts visibles.",
         "CNIL — Maîtriser ses réseaux sociaux", "https://www.cnil.fr/fr/maitriser-ses-reseaux-sociaux",
         "Pourquoi masquer sa liste d'amis / relations sur un réseau social ?", ["Pour éviter le ciblage de proches par usurpation d'identité", "Pour avoir plus de likes", "Aucun effet"], 0),
        ("lesson-soc-02", "social_privacy", "intermediate", 5, "Réagir face à l'usurpation ou au cyberharcèlement",
         "Collecter les preuves (URL, horodatage, hash) avant de signaler.",
         "Avant de bloquer un faux compte ou un harceleur, capturez l'URL exacte, l'horodatage et conservez les preuves pour le signalement plateforme, INPDP ou autorités.",
         "Cybermalveillance — Usurpation", "https://www.cybermalveillance.gouv.fr/",
         "Que faire avant de bloquer un compte usurpateur ?", ["Rien", "Capturer l'URL, l'horodatage et constituer un dossier de preuves", "Lui envoyer son mot de passe"], 1),
        ("lesson-soc-03", "social_privacy", "advanced", 5, "Télécharger et auditer son archive RGPD (export ZIP)",
         "Comprendre ce que les plateformes conservent sur vous.",
         "Demandez votre archive d'export (Meta, Google, LinkedIn), inspectez les autorisations d'applications tierces OAuth et révoquez celles qui sont inutilisées.",
         "CNIL — Droit à la portabilité", "https://www.cnil.fr/fr/le-droit-la-portabilite-en-questions",
         "Que permet l'audit de votre archive d'export sociale ?", ["Découvrir les données collectées et révoquer les applis tierces obsolètes", "Supprimer Internet", "Contourner le RGPD"], 0),
    ]

    lessons = []
    for lid, theme, level, dur, title, summary, content, src_name, src_url, q_txt, q_opts, q_ans in raw:
        lessons.append({
            "id": lid,
            "theme": theme,
            "level": level,
            "language": "fr",
            "available_languages": ["fr", "en", "ar"],
            "duration_minutes": dur,
            "title": title,
            "summary": summary,
            "content_md": content,
            "source_name": src_name,
            "source_url": src_url,
            "validated_at": "2026-11-29",
            "quiz": [{"question": q_txt, "options": q_opts, "correct_index": q_ans}],
        })
    return lessons


LESSONS_CATALOGUE = _build_catalogue()

STOPWORDS = frozenset({
    "est", "les", "des", "une", "que", "qui", "pour", "dans", "avec", "sur", "par",
    "pas", "plus", "comment", "quelle", "quel", "quels", "quelles", "quoi", "the",
    "and", "for", "with", "what", "how", "why", "can", "are", "mon", "mes", "vos", "sont",
})


class PlacementSubmit(BaseModel):
    answers: dict[str, int]  # theme_id -> 0/1/2 self-score or quiz score


class QuizSubmitRequest(BaseModel):
    lesson_id: str
    answers: list[int]


class TriggerEventRequest(BaseModel):
    trigger_type: str  # password_leaked | phish_clicked | scam_type | excessive_form | erasure_needed


class RagQueryRequest(BaseModel):
    question: str
    language: str = "fr"


class CharterUpdateRequest(BaseModel):
    commitments: list[str]
    signed: bool = True


@router.get("/catalogue")
async def get_catalogue(user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(TutorProgress).where(TutorProgress.user_id == user.id))
    rows = res.scalars().all()
    progress = {
        p.theme: {
            "skill_score": p.skill_score,
            "streak_days": p.streak_days,
            "completed_lessons": json.loads(p.completed_lessons_json or "[]"),
            "badges": json.loads(p.badges_json or "[]"),
            "next_review_at": p.next_review_at.isoformat() if p.next_review_at else None,
            "interval_days": p.interval_days,
        }
        for p in rows
    }
    total_completed = sum(len(v["completed_lessons"]) for v in progress.values())
    all_badges = sorted({b for v in progress.values() for b in v["badges"]})
    return {
        "themes": THEMES,
        "lessons": LESSONS_CATALOGUE,
        "total_lessons": len(LESSONS_CATALOGUE),
        "completed_count": total_completed,
        "badges": all_badges,
        "certificate_eligible": total_completed >= 5,
        "progress": progress,
        "charter": json.loads(user.charter_json or "{}"),
    }


@router.post("/placement")
async def submit_placement_test(
    body: PlacementSubmit,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-T01: 7-theme placement test computing initial skill profile & adaptive priority."""
    weakest_themes: list[str] = []
    for t in THEMES:
        tid = t["id"]
        raw_val = body.answers.get(tid, 1)
        score = max(20, min(100, int(raw_val) * 35 + 25))
        if score < 70:
            weakest_themes.append(tid)

        res = await db.execute(select(TutorProgress).where(TutorProgress.user_id == user.id, TutorProgress.theme == tid))
        prog = res.scalar_one_or_none()
        if not prog:
            prog = TutorProgress(user_id=user.id, theme=tid, skill_score=score, next_review_at=datetime.now(timezone.utc) + timedelta(days=1))
            db.add(prog)
        else:
            prog.skill_score = score
    await db.commit()
    recommended = [l for l in LESSONS_CATALOGUE if l["theme"] in weakest_themes][:4]
    return {"recommended_themes": weakest_themes, "recommended_lessons": recommended}


@router.post("/quiz/submit")
async def submit_quiz(
    body: QuizSubmitRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    lesson = next((l for l in LESSONS_CATALOGUE if l["id"] == body.lesson_id), None)
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")

    quiz = lesson.get("quiz", [])
    correct = sum(1 for idx, q in enumerate(quiz) if idx < len(body.answers) and body.answers[idx] == q["correct_index"])
    score = int((correct / len(quiz)) * 100) if quiz else 100

    res = await db.execute(select(TutorProgress).where(TutorProgress.user_id == user.id, TutorProgress.theme == lesson["theme"]))
    prog = res.scalar_one_or_none()

    # FR-T08: Spaced repetition interval update
    new_interval = 3 if score >= 80 else 1
    next_rev = datetime.now(timezone.utc) + timedelta(days=new_interval)

    if not prog:
        prog = TutorProgress(
            user_id=user.id,
            theme=lesson["theme"],
            skill_score=score,
            streak_days=1,
            completed_lessons_json=json.dumps([lesson["id"]]),
            badges_json=json.dumps(["premier_pas"] if score >= 50 else []),
            next_review_at=next_rev,
            interval_days=new_interval,
        )
        db.add(prog)
    else:
        completed = set(json.loads(prog.completed_lessons_json or "[]"))
        completed.add(lesson["id"])
        prog.completed_lessons_json = json.dumps(sorted(completed))
        prog.skill_score = max(prog.skill_score, score)
        prog.streak_days += 1
        prog.interval_days = min(30, prog.interval_days * 2 if score >= 80 else 1)
        prog.next_review_at = datetime.now(timezone.utc) + timedelta(days=prog.interval_days)
        badges = set(json.loads(prog.badges_json or "[]"))
        badges.add("premier_pas")
        if len(completed) >= 3:
            badges.add(f"expert_{lesson['theme']}")
        prog.badges_json = json.dumps(sorted(badges))

    await db.commit()
    return {
        "lesson_id": lesson["id"],
        "score": score,
        "passed": score >= 50,
        "next_review_in_days": prog.interval_days,
    }


@router.post("/triggers")
async def contextual_trigger(body: TriggerEventRequest):
    """Contract I-15 / FR-S97 / FR-T14: One-click contextual lesson mapping."""
    mapping = {
        "password_leaked": "lesson-passwords-02",
        "phish_clicked": "lesson-phishing-03",
        "scam_type": "lesson-phishing-01",
        "excessive_form": "lesson-min-01",
        "erasure_needed": "lesson-rgpd-02",
        "impersonation": "lesson-soc-02",
    }
    lid = mapping.get(body.trigger_type, "lesson-osint-01")
    lesson = next((l for l in LESSONS_CATALOGUE if l["id"] == lid), LESSONS_CATALOGUE[0])
    return {"trigger_type": body.trigger_type, "recommended_lesson": lesson}


@router.post("/ask")
async def ask_rag_tutor(body: RagQueryRequest):
    """FR-T06: Grounded RAG Q&A over curated catalogue with citations and out-of-scope refusal."""
    q_tokens = {
        t for t in re.findall(r"[a-zA-ZÀ-ÿ0-9\-]{3,}", body.question.lower())
        if t not in STOPWORDS
    }
    scored: list[tuple[int, dict[str, Any]]] = []
    for lesson in LESSONS_CATALOGUE:
        corpus_tokens = set(
            re.findall(
                r"[a-zA-ZÀ-ÿ0-9\-]{3,}",
                f"{lesson['title']} {lesson['summary']} {lesson['content_md']}".lower(),
            )
        )
        overlap = len(q_tokens & corpus_tokens)
        if overlap > 0:
            scored.append((overlap, lesson))

    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored:
        return {
            "grounded": False,
            "out_of_scope": True,
            "answer": (
                "Je ne sais pas répondre à cette question à partir des fiches vérifiées de PrivacyGuard AI (hors périmètre). "
                "Posez une question sur les mots de passe/MFA, le phishing, la loi 2004-63 / RGPD, "
                "les dark patterns, l'OSINT ou l'hygiène numérique."
            ),
            "citations": [],
        }

    top = [item[1] for item in scored[:2]]
    answer = "\n\n".join(f"• Selon « {l['title']} » : {l['content_md']}" for l in top)
    return {
        "grounded": True,
        "out_of_scope": False,
        "answer": answer,
        "citations": [
            {
                "lesson_id": l["id"],
                "title": l["title"],
                "source_name": l["source_name"],
                "source_url": l["source_url"],
                "validated_at": l["validated_at"],
            }
            for l in top
        ],
    }


@router.post("/charter")
async def save_personal_charter(
    body: CharterUpdateRequest,
    user: Profile = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """FR-T10: Guided Personal Security Charter."""
    payload = {
        "commitments": body.commitments,
        "signed": body.signed,
        "signed_at": datetime.now(timezone.utc).isoformat(),
    }
    user.charter_json = json.dumps(payload, ensure_ascii=False)
    await db.commit()
    return payload


@router.get("/links-health")
async def check_catalogue_links():
    """FR-T12: Verify every lesson in catalogue carries a source URL and validation date."""
    missing = [l["id"] for l in LESSONS_CATALOGUE if not l.get("source_url") or not l.get("validated_at")]
    return {
        "total_lessons": len(LESSONS_CATALOGUE),
        "all_valid_metadata": len(missing) == 0,
        "missing_metadata_ids": missing,
    }
