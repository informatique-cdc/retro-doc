# Testing

Guides pour lancer Retro-Doc en local, exporter les graphes générés et les comparer avec Joern.

## Sommaire

| # | Guide | Contenu |
|---|---|---|
| 1 | [Lancer Retro-Doc en local](01-local-testing.md) | Configurer les `.env`, démarrer MongoDB, Gotenberg et Azurite, puis lancer le worker (port 7071), le backend (port 8000) et le front (port 4200). |
| 2 | [Exporter les graphes AST / CFG / DFG](02-export-graphs.md) | Trouver l'`_id` du dépôt analysé dans MongoDB, puis exporter ses graphes en JSON avec [`export_graphs.py`](export_graphs.py). |
| 3 | [Joern](03-joern.md) | Présentation de Joern, installation sous Windows, création du CPG, export des graphes avec `joern-export` et visualisation des fichiers DOT. |
| 4 | [Bug Windows : `joern cpg.bin`](04-joern-bug-windows.md) | Pourquoi `joern <chemin\vers\cpg.bin>` plante au démarrage sous Windows, comment contourner le problème et utiliser la version corrigée. |

## Autres contenus du dossier

- [`repos-test/JavaTest/`](repos-test/JavaTest/) : petit projet Java (packages `math` et `geometry`) qui sert de dépôt de test.
- [`export_graphs.py`](export_graphs.py) : script d'export des graphes depuis MongoDB (voir le guide 2).
- [`graph_exports/`](graph_exports/) : graphes exportés (AST, CFG, etc.), rangés par outil, puis par fichier source.
