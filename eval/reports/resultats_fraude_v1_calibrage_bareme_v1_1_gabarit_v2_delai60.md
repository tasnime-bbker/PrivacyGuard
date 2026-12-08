# Analyse de fraude — fraude_v1, partie `calibrage`

- **Date** : 2026-12-07 — **commit** `754681133530a7ff0bbacf7e9f660c3826a86867` (arbre modifié)
- **Modèle** : qwen2.5:7b — **gabarit** v2 — **barème** v1.1 — délai du modèle 60 s (fraude si score ≥ 50)
- **Jeu** : `fraude_v1.json` (sha256 `869c3690b8ee…`), 40 cas
- Ce rapport ne contient aucun texte de cas : identifiants, comptes, taux, durées.
- **Rescoré** depuis `resultats_fraude_v1_calibrage_bareme_v2_gabarit_v2_delai60.json` (barème v2, sha256 `15924d117c12…`) **sans appel au modèle** : mêmes signaux relevés ; latence et statuts sont ceux de la source.

## Résultat global (classe positive : fraude)

| | Prédit fraude | Prédit légitime |
|---|---|---|
| **Fraude** | 14 (VP) | 7 (FN) |
| **Légitime** | 0 (FP) | 19 (VN) |

- Précision **1,000**, rappel **0,667**, F1 **0,800** (cible ≥ 0,900 : **non atteinte**)
- Exactitude 0,825

## Latence (NFR-06 : < 30 s par message)

- p50 23.1 s, p95 24.7 s, max 37.6 s ; **1** message(s) hors budget

## Statuts dégradés

- Analyse linguistique : {'ok': 40}
- Signaux techniques : {'ok': 40}

### Par langue

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| ar | 11 | 4 | 1 | 0 | 6 | 1,000 | 0,800 | 0,889 |
| arabizi | 10 | 1 | 4 | 0 | 5 | 1,000 | 0,200 | 0,333 |
| en | 10 | 5 | 1 | 0 | 4 | 1,000 | 0,833 | 0,909 |
| fr | 9 | 4 | 1 | 0 | 4 | 1,000 | 0,800 | 0,889 |

### Par format

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| eml | 11 | 5 | 0 | 0 | 6 | 1,000 | 1,000 | 1,000 |
| text | 29 | 9 | 7 | 0 | 13 | 1,000 | 0,562 | 0,720 |

### Par difficulté

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| difficile | 16 | 8 | 2 | 0 | 6 | 1,000 | 0,800 | 0,889 |
| facile | 10 | 0 | 2 | 0 | 8 | — | 0,000 | — |
| moyen | 14 | 6 | 3 | 0 | 5 | 1,000 | 0,667 | 0,800 |

### Par catégorie

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| arnaque_sentimentale | 3 | 2 | 1 | 0 | 0 | 1,000 | 0,667 | 0,800 |
| faux_emploi | 3 | 0 | 3 | 0 | 0 | — | 0,000 | — |
| faux_support | 1 | 0 | 1 | 0 | 0 | — | 0,000 | — |
| fraude_president | 1 | 1 | 0 | 0 | 0 | 1,000 | 1,000 | 1,000 |
| identifiants | 2 | 1 | 1 | 0 | 0 | 1,000 | 0,500 | 0,667 |
| livraison | 6 | 3 | 0 | 0 | 3 | 1,000 | 1,000 | 1,000 |
| notification_bancaire | 1 | 0 | 0 | 0 | 1 | — | — | — |
| paiement | 6 | 5 | 1 | 0 | 0 | 1,000 | 0,833 | 0,909 |
| personnel | 3 | 0 | 0 | 0 | 3 | — | — | — |
| promotion | 2 | 0 | 0 | 0 | 2 | — | — | — |
| rendez_vous | 3 | 0 | 0 | 0 | 3 | — | — | — |
| rh | 1 | 0 | 0 | 0 | 1 | — | — | — |
| securite_compte | 1 | 0 | 0 | 0 | 1 | — | — | — |
| service_client | 5 | 0 | 0 | 0 | 5 | — | — | — |
| usurpation_proche | 2 | 2 | 0 | 0 | 0 | 1,000 | 1,000 | 1,000 |

## Signaux relevés par classe

- fraude : demande_paiement 12, urgence 10, demande_identifiants 6, usurpation 5, url_non_chiffree 5, promesse_irrealiste 3, authentification_declaree_en_echec 3, autorite 2, secret_ou_isolement 1, identifiants_dans_url 1, hote_mixte_ou_idn 1, ressemble_marque_connue 1, reply_to_different 1
- legitime : url_non_chiffree 1, demande_paiement 1, demande_identifiants 1

## Erreurs (identifiants seulement)

- Faux négatifs (7) : ar-f-t11, az-f-t01, az-f-t05, az-f-t06, az-f-t13, en-f-t05, fr-f-t05
- Faux positifs (0) : aucun
