#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Hardware-free build checks. Never consult host units or station settings."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import stage
import provision


class Contract(unittest.TestCase):
    def test_retained_daemon_checks_live_listener_settings(self):
        live = {'schema':'advanced-settings/1', 'role':'pi', 'settings':{
            'Operation.Web Port':{'saved':31415}, 'Operation.Socket Port':{'saved':31416}}}
        with (patch.object(provision.state, 'read_listeners', return_value=dict(web_port=31415, socket_port=31416)),
              patch.object(provision.subprocess, 'check_output', side_effect=lambda *a, **k:json.dumps(live))):
            provision.check_live_listeners()
            live['settings']['Operation.Web Port']['saved'] = 31417
            with self.assertRaises(ValueError):
                provision.check_live_listeners()

    def test_fresh_handback_after_dpkg(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(provision, 'UNITS', Path(temp)), \
                patch.object(provision, 'check'), patch.object(provision, 'run') as run, \
                patch.object(provision.subprocess, 'check_output', return_value='loaded'):
            for web in (False, True):
                units = ['wsprrypi-maintenance.service', 'wsprrypi.service']
                if web:
                    (Path(temp)/provision.WEB).touch()
                    units.append(provision.WEB)
                run.reset_mock()
                provision.start()
                expected = [('/usr/bin/systemctl', 'daemon-reload')]
                for unit in units:
                    expected.extend([('/usr/bin/systemctl', 'enable', unit),
                                     ('/usr/bin/deb-systemd-invoke', 'start', unit)])
                if web:
                    expected.append(('/usr/bin/deb-systemd-invoke', 'reload', 'apache2.service'))
                self.assertEqual([c.args for c in run.call_args_list], expected)

    def test_packaged_picotool(self):
        with tempfile.TemporaryDirectory() as work, patch.object(stage, 'CORE', Path(work)), \
                patch.object(stage, 'LIB', Path(work)/'usr/lib/wsprrypi'):
            stage.stage_helpers()
            path = stage.LIB/'pico-usb/entry.py'
            spec = importlib.util.spec_from_file_location('usb_entry', path)
            entry = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(entry)
            manifest = dict(installer_version='test', firmware_manifest_schema='1', source='fixture')
            payload = {'release-manifest-1.schema.json': b'{}', 'usb_installer.py': b"""
import json
INSTALLER_VERSION = 'test'
def main(args, schema_bytes):
    print(json.dumps(dict(schema='wsprrypico-usb-result/1', installer_version='test', args=args)))
    return 0
"""}
            for op in ('discover', 'upgrade', 'recover'):
                code, result = entry.invoke(manifest, payload, [op])
                self.assertEqual(code, 0)
                self.assertEqual(result['args'], [op, '--picotool=/usr/bin/picotool'])
            for option in ('--picotool=/tmp/other', '--picotool', '--download-picotool'):
                with self.assertRaisesRegex(ValueError, 'system picotool'):
                    entry.invoke(manifest, payload, ['discover', option])

    def test_station(self):
        with tempfile.TemporaryDirectory() as work, patch.object(stage, 'CORE', Path(work).resolve()), patch.object(stage, 'LIB', Path(work).resolve()/'usr/lib/wsprrypi'):
            stage.stage_helpers()
            for file in stage.LIB.rglob('*.py'):
                compile(file.read_bytes(), str(file), 'exec')
            stage.rp1_qualification.evidence_assets(stage.LIB/'rp1-qualification',
                json.loads((stage.LIB/'rp1-qualification-lock.json').read_bytes()))
            path = stage.LIB/'history_install.py'
            spec = importlib.util.spec_from_file_location('adapter', path)
            adapter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(adapter)
            self.assertEqual(adapter.FRAGMENT, Path('/usr/lib/systemd/system/wsprrypi.service'))
            self.assertEqual(adapter.POLICY, stage.LIB.resolve()/'history-station.json')
            self.assertTrue(adapter.POLICY.is_file())
            self.assertEqual(adapter.STATION_PYTHON, Path('/opt/wsprry-history/bin/python'))
            command = '/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state'
            with self.assertRaises(ValueError):
                adapter.arguments(command.replace('/usr/', '/usr/local/'))
            for program, expected in (('/usr/bin/wsprrypi', True), ('/usr/local/bin/wsprrypi', None)):
                argv = [program, '-J', adapter.FLAG]
                with patch.object(adapter, 'loaded_arguments', return_value=argv), patch.object(adapter, 'output', return_value='555'), \
                        patch.object(Path, 'read_bytes', return_value=('\0'.join(argv)+'\0').encode()):
                    self.assertEqual(adapter.producer_state(), (expected, expected))
            with self.assertRaises(ValueError):
                adapter.install('on', command)
            web = Path(work).resolve()/'50-web.conf'
            web.write_text('[Service]\nExecStart=\nExecStart='+command+'\n')
            with patch.object(adapter, 'safe'):
                self.assertEqual(adapter.select_command(command+' --no-web', [web], None)[0], command)
                foreign = Path(work).resolve()/'90-foreign.conf'
                foreign.write_bytes(web.read_bytes())
                with self.assertRaises(ValueError):
                    adapter.select_command(command, [foreign], None)
            with patch.object(adapter, 'safe'), patch.object(adapter, 'package_presence', return_value='installed'), \
                    patch.object(adapter, 'DROP', Path(work).resolve()/'60-history-observation.conf'), \
                    patch.object(adapter, 'RECORD', Path(work).resolve()/'receipt'):
                adapter.DROP.write_text('[Service]\nExecStart=\nExecStart='+command+' '+adapter.FLAG+'\n')
                adapter.RECORD.write_text(json.dumps({'drop': adapter.DROP.read_text()}))
                adapter.check_packaged_observation()
                for changed in ('foreign', command.replace('/usr/', '/usr/local/')):
                    adapter.DROP.write_text(changed)
                    with self.assertRaises(ValueError):
                        adapter.check_packaged_observation()
                    self.assertEqual(adapter.DROP.read_text(), changed)
                with patch.object(adapter, 'STATE', Path(work)), patch.object(adapter, 'SETUP_LOCK', Path(work)/'lock'), patch.object(adapter, 'station_command') as control:
                    (adapter.STATE/'station-install.json').touch()
                    with self.assertRaisesRegex(ValueError, 'unrecognized observation override'):
                        adapter.setup('disable', 'a'*32)
                    control.assert_called_once_with('disable')
                    self.assertEqual(adapter.DROP.read_text(), changed)
                    with patch.object(adapter, 'package_presence', return_value='unknown'), self.assertRaisesRegex(ValueError, 'verify Insights'):
                        adapter.setup('disable', 'a'*32)
                    control.assert_called_once_with('disable')
            self.assertFalse(any((Path(work).resolve()/'usr/local').glob('**/*')))

    def test_web_boundary(self):
        core, web, meta = Path('debian/control').read_text().split('\n\n')[1:]
        self.assertIn('rp1-gpclk-dkms (>= 2.0.1-1), rp1-gpclk-dkms (<< 3~)', core)
        for text in ('php', 'apache2', 'wsprrypi-web', 'grafana', 'postgresql'):
            self.assertNotIn(text, core)
        for pkg in (web, meta):
            self.assertIn('wsprrypi-core (= ${binary:Version})', pkg)
        self.assertIn('wsprrypi-web (= ${binary:Version})', meta)


if __name__ == '__main__':
    unittest.main()
