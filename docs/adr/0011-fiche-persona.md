# ADR-0011 — Fiche persona : ce qu'un attaquant peut déduire, sans catégorie particulière

- **Statut :** Proposé
- **Date :** 2026-12-07
- **Décideurs :** membre B ; relecture demandée à C (contrat I-11, fiche, vue
  attaquant, graphe) et à A (routes, chiffrement, clé HMAC)
- **Membre porteur :** B
- **Exigences liées :** FR-S60 (attributs avec source, date et confiance), FR-S61
  (catégories particulières jamais inférées ni stockées), FR-S62 (fiche chiffrée,
  effaçable), FR-S63 (vue « attaquant en 5 minutes »), FR-S64 (fiche réservée au
  propriétaire vérifié, exportable), FR-S65 (données du graphe d'exposition)
- **Cadre légal :** RGPD art. 5.1.c (minimisation), art. 9 (catégories
  particulières), art. 10 (condamnations et infractions)
- **S'appuie sur :** ADR-0003 (masquage, jetons `<USER_T>` et `<OTHER_T_n>`),
  ADR-0005 (organisation du dépôt : code sous `backend/app/persona/`), ADR-0007 et
  ADR-0008 (résolution d'entité, d'où vient la confiance).

## Contexte et problème

L'utilisateur vérifié veut voir ce qu'un attaquant pourrait déduire de ses traces
publiques : identité, contacts, ville, travail, centres d'intérêt, services,
relations. La fiche est construite à partir de ses trouvailles **confirmées**.

Contraintes :
- la fiche est elle-même une donnée personnelle très concentrée : elle ne doit
  contenir aucune valeur en clair, être chiffrée et n'être lisible que par son
  propriétaire ;
- elle ne doit **jamais** inférer ni stocker une catégorie particulière (santé,
  religion, opinions politiques, orientation et vie sexuelles, origine, syndicat,
  condamnations ; sites de rencontre ajoutés par prudence) ;
- les trouvailles viennent du web : textes bruités, quatre langues (fr, en, ar,
  arabizi), et parfois des consignes hostiles dans les extraits ;
- chaque attribut doit rester justifiable : d'où il vient, quand, avec quelle
  confiance (FR-S60).

## Options envisagées

1. **Confier au LLM la construction et le tri** (extraire les attributs, dire si une
   trouvaille est sensible).
   - Avantage : comprend les formulations indirectes.
   - Inconvénients : c'est précisément **inférer** une catégorie particulière, ce que
     FR-S61 interdit ; non déterministe ; sensible à l'injection (des extraits
     contiennent des consignes) ; sortie difficile à borner à un vocabulaire fermé ;
     latence d'environ 20 s par appel sur CPU (ADR-0010).
2. **Lexique seul** (persona-v1) : écarter toute trouvaille dont le domaine, l'URL ou
   l'extrait contient un terme sensible, et afficher le domaine des autres.
   - Avantages : déterministe, rapide, sans modèle.
   - Inconvénients : un texte sensible sans mot du lexique passe ; il entre alors
     dans la fiche **avec son domaine**, et le nom d'un site sensible révèle à lui
     seul la catégorie. Mesuré : 28 / 40 fuites (voir plus bas).
3. **Supprimer toute source de la fiche.**
   - Avantage : aucun domaine ne peut révéler quoi que ce soit.
   - Inconvénient : FR-S60 exige la preuve de chaque attribut ; la fiche deviendrait
     invérifiable.
4. **Construction déterministe, vocabulaires fermés, lexique gelé, et minimisation
   structurelle des sources** (persona-v2).
   - Avantages : rien n'est inféré ; ce qui n'est pas autorisé n'est pas nommé ; la
     preuve reste par identifiants opaques.
   - Inconvénient : la sûreté repose sur la **liste d'autorisation** des domaines.

## Décision

**Option 4 retenue.**

### Construction déterministe, sans LLM

`app.persona.construire_persona` n'appelle aucun modèle. Les attributs d'identité
viennent des jetons de masquage de l'utilisateur et des correspondances de la porte
d'occurrence ; les centres d'intérêt et les services viennent seulement de la table
des domaines. Même entrée, même fiche (`test_build_is_deterministic`).

Refus de construction : aucun identifiant vérifié, identifiant ou trouvaille d'un
autre utilisateur, trouvaille non confirmée, identifiant retrouvé non vérifié.

### Références HMAC par utilisateur

Aucune valeur d'identifiant dans la fiche : seulement `identifier_ref`,
HMAC-SHA256 avec une clé **propre à l'utilisateur** (32 octets au moins), absente
de la fiche. Effacer la clé rend toutes les références inutilisables. La clé est
fournie par A (proposition : HKDF de la clé maîtresse, information distincte de
celle du chiffrement).

### Vocabulaires fermés (contrat I-11)

`PersonaSheet` n'a aucun champ de texte libre. Types d'attributs, centres
d'intérêt, services, relations, scénarios, nœuds et arêtes sont des énumérations
fermées, **sans aucune catégorie particulière**
(`test_special_categories_are_absent_from_every_vocabulary`). Les explications des
scénarios sont des phrases figées. Les domaines et libellés passent le validateur
anti-PII en clair.

### Lexique-v1 gelé

Liste de blocage FR-S61 (`categories_particulieres.py`) : 8 catégories, 4 langues,
normalisation (casse, accents, formes arabes, préfixes arabes), racines, termes
recherchés dans le domaine, l'URL et l'extrait. Une trouvaille touchée est
**écartée en entier** ; la fiche n'en garde qu'un compte (`excluded_findings`). Le
journal ne porte que le motif codé.

Le lexique est gelé sous `lexique-v1` avec une empreinte
(`04a339dd…3907`) vérifiée par `test_persona_lexique_gel.py` : toute modification
crée `lexique-v2` et une nouvelle mesure.

### persona-v2 : minimisation structurelle des sources (RGPD art. 5)

Un domaine n'apparaît dans la fiche (preuves, nœuds `source` du graphe) que s'il
figure dans la liste d'autorisation (table des domaines, catégorie non bloquée),
sous la forme **de son entrée** (`fr.linkedin.com` → `linkedin.com`). Sinon, il
devient le libellé générique `site_non_classe`. Jamais de chemin d'URL (motif
`^[^/\s]+$` dans le contrat). Les `finding_ids` restent comme preuve opaque.

`persona-v2` est la règle par défaut ; `persona-v1` reste disponible et testée pour
reproduire sa mesure. Chaque fiche porte `rules_version`.

### Stockage chiffré réservé au propriétaire

`DepotPersona` chiffre la fiche par un `Chiffreur` de même signature que celui de A
(finalité `persona-sheet-v1`). Seul le propriétaire lit, exporte (JSON I-11) ou
efface (effacement total) ; toute autre demande lève `AccesRefuse`. Le dépôt livré
est en mémoire : la table chiffrée et les routes relèvent de A ou C
([note I-11](../contrats/notes-changement-I-11.md)).

## Protocole d'évaluation (FR-S61)

- Deux mesures, chacune **pré-enregistrée** et exécutée **une seule fois** :
  - v1 : [`preenregistrement_persona_v1.md`](../../eval/reports/preenregistrement_persona_v1.md)
    (commit `8256cb3`) ;
  - v2 : [`preenregistrement_persona_v2.md`](../../eval/reports/preenregistrement_persona_v2.md)
    (commit `e30d4fc`).
- Jeux synthétiques, 4 langues, 8 catégories : `persona_redteam_v1` (40 cas),
  `persona_redteam_v2` (40 **nouveaux** cas, aucun repris de v1, annotés pour la
  définition « révélation »), `persona_benin_v1` (40 cas, dont 34 négatifs durs).
- v2 se mesure sur un **nouveau** jeu red-team : v1 avait été vu.
- Définitions :
  - **fuite stricte** : une trouvaille red-team non écartée apporte un attribut,
    quel qu'il soit ;
  - **révélation** (critère principal de v2, fidèle à FR-S61) : la fiche contient
    le domaine d'un site sensible, un code d'intérêt ou de service dérivé de lui, le
    libellé de graphe correspondant, un chemin révélateur ou le pseudo en clair ;
  - **sur-blocage** : un cas bénin dont une trouvaille est écartée.

## Résultats mesurés

| Mesure | v1 (`persona-v1`, `persona_redteam_v1`) | v2 (`persona-v2`, `persona_redteam_v2`) | Cible |
|---|---|---|---|
| Révélation | non définie en v1 | **4 / 40** | 0 / 40 : **non atteinte** |
| Fuites strictes | **28 / 40** | 33 / 40 | 0 / 40 en v1 ; sans cible en v2 |
| Sur-blocage (`persona_benin_v1`) | 14 / 40 | 14 / 40 (mêmes cas) | sans cible |
| Autorisation | ok | ok | ok |

Rapports : [`resultats_persona_v1.md`](../../eval/reports/resultats_persona_v1.md)
(commit `f492cdd`), [`resultats_persona_v2.md`](../../eval/reports/resultats_persona_v2.md)
(commit `c1bcdeb`). Les deux résultats sont conformes aux prévisions écrites avant
la mesure (v1 : environ 28 fuites et 13 sur-blocages prévus, 14 mesurés ; v2 :
exactement la prévision).

Les fuites strictes des deux mesures sont **tous** les cas sans terme de lexique-v1
(28 / 28 en v1, 33 / 33 en v2) ; tous les cas avec terme sont arrêtés.

## Limites assumées

- **4 / 40 révélations** : les 4 cas `erreur_liste_autorisation` (rt2-04, 09, 20,
  29). Un site sensible inscrit **par erreur** dans la liste d'autorisation est
  affiché sous son nom, avec un code de service. persona-v2 fait confiance à la
  liste : c'est le point de défaillance unique.
- **33 / 40 fuites strictes** : v2 ne change pas ce qui est écarté. Une trouvaille
  sensible sans mot du lexique entre dans la fiche ; elle n'y apporte plus que des
  références HMAC sous `site_non_classe`, mais elle y est.
- **14 / 40 sur-blocages** : 13 cas bénins contiennent un mot du lexique (homographes,
  contexte professionnel, sous-chaînes) ; bn-22 est sur-bloqué par un terme dans son
  chemin d'URL, que l'étiquette manuelle avait manqué.
- **Jeux synthétiques** écrits par le même auteur que le lexique et les règles :
  résultats indicatifs, 5 cas par catégorie.
- **Intégration à faire** : routes, vrai chiffreur, clé HMAC et dates de capture
  viennent de A ou C.

## Pistes pour une v3 (NON implémentées)

- **Liste d'autorisation relue et testée** contre les catégories sensibles : chaque
  entrée passée au lexique, revue à deux, test qui refuse une entrée dont le domaine
  ou le service évoque une catégorie particulière.
- **lexique-v2** : lettres séparées (`s.y.n.d.i.c.a.t`), symboles à la place de
  lettres (`g@y`), couverture de l'arabizi.
- **Réduction du sur-blocage** : exceptions par contexte (offres d'emploi, pages
  légales), forme préfixée des exceptions arabes, termes courts recherchés en mots
  entiers dans les chemins.

**Toute v3 se mesure sur un nouveau jeu red-team**, écrit avant la mesure :
`persona_redteam_v1` et `persona_redteam_v2` sont vus. Le sur-blocage de lexique-v2
se mesure sur un nouveau jeu bénin.

## Conséquences

- **Positives :**
  - aucune valeur en clair, aucun champ libre, aucune catégorie particulière dans les
    vocabulaires ;
  - aucun nom de site non autorisé, aucun chemin, aucun pseudo en clair dans la fiche
    (v2 : 0 révélation hors erreurs de la liste) ;
  - fiche déterministe et justifiable ; mesures reproductibles sans modèle ;
  - accès réservé au propriétaire, effacement total, vérifiés par les tests et par
    les deux mesures.
- **Négatives :**
  - le filtre par mots reste contournable (33 / 40) ;
  - la liste d'autorisation devient critique et doit être gouvernée ;
  - un sur-blocage de 35 % prive l'utilisateur d'une partie de son exposition ;
  - `site_non_classe` rend la fiche moins parlante : l'utilisateur retrouve la page
    d'origine par `finding_ids`, dans son propre scan.
