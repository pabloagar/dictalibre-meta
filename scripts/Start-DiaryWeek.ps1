param([switch]$Check)
$ErrorActionPreference = 'Stop'
$repoDir = Split-Path -Parent $PSScriptRoot
$config = Get-Content -LiteralPath (Join-Path $repoDir 'data/local/diary.json') -Raw -Encoding utf8 | ConvertFrom-Json
Set-Location -LiteralPath $config.vault
$cli = (Get-Command codex.exe -ErrorAction SilentlyContinue).Source
if (!$cli) {
    $package = Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1
    if (!$package) { throw 'Se requiere la app de escritorio de Codex o su CLI.' }
    $cli = Join-Path $package.InstallLocation 'app\resources\codex.exe'
}
if ($Check) {
    & $cli login status
} else {
    & $cli -m gpt-6.2-astra -c model_reasoning_effort=high 'Kira, procesa mi semana'
}
exit $LASTEXITCODE
