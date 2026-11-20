$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
python -m PyInstaller --noconfirm --clean --onefile --windowed --name AntiCheatSwitchboard run.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
Compress-Archive -LiteralPath 'dist/AntiCheatSwitchboard.exe', 'README.md', 'LICENSE' -DestinationPath 'dist/AntiCheatSwitchboard-windows-x64.zip' -Force
Get-FileHash -Algorithm SHA256 -LiteralPath 'dist/AntiCheatSwitchboard.exe', 'dist/AntiCheatSwitchboard-windows-x64.zip' | ForEach-Object { "$($_.Hash.ToLower())  $(Split-Path -Leaf $_.Path)" } | Set-Content -Encoding ascii 'dist/SHA256SUMS.txt'
