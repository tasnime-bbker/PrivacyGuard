# Résolution d'entité — PrivacyGuard, chantier B3

- Date : 2026-12-05 11:25
- Utilisateur déclaré : `user_0001` (cible) ; cinq homonymes du même nom
- Fixtures : `fixtures` — 220 paires (capture, utilisateur)
- Méthode : **barème pondéré explicite, aucun modèle** ; décision déterministe

> **Score borné, pas probabilité.** Le score est une somme de poids plafonnée à 1,0 ; il n'est calibré sur rien. 0,80 ne veut pas dire « 80 % de chances ».

## Les deux chiffres qui décident de l'utilité du barème

- **Fausses confirmations sur homonymes : 0** (l'erreur coûteuse — une confirmation à tort peut viser les données d'un tiers ; doit rester à 0).
- **Bande « à revoir » : 23 / 220 (10.5 %)** — la charge humaine. Si elle avale la moitié des vrais signalements, l'utilisateur valide sans lire ; on rediscutera les poids.

## Matrice vérité × décision

Lignes = vérité terrain (`concerns`) ; colonnes = décision du barème.

| vérité \ décision | confirme | a_revoir | rejete | total |
|---|---|---|---|---|
| **user** | 93 | 23 | 0 | 116 |
| **homonym** | 0 | 0 | 104 | 104 |

## Vrais utilisateurs (`concerns = user`)

- Confirmés automatiquement : **93**.
- Soumis à l'utilisateur (« à revoir ») : **23**.
- **Rejetés à tort : 0** (perte de rappel : un vrai signalement écarté).
- Non perdus (confirmés ou à revoir) : **100.0 %**.

## Homonymes (`concerns = homonym`)

- Correctement rejetés : **104** (100.0 %).
- Envoyés en « à revoir » : **0** (charge humaine, mais pas une action à tort).
- **Confirmés à tort : 0**.

## Critères allumés, par classe de vérité

Combien de captures allument chaque critère, selon qu'elles concernent le vrai utilisateur ou un homonyme. Un critère fort doit s'allumer surtout chez `user`.

| Critère | chez `user` | chez `homonym` |
|---|---:|---:|
| address_exact | 43 | 0 |
| city_exact | 93 | 0 |
| email_exact | 23 | 0 |
| employer_exact | 48 | 0 |
| handle_exact | 50 | 0 |
| name_present | 116 | 104 |
| phone_exact | 22 | 0 |
| school_exact | 23 | 0 |

## Portée et limites

- Données **synthétiques** ; un **seul nom partagé** (« Sahar Bougares »). On mesure la désambiguïsation sur ce nom, pas la variété onomastique.
- Les poids sont **posés par raisonnement** puis évalués ici ; ils ne sont pas ajustés automatiquement. Tout changement de poids est une décision documentée.
- Chiffre indicatif d'un **barème**, pas d'un modèle : à confronter plus tard à des **données réelles** (voir ADR-0007).

