"""Finish desktop plugins using this student's official Codex catalog.

No credentials, app bundles or reserved marketplace configuration are copied.
Run again after signing in/opening the desktop app; enabled plugins are kept.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BASE = ('browser', 'chrome', 'codex-app-tools', 'computer-use', 'documents',
        'google-drive', 'pages', 'pdf', 'plan', 'plugin-management',
        'presentations', 'spreadsheets', 'template-creator', 'visualize', 'write-like-me')
OFFICIAL = ('openai-primary-runtime', 'openai-bundled', 'openai-curated-remote', 'openai-curated')
APP_MANAGED = {'browser', 'chrome', 'codex-app-tools', 'computer-use', 'documents',
               'pdf', 'plan', 'presentations', 'spreadsheets', 'template-creator', 'visualize'}


def trusted(row):
    market = row.get('marketplaceName')
    if market not in OFFICIAL:
        return False
    if market == 'openai-curated-remote':
        # This marketplace also contains third-party plugins with duplicate names.
        source = row.get('source') or {}
        identity = source.get('id', '')
        return identity.startswith('plugin_connector_1p_') or (
            row.get('name') == 'pdf' and identity == 'plugin_asdk_app_6af0aac1be5881919da3de5452d3836c')
    return True


def binary():
    explicit = os.environ.get('JARVIS_CODEX')
    if explicit:
        if not Path(explicit).is_file():
            raise RuntimeError('Не найден CLI приложения из JARVIS_CODEX.')
        return explicit
    if sys.platform == 'darwin':
        for root in (Path('/Applications'), Path.home() / 'Applications'):
            for app in ('ChatGPT.app', 'Codex.app'):
                for rel in ('Contents/Resources/codex-cli/bin/codex', 'Contents/Resources/codex'):
                    path = root / app / rel
                    if path.is_file() and os.access(path, os.X_OK):
                        return str(path)
    found = shutil.which('codex')
    if not found:
        raise RuntimeError('Открой настольное приложение ChatGPT с доступом к этому компьютеру.')
    return found


def command(executable, *args):
    return subprocess.run([executable, *args], capture_output=True, encoding='utf-8',
                          timeout=180, check=True)


def available(executable):
    data = json.loads(command(executable, 'plugin', 'list', '--available', '--json').stdout)
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in ('installed', 'available')):
        raise ValueError('Некорректный ответ каталога плагинов.')
    result = {}
    def rank(row):
        return (bool(row.get('installed') and row.get('enabled')), bool(row.get('installed')),
                -OFFICIAL.index(row['marketplaceName']))
    for row in [*data['available'], *data['installed']]:
        name = row.get('name')
        if name in BASE and trusted(row):
            if name not in result or rank(row) > rank(result[name]):
                result[name] = {k: row.get(k) for k in ('name', 'marketplaceName', 'installed', 'enabled', 'installPolicy')}
    return result


def provision(executable, install=True):
    errors = {}
    attempted = []
    failures = (OSError, ValueError, subprocess.SubprocessError)
    try:
        items = available(executable)
    except failures as error:
        return {'ready': False, 'enabled': 0, 'required': len(BASE),
                'plugins': {name: 'catalog_error' for name in BASE},
                'errors': {'catalog': type(error).__name__}, 'attempted': []}
    if install:
        for name in BASE:
            row = items.get(name)
            if row and row.get('installPolicy') not in ('NOT_AVAILABLE', 'DISABLED', 'BLOCKED') and not (row.get('installed') and row.get('enabled')):
                attempted.append(name)
                try:
                    command(executable, 'plugin', 'add', name + '@' + row['marketplaceName'], '--json')
                except failures as error:
                    errors[name] = type(error).__name__
        # A successful command is not evidence that the plugin is enabled.
        if attempted:
            try:
                items = available(executable)
            except failures as error:
                return {'ready': False, 'enabled': 0, 'required': len(BASE),
                        'plugins': {name: 'verification_error' for name in BASE},
                        'errors': {**errors, 'verification': type(error).__name__}, 'attempted': attempted}
    states = {}
    for name in BASE:
        row = items.get(name)
        if row and row.get('installed') and row.get('enabled'):
            states[name] = 'enabled'
        elif name in errors:
            states[name] = 'install_error'
        elif row:
            states[name] = 'disabled' if row.get('installed') else 'needs_install'
        else:
            states[name] = 'needs_desktop_app' if name in APP_MANAGED else 'needs_chatgpt_catalog'
    count = sum(value == 'enabled' for value in states.values())
    return {'ready': count == len(BASE), 'enabled': count, 'required': len(BASE),
            'plugins': states, 'errors': errors, 'attempted': attempted,
            'verified_plugins': items}


def save_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(json.dumps(report, ensure_ascii=False, indent=2).encode())
    os.replace(out.name, path)


def finish(report_path, install=True):
    report = provision(binary(), install)
    save_report(report_path, report)
    print(f"Базовые плагины: {report['enabled']} из {report['required']} включены.", flush=True)
    if report['ready']:
        print('Установка плагинов завершена. Личные аккаунты подключаются отдельно.', flush=True)
    else:
        print('Установка плагинов ещё не завершена: ' + ', '.join(
            name for name, state in report['plugins'].items() if state != 'enabled'), flush=True)
        print('Открой настольный ChatGPT, войди в свой аккаунт и продолжи установку в том же профиле. '
              'Переустанавливать базу и вводить новый код не нужно.', flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    sys.exit(0 if finish(args.report, not args.check)['ready'] else 3)
