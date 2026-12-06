---
doc-kind: reference
authority: supporting
---

# Lookup & i18n fallback rule

How a reader (human or agent) turns "what does word W mean here?" into a
definition. This is the operational side of ADR 0001 (sense is the unit) and
ADR 0002 (peer originals); the rules themselves live there, the *procedure*
lives here.

## Resolution algorithm

```
lookup(W, task_domain D, context_language L):
    senses = all senses whose accepted term in any facet == W
    if senses is empty:  no entry (not the same as "wrong")
    if |senses| > 1:
        narrow by D if D is known and hits one sense
        if still ambiguous: return the disambiguation page index/<W>.md
    sense = the chosen sense

    facet = sense.facet(L) if present
            else the fallback facet (see below)
    if sense has >=2 facets and sense.state == pending:
        note "facets not yet human-aligned; <facet> is authoritative for this read"
    return facet
```

## Facet fallback when the context language has no facet

Registration is on-demand — a sense carries whichever languages have been
clarified (ADR 0002). So a requested language may be missing.

- **If the context is Chinese and `zh.md` exists → use it.** (the common case)
- **Otherwise fall back to the pivot facet, `en`.** English is the pivot because
  the seed terms and the sense-id slugs are English-based; it is present for
  every sense so far and is the least-ambiguous default.
- If even the pivot is absent (should not happen while `langs` is non-empty),
  report the sense with no body and point at `sense.json` for the accepted terms.

## Alignment note while reading

A sense with two or more facets is in one of three derived states (computed by
`check-dictionary.py`, never stored):

- `single-lang` — one facet; nothing to align; use it directly.
- `pending` — two or more facets whose structure matches but a human has not
  signed off the semantic equivalence. Safe to read either facet, but surface
  the "not yet aligned" caveat so a wrong synonym can be caught.
- `aligned` — structure matches **and** `sense.json.alignment.reviewed_by` names
  a human. The facets can be trusted as interchangeable for the concept.

The checker is the only thing that computes these; a reader must not set
`reviewed_by` to force `aligned` — sign-off is a human act.

## Regenerating disambiguation pages

`index/<word>.md` pages are derived, not hand-written. After adding a sense in a
new domain, run `python3 scripts/gen-index.py`; it writes a page for any surface
word living in two or more domains. Committed output is diffed in review, never
edited by hand.
