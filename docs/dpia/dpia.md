# DPIA Simplifiée & Registre de Traitements (C8)

## Minimisation & Garanties techniques (C0–C8)
1. **C1 Lettres RGPD/INPDP** : Assemblage local par templates Jinja2 ; aucun envoi sans confirmation explicite tracée dans `pg_audit_logs` (`FR-S84`).
2. **C2 Signalements & Preuves** : Validation humaine obligatoire (`FR-S103`) ; annuaire de destinataires vérifiés et datés (`FR-S101`).
3. **C3/C4 Analyseur & Extension MV3** : Aucune valeur saisie dans les formulaires n'est lue, transmise ou stockée (`FR-F10`).
4. **C5 Tuteur** : Catalogue sourcé et daté (`FR-T03`) ; assistant RAG citant ses sources et refusant le hors-périmètre (`FR-T06`).
5. **C6 Simulation** : Consentement séparé, majorité vérifiée, zéro donnée collectée sur la landing page.
6. **C7 Fraude** : Option « Ne pas conserver » (`do_not_keep`) activée par défaut (`FR-D11`) ; aucun lien ouvert dans le navigateur (`FR-D14`).
