# Protocole Éthique — Simulation Phishing (FR-P15)

- **Portée** : Simulations éducatives uniquement sur utilisateurs majeurs (`18+`) ayant donné un consentement dédié et révocable (`FR-P01`).
- **Marques** : Marques strictement fictives uniquement (`ColisExpress Maghreb`, `Banque Azur Méditerranée`, `CloudDocs Atlas`, `Portail Campus Horizon`) avec marqueur `[PRIVACYGUARD-SIMULATION]`.
- **Collecte nulle** : La page d'atterrissage d'entraînement ne stocke aucune valeur saisie (`0 collected`).
- **Plafond & Arrêt** : Max 1 simulation par semaine par défaut (`FR-P11`) ; bouton d'arrêt et purge immédiate (`FR-P14`).
- **Validation** : Gate `G9` bloquant dans `GET /api/v1/compliance/overview` tant que non signé par le superviseur.
