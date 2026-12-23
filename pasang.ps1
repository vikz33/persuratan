# Pemasang Persuratan untuk Windows (PowerShell). Menjalankan ulang = memperbarui; data tidak disentuh.
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$repo = 'vikz33/persuratan'
$tujuan = Join-Path $HOME 'Persuratan'
$tmp = Join-Path $env:TEMP ('persuratan-' + [guid]::NewGuid())
New-Item -ItemType Directory $tmp | Out-Null
Write-Host "Mengunduh Persuratan..."
Invoke-WebRequest -UseBasicParsing "https://codeload.github.com/$repo/zip/refs/heads/main" -OutFile "$tmp\a.zip"
Expand-Archive "$tmp\a.zip" $tmp
if (-not (Test-Path (Join-Path $tujuan 'app'))) { $env:PERSURATAN_BUKA = '1' }  # pemasangan pertama
New-Item -ItemType Directory $tujuan -Force | Out-Null
Copy-Item "$tmp\persuratan-main\*" $tujuan -Recurse -Force
Remove-Item $tmp -Recurse -Force
$pintasan = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Persuratan.lnk'))
$pintasan.TargetPath = "$tujuan\jalankan.bat"
$pintasan.WorkingDirectory = $tujuan
$pintasan.Save()
Write-Host "Terpasang di $tujuan. Pintasan 'Persuratan' ada di Desktop."
& cmd /c "`"$tujuan\pasang.bat`""
Remove-Item Env:PERSURATAN_BUKA -ErrorAction SilentlyContinue
