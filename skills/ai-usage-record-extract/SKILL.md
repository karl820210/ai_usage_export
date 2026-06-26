---
name: ai-usage-record-extract
description: ONLY when the user message starts with `/ai-usage-record-extract`. Do NOT trigger on natural language or paraphrases. Runs extract_specstory.py on SpecStory history, then refines extraction.json into `.aiusage/` records.
---

# AI Usage Record (Extract + Agent)

<TRIGGER-GATE>
**Activate this skill ONLY if** the user's message begins with `/ai-usage-record-extract` (after optional whitespace).

If the message does not start with this exact command, **do not use this skill**.

For short sessions or when the user prefers no script, direct them to `/ai-usage-record` instead.
</TRIGGER-GATE>

## Purpose

Same output as `/ai-usage-record`, but uses a deterministic preprocessor for Turn boundaries, tool chains, harness copy, and modified-path detection. The Agent refines semantic summaries and assembles final markdown.

**Prefer this skill for** SpecStory files over ~1000 lines or when reproducible structure matters.

The extractor handles **both Cursor and Claude Code** SpecStory dialects: it allows the `_**User (timestamp)**_` marker form, collapses Claude Code command/machinery markers into logical turns, detects `/cmd` invocations from `<command-name>`, and recovers Write/Edit paths from Claude Code tool-result text (`File created successfully at:` / `The file … has been updated`). See `/ai-usage-record`'s "Parsing SpecStory" for the marker semantics.

## Command format

```
/ai-usage-record-extract <specstory-path> [--folder <custom-name>]
```

## Output specification

Read and follow: [../ai-usage-record/references/output-spec.md](../ai-usage-record/references/output-spec.md)

## Workflow

### Step 1 — Run extractor (deterministic)

From repo root:

```powershell
py -3 .cursor/skills/ai-usage-record-extract/scripts/extract_specstory.py <specstory-path> [--folder <name>] [--repo-root .]
```

Runs on **Python 2.7 or 3** (`py -3` / `python3` / `python`). On Windows prefer `py -3` when available; the script also works under a 2.7-only `python`.

The script:

- Collapses Claude Code per-turn machinery markers into **logical turns** (custom-skill `/cmd` + skill body = one turn; built-in commands, local-command output, `## Context Usage`, auto-compact summaries dropped)
- Derives `.aiusage/{folder}/` and writes `output_path` + `harness_index_rows` into `_draft/extraction.json` (no-topic Claude Code filenames keep the time, e.g. `2026-06-25-08-53-19Z`)
- **Writes `index.md` stub** with correct `output_path`, implicit harness, harness table, and snapshots — Agent only replaces `{Agent: …}` Summary placeholder
- Writes per-turn `execution_note` only when **`subagent-driven-development`** skill is active in that Turn (avoids false positives on `writing-tasks`)
- Adds `brainstorming (continuation)` signals for Turns without new slash commands after `/brainstorming`
- Detects `subagent: shell` from terminal/shell tool names
- Copies modified harness snapshots to `harness/`
- Writes `_draft/implicit-harness.json`

Verify the script exits 0 before continuing.

### Step 2 — Agent refinement

Read `_draft/extraction.json` and `_draft/implicit-harness.json`. Verify `len(turns)` matches the **logical** User turn count in the source (Cursor: raw `_**User**_` count; Claude Code: genuine prompts + custom-skill `/cmd` invocations, excluding built-in commands and machinery — see `/ai-usage-record` "Parsing SpecStory").

Produce:

1. **`conversation.md`** — follow output spec. **Blank line after each `###` heading.**
   - User: `turns[].user_text`
   - Harness: from `turns[].signals`; include all subagents; `（本輪無 harness 活動）` if empty
   - Agent 工具鏈: `> **Agent 工具鏈：**` + use `tool_chain_hint` or expand `tool_names`; `（無工具呼叫）` when empty
   - Agent 思考摘要: condense `thinking_text` to 繁體中文; **merge `execution_note` when present** (inline vs subagent)
   - Agent 回覆: from `agent_reply_text` + output spec polish

2. **`index.md`** — **Preserve** the script-written stub (`index.md` already exists after Step 1).
   - **Do not** change **Output folder** — it must stay equal to `extraction.json` → `output_path`
   - **Do not** rewrite the harness table unless you find a factual error vs `turns[].signals`
   - Replace only the `## Summary` placeholder `{Agent: 2–4 句 session 摘要}` with a real summary

3. **Delete `_draft/`** — required

### Step 3 — Report

List output files, turn count, harness snapshot count, confirm `_draft/` removed. Remind user `.aiusage/` is gitignored.

## Agent 回覆 polish (required)

The script pre-strips tool-use and common progress lines. The Agent must still:

1. Keep the first user-facing opener when substantive.
2. Remove any remaining `正在…` / subagent setup lines before final `##` headings.
3. Not drop concrete lists or numbers present in `agent_reply_text`.
4. Ensure `### Agent 回覆` is followed by a blank line before content.

## Script vs Agent responsibilities

| Deterministic (script) | Semantic (Agent) |
|------------------------|------------------|
| Turn boundaries | 工具鏈 natural-language summary |
| Tool name sequence | 思考摘要 condensation |
| Modified path detection + copy | Harness signal interpretation |
| Folder naming | Session summary in index.md |
| Strip tool-use from reply draft | Final polish of Agent 回覆 |
| Pre-strip progress lines | Keep openers + concrete details |
| `harness_index_rows` + `output_path` + `index.md` stub | Replace Summary placeholder only |
| `execution_note` per turn (SDD turns only) | Merge into 思考摘要 when present |

## What NOT to include

Same exclusions as `/ai-usage-record` — see output spec.

## Completion checklist

- [ ] `extract_specstory.py` ran successfully (exit 0)
- [ ] Turn count in `extraction.json` == **logical** User turns in source (raw markers for Cursor; collapsed markers for Claude Code)
- [ ] Every Turn has all five subsections in `conversation.md`
- [ ] `conversation.md` and `index.md` written
- [ ] `index.md` **Output folder** == `extraction.json` → `output_path` (unchanged from script stub)
- [ ] Script-written harness table preserved (Summary filled in)
- [ ] `_draft/` **deleted**
- [ ] Modified harness only under `harness/`
- [ ] No application code in output
