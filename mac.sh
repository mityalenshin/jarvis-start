#!/bin/bash
set -euo pipefail
export PYTHONUTF8=1
src=$(cd "$(dirname "$0")" && pwd)
if [[ -z ${JARVIS_CODEX:-} ]]; then
  for binary in /Applications/{ChatGPT,Codex}.app/Contents/Resources/{codex-cli/bin/codex,codex} "$HOME"/Applications/{ChatGPT,Codex}.app/Contents/Resources/{codex-cli/bin/codex,codex}; do
    if [[ -x "$binary" ]]; then export JARVIS_CODEX="$binary"; break; fi
  done
fi
if [[ -n ${JARVIS_CODEX:-} ]]; then
  [[ -x "$JARVIS_CODEX" ]] || { echo 'Не найден CLI приложения из JARVIS_CODEX.'; exit 1; }
  export PATH="$(dirname "$JARVIS_CODEX"):$PATH"
fi
command -v codex >/dev/null || { echo 'Открой локальный Codex, в котором хочешь установить Джарвиса.'; exit 1; }
runner="$HOME/Library/Application Support/Jarvis-Life/bootstrap/bin/python"
if [[ ! -x "$runner" ]]; then
  if command -v python3.12 >/dev/null; then
    python3.12 -m venv "${runner%/bin/python}"
  elif command -v uv >/dev/null; then
    uv venv --seed --python 3.12 "${runner%/bin/python}"
  elif command -v brew >/dev/null; then
    brew install python@3.12
    "$(brew --prefix python@3.12)/bin/python3.12" -m venv "${runner%/bin/python}"
  else
    echo 'Установи Python 3.12 для macOS с python.org и продолжи. Код пока не использован.'; exit 1
  fi
fi
"$runner" -m pip install --disable-pip-version-check --require-hashes -r "$src/activation.lock"
exec "$runner" -X utf8 "$src/install.py" --desktop "$@"
