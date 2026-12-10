"""Frozen Contract Stubs for Member A & Member B Dependencies (Section 5.1).

Provides clearly-labelled stubs so Member C (C0-C8) works standalone:
- I-03/I-04: Guardian & Consent stub (age gate + verified channel + simulation consent)
- I-08/I-09: Masking & LLM Gateway stub (safe bounded-field drafting, zero unmasked PII)
- I-10/I-16: Fixture Confirmed Findings with capture SHA-256 hashes & controller hints
- I-12: Simulation Scenario generator stub (fictional brands + [PRIVACYGUARD-SIMULATION])
- I-13/I-14: safe_inspect & FraudVerdict analyzer stub
"""
from __future__ import annotations

import email
import hashlib
import re
import uuid
from email.policy import default as email_policy
from typing import Any
from urllib.parse import urlparse

SIMULATION_MARKER = "[PRIVACYGUARD-SIMULATION]"

# I-16: Confirmed Findings fixtures from Member B (with A5 capture hashes)
FIXTURE_FINDINGS: list[dict[str, Any]] = [
    {
        "id": "find-001",
        "domain": "annuaire-public.example.tn",
        "source_url": "https://annuaire-public.example.tn/profil/amine-ben-ali",
        "capture_hash": hashlib.sha256(b"fixture-capture-annuaire-public-4091").hexdigest(),
        "captured_at": "2026-11-28T14:20:00Z",
        "category": "contact",
        "severity": "high",
        "masked_excerpt": "<PERSON_1>, Tunis — <EMAIL_1> / <PHONE_1> (données professionnelles publiées sans consentement)",
        "controller_hint": "Annuaire Public Tunisie",
        "controller_email": "dpo@annuaire-public.example.tn",
        "exposed_attributes": ["full_name", "email", "phone", "city", "employer"],
    },
    {
        "id": "find-002",
        "domain": "forum-etudiants.example.tn",
        "source_url": "https://forum-etudiants.example.tn/u/amine_tn",
        "capture_hash": hashlib.sha256(b"fixture-capture-forum-etudiants-2021").hexdigest(),
        "captured_at": "2026-11-28T15:05:00Z",
        "category": "old_account",
        "severity": "medium",
        "masked_excerpt": "Ancien profil public <HANDLE_1> actif à Tunis (école mentionnée).",
        "controller_hint": "Administration Forum Étudiants",
        "controller_email": "privacy@forum-etudiants.example.tn",
        "exposed_attributes": ["handle", "city", "school"],
    },
    {
        "id": "find-003",
        "domain": "breach-catalogue.example.org",
        "source_url": "https://breach-catalogue.example.org/2023/dump-19",
        "capture_hash": hashlib.sha256(b"fixture-capture-breach-catalogue-19").hexdigest(),
        "captured_at": "2026-11-29T09:12:00Z",
        "category": "leaked_password",
        "severity": "critical",
        "masked_excerpt": "Fuite de base de données (2023) exposant <EMAIL_1> et mot de passe haché.",
        "controller_hint": "Archive Breach Support",
        "controller_email": "abuse@breach-catalogue.example.org",
        "exposed_attributes": ["email", "breach_exposure"],
    },
]

# I-12: Realistic Bilingual Simulation Scenarios (Mix of Subtle Phishing & Legitimate Normal Messages)
SIMULATION_SCENARIO_STUBS: dict[str, dict[str, Any]] = {
    "urgent_delivery": {
        "brand": "RapidPost — La Poste Tunisienne",
        "brand_en": "RapidPost — Tunisian Post",
        "is_phishing": True,
        "sender": "Service Dédouanement <notif@poste-express-tn.com>",
        "reply_to": "collect.paiement@gmail.com",
        "auth_header": "SPF: fail | DMARC: fail",
        "preview_url": "https://poste-express-tn.com/dedouanement/TN-9482",
        "fr": {
            "subject": "Envoi TN-9482 : régularisation postale requise",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Votre colis à destination de {city} est retenu au centre logistique pour frais de traitement de 3,80 TND.\n"
                "Pour éviter le retour à l'expéditeur sous 24 heures, veuillez confirmer votre adresse de livraison via le bordereau en ligne :\n"
                "https://poste-express-tn.com/dedouanement/TN-9482\n\n"
                "Merci de votre diligence,\nService Clients RapidPost"
            ),
            "clues": [
                "Domaine lookalike « poste-express-tn.com » au lieu du domaine officiel « poste.tn »",
                "Adresse Reply-To détournée vers un webmail personnel (gmail.com)",
                "Authentification SPF/DMARC en échec et demande de paiement par lien",
            ],
        },
        "en": {
            "subject": "Shipment TN-9482: postal clearance fee pending",
            "body": (
                "{marker}\nHello {name},\n\n"
                "Your parcel addressed to {city} is awaiting a 3.80 TND customs handling settlement at our hub.\n"
                "To prevent automatic return within 24 hours, confirm your delivery address using the portal below:\n"
                "https://poste-express-tn.com/dedouanement/TN-9482\n\n"
                "Regards,\nRapidPost Customer Desk"
            ),
            "clues": [
                "Lookalike domain 'poste-express-tn.com' instead of the official 'poste.tn' domain",
                "Reply-To points to an unrelated personal Gmail address",
                "Failed SPF/DMARC checks combined with a fee payment link under time pressure",
            ],
        },
    },
    "legit_parcel_pickup": {
        "brand": "La Poste Tunisienne — RapidPost",
        "brand_en": "Tunisian Post — RapidPost",
        "is_phishing": False,
        "sender": "Notifications RapidPost <notifications@poste.tn>",
        "reply_to": "notifications@poste.tn",
        "auth_header": "SPF: pass | DMARC: pass",
        "preview_url": "https://www.poste.tn/suivi",
        "fr": {
            "subject": "Avis de disponibilité : recommandé n° EE49102841TN",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Votre envoi recommandé n° EE49102841TN est disponible au bureau de poste de votre secteur ({city}).\n"
                "Aucun paiement en ligne n'est demandé. Présentez-vous au guichet muni de votre pièce d'identité ou vérifiez le suivi directement sur le portail officiel :\n"
                "https://www.poste.tn/suivi\n\n"
                "La Poste Tunisienne"
            ),
            "clues": [
                "Expéditeur officiel authentifié sur @poste.tn (SPF: pass, DMARC: pass)",
                "Aucune demande de paiement, carte bancaire ou mot de passe en ligne",
                "Renvoie vers le domaine racine officiel www.poste.tn sans urgence abusive",
            ],
        },
        "en": {
            "subject": "Delivery Availability Notice: Registered Item #EE49102841TN",
            "body": (
                "{marker}\nHello {name},\n\n"
                "Your registered parcel #EE49102841TN is ready for pickup at your local post office ({city}).\n"
                "No online payment is required. Bring a valid ID to the counter or check tracking directly on the official portal:\n"
                "https://www.poste.tn/suivi\n\n"
                "Tunisian Post — RapidPost"
            ),
            "clues": [
                "Authenticated sender on the genuine @poste.tn domain (SPF: pass, DMARC: pass)",
                "Requests zero online fees, card details, OTP codes, or passwords",
                "Links solely to the official www.poste.tn portal without pressure tactics",
            ],
        },
    },
    "bank_mfa_reset": {
        "brand": "BIAT Sécurité",
        "brand_en": "BIAT Security",
        "is_phishing": True,
        "sender": "BIAT Sécurité <alerte@biat.com.tn.verify-client.net>",
        "reply_to": "helpdesk@verify-client.net",
        "auth_header": "SPF: pass (verify-client.net) | DMARC: fail",
        "preview_url": "https://biat.com.tn.verify-client.net/auth/check",
        "fr": {
            "subject": "Blocage préventif d'un virement sortant — Réf. 7741",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Un virement de 1 450,00 TND initié vers un nouveau bénéficiaire a été mis en attente.\n"
                "S'il ne s'agit pas de vous, annulez l'opération sous 30 minutes en validant votre code OTP sur votre espace sécurisé :\n"
                "https://biat.com.tn.verify-client.net/auth/check\n\n"
                "Département Contrôle & Fraude"
            ),
            "clues": [
                "Piège de sous-domaine inversé : le vrai domaine enregistré est « verify-client.net », pas « biat.com.tn »",
                "DMARC en échec malgré un SPF valide sur le domaine de l'attaquant",
                "Demande d'annulation urgente d'un virement via saisie de code OTP",
            ],
        },
        "en": {
            "subject": "Preventive Hold on Outbound Wire #7741",
            "body": (
                "{marker}\nHello {name},\n\n"
                "A 1,450.00 TND outbound transfer to a new beneficiary has been placed on hold.\n"
                "If you did not initiate this request, cancel it within 30 minutes by confirming your SMS OTP code below:\n"
                "https://biat.com.tn.verify-client.net/auth/check\n\n"
                "Fraud Prevention Desk"
            ),
            "clues": [
                "Subdomain spoofing trick: the actual root domain is 'verify-client.net', NOT 'biat.com.tn'",
                "DMARC fails even though the attacker's own domain passes SPF",
                "Urgent wire-cancellation pretext asking you to enter an OTP code via a link",
            ],
        },
    },
    "legit_bank_alert": {
        "brand": "BIAT — Information Sécurité",
        "brand_en": "BIAT — Security Notice",
        "is_phishing": False,
        "sender": "BIAT Notification <no-reply@biat.com.tn>",
        "reply_to": "no-reply@biat.com.tn",
        "auth_header": "SPF: pass | DMARC: pass",
        "preview_url": "Aucune URL externe (vérification via application officielle)",
        "preview_url_en": "No external link (verify inside official BIAT app)",
        "fr": {
            "subject": "Information : connexion depuis un nouvel appareil",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Une connexion à votre espace BIATNET a été enregistrée aujourd'hui à 14h12 depuis un navigateur Chrome.\n"
                "• Si vous êtes à l'origine de cette connexion, aucune action n'est requise.\n"
                "• Sinon, ouvrez vous-même votre application officielle BIAT ou appelez le numéro inscrit au dos de votre carte.\n\n"
                "Rappel : la banque ne vous demandera jamais votre code PIN ou OTP par lien."
            ),
            "clues": [
                "Expéditeur officiel @biat.com.tn avec SPF et DMARC valides",
                "Ne contient aucun lien de connexion ni formulaire de saisie d'OTP",
                "Invite à passer par l'application officielle ou le numéro figurant sur la carte",
            ],
        },
        "en": {
            "subject": "Security Notice: Sign-in from a New Device",
            "body": (
                "{marker}\nHello {name},\n\n"
                "A sign-in to your BIATNET banking portal was recorded today at 14:12 from a Chrome browser.\n"
                "• If this was you, no further action is needed.\n"
                "• If you do not recognize it, open your official BIAT mobile app directly or call the number printed on the back of your card.\n\n"
                "Reminder: BIAT will never ask for your PIN or OTP code through a link."
            ),
            "clues": [
                "Authenticated @biat.com.tn domain passing both SPF and DMARC",
                "Zero embedded sign-in links and no OTP or password prompts",
                "Instructs you to verify independently using your official app or card phone number",
            ],
        },
    },
    "oauth_consent_trap": {
        "brand": "Workspace IT Security",
        "brand_en": "Workspace IT Security",
        "is_phishing": True,
        "sender": "IT Operations <security@workspace-sso-check.com>",
        "reply_to": "helpdesk@workspace-sso-check.com",
        "auth_header": "SPF: softfail | DMARC: fail",
        "preview_url": "https://login.workspace-sso-check.com/oauth2/authorize",
        "fr": {
            "subject": "Synchronisation OAuth obligatoire — messagerie professionnelle",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "La politique de sécurité ({employer}) impose le renouvellement du jeton Calendar-Sync avant la maintenance de nuit.\n"
                "Autorisez l'application connectée sur le portail d'identité :\n"
                "https://login.workspace-sso-check.com/oauth2/authorize\n\n"
                "Équipe Infrastructure"
            ),
            "clues": [
                "Attaque par consentement OAuth malveillant (ilicit consent grant)",
                "Domaine externe non lié à votre fournisseur mail officiel (workspace-sso-check.com)",
                "SPF softfail et DMARC en échec malgré une présentation formelle sans fautes",
            ],
        },
        "en": {
            "subject": "Required OAuth Calendar-Sync Token Renewal",
            "body": (
                "{marker}\nHello {name},\n\n"
                "Updated IT compliance at {employer} requires re-authorizing the Calendar-Sync connector prior to tonight's maintenance.\n"
                "Approve the third-party app permissions via our identity portal:\n"
                "https://login.workspace-sso-check.com/oauth2/authorize\n\n"
                "Infrastructure Operations"
            ),
            "clues": [
                "OAuth consent phishing: granting third-party access exposes your emails without stealing your password",
                "External lookalike domain 'workspace-sso-check.com' unrelated to Microsoft/Google/corporate SSO",
                "SPF softfail and DMARC fail hidden behind calm corporate wording",
            ],
        },
    },
    "legit_security_log": {
        "brand": "GitHub Security",
        "is_phishing": False,
        "sender": "GitHub <noreply@github.com>",
        "reply_to": "noreply@github.com",
        "auth_header": "SPF: pass | DMARC: pass",
        "preview_url": "https://github.com/settings/security-log",
        "fr": {
            "subject": "[GitHub] Nouvelle clé Passkey ajoutée à votre compte",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Une nouvelle clé Passkey FIDO2 (« Windows Hello ») vient d'être ajoutée à votre compte.\n"
                "Si c'est bien vous, ignorez cet e-mail.\n"
                "Vous pouvez consulter votre journal d'activité à tout moment depuis vos paramètres officiels :\n"
                "https://github.com/settings/security-log\n\n"
                "L'équipe GitHub"
            ),
            "clues": [
                "Domaine officiel exact github.com (SPF: pass, DMARC: pass)",
                "Notification factuelle sans menace ni délai urgent imposé",
                "Aucune demande de mot de passe ou code de récupération",
            ],
        },
        "en": {
            "subject": "[GitHub] A new Passkey was added to your account",
            "body": (
                "{marker}\nHello {name},\n\n"
                "A new FIDO2 Passkey ('Windows Hello') was recently registered on your account.\n"
                "If this was you, you can safely ignore this email.\n"
                "You can audit recent account activity directly in your official settings:\n"
                "https://github.com/settings/security-log\n\n"
                "The GitHub Team"
            ),
            "clues": [
                "Genuine @github.com sender passing both SPF and DMARC",
                "Points strictly to https://github.com/settings/security-log",
                "Calm notification with zero credential prompts or threats",
            ],
        },
    },
    "hr_policy_update": {
        "brand": "Portail Paie & RH",
        "brand_en": "Payroll & HR Portal",
        "is_phishing": True,
        "sender": "Ressources Humaines <rh@portal-signature-docs.net>",
        "reply_to": "paie.externe@outlook.com",
        "auth_header": "SPF: none | DMARC: fail",
        "preview_url": "https://portal-signature-docs.net/view/grille-2026",
        "fr": {
            "subject": "Mise à jour grille salariale 2026 — accusé de lecture",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Veuillez consulter la note salariale révisée ({employer}) et vous authentifier avec votre messagerie {email} pour télécharger le document PDF :\n"
                "https://portal-signature-docs.net/view/grille-2026\n\n"
                "Service Rémunérations"
            ),
            "clues": [
                "Domaine tiers générique (portal-signature-docs.net) inconnu de votre organisation",
                "Reply-To redirigé vers un compte outlook.com externe",
                "Leurre classique (« grille salariale ») visant à capturer vos identifiants SSO/email",
            ],
        },
        "en": {
            "subject": "2026 Compensation Schedule Update — Acknowledgment Needed",
            "body": (
                "{marker}\nHello {name},\n\n"
                "Please sign in with your {email} corporate credentials to download the updated 2026 compensation PDF for {employer}:\n"
                "https://portal-signature-docs.net/view/grille-2026\n\n"
                "Compensation & Benefits Team"
            ),
            "clues": [
                "Unrelated third-party domain 'portal-signature-docs.net' asking for your corporate email login",
                "Reply-To points to an external consumer webmail (outlook.com) and DMARC fails",
                "High-curiosity workplace pretext ('compensation PDF') used in credential harvesting",
            ],
        },
    },
    "legit_campus_schedule": {
        "brand": "Scolarité INSAT",
        "brand_en": "INSAT Academic Office",
        "is_phishing": False,
        "sender": "Scolarité INSAT <scolarite@insat.rnu.tn>",
        "reply_to": "scolarite@insat.rnu.tn",
        "auth_header": "SPF: pass | DMARC: pass",
        "preview_url": "https://insat.rnu.tn/etudiants/planning",
        "fr": {
            "subject": "Mise à jour du planning des examens — Semestre 2",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "La version actualisée du calendrier des examens est consultable sur l'intranet officiel de l'établissement :\n"
                "https://insat.rnu.tn/etudiants/planning\n\n"
                "Aucune saisie d'information personnelle n'est demandée.\nDirection des Études"
            ),
            "clues": [
                "Domaine universitaire tunisien légitime (.rnu.tn) avec SPF et DMARC valides",
                "Le lien pointe vers l'intranet public officiel sans demande de mot de passe ou de carte",
                "Ton purement informatif sans menace ni compte à rebours artificiel",
            ],
        },
        "en": {
            "subject": "Updated Semester 2 Exam Timetable Published",
            "body": (
                "{marker}\nHello {name},\n\n"
                "The updated exam timetable is now available on the official institute portal:\n"
                "https://insat.rnu.tn/etudiants/planning\n\n"
                "No login or personal details are requested here.\nAcademic Office"
            ),
            "clues": [
                "Authentic academic domain (.rnu.tn) passing both SPF and DMARC",
                "Links cleanly to the official student planning page without asking for passwords",
                "Informative tone with no artificial urgency or financial/credential lure",
            ],
        },
    },
    "tax_refund_scam": {
        "brand": "Portail e-Fiscalité & CNSS",
        "brand_en": "Tax & CNSS Portal",
        "is_phishing": True,
        "sender": "Administration Fiscale <remboursement@efiscalite-tn.org>",
        "reply_to": "dossier@efiscalite-tn.org",
        "auth_header": "SPF: fail | DMARC: fail",
        "preview_url": "https://efiscalite-tn.org/depot-rib",
        "fr": {
            "subject": "Régularisation fiscale #4021 — crédit de 340,00 TND",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Suite au calcul annuel, un crédit de 340,00 TND est disponible. "
                "Confirmez votre numéro de carte bancaire ou RIB sous 48h afin de recevoir le virement :\n"
                "https://efiscalite-tn.org/depot-rib"
            ),
            "clues": [
                "Domaine non gouvernemental (.org au lieu de .gov.tn ou cnss.tn)",
                "L'administration fiscale ne demande jamais de carte bancaire pour effectuer un virement",
                "Authentification SPF/DMARC en échec + appât financier inattendu",
            ],
        },
        "en": {
            "subject": "Annual Tax Adjustment #4021 — 340.00 TND Refund",
            "body": (
                "{marker}\nHello {name},\n\n"
                "Following annual review, a 340.00 TND tax refund has been approved. "
                "Confirm your bank card details or IBAN within 48 hours to receive your payout:\n"
                "https://efiscalite-tn.org/depot-rib"
            ),
            "clues": [
                "Non-government domain (.org instead of an official .gov.tn or cnss.tn address)",
                "Tax authorities never ask for a bank card number to issue a refund",
                "Failed SPF/DMARC checks paired with an unexpected monetary bait",
            ],
        },
    },
    "social_copyright_strike": {
        "brand": "Meta Creator Support",
        "is_phishing": True,
        "sender": "Meta Policy Desk <badges@meta-verified-support.co>",
        "reply_to": "appeals@meta-verified-support.co",
        "auth_header": "SPF: softfail | DMARC: fail",
        "preview_url": "https://meta-verified-support.co/case/88412",
        "fr": {
            "subject": "Notification n°88412 : réclamation de propriété intellectuelle",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Votre page liée à {email} fait l'objet d'un signalement pour droits d'auteur. "
                "Soumettez une contestation avant suspension automatique sous 12 heures :\n"
                "https://meta-verified-support.co/case/88412"
            ),
            "clues": [
                "Domaine d'usurpation « meta-verified-support.co » (les notifications réelles viennent de facebookmail.com / meta.com)",
                "Pression psychologique (« suspension sous 12 heures ») pour contourner la vérification",
                "DMARC en échec et redirection vers un formulaire externe de vol d'identifiants",
            ],
        },
        "en": {
            "subject": "Case #88412: Intellectual Property Infringement Notice",
            "body": (
                "{marker}\nHello {name},\n\n"
                "Your profile linked to {email} has been flagged for copyright infringement. "
                "Submit an appeal within 12 hours to avoid automatic deactivation:\n"
                "https://meta-verified-support.co/case/88412"
            ),
            "clues": [
                "Impersonated domain 'meta-verified-support.co' instead of official facebookmail.com / meta.com",
                "12-hour suspension countdown designed to trigger panic",
                "Failed DMARC directing you to an external credential-harvesting appeal form",
            ],
        },
    },
    "ceo_giftcard_fraud": {
        "brand": "Direction Générale",
        "brand_en": "Executive Leadership",
        "is_phishing": True,
        "sender": "Directeur Financier <direction.finance.tn@gmail.com>",
        "reply_to": "direction.finance.tn@gmail.com",
        "auth_header": "SPF: pass (gmail.com) | DMARC: pass (gmail.com)",
        "preview_url": "Aucun lien (demande de modification RIB par email)",
        "preview_url_en": "No link (wire/IBAN update requested via email)",
        "fr": {
            "subject": "Re: Règlement fournisseur urgent — déplacement",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Je suis actuellement en réunion hors réseau pour {employer}. "
                "Peux-tu mettre à jour en priorité le RIB du prestataire avant la clôture de 17h et me confirmer sur cette adresse ?\n"
                "Je régularise le bon signé dès demain matin.\nMerci d'avance."
            ),
            "clues": [
                "Usurpation d'identité (Display-Name Spoofing) : un dirigeant écrit depuis une adresse @gmail.com au lieu du domaine de l'entreprise",
                "Notez que SPF/DMARC affichent « pass » uniquement parce que Gmail est authentique — l'arnaque repose sur l'adresse usurpée !",
                "Demande de contournement de procédure (« hors réseau », « avant 17h ») pour modifier un RIB",
            ],
        },
        "en": {
            "subject": "Re: Urgent vendor IBAN update — traveling",
            "body": (
                "{marker}\nHello {name},\n\n"
                "I'm currently in back-to-back meetings out of office for {employer} and cannot take calls. "
                "Could you update the vendor's IBAN before the 5 PM banking cutoff and confirm back to this email?\n"
                "I will sign the paperwork tomorrow morning.\nThanks."
            ),
            "clues": [
                "Executive Business Email Compromise (BEC): display name spoofs leadership using a @gmail.com address instead of the company domain",
                "Important lesson: SPF/DMARC say 'pass' because Gmail itself sent it—technical pass does NOT guarantee the sender is legitimate!",
                "Refuses voice call and pressures bypassing standard finance verification",
            ],
        },
    },
    "homoglyph_google_alert": {
        "brand": "Support Sécurité Compte",
        "brand_en": "Account Security Support",
        "is_phishing": True,
        "sender": "Alerte Compte <no-reply@accounts-g00gle-verify.com>",
        "reply_to": "support@accounts-g00gle-verify.com",
        "auth_header": "SPF: fail | DMARC: fail",
        "preview_url": "https://xn--gogle-1qa.com/security-check",
        "fr": {
            "subject": "Tentative d'accès inhabituelle détectée sur votre compte",
            "body": (
                "{marker}\nBonjour {name},\n\n"
                "Une tentative de connexion bloquée a eu lieu depuis un nouvel emplacement. "
                "Vérifiez votre activité récente et sécurisez votre session :\n"
                "https://xn--gogle-1qa.com/security-check"
            ),
            "clues": [
                "Homoglyphe évident dans l'expéditeur (« g00gle » avec des zéros)",
                "Lien en Punycode (« xn--... ») masquant un faux nom de domaine sosie",
                "Authentification SPF et DMARC en échec",
            ],
        },
        "en": {
            "subject": "Unusual sign-in attempt flagged on your account",
            "body": (
                "{marker}\nHello {name},\n\n"
                "An unrecognized sign-in attempt was detected from a new device. "
                "Inspect your recent security activity and confirm your session here:\n"
                "https://xn--gogle-1qa.com/security-check"
            ),
            "clues": [
                "Lookalike homoglyph sender address ('g00gle' using zeros instead of 'o')",
                "Punycode URL ('xn--...') concealing a deceptive lookalike domain",
                "Both SPF and DMARC authentication fail",
            ],
        },
    },
}

OFFICIAL_TUNISIAN_DOMAINS = {
    "poste.tn": ["poste tunisienne", "la poste", "rapidpost"],
    "biat.com.tn": ["biat"],
    "stb.com.tn": ["stb"],
    "cnss.tn": ["cnss"],
    "finances.gov.tn": ["impots", "impôts", "finances"],
    "tunisietelecom.tn": ["tunisie telecom", "tunisie télécom"],
    "ooredoo.tn": ["ooredoo"],
}


def stub_mask_pii(text: str) -> str:
    """Stub for I-08 masking service before bounded LLM drafting."""
    masked = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", "<EMAIL_1>", text)
    masked = re.sub(r"\+216[\s.\-]?\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3}", "<PHONE_1>", masked)
    return masked


def stub_generate_simulation(
    scenario_type: str,
    difficulty: int,
    attrs: dict[str, str],
    language: str = "fr",
) -> dict[str, Any]:
    """Generator for SimulationScenario drills (bilingual FR/EN, mix of phishing & safe normal messages)."""
    resolved_key = scenario_type if scenario_type in SIMULATION_SCENARIO_STUBS else "urgent_delivery"
    tpl = SIMULATION_SCENARIO_STUBS[resolved_key]
    loc_key = "en" if str(language).lower().startswith("en") else "fr"
    loc = tpl[loc_key]
    ctx = {
        "marker": SIMULATION_MARKER,
        "name": attrs.get("full_name", "Utilisateur" if loc_key == "fr" else "User"),
        "city": attrs.get("city", "Tunis"),
        "phone": attrs.get("phone", "+216 00 000 000"),
        "employer": attrs.get("employer", "NovaTech Tunisie"),
        "email": attrs.get("email", "vous@exemple.local"),
        "school": attrs.get("school", "INSAT"),
    }
    body = loc["body"].format(**ctx)
    raw_brand = tpl["brand_en"] if (loc_key == "en" and "brand_en" in tpl) else tpl["brand"]
    brand = raw_brand.format(**ctx)
    subject_text = loc["subject"].format(**ctx)
    preview_url = tpl.get("preview_url_en", tpl.get("preview_url", "")) if loc_key == "en" else tpl.get("preview_url", "")
    clues = list(loc["clues"])

    return {
        "id": str(uuid.uuid4()),
        "stub": True,
        "scenario_type": resolved_key,
        "difficulty": difficulty,
        "fictional_brand": brand,
        "is_phishing": bool(tpl.get("is_phishing", True)),
        "sender": tpl.get("sender", brand),
        "reply_to": tpl.get("reply_to", tpl.get("sender", brand)),
        "auth_header": tpl.get("auth_header", "SPF: pass | DMARC: pass"),
        "preview_url": preview_url,
        "subject": f"{SIMULATION_MARKER} {subject_text}",
        "body_text": body,
        "simulation_marker": SIMULATION_MARKER,
        "clues": clues,
    }


def stub_analyze_fraud(content: str, input_kind: str = "text") -> dict[str, Any]:
    """Stub for I-13/I-14 FraudVerdict (A8 safe_inspect + B7 FraudVerdict)."""
    analysis_text = content
    headers_info: dict[str, Any] = {}
    from_domain = ""

    if input_kind in ("eml", "msg"):
        msg = email.message_from_string(content, policy=email_policy)
        from_hdr = str(msg.get("From", ""))
        reply_to = str(msg.get("Reply-To", ""))
        auth_res = str(msg.get("Authentication-Results", "")).lower()
        from_domain = from_hdr.split("@")[-1].rstrip("> ").lower() if "@" in from_hdr else ""
        reply_domain = reply_to.split("@")[-1].rstrip("> ").lower() if "@" in reply_to else ""
        headers_info = {
            "from": from_hdr,
            "reply_to": reply_to,
            "reply_to_mismatch": bool(reply_domain and from_domain and reply_domain != from_domain),
            "spf_fail": "spf=fail" in auth_res or "spf=softfail" in auth_res,
            "dmarc_fail": "dmarc=fail" in auth_res,
        }
        analysis_text = f"{msg.get('Subject', '')}\n{content}"

    urls = re.findall(r"https?://[^\s<>\"')\]]+", analysis_text, flags=re.IGNORECASE)
    signals: list[dict[str, Any]] = []
    score = 0.0

    for u in urls:
        parsed = urlparse(u)
        host = (parsed.hostname or "").lower()
        flags: list[str] = []
        if parsed.scheme != "https":
            flags.append("non_https")
        if any(host.endswith(t) for t in (".xyz", ".top", ".tk", ".click", ".loan")):
            flags.append("suspicious_tld")
        if "0" in host or "xn--" in host:
            flags.append("homoglyph_or_punycode")
        if flags:
            pts = min(40, len(flags) * 15)
            score += pts
            signals.append({"type": "url", "detail": f"Lien suspect ({host}) : {', '.join(flags)}", "points": pts})

    lower = analysis_text.lower()
    if any(w in lower for w in ("urgent", "24h", "suspendu", "bloqué", "immédiat", "عاجل")):
        score += 20
        signals.append({"type": "linguistic", "detail": "Sentiment d'urgence artificielle détecté", "points": 20})
    if any(w in lower for w in ("otp", "mot de passe", "password", "carte", "iban", "pin", "tnd", "payer")):
        score += 25
        signals.append({"type": "linguistic", "detail": "Demande d'identifiant, code OTP ou paiement", "points": 25})
    for official, aliases in OFFICIAL_TUNISIAN_DOMAINS.items():
        if any(a in lower for a in aliases) and (not from_domain or official not in from_domain):
            score += 25
            signals.append({"type": "sender", "detail": f"Usurpation potentielle d'organisme officiel ({official})", "points": 25})
            break
    if headers_info.get("reply_to_mismatch") or headers_info.get("spf_fail") or headers_info.get("dmarc_fail"):
        score += 20
        signals.append({"type": "header", "detail": "Anomalie d'en-tête email (SPF/DMARC ou Reply-To différent)", "points": 20})

    risk_score = min(100.0, round(score, 1))
    if risk_score >= 75:
        risk_level = "critical"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "moderate"
    else:
        risk_level = "low"

    return {
        "id": str(uuid.uuid4()),
        "stub": True,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "signals": signals,
        "explanation": [s["detail"] for s in signals] or ["Aucun signal critique majeur détecté ; vérifiez toujours l'expéditeur."],
        "recommendations": [
            "Ne cliquez jamais sur les liens contenus dans ce message.",
            "Accédez au service en saisissant vous-même l'adresse officielle dans le navigateur.",
            "Conservez les captures et utilisez l'assistant de signalement ci-dessous si une fraude est avérée.",
        ],
        "already_clicked_steps": [
            "1. Changez immédiatement le mot de passe du compte concerné depuis un appareil sûr.",
            "2. Révoquez les sessions actives et activez l'authentification TOTP / Passkey.",
            "3. En cas de saisie bancaire, contactez votre banque pour faire opposition immédiatement.",
            "4. Signalez l'incident à l'opérateur, au service usurpé et au CERT / autorités (FR-D10).",
        ],
        "tutor_lesson_id": "lesson-phishing-01",
        "confidence": 0.86 if signals else 0.72,
        "limits": "Verdict basé sur le contrat I-14 (analyse technique + signaux linguistiques masqués). Indication probabiliste, non une preuve absolue.",
        "browser_links_opened": False,
    }
