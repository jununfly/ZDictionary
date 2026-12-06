#!/usr/bin/env python3
"""selftest-check-dictionary.py — proves the gate actually fails when it should.

A checker that only ever prints OK is decoration. This drives
check-dictionary.check() over synthetic trees built in a temp dir (no repo
mutation, no user-file deletion — TemporaryDirectory cleans itself) and asserts:
  * every violation class yields at least one error, and
  * the two legal derived states (single-lang, aligned) yield none.

CI runs `check-dictionary.py` (content gate) and this (gate-of-the-gate).
Exit 0 = all assertions hold.
"""
from __future__ import annotations
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("checker", HERE / "check-dictionary.py")
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)


def build(root: Path, senses: dict):
    """senses: {id: {"en": {fm, body}, "zh": {...}, ...}} plus sense.json derived."""
    (root / "schema").mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE.parent / "schema" / "sense.schema.json", root / "schema")
    shutil.copy(HERE.parent / "schema" / "facet.schema.json", root / "schema")
    (root / "domains.json").write_text(
        json.dumps({"schema_version": "1", "domains": [{"slug": "ai-coding", "en": "AI", "zh": "AI"}]})
    )
    for sid, facets in senses.items():
        dom, slug = sid.split("/")
        d = root / "dictionary" / dom / slug
        d.mkdir(parents=True, exist_ok=True)
        langs = sorted(k for k in facets if not k.startswith("__"))
        reviewed = facets.get("__review__")
        equivalents = {lg: facets[lg]["fm"]["word"] for lg in langs}
        sense = {
            "schema_version": "1", "id": sid, "domain": dom,
            "equivalents": equivalents, "langs": langs,
            "alignment": {"reviewed_by": reviewed, "reviewed_on": "2026-12-06" if reviewed else None},
        }
        (d / "sense.json").write_text(json.dumps(sense, ensure_ascii=False, indent=2))
        for lg in langs:
            fm = facets[lg]["fm"]
            fm_lines = "\n".join(f"{k}: {fm[k]}" for k in fm)
            body = facets[lg]["body"]
            (d / f"{lg}.md").write_text(f"---\n{fm_lines}\n---\n{body}\n")


def facet(word, status="ready", see_also=None, usage=True, avoid=True):
    fm = {"sense": "IGNORE", "lang": "IGNORE", "word": word, "status": status}
    if see_also is not None:
        fm["see_also"] = "[" + ", ".join(see_also) + "]"
    body = f"# {word}\n\nDefinition text here.\n"
    if avoid:
        body += "\n**Avoid:** not-a-word\n"
    if usage:
        body += "\n**Usage:**\n\n\"a\"\n\n\"b\"\n"
    return fm, body


def fix_ids(root):
    # rewrite placeholder sense/lang in each facet to match its path (checker enforces these)
    for md in root.glob("dictionary/*/*/*.md"):
        lang = md.stem
        sid = f"{md.parent.parent.name}/{md.parent.name}"
        text = md.read_text().replace("sense: IGNORE", f"sense: {sid}", 1).replace("lang: IGNORE", f"lang: {lang}", 1)
        md.write_text(text)


def run(name, senses, expect_ok, expect_state=None):
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        build(root, senses)
        fix_ids(root)
        errors, infos = checker.check(root)
        ok = not errors
        good = (ok == expect_ok)
        if expect_state and ok:
            good = good and any(f"-> {expect_state}" in s for s in infos)
        status = "PASS" if good else "FAIL"
        print(f"  [{status}] {name}: errors={len(errors)}" + ("" if ok else f" :: {errors[0]}"))
        return good


def sid_fm(sid, lang, word, **kw):
    fm, body = facet(word, **kw)
    return {"fm": fm, "body": body}


def main():
    results = []

    # legal states
    results.append(run("single-lang legal",
        {"ai-coding/x": {"en": sid_fm("ai-coding/x", "en", "x")}}, True, "single-lang"))
    results.append(run("aligned (2 facets, signed off)",
        {"ai-coding/y": {"__review__": "human", "en": sid_fm("ai-coding/y", "en", "y"), "zh": sid_fm("ai-coding/y", "zh", "万")}},
        True, "aligned"))
    results.append(run("pending (2 facets, no signoff)",
        {"ai-coding/z": {"en": sid_fm("ai-coding/z", "en", "z"), "zh": sid_fm("ai-coding/z", "zh", "字")}}, True, "pending"))

    # violation: word != equivalents — force mismatch by breaking equivalents post-build
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        build(root, {"ai-coding/w": {"en": sid_fm("ai-coding/w", "en", "w")}})
        fix_ids(root)
        sp = root / "dictionary/ai-coding/w/sense.json"
        doc = json.loads(sp.read_text()); doc["equivalents"]["en"] = "OTHER"; sp.write_text(json.dumps(doc))
        errs, _ = checker.check(root)
        ok = errs and "word" in " ".join(errs)
        print(f"  [{'PASS' if ok else 'FAIL'}] word mismatch caught"); results.append(ok)

    # violation: langs != facet files (extra file)
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        build(root, {"ai-coding/v": {"en": sid_fm("ai-coding/v", "en", "v")}})
        fix_ids(root)
        (root / "dictionary/ai-coding/v/fr.md").write_text("---\nsense: ai-coding/v\nlang: fr\nword: v\nstatus: ready\n---\n# v\ntxt\n")
        errs, _ = checker.check(root)
        ok = bool(errs); print(f"  [{'PASS' if ok else 'FAIL'}] extra facet breaks langs set"); results.append(ok)

    # violation: marker mismatch across facets
    results.append(run("marker mismatch",
        {"ai-coding/m": {"en": sid_fm("ai-coding/m", "en", "m"), "zh": {"fm": {"sense": "x", "lang": "x", "word": "字", "status": "ready"}, "body": "# 字\n\ndef, no usage/avoid"}}},
        False))

    # violation: see_also to non-registered sense
    results.append(run("dangling see_also",
        {"ai-coding/s": {"en": sid_fm("ai-coding/s", "en", "s", see_also=["ai-coding/ghost"])}},
        False))

    print("\n" + ("SELFTEST OK" if all(results) else "SELFTEST FAILED"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
