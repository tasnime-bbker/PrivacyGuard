"""English translations for all 24 Tutor lessons, themes, module guides, and quizzes."""
from __future__ import annotations

from typing import Any

THEMES_EN = [
    {"id": "passwords_mfa", "label": "Passwords & MFA"},
    {"id": "phishing_social_engineering", "label": "Phishing & Social Engineering"},
    {"id": "digital_rights_rgpd", "label": "Digital Rights (GDPR / Law 2004-63)"},
    {"id": "data_minimization", "label": "Data Minimization & Forms"},
    {"id": "digital_footprint", "label": "Digital Footprint & OSINT"},
    {"id": "device_hygiene", "label": "Device & Browser Hygiene"},
    {"id": "social_privacy", "label": "Social Media Privacy"},
]

MODULES_GUIDE_EN = [
    {"key": "self_check", "label": "Self-Search", "href": "/check", "description": "Detect public web exposures and password breaches."},
    {"key": "letters", "label": "GDPR Letters & Deadlines (30d)", "href": "/letters", "description": "GDPR Art. 15–21, Law 2004-63, 1-month deadline, and live page verification."},
    {"key": "reports", "label": "Reports & Escalation", "href": "/reports", "description": "6 incident paths, verified directory, and INPDP/CNIL escalation after 30 days."},
    {"key": "forms", "label": "Form Analyzer", "href": "/forms", "description": "Data minimization (Art. 5), dark patterns, and zero-value collection."},
    {"key": "simulation", "label": "Phishing Training Lab", "href": "/tutor?tab=training", "description": "Hands-on drills, debriefing, and anti-phishing reflexes."},
    {"key": "fraud", "label": "Fraud Inspector", "href": "/fraud", "description": "Suspicious fragment pinpointing, link defanging, and post-click emergency steps."},
    {"key": "legal", "label": "Legal Framework & DPIA", "href": "/tutor#legal-training", "description": "Processing register, DPIA, Decree-Law 2022-54, and governance."},
]

LESSONS_EN: dict[str, dict[str, Any]] = {
    "lesson-passwords-01": {
        "title": "Unique Passwords and Local Password Managers",
        "summary": "Why you should never reuse passwords across services and how to pick a password manager.",
        "content_md": "Password reuse enables credential stuffing attacks whenever any website suffers a breach. Use an encrypted password manager (Bitwarden, KeePassXC) protected by one long master passphrase.",
        "key_points": [
            "A unique password stops the domino effect after a data breach.",
            "Use an encrypted password manager (Bitwarden, KeePassXC).",
        ],
        "source_name": "ANSSI — Password & MFA Guidelines",
        "quiz": [
            ("Why avoid using the same password across multiple websites?", ["To memorize slower", "To prevent a single breach from compromising all your other accounts", "To sign in faster"], "A unique password stops credential reuse across banking and email accounts."),
            ("What concrete risk do you face when reusing a password on a forum and your bank?", ["None if the password is 8 characters", "Automated bots test leaked forum credentials against your bank (credential stuffing)", "The bank blocks the browser"], "Attackers automatically replay leaked logins from smaller websites on high-value accounts."),
            ("What makes a manager like Bitwarden or KeePassXC secure?", ["Passwords are stored in plain text in the cloud", "The vault is encrypted locally with your master passphrase", "It disables MFA"], "A password manager encrypts your vault using a key derived from your master password."),
        ],
    },
    "lesson-passwords-02": {
        "title": "k-Anonymity Breach Checks Without Exposing Your Secret",
        "summary": "Check if a password leaked using only the first 5 characters of its SHA-1 hash.",
        "content_md": "The k-anonymity protocol (Have I Been Pwned Range API) computes the SHA-1 hash locally in your browser and sends only the first 5 hex characters. Your real password never leaves your device.",
        "key_points": [
            "SHA-1 is computed locally; only the 5-character prefix leaves your browser.",
            "Zero plain-text exposure of your password.",
        ],
        "source_name": "HIBP / NIST SP 800-63B",
        "quiz": [
            ("How many characters of the SHA-1 hash leave your browser in k-anonymity mode?", ["All (40)", "Only the first 5 characters", "No hash is computed"], "Only the 5-character SHA-1 prefix is sent to the API."),
            ("What must a privacy-respecting service do before querying Have I Been Pwned?", ["Send your plain-text password over HTTPS", "Hash locally with SHA-1 and send only the first 5 characters", "Save your password in its database"], "k-anonymity guarantees your full secret never leaves your device."),
            ("If a k-anonymity check reveals a leaked password, what should you do?", ["Keep it if it has an uppercase letter", "Replace it immediately with a unique generated password", "Just add one digit at the end"], "Leaked passwords and simple variations are in attacker cracking dictionaries."),
        ],
    },
    "lesson-passwords-03": {
        "title": "TOTP MFA & Passkeys (FIDO2) vs SMS",
        "summary": "Why prefer an authenticator app or Passkey over SMS codes vulnerable to SIM swapping.",
        "content_md": "SMS verification is vulnerable to SIM swapping and interception. Use a TOTP app (Aegis, FreeOTP) or a domain-bound FIDO2 Passkey to defeat phishing.",
        "key_points": [
            "SMS codes are vulnerable to SIM swapping.",
            "Prefer TOTP apps or domain-bound FIDO2 Passkeys.",
        ],
        "source_name": "CNIL — Multi-Factor Authentication",
        "quiz": [
            ("Which MFA method resists phishing and SIM swapping best?", ["SMS code", "FIDO2 Passkey / hardware key", "Security question"], "Passkeys verify the domain cryptographically before signing."),
            ("How can an attacker sometimes intercept an SMS MFA code?", ["Via SIM swapping (fraudulent transfer of your phone number to another SIM)", "Because SMS uses SHA-256", "Because SMS expires too quickly"], "SIM swapping diverts your mobile number at the carrier level."),
            ("Why does a Passkey (FIDO2) also protect against a lookalike phishing site?", ["It cryptographically checks the exact domain name before signing", "It blocks all website images", "It changes your IP address"], "A Passkey bound to `poste.tn` refuses to sign on `p0ste-tn.xyz`."),
        ],
    },
    "lesson-phishing-01": {
        "title": "Spotting Artificial Urgency and Impersonation",
        "summary": "Identify the three psychological triggers behind a fraudulent message.",
        "content_md": "Phishing messages almost always combine false urgency ('within 24h'), impersonated authority (bank, postal service, tax agency), and a sensitive request (OTP code, payment). Always open the official app directly.",
        "key_points": [
            "Spot the 3 triggers: artificial urgency, fake authority, sensitive request.",
            "Always verify via the official app — never click the received link.",
        ],
        "source_name": "Cybermalveillance / ANSI",
        "quiz": [
            ("How should you react to a bank SMS asking for an OTP code?", ["Click quickly", "Contact your bank via its official app/channel without clicking", "Forward the code"], "Never click links or share OTP codes from unsolicited messages."),
            ("You receive an SMS 'Parcel blocked, pay 4.50 TND within 2h' with a short bit.ly link. What alerts you first?", ["The combination of extreme urgency + payment request via an unofficial link", "The use of French", "The small amount under 10 TND"], "Small fees and urgency are designed to lower your guard and steal card details."),
            ("How do you legitimately check an alert claiming to come from your bank?", ["Reply to the SMS with your customer ID", "Open the bank's official app yourself without clicking the link", "Click to check if the HTTPS padlock appears"], "An HTTPS padlock only means traffic is encrypted, not that the site is legitimate."),
        ],
    },
    "lesson-phishing-02": {
        "title": "Detecting Homoglyphs, Punycode, and Spoofed Reply-To",
        "summary": "Inspect suspicious domains and SPF/DKIM/DMARC headers in email files.",
        "content_md": "Attackers use lookalike domains (e.g., p0ste-tn.xyz instead of poste.tn) or Punycode (xn--). In emails, check whether Reply-To differs from From and if SPF/DMARC checks fail.",
        "key_points": [
            "Inspect lookalike domains (p0ste-tn) and Punycode (xn--).",
            "Compare From and Reply-To, and verify SPF/DKIM/DMARC.",
        ],
        "source_name": "RFC 7208 / DMARC.org",
        "quiz": [
            ("What does a Reply-To address differing from the official From domain indicate?", ["A valid signature", "Likely diversion of replies to an attacker-controlled inbox", "TLS encryption"], "Reply-To pointing to a third-party or free email is a classic impersonation clue."),
            ("What does a domain starting with 'xn--' in a suspicious link mean?", ["A certified government address", "Punycode encoding that can hide lookalike homoglyph characters", "An encrypted mail server"], "Punycode allows mimicking Latin characters using lookalike scripts."),
            ("In an .eml file, From is support@bank.tn but Reply-To points to recup@gmail.com. What can you infer?", ["A normal procedure", "Likely attempt to hijack replies to an external account", "Valid DKIM signature"], "Never trust messages diverting replies to unrelated webmail addresses."),
        ],
    },
    "lesson-phishing-03": {
        "title": "Reacting Within 5 Minutes After Clicking",
        "summary": "Emergency response plan if you clicked a phishing link or submitted credentials.",
        "content_md": "If you entered a password or banking code: change the password from a clean device, revoke all active sessions, notify your bank to block cards, and preserve the message (.eml or screenshot) for reporting.",
        "key_points": [
            "Change your password from a clean device.",
            "Revoke active sessions and preserve evidence for reporting.",
        ],
        "source_name": "CERT / ANSI Tunisia",
        "quiz": [
            ("What is the first step after typing your password on a fake website?", ["Clear browser history", "Change the password and revoke active sessions", "Ignore it"], "Immediately rotate the compromised password from a trusted device."),
            ("You just entered your email password on a phishing page. What else should you do?", ["Revoke active sessions and check hidden mail forwarding rules", "Wait 30 days", "Delete only the SMS"], "Attackers often create hidden forwarding rules to spy on future emails."),
            ("Why keep the .eml file or a screenshot before deleting the scam?", ["To report it accurately to authorities / TunCERT or the platform", "To speed up your computer", "No reason"], "Headers and URLs help defenders block malicious domains."),
        ],
    },
    "lesson-rgpd-01": {
        "title": "Tunisian Law 2004-63 & Role of INPDP",
        "summary": "Your fundamental personal data rights in Tunisia.",
        "content_md": "Organic Law No. 2004-63 (July 27, 2004) protects personal data in Tunisia. It guarantees rights of access, objection, and erasure under the supervision of INPDP.",
        "key_points": [
            "Tunisian Law 2004-63 guarantees access, objection, and erasure.",
            "INPDP is the competent data protection authority in Tunisia.",
        ],
        "source_name": "INPDP Tunisia",
        "quiz": [
            ("Which authority oversees personal data protection in Tunisia?", ["INPDP", "ARCEP", "WTO"], "INPDP is Tunisia's data protection supervisory authority."),
            ("Which law specifically governs personal data protection in Tunisia?", ["Organic Law No. 2004-63", "Traffic Code", "ISO 9001 only"], "Law No. 2004-63 establishes data privacy rights in Tunisia."),
            ("When can a citizen escalate a case to INPDP?", ["When an organization refuses or stays silent after an erasure/objection request", "Only to create an email account", "To buy a domain name"], "INPDP intervenes when controllers fail to honor your legal rights."),
        ],
    },
    "lesson-rgpd-02": {
        "title": "Exercising Erasure (Art. 17) & the 30-Day Legal Deadline",
        "summary": "Who receives your GDPR letter, when the 30-day clock starts, and how to verify removal.",
        "content_md": "A GDPR (Art. 17) or Law 2004-63 letter is addressed directly to the website controller or DPO. The statutory 30-day deadline (GDPR Art. 12.3) starts upon sending: this gives the recipient one month to act. Use the Recheck button to inspect whether your data is still visible on the page.",
        "key_points": [
            "The letter targets the controller / DPO of the website exposing your data.",
            "The 30-day countdown runs from sending to give the recipient legal time to comply.",
        ],
        "source_name": "CNIL — Right to Erasure & Deadlines",
        "quiz": [
            ("What does the 30-day deadline in GDPR Letters represent?", ["Time before you are allowed to write", "The statutory period granted to the recipient to process your request after sending", "Password expiration"], "Controllers legally have one month to respond after receiving your request."),
            ("From which moment does the 30-day legal countdown start?", ["When you send your request to the controller / DPO", "When the website was created", "Only after a phone call"], "Tracking begins as soon as the request is sent."),
            ("Why use the 'Recheck site' button after sending a request?", ["To open the target page and check whether your data is still published", "To spam a second email every hour", "To delete your browser"], "Live verification confirms whether the controller removed your information."),
        ],
    },
    "lesson-rgpd-03": {
        "title": "30-Day Expiry: Escalating from a GDPR Letter to INPDP / CNIL",
        "summary": "When a letter goes unanswered for 30 days, escalate to an authority report.",
        "content_md": "If the recipient neither replied nor removed your data after 30 days, your request expires and becomes eligible for escalation in Reports. Your draft compiles the original letter, target URL, sent date, and missed deadline so you can email or submit it on the official INPDP/CNIL portal.",
        "key_points": [
            "After 30 days without reply or refusal, the letter is eligible for escalation.",
            "Gather your initial request, target URL, and key dates to notify INPDP or CNIL.",
        ],
        "source_name": "CNIL / INPDP Complaints Guide",
        "quiz": [
            ("What must an escalation file contain after 30 days with no reply?", ["Only a bare link", "Dated facts, concerned URL, and proof of the unanswered prior request", "Your password"], "Authorities require proof of your unanswered prior request."),
            ("What should you do if 30 days pass without removal or reply?", ["Give up", "Use 'Escalate to authority' to file a report with INPDP or CNIL", "Resend the same letter endlessly without tracking"], "After 30 days, escalating empowers the authority to enforce your rights."),
            ("How do you submit the prepared report to INPDP?", ["PrivacyGuard submits automatically without review", "You copy, download .txt, email, or submit it via INPDP's official portal", "By postal mail only without text"], "You stay in final control via Copy, Download .txt, Email, or Official Portal."),
        ],
    },
    "lesson-rgpd-04": {
        "title": "Choosing the Right GDPR Article (15, 16, 17, 21) or Delisting",
        "summary": "Pick the exact legal basis matching your situation.",
        "content_md": "• Access (Art. 15): obtain a copy of data held about you.\n• Rectification (Art. 16): fix inaccurate or outdated info.\n• Erasure (Art. 17 / Law 2004-63): delete unlawfully published data.\n• Objection (Art. 21): stop processing or marketing.\n• Search Delisting: remove a link from search results.",
        "key_points": [
            "Art. 15: access copy; Art. 16: rectify; Art. 17: erase; Art. 21: object; Delisting: remove from search engines.",
            "Recheck the target URL to verify removal.",
        ],
        "source_name": "GDPR — Chapter III (Data Subject Rights)",
        "quiz": [
            ("Which article lets you demand erasure of your personal data from a public directory?", ["Article 17 (Erasure) / Law 2004-63", "Article 15 only", "None"], "Article 17 covers the right to erasure ('right to be forgotten')."),
            ("A directory lists an outdated wrong address for you. Which right fits first?", ["Right to Rectification (Art. 16) or Erasure (Art. 17)", "Copyright", "No remedy"], "Art. 16 corrects inaccurate personal records."),
            ("To remove a link from Google search results when the source site won't respond, choose:", ["Search engine delisting", "Access right only", "Password change"], "Delisting asks search engines to stop indexing the URL under your name."),
        ],
    },
    "lesson-reports-01": {
        "title": "GDPR Letter vs Official Report: Two Distinct Steps",
        "summary": "Understand who you address and why in Letters vs Reports.",
        "content_md": "A GDPR Letter asks the website or company directly to erase/rectify your data (30-day statutory deadline). A Report escalates to a verified third party — supervisory authority (INPDP, CNIL, TunCERT) or platform safety team (Meta, Google) — when no response arrives or an urgent violation occurs.",
        "key_points": [
            "GDPR Letter = direct request to the site controller (30-day window).",
            "Report = escalation to an authority or verified platform safety team.",
        ],
        "source_name": "INPDP & CNIL — Reporting & Escalation",
        "quiz": [
            ("What is the main difference between a GDPR Letter and an Official Report?", ["Same recipient", "The Letter targets the website controller (30d to act); the Report notifies an authority or verified platform", "Reports require zero evidence"], "Always contact the site first unless facing an urgent abuse/impersonation incident."),
            ("Who receives a GDPR Letter vs a Report?", ["Both always go to the same DPO", "The Letter goes to the website's DPO; the Report goes to a verified authority or platform", "Reports go only to your contacts"], "Step 1 targets the site owner; Step 2 notifies regulators or safety portals."),
            ("Why does Reports include a Verified Directory?", ["To provide verified official emails and portals (INPDP, CNIL, TunCERT, Meta, Google)", "To send ads", "To replace your browser"], "Verified contacts prevent sending sensitive reports to fake addresses."),
        ],
    },
    "lesson-reports-02": {
        "title": "Urgent Incident Reporting vs Post-30-Day Escalation",
        "summary": "Know when to report immediately without waiting 30 days.",
        "content_md": "1) Post-letter escalation (30d expired): INPDP/CNIL complaint referencing your unanswered letter.\n2) Impersonation: fake profile using your name/photo (Meta, Google, Cybercrime unit).\n3) Non-consensual intimate content: urgent immediate removal.\n4) Cyberbullying / doxxing: log URLs before blocking.\n5) Data breach / active fraud: TunCERT / Google.",
        "key_points": [
            "Immediate action (no 30d wait): impersonation, intimate content, harassment, breach, active fraud.",
            "Post-letter escalation: after 30 days without a satisfactory reply.",
        ],
        "source_name": "PrivacyGuard Reporting Guide",
        "quiz": [
            ("When should you report immediately without waiting 30 days?", ["Impersonation, non-consensual intimate content, harassment, or active fraud", "Never, always wait 30 days", "Only to change themes"], "Severe abuse and active scams require urgent intervention."),
            ("Which recipient fits a fake profile impersonating you on Facebook/Instagram?", ["Meta Safety (and Cybercrime unit if severe)", "Only your employer", "No one for 30 days"], "Platforms have dedicated impersonation takedown portals."),
            ("For non-consensual intimate content sharing, must you wait 30 days?", ["Yes always", "No — it is an urgent priority takedown case", "Only via simple GDPR letter"], "Immediate reporting ensures rapid removal."),
        ],
    },
    "lesson-min-01": {
        "title": "Data Minimization: Share Only What Is Necessary",
        "summary": "Assess field proportionality before submitting any online form.",
        "content_md": "Under GDPR Article 5, data collection must be adequate, relevant, and limited to what is necessary. A newsletter only requires an email address (or alias) — never your national ID or birth date.",
        "key_points": [
            "GDPR Art. 5: collection must be proportionate to the purpose.",
            "Refuse excessive fields (national ID, birth date for a newsletter).",
        ],
        "source_name": "CNIL — Data Minimization Principle",
        "quiz": [
            ("Does a shop asking for your national ID just for a newsletter respect data minimization?", ["Yes", "No, it is excessive", "Only over HTTP"], "National ID numbers are disproportionate for marketing emails."),
            ("To download a free PDF, a site demands your phone number and national ID. What do you conclude?", ["Normal and mandatory", "Excessive collection violating data minimization (Art. 5)", "Required to read PDFs"], "Only an email (or nothing) is needed to deliver a digital file."),
            ("How should you handle intrusive optional fields on a form?", ["Fill them out to be polite", "Leave them blank and enter only strictly required data", "Enter a friend's real phone number"], "Leaving optional fields blank minimizes your exposure."),
        ],
    },
    "lesson-min-02": {
        "title": "Spotting Dark Patterns in Web Forms",
        "summary": "Recognize pre-checked boxes, confirm-shaming, and forced consent.",
        "content_md": "Valid consent must be freely given, specific, informed, and unambiguous. Pre-ticked marketing boxes and guilt-tripping opt-out buttons are unlawful dark patterns.",
        "key_points": [
            "Consent must be free, specific, and affirmative.",
            "Watch out for pre-checked boxes and confirm-shaming.",
        ],
        "source_name": "CNIL — Deceptive Design Patterns",
        "quiz": [
            ("Is a pre-ticked marketing consent checkbox valid under GDPR?", ["Yes by default", "No — consent requires a clear affirmative action", "Yes on mobile"], "Pre-checked boxes never constitute valid consent."),
            ("A 'Receive partner offers' box is pre-checked and marked required. What is this?", ["Good UX practice", "A double dark pattern (pre-checked + forced consent)", "An HTTPS rule"], "Marketing opt-ins must remain optional and unchecked by default."),
            ("Which example illustrates confirm-shaming?", ["A neutral 'Decline' button", "A link saying 'No thanks, I prefer paying full price and losing benefits'", "An unchecked box"], "Confirm-shaming uses guilt or ridicule to steer your choice."),
        ],
    },
    "lesson-min-03": {
        "title": "Using Email Aliases to Compartmentalize Accounts",
        "summary": "Trace leaks and isolate accounts with service-specific aliases.",
        "content_md": "Email aliases (e.g., name+store@domain or relay aliases) let you pinpoint exactly which website leaked or sold your email and block targeted spam cleanly.",
        "key_points": [
            "A unique alias per service traces the origin of spam or breaches.",
            "Strengthens compartmentalization of your online identity.",
        ],
        "source_name": "EFF — Compartmentalization",
        "quiz": [
            ("What is the main benefit of a unique email alias per service?", ["Faster Wi-Fi", "Pinpointing leak sources and isolating accounts", "Replacing HTTPS"], "If an alias starts receiving spam, you know which service exposed it."),
            ("How does a `+tag` alias work on Gmail/Outlook (e.g., name+shop@gmail.com)?", ["It creates a paid account", "Messages arrive in your normal inbox tagged with 'shop'", "It auto-encrypts attachments"], "The suffix after `+` identifies the exact service."),
            ("If a dedicated alias starts receiving spam, what becomes effortless?", ["Creating a filter to auto-delete messages sent to that specific alias", "Deleting your main email address", "Changing ISPs"], "You block only the leaked alias without disrupting other accounts."),
        ],
    },
    "lesson-osint-01": {
        "title": "What an Attacker Learns in 5 Minutes of OSINT",
        "summary": "Understand how name, city, employer, and old profiles correlate.",
        "content_md": "By combining a public directory, an old forum account, and a leak, attackers craft highly convincing spear-phishing pretexts. Minimizing public attributes breaks that chain.",
        "key_points": [
            "Name + city + employer are enough to craft credible spear phishing.",
            "Reducing public attributes cuts targeted attacks.",
        ],
        "source_name": "EFF Surveillance Self-Defense",
        "quiz": [
            ("Why does combining city, employer, and email help spear phishing?", ["It makes pretexts much more believable", "It blocks spam", "No impact"], "Personalized context lowers suspicion during social engineering."),
            ("Why do attackers look up your employer or school before phishing?", ["To craft a convincing fake HR or campus email", "To check network speed", "No reason"], "Spear phishing leverages public details for credibility."),
            ("How can you shrink your OSINT surface without vanishing online?", ["Delete unused old profiles and request erasure from intrusive directories", "Post your phone everywhere", "Reuse the same handle everywhere"], "Cleaning stale accounts cuts off targeted exploitation."),
        ],
    },
    "lesson-osint-02": {
        "title": "Closing Risky Dormant Accounts",
        "summary": "Prioritize deleting forgotten accounts involved in data breaches.",
        "content_md": "Accounts created years ago retain old passwords and personal records. Prioritize closing accounts linked to known data breaches and requesting search delisting.",
        "key_points": [
            "Prioritize deleting old accounts that experienced a breach.",
            "Request search delisting for pages still indexed.",
        ],
        "source_name": "PrivacyGuides — Account Hygiene",
        "quiz": [
            ("Which old accounts should you delete first?", ["Ones used yesterday", "Ones linked to known breaches or sensitive data", "None"], "Exposed legacy accounts leak passwords and metadata."),
            ("Why is an 8-year-old forgotten forum account still dangerous today?", ["Its leaked password may match active accounts elsewhere", "It drains phone battery", "It slows search engines"], "Legacy forum dumps circulate for years."),
            ("If you forgot your login on an old site exposing your profile, how can you act?", ["Send a GDPR / Law 2004-63 erasure letter to its controller", "Leave it forever", "Create a second account"], "Your erasure right applies even without account login access."),
        ],
    },
    "lesson-osint-03": {
        "title": "Verifying Your Identity Before Any Search",
        "summary": "Why the 'self-check only' principle prevents abuse and stalking.",
        "content_md": "An exposure checker must never let users investigate third parties. Email ownership and explicit consent ensure strict self-protection usage only.",
        "key_points": [
            "Checking identity ownership prevents misuse against third parties.",
            "Strict personal self-protection only.",
        ],
        "source_name": "PrivacyGuard Architecture",
        "quiz": [
            ("What does mandatory verification before a scan guarantee?", ["Blocking searches against non-consenting third parties", "Targeted ads", "Automatic SMS sending"], "Protects third-party privacy against doxxing or stalking."),
            ("Why does PrivacyGuard enforce 'self-check only'?", ["To stop misuse for spying on or harassing others", "To limit UI colors", "To disable exports"], "Self-check safeguards keep the tool defensive."),
            ("What consent is required before running a self-check?", ["None", "Explicit confirmation that the details belong to you", "Bank authorization"], "Explicit attestation confirms legitimate self-audit."),
        ],
    },
    "lesson-dev-01": {
        "title": "Updates, Full-Disk Encryption, and Screen Locks",
        "summary": "Close known vulnerabilities on laptops and smartphones.",
        "content_md": "Enable full-disk encryption (BitLocker, FileVault, Android/iOS encryption), a strong lock PIN, and automatic security updates.",
        "key_points": [
            "Full-disk encryption protects data against physical device theft.",
            "Enable automatic security updates.",
        ],
        "source_name": "ANSSI — Digital Hygiene",
        "quiz": [
            ("Why enable full-disk encryption?", ["Save battery", "Protect stored files if the device is stolen or lost", "Boost Wi-Fi speed"], "Without disk encryption, booting from USB exposes every file."),
            ("If your laptop is stolen, what stops someone from reading the drive directly?", ["Full-disk encryption (BitLocker / FileVault)", "A lock-screen wallpaper without a password", "Emptying the Recycle Bin"], "Encryption protects raw storage sectors at rest."),
            ("Why install OS and browser security updates promptly?", ["They patch actively exploited vulnerabilities", "Only to change icons", "To increase disk capacity"], "Attackers target unpatched public vulnerabilities first."),
        ],
    },
    "lesson-dev-02": {
        "title": "Least-Privilege Browser Extension Permissions",
        "summary": "Control what browser extensions can read on web pages.",
        "content_md": "A privacy-safe form analyzer inspects only field labels and metadata — never `input.value` — and uses scoped `activeTab` permissions rather than `<all_urls>`.",
        "key_points": [
            "Form inspection reads labels/structure only — never typed values.",
            "Apply least privilege (`activeTab`) on browser extensions.",
        ],
        "source_name": "Chrome Extensions Security",
        "quiz": [
            ("What follows least-privilege best practices for a Manifest V3 extension?", ["Log all keystrokes", "Scope permissions (`activeTab`) and never read `input.value`", "Disable HTTPS"], "Minimize persistent host permissions whenever possible."),
            ("What strict guarantee must a privacy-safe form analyzer follow?", ["Never read or transmit typed `input.value` fields", "Save all passwords", "Upload filled DOMs to third-party servers"], "Only structural metadata (`name`, `label`, `type`) is analyzed."),
            ("Why prefer `activeTab` over `<all_urls>`?", ["The extension only accesses the current tab when you click it", "Works without a browser", "Disables cookies"], "Limits access strictly to explicit user activation."),
        ],
    },
    "lesson-dev-03": {
        "title": "Separating Public Wi-Fi, VPNs, and Encrypted DNS",
        "summary": "Limit traffic interception on untrusted public networks.",
        "content_md": "Avoid sensitive banking on public Wi-Fi without a trusted VPN or mobile data, enable DNS-over-HTTPS (DoH), and respect HTTPS certificate warnings.",
        "key_points": [
            "Use HTTPS and DNS-over-HTTPS (DoH) on public Wi-Fi.",
            "Avoid banking on untrusted networks without cellular data or VPN.",
        ],
        "source_name": "EFF — Public Networks",
        "quiz": [
            ("What does HTTPS protect on public Wi-Fi?", ["Traffic contents exchanged between your browser and the server", "Power supply", "Router admin password"], "HTTPS encrypts data in transit against local eavesdroppers."),
            ("What risk exists on café or airport public Wi-Fi?", ["Traffic sniffing or redirection to fake captive pages", "Keyboard wear", "Voided warranty"], "Untrusted Wi-Fi can inspect unencrypted HTTP or DNS traffic."),
            ("What should you do if a banking page shows an invalid certificate warning on public Wi-Fi?", ["Proceed anyway", "Leave immediately and switch to 4G/5G or a trusted VPN", "Turn off antivirus"], "Certificate warnings often signal a Man-in-the-Middle attack."),
        ],
    },
    "lesson-soc-01": {
        "title": "Hardening Social Profile Visibility",
        "summary": "Limit search-engine indexing and hide contact/friend lists.",
        "content_md": "Disable search-engine linking to your profile, hide your phone/email, and restrict visible friend lists to prevent attackers targeting your contacts.",
        "key_points": [
            "Disable search indexing and hide contact details on social media.",
            "Restricting friend lists limits impersonation attacks on close contacts.",
        ],
        "source_name": "CNIL — Social Network Privacy",
        "quiz": [
            ("Why hide your friend/connection list on social media?", ["Prevent impersonation scams targeting your contacts", "Get more likes", "No effect"], "Attackers clone accounts and message exposed friend lists."),
            ("Which setting keeps your social profile out of Google search results?", ["Disable 'Allow search engines to link to your profile'", "Change profile photo weekly", "Post more often"], "Disabling search indexing reduces passive name discovery."),
            ("Why avoid posting your full birth date publicly?", ["It aids identity theft and weak account recovery attacks", "Blocks notifications", "No risk"], "Name + DOB + city often passes basic identity verification."),
        ],
    },
    "lesson-soc-02": {
        "title": "Handling Impersonation or Cyberbullying",
        "summary": "Capture URLs, timestamps, and evidence before blocking or reporting.",
        "content_md": "Before blocking a fake account or harasser, record the exact profile URL, date, and visible facts so you can file an effective platform safety or authority report.",
        "key_points": [
            "Before blocking an impersonator or harasser: record exact URL, date, and evidence.",
            "Draft and submit a report to the platform and authorities.",
        ],
        "source_name": "Cybermalveillance — Impersonation",
        "quiz": [
            ("What should you do before blocking an impersonating account?", ["Nothing", "Capture the exact URL, timestamp, and build an evidence dossier", "Send them your password"], "Once blocked, profile details and URLs become harder to retrieve."),
            ("What happens if an impersonator blocks you before you save evidence?", ["You lose the exact URL and proof needed for a takedown report", "Your own account gets deleted", "Nothing"], "Always document URLs and facts first."),
            ("Where can you escalate persistent impersonation?", ["To the platform (Meta/Google) and authorities (Cybercrime unit / INPDP) via Reports", "Only a public comment", "Anonymous forum"], "Verified official channels accelerate takedowns and legal tracking."),
        ],
    },
    "lesson-soc-03": {
        "title": "Downloading & Auditing Your Social GDPR Export",
        "summary": "Inspect what platforms store and revoke unused third-party app permissions.",
        "content_md": "Request your GDPR portability archive (Meta, Google, LinkedIn), review connected OAuth third-party apps, and revoke unused permissions.",
        "key_points": [
            "Auditing your GDPR archive reveals what data platforms retain.",
            "Revoke unused OAuth app permissions.",
        ],
        "source_name": "CNIL — Right to Data Portability",
        "quiz": [
            ("What does auditing your social export archive achieve?", ["Reveals collected data and helps revoke stale third-party apps", "Deletes the Internet", "Bypasses GDPR"], "Exposes forgotten tracking and third-party app tokens."),
            ("What does the Right to Data Portability (GDPR Art. 20) cover?", ["Receiving your personal data in a structured, reusable format", "Publishing your profile on homepages", "Deleting the Internet"], "Major platforms must provide machine-readable exports."),
            ("What should you inspect first under Google/Meta 'Connected Apps'?", ["Revoke old games or apps that no longer need access", "Allow everything by default", "Share OAuth tokens"], "Compromised third-party apps are a silent leak vector."),
        ],
    },
}
