"""Domain checks for rules (and art) INI documents.

Covers registry integrity, cross-section references and art coverage.
Every section/key comparison is case-insensitive; values arrive already
comment-stripped from :mod:`model`.
"""

from __future__ import annotations

import re
from typing import Iterator

from .context import Context
from .model import Entry, IniDocument, Section
from .problems import Problem, Report, Severity
from .spec import DEFAULT_RULESET, RegistrySpec, RuleSet

_ERROR = Severity.ERROR
_WARN = Severity.WARN
_NOTE = Severity.NOTE

_WEAPON_KEY = re.compile(r"weapon\d+\Z")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _doc_path(doc: IniDocument | None) -> str | None:
    return getattr(doc, "path", None) if doc is not None else None


def _emit(
    report: Report,
    ruleset: RuleSet,
    default: Severity,
    code: str,
    message: str,
    *,
    doc: IniDocument | None = None,
    line: int | None = None,
    section: str | None = None,
    key: str | None = None,
    ref: str | None = None,
) -> None:
    severity = default
    overrides = getattr(ruleset, "severity", None)
    if overrides:
        try:
            severity = overrides.get(code, default)
        except AttributeError:  # pragma: no cover - defensive
            severity = default
    report.add(
        Problem(
            severity,
            code,
            message,
            path=_doc_path(doc),
            line=line,
            section=section,
            key=key,
            ref=ref,
        )
    )


def _sections(doc: IniDocument | None) -> Iterator[Section]:
    if doc is None:
        return iter(())
    sections = getattr(doc, "sections", None)
    if not sections:
        return iter(())
    if isinstance(sections, dict):
        return iter(list(sections.values()))
    return iter(list(sections))


def _find_section(doc: IniDocument | None, *names: str | None) -> Section | None:
    wanted = {str(n).casefold() for n in names if n}
    if not wanted:
        return None
    for section in _sections(doc):
        if section.name.casefold() in wanted:
            return section
    return None


def _find_entry(section: Section | None, key: str) -> Entry | None:
    if section is None:
        return None
    wanted = key.casefold()
    found: Entry | None = None
    for entry in section.entries:
        if entry.key.casefold() == wanted:
            found = entry
    return found


def _norm_set(values) -> set[str]:
    if not values:
        return set()
    if isinstance(values, dict):
        values = values.keys()
    result: set[str] = set()
    for value in values:
        text = str(value).strip()
        if text:
            result.add(text.casefold())
    return result


def _registry_specs(ruleset: RuleSet) -> list[RegistrySpec]:
    registries = getattr(ruleset, "registries", ()) or ()
    if isinstance(registries, dict):
        return list(registries.values())
    return list(registries)


def _find_spec(ruleset: RuleSet, name: str) -> RegistrySpec | None:
    finder = getattr(ruleset, "find_registry", None)
    if callable(finder):
        try:
            spec = finder(name)
        except Exception:  # pragma: no cover - defensive
            spec = None
        if spec is not None:
            return spec
    wanted = name.casefold()
    for spec in _registry_specs(ruleset):
        names = [getattr(spec, "section", "")]
        names.extend(getattr(spec, "aliases", ()) or ())
        if any(str(n).casefold() == wanted for n in names if n):
            return spec
    return None


def _spec_section(doc: IniDocument | None, spec: RegistrySpec) -> Section | None:
    aliases = list(getattr(spec, "aliases", ()) or ())
    return _find_section(doc, getattr(spec, "section", ""), *aliases)


def _format_ranges(numbers: list[int]) -> str:
    if not numbers:
        return ""
    ordered = sorted(numbers)
    chunks: list[str] = []
    start = prev = ordered[0]
    for number in ordered[1:]:
        if number == prev + 1:
            prev = number
            continue
        chunks.append(str(start) if start == prev else f"{start}-{prev}")
        start = prev = number
    chunks.append(str(start) if start == prev else f"{start}-{prev}")
    return ", ".join(chunks)


def _registry_values(ctx: Context, *names: str) -> set[str]:
    for name in names:
        try:
            registry = ctx.registry(name)
        except Exception:  # pragma: no cover - defensive
            registry = {}
        if registry:
            return {
                str(value).strip().casefold()
                for value in registry.values()
                if str(value).strip()
            }
    return set()


def _infer_kind(key_cf: str) -> str:
    if "warhead" in key_cf:
        return "warhead"
    if "projectile" in key_cf:
        return "projectile"
    if key_cf in ("image", "cameoimage") or key_cf.endswith("image"):
        return "art"
    if "dock" in key_cf:
        return "dock"
    if "superweapon" in key_cf:
        return "superweapon"
    if "prereq" in key_cf:
        return "prerequisite"
    if "owner" in key_cf or "house" in key_cf:
        return "house"
    return "weapon"


def _ref_kind(ruleset: RuleSet, key_cf: str) -> str | None:
    ref_keys = getattr(ruleset, "ref_keys", None)
    if ref_keys:
        if hasattr(ref_keys, "get"):
            kind = ref_keys.get(key_cf)
        else:
            kind = key_cf if key_cf in ref_keys else None
        if kind:
            return str(kind).casefold()
    if _WEAPON_KEY.match(key_cf):
        return "weapon"
    return None


# ---------------------------------------------------------------------------
# registry checks
# ---------------------------------------------------------------------------


def _check_registries(ctx: Context, report: Report, ruleset: RuleSet) -> None:
    doc = ctx.rules
    sentinels = _norm_set(getattr(ruleset, "sentinels", ()))
    for spec in _registry_specs(ruleset):
        section = _spec_section(doc, spec)
        if section is None:
            # Registry presence is optional: a missing registry is not an error.
            continue
        entries = list(section.entries)

        numeric: dict[int, Entry] = {}
        for entry in entries:
            key = entry.key.strip()
            if not key.isdigit():
                _emit(
                    report,
                    ruleset,
                    _WARN,
                    "registry/non-numeric",
                    f"[{section.name}] key {entry.key!r} is not a numeric index",
                    doc=doc,
                    line=entry.line,
                    section=section.name,
                    key=entry.key,
                )
                continue
            index = int(key)
            if index in numeric:
                first = numeric[index]
                _emit(
                    report,
                    ruleset,
                    _ERROR,
                    "registry/duplicate-index",
                    f"[{section.name}] duplicate index {index} "
                    f"(lines {first.line} and {entry.line})",
                    doc=doc,
                    line=entry.line,
                    section=section.name,
                    key=entry.key,
                    ref=str(index),
                )
            else:
                numeric[index] = entry

        seen_values: dict[str, Entry] = {}
        for entry in entries:
            value = entry.value.strip()
            if not value:
                continue
            folded = value.casefold()
            if folded in seen_values:
                first = seen_values[folded]
                _emit(
                    report,
                    ruleset,
                    _WARN,
                    "registry/duplicate-name",
                    f"[{section.name}] duplicate value {value!r} "
                    f"(also line {first.line})",
                    doc=doc,
                    line=entry.line,
                    section=section.name,
                    key=entry.key,
                    ref=value,
                )
            else:
                seen_values[folded] = entry

        try:
            min_index = int(getattr(spec, "min_index", 1))
        except (TypeError, ValueError):  # pragma: no cover - defensive
            min_index = 1
        if numeric:
            high = max(numeric)
            if high >= min_index:
                missing = [i for i in range(min_index, high + 1) if i not in numeric]
                if missing:
                    _emit(
                        report,
                        ruleset,
                        _NOTE,
                        "registry/gap",
                        f"[{section.name}] missing {len(missing)} index(es): "
                        f"{_format_ranges(missing)}",
                        doc=doc,
                        line=section.line,
                        section=section.name,
                    )

        if getattr(spec, "require_section", True):
            for index in sorted(numeric):
                entry = numeric[index]
                value = entry.value.strip()
                folded = value.casefold()
                if not folded or folded in sentinels:
                    continue
                if folded not in ctx.sections:
                    _emit(
                        report,
                        ruleset,
                        _WARN,
                        "registry/missing-section",
                        f"[{section.name}] value {value!r} has no matching section",
                        doc=doc,
                        line=entry.line,
                        section=section.name,
                        key=entry.key,
                        ref=value,
                    )


# ---------------------------------------------------------------------------
# reference checks
# ---------------------------------------------------------------------------


def _check_refs(ctx: Context, report: Report, ruleset: RuleSet) -> None:
    doc = ctx.rules
    sentinels = _norm_set(getattr(ruleset, "sentinels", ()))
    generic = _norm_set(getattr(ruleset, "generic_prereqs", ()))
    try:
        houses = {str(house).casefold() for house in ctx.houses()}
    except Exception:  # pragma: no cover - defensive
        houses = set()

    building_values = _registry_values(ctx, "BuildingTypes")
    superweapon_values = _registry_values(ctx, "SuperWeaponTypes")
    weapon_values = _registry_values(ctx, "WeaponTypes")
    warhead_values = _registry_values(ctx, "Warheads", "WarheadTypes")

    rules_sections = {section.name.casefold() for section in _sections(ctx.rules)}
    art_sections = {section.name.casefold() for section in _sections(ctx.art)}
    art_note_emitted = False

    for section in _sections(doc):
        for entry in section.entries:
            kind = _ref_kind(ruleset, entry.key.strip().casefold())
            if kind is None:
                continue
            for raw in entry.value.split(","):
                target = raw.strip()
                if not target:
                    continue
                folded = target.casefold()
                if folded in sentinels:
                    continue
                location = dict(
                    doc=doc,
                    line=entry.line,
                    section=section.name,
                    key=entry.key,
                    ref=target,
                )
                if kind in ("weapon", "warhead"):
                    code = "ref/weapon" if kind == "weapon" else "ref/warhead"
                    registered = weapon_values if kind == "weapon" else warhead_values
                    if folded not in ctx.sections:
                        _emit(
                            report,
                            ruleset,
                            _ERROR,
                            code,
                            f"{entry.key.strip()}: {kind} section {target!r} "
                            "does not exist",
                            **location,
                        )
                    elif registered and folded not in registered:
                        _emit(
                            report,
                            ruleset,
                            _WARN,
                            "ref/unregistered",
                            f"{entry.key.strip()}: {kind} {target!r} is not "
                            "listed in its registry",
                            **location,
                        )
                elif kind == "projectile":
                    if folded not in ctx.sections:
                        _emit(
                            report,
                            ruleset,
                            _ERROR,
                            "ref/projectile",
                            f"{entry.key.strip()}: projectile section {target!r} "
                            "does not exist",
                            **location,
                        )
                elif kind == "art":
                    if ctx.art is None:
                        if not art_note_emitted:
                            art_note_emitted = True
                            _emit(
                                report,
                                ruleset,
                                _NOTE,
                                "context/no-art",
                                "Image= references were not checked: no art "
                                "document was provided",
                                doc=doc,
                                line=entry.line,
                                section=section.name,
                                key=entry.key,
                            )
                        continue
                    if folded not in art_sections and folded not in rules_sections:
                        _emit(
                            report,
                            ruleset,
                            _WARN,
                            "ref/image",
                            f"{entry.key.strip()}: art section {target!r} was not "
                            "found in art or rules",
                            **location,
                        )
                elif kind == "dock":
                    if folded not in building_values:
                        _emit(
                            report,
                            ruleset,
                            _ERROR,
                            "ref/dock",
                            f"{entry.key.strip()}: dock {target!r} is not a "
                            "registered BuildingTypes value",
                            **location,
                        )
                elif kind == "superweapon":
                    if folded not in superweapon_values and folded not in ctx.sections:
                        _emit(
                            report,
                            ruleset,
                            _ERROR,
                            "ref/superweapon",
                            f"{entry.key.strip()}: superweapon {target!r} is not "
                            "registered and has no section",
                            **location,
                        )
                elif kind == "prerequisite":
                    if (
                        folded not in building_values
                        and folded not in ctx.sections
                        and folded not in generic
                    ):
                        _emit(
                            report,
                            ruleset,
                            _WARN,
                            "ref/prerequisite",
                            f"{entry.key.strip()}: prerequisite {target!r} is "
                            "neither a building, a section nor a generic "
                            "prerequisite",
                            **location,
                        )
                elif kind == "house":
                    if folded not in houses:
                        _emit(
                            report,
                            ruleset,
                            _WARN,
                            "ref/house",
                            f"{entry.key.strip()}: house {target!r} is not "
                            "declared",
                            **location,
                        )


# ---------------------------------------------------------------------------
# art coverage
# ---------------------------------------------------------------------------


def _check_art_coverage(ctx: Context, report: Report, ruleset: RuleSet) -> None:
    doc = ctx.rules
    if doc is None or ctx.art is None:
        return
    sentinels = _norm_set(getattr(ruleset, "sentinels", ()))
    art_sections = {section.name.casefold() for section in _sections(ctx.art)}
    rules_sections = {section.name.casefold() for section in _sections(doc)}

    for base in ("Vehicle", "Infantry", "Aircraft", "Building"):
        spec = _find_spec(ruleset, base + "Types") or _find_spec(ruleset, base)
        if spec is None:
            continue
        section = _spec_section(doc, spec)
        if section is None:
            continue
        for entry in section.entries:
            key = entry.key.strip()
            if not key.isdigit():
                continue
            type_name = entry.value.strip()
            folded = type_name.casefold()
            if not folded or folded in sentinels:
                continue
            image = type_name
            has_image = False
            type_section = _find_section(doc, type_name)
            if type_section is not None:
                image_entry = _find_entry(type_section, "Image")
                if image_entry is not None:
                    value = image_entry.value.strip()
                    if value:
                        image = value
                        has_image = True
            image_folded = image.casefold()
            if image_folded in sentinels:
                continue
            if image_folded in art_sections:
                continue
            # An explicit Image= may intentionally resolve to a rules section
            # for data packs that keep art aliases there; a type's own name
            # still needs a real art section.
            if has_image and image_folded in rules_sections:
                continue
            _emit(
                report,
                ruleset,
                _WARN,
                "art/missing",
                f"[{section.name}] {type_name!r} uses art section {image!r}, "
                "which is missing from art and rules",
                doc=doc,
                line=entry.line,
                section=section.name,
                key=entry.key,
                ref=image,
            )


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------


def check_rules(
    ctx: Context, report: Report, ruleset: RuleSet = DEFAULT_RULESET
) -> None:
    """Validate rules (and art) registries, references and art coverage."""

    if getattr(ctx, "rules", None) is None:
        return
    _check_registries(ctx, report, ruleset)
    _check_refs(ctx, report, ruleset)
    _check_art_coverage(ctx, report, ruleset)
