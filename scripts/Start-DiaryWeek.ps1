param([switch]$Check, [string]$InputFile, [string]$ResultFile, [string]$Schema)
$ErrorActionPreference = 'Stop'
$repoDir = Split-Path -Parent $PSScriptRoot
$configPath = if ($env:DICTA_DIARY_CONFIG) { $env:DICTA_DIARY_CONFIG } else { Join-Path $repoDir 'data/local/diary.json' }
$config = Get-Content -LiteralPath $configPath -Raw -Encoding utf8 | ConvertFrom-Json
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
    if (!$Schema) { throw 'Se requiere el esquema de la etapa.' }
    Set-Location -LiteralPath (Split-Path -Parent $InputFile)
    $editorial = @('--ignore-user-config', '--disable', 'shell_tool', '--disable', 'unified_exec',
                  '--disable', 'apps', '--disable', 'plugins', '--disable', 'browser_use',
                  '--disable', 'computer_use', '--disable', 'hooks', '-c', 'web_search=disabled', '-c', 'project_doc_max_bytes=0')
    Get-Content -Raw -Encoding utf8 -LiteralPath $InputFile | & $cli exec @editorial --skip-git-repo-check --ephemeral --sandbox read-only -m gpt-6.2-astra -c model_reasoning_effort=high --output-schema $schema --output-last-message $ResultFile -
} else {
    Set-Location -LiteralPath $config.vault
    & $cli -m gpt-6.2-astra -c model_reasoning_effort=high 'Kira, procesa mi semana'
}
exit $LASTEXITCODE
