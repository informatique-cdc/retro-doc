"""All file locations used by the scripts (single place to edit).

Inputs can be overridden with environment variables:
    JAVATEST_SRC       analysed Java project
    RETRO_DOC_EXPORT   retro-doc export of that project (ast.json / cfg/*.json per source file)
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent           # comparison/
WORKSPACE = ROOT.parent.parent                          # _MON_DOSSIER/

# ----------------------------------------------------------------------------- inputs
SOURCES = Path(os.environ.get("JAVATEST_SRC")
               or WORKSPACE / "retro-doc" / "testing" / "repos-test" / "JavaTest")
RETRO_DOC = Path(os.environ.get("RETRO_DOC_EXPORT")
                 or WORKSPACE / "retro-doc" / "testing" / "graph_exports" / "by-retro-doc" / "JavaTest")
PROJECT_NAME = SOURCES.name

# ----------------------------------------------------------------------------- outputs
RESULTS = ROOT / "results"
JOERN = RESULTS / "joern"
JOERN_GRAPHSON = JOERN / "graphson" / "export.json"     # full Joern graph, JSON
BY_JOERN = JOERN / "by-joern"                           # Joern AST / CFG laid out like retro-doc
JAVAP = RESULTS / "reference" / "javap"                 # disassembled bytecode (reference)
ANALYSIS = RESULTS / "analysis"
RESULTS_JSON = ANALYSIS / "results.json"
REPORT_MD = ANALYSIS / "report.md"
REVIEW_SHEET_MD = ANALYSIS / "review_sheet.md"
VERSIONS_TXT = RESULTS / "versions.txt"                 # tool versions written by run_all.sh
