#!/usr/bin/env python3
"""
Did the model's version go up with what it publishes? (dynamics-fno-xpp)

A client that turns a feature on by the model's version, and a deploy that decides on a database
sync by it, both go wrong without a word when a new entity, field, action or service operation
lands under the old number. This compares the working tree with a base commit, model by model:

    python scripts/xpp-model-version.py --base origin/main

Published here means: a public data entity (its set), its fields that aren't private and its OData
actions, and the operations of a service. Any of these added or removed needs a higher
<VersionMajor/Minor/Build/Revision> in the model's Descriptor: higher than at the merge base of
--base and HEAD, and higher than at --base itself, so that two branches can't take one number.
What counts as changed is measured from the merge base only, so work that landed on the base
later isn't this branch's. The second comparison is left out when the files this branch changed
already publish the same at --base, as after a squash merge. Fetch first: a stale --base hides a number that is already taken.

A model is the same one after its Descriptor file, its package folder or the model itself is
renamed (matched by name, then by the Descriptor's <Id>, then by the Descriptor's path), as long
as the old one is gone: a copy beside it is a new model. A model that was removed has no version left to raise: it is named, and isn't a failure.

Not seen: a change inside a field or an action (its type, its parameters, what it answers), field
and entity extensions, Microsoft's packages, and a version number the code repeats somewhere else.
A new model that took the name, the <Id> or the Descriptor path of one that was removed is taken
for that model renamed, so it's asked for a higher version.

Exit: 0 fine, 1 a version wasn't raised, 2 something couldn't be checked, an unexpected error
included. When one model fails and another can't be checked, it's 1 and both are named.
Standard library and git only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

ACTION_RE = re.compile(r"\bSysODataAction(?:Attribute)?\s*\(\s*([\"'])(.+?)\1", re.IGNORECASE)
# a comment (group 1), or a string literal, which can hold `//` or `/*` as text
COMMENT_RE = re.compile(r'''@"(?:[^"]|"")*"|@'(?:[^']|'')*'|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|(//[^\n]*|/\*.*?\*/)''', re.DOTALL)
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
    except (ET.ParseError, ValueError, LookupError) as exc:     # the last two: an encoding expat can't read
        raise CannotCheck(f"{where} can't be read as XML: {exc}") from exc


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
        return {f"service {name}: operation {text(op, 'Name')}" for op in under(root, "ServiceOperations")}
    if kind != "AxDataEntityView" or text(root, "IsPublic") != "Yes":
        return set()
    owner = text(root, "PublicCollectionName") or name
    out = {f"{owner}: the set of {name}"} | {
        f"{owner}: field {text(f, 'Name')}" for f in under(root, "Fields") if text(f, "AccessModifier") != "Private"}
    for el in root.iter():
        if el.tag.split("}")[-1] == "Source":
            code = COMMENT_RE.sub(lambda m: " " if m.group(1) else m.group(0), el.text or "")
            out |= {f"{owner}: action {m.group(2)}" for m in ACTION_RE.finditer(code)}
    return out


@dataclass
class Model:
    path: PurePosixPath             # its Descriptor file
    name: str
    id: str
    microsoft: bool
    version: tuple[int, ...]

    @property
    def folder(self) -> PurePosixPath:
        return self.path.parent.parent / self.name

    @property
    def shown(self) -> str:
        return ".".join(map(str, self.version))


def read_model(data: bytes, path: PurePosixPath, where: str) -> Model | None:
    root = parse(data, where)
    if root.tag.split("}")[-1] != "AxModelInfo":
        return None
    try:
        number = tuple(int(text(root, p) or 0) for p in PARTS)
    except ValueError as exc:
        raise CannotCheck(f"{where}: the version isn't four numbers") from exc
    return Model(path, text(root, "Name"), text(root, "Id"), "microsoft" in text(root, "Publisher").lower(), number)


class Snapshot:
    """The repository's files and models at a commit, or in the working tree (commit None)."""

    def __init__(self, root: Path, commit: str | None):
        self.root, self.commit = root, commit
        listed = (git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z") if commit is None
                  else git(root, "ls-tree", "-r", "--name-only", "-z", commit))
        self.models: list[Model] = []
        self.unreadable: list[tuple[PurePosixPath, str]] = []       # Descriptor file, why
        for path in sorted({PurePosixPath(n) for n in names(listed)}):
            if path.parent.name != "Descriptor" or path.suffix.lower() != ".xml":
                continue
            data = self.read(path)
            try:
                model = read_model(data, path, self.where(path)) if data is not None else None
            except CannotCheck as exc:
                self.unreadable.append((path, str(exc)))
                continue
            if model:
                self.models.append(model)

    def where(self, path: PurePosixPath) -> str:
        return f"{path} at {self.commit[:9]}" if self.commit else str(path)

    def read(self, path: PurePosixPath) -> bytes | None:
        if self.commit:
            return git(self.root, "cat-file", "blob", f"{self.commit}:{path}", missing_ok=True)
        try:
            return (self.root / path).read_bytes()
        except FileNotFoundError:
            return None

    def at(self, folder: PurePosixPath) -> Model | None:
        """The model of a folder. An unreadable Descriptor beside it may be its own: that's no answer."""
        found = next((m for m in self.models if m.folder == folder), None)
        if not found:
            for path, why in self.unreadable:
                if path.parent.parent == folder.parent:
                    raise CannotCheck(why)
        return found

    def same_model(self, model: Model, other: "Snapshot") -> Model | None:
        """This snapshot's counterpart of a model of the other one, renamed or not."""
        here = self.at(model.folder)
        if here:
            return here
        # moved or renamed: the old one must be gone on the other side, or this is a copy
        still = {m.folder for m in other.models}
        gone = [m for m in self.models if m.folder not in still]
        return (next((m for m in gone if m.name == model.name), None)
                or next((m for m in gone if model.id and m.id == model.id), None)
                or next((m for m in gone if m.path == model.path), None))


def check_model(model: Model, before: Model | None, tip: Model | None, base: str, found: list[str]) -> bool:
    """Says how the model's version compares; False when it must be raised."""
    if not before and not tip:
        print(f"{model.name}: a new model, {model.shown}")
        return True
    problem = ""
    if before and model.version <= before.version:
        problem = f"still {model.shown}" if model.version == before.version else f"{model.shown}, lower than {before.shown}"
    elif tip and model.version <= tip.version:
        problem = f"{model.shown}, and {base} is already at {tip.shown}"
    if not problem:
        print(f"{model.name}: raised from {(before or tip).shown} to {model.shown}")
        return True
    print(f"{model.name}: what it publishes changed, but its version is {problem}. Raise it in {model.path}:")
    print("\n".join(f"  {x}" for x in found[:20]) + (f"\n  and {len(found) - 20} more" if len(found) > 20 else ""))
    return False


def check(start: Path, base: str) -> int:
    root = Path((git(start, "rev-parse", "--show-toplevel") or b"").decode("utf-8", "surrogateescape").strip())
    since = (git(root, "merge-base", base, "HEAD") or b"").decode().strip()
    tip_commit = (git(root, "rev-parse", "--verify", f"{base}^{{commit}}") or b"").decode().strip()
    changed = set(names(git(root, "diff", "--name-only", "--no-renames", "-z", since, "--")))
    changed |= set(names(git(root, "ls-files", "--others", "--exclude-standard", "-z")))
    now, then = Snapshot(root, None), Snapshot(root, since)
    tip = then if tip_commit == since else Snapshot(root, tip_commit)

    old: dict[PurePosixPath, set[str]] = defaultdict(set)       # model folder -> what it published
    new: dict[PurePosixPath, set[str]] = defaultdict(set)
    touched: dict[PurePosixPath, list[PurePosixPath]] = defaultdict(list)       # model folder -> the files changed
    failed, unchecked = False, {}                               # model folder -> why it couldn't be checked
    for name in sorted(changed):
        path = PurePosixPath(name)
        if path.suffix.lower() != ".xml" or path.parent.name not in ("AxDataEntityView", "AxService"):
            continue
        folder = path.parent.parent
        touched[folder].append(path)
        try:
            old[folder] |= published(then.read(path), then.where(path))
            new[folder] |= published(now.read(path), str(path))
        except CannotCheck as exc:
            unchecked.setdefault(folder, str(exc))

    counterpart: dict[PurePosixPath, Model | None] = {}         # current model folder -> the model it was
    unsure: dict[PurePosixPath, str] = {}                       # why that isn't known: matters if something changed
    for model in now.models:
        try:
            was = counterpart[model.folder] = then.same_model(model, now)
        except CannotCheck as exc:
            unsure[model.folder] = str(exc)
            continue
        if was and was.folder != model.folder:                  # renamed: its old files are its own
            old[model.folder] |= old.pop(was.folder, set())
            new.pop(was.folder, None)
            touched[model.folder] += touched.pop(was.folder, [])
            if was.folder in unchecked:
                unchecked.setdefault(model.folder, unchecked.pop(was.folder))

    said = False
    for folder in sorted(old.keys() | new.keys()):
        if folder in unchecked:
            continue
        found = [f"{x} added" for x in sorted(new[folder] - old[folder])] + [f"{x} removed" for x in sorted(old[folder] - new[folder])]
        if not found:
            continue
        try:
            model = now.at(folder)
            if model and not model.microsoft:
                if folder in unsure:
                    raise CannotCheck(unsure[folder])
                taken = tip.same_model(model, now)
                if taken and model.version <= taken.version and tip is not then:
                    there = set().union(*(published(tip.read(p), tip.where(p)) for p in touched[folder]))
                    if there == new[folder]:
                        taken = None                            # it landed there already
                failed |= not check_model(model, counterpart[folder], taken, base, found)
                said = True
            elif not model:
                was = then.at(folder)
                if not was or new[folder]:
                    raise CannotCheck(f"no Descriptor names the model of {folder}")
                if not was.microsoft:
                    print(f"{was.name}: the model was removed, so there is no version to raise")
                    said = True
        except CannotCheck as exc:
            unchecked[folder] = str(exc)
    for folder, why in sorted(unchecked.items()):
        print(f"{folder.name}: the version couldn't be checked: {why}", file=sys.stderr)
    if not said and not unchecked:
        print("Nothing published was added or removed.")
    return 1 if failed else 2 if unchecked else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    ap.add_argument("--base", required=True, help="the commit or branch to compare with, such as origin/main")
    ap.add_argument("--repo", type=Path, default=Path.cwd(), help="a folder in the repository (default: here)")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")           # a name the console can't show isn't a failure
    try:
        return check(args.repo, args.base)
    except CannotCheck as exc:
        why = str(exc)
    except Exception as exc:                                    # Python's own exit code would be 1, "not raised"
        why = f"unexpected {type(exc).__name__}: {exc}"
    print(f"The model's version couldn't be checked: {why}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
