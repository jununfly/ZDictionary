#!/usr/bin/env python3
"""gen-index.py — build cross-domain disambiguation pages (ADR 0001).

A word string like `agent` can belong to several domains, i.e. several senses.
Per ADR 0001 those are never merged: they share an *index* page that lists each
sense with its domain and accepted terms. This script derives those pages from
the registered senses — pure read over `dictionary/`, writes `index/<word>.md`.

It is deterministic and idempotent: the same dictionary yields byte-identical
output, so `index/` can be committed and diffed. Run it after adding a sense.

Usage: python3 scripts/gen-index.py [--root DIR]
"""
from __future__ import annotations
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("checker", HERE / "check-dictionary.py")
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)


def slug(s: str) -> str:
    out = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return out or "index"


def collect(root: Path):
    """surface-word -> {sense_id: {"domain", "terms": {lang: word}}}"""
    DICT = root / "dictionary"
    by_surface: dict[str, dict[str, dict]] = {}
    for sj in sorted(DICT.glob("*/*/sense.json")) if DICT.is_dir() else []:
        sense = json.loads(sj.read_text(encoding="utf-8"))
        sid = sense["id"]
        domains = sense["domain"]
        entry = by_surface.setdefault("_", {})
        for lang, word in sense.get("equivalents", {}).items():
            node = by_surface.setdefault(word, {}).setdefault(
                sid, {"domain": domains, "terms": {}}
            )
            node["terms"][lang] = word
    by_surface.pop("_", None)
    return by_surface


def main(argv):
    root = Path(__file__).resolve().parent.parent
    if "--root" in argv:
        root = Path(argv[argv.index("--root") + 1]).resolve()
    by_surface = collect(root)

    outdir = root / "index"
    outdir.mkdir(exist_ok=True)
    made = 0
    for surface, senses in sorted(by_surface.items()):
        doms = {s["domain"] for s in senses.values()}
        if len(doms) < 2:
            continue  # single-domain word needs no disambiguation page
        path = outdir / f"{slug(surface)}.md"
        lines = [f"# {surface} (disambiguation)", "",
                 f"`{surface}` is defined under {len(doms)} domains. "
                 "Pick the sense matching your task's domain:", ""]
        for sid in sorted(senses):
            info = senses[sid]
            terms = ", ".join(f"{lg} {w!r}" for lg, w in sorted(info["terms"].items()))
            lines.append(f"- **{info['domain']}** — [{sid}](../dictionary/{info['domain']}/{sid.split('/',1)[1]}/) ({terms})")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        made += 1

    # Pruning of stale pages is intentionally NOT automated here: this script only
    # writes/refreshes pages. Removing an obsolete index page is a git-visible edit
    # (delete the file in a PR), not a silent unlink by the tool.
    print(f"index: {made} disambiguation page(s) written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
