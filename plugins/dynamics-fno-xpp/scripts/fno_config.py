"""
Repository settings for the dynamics-fno-xpp lint: a deny-list of object prefixes and an API contract.

Standard library only. Works on Windows and Unix paths.

Settings come from `.fno-xpp.json`, the nearest one found walking up from the edited file
(stopping at the repository root, the first folder that has a `.git` folder or, in a worktree or
submodule, a `.git` file), then from environment variables, which win. The file is plain JSON:
no comments, no trailing commas.

    {
      "denyPrefixes": ["EntAsset"],
      "contract": "api/contract.json"
    }

    denyPrefixes            objects nobody may reference or extend, matched ignoring case; [] disables
    contract                relative to the settings file; JSON (below) or OData $metadata (EDMX)
    FNO_XPP_DENY_PREFIXES   comma-separated prefixes; an empty value disables the check
    FNO_XPP_CONTRACT        path to the contract file (relative paths resolve against CLAUDE_PROJECT_DIR)

Without any setting, the deny-list is ["EntAsset"] (Microsoft's Asset Management objects) and no
contract is checked.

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

import json
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_NAME = ".fno-xpp.json"
DEFAULT_DENY_PREFIXES = ["EntAsset"]
MAX_LEVELS = 30


class ContractError(Exception):
    """The contract file is missing, unreadable or not in a known shape."""


@dataclass
class Config:
    deny_prefixes: list[str] = field(default_factory=lambda: list(DEFAULT_DENY_PREFIXES))
    contract_path: Path | None = None
    source: Path | None = None              # the .fno-xpp.json that applied, if any
    deny_origin: str = "the default deny-list"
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


def load(file_path: Path, project_dir: Path | None = None) -> Config:
    """Settings that apply to `file_path`."""
    cfg = Config()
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
        if "denyPrefixes" in data:
            prefixes = _prefix_list(data["denyPrefixes"])
            if prefixes is None:
                cfg.errors.append(f"{source}: denyPrefixes must be a list of strings")
            else:
                cfg.deny_prefixes = prefixes
                cfg.deny_origin = f"denyPrefixes in {source}"
        contract = data.get("contract")
        if isinstance(contract, str) and contract.strip():
            cfg.contract_path = source.parent / contract.strip()
        elif contract not in (None, ""):
            cfg.errors.append(f"{source}: contract must be a path")

    env_prefixes = os.environ.get("FNO_XPP_DENY_PREFIXES")
    if env_prefixes is not None:
        cfg.deny_prefixes = _prefix_list(env_prefixes) or []
        cfg.deny_origin = "FNO_XPP_DENY_PREFIXES"
    env_contract = os.environ.get("FNO_XPP_CONTRACT", "").strip()
    if env_contract:
        p = Path(env_contract)
        if not p.is_absolute():
            base = project_dir or (Path(os.environ["CLAUDE_PROJECT_DIR"]) if os.environ.get("CLAUDE_PROJECT_DIR") else Path.cwd())
            p = base / p
        cfg.contract_path = p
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
    if not isinstance(data, dict) or not isinstance(data.get("entities", []), list):
        raise ContractError("expected an object with an 'entities' list")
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
