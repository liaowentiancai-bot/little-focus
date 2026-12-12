param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & $Python -m PyInstaller --clean --noconfirm --onefile --windowed --noupx --log-level WARN `
        --workpath .build --distpath release --name LittleFocus --icon timer-green.ico `
        --add-data 'timer-green.ico:.' pomodoro.pyw
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
    Get-Item -LiteralPath 'release/LittleFocus.exe' | Select-Object Name,Length
} finally {
    Pop-Location
}
