param([int]$Repeticiones = 3)
$ErrorActionPreference = 'Stop'
if ($Repeticiones -lt 1) { throw 'Indica al menos una repetición.' }
$repoDir = Split-Path -Parent $PSScriptRoot
$testDir = Join-Path $env:TEMP ('dicta-diario-long-' + [guid]::NewGuid().ToString('N'))
$inboxDir = Join-Path $testDir 'in'
New-Item -ItemType Directory -Path $inboxDir -Force | Out-Null
Add-Type -AssemblyName System.Speech
$texts = @('Al principio aprendí a guardar el archivo original.', 'En el centro comprobé los datos con una prueba.', 'Al final todavía tengo dudas sobre la memoria.')
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$spanish = $voice.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-*' } | Select-Object -First 1
if (!$spanish) { throw 'Se requiere una voz española instalada para esta prueba.' }
$voice.SelectVoice($spanish.VoiceInfo.Name)
for ($i = 0; $i -lt $texts.Count; $i++) {
    $voice.SetOutputToWaveFile("$testDir\$i.wav")
    $voice.Speak($texts[$i])
    $voice.SetOutputToNull()
}
$voice.Dispose()
foreach ($seconds in @(300, 900, 1800)) {
    $mid = $seconds * 500
    $end = ($seconds - 12) * 1000
    $mix = "[1:a]adelay=${mid}:all=1[b];[2:a]adelay=${end}:all=1[c];[0:a][b][c]amix=inputs=3:normalize=0,apad[out]"
    & ffmpeg -v error -y -i "$testDir\0.wav" -i "$testDir\1.wav" -i "$testDir\2.wav" -filter_complex $mix -map '[out]' -t $seconds -ar 16000 -ac 1 -c:a aac "$inboxDir\$seconds.m4a"
    if ($LASTEXITCODE) { throw 'Falló la creación de audio sintético.' }
}
Push-Location $repoDir
try {
    for ($i = 1; $i -le $Repeticiones; $i++) {
        & .\.venv\Scripts\python.exe -c "import sys,json;from pathlib import Path;sys.path.insert(0,'backend');from diary import process;p=Path(sys.argv[1]);v=p/sys.argv[2];r=process(v,p/'in');r['duplicate']=process(v,p/'in');r['markers']={n.name:all(w in n.read_text(encoding='utf8').lower() for w in ('original','datos','memoria')) for n in v.glob('*.md')};print(json.dumps(r),flush=True);(p/(sys.argv[2]+'.json')).write_text(json.dumps(r));sys.exit(bool(r['errors']) or len(r['completed'])!=3 or not all(r['markers'].values()) or bool(r['duplicate']['completed']))" $testDir "r$i"
        if ($LASTEXITCODE) { throw "Falló la repetición $i. Resultados en $testDir" }
    }
} finally { Pop-Location }
Write-Output "Voz: $($spanish.VoiceInfo.Name). Resultados: $testDir"
