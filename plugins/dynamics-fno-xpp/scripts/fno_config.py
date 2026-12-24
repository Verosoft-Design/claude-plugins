"""
Repository settings for the dynamics-fno-xpp lint: what the model may not use, and an API contract.

Standard library only. Works on Windows and Unix paths.

Settings come from `.fno-xpp.json`, the nearest one found walking up from the edited file
(stopping at the repository root, the first folder that has a `.git` folder or, in a worktree or
submodule, a `.git` file), then from environment variables, which win. The file is plain JSON:
no comments, no trailing commas.

    {
      "denyMicrosoftMaintenance": true,
      "denyPrefixes": ["Contoso"],
      "contract": "api/contract.json",
      "contractPrefix": "cto",
      "setBasedTables": ["CTOWidgetLedger"]
    }

    denyMicrosoftMaintenance  true: the model builds its own maintenance objects, so Microsoft's Asset
                              Management is off limits: names starting with EntAsset, and a model
                              reference to EnterpriseAssetManagementAppSuite. Off by default
    denyPrefixes              other objects nobody may reference or extend, matched ignoring case
    contract                  relative to the settings file; JSON (below) or OData $metadata (EDMX).
                              A list of files is read as one contract: for example the reference API's,
                              plus a file of your own with the names only F&O has (without the prefix,
                              like the rest). Two files may not give one entity different sets.
                              [] records that the project has none
    contractPrefix            entity and entity set names are published as <prefix><Name>, the contract's
                              name with its first letter upper-cased (widgets -> ctoWidgets), so no
                              standard entity can own one. Action names keep the contract's
    setBasedTables            tables whose bulk writes must stay set-based: the lint warns about an
                              Inserted or Updated data event handler on one (XPP025). Off by default
    FNO_XPP_DENY_MICROSOFT_MAINTENANCE   1 or 0
    FNO_XPP_DENY_PREFIXES     comma-separated prefixes, instead of denyPrefixes; empty for none
    FNO_XPP_CONTRACT          path to the contract file (relative paths resolve against CLAUDE_PROJECT_DIR)

Without any setting, nothing is denied and no contract is checked. A setting this file doesn't know
is reported, with the name it looks like: misspelled, it would read as "off". A key that starts with
$ or _ is a note ("$schema", "_comment") and is skipped.

Contract file, JSON form:

    {
      "entities": [
        {"entityName": "widget", "entitySetName": "widgets", "actions": ["release"]}
      ],
      "actions": ["unboundActionName"]
    }

Names are checked per entity: an entity's set and actions must be the ones the contract pairs
with its entity name. Top-level "actions" aren't tied to an entity and pass on any entity.

Contract file, EDMX form: the `$metadata` document of the reference API (for example Business
Central's), saved as .xml or .edmx. EntityType, EntitySet (with its EntityType) and Action names
are read; a bound action belongs to the type of its first parameter, an unbound one to none.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_NAME = ".fno-xpp.json"
SETTINGS = ("denyMicrosoftMaintenance", "denyPrefixes", "contract", "contractPrefix", "setBasedTables")
# Microsoft's Asset Management: the prefix of its objects, and the package that holds them (survey of
# the standard metadata on 10.0.46; see xpp_xml_facts.json).
MAINTENANCE_PREFIX = "EntAsset"
MAINTENANCE_MODULE = "EnterpriseAssetManagementAppSuite"
MAX_LEVELS = 30


class ContractError(Exception):
    """The contract file is missing, unreadable or not in a known shape."""


@dataclass
class Config:
    deny_prefixes: list[str] = field(default_factory=list)
    deny_modules: list[str] = field(default_factory=list)
    contract_paths: list[Path] = field(default_factory=list)
    contract_prefix: str = ""
    set_based_tables: list[str] = field(default_factory=list)
    source: Path | None = None              # the .fno-xpp.json that applied, if any
    deny_origin: str = ""                   # which settings the denied names come from
    maintenance_decided: bool = False       # the project (or the environment) said yes or no
    contract_decided: bool = False          # the project (or the environment) named one, or said there is none
    unreadable: bool = False                # there is a settings file, but what it says is unknown
    errors: list[str] = field(default_factory=list)


@dataclass
class Contract:
    # every name, whatever entity it belongs to (for "did you mean" hints and names-only files)
    entity_types: set[str] = field(default_factory=set)
    entity_sets: set[str] = field(default_factory=set)
    actions: set[str] = field(default_factory=set)
    # per entity type: its entity sets and its bound actions
    sets_of_type: dict[str, set[str]] = field(default_factory=dict)
    actions_of_type: dict[str, set[str]] = field(default_factory=dict)
    # actions tied to no entity, or whose entity the file doesn't say: allowed on any entity
    unbound_actions: set[str] = field(default_factory=set)

    def add_set(self, entity_type: str, entity_set: str) -> None:
        self.entity_sets.add(entity_set)
        if entity_type:
            self.sets_of_type.setdefault(entity_type, set()).add(entity_set)

    def add_action(self, entity_type: str | None, action: str) -> None:
        self.actions.add(action)
        if entity_type:
            self.actions_of_type.setdefault(entity_type, set()).add(action)
        else:
            self.unbound_actions.add(action)


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _absolute(path: Path) -> Path:
    """`path` made absolute, so a relative CLI argument searches from its real folder."""
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return path.absolute()


def find_config(start: Path) -> Path | None:
    """The nearest .fno-xpp.json at or above `start`'s folder, not above the repository root."""
    start = _absolute(Path(start))
    d = start if _is_dir(start) else start.parent
    for _ in range(MAX_LEVELS):
        candidate = d / CONFIG_NAME
        if _is_file(candidate):
            return candidate
        # .git is a folder in a normal clone and a file in a worktree or submodule
        if _exists(d / ".git") or d.parent == d:
            return None
        d = d.parent
    return None


def _prefix_list(value) -> list[str] | None:
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return None
    return [v.strip() for v in value if v.strip()]


def _unknown_setting(source: Path, key: str) -> str:
    known = {name.lower(): name for name in SETTINGS}
    close = difflib.get_close_matches(key.lower(), known, n=1)
    hint = f"did you mean {known[close[0]]}?" if close else f"the settings are {', '.join(SETTINGS)}"
    return f"{source}: unknown setting '{key}' is ignored; {hint}"


def load(file_path: Path, project_dir: Path | None = None) -> Config:
    """Settings that apply to `file_path`."""
    cfg = Config()
    origins: dict[str, str] = {}
    maintenance = False
    source = find_config(Path(file_path))
    if source:
        cfg.source = source
        try:
            data = json.loads(source.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError("the top level must be an object")
        except (OSError, ValueError) as exc:
            cfg.errors.append(f"{source} can't be read, so its settings are ignored (plain JSON only: "
                              f"no comments, no trailing commas): {exc}")
            data = {}
            cfg.unreadable = True
        for key in data:
            if key not in SETTINGS and not key.startswith(("$", "_")):
                cfg.errors.append(_unknown_setting(source, key))
        if "denyPrefixes" in data:
            prefixes = _prefix_list(data["denyPrefixes"])
            if prefixes is None:
                cfg.errors.append(f"{source}: denyPrefixes must be a list of strings")
            else:
                cfg.deny_prefixes = prefixes
                if prefixes:
                    origins["prefixes"] = f"denyPrefixes in {source}"
        if "denyMicrosoftMaintenance" in data:
            if isinstance(data["denyMicrosoftMaintenance"], bool):
                maintenance = data["denyMicrosoftMaintenance"]
                cfg.maintenance_decided = True
                origins["maintenance"] = f"denyMicrosoftMaintenance in {source}"
            else:
                cfg.errors.append(f"{source}: denyMicrosoftMaintenance must be true or false")
        if "setBasedTables" in data:
            tables = data["setBasedTables"]
            if isinstance(tables, list) and all(isinstance(t, str) for t in tables):
                cfg.set_based_tables = [t.strip() for t in tables if t.strip()]
            else:
                cfg.errors.append(f"{source}: setBasedTables must be a list of table names")
        contract = data.get("contract")
        paths = [contract] if isinstance(contract, str) else contract
        if isinstance(paths, list) and all(isinstance(c, str) for c in paths):
            cfg.contract_paths = [source.parent / c.strip() for c in paths if c.strip()]
            cfg.contract_decided = True
        elif "contract" in data:
            cfg.errors.append(f"{source}: contract must be a path or a list of paths ([] when there is none)")
        prefix = data.get("contractPrefix", "")
        if isinstance(prefix, str) and re.fullmatch(r"(?:[A-Za-z][A-Za-z0-9]*)?", prefix.strip()):
            cfg.contract_prefix = prefix.strip()
        else:
            cfg.errors.append(f"{source}: contractPrefix must be letters and digits, starting with a letter")

    env_prefixes = os.environ.get("FNO_XPP_DENY_PREFIXES")
    if env_prefixes is not None:
        cfg.deny_prefixes = _prefix_list(env_prefixes) or []
        origins["prefixes"] = "FNO_XPP_DENY_PREFIXES" if cfg.deny_prefixes else ""
    env_maintenance = os.environ.get("FNO_XPP_DENY_MICROSOFT_MAINTENANCE", "").strip().lower()
    if env_maintenance in ("1", "true", "0", "false"):
        maintenance = env_maintenance in ("1", "true")
        cfg.maintenance_decided = True
        origins["maintenance"] = "FNO_XPP_DENY_MICROSOFT_MAINTENANCE"
    elif env_maintenance:
        cfg.errors.append("FNO_XPP_DENY_MICROSOFT_MAINTENANCE must be 1 or 0")
    if maintenance:
        cfg.deny_modules = [MAINTENANCE_MODULE]
        if MAINTENANCE_PREFIX.lower() not in (p.lower() for p in cfg.deny_prefixes):
            cfg.deny_prefixes = cfg.deny_prefixes + [MAINTENANCE_PREFIX]
    else:
        origins["maintenance"] = ""
    cfg.deny_origin = " and ".join(o for o in (origins.get("prefixes"), origins.get("maintenance")) if o)

    env_contract = os.environ.get("FNO_XPP_CONTRACT", "").strip()
    if env_contract:
        p = Path(env_contract)
        if not p.is_absolute():
            base = project_dir or (Path(os.environ["CLAUDE_PROJECT_DIR"]) if os.environ.get("CLAUDE_PROJECT_DIR") else Path.cwd())
            p = base / p
        cfg.contract_paths = [p]
        cfg.contract_decided = True
    if cfg.contract_prefix and not cfg.contract_paths:
        cfg.errors.append(f"{cfg.source}: contractPrefix does nothing without contract")
    return cfg


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _type_name(qualified: str) -> str:
    """'Collection(Microsoft.NAV.widget)' or 'Microsoft.NAV.widget' -> 'widget'."""
    value = qualified.strip()
    if value.startswith("Collection(") and value.endswith(")"):
        value = value[len("Collection("):-1]
    return value.rsplit(".", 1)[-1]


def _from_edmx(root: ET.Element) -> Contract:
    c = Contract()
    for el in root.iter():
        name = (el.get("Name") or "").strip()
        if not name:
            continue
        kind = _local(el.tag)
        if kind == "EntityType":
            c.entity_types.add(name)
        elif kind == "EntitySet":
            c.add_set(_type_name(el.get("EntityType") or ""), name)
        elif kind == "Action":
            bound_to = None
            if (el.get("IsBound") or "").strip().lower() == "true":
                first = next((p for p in el if _local(p.tag) == "Parameter"), None)
                if first is not None and first.get("Type"):
                    bound_to = _type_name(first.get("Type"))
            c.add_action(bound_to, name)
    return c


def _from_json(data) -> Contract:
    # A file of another shape must not pass for an empty contract, or every name would look wrong.
    if not isinstance(data, dict) or not ("entities" in data or "actions" in data) or not isinstance(data.get("entities", []), list):
        raise ContractError("expected an object with an 'entities' list (or only 'actions')")
    c = Contract()
    for i, ent in enumerate(data.get("entities", [])):
        if not isinstance(ent, dict):
            raise ContractError(f"entities[{i}] is not an object")
        for key in ("entityName", "entitySetName"):
            value = ent.get(key)
            if value is not None and not isinstance(value, str):
                raise ContractError(f"entities[{i}].{key} must be a string")
        entity_type = ent.get("entityName") or ""
        if entity_type:
            c.entity_types.add(entity_type)
        if ent.get("entitySetName"):
            c.add_set(entity_type, ent["entitySetName"])
        actions = ent.get("actions", [])
        if not isinstance(actions, list) or not all(isinstance(a, str) for a in actions):
            raise ContractError(f"entities[{i}].actions must be a list of strings")
        for action in actions:
            c.add_action(entity_type or None, action)
    top = data.get("actions", [])
    if not isinstance(top, list) or not all(isinstance(a, str) for a in top):
        raise ContractError("actions must be a list of strings")
    for action in top:
        c.add_action(None, action)
    return c


def load_contract(path: Path) -> Contract:
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ContractError(f"can't read {path}: {exc.strerror or exc}") from exc
    if text.lstrip().startswith("<"):
        try:
            return _from_edmx(ET.fromstring(text.encode("utf-8")))
        except ET.ParseError as exc:
            raise ContractError(f"{path} is not well-formed XML: {exc}") from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ContractError(f"{path} is neither JSON nor EDMX: {exc}") from exc
    return _from_json(data)


def published(prefix: str, name: str) -> str:
    """The name F&O publishes for a contract's entity or entity set name."""
    return prefix + name[:1].upper() + name[1:] if prefix and name else name


def load_contracts(paths: list[Path], prefix: str = "") -> Contract:
    """The files read as one contract, with entity and entity set names as F&O publishes them."""
    merged = Contract()
    named_by: dict[str, Path] = {}          # entity type -> the file that gave its entity set
    for path in paths:
        try:
            c = load_contract(path)
        except ContractError as exc:
            raise ContractError(str(exc) if str(path) in str(exc) else f"{path}: {exc}") from exc
        for entity_type, sets in c.sets_of_type.items():
            name, ours = published(prefix, entity_type), {published(prefix, s) for s in sets}
            earlier = merged.sets_of_type.get(name, ours)
            if earlier != ours:
                raise ContractError(f"{named_by[name]} and {path} give '{entity_type}' different entity sets: "
                                    f"{', '.join(sorted(earlier))} and {', '.join(sorted(ours))}")
            named_by.setdefault(name, path)
        merged.entity_types |= {published(prefix, t) for t in c.entity_types}
        merged.entity_sets |= {published(prefix, s) for s in c.entity_sets}
        merged.actions |= c.actions
        merged.unbound_actions |= c.unbound_actions
        for entity_type, sets in c.sets_of_type.items():
            merged.sets_of_type.setdefault(published(prefix, entity_type), set()).update(published(prefix, s) for s in sets)
        for entity_type, actions in c.actions_of_type.items():
            merged.actions_of_type.setdefault(published(prefix, entity_type), set()).update(actions)
    return merged
