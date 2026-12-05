[CmdletBinding()]
param(
    [switch]$CodeFromStdin,
    [switch]$FinishPlugins,
    [Parameter(ValueFromPipeline=$true)][string]$InvitationFromPipe
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
if ($CodeFromStdin) {
    $invitation = if ($PSBoundParameters.ContainsKey("InvitationFromPipe")) { $InvitationFromPipe } else { [Console]::ReadLine() }
    if ([string]::IsNullOrWhiteSpace($invitation)) {
        throw 'Код не поступил через стандартный ввод. Повтори передачу кода.'
    }
}
if (!$env:JARVIS_CODEX) {
    $apps = Get-AppxPackage | Where-Object { $_.Name -match 'OpenAI.*(Codex|ChatGPT)' }
    foreach ($app in $apps) {
        $tool = Get-ChildItem -LiteralPath $app.InstallLocation -Recurse -Filter codex.exe -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($tool) { $env:JARVIS_CODEX = $tool.FullName; break }
    }
}
if (!$env:JARVIS_CODEX) {
    $codex = Get-Command codex.exe -ErrorAction SilentlyContinue
    if ($codex) { $env:JARVIS_CODEX = $codex.Source }
}
if (!$env:JARVIS_CODEX -or !(Test-Path -LiteralPath $env:JARVIS_CODEX -PathType Leaf)) {
    throw 'Открой локальный Codex, в котором хочешь установить Джарвиса. Установщик должен найти codex.exe из этого приложения до ввода кода.'
}
$env:PATH = (Split-Path -Parent $env:JARVIS_CODEX) + ';' + $env:PATH
$python = $null
function Find-Python {
    foreach ($candidate in @('py.exe','python.exe',(Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'))) {
        $exe = Get-Command $candidate -ErrorAction SilentlyContinue
        if (!$exe -or $exe.Source -like '*\Microsoft\WindowsApps\python.exe') { continue }
        $opt = @()
        if ($candidate -eq 'py.exe') { $opt += '-3.12' }
        $found = & $exe.Source @opt -c 'import sys; assert sys.version_info[:2] == (3,12); print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $found) { return $found }
    }
}
$python = Find-Python
if (!$python) {
    & winget.exe install --id Python.Python.3.12 --exact --source winget --scope user --accept-package-agreements --accept-source-agreements
    $python = Find-Python
    if (!$python) { throw 'Установи Python 3.12 для своего пользователя и повтори установку. Код пока не использован.' }
}
$dir = Join-Path $env:LOCALAPPDATA 'Jarvis-Life\bootstrap'
$runner = Join-Path $dir 'Scripts\python.exe'
if (!(Test-Path -LiteralPath $runner)) {
    & $python -m venv $dir
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить загрузчик.' }
}
& $runner -m pip install --disable-pip-version-check --require-hashes -r (Join-Path $PSScriptRoot 'activation.lock')
if ($LASTEXITCODE -ne 0) { throw 'Не удалось установить компоненты загрузчика. Код пока не использован.' }
$flags = @('--desktop')
if ($FinishPlugins) { $flags += '--finish-plugins' }
if ($CodeFromStdin) { $flags += '--stdin' }
if ($CodeFromStdin) {
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $runner
    $script = Join-Path $PSScriptRoot 'install.py'
    $start.Arguments = '-X utf8 "' + $script + '" --desktop --stdin'
    if ($FinishPlugins) { $start.Arguments += ' --finish-plugins' }
    $start.UseShellExecute = $false
    $start.RedirectStandardInput = $true
    $process = [System.Diagnostics.Process]::Start($start)
    $process.StandardInput.WriteLine($invitation)
    $process.StandardInput.Close()
    $process.WaitForExit()
    $installExit = $process.ExitCode
    $process.Dispose()
} else {
    & $runner -X utf8 (Join-Path $PSScriptRoot 'install.py') @flags
    $installExit = $LASTEXITCODE
}
if ($installExit -ne 0) { throw 'Установка прервалась. Продолжи под тем же пользователем Windows.' }
