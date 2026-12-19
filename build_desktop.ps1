#requires -Version 5.1
<#
包装脚本：调用 build_desktop.py。该脚本本身只包含 ASCII 字符，兼容 Windows PowerShell 5.1。

示例：
    .\build_desktop.ps1
    .\build_desktop.ps1 -SkipDesktopCopy
    .\build_desktop.ps1 -OneFile
#>
param(
    [string]$Python = "",
    [switch]$SkipDesktopCopy,
    [switch]$OneFile,
    [switch]$Portable
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

if (-not $Python) {
    $candidates = @(
        (Join-Path $ProjectRoot ".venv-build\Scripts\python.exe"),
        "D:\Anaconda3\envs\rag_agent\python.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            $Python = $candidate
            break
        }
    }
    if (-not $Python) {
        $Python = "python"
    }
}

$arguments = @("build_desktop.py")
if ($SkipDesktopCopy) {
    $arguments += "--skip-desktop-copy"
}
if ($OneFile) {
    $arguments += "--onefile"
}
if ($Portable) {
    $arguments += "--portable"
}

& $Python @arguments
exit $LASTEXITCODE
