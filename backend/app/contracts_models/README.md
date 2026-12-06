# backend/app/contracts_models/ — Contrats de données (pydantic v2)

**Propriétaire : B.** Frontière de confiance entre les chantiers : toute donnée
qui circule entre services est validée par ces modèles. Validation **stricte**
(aucune coercition de type) et champs inconnus **interdits**.

## Modèles

| Modèle | Rôle |
|---|---|
| `RawCapture` | Capture brute (page/enregistrement) avant analyse. |
| `Finding` | Trouvaille dérivée d'une capture ; extrait **toujours masqué**. |
| `MaskedDocument` | Document masqué prêt pour le modèle. |
| `VerifiedIdentifier` | Identifiant vérifié de l'utilisateur. |

Énumérations : `CaptureMode`, `FindingCategory`, `Severity`, `FindingStatus`,
`IdentifierKind`. Langue : `Lang` = `fr | ar | en`.

## Garanties notables

- **Un extrait montré ne fuite jamais.** Un validateur refuse tout
  `Finding.masked_excerpt` (et tout `MaskedDocument.text`) contenant un e-mail ou
  un téléphone en clair (voir [`pii.py`](pii.py)).
- **La table jeton → valeur réelle n'est pas sérialisable.** Elle n'est pas un
  champ de `MaskedDocument` ; `extra="forbid"` empêche de l'y glisser.
- **Instants en UTC.** `fetched_at`, `retention_until`, `verified_at` refusent un
  datetime naïf et sont normalisés en UTC ; `retention_until ≥ fetched_at`.
- **Empreintes.** `content_hash` / `capture_hash` doivent être des SHA-256 hex
  (64 caractères minuscules) ; `er.probability ∈ [0, 1]`.

## Export des JSON Schema

Un fichier versionné par modèle dans [`contracts/jsonschema/`](../../../contracts/jsonschema/)
(`raw_capture.v1.json`, `finding.v1.json`, …). Régénérer depuis la racine :

```bash
python backend/app/contracts_models/export_schemas.py
```

## Tests

```bash
cd backend
pip install -r requirements.txt        # ruff inclus
ruff check app/contracts_models
python -m pytest app/contracts_models/tests
```

Les tests couvrent l'aller-retour JSON sans perte, le rejet des valeurs hors
énumération, le rejet d'une probabilité hors bornes, le rejet d'un extrait non
masqué, et la non-sérialisation de la table de correspondance.
