#!/usr/bin/env python3
"""
Did the model's version go up with what it publishes? (dynamics-fno-xpp)

A client that turns a feature on by the model's version, and a deploy that decides on a database
sync by it, both go wrong without a word when a new entity, field, action or service operation
lands under the old number. This compares the working tree with a base commit, model by model:

    python scripts/xpp-model-version.py --base origin/main

Published here means: a public data entity (its set), its fields and its OData actions, and the
operations of a service. Any of these added or removed needs a higher <VersionMajor/Minor/Build/
Revision> in the model's Descriptor. The base is the merge base of --base and HEAD, so work that
landed on the base later isn't counted as this branch's.

Not seen: a change inside a field or an action (its type, its parameters, what it answers), field
and entity extensions, Microsoft's packages, and a version number the code repeats somewhere else.

Exit: 0 fine, 1 a version wasn't raised, 2 it couldn't be checked. Standard library and git only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fno_model  # noqa: E402

ACTION_RE = re.compile(r"\bSysODataAction(?:Attribute)?\s*\(\s*([\"'])(.+?)\1", re.IGNORECASE)
COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
PARTS = ("VersionMajor", "VersionMinor", "VersionBuild", "VersionRevision")


class CannotCheck(Exception):
    pass


def git(root: Path, *args: str, missing_ok: bool = False) -> bytes | None:
    try:
        r = subprocess.run(["git", "--literal-pathspecs", *args], cwd=root, capture_output=True)
    except OSError as exc:
        raise CannotCheck(f"git doesn't run: {exc}") from exc
    if r.returncode:
        if missing_ok:
            return None
        raise CannotCheck(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def names(raw: bytes) -> list[str]:
    return [n.decode("utf-8", "surrogateescape") for n in raw.split(b"\0") if n]


def parse(data: bytes, where: str) -> ET.Element:
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise CannotCheck(f"{where} isn't well-formed XML: {exc}") from exc


def text(el: ET.Element, tag: str) -> str:
    return next(((c.text or "").strip() for c in el if c.tag.split("}")[-1] == tag), "")


def under(root: ET.Element, tag: str) -> list[ET.Element]:
    return [c for block in root if block.tag.split("}")[-1] == tag for c in block]


def published(data: bytes | None, where: str) -> set[str]:
    """What one object's XML publishes, as phrases; empty for a file that isn't there or publishes nothing."""
    if data is None:
        return set()
    root = parse(data, where)
    kind, name = root.tag.split("}")[-1], text(root, "Name")
    if kind == "AxService":
        return {f"service {name}: operation {text(op, 'Name')}" for op in under(root, "Operations")}
    if kind != "AxDataEntityView" or text(root, "IsPublic") != "Yes":
        return set()
    owner = text(root, "PublicCollectionName") or name
    out = {f"{owner}: the set of {name}"} | {f"{owner}: field {text(f, 'Name')}" for f in under(root, "Fields")}
    for el in root.iter():
        if el.tag.split("}")[-1] == "Source":
            out |= {f"{owner}: action {m.group(2)}" for m in ACTION_RE.finditer(COMMENT_RE.sub(" ", el.text or ""))}
    return out


def version(data: bytes, where: str) -> tuple[int, ...]:
    root = parse(data, where)
    try:
        return tuple(int(text(root, p) or 0) for p in PARTS)
    except ValueError as exc:
        raise CannotCheck(f"{where}: the version isn't four numbers") from exc


def descriptor_of(root: Path, model_folder: PurePosixPath) -> PurePosixPath | None:
    """The Descriptor file of a model folder: the one whose <Name> is the folder's."""
    for path in sorted((root / model_folder.parent / "Descriptor").glob("*.xml")):
        model = fno_model.read_descriptor(path)
        if model and model.name == model_folder.name:
            return None if "microsoft" in model.publisher.lower() else model_folder.parent / "Descriptor" / path.name
    raise CannotCheck(f"no Descriptor names the model of {model_folder}")


def check(start: Path, base: str) -> int:
    root = Path((git(start, "rev-parse", "--show-toplevel") or b"").decode("utf-8", "surrogateescape").strip())
    since = (git(root, "merge-base", base, "HEAD") or b"").decode().strip()
    changed = set(names(git(root, "diff", "--name-only", "--no-renames", "-z", since, "--")))
    changed |= set(names(git(root, "ls-files", "--others", "--exclude-standard", "-z")))

    def before(path: PurePosixPath) -> bytes | None:
        return git(root, "cat-file", "blob", f"{since}:{path}", missing_ok=True)

    def now(path: PurePosixPath) -> bytes | None:
        try:
            return (root / path).read_bytes()
        except FileNotFoundError:
            return None

    models: dict[PurePosixPath, list[str]] = {}
    for name in sorted(changed):
        path = PurePosixPath(name)
        if path.suffix.lower() != ".xml" or path.parent.name not in ("AxDataEntityView", "AxService"):
            continue
        old, new = published(before(path), f"{path} at {since[:9]}"), published(now(path), str(path))
        found = [f"{x} added" for x in sorted(new - old)] + [f"{x} removed" for x in sorted(old - new)]
        if found:
            models.setdefault(path.parent.parent, []).extend(found)

    failed = False
    for folder, found in models.items():
        descriptor = descriptor_of(root, folder)
        if not descriptor:
            continue
        old_data = before(descriptor)
        new = version(now(descriptor), str(descriptor))
        shown = ".".join(map(str, new))
        if old_data is None:
            print(f"{folder.name}: a new model, {shown}")
            continue
        old = version(old_data, f"{descriptor} at {since[:9]}")
        was = ".".join(map(str, old))
        if new > old:
            print(f"{folder.name}: raised from {was} to {shown}")
            continue
        failed = True
        print(f"{folder.name}: what it publishes changed, but its version is "
              + (f"still {shown}" if new == old else f"{shown}, lower than {was}") + f". Raise it in {descriptor}:")
        print("\n".join(f"  {x}" for x in found[:20]) + (f"\n  and {len(found) - 20} more" if len(found) > 20 else ""))
    if not models:
        print("Nothing published was added or removed.")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    ap.add_argument("--base", required=True, help="the commit or branch to compare with, such as origin/main")
    ap.add_argument("--repo", type=Path, default=Path.cwd(), help="a folder in the repository (default: here)")
    args = ap.parse_args()
    try:
        return check(args.repo, args.base)
    except CannotCheck as exc:
        print(f"The model's version couldn't be checked: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
