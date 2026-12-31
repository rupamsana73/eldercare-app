param([Parameter(Mandatory=$true)][string]$Apk)
$ErrorActionPreference='Stop'
$bt="$env:ANDROID_HOME/build-tools/35.0.0"
$apkPath=(Resolve-Path -LiteralPath $Apk).Path
$details=& "$env:JAVA_HOME/bin/java.exe" -jar "$bt/lib/apksigner.jar" verify --print-certs $apkPath
if($LASTEXITCODE -ne 0 -or !($details -match 'certificate SHA-256 digest: 096317285d64646cde8f8c392240b4e5b2c315b86f17fca404da1d74f3e80248$')){throw 'Wrong signing key or invalid APK'}
$package=(& "$bt/aapt.exe" dump badging $apkPath | Select-Object -First 1)
if($package -notmatch "^package: name='app[.]mediguardian[.]reminders' versionCode='([0-9]+)'"){throw 'Unexpected package'}
$version=[int]$Matches[1]
$target=Join-Path $PSScriptRoot 'release'
$meta=Join-Path $target 'latest.json'
if($version -le (Get-Content $meta -Raw | ConvertFrom-Json).versionCode){throw 'Increase versionCode before publishing'}
$size=(Get-Item $apkPath).Length
if($size -gt 32MB){throw 'Exceeds the size supported by the updater'}
$info=@{versionCode=$version;bytes=$size;sha256=(Get-FileHash $apkPath -Algorithm SHA256).Hash.ToLowerInvariant()}
Copy-Item -LiteralPath $apkPath -Destination (Join-Path $target 'Mediguardian.apk')
$info | ConvertTo-Json -Compress | Set-Content -Encoding ascii $meta
Write-Output "Prepared V$version. Commit both files under android/release together."
