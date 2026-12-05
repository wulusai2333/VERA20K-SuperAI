# -*- coding: utf-8 -*-
"""Shared static validator for YR / VERA20K INI and map files."""
from __future__ import annotations

from .api import validate_documents, validate_paths
from .context import Context, classify_document, load_context
from .model import Entry, IniDocument, Section, parse_ini, parse_text
from .problems import Problem, Report, Severity, ValidationError
from .spec import DEFAULT_RULESET, RegistrySpec, RuleSet

__all__ = [
    "Context",
    "DEFAULT_RULESET",
    "Entry",
    "IniDocument",
    "Problem",
    "RegistrySpec",
    "Report",
    "RuleSet",
    "Section",
    "Severity",
    "ValidationError",
    "classify_document",
    "load_context",
    "parse_ini",
    "parse_text",
    "validate_documents",
    "validate_paths",
]
