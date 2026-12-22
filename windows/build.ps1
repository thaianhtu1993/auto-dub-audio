# Run from a clean Windows x64 checkout with PowerShell 7.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$launcherSource = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'Launcher.cs')).FullName
$icon = Join-Path $PSScriptRoot "AutoThuyetMinh.ico"
$installerScript = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'setup.iss')).FullName
Set-Location -LiteralPath (Split-Path $PSScriptRoot)
$build = Join-Path $PWD 'build'
$app = Join-Path $build 'app'
if (Test-Path $build) { throw 'Move the previous build folder before building again.' }
New-Item -ItemType Directory -Path "$app/tools","$app/frontend" | Out-Null

# Pass native absolute paths to the .NET Framework compiler before downloading dependencies.
$launcher = Join-Path $app 'AutoThuyetMinh.exe'
Copy-Item -LiteralPath $icon -Destination $app
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /target:winexe /platform:x64 /codepage:65001 /reference:System.Windows.Forms.dll "/win32icon:$icon" "/out:$launcher" $launcherSource
if (!(Test-Path -LiteralPath $launcher -PathType Leaf)) { throw "Missing launcher: $launcher" }

Push-Location frontend
try {
    npm ci --include=optional --no-audit --no-fund
    npm test
    npm run build
    Copy-Item dist "$app/frontend" -Recurse
} finally { Pop-Location }

# Use a private, relocatable CPython distribution. No end-user PATH changes.
nuget install python -Version 3.11.9 -ExcludeVersion -OutputDirectory $build -NonInteractive -Source https://api.nuget.org/v3/index.json
Move-Item "$build/python/tools" "$app/runtime"
$python = "$app/runtime/python.exe"
& $python -m pip --version
& $python -m pip install --no-warn-script-location --disable-pip-version-check '.[desktop,voice,test]'
& $python -m pip check
Copy-Item backend "$app" -Recurse
Copy-Item README.md "$app"
Copy-Item docs "$app" -Recurse
foreach ($tool in 'ffmpeg.exe','ffprobe.exe') {
    $binary = (Get-Command $tool).Source
    if ($binary -like '*chocolatey\bin\*') {
        # Copy the actual executable rather than the Chocolatey forwarding shim.
        $binary = (Get-ChildItem "$env:ChocolateyInstall/lib/ffmpeg" -Recurse -Filter $tool |
                   Select-Object -First 1).FullName
    }
    Copy-Item $binary "$app/tools/$tool"
}
$env:PATH = "$app/tools;$env:PATH"
& "$app/tools/ffmpeg.exe" -version
& "$app/tools/ffprobe.exe" -version
& $python -X utf8 -m unittest tests.test_desktop tests.test_api tests.test_store tests.test_projects tests.test_timing
Push-Location $app
try {
    & $python -E -s -X utf8 -c "import webview, uvicorn, backend.desktop, backend.api.app, vieneu; assert webview.FileDialog.OPEN is not None"
    & $python -E -s -X utf8 -c "from tokenizers import Tokenizer, models; assert Tokenizer(models.WordLevel({'xin': 0})).encode('xin', add_special_tokens=False).ids == [0]"
} finally { Pop-Location }
& "${env:ProgramFiles(x86)}/Inno Setup 6/ISCC.exe" $installerScript
