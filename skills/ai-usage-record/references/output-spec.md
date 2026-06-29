# AI Usage Record — Output Specification

Both `/ai-usage-record` and `/ai-usage-record-extract` produce the same output layout.

## Output root

```
.aiusage/{folder}/
├── conversation.md
├── index.md
└── harness/                 # snapshots of modified harness files only
    └── {mirrored repo paths}
```

`.aiusage/` is **gitignored** — local records only.

## Folder naming

Default `{folder}` from SpecStory filename:

- With topic slug: `2026-06-17_10-15-36Z-my-feature-topic.md` → `2026-06-17-my-feature-topic`
  - Rule: `{date}-{topic-slug}` — drop the `_HH-MM-SSZ` timestamp segment.
- No topic slug (common for Claude Code): `2026-06-25_08-53-19Z.md` → `2026-06-25-08-53-19Z`
  - Rule: `{date}-{HH-MM-SSZ}` — keep the time to avoid same-day collisions.

Override with `--folder <name>` when the user supplies it in the slash command.

## Harness snapshot rules

**Copy only modified harness artifacts** (created or edited in the session). Read-only harness references are **not** copied.

### Path whitelist

| Pattern | Notes |
|---------|-------|
| `docs/superpowers/specs/**` | If any file in a spec phase folder is modified, copy the **entire** phase folder |
| `docs/superpowers/knowhow/**` | Copy modified files; if a subfolder has edits, copy that subfolder |
| `docs/superpowers/*.md` | e.g. `knowhow-map.md`, `wiring-matrix.md` |
| `.cursor/skills/**` | Skills and bundled resources |
| `.cursor/rules/**` | Cursor rules |
| `.cursor/agents/**` | Agent prompts |
| `.kiro/steering/**` | Kiro steering files |

Claude Code harness lives under `.claude/` instead of `.cursor/` — the same whitelist applies to `.claude/skills/**`, `.claude/agents/**`, `.claude/commands/**`. Repo-root `CLAUDE.md` and `.claude/settings.json` are **not** harness snapshots (config, not a mechanism).

**Never copy:** application code (`src/**`, your app dirs, etc.), configs (`settings.json`, `CLAUDE.md`), tests, generated code, `.specstory/`.

Mirror original paths under `harness/`:

```
harness/docs/superpowers/specs/2026-06-17-example-feature/prd.md
```

## `conversation.md` — Turn structure

Use **Turn-based** layout. One Turn per **logical** User turn (see "Turn count verification" — Cursor: one per `_**User**_`; Claude Code: collapse command/machinery markers).

```markdown
# AI Usage Record — {topic}

> Source: `.specstory/history/{filename}`

## Turn 1

### User
{full user prompt — preserve markdown, @ refs, slash commands}

### Harness
- skill: brainstorming (user `/brainstorming`)
- skill: brainstorming (read)
- artifact: docs/superpowers/specs/... (modified)
- subagent: code-reviewer

If nothing applies: `- （本輪無 harness 活動）`

### Agent 工具鏈

> **Agent 工具鏈：** {one-line summary in Traditional Chinese}

If no tools were called: `> **Agent 工具鏈：** （無工具呼叫）{brief note what Agent did verbally}`

### Agent 思考摘要

{1–2 sentences condensed from `<think>`}

If no thinking in source: `（本輪無 thinking 紀錄）{optional: infer intent from Agent 回覆 in one short phrase}`

### Agent 回覆

{complete agent reply to user — preserve markdown, mermaid, tables, short reference citations}

## Turn 2
...
```

### Mandatory sections (every Turn)

**Every Turn must include all five subsections** — `User`, `Harness`, `Agent 工具鏈`, `Agent 思考摘要`, `Agent 回覆`. Never skip because the turn is short (e.g. User replied only `A` or `OK`).

Use the placeholders above when a section would otherwise be empty.

### Content rules

| Include | Exclude |
|---------|---------|
| Full User prompts | `<tool-use>` blocks and tool parameters |
| Full Agent replies to User | Agent-generated **application** code blocks |
| Opening lines that set context (e.g.「先讀 brainstorming 技能…」) | Mid-process progress lines (see below) |
| Slash commands (`/brainstorming`) | Raw tool stdout / file contents from reads |
| Harness mechanism tags | Duplicate thinking that repeats the reply verbatim |
| Concrete lists when Agent stated them (e.g. specific IDs, config values) | Vague summaries when specifics exist in source |

**Agent 回覆** may retain short **reference** code citations (path + line range) and **design-draft** snippets (enum / pseudocode) when they appeared in the original reply. Do not paste full implementation files or session-produced application code.

### Agent 回覆 — keep vs strip

**Keep** the first user-facing opener when it explains approach (e.g.「先讀 brainstorming 技能與相關程式碼…」).

**Strip** standalone progress / transitional lines that are superseded by the final structured reply:

- `Timed out after …`
- `正在讀取…` / `正在更新…` / `正在實作…` / `正在撰寫…` / `正在探索…` / `正在依…重寫…`
- `先查看…再更新…`（僅當後文已有完整總結時）
- `採用 Subagent-Driven Development 執行計畫…` / `讀取 implementer 提示…` / `8 項測試通過。正在更新…`

When both a progress line and a final `## …` section exist, keep from the first substantive heading or paragraph that delivers the answer.

### Agent 工具鏈 format

Always use a blockquote prefix:

```markdown
> **Agent 工具鏈：** 讀取 brainstorming skill → 搜尋相關常數／欄位 → 讀取相關模組 → 整理根因與影響面
```

Deduplicate consecutive identical tool names when summarizing (e.g. twenty `read_file_v2` →「大量讀檔」).

### Agent 思考摘要

Condense `<think>` to 1–2 sentences in 繁體中文. If thinking was in English, translate. Never omit the section.

**Always leave a blank line** after the `### Agent 思考摘要` heading before the summary text.

**`/subagent-driven-development` turns:** If thinking or tool log shows the plan was subagent-driven but execution was **inline in the parent session** (e.g.「改為本 session 內聯」「inline」「without worktree」), state that explicitly — do not imply separate subagents ran when they did not. **Only apply this note on Turns where `subagent-driven-development` was invoked** — do not attribute inline/subagent wording to unrelated skills like `writing-tasks`.

### Harness — subagent & skill rules

- List **every** `subagent: …` detected in that Turn's tool log or thinking (`shell`, `code-reviewer`, `explore`, …).
- `shell` subagent: tag `subagent: shell` on **every Turn that runs a terminal command**, regardless of how many or which shell tool. The shell tool name varies by client — all of these count: `Bash`, `PowerShell`, `powershell` (Claude Code), `run_terminal_command_v2`, `run_terminal_cmd`, `shell` (Cursor). Do not skip a Turn just because it only ran PowerShell, or because the word "subagent" never appears in thinking. (A version commonly under-reports this — audit each Turn's tool chain for terminal execution.)
- **`/subagent-driven-development`:** always list `skill: subagent-driven-development (user)` plus any `subagent: …` actually invoked; if only inline execution occurred, still list the skill and note inline in 思考摘要.
- **Brainstorming continuation:** If a Turn has no new slash command but continues the same brainstorming / grill-me Q&A flow from an earlier `/brainstorming` Turn, tag `skill: brainstorming (continuation)` in Harness.

### Agent 回覆 — implementation summaries

Allowed in Agent 回覆 (these are **summaries**, not full code dumps):

- Change tables listing file paths and one-line descriptions
- Enum / constant snippets ≤ 5 lines from the original reply
- Bullet lists with concrete values (specific IDs, host/config values, test counts)
- Shell command examples for **manual** steps the Agent told the User to run

Not allowed: full new source files, large multi-function implementations, paste of entire edited files.

## `index.md` — Session metadata

```markdown
# Session Index — {folder}

## Source
- **SpecStory:** `.specstory/history/{filename}`
- **Session time:** {from SpecStory header if present}
- **Output folder:** `.aiusage/{actual-folder}/`  ← **must match the real directory created** (including `--folder` override, e.g. `_A4` / `_B4` suffix)

Do **not** substitute the default derived folder name when `--folder` was used.

For `/ai-usage-record-extract`, the script writes `index.md` with the correct **Output folder** and harness table; the Agent must **not** overwrite those fields.

## Implicit harness (always-on)
- rule: harnesssuperpowers-language
- rule: harnesssuperpowers-environment
- rule: harnesssuperpowers-documentation-rules
- steering: {list `.kiro/steering/*.md` basenames if present}

(List only what exists in the repo. One line note — do not repeat in every Turn.)

## Harness used this session
| Mechanism | Type | Turn(s) | Snapshotted |
|-----------|------|---------|-------------|
| brainstorming | skill (user + read) | 1, 3 | no |
| specs/2026-06-17-example-feature | artifact (modified) | 4–8 | yes |

## Harness snapshots
- `harness/docs/superpowers/specs/2026-06-17-example-feature/` — prd.md, sysdesign.md, tasks.md

## Summary
{2–4 sentences: what the session accomplished, which harness workflows were exercised}
```

### Harness tracking scope (per Turn + index)

Record in **Harness** sections and index **used** table:

- User slash commands (`/brainstorming`, `/subagent-driven-development`, …)
- Manually attached skills
- Skills read by Agent (`skill: X (read)`)
- Subagents launched (`subagent: X`)
- Modified harness artifacts (`artifact: path (modified)`)
- **Referenced** harness artifacts — when the User `@`-attaches or the Agent reads an existing spec/skill **without modifying it**, tag `artifact: path (referenced)`. Referenced artifacts are **used but not snapshotted** (only modified ones are copied). E.g. a session that `@`-references a parent Phase's `prd.md` lists it as `(referenced)`.
- Rules / steering — session-level in index only (implicit harness)

Distinguish **used** vs **snapshotted**: reading a skill is "used" but not snapshotted; editing a spec is both. A `(referenced)` artifact is used, not snapshotted.

Mark skills as `(user + read)` when both slash command and read appear in the session.

Include **all** subagents detected in the session in the index table (e.g. `shell`, `code-reviewer`), not only in individual Turns.

Build the index **Harness used** table by aggregating all Turn Harness sections. **One row per mechanism** — merge a skill's multiple appearances into a single row with combined vias and a combined Turn range; do **not** emit separate rows for `(user)`, `(read)`, `(continuation)` of the same skill. E.g. `brainstorming` invoked at Turn 1 and continued through Turn 3 is one row: `brainstorming | skill (user + read + continuation) | 1–3`, never split into `1` + `2, 3`.

### Markdown formatting

After every `###` heading (`Harness`, `Agent 工具鏈`, `Agent 思考摘要`, `Agent 回覆`), insert **one blank line** before body content.

## Output hygiene

| Path | Rule |
|------|------|
| `.aiusage/{folder}/conversation.md` | Required |
| `.aiusage/{folder}/index.md` | Required; extract script may pre-write stub |
| `.aiusage/{folder}/harness/` | Only modified harness snapshots |
| `.aiusage/{folder}/_draft/` | **Only** `/ai-usage-record-extract` — delete after `conversation.md` + Summary in `index.md` |

`/ai-usage-record` must **never** create `_draft/`.

## Turn count verification

Count **logical** User turns in the source SpecStory; the number of `## Turn N` sections in `conversation.md` must match exactly.

- **Cursor:** one logical turn per `_**User**_` marker.
- **Claude Code:** one logical turn per genuine free-text prompt or custom-skill `/cmd` invocation. A single logical turn spans several `_**User (…)**_` markers — exclude built-in commands (`/model`, `/clear`, `/resume`, …), `<local-command-stdout>` / `<local-command-caveat>`, `Base directory for this skill:` body injection, `## Context Usage` reports, auto-compact "session continued" summaries, and `[Request interrupted by user]`. `extract_specstory.py` does this collapsing automatically.

## Sensitive content

Before writing output, scan User prompts for passwords, tokens, or private keys. If found, warn the user and redact in `conversation.md`.

## Language

- `conversation.md` section headers: mix as shown (Turn/User/Agent 回覆 in context; 工具鏈/思考摘要 in 繁體中文)
- Body text: preserve original language from the session (usually 繁體中文)
