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
        deprecated = facets.get("__deprecated__")  # tk5: machine-side deprecation flag
        equivalents = {lg: facets[lg]["fm"]["word"] for lg in langs}
        sense = {
            "schema_version": "1", "id": sid, "domain": dom,
            "equivalents": equivalents, "langs": langs,
            "alignment": {"reviewed_by": reviewed, "reviewed_on": "2026-12-06" if reviewed else None},
        }
        if deprecated is not None:
            sense["deprecated"] = deprecated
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

    # tk4 — proposal mode (forbid_reviewed_by=True): a proposal that CARRIES a
    # sign-off is illegal, however legal that same tree is as committed base
    # content (strict per spec L131-133 — "carrying or setting").
    def run_forbid(name, senses, expect_substring="reviewed_by"):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            build(root, senses)
            fix_ids(root)
            errors, _ = checker.check(root, forbid_reviewed_by=True)
            ok = bool(errors) and expect_substring in " ".join(errors)
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}: errors={len(errors)}"
                  + ("" if not errors else f" :: {errors[0]}"))
            return ok

    results.append(run_forbid("proposal mode: signed ALIGNED sense is illegal",
        {"ai-coding/p1": {"__review__": "human", "en": sid_fm("ai-coding/p1", "en", "p1"),
                          "zh": sid_fm("ai-coding/p1", "zh", "题")}}))
    results.append(run_forbid("proposal mode: signed single-facet sense is illegal too",
        {"ai-coding/p2": {"__review__": "human", "en": sid_fm("ai-coding/p2", "en", "p2")}}))

    # tk5 — deprecation is dual-track (design Q14): machine flag in sense.json +
    # **Avoid:** guidance in EVERY facet; the checker forbids the two disagreeing.
    results.append(run("deprecated sense with Avoid in every facet is legal",
        {"ai-coding/d1": {"__deprecated__": {"since": "2026-12-10",
                                             "replacement": "ai-coding/y", "reason": "obsolete"},
                          "en": sid_fm("ai-coding/d1", "en", "d1"),
                          "zh": sid_fm("ai-coding/d1", "zh", "废")}},
        True, "pending"))
    results.append(run("deprecated sense WITHOUT Avoid guidance is illegal",
        {"ai-coding/d2": {"__deprecated__": {"reason": "obsolete"},
                          "en": sid_fm("ai-coding/d2", "en", "d2", avoid=False),
                          "zh": sid_fm("ai-coding/d2", "zh", "废", avoid=False)}},
        False))
    results.append(run("deprecated with empty reason rejected by schema minLength",
        {"ai-coding/d3": {"__deprecated__": {"reason": ""},
                          "en": sid_fm("ai-coding/d3", "en", "d3"),
                          "zh": sid_fm("ai-coding/d3", "zh", "废")}},
        False))
    # and the SAME tree stays legal in default mode — the rule is proposal-scoped,
    # base/CI behaviour (aligned) is untouched.
    results.append(run("default mode: same signed tree is still legal (aligned)",
        {"ai-coding/p3": {"__review__": "human", "en": sid_fm("ai-coding/p3", "en", "p3"),
                          "zh": sid_fm("ai-coding/p3", "zh", "核")}},
        True, "aligned"))

    # tk6 — retract tombstone: a branch deletes a unit, but real removal lands only
    # at merge, so a surviving facet may still see_also -> the retracted unit. The
    # gate tolerates a reference that resolves against `extra_registered` (the ids
    # still registered in base); a target that lives nowhere is still an error.
    def run_extra(name, senses, extra, expect_ok):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            build(root, senses)
            fix_ids(root)
            errors, _ = checker.check(root, extra_registered=extra)
            ok = (not errors) == expect_ok
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}: errors={len(errors)}"
                  + ("" if not errors else f" :: {errors[0]}"))
            return ok

    _alpha_ref_beta = {"ai-coding/alpha": {"en": sid_fm("ai-coding/alpha", "en", "alpha",
                                                        see_also=["ai-coding/beta"])}}
    # beta absent from the tree (retracted on the branch), still registered in base ->
    results.append(run_extra("retract: see_also into a base-registered tombstone is tolerated",
        _alpha_ref_beta, {"ai-coding/beta"}, True))
    # ... but the SAME tree checked as base/CI (empty extra) is a genuine dangling ref ->
    results.append(run_extra("retract: base/CI (no extra) still rejects the dangling see_also",
        _alpha_ref_beta, set(), False))
    # a target that exists neither on the tree nor in base is never rescued by extra ->
    results.append(run_extra("retract: extra does not excuse a truly-ghost target",
        _alpha_ref_beta, {"ai-coding/something-else"}, False))

    print("\n" + ("SELFTEST OK" if all(results) else "SELFTEST FAILED"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
