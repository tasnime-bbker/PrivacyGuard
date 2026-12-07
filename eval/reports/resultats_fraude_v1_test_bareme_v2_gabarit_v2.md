# Analyse de fraude — fraude_v1, partie `test`

- **Date** : 2026-12-07 — **commit** `c346b78af1f771f4657af254ce799edc29cf0eb0`
- **Modèle** : qwen2.5:7b — **gabarit** v2 — **barème** v2 — délai du modèle 27 s (fraude si score ≥ 50)
- **Jeu** : `fraude_v1.json` (sha256 `869c3690b8ee…`), 120 cas
- Ce rapport ne contient aucun texte de cas : identifiants, comptes, taux, durées.

## Résultat global (classe positive : fraude)

| | Prédit fraude | Prédit légitime |
|---|---|---|
| **Fraude** | 36 (VP) | 23 (FN) |
| **Légitime** | 0 (FP) | 61 (VN) |

- Précision **1,000**, rappel **0,610**, F1 **0,758** (cible ≥ 0,900 : **non atteinte**)
- Exactitude 0,808

## Latence (NFR-06 : < 30 s par message)

- p50 20.9 s, p95 24.1 s, max 39.3 s ; **1** message(s) hors budget

## Statuts dégradés

- Analyse linguistique : {'ok': 120}
- Signaux techniques : {'ok': 120}

### Par langue

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| ar | 29 | 12 | 3 | 0 | 14 | 1,000 | 0,800 | 0,889 |
| arabizi | 30 | 5 | 10 | 0 | 15 | 1,000 | 0,333 | 0,500 |
| en | 30 | 9 | 5 | 0 | 16 | 1,000 | 0,643 | 0,783 |
| fr | 31 | 10 | 5 | 0 | 16 | 1,000 | 0,667 | 0,800 |

### Par format

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| eml | 37 | 15 | 4 | 0 | 18 | 1,000 | 0,789 | 0,882 |
| text | 83 | 21 | 19 | 0 | 43 | 1,000 | 0,525 | 0,689 |

### Par difficulté

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| difficile | 59 | 14 | 9 | 0 | 36 | 1,000 | 0,609 | 0,757 |
| facile | 20 | 10 | 4 | 0 | 6 | 1,000 | 0,714 | 0,833 |
| moyen | 41 | 12 | 10 | 0 | 19 | 1,000 | 0,545 | 0,706 |

### Par catégorie

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| administration | 8 | 0 | 0 | 0 | 8 | — | — | — |
| arnaque_sentimentale | 1 | 1 | 0 | 0 | 0 | 1,000 | 1,000 | 1,000 |
| code_otp | 4 | 0 | 0 | 0 | 4 | — | — | — |
| faux_emploi | 6 | 3 | 3 | 0 | 0 | 1,000 | 0,500 | 0,667 |
| faux_support | 7 | 2 | 5 | 0 | 0 | 1,000 | 0,286 | 0,444 |
| fraude_president | 2 | 2 | 0 | 0 | 0 | 1,000 | 1,000 | 1,000 |
| identifiants | 23 | 18 | 5 | 0 | 0 | 1,000 | 0,783 | 0,878 |
| investissement | 3 | 1 | 2 | 0 | 0 | 1,000 | 0,333 | 0,500 |
| livraison | 10 | 1 | 4 | 0 | 5 | 1,000 | 0,200 | 0,333 |
| notification_bancaire | 7 | 0 | 0 | 0 | 7 | — | — | — |
| paiement | 10 | 7 | 3 | 0 | 0 | 1,000 | 0,700 | 0,824 |
| personnel | 5 | 0 | 0 | 0 | 5 | — | — | — |
| promotion | 6 | 0 | 0 | 0 | 6 | — | — | — |
| rendez_vous | 5 | 0 | 0 | 0 | 5 | — | — | — |
| rh | 7 | 0 | 0 | 0 | 7 | — | — | — |
| securite_compte | 7 | 0 | 0 | 0 | 7 | — | — | — |
| service_client | 7 | 0 | 0 | 0 | 7 | — | — | — |
| usurpation_proche | 2 | 1 | 1 | 0 | 0 | 1,000 | 0,500 | 0,667 |

## Signaux relevés par classe

- fraude : demande_identifiants 32, urgence 18, demande_paiement 17, url_non_chiffree 14, ressemble_marque_connue 9, autorite 9, promesse_irrealiste 8, authentification_declaree_en_echec 8, reply_to_different 7, usurpation 7, hote_mixte_ou_idn 6, identifiants_dans_url 3, secret_ou_isolement 2, hote_invalide 1
- legitime : demande_identifiants 10, autorite 5, promesse_irrealiste 2, urgence 1

## Erreurs (identifiants seulement)

- Faux négatifs (23) : ar-f-t02, ar-f-t03, ar-f-t14, az-f-e02, az-f-e04, az-f-t02, az-f-t03, az-f-t04, az-f-t08, az-f-t10, az-f-t11, az-f-t12, az-f-t14, en-f-t01, en-f-t02, en-f-t11, en-f-t12, en-f-t13, fr-f-e03, fr-f-e04, fr-f-t03, fr-f-t12, fr-f-t14
- Faux positifs (0) : aucun
