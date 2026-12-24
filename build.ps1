$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$assets = 'index.html','style.css','script.js','drape.js','vendor.js','vendor-LICENSE.txt','boo.ico'
$options = foreach ($file in $assets) { '--add-data'; "$file;." }
python -m PyInstaller --clean --noconfirm --onefile --windowed --noupx --icon boo.ico --name Boo --collect-all uiautomation --exclude-module numpy --exclude-module tkinter --exclude-module matplotlib @options main.py
if ($LASTEXITCODE) { throw 'Build failed' }
