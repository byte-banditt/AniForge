# Run from a fresh process so the local add-on path stays isolated.
$ErrorActionPreference = 'Stop'
$install = Join-Path $env:ProgramFiles 'Blender Foundation\Blender 5.3'
$blender = Join-Path $install 'blender.exe'
$python = Join-Path $install '5.3\python\bin\python.exe'
$local = Join-Path $PSScriptRoot '.local'
$archive = Join-Path $local 'vrm.zip'
$env:BLENDER_USER_SCRIPTS = Join-Path $local 'scripts'
$addons = Join-Path $env:BLENDER_USER_SCRIPTS 'addons'
if (!(Test-Path -LiteralPath $blender)) { throw 'Install Blender 5.3.1 first' }
if (!(Test-Path -LiteralPath $archive)) {
    New-Item -ItemType Directory -Path $local -Force | Out-Null
    Invoke-WebRequest -Uri 'https://github.com/saturday06/VRM-Addon-for-Blender/releases/download/v4.10.7/VRM_Addon_for_Blender-4_10_7.zip' -OutFile $archive
}
if ((Get-FileHash -LiteralPath $archive).Hash -ne '231f0fb16d78b75acb3e22adff7dc435840320914129660d46d5137d2a93684d') {
    throw 'Unexpected VRM add-on archive SHA-256'
}
if (!(Test-Path -LiteralPath (Join-Path $addons 'VRM_Addon_for_Blender-release\__init__.py'))) {
    Expand-Archive -LiteralPath $archive -DestinationPath $addons
}

$flags = '--background', '--factory-startup', '--disable-autoexec', '--offline-mode', '--python-exit-code', '1'
& $blender @flags --python (Join-Path $PSScriptRoot 'g0.py')
if ($LASTEXITCODE) { throw 'Punch render failed' }
& $python (Join-Path $PSScriptRoot 'check.py')
if ($LASTEXITCODE) { throw 'Acceptance checks failed' }
& $blender @flags --python (Join-Path $PSScriptRoot 'preview.py')
if ($LASTEXITCODE) { throw 'Preview encode or playback check failed' }
