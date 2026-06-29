#!/usr/bin/env sh
# preflight-master.sh [<commit-ish>]   (default: HEAD)
#
# Gate before publishing to the public `master`. Verifies a commit is a clean,
# generic deliverable:
#   1) tracks NO tests/ or docs/ (internal-derived; must never reach public origin)
#   2) skills/ has NO project-specific identifiers, absolute machine paths,
#      IPv4 addresses, or secrets
# Exits non-zero (with reasons on stderr) on any violation.
#
# Searches the COMMIT (git ls-tree / git grep <ref>), not the working tree, so the
# pre-push hook can validate exactly what is being pushed.

REF="${1:-HEAD}"
fail=0
err() { printf 'PREFLIGHT FAIL: %s\n' "$1" >&2; fail=1; }

# 1) forbidden directories in the pushed tree
bad_paths=$(git ls-tree -r --name-only "$REF" | grep -E '^(tests|docs)/' || true)
if [ -n "$bad_paths" ]; then
  err "master must not contain tests/ or docs/:
$bad_paths"
fi

# 2) skills/ must be generic
DENY='panther|usbwebserver|SuperGameCenter|SGC_|fishrpg|karasu|tapirus|LobbyServer|igs\.com\.tw|claude-channels|webgl-bundle-info-md5|webgl-game-device-version|bundle_info_MD5|game_id'
hits=$(git grep -nE "$DENY" "$REF" -- skills/ 2>/dev/null || true)
[ -n "$hits" ] && err "skills/ contains project-specific identifiers (keep skills generic):
$hits"

absp=$(git grep -nE '[A-Za-z]:[\\/][A-Za-z0-9_. -]+[\\/]' "$REF" -- skills/ 2>/dev/null | grep -viE 'https?://' || true)
[ -n "$absp" ] && err "skills/ contains absolute machine paths:
$absp"

ip=$(git grep -nE '[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}' "$REF" -- skills/ 2>/dev/null || true)
[ -n "$ip" ] && err "skills/ contains IPv4 addresses:
$ip"

# Exclude lines that contain REDACTED — those are the redaction machinery's own
# placeholders (e.g. the "-----BEGIN PRIVATE KEY-----" template it emits), not secrets.
sec=$(git grep -nE '(BEGIN [A-Z ]*PRIVATE KEY)|((password|passwd|secret|api[_-]?key|token)[[:space:]]*[:=][[:space:]]*[^[:space:]]{6,})' "$REF" -- skills/ 2>/dev/null | grep -v 'REDACTED' || true)
[ -n "$sec" ] && err "skills/ may contain secrets:
$sec"

if [ "$fail" -ne 0 ]; then
  printf '\nPreflight failed — not clean for public push. See PUBLISH POLICY in CLAUDE.md.\n' >&2
  exit 1
fi
printf 'preflight-master OK (%s): no tests/docs, skills generic.\n' "$REF"
