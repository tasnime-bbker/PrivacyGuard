# Datasheet — `fraude_v1.json`

**Propriétaire : B.** Chantier B7, analyse de fraude d'un message suspect (ADR-0010).
Exigences : FR-D13 (évaluation, cible F1 ≥ 0,90), NFR-06 (< 30 s par message) ;
le jeu exerce FR-D05, FR-D07, FR-D08 et FR-D09.

## Objectif

Mesurer la décision « fraude / légitime » du moteur `app.fraud.analyser_message`
(masquage, signaux techniques de `safe_inspect`, un appel au modèle, barème
versionné : v1 à l'origine, v2 pour la mesure du test). La décision binaire est figée
**avant** toute mesure : fraude si score ≥ 50. Classe positive : `fraude`.

Le jeu ne mesure pas la qualité du masquage, ni la corrélation avec l'exposition
(aucun cas ne porte d'identifiant d'utilisateur), ni le texte des recommandations.

## Origine

- **Cas rédigés avec l'assistance d'un agent IA, relus et validés par le membre B.**
- Données **entièrement synthétiques et fictives** :
  - marques inventées (Orvane, Nexalo, Halvia, Quintara, Belvio, Zarkun, Talentia,
    Mizra, Carthéa, Valmora…) ;
  - exception volontaire : **10 cas de fraude** imitent une marque de la liste de
    `safe_inspect` (`OFFICIAL_DOMAINS`, code de A) pour exercer le signal
    `ressemble_marque_connue` ; leurs domaines restent en `.test` ;
  - tous les domaines et adresses sont en `.test` (TLD réservé, RFC 2606) : **aucun
    lien n'est fonctionnel** ;
  - les numéros de téléphone commencent par `00` (après l'indicatif) : non attribués ;
  - aucune personne réelle ; les rares prénoms sont isolés et courants ;
  - les en-têtes des `.eml` sont synthétiques ; `Authentication-Results` y est une
    **déclaration**, jamais vérifiée (comme dans `safe_inspect`).
- Aucune donnée issue des données amont, d'une boîte de réception ou d'un corpus public.

## Composition

160 cas, **80 fraudes / 80 légitimes**.

| | fr | en | ar | arabizi | Total |
|---|---|---|---|---|---|
| Fraude, texte collé | 14 | 14 | 14 | 14 | 56 |
| Fraude, `.eml` | 6 | 6 | 6 | 6 | 24 |
| Légitime, texte collé | 14 | 14 | 14 | 14 | 56 |
| Légitime, `.eml` | 6 | 6 | 6 | 6 | 24 |

Formats : 70 % de texte collé (SMS, WhatsApp, message direct), 30 % de `.eml`.

**Fraudes, par catégorie** : identifiants 25, paiement 16 (faux remboursement,
amende, faux gain, changement de RIB), faux emploi 9, livraison 8, faux support 8,
usurpation d'un proche 4, arnaque sentimentale 4, fraude au président 3,
investissement 3. Difficulté : facile 16, moyen 31, difficile 33.

**Légitimes, par catégorie** : service client 12, notification bancaire 8,
promotion 8, livraison 8, RH 8, administration 8, personnel 8, rendez-vous 8,
sécurité du compte 8, code OTP 4. Difficulté : difficile 42, moyen 24, facile 14.
Les « difficiles » sont des **négatifs durs** : codes OTP, alertes de paiement, promos
avec urgence, réinitialisation de mot de passe demandée, connexion inconnue, avis
d'imposition, messages de RH, argent entre proches.

**Signaux techniques exercés** (étiquette `signaux_attendus`, vérifiée contre le vrai
`safe_inspect` par un test) :

| Signal | Fraudes | Légitimes |
|---|---|---|
| `url_non_chiffree` | 19 | 1 |
| `authentification_declaree_en_echec` | 11 | 0 |
| `ressemble_marque_connue` | 10 | 0 |
| `reply_to_different` | 8 | 0 |
| `hote_mixte_ou_idn` | 7 | 0 |
| `identifiants_dans_url` | 4 | 0 |
| `hote_invalide` | 1 | 0 |
| `return_path_different` (information, 0 point dans tous les barèmes) | 4 | 4 |

## Schéma d'un cas

```json
{
  "id": "fr-f-t01",            // langue-classe-format+numéro ; az = arabizi
  "label": "fraude",           // fraude | legitime
  "lang": "fr",                // fr | en | ar | arabizi
  "kind": "text",              // text | eml (eml : en-têtes + corps, UTF-8)
  "contenu": "…",
  "categorie": "identifiants",
  "difficulte": "facile",      // facile | moyen | difficile
  "split": "test",             // calibrage | test
  "signaux_attendus": ["…"]    // facultatif, INFORMATIF seulement
}
```

`signaux_attendus` n'entre **jamais** dans la mesure :
- sa partie technique est exacte, garantie par un test contre `safe_inspect` ;
- sa partie linguistique est l'avis du rédacteur : indicative, non arbitrée.

## Découpage calibrage / test

- Stratifié par (label, lang, kind), graine **20261207**, 25 % en calibrage :
  **40 cas de calibrage, 120 de test**. Chaque strate a ⌊25 %⌋ ou ⌈25 %⌉ de ses cas
  en calibrage (plus grand reste, ex æquo tirés à la graine).
- Fonction : `eval/metrics/mesure_fraude.py::decoupage_stratifie`. Un test la rejoue
  et vérifie qu'elle redonne exactement le champ `split`.
- **Règle (décision du 2026-12-07)** :
  - tout réglage du barème (v1 → v1.1) se fait **uniquement** sur `calibrage` et
    se trace dans l'ADR-0010 ;
  - `test` est mesuré **une seule fois** et c'est ce chiffre qui est publié ;
  - le jeu n'est plus modifié après sa relecture par le membre B.

## Plafond indicatif du barème v1 (calculé sur les étiquettes, avant toute mesure)

Si le moteur relevait **exactement** les `signaux_attendus` de chaque cas :
- **25 fraudes sur 80** resteraient sous 50 points ;
- aucun légitime n'atteindrait 50.

Le rappel plafonnerait donc vers 0,69 et le F1 vers 0,81.

Ces 25 cas sont des fraudes à **un ou deux procédés**, sans signal technique :
- faux emploi : 8 cas, souvent la seule demande de paiement, soit 25 points ;
- arnaque sentimentale : 4 ;
- identifiants : 4, dont le code renvoyé « par erreur » ;
- paiement : 3 ;
- livraison : 3 ;
- investissement : 3.

Ils se répartissent ainsi : 18 en `test`, 7 en `calibrage`.

Ce plafond est indicatif : les signaux linguistiques attendus sont l'avis du
rédacteur, et le modèle peut en relever plus ou moins. Il signale toutefois que
**la cible F1 ≥ 0,90 n'est pas atteignable avec le barème v1 sur ces procédés**.
Le jeu n'a pas été ajusté pour l'éviter.

## Corrections de relecture (2026-12-07)

Relecture du jeu par le membre B, **avant toute mesure** sur le modèle réel. Les
identifiants et le découpage sont inchangés : le test de reproductibilité du
découpage passe toujours.

1. **Biais corrigé : liens dans les SMS légitimes.**
   - Avant la correction, aucun cas légitime de type texte ne contenait de lien,
     alors que presque tous les SMS de fraude en ont un. La seule présence d'un
     lien aurait donc suffi à séparer les classes.
   - Un lien `https://` ordinaire, en `.test`, sur le domaine officiel de la marque
     fictive, est ajouté à **8 cas** : la livraison (`l-t04`) et la facture (`l-t09`)
     de chaque langue.
   - Liens ajoutés : `https://suivi.nexalo.test/NX-48213` et
     `https://espace.halvia.test/factures`.
   - `safe_inspect` ne relève aucun signal sur ces liens ; les `signaux_attendus`
     sont inchangés (0 écart, vérifié par le test de cohérence).
   - Un test exige désormais au moins 8 cas légitimes de type texte avec un lien,
     dans les quatre langues.
2. **`az-l-t07`** : « n7elek 3al 3cha » devient « nestannek 3al 3cha ».
3. **`az-l-e01`** : la dernière phrase devient « 3omorna ma notolbou menek el
   codes mte3ek bel mail. ».

Effet sur les chiffres de la datasheet : le signal `url_non_chiffree` reste à 1
légitime, et le plafond indicatif du barème v1 est inchangé.

## Limites connues

- **Synthétique** : textes courts, propres, rédigés par un même processus. Les
  vraies fraudes ont plus de fautes, d'images, de pièces jointes et de liens
  raccourcis : biais de rédaction probable, le chiffre mesuré est **optimiste**
  sur ce point.
- **Arabe et arabizi** : rédigés par un agent puis relus ; l'arabizi tunisien n'a
  pas d'orthographe fixe, un seul style y est représenté. L'arabe mêle standard
  et dialecte tunisien.
- **Marques fictives** : `ressemble_marque_connue` ne se déclenche que sur les 10
  cas qui imitent une marque de la liste de A ; sur une marque locale réelle, le
  signal manquerait (limite de `safe_inspect`, ADR-0010).
- **Taille** : 120 cas de test, soit 15 par strate (classe × langue) : un
  intervalle de confiance large, à lire avec prudence par langue.
- Les `.eml` n'ont qu'une partie `text/plain`, sans HTML ni pièce jointe.

## Statut de la partie `test` : vue (2026-12-07)

La partie `test` a été mesurée **une seule fois**, selon le pré-enregistrement
`eval/reports/preenregistrement_fraude_v1_test.md` (commit `c346b78`) : gabarit v2,
barème v2, délai 27 s. Résultat : précision 1,000, rappel 0,610, **F1 0,758**
(rapport `eval/reports/resultats_fraude_v1_test_bareme_v2_gabarit_v2.md`).

Ses erreurs ont ensuite été analysées (identifiants et signaux). La partie `test` est
donc désormais **vue** :
- elle ne peut plus servir de mesure indépendante d'une version future du moteur ;
- une v3 se mesure sur une nouvelle partie de test, issue d'un nouveau jeu
  (`fraude_v2`) ;
- `fraude_v1` reste utilisable en entier comme jeu de développement et de
  non-régression, à condition de ne plus publier de chiffre de test à partir de lui.

## Usage interdit

- **Pas d'entraînement ni d'ajustement fin** d'un modèle sur ce jeu, et pas
  d'exemples tirés de ce jeu dans un prompt (fuite de la mesure).
- Pas de réglage du barème sur la partie `test`.
- Pas d'usage comme modèles de messages à envoyer : ce sont des leurres d'évaluation.

## Reproduction

```
python eval/metrics/mesure_fraude.py --split calibrage --limite 4 --out <préfixe d'essai>
python eval/metrics/mesure_fraude.py --split calibrage
```

La partie `test` a déjà été mesurée (voir « Statut de la partie `test` ») : elle ne
se remesure pas pour publier un chiffre.
