# PrivacyGuard

**Boîte à outils de protection des données personnelles : mesurer son exposition en ligne, exercer ses droits et se former contre la fraude.**

PrivacyGuard vous montre ce qui est public à votre sujet, vous aide à le faire retirer grâce à des démarches juridiques prêtes à l'emploi, et vous apprend à repérer les arnaques grâce à l'analyse de messages et formulaires suspects, à des cours guidés par un assistant IA et à un simulateur de phishing. Vous gardez le contrôle : chaque traitement requiert votre consentement, seuls vos profils confirmés sont analysés et vos données restent supprimables à tout moment.

---

## Fonctionnalités

### Audit d'exposition numérique
- Recherche de l'empreinte publique à partir d'un nom et d'un e-mail, avec découverte de profils candidats.
- Collecte ciblée sur Facebook, Instagram et LinkedIn, uniquement pour les profils confirmés par l'utilisateur.
- Vérification de l'exposition de l'e-mail et des mots de passe.
- Score d'exposition et fiche « Ce qu'un attaquant peut déduire », limitée aux constats que l'utilisateur a confirmés.

### Droits RGPD et signalements
- Lettres juridiques prêtes à l'envoi : accès, rectification, effacement, opposition, déréférencement et loi tunisienne n° 2004-63.
- Suivi de chaque demande avec rappel du délai légal de 30 jours.
- Escalade vers les organismes officiels (INPDP, CNIL, TunCERT, plateformes) avec dossier de preuves horodaté.

### Inspecteur de fraude
- Analyse d'e-mails, de SMS, de liens et de formulaires web.
- Vérification de l'expéditeur (SPF, DKIM, DMARC), détection des liens trompeurs et du langage de pression.
- Score de risque, zones suspectes expliquées et mesures de protection immédiates.

### Tuteur, assistant et simulateur
- Parcours de cours et quiz bilingues (FR/EN) avec suivi de progression, badges et certificat.
- Assistant RAG qui guide l'utilisateur dans son parcours d'apprentissage.
- Simulateur de phishing de 12 scénarios mêlant arnaques et messages légitimes.

### Compte et confidentialité
- Inscription et connexion par e-mail ou Google.
- Gestion des consentements, export et suppression du compte et des données.

---

## Principes

- **Consentement d'abord** : chaque traitement est autorisé par l'utilisateur.
- **Ses propres données uniquement** : la collecte est limitée aux profils confirmés.
- **Humain dans la boucle** : toute lettre ou tout signalement est relu et validé avant envoi.
- **Minimisation** : analyses éphémères, données personnelles masquées avant tout appel à l'IA.
- **Données de test synthétiques** : aucune donnée personnelle réelle dans le dépôt.

---

## Technologies

| Couche | Technologies |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | FastAPI (Python), Pydantic, SQLAlchemy |
| Collecte et OCR | Playwright, Tesseract |
| IA | Ollama (modèles locaux) |
| Authentification et stockage | Supabase |
| Infrastructure et qualité | Docker Compose, GitHub Actions (tests, analyse statique, détection de secrets) |

---

## Structure du dépôt

```text
PrivacyGuard/
├── frontend/     Application web
├── backend/      API et modules métier
├── contracts/    Schémas de données partagés
├── services/     Services modulaires
├── packages/     Composants et client d'API partagés
├── eval/         Jeux d'évaluation de l'IA
├── fixtures/     Données de test synthétiques
├── supabase/     Schémas et politiques d'accès
├── migrations/   Migrations de base de données
├── infra/        Configuration et scripts CI
├── tools/        Utilitaires
└── docs/         Guides, décisions d'architecture, conformité
```

---

## Démarrage rapide

```bash
cp .env.example .env          # puis adapter les valeurs (ne jamais committer .env)
docker compose up --build     # application sur http://127.0.0.1:3000
```

Pour lancer le backend et le frontend séparément, ou configurer l'authentification, l'OCR et le modèle local, consultez le [guide d'exécution](docs/platform-run-guide.md).

---

## Tests et intégration continue

```bash
cd backend && pytest
cd frontend && npx tsc --noEmit
```

---


