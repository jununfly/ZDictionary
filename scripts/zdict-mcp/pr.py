"""open_pr (tk18) — push the actor branch + render the ``|unit|base|diff|`` body.

ADR 0003 L75-77 / spec L142-145: the write path **leaves the device as a PR**; a
branch is one PR unit. An Agent may open the PR autonomously (Q11); **merging and
filling ``reviewed_by`` stay human** (ADR 0002). This is a *write* tool — the
server's write gate requires an actor binding before it even reaches here.

What it does, in order:
  1. resolve the caller's binding from ``ZDICT_ACTOR`` (static injection);
  2. refuse any ``actor`` argument that is not the caller (never push for someone
     else — Q11 grants *self*-service, not impersonation);
  3. reuse ``read.do_review_diff(actor=self)`` as the data source — one definition
     of the ledger, no second reader;
  4. render the GitHub Markdown body: an ``|atomic unit|base|diff|flags|`` table,
     one row per (unit, proposal), ``base`` = the proposal's ``parent_base``
     snapshot, plus a per-proposal ``<details>`` section carrying full file
     contents (ratified: summary column keeps the table readable, the details body
     carries the content);
  5. ``git push origin <branch>`` — **never force**; a diverged remote is a
     ``push_failed`` error, not a silent overwrite;
  6. best-effort ``gh pr create`` (ratified): when the ``gh`` CLI is unavailable,
     times out, or the remote is not GitHub, the call still **succeeds** with
     ``pr_created: false`` and an explicit ``reason`` — push + body are the spec's
     core; creating the PR needs external credentials a fixture can never have.

Rendering is a pure function (``render_pr_body``) so it is testable without git.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

try:  # package import
    from .tools import run_git, runtime_repo_root
    from . import actor
    from . import base
    from . import read
except ImportError:  # direct script run
    from tools import run_git, runtime_repo_root  # type: ignore
    import actor  # type: ignore
    import base  # type: ignore
    import read  # type: ignore

GH_TIMEOUT = 30  # seconds; gh may wait on a network a fixture will never have


class ProError(Exception):
    """open_pr could not complete. ``code`` surfaces in the tool result."""

    code = "pr_error"


class ActorNotBound(ProError):
    code = "actor_not_bound"


class NotYourActor(ProError):
    code = "not_your_actor"


class NoBase(ProError):
    code = "no_base"


class NoProposals(ProError):
    code = "no_proposals"


class PushFailed(ProError):
    code = "push_failed"


def _file_at(root, rev, path):
    """File content at ``rev`` (the proposal commit), empty string when absent."""
    proc = run_git(["show", f"{rev}:{path}"], cwd=root)
    return proc.stdout if proc.returncode == 0 else ""


def render_pr_body(units):
    """Pure renderer — no git, no I/O.

    ``units`` is the ``do_review_diff`` shape with one addition: each proposal
    carries ``contents: {rel_path: text}`` (attached by the caller from the
    proposal commit). Output: the ``|atomic unit|base|diff|flags|`` table, one row
    per (unit, proposal), then a ``## Proposal contents`` section with one
    ``<details>`` per proposal holding every changed file in full (4-backtick
    fences so facet markdown containing ``` cannot break them).
    """
    lines = ["| atomic unit | base | diff | flags |", "|---|---|---|---|"]
    details = []
    for u in units:
        marks = []
        if u.get("divergent"):
            marks.append("⚠divergent")
        if u.get("stale"):
            marks.append("stale")
        flags_cell = " ".join(marks) or "—"
        for p in u.get("proposals", []):
            files = p.get("changed_files") or []
            diff_cell = (
                ", ".join(Path(f).name for f in files) + f" — {len(files)} file(s)"
                if files
                else "—"
            )
            base_cell = (p.get("parent_base") or "—")[:8]
            lines.append(f"| {u['unit']} | {base_cell} | {diff_cell} | {flags_cell} |")
            secs = []
            for rel, text in sorted((p.get("contents") or {}).items()):
                secs.append(f"`{rel}`:\n\n````markdown\n{text.rstrip()}\n````")
            if secs:
                who = p.get("actor") or p.get("branch") or "?"
                details.append(
                    f"<details><summary>{u['unit']} — {who} ({p.get('intent')})</summary>\n\n"
                    + "\n\n".join(secs)
                    + "\n\n</details>"
                )
    body = "\n".join(lines)
    if details:
        body += "\n\n## Proposal contents\n\n" + "\n\n".join(details)
    return body + "\n"


def do_open_pr(actor_param=None, repo_root=None):
    """Push the caller's actor branch + render the PR body; best-effort PR creation.

    Raises a ``ProError`` subclass on any precondition failure (unbound caller,
    foreign ``actor`` argument, no base, no proposals, failed push). The ``gh``
    step never fails the call — it degrades to ``pr_created: false`` with a reason.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    try:
        binding = actor.resolve_binding(repo_root=root)
    except actor.ActorError as exc:
        raise ActorNotBound(str(exc))
    if actor_param and actor_param != binding.actor:
        raise NotYourActor(
            f"open_pr pushes only the caller's own branch ({binding.actor}); "
            f"refusing {actor_param!r}"
        )
    try:
        base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    review = read.do_review_diff(actor=binding.actor, repo_root=root)
    units = review["units"]  # only units this actor proposed on (#17's filter)
    if not units:
        raise NoProposals(
            f"no local proposals on {binding.branch} — nothing to open a PR for"
        )

    # attach full contents from the proposal commits (the PR body's diff column body)
    for u in units:
        for p in u["proposals"]:
            p["contents"] = {
                f: _file_at(root, p["commit"], f) for f in (p.get("changed_files") or [])
            }
    body = render_pr_body(units)

    push = run_git(["push", "origin", binding.branch], cwd=root)
    if push.returncode != 0:
        raise PushFailed(
            f"git push origin {binding.branch} failed: "
            f"{(push.stderr or push.stdout).strip()}"
        )

    target = base.upstream_default_ref(root) or "main"
    result = {
        "ok": True,
        "branch": binding.branch,
        "actor": binding.actor,
        "pushed": True,
        "pr_created": False,
        "unit_count": len(units),
        "units": [u["unit"] for u in units],
        "body": body,
    }
    try:
        gh = subprocess.run(
            ["gh", "pr", "create", "--base", target, "--head", binding.branch,
             "--title", f"zdict proposals from {binding.actor}", "--body", body],
            cwd=str(root), capture_output=True, text=True, timeout=GH_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["reason"] = f"gh pr create unavailable: {exc}"
        return result
    if gh.returncode == 0:
        result["pr_created"] = True
        urls = [ln.strip() for ln in gh.stdout.splitlines() if ln.strip().startswith("http")]
        result["pr_url"] = urls[-1] if urls else gh.stdout.strip()
    else:
        result["reason"] = ((gh.stderr or gh.stdout).strip()[:200]) or "gh pr create failed"
    return result
