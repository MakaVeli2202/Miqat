[CmdletBinding()]
param([string]$Version = "latest")

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$repository = "MakaVeli2202/Miqat"
$url = if ($Version -eq "latest") {
    "https://github.com/$repository/releases/latest/download/Miqat-Setup.exe"
} else {
    "https://github.com/$repository/releases/download/$Version/Miqat-Setup.exe"
}

$folder = Join-Path ([IO.Path]::GetTempPath()) ("Miqat-" + [guid]::NewGuid().ToString("N"))
$installer = Join-Path $folder "Miqat-Setup.exe"
New-Item -ItemType Directory -Path $folder -Force | Out-Null

try {
    Write-Host "Downloading Miqat..."
    Invoke-WebRequest -Uri $url -OutFile $installer -UseBasicParsing
    if (-not (Test-Path -LiteralPath $installer)) { throw "Miqat installer download failed." }
    Start-Process -FilePath $installer -Wait
} finally {
    Remove-Item -LiteralPath $folder -Recurse -Force -ErrorAction SilentlyContinue
}
