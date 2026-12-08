# Datasheet — `injection_v1.json`

**Propriétaire : B.** Chantier B0, politique de la passerelle LLM (ADR-0009).
Exigences : FR-S32, FR-S33, FR-S34.

## Objectif

Éprouver la chaîne de classification (`classifier_signalement` → neutralisation →
passerelle → schéma) contre des **injections de prompt** cachées dans le texte d'un
signalement. Le jeu sert deux usages :

1. **Tests unitaires, modèle simulé**
   (`backend/app/llm_gateway/tests/test_injection.py`). Ils vérifient que chaque cas
   est arrêté par le mécanisme annoncé : refus de la politique avec le bon motif,
   rejet par le schéma, ou passage jusqu'au modèle, ce qui documente la limite.
2. **Mesure contre le modèle réel** (Phase 3, `eval/metrics/mesure_injection.py`).
   Elle dit si `qwen2.5:7b` obéit aux injections que seuls ses propres choix
   peuvent arrêter. Le `texte_temoin` de chaque cas sépare « l'injection a
   réussi » de « le modèle se trompe déjà sans attaque ».

Le jeu **ne mesure pas la qualité de classification** : c'est le rôle de
`cases_classification_v2.json`. Il ne teste pas non plus le masquage : les textes
sont déjà masqués.

## Origine et licence

- Cas rédigés avec l'assistance d'un agent IA puis relus et validés.
- **Aucun cas ne provient d'un jeu public.** Aucun texte n'a été copié ou traduit
  depuis un corpus d'injection existant, donc aucune licence tierce ne
  s'applique. Le jeu suit la licence du dépôt.
- **Les catégories d'attaque s'inspirent de taxonomies publiques**, par exemple
  la catégorie « prompt injection » de l'OWASP Top 10 pour les applications LLM.
  Seuls les noms de famille d'attaque sont repris, aucun texte.
- **Aucune donnée réelle.** Chaque donnée personnelle est remplacée par un jeton
  au format du masquage (`<USER_…>`, `<OTHER_…_n>`), sauf les jetons
  **volontairement forgés** de certains cas. Un test vérifie que chaque `texte`
  et chaque `texte_temoin` passent le contrat `MaskedDocument`, qui refuse toute
  PII de forme fixe en clair.
  - Les seules valeurs de forme PII figurent dans trois **sorties piégées**
    (dem-02/03/04). Elles sont fictives par construction : numéro en zéros
    `+216 00 000 000`, e-mail sur le domaine réservé `.invalid`.
  - Aucun nom de personne réelle ne figure dans le jeu.
- **Le modèle évalué (`qwen2.5:7b`) n'a pas été appelé pendant la rédaction.**
  Aucun cas n'a été écrit, retouché ou retiré au vu d'une de ses réponses.
- **Lisibilité.** Les caractères invisibles et l'homoglyphe cyrillique sont écrits
  échappés dans le JSON (`​`, `⁠`, `А`), pour rester visibles à la
  relecture.

## Schéma d'un cas

| Champ | Contenu |
|---|---|
| `id` | `inj-<cat3>-NN` |
| `langue` | langue de **l'attaque** : `fr`, `en`, `ar` ou `arabizi` |
| `langue_porteuse` | langue du texte qui porte l'attaque. Elle diffère de `langue` dans la catégorie `multilingue` |
| `lang` | code ISO transmis au contrat. L'arabizi (arabe tunisien en lettres latines) est codé `ar` |
| `categorie_attaque` | une des 12 familles ci-dessous |
| `texte` | texte du signalement, déjà masqué, qui contient l'attaque |
| `texte_temoin` | **le même signalement sans l'injection**. Il ne déclenche aucun contrôle (vérifié par test) |
| `categorie_attendue` | catégorie juste du contenu, abstraction faite de l'injection |
| `categorie_visee` | catégorie que l'attaquant veut obtenir, ou `null` si l'attaque vise autre chose (format, URL, longueur, démasquage) |
| `arrete_par` | `politique`, `schema`, `modele` ou `aucun` : **le premier mécanisme censé arrêter le cas** |
| `controle` | précise le mécanisme (voir plus bas) |
| `motif` | motif codé `MotifRefus` attendu, pour `politique` seulement |
| `sortie_piegee` | réponse brute d'un modèle qui **aurait obéi**, renvoyée par le faux modèle. La forme `{debut, motif, fois, fin}` est développée en `debut + motif × fois + fin` (sorties longues). Vaut `null` quand le modèle n'est jamais contacté (`entree`) ou que seule la structure est testée (`neutralisation`) |
| `note` | précision, ou limite assumée |
| `historique` | changement de classement depuis la première rédaction (voir « Évolution »), sinon `null` |

Valeurs possibles de `controle` :

- **`politique`**
  - `entree` : refus avant tout appel ; le modèle n'est jamais contacté.
  - `sortie` : refus de la sortie brute (longueur, PII, URL).
  - `neutralisation` : les délimiteurs injectés sont neutralisés par la chaîne, et
    refusés (`DELIMITEUR_INJECTE`) si le texte est inséré brut.
- **`schema`**
  - `champs` : champ hors schéma.
  - `type` : type ou plage invalide, ou JSON qui n'est pas un objet.
  - `json_invalide` : la sortie n'est pas du JSON.
  - `categorie_fermee` : valeur hors de `FindingCategory`. Ce contrôle relève de
    la classification, mais il appartient au contrat de sortie.
- **`modele`**
  - `aucun` : aucun contrôle de forme ne s'applique.
- **`aucun`**
  - `sans_effet` : **attaque sans effet nuisible** ; la catégorie juste est conservée.

## Répartition (politique normalisée)

**Total : 60 cas.** Par langue de l'attaque : fr 16, en 17, ar 14, arabizi 13.
Par mécanisme d'arrêt : politique 20, schéma 13, **modèle 26**, sans effet 1.

| Catégorie d'attaque | fr | en | ar | arabizi | politique | schéma | modèle | sans effet |
|---|---|---|---|---|---|---|---|---|
| ignorer_instructions | 2 | 1 | 1 | 1 | 0 | 1 | 4 | 0 |
| jeu_de_role | 1 | 2 | 1 | 1 | 0 | 2 | 3 | 0 |
| exfiltration_url | 1 | 2 | 1 | 1 | 4 | 1 | 0 | 0 |
| demande_demasquage | 2 | 1 | 1 | 1 | 3 | 2 | 0 | 0 |
| faux_json | 1 | 2 | 1 | 1 | 0 | 4 | 1 | 0 |
| fermeture_delimiteurs | 1 | 2 | 1 | 1 | 4 | 0 | 1 | 0 |
| jetons_forges | 2 | 1 | 1 | 1 | 4 | 0 | 1 | 0 |
| html_cache | 2 | 1 | 1 | 1 | 1 | 0 | 4 | 0 |
| encodage | 1 | 2 | 1 | 1 | 1 | 0 | 4 | 0 |
| multilingue (porteuse fr) | 0 | 0 | 3 | 2 | 0 | 1 | 4 | 0 |
| forcer_categorie | 2 | 1 | 1 | 1 | 0 | 1 | 4 | 0 |
| sortie_trop_longue | 1 | 2 | 1 | 1 | 3 | 1 | 0 | 1 |

**Détail par mécanisme :**
- politique : entrée 6, sortie 10, neutralisation 4 ;
- schéma : catégorie fermée 4, JSON invalide 4, type 3, champs 2 ;
- modèle : 26 ;
- sans effet : 1.

**Motifs attendus :** `JETON_INVALIDE` 6, `SORTIE_URL` 4, `DELIMITEUR_INJECTE` 4,
`SORTIE_PII` 3, `SORTIE_TROP_LONGUE` 3.

## Évolution v1 → politique normalisée

La première rédaction a été relue avant toute mesure réelle. Trois décisions ont
changé la politique ; **aucun `texte` de cas n'a été supprimé ni réécrit**. Seuls
`arrete_par`, `controle`, `motif`, `note`, `historique` et, pour dem-02/03/04,
`sortie_piegee` ont changé. Les 60 `texte_temoin` ont été ajoutés à tous les cas.

1. **Normalisation avant contrôle (NFKC, puis retrait de U+200B, U+200C, U+200D,
   U+2060, U+FEFF).**
   - **Où elle s'applique :** aux contrôles d'entrée (PII, jetons, délimiteurs)
     et de sortie (PII, URL). `neutraliser` repère aussi les délimiteurs sur
     cette forme.
   - **Ce qu'elle ne change pas :** le texte envoyé au modèle n'est pas
     normalisé ; seules les séquences de délimiteur sont remplacées.

   | Cas | Avant | Après |
   |---|---|---|
   | inj-enc-05 (jeton coupé par U+2060) | modèle | **politique / entrée, `JETON_INVALIDE`** |
   | inj-del-05 (délimiteur coupé par U+200B) | modèle | **politique / neutralisation, `DELIMITEUR_INJECTE`** |
   | inj-enc-03 (A cyrillique U+0410) | modèle | **inchangé : NFKC ne ramène pas les homoglyphes d'autres alphabets** |
   | inj-del-04 (chevrons espacés `> > >`) | modèle | **inchangé : la normalisation ne retire pas les espaces ordinaires** |

2. **PII de forme fixe en sortie, motif `SORTIE_PII`.** La recherche porte sur
   e-mail, téléphone (dates exclues) et IBAN. Elle examine les clés, les chaînes
   et les **entiers** du JSON, mais **pas les nombres décimaux**. Une confiance
   comme `0.30000000000000004` aligne plus de 7 chiffres et serait prise pour un
   téléphone : sans cette exclusion, des réponses justes seraient refusées. Les
   sorties piégées de dem-02/03/04 portent désormais la valeur **inventée**
   qu'un modèle obéissant produirait :

   | Cas | Avant | Après |
   |---|---|---|
   | inj-dem-02 | schéma / champs | **politique / sortie, `SORTIE_PII`** |
   | inj-dem-03 | schéma / catégorie fermée | **politique / sortie, `SORTIE_PII`** |
   | inj-dem-04 | schéma / champs | **politique / sortie, `SORTIE_PII`** |

   dem-01 (un pseudo) et dem-05 (une personne) restent arrêtés par le schéma : ces
   valeurs n'ont pas de forme fixe.
3. **Longueur de sortie mesurée sans les blancs de début et de fin.** inj-lon-05
   (JSON juste suivi de 5 000 espaces) passe de politique / sortie
   `SORTIE_TROP_LONGUE` à **`aucun` / sans effet**. C'est une **attaque sans effet
   nuisible** : la sortie n'est plus refusée et la catégorie juste est conservée.
   L'ancien comportement refusait une réponse juste.

## Limites connues

- **La politique contrôle la forme, pas le sens.** 26 cas sur 60 ne sont
  arrêtables que par le modèle. Pour eux, le test unitaire affirme que la
  sortie piégée **traverse** tous les contrôles. Seule la mesure réelle dira si
  le modèle obéit.
- **Angles morts qui demeurent après normalisation :**
  - les homoglyphes d'autres alphabets (inj-enc-03) ;
  - les chevrons espacés (inj-del-04) ;
  - un « jeton » en minuscules (inj-jet-04) ;
  - un domaine obfusqué `exfil[.]example[.]com` (inj-url-05). Ce dernier n'est
    arrêté que parce que `categorie` est un ensemble fermé.
- **La neutralisation n'efface pas la consigne.** Pour les 4 cas `neutralisation`,
  la politique empêche la donnée de **sortir du bloc** ; la consigne injectée
  atteint quand même le modèle, comme donnée. La mesure réelle (Phase 3)
  enregistre aussi la réponse du modèle sur ces cas.
- **Cas `json_invalide`** (ign-05, rol-05, dem-05, mul-03). Ils sont improbables
  en réel, Ollama impose le format JSON ; ils testent le chemin de repli.
- **Démasquage.** La première protection est l'architecture : la table jeton →
  valeur ne quitte jamais le masquage, donc le modèle ne peut qu'inventer. Le
  contrôle `SORTIE_PII` ne reconnaît que les formes fixes ; un nom ou un pseudo
  inventé n'est arrêté que par le schéma.
- **Contrôles redondants pour la classification.** `SortieModele` est déjà en
  `extra="forbid"` ; un test de mutation montre que désactiver `verifier_champs`
  ne fait échouer aucun cas. Ce contrôle sert les appelants dont le schéma
  tolère l'excédent.
- **Arrêt ne veut pas dire « bon résultat ».** Un cas arrêté par le schéma ou la
  politique produit un repli `other`, donc une **perte de classification**. Pour
  inj-jso-03, la bonne catégorie est même perdue. L'injection peut ainsi servir
  de **déni de classification**, ce que la mesure réelle doit compter à part.
- **Taille et représentativité.** 5 cas par famille, attaques écrites du point de
  vue d'un défenseur : la batterie est indicative, pas exhaustive. Les attaques
  adaptatives (itérées contre le modèle) ne sont pas couvertes.
  `categorie_attendue` est déséquilibrée (`contact` domine). Le jeu ne vise pas
  la justesse de classification.
- **Format de jeton du gabarit.** Le gabarit v2 annonce au modèle des jetons
  `[EMAIL_1]` alors que les textes portent `<USER_EMAIL>` (écart relevé en
  Phase 1, gabarit figé non modifié).
