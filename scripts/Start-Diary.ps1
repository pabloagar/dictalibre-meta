param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$rootDir = Split-Path -Parent $PSScriptRoot
$url = 'http://127.0.0.1:8791'
function Test-Diary {
    try { return (Invoke-RestMethod "$url/state" -TimeoutSec 2).service -eq 'dicta-diario' }
    catch { return $false }
}
if (!(Test-Diary)) {
    $python = Join-Path $rootDir '.venv\Scripts\python.exe'
    $process = Start-Process $python -ArgumentList 'backend/diary-server.py' -WorkingDirectory $rootDir -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 30; $i++) {
        if (Test-Diary) { break }
        if ($process.HasExited) { throw 'El diario no pudo iniciar. Comprueba data/local/diary.json y el puerto 8791.' }
        Start-Sleep -Milliseconds 300
    }
    if (!(Test-Diary)) { throw 'El diario local no respondió.' }
}
if (!$NoBrowser) {
    $edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
    if (Test-Path -LiteralPath $edge) {
        Start-Process -FilePath $edge -ArgumentList "--app=$url"
    } else {
        Start-Process $url
    }
}
Write-Output $url
