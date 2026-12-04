# PrivacyGuard AI — Extension Navigateur Manifest V3 (C4)

## Garanties de confidentialité (FR-F09 / FR-F10)
- Permissions minimisées (`activeTab` uniquement, aucun accès historique ni cookies).
- Le script de contenu [content.ts](src/content.ts) extrait **exclusivement** la structure des champs (`name`, `label`, `type`, `required`, `autocomplete`, `checked` initial).
- Les propriétés `.value` ne sont jamais lues, sérialisées ni transmises.

## Compilation & chargement non empaqueté (Chrome / Edge)
```bash
cd apps/extension
npm install
npm run build
```
1. Ouvrir `chrome://extensions` ou `edge://extensions`.
2. Activer le **Mode développeur**.
3. Cliquer sur **Charger l'extension non empaquetée** et sélectionner le dossier `apps/extension`.
