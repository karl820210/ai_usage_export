# CLAUDE.md — ai_usage_export

This repo develops two **generic, publishable** skills (`ai-usage-record`,
`ai-usage-record-extract`) plus a regression harness. The skills are the public
product; the test fixtures and design docs are internal working material.

## PUBLISH POLICY (master = public deliverable)

`origin` is treated as **public**. Only `master` is ever pushed there.

**`master` contains ONLY:**
`skills/` · `README.md` · `install.ps1` · `install.sh` · `CLAUDE.md` · `scripts/` · `.gitignore`

**NEVER on `master` / never pushed to `origin`:**
- `tests/` — includes `tests/refs/` real internal dev transcripts (proprietary)
- `docs/` — internal eval reports, handovers, reference spec phases

These stay tracked on **local-only work branches** (e.g. `feat/...`) that are
**never pushed to any remote**. `.aiusage/` and `.specstory/` are gitignored.

## Publishing to master = path-promotion, NOT merge

A real `git merge <work-branch>` drags `tests/`/`docs/` into master history
irreversibly. Instead, promote only the public paths:

```sh
git checkout master
git checkout <work-branch> -- skills README.md install.ps1 install.sh CLAUDE.md scripts .gitignore
sh scripts/preflight-master.sh        # must pass (checks HEAD/index)
git commit -m "..."                   # build the public commit
git push origin master                # pre-push hook re-checks the pushed commit
```

## skills/ must stay generic (no project-specific flows)

`skills/` must not contain project-specific identifiers, absolute machine paths,
IPv4 addresses, or secrets. Examples use neutral placeholders
(`<your-app>/`, `2026-01-01-example-feature`, `<abs-path>`). Enforced by the
denylist + structural scans in `scripts/preflight-master.sh`.

## Enforcement (harness)

- `scripts/preflight-master.sh` (+ `.ps1` mirror) — the gate; scans a commit.
- `scripts/hooks/pre-push` — runs preflight on every pushed commit; **blocks any
  push whose tree contains `tests/`/`docs/` or whose `skills/` fails the scan**
  (guards even an accidental `git push origin <work-branch>`).
- Enable once per clone: `git config core.hooksPath scripts/hooks`

## Tests

`py -3 -m unittest tests.test_extract_specstory` (Python 2.7 + 3). The extractor
`skills/ai-usage-record-extract/scripts/extract_specstory.py` must stay
2.7/3-compatible and pass these before any skill change is promoted.
