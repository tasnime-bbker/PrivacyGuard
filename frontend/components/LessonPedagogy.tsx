"use client";

import React from "react";
import {
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  ShieldAlert,
  ShieldCheck,
  MailWarning,
  FileCode2,
  EyeOff,
} from "lucide-react";

type VisualStep = {
  badge: string;
  title: string;
  sub: string;
  tone?: "dark" | "teal" | "emerald" | "rose" | "amber" | "neutral";
};

interface LessonPedagogyData {
  visualKind: "flow" | "phishing_xray" | "form_xray" | "bars";
  visualTitleFr: string;
  visualTitleEn: string;
  steps?: { fr: VisualStep[]; en: VisualStep[] };
  bars?: Array<{ labelFr: string; labelEn: string; pct: number; color: string; tagFr: string; tagEn: string }>;
  doFr: string;
  doEn: string;
  dontFr: string;
  dontEn: string;
  tableTitleFr: string;
  tableTitleEn: string;
  headersFr: string[];
  headersEn: string[];
  rows: Array<{ fr: string[]; en: string[] }>;
}

const STEP_TONES: Record<NonNullable<VisualStep["tone"]>, string> = {
  dark: "bg-[#0f1722] dark:bg-slate-800 text-white border-slate-800",
  teal: "bg-[#0f766e] text-white border-teal-700",
  emerald: "bg-emerald-50 dark:bg-emerald-950/50 text-emerald-900 dark:text-emerald-200 border-emerald-300 dark:border-emerald-700",
  rose: "bg-rose-50 dark:bg-rose-950/50 text-rose-900 dark:text-rose-200 border-rose-300 dark:border-rose-700",
  amber: "bg-amber-50 dark:bg-amber-950/50 text-amber-900 dark:text-amber-200 border-amber-300 dark:border-amber-700",
  neutral: "bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 border-slate-200 dark:border-slate-700",
};

const PEDAGOGY_BY_LESSON: Record<string, LessonPedagogyData> = {
  "lesson-passwords-01": {
    visualKind: "flow",
    visualTitleFr: "Mécanisme : pourquoi un seul mot de passe réutilisé compromet tous vos comptes",
    visualTitleEn: "Mechanism: How One Leaked Password Compromises Reused Accounts",
    steps: {
      fr: [
        { badge: "Fuite", title: "1 forum piraté", sub: "Base e-mail + mot de passe exposée", tone: "rose" },
        { badge: "Attaque", title: "Credential Stuffing", sub: "Bots automatisés sur banques & mails", tone: "amber" },
        { badge: "Défense", title: "Coffre chiffré local", sub: "Bitwarden / KeePassXC : 1 secret par site", tone: "emerald" },
      ],
      en: [
        { badge: "Breach", title: "1 Forum Compromised", sub: "Email + password dump exposed", tone: "rose" },
        { badge: "Attack", title: "Credential Stuffing", sub: "Bots replay credentials on banks & email", tone: "amber" },
        { badge: "Defense", title: "Encrypted Vault", sub: "Bitwarden / KeePassXC: unique secret per site", tone: "emerald" },
      ],
    },
    doFr: "Générez un mot de passe aléatoire unique (14+ caractères) par service dans un coffre chiffré.",
    doEn: "Generate a unique random 14+ character password per account inside an encrypted vault.",
    dontFr: "Ne réutilisez jamais votre mot de passe bancaire ou de messagerie principale ailleurs.",
    dontEn: "Never reuse your primary email or banking password on secondary websites.",
    tableTitleFr: "Comparatif : Réutilisation vs Gestionnaire de mots de passe",
    tableTitleEn: "Comparison: Password Reuse vs Password Manager",
    headersFr: ["Critère", "Mot de passe réutilisé", "Gestionnaire chiffré"],
    headersEn: ["Criterion", "Reused Password", "Encrypted Manager"],
    rows: [
      { fr: ["Impact d'une fuite", "Effet domino sur tous vos comptes", "Limité à un seul service"], en: ["Breach impact", "Domino effect across all accounts", "Contained to one single service"] },
      { fr: ["Stockage du secret", "Mémorisation simple ou notes en clair", "Chiffrement fort par phrase maîtresse"], en: ["Storage", "Weak patterns or plain notes", "Local encryption via master passphrase"] },
    ],
  },

  "lesson-passwords-02": {
    visualKind: "flow",
    visualTitleFr: "Pipeline cryptographique k-anonymat (zéro transmission en clair)",
    visualTitleEn: "k-Anonymity Cryptographic Pipeline (Zero Plaintext Transmission)",
    steps: {
      fr: [
        { badge: "1 · Local", title: "Mot de passe", sub: "Reste sur votre appareil", tone: "dark" },
        { badge: "2 · Hash", title: "SHA-1 navigateur", sub: "5BAA61E4C9B93F...", tone: "teal" },
        { badge: "3 · API", title: "Préfixe 5 car. seul", sub: "GET /range/5BAA6", tone: "neutral" },
        { badge: "4 · Verdict", title: "Tri local sûr", sub: "0 % exposé sur le réseau", tone: "emerald" },
      ],
      en: [
        { badge: "1 · Local", title: "Plain Password", sub: "Stays strictly inside your browser", tone: "dark" },
        { badge: "2 · Hash", title: "Local SHA-1", sub: "5BAA61E4C9B93F...", tone: "teal" },
        { badge: "3 · API", title: "5-Char Prefix Only", sub: "GET /range/5BAA6", tone: "neutral" },
        { badge: "4 · Match", title: "Local Suffix Check", sub: "0% secret transmitted", tone: "emerald" },
      ],
    },
    doFr: "Contrôlez vos anciens mots de passe en mode k-anonymat avant de les conserver.",
    doEn: "Verify older passwords via k-anonymity before keeping them anywhere.",
    dontFr: "Ne testez jamais votre mot de passe sur un site qui l'envoie en clair au serveur.",
    dontEn: "Never enter your password into sites that send full plaintext credentials to a server.",
    tableTitleFr: "Garanties du modèle k-anonymat vs vérification naïve",
    tableTitleEn: "k-Anonymity Privacy Guarantees vs Naive Check",
    headersFr: ["Donnée envoyée", "Vérification naïve", "Protocole k-anonymat (HIBP)"],
    headersEn: ["Data Sent", "Naive Check", "k-Anonymity Protocol (HIBP)"],
    rows: [
      { fr: ["Sur le réseau", "Mot de passe complet ou hash complet", "Uniquement 5 caractères du SHA-1"], en: ["Over network", "Plaintext or full hash", "Only first 5 characters of SHA-1"] },
      { fr: ["Risque d'interception", "Élevé (reconstitution directe)", "Nul (des centaines de suffixes partagent le préfixe)"], en: ["Reversal risk", "High (direct match)", "None (hundreds of hashes share prefix)"] },
    ],
  },

  "lesson-passwords-03": {
    visualKind: "bars",
    visualTitleFr: "Échelle de résistance des méthodes d'authentification (MFA)",
    visualTitleEn: "MFA Authentication Strength & Phishing Resistance",
    bars: [
      { labelFr: "Mot de passe seul", labelEn: "Password Only", pct: 20, color: "bg-rose-500", tagFr: "Vulnérable", tagEn: "Vulnerable" },
      { labelFr: "Code SMS (OTP)", labelEn: "SMS OTP Code", pct: 52, color: "bg-amber-500", tagFr: "Risque SIM-Swap", tagEn: "SIM-Swap risk" },
      { labelFr: "Application TOTP (Aegis, FreeOTP)", labelEn: "Authenticator App (TOTP)", pct: 84, color: "bg-teal-600", tagFr: "Robuste", tagEn: "Strong" },
      { labelFr: "Passkey FIDO2 (liée au domaine)", labelEn: "Domain-Bound FIDO2 Passkey", pct: 100, color: "bg-emerald-600", tagFr: "Anti-Phishing", tagEn: "Phishing-Proof" },
    ],
    doFr: "Activez une application TOTP ou une Passkey FIDO2 sur votre messagerie et vos comptes sensibles.",
    doEn: "Enable TOTP authenticator apps or FIDO2 Passkeys on email and critical accounts.",
    dontFr: "Ne laissez pas le SMS comme unique facteur de secours sur des comptes stratégiques.",
    dontEn: "Avoid keeping SMS as your sole backup 2FA factor on high-value accounts.",
    tableTitleFr: "Comparatif SMS vs TOTP vs Passkey FIDO2",
    tableTitleEn: "Comparison: SMS vs TOTP vs FIDO2 Passkey",
    headersFr: ["Facteur", "SIM-Swapping", "Faux site sosie (Phishing)"],
    headersEn: ["Factor", "SIM-Swapping", "Lookalike Phishing Site"],
    rows: [
      { fr: ["SMS", "Exposé (transfert de ligne)", "Vulnérable si saisi sur faux site"], en: ["SMS", "Vulnerable (carrier swap)", "Vulnerable if entered on fake site"] },
      { fr: ["TOTP (App)", "Protégé (clé locale)", "Vulnérable au proxy temps réel"], en: ["TOTP App", "Protected (device-bound)", "Vulnerable to real-time proxy"] },
      { fr: ["Passkey FIDO2", "Protégé", "Bloqué automatiquement (vérifie l'origine exacte)"], en: ["FIDO2 Passkey", "Protected", "Blocked automatically (origin cryptographically verified)"] },
    ],
  },

  "lesson-phishing-01": {
    visualKind: "flow",
    visualTitleFr: "Les 3 déclencheurs psychologiques d'un SMS ou message piégé",
    visualTitleEn: "The 3 Psychological Triggers Behind Smishing & Fraud Messages",
    steps: {
      fr: [
        { badge: "Levier 1", title: "Fausse autorité", sub: "Poste, banque, CNSS ou opérateur", tone: "neutral" },
        { badge: "Levier 2", title: "Urgence artificielle", sub: "« Bloqué sous 24h », « amende immédiate »", tone: "amber" },
        { badge: "Levier 3", title: "Action piège", sub: "Lien court `bit.ly`, code OTP ou paiement 4,5 TND", tone: "rose" },
      ],
      en: [
        { badge: "Trigger 1", title: "Fake Authority", sub: "Postal service, bank, tax agency", tone: "neutral" },
        { badge: "Trigger 2", title: "Artificial Urgency", sub: "'Suspended within 24h', immediate penalty", tone: "amber" },
        { badge: "Trigger 3", title: "Trap Action", sub: "Short link, OTP capture, or micro-fee", tone: "rose" },
      ],
    },
    doFr: "Ouvrez vous-même l'application officielle ou le site saisi manuellement pour vérifier l'alerte.",
    doEn: "Always verify alerts by opening the official app or typing the known domain manually.",
    dontFr: "Ne cliquez jamais sur un lien raccourci réclamant quelques dinars ou un code SMS d'urgence.",
    dontEn: "Never click shortened links asking for small redelivery fees or urgent OTP codes.",
    tableTitleFr: "Indices d'un SMS/Message frauduleux par type d'arnaque",
    tableTitleEn: "Common Fraud Clues Across SMS & Chat Scams",
    headersFr: ["Scénario", "Appât classique", "Réflexe de vérification"],
    headersEn: ["Scenario", "Typical Lure", "Verification Reflex"],
    rows: [
      { fr: ["Colis / Douane", "Taxe de 3 à 5 TND + lien `.xyz`", "Vérifier le numéro de suivi sur `poste.tn` / `dhl.com`"], en: ["Parcel / Customs", "Small 3–5 TND fee + `.xyz` link", "Track directly on `poste.tn` or carrier portal"] },
      { fr: ["D17 / Flouci / Petite annonce", "Scanner un QR code pour « recevoir » un paiement", "On ne valide jamais un code PIN/OTP pour recevoir de l'argent"], en: ["Wallet / QR Scam", "Scan QR or share OTP to 'receive' payment", "Never confirm PIN/OTP simply to receive incoming funds"] },
    ],
  },

  "lesson-phishing-02": {
    visualKind: "phishing_xray",
    visualTitleFr: "Radiographie technique d'un e-mail usurpé : en-têtes, DNS & liens",
    visualTitleEn: "Forensic Email X-Ray: Headers, DNS & Masked Hyperlinks",
    doFr: "Inspectez le domaine exact après `@`, l'en-tête `Reply-To` et les contrôles `SPF / DKIM / DMARC`.",
    doEn: "Check the exact domain after `@`, `Reply-To` mismatches, and `SPF / DKIM / DMARC` status.",
    dontFr: "Ne vous fiez jamais au seul nom affiché (ex. « Support Sécurité ») ni au texte visible du lien.",
    dontEn: "Never trust the display name alone or the visible link text without checking the real host.",
    tableTitleFr: "Lecture rapide des signaux techniques (.eml & DNS)",
    tableTitleEn: "Technical Email Forensics Checklist (.eml & DNS)",
    headersFr: ["Champ / Technique", "Signification normale", "Signal d'usurpation"],
    headersEn: ["Field / Signal", "Normal Behavior", "Spoofing Indicator"],
    rows: [
      { fr: ["From vs Reply-To", "Même domaine officiel", "Réponses détournées vers un webmail ou domaine tiers"], en: ["From vs Reply-To", "Same official organization domain", "Replies redirected to external or free email"] },
      { fr: ["SPF / DKIM / DMARC", "PASS sur domaine authentifié", "FAIL ou absence d'enregistrements MX/SPF/DMARC"], en: ["SPF / DKIM / DMARC", "PASS on verified domain", "FAIL or missing MX/SPF/DMARC DNS records"] },
      { fr: ["Domaine sosie / Punycode", "Nom exact officiel", "Substitutions `0`/`1` (`b1at`, `p0ste`) ou préfixe `xn--`"], en: ["Homoglyph / Punycode", "Exact official domain", "`0`/`1` substitutions (`b1at`, `p0ste`) or `xn--` prefix"] },
    ],
  },

  "lesson-phishing-03": {
    visualKind: "flow",
    visualTitleFr: "Chronologie d'urgence : réagir en moins de 5 minutes après un clic",
    visualTitleEn: "0–5 Minute Emergency Playbook After Clicking a Phishing Link",
    steps: {
      fr: [
        { badge: "T + 0 min", title: "Fermer & isoler", sub: "Fermer l'onglet, couper Wi-Fi si fichier ouvert", tone: "rose" },
        { badge: "T + 1 min", title: "Changer le secret", sub: "Nouveau mot de passe unique depuis appareil sain", tone: "amber" },
        { badge: "T + 2 min", title: "Couper les sessions", sub: "Déconnecter toutes sessions & règles transfert", tone: "teal" },
        { badge: "T + 4 min", title: "Opposition & preuve", sub: "Bloquer carte/OTP et garder `.eml` pour signaler", tone: "emerald" },
      ],
      en: [
        { badge: "T + 0 min", title: "Close & Isolate", sub: "Close tab; disconnect network if file downloaded", tone: "rose" },
        { badge: "T + 1 min", title: "Rotate Password", sub: "Set new unique password from a clean device", tone: "amber" },
        { badge: "T + 2 min", title: "Revoke Sessions", sub: "Sign out active sessions & check mail rules", tone: "teal" },
        { badge: "T + 4 min", title: "Freeze & Preserve", sub: "Call bank if OTP/card shared; keep `.eml` evidence", tone: "emerald" },
      ],
    },
    doFr: "Agissez dans l'ordre : changer le mot de passe, révoquer les sessions, puis conserver les preuves pour signaler.",
    doEn: "Act in sequence: rotate passwords, revoke sessions, check forwarding rules, and keep evidence.",
    dontFr: "Ne supprimez pas le message frauduleux avant d'avoir copié l'URL ou le fichier `.eml`.",
    dontEn: "Do not delete the phishing message before preserving headers/URLs for reporting.",
    tableTitleFr: "Actions prioritaires selon ce qui a été saisi",
    tableTitleEn: "Priority Recovery Steps by Compromised Asset",
    headersFr: ["Situation", "Action immédiate (n°1)", "Suivi obligatoire"],
    headersEn: ["Incident Type", "Immediate First Action", "Mandatory Follow-up"],
    rows: [
      { fr: ["Mot de passe saisi", "Changer le mot de passe sur tous les comptes qui le partagent", "Activer TOTP/Passkey + vérifier règles de transfert mail"], en: ["Password submitted", "Change password on account and anywhere else reused", "Enable TOTP/Passkey + inspect email forwarding filters"] },
      { fr: ["Code OTP ou Carte partagé", "Faire opposition immédiate via le numéro au dos de la carte", "Contester les débits & déposer un signalement TunCERT"], en: ["OTP / Card shared", "Freeze card immediately via official bank hotline", "Dispute transactions & submit assisted TunCERT report"] },
    ],
  },

  "lesson-rgpd-01": {
    visualKind: "flow",
    visualTitleFr: "Architecture légale en Tunisie : vos droits sous la Loi organique n° 2004-63",
    visualTitleEn: "Tunisian Legal Framework: Your Rights Under Organic Law No. 2004-63",
    steps: {
      fr: [
        { badge: "Citoyen", title: "Maîtrise des données", sub: "Accès, rectification, opposition & suppression", tone: "teal" },
        { badge: "Responsable", title: "Obligation du site", sub: "Base légale, consentement & sécurité", tone: "neutral" },
        { badge: "Autorité", title: "INPDP (Tunisie)", sub: "Contrôle et sanction en cas de refus", tone: "emerald" },
      ],
      en: [
        { badge: "Citizen", title: "Data Control", sub: "Access, correction, objection & deletion", tone: "teal" },
        { badge: "Controller", title: "Website Duty", sub: "Lawful basis, consent & security", tone: "neutral" },
        { badge: "Authority", title: "INPDP (Tunisia)", sub: "Oversight and enforcement on refusal", tone: "emerald" },
      ],
    },
    doFr: "Fondez vos demandes de suppression tunisiennes sur la Loi organique n° 2004-63 du 27 juillet 2004.",
    doEn: "Cite Organic Law No. 2004-63 (July 27, 2004) when exercising data rights in Tunisia.",
    dontFr: "Ne vous limitez pas à un message informel sans mentionner l'URL source ni votre droit légal.",
    dontEn: "Avoid informal messages lacking the exact exposed URL and formal legal basis.",
    tableTitleFr: "Acteurs et textes de référence applicables",
    tableTitleEn: "Key Authorities and Legal Texts",
    headersFr: ["Cadre / Organisme", "Périmètre", "Rôle dans PrivacyGuard"],
    headersEn: ["Framework / Authority", "Scope", "Role in PrivacyGuard"],
    rows: [
      { fr: ["Loi organique 2004-63", "Protection des données personnelles en Tunisie", "Base juridique des lettres DPO et plaintes INPDP"], en: ["Organic Law 2004-63", "Personal data protection in Tunisia", "Legal basis for GDPR/DPO letters & INPDP filings"] },
      { fr: ["RGPD (UE 2016/679)", "Services européens ou internationaux ciblant les utilisateurs", "Articles 15, 16, 17, 21 et délai d'un mois (Art. 12.3)"], en: ["GDPR (EU 2016/679)", "European & international services", "Articles 15, 16, 17, 21 and 1-month deadline (Art. 12.3)"] },
    ],
  },

  "lesson-rgpd-02": {
    visualKind: "flow",
    visualTitleFr: "Cycle de vie d'une Lettre RGPD : du dépôt au contrôle source à J+30",
    visualTitleEn: "GDPR Letter Lifecycle: From DPO Delivery to 30-Day Source Recheck",
    steps: {
      fr: [
        { badge: "J + 0", title: "Envoi au DPO du site", sub: "Déclenche le compteur légal de 30 jours", tone: "teal" },
        { badge: "J+1 → J+30", title: "Traitement par le site", sub: "Bouton « Re-vérifier » pour tester l'URL", tone: "neutral" },
        { badge: "J + 31+", title: "Si toujours présent", sub: "Lettre expirée prête pour l'escalade", tone: "amber" },
      ],
      en: [
        { badge: "Day 0", title: "Sent to Website DPO", sub: "Starts the 30-day statutory deadline", tone: "teal" },
        { badge: "Days 1–30", title: "Controller Action", sub: "Use 'Recheck' to test live source URL", tone: "neutral" },
        { badge: "Day 31+", title: "If Unresolved", sub: "Marked overdue and ready for escalation", tone: "amber" },
      ],
    },
    doFr: "Confirmez l'envoi réel dans l'outil pour démarrer l'échéance de 30 jours et re-contrôlez l'URL.",
    doEn: "Confirm sending to start the 30-day countdown and use live URL verification.",
    dontFr: "N'envoyez pas une relance désorganisée sans garder la preuve horodatée de votre premier envoi.",
    dontEn: "Do not lose track of your original send date when following up with a controller.",
    tableTitleFr: "États d'une lettre et action attendue",
    tableTitleEn: "Letter States and Expected Next Action",
    headersFr: ["Statut", "Signification", "Action suivante"],
    headersEn: ["Status", "Meaning", "Next Action"],
    rows: [
      { fr: ["Brouillon", "Texte généré, pas encore envoyé au DPO", "Relire, ajuster si besoin, copier/envoyer puis confirmer l'envoi"], en: ["Draft", "Generated text not yet sent to DPO", "Review, edit if needed, send and confirm dispatch"] },
      { fr: ["Envoyée (< 30j)", "Délai légal en cours pour le destinataire", "Surveiller via « Re-vérifier sur le site source »"], en: ["Sent (< 30d)", "Within statutory 1-month response window", "Monitor via live source page recheck"] },
      { fr: ["Expirée (> 30j)", "Aucune réponse ou suppression après 1 mois", "Basculer vers « Escalader en Signalement »"], en: ["Overdue (> 30d)", "No reply or erasure after 1 month", "Click 'Escalate to Report' for INPDP/CNIL"] },
    ],
  },

  "lesson-rgpd-03": {
    visualKind: "flow",
    visualTitleFr: "Constitution et dépôt réel du dossier d'escalade à l'INPDP / CNIL",
    visualTitleEn: "Compiling & Submitting an Overdue Escalation Dossier to INPDP / CNIL",
    steps: {
      fr: [
        { badge: "Pièce 1", title: "Lettre initiale + date", sub: "Preuve de la démarche amiable restée sans suite", tone: "neutral" },
        { badge: "Pièce 2", title: "URL & SHA-256", sub: "Preuve technique de l'exposition persistante", tone: "teal" },
        { badge: "Envoi réel", title: "Dépôt volontaire", sub: "Copier, `.txt`, Email ou Portail officiel INPDP", tone: "emerald" },
      ],
      en: [
        { badge: "Item 1", title: "Initial Letter & Date", sub: "Proof of prior unanswered DPO request", tone: "neutral" },
        { badge: "Item 2", title: "URL & SHA-256 Hash", sub: "Technical proof of ongoing exposure", tone: "teal" },
        { badge: "Submit", title: "Human-Controlled Send", sub: "Copy text, `.txt`, Email or INPDP official portal", tone: "emerald" },
      ],
    },
    doFr: "Validez humainement le brouillon généré puis utilisez « Envoyer par Email » ou le portail officiel `inpdp.nat.tn`.",
    doEn: "Review and validate the draft, then send via email (`contact@inpdp.nat.tn`) or official portal.",
    dontFr: "Ne supposez jamais qu'un brouillon est envoyé automatiquement sans action de validation humaine.",
    dontEn: "Never assume a report is filed automatically without your explicit validation and dispatch.",
    tableTitleFr: "Modes d'envoi disponibles dans Signalements",
    tableTitleEn: "Real Submission Channels in Reports",
    headersFr: ["Option", "Usage idéal", "Avantage"],
    headersEn: ["Option", "Best Use", "Benefit"],
    rows: [
      { fr: ["Envoyer par Email", "Messagerie locale configurée vers `contact@inpdp.nat.tn`", "Objet et texte déjà pré-remplis"], en: ["Send via Email", "Opens mail client pre-filled to `contact@inpdp.nat.tn`", "Subject and body ready for review"] },
      { fr: ["Télécharger `.txt` + Portail", "Formulaire web officiel INPDP / CNIL", "Pièce jointe propre sans perte de chronologie"], en: ["Download `.txt` + Portal", "Official INPDP / CNIL online filing form", "Clean archival proof with full timeline"] },
    ],
  },

  "lesson-rgpd-04": {
    visualKind: "flow",
    visualTitleFr: "Choisir le bon article juridique selon votre objectif exact",
    visualTitleEn: "Selecting the Right Legal Basis for Your Request",
    steps: {
      fr: [
        { badge: "Art. 15", title: "Savoir (Accès)", sub: "Copie des données détenues", tone: "neutral" },
        { badge: "Art. 16", title: "Corriger (Rectification)", sub: "Mettre à jour un champ faux", tone: "teal" },
        { badge: "Art. 17", title: "Supprimer (Effacement)", sub: "Retirer une donnée publiée", tone: "rose" },
        { badge: "Moteur", title: "Déréférencement", sub: "Retirer le lien de Google", tone: "emerald" },
      ],
      en: [
        { badge: "Art. 15", title: "Access Copy", sub: "Discover what is stored", tone: "neutral" },
        { badge: "Art. 16", title: "Rectification", sub: "Fix inaccurate records", tone: "teal" },
        { badge: "Art. 17", title: "Erasure", sub: "Delete published exposure", tone: "rose" },
        { badge: "Search", title: "Delisting", sub: "Remove Google result snippet", tone: "emerald" },
      ],
    },
    doFr: "Ciblez l'Art. 17 sur le site source pour supprimer la donnée à la racine, et le déréférencement côté moteur.",
    doEn: "Use Art. 17 on the source site for root removal, plus delisting for search engines.",
    dontFr: "Ne demandez pas seulement un déréférencement Google si le site source expose toujours votre profil.",
    dontEn: "Do not rely only on search delisting when the source page itself still exposes your data.",
    tableTitleFr: "Guide de sélection des articles RGPD & Loi 2004-63",
    tableTitleEn: "GDPR & Law 2004-63 Article Selector Guide",
    headersFr: ["Situation concrète", "Fondement recommandé", "Résultat attendu"],
    headersEn: ["Concrete Scenario", "Recommended Article", "Expected Outcome"],
    rows: [
      { fr: ["Annuaire public listant votre téléphone", "Effacement (Art. 17 / Loi 2004-63)", "Retrait de la fiche sur le site cible"], en: ["Directory publishing your phone", "Erasure (Art. 17 / Law 2004-63)", "Removal of the listing from target site"] },
      { fr: ["Ancien employeur/adresse inexact", "Rectification (Art. 16)", "Correction officielle de l'attribut"], en: ["Outdated employer or address", "Rectification (Art. 16)", "Accurate update of personal record"] },
      { fr: ["Prospection marketing non désirée", "Opposition (Art. 21)", "Arrêt des envois & traitements commerciaux"], en: ["Unsolicited marketing", "Objection (Art. 21)", "Cessation of promotional processing"] },
    ],
  },

  "lesson-reports-01": {
    visualKind: "flow",
    visualTitleFr: "Distinction essentielle : Demande amiable (Lettre) vs Saisine officielle (Signalement)",
    visualTitleEn: "Core Distinction: Controller Request (GDPR Letter) vs Official Report",
    steps: {
      fr: [
        { badge: "Lettre RGPD", title: "Interlocuteur : le DPO du site", sub: "Délai légal d'1 mois pour agir", tone: "teal" },
        { badge: "Transition", title: "Échec / Silence OU Urgence", sub: "J+31 ou atteinte grave immédiate", tone: "amber" },
        { badge: "Signalement", title: "INPDP / CNIL / TunCERT / Meta", sub: "Contacts vérifiés & force coercitive", tone: "rose" },
      ],
      en: [
        { badge: "GDPR Letter", title: "Target: Website DPO", sub: "1-month legal window to act", tone: "teal" },
        { badge: "Trigger", title: "Overdue OR Urgent Harm", sub: "Day 31+ or active severe abuse", tone: "amber" },
        { badge: "Report", title: "INPDP / CNIL / TunCERT / Meta", sub: "Verified directory & enforcement", tone: "rose" },
      ],
    },
    doFr: "Utilisez Lettres RGPD pour les demandes au site éditeur, et Signalements pour saisir autorités ou plateformes.",
    doEn: "Use GDPR Letters to petition the publisher directly, and Reports for authorities or platforms.",
    dontFr: "N'envoyez pas une lettre RGPD d'un mois face à un maître chanteur ou un faux profil usurpé.",
    dontEn: "Never wait on a 30-day GDPR letter when dealing with extortion or an active fake account.",
    tableTitleFr: "Comparaison directe : Lettre RGPD vs Signalement",
    tableTitleEn: "Direct Comparison: GDPR Letter vs Official Report",
    headersFr: ["Aspect", "Lettre RGPD", "Signalement"],
    headersEn: ["Dimension", "GDPR Letter", "Incident Report"],
    rows: [
      { fr: ["Cible", "Éditeur / DPO du site exposant les données", "Autorité publique ou équipe sécurité de plateforme"], en: ["Target", "Publisher / DPO of exposing website", "Public authority or platform safety team"] },
      { fr: ["Délai", "30 jours accordés au destinataire", "Action immédiate en cas d'atteinte grave"], en: ["Timing", "30-day statutory period granted", "Immediate escalation on severe harm"] },
    ],
  },

  "lesson-reports-02": {
    visualKind: "flow",
    visualTitleFr: "Routage des 6 cas de signalement selon le degré d'urgence",
    visualTitleEn: "Routing the 6 Reporting Workflows by Urgency Level",
    steps: {
      fr: [
        { badge: "Urgence 1–4", title: "Usurpation / Intime / Harcèlement / Fuite", sub: "Signalement immédiat (0 jour d'attente)", tone: "rose" },
        { badge: "Urgence 5", title: "Campagne Fraude / Phishing", sub: "ANSI / TunCERT + hébergeur / Google SafeBrowsing", tone: "amber" },
        { badge: "Post-30j", title: "Escalade Lettre expirée", sub: "Dossier complet transmis à l'INPDP / CNIL", tone: "teal" },
      ],
      en: [
        { badge: "Urgent 1–4", title: "Impersonation / Intimate / Harassment / Breach", sub: "Immediate report (no 30-day wait)", tone: "rose" },
        { badge: "Urgent 5", title: "Active Phishing / Fraud", sub: "TunCERT / CERT + Platform / Google SafeBrowsing", tone: "amber" },
        { badge: "Day 31+", title: "Post-Letter Escalation", sub: "Unanswered request escalated to INPDP / CNIL", tone: "teal" },
      ],
    },
    doFr: "Sélectionnez la catégorie exacte du dossier dans Signalements pour router automatiquement vers l'annuaire vérifié.",
    doEn: "Choose the exact incident category in Reports to pre-select verified official recipients.",
    dontFr: "N'attendez jamais 30 jours en cas de contenu intime non consenti ou d'usurpation active.",
    dontEn: "Never wait 30 days in cases of non-consensual intimate images or active impersonation.",
    tableTitleFr: "Matrice des 6 cas et destinataires vérifiés",
    tableTitleEn: "The 6 Incident Categories & Verified Recipients",
    headersFr: ["Catégorie d'incident", "Délai requis", "Destinataire prioritaire"],
    headersEn: ["Incident Category", "Wait Window", "Primary Recipient"],
    rows: [
      { fr: ["Usurpation / Contenu intime / Harcèlement", "Immédiat (0j)", "Meta / Google Safety + Unité Cybercriminalité"], en: ["Impersonation / Intimate / Harassment", "Immediate (0d)", "Platform Safety + Cybercrime Unit"] },
      { fr: ["Fraude OTP / Phishing / Fuite", "Immédiat (0j)", "ANSI / TunCERT + INPDP"], en: ["OTP Fraud / Phishing / Breach", "Immediate (0d)", "ANSI / TunCERT + INPDP"] },
      { fr: ["Lettre RGPD sans réponse", "Après 30 jours", "INPDP (Tunisie) ou CNIL (UE)"], en: ["Unanswered GDPR Letter", "After 30 days", "INPDP (Tunisia) or CNIL (EU)"] },
    ],
  },

  "lesson-min-01": {
    visualKind: "form_xray",
    visualTitleFr: "Principe de minimisation (Art. 5) : formulaire proportionné vs sur-collecte",
    visualTitleEn: "Data Minimization (Art. 5): Proportionate Form vs Over-Collection",
    doFr: "Laissez vides les champs facultatifs superflus et refusez les formulaires exigeant CIN ou carte hors contexte.",
    doEn: "Leave unnecessary optional fields blank and abort forms demanding ID/card data without reason.",
    dontFr: "Ne transmettez jamais CIN, PIN ou téléphone pour une simple inscription newsletter ou contact.",
    dontEn: "Never submit National ID, PIN, or card details simply to contact support or join a newsletter.",
    tableTitleFr: "Proportionnalité des champs selon l'usage réel du formulaire",
    tableTitleEn: "Field Proportionality by Real Form Purpose",
    headersFr: ["Type de formulaire", "Champs légitimes", "Champs excessifs / suspects"],
    headersEn: ["Form Type", "Legitimate Fields", "Excessive / Red-Flag Fields"],
    rows: [
      { fr: ["Contact", "Nom, Email, Message", "CIN, CVV, Mot de passe e-mail"], en: ["Contact", "Name, Email, Message", "National ID, CVV, Email Password"] },
      { fr: ["Newsletter", "Email uniquement", "Téléphone, Adresse, Date de naissance"], en: ["Newsletter", "Email only", "Phone, Physical Address, Date of Birth"] },
      { fr: ["Vérification douteuse", "Ne jamais cumuler", "Carte + CVV + Code PIN + CIN + OTP ensemble"], en: ["Suspicious form", "Never combined", "Card + CVV + PIN + National ID + OTP together"] },
    ],
  },

  "lesson-min-02": {
    visualKind: "flow",
    visualTitleFr: "Signaux rouges cachés et scripts pièges dans les formulaires malveillants",
    visualTitleEn: "Hidden Red Flags & Malicious Script Behaviors Inside Web Forms",
    steps: {
      fr: [
        { badge: "Cachés", title: "Champs victim_id / autocomplete=off", sub: "Pistent ou bloquent la protection navigateur", tone: "amber" },
        { badge: "Transport", title: "action='http://' ou lien masqué", sub: "Envoi non chiffré ou domaine sosie", tone: "rose" },
        { badge: "Scripts JS", title: "onpaste / clic droit / rewrite", sub: "Modifie l'action du formulaire au clic d'envoi", tone: "rose" },
      ],
      en: [
        { badge: "Hidden", title: "victim_id / autocomplete=off", sub: "Track targets or bypass browser warnings", tone: "amber" },
        { badge: "Transport", title: "http:// action or link mismatch", sub: "Unencrypted submit to lookalike host", tone: "rose" },
        { badge: "Script", title: "Paste/Right-click block & JS rewrite", sub: "Rewrites form.action at submit time", tone: "rose" },
      ],
    },
    doFr: "Passez le code HTML ou la capture dans l'Inspecteur de Fraude (onglet Formulaire) avant de remplir.",
    doEn: "Scan suspicious form HTML or screenshots in the Fraud Inspector (Form tab) before submitting.",
    dontFr: "Ne saisissez rien sur une page qui bloque le copier-coller ou soumet vers `http://`.",
    dontEn: "Never enter credentials on forms that disable pasting or submit over unencrypted `http://`.",
    tableTitleFr: "Dark patterns RGPD (Art. 7) & signaux frauduleux techniques",
    tableTitleEn: "GDPR Dark Patterns (Art. 7) & Technical Red Flags",
    headersFr: ["Piège détecté", "Effet caché", "Gravité"],
    headersEn: ["Detected Trap", "Hidden Effect", "Severity"],
    rows: [
      { fr: ["Case marketing pré-cochée", "Consentement passif illégal", "Élevée (Art. 7 RGPD)"], en: ["Pre-checked marketing box", "Invalid passive consent", "High (GDPR Art. 7)"] },
      { fr: ["Réécriture `form.action` JS", "Exfiltre les saisies vers un serveur tiers au moment de valider", "Critique"], en: ["Submit-time `form.action` rewrite", "Exfiltrates input data to attacker host on submit", "Critical"] },
    ],
  },

  "lesson-min-03": {
    visualKind: "flow",
    visualTitleFr: "Cloisonnement par alias e-mail unique par service",
    visualTitleEn: "Identity Compartmentalization via Per-Service Email Aliases",
    steps: {
      fr: [
        { badge: "Banque", title: "nom+banque@domaine", sub: "Strictement réservé à la banque", tone: "emerald" },
        { badge: "Boutique", title: "nom+boutique@domaine", sub: "Isole le e-commerce", tone: "teal" },
        { badge: "Traçabilité", title: "Spam reçu sur +boutique ?", sub: "Vous identifiez la fuite et coupez l'alias", tone: "amber" },
      ],
      en: [
        { badge: "Banking", title: "user+bank@domain", sub: "Strictly isolated for banking", tone: "emerald" },
        { badge: "Shopping", title: "user+shop@domain", sub: "Isolates e-commerce exposure", tone: "teal" },
        { badge: "Traceable", title: "Spam hits +shop?", sub: "Pinpoint the exact leaker and disable the alias", tone: "amber" },
      ],
    },
    doFr: "Créez un alias dédié pour les newsletters ou inscriptions ponctuelles afin de tracer toute revente.",
    doEn: "Use a dedicated alias for newsletters and one-off signups to trace third-party leaks.",
    dontFr: "Ne donnez pas votre adresse e-mail principale de banque/travail à tous les formulaires marketing.",
    dontEn: "Avoid giving your primary banking/work email address to marketing or promotional forms.",
    tableTitleFr: "Types d'alias et niveau de cloisonnement",
    tableTitleEn: "Alias Strategies & Isolation Level",
    headersFr: ["Type d'alias", "Exemple", "Protection offerte"],
    headersEn: ["Alias Pattern", "Example", "Protection Level"],
    rows: [
      { fr: ["Sous-adressage (`+tag`)", "`prenom+promo@mail.com`", "Trace immédiatement la source du spam"], en: ["Plus-addressing (`+tag`)", "`name+shop@mail.com`", "Identifies who leaked or sold your email"] },
      { fr: ["Relais jetable", "`xyz92@relay.privacy`", "Masque totalement l'adresse réelle + révocation en 1 clic"], en: ["Masked Relay", "`xyz92@relay.privacy`", "Hides real inbox completely + 1-click kill switch"] },
    ],
  },

  "lesson-osint-01": {
    visualKind: "flow",
    visualTitleFr: "Chaîne OSINT : comment 3 indices publics créent un spear phishing crédible",
    visualTitleEn: "OSINT Attack Chain: How 3 Public Clues Power Convincing Spear Phishing",
    steps: {
      fr: [
        { badge: "Public", title: "Nom + Ville + Employeur", sub: "Indexés sur annuaires & réseaux", tone: "amber" },
        { badge: "Corrélation", title: "Croisement fuite ancienne", sub: "Ancien mot de passe ou téléphone lié", tone: "rose" },
        { badge: "Coupure", title: "Audit Self-Search", sub: "Identifier puis réduire les attributs exposés", tone: "emerald" },
      ],
      en: [
        { badge: "Public", title: "Name + City + Employer", sub: "Indexed in directories & social profiles", tone: "amber" },
        { badge: "Correlation", title: "Linked Older Breach", sub: "Adds leaked phone or legacy password", tone: "rose" },
        { badge: "Mitigation", title: "Self-Search Audit", sub: "Locate and minimize exposed attributes", tone: "emerald" },
      ],
    },
    doFr: "Lancez régulièrement un Self-Search avec vos propres identifiants pour repérer les recoupements publics.",
    doEn: "Run periodic Self-Search checks on your own verified identifiers to spot public correlations.",
    dontFr: "Ne laissez pas numéro personnel, adresse exacte et employeur publics simultanément sans nécessité.",
    dontEn: "Avoid keeping personal phone, home city, and employer publicly indexed together unnecessarily.",
    tableTitleFr: "Ce qu'un attaquant exploite vs comment le contrer",
    tableTitleEn: "What Attackers Exploit vs How to Counter It",
    headersFr: ["Attribut OSINT exposé", "Usage par l'attaquant", "Mesure PrivacyGuard"],
    headersEn: ["Exposed OSINT Attribute", "Attacker Exploit", "PrivacyGuard Action"],
    rows: [
      { fr: ["Employeur / Université", "Faux e-mail RH ou bourse ciblée", "Masquer sur profils + vérifier via canal interne"], en: ["Employer / University", "Tailored HR or campus phishing pretext", "Limit public profile visibility + verify internally"] },
      { fr: ["Téléphone / E-mail pro", "Smishing personnalisé et usurpation", "Lettre RGPD Art. 17 sur les annuaires publics"], en: ["Phone / Email", "Targeted smishing & impersonation", "GDPR Art. 17 erasure request on directories"] },
    ],
  },

  "lesson-osint-02": {
    visualKind: "flow",
    visualTitleFr: "Méthode de priorisation : traiter d'abord les comptes dormants compromis",
    visualTitleEn: "Cleanup Priority Workflow: Target Breached Dormant Accounts First",
    steps: {
      fr: [
        { badge: "Priorité 1", title: "Compte ancien + fuite", sub: "Fermer le compte & changer tout secret similaire", tone: "rose" },
        { badge: "Priorité 2", title: "Page encore sur Google", sub: "Demander effacement (Art. 17) + déréférencement", tone: "amber" },
        { badge: "Priorité 3", title: "Comptes actifs", sub: "Passer au gestionnaire unique + MFA", tone: "emerald" },
      ],
      en: [
        { badge: "Priority 1", title: "Old Breached Account", sub: "Delete account & rotate any reused secrets", tone: "rose" },
        { badge: "Priority 2", title: "Still Indexed on Search", sub: "Request Art. 17 erasure + engine delisting", tone: "amber" },
        { badge: "Priority 3", title: "Active Accounts", sub: "Upgrade to unique vault passwords + MFA", tone: "emerald" },
      ],
    },
    doFr: "Utilisez l'inventaire des résultats Self-Search pour clôturer en priorité les comptes issus de fuites connues.",
    doEn: "Use your Self-Search inventory to close old accounts linked to known data breaches first.",
    dontFr: "Ne vous contentez pas de supprimer une app de votre téléphone : le compte serveur reste actif.",
    dontEn: "Simply uninstalling a mobile app does not delete your server account or exposed data.",
    tableTitleFr: "Matrice de tri pour nettoyer vos comptes exposés",
    tableTitleEn: "Account Cleanup Triage Matrix",
    headersFr: ["État du compte", "Risque résiduel", "Décision optimale"],
    headersEn: ["Account State", "Residual Risk", "Best Action"],
    rows: [
      { fr: ["Inutilisé + présent dans une brèche", "Critique (credential stuffing)", "Clôture définitive + demande d'effacement"], en: ["Unused + in known breach", "Critical (credential stuffing)", "Permanent account deletion + erasure letter"] },
      { fr: ["Actif sans MFA", "Élevé", "Activer TOTP/Passkey et mot de passe unique"], en: ["Active without MFA", "High", "Enable TOTP/Passkey and unique password"] },
    ],
  },

  "lesson-osint-03": {
    visualKind: "flow",
    visualTitleFr: "Principe P1 (Self-Search Only) : contrôle d'identité anti-abus",
    visualTitleEn: "Principle P1 (Self-Search Only): Anti-Abuse Ownership Control",
    steps: {
      fr: [
        { badge: "1 · Compte", title: "Session authentifiée", sub: "Seul votre profil connecté fait la recherche", tone: "teal" },
        { badge: "2 · Garde", title: "Vérification de propriété", sub: "Bloque la recherche sur autrui / doxxing", tone: "emerald" },
        { badge: "3 · Audit", title: "Journal d'audit chiffré", sub: "Rétention limitée et suppression à la demande", tone: "neutral" },
      ],
      en: [
        { badge: "1 · Auth", title: "Authenticated Account", sub: "Only your verified session initiates scans", tone: "teal" },
        { badge: "2 · Guard", title: "Ownership Gate", sub: "Prevents third-party lookups & doxxing", tone: "emerald" },
        { badge: "3 · Audit", title: "Limited Retention", sub: "30-day expiry & on-demand deletion", tone: "neutral" },
      ],
    },
    doFr: "Limitez vos recherches d'exposition exclusivement à vos propres e-mails, noms et profils.",
    doEn: "Restrict exposure scans strictly to your own email addresses, names, and owned accounts.",
    dontFr: "N'utilisez jamais de technique OSINT pour pister des tiers sans autorisation explicite.",
    dontEn: "Never use OSINT discovery tools to investigate or monitor third parties without consent.",
    tableTitleFr: "Garde-fous éthiques & techniques (Anti-Doxxing)",
    tableTitleEn: "Ethical & Technical Anti-Doxxing Safeguards",
    headersFr: ["Mécanisme", "Objectif", "Bénéfice citoyen"],
    headersEn: ["Safeguard", "Purpose", "User Protection"],
    rows: [
      { fr: ["Self-Search vérifié", "Garantir que vous contrôlez l'identifiant scanné", "Empêche le détournement en outil d'espionnage"], en: ["Verified Self-Search", "Ensure ownership of scanned identifiers", "Prevents misuse as a stalking tool"] },
      { fr: ["Suppression à la demande", "Purger votre historique local/base", "Vous gardez le contrôle total du cycle de vie"], en: ["On-demand purge", "Delete scan records anytime", "Full lifecycle control over your results"] },
    ],
  },

  "lesson-dev-01": {
    visualKind: "flow",
    visualTitleFr: "Hygiène appareil : verrouillage système, chiffrement disque & correctifs",
    visualTitleEn: "Device Hygiene Stack: Lock Screen, Full-Disk Encryption & Patching",
    steps: {
      fr: [
        { badge: "Couche 1", title: "Code PIN / biométrie", sub: "Verrouillage automatique court (< 2 min)", tone: "neutral" },
        { badge: "Couche 2", title: "Chiffrement disque", sub: "BitLocker / FileVault / Android-iOS", tone: "teal" },
        { badge: "Couche 3", title: "Mises à jour auto", sub: "Ferme les failles zero-day connues", tone: "emerald" },
      ],
      en: [
        { badge: "Layer 1", title: "Strong Screen Lock", sub: "Short auto-lock timeout (< 2 min)", tone: "neutral" },
        { badge: "Layer 2", title: "Full-Disk Encryption", sub: "BitLocker / FileVault / Mobile encryption", tone: "teal" },
        { badge: "Layer 3", title: "Auto Security Updates", sub: "Patches known vulnerabilities promptly", tone: "emerald" },
      ],
    },
    doFr: "Activez le chiffrement complet du disque et les mises à jour de sécurité automatiques sur PC et smartphone.",
    doEn: "Enable full-disk encryption and automatic OS/browser security updates on laptop and phone.",
    dontFr: "Ne retardez pas indéfiniment les mises à jour critiques de navigateur ou d'OS.",
    dontEn: "Do not postpone critical browser and OS security patches.",
    tableTitleFr: "Contrôle rapide de sécurité de votre poste",
    tableTitleEn: "Quick Device Security Verification Checklist",
    headersFr: ["Paramètre", "Pourquoi c'est critique", "Où vérifier"],
    headersEn: ["Setting", "Why It Matters", "Where to Check"],
    rows: [
      { fr: ["Chiffrement disque", "Empêche la lecture du disque si l'appareil est volé", "BitLocker (Windows) / FileVault (macOS)"], en: ["Disk Encryption", "Protects offline storage if device is stolen", "BitLocker (Windows) / FileVault (macOS)"] },
      { fr: ["Correctifs OS/Navigateur", "Bloque les exploits à distance sur pages piégées", "Windows Update / Réglages système"], en: ["OS & Browser Patches", "Blocks remote exploits from malicious web pages", "OS Settings / Browser About page"] },
    ],
  },

  "lesson-dev-02": {
    visualKind: "flow",
    visualTitleFr: "Moindre privilège navigateur : structure DOM analysée, valeurs saisies ignorées",
    visualTitleEn: "Least-Privilege Browser Extension Design: Structure Only, Zero Input Values",
    steps: {
      fr: [
        { badge: "Autorisé", title: "Labels, `name`, `action`", sub: "Structure HTML uniquement (permission `activeTab`)", tone: "emerald" },
        { badge: "Interdit", title: "`input.value` / frappes", sub: "Jamais lu, jamais stocké ni envoyé au LLM", tone: "rose" },
      ],
      en: [
        { badge: "Allowed", title: "Labels, `name`, `action`", sub: "Structural metadata via scoped `activeTab`", tone: "emerald" },
        { badge: "Blocked", title: "`input.value` / Keystrokes", sub: "Never read, never persisted or sent to AI", tone: "rose" },
      ],
    },
    doFr: "Accordez aux extensions la permission minimale (`activeTab`) et refusez la lecture permanente de tous les sites.",
    doEn: "Use extensions with minimal `activeTab` scope rather than always-on access to every website.",
    dontFr: "N'installez jamais d'extension obscure demandant l'accès complet à votre historique et vos saisies.",
    dontEn: "Never install unverified browser extensions requesting blanket permission to read all page data.",
    tableTitleFr: "Modèle de permissions : Extension sûre vs Extension intrusive",
    tableTitleEn: "Extension Permissions: Privacy-Safe vs Over-Privileged",
    headersFr: ["Permission Manifest V3", "Usage légitime", "Risque si excessive"],
    headersEn: ["Manifest V3 Scope", "Legitimate Use", "Risk if Over-Granted"],
    rows: [
      { fr: ["`activeTab` (au clic)", "Inspecter uniquement l'onglet voulu à la demande", "Faible (aucun accès en arrière-plan)"], en: ["`activeTab` (on click)", "Inspect only the current tab when clicked", "Low (no background spying)"] },
      { fr: ["`<all_urls>` permanent", "Uniquement bloqueur réseau justifié", "Peut capter mots de passe & sessions bancaires"], en: ["Always-on `<all_urls>`", "Only essential network blockers", "Can capture passwords & banking tokens"] },
    ],
  },

  "lesson-dev-03": {
    visualKind: "flow",
    visualTitleFr: "Protection réseau : sécuriser Wi-Fi public, HTTPS strict et DNS chiffré (DoH)",
    visualTitleEn: "Network Layer Security: Public Wi-Fi, Strict HTTPS & Encrypted DNS (DoH)",
    steps: {
      fr: [
        { badge: "Risque", title: "Wi-Fi ouvert sans tunnel", sub: "Écoute DNS & portails captifs piégés", tone: "rose" },
        { badge: "DNS", title: "DNS sur HTTPS (DoH)", sub: "Empêche le pistage/manipulation des résolutions DNS", tone: "teal" },
        { badge: "Transport", title: "HTTPS strict + VPN fiable", sub: "Chiffrement bout-en-bout jusqu'au service", tone: "emerald" },
      ],
      en: [
        { badge: "Risk", title: "Open Wi-Fi Without Tunnel", sub: "DNS snooping & rogue captive portals", tone: "rose" },
        { badge: "DNS", title: "DNS over HTTPS (DoH)", sub: "Encrypts domain lookups against tampering", tone: "teal" },
        { badge: "Transport", title: "HTTPS-Only + Trusted VPN", sub: "End-to-end encrypted traffic", tone: "emerald" },
      ],
    },
    doFr: "Activez « HTTPS uniquement » et le DNS sur HTTPS (DoH) dans votre navigateur, et privilégiez la 4G/VPN pour la banque.",
    doEn: "Enable HTTPS-Only Mode & DNS-over-HTTPS in browser settings; use cellular data or a trusted VPN for banking.",
    dontFr: "N'effectuez jamais de virement ou modification critique sur un Wi-Fi public gratuit sans chiffrement.",
    dontEn: "Avoid banking transfers or critical logins on untrusted cafe/airport Wi-Fi without VPN.",
    tableTitleFr: "Couches de protection réseau à activer",
    tableTitleEn: "Network Security Controls to Enable",
    headersFr: ["Protection", "Ce qu'elle protège", "Ce qu'elle ne protège pas seule"],
    headersEn: ["Control", "What It Protects", "What It Does Not Prevent Alone"],
    rows: [
      { fr: ["HTTPS strict", "Contenu échangé entre navigateur et site légitime", "Un faux site phishing qui a lui aussi un cadenas SSL"], en: ["Strict HTTPS", "Traffic between browser and server", "Phishing websites that also hold an SSL certificate"] },
      { fr: ["DoH (DNS chiffré)", "Les requêtes de noms de domaine sur réseau local", "Le suivi applicatif après connexion"], en: ["DoH (Encrypted DNS)", "Domain name lookups on local Wi-Fi", "In-app tracking once logged in"] },
    ],
  },

  "lesson-soc-01": {
    visualKind: "flow",
    visualTitleFr: "Durcissement des réseaux sociaux : couper l'indexation et les graphes publics",
    visualTitleEn: "Social Profile Hardening: Disable Indexing & Hide Friend Graphs",
    steps: {
      fr: [
        { badge: "Réglage 1", title: "Couper indexation moteurs", sub: "Profil invisible sur Google / Bing", tone: "teal" },
        { badge: "Réglage 2", title: "Masquer liste d'amis", sub: "Protège vos proches de l'usurpation", tone: "emerald" },
        { badge: "Réglage 3", title: "Audit publications anciennes", sub: "Passer en visibilité Amis uniquement", tone: "neutral" },
      ],
      en: [
        { badge: "Setting 1", title: "Disable Search Indexing", sub: "Hide profile from public Google results", tone: "teal" },
        { badge: "Setting 2", title: "Hide Contacts / Friends", sub: "Prevents scammers from targeting family", tone: "emerald" },
        { badge: "Setting 3", title: "Restrict Past Posts", sub: "Limit audience to Friends/Connections", tone: "neutral" },
      ],
    },
    doFr: "Masquez votre liste d'amis, votre numéro/email et désactivez le référencement externe dans vos réglages sociaux.",
    doEn: "Set friend lists, phone/email lookups, and external search engine indexing to Private/Off.",
    dontFr: "Ne laissez pas votre liste de contacts ouverte : c'est la première cible des faux comptes clone.",
    dontEn: "Do not leave friend lists public; cloned scam accounts target your contacts immediately.",
    tableTitleFr: "Réglages critiques par réseau social",
    tableTitleEn: "Critical Social Privacy Settings",
    headersFr: ["Paramètre", "Valeur par défaut risquée", "Réglage recommandé"],
    headersEn: ["Setting", "Risky Default", "Recommended Setting"],
    rows: [
      { fr: ["Qui peut voir vos amis ?", "Public", "Moi uniquement / Amis proches"], en: ["Who can see friend list?", "Public", "Only Me"] },
      { fr: ["Recherche par e-mail / téléphone", "Tout le monde", "Personne / Amis uniquement"], en: ["Lookup via email/phone", "Everyone", "Only Me / Friends"] },
    ],
  },

  "lesson-soc-02": {
    visualKind: "flow",
    visualTitleFr: "Chaîne de preuve : préserver avant de bloquer en cas d'usurpation ou harcèlement",
    visualTitleEn: "Chain of Evidence: Capture Proof Before Blocking Harassment or Impersonation",
    steps: {
      fr: [
        { badge: "1 · Capturer", title: "URL exacte & captures", sub: "Conserver messages, profil & date", tone: "amber" },
        { badge: "2 · Signaler", title: "Plateforme & Autorités", sub: "Via Signalements (Meta/Google/INPDP/Cyber)", tone: "rose" },
        { badge: "3 · Bloquer", title: "Verrouiller après preuve", sub: "Couper le contact une fois le dossier sauvegardé", tone: "emerald" },
      ],
      en: [
        { badge: "1 · Capture", title: "Exact URL & Screenshots", sub: "Preserve profile link, messages & timestamp", tone: "amber" },
        { badge: "2 · Report", title: "Platform & Authorities", sub: "Submit via Reports (Meta/Google/INPDP/Cyber)", tone: "rose" },
        { badge: "3 · Block", title: "Block After Preserving", sub: "Lock down account once evidence is archived", tone: "emerald" },
      ],
    },
    doFr: "Notez l'URL exacte du faux profil et faites des captures complètes AVANT de bloquer l'auteur.",
    doEn: "Save the exact profile URL, message timestamps, and screenshots BEFORE hitting block.",
    dontFr: "Ne négociez jamais et ne versez aucune somme face à un chantage : cela aggrave les relances.",
    dontEn: "Never negotiate with or pay an extortionist; paying almost always triggers repeated demands.",
    tableTitleFr: "Bons réflexes juridiques & techniques face à l'usurpation",
    tableTitleEn: "Evidence & Action Guide for Impersonation",
    headersFr: ["Action", "Pourquoi avant blocage ?", "Où transmettre ?"],
    headersEn: ["Action", "Why Before Blocking?", "Where to File?"],
    rows: [
      { fr: ["Copier l'URL du profil clone", "Après blocage vous n'y avez parfois plus accès", "Portail Usurpation Meta / LinkedIn + Police/INPDP"], en: ["Save clone profile URL", "Blocking can hide the profile URL from your view", "Meta / LinkedIn Safety Form + Cybercrime Unit"] },
      { fr: ["Prévenir ses proches", "Évite qu'ils ne répondent au faux compte", "Canal secondaire (appel / SMS vérifié)"], en: ["Warn close contacts", "Stops friends from falling for impersonator scams", "Verified phone/SMS channel"] },
    ],
  },

  "lesson-soc-03": {
    visualKind: "flow",
    visualTitleFr: "Audit de portabilité RGPD : inspecter son archive ZIP & couper les accès OAuth",
    visualTitleEn: "GDPR Portability Audit: Inspect Export Archives & Revoke OAuth Apps",
    steps: {
      fr: [
        { badge: "1 · Export", title: "Archive ZIP (Art. 20)", sub: "Télécharger vos données Google / Meta", tone: "teal" },
        { badge: "2 · Audit", title: "Inspecter historiques", sub: "Localisation, pubs, anciens appareils", tone: "neutral" },
        { badge: "3 · Révocation", title: "Couper OAuth inutiles", sub: "Supprimer les applis tierces oubliées", tone: "emerald" },
      ],
      en: [
        { badge: "1 · Export", title: "ZIP Archive (Art. 20)", sub: "Download data archive from Google / Meta", tone: "teal" },
        { badge: "2 · Audit", title: "Inspect Logs & Interests", sub: "Review location, ad profile, active sessions", tone: "neutral" },
        { badge: "3 · Revoke", title: "Cut Stale OAuth Tokens", sub: "Remove unused connected third-party apps", tone: "emerald" },
      ],
    },
    doFr: "Passez en revue les « Applications connectées » (Google/Meta) tous les 6 mois et révoquez celles inutilisées.",
    doEn: "Review connected third-party OAuth apps on Google/Meta every 6 months and revoke unused access.",
    dontFr: "N'utilisez pas « Se connecter avec Google/Facebook » sur des quiz ou sites douteux sans réfléchir.",
    dontEn: "Avoid blindly clicking 'Sign in with Google/Facebook' on untrusted quiz or promotional sites.",
    tableTitleFr: "Points de contrôle dans votre archive & sécurité compte",
    tableTitleEn: "Key Audit Points in Export Archives & Account Security",
    headersFr: ["Zone d'audit", "Ce qu'on découvre", "Correctif immédiat"],
    headersEn: ["Audit Area", "What It Reveals", "Immediate Fix"],
    rows: [
      { fr: ["Applis tierces OAuth", "Jeux ou anciens services accédant encore à vos mails/profil", "Révoquer immédiatement l'autorisation"], en: ["Connected OAuth apps", "Forgotten apps still retaining inbox/profile scopes", "Revoke access token immediately"] },
      { fr: ["Appareils & Sessions", "Connexions anciennes ou lieux inhabituels", "Déconnecter toutes les sessions + changer mot de passe"], en: ["Devices & Sessions", "Unknown sessions or outdated phones", "Sign out all sessions + rotate password"] },
    ],
  },
};

export function LessonPedagogy({
  lessonId,
  locale,
}: {
  lessonId: string;
  locale: string;
}) {
  const en = locale.startsWith("en");
  const cfg = PEDAGOGY_BY_LESSON[lessonId] || PEDAGOGY_BY_LESSON["lesson-passwords-01"];

  return (
    <div className="space-y-5">
      {/* 1. BESPOKE VISUAL DIAGRAM FOR THIS SPECIFIC LESSON */}
      <div className="rounded-2xl border-2 border-slate-200 dark:border-slate-700 bg-slate-50/80 dark:bg-slate-900/70 p-4 sm:p-5 space-y-3">
        <div className="text-xs font-extrabold uppercase tracking-wider text-[#0f766e] dark:text-teal-400">
          {en ? cfg.visualTitleEn : cfg.visualTitleFr}
        </div>

        {cfg.visualKind === "flow" && cfg.steps && (
          <div className={`grid gap-2.5 items-stretch text-xs ${(en ? cfg.steps.en : cfg.steps.fr).length >= 4 ? "sm:grid-cols-4" : "sm:grid-cols-3"}`}>
            {(en ? cfg.steps.en : cfg.steps.fr).map((st) => (
              <div
                key={st.badge + st.title}
                className={`p-3.5 rounded-xl border space-y-1 flex flex-col justify-between ${STEP_TONES[st.tone || "neutral"]}`}
              >
                <div className="text-[10px] font-extrabold uppercase tracking-wider opacity-80">{st.badge}</div>
                <div className="font-bold text-sm leading-snug">{st.title}</div>
                <div className="text-[11px] opacity-90 leading-relaxed">{st.sub}</div>
              </div>
            ))}
          </div>
        )}

        {cfg.visualKind === "bars" && cfg.bars && (
          <div className="space-y-2.5 text-xs">
            {cfg.bars.map((row) => (
              <div key={row.labelEn} className="space-y-1">
                <div className="flex items-center justify-between font-semibold text-slate-800 dark:text-slate-200">
                  <span>{en ? row.labelEn : row.labelFr}</span>
                  <span className="text-[11px] opacity-80">{en ? row.tagEn : row.tagFr}</span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <div className={`h-full rounded-full ${row.color}`} style={{ width: `${row.pct}%` }} />
                </div>
              </div>
            ))}
          </div>
        )}

        {cfg.visualKind === "phishing_xray" && (
          <div className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200 dark:border-slate-800">
              <div className="space-y-0.5">
                <div className="font-mono text-slate-800 dark:text-slate-100">
                  <strong>From:</strong> &quot;Support Sécurité&quot;{" "}
                  <span className="px-1.5 py-0.5 rounded bg-rose-100 dark:bg-rose-950 text-rose-800 dark:text-rose-200 font-bold">
                    &lt;alerte@support-client-info.top&gt;
                  </span>
                </div>
                <div className="font-mono text-slate-600 dark:text-slate-300">
                  <strong>Reply-To:</strong>{" "}
                  <span className="px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-950 text-amber-900 dark:text-amber-200 font-semibold">
                    recup@external-mail.xyz
                  </span>
                </div>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <span className="px-2 py-0.5 rounded-full bg-rose-600 text-white font-bold text-[10px]">SPF: FAIL</span>
                <span className="px-2 py-0.5 rounded-full bg-rose-600 text-white font-bold text-[10px]">DMARC: FAIL</span>
              </div>
            </div>
            <div className="p-3 rounded-lg bg-rose-50/60 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 space-y-2">
              <div className="font-bold text-rose-900 dark:text-rose-200 flex items-center gap-1.5">
                <MailWarning className="w-4 h-4 shrink-0" />
                {en
                  ? "Subject: URGENT — Account suspended within 24h! Confirm OTP code"
                  : "Objet : URGENT — Compte suspendu sous 24h ! Confirmez votre code OTP"}
              </div>
              <div className="text-slate-700 dark:text-slate-300 flex flex-wrap items-center gap-2">
                <span>{en ? "Displayed link:" : "Lien affiché :"}</span>
                <code className="px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">https://www.biat.com.tn</code>
                <ArrowRight className="w-3.5 h-3.5 text-rose-600" />
                <span>{en ? "Real target:" : "Cible réelle :"}</span>
                <code className="px-1.5 py-0.5 rounded bg-rose-200 dark:bg-rose-900 text-rose-950 dark:text-rose-100 font-bold">
                  hxxp://b1at-verif[.]xyz/otp
                </code>
              </div>
            </div>
          </div>
        )}

        {cfg.visualKind === "form_xray" && (
          <div className="grid md:grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl border-2 border-emerald-400 dark:border-emerald-700 bg-white dark:bg-slate-950 p-3.5 space-y-2">
              <div className="font-bold text-emerald-700 dark:text-emerald-400 flex items-center gap-1.5">
                <ShieldCheck className="w-4 h-4" />
                {en ? "Clean Contact Form (Score 0)" : "Formulaire sain (Score 0)"}
              </div>
              <div className="font-mono text-[11px] text-slate-600 dark:text-slate-300">action=&quot;https://brand.com/contact&quot;</div>
              <div className="space-y-1 text-slate-700 dark:text-slate-300">
                <div>• Name / Email / Message</div>
                <div>• {en ? "Visible Privacy Policy link" : "Politique de confidentialité visible"}</div>
              </div>
            </div>
            <div className="rounded-xl border-2 border-rose-400 dark:border-rose-700 bg-white dark:bg-slate-950 p-3.5 space-y-2">
              <div className="font-bold text-rose-700 dark:text-rose-400 flex items-center gap-1.5">
                <FileCode2 className="w-4 h-4" />
                {en ? "Over-Collection / Phishing Form" : "Collecte abusive / Piège"}
              </div>
              <div className="font-mono text-[11px] text-rose-700 dark:text-rose-300">action=&quot;http://lookalike.xyz&quot;</div>
              <div className="space-y-1 text-slate-700 dark:text-slate-300">
                <div>• Card + CVV + PIN + CIN</div>
                <div>• {en ? "Excessive required data" : "Champs obligatoires sans justification"}</div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* 2. LESSON-SPECIFIC DO vs DON'T */}
      <div className="grid sm:grid-cols-2 gap-3 text-xs">
        <div className="p-3.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 space-y-1">
          <div className="font-extrabold text-emerald-800 dark:text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" /> {en ? "Safe Reflex (Do)" : "Bon réflexe (À faire)"}
          </div>
          <p className="text-slate-700 dark:text-slate-200 leading-relaxed">{en ? cfg.doEn : cfg.doFr}</p>
        </div>
        <div className="p-3.5 rounded-xl bg-rose-50/70 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800 space-y-1">
          <div className="font-extrabold text-rose-800 dark:text-rose-300 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" /> {en ? "Common Trap (Avoid)" : "Piège courant (À éviter)"}
          </div>
          <p className="text-slate-700 dark:text-slate-200 leading-relaxed">{en ? cfg.dontEn : cfg.dontFr}</p>
        </div>
      </div>

      {/* 3. LESSON-SPECIFIC COMPARISON TABLE */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 overflow-hidden">
        <div className="px-4 py-2.5 bg-slate-100 dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 text-xs font-extrabold text-slate-800 dark:text-slate-100 flex items-center gap-2">
          <EyeOff className="w-3.5 h-3.5 text-[#0f766e] dark:text-teal-400" />
          {en ? cfg.tableTitleEn : cfg.tableTitleFr}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-start">
            <thead className="bg-slate-50 dark:bg-slate-900/60 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-slate-800">
              <tr>
                {(en ? cfg.headersEn : cfg.headersFr).map((h) => (
                  <th key={h} className="px-3.5 py-2 font-bold text-start">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {cfg.rows.map((row, idx) => (
                <tr key={idx} className="hover:bg-slate-50/70 dark:hover:bg-slate-900/40">
                  {(en ? row.en : row.fr).map((cell, cIdx) => (
                    <td
                      key={cIdx}
                      className={`px-3.5 py-2.5 leading-relaxed ${
                        cIdx === 0
                          ? "font-semibold text-slate-900 dark:text-slate-100"
                          : "text-slate-700 dark:text-slate-300"
                      }`}
                    >
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
