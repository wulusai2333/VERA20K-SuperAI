# -*- coding: utf-8 -*-
"""Orchestration: turn documents or paths into one report."""
from __future__ import annotations

from pathlib import Path

from .context import Context, classify_document, load_context
from .model import IniDocument, parse_text
from .problems import Report, ValidationError
from .spec import DEFAULT_RULESET, RuleSet

_ROLES = ("rules", "art", "aimd", "map", "generic")


def _role_for(document: IniDocument, profile: str) -> str:
    if profile in _ROLES:
        return profile
    return classify_document(document)


def validate_documents(documents, *, profile: str = "auto", fail_on: str = "error",
                       ruleset: RuleSet | None = None,
                       severity=None, roles=None) -> Report:
    docs = list(documents)
    if not docs:
        raise ValidationError("no documents to validate")
    ruleset = ruleset or DEFAULT_RULESET
    role_map = dict(roles or {})
    report = Report(profile=profile, files=[document.path for document in docs],
                    fail_on=fail_on)
    context = Context(docs=docs)

    for document in docs:
        key = str(document.path)
        role = role_map.get(key) or _role_for(document, profile)
        role_map[key] = role
        context.roles[key] = role
        if role == "rules":
            if context.rules is not None and context.rules is not document:
                raise ValidationError("more than one rules document")
            context.rules = document
        elif role == "art":
            if context.art is not None and context.art is not document:
                raise ValidationError("more than one art document")
            context.art = document
        elif role == "aimd":
            if context.aimd is not None and context.aimd is not document:
                raise ValidationError("more than one aimd document")
            context.aimd = document
        elif role == "map":
            context.maps.append(document)

    from .checks_structure import check_document

    for document in docs:
        check_document(document, role_map[str(document.path)], report, ruleset)

    if context.rules is not None or context.art is not None:
        from . import checks_rules
        checks_rules.check_rules(context, report, ruleset)
    if context.aimd is not None:
        from . import checks_aimd
        checks_aimd.check_aimd(context, report, ruleset)
    if context.maps:
        from . import checks_map
        for document in context.maps:
            checks_map.check_map(context, report, ruleset, document)

    report.apply_severity(ruleset.severity)
    report.apply_severity(severity)
    return report


def validate_text(text: str, *, path: str = "<memory>", profile: str = "map",
                  role: str | None = None, ruleset: RuleSet | None = None,
                  severity=None) -> Report:
    """Validate one in-memory document; no file is read.

    Defaults to ``profile="map"`` because the main caller is a map gate that
    has already decoded a ``.yrm`` to text (e.g. from an archive).
    """
    return validate_texts([(text, path, role)], profile=profile,
                          ruleset=ruleset, severity=severity)


def validate_texts(documents, *, profile: str = "auto", fail_on: str = "error",
                   ruleset: RuleSet | None = None, severity=None) -> Report:
    """Validate ``(text, path, role)`` triples with the normal orchestration.

    ``role`` may be ``None`` so the usual name/section classification applies.
    Building documents here keeps every check identical to the file entry
    point; only the input source differs.
    """
    docs: list[IniDocument] = []
    roles: dict[str, str] = {}
    for item in documents:
        try:
            text, path, role = item
        except (TypeError, ValueError) as exc:
            raise ValidationError(
                "validate_texts expects (text, path, role) triples"
            ) from exc
        document = parse_text(text, path)
        docs.append(document)
        if role:
            roles[str(document.path)] = role
    if not docs:
        raise ValidationError("no documents to validate")
    return validate_documents(docs, profile=profile, fail_on=fail_on,
                              ruleset=ruleset, severity=severity, roles=roles)


def validate_paths(paths, *, profile: str = "auto", fail_on: str = "error",
                   ruleset: RuleSet | None = None, severity=None,
                   as_role: str | None = None) -> Report:
    context = load_context(paths, profile=profile, as_role=as_role)
    return validate_documents(context.docs, profile=profile, fail_on=fail_on,
                              ruleset=ruleset, severity=severity,
                              roles=context.roles)
