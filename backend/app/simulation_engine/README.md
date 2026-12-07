# app.simulation_engine — Moteur de simulation d'hameçonnage

**Propriétaire : B.** Chantier B6, module 2. Exigences : FR-P04, FR-P05, FR-P06,
FR-P07, FR-P09 ; FR-P10 en fin de chantier. Contrat : I-12
([notes](../../../docs/contrats/notes-changement-I-12.md)).

Le moteur produit des messages d'entraînement à partir de la persona **masquée** :
il ne voit jamais une valeur réelle. La livraison, le consentement, les événements
et l'interface relèvent de C ; le Guardian et la route relèvent de A.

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

- Phase 1 : gabarits seuls, aucun appel au modèle.
- FR et EN ; l'arabe est reporté.
- Contrôle des marques limité à la liste v1 ; audit automatique, sans relecture
  humaine.
