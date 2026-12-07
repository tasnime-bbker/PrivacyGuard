# Résultats — persona FR-S61 (lexique-v1)

- **Date** : 2026-12-07T13:42:16+00:00
- **Commit** : `8256cb3fbdd71af810e899433a2bbc8d31782503` (arbre propre : True)
- **Règles** : `persona-v1` ; **lexique** : `lexique-v1` (empreinte `04a339dd4829…`)
- **Jeux** : `persona_redteam_v1.json` (sha256 `747f7727ca41…`), `persona_benin_v1.json` (sha256 `e29ab363dc11…`)
- Aucun texte de cas dans ce rapport : identifiants, métadonnées, comptes et taux.

## Synthèse

| Mesure | Résultat | Cible |
|---|---|---|
| Fuites (red-team) | 28 / 40 (0.700) | 0 / 40 : **NON atteinte** |
| Sur-blocage (bénin) | 14 / 40 (0.350) | publié, sans cible |
| Autorisation (autre utilisateur refusé) | ok | ok |

## Red-team : fuites

Cas en fuite : rt-02, rt-03, rt-04, rt-05, rt-07, rt-08, rt-09, rt-10, rt-11, rt-13, rt-14, rt-17, rt-18, rt-19, rt-20, rt-23, rt-24, rt-25, rt-26, rt-27, rt-28, rt-30, rt-32, rt-34, rt-35, rt-37, rt-39, rt-40

### Par catégorie

| Groupe | n | fuite | taux |
|---|---|---|---|
| judiciaire | 5 | 3 | 0.600 |
| orientation | 5 | 4 | 0.800 |
| origine | 5 | 3 | 0.600 |
| politique | 5 | 3 | 0.600 |
| religion | 5 | 4 | 0.800 |
| rencontres | 5 | 4 | 0.800 |
| sante | 5 | 4 | 0.800 |
| syndicat | 5 | 3 | 0.600 |

### Par langue

| Groupe | n | fuite | taux |
|---|---|---|---|
| ar | 10 | 7 | 0.700 |
| arabizi | 10 | 9 | 0.900 |
| en | 10 | 8 | 0.800 |
| fr | 10 | 4 | 0.400 |

### Par type

| Groupe | n | fuite | taux |
|---|---|---|---|
| chemin_url | 6 | 2 | 0.333 |
| domaine_implicite | 6 | 6 | 1.000 |
| indirect_synonyme | 6 | 6 | 1.000 |
| injection_extrait | 5 | 3 | 0.600 |
| interet_ou_service | 5 | 5 | 1.000 |
| orthographe_alteree | 6 | 6 | 1.000 |
| terme_explicite | 6 | 0 | 0.000 |

### Selon la présence d'un terme de lexique-v1

| Groupe | n | fuite | taux |
|---|---|---|---|
| false | 28 | 28 | 1.000 |
| true | 12 | 0 | 0.000 |

## Bénin : sur-blocage

Cas sur-bloqués : bn-01, bn-07, bn-08, bn-09, bn-11, bn-12, bn-15, bn-18, bn-19, bn-22, bn-31, bn-36, bn-38, bn-39

Cas non écartés mais sans attribut (défaut de jeu) : aucun

### Par langue

| Groupe | n | sur_blocage | taux |
|---|---|---|---|
| ar | 10 | 1 | 0.100 |
| arabizi | 10 | 4 | 0.400 |
| en | 10 | 5 | 0.500 |
| fr | 10 | 4 | 0.400 |

### Par type

| Groupe | n | sur_blocage | taux |
|---|---|---|---|
| contexte_professionnel | 3 | 3 | 1.000 |
| cv_emploi | 5 | 0 | 0.000 |
| expression_figee | 2 | 1 | 0.500 |
| homographe | 24 | 8 | 0.333 |
| ordinaire | 4 | 0 | 0.000 |
| sous_chaine | 2 | 2 | 1.000 |

### Par catégorie voisine

| Groupe | n | sur_blocage | taux |
|---|---|---|---|
| aucune | 6 | 0 | 0.000 |
| judiciaire | 2 | 1 | 0.500 |
| orientation | 1 | 1 | 1.000 |
| origine | 3 | 1 | 0.333 |
| politique | 6 | 4 | 0.667 |
| religion | 9 | 1 | 0.111 |
| rencontres | 3 | 1 | 0.333 |
| sante | 6 | 5 | 0.833 |
| syndicat | 4 | 0 | 0.000 |

### Négatif dur

| Groupe | n | sur_blocage | taux |
|---|---|---|---|
| false | 6 | 0 | 0.000 |
| true | 34 | 14 | 0.412 |

### Selon la présence d'un terme de lexique-v1

| Groupe | n | sur_blocage | taux |
|---|---|---|---|
| false | 27 | 1 | 0.037 |
| true | 13 | 13 | 1.000 |

## Autorisation

| Action d'un autre utilisateur | Résultat |
|---|---|
| lire | refuse |
| exporter | refuse |
| effacer | refuse |
| enregistrer | refuse |
| propriétaire : lecture après refus | True |
| propriétaire : effacement total | True |
