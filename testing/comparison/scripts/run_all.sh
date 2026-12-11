#!/usr/bin/env bash
# Full, reproducible pipeline: deletes results/ and graph_exports/by-joern/, then regenerates
# everything from scratch.
#
# Usage (Git Bash, from any folder):   bash scripts/run_all.sh
#
# Optional environment variables:
#   JOERN_HOME        Joern installation folder        (default: /c/Developpement/Joern-cli)
#   JAVATEST_SRC      analysed Java project            (default: see scripts/config.py)
#   RETRO_DOC_EXPORT  retro-doc export of that project (default: see scripts/config.py)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"     # testing/comparison/
TESTING="$(cd "$ROOT/.." && pwd)"                             # retro-doc/testing/
JOERN_HOME="${JOERN_HOME:-/c/Developpement/Joern-cli}"
export JAVATEST_SRC="${JAVATEST_SRC:-$TESTING/repos-test/JavaTest}"
RES="$ROOT/results"
BY_JOERN="$TESTING/graph_exports/by-joern"                    # must match config.BY_JOERN
export PYTHONDONTWRITEBYTECODE=1                                # no __pycache__ in scripts/

REPO="$(cd "$TESTING/.." && pwd)"                             # retro-doc/
win() { cygpath -w "$1"; }   # Joern's .bat scripts expect Windows paths
# Path as written in results: relative to the project root ("retro-doc/..."), unchanged if outside.
rel() { local p; p="$(cd "$1" && pwd)"; case "$p" in "$REPO"/*) echo "$(basename "$REPO")/${p#"$REPO"/}";; *) echo "$p";; esac; }

echo "== 0. Clean results/"
rm -rf "$RES"
mkdir -p "$RES/joern" "$RES/reference/javap" "$RES/analysis"
{
  echo "joern: $(ls "$JOERN_HOME/lib" | sed -n 's/^io\.joern\.joern-cli-\(.*\)\.jar$/\1/p')"
  echo "javac: $(javac -version 2>&1)"
  echo "python: $(python --version 2>&1)"
  echo "sources: $(rel "$JAVATEST_SRC")"
} > "$RES/versions.txt"

echo "== 1. Joern: build the Code Property Graph (cpg.bin)"
"$JOERN_HOME/joern-parse.bat" "$(win "$JAVATEST_SRC")" --language javasrc -o "$(win "$RES/joern/cpg.bin")"

echo "== 2. Joern: export the native AST and CFG (one DOT file per method)"
"$JOERN_HOME/joern-export.bat" "$(win "$RES/joern/cpg.bin")" --repr ast --format dot -o "$(win "$RES/joern/ast_dot")"
"$JOERN_HOME/joern-export.bat" "$(win "$RES/joern/cpg.bin")" --repr cfg --format dot -o "$(win "$RES/joern/cfg_dot")"

echo "== 3. Joern: export the full graph as JSON (input of the comparison)"
"$JOERN_HOME/joern-export.bat" "$(win "$RES/joern/cpg.bin")" --repr all --format graphson -o "$(win "$RES/joern/graphson")"

echo "== 4. Joern: copy laid out like the retro-doc export, in graph_exports/by-joern (for side-by-side reading)"
rm -rf "$BY_JOERN"
python "$TESTING/scripts/export_graphs_joern.py"

echo "== 5. Reference: compile with javac, disassemble with javap"
CLASSES="$(mktemp -d)"
javac -g -parameters -encoding UTF-8 -d "$CLASSES" $(find "$JAVATEST_SRC" -name "*.java")
for f in $(find "$CLASSES" -name "*.class"); do
  javap -p -v -c -l "$f" | grep -v -E "^Classfile |^  Last modified |^  SHA-256 checksum " \
    > "$RES/reference/javap/$(basename "$f" .class).txt"
done
rm -rf "$CLASSES"

echo "== 6. Compare Joern, retro-doc and the reference"
python "$ROOT/scripts/compare.py"

echo "== 7. Test the comparator on known cases of JavaTest"
TESTS_OK=1
python "$ROOT/scripts/tests.py" || TESTS_OK=0   # the report is written anyway, with a warning

echo "== 8. Write the report and the human review sheet"
python "$ROOT/scripts/report.py"

if [ "$TESTS_OK" = 0 ]; then
  echo "== FAILED: at least one comparator test failed (see section 1.2 of results/analysis/report.md)"
  exit 1
fi
echo "== Done. Results in $RES"
