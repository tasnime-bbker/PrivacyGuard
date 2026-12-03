# eval/datasets/ — Jeux de données synthétiques

**Propriétaire : B.** Données **entièrement synthétiques** — jamais de PII réelle.
Chaque jeu de données est versionné (`_vN`) et accompagné de sa datasheet ci-dessous.

## Datasheet — `cases_classification_v1.json`

- **But :** évaluer la classification des trouvailles par le LLM local.
- **Taille :** 20 cas.
- **Langues :** fr (7), ar (7), en (6).
- **Catégories (`expected_category`) :** `contact` (5), `old_account` (3), `leaked_password` (3), `identity` (3), `photo` (3), `other` (3).
- **Schéma d'un cas :** `{ "id": str, "lang": "fr|ar|en", "text": str, "expected_category": <catégorie> }`.
- **Provenance :** cas rédigés à la main, **synthétiques**. Les noms, e-mails et numéros sont fictifs (domaines/valeurs d'exemple) et servent uniquement à tester le classifieur.
- **Limites :** petit échantillon (mesure indicative, pas statistiquement robuste) ; à étendre par version (`_v2`, …).
