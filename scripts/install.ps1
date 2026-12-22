<#
.SYNOPSIS
    Zero-admin installer and updater for MirrOS (Windows x64).

.DESCRIPTION
    Downloads the latest Windows release of MirrOS from GitHub Releases,
    verifies its SHA-256 checksum against SHA256SUMS.txt, installs it to
    %LOCALAPPDATA%\MirrOS\MirrOS.exe (or a custom -InstallDir), creates a
    Start Menu shortcut, and launches MirrOS unless -NoLaunch is specified.

.EXAMPLE
    irm https://raw.githubusercontent.com/Cristiant2608/MirrOS/main/scripts/install.ps1 | iex

.EXAMPLE
    .\install.ps1 -NoLaunch -InstallDir "$env:LOCALAPPDATA\MirrOS"
#>
[CmdletBinding()]
param(
    [switch]$NoLaunch,
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'MirrOS')
)

$ErrorActionPreference = 'Stop'

# Ensure TLS 1.2+ on Windows PowerShell 5.1 (GitHub API requires TLS 1.2+)
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch {
    # PowerShell 7+ manages TLS automatically
}

function Test-AppleUsbService {
    <#
    .SYNOPSIS
        Non-destructively checks whether Apple Mobile Device Service or localhost:27015 is available.
        Never requests elevation.
    #>
    [CmdletBinding()]
    param(
        [int]$TimeoutMs = 1000
    )

    $service = Get-Service -Name 'Apple Mobile Device Service' -ErrorAction SilentlyContinue
    if ($service -and $service.Status -eq 'Running') {
        return [pscustomobject]@{
            Available     = $true
            ServiceFound  = $true
            ServiceStatus = $service.Status.ToString()
            TcpReachable  = $false
        }
    }

    $tcpReachable = $false
    $client = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $asyncResult = $client.BeginConnect('127.0.0.1', 27015, $null, $null)
        if ($asyncResult.AsyncWaitHandle.WaitOne($TimeoutMs, $false) -and $client.Connected) {
            $client.EndConnect($asyncResult)
            $tcpReachable = $true
        }
    } catch {
        $tcpReachable = $false
    } finally {
        if ($client) {
            $client.Close()
            $client.Dispose()
        }
    }

    return [pscustomobject]@{
        Available     = $tcpReachable
        ServiceFound  = ($null -ne $service)
        ServiceStatus = if ($service) { $service.Status.ToString() } else { 'Missing' }
        TcpReachable  = $tcpReachable
    }
}

$RepoOwner = 'Cristiant2608'
$RepoName = 'MirrOS'
$ReleaseApiUrl = "https://api.github.com/repos/$RepoOwner/$RepoName/releases/latest"
$Headers = @{
    'User-Agent' = 'MirrOS-Installer'
    'Accept'     = 'application/vnd.github+json'
}

if ([string]::IsNullOrWhiteSpace($InstallDir)) {
    throw 'InstallDir cannot be empty.'
}

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("mirros-install-" + [guid]::NewGuid().ToString('N'))
$prevProgressPreference = $ProgressPreference

try {
    $ProgressPreference = 'SilentlyContinue'

    Write-Host 'MirrOS Installer (Windows x64)' -ForegroundColor Cyan
    Write-Host 'Querying latest release from GitHub...'

    $release = Invoke-RestMethod -Uri $ReleaseApiUrl -Headers $Headers -Method Get
    $tagName = $release.tag_name
    if (-not $release.assets) {
        throw "No release assets found in latest release ($tagName)."
    }

    $exeAsset = $release.assets | Where-Object { $_.name -like 'Mirros-*-Windows.exe' } | Select-Object -First 1
    $sumsAsset = $release.assets | Where-Object { $_.name -eq 'SHA256SUMS.txt' } | Select-Object -First 1

    if (-not $exeAsset) {
        throw "Could not find a 'Mirros-*-Windows.exe' asset in release $tagName."
    }
    if (-not $sumsAsset) {
        throw "Could not find 'SHA256SUMS.txt' in release $tagName. Aborting for security."
    }

    New-Item -ItemType Directory -Path $tempDir -Force | Out-Null
    $tempExe = Join-Path $tempDir $exeAsset.name
    $tempSums = Join-Path $tempDir $sumsAsset.name

    Write-Host "Found MirrOS $tagName ($($exeAsset.name))."
    Write-Host "Downloading $($sumsAsset.name)..."
    Invoke-WebRequest -Uri $sumsAsset.browser_download_url -Headers $Headers -OutFile $tempSums -UseBasicParsing

    Write-Host "Downloading $($exeAsset.name)..."
    Invoke-WebRequest -Uri $exeAsset.browser_download_url -Headers $Headers -OutFile $tempExe -UseBasicParsing

    # Parse expected SHA-256 digest from SHA256SUMS.txt
    $expectedHash = $null
    foreach ($line in (Get-Content -Path $tempSums -Encoding UTF8)) {
        $trimmed = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed) -or $trimmed.StartsWith('#')) {
            continue
        }
        if ($trimmed -match '^([0-9a-fA-F]{64})\s+\*?(.+)$') {
            $candidateHash = $Matches[1].ToLowerInvariant()
            $candidateFile = [System.IO.Path]::GetFileName($Matches[2].Trim())
            if ($candidateFile -ieq $exeAsset.name) {
                $expectedHash = $candidateHash
                break
            }
        }
    }

    if (-not $expectedHash) {
        throw "SHA-256 checksum for '$($exeAsset.name)' was not found in SHA256SUMS.txt. Installation aborted."
    }

    Write-Host 'Verifying SHA-256 checksum...'
    $actualHash = (Get-FileHash -Path $tempExe -Algorithm SHA256).Hash.ToLowerInvariant()

    if ($actualHash -ne $expectedHash) {
        throw "SHA-256 checksum mismatch for $($exeAsset.name)! Expected: $expectedHash, Actual: $actualHash. Installation aborted."
    }

    Write-Host "SHA-256 verified: $actualHash" -ForegroundColor Green

    # Prepare installation directory
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    $targetExe = Join-Path $InstallDir 'MirrOS.exe'

    # If updating an existing installation, stop a running instance from the same path
    $running = Get-Process -Name 'MirrOS' -ErrorAction SilentlyContinue | Where-Object {
        try { $_.Path -ieq $targetExe } catch { $false }
    }
    if ($running) {
        Write-Host 'Stopping running MirrOS instance before updating...' -ForegroundColor Yellow
        $running | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 800
    }

    Write-Host "Installing to $targetExe..."
    try {
        Move-Item -Path $tempExe -Destination $targetExe -Force
    } catch {
        throw "Failed to write '$targetExe'. Please close any running MirrOS window and re-run the installer. ($($_.Exception.Message))"
    }

    # Create Start Menu shortcut (%APPDATA%\Microsoft\Windows\Start Menu\Programs\MirrOS.lnk)
    $startMenuPrograms = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    if (-not (Test-Path -Path $startMenuPrograms)) {
        New-Item -ItemType Directory -Path $startMenuPrograms -Force | Out-Null
    }
    $shortcutPath = Join-Path $startMenuPrograms 'MirrOS.lnk'

    $wsh = New-Object -ComObject WScript.Shell
    $shortcut = $wsh.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $targetExe
    $shortcut.WorkingDirectory = $InstallDir
    $shortcut.IconLocation = "$targetExe,0"
    $shortcut.Description = 'MirrOS - Mirror and control iPhone from PC over Wi-Fi or USB'
    $shortcut.Save()

    Write-Host "Start Menu shortcut created: $shortcutPath"
    Write-Host "MirrOS $tagName installed successfully!" -ForegroundColor Green

    $usbCheck = Test-AppleUsbService -TimeoutMs 1000
    if (-not $usbCheck.Available) {
        Write-Host ''
        Write-Host 'Warning: Apple Mobile Device Service (usbmuxd on 127.0.0.1:27015) was not detected.' -ForegroundColor Yellow
        if ($usbCheck.ServiceFound) {
            Write-Host "Service status: $($usbCheck.ServiceStatus). To use USB, start 'Apple Mobile Device Service' in services.msc (or run: Start-Service 'Apple Mobile Device Service' in an elevated terminal)." -ForegroundColor Yellow
        } else {
            Write-Host 'USB mirroring and control require Apple Mobile Device Service. Install it without modifying MirrOS using either:' -ForegroundColor Yellow
            Write-Host '  winget install Apple.AppleDevices' -ForegroundColor Yellow
            Write-Host '  or install "Apple Devices" from the Microsoft Store.' -ForegroundColor Yellow
        }
        Write-Host ''
    }

    if (-not $NoLaunch) {
        Write-Host 'Launching MirrOS...'
        Start-Process -FilePath $targetExe -WorkingDirectory $InstallDir
    }
} finally {
    $ProgressPreference = $prevProgressPreference
    if (Test-Path -Path $tempDir) {
        Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
