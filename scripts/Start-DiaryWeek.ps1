param([switch]$Check, [string]$InputFile, [string]$ResultFile)
$ErrorActionPreference = 'Stop'
$repoDir = Split-Path -Parent $PSScriptRoot
$configPath = if ($env:DICTA_DIARY_CONFIG) { $env:DICTA_DIARY_CONFIG } else { Join-Path $repoDir 'data/local/diary.json' }
$config = Get-Content -LiteralPath $configPath -Raw -Encoding utf8 | ConvertFrom-Json
Set-Location -LiteralPath $config.vault
$cli = (Get-Command codex.exe -ErrorAction SilentlyContinue).Source
if (!$cli) {
    $package = Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1
    if (!$package) { throw 'Se requiere la app de escritorio de Codex o su CLI.' }
    $cli = Join-Path $package.InstallLocation 'app\resources\codex.exe'
}
if ($Check) {
    & $cli login status
} elseif ($ResultFile) {
    $env:CODEX_API_KEY = $null
    $env:OPENAI_API_KEY = $null
    # Windows PowerShell wraps informational native stderr when streams are merged.
    $ErrorActionPreference = 'Continue'
    $auth = & $cli login status 2>&1 | Out-String
    $authCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($authCode -ne 0 -or $auth -notmatch 'ChatGPT') { exit 7 }
    $OutputEncoding = New-Object System.Text.UTF8Encoding($false)
    $schema = Join-Path $repoDir 'backend/diary-week-schema.json'
    Get-Content -Raw -Encoding utf8 -LiteralPath $InputFile | & $cli exec --skip-git-repo-check --ephemeral --sandbox read-only -m gpt-6.2-astra -c model_reasoning_effort=high --output-schema $schema --output-last-message $ResultFile -
} else {
    & $cli -m gpt-6.2-astra -c model_reasoning_effort=high 'Kira, procesa mi semana'
}
exit $LASTEXITCODE
