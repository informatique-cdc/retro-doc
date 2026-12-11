# Testing

Guides pour lancer Retro-Doc en local, exporter les graphes générés et les comparer avec Joern.

## Sommaire

| # | Guide | Contenu |
|---|---|---|
| 1 | [Lancer Retro-Doc en local](01-local-testing.md) | Configurer les `.env`, démarrer MongoDB, Gotenberg et Azurite, puis lancer le worker (port 7071), le backend (port 8000) et le front (port 4200). |
| 2 | [Exporter les graphes AST / CFG / DFG](02-export-graphs.md) | Trouver l'`_id` du dépôt analysé dans MongoDB, puis exporter ses graphes en JSON avec [`scripts/export_graphs_retro-doc.py`](scripts/export_graphs_retro-doc.py). |
| 3 | [Joern](03-joern.md) | Présentation de Joern, installation sous Windows, création du CPG, export des graphes avec `joern-export` et visualisation des fichiers DOT. |
| 4 | [Bug Windows : `joern cpg.bin`](04-joern-bug-windows.md) | Pourquoi `joern <chemin\vers\cpg.bin>` plante au démarrage sous Windows, comment contourner le problème et utiliser la version corrigée. |

## Autres contenus du dossier

- [`repos-test/JavaTest/`](repos-test/JavaTest/) : petit projet Java (packages `math` et `geometry`) qui sert de dépôt de test.
- [`scripts/`](scripts/) : les deux scripts d'export, qui écrivent dans `graph_exports/` :
  - [`export_graphs_retro-doc.py`](scripts/export_graphs_retro-doc.py) : export des graphes retro-doc depuis MongoDB (voir le guide 2) ;
  - [`export_graphs_joern.py`](scripts/export_graphs_joern.py) : graphes Joern rangés comme l'export retro-doc, pour lecture côte à côte uniquement (voir [05-retro-doc-vs-joern.md](05-retro-doc-vs-joern.md)).
- [`graph_exports/`](graph_exports/) : graphes exportés (AST, CFG, etc.), rangés par outil, puis par fichier source :
  - [`by-retro-doc/`](graph_exports/by-retro-doc/) : produit par `scripts/export_graphs_retro-doc.py` ;
  - [`by-joern/`](graph_exports/by-joern/) : produit par `scripts/export_graphs_joern.py`. Simple copie des graphes Joern au même format que `by-retro-doc/`, pour les comparer à l'œil si besoin. La comparaison automatique ne l'utilise pas : elle lit directement le graphe complet de Joern (`comparison/results/joern/graphson/export.json`).
