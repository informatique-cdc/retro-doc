# Joern

## Liens utiles

| Ressource | Lien |
|---|---|
| Site officiel | <https://joern.io/> |
| Code source | <https://github.com/joernio/joern> |
| Documentation | <https://docs.joern.io/> |
| Spécification du CPG | <https://cpg.joern.io/> |

## À quoi sert Joern ?

Joern est un outil d'analyse statique de code. Il construit un **Code Property Graph (CPG)** à partir d'un dépôt de code source, principalement pour **détecter des bugs et des vulnérabilités**.

Le CPG regroupe dans un seul graphe plusieurs représentations du code :

- **AST** (*Abstract Syntax Tree*) : la structure syntaxique du code ;
- **CFG** (*Control Flow Graph*) : les chemins d'exécution possibles ;
- **CDG** (*Control Dependence Graph*) : les dépendances de contrôle ;
- **DDG** (*Data Dependence Graph*) : les dépendances de données ;
- **PDG** (*Program Dependence Graph*) : la combinaison du CDG et du DDG ;
- ainsi que d'autres informations (types, appels, etc.).

### Article fondateur

Le concept de Code Property Graph a été introduit dans l'article suivant :

> F. Yamaguchi, N. Golde, D. Arp, K. Rieck. *Modeling and Discovering Vulnerabilities with Code Property Graphs*. IEEE Symposium on Security and Privacy (S&P), 2014.
> <https://www.researchgate.net/publication/263658395_Modeling_and_Discovering_Vulnerabilities_with_Code_Property_Graphs>

L'idée centrale : fusionner l'AST, le CFG et le PDG en un seul graphe, puis rechercher des vulnérabilités en le parcourant avec des requêtes. Les auteurs ont appliqué cette méthode au noyau Linux et y ont découvert 18 vulnérabilités jusque-là inconnues.

### Langages couverts

Joern s'appuie sur un *frontend* par langage. Chaque frontend transforme le code source (ou binaire) en CPG.

| Langage | Frontend |
|---|---|
| C / C++ | `c2cpg` |
| Java (code source) | `javasrc2cpg` |
| Java (bytecode JVM) | `jimple2cpg` |
| JavaScript / TypeScript | `jssrc2cpg` |
| Python | `pysrc2cpg` |
| Kotlin | `kotlin2cpg` |
| PHP | `php2cpg` |
| Go | `gosrc2cpg` |
| Ruby | `rubysrc2cpg` |
| C# | `csharpsrc2cpg` |
| Swift | `swiftsrc2cpg` |
| Binaires (x86 / x64, via Ghidra) | `ghidra2cpg` |

Par défaut, `joern-parse` détecte automatiquement le langage. On peut aussi l'imposer avec `--language` (`--out` vaut cpg.bin par défaut):

```bash
joern-parse mon-repo --language javasrc --out cpg.bin
```

> ℹ️ Les frontends ne sont pas tous aussi avancés : C/C++, Java et JavaScript sont les plus aboutis. La liste à jour et le niveau de maturité de chaque frontend se trouvent sur <https://docs.joern.io/>.

---

## Installation sous Windows

### Prérequis

- **Java 21**

### Étapes

1. Ouvrir la page de la dernière release : <https://github.com/joernio/joern/releases/latest>
2. Télécharger `joern-cli-windows-x86_64.zip` (ou `joern-cli-windows-arm64.zip` sur un PC ARM).
3. Décompresser l'archive, par exemple dans `C:\joern`. On obtient alors `C:\joern\joern-cli\`.
4. Ajouter `C:\joern\joern-cli` au `PATH`.

---

## Utilisation

### 1. Créer le CPG (vu ci-dessus)

```bash
joern-parse mon-repo --out cpg.bin
```

### 2. Exporter les graphes

**Tout le graphe** (AST + CFG + CDG + DDG…), dans différents formats :

```bash
joern-export cpg.bin --repr all --format dot      --out out_graph
joern-export cpg.bin --repr all --format graphson --out out_json
joern-export cpg.bin --repr all --format graphml  --out out_graphml
```

**Un graphe par méthode** (exemple avec le CFG) :

```bash
joern-export cpg.bin --repr cfg --format dot --out out-cfg
```

### Options de `joern-export`

| Option | Rôle | Valeurs possibles |
|---|---|---|
| `--repr` | Type de graphe à exporter | `ast`, `cfg`, `cdg`, `ddg`, `pdg`, `cpg14` (par défaut), `cpg`, `all` |
| `--format` | Format de sortie | `dot` (par défaut), `graphml` (Gephi / yEd), `graphson`, `neo4jcsv` |
| `--out` | Dossier de sortie | Ne doit **pas** déjà exister |

> ⚠️ Les formats autres que `dot` n'acceptent que `--repr all` ou `--repr cpg`.

---

## Visualiser les fichiers DOT

Graphviz ne peut pas être installé sous Windows sur les postes ICDC (installation d'exécutables impossible). On passe donc par un terminal **Ubuntu (WSL)** :

```bash
sudo apt install graphviz
```

Pour générer une image à partir d'un fichier DOT :

```bash
dot -Tpng out-cfg/0-cfg.dot -o graphe.png
dot -Tsvg out-cfg/0-cfg.dot -o graphe.svg   # le SVG reste lisible sur les gros graphes
```
