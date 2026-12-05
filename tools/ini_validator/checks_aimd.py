# -*- coding: utf-8 -*-
"""AIMD four-level chain checks: triggers, teams, task forces, scripts."""
from __future__ import annotations

import re

from .context import Context
from .model import Section
from .problems import Problem, Report, Severity
from .spec import DEFAULT_RULESET, RuleSet

_MASK = re.compile(r"^[0-9a-fA-F]{64}$")
_REQUIRED = ("TeamTypes", "TaskForces", "ScriptTypes", "AITriggerTypes")


def _tokens(entry) -> list[str]:
    return [token.strip() for token in entry.value.split(",")]


def _names(section: Section | None) -> list[str]:
    if section is None:
        return []
    return [entry.value for entry in section.entries if entry.key.isdigit() and entry.value]


def _check_registry(context: Context, report: Report, name: str) -> set[str]:
    aimd = context.aimd
    section = aimd.section(name)
    if section is None:
        return set()
    index_line: dict[int, int] = {}
    value_line: dict[str, int] = {}
    names: set[str] = set()
    for entry in section.entries:
        if not entry.key.isdigit():
            report.add(Problem(Severity.WARN, "aimd/non-numeric",
                               "registry key is not an integer",
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key))
            continue
        index = int(entry.key)
        if index in index_line:
            report.add(Problem(Severity.ERROR, "aimd/duplicate-index",
                               "index %d appears at lines %d and %d"
                               % (index, index_line[index], entry.line),
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key, ref=str(index)))
        else:
            index_line[index] = entry.line
        folded = entry.value.casefold()
        if not folded:
            continue
        if folded in value_line:
            report.add(Problem(Severity.ERROR, "aimd/duplicate-name",
                               "name %r also appears at line %d" % (entry.value, value_line[folded]),
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key, ref=entry.value))
        else:
            value_line[folded] = entry.line
        names.add(folded)
        if aimd.section(entry.value) is None:
            report.add(Problem(Severity.ERROR, "aimd/missing-section",
                               "registered name %r has no section" % entry.value,
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key, ref=entry.value))
    return names


def _check_triggers(context: Context, report: Report, team_names: set[str]) -> set[str]:
    aimd = context.aimd
    section = aimd.section("AITriggerTypes")
    if section is None:
        return set()
    key_line: dict[str, int] = {}
    team_refs: set[str] = set()
    know_types = context.rules is not None
    for entry in section.entries:
        folded = entry.key.casefold()
        if folded in key_line:
            report.add(Problem(Severity.ERROR, "aimd/duplicate-name",
                               "trigger key also appears at line %d" % key_line[folded],
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key))
        else:
            key_line[folded] = entry.line

        tokens = _tokens(entry)
        if len(tokens) != 18:
            report.add(Problem(Severity.ERROR, "aimd/trigger-fields",
                               "trigger row has %d fields, expected 18" % len(tokens),
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key))
            continue

        name = tokens[0]
        if not name:
            report.add(Problem(Severity.ERROR, "aimd/bad-field",
                               "trigger name is empty",
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key))

        team = tokens[1]
        team_refs.add(team.casefold())
        if team.casefold() not in team_names:
            report.add(Problem(Severity.ERROR, "aimd/unknown-team",
                               "Team1 %r is not registered" % team,
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key, ref=team))

        if not _MASK.match(tokens[6]):
            report.add(Problem(Severity.ERROR, "aimd/bad-field",
                               "mask is not 64 hex characters",
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key, ref=tokens[6]))
        for label, index in (("condition", 4), ("side", 12)):
            try:
                int(tokens[index])
            except ValueError:
                report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                   "%s %r is not an integer" % (label, tokens[index]),
                                   path=aimd.path, line=entry.line,
                                   section=section.name, key=entry.key))
        try:
            float(tokens[7])
        except ValueError:
            report.add(Problem(Severity.ERROR, "aimd/bad-field",
                               "weight %r is not a number" % tokens[7],
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key))
        flags = tokens[15:18]
        if any(flag not in ("0", "1") for flag in flags):
            report.add(Problem(Severity.WARN, "aimd/bad-field",
                               "difficulty flags must be 0/1, got %r" % ",".join(flags),
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key))
        obj = tokens[5].strip()
        if (know_types and obj and obj.casefold() not in context.type_names()
                and obj.casefold() not in context.sections
                and obj.casefold() not in ("<none>", "none")):
            report.add(Problem(Severity.WARN, "aimd/unknown-object",
                               "object %r is not a registered type" % obj,
                               path=aimd.path, line=entry.line,
                               section=section.name, key=entry.key, ref=obj))
    return team_refs


def _check_teams(context: Context, report: Report, team_names: set[str],
                 tf_names: set[str], script_names: set[str]) -> tuple[set[str], set[str]]:
    aimd = context.aimd
    tf_refs: set[str] = set()
    script_refs: set[str] = set()
    know_types = context.rules is not None
    type_names = context.type_names() if know_types else set()
    for team in sorted(team_names):
        section = aimd.section(team)
        if section is None:
            continue
        taskforce = section.get("TaskForce")
        if not taskforce:
            report.add(Problem(Severity.ERROR, "aimd/unknown-taskforce",
                               "TeamType has no TaskForce",
                               path=aimd.path, line=section.line, section=section.name))
        else:
            tf_refs.add(taskforce.casefold())
            if taskforce.casefold() not in tf_names:
                report.add(Problem(Severity.ERROR, "aimd/unknown-taskforce",
                                   "TaskForce %r is not registered" % taskforce,
                                   path=aimd.path, line=section.line,
                                   section=section.name, ref=taskforce))
        script = section.get("Script")
        if not script:
            report.add(Problem(Severity.ERROR, "aimd/unknown-script",
                               "TeamType has no Script",
                               path=aimd.path, line=section.line, section=section.name))
        else:
            script_refs.add(script.casefold())
            if script.casefold() not in script_names:
                report.add(Problem(Severity.ERROR, "aimd/unknown-script",
                                   "Script %r is not registered" % script,
                                   path=aimd.path, line=section.line,
                                   section=section.name, ref=script))
        max_raw = section.get("Max")
        if max_raw is None:
            report.add(Problem(Severity.ERROR, "aimd/bad-field",
                               "TeamType has no Max",
                               path=aimd.path, line=section.line, section=section.name))
        else:
            try:
                max_value = int(max_raw)
            except ValueError:
                report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                   "Max %r is not an integer" % max_raw,
                                   path=aimd.path, line=section.line, section=section.name))
            else:
                if max_value <= 0:
                    report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                       "Max must be positive, got %d" % max_value,
                                       path=aimd.path, line=section.line, section=section.name))

    no_rules_note = False
    for taskforce in sorted(tf_names):
        section = aimd.section(taskforce)
        if section is None:
            continue
        for entry in section.entries:
            if not entry.key.isdigit():
                continue
            tokens = _tokens(entry)
            if len(tokens) < 2:
                report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                   "TaskForce row needs count,unit",
                                   path=aimd.path, line=entry.line,
                                   section=section.name, key=entry.key))
                continue
            try:
                count = int(tokens[0])
            except ValueError:
                report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                   "unit count %r is not an integer" % tokens[0],
                                   path=aimd.path, line=entry.line,
                                   section=section.name, key=entry.key))
                count = 0
            if count <= 0:
                report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                   "unit count must be positive",
                                   path=aimd.path, line=entry.line,
                                   section=section.name, key=entry.key))
            unit = tokens[1].strip()
            if not unit or unit.casefold() in ("none", "<none>"):
                continue
            if not know_types:
                if not no_rules_note:
                    no_rules_note = True
                    report.add(Problem(Severity.NOTE, "context/no-rules",
                                       "no rules document supplied; TaskForce units were not resolved",
                                       path=aimd.path, line=section.line, section=section.name))
                continue
            if unit.casefold() not in type_names:
                report.add(Problem(Severity.ERROR, "aimd/unknown-unit",
                                   "unit %r is not a registered type" % unit,
                                   path=aimd.path, line=entry.line,
                                   section=section.name, key=entry.key, ref=unit))

    for script in sorted(script_names):
        section = aimd.section(script)
        if section is None:
            continue
        for entry in section.entries:
            if not entry.key.isdigit():
                continue
            tokens = _tokens(entry)
            if not tokens:
                continue
            try:
                int(tokens[0])
            except ValueError:
                report.add(Problem(Severity.ERROR, "aimd/bad-field",
                                   "script action %r is not an integer" % tokens[0],
                                   path=aimd.path, line=entry.line,
                                   section=section.name, key=entry.key))
    return tf_refs, script_refs


def _orphan_note(report: Report, aimd, label: str, known: set[str], refs: set[str]) -> None:
    missing = sorted(known - refs)
    if not missing:
        return
    preview = ", ".join(missing[:5])
    if len(missing) > 5:
        preview += "..."
    report.add(Problem(Severity.NOTE, "aimd/orphan",
                       "%d %s not referenced: %s" % (len(missing), label, preview),
                       path=aimd.path, line=1))


def check_aimd(context: Context, report: Report,
               ruleset: RuleSet = DEFAULT_RULESET) -> None:
    aimd = context.aimd
    if aimd is None:
        return
    for name in _REQUIRED:
        if not aimd.has(name):
            report.add(Problem(Severity.ERROR, "aimd/missing-section",
                               "missing [%s]" % name,
                               path=aimd.path, line=1))
    team_names = _check_registry(context, report, "TeamTypes")
    tf_names = _check_registry(context, report, "TaskForces")
    script_names = _check_registry(context, report, "ScriptTypes")
    team_refs = _check_triggers(context, report, team_names)
    tf_refs, script_refs = _check_teams(context, report, team_names, tf_names, script_names)
    _orphan_note(report, aimd, "TeamTypes", team_names, team_refs)
    _orphan_note(report, aimd, "TaskForces", tf_names, tf_refs)
    _orphan_note(report, aimd, "ScriptTypes", script_names, script_refs)
