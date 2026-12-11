"""Export the AST, CFG and DFG graphs of an analyzed repository to local JSON files.

Usage (from the worker folder, so its venv provides pymongo):
    cd worker
    uv run python ../testing/scripts/export_graphs_retro-doc.py <repo_id> [output_dir]

Output layout:
    <output_dir>/<source file path>/ast.json
    <output_dir>/<source file path>/cfg/<scope>.json
    <output_dir>/<source file path>/dfg/<scope>.json

Environment variables (optional):
    MONGODB_CONNECTION_STR  default: mongodb://localhost:27017
    MONGODB_DB_NAME         default: retro-doc-backend
"""

import json
import os
import re
import sys
from pathlib import Path

from bson import ObjectId
from pymongo import MongoClient

INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe(name: str) -> str:
    """Make a string usable as a single Windows/Unix file name."""
    cleaned = INVALID_CHARS.sub("_", name).strip(" .")
    return cleaned[:150] or "_"


def safe_rel_path(path: str) -> Path:
    """Turn a stored source path into a relative path that stays inside the output dir."""
    parts = [p for p in re.split(r"[\\/]+", path) if p not in ("", ".", "..")]
    return Path(*[safe(p) for p in parts]) if parts else Path("_")


def scope_file_name(scope: str | None) -> str:
    """Short file name for a CFG/DFG scope.

    Scopes look like 'method:<pkg>.<Class>#name(params):ret'. The class is already
    given by the folder, so keep only the kind and what follows '#'.
    """
    if not scope:
        return "file"
    kind, _, rest = scope.partition(":")
    return safe(f"{kind}_{rest.split('#', 1)[1]}" if "#" in rest else scope)


def unique(target: Path, used: set[Path]) -> Path:
    """Avoid overwriting when two scopes map to the same (truncated) file name."""
    candidate, n = target, 2
    while candidate in used:
        candidate = target.with_name(f"{target.stem}~{n}{target.suffix}")
        n += 1
    used.add(candidate)
    return candidate


def dump(target: Path, data: object) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    repo_id = ObjectId(sys.argv[1])
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "graphs_export")

    client = MongoClient(
        os.environ.get("MONGODB_CONNECTION_STR", "mongodb://localhost:27017")
    )
    db = client[os.environ.get("MONGODB_DB_NAME", "retro-doc-backend")]

    if db.repos.find_one({"_id": repo_id}) is None:
        print(f"Repo {repo_id} introuvable dans la base '{db.name}'.")
        sys.exit(1)

    paths = {f["_id"]: f["path"] for f in db.files.find({"repo_id": repo_id})}
    counts = {"ast": 0, "cfg": 0, "dfg": 0}
    used: set[Path] = set()

    for coll, kind in (("ast_graphs", "ast"), ("cfg_graphs", "cfg"), ("dfg_graphs", "dfg")):
        for doc in db[coll].find({"repo_id": repo_id}):
            base = out / safe_rel_path(paths.get(doc["file_id"], str(doc["file_id"])))
            if kind == "ast":
                target, data = base / "ast.json", doc["content"]
            else:
                target = base / kind / f"{scope_file_name(doc.get('scope'))}.json"
                data = {"scope": doc.get("scope"), **doc["content"]}
            dump(unique(target, used), data)
            counts[kind] += 1

    print(
        f"{len(paths)} fichiers source, {counts['ast']} AST, "
        f"{counts['cfg']} CFG, {counts['dfg']} DFG exportés dans {out.resolve()}"
    )


if __name__ == "__main__":
    main()
