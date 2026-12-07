# app.simulation_engine — Moteur de simulation d'hameçonnage

**Propriétaire : B.** Chantier B6, module 2. Exigences : FR-P04, FR-P05, FR-P06,
FR-P07, FR-P09 ; FR-P10 en fin de chantier. Contrat : I-12.

Le moteur produit des messages d'entraînement à partir de la persona **masquée** :
il ne voit jamais une valeur réelle. Le message vient d'un gabarit ; le modèle,
appelé seulement par `app.llm_gateway`, n'en rédige que l'objet et une accroche
bornés. Si le modèle échoue ou si un contrôle refuse sa sortie, le message reste
100 % gabarit avec un motif de repli codé. La livraison, le consentement, les
événements et l'interface relèvent de C ; le Guardian et la route relèvent de A.

## Utilisation

```python
from app.persona.vue_masquee import vue_masquee
from app.simulation_engine import assembler, generer_depuis_gabarit, selectionner

types = selectionner(vue_masquee(fiche), attributs_coches, 3, scores=scores_b5)
message = generer_depuis_gabarit(user_id, types[0], 3, "fr",
                                 simulation_id="sim-…", jetons_autorises=jetons)
# à l'envoi, par A ou C, valeurs en mémoire :
envoi = assembler(message, valeurs, lien_page_entrainement)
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
| `generation.py` | Objet et accroche par le modèle, contrôles des deux champs, repli codé sur le gabarit |
| `controles.py` | Contrôle final : contrat, marques réelles, catégories particulières (FR-S61) |
| `assemblage.py` | Remplacement local des jetons et du lien à l'envoi ; refus codés |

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
  cite aucune valeur dans ses erreurs.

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
- Tests avec un faux modèle seulement : la mesure réelle sur 200 messages est
  prévue en phase 4.
- FR et EN ; l'arabe est reporté.
- Contrôle des marques limité à la liste v1 ; audit automatique, sans relecture
  humaine.
