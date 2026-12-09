# Nour Files - install and test the Windows Full-Setup.exe on a clean Windows (GitHub Actions, windows-latest).
#   ci-windows-test.ps1 -Setup <exe> -Out <folder>
# Installs quietly as a normal user, checks shortcuts and the Settings > Apps entry, checks the libraries,
# runs the app's own self-test twice (a RAR5 and a RAR4 file with non-English names), takes a picture of the
# real window started the way the shortcut starts it, uninstalls, and writes summary.txt. Exit 1 if anything failed.
param(
    [Parameter(Mandatory = $true)][string]$Setup,
    [string]$Out = "ci-out"
)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Out | Out-Null
$Out = (Resolve-Path $Out).Path
$Summary = Join-Path $Out 'summary.txt'
Set-Content -Path $Summary -Value "Nour Files - Windows install test, $(Get-Date -Format 'yyyy-MM-dd HH:mm') UTC" -Encoding UTF8
$script:Failed = 0
function Check([bool]$ok, [string]$text) {
    $line = $(if ($ok) { "PASS  " } else { "FAIL  " }) + $text
    Write-Host $line
    Add-Content -Path $Summary -Value $line -Encoding UTF8
    if (-not $ok) { $script:Failed++ }
}

$os = Get-CimInstance Win32_OperatingSystem
Add-Content -Path $Summary -Value "Windows: $($os.Caption) $($os.Version)" -Encoding UTF8
$exe = Get-Item $Setup
Add-Content -Path $Summary -Value "Setup: $($exe.Name)  $([math]::Round($exe.Length / 1MB)) MB  sha256 $((Get-FileHash $exe -Algorithm SHA256).Hash.ToLower())" -Encoding UTF8

# A full-HD screen like the office PCs (the runner starts at 1024 x 768, too narrow for the 1400 px test window)
try { Set-DisplayResolution -Width 1920 -Height 1080 -Force -ErrorAction Stop } catch { Write-Host "screen size unchanged: $_" }
Add-Content -Path $Summary -Value "Screen: $((Get-CimInstance Win32_VideoController | Select-Object -First 1).CurrentHorizontalResolution) x $((Get-CimInstance Win32_VideoController | Select-Object -First 1).CurrentVerticalResolution)" -Encoding UTF8

Write-Host "== quiet install (/S) as a normal user"
$p = Start-Process -FilePath $exe.FullName -ArgumentList '/S' -Wait -PassThru
Check ($p.ExitCode -eq 0) "Setup /S finished (exit code $($p.ExitCode))"
$Inst = Join-Path $env:LOCALAPPDATA 'Programs\Nour Files'
$Py = Join-Path $Inst 'python\python.exe'
$PyW = Join-Path $Inst 'python\pythonw.exe'
$Run = Join-Path $Inst 'app\run.py'
Check (Test-Path $PyW) "Its own Python is installed (python\pythonw.exe)"
Check (Test-Path $Run) "The app is installed (app\run.py)"
$Desktop = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Nour Files.lnk'
$StartMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Nour Files.lnk'
Check (Test-Path $Desktop) "Desktop shortcut"
Check (Test-Path $StartMenu) "Start Menu shortcut"
$Key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\NourFiles'
Check (Test-Path $Key) "Listed in Settings > Apps"
if (Test-Path $Desktop) {
    $sc = (New-Object -ComObject WScript.Shell).CreateShortcut($Desktop)
    Check ($sc.TargetPath -ieq $PyW -and $sc.Arguments -like '*run.py*') "The shortcut starts Nour Files without a console window ($($sc.TargetPath) $($sc.Arguments))"
}

Write-Host "== libraries"
$libs = & $Py -X utf8 -c "import sys, PySide6, PySide6.QtWidgets, PySide6.QtMultimedia, PySide6.QtMultimediaWidgets, PySide6.QtSvg, pymupdf, imageio_ffmpeg, os; f = imageio_ffmpeg.get_ffmpeg_exe(); print(sys.version.split()[0], PySide6.__version__, pymupdf.__version__, os.path.basename(f), os.path.exists(f))" 2>&1
Check ($LASTEXITCODE -eq 0) "Python, PySide6 (with video), PyMuPDF and ffmpeg load: $libs"
$version = & $Py -X utf8 $Run --version 2>&1
Check ($version -like 'Nour Files *') "nour-files --version: $version"

Write-Host "== sample RAR files (libarchive's own test files)"
$Samples = Join-Path $Out 'samples'
New-Item -ItemType Directory -Force $Samples | Out-Null
foreach ($n in @('test_read_format_rar5_stored', 'test_read_format_rar_unicode')) {
    $uu = Join-Path $Samples "$n.rar.uu"
    Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/libarchive/libarchive/master/libarchive/test/$n.rar.uu" -OutFile $uu
    & $Py -I -c @"
import binascii, sys
out = bytearray(); on = False
for line in open(sys.argv[1], 'rb'):
    if line.startswith(b'begin '): on = True; continue
    if line.strip() == b'end': break
    if on and line.strip(): out += binascii.a2b_uu(line)
open(sys.argv[2], 'wb').write(out)
"@ $uu (Join-Path $Samples "$n.rar")
}

$env:PYTHONIOENCODING = 'utf-8'
foreach ($case in @(@('rar5', 'test_read_format_rar5_stored'), @('rar4', 'test_read_format_rar_unicode'))) {
    $tag = $case[0]
    Write-Host "== self-test ($tag)"
    $env:NOUR_TEST_RAR = Join-Path $Samples "$($case[1]).rar"
    $st = Join-Path $Out "selftest-$tag"
    & $Py -X utf8 $Run --selftest $st 2>&1 | Tee-Object -FilePath (Join-Path $Out "selftest-$tag.log") | Out-Host
    $code = $LASTEXITCODE
    $first = if (Test-Path "$st\report.txt") { (Get-Content "$st\report.txt" -Encoding UTF8 -TotalCount 1) } else { 'no report' }
    Check ($code -eq 0) "Self-test with a $tag file: $first"
}
Remove-Item Env:\NOUR_TEST_RAR

Write-Host "== the real window, started like the shortcut (pythonw, no console)"
$env:NOUR_FILES_HOME = Join-Path $Out 'shot-home'
$shot = Join-Path $Out 'real window.png'
$files = Join-Path $Out 'selftest-rar5\files'
$launchArgs = @('-X', 'utf8', "`"$Run`"", '--no-welcome', '--size', '1400x880', '--open', "`"$files`"",
          '--select', "`"$files\R40 render.jpg`"", '--private-clipboard', '--data-dir', "`"$($env:NOUR_FILES_HOME)\data`"",
          '--screenshot', "`"$shot`"", '--delay', '4000')
$w = Start-Process -FilePath $PyW -ArgumentList $launchArgs -PassThru
$null = $w.WaitForExit(90000)
Check (Test-Path $shot) "Nour Files opens its window and takes a picture of it"
Remove-Item Env:\NOUR_FILES_HOME

Write-Host "== quiet uninstall"
$un = Join-Path $Inst 'Uninstall Nour Files.exe'
Start-Process -FilePath $un -ArgumentList '/S' -Wait
for ($i = 0; $i -lt 60 -and ((Test-Path $Run) -or (Test-Path $Key)); $i++) { Start-Sleep -Seconds 1 }
Check (-not (Test-Path $Run)) "Uninstall removes the app"
Check (-not (Test-Path $Desktop) -and -not (Test-Path $StartMenu)) "...and its shortcuts"
Check (-not (Test-Path $Key)) "...and its Settings > Apps entry"

Add-Content -Path $Summary -Value "" -Encoding UTF8
Add-Content -Path $Summary -Value $(if ($script:Failed -eq 0) { "ALL PASSED" } else { "$($script:Failed) FAILED" }) -Encoding UTF8
Get-Content $Summary -Encoding UTF8 | Out-Host
if ($script:Failed -ne 0) { exit 1 }
exit 0
