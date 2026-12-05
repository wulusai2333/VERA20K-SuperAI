# -*- coding: utf-8 -*-
"""Rule context for the shared INI validator.

Registries, reference keys, sentinels, generic prerequisites and default
severity live here rather than in the checks.  A caller can build another
``RuleSet`` for a different engine or data pack without touching the code.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .problems import Severity


@dataclass(frozen=True)
class RegistrySpec:
    section: str
    aliases: tuple[str, ...] = ()
    require_section: bool = True
    optional: bool = True
    min_index: int = 1


@dataclass(frozen=True)
class RuleSet:
    registries: tuple[RegistrySpec, ...]
    ref_keys: Mapping[str, str]
    sentinels: frozenset[str]
    generic_prereqs: frozenset[str]
    severity: Mapping[str, Severity]
    legacy: bool = False


_REGISTRIES = (
    RegistrySpec("VehicleTypes"),
    RegistrySpec("InfantryTypes"),
    RegistrySpec("AircraftTypes"),
    RegistrySpec("BuildingTypes"),
    RegistrySpec("SuperWeaponTypes"),
    RegistrySpec("Warheads", aliases=("WarheadTypes",)),
    RegistrySpec("WeaponTypes"),
    RegistrySpec("TerrainTypes", require_section=False),
    RegistrySpec("SmudgeTypes", require_section=False),
    RegistrySpec("OverlayTypes", require_section=False),
    RegistrySpec("Countries", require_section=False, min_index=0),
)

_REF_KEYS = {
    "primary": "weapon",
    "secondary": "weapon",
    "eliteprimary": "weapon",
    "elitesecondary": "weapon",
    "warhead": "warhead",
    "projectile": "projectile",
    "image": "art",
    "dock": "dock",
    "superweapon": "superweapon",
    "prerequisite": "prerequisite",
    "owner": "house",
    "forbiddenhouses": "house",
    "requiredhouses": "house",
}
for _index in range(1, 21):
    _REF_KEYS["weapon%d" % _index] = "weapon"

DEFAULT_SEVERITY: dict[str, Severity] = {
    # structure
    "structure/utf16": Severity.ERROR,
    "structure/bom": Severity.ERROR,
    "structure/nul": Severity.ERROR,
    "structure/section-header": Severity.ERROR,
    "structure/no-section": Severity.ERROR,
    "structure/empty-key": Severity.ERROR,
    "structure/stray-line": Severity.WARN,
    "structure/duplicate-section": Severity.WARN,
    "structure/duplicate-key": Severity.WARN,
    "structure/comment-line": Severity.NOTE,
    "structure/mixed-eol": Severity.NOTE,
    "structure/long-value": Severity.WARN,
    # registries
    "registry/duplicate-index": Severity.ERROR,
    "registry/duplicate-name": Severity.WARN,
    "registry/missing-section": Severity.WARN,
    "registry/non-numeric": Severity.WARN,
    "registry/gap": Severity.NOTE,
    # references
    "ref/weapon": Severity.ERROR,
    "ref/warhead": Severity.WARN,
    "ref/projectile": Severity.ERROR,
    "ref/dock": Severity.ERROR,
    "ref/superweapon": Severity.ERROR,
    "ref/unregistered": Severity.WARN,
    "ref/prerequisite": Severity.WARN,
    "ref/house": Severity.WARN,
    "ref/image": Severity.WARN,
    "art/missing": Severity.WARN,
    "context/no-art": Severity.NOTE,
    "context/no-rules": Severity.NOTE,
    # aimd
    "aimd/missing-section": Severity.ERROR,
    "aimd/duplicate-index": Severity.ERROR,
    "aimd/duplicate-name": Severity.ERROR,
    "aimd/trigger-fields": Severity.ERROR,
    "aimd/unknown-team": Severity.ERROR,
    "aimd/unknown-taskforce": Severity.ERROR,
    "aimd/unknown-script": Severity.ERROR,
    "aimd/unknown-unit": Severity.ERROR,
    "aimd/bad-field": Severity.ERROR,
    "aimd/non-numeric": Severity.WARN,
    "aimd/unknown-object": Severity.WARN,
    "aimd/orphan": Severity.NOTE,
    # map
    "map/missing-section": Severity.ERROR,
    "map/basic-key": Severity.ERROR,
    "map/map-key": Severity.ERROR,
    "map/waypoint-key": Severity.ERROR,
    "map/waypoint-value": Severity.ERROR,
    "map/duplicate-id": Severity.ERROR,
    "map/trigger-fields": Severity.ERROR,
    "map/orphan-event": Severity.ERROR,
    "map/orphan-action": Severity.ERROR,
    "map/orphan-tag": Severity.ERROR,
    "map/event-tokens": Severity.ERROR,
    "map/action-tokens": Severity.ERROR,
    "map/isomap-base64": Severity.ERROR,
    "map/isomap-frame": Severity.ERROR,
    "map/value-too-long": Severity.ERROR,
    "map/waypoint-gap": Severity.WARN,
    "map/waypoint-count": Severity.WARN,
    "map/inert-trigger": Severity.WARN,
    "map/basic-optional": Severity.WARN,
    "map/trigger-fields-legacy": Severity.WARN,
    "map/trigger-name": Severity.WARN,
    "map/tag-repeat": Severity.WARN,
    "map/tag-name": Severity.WARN,
    "map/isomap-missing": Severity.NOTE,
}

DEFAULT_RULESET = RuleSet(
    registries=_REGISTRIES,
    ref_keys=_REF_KEYS,
    sentinels=frozenset({"", "none", "<none>", "<all>"}),
    generic_prereqs=frozenset({"barracks", "radar", "tech", "proc", "power"}),
    severity=DEFAULT_SEVERITY,
)
