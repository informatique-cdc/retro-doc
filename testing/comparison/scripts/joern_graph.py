"""Loader for the Joern CPG exported as GraphSON (joern-export --repr all --format graphson)."""

import json
from collections import defaultdict


def _val(v):
    """Unwrap GraphSON typed values ({'@type':..., '@value':...})."""
    while isinstance(v, dict) and "@value" in v:
        v = v["@value"]
    if isinstance(v, list):
        v = [_val(x) for x in v]
        return v[0] if len(v) == 1 else v
    return v


class Cpg:
    def __init__(self, path):
        g = json.load(open(path, encoding="utf-8"))["@value"]
        self.nodes = {}
        for v in g["vertices"]:
            props = {k: _val(p["@value"]) for k, p in v.get("properties", {}).items()}
            props["_label"] = v["label"]
            props["_id"] = _val(v["id"])
            self.nodes[props["_id"]] = props
        self.out = defaultdict(lambda: defaultdict(list))  # out[label][src] -> [dst]
        self.inn = defaultdict(lambda: defaultdict(list))  # inn[label][dst] -> [src]
        for e in g["edges"]:
            s, d, lab = _val(e["outV"]), _val(e["inV"]), e["label"]
            self.out[lab][s].append(d)
            self.inn[lab][d].append(s)

    def by_label(self, label):
        return [n for n in self.nodes.values() if n["_label"] == label]

    def children(self, nid, label="AST"):
        kids = [self.nodes[c] for c in self.out[label].get(nid, [])]
        return sorted(kids, key=lambda n: n.get("ORDER", 0))

    def parent(self, nid, label="AST"):
        p = self.inn[label].get(nid, [])
        return self.nodes[p[0]] if p else None

    def descendants(self, nid):
        stack, res = [nid], []
        while stack:
            x = stack.pop()
            for c in self.out["AST"].get(x, []):
                res.append(self.nodes[c])
                stack.append(c)
        return res

    def internal_methods(self):
        return [m for m in self.by_label("METHOD") if not m.get("IS_EXTERNAL")]
