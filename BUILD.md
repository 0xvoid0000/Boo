# Build and run

The release was built on Windows x64 with Python 3.10. Run these commands in PowerShell from the project folder.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

## Tests

```powershell
python -m unittest test_motion test_personality test_launcher
node test_drape.mjs
```

The cloth tests use Node.js 22.7 or later. You don't need Node to run Boo.

## Standalone Windows build

```powershell
python -m pip install pyinstaller==6.22.3
.\build.ps1
$check = Start-Process .\dist\Boo.exe -ArgumentList '--check' -Wait -PassThru
$check.ExitCode
```

The build includes Python, Qt WebEngine, the renderer and the desktop integration. The startup check opens the overlay, checks that the renderer started and exits. A successful check returns 0.

## Renderer

The bundled vendor.js contains Three.js 0.180.0 and the postprocessing passes used by script.js. To rebuild it after changing vendor-entry.js, run the following commands.

```powershell
npm install --no-save three@0.180.0 esbuild
npx esbuild vendor-entry.js --bundle --minify --format=esm --outfile=vendor.js
```

The Three.js license is in [vendor-LICENSE.txt](vendor-LICENSE.txt).
