[CmdletBinding()]
param([switch]$CodeFromStdin)
$ErrorActionPreference = 'Stop'
$distro = 'Jarvis-Life'
$wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
if (-not $wsl) { throw 'Включите WSL 2 по инструкции Microsoft в README. После перезагрузки продолжите эту же установку.' }
$names = @(& wsl.exe --list --quiet 2>$null | ForEach-Object { ($_ -replace "`0",'').Trim() })
$state = Join-Path $env:LOCALAPPDATA 'Jarvis-Life-Setup'
$marker = Join-Path $state 'wsl-owner'
if ($names -contains $distro -and !(Test-Path -LiteralPath $marker)) { throw 'Имя Jarvis-Life занято другой средой. Существующая среда сохранена.' }
if ($names -notcontains $distro) {
    $help = (& wsl.exe --help | Out-String) -replace "`0",''
    if ($help -notmatch '--name') { throw 'Для отдельной среды нужен актуальный WSL 2. Обновите WSL командой wsl --update и повторите.' }
    New-Item -ItemType Directory -Force $state | Out-Null
    New-Item -ItemType File -Force $marker | Out-Null
    & wsl.exe --install Ubuntu-24.04 --name $distro --no-launch
    if ($LASTEXITCODE -ne 0) { throw 'Подготовка WSL ещё не завершена. Если Windows запросила перезагрузку, продолжите после неё.' }
}
$linuxPath = (& wsl.exe -d $distro -u root -- wslpath -a "$PSScriptRoot") -join ''
if ($LASTEXITCODE -ne 0 -or !( $linuxPath.Trim().StartsWith('/') )) { throw 'WSL не смог открыть папку загрузчика.' }
$guest = $linuxPath.Trim() + '/guest.sh'
if ($CodeFromStdin) {
    $code = [Console]::ReadLine()
    $code | & wsl.exe -d $distro -u root -- bash $guest --stdin
} else {
    & wsl.exe -d $distro -u root -- bash $guest
}
if ($LASTEXITCODE -ne 0) { throw 'Установка остановилась. Для продолжения запустите её снова в той же среде.' }
Write-Host 'Первый чат: wsl.exe -d Jarvis-Life -u jarvis --cd "/home/jarvis/Старт/Начать с этой папки" -- codex'
