# Comparaison des AST et CFG de Joern et de retro-doc

Ce document explique **ce qui est fait, comment, et comment le refaire**. Il ne contient
volontairement **aucun résultat** : tous les chiffres, tableaux, exemples et verdicts se trouvent
dans `results/analysis/report.md`, un fichier écrit entièrement par un programme. Relancer la
procédure du § 5 le régénère à l'identique. Aucun résultat ne provient donc d'une analyse faite
à la main ou par un assistant.

---

## 1. Objet

retro-doc est un outil qui produit, pour un dossier de code, des graphes **AST**, **CFG** et
**DFG**. Joern est un outil open source qui produit lui aussi des AST et des CFG, ainsi que beaucoup d'autre graphes. La demande
comporte trois questions :

1. produire avec Joern les AST et CFG d'un projet de test ;
2. vérifier que les AST et CFG de Joern contiennent les informations trouvées par retro-doc ;
3. déterminer lesquels sont les meilleurs : ceux de Joern ou ceux de retro-doc.

Note : 

1. Le language du projet de test est Java
2. Le DFG n'est pas comparé. Joern n'en produit pas un directement mais en possède un équivalent (dépendances de données) qui pourrait faire l'objet d'une étude similaire.

## 2. Notions

- **AST** (*arbre syntaxique abstrait*) : le **plan** du programme. Il dit quels fichiers,
  classes et méthodes existent, ce que chaque méthode reçoit et renvoie, et quelles instructions
  elle contient.
- **CFG** (*graphe de flot de contrôle*) : le **plan de circulation** d'une méthode. Il dit dans
  quel ordre les instructions peuvent s'exécuter, où le programme choisit un chemin (`if`), où il
  répète (boucles) et où il s'arrête (`return`, `throw`).
- **Bytecode** : la forme compilée d'un programme Java, celle que la machine exécute. Il est
  produit par le compilateur officiel `javac` et peut être lu en clair avec `javap`.
- **Complexité cyclomatique** : le nombre de chemins indépendants dans une méthode. Plus il est
  élevé, plus la méthode est difficile à comprendre et à tester.

## 3. Démarche

### 3.1 Trois sources pour chaque information

Quand deux outils ne sont pas d'accord, il faut un arbitre. Aucun des deux outils n'est pris comme
vérité : chaque information est comparée à une **référence indépendante**, construite à partir du
projet lui-même.

| Source | D'où elle vient |
|---|---|
| **Joern** | Le graphe complet produit par Joern sur le projet (étapes 1 à 3 du § 5.3). |
| **retro-doc** | L'export JSON déjà existant de retro-doc pour ce projet. Il est utilisé tel quel et n'est pas régénéré. |
| **Référence** | Le projet compilé par `javac` puis lu avec `javap` (étape 5 du § 5.3), et son code source. |

La référence s'appuie sur deux éléments :

- **Le bytecode** donne les déclarations exactes : classes, champs, méthodes, types, paramètres,
  héritage. Il donne aussi **tous les sauts** que la machine peut faire : instruction suivante,
  conditions, boucles, `switch`, `return`, `throw`, passage vers un `catch`. Rapportés aux numéros
  de ligne du code, ces sauts forment le **vrai plan de circulation** de chaque méthode, puisque
  c'est exactement ce qui sera exécuté.
- **Le code source** donne ce que le bytecode ne conserve pas : les mots-clés tels qu'ils sont
  écrits, les annotations, le début et la fin de chaque méthode, le texte des instructions et la
  complexité cyclomatique.

### 3.2 Ce qui est comparé

**Volet AST.** Le programme relève chaque information élémentaire de structure du projet :
- paquet, imports ;
- pour chaque type : nom, nom qualifié, nature (classe, interface, enum), modificateurs, classe
  mère, interfaces, annotations, lignes de début et de fin, constantes d'enum ;
- pour chaque champ : type, modificateurs, ligne ;
- pour chaque méthode et constructeur : type de retour, nom et type de chaque paramètre,
  modificateurs, annotations, lignes de début et de fin ;
- pour chaque ligne qui porte une instruction : la présence de cette instruction et son texte.

Pour chaque information, il note la valeur de la référence, celle de Joern et celle de retro-doc.
Il juge ensuite chaque outil : **présent** ou absent, et s'il est présent, **correct** ou non.

**Volet CFG.** Pour chaque méthode et chaque constructeur qui contient du code, le programme
compare **trois CFG** : celui de Joern, celui de retro-doc et celui de la référence. Il vérifie
aussi que le texte affiché sur chaque point du CFG reproduit bien le code.

### 3.3 Comparer des CFG de finesse différente

Les deux outils ne découpent pas le code au même niveau de détail.
- **Joern** crée un point par morceau d'expression : dans `a = Math.abs(a)`, il crée un point
  pour `a`, un pour `Math`, un pour l'appel et un pour l'affectation.
- **retro-doc** crée un point par instruction.

Les trois graphes sont donc ramenés au même niveau, par la même règle pour tous :
- une **étape** par instruction, repérée par sa première ligne (une instruction écrite sur
  plusieurs lignes compte pour une seule étape) ;
- les lignes qui ne portent pas d'instruction propre (`}`, `else`, `try`, `catch`, `finally`,
  `do`, ligne de déclaration de la méthode) sont « traversées » : un passage A → `}` → B devient
  A → B ;
- un **enchaînement** est un passage possible d'une étape à une autre. Chaque méthode a en plus
  une ENTRÉE et une SORTIE.

## 4. Règles de jugement

Ces règles sont des choix de méthode. Elles sont codées dans les scripts (fichiers indiqués entre
parenthèses) et s'appliquent de la même façon aux deux outils, sauf mention contraire.

### 4.1 Texte du code (`compare.py`, fonction `text_matches`)

Un texte fourni par un outil est jugé fidèle s'il est un extrait du texte de l'instruction dans
le source. Il peut aussi contenir l'instruction entière, comme pour une boucle dont l'outil
recopie tout le corps. La comparaison ignore :
- les espaces et retours à la ligne ;
- le `;` final ;
- les paramètres de types génériques (`List<Shape>` est accepté pour `List`) ;
- le préfixe `this.`.

Toute autre différence rend le texte incorrect.

### 4.2 AST (`compare.py`, fonctions `compare_type`, `compare_method`)

- **Modificateurs** d'un type ou d'une méthode : sont corrects s'ils contiennent tous ceux
  écrits dans le source, et rien qui ne soit vrai pour le compilateur. Par exemple, `abstract`
  est accepté sur une méthode d'interface même s'il n'est pas écrit. Pour un champ, l'égalité
  stricte avec le source est exigée.
- **Types** (retour, paramètres, champs) : comparés sans leurs paramètres génériques
  (`java.util.List`).
- **Classe mère et interfaces** : retro-doc ne fournit que le nom simple (`AbstractShape`) ; le
  nom simple est donc accepté pour retro-doc. Pour Joern, le nom qualifié exact est exigé.
  C'est la seule règle qui diffère entre les deux outils, et elle est favorable à retro-doc.
- **Type déclaré avec un nom qualifié erroné** : s'il existe dans le même fichier sous le même
  nom simple, il est compté comme présent, et son nom qualifié est compté comme une erreur à
  part.
- **Ligne de début** : la ligne de la déclaration ou celle de sa première annotation sont
  acceptées. **Ligne de fin** : la ligne de l'accolade fermante est exigée.
- **Instructions** : seules les lignes portant une instruction exécutable selon le bytecode sont
  examinées. Une déclaration sans valeur, comme `double x;`, n'en est pas une.
- Les méthodes générées par le compilateur et absentes du source ne sont pas comparées :
  constructeur par défaut, `values()`/`valueOf()` des enums, initialisations statiques, méthodes
  de pont. Le corps d'une lambda est compilé dans une méthode séparée : il n'est pas comparé
  comme une méthode, mais la ligne où elle est écrite reste une étape de la méthode qui la
  contient.

### 4.3 CFG (`java_reference.py`, `compare.py`, fonction `compare_cfg`)

- Un enchaînement de l'outil est :
  - **correct** s'il existe dans le bytecode ;
  - **exceptionnel** s'il n'existe que par la table des exceptions (vers un `catch`). Il est
    accepté, mais pas exigé ;
  - **impossible** s'il n'existe pas du tout ;
  - **manquant** s'il existe dans le bytecode, hors exceptions, mais pas chez l'outil.
- La relance d'erreur générée par `javac` à la fin d'un bloc `finally` est classée exceptionnelle
  : elle ne correspond à aucun `throw` écrit dans le code.
- Les arêtes marquées `exception` par retro-doc partent du `try` lui-même. Elles sont comptées à
  part, comme **approximatives**, et non comme impossibles.
- Un CFG est **entièrement correct** s'il n'a ni étape manquante, ni enchaînement manquant, ni
  enchaînement impossible.
- **Complexité cyclomatique** de référence, calculée sur le source : la convention *classique*
  compte 1 plus chaque `if`, `for`, `while`, `case`, `catch` et `?:` ; la convention *étendue*
  compte en plus chaque `&&` et `||`. Pour Joern, la valeur est calculée sur son graphe complet
  (arêtes − nœuds + 2). Pour retro-doc, c'est la valeur fournie dans son export.

### 4.4 Texte des points du CFG (`compare.py`, fonction `label_check`)

Chaque point est classé :
- **fidèle** : son texte respecte la règle du § 4.1 pour l'instruction de sa ligne ;
- **élément implicite rendu explicite** : l'outil écrit ce que le code sous-entend, par exemple
  `this`, ou `Classe.champ` pour un champ statique, ou une déclaration multiple découpée ;
- **technique** : un point créé par l'outil sans texte dans le source, comme une variable interne
  `$idx0`, un `<lambda>` ou un point sans numéro de ligne ;
- **altéré** : dans tous les autres cas.

### 4.5 Types d'altérations (`report.py`, fonction `text_alteration_kind`)

Les textes jugés faux sont classés automatiquement, par la première règle qui s'applique :
1. sous-expression remplacée par un mot générique (`BinaryOperation`…) ;
2. affectation composée perdue (`x += y` devenu `x = y`) ;
3. nom d'objet ou de classe remplacé par `str.` ;
4. nombre transformé en texte (`0` devenu `"0"`) ;
5. indice de tableau perdu ;
6. négation `!` perdue ;
7. autre différence.

### 4.6 Verdict (`report.py`, liste `CRITERIA`)

Le rapport compare les deux outils sur une liste fixe de critères :
- informations d'AST fournies ;
- informations d'AST fournies et correctes ;
- méthodes ayant un CFG ;
- enchaînements de référence retrouvés ;
- enchaînements impossibles ;
- CFG entièrement corrects ;
- textes de points altérés ;
- complexités conformes à une convention.

Pour chaque critère, l'outil qui a la valeur la plus élevée l'emporte, sauf pour les
enchaînements impossibles et les textes altérés, où c'est la plus faible. Le rapport indique
combien de critères chaque outil remporte.

### 4.7 Tests du comparateur sur des cas connus (`tests.py`)

Les contrôles de cohérence (§ 8.1) sont génériques : ils doivent être vrais pour n'importe quel
projet, mais ils ne disent pas si le comparateur **juge** correctement. Pour cela, `tests.py`
vérifie, sur des endroits précis du code de `JavaTest`, que le comparateur arrive à la conclusion
attendue.

Les valeurs attendues ont été établies une fois, en lisant le code Java et son bytecode, pendant
la mise au point de la première version de l'outil (`testing/comparison-beta/scripts/verify.py`).
Elles sont écrites dans le script et revérifiées automatiquement à chaque exécution. Elles ne
produisent aucun résultat de l'étude : le rapport n'en retient que « réussi » ou « échoué ».

| Famille | Ce qui est vérifié | Exemples |
|---|---|---|
| Référence (6 tests) | La référence tirée du bytecode correspond au code source | 17 types et 121 méthodes ; le CFG de `gcd` est exactement celui qu'on lit dans le code ; la relance d'erreur générée par `javac` pour un `finally` n'est pas exigée |
| Vraies erreurs de retro-doc (14 tests) | Des erreurs de retro-doc vérifiées dans le code sont bien détectées, et Joern n'est pas accusé à tort | l'arête 44 → 47 de `gcd` est impossible ; `e >>= 1` noté `e = 1` est faux ; le corps du `do … while` de `sqrtNewton` est manquant ; le texte `if (swapped)` pour `if (!swapped)` est altéré ; aucun texte de Joern n'est altéré |
| Faux positifs corrigés (8 tests) | Des cas jugés faux à tort pendant la mise au point restent jugés corrects | instruction écrite sur plusieurs lignes ; `this.` ajouté par Joern ; `double previous;` (déclaration sans valeur) ; une seule information correcte de retro-doc absente de Joern (`default`) |
| Tolérance de forme (5 tests) | Les réécritures neutres sont acceptées, les altérations refusées | `List` pour `List<Shape>` accepté ; `str.abs` pour `Math.abs` refusé |

La première version comptait 36 tests. Les 3 qui ne figurent pas ici sont devenus des contrôles de
cohérence génériques (§ 8.1) : chaque ligne exécutée existe dans le source, chaque étape de la
référence est dans sa méthode, chaque méthode a un chemin vers la sortie.

- **Si un test échoue**, le rapport est quand même écrit, mais avec un avertissement en tête et le
  détail de l'échec dans sa section 1.2 ; `run_all.sh` se termine alors avec le code 1. Les
  résultats ne doivent pas être utilisés avant d'avoir compris la cause : export retro-doc
  régénéré, autre version de Joern, ou règle du comparateur modifiée.
- **Les tests sont propres à `JavaTest`.** Pour un autre projet (`JAVATEST_SRC`), ils sont notés
  « non applicables » dans le rapport.

## 5. Reproduire

### 5.1 Prérequis

| Élément | Emplacement utilisé | Variable pour le changer |
|---|---|---|
| Joern (version notée dans `results/versions.txt`) | `C:\Developpement\Joern-cli` | `JOERN_HOME` |
| JDK Java 21 (`javac`, `javap`) | dans le `PATH` | — |
| Python 3, sans bibliothèque supplémentaire | dans le `PATH` | — |
| Git Bash (Windows) | — | — |
| Projet de test | `retro-doc/testing/repos-test/JavaTest` | `JAVATEST_SRC` |
| Export retro-doc du projet ( produit par le script `retro-doc/testing/scripts/export_graphs_retro-doc.py`) | `retro-doc/testing/graph_exports/by-retro-doc/JavaTest` | `RETRO_DOC_EXPORT` |


### 5.2 Une seule commande

Depuis Git Bash, dans le dossier `retro-doc/testing/comparison` :

```bash
bash scripts/run_all.sh
```

La commande supprime `results/` et `retro-doc/testing/graph_exports/by-joern/`, puis les
régénère entièrement. Si un
emplacement diffère, il suffit de le préciser devant la commande, par exemple :
`JOERN_HOME=/c/joern/joern-cli bash scripts/run_all.sh`.

> **Windows.** Sous Git Bash, les commandes Joern sans extension (`joern-parse`…) échouent. Le
> script appelle donc les versions `.bat` avec des chemins Windows complets.

### 5.3 Ce que fait la commande, étape par étape

| Étape | Commande exécutée | Produit |
|---|---|---|
| 0 | suppression de `results/`, relevé des versions des outils | `results/versions.txt` |
| 1 | `joern-parse.bat <projet> --language javasrc` | `results/joern/cpg.bin` |
| 2 | `joern-export.bat --repr ast --format dot`, puis `--repr cfg` | `results/joern/ast_dot/`, `results/joern/cfg_dot/` |
| 3 | `joern-export.bat --repr all --format graphson` | `results/joern/graphson/export.json` |
| 4 | suppression de l'ancien dossier, puis `python ../scripts/export_graphs_joern.py` (dans `retro-doc/testing/scripts/`, à côté de `export_graphs_retro-doc.py`) | `retro-doc/testing/graph_exports/by-joern/` (à côté de `by-retro-doc/`). Copie de lecture uniquement, non utilisée par la comparaison (voir § 7) |
| 5 | `javac -g -parameters` dans un dossier temporaire, puis `javap -p -v -c -l` pour chaque classe | `results/reference/javap/` |
| 6 | `python scripts/compare.py` | `results/analysis/results.json` |
| 7 | `python scripts/tests.py` (tests du § 4.7 ; en cas d'échec, la suite continue mais la commande finit avec le code 1) | `results/analysis/tests.json` |
| 8 | `python scripts/report.py` | `results/analysis/report.md`, `results/analysis/review_sheet.md` |

### 5.4 Ce qui est identique d'une exécution à l'autre

Deux exécutions successives produisent des fichiers identiques octet par octet, à deux
exceptions près : `cpg.bin` et `export.json`, les fichiers internes de Joern, changent à chaque
exécution. Leur contenu est cependant équivalent : tous les fichiers qui en sont tirés sont
identiques (DOT, `by-joern`, `results.json`, `tests.json`, `report.md`, `review_sheet.md`).

## 6. Le dossier `scripts/`

```
scripts/
├── run_all.sh          enchaîne toutes les étapes (le seul script à lancer)
├── config.py           emplacements de tous les fichiers
├── joern_graph.py      lecture du graphe Joern exporté en JSON
├── java_reference.py   lecture du code source et construction de la référence (bytecode)
├── compare.py          étape 6 : comparaison Joern / retro-doc / référence
├── tests.py            étape 7 : tests du comparateur sur des cas connus de JavaTest
└── report.py           étape 8 : rapport de résultats et fiche de relecture

retro-doc/testing/scripts/   (scripts d'export, rangés avec export_graphs_retro-doc.py)
└── export_graphs_joern.py  étape 4 : copie des graphes Joern rangée comme l'export retro-doc
                            (utilise config.py et joern_graph.py ci-dessus)
```

| Script | Ce qu'il fait | Lit | Écrit |
|---|---|---|---|
| `run_all.sh` | Vide `results/` et `graph_exports/by-joern/`, lance Joern, `javac`, `javap` et les scripts Python dans l'ordre du § 5.3. | — | tout `results/`, `graph_exports/by-joern/` |
| `config.py` | Définit les emplacements des entrées (modifiables par variables d'environnement) et des sorties. | — | — |
| `joern_graph.py` | Charge le graphe complet de Joern et permet de le parcourir : nœuds par type, enfants, parent, méthodes du projet. | `graphson/export.json` | — |
| `java_reference.py` | **Source** : début et fin des méthodes, lignes portant une instruction, première ligne d'une instruction sur plusieurs lignes, complexité cyclomatique. **Bytecode** : déclarations exactes et plan de circulation de chaque méthode. Contient aussi la règle commune du § 3.3. | sources, `javap/` | — |
| `../../scripts/export_graphs_joern.py` | Range les AST et CFG de Joern comme l'export retro-doc : un `ast.json` par fichier source, un `cfg/<méthode>.json` par méthode. Cette copie sert uniquement à ouvrir les deux exports côte à côte : ni `compare.py` ni les verdicts du rapport ne l'utilisent (§ 7). | `graphson/export.json` | `graph_exports/by-joern/` |
| `compare.py` | Applique les règles du § 4 à chaque information d'AST et à chaque CFG, et fait les contrôles de cohérence (§ 8.1). | `export.json`, `javap/`, sources, export retro-doc | `results.json` |
| `tests.py` | Vérifie que le comparateur juge correctement des cas connus de `JavaTest` (§ 4.7). Code de sortie 1 si un test échoue. | `results.json`, `javap/` | `tests.json` |
| `report.py` | Calcule tous les totaux, tableaux, listes et verdicts, reprend le résultat des tests, et tire au sort l'échantillon de la fiche de relecture. | `results.json`, `tests.json`, sources, dossiers de `results/joern/` | `report.md`, `review_sheet.md` |

Les scripts sont rédigés en anglais (noms, commentaires, messages).

## 7. Le dossier `results/`

Tout son contenu est produit par `scripts/run_all.sh` et peut être supprimé sans risque.

```
results/
├── versions.txt                 versions de Joern, javac et Python utilisées
├── joern/                       production de Joern (réponse à la question 1)
│   ├── cpg.bin                  graphe complet, format interne de Joern
│   ├── ast_dot/                 AST natifs, un fichier DOT par méthode
│   ├── cfg_dot/                 CFG natifs, un fichier DOT par méthode
│   └── graphson/export.json     graphe complet en JSON
├── reference/
│   └── javap/                   bytecode de chaque classe, en texte lisible
└── analysis/
    ├── results.json             détail de chaque comparaison
    ├── tests.json               résultat des tests du comparateur
    ├── report.md                rapport de résultats (en anglais)
    └── review_sheet.md          fiche de relecture humaine (en anglais)
```

| Fichier | Produit à l'étape | Contenu | Usage |
|---|---|---|---|
| `versions.txt` | 0 | Versions de Joern, `javac` et Python, chemin du projet | Savoir avec quels outils les résultats ont été obtenus |
| `joern/cpg.bin` | 1 | Le *Code Property Graph* : AST, CFG, flot de données, appels… | Rouvrir le graphe dans la console Joern ; point de départ des étapes 2 et 3 |
| `joern/ast_dot/`, `joern/cfg_dot/` | 2 | Les AST et CFG tels que Joern les exporte, sans transformation. Fichiers numérotés ; le nom de la méthode figure sur la première ligne (`digraph "nom"`). Les méthodes de la bibliothèque Java appelées par le projet sont incluses. | Visualisation avec Graphviz |
| `joern/graphson/export.json` | 3 | Le graphe complet en JSON, avec toutes les propriétés des nœuds (code, ligne, type…) | Seule donnée Joern lue par la comparaison |
| `reference/javap/<Classe>.txt` | 5 | Le bytecode d'une classe : déclarations, instructions, sauts, tables des lignes et des exceptions. Une classe interne s'écrit `Externe$Interne.txt`. | Base de la référence ; consultable pour vérifier un cas |
| `analysis/results.json` | 6 | Quatre parties : `inputs` (projet analysé), `checks` (contrôles de cohérence), `ast` (une ligne par information comparée) et `cfg` (une ligne par méthode) | Source unique de tous les résultats ; permet de retrouver le verdict de n'importe quel cas |
| `analysis/tests.json` | 7 | Pour chaque test du § 4.7 : famille, intitulé, réussi ou non, et détail en cas d'échec | Repris dans la section 1.2 du rapport |
| `analysis/report.md` | 8 | **Tous les résultats** (voir § 8) | Lecture des résultats |
| `analysis/review_sheet.md` | 8 | Un échantillon d'écarts tirés au sort, avec le code concerné et des cases à cocher | Relecture humaine (§ 8.2) |

**Copie rangée comme l'export retro-doc (étape 4).** Elle n'est pas dans `results/` mais dans
`retro-doc/testing/graph_exports/by-joern/JavaTest/…`, à côté de `by-retro-doc/JavaTest/…`, pour
ouvrir les deux exports côte à côte. Pour chaque fichier Java : `ast.json` (paquet, imports, types,
champs, méthodes et arbre des instructions) et `cfg/<méthode>.json`. Elle est aussi supprimée et
régénérée par `run_all.sh`.

> **Copie pour lecture humaine uniquement.** `by-joern/` ne sert qu'à disposer des graphes Joern
> dans le même format que l'export retro-doc, pour comparer à l'œil un fichier avec son équivalent
> si besoin. **Aucun résultat n'en dépend** :
> - `compare.py` lit directement le graphe complet de Joern (`results/joern/graphson/export.json`),
>   jamais `by-joern/` ;
> - `report.py` se contente de compter ses fichiers pour la ligne d'inventaire du rapport.
>
> Supprimer ce dossier ou sauter l'étape 4 ne change ni `results.json`, ni les verdicts du rapport
> (seul le nombre de fichiers affiché dans cette ligne passerait à 0).

**Structure de `results.json`.**
- Chaque ligne de `ast` comporte les champs suivants :
  - `category` et `attribute` : la nature de l'information ;
  - `item` : l'élément concerné ;
  - `reference`, `joern` et `retro_doc` : les trois valeurs (`MISSING` si l'outil ne fournit
    pas l'information) ;
  - `joern_present`, `joern_correct`, `retro_present` et `retro_correct` : les verdicts.
- Chaque ligne de `cfg` comporte les champs suivants :
  - `method`, `file` et `lines` : la méthode et son emplacement ;
  - `reference` : les étapes et enchaînements attendus et les deux complexités ;
  - `joern` et `retro_doc` : vides si l'outil n'a pas de CFG pour cette méthode. Sinon, ils
    donnent les étapes et enchaînements corrects, manquants, impossibles et exceptionnels, le
    classement des textes des points (`labels_*`) et la complexité de l'outil (`cc_tool`).

## 8. Lire les résultats

### 8.1 Le rapport `results/analysis/report.md`

Le rapport est écrit en anglais et suit les trois questions :

| Section du rapport | Contenu |
|---|---|
| 0. Inputs and tool versions | Projet analysé, export retro-doc, versions des outils |
| 1. Checks | **1.1** Contrôles automatiques de cohérence des entrées et de la référence : chaque contrôle doit être vrai pour tous les fichiers, classes ou méthodes. **1.2** Tests du comparateur sur des cas connus (§ 4.7). Un contrôle ou un test en échec est signalé par un avertissement en tête du rapport, et les résultats ne doivent pas être utilisés. |
| 2. Summary | Les critères du § 4.6, les valeurs des deux outils et le gagnant de chaque critère |
| 3. Step 1 | Les fichiers produits par Joern (question 1) |
| 4. Step 2 | Pour chaque type d'information fournie par retro-doc : combien sont aussi fournies par Joern, et combien sont correctes chez Joern. Liste de toutes les informations correctes chez retro-doc mais absentes ou fausses chez Joern (question 2). |
| 5. Step 3 — AST | Présence et exactitude de chaque type d'information pour les deux outils, informations incorrectes de chaque outil avec exemples, types d'altérations du texte |
| 6. Step 3 — CFG | Étapes et enchaînements, complexité, textes des points du CFG, puis la **liste complète** des enchaînements impossibles et des éléments manquants, avec la ligne de code concernée |

### 8.2 La fiche de relecture `results/analysis/review_sheet.md`

Le programme de comparaison applique des règles (§ 4). Les tests du § 4.7 vérifient qu'il les
applique correctement, mais seulement sur des cas connus à l'avance. La fiche complète ce
contrôle : elle permet à une personne de vérifier le programme sur un échantillon tiré au sort.
Elle contient :
- des enchaînements jugés impossibles ;
- des textes d'instructions jugés faux ;
- des textes de points du CFG jugés altérés ;
- des **témoins**, c'est-à-dire des enchaînements jugés corrects, pour vérifier que le programme
  n'approuve pas n'importe quoi.

Chaque cas est tiré au sort, mais le tirage est reproductible : la même graine redonne les mêmes
cas. Pour chaque cas, la fiche montre l'extrait de code et le jugement du programme. Le relecteur
coche *Confirmed* (confirmé) ou *Disputed* (contesté), puis remplit le bilan en fin de fiche.

Cette relecture est la seule étape humaine. Elle ne produit aucun résultat : elle sert à
contrôler le programme. Une fiche remplie doit être conservée à part, car `run_all.sh` régénère
une fiche vierge.

## 9. Limites de la démarche

- **Un seul projet**, petit et en Java. Les conclusions valent pour ce projet ; un autre projet
  se compare en changeant `JAVATEST_SRC` et `RETRO_DOC_EXPORT`.
- **Les CFG sont comparés au niveau de l'instruction**, pas au niveau plus fin de chaque morceau
  d'expression, que retro-doc ne représente pas.
- **Les tests du comparateur ne couvrent que des cas connus** de `JavaTest` (§ 4.7). Ils
  garantissent que le comparateur ne se dégrade pas sur ces cas, pas qu'il juge bien tous les
  autres : c'est le rôle de la fiche de relecture (§ 8.2).
- **La référence dépend du compilateur** `javac`. Sa version est notée dans `versions.txt`.
- **Les enchaînements vers un `catch` ne sont exigés d'aucun outil.** Ils sont seulement
  acceptés.
- **L'export retro-doc est pris tel quel.** S'il est régénéré, il faut relancer
  `run_all.sh`.
- **Le DFG n'est pas comparé.** Joern en possède un équivalent (dépendances de données) qui
  pourrait faire l'objet d'une étude similaire.
