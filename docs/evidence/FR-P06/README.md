# Preuves — FR-P06 : personnalisation par l'IA, sans exposer les données

- **Exigence :** rendre le faux message plus crédible grâce au modèle de langage
  local et aux données de l'utilisateur, sans que ces données soient jamais vues
  par le modèle ni enregistrées.
- **Porteur :** B. **Décision :**
  [ADR-0013](../../adr/0013-moteur-de-simulation.md).
- **Code :** `backend/app/simulation_engine/generation.py` (`generer_message`,
  `motif_rejet_champs`), `assemblage.py` (`assembler`) ; appel au modèle par
  `app.llm_gateway` uniquement.
- **Commits :** `f3c3942` (assemblage), `2df1f4b` (tests écrits avant le code),
  `725dd57` (génération), `68bbd4b` (code du contrôle qui rejette).

## Fonctionnement

1. **Le modèle ne voit que des codes** : type, niveau, langue, catégories de
   services et d'intérêts que l'utilisateur a cochées, et des jetons comme
   `<USER_PERSON>`. Jamais un nom, une adresse, ni un proche.
2. **Il n'écrit que deux champs** : un objet (une ligne, 90 caractères au plus) et
   une accroche (une ou deux phrases, 300 caractères au plus). Le reste vient du
   modèle de message fixe.
3. **12 contrôles**, dans un ordre fixe ; le premier qui échoue est enregistré par
   son code (`plus_de_2_phrases`, `url_ou_domaine`, `marque_reelle`,
   `demande_secret`…). Liste complète dans l'ADR-0013.
4. **Repli** : au moindre problème (modèle absent ou lent, refus de la passerelle,
   format faux, contrôle échoué), le message est le modèle fixe seul, avec un motif
   codé. Ni nouvelle tentative, ni erreur pour l'appelant.
5. **Les vraies valeurs n'arrivent qu'à l'envoi** : `assembler` remplace les
   jetons en mémoire, juste avant la livraison. Il refuse les valeurs de tiers,
   les valeurs manquantes ou contenant un retour à la ligne, et n'écrit rien dans
   les journaux.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| La consigne ne contient que des codes et des jetons autorisés, jamais une valeur, un identifiant ou un proche | `test_prompt_block_holds_only_closed_vocabulary_codes_and_tokens`, `test_prompt_never_carries_values_ids_third_parties_or_excluded_scenarios`, `test_unchecked_services_and_interests_stay_out_of_the_prompt` (`test_generation_llm.py`) |
| Le modèle répond avec exactement deux champs bornés | `test_output_schema_has_exactly_two_bounded_fields` |
| Tout échec du modèle donne le modèle fixe avec un motif codé | `test_fallback_is_pure_template_with_coded_reason`, `test_generation_never_raises_on_model_failure` |
| **60 cas d'attaque** (44 sorties hostiles, 16 profils falsifiés) : tous en repli, sans fuite | `test_injections_simulation.py` (68 tests) |
| Chaque refus porte le code du premier contrôle qui échoue | `test_first_failing_control_is_named`, `test_first_failing_control_wins_in_the_fixed_order` (`test_motifs_rejet.py`) |
| Aucun texte du modèle dans un journal | `test_model_text_never_reaches_a_log` |
| Remplacement local, refus codés, rien journalisé | `test_assembler.py` (21 tests) |

**Mesure réelle** (`eval/reports/resultats_simulation_v1.md`, 200 messages,
`qwen2.5:7b`) : 0 vraie marque, 0 sujet sensible, 0 champ de saisie. Mais
**147 replis sur 200** : seuls **53 messages** contiennent un texte du modèle.

## Limites

- **Le modèle est peu utilisé** : 73,5 % de replis, 90 % en anglais. Sur un
  diagnostic de 40 messages (`eval/reports/diagnostic_simulation_v1_replis.md`,
  hors critères, français seulement), **les 29 replis viennent tous de la règle
  « plus de deux phrases »**. On ne sait pas si les accroches sont trop longues
  ou si le découpage en phrases compte trop large : le texte du modèle n'est
  jamais enregistré.
- **Amélioration possible dans une version suivante** : demander une seule phrase.
  C'est un changement de consigne, à mesurer à part sur une nouvelle exécution.
- La règle sur les demandes de secret est volontairement large : une fausse alerte
  ne fait que provoquer un repli.

## Verdict : **partiel**

La sûreté est atteinte : aucune donnée exposée, rien d'interdit dans les
200 messages. L'apport du modèle reste faible (53 / 200).

## Reproduire

```bash
cd backend
python -m pytest app/simulation_engine/tests/test_generation_llm.py app/simulation_engine/tests/test_injections_simulation.py app/simulation_engine/tests/test_motifs_rejet.py app/simulation_engine/tests/test_assembler.py -q
```
