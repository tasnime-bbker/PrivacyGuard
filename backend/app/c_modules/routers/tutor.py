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

from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import Profile, TutorProgress, get_db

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


MODULES_GUIDE = [
    {"key": "self_check", "label": "Auto-vérification", "href": "/check", "description": "Détection d'expositions publiques et empreintes de preuve."},
    {"key": "letters", "label": "Lettres RGPD & Délais (30j)", "href": "/letters", "description": "RGPD Art. 15–21, Loi 2004-63, délai d'un mois et re-vérification."},
    {"key": "reports", "label": "Signalements & Escalade", "href": "/reports", "description": "Cas de signalement direct, dossier SHA-256 et escalade INPDP/CNIL après 30j."},
    {"key": "forms", "label": "Analyseur de Formulaires", "href": "/forms", "description": "Minimisation (Art. 5), dark patterns, alias email et confidentialité."},
    {"key": "simulation", "label": "Simulation Phishing", "href": "/simulation", "description": "Ingénierie sociale, hameçonnage ciblé et consentement éthique."},
    {"key": "fraud", "label": "Inspecteur de Fraude", "href": "/fraud", "description": "Analyse SPF/DMARC, homoglyphes et réflexe d'urgence après clic."},
    {"key": "legal", "label": "Cadre Légal & DPIA", "href": "/tutor#legal-training", "description": "Registre de traitements, DPIA, Décret-loi 2022-54 et gouvernance."},
]

MODULE_META = {m["key"]: m for m in MODULES_GUIDE}

LESSON_MODULE_MAP = {
    "lesson-passwords-01": ("fraud", ["Un mot de passe unique bloque l'effet domino après une fuite.", "Utiliser un gestionnaire chiffré (Bitwarden, KeePassXC)."]),
    "lesson-passwords-02": ("self_check", ["Le SHA-1 est calculé localement ; seuls 5 caractères préfixes sont envoyés.", "Aucune exposition de votre mot de passe en clair."]),
    "lesson-passwords-03": ("fraud", ["Les SMS sont exposés au SIM swapping.", "Préférez TOTP ou Passkey FIDO2 liée au domaine."]),
    "lesson-phishing-01": ("simulation", ["Repérer les 3 leviers : urgence artificielle, fausse autorité, action sensible.", "Vérifier via l'application officielle, jamais via le lien reçu."]),
    "lesson-phishing-02": ("fraud", ["Inspecter les domaines sosies (p0ste-tn) et le punycode (xn--).", "Comparer From et Reply-To, vérifier SPF/DKIM/DMARC."]),
    "lesson-phishing-03": ("fraud", ["Changer le mot de passe depuis un appareil sain.", "Révoquer les sessions actives et conserver le .eml pour signaler."]),
    "lesson-rgpd-01": ("letters", ["La loi tunisienne 2004-63 garantit accès, opposition et effacement.", "L'INPDP est l'autorité de contrôle compétente en Tunisie."]),
    "lesson-rgpd-02": ("letters", ["La lettre s'adresse directement au DPO / responsable du site exposant vos données.", "Le délai de 30 jours court à partir de l'envoi : c'est le délai légal laissé au destinataire pour agir."]),
    "lesson-rgpd-03": ("reports", ["Si aucune réponse ou refus après 30 jours, la lettre devient expirée et éligible à l'escalade.", "Rassembler votre demande initiale, l'URL concernée et les dates clés pour saisir l'INPDP ou la CNIL.", "Dans Signalements, cliquer sur « Copier le texte », « Télécharger .txt » ou « Envoyer par Email » vers l'INPDP (contact@inpdp.nat.tn / https://www.inpdp.nat.tn/)."]),
    "lesson-rgpd-04": ("letters", ["Art. 15 : obtenir copie des données ; Art. 16 : corriger ; Art. 17 : effacer ; Art. 21 : s'opposer ; Déréférencement : retirer des moteurs.", "Utiliser le bouton Re-vérifier pour ouvrir le lien source et contrôler si la partie vous concernant apparaît encore."]),
    "lesson-reports-01": ("reports", ["Lettre RGPD = demande amiable/légale au site ou à l'entreprise avec un délai de 30 jours.", "Signalement = saisine directe d'une autorité (INPDP, CNIL, TunCERT, Cybercriminalité) ou d'une plateforme (Meta, Google) via email, .txt ou portail officiel."]),
    "lesson-reports-02": ("reports", ["Urgence immédiate (sans attendre 30j) : usurpation d'identité, contenu intime non consenti, cyberharcèlement, fuite de données ou fraude active.", "Escalade post-lettre : utilisée après expiration des 30 jours d'une lettre restée sans réponse satisfaisante."]),
    "lesson-min-01": ("forms", ["Article 5 RGPD : la collecte doit être proportionnelle à la finalité.", "Refuser les champs excessifs (CIN, date de naissance pour une newsletter)."]),
    "lesson-min-02": ("forms", ["Le consentement doit être libre, spécifique et actif.", "Méfiance face aux cases pré-cochées et au confirm-shaming."]),
    "lesson-min-03": ("forms", ["Un alias par service trace l'origine d'un spam ou d'une fuite.", "Facilite le cloisonnement de votre identité en ligne."]),
    "lesson-osint-01": ("self_check", ["Nom + ville + employeur suffisent à bâtir un hameçonnage crédible.", "Réduire les attributs publics diminue le ciblage."]),
    "lesson-osint-02": ("self_check", ["Prioriser la suppression des comptes anciens ayant subi une fuite.", "Demander le déréférencement des pages encore indexées."]),
    "lesson-osint-03": ("self_check", ["Vérifier son identité empêche l'utilisation malveillante contre des tiers.", "Principe de protection personnelle uniquement."]),
    "lesson-dev-01": ("legal", ["Chiffrement complet du disque contre le vol physique.", "Mises à jour de sécurité automatiques."]),
    "lesson-dev-02": ("forms", ["L'analyse de formulaires ne lit que les labels/structures, jamais input.value.", "Principe du moindre privilège sur les extensions."]),
    "lesson-dev-03": ("legal", ["Chiffrement HTTPS et DNS sur HTTPS (DoH) sur Wi-Fi public.", "Éviter les connexions bancaires sans réseau fiable ou VPN."]),
    "lesson-soc-01": ("simulation", ["Désactiver l'indexation moteur et masquer ses contacts sur les réseaux.", "Restreindre la liste d'amis limite les attaques sur vos proches."]),
    "lesson-soc-02": ("reports", ["Avant de bloquer un usurpateur ou harceleur : noter l'URL exacte, la date et le contenu.", "Rédiger un signalement puis l'envoyer à la plateforme et aux autorités."]),
    "lesson-soc-03": ("legal", ["Auditer son export RGPD (Meta, Google) révèle les données conservées.", "Révoquer les permissions OAuth inutilisées."]),
}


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
        ("lesson-rgpd-02", "digital_rights_rgpd", "intermediate", 6, "Exercer l'effacement (Art. 17) et le délai légal de 30 jours",
         "Comprendre à qui s'adresse la lettre, quand démarre le délai de 30 jours et comment re-vérifier.",
         "Une lettre RGPD (Art. 17) ou Loi 2004-63 s'adresse directement au responsable du site ou à son DPO. Le délai de 30 jours (1 mois légal, RGPD Art. 12.3) démarre au moment de l'envoi : c'est le temps accordé au destinataire pour traiter et supprimer vos données. Utilisez la fonction Re-vérifier pour rouvrir le lien source et contrôler si la mention vous concernant a disparu.",
         "CNIL — Droit à l'effacement & délais", "https://www.cnil.fr/fr/le-droit-leffacement-supprimer-vos-donnees-en-ligne",
         "Que représente le délai de 30 jours dans le module Lettres RGPD ?", ["Le délai avant d'avoir le droit d'écrire", "Le délai légal accordé au destinataire pour traiter votre demande après l'envoi", "La durée de validité d'un mot de passe"], 1),
        ("lesson-rgpd-03", "digital_rights_rgpd", "advanced", 7, "Expiration des 30 jours : passer de la Lettre à l'Escalade et déposer à l'INPDP",
         "Quand une lettre reste sans réponse après 30 jours, basculer vers un signalement INPDP ou CNIL et l'envoyer.",
         "Si le destinataire n'a ni répondu ni supprimé vos données à l'issue des 30 jours, la demande devient expirée : vous passez alors de la démarche directe (Lettre) à l'escalade dans Signalements. Le brouillon pré-rempli regroupe votre lettre initiale, l'URL concernée, la date d'envoi et l'échéance dépassée.\n\nComment envoyer réellement votre signalement à l'INPDP ? L'envoi réel reste volontairement entre vos mains :\n1) Cliquez sur « Copier le texte », « Télécharger .txt » ou « Envoyer par Email » (qui ouvre votre messagerie pré-remplie vers contact@inpdp.nat.tn).\n2) Utilisez le bouton « Ouvrir le portail officiel » ou l'onglet « Annuaire vérifié » (https://www.inpdp.nat.tn/) pour soumettre votre demande.",
         "CNIL / INPDP Guide Plaintes", "https://www.cnil.fr/fr/plaintes",
         "Que doit contenir un dossier d'escalade après 30 jours sans réponse ?", ["Uniquement un lien", "Les faits datés, l'URL concernée et la preuve de la demande préalable restée sans réponse", "Votre mot de passe"], 1),
        ("lesson-rgpd-04", "digital_rights_rgpd", "beginner", 6, "Choisir le bon article RGPD (Art. 15, 16, 17, 21) ou déréférencement",
         "Savoir quel fondement juridique sélectionner selon votre situation.",
         "• Accès (Art. 15) : savoir quelles données un site détient sur vous.\n• Rectification (Art. 16) : corriger une information inexacte ou obsolète.\n• Effacement (Art. 17 / Loi 2004-63) : faire supprimer une donnée publiée sans base légale.\n• Opposition (Art. 21) : refuser le traitement ou la prospection.\n• Déréférencement : retirer un lien des résultats Google/moteurs.",
         "RGPD — Chapitre III (Droits de la personne)", "https://www.cnil.fr/fr/les-droits-pour-maitriser-vos-donnees-personnelles",
         "Quel article permet de demander la suppression de vos données sur un annuaire public ?", ["Article 17 (Effacement) / Loi 2004-63", "Article 15 uniquement", "Aucun article"], 0),
        ("lesson-reports-01", "digital_rights_rgpd", "beginner", 5, "Lettre RGPD vs Signalement : ne pas confondre les deux démarches",
         "Comprendre la différence d'interlocuteur et d'objectif entre Lettre et Signalement.",
         "Envoyer une Lettre RGPD consiste à demander directement à l'entreprise ou au site fautif de supprimer/corriger vos données (avec un délai légal d'un mois). Envoyer un Signalement consiste à alerter un tiers de confiance vérifié — autorité (INPDP, CNIL, TunCERT, Unité Cybercriminalité) ou équipe sécurité d'une plateforme (Meta, Google) — en générant un texte prêt à copier, télécharger en .txt ou envoyer par email / portail officiel.",
         "INPDP & CNIL — Saisine et signalement", "https://www.inpdp.nat.tn/",
         "Quelle est la différence principale entre une Lettre RGPD et un Signalement ?", ["C'est exactement le même destinataire", "La Lettre vise le DPO du site (30j pour agir) ; le Signalement saisit une autorité ou plateforme vérifiée", "Le Signalement ne demande aucune preuve"], 1),
        ("lesson-reports-02", "digital_rights_rgpd", "intermediate", 6, "Les 6 cas de Signalement : urgence immédiate vs escalade post-30 jours",
         "Identifier quand signaler immédiatement sans attendre 30 jours et quel destinataire choisir.",
         "1) Escalade post-lettre (30j dépassés) : plainte INPDP/CNIL avec rappel de la lettre restée sans réponse.\n2) Usurpation d'identité : faux profil utilisant votre nom/photo (Meta, Google, Cybercriminalité).\n3) Contenu intime non consenti : retrait prioritaire d'urgence (Plateformes + Autorité judiciaire).\n4) Cyberharcèlement / doxxing : noter l'URL et les faits avant blocage.\n5) Fuite de données : compromission d'identifiants (INPDP / TunCERT).\n6) Fraude / phishing : campagne d'escroquerie (TunCERT / Google).",
         "Guide Signalements PrivacyGuard (Loi 2004-63 & Décret-loi 2022-54)", "https://www.ansi.tn/",
         "Dans quel cas faut-il signaler immédiatement sans attendre 30 jours ?", ["Usurpation d'identité, contenu intime non consenti, harcèlement ou fraude active", "Jamais, il faut toujours attendre 30 jours", "Uniquement pour changer de thème"], 0),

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
        m_key, key_points = LESSON_MODULE_MAP.get(lid, ("legal", []))
        m_info = MODULE_META.get(m_key, MODULES_GUIDE[0])
        lessons.append({
            "id": lid,
            "theme": theme,
            "module_key": m_key,
            "module_label": m_info["label"],
            "module_href": m_info["href"],
            "level": level,
            "language": "fr",
            "available_languages": ["fr", "en", "ar"],
            "duration_minutes": dur,
            "title": title,
            "summary": summary,
            "content_md": content,
            "key_points": key_points,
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
        "modules": MODULES_GUIDE,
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
