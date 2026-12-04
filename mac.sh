#!/bin/bash
set -Eeuo pipefail
command -v multipass >/dev/null || { echo "Установи Multipass для macOS по ссылке из README, затем продолжи."; exit 1; }
vm=jarvis-life
marker="$HOME/Library/Application Support/Jarvis Life/setup/multipass-owner"
if multipass info "$vm" >/dev/null 2>&1; then
    [[ -f "$marker" ]] || { echo "Имя jarvis-life уже занято. Эта машина сохранена."; exit 1; }
    multipass start "$vm"
else
    mkdir -p "$(dirname "$marker")"
    touch "$marker"
    multipass launch 24.04 --name "$vm" --cpus 3 --memory 8G --disk 60G
fi
src=$(cd "$(dirname "$0")" && pwd)
work=$(multipass exec "$vm" -- mktemp -d)
multipass transfer "$src/guest.sh" "$src/install.py" "$vm:$work/"
multipass exec "$vm" -- sudo bash "$work/guest.sh" "$@"
echo 'Первый чат: multipass shell jarvis-life, затем sudo -iu jarvis и codex -C "/home/jarvis/Старт/Начать с этой папки"'
