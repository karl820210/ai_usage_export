# AI Usage Export

把 **AI 對話 session**（Cursor / Claude Code）整理成可審閱的「AI 用法紀錄」。
重點不在保存閒聊，而在於回顧 **harness 機制**（skills、rules、specs、subagents）在一次 session 中是如何被使用的。

本專案提供兩個技能（skill）：

| 技能 | 用途 | 適用情境 |
|------|------|----------|
| `/ai-usage-record` | 由 Agent 直接讀取 SpecStory 紀錄並產出 | 短 session（< ~1000 行） |
| `/ai-usage-record-extract` | 先用 Python 腳本做確定性前處理，Agent 再精修語意 | 長 session 或需要可重現結構 |

兩者輸出格式相同，皆寫入 `.aiusage/{folder}/`。

---

## 運作原理：三步驟

```
┌──────────────────────┐   ┌──────────────────────┐   ┌──────────────────────────┐
│ 1. VS Code 生態系     │   │ 2. 自動記錄 AI 對話   │   │ 3. 使用技能匯出          │
│    + SpecStory plugin │──▶│    .specstory/history/│──▶│ /ai-usage-record[-extract] │
│                       │   │                       │   │ → .aiusage/{folder}/      │
└──────────────────────┘   └──────────────────────┘   └──────────────────────────┘
```

### 步驟 1 — VS Code 生態系 + SpecStory plugin

[SpecStory](https://specstory.com) 是一個 plugin，安裝在你的編輯器上即可。支援的編輯器（VS Code 生態系）：

- **VS Code** — 在 Extensions Marketplace 搜尋「SpecStory」安裝。
- **Cursor** — 同樣可從擴充功能安裝 SpecStory plugin。
- **Claude Code** — 對話紀錄一樣會被收集成 SpecStory 格式。

### 步驟 2 — 自動記錄 AI 對話 session

SpecStory 會把你跟 AI 助手的整段對話（含 prompt、思考、工具呼叫、檔案編輯）**自動**存成 markdown，落地在專案的 `.specstory/history/` 資料夾 — 你不需要手動複製貼上對話。安裝後無需額外操作，每次對話都會自動寫入：

```
<你的專案>/.specstory/history/
├── 2026-06-17_10-15-36Z-platform-information-retrieval-adjustments.md
├── 2026-06-25_08-53-19Z.md            # Claude Code 常見：只有時間、無主題
└── ...
```

> 檔名格式：`{日期}_{時間}Z[-{主題}].md`。Claude Code 有時只產生時間、沒有主題段。

### 步驟 3 — 使用技能匯出

把 SpecStory 檔案丟給技能（slash command），它會產出精煉後的「AI 用法紀錄」到 `.aiusage/{folder}/`。詳細指令見下方[使用方法](#使用方法)。

---

## 安裝技能到目標專案

這兩個技能要放進你**實際開發專案**的 harness 目錄，AI 助手才能透過 slash command 觸發它們。

- **Claude Code：** 複製到 `.claude/skills/`
- **Cursor：** 複製到 `.cursor/skills/`

```
.claude/skills/                       # 或 .cursor/skills/
├── ai-usage-record/
│   ├── SKILL.md
│   └── references/output-spec.md
└── ai-usage-record-extract/
    ├── SKILL.md
    └── scripts/extract_specstory.py
```

`ai-usage-record-extract` 的腳本相容 **Python 2.7 與 3**（Windows 用 `py -3` 或 `python`，Linux/macOS 用 `python3`）。

### 安裝到「全域」技能目錄（一鍵腳本）

若想讓**所有專案**都能用這兩個技能，可裝到編輯器的全域 skills 目錄（Claude Code: `~/.claude/skills/`、Cursor: `~/.cursor/skills/`）。本 repo 提供安裝腳本，會一次安裝兩個技能（兩者互相以相對路徑引用，必須同處），並自動排除 `__pycache__` / `*.pyc`：

```powershell
# Windows (PowerShell)
.\install.ps1                 # 安裝到 Claude Code 與 Cursor
.\install.ps1 -Target claude  # 只裝 Claude Code
.\install.ps1 -Force          # 覆寫既有
.\install.ps1 -Uninstall      # 移除
```

```bash
# Linux / macOS
./install.sh                  # 安裝到 Claude Code 與 Cursor
./install.sh --target cursor  # 只裝 Cursor
./install.sh --force          # 覆寫既有
./install.sh --uninstall      # 移除
```

> 未加 `-Force` / `--force` 時，遇到已存在的同名技能會略過，不會覆寫。安裝後重開 session 即可使用。

---

## 使用方法

### 觸發條件（重要）

兩個技能**只在訊息以對應 slash command 開頭時**才會啟動。自然語言、改寫、或只提到 `@specstory` 都**不會**觸發 — 這是刻意設計，避免誤觸。

### `/ai-usage-record`

```
/ai-usage-record <specstory-path> [--folder <custom-name>]
```

範例：

```
/ai-usage-record @.specstory/history/2026-06-17_10-15-36Z-platform-information-retrieval-adjustments.md
/ai-usage-record .specstory/history/2026-06-17_10-15-36Z-....md --folder 2026-06-17-webgl-bundle-info-md5
```

### `/ai-usage-record-extract`

```
/ai-usage-record-extract <specstory-path> [--folder <custom-name>]
```

長 session（1000+ 行）或想要可重現的結構時優先用這個。技能會先跑前處理腳本：

```powershell
py -3 .claude/skills/ai-usage-record-extract/scripts/extract_specstory.py <specstory-path> [--folder <name>] [--repo-root .]
```

腳本負責確定性的部分（Turn 邊界、工具鏈、修改路徑偵測、harness 快照、folder 命名），Agent 再精修語意摘要並組出最終 markdown。

---

## 輸出結果

```
.aiusage/{folder}/
├── conversation.md     # 以 Turn 為單位重建對話；每個 Turn 含 User / Harness / 工具鏈 / 思考摘要 / Agent 回覆
├── index.md            # session metadata、harness 使用表、快照清單、摘要
└── harness/            # 只快照「被修改過」的 harness 檔案（read-only 的不複製）
    └── {鏡像原始 repo 路徑}
```

- **conversation.md** — 計算「邏輯 Turn」數（Cursor 每個 `_**User**_` 一個 Turn；Claude Code 會把指令機制、skill body 注入等折疊成一個邏輯 Turn）。
- **index.md** — 彙整整個 session 用到的 harness 機制與快照。
- **harness/** — 僅收錄白名單路徑（`docs/superpowers/**`、`.cursor/**`、`.claude/skills|agents|commands/**`、`.kiro/steering/**`），且**只在該檔案被修改時**才快照；不收應用程式碼、設定檔（`CLAUDE.md`、`settings.json`）、測試或生成碼。

> `.aiusage/` 與 `.specstory/` 皆已列入 [.gitignore](.gitignore) — 屬於本機紀錄，不進版控。

---

## 兩個技能怎麼選

| 條件 | 建議 |
|------|------|
| SpecStory 檔案 < ~1000 行 | `/ai-usage-record` |
| 1000+ 行、批次、或需可重現結構 | `/ai-usage-record-extract` |
| 沒有 Python 環境 | `/ai-usage-record` |

---

## 詳細規格

- 輸出格式完整規範：[skills/ai-usage-record/references/output-spec.md](skills/ai-usage-record/references/output-spec.md)
- 各技能說明：[ai-usage-record](skills/ai-usage-record/SKILL.md)、[ai-usage-record-extract](skills/ai-usage-record-extract/SKILL.md)
