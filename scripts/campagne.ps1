# Run the whole campaign: boot the emulator, install the APK, collect evidence.
#
#   powershell -ExecutionPolicy Bypass -File scripts/campagne.ps1 `
#     -Apk E:\Android\apks\riseupvpn.apk
#
# The tunnel must be established by hand first: Riseup's connect control has
# no accessibility label, so vpnqa cannot tap it (see docs/rapport-campagne.md).
# Psiphon cannot be used on an x86_64 emulator (BUG-01).
#
# The script never edits evidence by hand: every file under evidence/ comes
# from vpnqa, adb, or the emulator itself.

param(
    [string]$Sdk = "E:\Android\Sdk",
    [string]$Avd = "vpnqa-api34",
    [string]$Package = "se.leap.riseupvpn",
    [string]$Apk = "E:\Android\apks\riseupvpn.apk",
    [string]$Out = "evidence\run",
    [int]$Wait = 40,
    [switch]$SkipBoot
)

$ErrorActionPreference = "Stop"
$Emulator = Join-Path $Sdk "emulator\emulator.exe"
$Adb = Join-Path $Sdk "platform-tools\adb.exe"

if (-not $SkipBoot) {
    Write-Host "booting $Avd"
    Start-Process -FilePath $Emulator -ArgumentList @(
        "-avd", $Avd, "-no-snapshot-save", "-no-boot-anim", "-gpu", "auto"
    )
    & $Adb wait-for-device
    do {
        Start-Sleep -Seconds 3
        $booted = (& $Adb shell getprop sys.boot_completed 2>$null).Trim()
    } while ($booted -ne "1")
    Write-Host "boot completed"
}

if (Test-Path $Apk) {
    & $Adb install -r $Apk
} else {
    Write-Warning "APK not found ($Apk): using the version already installed"
}

New-Item -ItemType Directory -Force -Path $Out | Out-Null
Set-Content -Path (Join-Path $Out "environnement.txt") -Encoding UTF8 -Value @(
    "date: $(Get-Date -Format o)",
    "host: $([System.Environment]::OSVersion.VersionString)",
    "avd: $Avd",
    "package: $Package",
    "adb: $(& $Adb version | Select-Object -First 1)",
    "model: $(& $Adb shell getprop ro.product.model)",
    "sdk: $(& $Adb shell getprop ro.build.version.sdk)",
    "fingerprint: $(& $Adb shell getprop ro.build.fingerprint)",
    "apk_sha256: $((Get-FileHash $Apk -Algorithm SHA256).Hash)"
)

& $Adb shell svc power stayon true | Out-Null

python -m vpnqa run --package $Package --apk $Apk --connected --lifecycle --wait $Wait --out $Out
