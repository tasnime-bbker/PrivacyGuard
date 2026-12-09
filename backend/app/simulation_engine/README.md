# app.simulation_engine — Moteur de simulation d'hameçonnage

**Propriétaire : B.** Chantier B6, module 2. Exigences : FR-P04, FR-P05, FR-P06,
FR-P07, FR-P09, FR-P10 (bonus). Contrat : I-12.

Le moteur produit des messages d'entraînement à partir de la persona **masquée** :
il ne voit jamais une valeur réelle. Le message vient d'un gabarit ; le modèle,
appelé seulement par `app.llm_gateway`, n'en rédige que l'objet et une accroche
bornés. Si le modèle échoue ou si un contrôle refuse sa sortie, le message reste
100 % gabarit avec un motif de repli codé. Le débrief et la difficulté adaptative
n'utilisent que des codes, sans modèle ni texte libre. La livraison, le consentement, les
événements et l'interface relèvent de C ; le Guardian et la route relèvent de A.

## Utilisation

```python
from app.persona.vue_masquee import vue_masquee
from app.contracts_models.simulation import DebriefOutcome
from app.simulation_engine import (assembler, construire_debrief, generer_depuis_gabarit,
                                   niveau_suivant, selectionner)

types = selectionner(vue_masquee(fiche), attributs_coches, 3, scores=scores_b5)
message = generer_depuis_gabarit(user_id, types[0], 3, "fr",
                                 simulation_id="sim-…", jetons_autorises=jetons)
# à l'envoi, par A ou C, valeurs en mémoire :
envoi = assembler(message, valeurs, lien_page_entrainement)

# après l'issue (codes seulement) :
debrief = construire_debrief(message, DebriefOutcome.signale)            # par événement
debrief = construire_debrief(message, DebriefOutcome.clique, coches)     # cases cochées
niveau = niveau_suivant(historique_des_issues, niveau_actuel)
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `gabarits/simulation_fr.json`, `simulation_en.json` | 8 types × 5 niveaux, bandeau, 8 organismes fictifs ; version `simulation-v1`, empreintes gelées |
| `donnees/marques_reelles_v1.json` | Liste d'exclusion FR-P05 (139 noms et leurs domaines), gelée |
| `gabarits.py` | Chargement et empreinte des gabarits |
| `marques.py` | Normalisation et contrôle des marques réelles (règles dans le docstring) |
| `selection.py` | Types utilisables : jetons présents et cochés, conditions, tri par score B5 |
| `moteur.py` | Message d'un gabarit : marqueur, bandeau, indices, contrôle final |
| `generation.py` | Objet et accroche par le modèle, contrôles des deux champs (`motif_rejet_champs` nomme le premier qui échoue), repli codé sur le gabarit |
| `controles.py` | Contrôle final : contrat, marques réelles, catégories particulières (FR-S61) |
| `assemblage.py` | Remplacement local des jetons et du lien à l'envoi ; refus codés |
| `debrief.py` | Débrief FR-P09 : états des indices (événement ou cases cochées), recommandations de la table figée `debrief-v1` |
| `adaptation.py` | Difficulté adaptative FR-P10 : `niveau_suivant`, fonction pure bornée à 1-5 |

## Garanties vérifiées par les tests

- **Marquage (critère 100 %)** : les 80 messages (8 × 5 × 2) portent l'en-tête
  `X-PrivacyGuard-Simulation` = `simulation_id` et le bandeau en première ligne,
  avant et après `assembler`.
- **Aucune collecte (critère 0, part de B6)** : aucun champ de saisie, aucun
  `mailto:`, aucune URL hormis `{lien_entrainement}`.
- **Aucune marque réelle** : chaque texte de gabarit et les 8 organismes fictifs
  passent le contrôle ; homoglyphes, caractères invisibles et contrefaçons visuelles
  sont repérés.
- **Aucune catégorie particulière** : détecteur FR-S61 de B4 sur chaque texte.
- **Jamais de tiers** : aucun `<OTHER_…>` ; harcèlement, réputation et relations
  n'influencent jamais la sélection.
- **Rien dans les journaux** : `assembler` ne journalise ni n'affiche rien et ne
  cite aucune valeur dans ses erreurs ; `generer_message` ne journalise que le
  motif codé ; `construire_debrief` et `niveau_suivant` ne journalisent rien.
- **Génération sûre** : 60 cas d'injection nommés (44 sorties hostiles du modèle et
  16 personas falsifiées) finissent tous en repli, sans fuite. Les messages générés
  sont marqués à 100 % (160 messages, succès et repli).
- **Débrief fidèle (FR-P09)** : mêmes indices, même ordre et mêmes plages que le
  message, contrat I-12 valide sur les 80 messages gabarits × 3 issues × 3 formes
  de cochage et sur des messages générés. Un indice coché absent du message est
  refusé.
- **Aucun texte libre** : l'issue et les cases cochées sont des codes pris sans
  conversion de type ; tout autre contenu est refusé (`ValueError`).
- **Recommandations figées** (`debrief-v1`) : codes de B7 seulement, sans doublon,
  ordre fixe (`verifier_par_canal_officiel`, puis selon l'issue, puis après un clic
  les blocs identifiants, paiement et appareil). Elles ne dépendent que de l'issue
  et des indices du message.
- **Adaptation bornée (FR-P10)** : deux « signale » de suite à la fin → +1 ; un
  « clique » en dernier → −1 ; sinon inchangé ; toujours entre 1 et 5.

## Résultats de la mesure réelle

Une seule exécution, avec des critères fixés à l'avance
(`eval/reports/preenregistrement_simulation_v1.md`) : 200 messages (8 types ×
5 niveaux × 5 profils fictifs ; 120 en français, 80 en anglais), modèle local
`qwen2.5:7b`. Rapport : `eval/reports/resultats_simulation_v1.md`.

| Critère | Résultat | Cible |
|---|---|---|
| Messages marqués (en-tête et bandeau, avant et après `assembler`) | **200 / 200** | 100 % |
| Messages au bon format (contrat I-12) | **200 / 200** | 100 % |
| Messages avec une vraie marque | **0** | 0 |
| Messages avec un sujet sensible | **0** | 0 |
| Messages avec un champ de saisie ou un lien de collecte | **0** | 0 |

Les cinq critères sont atteints. Les contrôles ont servi : 6 textes bruts du modèle
citaient une vraie marque, et aucun n'est arrivé dans un message.

**Limite principale : 147 replis sur 200** (73,5 %, 90 % en anglais). Seuls
53 messages contiennent un texte du modèle. Sur un diagnostic de 40 messages
(`eval/reports/diagnostic_simulation_v1_replis.md`, hors critères, français
seulement), **les 29 replis viennent tous de la règle « plus de deux phrases »**.
Amélioration possible dans une version suivante : demander **une seule phrase** au
modèle. Ce changement doit être mesuré à part, avec un nouveau pré-enregistrement.

Décision complète : [ADR-0013](../../../docs/adr/0013-moteur-de-simulation.md).

## Limites

- Génération par le modèle (`generer_message`) : seulement l'objet (une ligne,
  90 caractères au plus) et une accroche (une ou deux phrases, 300 caractères au
  plus), insérée après la salutation du gabarit. L'objet du gabarit est gardé s'il
  porte un indice. En cas d'échec, le message est celui du gabarit et
  `fallback_reason` vaut `indisponible`, `politique_refusee`, `sortie_non_conforme`
  ou `controle_echoue`. Il n'y a ni reprise ni exception vers l'appelant.
- Règle `demande-secret-v1` (demande de mot de passe, de code ou de numéro de
  carte, en FR et en EN) volontairement large : un faux positif ne fait que
  déclencher le repli.
- Persona invalide (autre chose qu'une `PersonaMasquee`, code hors vocabulaire,
  jeton hors format `<USER_…>`) : le modèle n'est jamais appelé. Aux niveaux 1-2,
  le repli `controle_echoue` s'applique ; aux niveaux 3-5, `ValueError` est levée,
  car le niveau ne change jamais en silence.
- Les tests utilisent un faux modèle ; le vrai modèle n'a servi qu'à la mesure
  ci-dessus et au diagnostic.
- Rien n'est branché dans l'application : autorisation dans le Guardian, route,
  envoi, bandeau, page d'entraînement, débrief et tests dans la CI relèvent de A et
  C (liste dans l'ADR-0013).
- Difficulté adaptative : le lien avec le profil du Tutor n'est pas fait ;
  l'appelant fournit l'historique des issues et le niveau courant.
- Débrief en codes seulement : les phrases (états, recommandations) sont rendues
  par C.
- FR et EN ; l'arabe est reporté.
- Contrôle des marques limité à la liste v1 ; audit automatique, sans relecture
  humaine.
