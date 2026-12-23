[CmdletBinding()]
param(
    [string]$Name,
    [string]$Publisher,
    [string]$PublisherDisplayName,
    [string]$DisplayName = 'صلاتي',
    [switch]$Draft,
    [string]$Python = "$PSScriptRoot\.venv\Scripts\python.exe"
)
$ErrorActionPreference = 'Stop'
if (-not $Draft) {
    if (-not $Name) { $Name = Read-Host 'Partner Center Package/Identity/Name' }
    if (-not $Publisher) { $Publisher = Read-Host 'Partner Center Package/Identity/Publisher' }
    if (-not $PublisherDisplayName) { $PublisherDisplayName = Read-Host 'Partner Center Package/Properties/PublisherDisplayName' }
    if ($Name -notmatch '^[a-zA-Z0-9.-]{3,50}$' -or $Name -eq 'Miqat.LocalDraft' -or
        $Publisher -notmatch '^CN=.+' -or $Publisher -eq 'CN=MiqatDraft' -or
        -not $PublisherDisplayName.Trim() -or -not $DisplayName.Trim()) {
        throw 'Use the exact Product identity values and your reserved display name.'
    }
}
if (-not (Test-Path -LiteralPath $Python)) { throw 'Create .venv or specify -Python.' }
$sdk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10'
$tool = Get-ChildItem "$sdk\bin\*\x64\makeappx.exe" | Sort-Object FullName -Descending | Select-Object -First 1
if (-not $tool) { throw 'Install Windows SDK with MakeAppx.' }
$winmd = Join-Path $sdk ("UnionMetadata\" + $tool.Directory.Parent.Name + "\Windows.winmd")
if (-not (Test-Path -LiteralPath $winmd)) { throw 'Missing SDK Windows.winmd' }
$fx = Join-Path $env:windir 'Microsoft.NET\Framework64\v4.0.30319'
Push-Location $PSScriptRoot
try {
    [xml]$manifest = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'build\store\AppxManifest.xml'))
    if (-not $Draft) {
        $manifest.Package.Identity.SetAttribute('Name', $Name.Trim())
        $manifest.Package.Identity.SetAttribute('Publisher', $Publisher.Trim())
        $manifest.Package.Properties.PublisherDisplayName = $PublisherDisplayName.Trim()
        $manifest.Package.Properties.DisplayName = $DisplayName.Trim()
        $manifest.Package.Applications.Application.VisualElements.SetAttribute('DisplayName',$DisplayName.Trim())
    }
    $tag = if ($Draft) { 'DRAFT' } else { 'Store' }
    $file = Join-Path $PSScriptRoot ("dist\Miqat-" + $tag + "-" + $manifest.Package.Identity.Version + ".msix")
    if (Test-Path -LiteralPath $file) { throw "Output already exists. Move it before rebuilding: $file" }
    $work = Join-Path $PSScriptRoot ("build\msix-" + [guid]::NewGuid().ToString('N'))
    & $Python -m PyInstaller --noconfirm --distpath "$work\dist" --workpath "$work\cache" SalatiStore.spec
    if ($LASTEXITCODE) { throw 'PyInstaller failed.' }
    $stage = Join-Path $work 'dist\SalatiStore'
    & "$fx\csc.exe" /nologo /target:winexe /platform:x64 "/out:$stage\StoreUpdate.exe" "/r:$winmd" "/r:$fx\System.Runtime.WindowsRuntime.dll" "/r:$fx\System.Runtime.dll" build\store\Update.cs
    if ($LASTEXITCODE) { throw 'Update helper compilation failed.' }
    Copy-Item -LiteralPath build\store\Assets -Destination $stage -Recurse
    Copy-Item -LiteralPath build\notices -Destination $stage -Recurse
    $manifest.Save((Join-Path $stage 'AppxManifest.xml'))
    New-Item -ItemType Directory -Force -Path dist | Out-Null
    & $tool.FullName pack /d $stage /p $file
    if ($LASTEXITCODE) { throw 'MSIX packaging failed.' }
    if ($Draft) { Write-Warning 'Local draft only. Do not submit it.' }
    Write-Output $file
} finally {
    Pop-Location
}
