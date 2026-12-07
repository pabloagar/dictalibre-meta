$ErrorActionPreference = 'Stop'
$rootDir = Split-Path -Parent $PSScriptRoot
$configPath = Join-Path $rootDir 'data/local/diary.json'
$config = Get-Content -LiteralPath $configPath -Raw -Encoding utf8 | ConvertFrom-Json
if (!(Test-Path -LiteralPath (Join-Path $config.vault 'AGENTS.md'))) { throw 'Revisa la ruta de la boveda en diary.json.' }
$launch = Join-Path $PSScriptRoot 'Start-Diary.ps1'
$powerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$startup = [Environment]::GetFolderPath('Startup')
$path = Join-Path $startup 'Diario Coppermind.lnk'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
if ((Test-Path -LiteralPath $path) -and ($link.TargetPath -ne $powerShell -or !$link.Arguments.Contains($launch))) {
    throw 'Existe otro acceso con ese nombre en Inicio de Windows.'
}
$link.TargetPath = $powerShell
$link.Arguments = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$launch`" -NoBrowser"
$link.WorkingDirectory = $rootDir
$link.WindowStyle = 7
$link.Save()
foreach ($name in 'automatic_kira', 'daily_review', 'notify_windows') {
    $config | Add-Member -NotePropertyName $name -NotePropertyValue $true -Force
}
$tempPath = Join-Path (Split-Path -Parent $configPath) ([IO.Path]::GetRandomFileName())
try {
    [IO.File]::WriteAllText($tempPath, ($config | ConvertTo-Json -Depth 20))
    [IO.File]::Replace($tempPath, $configPath, [System.Management.Automation.Language.NullString]::Value)
} finally {
    if (Test-Path -LiteralPath $tempPath) { Remove-Item -LiteralPath $tempPath }
}
