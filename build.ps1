param([string]$OutputDir = 'Releases')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
$dotnet = if (Test-Path '.dotnet/dotnet.exe') { '.dotnet/dotnet.exe' } else { 'dotnet' }
$version = & $python -c "from version import APP_VERSION; print(APP_VERSION)"
if ($LASTEXITCODE -ne 0) { throw 'Unable to read app version' }
& $python tools/make_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed' }
& $python -m PyInstaller --noconfirm --clean --onedir --windowed --name InvoiceDesktop --icon "assets/app.ico" --add-data "desktop/index.html;desktop" --add-data "assets/app.ico;assets" --add-data 'tools/refresh_shortcuts.ps1;.' desktop_app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }
& $dotnet tool restore
if ($LASTEXITCODE -ne 0) { throw 'vpk restore failed' }
& $dotnet tool run vpk pack --packId Perfectlink.InvoiceDesktop --packVersion $version --packDir dist/InvoiceDesktop --mainExe InvoiceDesktop.exe --packTitle "請款單產生器" --runtime win-x64 --noPortable --icon "assets/app.ico" --outputDir $OutputDir
if ($LASTEXITCODE -ne 0) { throw 'Velopack pack failed' }
& $python tools/check_icon.py 'dist/InvoiceDesktop/InvoiceDesktop.exe' (Join-Path $OutputDir 'Perfectlink.InvoiceDesktop-win-Setup.exe')
if ($LASTEXITCODE -ne 0) { throw 'Embedded icon verification failed' }
$payloadDir = Join-Path $PSScriptRoot 'build/installer-payload'
New-Item -ItemType Directory -Force -Path $payloadDir | Out-Null
$payload = Join-Path $payloadDir 'VelopackSetup.exe'
Copy-Item -LiteralPath (Join-Path $OutputDir 'Perfectlink.InvoiceDesktop-win-Setup.exe') -Destination $payload -Force
$outResolved = (Resolve-Path -LiteralPath $OutputDir).Path
$iconResolved = (Resolve-Path -LiteralPath 'assets/app.ico').Path
$shortcutScriptResolved = (Resolve-Path -LiteralPath 'tools/refresh_shortcuts.ps1').Path
$wrapperWork = Join-Path $PSScriptRoot 'build/installer-wrapper'
& $python -m PyInstaller --noconfirm --clean --onefile --windowed --name 'Perfectlink.InvoiceDesktop-win-Setup' --icon $iconResolved --add-binary "$((Resolve-Path -LiteralPath $payload).Path);." --add-data "$shortcutScriptResolved;." --distpath $outResolved --workpath $wrapperWork --specpath $wrapperWork (Join-Path $PSScriptRoot 'installer_launcher.py')
if ($LASTEXITCODE -ne 0) { throw 'Folder chooser installer build failed' }
$installer = Join-Path $OutputDir 'Perfectlink.InvoiceDesktop-win-Setup.exe'
$payloadCheck = Start-Process -FilePath (Resolve-Path -LiteralPath $installer).Path -ArgumentList '--verify-payload' -WindowStyle Hidden -Wait -PassThru
if ($payloadCheck.ExitCode -ne 0) { throw 'Embedded Velopack Setup missing' }
& $python tools/check_icon.py 'dist/InvoiceDesktop/InvoiceDesktop.exe' $installer
if ($LASTEXITCODE -ne 0) { throw 'Final installer icon verification failed' }
