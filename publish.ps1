param([switch]$Publish)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = if (Test-Path '.venv/Scripts/python.exe') { '.venv/Scripts/python.exe' } else { 'python' }
$version = & $python -c "from version import APP_VERSION; print(APP_VERSION)"
$appId = & $python -c "from version import APP_ID; print(APP_ID)"
if ($LASTEXITCODE -ne 0) { throw 'Unable to read release identity' }
& $python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Python tests failed' }
node tests/test_gate.cjs
if ($LASTEXITCODE -ne 0) { throw 'Update gate test failed' }
$output = Join-Path $PSScriptRoot ("build-publish/$version-" + [guid]::NewGuid().ToString('N'))
./build.ps1 -OutputDir $output
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$assets = @(
    (Join-Path $output "$appId-win-Setup.exe"),
    (Join-Path $output "$appId-$version-full.nupkg"),
    (Join-Path $output 'releases.win.json'),
    (Join-Path $output 'RELEASES'),
    (Join-Path $output 'assets.win.json')
)
foreach ($asset in $assets) { if (-not (Test-Path -LiteralPath $asset -PathType Leaf)) { throw "Missing asset: $asset" } }
$feed = Get-Content -LiteralPath (Join-Path $output 'releases.win.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($feed.Assets.Count -ne 1 -or $feed.Assets[0].PackageId -ne $appId -or $feed.Assets[0].Version -ne $version) {
    throw 'Release feed identity mismatch'
}
if ($Publish) {
    gh release create "workflow-v$version" @assets --repo 'jaytwn6210/perfectlink-invoice-desktop' --title "請款單產生器｜整合流程 v$version" --notes '擷取來源 Excel 時會保留已選欄位的儲存格註備與作者；合約號碼輸入區已貼合內容。' --latest
    if ($LASTEXITCODE -ne 0) { throw 'GitHub Release failed' }
}
