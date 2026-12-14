#!/usr/bin/env python3
"""Fail closed on unregistered upstream divergence or drift from a reviewed tree.

Read only. No network, device access, credentials, or external dependencies.
This is a review aid, not a substitute for protected human review.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

REGISTRY = "docs/upstream-traceability.json"
META = frozenset({
    REGISTRY, "docs/UPSTREAM_TRACEABILITY.md",
    "tools/check_upstream_traceability.py",
    "tests/deployment/test_upstream_traceability.py",
    ".github/workflows/upstream-traceability.yml",
})
SHA = re.compile(r"[0-9a-f]{40}\Z")


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def ancestor(root, base, head):
    if not isinstance(base, str) or not SHA.fullmatch(base):
        raise ValueError("Expected immutable full commit SHA")
    if git(root, "rev-parse", "--verify", base + "^{commit}").decode().strip() != base:
        raise ValueError("Invalid reviewed commit")
    if subprocess.run(["git", "merge-base", "--is-ancestor", base, head],
                      cwd=root, check=False).returncode != 0:
        raise ValueError("Reviewed commit is not an ancestor of candidate")


def changes(root, base, head):
    fields = git(root, "diff", "--name-status", "--no-renames", "-z", base, head, "--").decode().split("\0")
    if fields.pop() != "" or len(fields) % 2:
        raise ValueError("Unexpected Git diff format")
    return {fields[i+1]: fields[i] for i in range(0, len(fields), 2)}


def tree_entry(root, commit, path):
    # Mode, object type, object ID and exact path, not just file length.
    return git(root, "--literal-pathspecs", "ls-tree", "-z", commit, "--", path)


def check(root, data, head):
    if data["schema"] != 1 or data["upstream_repository"] != "Thokoop/billy-b-assistant":
        raise ValueError("Unsupported registry schema or upstream")
    base = data["upstream_sha"]
    ancestor(root, base, head)
    ancestor(root, data["reviewed_candidate"], head)
    expected = data["files"]
    groups = data["groups"]
    actual = changes(root, base, head)
    errors = []
    for p in sorted(actual.keys() - expected.keys()):
        errors.append("Unregistered divergence: " + repr(p))
    for p in sorted(expected.keys() - actual.keys()):
        errors.append("Stale entry; investigate upstream adoption or removal: " + repr(p))
    refs = set()
    for p in sorted(actual.keys() & expected.keys()):
        row = expected[p]
        ids = row["groups"]
        if not isinstance(ids, list) or not ids or any(g not in groups for g in ids):
            errors.append("Missing requirement group: " + repr(p))
        if row["status"] != actual[p]:
            errors.append("Changed path status: " + repr(p))
        ref = row["review_ref"]
        if ref is None:
            if p not in META or ids != ["UTR"] or actual[p] != "A":
                errors.append("Invalid governance exception: " + repr(p))
            continue
        if ref not in refs:
            ancestor(root, ref, head)
            refs.add(ref)
        if tree_entry(root, ref, p) != tree_entry(root, head, p):
            errors.append("Content or mode drift since review: " + repr(p))
    # Human-readable exact Git statistics; never use approximate API counts
    # as the pass/fail criterion. Binary files appear as '-' in numstat.
    print("Upstream:", base)
    print("Candidate:", head)
    print("Divergent paths:", len(actual))
    print(git(root, "diff", "--stat", "--no-renames", base, head, "--").decode())
    for error in errors:
        print(error, file=sys.stderr)
    return not errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        root = args.root.resolve()
        head = git(root, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
        data = json.loads(git(root, "show", head + ":" + REGISTRY))
        ok = check(root, data, head)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        print("Traceability check failed:", type(exc).__name__, file=sys.stderr)
        return 2
    print("Traceability:", "PASS" if ok else "REVIEW REQUIRED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
