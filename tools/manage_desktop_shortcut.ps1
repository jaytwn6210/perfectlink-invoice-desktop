param(
    [Parameter(Mandatory = $true)][string]$InstallDir,
    [Parameter(Mandatory = $true)][string]$Enabled
)

$ErrorActionPreference = 'Stop'
$app = [System.IO.Path]::GetFullPath((Join-Path $InstallDir 'current\InvoiceDesktop.exe'))
$icon = [System.IO.Path]::GetFullPath((Join-Path $InstallDir 'current\_internal\assets\app.ico'))
if (-not (Test-Path -LiteralPath $app -PathType Leaf)) { throw "App not found: $app" }
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not (Test-Path -LiteralPath $desktop -PathType Container)) { throw 'Desktop folder not found' }
$shell = New-Object -ComObject WScript.Shell
$matching = @(
    Get-ChildItem -LiteralPath $desktop -Filter '*.lnk' -File | Where-Object {
        $link = $shell.CreateShortcut($_.FullName)
        [string]::Equals($link.TargetPath, $app, [StringComparison]::OrdinalIgnoreCase)
    }
)
if ($Enabled -eq 'true') {
    $path = if ($matching.Count) { $matching[0].FullName } else { Join-Path $desktop '請款單產生器-整合流程.lnk' }
    $shortcut = $shell.CreateShortcut($path)
    $shortcut.TargetPath = $app
    $shortcut.WorkingDirectory = Split-Path -Parent $app
    if (Test-Path -LiteralPath $icon -PathType Leaf) { $shortcut.IconLocation = "$icon,0" }
    $shortcut.Save()
} else {
    foreach ($link in $matching) { Remove-Item -LiteralPath $link.FullName }
}
