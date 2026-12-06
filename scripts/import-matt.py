#!/usr/bin/env python3
"""import-matt.py — vendored import of mattpocock/dictionary-of-ai-coding as en seeds.

The Human decision (see docs/plans/dp-driven/build/guard-license.md and the README
'早期参考' section): Matt's repo ships no LICENSE, so this import is attribution-based,
not license-granted — residual copyright risk is knowingly accepted. Term names are
facts; the definition prose is Matt's expression, copied here with credit.

What it does, per `dictionary/<Term>.md` in the cloned source:
  * derives a kebab slug and the accepted en term (Title Case as written);
  * normalizes Matt's `_Avoid:_`/`_Usage:_` markers to `**Avoid:**`/`**Usage:**`;
  * rewrites internal `](./Some%20Term.md)` links to `](../<slug>/en.md)` and records
    the target as `see_also` (only when the target sense will exist — no dangling refs;
    unknown targets are unwrapped to plain text);
  * writes sense.json + en.md under `dictionary/ai-coding/<slug>/`;
  * PRESERVES an existing zh.md (and any non-en facet) so a sense that already has a
    Chinese facet keeps its langs/equivalents and derives `pending` for human sign-off.

Idempotent: re-running refreshes en.md/sense.json without touching other facets.
Usage: python3 scripts/import-matt.py --src /tmp/zd-mdac-seed [--dry-run]
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

DOMAIN = "ai-coding"
REPO_ROOT = Path(__file__).resolve().parent.parent
DICT = REPO_ROOT / "dictionary" / DOMAIN


def slugify(term: str) -> str:
    s = term.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def norm_markers(body: str) -> str:
    # `_Avoid:_` or `*Avoid:*` (but never already-normalized `**Avoid:**`) -> `**Avoid:**`.
    # Single-pass with negative lookaround keeps the substitution idempotent — a naive
    # two-step (_->** then *->**) would turn `**Avoid:**` back into `***Avoid:***`.
    for word in ("Avoid", "Usage"):
        body = re.sub(rf"(?<!\*)[_*]{word}:[_*](?!\*)", f"**{word}:**", body)
    return body


def mirror_see_also(path: Path, see_line: str):
    """Ensure a non-en facet's see_also equals en's (ADR 0002 structural equality).
    Rewrites the `see_also:` line inside the front matter block; if none exists,
    inserts it after `status:`."""
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) < 3 or not text.startswith("---"):
        return  # not a facet we can safely edit
    fm = parts[1]
    if re.search(r"^see_also:", fm, re.MULTILINE):
        fm = re.sub(r"^see_also:.*$", see_line, fm, count=1, flags=re.MULTILINE)
    else:
        fm = re.sub(r"^(status:.*)$", rf"\1\n{see_line}", fm, count=1, flags=re.MULTILINE)
    fm = fm.lstrip("\n")
    path.write_text(f"---\n{fm}---\n{parts[2]}", encoding="utf-8")


def term_from_filename(name: str) -> str:
    # "AGENTS.md.md" -> "AGENTS.md"; "Token.md" -> "Token"
    return name[:-3] if name.endswith(".md") else name


def rewrite_links(body: str, slugs: set[str], see: set[str]) -> str:
    def repl(m):
        text, ref = m.group(1), m.group(2)
        target_term = term_from_filename(unquote(ref))
        slug = slugify(target_term)
        if slug in slugs and slug not in ("",):
            see.add(slug)
            return f"[{text}](../{slug}/en.md)"
        return text  # unwrap unknown target to plain text, no broken link
    # ](./Some%20Term.md) — only relative ./...md links
    return re.sub(r"\[([^\]]+)\]\(\./([^)]+?\.md)\)", repl, body)


def existing_facets(sdir: Path) -> dict:
    out = {}
    for md in sdir.glob("*.md"):
        fm = re.split(r"^---\s*$", md.read_text(encoding="utf-8"), maxsplit=2, flags=re.MULTILINE)
        m = re.search(r"^word:\s*(.+)$", fm[1] if len(fm) >= 2 else "", re.MULTILINE)
        if m:
            out[md.stem] = m.group(1).strip()
    return out


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    src = Path(args.src) / "dictionary"
    files = sorted(p for p in src.glob("*.md"))
    if not files:
        print(f"FATAL: no term files under {src}", file=sys.stderr)
        return 2

    # slug set + map, and collision detection
    terms = {p.name: term_from_filename(p.name) for p in files}
    slugs = {slugify(t) for t in terms.values()}
    slug_to_term = {}
    for t in terms.values():
        slug_to_term.setdefault(slugify(t), t)

    n_new = n_upd = 0
    for p in files:
        term = terms[p.name]
        slug = slugify(term)
        body = p.read_text(encoding="utf-8")
        # strip Matt front matter (---\ndescription:...\n---)
        parts = re.split(r"^---\s*$", body, maxsplit=2, flags=re.MULTILINE)
        body_only = parts[2] if len(parts) >= 3 and body.startswith("---") else body
        body_only = norm_markers(body_only.strip())
        see: set[str] = set()
        body_only = rewrite_links(body_only, slugs, see)
        see.discard(slug)
        see = {s for s in see if s in slugs}

        sdir = DICT / slug
        sdir.mkdir(parents=True, exist_ok=True)
        had = (sdir / "sense.json").is_file()

        # preserve non-en facets
        eq = {"en": term}
        langs = ["en"]
        if had:
            old = json.loads((sdir / "sense.json").read_text(encoding="utf-8"))
            for lg, w in (old.get("equivalents") or {}).items():
                if lg != "en":
                    eq[lg] = w
                    if lg not in langs:
                        langs.append(lg)
        # a facet file on disk that isn't declared still counts
        for lg in existing_facets(sdir):
            if lg != "en" and lg not in langs:
                langs.append(lg)
                eq.setdefault(lg, existing_facets(sdir)[lg])
        langs = sorted(set(langs))

        sense = {
            "schema_version": "1", "id": f"{DOMAIN}/{slug}", "domain": DOMAIN,
            "equivalents": eq, "langs": langs,
            "alignment": old.get("alignment", {"reviewed_by": None, "reviewed_on": None})
            if had else {"reviewed_by": None, "reviewed_on": None},
        }
        fm = ["---", f"sense: {DOMAIN}/{slug}", "lang: en", f"word: {term}",
              "status: ready"]
        if see:
            fm.append("see_also: [" + ", ".join(f"{DOMAIN}/{s}" for s in sorted(see)) + "]")
        fm += ["---", f"# {term}", "", body_only, ""]
        facet_text = "\n".join(fm)

        if args.dry_run:
            print(f"--- would write {DOMAIN}/{slug} (langs={langs}, see_also={len(see)}) ---")
            continue
        (sdir / "sense.json").write_text(
            json.dumps(sense, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (sdir / "en.md").write_text(facet_text, encoding="utf-8")
        # mirror the en reference graph onto existing non-en facets (structural equality)
        see_line = "see_also: [" + ", ".join(f"{DOMAIN}/{s}" for s in sorted(see)) + "]"
        for other in sdir.glob("*.md"):
            if other.stem != "en":
                mirror_see_also(other, see_line)
        n_upd += 1 if had else 0
        n_new += 0 if had else 1

    print(f"imported {len(files)} senses: {n_new} new, {n_upd} updated -> dictionary/{DOMAIN}/")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
