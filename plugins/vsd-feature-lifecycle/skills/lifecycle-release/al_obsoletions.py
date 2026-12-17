#!/usr/bin/env python3
"""List the AL objects and members marked obsolete since the previous release.

  al_obsoletions.py --version VERSION [--since REF] [--until REF] [--repo DIR]

Run it in tag-bc. It reads the AL app (the folder with `app.json`: `App/`, or the
repository root on branches older than the test app split) at two git refs,
`--since` and `--until`, and prints a Markdown section for the release notes:
every object and member whose obsolete state changed between them.

- What counts: an object (`ObsoleteState` in its own properties), a field, key,
  enum value, page control or action, or any other member with an
  `ObsoleteState`, and a procedure with an `[Obsolete(...)]` attribute.
- A change is a member that becomes Pending or Removed (from nothing, or Pending
  to Removed), and a member that was obsolete at `--since` and is gone at
  `--until` (deleted).
- `#if` blocks are resolved with the `preprocessorSymbols` in each ref's
  `app.json`, as the compiler does, so a member removed behind `#if not CLEAN26`
  once CLEAN26 is defined counts as deleted.

`--since` defaults to the newest tag shaped like the version (`14.2.0.0`) that
is lower than `--version`. `--until` defaults to HEAD. Nothing changed prints
nothing and says so on stderr.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass

STATES = ("Pending", "Removed")
OBJECT_TYPES = (
    "tableextension", "table", "pageextension", "pagecustomization", "page",
    "codeunit", "reportextension", "report", "query", "xmlport",
    "enumextension", "enum", "interface", "permissionsetextension",
    "permissionset", "profile", "controladdin", "entitlement",
)
MEMBER_KINDS = (
    "field", "key", "fieldgroup", "value", "action", "actionref", "separator",
    "part", "systempart", "usercontrol", "group", "repeater", "cuegroup",
    "grid", "fixed", "column", "dataitem", "label", "fieldattribute",
    "fieldelement", "tableelement", "textattribute", "textelement",
    "rendering", "layout", "requestpage", "view", "filter", "customaction",
    "fileuploadaction", "area",
)
TYPE_TITLES = {
    "tableextension": "Table extension", "pageextension": "Page extension",
    "pagecustomization": "Page customization", "reportextension": "Report extension",
    "xmlport": "XMLport", "enumextension": "Enum extension",
    "permissionsetextension": "Permission set extension",
    "permissionset": "Permission set", "controladdin": "Control add-in",
}
VERSION_TAG = re.compile(r"^\d+(\.\d+){3}$")
STRING = r"'(?:[^']|'')*'"
IDENT = r'"[^"]*"|[A-Za-z_][A-Za-z0-9_]*'


@dataclass
class Member:
    object_type: str
    object_id: str
    object_name: str
    kind: str
    key: str
    label: str
    state: str
    reason: str
    tag: str
    public: bool = True

    @property
    def ident(self) -> tuple[str, str, str, str]:
        return (self.object_type, self.object_id or self.object_name.lower(), self.kind, self.key)


# git


def git(repo: str, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


def read_blobs(repo: str, ref: str, paths: list[str]) -> dict[str, str]:
    """Each path's text at ref, with one `git cat-file --batch`."""
    if not paths:
        return {}
    request = "".join(f"{ref}:{p}\n" for p in paths).encode("utf-8")
    out = subprocess.run(
        ["git", "cat-file", "--batch"], cwd=repo, input=request,
        check=True, capture_output=True,
    ).stdout
    texts, pos = {}, 0
    for path in paths:
        end = out.index(b"\n", pos)
        header = out[pos:end].decode("utf-8", "replace").split()
        pos = end + 1
        if len(header) < 3 or header[1] == "missing":
            continue
        size = int(header[2])
        texts[path] = out[pos:pos + size].decode("utf-8-sig", "replace")
        pos += size + 1
    return texts


def app_files(repo: str, ref: str) -> tuple[list[str], list[str]]:
    """The main app's .al files at ref and its preprocessor symbols."""
    files = [f for f in git(repo, "ls-tree", "-r", "-z", "--name-only", ref).split("\0") if f]
    if "App/app.json" in files:
        root = "App/"
    elif "app.json" in files:
        root = ""
    else:
        raise SystemExit(f"no app.json in App/ or the repository root at {ref}")
    manifest = json.loads(read_blobs(repo, ref, [f"{root}app.json"])[f"{root}app.json"])
    symbols = list(manifest.get("preprocessorSymbols", []))
    al = [
        f for f in files
        if f.lower().endswith(".al") and f.startswith(root)
        and not (root == "" and f.split("/")[0] in ("Test", "Tests"))
    ]
    return al, symbols


def previous_tag(repo: str, version: str) -> str:
    def key(tag: str) -> tuple[int, ...]:
        return tuple(int(p) for p in tag.split("."))

    if not VERSION_TAG.match(version):
        raise SystemExit(f"version {version!r} isn't shaped like 14.3.0.0: pass --since")
    lower = [t for t in git(repo, "tag", "--list").split() if VERSION_TAG.match(t) and key(t) < key(version)]
    if not lower:
        raise SystemExit(f"no release tag lower than {version}: pass --since")
    return max(lower, key=key)


# AL source


def preprocess(text: str, symbols: list[str]) -> str:
    """Keep the lines the compiler sees with these symbols defined."""
    defined = set(symbols)

    def holds(expr: str) -> bool:
        tokens = re.findall(r"\(|\)|[A-Za-z_][A-Za-z0-9_]*", expr)
        py = []
        for t in tokens:
            low = t.lower()
            if t in "()" or low in ("not", "and", "or"):
                py.append(low)
            else:
                py.append(str(t in defined))
        return bool(eval(" ".join(py) or "False", {"__builtins__": {}}))

    out, stack = [], []  # stack: [parent active, a branch was taken, this branch active]
    active = True
    for line in text.splitlines():
        m = re.match(r"\s*#\s*(if|elif|else|endif)\b(.*)", line, re.I)
        if not m:
            out.append(line if active and not re.match(r"\s*#\s*(pragma|region|endregion)\b", line, re.I) else "")
            continue
        word, rest = m.group(1).lower(), m.group(2)
        if word == "if":
            took = active and holds(rest)
            stack.append([active, took])
            active = took
        elif word == "elif" and stack:
            parent, taken = stack[-1]
            active = parent and not taken and holds(rest)
            stack[-1][1] = taken or active
        elif word == "else" and stack:
            parent, taken = stack[-1]
            active = parent and not taken
            stack[-1][1] = True
        elif word == "endif" and stack:
            active = stack.pop()[0]
        out.append("")
    return "\n".join(out)


def strip_comments(text: str) -> str:
    """Blank out // and /* */ comments, leaving strings and quoted names alone."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "'":
            j = i + 1
            while j < n:
                if text[j] == "'":
                    if j + 1 < n and text[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == '"':
            j = text.find('"', i + 1)
            j = n - 1 if j < 0 else j
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    return value


def split_args(args: str) -> list[str]:
    parts, depth, cur, quote = [], 0, [], ""
    for c in args:
        if quote:
            cur.append(c)
            if c == quote:
                quote = ""
        elif c in "'\"":
            quote = c
            cur.append(c)
        elif c in "([":
            depth += 1
            cur.append(c)
        elif c in ")]":
            depth -= 1
            cur.append(c)
        elif c in ";," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
    if "".join(cur).strip():
        parts.append("".join(cur).strip())
    return parts


OBJECT_RE = re.compile(
    rf"^\s*({'|'.join(OBJECT_TYPES)})\s+(?:(\d+)\s+)?({IDENT})", re.I
)
MEMBER_RE = re.compile(rf"^\s*({'|'.join(MEMBER_KINDS)})\s*\((.*)\)\s*$", re.I | re.S)
PROPERTY_RE = re.compile(rf"^\s*(ObsoleteState|ObsoleteReason|ObsoleteTag)\s*=\s*({STRING}|\w+)\s*$", re.I | re.S)
ATTRS = rf"(?:\[(?:{STRING}|[^'\]])*\]\s*)*"
PROCEDURE_RE = re.compile(
    rf"({ATTRS})(?:(local|internal|protected)\s+)?procedure\s+({IDENT})\s*\(((?:{STRING}|\"[^\"]*\"|[^'\")])*)\)",
    re.I,
)
OBSOLETE_ATTR_RE = re.compile(rf"\[\s*Obsolete\s*\(((?:{STRING}|[^'\])])*)\)\s*\]", re.I)


def _member_key(kind: str, args: list[str]) -> tuple[str, str]:
    first = args[0] if args else ""
    if kind in ("field", "value") and len(args) > 1 and re.fullmatch(r"\d+", first):
        return first, f"{kind} {first} {args[1]}"
    return unquote(first).lower(), f"{kind} {first}"


def _param_types(params: str) -> str:
    types = []
    for p in split_args(params):
        _, _, typ = p.partition(":")
        types.append(re.sub(r"\s+", " ", typ.strip()).lower())
    return ",".join(types)


def _skip_string(text: str, i: int) -> int:
    """The index after the string or quoted name that starts at i."""
    if text[i] == '"':
        j = text.find('"', i + 1)
        return len(text) if j < 0 else j + 1
    j = i + 1
    while j < len(text):
        if text[j] == "'":
            if text.startswith("''", j):
                j += 2
                continue
            return j + 1
        j += 1
    return j


def _objects(text: str):
    """Each top-level object: (type, id, name, body)."""
    i, start, n = 0, 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"":
            i = _skip_string(text, i)
            continue
        if c == "{":
            m = OBJECT_RE.match(text[start:i].split(";")[-1].split("}")[-1])
            depth, j = 1, i + 1
            while j < n and depth:
                if text[j] in "'\"":
                    j = _skip_string(text, j)
                    continue
                depth += {"{": 1, "}": -1}.get(text[j], 0)
                j += 1
            if m:
                yield m.group(1).lower(), m.group(2) or "", unquote(m.group(3)), text[i + 1:j - 1]
            i = start = j
            continue
        i += 1


def parse(text: str, symbols: list[str]) -> list[Member]:
    """Every object and member in one file, with its obsolete state ("" when none).

    Members are blocks such as `field(...) { }` at any depth, and procedures."""
    text = strip_comments(preprocess(text, symbols))
    members: list[Member] = []
    for otype, oid, oname, body in _objects(text):
        def add(kind, key, label, props, public=True):
            state = props.get("obsoletestate", "").capitalize()
            members.append(Member(
                otype, oid, oname, kind, key, label,
                state if state in STATES else "",
                props.get("obsoletereason", ""), props.get("obsoletetag", ""), public,
            ))

        stack = [{"kind": "object", "key": "", "label": ""}]
        start, i, n, parens = 0, 0, len(body), 0
        while i <= n:
            c = body[i] if i < n else "}"
            if c in "'\"" and i < n:
                i = _skip_string(body, i)
                continue
            if c in "([":
                parens += 1
            elif c in ")]":
                parens = max(parens - 1, 0)
            elif c == ";" and parens:
                pass
            elif c in ";}":
                pm = PROPERTY_RE.match(body[start:i])
                if pm and stack[-1]["kind"]:
                    stack[-1][pm.group(1).lower()] = unquote(pm.group(2))
                if c == "}":
                    node = stack.pop()
                    if node["kind"]:
                        add(node["kind"], node["key"], node["label"], node)
                start = i + 1
            elif c == "{":
                parens = 0
                node = {"kind": None}
                mm = MEMBER_RE.match(body[start:i])
                if mm:
                    kind = mm.group(1).lower()
                    key, label = _member_key(kind, split_args(mm.group(2)))
                    node = {"kind": kind, "key": key, "label": label}
                stack.append(node)
                start = i + 1
            i += 1
        for pm in PROCEDURE_RE.finditer(body):
            attrs, access, name, params = pm.group(1), (pm.group(2) or "").lower(), unquote(pm.group(3)), pm.group(4)
            params = re.sub(r"\s+", " ", params.strip())
            om = OBSOLETE_ATTR_RE.search(attrs)
            props = {}
            if om:
                args = split_args(om.group(1))
                props = {
                    "obsoletestate": "pending",
                    "obsoletereason": unquote(args[0]) if args else "",
                    "obsoletetag": unquote(args[1]) if len(args) > 1 else "",
                }
            add("procedure", f"{name.lower()}({_param_types(params)})", f"procedure {name}({params})",
                props, public=access not in ("local", "internal"))
    return members


def scan(repo: str, ref: str) -> dict[tuple, Member]:
    paths, symbols = app_files(repo, ref)
    found: dict[tuple, Member] = {}
    for text in read_blobs(repo, ref, paths).values():
        for member in parse(text, symbols):
            found.setdefault(member.ident, member)
    return found


# output

# Members whose deletion counts as removed: what other apps can reference.
TRACKED_DELETIONS = ("object", "field", "key", "value", "procedure")
REPLACEMENT_RE = re.compile(
    r'\b(?:replaced\s+(?:by|with)|superseded\s+by|use|using|moved\s+to|switched\s+to|see)\s+((?:"[^"]*"|[^.;"])+?)(?:\s+(?:instead|now))?\s*(?:[.;]|$)',
    re.I,
)


def replacement(reason: str) -> str:
    """What replaces a member, as its obsolete reason says, or "" when it doesn't."""
    m = REPLACEMENT_RE.search(reason or "")
    return m.group(1).strip() if m else ""


def object_title(m: Member) -> str:
    title = TYPE_TITLES.get(m.object_type, m.object_type.capitalize())
    number = f" {m.object_id}" if m.object_id else ""
    return f'{title}{number} "{m.object_name}"'


def _deletion_tracked(m: Member) -> bool:
    if m.kind == "procedure":
        return m.public
    if m.kind == "field":
        return m.key.isdigit()  # a table field, not a page control
    return m.kind in TRACKED_DELETIONS


def _order(m: Member) -> tuple:
    rank = {"object": 0, "field": 1, "key": 2, "value": 3, "procedure": 9}
    return (m.object_type, int(m.object_id or 0), m.object_name.lower(),
            rank.get(m.kind, 5), int(m.key) if m.key.isdigit() else 0, m.key)


def compare(before: dict[tuple, Member], after: dict[tuple, Member]):
    """(obsoleted, removed): members that became Pending, and members that became
    Removed or were deleted, each as (member, its state at --since, deleted)."""
    obsoleted, removed = [], []
    for ident, m in after.items():
        old = before.get(ident)
        old_state = old.state if old else ""
        if m.state == "Pending" and old_state != "Pending":
            obsoleted.append((m, old_state, False))
        elif m.state == "Removed" and old_state != "Removed":
            removed.append((m, old_state, False))
    for ident, m in before.items():
        if ident not in after and _deletion_tracked(m):
            removed.append((m, m.state, True))
    # A whole object marked obsolete or deleted stands for its members.
    gone = {(m.object_type, m.object_id or m.object_name.lower()) for m, *_ in obsoleted + removed if m.kind == "object"}

    def keep(m: Member) -> bool:
        return m.kind == "object" or (m.object_type, m.object_id or m.object_name.lower()) not in gone

    obsoleted = sorted((c for c in obsoleted if keep(c[0])), key=lambda c: _order(c[0]))
    removed = sorted((c for c in removed if keep(c[0])), key=lambda c: _order(c[0]))
    return obsoleted, removed


def _what(m: Member) -> str:
    return object_title(m) if m.kind == "object" else f"{object_title(m)}, {m.label}"


def _reason(m: Member) -> str:
    parts = []
    if m.reason:
        parts.append(f"Reason: {m.reason.rstrip('.')}.")
    if m.tag:
        parts.append(f"Tag {m.tag}.")
    return (" " + " ".join(parts)) if parts else ""


def render(obsoleted, removed, since: str) -> str:
    blocks = []
    if obsoleted:
        lines = [
            f"### Obsolete since {since}",
            "",
            "For consultants and partners. These still work and will be removed in a later version: "
            "move extensions, integrations and configuration packages to what replaces them.",
            "",
        ]
        for m, *_ in obsoleted:
            found = replacement(m.reason)
            use = f"Replaced by: {found}." if found else "**No replacement found.** ⚠"
            lines.append(f"- {_what(m)}. {use}{_reason(m)}")
        blocks.append("\n".join(lines))
    if removed:
        lines = [
            f"### Removed since {since}",
            "",
            "For consultants and partners. These can no longer be used.",
            "",
        ]
        for m, old, deleted in removed:
            if deleted:
                how = f"deleted (was {old})" if old else "deleted"
            else:
                how = "Removed (was Pending)" if old == "Pending" else "Removed"
            lines.append(f"- {_what(m)}: {how}.{_reason(m)}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="AL members made obsolete or removed since the previous release")
    parser.add_argument("--version", required=True, help="the version being released, such as 14.3.0.0")
    parser.add_argument("--since", help="the previous release's ref (default: the newest lower version tag)")
    parser.add_argument("--until", default="HEAD", help="the ref being released (default: HEAD)")
    parser.add_argument("--repo", default=".", help="the tag-bc checkout (default: the current folder)")
    args = parser.parse_args(argv)
    since = args.since or previous_tag(args.repo, args.version)
    obsoleted, removed = compare(scan(args.repo, since), scan(args.repo, args.until))
    if not obsoleted and not removed:
        print(f"Nothing was made obsolete or removed since {since}.", file=sys.stderr)
        return 0
    print("\n" + render(obsoleted, removed, since), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
