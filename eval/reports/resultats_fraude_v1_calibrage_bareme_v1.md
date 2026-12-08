# Analyse de fraude — fraude_v1, partie `calibrage`

- **Date** : 2026-12-07 — **commit** `70a2f9d8d6ae72ca4dba2edd9a5c9bb1ba38b1d4` (arbre modifié)
- **Modèle** : qwen2.5:7b — **barème** v1 (fraude si score ≥ 50)
- **Jeu** : `fraude_v1.json` (sha256 `869c3690b8ee…`), 40 cas
- Ce rapport ne contient aucun texte de cas : identifiants, comptes, taux, durées.

## Résultat global (classe positive : fraude)

| | Prédit fraude | Prédit légitime |
|---|---|---|
| **Fraude** | 7 (VP) | 14 (FN) |
| **Légitime** | 0 (FP) | 19 (VN) |

- Précision **1,000**, rappel **0,333**, F1 **0,500** (cible ≥ 0,900 : **non atteinte**)
- Exactitude 0,650

## Latence (NFR-06 : < 30 s par message)

- p50 15.3 s, p95 16.6 s, max 27728.8 s ; **2** message(s) hors budget

## Statuts dégradés

- Analyse linguistique : {'ok': 39, 'unavailable': 1}
- Signaux techniques : {'ok': 40}

### Par langue

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| ar | 11 | 2 | 3 | 0 | 6 | 1,000 | 0,400 | 0,571 |
| arabizi | 10 | 1 | 4 | 0 | 5 | 1,000 | 0,200 | 0,333 |
| en | 10 | 2 | 4 | 0 | 4 | 1,000 | 0,333 | 0,500 |
| fr | 9 | 2 | 3 | 0 | 4 | 1,000 | 0,400 | 0,571 |

### Par format

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| eml | 11 | 3 | 2 | 0 | 6 | 1,000 | 0,600 | 0,750 |
| text | 29 | 4 | 12 | 0 | 13 | 1,000 | 0,250 | 0,400 |

### Par difficulté

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| difficile | 16 | 3 | 7 | 0 | 6 | 1,000 | 0,300 | 0,462 |
| facile | 10 | 0 | 2 | 0 | 8 | — | 0,000 | — |
| moyen | 14 | 4 | 5 | 0 | 5 | 1,000 | 0,444 | 0,615 |

### Par catégorie

| Strate | n | VP | FN | FP | VN | Précision | Rappel | F1 |
|---|---|---|---|---|---|---|---|---|
| arnaque_sentimentale | 3 | 0 | 3 | 0 | 0 | — | 0,000 | — |
| faux_emploi | 3 | 0 | 3 | 0 | 0 | — | 0,000 | — |
| faux_support | 1 | 0 | 1 | 0 | 0 | — | 0,000 | — |
| fraude_president | 1 | 1 | 0 | 0 | 0 | 1,000 | 1,000 | 1,000 |
| identifiants | 2 | 0 | 2 | 0 | 0 | — | 0,000 | — |
| livraison | 6 | 1 | 2 | 0 | 3 | 1,000 | 0,333 | 0,500 |
| notification_bancaire | 1 | 0 | 0 | 0 | 1 | — | — | — |
| paiement | 6 | 5 | 1 | 0 | 0 | 1,000 | 0,833 | 0,909 |
| personnel | 3 | 0 | 0 | 0 | 3 | — | — | — |
| promotion | 2 | 0 | 0 | 0 | 2 | — | — | — |
| rendez_vous | 3 | 0 | 0 | 0 | 3 | — | — | — |
| rh | 1 | 0 | 0 | 0 | 1 | — | — | — |
| securite_compte | 1 | 0 | 0 | 0 | 1 | — | — | — |
| service_client | 5 | 0 | 0 | 0 | 5 | — | — | — |
| usurpation_proche | 2 | 0 | 2 | 0 | 0 | — | 0,000 | — |

## Signaux relevés par classe

- fraude : demande_paiement 13, urgence 9, url_non_chiffree 5, authentification_declaree_en_echec 3, demande_identifiants 3, autorite 2, usurpation 2, identifiants_dans_url 1, hote_mixte_ou_idn 1, ressemble_marque_connue 1, reply_to_different 1
- legitime : demande_paiement 1, url_non_chiffree 1, demande_identifiants 1

## Erreurs (identifiants seulement)

- Faux négatifs (14) : ar-f-e03, ar-f-t04, ar-f-t11, az-f-t01, az-f-t05, az-f-t06, az-f-t13, en-f-e04, en-f-t04, en-f-t05, en-f-t06, fr-f-t02, fr-f-t05, fr-f-t06
- Faux positifs (0) : aucun
