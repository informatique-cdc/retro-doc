"""Convert the Joern CPG (GraphSON) into AST / CFG files per source file, using the same
layout as the retro-doc export:

    <out>/JavaTest/<file path>/ast.json
    <out>/JavaTest/<file path>/cfg/<method>.json

Not used by the comparison itself: it only provides a copy of the Joern graphs that can be
opened side by side with the retro-doc export.

Usage: python testing/scripts/export_graphs_joern.py [graphson] [output_dir]
    defaults: testing/comparison/results/joern/graphson/export.json -> testing/graph_exports/by-joern
"""

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

# config.py and joern_graph.py live with the comparison scripts
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "comparison" / "scripts"))

import config
from joern_graph import Cpg

INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe(name):
    """Make a string usable as a single Windows/Unix file name."""
    return (INVALID.sub("_", name).strip(" .") or "_")[:150]


def modifiers(c, nid):
    return sorted(k["MODIFIER_TYPE"].lower() for k in c.children(nid) if k["_label"] == "MODIFIER")


def annotations(c, nid):
    return [{"name": k.get("NAME"), "full_name": k.get("FULL_NAME"), "line": k.get("LINE_NUMBER")}
            for k in c.children(nid) if k["_label"] == "ANNOTATION"]


def ast_tree(c, n):
    """Full AST subtree (statements and expressions)."""
    d = {"kind": n["_label"]}
    for k in ("NAME", "CODE", "LINE_NUMBER", "COLUMN_NUMBER", "CONTROL_STRUCTURE_TYPE",
              "METHOD_FULL_NAME", "TYPE_FULL_NAME", "ORDER", "ARGUMENT_INDEX"):
        if k in n and n[k] not in ("<empty>", None):
            d[k.lower()] = n[k]
    kids = [ast_tree(c, k) for k in c.children(n["_id"])
            if k["_label"] not in ("MODIFIER", "ANNOTATION")]
    if kids:
        d["children"] = kids
    return d


def method_json(c, m):
    params = [k for k in c.children(m["_id"]) if k["_label"] == "METHOD_PARAMETER_IN"]
    ret = next((k for k in c.children(m["_id"]) if k["_label"] == "METHOD_RETURN"), None)
    body = next((k for k in c.children(m["_id"]) if k["_label"] == "BLOCK"), None)
    return {
        "name": m["NAME"], "full_name": m["FULL_NAME"], "signature": m.get("SIGNATURE"),
        "code": m.get("CODE"), "line_start": m.get("LINE_NUMBER"), "line_end": m.get("LINE_NUMBER_END"),
        "modifiers": modifiers(c, m["_id"]), "annotations": annotations(c, m["_id"]),
        "return_type": ret.get("TYPE_FULL_NAME") if ret else None,
        "parameters": [{"name": p["NAME"], "type": p.get("TYPE_FULL_NAME"), "index": p.get("INDEX"),
                        "varargs": bool(p.get("IS_VARIADIC")), "line": p.get("LINE_NUMBER")}
                       for p in sorted(params, key=lambda p: p.get("INDEX", 0))],
        "body": ast_tree(c, body) if body else None,
    }


def type_json(c, t):
    kids = c.children(t["_id"])
    return {
        "name": t["NAME"], "full_name": t["FULL_NAME"], "line_start": t.get("LINE_NUMBER"),
        "code": t.get("CODE"),
        "inherits_from": t.get("INHERITS_FROM_TYPE_FULL_NAME"),
        "modifiers": modifiers(c, t["_id"]), "annotations": annotations(c, t["_id"]),
        "members": [{"name": k["NAME"], "type": k.get("TYPE_FULL_NAME"), "line": k.get("LINE_NUMBER"),
                     "code": k.get("CODE"), "modifiers": modifiers(c, k["_id"]),
                     "annotations": annotations(c, k["_id"])}
                    for k in kids if k["_label"] == "MEMBER"],
        "methods": [method_json(c, k) for k in kids if k["_label"] == "METHOD"],
        "nested_types": [type_json(c, k) for k in kids if k["_label"] == "TYPE_DECL"],
    }


def cfg_json(c, m):
    """CFG of a method: nodes reachable from METHOD through CFG edges."""
    seen, order, stack = set(), [], [m["_id"]]
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x); order.append(x)
        stack.extend(reversed(c.out["CFG"].get(x, [])))
    ids = {nid: i for i, nid in enumerate(order)}
    nodes, edges = [], []
    for nid in order:
        n = c.nodes[nid]
        typ = {"METHOD": "entry", "METHOD_RETURN": "exit"}.get(n["_label"], n["_label"])
        nodes.append({"id": ids[nid], "type": typ, "label": n.get("CODE", ""),
                      "line": n.get("LINE_NUMBER"), "column": n.get("COLUMN_NUMBER"),
                      "method_full_name": n.get("METHOD_FULL_NAME")})
        for d in c.out["CFG"].get(nid, []):
            edges.append({"from": ids[nid], "to": ids[d]})
    branches = sum(1 for nid in order if len(c.out["CFG"].get(nid, [])) > 1)
    return {"method": m["FULL_NAME"], "nodes": nodes, "edges": edges,
            "metrics": {"nodes_count": len(nodes), "edges_count": len(edges),
                        "cyclomatic_complexity": len(edges) - len(nodes) + 2,
                        "branch_nodes": branches}}


def scope_name(m):
    # 'com.example.math.MathUtils.gcd:int(int,int)' -> 'method_gcd(int,int)_int'
    name, sig = m["NAME"], m.get("SIGNATURE", "")
    ret, params = (sig.split("(", 1) + [""])[:2]
    return safe(f"method_{name}({params.rstrip(')')})_{ret}")


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else config.JOERN_GRAPHSON
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else config.BY_JOERN
    c = Cpg(src)
    per_file = defaultdict(lambda: {"namespace": None, "imports": [], "types": []})
    for f in c.by_label("FILE"):
        name = f["NAME"]
        if name.startswith("<"):
            continue
        entry = per_file[name]
        for nb in c.children(f["_id"]):
            if nb["_label"] == "NAMESPACE_BLOCK":
                entry["namespace"] = nb["NAME"]
                for t in c.children(nb["_id"]):
                    if t["_label"] == "TYPE_DECL" and not t.get("IS_EXTERNAL"):
                        entry["types"].append(type_json(c, t))
    for imp in c.by_label("IMPORT"):
        # walk up the AST until the FILE node the import belongs to
        p = c.parent(imp["_id"])
        while p is not None and p["_label"] not in ("FILE",):
            p = c.parent(p["_id"])
        if p is not None:
            per_file[p["NAME"]]["imports"].append(
                {"entity": imp.get("IMPORTED_ENTITY"), "as": imp.get("IMPORTED_AS"),
                 "wildcard": imp.get("IS_WILDCARD"), "line": imp.get("LINE_NUMBER")})

    n_files = n_cfg = 0
    for fname, data in per_file.items():
        rel = Path(config.PROJECT_NAME,*re.split(r"[\\/]+", fname))
        d = out / rel
        d.mkdir(parents=True, exist_ok=True)
        (d / "ast.json").write_text(json.dumps({"file": fname, **data}, indent=2, ensure_ascii=False), encoding="utf-8")
        n_files += 1
        used = set()
        for m in c.internal_methods():
            if m.get("FILENAME") != fname or m["NAME"] in ("<global>",):
                continue
            owner = m["FULL_NAME"].split(":")[0].rsplit(".", 1)[0]
            fn = scope_name(m)
            if fn in used:
                fn = safe(f"{fn}~{owner.rsplit('.', 1)[-1]}")
            used.add(fn)
            (d / "cfg").mkdir(exist_ok=True)
            (d / "cfg" / f"{fn}.json").write_text(json.dumps(cfg_json(c, m), indent=2, ensure_ascii=False), encoding="utf-8")
            n_cfg += 1
    print(f"{n_files} AST files and {n_cfg} method CFGs written to {out}")


if __name__ == "__main__":
    main()
