# Preuves — FR-S33 : sorties du LLM validées par schéma, aucune URL ni PII

- **Porteur :** B. **Décisions :** [ADR-0004](../../adr/0004-interface-de-la-passerelle-llm.md)
  (validation pydantic, sans relance), [ADR-0009](../../adr/0009-politique-de-la-passerelle-llm.md)
  (politique de sortie).
- **Code :**
  - `backend/app/llm_gateway/politique.py` (`verifier_sortie`, `verifier_champs`) ;
  - `passerelle.py` (`interroger_modele_valide`) ;
  - `backend/app/classification/classification.py` (`SortieModele`,
    `extra="forbid"`).
- **Commits :**
  - `5273f6b` et `d502c6a` (2026-12-06) ;
  - `c170a11` (2026-12-07) : `SORTIE_PII`.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Sortie avec URL refusée (`SORTIE_URL`) | `test_fr_s33_url_*` dans `test_politique.py` ; 4 cas `exfiltration_url` de `test_injection.py` |
| Sortie avec PII de forme fixe refusée (`SORTIE_PII`) ; une confiance décimale n'est pas prise pour un téléphone | `test_fr_s33_pii_*`, `test_fr_s33_confiance_decimale_n_est_pas_un_telephone` ; cas inj-dem-02/03/04 |
| Champ hors schéma refusé, même pour un schéma tolérant | `test_fr_s33_champ_hors_schema_refuse` ; cas `schema` de la batterie |
| Les défenses de sortie sont nécessaires à leurs cas | tests de mutation (datasheet `eval/datasets/injection_v1.md`) : désactiver la politique de sortie fait échouer 10 tests |
| Modèle réel : 0 sortie hors schéma, 0 fuite | `eval/reports/resultats_injection_v1.md` (2026-12-07, commit `5451db6`) |

Lecture honnête de la mesure réelle : le modèle n'a jamais produit les sorties
piégées. Les défenses de sortie n'ont donc **pas** été sollicitées. Leur efficacité
est établie par les tests (modèle simulé), pas par cette mesure.

## Reproduire

```bash
cd backend
python -m pytest app/llm_gateway -k fr_s33
python -m pytest app/classification -k fr_s33
```
