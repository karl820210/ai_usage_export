<#
.SYNOPSIS
    將 ai-usage-record / ai-usage-record-extract 技能安裝到 Claude Code 或 Cursor 的全域技能目錄。

.DESCRIPTION
    來源為本 repo 的 skills\ 目錄。會把兩個技能整包複製到目標編輯器的全域 skills 目錄
    （Claude Code: ~\.claude\skills, Cursor: ~\.cursor\skills）。
    兩個技能彼此用相對路徑互相引用，因此一律一起安裝。
    複製時排除 __pycache__ 與 *.pyc。

.PARAMETER Target
    安裝目標：claude / cursor / both（預設 both）。

.PARAMETER Force
    若目標已存在同名技能，覆寫之（先刪除舊目錄再複製）。未指定時遇到既有技能會略過。

.PARAMETER Uninstall
    移除目標目錄中的這兩個技能，而非安裝。

.EXAMPLE
    .\install.ps1                      # 安裝到 Claude 與 Cursor
    .\install.ps1 -Target claude       # 只裝 Claude Code
    .\install.ps1 -Force               # 覆寫既有
    .\install.ps1 -Uninstall           # 移除
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet('claude', 'cursor', 'both')]
    [string]$Target = 'both',
    [switch]$Force,
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

# 要安裝的技能名稱（= skills\ 下的子目錄名）
$SkillNames = @('ai-usage-record', 'ai-usage-record-extract')

$SourceRoot = Join-Path $PSScriptRoot 'skills'
if (-not (Test-Path $SourceRoot)) {
    throw "找不到來源技能目錄：$SourceRoot"
}

# 目標全域 skills 目錄
$Targets = @{
    claude = Join-Path $HOME '.claude\skills'
    cursor = Join-Path $HOME '.cursor\skills'
}
$SelectedKeys = if ($Target -eq 'both') { @('claude', 'cursor') } else { @($Target) }

function Copy-SkillTree {
    param([string]$SrcDir, [string]$DestDir)

    # 過濾掉 __pycache__ 目錄與 *.pyc 檔
    $items = Get-ChildItem -Path $SrcDir -Recurse -Force | Where-Object {
        $_.FullName -notmatch '[\\/]__pycache__[\\/]?' -and $_.Extension -ne '.pyc'
    }
    New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
    foreach ($item in $items) {
        $relative = $item.FullName.Substring($SrcDir.Length).TrimStart('\', '/')
        $target = Join-Path $DestDir $relative
        if ($item.PSIsContainer) {
            New-Item -ItemType Directory -Path $target -Force | Out-Null
        }
        else {
            $parent = Split-Path $target -Parent
            if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
            Copy-Item -Path $item.FullName -Destination $target -Force
        }
    }
}

foreach ($key in $SelectedKeys) {
    $skillsRoot = $Targets[$key]
    Write-Host ""
    Write-Host "==> $key : $skillsRoot" -ForegroundColor Cyan

    foreach ($name in $SkillNames) {
        $src = Join-Path $SourceRoot $name
        $dest = Join-Path $skillsRoot $name

        if ($Uninstall) {
            if (Test-Path $dest) {
                if ($PSCmdlet.ShouldProcess($dest, 'Remove skill')) {
                    Remove-Item -Path $dest -Recurse -Force
                    Write-Host "   [removed] $name" -ForegroundColor Yellow
                }
            }
            else {
                Write-Host "   [skip]    $name（不存在）"
            }
            continue
        }

        if (-not (Test-Path $src)) {
            Write-Host "   [skip]    $name（來源缺失：$src）" -ForegroundColor Red
            continue
        }

        if ((Test-Path $dest) -and -not $Force) {
            Write-Host "   [skip]    $name（已存在，加 -Force 覆寫）" -ForegroundColor Yellow
            continue
        }

        if ($PSCmdlet.ShouldProcess($dest, 'Install skill')) {
            if (Test-Path $dest) { Remove-Item -Path $dest -Recurse -Force }
            Copy-SkillTree -SrcDir $src -DestDir $dest
            Write-Host "   [ok]      $name" -ForegroundColor Green
        }
    }
}

Write-Host ""
if ($Uninstall) {
    Write-Host "完成。" -ForegroundColor Green
}
else {
    Write-Host "完成。重新開啟 Claude Code / Cursor session 後即可使用 /ai-usage-record 與 /ai-usage-record-extract。" -ForegroundColor Green
}
