# Create the AVD used by the campaign.
#
#   powershell -ExecutionPolicy Bypass -File scripts/new-avd.ps1
#
# Requires: platform-tools, emulator, and
# system-images;android-34;google_apis;x86_64 installed in the SDK below.

param(
    [string]$Name = "vpnqa-api34",
    [string]$Sdk = "E:\Android\Sdk",
    [string]$Device = "pixel_6"
)

$ErrorActionPreference = "Stop"
$avdmanager = Join-Path $Sdk "cmdline-tools\latest\bin\avdmanager.bat"
$image = Join-Path $Sdk "system-images\android-34\google_apis\x86_64"

if (-not (Test-Path $image)) {
    throw "system image missing: $image"
}

Write-Host "creating AVD $Name from $Device"
# avdmanager asks "Do you wish to create a custom hardware profile?" -> no
"no" | & $avdmanager create avd --name $Name --package "system-images;android-34;google_apis;x86_64" --device $Device --force
if ($LASTEXITCODE -ne 0) { throw "avdmanager failed ($LASTEXITCODE)" }

$config = Join-Path $env:USERPROFILE ".android\avd\$Name.avd\config.ini"
if (-not (Test-Path $config)) { throw "config.ini not found: $config" }

# Room for the VPN app, a 1080x2400 screen, and a writable data partition.
$tweaks = @{
    "hw.ramSize"              = "4096"
    "vm.heapSize"             = "512"
    "disk.dataPartition.size" = "6G"
    "hw.keyboard"             = "yes"
    "hw.gpu.enabled"          = "yes"
    "hw.gpu.mode"             = "auto"
    "showDeviceFrame"         = "no"
}

$lines = Get-Content $config
foreach ($key in $tweaks.Keys) {
    $value = $tweaks[$key]
    if ($lines -match "^$([regex]::Escape($key))=") {
        $lines = $lines -replace "^$([regex]::Escape($key))=.*", "$key=$value"
    } else {
        $lines += "$key=$value"
    }
}
Set-Content -Path $config -Value $lines -Encoding ASCII
Write-Host "AVD $Name ready: $config"
