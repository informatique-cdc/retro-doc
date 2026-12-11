"""Write results/analysis/report.md and results/analysis/review_sheet.md from results.json
(and the comparator test outcomes from tests.json).

Every number, list and example in these two files is computed here from results.json and tests.json.
Classification rules (kinds of alterations, winner of each criterion) are written below as
code, so that re-running the script always gives the same documents.

Usage: python scripts/report.py [--count 8] [--seed 2026]
"""

import argparse
import ast as pyast
import json
import random
import re
from collections import Counter, OrderedDict, defaultdict

import config
import java_reference as ref

R = json.load(open(config.RESULTS_JSON, encoding="utf-8"))
A, C = R["ast"], R["cfg"]
TOOLS = ("joern", "retro_doc")
NAME = {"joern": "Joern", "retro_doc": "retro-doc"}


# ============================================================================ helpers
def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "–"


def code(file, line):
    return ref.source(file).line(line).strip() if isinstance(line, int) else line


def edge_txt(file, e):
    s, d = pyast.literal_eval(e)
    f = lambda x: x if isinstance(x, str) else f"L{x} `{code(file, x)[:70]}`"
    return f"{f(s)} → {f(d)}"


def md_cell(v, n=90):
    return str(v).replace("|", "\\|").replace("\n", " ")[:n]


def text_alteration_kind(tool_text, ref_text):
    """Rule-based kind of a statement text that does not match the code."""
    if re.search(r"\b(BinaryOperation|TernaryExpression|ArrayInitializer|ArrayCreator|UnaryOperation|"
                 r"Lambda|MethodReference|Cast|ObjectCreation|ForControl|ReferenceType)\b", tool_text):
        return "sub-expression replaced by a placeholder word (e.g. `BinaryOperation`)"
    if re.search(r"(\+=|-=|\*=|/=|%=|>>=|<<=|\+\+|--)", ref_text) and not re.search(r"(\+=|-=|\*=|/=|%=|>>=|<<=|\+\+|--)", tool_text):
        return "compound assignment lost (e.g. `x += y` written `x = y`)"
    if re.search(r"\bstr\.", tool_text) and not re.search(r"\bstr\.", ref_text):
        return "object or class name replaced by `str.`"
    if re.search(r'"[-\d.eE]+"', tool_text) and not re.search(r'"[-\d.eE]+"', ref_text):
        return "number turned into a string (e.g. `0` written `\"0\"`)"
    if "[" in ref_text and "[" not in tool_text:
        return "array index lost (e.g. `a[i] = v` written `a = v`)"
    if "!" in ref_text.replace("!=", "") and "!" not in tool_text.replace("!=", ""):
        return "negation `!` lost"
    return "other difference"


# ============================================================================ aggregates
CATS = OrderedDict()
for r in A:
    CATS.setdefault((r["category"], r["attribute"]), []).append(r)


def ast_stats(rows):
    s = Counter(n=len(rows))
    for r in rows:
        for t, k in (("joern", "J"), ("retro", "R")):
            s[k] += r[f"{t}_present"]
            s[k + "ok"] += r[f"{t}_correct"] is True
        if r["retro_present"]:
            s["R_in_J"] += r["joern_present"]
            s["R_in_J_ok"] += r["joern_present"] and r["joern_correct"] is True
    return s


tot = Counter()
for rows in CATS.values():
    tot.update(ast_stats(rows))

ref_edges_all = sum(len(r["reference"]["edges"]) for r in C)
ref_steps_all = sum(len(r["reference"]["steps"]) for r in C)
cfg = {t: Counter() for t in TOOLS}
for r in C:
    for t in TOOLS:
        d = r[t]
        if d is None:
            cfg[t]["missing_methods"] += 1
            cfg[t]["missing_ctors"] += r["constructor"]
            continue
        cfg[t]["covered"] += 1
        for k in ("steps_ok", "steps_missing", "edges_ok", "edges_missing", "edges_impossible",
                  "exceptional_edges_ok", "exceptions_approximate", "labels_altered"):
            cfg[t][k] += len(d[k])
        for k in ("labels_faithful", "labels_implicit", "labels_synthetic", "raw_nodes"):
            cfg[t][k] += d[k]
        cfg[t]["perfect"] += not (d["steps_missing"] or d["edges_impossible"] or d["edges_missing"])
        cc = d["cc_tool"]
        cfg[t]["cc_classic"] += cc == r["reference"]["cc_classic"]
        cfg[t]["cc_extended"] += cc == r["reference"]["cc_extended"]
        cfg[t]["cc_convention"] += cc in (r["reference"]["cc_classic"], r["reference"]["cc_extended"])
for t in TOOLS:
    cfg[t]["labels_total"] = sum(cfg[t][k] for k in ("labels_faithful", "labels_implicit",
                                                       "labels_synthetic", "labels_altered"))

# ============================================================================ verdict
# (criterion, joern value, retro-doc value, display, higher_is_better)
J, RD = cfg["joern"], cfg["retro_doc"]
CRITERIA = [
    ("AST facts provided", tot["J"], tot["R"], lambda v: f"{v} / {tot['n']}", True),
    ("AST facts provided and correct", tot["Jok"], tot["Rok"], lambda v: f"{v} / {tot['n']}", True),
    ("Methods with a CFG", J["covered"], RD["covered"], lambda v: f"{v} / {len(C)}", True),
    ("Reference CFG edges found (all methods)", J["edges_ok"], RD["edges_ok"], lambda v: f"{v} / {ref_edges_all}", True),
    ("Impossible CFG edges", J["edges_impossible"], RD["edges_impossible"], str, False),
    ("Fully correct CFGs", J["perfect"], RD["perfect"], lambda v: f"{v} / {len(C)}", True),
    ("Altered CFG node labels", J["labels_altered"], RD["labels_altered"], str, False),
    ("Cyclomatic complexity matching a convention", J["cc_convention"], RD["cc_convention"], lambda v: f"{v} / {len(C)}", True),
]


def winner(j, r, higher):
    if j == r:
        return "tie"
    return "Joern" if (j > r) == higher else "retro-doc"


wins = Counter(winner(j, r, h) for _, j, r, _, h in CRITERIA)

# ============================================================================ report.md
out = []
w = out.append
versions = config.VERSIONS_TXT.read_text(encoding="utf-8").strip() if config.VERSIONS_TXT.exists() else "(not recorded)"
inp = R["inputs"]

T = (json.load(open(config.TESTS_JSON, encoding="utf-8")) if config.TESTS_JSON.exists()
     else {"applicable": None, "tests": []})
failed_checks = [c for c in R["checks"] if not c["passed"]]
failed_tests = [t for t in T["tests"] if not t["passed"]]

w(f"# Joern vs retro-doc on `{config.PROJECT_NAME}`: results\n")
w("*This file is generated by `scripts/report.py` from `results/analysis/results.json` and "
  "`results/analysis/tests.json`. Do not edit it by hand: re-run `bash scripts/run_all.sh`. The method "
  "and the judgement rules are explained in `testing/05-retro-doc-vs-joern.md` (in French).*\n")
if failed_checks or failed_tests or T["applicable"] is None:
    w(f"> **WARNING: {len(failed_checks)} consistency check(s) and {len(failed_tests)} comparator test(s) "
      f"failed{' (tests not run)' if T['applicable'] is None else ''}. Do not use these results before "
      "the cause is understood (see section 1).**\n")
w("## 0. Inputs and tool versions\n")
w(f"- Analysed project: `{inp['sources']}` — {inp['java_files']} Java files, {inp['types']} types, "
  f"{inp['methods_with_code']} methods or constructors with code")
w(f"- retro-doc export: `{inp['retro_doc_export']}`")
w("- Versions:\n\n```\n" + versions + "\n```\n")

w("## 1. Checks\n")
w("### 1.1 Consistency checks\n")
w("Generic checks on the inputs and on the reference (each must hold for every file, class or method).\n")
w("| Check | Result |")
w("|---|---|")
for c in R["checks"]:
    w(f"| {c['check']} | {'passed' if c['passed'] else 'FAILED: ' + md_cell(', '.join(c['failures']), 200)} |")
w("")
w("### 1.2 Comparator tests on known cases\n")
if T["applicable"] is None:
    w("Not run: `results/analysis/tests.json` is missing (run `python scripts/tests.py`).\n")
elif not T["applicable"]:
    w(f"Not applicable: the tests of `scripts/tests.py` are written for the JavaTest project, "
      f"not for `{config.PROJECT_NAME}`.\n")
else:
    w("Each test states what the comparator must conclude on a precise case of the JavaTest code "
      "(expected values written in `scripts/tests.py`).\n")
    w(f"**{len(T['tests']) - len(failed_tests)} / {len(T['tests'])} tests passed.**\n")
    w("| Family | Test | Result |")
    w("|---|---|---|")
    for t in T["tests"]:
        w(f"| {t['family']} | {md_cell(t['test'], 200)} | "
          f"{'passed' if t['passed'] else 'FAILED: ' + md_cell(t['detail'], 200)} |")
    w("")

w("## 2. Summary\n")
w("| Criterion | Joern | retro-doc | Better |")
w("|---|---:|---:|---|")
for name, j, r, fmt, higher in CRITERIA:
    w(f"| {name} | {fmt(j)} | {fmt(r)} | {winner(j, r, higher)} |")
w(f"\n**Joern is better on {wins['Joern']} criteria, retro-doc on {wins['retro-doc']}, "
  f"tie on {wins['tie']}** (out of {len(CRITERIA)}). Rule: for each criterion, the tool with the "
  "higher value wins, except for impossible edges and altered labels where the lower value wins.\n")

# ---------------------------------------------------------------- step 1
w("## 3. Step 1 — AST and CFG produced by Joern\n")
count_files = lambda p, pat: sum(1 for _ in p.rglob(pat)) if p.exists() else 0
w("| Output | Content |")
w("|---|---|")
w(f"| `results/joern/cpg.bin` | full Code Property Graph (binary, can be reopened in Joern) |")
w(f"| `results/joern/ast_dot/` | {count_files(config.JOERN / 'ast_dot', '*.dot')} AST files (DOT), one per method |")
w(f"| `results/joern/cfg_dot/` | {count_files(config.JOERN / 'cfg_dot', '*.dot')} CFG files (DOT), one per method |")
w(f"| `results/joern/graphson/export.json` | full graph as JSON (input of the comparison) |")
w(f"| `testing/graph_exports/by-joern/` | {count_files(config.BY_JOERN, 'ast.json')} `ast.json` and "
  f"{count_files(config.BY_JOERN, '*.json') - count_files(config.BY_JOERN, 'ast.json')} CFG files, laid out like the retro-doc export |\n")

# ---------------------------------------------------------------- step 2
w("## 4. Step 2 — Does Joern contain the information found by retro-doc?\n")
w("For every AST fact provided by retro-doc: is it also provided by Joern, and with a correct value?\n")
w("| Information | Provided by retro-doc | … also provided by Joern | … correct in Joern |")
w("|---|---:|---:|---:|")
for (cat, att), rows in CATS.items():
    s = ast_stats(rows)
    if s["R"]:
        w(f"| {cat} – {att} | {s['R']} | {s['R_in_J']} | {s['R_in_J_ok']} |")
w(f"| **Total** | **{tot['R']}** | **{tot['R_in_J']}** | **{tot['R_in_J_ok']}** |\n")
lost = [r for r in A if r["retro_correct"] is True and r["joern_correct"] is not True]
w(f"**Facts correct in retro-doc but missing or wrong in Joern: {len(lost)}**\n")
if lost:
    w("| Item | Information | Reference | retro-doc | Joern |")
    w("|---|---|---|---|---|")
    for r in lost:
        w(f"| `{md_cell(r['item'])}` | {r['category']} – {r['attribute']} | `{md_cell(r['reference'])}` | "
          f"`{md_cell(r['retro_doc'])}` | `{md_cell(r['joern'])}` |")
    w("")
other = [r for r in A if r["retro_present"] and not r["joern_present"] and r["retro_correct"] is not True]
w(f"Facts provided by retro-doc, absent from Joern, and not correct in retro-doc: {len(other)} "
  f"({', '.join(f'{k[0]} – {k[1]}: {v}' for k, v in Counter((r['category'], r['attribute']) for r in other).items()) or 'none'}).\n")

# ---------------------------------------------------------------- step 3: AST
w("## 5. Step 3 — Which AST is better?\n")
w("### 5.1 Coverage and accuracy per kind of information\n")
w("“Present” = the tool provides the information. “Correct” = it matches the reference.\n")
w("| Information | Count | Joern present | Joern correct | retro-doc present | retro-doc correct |")
w("|---|---:|---:|---:|---:|---:|")
for (cat, att), rows in CATS.items():
    s = ast_stats(rows)
    w(f"| {cat} – {att} | {s['n']} | {s['J']} | {s['Jok']} | {s['R']} | {s['Rok']} |")
w(f"| **Total** | **{tot['n']}** | **{tot['J']}** ({pct(tot['J'], tot['n'])}) | **{tot['Jok']}** "
  f"({pct(tot['Jok'], tot['J'])} of present) | **{tot['R']}** ({pct(tot['R'], tot['n'])}) | **{tot['Rok']}** "
  f"({pct(tot['Rok'], tot['R'])} of present) |\n")

stmts = CATS.get(("Statement", "presence"), [])
ctrl = [r for r in stmts if r.get("control_line")]
w(f"Statements on control lines (`if`, `for`, `while`, `switch`…): {len(ctrl)}; "
  f"provided by Joern: {sum(r['joern_present'] for r in ctrl)}; "
  f"by retro-doc: {sum(r['retro_present'] for r in ctrl)}.\n")

for t in TOOLS:
    errs = [r for r in A if r[f"{'retro' if t == 'retro_doc' else 'joern'}_correct"] is False]
    w(f"### 5.{2 if t == 'joern' else 3} {NAME[t]}: incorrect AST facts ({len(errs)})\n")
    groups = defaultdict(list)
    for r in errs:
        groups[(r["category"], r["attribute"])].append(r)
    for (c_, a_), rows in groups.items():
        w(f"**{c_} – {a_}**: {len(rows)}\n")
        w("| Item | Reference | Joern | retro-doc |")
        w("|---|---|---|---|")
        for r in rows[:5]:
            w(f"| `{md_cell(r['item'])}` | `{md_cell(r['reference'])}` | `{md_cell(r['joern'])}` | `{md_cell(r['retro_doc'])}` |")
        if len(rows) > 5:
            w(f"| … {len(rows) - 5} more (see `results.json`) | | | |")
        w("")
    txt_err = [r for r in errs if r["attribute"] == "exact text"]
    if txt_err:
        key = "retro_doc" if t == "retro_doc" else "joern"
        kinds = Counter(text_alteration_kind(r[key], r["reference"]) for r in txt_err)
        w(f"Kinds of statement text differences ({NAME[t]}), by rule:\n")
        for k, n in kinds.most_common():
            w(f"- {k}: {n}")
        w("")

# ---------------------------------------------------------------- step 3: CFG
w("## 6. Step 3 — Which CFG is better?\n")
w("### 6.1 Control flow\n")
w(f"| Over the {len(C)} methods and constructors with code | Joern | retro-doc |")
w("|---|---:|---:|")
for label, k, total in [("Methods with a CFG", "covered", len(C)), ("Methods without a CFG", "missing_methods", None),
                        ("… of which constructors", "missing_ctors", None),
                        ("Reference steps found", "steps_ok", ref_steps_all), ("Reference steps missing (covered methods)", "steps_missing", None),
                        ("Reference edges found", "edges_ok", ref_edges_all), ("Reference edges missing (covered methods)", "edges_missing", None),
                        ("**Impossible edges**", "edges_impossible", None),
                        ("Exception edges towards a `catch`, exact", "exceptional_edges_ok", None),
                        ("Exception edges starting from the `try` itself (approximate)", "exceptions_approximate", None),
                        ("**Fully correct CFGs**", "perfect", len(C)),
                        ("Raw nodes in the tool's graphs", "raw_nodes", None)]:
    f = (lambda v: f"{v} / {total}") if total else str
    w(f"| {label} | {f(J[k])} | {f(RD[k])} |")
w("")
w("### 6.2 Cyclomatic complexity\n")
w("| | Joern | retro-doc |")
w("|---|---:|---:|")
w(f"| Equal to classic McCabe (if/for/while/case/catch/?:) | {J['cc_classic']} | {RD['cc_classic']} |")
w(f"| Equal to extended McCabe (also each `&&`, `\\|\\|`) | {J['cc_extended']} | {RD['cc_extended']} |")
w(f"| Matching neither convention | {J['covered'] - J['cc_convention']} | {RD['covered'] - RD['cc_convention']} |\n")
w("Joern's value is edges − nodes + 2 on its full graph; retro-doc's value is the "
  "`metrics.cyclomatic_complexity` field of its export.\n")

w("### 6.3 CFG node labels\n")
w("| Node labels | Joern | retro-doc |")
w("|---|---:|---:|")
for label, k in [("Faithful to the code", "labels_faithful"), ("Implicit element made explicit", "labels_implicit"),
                 ("Technical node with no source text", "labels_synthetic"), ("**Altered**", "labels_altered")]:
    w(f"| {label} | {J[k]} | {RD[k]} |")
w(f"| Total | {J['labels_total']} | {RD['labels_total']} |\n")
for t in TOOLS:
    alt = [(r, b) for r in C if r[t] for b in r[t]["labels_altered"]]
    if not alt:
        w(f"{NAME[t]}: no altered label.\n")
        continue
    kinds = Counter(text_alteration_kind(lab, src) for _, (_, lab, src) in alt)
    w(f"Kinds of altered labels ({NAME[t]}, {len(alt)}), by rule:\n")
    for k, n in kinds.most_common():
        w(f"- {k}: {n}")
    w("")

w("### 6.4 Every impossible edge\n")
for t in TOOLS:
    rows = [(r, e) for r in C if r[t] for e in r[t]["edges_impossible"]]
    w(f"**{NAME[t]}: {len(rows)}**\n")
    for r, e in rows:
        w(f"- `{r['method']}`: {edge_txt(r['file'], e)}")
    w("")
w("### 6.5 Every missing step or edge (covered methods)\n")
for t in TOOLS:
    rows = [(r, "step", s) for r in C if r[t] for s in r[t]["steps_missing"]] + \
           [(r, "edge", e) for r in C if r[t] for e in r[t]["edges_missing"]]
    w(f"**{NAME[t]}: {len(rows)}**\n")
    for r, kind, x in rows:
        txt = f"L{x} `{code(r['file'], int(x))[:70]}`" if kind == "step" and x.isdigit() else (edge_txt(r["file"], x) if kind == "edge" else x)
        w(f"- `{r['method']}` — missing {kind}: {txt}")
    w("")

config.REPORT_MD.write_text("\n".join(out), encoding="utf-8")


# ============================================================================ review_sheet.md
def excerpt(file, lines, bounds):
    src = ref.source(file)
    vis = [l for l in lines if isinstance(l, int)]
    if not vis:
        return ""
    d, f = max(bounds[0], min(vis) - 1), min(bounds[1], max(vis) + 1)
    rng = (sorted({x for l in vis for x in (l - 1, l, l + 1) if bounds[0] <= x <= bounds[1]})
           if f - d > 14 else range(d, f + 1))
    lines_out, prev = [], None
    for n in rng:
        if prev is not None and n != prev + 1:
            lines_out.append("      …")
        lines_out.append(f"{'►' if n in vis else ' '} {n:4d} | {src.line(n)}")
        prev = n
    return "```java\n" + "\n".join(lines_out) + "\n```"


def fmt_edge(e):
    s, d = pyast.literal_eval(e)
    f = lambda x: x if isinstance(x, str) else f"line {x}"
    return f"{f(s)} → {f(d)}", [x for x in (s, d) if isinstance(x, int)]


def review_sheet(count, seed):
    rnd = random.Random(seed)
    box = "- [ ] Confirmed  - [ ] Disputed — comment: ______________________"
    w = []
    w.append("# Human review sheet\n")
    w.append(f"""*Generated by `scripts/report.py` (draw: `--count {count} --seed {seed}`; the same seed
gives the same cases).*

For each case, read the code excerpt (relevant lines marked ►) and tick *Confirmed* if the
comparator's judgement is right, *Disputed* otherwise. Only the code needs to be read.

- An **edge A → B** means “right after line A, the program can execute line B”.
- Part D contains **controls** judged *correct* by the comparator, to check that it does not
  approve just anything.
""")
    sections = []
    for t in TOOLS:
        imp = [(r, e) for r in C if r[t] for e in r[t]["edges_impossible"]]
        sections.append((f"Edges judged IMPOSSIBLE in {NAME[t]}", imp, "edge", t))
    txt = [r for r in A if r["attribute"] == "exact text" and r["retro_correct"] is False]
    lab = [(r, b) for r in C if r["retro_doc"] for b in r["retro_doc"]["labels_altered"]]
    ok = [(r, e) for r in C if r["joern"] for e in r["joern"]["edges_ok"] if "ENTRY" not in e and "EXIT" not in e]
    letter = iter("ABCDEFGH")
    for title, items, kind, t in sections + [("Statement texts judged WRONG in retro-doc", txt, "text", None),
                                             ("CFG node labels judged ALTERED in retro-doc", lab, "label", None),
                                             ("Controls: edges judged CORRECT in Joern", ok, "control", None)]:
        L = next(letter)
        pick = rnd.sample(items, min(count, len(items)))
        w.append(f"## {L}. {title} ({len(pick)} drawn out of {len(items)})\n")
        for i, it in enumerate(pick, 1):
            if kind in ("edge", "control"):
                r, e = it
                s, ls = fmt_edge(e)
                verdict = "impossible (not in the compiled bytecode)" if kind == "edge" else "possible (present in the compiled bytecode)"
                w.append(f"### {L}{i}. `{r['method']}` — {s}\n\n{excerpt(r['file'], ls, r['lines'])}\n\n"
                         f"Judgement: **{verdict}**.\n\n{box}\n")
            elif kind == "text":
                meth, line = it["item"].rsplit(" L", 1)
                c = next((x for x in C if x["method"] == meth), None)
                ex = excerpt(c["file"], [int(line)], [int(line), int(line)]) if c else ""
                w.append(f"### {L}{i}. `{meth}`, line {line}\n\n{ex}\n\n- retro-doc: `{it['retro_doc']}`\n"
                         f"- Joern: `{it['joern']}`\n\nJudgement: retro-doc text **wrong**.\n\n{box}\n")
            else:
                r, (line, label, _) = it
                w.append(f"### {L}{i}. `{r['method']}`, line {line}\n\n"
                         f"{excerpt(r['file'], [line], [line, line])}\n\n- retro-doc label: `{label}`\n\n"
                         f"Judgement: label **altered**.\n\n{box}\n")
    w.append("## Summary\n\n- Confirmed: ____\n- Disputed: ____ (which: ______)\n- Reviewed by: ________  on: ________\n")
    config.REVIEW_SHEET_MD.write_text("\n".join(w), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--count", type=int, default=8, help="cases drawn per category in the review sheet")
    ap.add_argument("--seed", type=int, default=2026, help="seed of the random draw")
    a = ap.parse_args()
    review_sheet(a.count, a.seed)
    print(f"written: {config.REPORT_MD}\nwritten: {config.REVIEW_SHEET_MD}")
