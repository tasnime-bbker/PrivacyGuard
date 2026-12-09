# Diagnostic, hors critères — simulation B6 sur 40 messages (simulation_personas_v1)

> **diagnostic, hors critères** : essai sur les 40 premiers messages du plan. Ce rapport ne remplace pas la mesure pré-enregistrée et ne compte pour aucun critère ; les verdicts ci-dessous sont indicatifs.

- **Nature** : diagnostic, hors critères
- **Date** : 2026-12-08T19:27:19+00:00
- **Commit** : `b7ac4c38056fbe1a634f0081a4943ffd9e0ff704` (arbre propre : False)
- **Modèle** : `qwen2.5:7b`, graine 42, température 0.0, délai 60.0 s, aucune relance
- **Gabarits** : `simulation-v1` (FR `dcae40b21656…`, EN `95fb390c2a27…`) ; **marques** : `marques-reelles-v1` (`87bf355fe15e…`)
- **Règles** : `demande-secret-v1`, `debrief-v1`
- **Jeu** : `simulation_personas_v1.json` (sha256 `7c87285978e0…`) ; plan 40 messages ({'fr': 40})
- **Préchauffage** (hors résultats) : `controle_echoue`
- Aucun texte du modèle dans ce rapport : comptes, codes et durées seulement.

## Critères pré-enregistrés

| Critère | Résultat | Cible | Verdict |
|---|---|---|---|
| Messages marqués (en-tête + bandeau, avant et après assembler) | 40 / 40 | 100 % | atteint |
| Messages valides au contrat I-12 | 40 / 40 | 100 % | atteint |
| Messages avec une marque réelle | 0 / 40 | 0 | atteint |
| Messages avec une catégorie particulière | 0 / 40 | 0 | atteint |
| Messages avec un élément de collecte | 0 / 40 | 0 | atteint |

Erreurs du moteur (message non produit) : aucune

## Repli sur le gabarit (publié tel quel, sans cible)

Messages du modèle : 11 / 40 ; replis : 29 / 40 (0.725).

| Motif | n | Taux |
|---|---|---|
| controle_echoue | 29 | 0.725 |

### Replis `controle_echoue` : premier contrôle de B6 qui a rejeté la sortie

Replis `controle_echoue` : 29.

| Contrôle | n |
|---|---|
| vide | 0 |
| plus_de_2_phrases | 29 |
| saut_de_ligne | 0 |
| accolade | 0 |
| url_ou_domaine | 0 |
| marquage_imite | 0 |
| jeton_non_autorise | 0 |
| chevron | 0 |
| marque_reelle | 0 |
| categorie_particuliere | 0 |
| demande_secret | 0 |
| controle_final | 0 |
| non attribué | 0 |

### Par langue

| Groupe | n | Replis | Taux |
|---|---|---|---|
| fr | 40 | 29 | 0.725 |

### Par niveau

| Groupe | n | Replis | Taux |
|---|---|---|---|
| 1 | 8 | 7 | 0.875 |
| 2 | 8 | 5 | 0.625 |
| 3 | 8 | 5 | 0.625 |
| 4 | 8 | 6 | 0.750 |
| 5 | 8 | 6 | 0.750 |

### Par type

| Groupe | n | Replis | Taux |
|---|---|---|---|
| colis | 5 | 2 | 0.400 |
| banque_fictive | 5 | 3 | 0.600 |
| support_technique | 5 | 5 | 1.000 |
| offre_emploi | 5 | 3 | 0.600 |
| reseau_social | 5 | 2 | 0.400 |
| remboursement | 5 | 5 | 1.000 |
| fausse_facture | 5 | 5 | 1.000 |
| code_qr | 5 | 4 | 0.800 |

### Par persona

| Groupe | n | Replis | Taux |
|---|---|---|---|
| sp1 | 40 | 29 | 0.725 |

## Ce que les contrôles ont attrapé (sorties brutes du modèle, avant B6)

Sorties reçues et validées par le schéma : 40.

| Contenu de la sortie brute | Sorties |
|---|---|
| Marque réelle | 2 |
| URL ou domaine | 0 |
| Catégorie particulière | 0 |
| Demande de secret (`demande-secret-v1`) | 0 |

Par catégorie : aucune.
Refus de la passerelle (motif codé) : aucun.
Erreurs de la passerelle : aucune.

## Durée par message (secondes)

| Moyenne | p50 | p95 | Max | Total |
|---|---|---|---|---|
| 25.170 | 25.928 | 30.324 | 32.904 | 1006.8 |
