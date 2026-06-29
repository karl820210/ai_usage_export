<#
.SYNOPSIS
    PowerShell mirror of preflight-master.sh — gate before publishing to public master.
.DESCRIPTION
    Verifies a commit is a clean generic deliverable:
      1) tracks no tests/ or docs/
      2) skills/ has no project-specific identifiers / absolute paths / IPv4 / secrets
    Exits non-zero on violation. The enforced gate is the git pre-push hook
    (scripts/hooks/pre-push, run via sh); this script is for manual checks.
.EXAMPLE
    pwsh scripts/preflight-master.ps1            # checks HEAD
    pwsh scripts/preflight-master.ps1 <commit>
#>
param([string]$Ref = "HEAD")

$fail = $false
function Fail($msg) { Write-Error "PREFLIGHT FAIL: $msg"; $script:fail = $true }

$bad = (git ls-tree -r --name-only $Ref) | Where-Object { $_ -match '^(tests|docs)/' }
if ($bad) { Fail "master must not contain tests/ or docs/:`n$($bad -join "`n")" }

$deny = 'panther|usbwebserver|SuperGameCenter|SGC_|fishrpg|karasu|tapirus|LobbyServer|igs\.com\.tw|claude-channels|webgl-bundle-info-md5|webgl-game-device-version|bundle_info_MD5|game_id'
$hits = git grep -nE $deny $Ref -- skills/ 2>$null
if ($hits) { Fail "skills/ contains project-specific identifiers:`n$($hits -join "`n")" }

$absp = git grep -nE '[A-Za-z]:[\\/][A-Za-z0-9_. -]+[\\/]' $Ref -- skills/ 2>$null | Where-Object { $_ -notmatch 'https?://' }
if ($absp) { Fail "skills/ contains absolute machine paths:`n$($absp -join "`n")" }

$ip = git grep -nE '[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}' $Ref -- skills/ 2>$null
if ($ip) { Fail "skills/ contains IPv4 addresses:`n$($ip -join "`n")" }

$sec = git grep -nE '(BEGIN [A-Z ]*PRIVATE KEY)|((password|passwd|secret|api[_-]?key|token)[ \t]*[:=][ \t]*[^ \t]{6,})' $Ref -- skills/ 2>$null | Where-Object { $_ -notmatch 'REDACTED' }
if ($sec) { Fail "skills/ may contain secrets:`n$($sec -join "`n")" }

if ($fail) {
    Write-Error "Preflight failed - not clean for public push. See PUBLISH POLICY in CLAUDE.md."
    exit 1
}
Write-Host "preflight-master OK ($Ref): no tests/docs, skills generic."
