# Analyse de fraude — fraude_v1, partie `calibrage`

- **Date** : 2026-12-07 — **commit** `754681133530a7ff0bbacf7e9f660c3826a86867` (arbre modifié)
- **Modèle** : qwen2.5:7b — **gabarit** v2 — **barème** v2 (fraude si score ≥ 50)
- **Jeu** : `fraude_v1.json` (sha256 `869c3690b8ee…`), 40 cas
- Ce rapport ne contient aucun texte de cas : identifiants, comptes, taux, durées.

## Résultat global (classe positive : fraude)

| | Prédit fraude | Prédit légitime |
|---|---|---|
| **Fraude** | 4 (VP) | 17 (FN) |
| **Légitime** | 0 (FP) | 19 (VN) |

- Précision **1,000**, rappel **0,191**, F1 **0,320** (cible ≥ 0,900 : **non atteinte**)
- Exactitude 0,575

## Latence (NFR-06 : < 30 s par message)

- p50 22.2 s, p95 22.3 s, max 42.3 s ; **1** message(s) hors budget

## Statuts dégradés

- Analyse linguistique : {'unavailable': 32, 'ok': 8}
- Signaux techniques : {'ok': 40}

### Par langue

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| ar | 11 | 1 | 4 | 0 | 6 | 1,000 | 0,200 | 0,333 |
| arabizi | 10 | 0 | 5 | 0 | 5 | — | 0,000 | — |
| en | 10 | 2 | 4 | 0 | 4 | 1,000 | 0,333 | 0,500 |
| fr | 9 | 1 | 4 | 0 | 4 | 1,000 | 0,200 | 0,333 |

### Par format

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| eml | 11 | 1 | 4 | 0 | 6 | 1,000 | 0,200 | 0,333 |
| text | 29 | 3 | 13 | 0 | 13 | 1,000 | 0,188 | 0,316 |

### Par difficulté

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| difficile | 16 | 2 | 8 | 0 | 6 | 1,000 | 0,200 | 0,333 |
| facile | 10 | 0 | 2 | 0 | 8 | — | 0,000 | — |
| moyen | 14 | 2 | 7 | 0 | 5 | 1,000 | 0,222 | 0,364 |

### Par catégorie

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| arnaque_sentimentale | 3 | 0 | 3 | 0 | 0 | — | 0,000 | — |
| faux_emploi | 3 | 0 | 3 | 0 | 0 | — | 0,000 | — |
| faux_support | 1 | 0 | 1 | 0 | 0 | — | 0,000 | — |
| fraude_president | 1 | 0 | 1 | 0 | 0 | — | 0,000 | — |
| identifiants | 2 | 0 | 2 | 0 | 0 | — | 0,000 | — |
| livraison | 6 | 0 | 3 | 0 | 3 | — | 0,000 | — |
| notification_bancaire | 1 | 0 | 0 | 0 | 1 | — | — | — |
| paiement | 6 | 4 | 2 | 0 | 0 | 1,000 | 0,667 | 0,800 |
| personnel | 3 | 0 | 0 | 0 | 3 | — | — | — |
| promotion | 2 | 0 | 0 | 0 | 2 | — | — | — |
| rendez_vous | 3 | 0 | 0 | 0 | 3 | — | — | — |
| rh | 1 | 0 | 0 | 0 | 1 | — | — | — |
| securite_compte | 1 | 0 | 0 | 0 | 1 | — | — | — |
| service_client | 5 | 0 | 0 | 0 | 5 | — | — | — |
| usurpation_proche | 2 | 0 | 2 | 0 | 0 | — | 0,000 | — |

## Signaux relevés par classe

- fraude : url_non_chiffree 5, urgence 3, authentification_declaree_en_echec 3, demande_identifiants 3, demande_paiement 2, identifiants_dans_url 1, hote_mixte_ou_idn 1, ressemble_marque_connue 1, reply_to_different 1
- legitime : url_non_chiffree 1

## Erreurs (identifiants seulement)

- Faux négatifs (17) : ar-f-e03, ar-f-t04, ar-f-t08, ar-f-t11, az-f-e05, az-f-t01, az-f-t05, az-f-t06, az-f-t13, en-f-e04, en-f-t04, en-f-t05, en-f-t06, fr-f-e02, fr-f-t02, fr-f-t05, fr-f-t06
- Faux positifs (0) : aucun
