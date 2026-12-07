param([switch]$Publish)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
$dotnet = if (Test-Path '.dotnet/dotnet.exe') { '.dotnet/dotnet.exe' } else { 'dotnet' }
$version = & $python -c "from version import APP_VERSION; print(APP_VERSION)"
if ($LASTEXITCODE -ne 0) { throw 'Unable to read app version' }
& $python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Python tests failed' }
node tests/test_gate.cjs
if ($LASTEXITCODE -ne 0) { throw 'Update gate test failed' }
$out = Join-Path $PSScriptRoot 'build-publish'
$root = (Resolve-Path -LiteralPath $PSScriptRoot).Path
if (Test-Path -LiteralPath $out) {
    $resolved = (Resolve-Path -LiteralPath $out).Path
    if ($resolved -ne (Join-Path $root 'build-publish')) { throw 'Unexpected output path' }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
./build.ps1 -OutputDir $out
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$feed = Get-Content -LiteralPath (Join-Path $out 'releases.win.json') -Raw | ConvertFrom-Json
if ($feed.Assets.Count -ne 1 -or $feed.Assets[0].Version -ne $version) { throw 'Unexpected release feed version' }
$package = Join-Path $out "Perfectlink.InvoiceDesktop-$version-full.nupkg"
$archive = [System.IO.Compression.ZipFile]::OpenRead($package)
try {
    $entry = $archive.Entries | Where-Object { $_.FullName -like '*desktop/index.html' } | Select-Object -First 1
    if (-not $entry) { throw 'Desktop HTML missing from release' }
    $reader = [System.IO.StreamReader]::new($entry.Open())
    try { $html = $reader.ReadToEnd() } finally { $reader.Dispose() }
    if ($html.Contains('window.SAMPLE_WB =')) { throw 'Embedded source workbook found' }
    if (-not $html.Contains('id="updateGate"')) { throw 'Mandatory update gate missing' }
} finally { $archive.Dispose() }
$env:VPK_TOKEN = gh auth token
if ($LASTEXITCODE -ne 0 -or -not $env:VPK_TOKEN) { throw 'GitHub CLI login is required' }
try {
    $args = @('tool','run','vpk','upload','github','--outputDir',$out,'--repoUrl','https://github.com/jaytwn6210/perfectlink-invoice-releases','--tag',"v$version")
    if ($Publish) { $args += '--publish' }
    & $dotnet @args
    if ($LASTEXITCODE -ne 0) { throw 'Release upload failed' }
} finally {
    Remove-Item Env:VPK_TOKEN -ErrorAction SilentlyContinue
}
