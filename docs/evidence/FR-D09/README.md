# Preuves — FR-D09 : recommandations et parcours « j'ai déjà cliqué »

- **Exigence :** des recommandations immédiates, et un parcours pour l'utilisateur qui a
  déjà cliqué ou répondu.
- **Porteur :** B pour les règles et le contrat ; C pour l'affichage.
  **Décision :** [ADR-0010](../../adr/0010-analyse-de-fraude.md).
- **Code :** `backend/app/fraud/recommandations.py` (`immediates`, `deja_clique`,
  `PHRASES`) ; champs `recommendations` et `already_clicked` du contrat I-14
  (`RecommendationCode`).
- **Commits :** `864b3c7` (contrat), `ff3fa0d` (règles), 2026-12-07.

## Fonctionnement

Règles déterministes, à partir du niveau et des signaux :
- **immédiates** : `verifier_par_canal_officiel` à tous les niveaux ; dès `medium`, ne
  pas cliquer ni répondre ; dès `high`, signaler et supprimer ;
- **déjà cliqué** : toujours `surveiller_comptes` ; mot de passe, double
  authentification et sessions si des identifiants sont en jeu ou si le niveau est
  élevé ; banque si un paiement est demandé ; analyse de l'appareil si un lien suspect
  est relevé.

Le contrat ne porte que des **codes**. `PHRASES` donne une phrase française par code ;
C les affiche et les traduit.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Chaque code a une phrase | `test_every_code_has_a_phrase` (`test_fraude_recommandations.py`) |
| Recommandations immédiates par niveau | `test_low_level_only_suggests_checking`, `test_high_and_critical_include_report_and_delete` |
| Parcours « déjà cliqué » jamais vide, adapté aux signaux | `test_already_clicked_never_empty`, `test_credentials_request_leads_to_password_change`, `test_payment_request_leads_to_bank`, `test_link_signal_leads_to_device_scan`, `test_high_level_covers_account_recovery` |
| Présentes dans le verdict de bout en bout | `test_phishing_message`, `test_legitimate_message` (`test_fraude_moteur.py`) |

## Mesure

Aucune : le jeu `fraude_v1` ne mesure pas le texte des recommandations.

## Verdict : **partiel**

Les règles et les codes sont implémentés et testés côté moteur. Le parcours vu par
l'utilisateur (écran, traductions AR et EN) relève de C et n'est pas fait dans cette PR.

## Reproduire

```bash
cd backend
python -m pytest app/fraud/tests/test_fraude_recommandations.py -q
```
