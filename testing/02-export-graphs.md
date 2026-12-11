# Exporter les graphes AST / CFG / DFG en fichiers JSON

Ce guide explique comment récupérer en local, sous forme de fichiers JSON, les graphes générés par l'outil retro-doc pour un dépôt analysé.

> **Prérequis :** l'analyse du dépôt a déjà été lancée via retro-doc et les graphes sont stockés dans MongoDB (`mongodb://localhost:27017`, base `retro-doc-backend`).

---

## 1. Trouver l'`_id` du dépôt analysé

Le script d'export a besoin de l'identifiant MongoDB (`_id`) du dépôt. Trois façons de l'obtenir :

### Option A : extension MongoDB pour VS Code

1. Installer l'extension **MongoDB for VS Code**.
2. Cliquer sur l'icône MongoDB dans la barre latérale, puis **Add Connection**.
3. Coller la chaîne de connexion : `mongodb://localhost:27017`
4. Ouvrir la base `retro-doc-backend`, collection `repos`.

### Option B : `mongosh` dans le conteneur Docker

```bash
docker exec retro-mongo mongosh retro-doc-backend --quiet --eval "db.repos.find({}, {repo_url: 1, created_at: 1})"
```

Affiche l'`_id`, l'URL et la date de création de chaque dépôt.

### Option C : Python (depuis le dossier `worker`)

```bash
cd worker
uv run python -c "from pymongo import MongoClient; db=MongoClient('mongodb://localhost:27017')['retro-doc-backend']; [print(r['_id'], r.get('repo_url'), db.ast_graphs.count_documents({'repo_id': r['_id']})) for r in db.repos.find()]"
```

Affiche pour chaque dépôt : `_id`, URL, et nombre de graphes AST (utile pour repérer les dépôts réellement analysés).

---

## 2. Lancer l'export avec `export_graphs_retro-doc.py`

Le script [scripts/export_graphs_retro-doc.py](scripts/export_graphs_retro-doc.py) relie chaque graphe à son fichier source et écrit les JSON dans une arborescence qui reprend celle du dépôt.

Il se lance depuis le dossier `worker`, dont l'environnement `uv` fournit `pymongo` :

```bash
cd worker
uv run python ../testing/scripts/export_graphs_retro-doc.py <repo_id> [dossier_de_sortie]
```

Exemple :

```bash
uv run python ../testing/scripts/export_graphs_retro-doc.py 6650xxxxxxxxxxxxxxxxxxxx ../testing/graph_exports/by-retro-doc
```

| Argument             | Obligatoire | Description                                              |
|----------------------|-------------|----------------------------------------------------------|
| `repo_id`            | oui         | `_id` du dépôt trouvé à l'étape 1                        |
| `dossier_de_sortie`  | non         | Dossier cible (défaut : `graphs_export`, relatif au dossier courant) |

### Variables d'environnement (optionnelles)

| Variable                 | Valeur par défaut            |
|--------------------------|------------------------------|
| `MONGODB_CONNECTION_STR` | `mongodb://localhost:27017`  |
| `MONGODB_DB_NAME`        | `retro-doc-backend`          |

---

## 3. Résultat

```
graphs_export/
  src/main/java/com/x/Foo.java/
    ast.json              # AST du fichier
    cfg/<methode>.json    # un CFG par méthode
    dfg/<methode>.json    # un DFG par méthode
```

- Chaque fichier source devient un **dossier** portant son nom.
- Les fichiers CFG/DFG sont nommés d'après le type et la signature de la méthode (ex. `method_foo(int)_void.json`) ; les caractères interdits sont remplacés par `_`.
- En cas de collision de noms, un suffixe `~2`, `~3`… est ajouté.

En fin d'exécution, le script affiche un récapitulatif :

```
42 fichiers source, 42 AST, 310 CFG, 310 DFG exportés dans C:\...\graphs_export
```
