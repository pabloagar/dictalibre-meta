$ErrorActionPreference = 'Stop'
$repoDir = Split-Path -Parent $PSScriptRoot
$config = Get-Content -LiteralPath (Join-Path $repoDir 'data/local/diary.json') -Raw -Encoding utf8 | ConvertFrom-Json
Set-Location -LiteralPath $config.vault
& codex -m gpt-6.2-astra -c model_reasoning_effort=high 'Kira, procesa mi semana'
