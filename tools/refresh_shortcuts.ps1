param([Parameter(Mandatory = $true)][string]$InstallDir)

$ErrorActionPreference = 'Stop'
$app = [System.IO.Path]::GetFullPath((Join-Path $InstallDir 'current\InvoiceDesktop.exe'))
$icon = [System.IO.Path]::GetFullPath((Join-Path $InstallDir 'current\_internal\assets\app.ico'))
if (-not (Test-Path -LiteralPath $app -PathType Leaf)) { throw "App not found: $app" }
if (-not (Test-Path -LiteralPath $icon -PathType Leaf)) { throw "Icon not found: $icon" }

$shell = New-Object -ComObject WScript.Shell
$folders = @(
    [Environment]::GetFolderPath('Desktop'),
    [Environment]::GetFolderPath('CommonDesktopDirectory'),
    [Environment]::GetFolderPath('Programs'),
    [Environment]::GetFolderPath('CommonPrograms')
) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique

$updated = 0
foreach ($folder in $folders) {
    Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
        $shortcut = $shell.CreateShortcut($_.FullName)
        if ([string]::Equals($shortcut.TargetPath, $app, [StringComparison]::OrdinalIgnoreCase)) {
            $shortcut.IconLocation = "$icon,0"
            $shortcut.Save()
            $updated++
        }
    }
}

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ShellRefresh {
    [DllImport("shell32.dll")]
    public static extern void SHChangeNotify(uint eventId, uint flags, IntPtr item1, IntPtr item2);
}
'@
[ShellRefresh]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
Write-Output "Updated $updated shortcut icon(s)."
