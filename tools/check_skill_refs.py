# -*- coding: utf-8 -*-
"""Guard the skill docs against phase pollution and reference drift.

The skills under ``.dsh/skills`` are cold-start instructions, not a diary:
a stage-title heading or a frozen stage date ages into a lie, and a
``path:line`` citation that no longer resolves sends the next run to the wrong
place.  Both are cheap to check and expensive to notice by hand.

Scanned: every ``*.md`` and ``*.toml`` under the skills root (``data/`` is a
gitignored snapshot, ``scripts/`` is code -- neither is prose).

Checked:

* forbidden markers (phase titles/dates, scratch paths, stale eval names,
  unverified-run claims, R1-R4 direction labels);
* every ``path:line`` / ``path:line-line`` reference: the file resolves from
  the repo root, the referring file's directory, the skill root, or the
  skill's own ``data/``; the line range is inside the file.  Absolute paths
  outside the repo are machine-local upstream checkouts, so they are checked
  only when present, never as a failure;
* canonical commands still appear (rules/art gates stay separate, the shared
  builder/map tools are still named the same way);
* a ``PLAN:`` reference needs a matching ``PLAN =`` definition.

Exit codes: 0 clean, 1 violations, 2 usage/IO error.

    python tools/check_skill_refs.py
    python tools/check_skill_refs.py --skills .dsh/skills --selftest
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SKILLS = REPO / ".dsh" / "skills"

#: ``(pattern, why)``.  Keep the list narrow: every entry is something that was
#: actually written once and had to be cleaned up by hand.
FORBIDDEN = (
    (r"阶段\s*[123]", "阶段编号标题（改用 docs/phase*.md 文件名，不写「阶段 N」）"),
    (r"phase[123]", "phase 编号（同上）"),
    (r"2026-12-0", "阶段冻结日期（会过期，引用文档而非日期）"),
    (r"\.local/", ".local/ 临时路径（运行时路径不得进文档）"),
    (r"\.research_ra2_ai", ".research_ra2_ai 历史记录路径（改用仓库内正式文档）"),
    (r"tmp-skill", "tmp-skill 临时产物名"),
    (r"stage2-eval", "stage2-eval 已废弃评测名"),
    (r"v[34]\s*实机", "v3/v4 实机口径（未验证的实机结论不得写成事实）"),
    (r"R[1-4]\s*[：:（(]", "R1-R4 方向标签（按规则语义描述，不按轮次）"),
)
FORBIDDEN = tuple((re.compile(pat, re.IGNORECASE if "phase" in pat else 0), why)
                  for pat, why in FORBIDDEN)

#: Commands the docs must keep naming.  ``--profile rules``/``--profile art``
#: stay separate: a merged ``--profile rules,art`` silently means "no profile".
CANONICAL = (
    "--profile rules", "--profile art", "build_mass_skirmish.py",
    "addtrigger", "map_edit.py info", "--fail-on error",
)
MERGED_PROFILE = re.compile(r"--profile\s+[\"']?(?:rules|art)\s*,\s*(?:rules|art)")

REF = re.compile(
    r"(?P<path>(?:[A-Za-z]:)?[A-Za-z0-9_./\\-]*\.(?:py|md|toml|yrm|ini))"
    r":(?P<start>\d+)(?:-(?P<end>\d+))?")
PLAN_USE = re.compile(r"PLAN\s*:")
PLAN_DEF = re.compile(r"PLAN\s*=")
SKIP_DIRS = {"data", "scripts"}


def is_doc(path: Path, root: Path) -> bool:
    rel = path.relative_to(root)
    if any(part in SKIP_DIRS for part in rel.parts):
        return False
    return path.suffix.lower() in {".md", ".toml"}


def iter_docs(root: Path):
    for path in sorted(root.rglob("*")):
        if path.is_file() and is_doc(path, root):
            yield path


def line_count(path: Path) -> int:
    return len(path.read_bytes().splitlines())


def resolve_ref(raw: str, containing: Path, repo: Path, skills_root: Path):
    """Return ``(path, None)`` or ``(None, reason)`` for one relative ref.

    Tried in order: repo-root relative, the referring file's directory, the
    skill root, then the skill's ``data/`` tree (bare ``rulesmd.ini:998`` style
    citations live there).  An absolute path outside the repo is returned as a
    path only when it exists; callers treat a miss as machine-local.
    """
    if raw.startswith(("http://", "https://")):
        return None, "url"
    candidate = Path(raw)
    if candidate.is_absolute():
        return (candidate, None) if candidate.is_file() else (None, "external")
    rel = raw.replace("\\", "/")
    try:
        skill_parts = containing.relative_to(skills_root).parts
    except ValueError:
        skill_parts = ()
    groups = [
        [repo / rel],
        [containing.parent / rel],
    ]
    snapshot_missing = False
    if len(skill_parts) >= 2:
        groups.append([skills_root / skill_parts[0] / rel])
        data = skills_root / skill_parts[0] / "data"
        if data.is_dir():
            groups.append(sorted(data.rglob(Path(rel).name)))
        else:
            snapshot_missing = True
    for group in groups:
        hits = [hit for hit in group if hit.is_file()]
        if hits:
            return hits[0], None
    # ``data/`` is a gitignored local snapshot: a bare ``rulesmd.ini:998`` or a
    # ``data/...`` citation cannot resolve on a fresh clone, which is a missing
    # input, not a drift.  On a machine with the snapshot the normal check runs.
    if snapshot_missing and ("/" not in rel or rel.startswith("data/")):
        return None, "snapshot"
    return None, "missing"


def scan(repo: Path, skills_root: Path):
    """Return ``(violations, notes)``; a violation is ``(rel, line, code, msg)``."""
    violations, notes = [], []
    docs = list(iter_docs(skills_root))
    checked_refs = 0
    plan_hit = None
    plan_defined = False
    all_text = []
    for path in docs:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print("读取失败 %s：%s" % (path, exc), file=sys.stderr)
            raise SystemExit(2) from exc
        rel = path.relative_to(skills_root).as_posix()
        all_text.append(text)
        for lineno, line in enumerate(text.splitlines(), 1):
            for pattern, why in FORBIDDEN:
                match = pattern.search(line)
                if match:
                    violations.append(
                        (rel, lineno, "forbidden",
                         "禁词 %r：%s" % (match.group(0), why)))
            if plan_hit is None:
                match = PLAN_USE.search(line)
                if match:
                    plan_hit = (rel, lineno, line.strip())
            if PLAN_DEF.search(line):
                plan_defined = True
            for match in REF.finditer(line):
                target, reason = resolve_ref(match.group("path"),
                                             skills_root / rel, repo,
                                             skills_root)
                if reason == "url":
                    continue
                checked_refs += 1
                if target is None:
                    if reason == "external":
                        notes.append("%s:%d: 外部引用跳过（本机无此 checkout）%s"
                                     % (rel, lineno, match.group("path")))
                        continue
                    if reason == "snapshot":
                        notes.append("%s:%d: data 快照缺失，引用跳过 %s"
                                     % (rel, lineno, match.group("path")))
                        continue
                    violations.append(
                        (rel, lineno, "ref",
                         "引用不存在：%s" % match.group("path")))
                    continue
                start = int(match.group("start"))
                end = int(match.group("end") or start)
                total = line_count(target)
                if end < start or end > total:
                    violations.append(
                        (rel, lineno, "ref",
                         "行号越界：%s:%d-%d（文件共 %d 行）"
                         % (match.group("path"), start, end, total)))
    joined = "\n".join(all_text)
    for literal in CANONICAL:
        if literal not in joined:
            violations.append(("(canonical)", 0, "canonical",
                               "canonical 命令缺失：%r" % literal))
    match = MERGED_PROFILE.search(joined)
    if match:
        violations.append(("(canonical)", 0, "canonical",
                           "rules/art profile 被合并：%r" % match.group(0)))
    if plan_hit and not plan_defined:
        violations.append(
            (plan_hit[0], plan_hit[1], "plan",
             "PLAN: 无定义（需要 PLAN = ...）：%s" % plan_hit[2][:60]))
    notes.append("扫描 %d 个文档、%d 个 path:line 引用" % (len(docs), checked_refs))
    return violations, notes


def report(repo: Path, skills_root: Path) -> int:
    violations, notes = scan(repo, skills_root)
    for rel, lineno, _code, message in violations:
        print("%s:%d: %s" % (rel, lineno, message) if lineno
              else "%s: %s" % (rel, message))
    for note in notes:
        print("note: " + note)
    print("violations: %d" % len(violations))
    return 1 if violations else 0


def _selftest() -> int:
    """Synthetic trees: forbidden hits, bad refs, legal refs, canonical, PLAN."""
    def build(root: Path, body: str) -> tuple:
        repo = root / "repo"
        skills = repo / ".dsh" / "skills" / "demo"
        skills.mkdir(parents=True, exist_ok=True)
        (repo / "tools").mkdir(parents=True, exist_ok=True)
        (repo / "tools" / "ok.py").write_text("l1\nl2\nl3\n", encoding="utf-8")
        (skills / "SKILL.md").write_text(body, encoding="utf-8")
        return repo, repo / ".dsh" / "skills"

    good = "\n".join([
        "canonical: --profile rules --profile art build_mass_skirmish.py",
        "addtrigger map_edit.py info --fail-on error",
        "ref: tools/ok.py:2-3",
        "",
    ])
    failures = []
    with tempfile.TemporaryDirectory() as raw_tmp:
        root = Path(raw_tmp)
        repo, skills = build(root / "good", good)
        found, _notes = scan(repo, skills)
        if found:
            failures.append("合法文档被判违规：%r" % (found,))

        bad_lines = [
            "阶段 2 回灌",
            "Phase2 backfill",
            "2026-12-02",
            ".local/tmp/x",
            ".research_ra2_ai/tmp",
            "tmp-skill",
            "stage2-eval",
            "v4 实机通过",
            "R2：方向标签",
            "tools/ok.py:9",
            "tools/nope.py:1",
            "PLAN: 后续处理",
        ]
        repo, skills = build(root / "bad", good + "\n".join(bad_lines) + "\n")
        found, _notes = scan(repo, skills)
        codes = [code for _rel, _lineno, code, _msg in found]
        reasons = [msg for _rel, _lineno, code, msg in found if code == "forbidden"]
        if codes.count("forbidden") != len(FORBIDDEN):
            failures.append("禁词未全命中：forbidden=%d 期望 %d（%s）"
                            % (codes.count("forbidden"), len(FORBIDDEN), reasons))
        if codes.count("ref") != 2:
            failures.append("引用检查期望 2 条违规，实得 %d：%r"
                            % (codes.count("ref"), found))
        if "plan" not in codes:
            failures.append("PLAN: 未定义没有被抓到")

        repo, skills = build(root / "plan-ok", good + "PLAN:\nPLAN = 本页维护者\n")
        found, _notes = scan(repo, skills)
        if any(code == "plan" for _rel, _lineno, code, _msg in found):
            failures.append("PLAN: 已定义仍被判违规")

        repo, skills = build(root / "canonical", "没有命令\n")
        found, _notes = scan(repo, skills)
        if not any(code == "canonical" for _rel, _lineno, code, _msg in found):
            failures.append("canonical 缺失没有被抓到")

    if failures:
        for item in failures:
            print("[FAIL] " + item)
        print("selftest FAIL")
        return 1
    print("selftest PASS")
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Skill 文档防污染 / 防引用漂移门禁。")
    parser.add_argument("--skills", default=str(DEFAULT_SKILLS),
                        help="skills 根目录（默认 .dsh/skills）")
    parser.add_argument("--selftest", action="store_true",
                        help="用合成文档跑正反例")
    args = parser.parse_args(argv)
    if args.selftest:
        return _selftest()
    skills_root = Path(args.skills).resolve()
    if not skills_root.is_dir():
        print("skills 目录不存在：%s" % skills_root, file=sys.stderr)
        return 2
    try:
        repo = (skills_root.parent.parent
                if skills_root.parent.name == ".dsh" else REPO)
        return report(repo, skills_root)
    except OSError as exc:
        print("读取失败：%s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
