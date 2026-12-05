import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import finish_plugins as plugins
import install


def item(name, installed=True, enabled=True, market='openai-curated-remote'):
    return dict(name=name, installed=installed, enabled=enabled, marketplaceName=market,
                source={'id': 'plugin_connector_1p_fixture'})


class PluginCompletion(unittest.TestCase):
    def test_third_party_duplicate_is_not_an_official_plugin(self):
        third_party = {**item('pages'), 'source': {'id': 'third-party'}}
        response = dict(available=[third_party], installed=[])
        with patch.object(plugins, 'command', return_value=SimpleNamespace(stdout=json.dumps(response))):
            self.assertEqual(plugins.available('codex'), {})

    def test_existing_enabled_wins_over_disabled_duplicate(self):
        response = dict(available=[item('pdf', False, False)], installed=[
            item('pdf', True, True, 'openai-primary-runtime'), item('pdf', True, False)])
        with patch.object(plugins, 'command', return_value=SimpleNamespace(stdout=json.dumps(response))):
            self.assertEqual(plugins.available('codex')['pdf']['marketplaceName'], 'openai-primary-runtime')

    def test_installs_only_missing_base_and_rechecks(self):
        before = {name: item(name) for name in plugins.BASE}
        before['pages'] = item('pages', False, False)
        before['pdf'] = item('pdf', True, False)
        before['sites'] = item('sites', False, False)
        after = {name: item(name) for name in plugins.BASE}
        with patch.object(plugins, 'available', side_effect=[before, after]), patch.object(plugins, 'command') as run:
            result = plugins.provision('codex')
            self.assertTrue(result['ready'])
            self.assertEqual(set(result['attempted']), {'pages', 'pdf'})
            self.assertEqual(run.call_count, 2)
        with patch.object(plugins, 'available', return_value=after), patch.object(plugins, 'command') as run:
            self.assertTrue(plugins.provision('codex')['ready'])
            run.assert_not_called()

    def test_install_success_without_readback_never_means_ready(self):
        before = {'pdf': item('pdf', False, False)}
        with patch.object(plugins, 'available', return_value=before), patch.object(plugins, 'command'):
            result = plugins.provision('codex')
        self.assertFalse(result['ready'])
        self.assertEqual(result['plugins']['pdf'], 'needs_install')

    def test_partial_failures_do_not_stop_other_plugins(self):
        before = {'pages': item('pages', False, False), 'pdf': item('pdf', False, False)}
        after = {'pages': before['pages'], 'pdf': item('pdf')}
        error = subprocess.CalledProcessError(1, ['codex'], stderr='not-for-report')
        with patch.object(plugins, 'available', side_effect=[before, after]), \
             patch.object(plugins, 'command', side_effect=[error, SimpleNamespace(stdout='{}')]):
            result = plugins.provision('codex')
        self.assertEqual(result['plugins']['pages'], 'install_error')
        self.assertEqual(result['plugins']['pdf'], 'enabled')
        self.assertNotIn('not-for-report', json.dumps(result))

    def test_catalog_or_verification_failure_never_falls_back_to_success(self):
        error = subprocess.TimeoutExpired(['codex'], 180)
        for replies, expected in [([error], 'catalog_error'),
                                   ([{'pdf': item('pdf', False, False)}, error], 'verification_error')]:
            with patch.object(plugins, 'available', side_effect=replies), patch.object(plugins, 'command'):
                result = plugins.provision('codex')
            self.assertFalse(result['ready'])
            self.assertEqual(result['plugins']['pdf'], expected)

    def test_empty_profile_requires_app_and_auth_without_invented_installs(self):
        with patch.object(plugins, 'available', return_value={}), patch.object(plugins, 'command') as run:
            result = plugins.provision('codex')
        self.assertFalse(result['ready'])
        self.assertEqual(result['plugins']['documents'], 'needs_desktop_app')
        self.assertEqual(result['plugins']['google-drive'], 'needs_chatgpt_catalog')
        run.assert_not_called()

    def test_resume_uses_bound_invitation_without_reinstall_and_reports_truthfully(self):
        for ready, expected in [(False, 'plugins-error'), (True, 'accounts-pending')]:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / 'invitation').write_text('fixture-only')
                dest = root / 'releases/V1.0.5'
                dest.mkdir(parents=True)
                (dest / '.archive-sha256').write_text('fixture-hash')
                calls = []
                def call(action, *args, **kwargs):
                    calls.append((action, kwargs))
                    return io.BytesIO(json.dumps(dict(version='V1.0.5', sha256='fixture-hash') if action == 'activate' else {}).encode())
                with patch.object(install, 'call', side_effect=call), \
                     patch.object(install, 'checkout') as checkout, \
                     patch.object(plugins, 'finish', return_value={'ready': ready}):
                    args = SimpleNamespace(desktop=True, finish_plugins=True, check=False)
                    if ready:
                        install.run(args, root)
                    else:
                        with self.assertRaises(SystemExit) as failure:
                            install.run(args, root)
                        self.assertEqual(failure.exception.code, 3)
                    checkout.assert_not_called()
                self.assertEqual(calls[-1], ('report', dict(step=expected, version='V1.0.5')))
                self.assertEqual((root / 'invitation').read_text(), 'fixture-only')

    def test_full_install_does_not_report_accounts_pending_with_missing_plugins(self):
        with tempfile.TemporaryDirectory() as temp:
            state = Path(temp) / 'purchase'
            state.mkdir()
            (state / 'invitation').write_text('fixture-only')
            kit = Path(temp) / 'kit'
            (kit / 'app').mkdir(parents=True)
            (kit / 'app/native_setup.py').write_text('# fixture')
            calls = []
            def call(action, *args, **kwargs):
                calls.append((action, kwargs))
                return io.BytesIO(json.dumps(dict(version='V1.0.5', sha256='fixture-hash') if action == 'activate' else {}).encode())
            with patch.object(install, 'call', side_effect=call), \
                 patch.object(install, 'checkout', return_value=kit), \
                 patch.object(install.subprocess, 'run'), \
                 patch.object(plugins, 'finish', return_value={'ready': False}):
                with self.assertRaises(SystemExit) as failure:
                    install.run(SimpleNamespace(desktop=True, finish_plugins=False, check=False), state)
            self.assertEqual(failure.exception.code, 3)
            self.assertEqual([kwargs['step'] for action, kwargs in calls if action == 'report'],
                             ['installing', 'plugins-error'])


if __name__ == '__main__':
    unittest.main()
