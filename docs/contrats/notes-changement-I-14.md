# Notes de changement de contrat — I-14 FraudVerdict

- **Émetteur** : Membre B, producteur du contrat (chantier B7, analyse de fraude,
  ADR-0010).
- **Destinataire** : Membre C, consommateur (interface C7).
- **Statut** : I-14 n'est **pas encore fusionné** dans `main` ; ce changement est
  donc fait directement dans `contracts/jsonschema/fraud_verdict.v1.json`, sans
  nouvelle version de schéma.
- **Exigences** : FR-D05, FR-D08.

## 2026-12-07 — deux valeurs ajoutées à `FraudSignalName`

**Changement.** L'énumération `FraudSignalName` (champ `signals[].name`) gagne deux
valeurs linguistiques, relevées par le gabarit d'analyse `fraude_v2` et notées par le
barème `v2` :

| Valeur | Famille | Points (barème v2) | Phrase d'explication fournie |
|---|---|---|---|
| `promesse_irrealiste` | `linguistic` | 20 | « le message promet un gain, un emploi ou un cadeau trop beau » |
| `secret_ou_isolement` | `linguistic` | 20 | « le message demande le secret ou vous détourne de vos vérifications habituelles » |

**Ce qui ne change pas.**
- Aucun champ ajouté, retiré ou renommé.
- Les valeurs existantes ne changent pas.
- `RecommendationCode` ne change pas : les recommandations existantes couvrent ces
  deux procédés. `verifier_par_canal_officiel` est présente à tous les niveaux.
- Un verdict produit avec le barème `v1` ou `v1.1` ne contient jamais ces deux
  valeurs. Le champ `bareme_version` indique le barème utilisé.

**Demande à C.**
1. Ne pas supposer une liste fermée de signaux dans l'interface : afficher
   `signals[].explanation`, ou une traduction indexée par `signals[].name`, avec un
   repli sur `explanation` pour une valeur inconnue.
2. Prévoir les traductions AR et EN des deux nouvelles phrases si l'interface
   traduit par code.

**Vérification.** `backend/app/contracts_models/tests/test_fraud_verdict.py` (aller-retour
JSON avec les deux valeurs) et `test_export_schemas.py` (schéma exporté à jour).
