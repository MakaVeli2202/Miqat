[CmdletBinding()]
param([string]$Version = "latest")

# Scope preferences even when launched with irm ... | iex.
& {
    param([string]$Requested)
    $ErrorActionPreference = "Stop"
    $ProgressPreference = "SilentlyContinue"
    if ($Requested -ne "latest" -and $Requested -cnotmatch '^v\d+\.\d+\.\d+$') {
        throw "Use latest or a release tag such as v1.5.7."
    }
    $repo = "MakaVeli2202/Miqat"
    $path = if ($Requested -eq "latest") { "latest" } else { "tags/$Requested" }
    Write-Host "Checking the Miqat release..."
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases/$path" -TimeoutSec 30
    $tag = $release.tag_name
    $assets = @($release.assets | Where-Object { $_.name -ceq "Miqat-Setup.exe" -and $_.state -eq "uploaded" })
    if ($release.draft -or $release.prerelease -or $tag -cnotmatch '^v\d+\.\d+\.\d+$' -or
        ($Requested -ne "latest" -and $tag -cne $Requested) -or $assets.Count -ne 1) {
        throw "The requested stable Miqat installer is unavailable."
    }
    $asset = $assets[0]
    $url = "https://github.com/$repo/releases/download/$tag/Miqat-Setup.exe"
    if ($asset.size -le 0 -or $asset.size -gt 192MB -or $asset.browser_download_url -cne $url -or $asset.digest -notmatch '^sha256:[a-f0-9]{64}$') {
        throw "Missing or invalid Miqat installer verification data."
    }
    $folder = Join-Path ([IO.Path]::GetTempPath()) ("Miqat-" + [guid]::NewGuid().ToString("N"))
    $installer = Join-Path $folder "Miqat-Setup.exe"
    New-Item -ItemType Directory -Path $folder | Out-Null
    $process = $null
    try {
        Write-Host "Downloading Miqat $tag..."
        Invoke-WebRequest -Uri $url -OutFile $installer -UseBasicParsing -TimeoutSec 300
        Write-Host "Verifying the installer..."
        if ((Get-Item -LiteralPath $installer).Length -ne $asset.size -or
            ("sha256:" + (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash) -ne $asset.digest) {
            throw "Installer verification failed. Nothing was launched."
        }
        Write-Host "Running Miqat Setup. Complete the installation in the wizard..."
        # Inno's loader waits for its setup child and returns the setup exit code.
        # PowerShell -Wait would also wait for the tray app launched by [Run].
        $process = Start-Process -FilePath $installer -PassThru
        $process.WaitForExit()
        $code = $process.ExitCode
        if ($code -in 2,5) { throw "Miqat installation cancelled (exit $code)." }
        if ($code -ne 0) { throw "Miqat Setup failed (exit $code)." }
        Write-Host "Miqat $tag installation completed."
    } finally {
        if ($null -eq $process -or $process.HasExited) {
            if (Test-Path -LiteralPath $installer) {
                Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
            }
            # Never recursively remove unexpected contents.
            try { [IO.Directory]::Delete($folder, $false) } catch {
                Write-Warning "The temporary installer folder could not be removed: $folder"
            }
        }
        if ($null -ne $process) { $process.Dispose() }
    }
} $Version
