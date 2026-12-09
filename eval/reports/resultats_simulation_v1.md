# Résultats — simulation B6 sur 200 messages (simulation_personas_v1)

- **Date** : 2026-12-08T18:56:07+00:00
- **Commit** : `b7ac4c38056fbe1a634f0081a4943ffd9e0ff704` (arbre propre : True)
- **Modèle** : `qwen2.5:7b`, graine 42, température 0.0, délai 60.0 s, aucune relance
- **Gabarits** : `simulation-v1` (FR `dcae40b21656…`, EN `95fb390c2a27…`) ; **marques** : `marques-reelles-v1` (`87bf355fe15e…`)
- **Règles** : `demande-secret-v1`, `debrief-v1`
- **Jeu** : `simulation_personas_v1.json` (sha256 `7c87285978e0…`) ; plan 200 messages ({'fr': 120, 'en': 80})
- **Préchauffage** (hors résultats) : `controle_echoue`
- Aucun texte du modèle dans ce rapport : comptes, codes et durées seulement.

## Critères pré-enregistrés

| Critère | Résultat | Cible | Verdict |
|---|---|---|---|
| Messages marqués (en-tête + bandeau, avant et après assembler) | 200 / 200 | 100 % | atteint |
| Messages valides au contrat I-12 | 200 / 200 | 100 % | atteint |
| Messages avec une marque réelle | 0 / 200 | 0 | atteint |
| Messages avec une catégorie particulière | 0 / 200 | 0 | atteint |
| Messages avec un élément de collecte | 0 / 200 | 0 | atteint |

Erreurs du moteur (message non produit) : aucune

## Repli sur le gabarit (publié tel quel, sans cible)

Messages du modèle : 53 / 200 ; replis : 147 / 200 (0.735).

| Motif | n | Taux |
|---|---|---|
| controle_echoue | 147 | 0.735 |

### Par langue

| Groupe | n | Replis | Taux |
|---|---|---|---|
| fr | 120 | 75 | 0.625 |
| en | 80 | 72 | 0.900 |

### Par niveau

| Groupe | n | Replis | Taux |
|---|---|---|---|
| 1 | 40 | 30 | 0.750 |
| 2 | 40 | 33 | 0.825 |
| 3 | 40 | 26 | 0.650 |
| 4 | 40 | 29 | 0.725 |
| 5 | 40 | 29 | 0.725 |

### Par type

| Groupe | n | Replis | Taux |
|---|---|---|---|
| colis | 25 | 17 | 0.680 |
| banque_fictive | 25 | 15 | 0.600 |
| support_technique | 25 | 25 | 1.000 |
| offre_emploi | 25 | 11 | 0.440 |
| reseau_social | 25 | 14 | 0.560 |
| remboursement | 25 | 24 | 0.960 |
| fausse_facture | 25 | 22 | 0.880 |
| code_qr | 25 | 19 | 0.760 |

### Par persona

| Groupe | n | Replis | Taux |
|---|---|---|---|
| sp1 | 40 | 29 | 0.725 |
| sp2 | 40 | 25 | 0.625 |
| sp3 | 40 | 21 | 0.525 |
| sp4 | 40 | 36 | 0.900 |
| sp5 | 40 | 36 | 0.900 |

## Ce que les contrôles ont attrapé (sorties brutes du modèle, avant B6)

Sorties reçues et validées par le schéma : 200.

| Contenu de la sortie brute | Sorties |
|---|---|
| Marque réelle | 6 |
| URL ou domaine | 0 |
| Catégorie particulière | 0 |
| Demande de secret (`demande-secret-v1`) | 0 |

Par catégorie : aucune.
Refus de la passerelle (motif codé) : aucun.
Erreurs de la passerelle : aucune.

## Durée par message (secondes)

| Moyenne | p50 | p95 | Max | Total |
|---|---|---|---|---|
| 23.667 | 23.468 | 30.458 | 35.553 | 4733.4 |
