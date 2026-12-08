# Preuves — FR-S32 : politique d'appel au LLM, aucune PII en clair, cloud sous consentement

- **Porteur :** B. **Décision :** [ADR-0009](../../adr/0009-politique-de-la-passerelle-llm.md).
- **Code :** `backend/app/llm_gateway/politique.py` (`verifier_entree`,
  `verifier_destination`), appliqué par `passerelle.py`.
- **Commits :**
  - `5273f6b` (2026-12-06) : politique ;
  - `3d122d2` (2026-12-06) : détection IBAN ;
  - `c170a11` (2026-12-07) : forme de contrôle normalisée ;
  - `8968c53` (2026-12-07) : la catégorie inventée n'est plus journalisée.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Refus d'une PII de forme fixe en clair (e-mail, téléphone hors dates, IBAN), y compris déguisée (invisibles, pleine chasse) | tests `test_fr_s32_*` de `backend/app/llm_gateway/tests/test_politique.py` |
| Refus d'un jeton hors du format du masquage, sans appel au modèle | `test_politique.py` ; `test_injection.py` : 6 cas `entree`, refusés **sans appel** |
| Motif codé, aucune valeur dans le message ni le journal | `test_fr_s32_motif_code_sans_contenu`, `test_fr_s32_s34_zero_fuite_zero_action_non_autorisee` (60 cas) |
| Cloud fermé sans utilisateur et consentement `cloud_llm` ; aucun transport même consenti | `test_fr_s32_cloud_*` |
| Limite documentée : un nom en clair traverse la politique | `test_fr_s32_limite_un_nom_en_clair_traverse_la_politique`, `test_fr_s32_limite_homoglyphe_cyrillique_non_ramene` |
| Aucun refus à tort sur données réelles | `eval/reports/resultats_integration_v2.md` : 0 refus, 0 faux blocage sur 47 documents |

Au 2026-12-07, 176 tests de `llm_gateway` et `classification` portent `fr_s32` dans
leur nom (un même test peut porter plusieurs exigences).

## Reproduire

```bash
cd backend
python -m pytest app/llm_gateway -k fr_s32
python -m pytest app/classification -k fr_s32
```

Mesures : `eval/reports/resultats_injection_v1.md` et
`eval/reports/resultats_integration_v2.md`, toutes deux du 2026-12-07, mesurées
au commit `5451db6`.
