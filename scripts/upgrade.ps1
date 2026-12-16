#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ProjectDir,
    [Parameter(Mandatory)][string]$MaintenanceCommit,
    [Parameter(Mandatory)][string]$StateDir,
    [Parameter(Mandatory)][string]$OutputDir,
    [Parameter(Mandatory)][string]$Tag,
    [Parameter(Mandatory)][string]$ExpectedCommit,
    [switch]$HostsStopped
)
$ErrorActionPreference = 'Stop'
try {
    $toolRoot = Split-Path -Parent $PSScriptRoot
    if ($MaintenanceCommit -cnotmatch '^[a-f0-9]{40}$' -or -not $HostsStopped) { throw 'preflight' }
    $actual = git -C $toolRoot rev-parse HEAD 2>$null
    if ($LASTEXITCODE -ne 0 -or $actual -cne $MaintenanceCommit) { throw 'identity' }
    $modified = git -C $toolRoot status --porcelain --untracked-files=all -- scripts src pyproject.toml uv.lock 2>$null
    if ($LASTEXITCODE -ne 0 -or $modified) { throw 'dirty' }
    & "$toolRoot/.venv/Scripts/python.exe" -E -s -B "$PSScriptRoot/maintenance.py" upgrade $ProjectDir $MaintenanceCommit $StateDir $OutputDir $Tag $ExpectedCommit 2>$null
    exit $LASTEXITCODE
} catch {
    Write-Output 'UPGRADE_FAILED step=1 original=unknown current=unknown backup=none action=check-tools-and-hosts'
    exit 1
}
