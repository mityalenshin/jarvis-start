#!/bin/bash
# Called inside the dedicated Jarvis machine as root.
set -Eeuo pipefail
umask 077
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 && $(id -u) == 0 ]] || { echo "Нужна выделенная Ubuntu 24.04."; exit 1; }
[[ $(cat /proc/1/comm) == systemd ]] || { echo "Включи systemd в этой Ubuntu и перезапусти её до ввода кода."; exit 1; }
/usr/bin/python3 -c 'import cryptography' >/dev/null 2>&1 || { apt-get update -qq && apt-get install -y python3-cryptography; }
exec /usr/bin/python3 "$(dirname "$0")/install.py" "$@"
