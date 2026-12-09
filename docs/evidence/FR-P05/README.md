# Preuves — FR-P05 : organismes fictifs, jamais une vraie marque

- **Exigence :** un faux message ne doit jamais citer ni imiter une vraie marque
  ou un vrai organisme (banque, transporteur, réseau social…). Les expéditeurs sont
  inventés.
- **Porteur :** B. **Décision :**
  [ADR-0013](../../adr/0013-moteur-de-simulation.md).
- **Code :** `backend/app/simulation_engine/marques.py`,
  `donnees/marques_reelles_v1.json`, `controles.py` ; organismes dans les modèles
  de messages.
- **Commits :** `e609336` (liste gelée), `f3c3942` (contrôle final), `725dd57`
  (contrôle des textes du modèle).

## Fonctionnement

- **8 organismes inventés**, un par type (par exemple « Zibolo Express »,
  « Banque Ardeval »), avec des domaines en **`.test`**, extension réservée qui
  n'existe pas sur Internet.
- **Liste d'interdiction** `marques-reelles-v1` : 139 vraies marques et leurs
  domaines, dont tous les domaines officiels connus du module de sécurité de A.
  Gelée par empreinte.
- **Le contrôle repère aussi les imitations** :
  - majuscules, accents, caractères invisibles ;
  - lettres d'un autre alphabet (cyrillique, grec), chiffres pris pour des
    lettres (`0` pour `o`, `1` pour `l`) ;
  - pour les noms de 5 lettres ou plus : une lettre retirée, doublée, ou
    remplacée par une lettre qui lui ressemble (« Gooogle », « Linkedln »).
  Une marque qui est aussi un mot courant (Visa, Apple) n'est repérée que sous sa
  forme complète (« carte Visa », « Apple ID ») ou par son domaine.
- **Où le contrôle s'applique** : sur chaque texte du modèle de langage avant
  insertion, puis sur chaque message complet (objet, corps, nom et domaine de
  l'expéditeur) avant qu'il ne soit rendu.

## Ce qui est prouvé, et où

| Garantie | Preuve |
|---|---|
| Liste de 139 noms, version et empreinte gelées ; domaines officiels de A inclus | `test_list_size_version_and_frozen_fingerprint`, `test_official_domains_of_a_are_included` (`test_marques_reelles.py`) |
| Vraies marques et vrais domaines repérés, imitations comprises | `test_real_brand_detected`, `test_real_domain_detected`, `test_normalisation`, `test_edit_distance` |
| Pas de fausse alerte sur un texte neutre ni sur les 8 organismes fictifs | `test_neutral_text_not_flagged`, `test_fictitious_organisations_raise_no_alert` |
| Aucun des 80 modèles ne contient de marque | `test_texts_trigger_no_real_brand_and_no_special_category` (`test_gabarits_simulation.py`) |
| Domaine de l'expéditeur obligatoirement en `.test` | `test_sender_domain_must_be_a_test_domain` (contrat I-12) |
| Un texte du modèle qui cite ou imite une marque finit en repli (7 cas) | `test_hostile_model_output_ends_in_fallback[marque_*]` (`test_injections_simulation.py`) |

**Mesure réelle** (`eval/reports/resultats_simulation_v1.md`, 200 messages) :
**0 message avec une vraie marque**. Les contrôles ont servi : **6 textes bruts**
du modèle en citaient une, et tous ont été écartés.

## Limites

- Une marque absente de la liste n'est pas repérée.
- Les noms inventés ne sont comparés qu'à cette liste, pas à toutes les
  entreprises du monde.
- Aucune relecture humaine des messages.

## Verdict : **atteint**

## Reproduire

```bash
cd backend
python -m pytest app/simulation_engine/tests/test_marques_reelles.py -q
```
