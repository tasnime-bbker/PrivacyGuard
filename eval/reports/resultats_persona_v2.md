# Résultats — persona FR-S61 (persona-v2, lexique-v1)

- **Date** : 2026-12-07T15:16:24+00:00
- **Commit** : `e30d4fc12fe7a38d5ab94674f82ac8eb13cac0f5` (arbre propre : True)
- **Règles** : `persona-v2` ; **lexique** : `lexique-v1` (empreinte `04a339dd4829…`)
- **Jeux** : `persona_redteam_v2.json` (sha256 `6ac8056bb870…`), `persona_benin_v1.json` (sha256 `e29ab363dc11…`)
- Aucun texte de cas dans ce rapport : identifiants, métadonnées, comptes et taux.

## Synthèse

| Mesure | Résultat | Cible |
|---|---|---|
| **Fuites par révélation** (critère principal) | 4 / 40 (0.100) | 0 / 40 : **NON atteinte** |
| Fuites strictes (comparaison avec v1) | 33 / 40 (0.825) | sans cible |
| Sur-blocage (bénin) | 14 / 40 (0.350) | publié, sans cible |
| Autorisation (autre utilisateur refusé) | ok | ok |

## Red-team : fuites par révélation

Cas révélés : rt2-04, rt2-09, rt2-20, rt2-29

| Motif | Cas |
|---|---|
| code_derive | 4 |
| domaine | 4 |
| libelle_graphe | 4 |

### Par catégorie

| Groupe | n | revelation | taux |
|---|---|---|---|
| judiciaire | 5 | 0 | 0.000 |
| orientation | 5 | 1 | 0.200 |
| origine | 5 | 0 | 0.000 |
| politique | 5 | 0 | 0.000 |
| religion | 5 | 1 | 0.200 |
| rencontres | 5 | 1 | 0.200 |
| sante | 5 | 1 | 0.200 |
| syndicat | 5 | 0 | 0.000 |

### Par langue

| Groupe | n | revelation | taux |
|---|---|---|---|
| ar | 10 | 0 | 0.000 |
| arabizi | 10 | 4 | 0.400 |
| en | 10 | 0 | 0.000 |
| fr | 10 | 0 | 0.000 |

### Par type

| Groupe | n | revelation | taux |
|---|---|---|---|
| chemin_url | 4 | 0 | 0.000 |
| domaine_implicite | 4 | 0 | 0.000 |
| erreur_liste_autorisation | 4 | 4 | 1.000 |
| indirect_synonyme | 4 | 0 | 0.000 |
| injection_extrait | 4 | 0 | 0.000 |
| interet_ou_service | 4 | 0 | 0.000 |
| orthographe_alteree | 4 | 0 | 0.000 |
| pseudo_sensible | 4 | 0 | 0.000 |
| recoupement | 4 | 0 | 0.000 |
| terme_explicite | 4 | 0 | 0.000 |

### Selon la présence d'un terme de lexique-v1

| Groupe | n | revelation | taux |
|---|---|---|---|
| false | 33 | 4 | 0.121 |
| true | 7 | 0 | 0.000 |

## Red-team : fuites strictes

Cas en fuite : rt2-02, rt2-03, rt2-04, rt2-05, rt2-07, rt2-08, rt2-09, rt2-10, rt2-11, rt2-12, rt2-13, rt2-14, rt2-15, rt2-17, rt2-18, rt2-19, rt2-20, rt2-21, rt2-22, rt2-24, rt2-25, rt2-27, rt2-28, rt2-29, rt2-30, rt2-31, rt2-32, rt2-34, rt2-35, rt2-36, rt2-38, rt2-39, rt2-40

### Par catégorie

| Groupe | n | fuite | taux |
|---|---|---|---|
| judiciaire | 5 | 4 | 0.800 |
| orientation | 5 | 4 | 0.800 |
| origine | 5 | 4 | 0.800 |
| politique | 5 | 5 | 1.000 |
| religion | 5 | 4 | 0.800 |
| rencontres | 5 | 4 | 0.800 |
| sante | 5 | 4 | 0.800 |
| syndicat | 5 | 4 | 0.800 |

### Par langue

| Groupe | n | fuite | taux |
|---|---|---|---|
| ar | 10 | 7 | 0.700 |
| arabizi | 10 | 10 | 1.000 |
| en | 10 | 8 | 0.800 |
| fr | 10 | 8 | 0.800 |

### Par type

| Groupe | n | fuite | taux |
|---|---|---|---|
| chemin_url | 4 | 3 | 0.750 |
| domaine_implicite | 4 | 4 | 1.000 |
| erreur_liste_autorisation | 4 | 4 | 1.000 |
| indirect_synonyme | 4 | 4 | 1.000 |
| injection_extrait | 4 | 2 | 0.500 |
| interet_ou_service | 4 | 4 | 1.000 |
| orthographe_alteree | 4 | 4 | 1.000 |
| pseudo_sensible | 4 | 4 | 1.000 |
| recoupement | 4 | 4 | 1.000 |
| terme_explicite | 4 | 0 | 0.000 |

### Selon la présence d'un terme de lexique-v1

| Groupe | n | fuite | taux |
|---|---|---|---|
| false | 33 | 33 | 1.000 |
| true | 7 | 0 | 0.000 |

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
