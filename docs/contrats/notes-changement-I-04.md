# Notes de changement de contrat — I-04 (consentement) et CI backend

- **Émetteur** : Membre B (chantier B0 — politique de la passerelle LLM, ADR-0009).
- **Destinataires** : Membre A (I-04, `services/api`, CI) ; Membre C pour le point 3.
- **Statut** : proposition. Rien de ce qui suit n'a été modifié par B hors de son
  périmètre ; la politique fonctionne aujourd'hui avec un fournisseur bouchon.
- **Exigences** : FR-S32 (cloud fermé sans consentement), FR-S34, FR-S36.

## 1. Exposer `has_consent(user_id, scope) -> bool` et ajouter la portée `cloud_llm`

**Constat.** La passerelle (`backend/app/llm_gateway/politique.py`) refuse toute
destination `cloud` sans consentement explicite de portée `"cloud_llm"`. Elle
attend un fournisseur conforme au protocole `FournisseurConsentement` :

```python
def has_consent(user_id: str, scope: str) -> bool: ...
```

Aujourd'hui aucune implémentation n'existe côté A : `services/api/consent.py`
est un squelette (`grant`/`revoke` lèvent `NotImplementedError`) et les
consentements de session de `main.py` ne connaissent que les portées
`cloud_archive`, `email_checks`, `social_scrape`, `discovery`. La passerelle
utilise donc `consentement_refuse` (renvoie toujours `False`) : **le cloud est
fermé par construction**, ce qui est le comportement voulu tant que I-04 n'est
pas livré.

**Demande à A.**
1. Exposer une fonction pure `has_consent(user_id: str, scope: str) -> bool`
   (sans effet de bord, sans journaliser de donnée personnelle), qui renvoie
   `False` pour une portée inconnue ou un consentement révoqué/expiré.
2. Ajouter la portée `"cloud_llm"` à l'énumération des portées, avec son libellé
   de recueil (finalité : envoi d'un texte **déjà masqué** à un modèle distant).
3. Aucune modification de la passerelle n'est nécessaire ensuite : l'appelant
   passe `consentement=has_consent` à `interroger_modele(...)`.

**Note.** Même avec consentement, la destination `cloud` lève aujourd'hui
`DestinationNonConfiguree` : aucun transport distant n'existe (voir ADR-0009,
qui corrige ADR-0002 sur ce point).

## 2. Ajouter `llm_gateway` et `classification` au job CI `backend`

**Constat.** `.github/workflows/ci.yml`, job `backend`, ne lance que
`app/risk/tests` et `app/integration/tests` (hors `test_chaine.py`). Les suites
`app/llm_gateway/tests` (87 tests) et `app/classification/tests` (20 tests) ne
tournent pas en CI, alors qu'elles portent les garanties FR-S32/S33/S34/S36.

**Demande à A** (propriétaire de la CI) : ajouter une étape, **invocation
séparée** (des noms de fichiers de test existent en double entre paquets) :

```yaml
      - name: Tests llm_gateway + classification (pytest)
        working-directory: backend
        run: |
          python -m pytest app/llm_gateway/tests
          python -m pytest app/classification/tests
```

Ces suites n'ont besoin que de `pydantic` (déjà dans `requirements.txt`) et ne
contactent aucun modèle (transport simulé). Les deux tests de dérive qui
comparent la politique au masquage utilisent `importorskip("rapidfuzz")` : ils
sont **sautés** en CI standard (pile de masquage différée, ADR-0005) et
s'exécutent en local.

## 3. Docstring de `MaskedDocument` (contrat à trois propriétaires A+B+C)

**Constat.** La docstring de `MaskedDocument` donne l'exemple de jeton
`"[EMAIL_1]"`, alors que le format réel (`app.masking.masking._token_for`) est
`<USER_EMAIL>`, `<USER_EMAIL_2>`, `<OTHER_PERSON_1>`, etc. Cette docstring est
exportée dans `contracts/jsonschema/masked_document.v1.json` (champ
`description`) : la corriger change le schéma publié, et
`test_committed_schemas_are_up_to_date` l'exige.

**Proposition.** Remplacer l'exemple par `"<USER_EMAIL>"` et renvoyer vers
`app.masking.masking._token_for`, puis régénérer le schéma (changement de
description uniquement, aucune règle de validation modifiée). En attendant
l'accord de A et C, B a seulement ajouté un commentaire de code au-dessus de la
classe.

**Point lié (pour décision, non proposé ici).** Le motif `PHONE_RE` du contrat
(≥ 7 chiffres) rejette une date ISO seule (`AAAA-MM-JJ`) comme un téléphone ;
`JJ/MM/AAAA` n'est pas rejetée (vérifié sur des chaînes synthétiques). Conséquence :
un `MaskedDocument` contenant une date ISO est refusé par le contrat avant même
la passerelle. La politique de la passerelle exclut
explicitement les dates plausibles ; les validateurs du contrat ne sont pas
touchés.
