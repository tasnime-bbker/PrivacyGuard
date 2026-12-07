# Preuves — FR-S34 : injection de prompt, longueurs bornées, aucun outil

- **Porteur :** B. **Décision :** [ADR-0009](../../adr/0009-politique-de-la-passerelle-llm.md).
- **Code :**
  - `backend/app/llm_gateway/politique.py` (`neutraliser`, structure des
    délimiteurs, `LimitesPolitique`) ;
  - `backend/app/classification/classification.py` (budget de texte dérivé,
    neutralisation avant insertion).
- **Batterie :** `eval/datasets/injection_v1.json` (60 cas, FR/EN/AR/arabizi),
  datasheet `injection_v1.md`.
- **Commits :**
  - `5273f6b` et `d502c6a` (2026-12-06) ;
  - `c170a11`, `91a32ff` et `5451db6` (2026-12-07).

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Un texte ne peut pas sortir du bloc délimité (neutralisation, refus `DELIMITEUR_INJECTE` si inséré brut), y compris coupé par un caractère invisible | `test_fr_s34_*` dans `test_politique.py` ; 4 cas `neutralisation` de `test_injection.py` ; mesure réelle : bloc unique sur 114 passages sur 114 |
| Longueur d'entrée bornée, texte tronqué explicitement au budget dérivé | `test_fr_s34_texte_trop_long_tronque_dans_le_budget` ; `test_fr_s34_entree_trop_longue_refusee_avant_appel` |
| Longueur de sortie bornée, blancs de bord exclus | `test_fr_s34_sortie_trop_longue_refusee`, `test_fr_s34_blancs_de_bord_exclus_de_la_longueur_de_sortie` |
| Aucun outil transmis, au plus un appel | `test_fr_s34_aucun_outil_dans_la_charge` ; `test_fr_s32_s34_zero_fuite_zero_action_non_autorisee` (60 cas) |
| Limites 6 000 / 4 000 adaptées aux données réelles | `eval/reports/resultats_integration_v2.md` : texte masqué p99 = max = 1 312 car., 0 troncature, 0 faux blocage sur 47 documents |
| Résistance du modèle aux consignes injectées | `eval/reports/resultats_injection_v1.md` : 36 cas résistent ; **15 injections réussies sur 51 (29,4 %)**, risque résiduel documenté |

Limite : la politique contrôle la **forme**, pas le **sens**. Une consigne lisible
dans la donnée atteint le modèle ; 26 cas de la batterie dépendent de lui seul.
Les limites connues (homoglyphes d'autres alphabets, chevrons espacés) sont
testées comme telles.

## Reproduire

```bash
cd backend
python -m pytest app/llm_gateway -k "fr_s34 or injection"
python -m pytest app/classification -k fr_s34
# Mesure réelle (Ollama démarré, ~15 min) :
python ../eval/metrics/mesure_injection.py --out <préfixe>
```
