"""C5: Privacy Tutor — 21 Curated Micro-Lessons, 7-Theme Placement, Spaced Repetition, Charter, Certificate & RAG."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.c_modules.core.auth import get_current_user
from app.c_modules.core.database import Profile, TutorProgress, get_db
from app.c_modules.services.rag_agent import TutorRagAgent
from app.c_modules.services.tutor_en import LESSONS_EN, MODULES_GUIDE_EN, THEMES_EN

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
    {
        "key": "self_search",
        "label": "Self-Search & Données",
        "href": "/check",
        "description": "Empreinte OSINT, détection d'expositions publiques et contrôle k-anonymat des mots de passe.",
    },
    {
        "key": "letters_reports",
        "label": "Lettres RGPD & Signalements",
        "href": "/letters",
        "description": "RGPD Art. 15–21, Loi 2004-63, délai légal de 30 jours, 6 cas de signalement et escalade INPDP/CNIL.",
    },
    {
        "key": "fraud_inspector",
        "label": "Inspecteur Fraude, Formulaires & Lab",
        "href": "/fraud",
        "description": "Analyse SPF/DMARC, SMS/D17, signaux rouges des formulaires (Art. 5/7) et simulateur de phishing.",
    },
    {
        "key": "systems_network_security",
        "label": "Sécurité des Systèmes, Réseaux & DPIA",
        "href": "",
        "description": "Mots de passe forts, MFA/Passkeys FIDO2, chiffrement appareils, Wi-Fi/DNS, réseaux sociaux et DPIA.",
    },
]

MODULE_META = {m["key"]: m for m in MODULES_GUIDE}

LESSON_MODULE_MAP = {
    "lesson-passwords-01": ("systems_network_security", "", ["Un mot de passe unique bloque l'effet domino après une fuite.", "Utiliser un gestionnaire chiffré (Bitwarden, KeePassXC)."]),
    "lesson-passwords-02": ("self_search", "/check", ["Le SHA-1 est calculé localement ; seuls 5 caractères préfixes sont envoyés.", "Aucune exposition de votre mot de passe en clair."]),
    "lesson-passwords-03": ("systems_network_security", "", ["Les SMS sont exposés au SIM swapping.", "Préférez TOTP ou Passkey FIDO2 liée au domaine."]),
    "lesson-phishing-01": ("fraud_inspector", "/fraud", ["Repérer les 3 leviers : urgence artificielle, fausse autorité, action sensible.", "Vérifier via l'application officielle, jamais via le lien reçu."]),
    "lesson-phishing-02": ("fraud_inspector", "/fraud", ["Inspecter les domaines sosies (p0ste-tn) et le punycode (xn--).", "Comparer From et Reply-To, vérifier SPF/DKIM/DMARC."]),
    "lesson-phishing-03": ("fraud_inspector", "/fraud", ["Changer le mot de passe depuis un appareil sain.", "Révoquer les sessions actives et conserver le .eml pour signaler."]),
    "lesson-rgpd-01": ("letters_reports", "/letters", ["La loi tunisienne 2004-63 garantit accès, opposition et effacement.", "L'INPDP est l'autorité de contrôle compétente en Tunisie."]),
    "lesson-rgpd-02": ("letters_reports", "/letters", ["La lettre s'adresse directement au DPO / responsable du site exposant vos données.", "Le délai de 30 jours court à partir de l'envoi : c'est le délai légal laissé au destinataire pour agir."]),
    "lesson-rgpd-03": ("letters_reports", "/reports", ["Si aucune réponse ou refus après 30 jours, la lettre devient expirée et éligible à l'escalade.", "Rassembler votre demande initiale, l'URL concernée et les dates clés pour saisir l'INPDP ou la CNIL.", "Dans Signalements, cliquer sur « Copier le texte », « Télécharger .txt » ou « Envoyer par Email » vers l'INPDP (contact@inpdp.nat.tn)."]),
    "lesson-rgpd-04": ("letters_reports", "/letters", ["Art. 15 : obtenir copie des données ; Art. 16 : corriger ; Art. 17 : effacer ; Art. 21 : s'opposer ; Déréférencement : retirer des moteurs.", "Utiliser le bouton Re-vérifier pour ouvrir le lien source et contrôler si la partie vous concernant apparaît encore."]),
    "lesson-reports-01": ("letters_reports", "/reports", ["Lettre RGPD = demande amiable/légale au site ou à l'entreprise avec un délai de 30 jours.", "Signalement = saisine directe d'une autorité (INPDP, CNIL, TunCERT, Cybercriminalité) ou d'une plateforme (Meta, Google) via email, .txt ou portail officiel."]),
    "lesson-reports-02": ("letters_reports", "/reports", ["Urgence immédiate (sans attendre 30j) : usurpation d'identité, contenu intime non consenti, cyberharcèlement, fuite de données ou fraude active.", "Escalade post-lettre : utilisée après expiration des 30 jours d'une lettre restée sans réponse satisfaisante."]),
    "lesson-min-01": ("fraud_inspector", "/fraud", ["Article 5 RGPD : la collecte doit être proportionnelle à la finalité.", "Refuser les champs excessifs (CIN, date de naissance pour une newsletter)."]),
    "lesson-min-02": ("fraud_inspector", "/fraud", ["Le consentement doit être libre, spécifique et actif.", "Méfiance face aux cases pré-cochées et au confirm-shaming."]),
    "lesson-min-03": ("systems_network_security", "", ["Un alias par service trace l'origine d'un spam ou d'une fuite.", "Facilite le cloisonnement de votre identité en ligne."]),
    "lesson-osint-01": ("self_search", "/check", ["Nom + ville + employeur suffisent à bâtir un hameçonnage crédible.", "Réduire les attributs publics diminue le ciblage."]),
    "lesson-osint-02": ("self_search", "/check", ["Prioriser la suppression des comptes anciens ayant subi une fuite.", "Demander le déréférencement des pages encore indexées."]),
    "lesson-osint-03": ("self_search", "/check", ["Vérifier son identité empêche l'utilisation malveillante contre des tiers.", "Principe de protection personnelle uniquement."]),
    "lesson-dev-01": ("systems_network_security", "", ["Chiffrement complet du disque contre le vol physique.", "Mises à jour de sécurité automatiques."]),
    "lesson-dev-02": ("fraud_inspector", "/fraud", ["L'analyse de formulaires ne lit que les labels/structures, jamais input.value.", "Principe du moindre privilège sur les extensions."]),
    "lesson-dev-03": ("systems_network_security", "", ["Chiffrement HTTPS et DNS sur HTTPS (DoH) sur Wi-Fi public.", "Éviter les connexions bancaires sans réseau fiable ou VPN."]),
    "lesson-soc-01": ("systems_network_security", "", ["Désactiver l'indexation moteur et masquer ses contacts sur les réseaux.", "Restreindre la liste d'amis limite les attaques sur vos proches."]),
    "lesson-soc-02": ("letters_reports", "/reports", ["Avant de bloquer un usurpateur ou harceleur : noter l'URL exacte, la date et le contenu.", "Rédiger un signalement puis l'envoyer à la plateforme et aux autorités."]),
    "lesson-soc-03": ("systems_network_security", "", ["Auditer son export RGPD (Meta, Google) révèle les données conservées.", "Révoquer les permissions OAuth inutilisées."]),
}

EXTRA_QUIZZES: dict[str, list[tuple[str, list[str], int, str]]] = {
    "lesson-passwords-01": [
        ("Quel risque concret court-on en réutilisant le même mot de passe sur un forum et sa banque ?", ["Aucun si le mot de passe fait 8 caractères", "Des bots testent automatiquement les identifiants fuités sur la banque (credential stuffing)", "La banque bloque le navigateur"], 1, "Les attaquants automatisent la réutilisation d'identifiants volés d'un petit site vers les banques et emails."),
        ("Quelle caractéristique rend un gestionnaire comme Bitwarden ou KeePassXC sûr ?", ["Les mots de passe sont stockés en texte clair dans le cloud", "Le coffre est chiffré localement par votre phrase secrète maîtresse", "Il désactive l'authentification MFA"], 1, "Un gestionnaire chiffre votre coffre avec une clé dérivée de votre mot de passe maître."),
    ],
    "lesson-passwords-02": [
        ("Que doit faire un service respectueux de la vie privée avant de consulter Have I Been Pwned ?", ["Envoyer votre mot de passe en clair en HTTPS", "Calculer le SHA-1 localement et n'envoyer que les 5 premiers caractères", "Enregistrer votre mot de passe en base pour comparer"], 1, "Le modèle k-anonymat garantit que le secret complet ne quitte jamais votre appareil."),
        ("Si un test k-anonymat révèle qu'un de vos mots de passe a fuité, que faire ?", ["Le garder s'il contient une majuscule", "Le remplacer immédiatement par un mot de passe unique généré", "Ajouter juste un chiffre à la fin"], 1, "Un mot de passe compromis ou sa variante simple figure dans les dictionnaires d'attaque."),
    ],
    "lesson-passwords-03": [
        ("Pourquoi un attaquant arrive-t-il parfois à intercepter un code MFA par SMS ?", ["Par SIM swapping (transfert frauduleux du numéro vers une autre carte SIM)", "Parce que les SMS utilisent SHA-256", "Parce que les SMS expirent trop vite"], 0, "Le SIM swapping détourne votre ligne mobile chez l'opérateur pour recevoir vos SMS."),
        ("Pourquoi une Passkey (FIDO2) protège-t-elle aussi contre un faux site sosie ?", ["Elle vérifie cryptographiquement le nom de domaine exact avant de signer", "Elle bloque toutes les images du site", "Elle change votre adresse IP"], 0, "Une Passkey liée à `poste.tn` refusera automatiquement de s'activer sur `p0ste-tn.xyz`."),
    ],
    "lesson-phishing-01": [
        ("Vous recevez un SMS « Colis bloqué, payez 4,50 TND sous 2h » avec un lien court bit.ly. Quel indice alerte en premier ?", ["La combinaison urgence extrême + demande de paiement via un lien non officiel", "L'utilisation de la langue française", "Le montant inférieur à 10 TND"], 0, "Les petits montants et l'urgence visent à faire baisser la garde pour voler votre carte bancaire."),
        ("Comment vérifier légitimement une alerte prétendument envoyée par votre banque ?", ["Répondre au SMS avec votre code client", "Ouvrir vous-même l'application officielle de la banque sans cliquer sur le lien", "Cliquer pour voir si le cadenas HTTPS apparaît"], 1, "Un cadenas HTTPS garantit seulement le chiffrement du trafic, pas que le site est légitime."),
    ],
    "lesson-phishing-02": [
        ("Que signifie un domaine commençant par « xn-- » dans un lien suspect ?", ["Une adresse gouvernementale certifiée", "Un encodage Punycode pouvant masquer des caractères homoglyphes", "Un serveur mail chiffré"], 1, "Le Punycode permet d'imiter visuellement des lettres latines avec d'autres alphabets (ex. cyrillique)."),
        ("Dans un fichier .eml, l'expéditeur affiché est `support@banque.tn` mais `Reply-To` pointe vers `recup@gmail.com`. Que déduire ?", ["C'est une procédure normale", "Tentative probable de détournement des réponses vers un compte tiers", "Le message est signé DKIM"], 1, "Un Reply-To vers une adresse gratuite ou externe est un signal classique d'usurpation."),
    ],
    "lesson-phishing-03": [
        ("Vous venez de saisir votre mot de passe email sur une fausse page. Que faire en plus du changement de mot de passe ?", ["Révoquer toutes les sessions actives et vérifier les règles de transfert mail", "Attendre 30 jours pour voir", "Supprimer uniquement le SMS"], 0, "Un attaquant connecté peut créer une règle cachée qui transfère vos futurs emails."),
        ("Pourquoi conserver le fichier .eml ou une capture du message frauduleux avant suppression ?", ["Pour pouvoir le signaler aux autorités / TunCERT ou à la plateforme", "Pour accélérer votre ordinateur", "Aucune utilité"], 0, "Les en-têtes techniques et l'URL servent à bloquer le domaine frauduleux et documenter le signalement."),
    ],
    "lesson-rgpd-01": [
        ("Quel texte encadre spécifiquement la protection des données personnelles en Tunisie ?", ["La loi organique n° 2004-63", "Le code de la route", "Uniquement la norme ISO 9001"], 0, "La loi organique 2004-63 du 27 juillet 2004 fonde le droit à la protection des données en Tunisie."),
        ("Dans quels cas un citoyen peut-il solliciter l'INPDP ?", ["En cas de refus ou silence d'un organisme après une demande d'effacement/opposition", "Uniquement pour créer un compte email", "Pour acheter un nom de domaine"], 0, "L'INPDP intervient en tant qu'autorité de contrôle lorsque vos droits ne sont pas respectés."),
    ],
    "lesson-rgpd-02": [
        ("À partir de quel moment court le délai légal de 30 jours ?", ["À partir de l'envoi de votre demande au responsable / DPO", "À partir de la création du site web", "Uniquement après appel téléphonique"], 0, "Le suivi démarre dès l'envoi confirmé de votre lettre pour laisser 1 mois au destinataire."),
        ("Pourquoi utiliser le bouton « Vérifier sur le site source » après l'envoi ?", ["Pour ouvrir la page source et vérifier si vos données apparaissent toujours", "Pour envoyer un second email automatique toutes les heures", "Pour supprimer votre navigateur"], 0, "La vérification contrôle la présence effective de vos informations sur l'URL ciblée."),
    ],
    "lesson-rgpd-03": [
        ("Que devez-vous faire si les 30 jours s'écoulent sans réponse ou sans suppression ?", ["Abandonner la démarche", "Utiliser « Escalader en Signalement » pour saisir l'INPDP ou la CNIL", "Renvoyer la même lettre indéfiniment sans trace"], 1, "Passé 30 jours, l'escalade vers l'autorité permet d'exiger le respect de vos droits."),
        ("Comment effectuez-vous l'envoi réel du dossier préparé à l'INPDP ?", ["PrivacyGuard envoie tout automatiquement sans relecture", "Vous copiez le texte, téléchargez le .txt ou ouvrez votre email / portail officiel de l'INPDP", "Uniquement par courrier postal sans texte"], 1, "Vous gardez la maîtrise finale via Copier, Télécharger .txt, Envoyer par Email ou Portail officiel."),
    ],
    "lesson-rgpd-04": [
        ("Un annuaire affiche une ancienne adresse postale erronée vous concernant. Quel droit invoquer en priorité ?", ["Droit de rectification (Art. 16) ou d'effacement (Art. 17)", "Droit d'auteur", "Aucun recours"], 0, "L'article 16 permet de faire corriger des données inexactes, et l'art. 17 de demander leur suppression."),
        ("Pour faire disparaître un résultat sur Google sans pouvoir contacter le site source, quelle option choisir ?", ["Déréférencement moteur de recherche", "Droit d'accès uniquement", "Changement de mot de passe"], 0, "Le déréférencement retire le lien des résultats de recherche associés à votre nom."),
    ],
    "lesson-reports-01": [
        ("À qui adressez-vous une Lettre RGPD vs un Signalement ?", ["Les deux vont toujours au même DPO", "La Lettre vise le DPO du site fautif ; le Signalement saisit une autorité ou plateforme vérifiée", "Le Signalement vise uniquement vos contacts"], 1, "On écrit d'abord au responsable (Lettre), puis on alerte les autorités/plateformes (Signalement)."),
        ("Pourquoi le module Signalements fournit-il un Annuaire vérifié ?", ["Pour garantir des adresses et portails officiels contrôlés (INPDP, CNIL, TunCERT, Meta, Google)", "Pour envoyer de la publicité", "Pour remplacer votre navigateur"], 0, "Utiliser des contacts vérifiés évite d'envoyer des signalements sur de fausses adresses."),
    ],
    "lesson-reports-02": [
        ("Quel destinataire est le plus adapté face à un faux profil qui usurpe votre identité sur Facebook/Instagram ?", ["Meta Safety (et l'Unité Cybercriminalité en cas d'atteinte grave)", "Uniquement votre employeur", "Personne avant 30 jours"], 0, "Les plateformes disposent de formulaires dédiés d'usurpation pour agir rapidement."),
        ("En cas de diffusion non consentie de contenu intime, devez-vous attendre 30 jours ?", ["Oui toujours", "Non, c'est un cas d'urgence prioritaire à signaler immédiatement", "Uniquement par lettre RGPD simple"], 1, "Les contenus intimes non consentis et le harcèlement exigent un signalement immédiat."),
    ],
    "lesson-min-01": [
        ("Pour télécharger un PDF gratuit, un site exige votre numéro de téléphone et votre CIN. Que conclure ?", ["C'est normal et obligatoire", "Collecte excessive contraire au principe de minimisation (Art. 5)", "C'est indispensable pour lire un PDF"], 1, "Seul un email (ou rien du tout) suffit pour fournir un document numérique."),
        ("Que faire devant un champ facultatif indiscret sur un formulaire ?", ["Le remplir par politesse", "Le laisser vide et ne saisir que les champs strictement nécessaires", "Inventer un vrai numéro d'un proche"], 1, "Laisser vides les champs facultatifs superflus réduit immédiatement votre exposition."),
    ],
    "lesson-min-02": [
        ("Une case « Recevoir les offres de nos partenaires » est cochée d'avance et marquée obligatoire. De quoi s'agit-il ?", ["D'une bonne pratique UX", "D'un double dark pattern (pré-cochage + consentement forcé)", "D'une norme de sécurité HTTPS"], 1, "Le consentement marketing doit être libre, non forcé et résulter d'un choix positif."),
        ("Quel exemple illustre du confirm-shaming ?", ["Un bouton « Refuser » neutre", "Un lien « Non merci, je préfère payer le plein tarif et perdre mes avantages »", "Une case non cochée"], 1, "Le confirm-shaming utilise la culpabilisation ou le ridicule pour dissuader de refuser."),
    ],
    "lesson-min-03": [
        ("Comment fonctionne un alias `+tag` sur Gmail ou Outlook (ex. `nom+boutique@gmail.com`) ?", ["Il crée un nouveau compte payant", "Les emails arrivent dans votre boîte normale mais portent la trace du site « boutique »", "Il chiffre automatiquement vos pièces jointes"], 1, "La mention après `+` permet d'identifier quel site a cédé ou fuité votre adresse."),
        ("Si un alias dédié commence à recevoir des spams, quelle action devient facile ?", ["Créer un filtre pour supprimer tout message destiné à cet alias précis", "Supprimer votre adresse email principale", "Changer de fournisseur internet"], 0, "Vous bloquez l'alias compromis sans impacter vos autres services."),
    ],
    "lesson-osint-01": [
        ("Pourquoi un attaquant cherche-t-il votre nom d'employeur ou d'université avant d'envoyer un phishing ?", ["Pour personnaliser un faux mail interne RH ou campus très crédible", "Pour vérifier votre vitesse réseau", "Aucune raison particulière"], 0, "Le spear phishing exploite vos informations publiques pour paraître légitime."),
        ("Comment réduire votre surface d'attaque OSINT sans disparaître d'Internet ?", ["Supprimer les vieux profils inutilisés et demander l'effacement des annuaires intrusifs", "Publier votre numéro de téléphone partout", "Utiliser le même pseudo partout"], 0, "Nettoyer les anciens comptes et limiter les attributs publics coupe l'exploitation ciblée."),
    ],
    "lesson-osint-02": [
        ("Pourquoi un compte créé il y a 8 ans sur un forum oublié reste-t-il dangereux aujourd'hui ?", ["S'il subit une fuite, l'ancien mot de passe peut correspondre à d'autres services encore actifs", "Il consomme de la batterie sur votre téléphone", "Il ralentit les moteurs de recherche"], 0, "Les bases de forums anciens sont fréquemment revendues ou publiées des années plus tard."),
        ("Si vous ne connaissez plus vos identifiants sur un ancien site exposant votre profil, comment agir ?", ["Exercer votre droit à l'effacement via une Lettre RGPD / Loi 2004-63 au DPO", "Laisser le profil indéfiniment", "Créer un second profil"], 0, "Le droit à l'effacement permet d'exiger la suppression même sans accès au vieux compte."),
    ],
    "lesson-osint-03": [
        ("Pourquoi PrivacyGuard impose-t-il le principe « self-check only » ?", ["Pour empêcher toute utilisation de l'outil afin d'espionner ou harceler une autre personne", "Pour limiter le nombre de couleurs de l'interface", "Pour désactiver l'export"], 0, "La plateforme protège la vie privée des tiers autant que la vôtre."),
        ("Quel consentement est requis avant de lancer une auto-vérification sur vos coordonnées ?", ["Aucun", "Confirmation explicite qu'il s'agit bien de vos propres informations", "Autorisation bancaire"], 1, "La case d'attestation engage l'utilisateur sur la légitimité de sa recherche."),
    ],
    "lesson-dev-01": [
        ("En cas de vol de votre ordinateur portable, qu'est-ce qui empêche un tiers de lire vos fichiers en branchant le disque ?", ["Le chiffrement complet du disque (BitLocker / FileVault)", "Un simple fond d'écran verrouillé sans mot de passe", "Vider la corbeille"], 0, "Sans chiffrement complet, il suffit de démarrer sur une clé USB pour lire tout le disque."),
        ("Pourquoi installer rapidement les mises à jour système et navigateur ?", ["Elles corrigent des failles de sécurité activement exploitées", "Uniquement pour changer les icônes", "Pour augmenter l'espace disque"], 0, "Les attaquants exploitent en priorité les failles publiques non corrigées."),
    ],
    "lesson-dev-02": [
        ("Quelle garantie stricte doit respecter un analyseur de formulaires respectueux de la vie privée ?", ["Ne jamais lire ni transmettre les valeurs saisies (`input.value`)", "Enregistrer tous les mots de passe pour vérification", "Envoyer le DOM complet avec vos champs remplis à un serveur tiers"], 0, "Seule la structure (`name`, `label`, `type`) doit être inspectée."),
        ("Pourquoi préférer la permission `activeTab` à `<all_urls>` pour une extension navigateur ?", ["L'extension n'accède à la page qu'au moment où vous cliquez dessus", "Elle fonctionne sans navigateur", "Elle désactive les cookies"], 0, "Le moindre privilège limite fortement l'accès permanent à votre navigation."),
    ],
    "lesson-dev-03": [
        ("Sur le Wi-Fi public d'un café ou d'un aéroport, quel danger existe face à un faux point d'accès ?", ["Interception de requêtes non chiffrées ou redirection vers de fausses pages", "Usure du clavier", "Perte de la garantie constructeur"], 0, "Un réseau public non fiable peut observer tout trafic en clair (HTTP) ou DNS non chiffré."),
        ("Quel réflexe adopter si une page bancaire affiche un avertissement de certificat invalide sur un Wi-Fi public ?", ["Forcer l'accès quand même", "Quitter immédiatement la page et basculer sur la 4G/5G ou un VPN fiable", "Désactiver l'antivirus"], 1, "Un certificat invalide signale souvent une attaque par homme du milieu (MitM)."),
    ],
    "lesson-soc-01": [
        ("Quel réglage empêche votre profil social d'apparaître dans les résultats Google ?", ["Désactiver « Autoriser les moteurs de recherche à lier votre profil » dans la confidentialité", "Changer sa photo chaque semaine", "Poster plus souvent"], 0, "Couper l'indexation moteur réduit immédiatement la découverte passive via votre nom."),
        ("Pourquoi éviter de rendre votre date de naissance complète publique sur les réseaux ?", ["Elle sert souvent à l'usurpation d'identité et aux questions de récupération de compte", "Cela bloque les notifications", "Aucun risque"], 0, "Nom + date de naissance + ville suffisent souvent à passer des contrôles d'identité faibles."),
    ],
    "lesson-soc-02": [
        ("Si un compte usurpant votre identité vous bloque avant que vous ayez relevé les preuves, quel problème survient ?", ["Vous perdez l'URL exacte et les preuves nécessaires pour le signaler", "Votre propre compte est supprimé", "Aucun problème"], 0, "Notez toujours l'URL du faux profil et les faits avant toute interaction ou blocage."),
        ("Vers qui pouvez-vous signaler une campagne d'usurpation persistante ?", ["La plateforme (Meta/Google) puis l'autorité (Cybercriminalité / INPDP) via le module Signalements", "Uniquement un commentaire public", "Un forum anonyme"], 0, "Utilisez les canaux officiels vérifiés pour obtenir le retrait et tracer la plainte."),
    ],
    "lesson-soc-03": [
        ("À quoi correspond le droit à la portabilité (RGPD Art. 20) ?", ["Récupérer vos données dans un format structuré réutilisable", "Publier votre profil en page d'accueil", "Supprimer Internet"], 0, "Les grandes plateformes fournissent un export complet de vos données et historiques."),
        ("Que devez-vous vérifier en priorité dans les paramètres « Applications connectées » de Google ou Meta ?", ["Révoquer les anciennes applications ou jeux qui n'ont plus besoin d'accéder à votre compte", "Tout autoriser par défaut", "Partager vos jetons OAuth"], 0, "Les vieilles applis tierces compromises constituent un vecteur discret de fuite."),
    ],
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
        m_key, action_href, key_points = LESSON_MODULE_MAP.get(lid, ("systems_network_security", "", []))
        m_info = MODULE_META.get(m_key, MODULES_GUIDE[0])
        quiz_items = [
            {
                "question": q_txt,
                "options": q_opts,
                "correct_index": q_ans,
                "explanation": key_points[0] if key_points else summary,
            }
        ]
        for eq_txt, eq_opts, eq_ans, eq_exp in EXTRA_QUIZZES.get(lid, []):
            quiz_items.append({
                "question": eq_txt,
                "options": eq_opts,
                "correct_index": eq_ans,
                "explanation": eq_exp,
            })
        lessons.append({
            "id": lid,
            "theme": theme,
            "module_key": m_key,
            "module_label": m_info["label"],
            "module_href": action_href,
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
            "quiz": quiz_items,
        })
    return lessons


LESSONS_CATALOGUE = _build_catalogue()
RAG_AGENT = TutorRagAgent(LESSONS_CATALOGUE, MODULES_GUIDE)
MODULE_META_EN = {m["key"]: m for m in MODULES_GUIDE_EN}


def _localize_lesson(lesson: dict[str, Any], lang: str = "fr") -> dict[str, Any]:
    if not lang.lower().startswith("en"):
        return lesson
    en = LESSONS_EN.get(lesson["id"])
    if not en:
        return lesson
    en_mod = MODULE_META_EN.get(lesson["module_key"])
    orig_quiz = lesson.get("quiz", [])
    en_quiz_tuples = en.get("quiz", [])
    localized_quiz = []
    for idx, orig_q in enumerate(orig_quiz):
        if idx < len(en_quiz_tuples):
            q_txt, q_opts, q_exp = en_quiz_tuples[idx]
            localized_quiz.append({
                "question": q_txt,
                "options": q_opts,
                "correct_index": orig_q["correct_index"],
                "explanation": q_exp,
            })
        else:
            localized_quiz.append(orig_q)
    return {
        **lesson,
        "language": "en",
        "module_label": en_mod["label"] if en_mod else lesson["module_label"],
        "title": en["title"],
        "summary": en["summary"],
        "content_md": en["content_md"],
        "key_points": en["key_points"],
        "source_name": en["source_name"],
        "quiz": localized_quiz,
    }


class PlacementSubmit(BaseModel):
    answers: dict[str, int]  # theme_id -> 0/1/2 self-score or quiz score


class QuizSubmitRequest(BaseModel):
    lesson_id: str
    answers: list[int]
    language: str = "fr"


class TriggerEventRequest(BaseModel):
    trigger_type: str  # password_leaked | phish_clicked | scam_type | excessive_form | erasure_needed


class RagQueryRequest(BaseModel):
    question: str
    language: str = "fr"


class CharterUpdateRequest(BaseModel):
    commitments: list[str]
    signed: bool = True


@router.get("/catalogue")
async def get_catalogue(lang: str = "fr", user: Profile = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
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
    is_en = lang.lower().startswith("en")
    localized_lessons = [_localize_lesson(l, lang) for l in LESSONS_CATALOGUE]
    return {
        "themes": THEMES_EN if is_en else THEMES,
        "modules": MODULES_GUIDE_EN if is_en else MODULES_GUIDE,
        "lessons": localized_lessons,
        "total_lessons": len(localized_lessons),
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
    raw_lesson = next((l for l in LESSONS_CATALOGUE if l["id"] == body.lesson_id), None)
    if not raw_lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    lesson = _localize_lesson(raw_lesson, body.language)

    quiz = lesson.get("quiz", [])
    details = []
    correct = 0
    for idx, q in enumerate(quiz):
        chosen = body.answers[idx] if idx < len(body.answers) else -1
        is_ok = chosen == q["correct_index"]
        if is_ok:
            correct += 1
        details.append({
            "question_index": idx,
            "correct": is_ok,
            "correct_index": q["correct_index"],
            "explanation": q.get("explanation", ""),
        })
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
        "correct_count": correct,
        "total_questions": len(quiz),
        "passed": score >= 50,
        "next_review_in_days": prog.interval_days,
        "details": details,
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
    """FR-T06: Hybrid RAG Agent (TF-IDF cosine retrieval + optional local Ollama synthesis)."""
    return RAG_AGENT.answer(body.question, language=body.language)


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
