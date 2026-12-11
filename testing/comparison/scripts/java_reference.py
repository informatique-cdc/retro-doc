"""Independent reference, built from the Java project itself (neither Joern nor retro-doc).

Two sources of truth:
- the source code: method boundaries, executable lines, statements written over several lines,
  cyclomatic complexity;
- the bytecode compiled by javac (javap -p -v -c -l): exact declarations and, for every
  method, the actual line-level control flow (each jump: next instruction, if*, goto, switch,
  return, athrow, exception table, projected onto source line numbers).
"""

import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import config

SRC_ROOT = config.SOURCES

# =============================================================================== source code
def _blank_comments_and_strings(text):
    """Replace comments, string and char literals with spaces (line breaks are kept)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i)); i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j])); i = j
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(c + " " * (j - i - 1) + c); i = j + 1
        else:
            out.append(c); i += 1
    return "".join(out)


class SourceFile:
    def __init__(self, path):
        self.path = Path(path)
        self.raw = self.path.read_text(encoding="utf-8").splitlines()
        self.code = _blank_comments_and_strings("\n".join(self.raw)).split("\n")

    def line(self, n):
        return self.raw[n - 1] if 1 <= n <= len(self.raw) else ""

    def code_line(self, n):
        return self.code[n - 1] if 1 <= n <= len(self.code) else ""

    # ----- method boundaries ---------------------------------------------------
    def body_range(self, decl_line):
        """(line of the opening '{', line of the closing '}') of the body declared at decl_line, or None."""
        depth_par, started = 0, False
        for ln in range(decl_line, len(self.code) + 1):
            for ch in self.code_line(ln):
                if ch == "(":
                    depth_par += 1; started = True
                elif ch == ")":
                    depth_par -= 1
                elif started and depth_par == 0 and ch == ";":
                    return None  # abstract / interface method
                elif started and depth_par == 0 and ch == "{":
                    return self._match_brace(ln)
        return None

    def _match_brace(self, open_line):
        depth = 0
        first = True
        for ln in range(open_line, len(self.code) + 1):
            line = self.code_line(ln)
            start = line.index("{") if first else 0
            for ch in line[start:]:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return (open_line, ln)
            first = False
        return None

    def declarations(self, name):
        """Lines that declare a method / constructor called `name`."""
        pat = re.compile(r"^\s*(?:@\w+\s+)*(?:(?:public|protected|private|static|final|abstract|"
                         r"synchronized|native|default)\s+)*(?:<[^>]+>\s+)?(?:[\w.<>\[\]?, ]+\s+)?"
                         + re.escape(name) + r"\s*\(")
        res = []
        for i, l in enumerate(self.code, 1):
            s = l.strip()
            if pat.match(l) and not re.match(r"(return|new|throw|else|if|while|for)\b", s) \
                    and "=" not in s.split("(")[0] and "." not in s.split("(")[0].split()[-1]:
                res.append(i)
        return res

    # ----- executable lines ----------------------------------------------------
    def is_statement_line(self, n):
        """Line holding executable code of its own (not just '}' or a structural keyword)."""
        s = self.code_line(n).strip()
        if not s or re.fullmatch(r"[{}\s;]*", s):
            return False
        if re.match(r"^\}?\s*(else|try|finally|do)\b\s*\{?\s*$", s):
            return False
        if re.match(r"^\}?\s*catch\b", s):
            return False
        return True

    @lru_cache(maxsize=None)
    def canonical(self, n):
        """First line of the statement containing line n (handles multi-line statements)."""
        m = n
        while m > 1:
            prev = m - 1
            while prev >= 1 and not self.code_line(prev).strip():
                prev -= 1
            if prev < 1:
                break
            p = self.code_line(prev).rstrip()
            cur = self.code_line(m).strip()
            opener = p.endswith("{") and re.search(r"(\)|->|\belse|\btry|\bdo|\bfinally|\b(class|interface|enum)\b.*)\s*\{$", p)
            if (p.endswith((";", "}", ":")) or opener or (p.endswith("{") and p.strip() == "{")
                    or cur.startswith("}") or p.strip().startswith("@")):
                break
            m = prev
        return m


_cache = {}


def source(rel_path):
    """rel_path is relative to the project root (e.g. 'src/com/example/Main.java')."""
    rel = str(rel_path).replace("\\", "/")
    if rel not in _cache:
        _cache[rel] = SourceFile(SRC_ROOT / rel)
    return _cache[rel]


def mccabe(src, first, last):
    """Cyclomatic complexity computed from the source (lines first..last).
    Returns (classic, extended): classic counts if/for/while/case/catch/?: ;
    extended also counts every && and ||."""
    code = " ".join(src.code_line(l) for l in range(first, last + 1))
    classic = (1 + len(re.findall(r"\b(if|for|while|case|catch)\b", code)) + code.count("?")
               - len(re.findall(r"<\s*\?", code)))  # generic wildcard '<?'
    extended = classic + code.count("&&") + code.count("||")
    return classic, extended


def norm(text):
    """Text without whitespace, to compare code regardless of formatting."""
    return re.sub(r"\s+", "", text or "").rstrip(";")


# =============================================================================== bytecode
PRIM = {"B": "byte", "C": "char", "D": "double", "F": "float", "I": "int", "J": "long",
        "S": "short", "Z": "boolean", "V": "void"}
FLAG_MODS = {"ACC_PUBLIC": "public", "ACC_PRIVATE": "private", "ACC_PROTECTED": "protected",
             "ACC_STATIC": "static", "ACC_FINAL": "final", "ACC_ABSTRACT": "abstract",
             "ACC_SYNCHRONIZED": "synchronized", "ACC_NATIVE": "native"}
COND_BRANCH = re.compile(r"^if")
RETURNS = {"return", "ireturn", "lreturn", "freturn", "dreturn", "areturn"}


def parse_descriptor(desc):
    """'(I[Ljava/lang/String;)V' -> (['int', 'java.lang.String[]'], 'void')"""
    def one(s, i):
        dims = 0
        while s[i] == "[":
            dims += 1; i += 1
        if s[i] == "L":
            j = s.index(";", i)
            t = s[i + 1:j].replace("/", "."); i = j + 1
        else:
            t = PRIM[s[i]]; i += 1
        return t + "[]" * dims, i
    params, i = [], 1
    while desc[i] != ")":
        t, i = one(desc, i); params.append(t)
    ret, _ = one(desc, i + 1)
    return params, ret


class Method:
    def __init__(self, cls, name, desc, flags):
        self.cls, self.name = cls, name
        self.params, self.ret = parse_descriptor(desc)
        self.flags = flags
        self.modifiers = sorted(FLAG_MODS[f] for f in flags if f in FLAG_MODS)
        self.synthetic = "ACC_SYNTHETIC" in flags or "ACC_BRIDGE" in flags
        self.varargs = "ACC_VARARGS" in flags
        self.param_names, self.throws = [], []
        self.instrs = []          # (pc, opcode, [targets])
        self.line_table = []      # (pc, line)
        self.exc_table = []       # (from, to, target, type)
        self.decl_line = self.end_line = None

    @property
    def source_name(self):
        return self.cls.simple_name if self.name == "<init>" else self.name

    @property
    def key(self):
        return (self.cls.fqn, self.source_name, tuple(simple(p) for p in self.params))

    # ---------------------------------------------------------------- CFG
    def line_of(self, pc):
        best = None
        for start, line in sorted(self.line_table):
            if start <= pc:
                best = line
        return best

    def raw_line_cfg(self, src=None):
        """Line -> line edges: (normal, exceptional). Special nodes 'ENTRY' and 'EXIT'.
        An athrow is normal flow only if it matches a `throw` written in the source
        (otherwise it is the rethrow generated by javac for a finally block)."""
        if not self.instrs:
            return None
        pcs = [i[0] for i in self.instrs]
        nxt = {pcs[k]: pcs[k + 1] for k in range(len(pcs) - 1)}
        normal, exc = set(), set()

        def add(s, d, into):
            if s != d:
                into.add((s, d))

        add("ENTRY", self.line_of(0), normal)
        for pc, op, targets in self.instrs:
            l = self.line_of(pc)
            if op in RETURNS:
                add(l, "EXIT", normal)
                continue
            if op == "athrow":
                explicit = src is None or "throw " in src.code_line(src.canonical(l)) + src.code_line(l)
                add(l, "EXIT", normal if explicit else exc)
                continue
            succ = list(targets)
            if op not in ("goto", "goto_w", "tableswitch", "lookupswitch") and pc in nxt:
                succ.append(nxt[pc])
            for s in succ:
                add(l, self.line_of(s), normal)
        for frm, to, target, _ in self.exc_table:
            for pc in pcs:
                if frm <= pc < to:
                    add(self.line_of(pc), self.line_of(target), exc)
        return normal, exc


class ClassInfo:
    def __init__(self, fqn):
        self.fqn = fqn
        self.simple_name = fqn.split(".")[-1].split("$")[-1]
        self.kind = "class"
        self.modifiers, self.super, self.interfaces = [], None, []
        self.fields, self.methods = [], []
        self.source_file = None
        self.enum_constants = []

    @property
    def source_fqn(self):
        return self.fqn.replace("$", ".")


def simple(t):
    return t.split(".")[-1].split("$")[-1]


def parse_javap(path):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    cls, cur, section = None, None, None
    i = 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("Classfile") or l.startswith("  Last modified") or l.startswith("  SHA") or l.startswith("  Compiled"):
            i += 1; continue
        if cls is None and re.match(r"^[a-z].*\b(class|interface)\b", l):
            head = l
            fqn = re.search(r"(?:class|interface) ([\w.$]+)", head).group(1)
            cls = ClassInfo(fqn)
            if " interface " in f" {head}":
                cls.kind = "interface"
            ext = re.search(r" extends ([\w.$]+(?:<[^{]*?>)?)", head)
            if ext and cls.kind == "class":
                cls.super = re.sub(r"<.*", "", ext.group(1))
            imp = re.search(r" implements (.+)$", head) or (re.search(r" extends (.+)$", head) if cls.kind == "interface" else None)
            if imp:
                cls.interfaces = [re.sub(r"<.*", "", x.strip()) for x in re.split(r",(?![^<]*>)", imp.group(1))]
            i += 1; continue
        if cls and l.startswith("  flags:") and cur is None:
            fl = re.findall(r"ACC_\w+", l)
            cls.modifiers = sorted(FLAG_MODS[f] for f in fl if f in FLAG_MODS and f != "ACC_ABSTRACT" or (f == "ACC_ABSTRACT" and "ACC_INTERFACE" not in fl))
            if "ACC_ENUM" in fl:
                cls.kind = "enum"
                cls.super = None
            if "ACC_INTERFACE" in fl:
                cls.kind = "interface"
        if cls and l.startswith("SourceFile:"):
            cls.source_file = l.split('"')[1]
        # Member declaration: line indented by 2 spaces, ending with ';', followed by a descriptor
        if cls and re.match(r"^  \S.*;$", l) and i + 1 < len(lines) and lines[i + 1].startswith("    descriptor:"):
            desc = lines[i + 1].split(":", 1)[1].strip()
            flags = re.findall(r"ACC_\w+", lines[i + 2]) if i + 2 < len(lines) else []
            decl = l.strip().rstrip(";")
            if "(" in decl or decl.startswith("static {}"):
                if decl.startswith("static {}"):
                    name = "<clinit>"
                else:
                    before = decl.split("(")[0].split()
                    name = before[-1]
                    if name == cls.fqn:
                        name = "<init>"
                cur = Method(cls, name, desc, flags)
                if name == "<init>" and cls.kind == "enum":
                    cur.params = cur.params[2:]  # name and ordinal added by javac
                cls.methods.append(cur)
            else:
                name = decl.split()[-1]
                typ = parse_descriptor("()" + desc)[1]
                fdecl = {"name": name, "type": typ,
                         "modifiers": sorted(FLAG_MODS[f] for f in flags if f in FLAG_MODS),
                         "enum_constant": "ACC_ENUM" in flags, "synthetic": "ACC_SYNTHETIC" in flags}
                if fdecl["enum_constant"]:
                    cls.enum_constants.append(name)
                elif not fdecl["synthetic"]:
                    cls.fields.append(fdecl)
                cur = None
            section = None
            i += 3; continue
        if cur is not None:
            s = l.strip()
            if s in ("Code:", "LineNumberTable:", "Exception table:", "LocalVariableTable:", "MethodParameters:",
                     "StackMapTable:", "Exceptions:", "RuntimeVisibleAnnotations:") or s.startswith(("StackMapTable", "Exceptions:", "Signature:", "LocalVariableTypeTable")):
                section = s.split(":")[0]
                if s.startswith("Exceptions:") and "throws" in s:
                    cur.throws = [x.strip() for x in s.split("throws", 1)[1].split(",")]
                i += 1; continue
            if section == "Code":
                mi = re.match(r"^\s*(\d+): (\w+)\s*(.*)$", l)
                if mi:
                    pc, op, rest = int(mi.group(1)), mi.group(2), mi.group(3)
                    targets = []
                    if COND_BRANCH.match(op) or op in ("goto", "goto_w"):
                        targets = [int(rest.split()[0])]
                    elif op in ("tableswitch", "lookupswitch"):
                        i += 1
                        while not lines[i].strip().startswith("}"):
                            mt = re.match(r"^\s*(?:-?\d+|default): (\d+)", lines[i])
                            if mt:
                                targets.append(int(mt.group(1)))
                            i += 1
                    cur.instrs.append((pc, op, targets))
            elif section == "LineNumberTable":
                ml = re.match(r"^\s*line (\d+): (\d+)", l)
                if ml:
                    cur.line_table.append((int(ml.group(2)), int(ml.group(1))))
            elif section == "Exception table":
                me = re.match(r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+(.+)$", l)
                if me:
                    cur.exc_table.append((int(me.group(1)), int(me.group(2)), int(me.group(3)), me.group(4).strip()))
            elif section == "MethodParameters":
                mp = re.match(r"^\s{6}(\w+)(\s+\w+)?\s*$", l)
                if mp and mp.group(1) not in ("Name",):
                    cur.param_names.append(mp.group(1))
            elif section == "Exceptions" and "throws" in l:
                cur.throws = [x.strip() for x in l.split("throws", 1)[1].split(",")]
        i += 1
    return cls


def load():
    """Load every class and resolve the source boundaries of each method."""
    classes = {}
    for p in sorted(config.JAVAP.glob("*.txt")):
        c = parse_javap(p)
        classes[c.fqn] = c
    for c in classes.values():
        pkg = c.fqn.rsplit(".", 1)[0]
        c.rel_path = "src/" + pkg.replace(".", "/") + "/" + c.source_file
        src = source(c.rel_path)
        for m in c.methods:
            m.implicit = False
            body_lines = {l for _, l in m.line_table}
            if m.name == "<clinit>" or m.synthetic:
                m.implicit = True
                continue
            best = None
            for d in src.declarations(m.source_name):
                rng = src.body_range(d)
                if rng is None:
                    if not m.instrs and best is None:
                        best = (0, d, d)
                    continue
                score = sum(1 for l in body_lines if rng[0] <= l <= rng[1])
                if len(m.param_names) and not _params_match(src, d, m):
                    continue
                if best is None or score > best[0]:
                    best = (score, d, rng[1])
            if best is None or (m.instrs and best[0] == 0):
                m.implicit = True  # default constructor, enum values()/valueOf()...
            else:
                m.decl_line, m.end_line = best[1], best[2]
    return classes


def _params_match(src, decl_line, m):
    """Check the arity of the source declaration (to tell overloads apart)."""
    text, ln = "", decl_line
    while ")" not in text and ln <= decl_line + 5:
        text += src.code_line(ln); ln += 1
    inner = text.split("(", 1)[1].rsplit(")", 1)[0] if "(" in text else ""
    inner = re.sub(r"<[^<>]*>", "", re.sub(r"<[^<>]*>", "", inner))
    n = 0 if not inner.strip() else inner.count(",") + 1
    return n == len(m.params)


# ---------------------------------------------------------------------------
# Projection and contraction shared by the three graphs (reference, Joern, retro-doc)
# ---------------------------------------------------------------------------

def keep_set(src, m_decl, m_end, oracle_lines):
    """'Step' lines: inside the body, holding a statement, executable according to the bytecode."""
    return {src.canonical(l) for l in oracle_lines
            if isinstance(l, int) and m_decl < l < m_end and src.is_statement_line(src.canonical(l))}


def project(edges, src, keep):
    """Project line -> line edges onto the canonical lines of `keep`, bypassing the other
    nodes (e.g. closing '}', 'else', declaration line)."""
    def canon(x):
        return x if isinstance(x, str) else src.canonical(x)
    succ = defaultdict(set)
    for s, d in edges:
        s, d = canon(s), canon(d)
        if s != d:
            succ[s].add(d)
    nodes = set(succ) | {d for ds in succ.values() for d in ds}
    keepn = {n for n in nodes if isinstance(n, str) or n in keep}
    result = set()
    for s in keepn:
        stack, seen = list(succ.get(s, ())), set()
        while stack:
            x = stack.pop()
            if x in seen:
                continue
            seen.add(x)
            if x in keepn:
                result.add((s, x))
            else:
                stack.extend(succ.get(x, ()))
    result = {(s, d) for s, d in result if s != d and s != "EXIT" and d != "ENTRY"}
    nodes_kept = {n for e in result for n in e} | ({"ENTRY", "EXIT"} & keepn)
    return nodes_kept, result


def cyclomatic(nodes, edges):
    return len(edges) - len(nodes) + 2 if nodes else 0
