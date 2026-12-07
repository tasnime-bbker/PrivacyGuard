# Datasheet — `risque_profils_v1.json`

- **But** : mesurer si le score d'exposition (B5, barème `exposition-v1`) range les
  profils comme le ferait une personne, et s'il propose la bonne première action.
  Les exigences mesurées sont FR-S70 (score et scénarios) et FR-S74 (plan d'action).
- **Auteur** : Membre B (chantier B5). Profils **générés par un script à graine
  fixe** (`eval/metrics/preparer_risque_v1.py`, graine 20261207), à partir de
  gabarits écrits à la main. L'écriture du script s'est faite avec l'assistance d'un
  agent IA ; elle a ensuite été relue et validée par le membre B.
- **Date** : 2026-12-07, avant tout calcul de score sur ces profils.
- **Données** : **entièrement fictives**. Identifiants opaques (`rp-NN`,
  `user-fictif-rp-NN`), domaines en `.exemple.test`, un extrait masqué neutre
  identique pour toutes les trouvailles. Aucune personne réelle, aucune valeur
  personnelle.

## Contenu

- **Taille** : 48 profils, 231 trouvailles, 352 actions possibles, 120 paires
  d'annotation.
- **Horloge** fixe : 2026-12-07 12:00 UTC.

| Famille | Profils | Détail |
|---|---|---|
| Archétypes | 24 | 8 étudiants (2 à 5 trouvailles), 8 salariés (3 à 6), 8 personnes exposées (5 à 8) |
| Cas limites | 8 | fuite de mot de passe seule (2), beaucoup de trouvailles faibles (2 × 10), trouvaille ancienne de 8 ans (1), seulement des trouvailles à revoir (1), sans fiche persona (2) |
| Paires jumelles | 16 | 8 paires qui ne diffèrent que d'un facteur (ci-dessous) |

**Trouvailles par catégorie**

| Catégorie | Nombre |
|---|---|
| other | 63 |
| contact | 53 |
| photo | 37 |
| old_account | 36 |
| leaked_password | 31 |
| identity | 11 |

**Trouvailles par mode de capture**

| Mode | Nombre |
|---|---|
| public_page | 114, dont 32 indexées |
| search_api | 69 |
| breach_api | 31 |
| oauth | 11 |
| export_import | 6 |

**Trouvailles par statut et par date**
- Statut : 178 `confirmed`, 47 `to_review`, 6 `rejected`. Les trouvailles rejetées
  sont décrites à l'annotateur comme « sans doute un homonyme, écarté ».
- Date de publication : 105 de moins d'un an, 58 de 1 à 3 ans, 47 de plus de
  3 ans, 21 inconnues.

**Paires jumelles** : la trouvaille modifiée est la première du profil B.

| Facteur | Paire | Partie | Ce qui change chez B |
|---|---|---|---|
| fraîcheur | rp-33 / rp-34 | test | publiée il y a 6 ans au lieu de 4 mois |
| visibilité | rp-35 / rp-36 | test | page publique au lieu de résultat de moteur de recherche |
| indexation | rp-37 / rp-38 | test | la même page, aussi trouvée par un moteur de recherche |
| certitude | rp-39 / rp-40 | calibrage | « pas encore confirmé que ce soit vous » |
| type de donnée | rp-41 / rp-42 | test | le téléphone visible en plus |
| fiche persona | rp-43 / rp-44 | calibrage | même réalité ; le moteur ne reçoit pas la fiche |
| trouvaille en plus | rp-45 / rp-46 | test | une mention faible en plus |
| fuite en plus | rp-47 / rp-48 | calibrage | un mot de passe fuité en plus |

Le sens attendu par la conception est noté dans le jeu (`jumeau.sens_attendu`).
L'annotateur ne le voit pas.

## Format

Chaque profil comporte :
- `id`, `famille`, `archetype`, `cas_limite`, `groupe`, `jumeau`, `split` ;
- `fiche_persona` (faux : le moteur reçoit `types_persona=None`) et `user_id` ;
- `trouvailles[]` : chaque trouvaille au format du moteur, soit un `finding`
  (contrat `Finding`), `publiee_le` (ISO UTC ou `null`), `indexee` et
  `types_persona` (types d'attribut de la fiche visibles sur la page), plus `lieu`,
  un code de gabarit qui sert aux descriptions ;
- `actions_possibles[]` : `id` (`a1`…), `code`, `finding_id`. La liste suit les
  règles d'application du barème, **sans gain**.

Comme la fiche persona de B4, seules les trouvailles **confirmées** apportent leurs
types au moteur (`mesure_risque.entrees_du_profil`). L'annotateur voit, lui, ce que
montre chaque page.

`paires[]` donne pour chaque paire `id`, `split`, `a`, `b`, `jumeaux` et
`second_annotateur`.

## Découpage

**Calibrage 16 / test 32**, stratifié par famille (étudiant, salarié, personne
exposée, cas limite, jumeaux), avec la graine 20261207 :
- l'unité de tirage est le groupe : une paire jumelle n'est jamais coupée ;
- chaque strate reçoit ⌊⅓ × unités⌋, puis les places restantes vont aux plus forts
  restes.

| Partie | Composition |
|---|---|
| Calibrage | 3 étudiants, 2 salariés, 2 personnes exposées ; cas limites : 2 « fuite de mot de passe seule », 1 « trouvaille ancienne » ; 3 paires jumelles (certitude, fiche persona, fuite en plus) |
| Test | 5 étudiants, 6 salariés, 6 personnes exposées ; cas limites : 2 « beaucoup de trouvailles faibles », 2 « sans fiche persona », 1 « à revoir » ; 5 paires jumelles |

## Paires d'annotation

- **Nombre** : 40 en calibrage et 80 en test.
- **Choix** : les 8 paires jumelles sont **toujours** incluses. Les autres sont
  tirées au hasard, avec la graine, parmi toutes les paires de la même partie.
- **Ordre** : l'ordre A/B est tiré au hasard, pour éviter qu'une position soit
  favorisée.
- **Second annotateur** : 30 paires de test sont tirées pour lui (kappa de Cohen).

Les feuilles sont écrites hors du dépôt par
`python eval/metrics/preparer_risque_v1.py feuilles`. Elles décrivent chaque profil
en phrases simples (où, quoi, comment la trouvaille a été trouvée, quand), sans
aucun facteur du barème ni score. Un test le vérifie.

## Biais et limites connus

- **Profils générés** à partir de 23 gabarits de lieux : la variété réelle est bien
  plus grande. Les types visibles sur une page sont fixés par le gabarit.
- **Le même concepteur** a écrit le barème et les gabarits. Les profils ne sont pas
  indépendants des catégories du barème. Ils n'ont pourtant été ni ajustés ni
  filtrés d'après un score : aucun score n'a été calculé avant l'annotation, et le
  script de préparation ne fait aucun appel au moteur (vérifié par un test).
- **Cas limites mal répartis** : la strate « cas limite » est tirée d'un bloc. Le
  calibrage ne contient ni « beaucoup de trouvailles faibles » ni « sans fiche
  persona » (hors paire jumelle rp-43 / rp-44), et le test n'a pas de « fuite de
  mot de passe seule » hors archétypes. C'est publié tel quel, non corrigé après
  coup.
- **Aucune catégorie particulière** : le filtre FR-S61 ne repère aucune trouvaille du
  jeu (vérifié par un test). L'effet du filtre n'est donc pas mesuré ici ; il l'est
  par les tests de propriétés.
- **Jumeaux « fiche persona »** : les deux profils sont décrits à l'identique.
  L'annotateur devrait répondre « égal », alors que le moteur donne au profil sans
  fiche un score plus bas (statut `partiel`). Ce désaccord est **attendu** et
  publié.
- **Personnes exposées** : leurs profils sont plus longs (5 à 8 trouvailles). La
  longueur du profil peut influencer le jugement humain.
- **Une seule annotatrice ou un seul annotateur principal**, plus un second sur
  30 paires de test : l'accord inter-annotateurs borne l'accord qu'on peut attendre
  du moteur.
