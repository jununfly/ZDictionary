#!/usr/bin/env python3
"""check-dictionary.py — the single, agent-agnostic gate for ZDictionary.

The rules live HERE (and in schema/*.schema.json), not in any Agent rule file,
so Claude Code, Codex, Cursor, CI, or a human are all held by the same failing
exit code. Exit 0 = the dictionary is structurally clean; non-zero = your change
broke a rule (see docs/zj-adr/0001 and 0002).

Two layers:
  1. Per-file shape  — each sense.json and each facet front matter is validated
     against schema/sense.schema.json / schema/facet.schema.json using a minimal,
     dependency-free JSON Schema subset engine (so the schema is the single source
     of shape, never duplicated as hand-written assertions).
  2. Cross-file structure — the things a per-file schema cannot see: facet files
     vs the manifest's `langs`, `word` vs `equivalents[lang]`, `see_also` targets
     existing, the controlled `domain` vocabulary, and (for a multi-facet sense)
     the structural-equality rules of ADR 0002.

Sense alignment state is DERIVED on read, never stored:
  - one facet            -> single-lang   (legal, not "un-aligned")
  - >=2 facets, structure ok, human signed off -> aligned
  - otherwise            -> pending        (legal in-progress state, not an error)

A ``retract`` proposal deletes a unit's files on the actor branch, but the real
removal lands only at maintainer merge (ADR 0003 tombstone). That means a branch
can still ``see_also``-reference a unit it has already deleted, while that unit
lives on in base. To keep such a tombstone appendable, the gate accepts a
``extra_registered`` set (ids still registered in base); a reference into it is
not a dangling-see_also error at append/review. The default (empty) keeps base/CI
strict — after a merge drops a unit, a leftover reference to it IS an error.

Usage:
  python3 scripts/check-dictionary.py            # human-readable, repo root
  python3 scripts/check-dictionary.py --json     # machine-readable report
  python3 scripts/check-dictionary.py --root DIR # check another tree (self-test)
  python3 scripts/check-dictionary.py --forbid-reviewed-by DIR
                                                 # proposal mode (tk4): any carried
                                                 # reviewed_by is illegal
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

# Paths are resolved per run (see `resolve_paths`), never frozen to the file's
# own location, so the checker can be pointed at a synthetic tree by the
# self-test without mutating the repo.
def resolve_paths(root: Path):
    return {
        "dict": root / "dictionary",
        "schema": root / "schema",
        "domains": root / "domains.json",
    }

# --------------------------------------------------------------------------
# Minimal JSON Schema (subset) engine — stdlib only.
# Supports: type, required, properties, additionalProperties(false), enum,
# pattern, items, minItems, maxItems, uniqueItems, minProperties,
# propertyNames, minLength. Enough for schema/*.schema.json and nothing more;
# unsupported keywords are ignored, so widening the schema is a no-op until the
# engine learns the keyword (a lint gap, never a false pass).
# --------------------------------------------------------------------------
_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "null": type(None),
}


def _type_ok(value, spec):
    kinds = spec if isinstance(spec, list) else [spec]
    for k in kinds:
        py = _TYPES.get(k)
        if py is None:
            continue
        # bool is a subclass of int in Python; keep them distinct.
        if k in ("integer", "number") and isinstance(value, bool):
            continue
        if isinstance(value, py):
            return True
    return False


def _validate(value, schema, path, errors):
    t = schema.get("type")
    if t is not None and not _type_ok(value, t):
        errors.append(f"{path}: expected type {t}, got {type(value).__name__}")
        return  # shape mismatch — deeper checks on this node are meaningless

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum {schema['enum']}")

    if isinstance(value, str):
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {value!r} does not match {schema['pattern']!r}")
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: length {len(value)} < minLength {schema['minLength']}")

    if isinstance(value, dict):
        if "minProperties" in schema and len(value) < schema["minProperties"]:
            errors.append(f"{path}: {len(value)} props < minProperties {schema['minProperties']}")
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        addl = schema.get("additionalProperties", True)
        for key, sub in value.items():
            if key in props:
                _validate(sub, props[key], f"{path}.{key}", errors)
            elif addl is False:
                errors.append(f"{path}: unknown property {key!r} (additionalProperties:false)")
            elif isinstance(addl, dict):
                _validate(sub, addl, f"{path}.{key}", errors)
        pn = schema.get("propertyNames")
        if pn:
            for key in value:
                _validate(key, pn, f"{path}<{key}>", errors)

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: {len(value)} items < minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: {len(value)} items > maxItems {schema['maxItems']}")
        if schema.get("uniqueItems"):
            seen = []
            for it in value:
                key = json.dumps(it, sort_keys=True) if isinstance(it, (dict, list)) else it
                if key in seen:
                    errors.append(f"{path}: duplicate item {it!r} (uniqueItems)")
                seen.append(key)
        items = schema.get("items")
        if isinstance(items, dict):
            for i, it in enumerate(value):
                _validate(it, items, f"{path}[{i}]", errors)


# --------------------------------------------------------------------------
# Front matter: a tiny YAML-subset parser (flat scalars + inline lists).
# Deliberately no external dependency; facets keep front matter flat.
# --------------------------------------------------------------------------
def parse_front_matter(text):
    if not text.startswith("---"):
        return None, "no leading --- front matter block"
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.MULTILINE)
    # parts[0] == '' before first fence; parts[1] == body of front matter
    if len(parts) < 3:
        return None, "unterminated front matter block"
    block = parts[1]
    data = {}
    for line in block.splitlines():
        line = line.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_]+):\s*(.*)$", line)
        if not m:
            return None, f"unparseable front matter line: {line!r}"
        key, raw = m.group(1), m.group(2).strip()
        data[key] = _parse_scalar_or_list(raw)
    body = parts[2]
    return (data, body), None


def _parse_scalar_or_list(raw):
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        return [x.strip().strip("'\"") for x in inner.split(",")]
    if raw == "":
        return ""
    return raw.strip("'\"")


# --------------------------------------------------------------------------
# Dictionary walk + cross-file structural rules
# --------------------------------------------------------------------------
AVOID_RE = re.compile(r"^\*?\*?Avoid:?\*?\*?", re.IGNORECASE | re.MULTILINE)
USAGE_RE = re.compile(r"^\*?\*?Usage:?\*?\*?", re.IGNORECASE | re.MULTILINE)


def _markers(body):
    return {"avoid": bool(AVOID_RE.search(body)), "usage": bool(USAGE_RE.search(body))}


def load_schemas(schema_dir: Path):
    out = {}
    for name, fname in (("sense", "sense.schema.json"), ("facet", "facet.schema.json")):
        p = schema_dir / fname
        if not p.is_file():
            raise SystemExit(f"FATAL: missing schema {p}")
        out[name] = json.loads(p.read_text(encoding="utf-8"))
    return out


def load_domains(domains_path: Path):
    if not domains_path.is_file():
        raise SystemExit("FATAL: missing domains.json")
    doc = json.loads(domains_path.read_text(encoding="utf-8"))
    return {d["slug"] for d in doc.get("domains", [])}, doc


def sense_ids_present(DICT: Path):
    """Set of `<domain>/<slug>` ids that actually have a sense.json on disk."""
    ids = set()
    if not DICT.is_dir():
        return ids
    for dom in sorted(p for p in DICT.iterdir() if p.is_dir()):
        for sense in sorted(p for p in dom.iterdir() if p.is_dir()):
            if (sense / "sense.json").is_file():
                ids.add(f"{dom.name}/{sense.name}")
    return ids


def check(root: Path, *, forbid_reviewed_by=False, extra_registered=None):
    """Structural gate over a dictionary tree.

    ``forbid_reviewed_by`` (tk4) turns on **proposal mode**: the tree being checked
    is a *proposal* (an actor branch), and a proposal that carries or sets
    ``alignment.reviewed_by`` is illegal — the sign-off is the maintainer's human
    act at merge (ADR 0002), never something a proposal can bring with it. The
    default (False) keeps base/CI behaviour exactly as before, where a signed
    multi-facet sense is the legal ``aligned`` state.

    ``extra_registered`` (tk6) is the set of sense ids that are registered **in
    base** even though they are absent from the tree under inspection. It exists
    for the ``retract`` tombstone: a branch deletes a unit's files, but the real
    removal lands only at merge, so a surviving facet's ``see_also`` may still
    point at a base unit this branch already dropped. Such a reference is not an
    error while it resolves against ``extra_registered``. A reference that exists
    neither on disk nor in the base set is still a dangling ``see_also`` error.
    The default (None) keeps base/CI strict — a merged-away unit leaves a genuine
    dangling reference that must be reconciled.
    """
    errors: list[str] = []
    infos: list[str] = []
    paths = resolve_paths(root)
    DICT, SCHEMA_DIR, DOMAINS = paths["dict"], paths["schema"], paths["domains"]
    schemas = load_schemas(SCHEMA_DIR)
    valid_domains, _ = load_domains(DOMAINS)
    present_ids = sense_ids_present(DICT)
    # A see_also target resolves if it is on the checked tree OR still registered
    # in base (a tombstone pending on this branch — ADR 0003, "真删仅 merge 落 base").
    registered = present_ids if not extra_registered else (present_ids | set(extra_registered))


    if not DICT.is_dir():
        infos.append("no dictionary/ directory yet — nothing to check")
        return errors, infos

    for dom_dir in sorted(p for p in DICT.iterdir() if p.is_dir()):
        if dom_dir.name not in valid_domains:
            errors.append(
                f"dictionary/{dom_dir.name}: domain not in domains.json "
                f"(known: {sorted(valid_domains)})"
            )
        for sense_dir in sorted(p for p in dom_dir.iterdir() if p.is_dir()):
            sid = f"{dom_dir.name}/{sense_dir.name}"
            manifest = sense_dir / "sense.json"
            if not manifest.is_file():
                errors.append(f"{sid}: missing sense.json")
                continue
            try:
                mdoc = json.loads(manifest.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                errors.append(f"{sid}/sense.json: invalid JSON ({e})")
                continue
            merr: list[str] = []
            _validate(mdoc, schemas["sense"], sid + "/sense.json", merr)
            errors.extend(merr)
            if forbid_reviewed_by and (mdoc.get("alignment") or {}).get("reviewed_by"):
                errors.append(
                    f"{sid}/sense.json: proposal carries alignment.reviewed_by — "
                    "reviewed_by is human-only; a proposal must never carry or set it (ADR 0002)"
                )

            # id / domain / path coherence
            if mdoc.get("id") != sid:
                errors.append(f"{sid}/sense.json: id {mdoc.get('id')!r} != path {sid!r}")
            if mdoc.get("domain") != dom_dir.name:
                errors.append(
                    f"{sid}/sense.json: domain {mdoc.get('domain')!r} != dir {dom_dir.name!r}"
                )

            eq = mdoc.get("equivalents") or {}
            declared_langs = mdoc.get("langs") or []

            # facet files on disk
            facets = {}  # lang -> (doc, body, path)
            for md in sorted(sense_dir.glob("*.md")):
                lang = md.stem
                fm = parse_front_matter(md.read_text(encoding="utf-8"))
                parsed, err = fm
                if err:
                    errors.append(f"{sid}/{md.name}: {err}")
                    continue
                fdoc, body = parsed
                ferr: list[str] = []
                _validate(fdoc, schemas["facet"], f"{sid}/{md.name}:", ferr)
                errors.extend(ferr)
                facets[lang] = (fdoc, body, md)

            # langs == facet files on disk
            disk_langs = set(facets)
            if set(declared_langs) != disk_langs:
                errors.append(
                    f"{sid}: sense.langs {sorted(declared_langs)} != facet files {sorted(disk_langs)}"
                )

            # deprecation is dual-track (tk5, design Q14): the machine signal lives
            # in sense.json (`deprecated`), the human guidance in EVERY facet's
            # **Avoid:** section. The two cannot disagree — a deprecated sense whose
            # facet carries no Avoid guidance is an error.
            _dep = mdoc.get("deprecated")
            if isinstance(_dep, dict) and _dep.get("reason"):
                for lang, (fdoc, body, _md) in facets.items():
                    if not _markers(body)["avoid"]:
                        errors.append(
                            f"{sid}/{lang}.md: sense is deprecated but this facet has no "
                            "**Avoid:** guidance (a deprecation must steer readers)"
                        )

            # each facet: sense==id, lang==stem, word==equivalents[lang]
            for lang, (fdoc, _body, _md) in facets.items():
                if fdoc.get("sense") != sid:
                    errors.append(f"{sid}/{lang}.md: sense {fdoc.get('sense')!r} != {sid!r}")
                if fdoc.get("lang") != lang:
                    errors.append(f"{sid}/{lang}.md: lang {fdoc.get('lang')!r} != filename stem {lang!r}")
                if lang not in eq:
                    errors.append(f"{sid}: no equivalents[{lang!r}] for facet")
                elif fdoc.get("word") != eq[lang]:
                    errors.append(
                        f"{sid}/{lang}.md: word {fdoc.get('word')!r} != equivalents[{lang}] {eq[lang]!r}"
                    )
                # see_also targets resolve (on disk, or still registered in base — tk6)
                for ref in fdoc.get("see_also", []) or []:
                    if ref not in registered:
                        errors.append(f"{sid}/{lang}.md: see_also target {ref!r} not a registered sense")

            derived = derive_alignment(sid, facets, mdoc, errors)
            infos.append(f"{sid}: {len(disk_langs)} facet(s) -> {derived}")

    return errors, infos


def derive_alignment(sid, facets, mdoc, errors):
    langs = sorted(facets)
    reviewed = bool((mdoc.get("alignment") or {}).get("reviewed_by"))
    if len(langs) <= 1:
        # single-lang is legal; a review is meaningless with one facet.
        if reviewed:
            errors.append(f"{sid}: alignment.reviewed_by set but sense has one facet (single-lang)")
        return "single-lang"
    # >=2 facets: structural equality (ADR 0002) — checked here; a failure is an error.
    marker_sets = {lang: _markers(facets[lang][1]) for lang in langs}
    ref = marker_sets[langs[0]]
    for lang in langs[1:]:
        if marker_sets[lang] != ref:
            errors.append(
                f"{sid}: section markers differ across facets — "
                f"{langs[0]}={ref} vs {lang}={marker_sets[lang]} (aligned senses need identical shape)"
            )
    see = {lang: frozenset(facets[lang][0].get("see_also", []) or []) for lang in langs}
    base = see[langs[0]]
    for lang in langs[1:]:
        if see[lang] != base:
            errors.append(
                f"{sid}: see_also sets differ across facets — {langs[0]}={sorted(base)} vs {sorted(see[lang])}"
            )
    struct_ok = not any(sid in e or e.startswith(sid + ":") for e in errors)
    return "aligned" if (struct_ok and reviewed) else "pending"


def main(argv):
    as_json = "--json" in argv
    forbid = "--forbid-reviewed-by" in argv  # tk4: proposal mode (rebase re-run)
    root = Path(__file__).resolve().parent.parent
    if "--root" in argv:
        root = Path(argv[argv.index("--root") + 1]).resolve()
    errors, infos = check(root, forbid_reviewed_by=forbid)
    if as_json:
        print(json.dumps({"ok": not errors, "errors": errors, "senses": infos}, ensure_ascii=False, indent=2))
    else:
        for i in infos:
            print(f"  · {i}")
        if errors:
            print(f"\nFAIL — {len(errors)} error(s):", file=sys.stderr)
            for e in errors:
                print(f"  ✗ {e}", file=sys.stderr)
        else:
            print(f"\nOK — dictionary clean ({len(infos)} sense(s) checked).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
