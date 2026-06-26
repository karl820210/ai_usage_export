---
name: ai-usage-record
description: ONLY when the user message starts with `/ai-usage-record`. Do NOT trigger on natural language, paraphrases, or "@specstory" alone. Generates condensed AI usage records from SpecStory history into `.aiusage/`.
---

# AI Usage Record (Agent)

<TRIGGER-GATE>
**Activate this skill ONLY if** the user's message begins with `/ai-usage-record` (after optional whitespace).

If the message does not start with this exact command, **do not use this skill** — even if the user mentions "aiusage", "考察 AI 用法", "整理 specstory", or attaches a `.specstory/history/` file.

For long SpecStory files (1000+ lines) or batch extraction, direct the user to `/ai-usage-record-extract` instead.
</TRIGGER-GATE>

## Purpose

Produce local AI usage records for reviewing how harness mechanisms (skills, rules, specs, subagents) were used in a **Cursor or Claude Code** session. Input is SpecStory raw markdown; output goes to `.aiusage/{folder}/`.

> **SpecStory comes in two dialects.** Detect which from the file header / markers and parse accordingly — see "Parsing SpecStory" below. The biggest trap is Claude Code emitting **several `_**User**_` markers per logical turn** (command machinery, skill-body injection, local-command output). Count **logical** turns, not raw markers.

## Command format

```
/ai-usage-record <specstory-path> [--folder <custom-name>]
```

**Examples:**

```
/ai-usage-record @.specstory/history/2026-06-17_10-15-36Z-platform-information-retrieval-adjustments.md
/ai-usage-record .specstory/history/2026-06-17_10-15-36Z-platform-information-retrieval-adjustments.md --folder 2026-06-17-webgl-bundle-info-md5
```

Parse `--folder` if present; otherwise derive folder name per output spec.

## Output specification

Read and follow: [references/output-spec.md](references/output-spec.md)

## Workflow

1. **Parse command** — extract SpecStory path and optional `--folder`.
2. **Count logical User turns** — see "Parsing SpecStory". For **Cursor** each `_**User**_` is one turn. For **Claude Code** collapse machinery: one logical turn per genuine free-text prompt or per custom-skill `/cmd` invocation; built-in commands (`/model`, `/clear`, `/resume`, …), local-command output/caveat, skill-body injection, `## Context Usage` reports, and auto-compact "session continued" summaries are **not** turns. This logical count is the required Turn count for `conversation.md`.
3. **Read SpecStory** — read the full `.specstory/history/*.md` file.
4. **Derive output folder** — `.aiusage/{folder}/` from `--folder` or default rule.
   - **Critical:** `index.md` → **Output folder** must be the **exact** path created, e.g. `.aiusage/2026-06-17-platform-information-retrieval-adjustments_A4/` when `--folder` includes `_A4`. Never substitute the default slug derived from the SpecStory filename.
   - Do not create `_draft/`.
5. **Identify modified harness files** — from write/edit tool uses. Cursor: `edit_file_v2` / `StrReplace` with an `Edit file: <path>` summary. Claude Code: `Write` / `Edit` / `MultiEdit`, where the **path is in the tool result text** (`File created successfully at: <path>` or `The file <path> has been updated successfully`), not the summary. Keep only whitelist paths (see output spec — includes both `.cursor/**` and `.claude/**` harness layouts). For spec phase folders, copy the entire folder when any file was modified.
6. **Copy harness snapshots** — mirror paths under `harness/`. Skip read-only harness files.
7. **Write `conversation.md`** — Turn-based structure; **every Turn must have all five subsections** (see output spec placeholders). **Blank line after each `###` heading.**
   - Full User prompts
   - Harness: all skills/subagents/artifacts for this Turn; `subagent: shell` when terminal/shell tools ran; `skill: brainstorming (continuation)` when applicable
   - `> **Agent 工具鏈：**` one-line summary (or `（無工具呼叫）` + brief note)
   - Agent 思考摘要: for `/subagent-driven-development`, state if execution was **inline** vs actual subagent dispatch
   - **Complete** Agent 回覆 — apply keep/strip rules (keep openers + concrete lists; strip progress lines)
8. **Write `index.md`** — **Output folder** line must equal the directory you actually created (including `--folder` suffix). Before finalizing, verify: `index.md` path + `Output folder` value + on-disk folder name are identical. Aggregate harness table from all Turns (combined turn ranges; merge skill rows as `user + read + continuation`); list **all** subagents including `shell`.
9. **Verify** — Turn count matches source; no `_draft/`; no application code dumps.
10. **Sensitive check** — warn and redact credentials if found.
11. **Report** — list output paths and snapshot count. Remind user `.aiusage/` is gitignored.

## Agent 回覆 polish (required)

After assembling each Turn's Agent 回覆:

1. **Keep** the first contextual opener (e.g.「先讀 brainstorming 技能…」).
2. **Remove** mid-process lines listed in output spec (`正在…`, `Timed out`, subagent setup one-liners superseded by final `##` sections).
3. **Preserve** concrete details from the source (黑名單 game_id、測試結果、檔案路徑) — do not vague them away.
4. **Retain** design-draft code blocks that were in the original Agent reply to User (enum snippets, pseudocode).

## Parsing SpecStory

Two dialects share the same tool-use / think markup but differ on user markers and how commands appear.

### Common markers (both dialects)

| Marker | Meaning |
|--------|---------|
| `_**Agent …**_` | Agent activity block (Claude Code adds model + timestamp) |
| `<tool-use data-tool-name="…">` | Tool invocation — summarize, do not copy |
| `<think><details>…</details></think>` | Condense to 思考摘要 |

### Cursor

| Marker | Meaning |
|--------|---------|
| `_**User**_` | Start of a new logical Turn (one per marker) |
| `Edit file: …` inside write tools | Harness modification candidate |

Slash commands appear inline in the User block text (e.g. `/brainstorming`).

### Claude Code

Marker is `_**User (YYYY-MM-DD HH-MM-SSZ)**_` — the regex must allow the parenthetical. A single logical turn spans **several** such markers:

| Marker / line | Meaning | Turn? |
|---------------|---------|-------|
| `<command-name>/foo</command-name>` + `<command-args>…</command-args>` followed by a `Base directory for this skill:` block | Custom-skill `/cmd` invocation; real input is `<command-args>` (or the body's `ARGUMENTS:` line) | **Yes** — `/foo args` |
| `<command-name>/model\|/clear\|/resume\|…</command-name>` followed by `<local-command-stdout>` / `<local-command-caveat>` | Built-in command machinery | No |
| `Base directory for this skill: …` (skill body injection) | Skill prompt loaded into context | No (fold work into the `/cmd` turn) |
| `<local-command-stdout>` / `<local-command-caveat>` | Local command output / boilerplate | No |
| `## Context Usage` report | Token-usage dump | No |
| `This session is being continued from a previous conversation…` | Auto-compact summary, not user input | No (fold work forward) |
| `[Request interrupted by user]` | Interrupt marker | No |
| genuine free-text prompt | Real user message | **Yes** |
| Write/Edit tool **result** text | Harness modification candidate (path is in the result, not the summary) | — |

`/ai-usage-record-extract`'s `extract_specstory.py` already implements this collapsing; for the manual `/ai-usage-record` path, apply it by hand.

## What NOT to include

- Agent-generated application code (panther/, client code, scripts)
- Raw tool parameters, grep output, file read contents
- Harness files that were only read, not modified

## Completion checklist

- [ ] **Logical** User turn count == `## Turn` count in `conversation.md` (Cursor: raw `_**User**_` count; Claude Code: after collapsing command/machinery markers)
- [ ] Every Turn has `Harness`, `Agent 工具鏈`, `Agent 思考摘要`, `Agent 回覆` (no skips)
- [ ] `.aiusage/{folder}/conversation.md` exists
- [ ] `index.md` **Output folder** matches actual `.aiusage/{folder}/` (incl. `--folder` suffix)
- [ ] No `_draft/` directory
- [ ] Modified harness only under `harness/` (if any)
- [ ] No application code in output
- [ ] User told output is local-only (gitignored)
