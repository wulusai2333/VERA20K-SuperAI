# -*- coding: utf-8 -*-
"""Input classification and the symbol table shared by all checks."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .model import IniDocument, parse_ini
from .problems import ValidationError

_KNOWN_NAMES = ("rulesmd.ini", "artmd.ini", "aimd.ini")
_MAP_SUFFIXES = (".yrm", ".map", ".mpr")
_REGISTRY_MARKERS = ("VehicleTypes", "InfantryTypes", "AircraftTypes", "BuildingTypes",
                     "SuperWeaponTypes", "Warheads", "WarheadTypes", "WeaponTypes")


@dataclass
class Context:
    rules: IniDocument | None = None
    art: IniDocument | None = None
    aimd: IniDocument | None = None
    maps: list[IniDocument] = field(default_factory=list)
    docs: list[IniDocument] = field(default_factory=list)
    roles: dict[str, str] = field(default_factory=dict)

    @property
    def sections(self) -> set[str]:
        found: set[str] = set()
        for document in self.docs:
            found.update(document.sections)
        return found

    def registry(self, name: str) -> dict[int, str]:
        for document in (self.rules, self.art, self.aimd):
            if document is None:
                continue
            registry = document.registry(name)
            if registry:
                return registry
        return {}

    def houses(self) -> set[str]:
        found = {"neutral", "special"}
        if self.rules is None:
            return found
        section = self.rules.section("Countries")
        if section is None:
            return found
        for entry in section.entries:
            value = entry.value.strip()
            if value:
                found.add(value.casefold())
        return found

    def type_names(self) -> set[str]:
        if self.rules is None:
            return set()
        found: set[str] = set()
        for name in ("VehicleTypes", "InfantryTypes", "AircraftTypes", "BuildingTypes"):
            found.update(value.casefold() for value in self.rules.registry(name).values())
        return found


def _role_from_name(path: Path) -> str | None:
    name = path.name.casefold()
    if name.startswith("rulesmd") or name.startswith("rules"):
        return "rules"
    if name.startswith("artmd") or name.startswith("art"):
        return "art"
    if name.startswith("aimd") or name == "ai.ini":
        return "aimd"
    if path.suffix.casefold() in _MAP_SUFFIXES:
        return "map"
    return None


def classify_document(document: IniDocument) -> str:
    if document.has("Basic") and document.has("Map"):
        return "map"
    if any(document.has(name) for name in ("AITriggerTypes", "TeamTypes",
                                           "TaskForces", "ScriptTypes")):
        return "aimd"
    if any(document.has(name) for name in _REGISTRY_MARKERS):
        return "rules"
    return "generic"


def _expand(paths) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            candidates: list[Path] = []
            for name in _KNOWN_NAMES:
                candidate = path / name
                if candidate.is_file():
                    candidates.append(candidate)
            for pattern in ("*.yrm", "*.map", "*.mpr", "*.ini"):
                candidates.extend(sorted(path.glob(pattern)))
            seen: set[Path] = set()
            for candidate in candidates:
                if candidate not in seen:
                    seen.add(candidate)
                    files.append(candidate)
        else:
            files.append(path)
    return files


def load_context(paths, profile: str = "auto", as_role: str | None = None) -> Context:
    if isinstance(paths, (str, Path)):
        paths = [paths]
    files = _expand(paths)
    if not files:
        raise ValidationError("no input files or directories")
    context = Context()
    forced = as_role or (profile if profile in ("rules", "art", "aimd", "map", "generic") else None)
    for path in files:
        try:
            document = parse_ini(path)
        except (OSError, UnicodeError) as exc:
            raise ValidationError("cannot read %s: %s" % (path, exc)) from exc
        role = forced or _role_from_name(path) or classify_document(document)
        key = str(path)
        if key in context.roles:
            continue
        context.roles[key] = role
        context.docs.append(document)
        if role == "rules":
            if context.rules is not None:
                raise ValidationError("more than one rules document")
            context.rules = document
        elif role == "art":
            if context.art is not None:
                raise ValidationError("more than one art document")
            context.art = document
        elif role == "aimd":
            if context.aimd is not None:
                raise ValidationError("more than one aimd document")
            context.aimd = document
        elif role == "map":
            context.maps.append(document)
    return context
