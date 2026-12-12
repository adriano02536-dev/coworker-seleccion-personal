# Rutina diaria del Coworker (0 tokens). Registrar con:
#   schtasks /Create /SC DAILY /ST 07:30 /TN "Coworker diario" /TR "powershell -NoProfile -File \"<ruta>\scripts\diario.ps1\""
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
New-Item -ItemType Directory -Force "salidas\logs" | Out-Null
$log = "salidas\logs\diario_$(Get-Date -Format yyyyMMdd).log"
& "$raiz\.venv\Scripts\python.exe" -m coworker diario *>&1 | Select-Object -First 80 | Out-File -Encoding utf8 $log
