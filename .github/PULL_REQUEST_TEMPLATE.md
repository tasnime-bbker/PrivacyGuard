<!-- Titre de PR : Conventional Commits, ex. feat(guardian): collecteur poli -->

## Résumé

<!-- Que fait cette PR, en 1-3 phrases. -->

## Exigence liée

- Refs : FR-S__
- Issue(s) : #

## Type de changement

- [ ] feat  - [ ] fix  - [ ] docs  - [ ] refactor  - [ ] test  - [ ] chore  - [ ] ci

## Comment tester

<!-- Étapes / commandes pour vérifier. -->

## Critères d'acceptation

<!-- Reprendre ceux de l'issue ; cocher ce qui est couvert. -->
- [ ]
- [ ]

## Revue & propriétaires (CODEOWNERS)

- [ ] Le·s propriétaire·s du/des chemin(s) sont demandés en revue
- [ ] Chemin sensible (`services/guardian`, `backend/app/masking`, `backend/app/llm_gateway`) → **2 approbations**
- [ ] Changement de `contracts/` → **3 approbations** (A + B + C)

## Checklist sécurité & conformité (obligatoire)

- [ ] **Aucun secret** ajouté (clés, mots de passe, jetons) — gitleaks/Semgrep verts
- [ ] **Aucune donnée personnelle réelle** dans le code, les tests ou `fixtures/` (synthétique uniquement)
- [ ] **Aucune table de correspondance de masquage ni capture brute** versionnée
- [ ] **Les logs ne contiennent pas de PII**
- [ ] Impact RGPD évalué si collecte/traitement de données (registre, DPIA à jour si besoin)

## Qualité

- [ ] Derrière un **feature flag** si la fonctionnalité est incomplète
- [ ] CI verte (ruff, pytest + couverture, Semgrep, gitleaks, dependency review)
- [ ] **ADR** ajouté si décision d'architecture (`docs/adr/`)
- [ ] **Journal** mis à jour (`docs/journal/`) si fin de semaine
