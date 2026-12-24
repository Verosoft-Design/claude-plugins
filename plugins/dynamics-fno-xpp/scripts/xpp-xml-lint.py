#!/usr/bin/env python3
"""
X++ metadata XML linter (dynamics-fno-xpp).

Hook mode (no arguments): reads a Claude Code PostToolUse payload on stdin. When the edited
file is AOT XML (<model>/Ax*/<Name>.xml), a Descriptor/*.xml or a .rnrproj, it lints the file
and returns findings to the agent as additional context, so they get fixed in the same turn.
It never blocks, and says nothing when the file is clean or not F&O metadata.

CLI mode: xpp-xml-lint.py <file> [...] prints findings and exits 1 if there are any.

The checks come from the error tables of the TAG Cursor rules (January 2026) and from a survey
of 143,603 standard XML files on F&O 10.0.46 (scripts/xpp_xml_facts.json). They catch what
breaks a build or the metadata reader before you ever reach Visual Studio:

  XPP000 warning  repository settings (.fno-xpp.json) can't be read or have a wrong value; the
                  defaults apply until it's fixed
  XPP001 error    XML is not well-formed
  XPP002 error    `<![CDATA` not followed by `[` ("Metadata element is not readable")
  XPP003 error    root element does not match the Ax* folder
  XPP004 error    <Name> differs from the file name
  XPP005 error    namespace the deserializer rejects (AxEdt: V6 namespace or no i:type;
                  AxForm/AxFormExtension: not the V6 namespace)
  XPP006 error    true/false on a Yes/No property or the reverse ("cannot be converted to Boolean")
  XPP007 error    form control i:type that no standard form uses (AxFormIntControl)
  XPP008 error    CommandButton command that doesn't exist (SaveAndClose, SystemDefinedCloseButton)
  XPP009 warning  form Pattern/PatternVersion that no standard 10.0.46 form uses
  XPP010 error    enum value written as <EnumValue>, or several values without <Value> (duplicate 0)
  XPP011 error    DeleteAction without <Table>; PrimaryIndex on an index that allows duplicates
  XPP012 warning  object not registered in the package's .rnrproj
  XPP013 warning  object or added field without the model prefix; extension not named <Base>.<Suffix>
  XPP014 error    [ExtensionOf] class whose name does not end in _Extension
  XPP015 error    file in a Microsoft package (never edit outside your own model)
  XPP016 warning  Chain of Command wrapper (calls `next`) with a default parameter value
  XPP017 error    X++ reserved word used as a variable or parameter name (count, index, next, order, ...)
  XPP018 warning  select statement with `order by` after `where`
  XPP019 error    refers to an object whose name starts with a denied prefix, ignoring case, or a
                  Descriptor that references a denied module. Off until the project sets
                  denyMicrosoftMaintenance (Microsoft's Asset Management: EntAsset*) or
                  denyPrefixes in .fno-xpp.json. Comments and plain X++ string literals don't
                  count; label IDs and names passed to tableName2Id, className2Id or new
                  MenuFunction do
  XPP020 error    public data entity whose PublicEntityName or PublicCollectionName isn't in the
                  API contract (with the project's contractPrefix, if it sets one), or isn't the
                  pair the contract gives (only when a contract is configured; see fno_config.py);
                  a warning when the contract can't be read
  XPP021 warning  OData action ([SysODataAction] or [SysODataActionAttribute]) that isn't an action
                  of this entity in the API contract
  XPP022 error    property with a value after one it must come before: files that F&O
                  writes always have them in one order, and one that comes too late can be dropped
                  without an error (seen on 10.0.46). Only for the
                  115 element types whose order is in xpp_xml_facts.json, and not inside <SourceCode>.
                  A late element that is empty loses nothing, so it isn't reported
  XPP023 error    form method anywhere but in the four places below <SourceCode> where standard forms
                  keep them: the platform doesn't read it, so it never runs
  XPP024 warning  `select pessimisticLock` on a cached table without disableCache(true) on that buffer
                  first: the cache may answer it, and then it takes no lock. Known of a select on a
                  unique key; for any other the text says it's a precaution. A table that isn't on this
                  disk gets the warning too. Silent when the buffer's type isn't declared in the same
                  method, class or form. Not seen: locks taken through selectForUpdate,
                  concurrencyModel, Query or SysDa, and a disableCache in a branch that doesn't run
  XPP025 warning  Inserted or Updated data event handler on a table the project keeps set-based
                  (setBasedTables in .fno-xpp.json; off until it lists one)

FNO_XPP_LINT=0 disables the hook. FNO_XPP_PREFIX overrides the inferred object prefix.
FNO_XPP_DENY_MICROSOFT_MAINTENANCE, FNO_XPP_DENY_PREFIXES and FNO_XPP_CONTRACT override
.fno-xpp.json (see scripts/fno_config.py).
"""

from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import xml.parsers.expat
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fno_config  # noqa: E402
import fno_model  # noqa: E402

FACTS = json.loads((Path(__file__).resolve().parent / "xpp_xml_facts.json").read_text(encoding="utf-8"))
TF_PROPS = set(FACTS["lowercaseBooleanProperties"])
YN_PROPS = set(FACTS["yesNoProperties"])
CONTROL_TYPES = set(FACTS["formControlTypes"])
PATTERNS = {k: set(v) for k, v in FACTS["formPatterns"].items()}
BAD_COMMANDS = set(FACTS["knownInvalid"]["commands"])
BAD_PATTERNS = set(FACTS["knownInvalid"]["formPatterns"])

# element type -> its known neighbours, each pair (first, next) in the order the library reads them
PROPERTY_ORDER = {kind: {pair for run in runs for pair in zip(run.split(), run.split()[1:])}
                  for kind, runs in FACTS["propertyOrder"].items()}
# where standard forms keep their methods
FORM_METHOD_PLACES = {"SourceCode/" + place for place in (
    "Methods", "DataSources/DataSource/Methods", "DataSources/DataSource/Fields/Field/Methods", "DataControls/Control/Methods")}

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
V6 = "Microsoft.Dynamics.AX.Metadata.V6"
# Reserved words that can't be identifiers, from the compiler (see xpp_xml_facts.json), minus the
# ones that legitimately follow a field name in a select (`order by Name desc;`) or are literals.
NOT_IDENTIFIER_CHECKED = {
    "asc", "desc", "reverse", "like", "is", "as", "join", "from", "where", "outer", "exists", "notexists",
    "by", "in", "mod", "div", "firstfast", "forupdate", "nofetch", "crosscompany", "validtimestate",
    "repeatableread", "pessimisticlock", "optimisticlock", "forceliterals", "forceplaceholders",
    "forcenestedloop", "forceselectorder", "generateonly", "having", "true", "false", "null", "new",
    "extends", "implements", "unchecked", "using", "namespace",
}
XPP_KEYWORDS = sorted(
    w for w in FACTS.get("xppReservedWords", ["count", "index", "select", "next", "order", "group", "sum"])
    if w not in NOT_IDENTIFIER_CHECKED and not w.startswith("firstonly")
)

CDATA_RE = re.compile(r"<!\[CDATA\[.*?\]\]>", re.DOTALL)
XML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
# A string literal right after one of these names an object, so XPP019 reads it.
NAME_ARGUMENT_RE = re.compile(r"(?:\btableName2Id|\bclassName2Id|\bnew\s+MenuFunction)\s*\(\s*\Z", re.IGNORECASE)
# X++ lets an attribute drop its "Attribute" suffix: [SysODataAction("x", true)] is the same.
ODATA_ACTION_RE = re.compile(r"\bSysODataAction(?:Attribute)?\s*\(\s*([\"'])(.+?)\1", re.IGNORECASE)
BAD_CDATA_RE = re.compile(r"<!\[CDATA(?!\[)")
PROP_RE = re.compile(r"<([A-Za-z][A-Za-z0-9]*)(?:\s+xmlns=\"[^\"]*\")?>(true|false|True|False|Yes|No)</\1>")
CONTROL_RE = re.compile(r'i:type="(AxForm[A-Za-z0-9]*Control)"')
COMMAND_RE = re.compile(r"<Command(?:\s+xmlns=\"[^\"]*\")?>([^<]+)</Command>")
PATTERN_RE = re.compile(
    r"<Pattern(?:\s+xmlns=\"[^\"]*\")?>([^<]+)</Pattern>"
    r"(?:\s*<PatternVersion(?:\s+xmlns=\"[^\"]*\")?>([^<]+)</PatternVersion>)?"
)
KEYWORD_VAR_RE = re.compile(
    r"\b(?:int|int64|real|str|boolean|date|utcdatetime|container|anytype|var|guid|[A-Z][A-Za-z0-9_]*)\s+"
    r"((?i:" + "|".join(XPP_KEYWORDS) + r"))\s*[;=,)]"
)
LOCK_SELECT_RE = re.compile(r"\bselect\b([^;{]*)", re.IGNORECASE)
SELECT_CLAUSE_RE = re.compile(r"\b(?:where|order|group|index)\b", re.IGNORECASE)
SELECT_OPTIONS = {w for w in NOT_IDENTIFIER_CHECKED if w not in ("from", "new")} | {"firstonly", "firstonly1", "firstonly10", "firstonly100", "firstonly1000"}
# `Type a, b;` at the start of a statement, a parameter or a class member; never after other words
DECLARATION_RE = re.compile(r"(?:\A|(?<=[;{}(,\]:]))\s*(?:(?:private|protected|public|internal|static|readonly|const|final)\s+)*"
                            r"([A-Za-z_]\w*)\s+([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*(?=[;,)=])", re.IGNORECASE)
MACRO_LINE_RE = re.compile(r"^[ \t]*#\w+(?:\.\w+)?(?:[ \t]*\([^\n)]*\))?[ \t]*;?", re.MULTILINE)     # a statement of its own
NOT_A_TYPE_OR_NAME = {w.lower() for w in FACTS["xppReservedWords"]} | SELECT_OPTIONS | {"from", "delete", "this", "super", "var", "common"}
DATA_EVENT_RE = re.compile(r"\bDataEventHandler(?:Attribute)?\s*\(\s*tableStr\s*\(\s*(\w+)\s*\)\s*,\s*"
                           r"DataEventType\s*::\s*(Inserted|Updated)\b", re.IGNORECASE)
SELECT_RE = re.compile(r"\bselect\b(.*?)(?:;|\{)", re.DOTALL | re.IGNORECASE)
JOIN_SPLIT_RE = re.compile(r"\b(?:outer\s+|exists\s+|notexists\s+)?join\b", re.IGNORECASE)


def local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def namespace(tag: str) -> str:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") else ""


def child(el: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in el if local(c.tag) == name), None)


def descendants(el: ET.Element, name: str) -> list[ET.Element]:
    return [e for e in el.iter() if local(e.tag) == name]


def blank_cdata(raw: str) -> str:
    """Replace CDATA contents with spaces (newlines kept), so regexes see only metadata."""
    return CDATA_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), raw)


def blank_xpp_comments(src: str, strings: bool = False) -> str:
    """Blank // and /* */ comments in X++ source; keep line numbers. With `strings`, also blank
    the text of string literals, except label IDs ("@File:Id"), which name a label file, and
    names passed to tableName2Id, className2Id or new MenuFunction, which name objects."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        verbatim = c == "@" and src[i + 1 : i + 2] in ("\"", "'")
        if c in "\"'" or verbatim:
            # @"..." spans lines, a backslash in it is plain text (@"C:\temp\"), and a doubled
            # quote stays inside it. Other literals end at the line and take \ escapes.
            start = i
            if verbatim:
                i += 1
                c = src[i]
            j = i + 1
            while j < n:
                if verbatim:
                    if src[j] == c and src[j + 1 : j + 2] == c:
                        j += 2
                        continue
                    if src[j] == c:
                        break
                elif src[j] in (c, "\n"):
                    break
                j += 2 if src[j] == "\\" and not verbatim else 1
            prefix, literal = src[start:i], src[i : j + 1]
            keep = literal[1:2] == "@" or NAME_ARGUMENT_RE.search(src, max(0, start - 80), start)
            if strings and not keep:
                literal = c + re.sub(r"[^\n]", " ", literal[1:-1]) + literal[-1:]
            out.append(prefix + literal)
            i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j == -1 else j
            out.append(" " * (j - i))
            i = j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j == -1 else j + 2
            out.append(re.sub(r"[^\n]", " ", src[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def blank_comments(raw: str, strings: bool = False) -> str:
    """Blank XML comments and the X++ comments inside CDATA sections (and, with `strings`, the
    text of X++ string literals other than label IDs); keep line numbers."""
    raw = XML_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), raw)
    return CDATA_RE.sub(lambda m: "<![CDATA[" + blank_xpp_comments(m.group(0)[9:-3], strings) + "]]>", raw)


def line_at(raw: str, pos: int) -> int:
    return raw.count("\n", 0, pos) + 1


def line_of(raw: str, needle: str, default: int = 1) -> int:
    pos = raw.find(needle)
    return line_at(raw, pos) if pos >= 0 else default


def comes_before(kind: str, first: str, second: str) -> bool:
    """Whether the library reads `first` before `second` in an element of this type; False when unknown."""
    todo, seen = [first], set()
    while todo:
        name = todo.pop()
        for a, b in PROPERTY_ORDER.get(kind, ()):
            if a == name and b not in seen:
                if b == second:
                    return True
                seen.add(b)
                todo.append(b)
    return False


def locked_reads(body: str) -> list[tuple[str, str]]:
    """What a select reads under pessimisticLock, from the text between `select` and `;` or `{`:
    each buffer with its own where clause."""
    depth = 0
    for i, c in enumerate(body):            # `(select … t).Field` ends at its own parenthesis
        depth += {"(": 1, ")": -1}.get(c, 0)
        if depth < 0:
            body = body[:i]
            break
    out = []
    for segment in JOIN_SPLIT_RE.split(body):
        head = SELECT_CLAUSE_RE.split(segment, maxsplit=1)[0]
        if not re.search(r"\bpessimisticlock\b", head, re.IGNORECASE):
            continue
        after_from = re.split(r"\bfrom\b", head, flags=re.IGNORECASE)
        words = [w for w in re.findall(r"\w+", after_from[-1]) if w.lower() not in SELECT_OPTIONS]
        where = re.split(r"\bwhere\b", segment, maxsplit=1, flags=re.IGNORECASE)
        if words:
            out.append((words[-1], where[1] if len(where) > 1 else ""))
    return out


def names_after_value(src: str, start: int) -> list[str]:
    """`w` and `x` in `Type v = find(1, 2), w, x = y;`, from the `=` on. Parameters have their own types."""
    if src[start : start + 1] != "=":
        return []
    depth, parts = 0, [""]
    for c in src[start:]:
        depth += (c in "([") - (c in ")]")
        if depth < 0 or c in ";{}":
            break
        if c == "," and not depth:
            parts.append("")
        else:
            parts[-1] += c
    out = []
    for part in parts[1:]:
        m = re.fullmatch(r"\s*([A-Za-z_]\w*)\s*(?:=(?!=).*)?", part, re.DOTALL)
        if not m:
            break
        out.append(m.group(1))
    return out


def declared_types(src: str) -> dict[str, str]:
    """Variable name (lower case) -> type, from X++ declarations and parameters; the last one counts."""
    out: dict[str, str] = {}
    src = MACRO_LINE_RE.sub(";", src)
    for m in DECLARATION_RE.finditer(src):
        names = [n.lower() for n in re.split(r"\s*,\s*", m.group(2)) + names_after_value(src, m.end())]
        if NOT_A_TYPE_OR_NAME.isdisjoint([m.group(1).lower(), *names]):
            out.update(dict.fromkeys(names, m.group(1)))
    return out


def member_types(root: ET.Element) -> dict[str, str]:
    """The same for what every method of the object sees: class members, a form's too, and the
    buffers a form makes of its data sources."""
    out: dict[str, str] = {}
    for source in descendants(root, "AxFormDataSource"):
        name, table = (child(source, n) for n in ("Name", "Table"))
        if name is not None and table is not None and name.text and table.text:
            out[name.text.strip().lower()] = table.text.strip()
    declarations = descendants(root, "Declaration")
    for method in descendants(root, "Method"):
        name, source = child(method, "Name"), child(method, "Source")
        if name is not None and source is not None and (name.text or "").strip().lower() == "classdeclaration":
            declarations.append(source)
    for el in declarations:
        out |= declared_types(blank_xpp_comments(el.text or "", True))
    return out


def on_unique_key(where: str, buffer: str, keys: list[set[str]]) -> bool:
    """Whether a where clause sets every field of one of the table's unique keys with `==`."""
    if re.search(r"\|\||!\s*\(", where):
        return False
    field = rf"\b{re.escape(buffer)}\s*\.\s*(\w+)"
    fixed = {f.lower() for pair in re.findall(rf"{field}\s*==|==\s*{field}", where, re.IGNORECASE) for f in pair if f}
    return any(key <= fixed for key in [{"recid"}, *keys])


class Linter:
    def __init__(self, path: Path, project_dir: Path | None):
        self.path = path
        self.project_dir = project_dir
        self.findings: list[str] = []

    def add(self, line: int, code: str, severity: str, msg: str) -> None:
        self.findings.append(f"{self.path}:{line}: {code} {severity}: {msg}")

    def run(self) -> list[str]:
        try:
            raw = self.path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return []
        for m in BAD_CDATA_RE.finditer(raw):
            self.add(line_at(raw, m.start()), "XPP002", "error", "`<![CDATA` must be followed by `[`: write `<![CDATA[ ... ]]>`")
        try:
            root = ET.fromstring(raw.encode("utf-8"))
        except ET.ParseError as exc:
            line = getattr(exc, "position", (1, 0))[0]
            self.add(line, "XPP001", "error", f"XML is not well-formed: {exc}")
            return self.findings

        if self.path.parent.name == "Descriptor":
            self.check_references(raw)
            return self.findings
        located = fno_model.locate_object(self.path)
        if self.path.suffix.lower() == ".rnrproj" or self.path.parent.name == "AxLabelFile" or not located:
            return self.findings
        model_folder, ax_type, name = located
        meta = blank_cdata(raw)

        microsoft = self.check_outside_model(model_folder)
        settings = fno_config.load(self.path, self.project_dir)
        self.check_root(root, raw, ax_type, name)
        self.check_property_styles(meta)
        self.check_elements(raw, ax_type)
        if ax_type in ("AxForm", "AxFormExtension"):
            self.check_form(meta)
        if ax_type == "AxEnum":
            self.check_enum(root, raw)
        if ax_type == "AxTable":
            self.check_table(root, raw)
        if ax_type == "AxClass":
            self.check_class(root, raw, name)
        self.check_xpp_sources(root, raw)
        if not microsoft:
            self.check_registration(model_folder, ax_type, name)
            self.check_prefix(root, raw, model_folder, ax_type, name)
            for err in settings.errors:
                self.add(1, "XPP000", "warning", f"repository settings: {err}")
            self.check_denied(raw, settings)
            self.check_lock_reads(root, raw, model_folder)
            if ax_type == "AxClass":
                self.check_set_based_tables(raw, settings)
            if ax_type == "AxDataEntityView":
                self.check_contract(root, raw, settings)
        return self.findings

    # -- structure ---------------------------------------------------------------------------

    def check_root(self, root: ET.Element, raw: str, ax_type: str, name: str) -> None:
        root_name = local(root.tag)
        if root_name != ax_type:
            self.add(1, "XPP003", "error", f"root element <{root_name}> in folder {ax_type}: the file must be an <{ax_type}>")
            return
        name_el = child(root, "Name")
        # AOT names are case-insensitive: standard objects differ from their file name in case only.
        if name_el is None or (name_el.text or "").strip().lower() != name.lower():
            found = (name_el.text or "").strip() if name_el is not None else "(missing)"
            self.add(line_of(raw, "<Name>"), "XPP004", "error", f"<Name> is '{found}' but the file is {name}.xml; they must match")
        ns = namespace(root.tag)
        if ax_type == "AxEdt":
            if ns:
                self.add(1, "XPP005", "error", f"AxEdt must use xmlns=\"\" (not {ns}): 'Cannot be deserialized as AxEdt'")
            if XSI_TYPE not in root.attrib:
                self.add(1, "XPP005", "error", "AxEdt needs i:type on the root (AxEdtString, AxEdtInt64, AxEdtEnum, ...)")
        if ax_type in ("AxForm", "AxFormExtension") and ns != V6:
            self.add(1, "XPP005", "error", f"{ax_type} root needs xmlns=\"{V6}\" (inner elements use xmlns=\"\")")

    def check_property_styles(self, meta: str) -> None:
        for m in PROP_RE.finditer(meta):
            prop, value = m.group(1), m.group(2)
            if prop in TF_PROPS and value not in ("true", "false"):
                self.add(line_at(meta, m.start()), "XPP006", "error",
                         f"<{prop}> takes lowercase true/false, not {value} ('Content cannot be converted to Boolean')")
            elif prop in YN_PROPS and value not in ("Yes", "No"):
                self.add(line_at(meta, m.start()), "XPP006", "error", f"<{prop}> takes Yes/No, not {value}")

    def check_elements(self, raw: str, ax_type: str) -> None:
        """XPP022: a property after one it must come before. XPP023: a form method nobody reads."""
        parser = xml.parsers.expat.ParserCreate()
        stack: list[tuple[str, str, list[str]]] = []    # tag, element type, the properties so far
        method: list = []                               # [path, line, name] of the misplaced form method being read
        late: list = []                                 # [line, text] of a late element with nothing in it so far

        def report_late() -> None:
            if late:
                self.add(late[0], "XPP022", "error", late[1])
                late.clear()

        def start(tag: str, attrs: dict) -> None:
            report_late()                               # the element around this one: it isn't empty
            tag = tag.split(":")[-1]
            line = parser.CurrentLineNumber
            tags = [t for t, _, _ in stack]
            if ax_type == "AxForm" and tag == "Method" and tags[:1] == ["AxForm"]:    # not the compiler's XppMetadata
                path = "/".join(tags[1:])
                if path not in FORM_METHOD_PLACES:
                    method[:] = [path, line, ""]
            elif stack and "SourceCode" not in tags:
                kind, before = stack[-1][1], stack[-1][2]
                # a tag seen before is a list's next item, not a property
                after = next((b for b in before if comes_before(kind, tag, b)), None) if tag not in before else None
                if after:
                    late[:] = [line, f"<{tag}> comes after <{after}> in {kind}: F&O's own files always have it before, "
                                     f"and a property out of order can be dropped without an error. Move it before <{after}>"]
                before.append(tag)
            stack.append((tag, next((v for k, v in attrs.items() if k.endswith(":type")), tag), []))

        def text(data: str) -> None:
            if data.strip():
                report_late()
            if method and stack[-1][0] == "Name" and len(stack) > 1 and stack[-2][0] == "Method":
                method[2] += data

        def end(tag: str) -> None:
            stack.pop()
            late.clear()
            if method and tag.split(":")[-1] == "Method":
                self.add(method[1], "XPP023", "error",
                         f"method {method[2].strip()} is in {method[0]}, which F&O doesn't read: it is dropped without a "
                         "word and never runs. A form's methods go below <SourceCode>: its own in Methods, a data source's "
                         "in DataSources/DataSource/Methods, a field's in DataSources/DataSource/Fields/Field/Methods "
                         "(beside its <DataField>), a control's in DataControls/Control/Methods")
                method.clear()

        parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, end, text
        try:
            parser.Parse(raw.encode("utf-8"), True)
        except xml.parsers.expat.ExpatError:
            pass                                        # XPP001 has it

    def check_form(self, meta: str) -> None:
        for m in CONTROL_RE.finditer(meta):
            ctl = m.group(1)
            if ctl not in CONTROL_TYPES:
                hint = " (use AxFormIntegerControl)" if ctl == "AxFormIntControl" else ""
                self.add(line_at(meta, m.start()), "XPP007", "error", f"form control type {ctl} doesn't exist{hint}")
        for m in COMMAND_RE.finditer(meta):
            if m.group(1).strip() in BAD_COMMANDS:
                self.add(line_at(meta, m.start()), "XPP008", "error",
                         f"command {m.group(1)} doesn't exist; standard forms use CloseForm or Save, "
                         "or a Button with a clicked() method")
        for m in PATTERN_RE.finditer(meta):
            pattern, version = m.group(1).strip(), (m.group(2) or "").strip()
            line = line_at(meta, m.start())
            if pattern in BAD_PATTERNS or pattern not in PATTERNS:
                close = sorted(p for p in PATTERNS if p.lower().startswith(pattern.lower()[:6]))[:4]
                self.add(line, "XPP009", "error" if pattern in BAD_PATTERNS else "warning",
                         f"form pattern '{pattern}' is not used by any standard form"
                         + (f"; did you mean {', '.join(close)}?" if close else "")
                         + " Check it with the MCP's object_patterns, or drop Pattern/PatternVersion.")
            elif version and version not in PATTERNS[pattern]:
                self.add(line, "XPP009", "warning",
                         f"pattern {pattern} version '{version}' not seen in standard forms (they use "
                         f"{', '.join(sorted(PATTERNS[pattern]))})")

    def check_enum(self, root: ET.Element, raw: str) -> None:
        values = descendants(root, "AxEnumValue")
        if any(child(v, "EnumValue") is not None for v in values):
            self.add(line_of(raw, "<EnumValue>"), "XPP010", "error", "enum values use <Value>, not <EnumValue>")
        without = [v for v in values if child(v, "Value") is None]
        if len(without) > 1:
            names = ", ".join((child(v, "Name").text or "?") if child(v, "Name") is not None else "?" for v in without[:4])
            self.add(line_of(raw, "<EnumValues"), "XPP010", "error",
                     f"{len(without)} enum values have no <Value> ({names}); only the first may omit it "
                     "(it defaults to 0), otherwise 'Duplicate value 0'")

    def check_table(self, root: ET.Element, raw: str) -> None:
        for da in descendants(root, "AxTableDeleteAction"):
            if child(da, "Table") is None:
                nm = child(da, "Name")
                self.add(line_of(raw, "<AxTableDeleteAction"), "XPP011", "error",
                         f"DeleteAction '{(nm.text if nm is not None else '?')}' has no <Table>: 'Property cannot be empty'")
        primary = child(root, "PrimaryIndex")
        if primary is not None and (primary.text or "").strip():
            for idx in descendants(root, "AxTableIndex"):
                nm = child(idx, "Name")
                dup = child(idx, "AllowDuplicates")
                if nm is not None and (nm.text or "").strip() == primary.text.strip() and dup is not None and (dup.text or "").strip() == "Yes":
                    self.add(line_of(raw, "<PrimaryIndex>"), "XPP011", "error",
                             f"PrimaryIndex '{primary.text.strip()}' allows duplicates; make it unique (AlternateKey) "
                             "or use it as ClusteredIndex only")

    def check_class(self, root: ET.Element, raw: str, name: str) -> None:
        decl = descendants(root, "Declaration")
        text = blank_xpp_comments(decl[0].text or "") if decl else ""
        if re.search(r"\[\s*ExtensionOf\s*\(", text) and not name.endswith("_Extension"):
            self.add(line_of(raw, "ExtensionOf"), "XPP014", "error",
                     f"class {name} has [ExtensionOf] but its name doesn't end in _Extension "
                     "('Invalid extension class name')")
        if re.search(r"\[\s*ExtensionOf\s*\(", text):
            for method in descendants(root, "Method"):
                src = child(method, "Source")
                nm = child(method, "Name")
                body = blank_xpp_comments(src.text or "") if src is not None else ""
                mname = (nm.text or "").strip() if nm is not None else ""
                # Only wrappers (methods that call `next <name>(`) must drop defaults; a new method
                # added by the extension class may declare them.
                is_wrapper = bool(mname) and re.search(r"\bnext\s+" + re.escape(mname) + r"\s*\(", body)
                signature = body.split("{", 1)[0]
                if is_wrapper and re.search(r"\([^)]*=", signature):
                    self.add(line_of(raw, f"<Name>{mname}</Name>"), "XPP016", "warning",
                             f"wrapper {mname}() has a default parameter value; Chain of Command wrappers "
                             "repeat the parameters without defaults")

    def check_xpp_sources(self, root: ET.Element, raw: str) -> None:
        for el in root.iter():
            if local(el.tag) not in ("Source", "Declaration") or not el.text:
                continue
            src = blank_xpp_comments(el.text, strings=True)
            start = raw.find(el.text[:60]) if el.text.strip() else -1
            base = line_at(raw, start) if start >= 0 else 1
            for m in KEYWORD_VAR_RE.finditer(src):
                self.add(base + src.count("\n", 0, m.start()), "XPP017", "error",
                         f"'{m.group(1)}' is an X++ reserved word and can't name a variable or parameter; "
                         "rename it (e.g. recordCount, idx, nextValue)")
            for m in SELECT_RE.finditer(src):
                for segment in JOIN_SPLIT_RE.split(m.group(1)):
                    w = re.search(r"\bwhere\b", segment, re.IGNORECASE)
                    o = re.search(r"\b(?:order|group)\s+by\b", segment, re.IGNORECASE)
                    if w and o and o.start() > w.start():
                        self.add(base + src.count("\n", 0, m.start()), "XPP018", "warning",
                                 "`order by`/`group by` must come before `where` in an X++ select ('join' expected)")
                        break

    def check_lock_reads(self, root: ET.Element, raw: str, model_folder: Path) -> None:
        """XPP024. The cache can answer `select pessimisticLock`, and then nothing is locked."""
        sources = [el for el in descendants(root, "Source") if el.text]
        if not any("pessimisticlock" in el.text.lower() for el in sources):
            return
        members = member_types(root)
        code = {el: blank_xpp_comments(el.text, strings=True) for el in sources}
        for el, src in code.items():
            for m in LOCK_SELECT_RE.finditer(src):
                for buffer, where in locked_reads(m.group(1)):
                    before, name = src[: m.start()], re.escape(buffer)
                    own = declared_types(before)
                    table = own.get(buffer.lower()) or members.get(buffer.lower())
                    if not table:
                        continue                        # an inherited member, say: no guess at its table
                    setting = rf"\b{name}\s*\.\s*disableCache\s*\(\s*(\w+)\s*\)"
                    set_to = list(re.finditer(setting, before, re.IGNORECASE))
                    if not set_to and buffer.lower() not in own and any(
                            value.lower() != "false" for e, other in code.items() if e is not el
                            and buffer.lower() not in declared_types(other)
                            for value in re.findall(setting, other, re.IGNORECASE)):
                        continue                        # a member another method sets: which runs first isn't known
                    disabled = bool(set_to) and set_to[-1].group(1).lower() == "true"
                    replaced = disabled and re.search(rf"(?<![\w.]){name}\s*=(?!=)", before[set_to[-1].end():], re.IGNORECASE)
                    if disabled and not replaced:
                        continue
                    cache, keys = self.table_cache(table, model_folder)
                    if cache == "None":
                        continue
                    why = (f"{buffer} is assigned after its disableCache(true), which drops the setting" if replaced
                           else f"no {buffer}.disableCache(true) before this pessimisticLock select")
                    if not cache:
                        risk = (f"{table} isn't on this disk, so its CacheLookup is unknown. If it has one, and the select is on a "
                                "unique key, the cache can answer it, and then no lock is taken")
                    elif on_unique_key(where, buffer, keys):
                        risk = (f"{table} has CacheLookup {cache}, and the select is on a unique key: when the transaction has read "
                                "the row for update before, the cache can answer, and then no lock is taken"
                                + ("" if cache == "NotInTTS" else f" (seen with NotInTTS; {cache} wasn't tried)"))
                    elif cache == "EntireTable":
                        risk = (f"{table} has CacheLookup EntireTable: the whole table is cached, and whether the cache answers a "
                                "select like this one, not on a unique key, wasn't tried, so take it as a precaution")
                    else:
                        risk = (f"{table} has CacheLookup {cache}. The cache is known to answer only a select on a unique key, and "
                                "this doesn't look like one, so take it as a precaution")
                    start = raw.find(el.text[:60])
                    self.add((line_at(raw, start) if start >= 0 else 1) + src.count("\n", 0, m.start()), "XPP024", "warning",
                             f"{why}. {risk}. Call {buffer}.disableCache(true) right before the select")

    @staticmethod
    def table_cache(table: str, model_folder: Path) -> tuple[str, list[set[str]]]:
        """A table's CacheLookup ('None' when it has none, '' when the table isn't on this disk) and
        the fields of each of its unique indexes, in lower case. X++ names ignore case."""
        packages = model_folder.parent.parent           # <packages>/<package>/<model>/AxTable
        wanted = f"{table}.xml"
        try:
            folders = [model_folder / "AxTable", *packages.glob("*/*/AxTable")]
            found = next((f / wanted for f in folders if (f / wanted).is_file()), None) or next(
                (f / n for f in folders if f.is_dir() for n in os.listdir(f) if n.lower() == wanted.lower()), None)
            if not found:
                return "", []
            root = ET.fromstring(found.read_text(encoding="utf-8-sig", errors="replace").encode("utf-8"))
        except (OSError, ValueError, ET.ParseError):
            return "", []

        def value(el: ET.Element, name: str) -> str:
            got = child(el, name)
            return (got.text or "").strip() if got is not None else ""

        # <AllowDuplicates> is only ever written as Yes: without it, the index is unique
        keys = [{value(f, "DataField").lower() for f in descendants(index, "AxTableIndexField")} - {"dataareaid"}
                for index in descendants(root, "AxTableIndex") if value(index, "AllowDuplicates") != "Yes"]
        return value(root, "CacheLookup") or "None", [k for k in keys if k]

    # -- repository settings: deny-list and API contract ---------------------------------------

    def check_denied(self, raw: str, settings: "fno_config.Config") -> None:
        """XPP019. Names (objects, extensions, references, label IDs) that start with a denied prefix."""
        if not settings.deny_prefixes:
            return
        # X++ identifiers ignore case. Plain string literals are text, not references.
        pattern = re.compile(r"(?<![A-Za-z0-9_])(?:" + "|".join(map(re.escape, settings.deny_prefixes)) + r")[A-Za-z0-9_]*",
                             re.IGNORECASE)
        text = blank_comments(raw, strings=True)
        first: dict[str, int] = {}
        for m in pattern.finditer(text):
            first.setdefault(m.group(0), m.start())
        if not first:
            return
        names = sorted(first, key=first.get)
        shown = ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")
        self.add(line_at(text, first[names[0]]), "XPP019", "error",
                 f"uses objects this repository doesn't allow: {shown} (prefixes "
                 f"{', '.join(settings.deny_prefixes)}, from {settings.deny_origin}). Build your own objects "
                 "instead of extending or referencing these; change the setting only if the decision changed")

    def check_set_based_tables(self, raw: str, settings: "fno_config.Config") -> None:
        """XPP025. A data event handler takes the set-based writes of its table away."""
        listed = {t.lower() for t in settings.set_based_tables}
        if not listed:
            return
        code = blank_comments(raw, strings=True)
        for m in DATA_EVENT_RE.finditer(code):
            if m.group(1).lower() in listed:
                self.add(line_at(code, m.start()), "XPP025", "warning",
                         f"{m.group(2)} handler on {m.group(1)}, which this project keeps set-based (setBasedTables in "
                         f"{fno_config.CONFIG_NAME}): on tables with Inserted and Updated handlers every update_recordset "
                         "ran row by row, also with skipDataMethods(true). Put the rule in the table's insert() or update(), or in a wrapper of them")

    def check_references(self, raw: str) -> None:
        """XPP019 on a Descriptor: a model reference that exists only to reach denied objects."""
        model = fno_model.read_descriptor(self.path)
        if not model or "microsoft" in model.publisher.lower():
            return
        settings = fno_config.load(self.path, self.project_dir)
        for err in settings.errors:
            self.add(1, "XPP000", "warning", f"repository settings: {err}")
        denied = {m.lower() for m in settings.deny_modules}
        for module in model.references:
            if module.lower() in denied:
                self.add(line_of(raw, f">{module}<"), "XPP019", "error",
                         f"references the module {module}, which this repository doesn't allow (from "
                         f"{settings.deny_origin}). Remove the reference and build your own objects")

    def check_contract(self, root: ET.Element, raw: str, settings: "fno_config.Config") -> None:
        """XPP020/XPP021. A public data entity's names and OData actions must be in the API contract."""
        if not settings.contract_paths:
            return
        public = child(root, "IsPublic")
        if public is None or (public.text or "").strip() != "Yes":
            return
        try:
            contract = fno_config.load_contracts(settings.contract_paths, settings.contract_prefix)
        except fno_config.ContractError as exc:
            self.add(1, "XPP020", "warning", f"the API contract can't be checked: {exc}")
            return
        cname = " + ".join(p.name for p in settings.contract_paths)
        names = {}
        for prop in ("PublicEntityName", "PublicCollectionName"):
            el = child(root, prop)
            names[prop] = (el.text or "").strip() if el is not None else ""
        entity, collection = names["PublicEntityName"], names["PublicCollectionName"]

        def case_hint(value: str, known: set[str]) -> str:
            near = sorted(n for n in known if n.lower() == value.lower())
            if near:
                return f"; it differs only in case from '{near[0]}'"
            full = fno_config.published(settings.contract_prefix, value)
            if full != value and full in known:
                return f"; the contract's '{value}' is published as '{full}' here (contractPrefix)"
            return ""

        grow = ". Use the reference API's name, or add it to the contract first if the API is meant to grow"
        if entity not in contract.entity_types:
            self.add(line_of(raw, "<PublicEntityName>"), "XPP020", "error",
                     f"PublicEntityName '{entity}' is not an entity type in the API contract {cname}"
                     f"{case_hint(entity, contract.entity_types) or grow}")
        paired = contract.sets_of_type.get(entity)
        if collection not in contract.entity_sets:
            self.add(line_of(raw, "<PublicCollectionName>"), "XPP020", "error",
                     f"PublicCollectionName '{collection}' is not an entity set in the API contract {cname}"
                     f"{case_hint(collection, contract.entity_sets) or grow}")
        elif paired and collection not in paired:
            owners = sorted(t for t, sets in contract.sets_of_type.items() if collection in sets)
            self.add(line_of(raw, "<PublicCollectionName>"), "XPP020", "error",
                     f"PublicCollectionName '{collection}' is the set of entity type '{owners[0] if owners else '?'}' "
                     f"in the API contract {cname}; entity type '{entity}' pairs with "
                     + ", ".join(f"'{s}'" for s in sorted(paired)))

        # Actions: the entity's own, or ones the contract ties to no entity. For an entity the
        # contract doesn't know (already XPP020), fall back to every action name.
        if entity in contract.entity_types:
            allowed = contract.actions_of_type.get(entity, set()) | contract.unbound_actions
        else:
            allowed = contract.actions
        code = blank_comments(raw)
        for m in ODATA_ACTION_RE.finditer(code):
            action = m.group(2)
            if action in allowed:
                continue
            owners = sorted(t for t, acts in contract.actions_of_type.items() if action in acts)
            if owners:
                where = f"; the contract has it on entity type '{owners[0]}', not on '{entity}'"
            else:
                where = case_hint(action, allowed)
            self.add(line_at(code, m.start()), "XPP021", "warning",
                     f"OData action '{action}' is not an action of '{entity}' in the API contract {cname}{where}")

    # -- model boundaries --------------------------------------------------------------------

    def check_outside_model(self, model_folder: Path) -> bool:
        """XPP015. True when the file is in a Microsoft package."""
        pld = fno_model.find_pld(self.path.resolve())
        if not pld:
            return False
        pkg = pld[0] / pld[1]
        publishers = []
        try:
            for d in (pkg / "Descriptor").glob("*.xml"):
                m = fno_model.read_descriptor(d)
                if m:
                    publishers.append(m.publisher)
        except OSError:
            pass
        if any("microsoft" in p.lower() for p in publishers):
            self.add(1, "XPP015", "error",
                     f"{pld[1]} is a Microsoft package. Never edit it: extend it from your own model "
                     "(table/form extension, Chain of Command, event handler). Revert this edit.")
            return True
        return False

    def check_registration(self, model_folder: Path, ax_type: str, name: str) -> None:
        pkg = fno_model.package_of_model_folder(model_folder)
        if not pkg:
            return
        try:
            projects = sorted(pkg.glob("*.rnrproj"))
        except OSError:
            return
        if not projects:
            return
        key = f"{ax_type}/{name}".lower()
        if any(key in fno_model.project_entries(p) for p in projects):
            return
        names = ", ".join(p.name for p in projects)
        self.add(1, "XPP012", "warning",
                 f"{ax_type}\\{name} is not in {names}: add <Content Include=\"{ax_type}\\{name}\"> with "
                 "<SubType>Content</SubType>, <Name> and <Link> like its neighbours (the MCP's d365fo_file "
                 "create registers it for you)")

    def check_prefix(self, root: ET.Element, raw: str, model_folder: Path, ax_type: str, name: str) -> None:
        prefix = os.environ.get("FNO_XPP_PREFIX", "").strip() or fno_model.infer_prefix(model_folder)[0]
        is_extension = ax_type.endswith("Extension")
        if is_extension:
            if "." not in name:
                self.add(1, "XPP013", "warning", f"extension {name} should be named <BaseObject>.<ModelOrSuffix>, "
                         "e.g. CustTable.<Model>")
            if prefix and ax_type == "AxTableExtension":
                for fld in descendants(root, "AxTableField"):
                    nm = child(fld, "Name")
                    fname = (nm.text or "").strip() if nm is not None else ""
                    if fname and not fname.startswith(prefix):
                        self.add(line_of(raw, f"<Name>{fname}</Name>"), "XPP013", "warning",
                                 f"field {fname} added to a standard table should start with {prefix}")
            return
        if prefix and not name.startswith(prefix):
            self.add(1, "XPP013", "warning", f"{name} doesn't start with the model prefix {prefix}")


def lint(path: Path, project_dir: Path | None = None) -> list[str]:
    return Linter(path, project_dir).run()


def is_target(path: str) -> bool:
    p = Path(path)
    if p.suffix.lower() == ".rnrproj":
        return True
    return p.suffix.lower() == ".xml" and (fno_model.is_ax_folder(p.parent.name) or p.parent.name == "Descriptor")


def hook() -> None:
    if os.environ.get("FNO_XPP_LINT") == "0":
        return
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return
    file_path = (payload.get("tool_input") or {}).get("file_path") or ""
    if not file_path or not is_target(file_path):
        return
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")
    findings = lint(Path(file_path), Path(project_dir) if project_dir else None)
    if not findings:
        return
    context = (
        "X++ metadata check on the file you just edited (dynamics-fno-xpp xpp-xml-lint; codes are explained "
        "at the top of scripts/xpp-xml-lint.py and in the xpp-conventions skill). Errors break the build or "
        "the metadata reader; fix them now. Warnings: fix unless the repo deliberately does otherwise.\n"
        + "\n".join(findings[:30])
        + (f"\n... and {len(findings) - 30} more" if len(findings) > 30 else "")
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}))


def main() -> int:
    if len(sys.argv) == 1:
        try:
            hook()
        except Exception as exc:  # a lint hook must never break the session
            print(f"dynamics-fno-xpp xpp-xml-lint: {exc}", file=sys.stderr)
        return 0
    findings = [f for arg in sys.argv[1:] for f in lint(Path(arg))]
    if findings:
        print("\n".join(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
