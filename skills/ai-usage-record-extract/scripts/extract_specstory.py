#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extract structured data from SpecStory history markdown for ai-usage-record-extract.

Usage:
  python extract_specstory.py <specstory.md> [--folder NAME] [--repo-root PATH]
"""

from __future__ import print_function, unicode_literals

import argparse
import io
import json
import os
import re
import shutil
import sys


def dump_json(obj, path):
    """Write JSON as UTF-8 on both Python 2.7 and 3.

    Python 2's built-in open() has no encoding kwarg and io.open() text
    streams reject byte strings, so serialize to a unicode string first.
    """
    data = json.dumps(obj, ensure_ascii=False, indent=2)
    if isinstance(data, bytes):  # py2: dumps returns str when all-ascii
        data = data.decode("utf-8")
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(data)

# Harness path prefixes (repo-relative, forward slashes)
# Covers both Cursor (.cursor/) and Claude Code (.claude/) harness layouts.
HARNESS_PREFIXES = (
    "docs/superpowers/specs/",
    "docs/superpowers/knowhow/",
    "docs/superpowers/",
    ".cursor/skills/",
    ".cursor/rules/",
    ".cursor/agents/",
    ".claude/skills/",
    ".claude/agents/",
    ".claude/commands/",
    ".kiro/steering/",
)

WRITE_TOOL_NAMES = frozenset({
    # Cursor
    "edit_file_v2",
    "write",
    "StrReplace",
    "search_replace",
    "apply_patch",
    # Claude Code
    "Write",
    "Edit",
    "MultiEdit",
    "NotebookEdit",
})

# User / Agent markers. Cursor emits bare `_**User**_`; Claude Code appends a
# timestamp / model, e.g. `_**User (2026-06-25 08:53:19Z)**_` and
# `_**Agent (claude-sonnet-4-6 2026-06-25 08:53:22Z)**_`.
USER_MARKER = re.compile(r"^_?\*\*User\b[^*]*\*\*_\s*$", re.MULTILINE)
AGENT_MARKER = re.compile(r"^_?\*\*Agent\b[^*]*\*\*_\s*$", re.MULTILINE)
TOOL_USE_BLOCK = re.compile(
    r"<tool-use\b[^>]*>.*?</tool-use>",
    re.DOTALL | re.IGNORECASE,
)
THINKING_BLOCK = re.compile(
    r"<think>.*?</think>",
    re.DOTALL | re.IGNORECASE,
)
TOOL_NAME_ATTR = re.compile(r'data-tool-name="([^"]+)"', re.IGNORECASE)
EDIT_FILE_LINE = re.compile(
    r"Edit file:\s*(.+?)(?:</summary>|$)",
    re.IGNORECASE,
)
# Claude Code write/edit tool RESULT text carries the absolute path (Cursor put
# it in an `Edit file:` summary line; Claude Code does not):
#   File created successfully at: <abs-path>\CLAUDE.md (file state ...)
#   The file <abs-path>\.claude\skills\x\SKILL.md has been updated successfully.
CLAUDE_CREATE_RESULT = re.compile(
    r"File created successfully at:\s*(.+?)(?:\s*\(file state|\s*$)",
    re.IGNORECASE | re.MULTILINE,
)
CLAUDE_UPDATE_RESULT = re.compile(
    r"The file\s+(.+?)\s+has been (?:created|updated) successfully",
    re.IGNORECASE,
)
READ_SKILL_PATH = re.compile(
    r"\.(?:cursor|claude)[/\\]skills[/\\]([^/\\]+)",
    re.IGNORECASE,
)

# Claude Code slash-command machinery. A custom-skill invocation renders as a
# `<command-name>` block immediately followed by a separate User block that
# begins `Base directory for this skill:` and ends with `ARGUMENTS: <args>`.
# Built-in commands (/model, /clear, /resume, ...) are followed instead by
# `<local-command-stdout>` / `<local-command-caveat>` and carry no agent work.
COMMAND_NAME_RE = re.compile(r"<command-name>\s*(/[\w-]+)\s*</command-name>", re.IGNORECASE)
COMMAND_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.IGNORECASE | re.DOTALL)
LOCAL_CMD_RE = re.compile(r"<local-command-(?:stdout|caveat)>", re.IGNORECASE)
SKILL_BODY_RE = re.compile(r"Base directory for this skill\s*:", re.IGNORECASE)
ARGUMENTS_RE = re.compile(r"^ARGUMENTS:\s*(.*)$", re.MULTILINE)
CONTEXT_USAGE_RE = re.compile(r"^#{1,3}\s+Context Usage\b", re.IGNORECASE | re.MULTILINE)
INTERRUPT_RE = re.compile(r"^\[Request interrupted by user\]?\s*$", re.IGNORECASE | re.MULTILINE)
NO_RESPONSE_RE = re.compile(r"^No response requested\.?\s*$", re.MULTILINE)
# Auto-compact summary injected by the harness, not a genuine user prompt.
COMPACT_RE = re.compile(r"This session is being continued from a previous conversation", re.IGNORECASE)
SLASH_COMMAND = re.compile(r"(?:^|\s)(/[\w-]+)")
SPECSTORY_FILENAME = re.compile(
    r"^(\d{4}-\d{2}-\d{2})_\d{2}-\d{2}-\d{2}Z-(.+)\.md$",
    re.IGNORECASE,
)
# Claude Code often writes timestamp-only filenames with no topic slug,
# e.g. `2026-06-25_08-53-19Z.md`. Keep the time to avoid same-day collisions.
SPECSTORY_FILENAME_NOTOPIC = re.compile(
    r"^(\d{4}-\d{2}-\d{2})_(\d{2}-\d{2}-\d{2}Z)\.md$",
    re.IGNORECASE,
)

# Mid-process lines to strip from Agent 回覆 (keep contextual openers like「先讀 brainstorming…」)
PROGRESS_LINE = re.compile(
    r"^("
    r"Timed out after \d+s"
    r"|正在(讀取|更新|實作|撰寫|探索|檢查|依)"
    r"|先查看.+再更新"
    r"|採用 Subagent-Driven Development 執行計畫"
    r"|讀取 implementer 提示"
    r"|正在實作 Task"
    r"|8 項測試通過。正在更新"
    r"|.+。正在更新 `.+` 的完成狀態"
    r"|The model provided an ambiguous search string to replace"
    r")",
    re.UNICODE,
)

SUBAGENT_NAMES = (
    "code-reviewer",
    "explore",
    "generalPurpose",
    "shell",
    "bugbot",
    "security-review",
    "subagent-driven-development",
)

SHELL_TOOL_NAMES = frozenset({
    "run_terminal_cmd",
    "shell",
    "Shell",
    "run_terminal_command",
    "run_terminal_command_v2",  # Cursor
    "Bash",  # Claude Code
    "PowerShell",  # Claude Code (Windows)
    "powershell",
})

# Read-type tools whose blocks may legitimately reference a skill path. Excludes
# WebFetch / WebSearch whose body is EXTERNAL document content (a fetched page may
# quote `.claude/skills/<example>` strings that are NOT skills this session used).
READ_TOOL_NAMES = frozenset({
    "Read",            # Claude Code
    "read_file",
    "read_file_v2",    # Cursor
})

# A real skill directory name: a single lowercase slug, no spaces/backticks/punctuation.
VALID_SKILL_SLUG = re.compile(r"^[a-z][a-z0-9-]{1,60}$")

# Skill-tool load: `<tool-use data-tool-name="Skill">` body carries `skill: `name``.
SKILL_LOAD_RE = re.compile(
    r"skill\s*:\s*[`'\"]?([a-z][a-z0-9-]{1,60})[`'\"]?",
    re.IGNORECASE,
)

# Skills whose READ marks the end of brainstorming Q&A (spec/design authoring begins).
CONVERGE_SKILLS = frozenset({
    "writing-sysdesign",
    "writing-tasks",
    "spec-scan",
    "executing-plans",
})

TASK_TOOL_NAMES = frozenset({
    "Task",
    "task",
    "mcp_task",
    "Agent",  # Claude Code subagent dispatch
})


REDACTED = "<REDACTED>"
PEM_BLOCK = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.DOTALL,
)
BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE)
# Lines mentioning a credential get their quoted/assigned secret-looking values scrubbed.
SECRET_KEYWORD = re.compile(
    r"password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key"
    r"|client[_-]?secret|private[_-]?key|credential|帳密|密碼|金鑰",
    re.IGNORECASE,
)
# Key=value / key:value where the key names a credential — redact ONLY the bound
# value (so a sibling field like GtDeviceID on the same dict/log line is untouched).
KV_SECRET = re.compile(
    r"(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key"
    r"|client[_-]?secret|private[_-]?key)"      # 1: credential key
    r"([\"'`\s]*[:=][\"'`\s]*)"                  # 2: separator (quotes/space + :/=)
    r"([^\s\"'`,;{}()\[\]]+)",                   # 3: the value token
    re.IGNORECASE,
)
# Strong password-context words that justify a looser scrub on PROSE lines
# (e.g. 「帳密（user / pass）」). Deliberately excludes bare "token", which appears
# in lots of non-secret prose ("bot token 有效", "dev_token field").
STRONG_SECRET_KEYWORD = re.compile(
    r"password|passwd|pwd|secret|api[_-]?key|access[_-]?key"
    r"|client[_-]?secret|private[_-]?key|credential|帳密|密碼|金鑰",
    re.IGNORECASE,
)


def _is_secretish(tok):
    """A generated-secret-looking token: mixed letters+digits, length >= 8.

    Excludes plain words (`enabled`, `password`) and pure numbers (version
    strings, game ids) so legitimate content survives.
    """
    if len(tok) < 8:
        return False
    has_digit = any(c.isdigit() for c in tok)
    has_alpha = any(c.isalpha() for c in tok)
    return has_digit and has_alpha


def redact_secrets(text):
    """Redact passwords / tokens / private keys. Returns (text, count).

    Two precise passes — avoids the over-redaction trap where one credential
    keyword on a big single-line dict/log (e.g. `dev_token`) nukes every sibling
    field (`GtDeviceID`, `sys_ver`, `resolution`):

      1. Key-binding: redact ONLY the value bound to a credential key
         (`password=...`, `'api_key': '...'`) — siblings untouched.
      2. Loose prose: only when a STRONG password word (password/帳密/密碼/secret…,
         NOT bare "token") appears on an UNSTRUCTURED line (no `{`, few `:`/`=`),
         scrub quoted/backtick secret-looking tokens (handles 「帳密（user / pass）」).
    PEM private-key blocks and Bearer tokens are always scrubbed.
    """
    if not text:
        return text, 0
    count = [0]

    def _pem(m):
        count[0] += 1
        return "-----BEGIN PRIVATE KEY-----\n" + REDACTED + "\n-----END PRIVATE KEY-----"

    text = PEM_BLOCK.sub(_pem, text)

    def _bearer(m):
        count[0] += 1
        return m.group(1) + REDACTED

    text = BEARER_RE.sub(_bearer, text)

    def _kv(m):
        if _is_secretish(m.group(3)):
            count[0] += 1
            return m.group(1) + m.group(2) + REDACTED
        return m.group(0)

    def _quoted(m):
        if _is_secretish(m.group(2)):
            count[0] += 1
            return m.group(1) + REDACTED + m.group(3)
        return m.group(0)

    out_lines = []
    for line in text.split("\n"):
        # Pass 1: key-bound value (precise; safe on structured dict/log lines).
        line = KV_SECRET.sub(_kv, line)
        # Pass 2: loose scrub only on unstructured prose with a strong password word.
        structured = ("{" in line) or ((line.count(":") + line.count("=")) > 2)
        if not structured and STRONG_SECRET_KEYWORD.search(line):
            line = re.sub(r'(")([^"]*)(")', _quoted, line)
            line = re.sub(r"(')([^']*)(')", _quoted, line)
            line = re.sub(r"(`)([^`]*)(`)", _quoted, line)
        out_lines.append(line)
    return "\n".join(out_lines), count[0]


def norm_path(path, repo_root):
    """Normalize to repo-relative forward-slash path."""
    path = path.strip().strip('"').strip("'")
    path = path.replace("\\", "/")
    if os.path.isabs(path):
        try:
            rel = os.path.relpath(path, repo_root)
        except ValueError:
            return None
        path = rel.replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    return path


def harness_rel_from_path(raw):
    """Return the harness-relative mirror path if a whitelist prefix appears
    anywhere in `raw`, else None.

    A session may write **absolute paths into its own repo**
    (e.g. `<abs>\\...\\docs\\superpowers\\specs\\X\\prd.md`,
    `<abs>\\.claude\\skills\\foo\\SKILL.md`). Relativizing those
    against this extraction's repo_root yields `../../...` and misses the
    whitelist entirely. So we match a whitelist prefix as a *path-boundary
    substring* and mirror from there — independent of where the foreign repo
    root sits.
    """
    if not raw:
        return None
    p = raw.strip().strip('"').strip("'").replace("\\", "/")
    best = None
    for prefix in HARNESS_PREFIXES:
        idx = p.find(prefix)
        if idx == -1:
            continue
        if idx != 0 and p[idx - 1] != "/":  # require a path boundary
            continue
        rel = p[idx:]
        if best is None or len(rel) > len(best):
            best = rel
    return best


def is_harness_path(rel_path):
    if not rel_path:
        return False
    rel_path = rel_path.replace("\\", "/")
    for prefix in HARNESS_PREFIXES:
        if rel_path.startswith(prefix) or rel_path == prefix.rstrip("/"):
            return True
    if rel_path.startswith("docs/superpowers/") and rel_path.endswith(".md"):
        parts = rel_path.split("/")
        if len(parts) == 3:  # docs/superpowers/foo.md
            return True
    return False


def spec_phase_dir(rel_path):
    """Return docs/superpowers/specs/{phase}/ if under specs."""
    rel_path = rel_path.replace("\\", "/")
    prefix = "docs/superpowers/specs/"
    if not rel_path.startswith(prefix):
        return None
    rest = rel_path[len(prefix):]
    if "/" not in rest:
        return None
    phase = rest.split("/")[0]
    return prefix + phase


def folder_from_filename(filename):
    base = os.path.basename(filename)
    m = SPECSTORY_FILENAME.match(base)
    if m:
        return "{0}-{1}".format(m.group(1), m.group(2))
    m = SPECSTORY_FILENAME_NOTOPIC.match(base)
    if m:
        return "{0}-{1}".format(m.group(1), m.group(2))
    return os.path.splitext(base)[0]


def strip_noise(text):
    text = TOOL_USE_BLOCK.sub("", text)
    text = THINKING_BLOCK.sub("", text)
    text = AGENT_MARKER.sub("", text)
    text = re.sub(r"^Timed out after \d+s\s*$", "", text, flags=re.MULTILINE)
    # Claude Code synthetic / interrupted markers carry no content.
    text = NO_RESPONSE_RE.sub("", text)
    text = INTERRUPT_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def polish_agent_reply(text):
    """Remove mid-process progress lines; keep substantive openers and final content."""
    text = strip_noise(text)
    kept = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            kept.append(line)
            continue
        if PROGRESS_LINE.match(stripped):
            continue
        kept.append(line)
    result = "\n".join(kept)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def trim_user_text(text):
    text = text.strip()
    text = re.sub(r"\n---\s*$", "", text)
    return text.strip()


def summarize_tool_names(tool_names):
    """Compact raw tool name list for Agent 工具鏈 hints."""
    if not tool_names:
        return None
    counts = {}
    order = []
    for name in tool_names:
        if name not in counts:
            order.append(name)
            counts[name] = 0
        counts[name] += 1
    parts = []
    for name in order:
        n = counts[name]
        if name in ("read_file_v2", "read") and n > 3:
            parts.append("大量讀檔")
        elif name in ("ripgrep_raw_search", "grep") and n > 2:
            parts.append("搜尋程式碼")
        elif n > 1:
            parts.append("{0}(×{1})".format(name, n))
        else:
            parts.append(name)
    # collapse duplicate labels
    collapsed = []
    for p in parts:
        if not collapsed or collapsed[-1] != p:
            collapsed.append(p)
    return " → ".join(collapsed)


def extract_thinking(text):
    parts = []
    for m in THINKING_BLOCK.finditer(text):
        block = m.group(0)
        inner = re.sub(r"</?redacted_thinking>", "", block, flags=re.IGNORECASE)
        # Extract text inside <details> body (after </summary>)
        detail = re.search(
            r"<summary>[^<]*</summary>\s*(.*?)\s*</details>",
            inner,
            flags=re.DOTALL | re.IGNORECASE,
        )
        if detail:
            inner = detail.group(1)
        else:
            inner = re.sub(r"<details>.*?</details>", "", inner, flags=re.DOTALL | re.IGNORECASE)
            inner = re.sub(r"<summary>.*?</summary>", "", inner, flags=re.DOTALL | re.IGNORECASE)
        inner = re.sub(r"<[^>]+>", "", inner)
        inner = inner.strip()
        if inner and inner.lower() not in ("thought process",):
            parts.append(inner)
    return "\n\n".join(parts).strip()


def extract_tool_names(text):
    names = []
    for m in TOOL_USE_BLOCK.finditer(text):
        block = m.group(0)
        for tn in TOOL_NAME_ATTR.findall(block):
            names.append(tn)
    return names


def extract_modified_paths(text, repo_root):
    paths = set()
    for m in TOOL_USE_BLOCK.finditer(text):
        block = m.group(0)
        is_write = 'data-tool-type="write"' in block.lower()
        tool_name = None
        tn = TOOL_NAME_ATTR.search(block)
        if tn:
            tool_name = tn.group(1)
        if not is_write and tool_name not in WRITE_TOOL_NAMES:
            continue
        # Cursor: `Edit file: <path>` in the summary.
        # Claude Code: path appears in the tool RESULT text.
        candidates = []
        candidates += [m.group(1) for m in EDIT_FILE_LINE.finditer(block)]
        candidates += [m.group(1) for m in CLAUDE_CREATE_RESULT.finditer(block)]
        candidates += [m.group(1) for m in CLAUDE_UPDATE_RESULT.finditer(block)]
        for raw in candidates:
            rel = harness_rel_from_path(raw)
            if rel:
                paths.add(rel)
    return paths


def extract_skill_reads(text):
    """Skills the agent READ — only from genuine read-tool blocks.

    Scans only `READ_TOOL_NAMES` tool-use blocks (never WebFetch/WebSearch, whose
    body is external page content), and validates the captured name as a real
    skill slug. Removing the old whole-text fallback stops fetched documentation
    (e.g. Claude Code's skills docs quoting `.claude/skills/codebase-visualizer`)
    from being mistaken for skills used this session.
    """
    skills = set()
    for m in TOOL_USE_BLOCK.finditer(text):
        block = m.group(0)
        tn = TOOL_NAME_ATTR.search(block)
        name = tn.group(1) if tn else ""
        if name not in READ_TOOL_NAMES:
            continue
        for sm in READ_SKILL_PATH.finditer(block):
            cand = sm.group(1)
            if VALID_SKILL_SLUG.match(cand):
                skills.add(cand)
    return sorted(skills)


def extract_skill_loads(text):
    """Skills loaded via the `Skill` tool (data-tool-name="Skill").

    Claude Code loads a sub-skill mid-turn through the Skill tool, e.g.
    executing-plans from `/writing-tasks` -> inline execution. The skill-body
    injection that follows lands in a (discarded) User machinery block, so the
    Skill tool-use block is the reliable signal.
    """
    loads = set()
    for m in TOOL_USE_BLOCK.finditer(text):
        block = m.group(0)
        tn = TOOL_NAME_ATTR.search(block)
        if not tn or tn.group(1) != "Skill":
            continue
        sm = SKILL_LOAD_RE.search(block)
        if sm and VALID_SKILL_SLUG.match(sm.group(1)):
            loads.add(sm.group(1))
    return sorted(loads)


def extract_slash_commands(user_text):
    """User slash commands: start of message or whole-line only (ignore traceback noise)."""
    cmds = set()
    text = user_text.strip()
    if not text:
        return []
    m = re.match(r"^(/[\w-]+)\b", text)
    if m:
        cmds.add(m.group(1))
    for line in text.splitlines():
        line = line.strip()
        if re.match(r"^/[\w-]+$", line):
            cmds.add(line)
    return sorted(cmds)


def detect_subagents(text, tool_names=None):
    """Detect subagents from actual tool dispatch, not stray prose.

    Named subagents (code-reviewer, explore, …) are only credited when a
    Task/Agent dispatch tool actually ran — otherwise injected skill bodies
    (which mention "Explore", "shell", etc.) create phantom subagents.
    Shell activity is credited when a terminal/Bash tool ran.
    """
    found = set()
    lower = text.lower()
    tool_names = tool_names or []
    if any(t in TASK_TOOL_NAMES for t in tool_names):
        for name in SUBAGENT_NAMES:
            if name == "shell":
                continue
            if name.lower() in lower:
                found.add(name)
    if any(t in SHELL_TOOL_NAMES for t in tool_names):
        found.add("shell")
    return sorted(found)


def has_subagent_driven_skill(slash_commands, signals):
    if "/subagent-driven-development" in slash_commands:
        return True
    for sig in signals:
        if sig.get("type") == "skill" and sig.get("name") == "subagent-driven-development":
            return True
    return False


def infer_execution_note(thinking_text, agent_blob, slash_commands, signals=None):
    signals = signals or []
    if not has_subagent_driven_skill(slash_commands, signals):
        return None
    combined = (thinking_text + "\n" + agent_blob).lower()
    inline_markers = (
        "inline",
        "directly in this session",
        "in this session using tdd",
        "without worktree",
        "too slow",
        "改為本 session",
        "內聯",
        "本 session 內聯",
        "本 session 直接",
    )
    if any(m in combined for m in inline_markers):
        return (
            "原計畫採 subagent-driven-development，實際改為 parent session 內聯執行"
        )
    return None


def format_skill_type_label(vias):
    via_labels = {
        "user-command": "user",
        "read": "read",
        "continuation": "continuation",
    }
    order = ("user-command", "read", "continuation")
    parts = [via_labels[v] for v in order if v in vias]
    if not parts:
        return "skill"
    if len(parts) == 1:
        return "skill ({0})".format(parts[0])
    return "skill ({0})".format(" + ".join(parts))


def build_harness_index_rows(turn_data, snapshotted_paths):
    """Aggregate per-turn signals into index table rows."""
    snap_dirs = set()
    for p in snapshotted_paths:
        phase = spec_phase_dir(p)
        if phase:
            snap_dirs.add(phase)
        elif p.startswith("docs/superpowers/specs/"):
            snap_dirs.add(os.path.dirname(p).replace("\\", "/"))
        else:
            # Non-spec harness files (e.g. .claude/skills/x/SKILL.md) are
            # snapshotted per-file — record the exact path.
            snap_dirs.add(p.replace("\\", "/"))

    rows = {}
    skill_vias = {}

    def add_row(key, mechanism, mech_type, turn_num, snapshotted=False):
        if key not in rows:
            rows[key] = {
                "mechanism": mechanism,
                "type": mech_type,
                "turns": [],
                "snapshotted": snapshotted,
            }
        if turn_num not in rows[key]["turns"]:
            rows[key]["turns"].append(turn_num)
        if snapshotted:
            rows[key]["snapshotted"] = True

    for t in turn_data:
        turn_num = t["turn"]
        for sig in t.get("signals", []):
            stype = sig.get("type")
            if stype == "skill":
                name = sig.get("name", "")
                via = sig.get("via", "")
                key = "skill:{0}".format(name)
                skill_vias.setdefault(key, set()).add(via)
                add_row(key, name, "skill", turn_num)
            elif stype == "subagent":
                name = sig.get("name", "")
                key = "subagent:{0}".format(name)
                add_row(key, name, "subagent", turn_num)
            elif stype == "artifact":
                path = sig.get("path", "")
                phase = spec_phase_dir(path) or path
                is_snap = any(
                    phase.startswith(sd) or sd.startswith(phase)
                    for sd in snap_dirs
                )
                short = phase.replace("docs/superpowers/specs/", "specs/")
                key = "artifact:{0}".format(phase)
                add_row(key, short, "artifact (modified)", turn_num, is_snap)

    result = []
    for key, row in rows.items():
        turns = sorted(row["turns"])
        if len(turns) == 1:
            turn_str = str(turns[0])
        elif turns == list(range(turns[0], turns[-1] + 1)):
            turn_str = "{0}–{1}".format(turns[0], turns[-1])
        else:
            turn_str = ", ".join(str(x) for x in turns)
        mech_type = row["type"]
        if key.startswith("skill:") and key in skill_vias:
            mech_type = format_skill_type_label(skill_vias[key])
        result.append({
            "mechanism": row["mechanism"],
            "type": mech_type,
            "turns": turn_str,
            "snapshotted": "yes" if row["snapshotted"] else "no",
        })
    return sorted(result, key=lambda r: (r["type"], r["mechanism"]))


def split_user_agent_segment(segment):
    """
    Within one User-to-User segment, split User message from Agent blob.
    User text precedes the first Agent marker.
    """
    m = AGENT_MARKER.search(segment)
    if not m:
        return segment.strip(), ""
    return segment[: m.start()].strip(), segment[m.start() :].strip()


def classify_user_segment(user_text):
    """Classify a raw User block:
    'command'   — a slash-command invocation block (<command-name>)
    'machinery' — local-command output/caveat, skill-body injection,
                  Context Usage report, interrupt marker, or empty
    'prompt'    — genuine free-text user input
    """
    t = user_text.strip()
    if not t:
        return "machinery"
    if COMMAND_NAME_RE.search(t):
        return "command"
    if (LOCAL_CMD_RE.search(t) or SKILL_BODY_RE.search(t)
            or CONTEXT_USAGE_RE.search(t) or COMPACT_RE.search(t)):
        return "machinery"
    if not INTERRUPT_RE.sub("", t).strip():
        return "machinery"
    return "prompt"


def clean_prompt_text(user_text):
    """Strip machinery wrappers from a genuine prompt block."""
    t = INTERRUPT_RE.sub("", user_text)
    t = re.sub(
        r"<local-command-(?:stdout|caveat)>.*?</local-command-(?:stdout|caveat)>",
        "",
        t,
        flags=re.DOTALL | re.IGNORECASE,
    )
    return trim_user_text(t)


def command_display_text(command_block, body_block):
    """Build a `/cmd args` user display from a command block, preferring
    <command-args>, then the ARGUMENTS: line of the following skill body."""
    cmd_m = COMMAND_NAME_RE.search(command_block)
    cmd = cmd_m.group(1) if cmd_m else ""
    args = ""
    am = COMMAND_ARGS_RE.search(command_block)
    if am:
        args = am.group(1).strip()
    if not args and body_block:
        bm = ARGUMENTS_RE.search(body_block)
        if bm:
            args = bm.group(1).strip()
    return (cmd + " " + args).strip() if args else cmd


def split_turns(content):
    """Group SpecStory User blocks into logical turns (Cursor + Claude Code).

    Cursor emits one `_**User**_` per turn. Claude Code emits several per
    logical turn (command machinery, skill-body injection, local-command
    output). We collapse those:
      - a genuine free-text prompt        -> one turn
      - a custom-skill `/cmd` invocation  -> one turn (`/cmd args`), merging the
        following `Base directory for this skill:` body block's agent work
      - built-in commands (/model, /clear, ...) and pure machinery are dropped;
        any stray agent work folds into the current turn
    """
    parts = USER_MARKER.split(content)
    if len(parts) < 2:
        return []

    raw = []
    for segment in parts[1:]:
        user_text, agent_blob = split_user_agent_segment(segment.strip())
        raw.append((user_text, agent_blob))

    logical = []  # list of [user_text, agent_blob]
    i = 0
    n = len(raw)
    while i < n:
        user_text, agent_blob = raw[i]
        kind = classify_user_segment(user_text)

        if kind == "command":
            next_text = raw[i + 1][0] if i + 1 < n else ""
            next_blob = raw[i + 1][1] if i + 1 < n else ""
            if SKILL_BODY_RE.search(next_text):
                # Custom-skill invocation: command + skill-body = one turn.
                display = command_display_text(user_text, next_text)
                blob = (agent_blob + "\n" + next_blob).strip()
                logical.append([display, blob])
                i += 2
                continue
            # Not a skill invocation. Keep it only if it produced agent work
            # (rare custom command); else it is a built-in like /model, /clear.
            if strip_noise(agent_blob):
                logical.append([command_display_text(user_text, ""), agent_blob])
            elif agent_blob and logical:
                logical[-1][1] = (logical[-1][1] + "\n" + agent_blob).strip()
            i += 1
            continue

        if kind == "machinery":
            if strip_noise(agent_blob):
                if logical:
                    logical[-1][1] = (logical[-1][1] + "\n" + agent_blob).strip()
                else:
                    # Session opens on an auto-compact summary; keep its work
                    # rather than discarding a whole turn.
                    logical.append(["（系統續接／自動壓縮摘要，無使用者輸入）", agent_blob])
            i += 1
            continue

        # genuine prompt
        logical.append([clean_prompt_text(user_text), agent_blob])
        i += 1

    turns = []
    for user_text, agent_blob in logical:
        if not user_text and not agent_blob.strip():
            continue
        turns.append((len(turns) + 1, user_text, agent_blob))
    return turns


def collect_implicit_harness(repo_root):
    implicit = {"rules": [], "steering": []}
    rules_dir = os.path.join(repo_root, ".cursor", "rules")
    if os.path.isdir(rules_dir):
        for name in sorted(os.listdir(rules_dir)):
            if name.endswith((".mdc", ".md")):
                implicit["rules"].append("rule: " + os.path.splitext(name)[0])
    steering_dir = os.path.join(repo_root, ".kiro", "steering")
    if os.path.isdir(steering_dir):
        for name in sorted(os.listdir(steering_dir)):
            if name.endswith(".md"):
                implicit["steering"].append("steering: " + os.path.splitext(name)[0])
    return implicit


def redact_file_in_place(path):
    """Scrub secrets from a copied text snapshot. Returns number of redactions
    (0 for binary/unreadable files, which are left untouched)."""
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except (IOError, OSError, UnicodeDecodeError, ValueError):
        return 0
    scrubbed, n = redact_secrets(text)
    if n:
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(scrubbed)
    return n


def copy_harness_snapshots(modified_paths, repo_root, harness_root):
    """Copy files; expand spec phase dirs to full folder. Snapshots are scrubbed
    of secrets (passwords/tokens/keys) so harness copies never leak credentials."""
    copy_dirs = set()
    copy_files = set()

    for p in modified_paths:
        phase = spec_phase_dir(p)
        if phase:
            copy_dirs.add(phase)
        else:
            copy_files.add(p)

    copied = []
    for phase_rel in sorted(copy_dirs):
        src_dir = os.path.join(repo_root, phase_rel.replace("/", os.sep))
        dst_dir = os.path.join(harness_root, phase_rel.replace("/", os.sep))
        if os.path.isdir(src_dir):
            if os.path.exists(dst_dir):
                shutil.rmtree(dst_dir)
            shutil.copytree(src_dir, dst_dir)
            for root, _, files in os.walk(dst_dir):
                for f in files:
                    rel = os.path.relpath(os.path.join(root, f), harness_root)
                    copied.append(rel.replace("\\", "/"))

    for rel in sorted(copy_files):
        if any(rel.startswith(d) for d in copy_dirs):
            continue
        src = os.path.join(repo_root, rel.replace("/", os.sep))
        dst = os.path.join(harness_root, rel.replace("/", os.sep))
        if os.path.isfile(src):
            parent = os.path.dirname(dst)
            if not os.path.isdir(parent):
                os.makedirs(parent)
            shutil.copy2(src, dst)
            copied.append(rel.replace("\\", "/"))

    redactions = 0
    for rel in copied:
        redactions += redact_file_in_place(
            os.path.join(harness_root, rel.replace("/", os.sep))
        )

    return sorted(copied), redactions


def format_harness_snapshots_section(copied):
    if not copied:
        return "- （本 session 無 harness 修改）"
    by_dir = {}
    for rel in copied:
        rel = rel.replace("\\", "/")
        directory = os.path.dirname(rel)
        by_dir.setdefault(directory, []).append(os.path.basename(rel))
    lines = []
    for directory in sorted(by_dir):
        files = ", ".join(sorted(by_dir[directory]))
        lines.append("- `harness/{0}/` — {1}".format(directory, files))
    return "\n".join(lines)


def write_index_stub(out_root, extraction, implicit):
    """Write index.md skeleton with correct output_path and harness table."""
    folder = extraction.get("output_folder", "")
    source = extraction.get("source_specstory", "")
    session_time = extraction.get("session_time") or "（未知）"
    output_path = extraction.get("output_path", "")

    implicit_lines = []
    for item in implicit.get("rules", []):
        implicit_lines.append("- {0}".format(item))
    for item in implicit.get("steering", []):
        implicit_lines.append("- {0}".format(item))
    if not implicit_lines:
        implicit_lines.append("- （無）")

    table_rows = []
    for row in extraction.get("harness_index_rows", []):
        table_rows.append(
            "| {0} | {1} | {2} | {3} |".format(
                row["mechanism"],
                row["type"],
                row["turns"],
                row["snapshotted"],
            )
        )
    if not table_rows:
        table_rows.append("| （無） | | | |")

    snapshots = format_harness_snapshots_section(
        extraction.get("harness_snapshots", [])
    )

    content = (
        "# Session Index — {folder}\n\n"
        "## Source\n"
        "- **SpecStory:** `{source}`\n"
        "- **Session time:** {session_time}\n"
        "- **Output folder:** `{output_path}`\n\n"
        "## Implicit harness (always-on)\n"
        "{implicit}\n\n"
        "## Harness used this session\n"
        "| Mechanism | Type | Turn(s) | Snapshotted |\n"
        "|-----------|------|---------|-------------|\n"
        "{table}\n\n"
        "## Harness snapshots\n"
        "{snapshots}\n\n"
        "## Summary\n"
        "{{Agent: 2–4 句 session 摘要}}\n"
    ).format(
        folder=folder,
        source=source,
        session_time=session_time,
        output_path=output_path,
        implicit="\n".join(implicit_lines),
        table="\n".join(table_rows),
        snapshots=snapshots,
    )

    index_path = os.path.join(out_root, "index.md")
    with io.open(index_path, "w", encoding="utf-8") as f:
        f.write(content)
    return index_path


def parse_session_time(content):
    m = re.search(r"<!-- Cursor IDE Session [^(]+\(([^)]+)\)", content)
    if m:
        return m.group(1).strip()
    m = re.search(r"^# (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}Z)", content, re.MULTILINE)
    if m:
        return m.group(1).strip()
    return None


def build_extraction_from_content(content, repo_root=".", folder_override=None,
                                  source_path=None):
    """Core extraction over raw SpecStory text (file-free, for tests)."""
    folder = folder_override or (
        folder_from_filename(source_path) if source_path else "session"
    )
    session_time = parse_session_time(content)
    if source_path:
        source_rel = norm_path(source_path, repo_root) or source_path
        source_filename = os.path.basename(source_path)
    else:
        source_rel = ""
        source_filename = ""

    all_modified = extract_modified_paths(content, repo_root)

    turn_data = []
    redaction_count = [0]

    def _scrub(s):
        scrubbed, n = redact_secrets(s)
        redaction_count[0] += n
        return scrubbed

    brainstorming_active = False
    grill_active = False
    for turn_num, user_text, agent_blob in split_turns(content):
        thinking = extract_thinking(agent_blob)
        tool_names = extract_tool_names(agent_blob)
        reply = polish_agent_reply(agent_blob)
        slash_cmds = extract_slash_commands(user_text)
        skill_reads = sorted(
            set(extract_skill_reads(agent_blob)) | set(extract_skill_loads(agent_blob))
        )
        subagents = detect_subagents(agent_blob, tool_names)
        turn_modified = sorted(
            p for p in extract_modified_paths(agent_blob, repo_root)
        )

        # Convergence signals that end a Q&A continuation.
        converges_skill = any(s in CONVERGE_SKILLS for s in skill_reads)
        write_count = sum(1 for t in tool_names if t in WRITE_TOOL_NAMES)
        has_harness_mod = bool(turn_modified)

        signals = []
        if "/brainstorming" in slash_cmds:
            brainstorming_active = True
        if "/grill-me" in slash_cmds:
            grill_active = True

        # Continuation: a follow-up Q&A turn with no new slash command.
        # brainstorming legitimately authors the PRD as its final act, so it ends
        # only when a spec/design skill is *read*. grill-me produces no artifact,
        # so any artifact write or substantial edit batch marks execution = its end.
        if not slash_cmds:
            if brainstorming_active and not converges_skill:
                signals.append({"type": "skill", "name": "brainstorming", "via": "continuation"})
            elif grill_active and not converges_skill and not has_harness_mod and write_count < 2:
                signals.append({"type": "skill", "name": "grill-me", "via": "continuation"})

        for cmd in slash_cmds:
            signals.append({"type": "skill", "name": cmd.lstrip("/"), "via": "user-command"})

        for sk in skill_reads:
            if not any(s.get("name") == sk and s.get("type") == "skill" for s in signals):
                signals.append({"type": "skill", "name": sk, "via": "read"})
        for sa in subagents:
            signals.append({"type": "subagent", "name": sa, "via": "detected"})
        for mp in turn_modified:
            signals.append({"type": "artifact", "path": mp, "via": "modified"})

        exec_note = infer_execution_note(thinking, agent_blob, slash_cmds, signals)

        # Update active flags AFTER emitting this turn's continuation.
        if slash_cmds:
            if any(c != "/brainstorming" for c in slash_cmds):
                brainstorming_active = False
            if any(c != "/grill-me" for c in slash_cmds):
                grill_active = False
        if converges_skill:
            brainstorming_active = False
            grill_active = False
        if has_harness_mod or write_count >= 2:
            grill_active = False

        turn_data.append({
            "turn": turn_num,
            "user_text": _scrub(trim_user_text(user_text)),
            "agent_reply_text": _scrub(reply),
            "thinking_text": _scrub(thinking),
            "execution_note": exec_note,
            "tool_names": tool_names,
            "tool_chain_hint": summarize_tool_names(tool_names),
            "signals": signals,
            "slash_commands": slash_cmds,
        })

    output_path = ".aiusage/{0}/".format(folder)

    return {
        "source_specstory": source_rel.replace("\\", "/"),
        "source_filename": source_filename,
        "session_time": session_time,
        "output_folder": folder,
        "output_path": output_path,
        "user_turn_count": len(turn_data),
        "modified_harness_paths": sorted(all_modified),
        "turns": turn_data,
        "harness_index_rows": [],
        "redactions": redaction_count[0],
    }


def build_extraction(specstory_path, repo_root, folder_override=None):
    with io.open(specstory_path, "r", encoding="utf-8") as f:
        content = f.read()
    return build_extraction_from_content(
        content, repo_root, folder_override, source_path=specstory_path
    )


def main():
    parser = argparse.ArgumentParser(description="Extract SpecStory for ai-usage-record")
    parser.add_argument("specstory_path", help="Path to .specstory/history/*.md")
    parser.add_argument("--folder", help="Override output folder name under .aiusage/")
    parser.add_argument("--repo-root", default=".", help="Repository root (default: .)")
    args = parser.parse_args()

    specstory_path = os.path.abspath(args.specstory_path)
    repo_root = os.path.abspath(args.repo_root)

    if not os.path.isfile(specstory_path):
        print("Error: file not found: {0}".format(specstory_path), file=sys.stderr)
        return 1

    extraction = build_extraction(specstory_path, repo_root, args.folder)
    folder = extraction["output_folder"]
    out_root = os.path.join(repo_root, ".aiusage", folder)
    draft_dir = os.path.join(out_root, "_draft")
    harness_root = os.path.join(out_root, "harness")

    if not os.path.isdir(draft_dir):
        os.makedirs(draft_dir)

    copied, snap_redactions = copy_harness_snapshots(
        set(extraction["modified_harness_paths"]),
        repo_root,
        harness_root,
    )
    extraction["harness_snapshots"] = copied
    extraction["redactions"] = extraction.get("redactions", 0) + snap_redactions
    extraction["harness_index_rows"] = build_harness_index_rows(
        extraction["turns"],
        copied,
    )

    implicit = collect_implicit_harness(repo_root)

    dump_json(implicit, os.path.join(draft_dir, "implicit-harness.json"))

    index_path = write_index_stub(out_root, extraction, implicit)
    extraction["index_stub_written"] = True

    dump_json(extraction, os.path.join(draft_dir, "extraction.json"))

    print("Output: {0}".format(out_root))
    print("Index stub: {0}".format(index_path))
    print("Turns: {0}".format(len(extraction["turns"])))
    print("Modified harness paths: {0}".format(len(extraction["modified_harness_paths"])))
    print("Snapshots copied: {0}".format(len(copied)))
    if extraction.get("redactions"):
        print(
            "WARNING: redacted {0} secret(s) (passwords/tokens/keys) from "
            "conversation text and/or harness snapshots — review output.".format(
                extraction["redactions"]
            ),
            file=sys.stderr,
        )
    print("Draft: {0}".format(os.path.join(draft_dir, "extraction.json")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
